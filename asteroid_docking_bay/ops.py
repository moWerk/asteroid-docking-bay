# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: 2026 Timo Könnecke (moWerk) <mo@mowerk.net>
# SPDX-FileCopyrightText: 2023 Ed Beroset <beroset@ieee.org>
"""Long-running operations: charge, drain test, workbench, flash, resume."""

from __future__ import annotations

import threading
import re
import time
from pathlib import Path

from .util import _run, log, onboarding_active
from .adb import (adb_devices, adb_devices_checked, adb_shell, battery_and_screen,
                  ensure_adb_server, get_battery_level,
                  maybe_heal_wedged_adb, wait_serial_online)
from .config import (ChargeConfig, FlashConfig, charge_config, find_codename_for_loc_port,
                     find_port_for_codename, find_serial_for_loc_port,
                     is_port_smart, is_slot_smart, load_config,
                     loc_port_for_serial, orbit_members,
                     orbit_add, orbit_forget, orbit_member_for, save_config,
                     _config_lock, usb_mode_preference)
from . import fastboot, oplock, orbit, usb
from .registry import registry
from .usb import (_SYSFS_USB, _port_device_present, _sysfs_get_power,
                  adb_usb_paths, power_cache, uhubctl_get_power, uhubctl_set_power)
from .transport import SshTransport
from .fastboot import (_clear_ssh_known_hosts, _detect_rndis, _download_nightly,
                       _fastboot_devices, _flash_watch, _route_winner_iface,
                       _stray_ssh_to_realign, _switch_ssh_to_adb,
                       _wait_for_fastboot, rndis_links,
                       fastboot_serial_for_codename)
from .lastseen import last_seen
from .events import (_DRAIN_FLOOR_PCT, _DRAIN_MAX_BLIND_POLLS,
                     _DRAIN_POLL_SEC, event_log,
                     _save_drain_results)
from .tasks import (_charge_stop, _charge_tasks, _drain_stop,
                    _drain_tasks, _flash_tasks, task_store,
                    _workbench_stop, _workbench_tasks, active_op_on_slot)
from .watchctl import Watch, wait_for_adb


_CHARGE_POLL_SEC = 120  # battery poll interval in charge-to-target mode
_CHARGE_STALL_POLLS = 2  # consecutive drops while charging → "losing power" alarm


class ChargeDropDetector:
    """Losing-power alarm: a charging watch must never LOSE charge.
    Consecutive drops mean it's losing power despite the charge attempt —
    dirty contacts, a bad cable, or a failing port. The charge keeps trying
    (a flaky contact may recover); this only decides when to raise and when
    to clear the alarm.

    feed(pct) returns "alarm" on the reading that crosses the threshold,
    "recovered" on the first gain after an alarm, else None."""

    def __init__(self, start_pct: int, threshold: int = _CHARGE_STALL_POLLS):
        self.prev = start_pct
        self.threshold = threshold
        self.drops = 0
        self.alarmed = False

    def feed(self, pct: int) -> "str | None":
        result = None
        if pct < self.prev:
            self.drops += 1
            if self.drops >= self.threshold and not self.alarmed:
                self.alarmed = True
                result = "alarm"
        elif pct > self.prev:
            if self.alarmed:
                self.alarmed = False
                result = "recovered"
            self.drops = 0
        self.prev = pct
        return result


def _ensure_port_powered(codename: str, loc: "str | None",
                         port: "int | None") -> None:
    """Re-assert port power if something external cut it mid-charge
    (concurrent process, dock glitch)."""
    if loc is None or port is None:
        return
    if uhubctl_get_power(loc, port) is False:
        log.warning("%s: port %s:%s lost power during charge — re-powering",
                    codename, loc, port)
        try:
            uhubctl_set_power(loc, port, True)
        except RuntimeError as e:
            log.warning("%s: re-power failed: %s", codename, e)


def _end_port(loc: str, port: int, serial: "str | None", charge_cfg: ChargeConfig,
              reason: str = "") -> None:
    """End a powered-on operation: shut the watch down over ADB, then cut
    VBUS immediately — the exact proven sequence of the manual Power-off
    button (adb shell poweroff is synchronous, so cutting right after leaves
    the watch halting on battery with no power to bounce back on). Always
    leaves the port off.

    Never powers a port on or blocks when ADB is unhealthy: doing so during a
    bus wedge just keeps watches powered and feeds the churn. If ADB is down,
    it just cuts VBUS."""
    graceful = charge_cfg.graceful_poweroff and bool(serial)
    if graceful and adb_devices_checked() is None:
        log.warning("%s: ADB unavailable — cutting power without graceful "
                    "shutdown (%s)", serial, reason or "op end")
        graceful = False
    try:
        if graceful:
            # During a charge the watch is already powered + on ADB; after a
            # drain it's on battery with the port off, so bring it up briefly
            # (it's already booted, so ADB returns in a few seconds).
            if uhubctl_get_power(loc, port) is not True:
                uhubctl_set_power(loc, port, True)
            # ONLY claim a safe-off if the watch is actually reachable to receive
            # the poweroff. A shutdown sent to a watch that never came online is
            # not delivered — stamping safe_off_ts then would show it "down"
            # while it is really running on battery, invisible to the host
            # (audit B3; the sturgeon-to-0% failure mode). If it won't wake, cut
            # VBUS anyway (finally) but leave the state honestly unmarked.
            if not wait_serial_online(serial, 5, 4):
                log.warning("%s: could not reach the watch to power it off (%s) "
                            "— cutting VBUS without a safe-off marker; it may be "
                            "running on battery", serial, reason or "op end")
            else:
                log.info("%s: graceful poweroff (%s)", serial, reason or "op end")
                # Snapshot battery % at power-off: compared to the % at the next
                # boot it yields a TRUE standby-drain rate — on battery the whole
                # time with no reads, so none of the drain-test charge-bump that
                # overrates standby. Best-effort.
                off_pct = get_battery_level(serial)
                if off_pct is not None:
                    cn = find_codename_for_loc_port(load_config(), loc, port)
                    event_log.log(serial, cn, "power_off", pct=off_pct)
                _run(f"adb -s {serial} shell poweroff", check=False, timeout=10)
                # Same graceful-shutdown marker as the manual Power-off — the
                # watch was reachable and told to halt, so it is safely down
                # (the "down" pill), not ambiguously cut.
                last_seen.mark(serial, safe_off_ts=time.time())
    except Exception as exc:
        log.debug("graceful poweroff of %s failed: %s", serial, exc)
    finally:
        try:
            uhubctl_set_power(loc, port, False)
        except Exception:
            pass
        # The port is now deliberately off: record the intent durably so a later
        # hub re-enumeration that re-powers it reads as an anomaly, not as this
        # watch's normal state. After the cut, so the brief stamp->cut window can
        # never leave parked set on a still-powered port.
        if serial:
            last_seen.mark(serial, parked_ts=time.time())


def charge_to_target(codename: str, serial: "str | None", charge_cfg: ChargeConfig,
                     loc: "str | None" = None,
                     port: "int | None" = None,
                     target: "int | None" = None) -> "int | None":
    """
    Charge a watch whose port is already powered until high_threshold,
    polling the battery every _CHARGE_POLL_SEC and hard-capped by
    charge_max_minutes.  Falls back to a blind charge_duration_minutes sleep
    when the battery can't be read.  Returns the final battery level (None
    in blind mode).  With loc/port given, port power is re-asserted each
    poll in case something external cut it.  Used by the CLI charge command
    and the periodic timer; the web UI has its own loop with stop-event and
    live task state.
    """
    target  = charge_cfg.high_threshold if target is None else target
    max_sec = charge_cfg.charge_max_minutes * 60
    level = get_battery_level(serial) if serial else None
    if level is None:
        duration = charge_cfg.charge_duration_minutes
        log.info("%s: battery unreadable — charging blind for %d min",
                 codename, duration)
        time.sleep(duration * 60)
        return None
    if level >= target:
        log.info("%s: already at %d%% (≥%d%%) — nothing to do",
                 codename, level, target)
        return level
    log.info("%s: charging %d%% → %d%%", codename, level, target)
    deadline = time.time() + max_sec
    while time.time() < deadline:
        time.sleep(_CHARGE_POLL_SEC)
        _ensure_port_powered(codename, loc, port)
        lvl = get_battery_level(serial)
        if lvl is None:
            continue  # transient read failure — keep charging
        if lvl != level:
            log.info("%s: %d%%", codename, lvl)
        level = lvl
        if level >= target:
            log.info("%s: reached %d%% (target %d%%)", codename, level, target)
            return level
    log.warning("%s: target %d%% not reached within charge_max_minutes — "
                "stopping at %d%%", codename, target, level)
    return level


def _warm_port_power(cfg: dict) -> None:
    """Feed the power cache with the REAL register state of every configured
    hub port that has no enumerated child (a present child already proves
    power via the status scan). This is what makes the UI power dots track
    the physical LEDs instead of showing a cold cache — 14 charging watches
    once showed as 4 powered because only child-bearing ports were believed
    (2026-07-26, the Sabrent bring-up). Register reads are ~3ms each on a
    quiet bus; the hang-and-renegotiate fear that removed the old empty-port
    polling did not reproduce (2026-07-25 audit, F3). Serialized in the
    warmer, skipped while a bus-sensitive op runs."""
    for hub in cfg.get("hubs", []):
        loc = hub["location"]
        for iface in _SYSFS_USB.glob(f"{loc}:*"):
            for pd in iface.glob(f"{loc}-port*"):
                try:
                    port = int(pd.name.rsplit("port", 1)[1])
                except ValueError:
                    continue
                if _port_device_present(loc, port):
                    continue              # child proves power; no read needed
                v = _sysfs_get_power(loc, port)
                if v is not None:
                    power_cache.put((loc, port), v)


_last_ssh_realign = 0.0
_SSH_REALIGN_COOLDOWN = 60.0


# ── Auto-mirroring a docked watch into Orbit ────────────────────────────────
# A watch on WiFi stays reachable when its cable does not. Mirroring it into
# Orbit while it is still docked means a-d-b keeps knowing the watch after USB
# drops: the row says "in orbit" instead of "not enumerating", and the Control
# Center, readings and settings keep working.
#
# Gated on having a MAPPED PORT, deliberately: a mirror is a statement about a
# watch that belongs to this rig and is expected back in its cradle. Without
# that gate the Orbit section fills with whatever else answers on the network.
#
# Proven from HERE before it is written down. The watch reporting a WiFi
# address is not the same as this host being able to reach it -- different
# subnet, AP isolation, a stale lease -- and a mirror nobody can reach is worse
# than none, because the row would claim reachability it does not have.
# Per watch. Long enough not to hammer a watch that has no WiFi, short enough
# to notice one that just joined: at 300s a watch whose WiFi came back sat
# unmirrored for five minutes with everything working, which reads as broken.
_ORBIT_MIRROR_EVERY = 60.0
_ORBIT_DROP_AFTER = 3           # consecutive failed passes before un-mirroring
_orbit_mirror_tried: "dict[str, float]" = {}
_orbit_miss: "dict[str, int]" = {}
_IPV4_IN_IP_OUTPUT = re.compile(r"inet (\d+\.\d+\.\d+\.\d+)")


def _watch_wifi_ip(serial: str) -> "str | None":
    """The watch's own WiFi address, read over whatever reaches it now."""
    rc, out, _ = adb_shell(serial, '"ip -o -4 addr show wlan0"', timeout=6)
    if rc != 0:
        return None
    m = _IPV4_IN_IP_OUTPUT.search(out or "")
    return m.group(1) if m else None


def _maybe_mirror_to_orbit(cfg: dict) -> None:
    """Mirror ONE docked, WiFi-reachable watch into Orbit per pass.

    One per pass on purpose: each attempt costs an ADB read plus a TCP probe,
    and there is no hurry -- a watch that is docked now will still be docked in
    five seconds. Bounding it keeps the warmer's cost flat whether the rig
    holds two watches or twenty.
    """
    devices = adb_devices()
    now = time.time()
    # Resolve each mapped port to the serial ACTUALLY enumerated there, rather
    # than to the one the config remembers. A port's stored serial can be
    # missing entirely (belugaxl had none) or be from another channel -- a
    # fastboot-era serial, or a descriptor the watch has since stopped
    # reporting. Keying on the live sysfs path is exact and needs no history.
    at_path = {path: serial for serial, path in adb_usb_paths(devices).items()}
    for hub in cfg.get("hubs", []):
        loc = hub.get("location")
        for port_str in (hub.get("ports") or {}):
            serial = (at_path.get(f"{loc}.{port_str}")
                      or (hub.get("port_serials") or {}).get(port_str))
            if not serial or serial not in devices:
                continue                       # not docked and talking
            existing = orbit_member_for(cfg, serial)
            if existing and not existing.get("landed"):
                continue                       # already mirrored, or launched by hand
            # A LANDED watch is deliberately down, so it is skipped while it
            # stays down -- there is no address to find. The moment somebody
            # turns WiFi on from the watch's own settings it answers again,
            # and re-mirroring is how it comes back. Without this a landed
            # watch on the rig would stay landed forever: it is still a member,
            # so nothing would ever look at it again.
            if now - _orbit_mirror_tried.get(serial, 0) < _ORBIT_MIRROR_EVERY:
                continue
            _orbit_mirror_tried[serial] = now
            ip = _watch_wifi_ip(serial)
            if not ip or not orbit.reachable(ip):
                return                         # attempted one watch; try again later
            member = orbit.probe(ip)
            if not member:
                return
            member["auto"] = True              # only auto entries are auto-dropped
            # The watch this was probed FROM. Its over-the-air serial and its
            # USB one are different strings, and without this link the only way
            # back is the codename -- which is ambiguous the moment a rig holds
            # two units of one model, and this one holds three belugas.
            member["docked_serial"] = serial
            with _config_lock:
                fresh = load_config()
                orbit_add(fresh, member)
                save_config(fresh)
            log.info("%s mirrored into orbit at %s (docked on %s:%s)",
                     member.get("codename") or member["serial"], ip,
                     hub.get("location"), port_str)
            return


def _maybe_unmirror(cfg: dict, serial: str, member: dict, ok: bool) -> None:
    """Drop an AUTO mirror that has stopped answering, after several passes.

    Only auto entries: a watch launched by hand is somebody's deliberate
    statement, and going quiet for a minute is not a reason to forget it. The
    Fleet Registry keeps the durable record either way -- what is dropped is
    the claim that this address works right now.
    """
    if ok:
        _orbit_miss.pop(serial, None)
        return
    if not member.get("auto"):
        return
    misses = _orbit_miss.get(serial, 0) + 1
    _orbit_miss[serial] = misses
    if misses < _ORBIT_DROP_AFTER:
        return
    _orbit_miss.pop(serial, None)
    with _config_lock:
        fresh = load_config()
        orbit_forget(fresh, serial)
        save_config(fresh)
    log.info("%s un-mirrored: unreachable for %d passes", serial, misses)


def _maybe_realign_stray_ssh(cfg: dict) -> None:
    """Peel ONE stray SSH watch off the shared default address per call.

    Fresh SSH boots land on the shared default, where several watches shadow
    each other behind one kernel route (the 2026-07-25 collision) — only the
    route winner is reachable and everything else times out. Switching that
    winner to adb frees the default for the next stray, so repeated warmer
    cycles converge with no host-side routing changes. A prefer-SSH fleet gets
    the watch sent back out with its allocated address via watch.switch_ssh —
    the peel is step one either way, since a shadowed watch is unreachable for
    ANY op until the default is cleared. Cooldown-limited: each peel
    re-enumerates a gadget, which is bus churn."""
    global _last_ssh_realign
    if time.time() - _last_ssh_realign < _SSH_REALIGN_COOLDOWN:
        return
    links = rndis_links()
    if not links:
        return
    # A watch that ANSWERS ADB is not a stray, whatever links it also offers.
    # Peeling exists because watches sharing the default SSH address shadow each
    # other and become unreachable; a watch on adb is reachable, so there is
    # nothing stuck to fix. On a CDC-NCM gadget both run at once by design, and
    # "correcting" one re-runs an RNDIS mode change its kernel does not support
    # -- which is how a working NCM setup was destroyed on 2026-08-16.
    on_adb = {s for s, st in adb_devices().items()
              if isinstance(st, dict) and st.get("status") == "device"}
    links = [l for l in links if l.get("serial") not in on_adb]
    if not links:
        return
    serial = _stray_ssh_to_realign(links, cfg.get("ssh_ips", {}),
                                   _route_winner_iface(), _detect_rndis)
    if not serial:
        return
    if onboarding_active():
        # Somebody is being walked through setting this rig up. This peeler is
        # the path that undid a watch deliberately put into SSH mode during
        # onboarding on 2026-08-16 -- the status path was gated and this one,
        # its sibling, was not.
        log.info("%s: stray SSH watch left alone — onboarding is on screen",
                 serial)
        return
    if oplock.held(cfg, serial):
        # THE 2026-08-03 REGRESSION: this peeler switched a watch to adb 45s
        # before a 3.9 GB SSH dump started, and the dump wrote 0 bytes.
        log.info("%s: stray SSH watch left alone — %s",
                 serial, oplock.describe(oplock.held(cfg, serial)))
        return
    _last_ssh_realign = time.time()
    log.info("stray SSH watch %s on the shared default address — switching it "
             "to adb to clear the address for the next one", serial)
    if not _switch_ssh_to_adb().get("ok"):
        return
    if usb_mode_preference(cfg) != "ssh":
        return
    # Step two, which this path used to skip: hand the watch its own address
    # and send it back out. Off this thread — the warmer is sequential and
    # gently paced, and the completion waits up to 20s for the watch to
    # reappear on adb.
    from .webstatus import finish_ssh_relocation   # local: avoid an import cycle
    threading.Thread(target=finish_ssh_relocation, args=(serial,),
                     daemon=True).start()


# ── Volatile-PPPS reconcile: re-shelve ports a hub re-powered behind us ────────
# A known failure of the RTS5411 A16 hubs: the hub re-enumerates and comes back
# with every port's VBUS restored, booting the shelved watches, while a-d-b's
# bookkeeping still says off. parked_ts records the shelve intent durably (see
# webstatus); here a-d-b ACTS on the gap by re-shelving what it itself parked.
#
# Gated on an OBSERVED hub re-enumeration (devnum change), never on bare "parked
# yet powered": the A16's physical per-port buttons also restore VBUS, with no
# re-enumeration, and re-shelving a port moWerk just buttoned on is the exact
# fight-the-operator failure. A button press is left to the passive re-power
# flag; only a hub re-enumeration — which moWerk cannot cause one port at a
# time — actuates. Off via config auto_reshelve=false (his kill switch).
_hub_devnum: "dict[str, int]" = {}
_reshelve_pending: "dict[str, float]" = {}       # serial -> queued-at
RESHELVE_BOOT_WINDOW = 300.0                      # let a re-powered watch reach
                                                  # adb (so the shutdown is
                                                  # graceful) before a raw cut


def _hub_devnum_now(loc: str) -> "int | None":
    """The hub's current USB device number, or None if unreadable. A plain
    sysfs attribute read — no USB transaction, so it never renegotiates these
    flaky hubs the way a per-port `disable` read does (the reason the onboarding
    rework stopped polling empty ports)."""
    try:
        return int((Path(_SYSFS_USB) / loc / "devnum").read_text().strip())
    except (OSError, ValueError):
        return None


def _queue_reshelve_after_reenum(cfg: dict) -> None:
    """Detect each configured hub re-enumerating and queue its parked watches.
    The FIRST sighting of a hub only baselines its devnum — no reconcile — so a
    service restart (which re-baselines every hub) can never mass-actuate."""
    for hub in cfg.get("hubs", []):
        loc = hub.get("location")
        if not loc:
            continue
        dn = _hub_devnum_now(loc)
        if dn is None:
            continue                      # transient; keep the old baseline
        prev = _hub_devnum.get(loc)
        _hub_devnum[loc] = dn
        if prev is None or dn == prev:
            continue
        log.warning("hub %s re-enumerated (devnum %s->%s) — re-checking its "
                    "parked ports for a volatile-PPPS re-power", loc, prev, dn)
        for port_str, serial in (hub.get("port_serials") or {}).items():
            if serial and (last_seen.get(serial) or {}).get("parked_ts"):
                _reshelve_pending.setdefault(serial, time.time())


def _reshelve_one(cfg: dict) -> None:
    """Re-shelve at most ONE queued watch per call — the hard-line serialize
    rule, and the powered count falls one port at a time. A watch not yet
    actionable (still booting, or held by an op) stays queued for a later cycle;
    one moWerk has since powered on (parked_ts cleared) is dropped unactioned."""
    if not _reshelve_pending:
        return                                        # nothing queued — no adb query
    on_adb = set(adb_devices() or {})
    now = time.time()
    for serial, since in list(_reshelve_pending.items()):
        where = loc_port_for_serial(cfg, serial)
        ls = last_seen.get(serial) or {}
        if not where or not ls.get("parked_ts"):
            _reshelve_pending.pop(serial, None)      # unmapped, or un-parked
            continue
        loc, port = where
        slot = f"{loc}:{port}"
        if oplock.held(cfg, serial) or active_op_on_slot(slot):
            continue                                  # an op owns it — leave it
        on_adb_now = serial in on_adb
        past_window = now - since > RESHELVE_BOOT_WINDOW
        if not (on_adb_now or past_window):
            continue    # still inside the boot window — wait for adb, no lock yet
        # About to actuate. Acquire the oplock FIRST, atomically: held() above is
        # a read, and an op could claim this watch in the ~20s _end_port takes.
        # hold() refuses to displace a live lock under _config_lock, closing that
        # race; release in finally so a failure here never strands the watch.
        if not oplock.hold(serial, "reshelve",
                           "re-shelve after hub re-enumeration").get("ok"):
            continue                                  # an op just claimed it
        try:
            if on_adb_now:
                log.warning("re-shelving %s (%s): hub re-powered it and it "
                            "booted to adb — graceful poweroff", serial, slot)
                reason = "re-shelve: hub re-enumerated"
            else:
                # Never reached adb in the boot window: an offmode-charge watch
                # or a 0afe charging fallback that will not boot. Cut VBUS —
                # _end_port leaves the state honestly unmarked when it cannot
                # reach the watch to halt it.
                log.warning("re-shelving %s (%s): hub re-powered it, no adb "
                            "after %ds — cutting VBUS", serial, slot,
                            int(now - since))
                reason = "re-shelve: hub re-enumerated (no adb)"
            _end_port(loc, port, serial, charge_config(cfg), reason)
        finally:
            oplock.release(serial)
        _reshelve_pending.pop(serial, None)
        return


def _maybe_reshelve_repowered(cfg: dict) -> None:
    """The volatile-PPPS active reconcile. moWerk asked for it after a hub reset
    re-powered half the A16 unnoticed; off via config auto_reshelve=false."""
    if not cfg.get("auto_reshelve", True):
        return
    _queue_reshelve_after_reenum(cfg)
    _reshelve_one(cfg)


# DISABLED 2026-12-08: the Orbit reachability+battery probe (see the loop in
# the warmer). It connected to every Orbit member over WiFi every ~5s; swift,
# auto-added to Orbit and then docked, got hammered, which the porting session
# saw as connect/disconnect every ~10s. Flip to True to restore once the probe
# honours a watch in active use.
_ORBIT_PROBE_ENABLED = False


def _background_warmer() -> None:
    """Background daemon feeding the two slow caches so the status path never
    blocks: usb's port-power cache (a `disable` read is a slow, variable USB
    query) and fastboot's device list (a multi-second scan). Lives with the
    operations: whichever process runs the ops (monolithic serve, or the
    split backend) starts exactly one warmer. Sequential and gently paced:
    parallel USB reads are what wedges the bus."""
    while True:
        try:
            # Defer the warmer's own USB/adb sweeps while a drain poll is on the
            # bus: the fastboot scan is a libusb sweep that races enumeration and
            # can wedge the bus (audit B9). It just runs a cycle later.
            bus_busy = _bus_read_active > 0
            # DISABLED 2026-12-04 (moWerk): the background fastboot poll is a
            # libusb sweep of the whole bus. It sets no power, but it enumerates
            # every device and can jostle the flaky RTS5411 cascade into
            # re-enumerating (audit B9). With a-d-b otherwise read-only now, this
            # was its last background bus-touch; off so a-d-b is provably
            # zero-touch while the rig is stabilised. A fastboot watch is still
            # found on demand by the explicit ops; only the background scan stops.
            #   if not bus_busy and fastboot._fb_list_due():
            #       fastboot._fastboot_poll()
            # Keep ONE adb server alive, spawned under the cross-process lock,
            # so a-d-b's frequent status-sweep clients find a server and never
            # race to spawn one (the "Address already in use" SIGABRT storm).
            ensure_adb_server()
            # Recover a wedged adb server (lists nothing though watches are on
            # the bus) — the whole rig looks dead otherwise (audit A2).
            if not bus_busy:
                maybe_heal_wedged_adb()
            cfg = load_config()
            if not bus_busy:
                # DISABLED 2026-12-03 — these two AUTONOMOUSLY actuate the bus
                # and, on the RTS5411 cascade, each actuation re-enumerates the
                # hub (volatile PPPS re-powers every port), which the re-shelve
                # watchdog then reacts to by actuating again: a feedback storm
                # that lit the whole fleet on a bare watch plug-in (proven in
                # the service log 19:20-19:22). a-d-b must only touch port power
                # on an explicit user action, never on its own. Left off until
                # redesigned so it can never run a bus-renegotiating op in
                # reaction to a bus event. Reads below stay (the UI needs them).
                #   _maybe_realign_stray_ssh(cfg)   # auto SSH realign + power-cycle
                #   _maybe_reshelve_repowered(cfg)  # auto re-shelve watchdog
                _warm_port_power(cfg)
                # _maybe_mirror_to_orbit(cfg)  # DISABLED 2026-12-08 (see orbit loop below)
            # NOTE: the warmer no longer polls EMPTY ports. Reading an empty
            # port's `disable` attr is slow (hangs for seconds on a powered-down
            # port) AND renegotiates these flaky A16/USB3 hubs — which knocks the
            # other watches off the bus. Onboarding is now driven from the DEVICE
            # side (a watch appearing on ADB/SSH → resolve its port), not by
            # probing sockets, so an empty port is simply never touched. Occupied
            # ports are still read via the status path (a present child device
            # already proves the port is powered — no `disable` read needed).
            # Orbit reachability: probe each orbiting watch over WiFi (a bounded
            # TCP connect) and cache the verdict, so the status path shows a live
            # WiFi badge without blocking. A reachable member also gets a fresh
            # battery read over its link, recorded to last_seen for its row.
            # DISABLED 2026-12-08: this Orbit reachability+battery loop does a
            # TCP connect PLUS an SSH session to every Orbit member every ~5s.
            # swift was auto-added to Orbit (WiFi 192.168.176.105) and then
            # docked on 1-3.3.3 p4; the probe kept connecting to it over WiFi
            # every cycle, which the porting session (actively working on swift)
            # saw as someone connecting/disconnecting every ~10s. a-d-b must not
            # autonomously connect to a watch in active use. Off until the probe
            # is reworked to honour that (or until the rig is stabilised).
            for serial, member in (orbit_members(cfg).items() if _ORBIT_PROBE_ENABLED
                                    else ()):
                # A HELD watch is left alone. This probe is a TCP connect
                # every 5 s plus an ssh session whenever it answers, which on
                # a watch being measured is a network wakeup every five
                # seconds -- entirely independent of USB, and invisible to
                # anyone looking at the bus for the cause.
                if oplock.held(cfg, serial):
                    continue
                ip = member.get("ip")
                ok = orbit.reachable(ip) if ip else False
                orbit.note_reachable(serial, ok)
                _maybe_unmirror(cfg, serial, member, ok)
                if ok:
                    try:
                        bat, screen, _ = battery_and_screen(
                            serial, shell=SshTransport(ip).shell)
                        if bat is not None:
                            last_seen.record(serial, battery=bat,
                                             screen_forced=screen)
                            registry.note(serial, source="orbit", battery=bat)
                    except Exception as e:
                        log.debug("orbit battery %s: %s", serial, e)
                time.sleep(0.1)
        except Exception as e:
            log.debug("cache warmer: %s", e)
        time.sleep(5)


class Operation:
    """Shared lifecycle for the long-running per-slot operations (charge,
    drain test, workbench). A subclass binds its kind name, its registries
    (the shared dicts in tasks.py, which the status builder also reads), any
    kind-specific conflict rule, and the worker body in run().

    start() is the single entry point: it refuses duplicates and conflicts,
    seeds the registry, persists the task (so a restart resumes it), and
    spawns the worker thread. stop() sets the slot's cancellation event.
    Workers own their task's `done` flag and clean up in their finally."""

    kind: str
    tasks: dict
    stops: dict

    def __init__(self, slot: str, loc: str, port: int, cfg: dict):
        self.slot, self.loc, self.port, self.cfg = slot, loc, port, cfg
        self.task = self.tasks[slot]
        self.stop_event = self.stops[slot]

    @classmethod
    def is_active(cls, slot: str) -> bool:
        return slot in cls.tasks and not cls.tasks[slot].get("done", True)

    @classmethod
    def conflict(cls, slot: str) -> "str | None":
        """Kind-specific reason this op must not start now, or None."""
        return None

    @classmethod
    def start(cls, loc: str, port: int, cfg: dict,
              owner: "str | None" = None,
              opts: "dict | None" = None) -> "str | None":
        """Begin the operation. Returns an error string, or None on success.

        `owner` records who claimed the watch. Several sessions and people now
        drive this rig, and an operation that says only "workbench active"
        cannot tell you whether to wait or take over."""
        slot = f"{loc}:{port}"
        if cls.is_active(slot):
            return f"{cls.kind} already running"
        # One long-running op per slot, enforced symmetrically HERE rather than
        # in each subclass's conflict(). Charge and drain used to each check
        # only workbench, so a charge could start on a draining slot and power
        # the port ON mid-measurement, silently recharging the watch and
        # corrupting the run (audit B1, 2026-07-24). active_op_on_slot is the
        # single source of truth (in-memory + persisted, across processes).
        owner_kind = active_op_on_slot(slot)
        if owner_kind and owner_kind != cls.kind:
            return f"a {owner_kind} operation owns this port"
        if slot in _flash_tasks and not _flash_tasks[slot].get("done", True):
            return "flash in progress"
        # An operation lock means a long transfer owns this watch. Every op here
        # actuates its port — charge powers it on, drain cuts VBUS at the start
        # and poweroffs at the end, workbench cycles it continuously — so any of
        # them would break a dump or a wanze run mid-flight. Enforced HERE for
        # the same reason as the op-ownership check above: one symmetric place,
        # not three subclasses. The guard was inconsistent at the same API
        # before this — port.set already refused a held watch while a charge,
        # which does strictly more, started happily.
        lock = oplock.held(cfg, find_serial_for_loc_port(cfg, loc, port))
        if lock:
            return f"this watch is held: {oplock.describe(lock)}"
        err = cls.conflict(slot)
        if err:
            return err
        if is_slot_smart(cfg, loc, port) is False:
            return "non-smart port — power cannot be switched"
        cls.tasks[slot] = {"done": False, "owner": owner, **(opts or {})}
        cls.stops[slot] = threading.Event()
        task_store.persist(cls.kind, slot, loc, port, cls.tasks[slot])
        threading.Thread(target=cls(slot, loc, port, cfg).run,
                         daemon=True).start()
        return None

    @classmethod
    def stop(cls, loc: str, port: int) -> bool:
        """Request cancellation. False if nothing was running."""
        ev = cls.stops.get(f"{loc}:{port}")
        if ev:
            ev.set()
        return ev is not None

    def run(self) -> None:
        raise NotImplementedError


class ChargeOp(Operation):
    """Charge-to-target for the web UI: when the battery is readable over
    ADB, charge until high_threshold (capped by charge_max_minutes); the
    blind fixed-duration countdown is the fallback for watches that never
    enumerate or expose no battery."""

    kind = "charge"
    tasks = _charge_tasks
    stops = _charge_stop

    # Cross-op exclusion (vs drain/workbench/flash) is enforced in
    # Operation.start via active_op_on_slot — no per-kind conflict() needed.

    def run(self) -> None:
        slot, loc, port, cfg = self.slot, self.loc, self.port, self.cfg
        task, stop_event = self.task, self.stop_event
        charge_cfg = charge_config(cfg)
        duration_sec = charge_cfg.charge_duration_minutes * 60
        target       = charge_cfg.high_threshold
        max_sec      = charge_cfg.charge_max_minutes * 60
        codename = find_codename_for_loc_port(cfg, loc, port) or slot

        serial = find_serial_for_loc_port(cfg, loc, port)
        # Power the port on immediately so VBUS starts the moment the user asks,
        # and do NOT hold _adb_lock for the charge: several watches may charge
        # at once. mo's call — user intent over the one-at-a-time PSU guard; a
        # brownout / voltage-drop safeguard is 2.0 material. uhubctl writes are
        # still serialised at their own level.
        log.info("%s: charge — powering port on", codename)
        uhubctl_set_power(loc, port, True)
        try:
            if serial:
                # Charging works without enumeration (VBUS is on either way),
                # so a timeout here is logged by the helper and charge proceeds.
                wait_serial_online(serial,
                                   charge_cfg.adb_wait_seconds,
                                   charge_cfg.adb_wait_retries,
                                   stop_event, recover_loc_port=(loc, port))
            if stop_event.is_set():
                log.info("%s: charge cancelled while waiting for ADB", codename)
                return

            level = get_battery_level(serial) if serial else None
            # A resumed task can carry a blind-mode countdown from a
            # previous run; entering target mode must clear it or the UI
            # sees a countdown already in the past.
            if level is not None:
                task.pop("charge_end_ts", None)
            if level is not None and level >= target:
                task["pct"], task["target"] = level, target
                log.info("%s: already at %d%% (≥%d%%) — nothing to do",
                         codename, level, target)
            elif level is not None:
                task["pct"], task["target"] = level, target
                task_store.persist("charge", slot, loc, port, task)
                event_log.log(serial, codename, "charge_start", pct=level, target=target)
                log.info("%s: charging %d%% → %d%%", codename, level, target)
                deadline = time.time() + max_sec
                detector = ChargeDropDetector(level)
                while not stop_event.wait(timeout=_CHARGE_POLL_SEC):
                    if time.time() >= deadline:
                        log.warning("%s: target %d%% not reached within "
                                    "charge_max_minutes — stopping at %s%%",
                                    codename, target, task.get("pct"))
                        break
                    _ensure_port_powered(codename, loc, port)
                    lvl = get_battery_level(serial)
                    if lvl is None:
                        continue  # transient read failure — keep charging
                    task["pct"] = lvl
                    prev = detector.prev
                    verdict = detector.feed(lvl)
                    if verdict == "alarm":
                        task["losing_power"] = True
                        log.warning("%s: battery DROPPING while charging "
                                    "(%d%% → %d%%) — losing power despite charge; "
                                    "check contacts/cable/port",
                                    codename, prev, lvl)
                        event_log.log(serial, codename, "charge_power_loss",
                                      pct=lvl, from_pct=prev)
                    elif verdict == "recovered":
                        task.pop("losing_power", None)
                        log.info("%s: charge recovered — gaining again (%d%%)",
                                 codename, lvl)
                    task_store.persist("charge", slot, loc, port, task)
                    if lvl >= target:
                        log.info("%s: reached %d%% (target %d%%)",
                                 codename, lvl, target)
                        break
                event_log.log(serial, codename, "charge_end", pct=task.get("pct"))
            else:
                end_ts = time.time() + duration_sec
                task["charge_end_ts"] = end_ts
                task_store.persist("charge", slot, loc, port, task)
                log.info("%s: battery unreadable — charging blind for %d min",
                         codename, duration_sec // 60)
                # Sleep in 5-second chunks so a stop is noticed promptly.
                ticks = 0
                while not stop_event.wait(timeout=5):
                    if time.time() >= end_ts:
                        break
                    ticks += 1
                    if ticks % 12 == 0:  # every ~60 s
                        _ensure_port_powered(codename, loc, port)
            if stop_event.is_set():
                log.info("%s: charge stopped by user", codename)
        except Exception as exc:
            log.warning("%s: charge failed: %s", codename, exc)
        finally:
            _end_port(loc, port, serial, charge_cfg, "charge ended")
            task["done"] = True
            task.pop("charge_end_ts", None)
            _charge_stop.pop(slot, None)
            task_store.unpersist("charge", slot)




# A drain poll (its _adb_read_battery) touches the USB bus WITHOUT holding
# _adb_lock. The warmer's fastboot scan is a libusb sweep that races such
# enumeration and can wedge the bus (ARCHITECTURE: parallel USB reads), causing
# a transient failed poll read → a spurious blind increment (audit B9). This
# counter lets the warmer defer its scan while a drain poll is on the bus.
_bus_read_lock = threading.Lock()
_bus_read_active = 0


def _adb_read_battery(loc: str, port: int, serial: str | None,
                      charge_cfg: ChargeConfig,
                      stop_event: threading.Event,
                      with_features: bool = False):
    """Power on port, wait for ADB, read battery %, power off. Returns None on failure.

    Intentionally does NOT hold _adb_lock: each drain test is pinned to one
    port via _drain_tasks, so port-level exclusion is already guaranteed by the
    UI.  Holding the lock for the full ADB wait (up to ~2 min) blocks charge,
    flash and remap on every other port.

    with_features=True also reads the standby consumers (WiFi/BT/AoD) and
    returns (pct, features). This MUST happen here, inside the online window,
    because the finally cuts VBUS on the way out: a feature read done after the
    call sees a watch already dropping off adb, which is how every early drain
    logged wifi:None/bt:None/aod:defaulted and made per-feature attribution
    useless.
    """
    if not serial:
        return (None, None) if with_features else None
    global _bus_read_active
    with _bus_read_lock:
        _bus_read_active += 1
    try:
        uhubctl_set_power(loc, port, True)
        # Fast poll to minimise the charge window (the port charges the whole
        # time it's on): keep the same total timeout budget but detect the
        # re-enumerated watch within a few seconds instead of ~15.
        poll = max(1, charge_cfg.drain_read_poll_seconds)
        retries = max(1, charge_cfg.adb_wait_seconds * charge_cfg.adb_wait_retries // poll)
        if wait_serial_online(serial, poll, retries,
                              stop_event, recover_loc_port=(loc, port)):
            if with_features:
                feats = None
                try:
                    feats = Watch(serial).standby_features()
                    # A forced-on display (a leftover `mcetool -D on` from live
                    # view / screenshots / a Screen:ON click) would drain the
                    # watch at full-panel rate and be recorded as standby (audit
                    # B5). Detect it, release it so the run measures a clean
                    # standby, and record that we found it so the result is
                    # honest about the state it started from.
                    _, forced, _ = battery_and_screen(serial)
                    if forced:
                        log.warning("drain start %s: display was forced ON — "
                                    "releasing it for a clean standby measurement",
                                    serial)
                        Watch(serial).screen(False)
                    if isinstance(feats, dict):
                        feats["screen_forced_at_start"] = bool(forced)
                except Exception as exc:
                    log.debug("drain feature/screen capture failed for %s: %s",
                              serial, exc)
                # Read the battery LAST — after the feature/screen round-trips,
                # right before the finally cuts VBUS — so start_pct is the level
                # at the moment the drain actually BEGINS, not a value taken
                # seconds of charging earlier that the whole rate then anchors
                # on (audit B7).
                return get_battery_level(serial), feats
            return get_battery_level(serial)
        if not stop_event.is_set():
            log.warning("drain: ADB timeout for %s on %s:%s", serial, loc, port)
        return (None, None) if with_features else None
    finally:
        with _bus_read_lock:
            _bus_read_active -= 1
        try:
            uhubctl_set_power(loc, port, False)
        except Exception:
            pass


class WorkbenchOp(Operation):
    """Workbench mode: the watch is checked out for hands-on work (over
    WiFi/SSH), and the rig babysits its battery in the low–high band instead
    of letting a powered dock peg it at 100%.

    Hysteresis loop: charge (port on, battery polls) until high_threshold,
    then rest (port off, watch on battery) and re-check every
    workbench_poll_minutes; charge again at/below low_threshold. If the
    battery can't be read (e.g. USB switched to RNDIS/SSH mode), fall back
    to a blind duty cycle: workbench_blind_charge_minutes of power per rest
    period. The port is unpowered during rest phases — hands-on work is
    expected to happen over WiFi, not the USB link."""

    kind = "workbench"
    tasks = _workbench_tasks
    stops = _workbench_stop

    # Cross-op exclusion (vs charge/drain/flash) is enforced in
    # Operation.start via active_op_on_slot — no per-kind conflict() needed.

    def run(self) -> None:
        slot, loc, port, cfg = self.slot, self.loc, self.port, self.cfg
        task, stop_event = self.task, self.stop_event
        charge_cfg = charge_config(cfg)
        low   = charge_cfg.low_threshold
        high  = charge_cfg.high_threshold
        rest_sec  = cfg.get("workbench_poll_minutes", 30) * 60
        blind_sec = cfg.get("workbench_blind_charge_minutes", 15) * 60
        codename   = find_codename_for_loc_port(cfg, loc, port) or slot

        def _rest_and_recheck(serial: "str | None") -> None:
            task["phase"] = "resting"
            uhubctl_set_power(loc, port, False)
            if stop_event.wait(timeout=rest_sec):
                return
            task["phase"] = "checking"
            uhubctl_set_power(loc, port, True)
            if serial:
                wait_serial_online(serial,
                                   charge_cfg.adb_wait_seconds, 4,
                                   stop_event, recover_loc_port=(loc, port))

        try:
            log.info("%s: workbench mode — holding %d–%d%%", codename, low, high)
            serial = find_serial_for_loc_port(cfg, loc, port)
            task["phase"] = "boot"
            uhubctl_set_power(loc, port, True)
            if serial:
                wait_serial_online(serial,
                                   charge_cfg.adb_wait_seconds,
                                   charge_cfg.adb_wait_retries,
                                   stop_event, recover_loc_port=(loc, port))
            while not stop_event.is_set():
                lvl = get_battery_level(serial) if serial else None
                if lvl is not None:
                    task["pct"], task["blind"] = lvl, False
                    task_store.persist("workbench", slot, loc, port, task)
                    if lvl >= high or (task.get("phase") == "checking" and lvl > low):
                        _rest_and_recheck(serial)
                        continue
                    task["phase"] = "charging"
                    if stop_event.wait(timeout=_CHARGE_POLL_SEC):
                        break
                    _ensure_port_powered(codename, loc, port)
                else:
                    # Battery unreadable — blind duty cycle.
                    task["blind"] = True
                    task["phase"] = "charging (blind)"
                    task_store.persist("workbench", slot, loc, port, task)
                    if stop_event.wait(timeout=blind_sec):
                        break
                    _rest_and_recheck(serial)
        except Exception as exc:
            log.warning("%s: workbench failed: %s", codename, exc)
        finally:
            # Return to true rest: graceful poweroff then cut VBUS, the same as
            # drain and charge. A raw power cut here left the watch running on
            # battery, invisibly draining behind an "off" port (audit F8).
            _end_port(loc, port, find_serial_for_loc_port(cfg, loc, port),
                      charge_cfg, "workbench ended")
            task["done"] = True
            _workbench_stop.pop(slot, None)
            task_store.unpersist("workbench", slot)
            log.info("%s: workbench ended — returned to fleet at rest", codename)




class DrainOp(Operation):
    """Standby drain test: cut USB power so the watch runs on battery in its
    normal standby config, and poll the battery every 30 minutes to measure
    the RUNTIME standby drain rate.

    The watch is deliberately NOT powered off — a halted watch barely drains,
    so the point is the standby figure (days/weeks), which the WiFi/BT/AoD
    capture at start exists to attribute. Each poll briefly re-powers the port
    to read the battery, then cuts it again. Stops at the floor or on request;
    results are saved as JSON for the history/wearability views."""

    kind = "drain"
    tasks = _drain_tasks
    stops = _drain_stop

    # Cross-op exclusion (vs charge/workbench/flash) is enforced in
    # Operation.start via active_op_on_slot — no per-kind conflict() needed.

    def run(self) -> None:
        slot, loc, port, cfg = self.slot, self.loc, self.port, self.cfg
        task, stop_event = self.task, self.stop_event
        charge_cfg = charge_config(cfg)
        codename   = find_codename_for_loc_port(cfg, loc, port) or slot
        resuming   = bool(task.get("readings"))

        try:
            if resuming:
                # Restored after a restart — keep the existing readings/start_ts and
                # just continue polling. Rate math is timestamp-based so the gap is
                # harmless.
                log.info("%s: drain test resumed at %s%% (%d readings so far)",
                         codename, task.get("last_pct"), len(task["readings"]))
            else:
                log.info("%s: drain test — reading initial battery", codename)
                serial = find_serial_for_loc_port(cfg, loc, port)
                task["serial"] = serial
                start_pct, features = _adb_read_battery(
                    loc, port, serial, charge_cfg, stop_event, with_features=True)
                if start_pct is None:
                    # Could not read the battery to start: the watch is
                    # unreadable (brownout / not enumerating), NOT something we
                    # deliberately powered down. Take the same unreadable-abort
                    # path as a mid-drain blind read so the finally leaves the
                    # port powered instead of running a graceful poweroff — the
                    # latter stamps safe_off_ts, which then renders the watch as
                    # "shelved" (a deliberate, safe halt) for a drain that never
                    # even started. Leaving it docked-and-powered is the honest
                    # state and avoids the false claim.
                    log.warning("%s: drain test: could not read initial battery "
                                "— aborting without shelving", codename)
                    task["blind_abort"] = True
                    # Remove task so the UI doesn't show a stale done/null state.
                    _drain_tasks.pop(slot, None)
                    task_store.unpersist("drain", slot)
                    return

                now = time.time()
                # features were captured alongside start_pct, in the same online
                # window (before _adb_read_battery cuts VBUS) — reading them here
                # would hit a watch already off the bus.
                task.update({
                    "start_ts":   now,
                    "start_pct":  start_pct,
                    "last_ts":    now,
                    "last_pct":   start_pct,
                    "drain_rate": None,
                    "features":   features,
                    "readings":   [{"ts": now, "pct": start_pct}],
                })
                task_store.persist("drain", slot, loc, port, task)
                event_log.log(serial, codename, "drain_reading", pct=start_pct)
                log.info("%s: drain test started at %d%%", codename, start_pct)

            # Cut VBUS so the watch discharges on battery — the whole point of
            # the test. A fresh start's initial read already left the port off
            # (reading powers it back down), but the resume path never touched
            # power, so a drain resumed after a restart would sit CHARGING on a
            # powered port until the first 30-min poll. Make the cut explicit
            # for both paths instead of relying on the read's side effect.
            try:
                uhubctl_set_power(loc, port, False)
            except RuntimeError as exc:
                log.warning("%s: could not cut power at drain start: %s",
                            codename, exc)

            blind = 0   # consecutive failed battery reads
            while not stop_event.wait(timeout=_DRAIN_POLL_SEC):
                # A no-poll window: never read while the watch is discharging.
                # Every mid-run read POWERS THE PORT to reach adb, and on a
                # watch that is slow to enumerate that window is minutes long —
                # enough to put more charge in than the standby drain takes
                # out. catfish measured 97% -> 98% over nine hours that way, so
                # the instrument was reporting the opposite of the truth. Two
                # points and no interference beat a curve that charges.
                if task.get("no_poll"):
                    continue
                # Reload config in case serial mapping changed.
                serial  = find_serial_for_loc_port(load_config(), loc, port)
                if serial != task.get("serial"):
                    # The port's mapped watch changed mid-test (a config edit or
                    # a physical swap). Reading on would attribute a DIFFERENT
                    # watch's battery to this run's serial (the reading is taken
                    # on the re-resolved serial but logged/saved under the start
                    # serial) — stop instead of corrupting the result (audit B6).
                    # Readings so far belong to the original watch and stay valid.
                    log.warning("%s: drain test: port serial changed %s → %s "
                                "mid-run — stopping to avoid mis-attribution",
                                codename, task.get("serial"), serial)
                    break
                new_pct = _adb_read_battery(loc, port, serial, charge_cfg, stop_event)
                if stop_event.is_set():
                    break
                if new_pct is None:
                    # A drain test deliberately discharges the watch, so losing
                    # the reading is not a cosmetic gap — it is the loop
                    # discharging blind with no way to see the floor coming.
                    # Two independent bounds, because a watch that stops
                    # enumerating as it weakens is exactly the case that bit us:
                    # a hard cap on consecutive misses, and an extrapolation
                    # from the measured rate so a slow watch cannot coast under
                    # the floor while still inside the cap.
                    blind += 1
                    est = None
                    rate = task.get("drain_rate")
                    if rate and rate > 0 and task.get("last_ts"):
                        est = (task["last_pct"]
                               - rate * (time.time() - task["last_ts"]) / 3600)
                    if blind >= _DRAIN_MAX_BLIND_POLLS or (
                            est is not None and est <= _DRAIN_FLOOR_PCT):
                        task["blind_abort"] = True
                        log.error("%s: drain test: %d consecutive failed reads "
                                  "(last seen %s%%, estimated %s%%) — aborting "
                                  "and restoring power rather than discharging "
                                  "blind", codename, blind, task.get("last_pct"),
                                  "?" if est is None else f"{est:.0f}")
                        break
                    log.warning("%s: drain test: poll failed (%d/%d blind) — "
                                "retrying", codename, blind,
                                _DRAIN_MAX_BLIND_POLLS)
                    continue
                blind = 0

                now = time.time()
                task["readings"].append({"ts": now, "pct": new_pct})
                task["last_ts"]  = now
                task["last_pct"] = new_pct

                elapsed_h = (now - task["start_ts"]) / 3600
                if elapsed_h > 0:
                    task["drain_rate"] = (task["start_pct"] - new_pct) / elapsed_h
                task_store.persist("drain", slot, loc, port, task)
                event_log.log(task.get("serial"), codename, "drain_reading",
                           pct=new_pct, rate=task.get("drain_rate"))
                log.info("%s: drain test: %d%% (%.2f%%/h)", codename,
                         new_pct, task["drain_rate"] or 0)

                if new_pct <= _DRAIN_FLOOR_PCT:
                    log.info("%s: drain test: reached floor (%d%%) — done", codename, _DRAIN_FLOOR_PCT)
                    break

        except Exception as exc:
            log.warning("%s: drain test failed: %s", codename, exc)
        finally:
            task["done"]    = True
            task["stopped"] = stop_event.is_set()
            _drain_stop.pop(slot, None)
            task_store.unpersist("drain", slot)
            # The closing reading for a no-poll window, taken BEFORE any of
            # the power decisions below. _end_port shuts the watch down, so a
            # read placed after it would find a powered-off watch and the
            # window would end with no second point at all — the one number
            # the whole run exists to produce.
            #
            # A FRESH event, not stop_event: by now the caller's stop is set,
            # and the read aborts on it, so the closing read would never
            # complete on the ordinary "user stopped the window" path.
            if task.get("no_poll") and not task.get("blind_abort"):
                end_pct = _adb_read_battery(loc, port, task.get("serial"),
                                            charge_cfg, threading.Event())
                if end_pct is not None:
                    now = time.time()
                    task["last_ts"], task["last_pct"] = now, end_pct
                    task.setdefault("readings", []).append(
                        {"ts": now, "pct": end_pct})
                    span_h = (now - task.get("start_ts", now)) / 3600
                    if span_h > 0 and task.get("start_pct") is not None:
                        task["drain_rate"] = (task["start_pct"] - end_pct) / span_h
                    log.info("%s: no-poll window closed at %d%% (from %s%% "
                             "over %.2fh)", codename, end_pct,
                             task.get("start_pct"), span_h)
                else:
                    log.warning("%s: could not read the closing battery for "
                                "the no-poll window", codename)

            # Optionally charge back into the healthy band before powering off,
            # so a completed test doesn't leave the watch stored near the floor.
            # Only when it ran to completion (a user stop leaves it as-is).
            serial = task.get("serial")
            if task.get("blind_abort"):
                # The watch went unreadable while discharging. Leave the port
                # powered so the cell recovers, and skip the usual end-of-test
                # power-off — that would strand an already-low watch off charge,
                # which is the deep-discharge path this guard exists to prevent.
                log.warning("%s: leaving port powered after blind drain abort",
                            codename)
                try:
                    uhubctl_set_power(loc, port, True)
                except RuntimeError as e:
                    log.warning("%s: could not restore power after blind "
                                "drain abort: %s", codename, e)
            else:
                if (charge_cfg.drain_rest_recharge and serial
                        and not stop_event.is_set()):
                    log.info("%s: recharging to rest band (%d%%) after drain",
                             codename, charge_cfg.low_threshold)
                    _ensure_port_powered(codename, loc, port)
                    if wait_serial_online(serial, 5, 4):
                        charge_to_target(codename, serial, charge_cfg, loc, port,
                                         target=charge_cfg.low_threshold)
                # Return the watch to rest: shut it down instead of leaving it on.
                _end_port(loc, port, serial, charge_cfg, "drain ended")
            _save_drain_results(task, slot, codename)




def _resume_persisted_tasks() -> None:
    """On web startup, re-spawn workers for any op that was running when the
    service last stopped, so charge/drain/workbench survive restarts."""
    cfg = load_config()
    hub_locs = {hub["location"] for hub in cfg.get("hubs", [])}
    kinds = {op.kind: op for op in (ChargeOp, DrainOp, WorkbenchOp)}
    resumed = 0
    for p in task_store.load_all():
        kind = p.get("kind"); slot = p.get("slot")
        loc = p.get("loc"); port = p.get("port"); task = p.get("task") or {}
        if kind not in kinds or not slot:
            task_store.unpersist(kind or "?", slot or "?")
            continue
        if task.get("done") or loc not in hub_locs:
            # already finished, or its hub is gone (config changed) — drop it.
            if loc not in hub_locs:
                log.warning("resume: hub %s missing, dropping %s task %s",
                            loc, kind, slot)
            task_store.unpersist(kind, slot)
            continue
        op_cls = kinds[kind]
        task["done"] = False
        op_cls.tasks[slot] = task
        op_cls.stops[slot] = threading.Event()
        threading.Thread(target=op_cls(slot, loc, port, cfg).run,
                         daemon=True).start()
        resumed += 1
        log.info("resumed %s op on %s:%s", kind, loc, port)
    if resumed:
        log.info("resumed %d operation(s) from previous run", resumed)


class AmbiguousFlashTarget(Exception):
    """More than one watch of this codename is present and none was named."""


def _resolve_flash_target(cfg: dict, codename: str
                          ) -> "tuple[str | None, int | None, str | None]":
    """(loc, port, serial) for `flash <codename>`, by the unit actually there.

    The serial is the only unambiguous handle a watch has, and the flash path
    was not using it: it asked find_port_for_codename() for the FIRST seat
    carrying that name. With three belugas on this rig that picked a shelved
    one, and the flash would have powered it on and written to it while the
    watch the operator had just put into fastboot sat untouched (moWerk,
    2026-11-16, caught by a dry run).

    So presence decides. A device in fastboot or on adb whose serial maps to
    this codename IS the target, and its seat is looked up from the serial
    rather than the other way round.

    With several present and none named, this REFUSES. Flashing is not
    reversible and "pick one" is not a safe answer to "which of these did you
    mean"; the caller surfaces the serials so the operator can say.

    With none present, it falls back to the codename seat lookup, which is
    what `flash all` needs: there the watch is powered on by a-d-b and cannot
    be seen yet. Even then the seat's recorded serial is carried, so the unit
    is pinned for the rest of the run.
    """
    by_serial = (cfg.get("serials") or {})
    present = set(fastboot._fastboot_devices()) | set(adb_devices())
    mine = sorted(s for s in present if by_serial.get(s) == codename)

    if len(mine) > 1:
        raise AmbiguousFlashTarget(
            f"{codename}: {len(mine)} are connected ({', '.join(mine)}) — "
            f"name the one you mean by its serial or flash it from its row")
    if mine:
        serial = mine[0]
        seat = loc_port_for_serial(cfg, serial)
        loc, port = seat if seat else (None, None)
        log.info("%s: targeting %s%s", codename, serial,
                 f" on {loc}:{port}" if loc else " (no hub seat)")
        return loc, port, serial

    loc, port = find_port_for_codename(cfg, codename)
    serial = find_serial_for_loc_port(cfg, loc, port) if loc else None
    return loc, port, serial


def _flash_one_watch(
    codename: str,
    cfg: dict,
    flash_cfg: "FlashConfig",
    dry_run: bool = False,
    local_dir: "Path | None" = None,
    force_dl: bool = False,
    channel: "str | None" = None,
    target: "tuple[str, int, str | None] | None" = None,
) -> str:
    """
    Flash one watch end-to-end. Progress is reported via log.*; returns "ok"
    or a short error string. Used by both cmd_flash_all and the web UI SSE handler.

    target = (loc, port, serial): flash exactly this port/unit — the web path,
    which knows the slot the user clicked. Without it, derive the port from the
    codename (fine when the codename is unique, e.g. the CLI flash-all path);
    with two same-codename watches that derivation can pick the wrong one.
    """
    if target is not None:
        loc, port, want_serial = target
    else:
        try:
            loc, port, want_serial = _resolve_flash_target(cfg, codename)
        except AmbiguousFlashTarget as e:
            log.error("%s", e)
            return str(e)
    # A watch does not need a hub seat to be flashed. Without one there is no
    # VBUS to switch, so the power steps are skipped and the watch simply has
    # to be present already — which is precisely the NO-HUB user's situation,
    # and a named 1.0 goal: someone with no smart hub plugs a watch into a
    # laptop port. It is also the only way to flash a watch that enumerates
    # solely on a direct port, as the ASUS units on this rig do.
    can_power = loc is not None and is_port_smart(cfg, codename) is not False
    if loc is None:
        log.info("%s: no hub seat — flashing it where it is (no power control)",
                 codename)
    elif not can_power:
        log.info("%s: port cannot switch power — flashing it where it is",
                 codename)

    dl_dir = Path(flash_cfg.download_dir)
    nightly_url = flash_cfg.nightly_url
    # A release channel (e.g. "2.1") is the nightly URL with its last path
    # segment swapped, cached in its own subdir so it never collides with the
    # nightly's identically-named images.
    if channel:
        nightly_url = nightly_url.rsplit("/", 1)[0] + "/" + channel
        dl_dir = dl_dir / channel

    if local_dir:
        # Same rule as the download path: the files are named for the MACHINE
        # the images are published under, which is not the codename for a
        # watch that rides a sibling's image (rover -> rubyfish).
        from .variants import image_name
        image = image_name(codename)
        boot_file = local_dir / f"asteroid-{image}-boot.img"
        img_file  = local_dir / f"asteroid-image-{image}.rootfs.ext4"
        missing = [f for f in (boot_file, img_file) if not f.exists()]
        if missing:
            log.error("%s: not found in --local: %s", codename, ", ".join(f.name for f in missing))
            return "local images not found"
        log.info("%s: using local images from %s", codename, local_dir)
    else:
        try:
            boot_file, img_file = _download_nightly(codename, dl_dir, nightly_url, force=force_dl)
        except Exception as e:
            log.error("%s: download failed: %s", codename, e)
            return "download failed"

    if can_power:
        log.info("%s: powering on port %s:%d", codename, loc, port)
        if not dry_run:
            uhubctl_set_power(loc, port, True)

    # Already in the bootloader? Then there is nothing to boot and nothing to
    # reboot. Checking first also fixes a real trap: _wait_for_fastboot waits
    # for a serial that is NEW since the snapshot, so a watch that was already
    # sitting in fastboot could never satisfy it and the flash timed out with
    # the device right there.
    fb_serial = None
    if not dry_run:
        fb_serial = fastboot_serial_for_codename(codename, want_serial)
        if fb_serial:
            log.info("%s: already in fastboot (%s) — no reboot needed",
                     codename, fb_serial)

    if fb_serial is None:
        serial = None
        if not dry_run:
            serial = wait_for_adb(codename, cfg, charge_config(cfg), serial=want_serial)
            if serial is None:
                if _detect_rndis():
                    log.info("%s: came up in SSH/developer mode — switching to ADB",
                             codename)
                    _switch_ssh_to_adb()
                    serial = wait_for_adb(codename, cfg, charge_config(cfg), serial=want_serial)
                if serial is None:
                    log.error("%s: ADB not available — skipping", codename)
                    if can_power:
                        uhubctl_set_power(loc, port, False)
                    return "ADB unavailable"

        log.info("%s: rebooting to bootloader…", codename)
        before_fb = set(_fastboot_devices().keys())
        if not dry_run:
            _run(f"adb -s {serial} reboot bootloader", check=False)
            fb_serial = _wait_for_fastboot(before_fb, timeout=30)
            if fb_serial is None:
                log.error("%s: no fastboot device appeared — skipping", codename)
                return "fastboot timeout"
            log.info("%s: fastboot device ready (%s)", codename, fb_serial)

    try:
        _flash_watch(boot_file, img_file, fb_serial, dry_run=dry_run)
    except RuntimeError as e:
        log.error("%s: flash failed: %s", codename, e)
        return "flash failed"

    if not dry_run:
        _clear_ssh_known_hosts()

    log.info("%s: done — watch is rebooting into AsteroidOS", codename)
    return "ok"


