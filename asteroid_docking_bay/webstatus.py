# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: 2026 Timo Könnecke (moWerk) <mo@mowerk.net>
# SPDX-FileCopyrightText: 2023 Ed Beroset <beroset@ieee.org>
"""Builder for the /api/status document + live soft-remap of moved watches."""

from __future__ import annotations

import threading
import time

from .util import onboarding_active
from .util import log, _run
from .flap import flaps
from . import oplock
from . import wanze as wanze_mod
from .adb import (_adb_state, _resolve_conn_state, adb_devices, adb_shell,
                  battery_and_screen, get_watch_codename, is_a_codename,
                  is_a_serial)
from .boottime import measure_boot
from .config import (_config_lock, charge_config, find_codename_for_serial,
                     find_serial_for_loc_port,
                     hub_name_entry_for, load_config, loc_port_for_serial,
                     orbit_members,
                     record_exact_codename, save_config, ssh_ip_for_serial,
                     orbit_member_for,
                     usb_mode_preference)
from . import orbit
from .usb import (_parse_hub_port_path, _port_device_present, _sysfs_hub_scan,
                  port_device_info,
                  _sysfs_path_to_serial_map, _sysfs_usb_mode, adb_usb_paths,
                  gadget_composition,
                  watch_devices_on_bus,
                  count_recovery_cycle, recovery_cycle_lock, uhubctl_cycle,
                  uhubctl_list)
from .fastboot import (_detect_rndis, _fastboot_getvar_product,
                       _fastboot_list, ssh_reach_ip)
from .transport import SshTransport

# What a device offering no adb told us about itself over ssh, keyed by its
# USB serial: {"os", "codename", "ip", "ts"}.
#
# STICKY, which is the whole point. The identity was recomputed every refresh
# and shown only if THAT refresh's probe answered, so a single missed probe
# dropped the row back to a bare USB serial and a link type: it flipped
# between its codename and `rndis` several times a minute on the rig
# (moWerk). A device does not stop being a Jolla phone because one TCP
# connect timed out.
#
# A failure is cached too, with a timestamp, so an unidentifiable device is
# re-probed occasionally rather than on every render. Probing in the status
# path is the cost that made the rig's 4.25s render.
_ssh_ident: dict = {}
_SSH_IDENT_RETRY = 60.0
from .events import _latest_drain_summaries
from .lastseen import last_seen
from .registry import registry
from .variants import exact_codename
from .tasks import (_charge_tasks, _drain_tasks, _flash_tasks, _remap_tasks,
                    task_active,
                    _workbench_tasks)
from .watchctl import (GEOMETRY_PROBE_VERSION, Watch, _watch_build,
                       _watch_os, _watch_os_for, detect_watch_os)


# Serials ADB couldn't identify YET — retried, never skipped forever. A watch
# that fluffs identification once (get_watch_codename returns None during the
# flaky-bus / just-booting window) must not become permanently invisible: re-probe
# after a short delay so it auto-onboards the moment it can be read. Keyed by the
# last failed-identify time.
_soft_remap_unknown: dict[str, float] = {}
_SOFT_REMAP_RETRY_S = 20
# Serialize ADB identification. Probing a whole fresh fleet at once (24 watches
# → 24 `adb shell` codename reads in one pass) floods and crashes the adb server.
# Identify at most this many NEW watches per status pass; the rest come on the
# next pass. Known watches (already in `serials`) map with no adb call.
_SOFT_REMAP_IDENTIFY_PER_PASS = 1

# slot → first time the port was seen powered+connected but not enumerating.
# That combination persisting is the signature of a flat/bootlooping watch
# (or a bad cable): the hub sees the device chirp, but enumeration never
# completes — the kernel logs -110/-62 errors while the UI showed nothing.
_enum_stuck_since: dict[str, float] = {}
_ENUM_STUCK_GRACE_SEC = 60  # normal boots enumerate well within this


def _is_shelved(ls: dict) -> bool:
    """Whether a LastSeen entry claims the watch is safely off RIGHT NOW.

    The comparison is the whole point: safe_off_ts must be at or after the last
    live sighting. A bare truthiness check would let a marker from an earlier
    shelve stand for a watch that has been up since — which would silence a
    real draining warning with a week-old fact. One definition, used by both
    _lifecycle's "down" claim and the fastboot warning, so the pill and the
    warning can never contradict each other on the same row.
    """
    so = ls.get("safe_off_ts") or 0
    return bool(so and so >= (ls.get("last_live_ts") or 0))


def _repowered_since_parked(ls: dict, power: "bool | None", dev_present: bool,
                            adb_present: bool, op_owns_slot: bool,
                            now: float) -> bool:
    """Whether a port a-d-b deliberately PARKED is live again without a-d-b
    asking — the volatile-PPPS failure, where a hub re-enumeration restores
    every port's VBUS and boots the shelved watches.

    Keyed on parked_ts, NOT safe_off_ts/_is_shelved: that marker self-clears the
    moment a re-powered watch is seen live on adb (last_live_ts advances past
    it), which is exactly the incident case — so it would report zero. parked_ts
    is cleared only by a deliberate power-on, so it survives the watch booting
    back. "Live again" is any positive evidence the port carries power now:
    the register reads on, a device enumerated on the bus (catches the Asus
    0afe charging-fallback that never reaches adb, and a register desynced to
    off), or the watch answered adb. Suppressed while an op owns the slot (it
    powers the port on purpose) and for REPOWER_GRACE after the park, so a fresh
    cut's lagging power cache does not flicker a false positive."""
    parked = ls.get("parked_ts") or 0
    if not parked or op_owns_slot or now - parked <= REPOWER_GRACE:
        return False
    return bool(power or dev_present or adb_present)


def _declarable_off(serial, power, adb_state, op_owns_slot: bool,
                    shelved: bool, worn: bool) -> bool:
    """Whether a-d-b has NO way to know this watch's real power state, so the
    only thing that can settle it is mo telling us.

    The port is off, so there is nothing left to read; nothing is talking on
    any transport; and no op owns the slot, so the off-state was not something
    we did deliberately. However the watch got there — a fastboot menu
    poweroff, a button-held halt, a pulled cradle, a battery that went flat —
    the host cannot see it, and a-d-b's honest position is "no claim".

    Excluded: a watch already marked shelved (nothing to correct) and a WORN
    watch (it is on a wrist and running, so declaring it off would be a lie).

    This is the offer behind the connection column's manual override; the
    caller turns it into a clickable badge.
    """
    return bool(serial and not power and adb_state is None
                and not op_owns_slot and not shelved and not worn)


def _fb_draining(serial, power, adb_state, op_owns_slot: bool,
                 last_conn_state, shelved: bool = False,
                 worn: bool = False) -> bool:
    """Whether this port's watch is running flat in the bootloader, unseen.

    Cutting VBUS does NOT stop a watch in fastboot — LK keeps running on
    battery, invisible to the host, until the pack is flat. That is how
    sturgeon reached 0%. With the port off there is nothing left to read, so
    the only evidence is the state the watch vanished IN.

    Every clause earns its place: no serial means no watch to warn about;
    `power` means the port is live so it is not invisible; an adb_state means
    it is still talking; and an op owning the slot cuts power deliberately (a
    drain test), which must not read as an accident.

    A standalone function because inlining it left the whole condition
    untestable — the test that named this failure only checked a LastSeen
    round-trip and would have passed with any clause inverted.

    `shelved` is what mo's manual override sets: once he has told us the watch
    is safely off, this warning is answered and must stop. It is the SAME
    predicate _lifecycle uses (safe_off_ts >= last_live_ts), not a bare
    truthiness check — a stale marker from an earlier shelve must not silence
    a real draining watch that has been live since.

    Expressed on top of _declarable_off because it is exactly that state plus
    one fact: the watch was last seen in the bootloader. Sharing the base
    keeps the two from drifting apart.
    """
    return (_declarable_off(serial, power, adb_state, op_owns_slot,
                            shelved, worn)
            and last_conn_state == "fastboot")


def _enum_stuck(slot: str, power, adb_state, present: bool, now: float) -> bool:
    """Whether a mapped, powered port has failed to enumerate a watch.

    Every port in the status loop is config-mapped, so a watch is EXPECTED
    here. If the port is powered but has no adb link and no enumerated device
    node — after a boot grace — the docked watch never came up: flat-battery
    bootloop, bad contact, or removed.

    The old inline guard also required a `connect` bit, but on the sysfs rig
    `connect` was derived from the very device-node existence checked here
    (`connect == present`), so `connect and not present` was always False and
    this never fired — a docked-but-stuck watch instead read as "no link / no
    watch docked", the inverse of the truth (audit A1, 2026-07-24)."""
    if power and adb_state is None and not present:
        _enum_stuck_since.setdefault(slot, now)
    else:
        _enum_stuck_since.pop(slot, None)
    return (slot in _enum_stuck_since
            and now - _enum_stuck_since[slot] > _ENUM_STUCK_GRACE_SEC)

# Fake-power self-heal (opt-in): a mapped port that reports power but never
# enumerates a connection is the stale-node wedge. Track how long it's been
# wedged and when we last auto-cycled it, so recovery fires once per episode.
_fake_power_since: dict[str, float] = {}
_fake_power_cycled: dict[str, float] = {}
_fake_power_cycles: dict[str, int] = {}   # cycles this episode, to stop futile ones
_FAKE_POWER_GRACE_SEC = 60
_FAKE_POWER_BACKOFF_SEC = 300
_FAKE_POWER_MAX_CYCLES = 2   # a register cycle can't fix a physical button cut


def _recovery_cycle(loc: str, port: int, reason: str = "unspecified") -> None:
    """One automatic recovery power-cycle, serialized against every other one.

    Holds the shared recovery_cycle_lock for the whole off→on so no two
    automatic cycles overlap — several ports wedging in the same pass would
    otherwise fire uhubctl_cycle simultaneously (inrush brownout + adb crash).
    Calls the module-level uhubctl_cycle so the recovery-path tests that stub it
    keep intercepting the actuation."""
    with recovery_cycle_lock:
        count_recovery_cycle(loc, port, reason)
        uhubctl_cycle(loc, port)


def _maybe_self_heal_fake_power(slot: str, loc: str, port: int,
                                wedged: bool, busy: bool, cfg: dict) -> None:
    """Power-cycle a mapped port stuck powered-but-not-connecting for >60s.
    Opt-in (charge.fake_power_self_heal); once per episode with a backoff; never
    during an active op; never blocks the status path (the cycle runs in a
    daemon thread)."""
    if oplock.held(cfg, find_serial_for_loc_port(cfg, loc, port)):
        # Cutting power to a held watch is worse than the wedge it would fix.
        _fake_power_since.pop(slot, None)
        return
    if not wedged or busy or not charge_config(cfg).fake_power_self_heal:
        _fake_power_since.pop(slot, None)
        _fake_power_cycles.pop(slot, None)   # episode over — reset the count
        return
    now = time.time()
    if now - _fake_power_since.setdefault(slot, now) < _FAKE_POWER_GRACE_SEC:
        return
    if now - _fake_power_cycled.get(slot, 0) < _FAKE_POWER_BACKOFF_SEC:
        return
    _fake_power_cycled[slot] = now
    n = _fake_power_cycles.get(slot, 0) + 1
    _fake_power_cycles[slot] = n
    if n > _FAKE_POWER_MAX_CYCLES:
        # Cycled and still wedged: a sysfs register cycle CANNOT restore VBUS
        # cut by the hub's physical per-port button (LEDs are truth), and it is
        # not a stale node either. Stop actuating and name the physical cause,
        # rather than implying a recovery we can't deliver (audit A3).
        if n == _FAKE_POWER_MAX_CYCLES + 1:   # warn once per episode
            log.warning("%s: still wedged after %d auto-cycles — a register "
                        "cycle can't restore a VBUS cut by the hub's physical "
                        "port button; check the button/LED and cable",
                        slot, _FAKE_POWER_MAX_CYCLES)
        return
    log.info("%s: fake-power wedge (powered, no connect >%ds) — auto-cycling "
             "(best-effort; a register cycle can't fix a physical button cut)",
             slot, _FAKE_POWER_GRACE_SEC)
    threading.Thread(target=_recovery_cycle, args=(loc, port, "fake-power wedge"),
                     daemon=True).start()


# Stray SSH watches: a watch that self-enumerated in developer/SSH mode without
# going through switch_ssh has no allocated IP, so it is on the shared default
# 192.168.2.15 — the address every such watch takes, the source of the conflict.
# Track the last time we acted on one, so an in-flight relocation (a mode
# round-trip spanning several polls) does not re-fire and a failed attempt backs
# off rather than churning.
_STRAY_SSH_IP = "192.168.2.15"
_ssh_align_attempt: dict[str, float] = {}
_SSH_ALIGN_BACKOFF_SEC = 90
# Consecutive failures to REACH a stray, and the serials already power-cycled
# for the current run of them. An unreachable stray is not a slow stray: it has
# no DHCP lease and will not get one without re-enumerating, so the backoff
# alone would retry an impossible probe forever.
_ssh_align_fail: dict[str, int] = {}
_ssh_align_cycled: set[str] = set()
_SSH_ALIGN_FAILS_BEFORE_CYCLE = 2
# Two failures only count as a RUN if they are close together. A cycle exists
# to shake loose a device that just dropped off; for one that has been silent
# for a long time it cannot help, and moWerk ruled on 2026-11-15 that the
# recovery must leave such a device powered and simply report it.
#
# Ten minutes, chosen against the mechanism rather than picked round: the
# aligner's own backoff is 90s, so a device that is genuinely stuck fails
# again on the very next pass and reaches two failures inside three minutes.
# Ten gives generous room for a slow boot while staying far below the hour
# that would make a cycle pointless.
#
# This is also the exact defect behind the 14:03:45 cut on the Pro1-X: its two
# failures were at 01:44:30 and 14:03:45, TWELVE HOURS apart, and the counter
# added them together as though they were consecutive.
_SSH_ALIGN_EPISODE_GAP_SEC = 600
_ssh_align_last_fail: dict[str, float] = {}
# Serials the aligner has decided to leave alone, for whatever reason, and has
# already said so about. Tracked only so the "leaving it alone" line is logged
# once per episode rather than on every backoff for as long as the device stays
# plugged in.
_ssh_align_elsewhere: set[str] = set()


def _maybe_align_usb_mode(serial: "str | None", adb_state: "str | None",
                          cfg: dict) -> None:
    """Correct a stray SSH watch to match the fleet USB-mode preference: under
    "adb" switch it back to the standard mode; under "ssh" relocate it to its
    own IP so several watches can run SSH without colliding on the default.

    Only the stray is ever touched — a watch WITH an allocated IP was switched
    deliberately (switch_ssh allocates), so it is left alone, and a manual
    per-watch SSH switch is never undone. Guarded (per-serial backoff), runs in
    a daemon thread, never blocks the status path."""
    if onboarding_active():
        # Somebody is being walked through setting this rig up. Their watch is
        # not a stray to be corrected; it is the thing they just plugged in.
        return
    if oplock.held(cfg, serial):
        # A long operation owns this watch. Switching its USB mode underneath a
        # running transfer is what produced a 0-byte dump on 2026-08-03.
        return
    if adb_state != "ssh" or not serial:
        if serial:
            _ssh_align_attempt.pop(serial, None)
            _ssh_align_fail.pop(serial, None)
            _ssh_align_elsewhere.discard(serial)
            # Re-arm the one-shot cycle only on POSITIVE recovery. adb_state is
            # None for several seconds during the cycle's own re-enumeration,
            # and clearing the marker on that absence let the watch's own
            # recovery blip re-arm it — a dead SSH stray then cycled every few
            # minutes forever. A watch back on adb ('device') has genuinely
            # recovered; being briefly absent has not. Recovery via SSH is
            # re-armed on its own positive evidence in _check_allocated_ssh_watch
            # and _align_usb_mode_worker.
            if adb_state == "device":
                _ssh_align_cycled.discard(serial)
        return
    now = time.time()
    if now - _ssh_align_attempt.get(serial, 0) < _SSH_ALIGN_BACKOFF_SEC:
        return
    _ssh_align_attempt[serial] = now

    # a-d-b already knows this device's address, without asking it. A device in
    # developer mode runs the DHCP server on its own link, so the address the
    # host was leased FROM is the device, exactly — learned at link-up with
    # nothing sent. Reading it is passive, which is what makes it safe here:
    # everything below this point either rewrites the device's USB mode or cuts
    # its power, and it runs unattended against devices mid-measurement.
    #
    # Without this, the stray path GUESSES _STRAY_SSH_IP. A device living at
    # any other address can then never answer, so every probe fails by
    # construction, and that failure is read as "no DHCP lease" and escalated
    # to a power cycle. On 2026-10-31 that cut VBUS on a SailfishOS phone at
    # 192.168.2.19 during another session's test: SailfishOS assigns its own
    # USB address, a-d-b never allocated it, so the phone was a permanent
    # "stray" that was never stray — and unreachable-at-our-guess was taken as
    # proof of the one condition a power cycle fixes.
    #
    # The polarity is deliberate. Suppress only on POSITIVE evidence of a
    # DIFFERENT address; do not require positive evidence of an expected one. A
    # watch that cold-booted into developer mode and got no lease yields no
    # peer address at all, falls through, and keeps the one-shot cycle recovery
    # it genuinely needs (dory/sturgeon). Requiring proof instead would regress
    # that case on any device a-d-b has no record for.
    from .fastboot import usb_net_link_for, usb_net_peers
    link = usb_net_link_for(serial)

    # A CDC-NCM gadget must never be mode-switched, and this function exists to
    # mode-switch things. a-d-b has known that since the configfs watches
    # arrived -- these kernels carry no rndis, so the switch lands in a
    # charging-only fallback; it is destructive, not merely pointless -- but
    # the rule was only ever stated in the UI and enforced in the operations a
    # person triggers. The automatic path never learned it.
    #
    # It bites harder here than a bad switch would. These watches run adb and
    # ncm on ONE gadget, so rndis_links() lists them (it globs any USB
    # interface exposing a net device) and a port whose adb has dropped reads
    # as SSH mode. They also have no IPv4 address at either end -- ssh reaches
    # them at an IPv6 link-local -- so the peer check below finds nothing,
    # reads "no DHCP lease", and escalates to cutting the port's power. sol
    # measured exactly that shape on 2026-10-31: ncm gadget, zero IPv4 peers,
    # and the porting session fighting unexplained VBUS behaviour on it.
    #
    # Keyed on the gadget's own interface descriptors, which is a passive sysfs
    # read and true regardless of addressing, rather than on an address that
    # these watches do not have.
    if link and gadget_composition(link["usb_path"]).get("ncm"):
        if serial not in _ssh_align_elsewhere:
            _ssh_align_elsewhere.add(serial)
            log.info("%s: CDC-NCM gadget — its USB mode must not be switched, "
                     "leaving its mode and its power alone", serial)
        return

    if link:
        # Bounded runner: _run defaults to no timeout and this is on the poll
        # path, where a wedged nmcli would stall every row, not just this one.
        peers = usb_net_peers(link["iface"],
                              run=lambda cmd, check=False: _run(cmd, check=False,
                                                                timeout=5))
        if peers and _STRAY_SSH_IP not in peers:
            if serial not in _ssh_align_elsewhere:
                _ssh_align_elsewhere.add(serial)
                log.info("%s: in SSH mode at %s, not the default %s — not a "
                         "stray, leaving its mode and its power alone",
                         serial, peers[0], _STRAY_SSH_IP)
            return
    _ssh_align_elsewhere.discard(serial)

    allocated = ssh_ip_for_serial(cfg, serial)
    if allocated:
        # A watch that was switched deliberately keeps its mode — but having an
        # allocation is not proof it can be reached AT that allocation. Treating
        # the two as the same thing is what left nemo 604KPMZ003491 sitting
        # unreachable with a perfectly good address on 2026-08-03: it had no
        # DHCP lease, every op timed out, and the recovery below never ran
        # because the early return fired first. Probe, off the poll path.
        threading.Thread(target=_check_allocated_ssh_watch,
                         args=(serial, allocated), daemon=True).start()
        return
    pref = usb_mode_preference(cfg)
    log.info("%s: stray SSH watch on the default IP — aligning to '%s'",
             serial, pref)
    threading.Thread(target=_align_usb_mode_worker, args=(serial, pref),
                     daemon=True).start()


def _check_allocated_ssh_watch(serial: str, ip: str) -> None:
    """A watch with its own SSH address should answer there. When it does not
    it is in exactly the dead state a stray is in — no lease, no route, no
    command can reach it — and it needs the same single power cycle. Its mode
    is never changed: the switch was deliberate and stays honoured."""
    if _detect_rndis(ip):
        _ssh_align_fail.pop(serial, None)
        _ssh_align_cycled.discard(serial)
        return
    log.warning("%s: does not answer at its own SSH address %s — "
                "allocated but unreachable", serial, ip)
    _recover_unreachable_ssh_watch(serial)


def _align_usb_mode_worker(serial: str, pref: str) -> None:
    """The mode round-trip, off the poll path. Reuses the two proven ops: get
    the stray off the shared IP onto adb, and under an SSH preference hand it a
    unique IP via the adb-side switch_ssh (the IP cannot change under a live SSH
    session, so it must be set while on adb, then applied on the switch back)."""
    from .fastboot import _switch_ssh_to_adb
    res = _switch_ssh_to_adb(_STRAY_SSH_IP)
    if not res.get("ok"):
        log.warning("%s: could not reach the stray SSH watch to align it: %s",
                    serial, res.get("error"))
        _recover_unreachable_ssh_watch(serial)
        return
    _ssh_align_fail.pop(serial, None)
    _ssh_align_cycled.discard(serial)
    if pref == "adb":
        return   # back on the standard mode — done
    finish_ssh_relocation(serial)


def finish_ssh_relocation(serial: str) -> None:
    """Second half of the stray round-trip: once the watch is back on adb, give
    it its own SSH address and send it back out.

    Shared with ops._maybe_realign_stray_ssh. Two code paths act on strays —
    that one peels by route-winner scan, this module's aligner picks the serial
    off the poll — and only the aligner used to carry this step. Since the
    peeler is the path that can actually reach a shadowed watch, an "ssh" fleet
    preference was routinely left unhonoured: the watch landed on adb and
    stopped there. One completion step, called by whichever path acted."""
    for _ in range(20):
        time.sleep(1)
        if serial in adb_devices():
            break
    else:
        log.warning("%s: did not reappear on adb to receive its SSH IP", serial)
        return
    from . import rpcops   # local: rpcops imports this module
    out = rpcops.DISPATCH._data["watch.switch_ssh"]({"serial": serial})
    if not out.get("ok"):
        log.warning("%s: SSH IP relocation failed: %s", serial, out.get("error"))


def _recover_unreachable_ssh_watch(serial: str) -> None:
    """Power-cycle an SSH watch that cannot be reached — ONCE.

    Retrying the probe cannot work: a watch that cold-booted into developer
    mode gets no DHCP lease until it re-enumerates, so the same probe fails
    identically on every backoff, forever. a-d-b already owns the right
    recovery for exactly this shape — adb's "not enumerating → power-cycling
    once" — including its safety check, so this applies that rather than
    inventing a second mechanism.

    One cycle per run of failures: if the cycle does not help, something else
    is wrong and churning the bus will not find it."""
    if serial in _ssh_align_cycled:
        return
    now = time.time()
    # A run of failures has to be CONTIGUOUS. Failures far apart are separate
    # episodes, and adding them together is how a device that dropped out
    # overnight gets its power cycled the next afternoon on the strength of a
    # failure from twelve hours earlier.
    last = _ssh_align_last_fail.get(serial)
    fails = 1 if last is None or now - last > _SSH_ALIGN_EPISODE_GAP_SEC \
        else _ssh_align_fail.get(serial, 0) + 1
    _ssh_align_fail[serial] = fails
    _ssh_align_last_fail[serial] = now
    if fails < _SSH_ALIGN_FAILS_BEFORE_CYCLE:
        if last is not None and now - last > _SSH_ALIGN_EPISODE_GAP_SEC:
            log.info("%s: unreachable, and last seen failing %.0f min ago — "
                     "treating this as a new episode rather than cycling its "
                     "port on a stale count; leaving it powered",
                     serial, (now - last) / 60)
        return
    seat = loc_port_for_serial(load_config(), serial)
    if seat is None:
        log.warning("%s: unreachable stray is not bound to a port — not "
                    "guessing which one to cycle", serial)
        return
    loc, port = seat
    from .usb import _sysfs_serial_at
    here = _sysfs_serial_at(loc, port)
    if here and here != serial:
        # Same guard as adb's recovery (audit A4): the watch may have moved,
        # and cycling would bounce whoever is sitting there now.
        log.warning("%s: not power-cycling %s:%s to recover it — a different "
                    "watch (%s) is seated there now", serial, loc, port, here)
        return
    log.info("%s: SSH watch unreachable after %d attempts — power-cycling "
             "%s:%s once so it re-enumerates and can take a lease",
             serial, fails, loc, port)
    _ssh_align_cycled.add(serial)
    _recovery_cycle(loc, port, "ssh unreachable")


def _soft_remap(cfg: dict, online_by_path: dict[str, str]) -> "dict | None":
    """
    Follow physical relocations of ADB-online watches.

    sysfs tells us each online watch's real hub port; when that disagrees
    with the config mapping, the watch was demonstrably moved — update the
    mapping. Only booted, ADB-online watches can be followed; relocating a
    powered-off watch still needs a manual Refresh on the new port.

    Also maintains hub["port_serials"] ({port: serial}), so two units of the
    same codename stay distinguishable. The old seat is cleared only on
    positive evidence: an exact serial binding, or an unambiguous single
    codename match — with duplicate codenames and no serial bindings the old
    mapping is left alone rather than guessed at.

    Returns the updated config, or None if nothing changed.
    """
    hub_locs = {hub["location"] for hub in cfg.get("hubs", [])}
    now = time.time()
    moves: list[tuple[str, str, str]] = []
    for path, serial in online_by_path.items():
        # A watch mid-port can enumerate with gibberish where its serial should
        # be. Binding a port to one is worse than not mapping it: every
        # serial-keyed command then targets a device that does not exist, and
        # the row looks correctly mapped while doing so (2026-08-15, a port
        # bound to `systempart=/dev/mapper/system`). Unidentifiable is a state
        # a-d-b can show honestly; misidentified is not.
        if not is_a_serial(serial):
            log.warning("ignoring %s: %r is not a usable serial", path, serial)
            continue
        parsed = _parse_hub_port_path(path)
        recent_unknown = now - _soft_remap_unknown.get(serial, 0) < _SOFT_REMAP_RETRY_S
        if parsed is None or parsed[0] not in hub_locs or recent_unknown:
            continue
        loc, port = parsed
        hub = next(hub for hub in cfg["hubs"] if hub["location"] == loc)
        port_str = str(port)
        codename = cfg.get("serials", {}).get(serial)
        # A stored NON-ANSWER is not a correct mapping. "(none)" is truthy, so a
        # watch identified before its hostname was set stayed frozen under that
        # name forever: this check called the mapping correct and skipped the
        # port before it could ever be re-read. Let it through to be resolved
        # again — it costs one adb read, rate-limited like any other identify.
        if (codename is not None and is_a_codename(codename)
                and hub.get("ports", {}).get(port_str) == codename
                and hub.get("port_serials", {}).get(port_str) == serial):
            continue  # mapping already correct
        moves.append((loc, port_str, serial))
    if not moves:
        return None

    with _config_lock:
        cfg = load_config()
        changed = False
        identified = 0
        for loc, port_str, serial in moves:
            codename = cfg.get("serials", {}).get(serial)
            if not is_a_codename(codename):
                if identified >= _SOFT_REMAP_IDENTIFY_PER_PASS:
                    continue                        # serialize: defer to next pass
                codename = get_watch_codename(serial)
                identified += 1
            if not is_a_codename(codename):
                _soft_remap_unknown[serial] = now   # retry in _SOFT_REMAP_RETRY_S
                continue
            _soft_remap_unknown.pop(serial, None)   # identified → clear any skip
            hub = next((hub for hub in cfg.get("hubs", [])
                        if hub["location"] == loc), None)
            if hub is None:
                continue
            ports        = hub.setdefault("ports", {})
            port_serials = hub.setdefault("port_serials", {})
            if (ports.get(port_str) == codename
                    and port_serials.get(port_str) == serial):
                continue  # already correct after reload

            # Clear the watch's previous seat — exact serial binding first,
            # otherwise a single unambiguous codename match.
            old_seats = [(other_hub, k) for other_hub in cfg["hubs"]
                         for k, s in other_hub.get("port_serials", {}).items()
                         if s == serial
                         and not (other_hub["location"] == loc and k == port_str)]
            if not old_seats:
                named = [(other_hub, k) for other_hub in cfg["hubs"]
                         for k, cn in other_hub.get("ports", {}).items()
                         if cn.lower() == codename.lower()
                         and not (other_hub["location"] == loc and k == port_str)
                         and other_hub.get("port_serials", {}).get(k) is None]
                if len(named) == 1:
                    old_seats = named
            for other_hub, k in old_seats:
                old = other_hub.get("ports", {}).pop(k, None)
                other_hub.get("port_serials", {}).pop(k, None)
                log.info("soft-remap: cleared %s:p%s (was %s)",
                         other_hub["location"], k, old)

            prev = ports.get(port_str)
            ports[port_str] = codename
            port_serials[port_str] = serial
            cfg.setdefault("serials", {})[serial] = codename
            changed = True
            # Onboarding a watch to a port MUST also write it to the fleet log —
            # otherwise the registry stays empty (mapped-to-a-port but never
            # "in the fleet"). Cheap: registry.note only logs on a real change.
            registry.note(serial, source="soft-remap", codename=codename,
                          battery=(last_seen.get(serial) or {}).get("battery"))
            log.info("soft-remap: %s (%s) now at %s:p%s%s",
                     codename, serial, loc, port_str,
                     f" (replacing {prev})" if prev and prev != codename else "")
        if changed:
            try:
                save_config(cfg)
            except OSError as exc:
                # Same reasoning as _persist_exact_codenames: the remap is
                # re-derived from live sysfs every pass, so losing the write
                # costs one pass of persistence, while raising costs the whole
                # fleet view.
                log.warning("soft-remap could not be persisted: %s", exc)
                return None
            return cfg
    return None


# A healthy watch enumerates within ~40s of a boot (30-40s observed), so a
# port powered with a boot we triggered but still no watch is "booting up"
# below the window and a hedged "boot failed?" above it — up to a cap, after
# which we stop claiming anything and let the plain connection state show.
BOOT_WINDOW = 45.0
BOOT_FAIL_CAP = 300.0
# Grace after a deliberate shelve before a still-powered reading counts as
# an unexpected re-power (uhubctl's power cache lags a fresh VBUS cut).
REPOWER_GRACE = 60.0


def _boot_state(ls: dict, power: "bool | None") -> "str | None":
    """The in-flight state after a (re)power we triggered. Distinguishes a real
    boot from a mere re-enumeration:

    - A gracefully-shelved watch (safe_off marker) we power on is OFF, so it
      actually boots: "booting" in the window, then "bootfail" past it (a
      question, since it can equally be a watch that never enumerates).
    - A watch that was just RUNNING when its VBUS was cut keeps running on
      battery; restoring power only makes it re-enumerate on the bus, not
      reboot. That reads "reconnecting" for the window, then no claim.

    Only meaningful with the port powered; a real adb sighting bumps
    last_live_ts past booting_since and ends it with no explicit clear."""
    if not power:
        return None
    bs = ls.get("booting_since") or 0
    llt = ls.get("last_live_ts") or 0
    if not bs or llt >= bs:
        return None
    so = ls.get("safe_off_ts") or 0
    # A reboot we COMMANDED is a real boot however the power history reads.
    # Inferring coldness from safe_off alone was right for a bare power-on but
    # wrong for an explicit reboot of a running watch: that showed
    # "reconnecting" when the watch was genuinely booting (moWerk).
    cold = bool(ls.get("booting_commanded")) or bool(so and so >= llt)
    dt = time.time() - bs
    if dt < BOOT_WINDOW:
        return "booting" if cold else "reconnecting"
    if cold and dt < BOOT_FAIL_CAP:
        return "bootfail"
    return None


def _lifecycle(serial: "str | None", present: bool, power: "bool | None") -> "str | None":
    """The power-states we can positively assert, shown in the connection
    column. "down": a confirmed graceful shutdown (safe_off_ts) with the watch
    not seen live since and its port off — safely halted, not draining. A raw
    port cut never stamps safe_off_ts, so its ambiguous off-state stays
    unmarked — absence is "no claim", never "definitely off". "booting"/
    "bootfail": a deliberate (re)boot in progress or overdue (see _boot_state).
    Self-clears: the next time the watch is seen live, last_live_ts advances
    past both markers and this returns None."""
    if not serial:
        return None
    ls = last_seen.get(serial) or {}
    if ls.get("wear"):
        # Wear-held: while docked it is topping off (no pill — the button shows
        # the armed state); once it leaves the bus it is being worn.
        return None if present else "worn"
    if present:
        return None
    boot = _boot_state(ls, power)
    if boot:
        return boot
    # A powered watch that was just in fastboot and has now dropped off the bus
    # is almost certainly booting (mo): a flash or a fastboot reboot takes it off
    # the bus for the boot, and the bare "no link" that showed instead read as a
    # dead watch. Claim "booting" for a bounded window after the last fastboot
    # sighting; past the cap we stop claiming and let the plain state show.
    if power and ls.get("last_conn_state") == "fastboot":
        llt = ls.get("last_live_ts") or 0
        if llt and time.time() - llt < BOOT_FAIL_CAP:
            return "booting"
    if power:
        return None
    return "down" if _is_shelved(ls) else None


def _maybe_measure_boot(serial: "str | None", adb_state: str) -> None:
    """First live sighting after a deliberate (re)power completes the boot an
    op started (booting_since still ahead of last_live_ts): measure it — in a
    thread, off the status path, since the reads cost a few hundred ms. One
    sample per boot: record() advances last_live_ts right after this check
    (status builds are serialized under the webapp lock, so no double-fire),
    and measure_boot itself discards re-enumerations of a watch that was
    running all along (kernel older than T0). Over adb only for now; an SSH
    sighting just skips."""
    if not serial or adb_state != "device":
        return
    ls = last_seen.get(serial) or {}
    t0 = ls.get("booting_since") or 0
    if not t0 or (ls.get("last_live_ts") or 0) >= t0:
        return
    marker = load_config().get("boot_marker_cmd")

    def _bg():
        try:
            # Double-quote the command so a marker PIPELINE runs on the WATCH:
            # adb_shell uses a host-side shell=True, and an unquoted `a | b`
            # would pipe on the host (the battery_and_screen lesson).
            res = measure_boot(serial, t0,
                               lambda c: adb_shell(serial, f'"{c}"'), marker)
            if res:
                registry.note(serial, source="boot-measure", **res)
                log.info("boot measured for %s: %s", serial,
                         ", ".join(f"{k}={v}s" for k, v in sorted(res.items())))
        except Exception as exc:
            log.debug("boot measure %s: %s", serial, exc)

    threading.Thread(target=_bg, daemon=True).start()


def _battery_view(adb_state: "str | None", serial: "str | None",
                  battery: "int | None", screen_forced: bool,
                  watch_os: "str | None") -> "tuple[int | None, float | None]":
    """Record a live reading, or fall back to the last-seen one when offline.

    A watch on ADB has its current values stored (last_live_ts stamped now);
    an offline watch returns the cached (battery, last_live_ts) so the UI can
    show a stale value instead of a blank. The live `battery` contract is left
    untouched — the caller keeps it None when offline and prefers cached only
    for display, so nothing mistakes a cached number for a fresh one."""
    if adb_state in ("device", "ssh"):
        # This sighting may complete a boot the rig triggered — measure it
        # BEFORE record() advances last_live_ts past the booting marker.
        _maybe_measure_boot(serial, adb_state)
        # SSH is a live link too — record its reading so the row shows it fresh
        # and the cache stays current (os is read only over ADB, so it stays
        # None here and record()'s None-filter leaves any prior value intact).
        last_seen.record(serial, battery=battery,
                         screen_forced=screen_forced, os=watch_os)
        return None, None
    cached = last_seen.get(serial) if serial else None
    if not cached:
        return None, None
    return cached.get("battery"), cached.get("last_live_ts")


# A battery reading over SSH costs a LOGIN, and the status build runs every
# two or three seconds. Read per render it becomes a flood: measured on an
# F(x)tec Pro1-X on 2026-11-15, a root login every ~2s for over an hour,
# ~850 journal lines a minute on the device, and the reporting session's lead
# suspect for a journal that stopped mid-rotation under the write load.
#
# A battery percentage does not change on a three-second timescale, so it is
# read on a timer instead. Thirty seconds is still far fresher than the row
# needs and is 10-15x fewer logins.
_ssh_batt_cache: "dict[str, tuple[float, tuple]]" = {}
_SSH_BATT_TTL = 30.0


def _ssh_battery(cfg, serial) -> "tuple[int | None, bool, str | None]":
    """Battery / screen / charge for a watch on SSH, read over its SSH link so
    its row shows a live reading instead of the last ADB one. None when it has
    no assigned SSH IP or isn't reachable there — the caller then falls back to
    the cached value.

    Mirrors only the ASSIGNED-ADDRESS branch of rpcops._reachable_transport,
    not the whole selection. The orbit/WiFi fallback is deliberately absent:
    an orbiting watch is not on a dock port, and its battery reaches the UI
    from last_seen via the warmer instead. Adding that branch here would put a
    network probe on the status path for every SSH watch on every refresh —
    the 4.25s render that _detect_rndis exists to have removed."""
    cached = _ssh_batt_cache.get(serial)
    if cached and time.time() - cached[0] < _SSH_BATT_TTL:
        return cached[1]
    ip = ssh_reach_ip(cfg, serial)
    if not ip:
        return None, False, None
    got = battery_and_screen(serial, shell=SshTransport(ip).shell)
    _ssh_batt_cache[serial] = (time.time(), got)
    return got


def _seat_claim(serial: "str | None", bound_serial: "str | None",
                live_path: "str | None", seat_path: str
                ) -> "tuple[str | None, bool]":
    """What a seat may say about a watch enumerated somewhere else.

    Returns (serial, elsewhere). `elsewhere` means: this seat keeps the
    identity but must report NO connection, because the watch is positively
    enumerated at another path.

    An unbound seat loses the serial outright — no binding means no claim on
    the identity either. A BOUND seat keeps it: the seat is still pike's. What
    it may not do is report pike's connection, because pike is not in it.

    The old code exempted bound seats from the check entirely, reasoning that a
    port binding is the stronger statement. It is stronger about WHOSE seat
    this is; it says nothing about where the watch is now. moWerk moved pike
    from its mapped seat to a direct USB port on 2026-11-20 and the row went on
    flashing pike's adb status on and off — flapping in time with pike's real
    connection at the other port, over a seat that was powered off and empty.

    Pure — see tests.
    """
    if not serial or not live_path or live_path == seat_path:
        return serial, False
    return (serial, True) if bound_serial else (None, False)


def _geometry_view(adb_state: "str | None", serial: "str | None") -> "dict | None":
    """The watch's screen geometry, probed once and cached forever.

    Geometry is static per watch, so probe it lazily — only when the watch is
    live and we've never stored it — and read it back from the cache on every
    later refresh (including while offline, for the screenshot mask). A watch
    never seen live has None until it appears."""
    if not serial:
        return None
    geo = (last_seen.get(serial) or {}).get("geometry")
    # Geometry is static per BUILD, not per watch. Caching it forever was right
    # for a shipped watch and wrong for one under active porting: sol's
    # framebuffer went 384x384 -> 456x456 and its machine.conf gained
    # ROUND = true, while a-d-b kept serving the first probe — so the Control
    # Center showed the old resolution AND masked its screenshots square.
    # The build id comes from the os-release read that already identifies the
    # OS, so this costs no extra device round-trip; it is only known while the
    # watch is online, and an unknown build never forces a re-probe.
    build = _watch_build.get(serial)
    stale_build = bool(build) and geo is not None and geo.get("build_id") != build
    if (geo and geo.get("probe_v", 1) >= GEOMETRY_PROBE_VERSION
            and not stale_build):
        return geo
    # Nothing cached, cached before a field we now collect existed, or cached
    # under a different image — re-probe while the watch is live so the cache
    # catches up on its own.
    if adb_state == "device":
        fresh = Watch(serial).geometry()
        if fresh:
            fresh = {**fresh, "probe_v": GEOMETRY_PROBE_VERSION}
            if build:
                fresh["build_id"] = build
            last_seen.record(serial, geometry=fresh)
            return fresh
    # Offline with an outdated cache: incomplete beats nothing (the screenshot
    # mask only needs shape, which older probes already carry).
    return geo or None


def _web_status_data(cfg: dict) -> list[dict]:
    """
    Return hub-structured status including unmapped (empty) ports.
    Result: [{"location", "description", "ports": [...]}, ...]
    Mapped ports sort first (by number) within each hub; empty ports follow.
    Must never block on a USB scan: power/fastboot come from caches fed by
    webapp's background warmer.
    """
    _t0 = time.perf_counter()
    # Per-phase timing so a slow refresh names the culprit instead of guessing —
    # e.g. an empty, powered-down hub whose `disable` reads hang for seconds.
    _ph: dict[str, float] = {}

    def _timed(name, fn):
        t = time.perf_counter()
        r = fn()
        _ph[name] = _ph.get(name, 0.0) + (time.perf_counter() - t)
        return r

    # serial -> exact codename learned this pass (flushed to config at the end).
    _detected_exact: dict[str, str] = {}
    devices = _timed("adb", adb_devices)
    # An identity that cannot be a serial is not an identity. A watch mid-port
    # can enumerate with gibberish where its serial belongs -- measured twice
    # now, both times the literal string `systempart=/dev/mapper/system`, a
    # kernel cmdline fragment leaking into the USB serial descriptor.
    #
    # Filtered HERE, at the one place adb enters the status path, because
    # filtering it in _soft_remap alone (2026-08-15) left every other consumer
    # trusting it: config has that string keyed to a codename and pinned to a
    # port, so a live device carrying it lit up a row on the WRONG port,
    # wearing another watch's name, while the watch's real socket showed empty.
    #
    # Dropping it does not hide the device: sysfs still reports something on
    # the port, and the row says so. Unidentifiable is a state a-d-b can show
    # honestly; misidentified is not.
    for _bad in [s for s in devices if not is_a_serial(s)]:
        log.warning("ignoring adb device %r: not a usable serial", _bad)
        devices.pop(_bad)
    fb_devices = _timed("fastboot", _fastboot_list)   # {serial: sysfs_path | None}
    # Reverse maps for empty-port detection: sysfs_path → serial
    fb_by_path: dict[str, str] = {
        path: serial
        for serial, path in fb_devices.items()
        if path is not None
    }
    adb_by_path: dict[str, str] = _timed(
        "path_map", lambda: _sysfs_path_to_serial_map(
            set(devices.keys()), adb_usb_paths(devices)))
    _adb_paths = adb_usb_paths(devices)
    # Live soft-remap: follow booted watches that were physically moved.
    online_by_path = {p: s for p, s in adb_by_path.items()
                      if _adb_state(devices, s) == "device"}
    cfg = _timed("soft_remap", lambda: _soft_remap(cfg, online_by_path)) or cfg
    # Evict OS cache entries for offline watches → re-detected on next boot.
    for serial in list(_watch_os):
        if _adb_state(devices, serial) != "device":
            _watch_os.pop(serial)
            _watch_build.pop(serial, None)
    physical = {hub["location"]: hub for hub in
                _timed("hub_scan", lambda: _sysfs_hub_scan(cfg) or uhubctl_list())}
    # Every hub location, used to spot cascade ports: a port whose child is
    # itself a hub (e.g. 1-2 port 3 feeds sub-hub 1-2.3). Those are internal
    # chip-to-chip links, not watch sockets — powering one off cuts the whole
    # sub-hub and every watch below it, so they must never appear as
    # toggleable/refreshable rows.
    hub_locs = set(physical.keys())
    drain_summaries = _timed("drain", _latest_drain_summaries)
    _t_render = time.perf_counter()
    result: list[dict] = []
    # Serials CURRENTLY connected on a physical port (adb/ssh/fastboot). A watch
    # that leaves the cradle but is still reachable in orbit hands off: it drops
    # out of its hub row (the port frees to available) and surfaces in the Orbit
    # section; redocking reverses it. So the Orbit section excludes exactly the
    # watches physically present now — not the ones merely mapped to a port.
    # Watches PRESENT on the rig, in any USB state -- not merely the ones
    # a-d-b can talk to. A watch that enumerates but reports `offline` (adb
    # sees the device and cannot speak to it: mid-reboot, a wedged daemon,
    # usb-moded switching) is still sitting in its cradle, and Orbit must not
    # list it as an away watch that has gone quiet.
    on_rig_serials: set[str] = set()
    orbit_here = orbit_members(cfg)

    for cfg_hub in cfg.get("hubs", []):
        loc         = cfg_hub["location"]
        mapped      = cfg_hub.get("ports", {})        # {str(port): codename}
        port_smart  = cfg_hub.get("port_smart", {})
        sockets     = cfg_hub.get("sockets", {})      # {str(port): physical socket label}
        excludes    = cfg_hub.get("exclude", {})      # {str(port): reason} — do-not-use

        phys        = physical.get(loc, {})
        all_ports   = phys.get("ports", sorted(int(p) for p in mapped))
        # Description is captured at map time (a live read here can block a
        # minute+ on a wedged hub — see _sysfs_hub_scan); the live scan no
        # longer provides one.
        description = cfg_hub.get("description") or phys.get("description", "")

        mapped_nums = sorted(int(p) for p in mapped)
        empty_nums  = sorted(n for n in all_ports
                             if str(n) not in mapped
                             and f"{loc}.{n}" not in hub_locs)

        hub_ports: list[dict] = []

        for port_num in mapped_nums:
            port_str  = str(port_num)
            codename  = mapped[port_str]
            # Power state comes from the single full uhubctl scan above —
            # a per-port uhubctl_get_power here would spawn one bus rescan
            # per mapped port on every refresh.
            power     = phys.get("power", {}).get(port_num)
            smart     = port_smart.get(port_str)
            slot      = f"{loc}:{port_num}"
            # Exact per-port serial binding wins; otherwise prefer a
            # currently-connected serial over the first config match so two
            # same-codename watches each see their own ADB state.
            serial = cfg_hub.get("port_serials", {}).get(port_str)
            # A stored serial that cannot BE a serial identifies nothing, and
            # everything below keys off this one value -- battery, geometry,
            # oplock, wanze, drain. The rig has such a key pinned to a port
            # (`systempart=/dev/mapper/system`, a kernel cmdline fragment a
            # watch mid-port leaked into its USB serial descriptor), and the
            # GEOMETRY cached under it carried a different watch's machine
            # name. That name then beat the port map, so a port configured as
            # sol rendered as aurora -- on a socket aurora was not plugged into.
            # Dropping it here, once, is what stops the next lookup inheriting
            # the mistake; guarding the lookups one at a time is how this
            # survived being fixed twice already.
            if not is_a_serial(serial):
                serial = None
            bound_serial = serial          # survived validation, so it BINDS
            # The parallel guard for the CODENAME. catfish's seat held a
            # multi-line Android linker warning as its codename on 2026-11-27,
            # read raw from mapped[port_str] -- it must not render, and must
            # never flow into a shell command built from the row. Recover the
            # name a-d-b already knows for the watch at this seat: its registry
            # codename, else its serial. Self-heals to the real codename on the
            # next clean read, and the write side (get_watch_codename,
            # is_a_codename) stops a fresh one being stored at all.
            if not is_a_codename(codename):
                codename = ((registry.codename(bound_serial) or bound_serial)
                            if bound_serial else None)
            if not serial:
                serials_for_codename = [serial for serial, cname in cfg.get("serials", {}).items()
                                        if cname.lower() == codename.lower()]
                serial = (next((x for x in serials_for_codename if x in devices), None)
                          or next((x for x in serials_for_codename if x in fb_devices), None)
                          or (serials_for_codename[0] if serials_for_codename else None))
            # A fallback serial (matched by CODENAME, not bound to this port)
            # must not be claimed by a port the watch is not on. adb knows
            # where it actually is, so if it is enumerated at a different path
            # this port does not get to report it as connected -- otherwise one
            # codename mapped to two ports lights up BOTH, and the duplicate
            # row claims a watch that is physically elsewhere. Measured
            # 2026-08-16: sol mirrored onto socket 2 while sitting on socket 5,
            # from a stale second mapping left by a corrupt-serial era.
            #
            # A port-BOUND serial is left alone: that binding is the stronger
            # statement, and a watch that moved is the soft-remap's business.
            # Positive evidence that this watch is enumerated SOMEWHERE ELSE.
            # An unbound seat simply loses the serial; a bound one keeps the
            # identity -- the seat is still pike's -- but must not report
            # pike's connection, because pike is not in it.
            #
            # The exemption used to cover the bound case entirely, on the
            # reasoning that a port binding is the stronger statement and a
            # watch that moved is the soft-remap's business. It is stronger
            # about WHOSE seat this is; it says nothing about where the watch
            # is now. moWerk moved pike from its mapped seat to a direct USB
            # port on 2026-11-20 and the old row went on flashing pike's adb
            # status on and off -- flapping because it tracked pike's real
            # connection at the other port, over a seat that was powered off
            # and empty (2026-11-20).
            serial, elsewhere = _seat_claim(
                serial, bound_serial, _adb_paths.get(serial) if serial else None,
                f"{loc}.{port_num}")

            # Fastboot detection must survive a bootloader serial that differs
            # from the adb serial (many watches report a different, or no, serial
            # in fastboot -- beluga: adb 22979c8c vs fastboot 100c0a32). The port
            # is bound to the adb serial, so also accept a fastboot device sitting
            # at THIS port's sysfs path -- the port uniquely identifies the watch.
            # `elsewhere` gates the serial-keyed lookups, not the path-keyed
            # one: a fastboot device actually sitting at THIS sysfs path is
            # here by definition, whatever the serial says.
            in_fastboot = bool((serial and not elsewhere and serial in fb_devices)
                               or f"{loc}.{port_num}" in fb_by_path)
            adb_state = _resolve_conn_state(
                None if elsewhere else
                (_adb_state(devices, serial) if serial else None),
                in_fastboot,
                lambda: _sysfs_usb_mode(f"{loc}.{port_num}") == "ssh")
            in_orbit = False
            if serial and adb_state:
                # Any USB state at all means the watch is in its cradle, even
                # `offline`, which is adb saying it can see the device but not
                # speak to it. An away watch has no USB state here at all --
                # the "orbit" state is assigned further down, after this.
                on_rig_serials.add(serial)
            if serial and adb_state in ("device", "ssh", "fastboot"):
                on_rig_serials.add(serial)
            elif _port_handed_off(serial, adb_state, orbit_here,
                                  orbit.is_reachable_cached,
                                  member=orbit_member_for(cfg, serial)):
                # This port's watch left the cradle and is reachable over the
                # air. It used to empty the port and leave a dim hint, which
                # read as "nothing here" for a watch a-d-b can talk to right
                # now -- and lost the Control Center, the readings and the
                # identity along with it.
                #
                # Keep the row. The port still belongs to this watch, it is
                # coming back to this cradle, and everything that does not need
                # a cable still works over the air. The state is neither
                # connected nor absent, so it gets its own: "orbit".
                #
                # Deliberately NOT added to on_rig_serials, so the watch
                # also keeps its row in the Orbit section. That mirroring is
                # the point: one row says where it lives, the other says how it
                # is reachable now.
                in_orbit = True
                adb_state = "orbit"
            # A HELD watch is not polled. Every /api/status rebuild costs one
            # adb round trip per docked watch, the UI asks every 3 s, and any
            # USB topology change busts the cache and forces a rebuild at
            # once -- so a watch under measurement was being woken roughly
            # every three seconds, densest exactly at the VBUS transitions
            # that bound a drain window. The row keeps its last-known reading
            # rather than going blank.
            if adb_state == "device" and not oplock.held(cfg, serial):
                battery, screen_forced, charge_status = battery_and_screen(serial)
            elif adb_state == "ssh" and not oplock.held(cfg, serial):
                # A watch on SSH must show a LIVE battery in the row, not freeze
                # at its last ADB reading (mo: tunny stuck at 71% over SSH, jumped
                # to 100% on ADB). Read the same values over its SSH link.
                battery, screen_forced, charge_status = _ssh_battery(cfg, serial)
            else:
                battery, screen_forced, charge_status = None, False, None
            # Detection runs over adb for a watch, and over its own network
            # link for a device that offers one INSTEAD of adb -- which is how
            # every SailfishOS phone arrives. Without the second branch a
            # mapped Jolla phone reported no OS, and the row then wore the
            # AsteroidOS mark, because an unknown OS falls back to it.
            # What is ACTUALLY enumerated here, which need not be the unit
            # this port is mapped to. Two watches of one codename are normal
            # on this rig, and a port keeps its mapping when a different unit
            # is plugged into it -- so every lookup below keyed on the mapped
            # serial then asks about a device that is not present. A Pro1-X
            # (7edd4a12c9de4333) on a port mapped to another QX1050
            # (3bb97f00) answered on ssh while its row showed no address and
            # no OS, because both were resolved for the absent unit.
            live = port_device_info(loc, port_num)
            live_serial = (live or {}).get("serial")
            # The serial to ASK about is whoever is on the wire. The mapped
            # identity still owns the row's name: renaming a port silently
            # because something else was plugged in would be worse than
            # saying the two disagree.
            probe_serial = live_serial or serial
            serial_mismatch = bool(live_serial and serial
                                   and live_serial != serial)
            watch_os = (_watch_os_for(serial) if adb_state == "device"
                        else _ssh_os_for(cfg, probe_serial) if adb_state == "ssh"
                        else None)
            if watch_os:
                # Persist the detection. The in-memory _watch_os cache is
                # evicted for every offline watch a few lines above, so it is
                # empty exactly when a shelved watch's panel is being served
                # from cache — which let a beluga restored to Wear OS keep
                # showing its old AsteroidOS kernel and Qt build. record() is
                # change-gated, so this writes only when the OS actually
                # changes.
                last_seen.record(serial, os_detected=watch_os)
            # Remember that a watch was last seen in the bootloader. Cutting
            # VBUS does NOT stop a watch in fastboot — measured 2026-07-18: it
            # keeps running on battery, invisible to the host, until flat. That
            # is how sturgeon reached 0%. Once the port is off the watch cannot
            # be seen at all, so the only way to warn is to remember the state
            # it was in when it vanished.
            if adb_state in ("fastboot", "device", "ssh"):
                last_seen.record(serial, last_conn_state=adb_state)
            # Store the live reading, or fall back to the last-seen one when
            # the watch is off the bus, so the row shows a stale value + age
            # rather than a blank cell.
            battery_cached, last_live_ts = _battery_view(
                adb_state, serial, battery, screen_forced, watch_os)
            geometry = _geometry_view(adb_state, serial)
            # Show the exact hardware codename (tunny, belugaxl) rather than the
            # shared MACHINE/image name — resolved from the watch's resolution
            # where a family shares one image. Cosmetic: config + ops still key
            # on the machine name (the local `codename`); only the display name
            # changes. Falls back to the machine name when it can't refine.
            machine = (geometry.get("machine") if geometry else None) or codename
            observed = ({"resolution": geometry.get("resolution"),
                         "bootloader": geometry.get("bootloader")}
                        if geometry else {})
            display_codename = exact_codename(machine, observed)
            # Remember the exact codename so the CLI — which has no live
            # detection — can address the watch by it. Record whenever the
            # identity is TRUSTWORTHY: the bootloader named it (authoritative,
            # even when it confirms the base name, so a real `skipjack` is
            # addressable as itself and not lumped with the tunnys sharing its
            # image), or resolution actively refined the image name. A bare
            # base name with no bootloader is just "not yet refined" — low
            # confidence, so it is not written as identity. Flushed once at end.
            trustworthy = bool(geometry and geometry.get("bootloader")) \
                or (display_codename and display_codename != machine)
            if serial and display_codename and trustworthy:
                _detected_exact[serial] = display_codename
            # Powered + hub sees a connection + nothing ever enumerates:
            # flat-battery bootloop or bad cable. Flag after a boot grace.
            connect = phys.get("connect", {}).get(port_num)
            dev_present = _port_device_present(loc, port_num)
            not_enumerating = _enum_stuck(
                slot, power, adb_state, dev_present, time.time())
            # A watch that vanished from an unpowered port while it was in the
            # bootloader is almost certainly still running on battery, because
            # LK does not shut down when USB goes away. Nothing else in the UI
            # can show this: with the port off there is no watch to read, so it
            # drains silently — the sturgeon failure. An op owning the port is
            # excluded: a drain test powers the port off deliberately.
            op_owns_slot = any(
                not tasks.get(slot, {}).get("done", True)
                for tasks in (_charge_tasks, _drain_tasks, _workbench_tasks))
            _ls = last_seen.get(serial) or {}
            _shelved = _is_shelved(_ls)
            _worn = bool(_ls.get("wear"))
            # A port a-d-b deliberately parked (durable parked_ts) that is now
            # live again — powered, a device on the bus, or back on adb — was
            # re-powered without a-d-b asking: the volatile-PPPS failure where a
            # hub re-enumeration restores every port's VBUS. Unlike _is_shelved,
            # parked_ts does not self-clear when the watch boots back to adb, so
            # this catches the exact case the old bookkeeping missed. Suppressed
            # while an op owns the slot (it powers the port on purpose) and for a
            # grace window after the shelve (cache lag).
            _repowered = _repowered_since_parked(
                _ls, power, dev_present,
                adb_state in ("device", "ssh", "fastboot"),
                op_owns_slot, time.time())
            # A re-powered port must not keep claiming "down": that claim drives
            # both the grey power dot and the "shelved" connection text, and the
            # port is demonstrably live. Strip only that claim so it reads as the
            # normal live port it is; booting/worn/etc. stay. (The old orange
            # "re-powered" pill that annotated this was removed 2026-12-27 at
            # moWerk's request — it read as noise; the live state is enough.)
            _life = _lifecycle(
                serial, adb_state in ("device", "ssh", "fastboot"), power)
            if _repowered and _life == "down":
                _life = None
            fb_draining = _fb_draining(
                serial, power, adb_state, op_owns_slot,
                _ls.get("last_conn_state"), _shelved, _worn)
            # Whatever state the watch is really in, with the port off a-d-b
            # cannot see it — offer mo the manual correction (see
            # _declarable_off). fb_draining is the loud subset of this.
            can_shelve = _declarable_off(
                serial, power, adb_state, op_owns_slot, _shelved, _worn)
            # task_active, not a bare done-check: a remap whose worker died
            # would otherwise dim this row for the life of the service.
            flashing  = ((slot in _flash_tasks and not _flash_tasks[slot].get("done", True))
                         or task_active(_remap_tasks, slot))
            charging_active = (slot in _charge_tasks
                                and not _charge_tasks[slot].get("done", True))
            ct = _charge_tasks.get(slot, {})
            # A blind-mode countdown only exists while charging without a
            # target; anything else (stale key on a resumed task) would feed
            # the UI a countdown already in the past.
            charge_end_ts = (ct.get("charge_end_ts")
                             if charging_active and ct.get("target") is None
                             else None)
            charge_pct    = ct.get("pct")    if charging_active else None
            charge_target = ct.get("target") if charging_active else None
            charge_losing = ct.get("losing_power") if charging_active else None
            wb = _workbench_tasks.get(slot)
            workbench = None
            if wb and not wb.get("done", True):
                workbench = {"active": True, "pct": wb.get("pct"),
                             "phase": wb.get("phase"),
                             "blind": wb.get("blind", False),
                             "owner": wb.get("owner")}
            drain_last = drain_summaries.get(codename.lower())
            if (drain_last and drain_last.get("serial") and serial
                    and drain_last["serial"] != serial):
                drain_last = None  # result belongs to another unit of this codename
            drain = None
            if slot in _drain_tasks:
                dt = _drain_tasks[slot]
                drain = {
                    "active":      not dt.get("done", True),
                    "last_pct":    dt.get("last_pct"),
                    "drain_rate":  dt.get("drain_rate"),
                    "start_ts":    dt.get("start_ts"),
                    "done":        dt.get("done", True),
                    "stopped":     dt.get("stopped", False),
                    "features":    dt.get("features"),   # WiFi/BT/AoD config of this run
                }
            # Powered but nothing ever connects = the stale-node/fake-power
            # wedge; self-heal it (opt-in) when the port is otherwise idle.
            # A wear-held port is powered with no watch on purpose (worn) —
            # never auto-cycle it.
            wear_held = bool((last_seen.get(serial) or {}).get("wear")) if serial else False
            wedged = bool(power) and not connect and adb_state is None and not wear_held
            busy   = bool(flashing or charging_active
                          or (drain and drain["active"])
                          or (workbench and workbench["active"]))
            # DISABLED 2026-12-03: autonomous bus actuation from the status
            # build. This runs on EVERY /api/status poll (hundreds per hour),
            # and a self-heal power-cycle re-enumerates the RTS5411 cascade,
            # feeding the re-power storm. a-d-b must touch port power ONLY on an
            # explicit user action. Off until redesigned.
            #   _maybe_self_heal_fake_power(slot, loc, port_num, wedged, busy, cfg)
            # Only probe a watch that is actually reachable and idle; the read
            # is cached for ten minutes, so this costs one adb call per watch
            # per TTL rather than one per refresh.
            # What this watch's gadget actually offers. Interfaces only: cheap
            # sysfs reads, no probe, and the ONLY honest source -- idProduct
            # cannot tell a healthy initramfs gadget from usb-moded's
            # charging-only fallback, since both use 0afe.
            comp = gadget_composition(f"{loc}.{port_num}")
            wanze_here = (wanze_mod.detect(serial)
                          if adb_state == "device" and not busy else None)
            # DISABLED 2026-12-03: autonomous USB-mode realign + stray-SSH
            # recovery power-cycle, also fired from every status poll. Same
            # reason as above — no autonomous bus actuation. Off until
            # redesigned.
            #   if not busy:
            #       _maybe_align_usb_mode(serial, adb_state, cfg)
            hub_ports.append({
                "port": port_num, "codename": display_codename,
                "machine": machine, "serial": serial,
                "slot_loc": loc,
                "power": power, "smart": smart, "connected": connect,
                "adb": adb_state, "battery": battery, "os": watch_os,
                # The watch's SSH-mode address, so the row can show which
                # watch holds which IP — most useful while it's in SSH mode,
                # but shown whenever one is known.
                #
                # An ALLOCATED address is one a-d-b handed out, which covers
                # every AsteroidOS watch and nothing else. A device that
                # brought its own addressing has none, so the row showed no
                # address for a phone that was answering on one (moWerk). The
                # fallback asks the link itself, and only while the port is
                # actually in ssh mode, so it costs the rest of the fleet a
                # sysfs scan that returns at once.
                "ssh_ip": (ssh_ip_for_serial(cfg, serial)
                           or (ssh_reach_ip(cfg, probe_serial)
                               if adb_state == "ssh" else None)),
                # What sysfs sees on this port regardless of the mapping, so
                # a mismatch is visible rather than silently mis-resolved.
                "dev_serial": live_serial,
                "dev_link": (live or {}).get("link"),
                "serial_mismatch": serial_mismatch,
                "lifecycle": _life,
                "wear": bool((last_seen.get(serial) or {}).get("wear")) if serial else False,
                "battery_cached": battery_cached, "last_live_ts": last_live_ts,
                "geometry": geometry,
                "charge_status": charge_status,
                "screen_forced": screen_forced,
                "not_enumerating": not_enumerating,
                "fb_draining": fb_draining,
                "can_shelve": can_shelve,
                "flashing": flashing, "empty": False,
                "charging_active": charging_active,
                "charge_end_ts": charge_end_ts,
                "charge_pct": charge_pct, "charge_target": charge_target,
                "charge_losing": charge_losing,
                "drain": drain, "drain_last": drain_last,
                # wanze: whether the probe is on this watch, and whether a
                # measurement run is under way. `wanze_known` answers from the
                # registry so an ABSENT watch still shows it is carrying one.
                "wanze": wanze_here,
                "wanze_known": wanze_mod.known(serial),
                "wanze_probing": wanze_mod.probing(cfg, serial),
                "held": oplock.held(cfg, serial),
                "workbench": workbench,
                "socket": sockets.get(port_str),
                "excluded": excludes.get(port_str),
                # adb and ssh together on one gadget: nothing to switch, and
                # switching anyway is destructive on these kernels.
                "in_orbit": in_orbit,
                "ncm": comp["ncm"],
                # The dead composition. A port CYCLE cannot fix it -- the
                # gadget is wrong, not the enumeration -- so the UI must say
                # reboot rather than offer a cycle that silently does nothing.
                "gadget_dead": comp["mass_storage_only"],
            })

        for port_num in empty_nums:
            sysfs_path = f"{loc}.{port_num}"
            fb_serial  = fb_by_path.get(sysfs_path)
            adb_serial = adb_by_path.get(sysfs_path)
            fb_product = None
            if fb_serial:
                # Prefer config-known name; fall back to fastboot getvar product.
                fb_product = cfg.get("serials", {}).get(fb_serial) or _fastboot_getvar_product(fb_serial)
            adb_codename = find_codename_for_serial(cfg, adb_serial) if adb_serial else None
            empty_slot = f"{loc}:{port_num}"
            remapping = task_active(_remap_tasks, empty_slot)
            # sysfs-first: a port row must never claim EMPTY while something is
            # enumerated on it. adb and fastboot between them miss a watch in
            # storage mode, one presenting an unfamiliar vendor (the ASUS 0afe
            # builds), and one the controller enumerated but never configured —
            # which is how a fastboot catfish stayed invisible for a night.
            dev = port_device_info(loc, port_num)
            if dev and not dev["serial"] and adb_serial:
                dev["serial"] = adb_serial
            # A GHOST: sysfs still carries this serial here, but adb is talking
            # to that watch down a different path, so this node is the leftover
            # of a move the hub never announced. Say so rather than hide it —
            # the node really is on the bus, and a silently missing row was the
            # bug the sysfs-first rendering exists to fix.
            # A device that offers a NETWORK link instead of adb identifies
            # itself over ssh or not at all. Without this the row shows a USB
            # serial, the link type, and nothing else -- which is exactly what
            # a SailfishOS phone looked like on the rig for an afternoon.
            #
            # Gated on there being no adb serial, so it costs the watches
            # nothing, and remembered per serial once answered.
            dev_ssh_ip = dev_os = None
            if (dev and dev["link"] == "rndis" and dev["serial"]
                    and not adb_serial):
                ident = _ssh_ident.get(dev["serial"])
                stale = (ident is not None and not ident["os"]
                         and time.time() - ident["ts"] > _SSH_IDENT_RETRY)
                if ident is None or stale:
                    ip = ssh_reach_ip(cfg, dev["serial"])
                    shell = SshTransport(ip).shell if ip else None
                    ident = {"ip": ip, "ts": time.time(),
                             "os": (_watch_os_for(dev["serial"], shell=shell)
                                    or None) if ip else None,
                             "codename": get_watch_codename(
                                 dev["serial"], shell=shell) if ip else None}
                    _ssh_ident[dev["serial"]] = ident
                dev_os = ident["os"]
                dev_ssh_ip = ident["ip"]
                adb_codename = adb_codename or ident["codename"]
            dev_stale = False
            if dev and dev["serial"]:
                live = _adb_paths.get(dev["serial"])
                dev_stale = bool(live and live != f"{loc}.{port_num}")
            hub_ports.append({
                "port": port_num, "codename": adb_codename,
                "slot_loc": loc,
                # power state is free from the single full scan above
                "power": phys.get("power", {}).get(port_num),
                "smart": port_smart.get(str(port_num)),
                "adb": _resolve_conn_state(
                    _adb_state(devices, adb_serial) if adb_serial else None,
                    bool(fb_serial),
                    lambda: _sysfs_usb_mode(sysfs_path) == "ssh"),
                "os": (_watch_os_for(adb_serial)
                       if adb_serial and _adb_state(devices, adb_serial) == "device"
                       else dev_os),
                "ssh_ip": dev_ssh_ip,
                "battery": None,
                "flashing": remapping, "empty": True,
                "fastboot_product": fb_product,
                "unmapped": adb_codename is not None,
                "socket": sockets.get(str(port_num)),
                "excluded": excludes.get(str(port_num)),
                # What sysfs sees regardless of adb/fastboot. `empty` above
                # stays as-is so nothing downstream changes meaning; the UI
                # prefers this when present.
                "dev_serial": dev["serial"] if dev else None,
                "dev_link": dev["link"] if dev else None,
                "dev_id": f"{dev['vid']}:{dev['pid']}" if dev else None,
                "dev_unconfigured": (dev is not None and not dev["configured"]),
                "dev_stale": dev_stale,
            })

        # Order rows by physical socket when known, so the UI reads in the
        # order the sockets sit on the hub rather than internal chip order.
        hub_ports.sort(key=lambda p: (p.get("socket") is None,
                                      p.get("socket") or 0, p["port"]))

        # Stamp the reconnect tally on every row in ONE place rather than in
        # each of the three row shapes above — the count is a property of the
        # PORT, not of whatever is (or is not) sitting on it, and an empty port
        # that keeps re-enumerating is exactly the case worth seeing.
        for row in hub_ports:
            row["flaps"] = flaps.reconnects(loc, row["port"])

        name_prefix, name = hub_name_entry_for(cfg, loc)
        result.append({
            "location": loc,
            "description": description,
            "name": name,                          # physical box, e.g. "A16 #2"
            "name_prefix": name_prefix or loc,      # what a rename targets
            "ports": hub_ports,
            "hidden": cfg_hub.get("hidden", False),
        })

    # Group the cascaded chips of one physical box together and order each group
    # by its lowest socket, so a multi-chip hub reads in socket order rather than
    # internal chip order. Group by the box name when known (so an A16 hanging
    # off a dock clusters under its own name, not lumped with the dock by root
    # location); fall back to root location for unnamed hubs.
    def _hub_key(h):
        socks = [p["socket"] for p in h["ports"] if p.get("socket") is not None]
        return (h.get("name") or h["location"].split(".")[0],
                min(socks) if socks else 9999)
    result.sort(key=_hub_key)
    _ph["render"] = time.perf_counter() - _t_render
    # Physically connected but portless watches sit between the mapped hubs and
    # Orbit: they are on the wire like a hub row, but have no port like an
    # orbit row.
    direct_view = _timed("direct", lambda: _direct_hub_view(
        cfg, devices, _adb_paths, fb_by_path))
    if direct_view:
        result.append(direct_view)
    orbit_view = _timed("orbit", lambda: _orbit_hub_view(cfg, on_rig_serials))
    result.append(orbit_view)              # always last, below the physical hubs
    _persist_exact_codenames(_detected_exact)
    elapsed = time.perf_counter() - _t0
    if elapsed > 1.0:     # quiet when fast; flag only the occasional slow refresh,
        # with the per-phase breakdown so the culprit is named, not guessed.
        breakdown = ", ".join(f"{k} {v * 1000:.0f}ms"
                              for k, v in sorted(_ph.items(), key=lambda x: -x[1])
                              if v > 0.02)
        log.info("slow status refresh: %.2fs — %s", elapsed, breakdown)
    return result


def _ssh_os_for(cfg: dict, serial: "str | None") -> "str | None":
    """The OS of a device reached over its own network link, cached.

    Reuses the same per-serial store the unmapped-port path fills, so a device
    identified before it was onboarded keeps its identity afterwards instead
    of being re-probed from scratch on the first mapped render.
    """
    if not serial:
        return None
    ident = _ssh_ident.get(serial)
    if ident and ident.get("os"):
        return ident["os"]
    # A FAILED detection is remembered too, and retried on a timer rather than
    # on every render. Without this the falsy "os" never satisfies the branch
    # above, so a device whose OS cannot be read is re-probed by every status
    # build for as long as it stays plugged in -- and a status build runs
    # every few seconds.
    #
    # That is not theoretical. On 2026-11-15 it opened a root SSH session to a
    # Pro1-X every 2-3 seconds for eleven hours, about 1500 logins an hour,
    # which the SailfishOS side logs at roughly ten journal lines each. The
    # sibling path below (the unmapped-port branch) already gated exactly this
    # with _SSH_IDENT_RETRY; the two share _ssh_ident and only one honoured it.
    if (ident is not None
            and time.time() - ident.get("ts", 0) <= _SSH_IDENT_RETRY):
        return ident.get("os")
    # Never probe a watch somebody has claimed. A hold means "leave this alone",
    # and an identity refresh is exactly the kind of background curiosity it is
    # meant to stop -- the probes above ran straight through a ten-hour hold
    # because this path never asked.
    if oplock.held(cfg, serial):
        return (ident or {}).get("os")
    ip = ssh_reach_ip(cfg, serial)
    if not ip:
        return None
    # detect_watch_os directly, not _watch_os_for: that cache is keyed per
    # serial and returns whatever it holds, and it holds "unknown" from every
    # render taken while the device was unreachable. A device that has since
    # come back would keep reporting "unknown" for the life of the process.
    os_name = detect_watch_os(serial, shell=SshTransport(ip).shell) or None
    if os_name and os_name != "unknown":
        _watch_os[serial] = os_name
    _ssh_ident[serial] = {"ip": ip, "os": os_name, "ts": time.time(),
                          "codename": (ident or {}).get("codename")}
    return os_name


def _port_handed_off(serial, adb_state, orbit_map, reachable,
                     member=None) -> bool:
    """True when a mapped port's watch has left the cradle but is reachable
    over the air: not connected on any wire here, yet an orbit member the
    warmer can still reach.

    `member` is the orbit entry for this port, resolved by orbit_member_for --
    which matches by serial OR by codename, because a watch launched into orbit
    by hostname is keyed by the serial its SSH side reports, and that is often
    NOT the one its USB descriptor gives. sol answers 0123456789ABCDEF over USB
    and 4C111JEAYW00RJ over SSH; a serial-only match left its port blank while
    the watch sat reachable two rows below.
    """
    if adb_state in ("device", "ssh", "fastboot"):
        return False
    if member is not None:
        return bool(reachable(member.get("serial") or serial))
    return bool(serial and serial in orbit_map and reachable(serial))


def _direct_hub_view(cfg: dict, devices: dict, adb_paths: dict,
                     fb_by_path: dict) -> "dict | None":
    """Watches on a USB port that belongs to no mapped hub.

    This is the plain-laptop-port case, and the first thing a new user sees:
    one watch, no smart hub, plugged straight into the machine. Without this
    view a-d-b sees the watch on ADB and shows an empty table, because every
    row is built by walking the CONFIGURED hubs and an unmapped port is not on
    that walk. The watch appears here the moment it enumerates -- nothing to
    map, nothing to save.

    Also catches a watch on a hub the user has not mapped yet, which is the
    same situation from a-d-b's point of view: something is connected and
    a-d-b can talk to it, but no port owns it.

    Deliberately light, like the Orbit view: everything a physical row carries
    beyond identity -- charge, drain, PPPS, self-heal, port control -- is a
    property of a port that can switch its own power, which by definition this
    one cannot. `smart` is False for exactly that reason, so the UI renders it
    as an always-on socket rather than pretending a control exists.

    Reads no hardware: identity comes from config and the last-seen cache, so
    a plugged-in unknown watch cannot slow the refresh down. Naming an unknown
    watch is the guided setup's job (it can afford the blocking ADB read), not
    this function's.

    Returns None when nothing qualifies. Orbit is emitted empty because its
    header carries the launch-by-IP box; this section has no control of its
    own, so an always-present empty one would be noise.
    """
    mapped = {h["location"] for h in cfg.get("hubs", [])}

    def _unmapped(path: str) -> bool:
        # A watch hangs off its parent hub: "1-3.2" -> "1-3". A watch on a root
        # port ("1-1") has no dotted parent, so it can never belong to a hub.
        parent = path.rsplit(".", 1)[0] if "." in path else None
        return parent not in mapped

    found: "dict[str, str]" = {}                     # serial -> sysfs path
    for serial, path in (adb_paths or {}).items():
        if path and _unmapped(path):
            found[serial] = path
    fb_serials = set()
    for path, serial in (fb_by_path or {}).items():
        if path and _unmapped(path):
            found.setdefault(serial, path)
            fb_serials.add(serial)
    # sysfs LAST and independently: a watch in SSH/developer mode is on neither
    # the ADB nor the fastboot list, so a view built from those two alone shows
    # an empty table while a watch sits plugged in and reachable -- which is
    # what a-d-b did the moment a watch was switched to SSH during onboarding.
    # The bus knows about it regardless of which service can talk to it.
    bus: "dict[str, dict]" = {}
    try:
        for dev in watch_devices_on_bus(known_paths=set(fb_by_path or {})):
            path = dev.get("path")
            if path and _unmapped(path):
                bus[path] = dev
                serial = dev.get("serial")
                if serial:
                    found.setdefault(serial, path)
    except OSError:
        pass

    rows: list[dict] = []
    for serial, path in found.items():
        # The config map first, then the fleet registry: a watch a-d-b has
        # seen before knows its own codename there, so a directly-connected
        # watch that was never mapped to a port (wren, which enumerates only on
        # a direct port) is named instead of showing its raw serial. Both are
        # in-memory reads, so the "no hardware" promise of this view holds.
        machine = find_codename_for_serial(cfg, serial) or registry.codename(serial)
        cached = last_seen.get(serial) or {}
        state = _resolve_conn_state(
            _adb_state(devices, serial) if serial in devices else None,
            serial in fb_serials,
            lambda: _sysfs_usb_mode(path) == "ssh")
        # DELIVERED power, from the only witness that can answer: the watch.
        # A hub's per-port switch cuts VBUS but not the data lines, so a watch
        # whose port was switched off -- by software OR by the hub's physical
        # button, which no register can see -- keeps its gadget up on its own
        # battery and reads as a perfectly healthy connection. Measured on sol
        # 2026-08-16: usb/online 0 on every supply while adb answered normally,
        # which is indistinguishable from a working port unless you ask.
        charge_status = None
        if state == "device":
            _, _, charge_status = battery_and_screen(serial)
        rows.append({
            "codename": machine or serial, "machine": machine, "serial": serial,
            "direct": True, "empty": False,
            "path": path,
            "adb": state,
            "smart": False,          # a bare port is always on -- no control
            "power": None,
            "os": cached.get("os"),
            "product": (bus.get(path) or {}).get("product"),
            # The address a-d-b would ACTUALLY use, not just an allocated one.
            # A watch on the shared default has no allocation, so an
            # allocation-only lookup left this empty and the badge read "no
            # address / not reachable" over a watch that was answering fine --
            # alarming on the one screen where a new user is deciding whether
            # their setup works. Costs ~7ms: sysfs links plus a bounded probe.
            "ssh_ip": (ssh_reach_ip(cfg, serial) if state == "ssh"
                       else ssh_ip_for_serial(cfg, serial)),
            "battery": cached.get("battery") if state in ("device", "ssh") else None,
            "battery_cached": cached.get("battery"),
            "last_live_ts": cached.get("last_live_ts"),
            "geometry": cached.get("geometry"),
            "named": machine is not None,
            "charge_status": charge_status,
            # Not a guess from a register: the watch says it is running down.
            "unpowered": charge_status == "Discharging",
        })
    if not rows:
        return None
    rows.sort(key=lambda r: (r["codename"] or "").lower())
    return {"location": "direct",
            "description": "connected by USB, not on a mapped hub port",
            "ports": rows, "virtual": True, "hidden": False}


def _orbit_hub_view(cfg: dict, on_rig_serials: set) -> dict:
    """The Orbit port as a virtual hub-view: one row per watch that is reachable
    over the air RIGHT NOW. It is a live view of which watches have WiFi up — so
    you can see which ones can be unplugged from USB and still be reached — not a
    roster of every watch ever launched into orbit.

    A member that is not currently reachable is NOT listed (moWerk, 2026-12-27:
    "it was never supposed to show watches that are not actively in orbit"). That
    covers a watch brought down on purpose (landed), one that has simply dropped
    off WiFi, and a docked watch whose radios are off — its USB port row already
    shows it is present. A docked watch that IS reachable stays listed
    (docked=True): that is the "unplug me and I'm still here" case the view
    exists for.

    Reachability is a pure cache read (orbit.is_reachable_cached), battery and
    geometry come from last_seen — no probe, no block on the status path. The
    cache is fed by launch/rescan and by the warmer's orbit probe; while that
    probe is disabled the view reflects only reachability confirmed by an
    explicit launch or rescan.

    Emitted even with NO rows: the section header carries the launch-by-IP input,
    so hiding the empty section hid the only way to (re)populate it — after the
    0.9 rig-test data reset the whole feature looked deleted (2026-07-26). The
    frontend has always had the empty-state row for this."""
    members = orbit_members(cfg)
    # Which members are the watches currently connected here? A watch's
    # over-the-air identity and its USB one are different strings -- sol is
    # 4C111JEAYW00RJ over SSH and 0123456789ABCDEF over USB -- so asking
    # "is this member's serial connected" misses every mirrored watch and
    # leaves it listed as an away watch that has gone offline.
    docked_members = set()
    for s in on_rig_serials:
        m = orbit_member_for(cfg, s)
        if m and m.get("serial"):
            docked_members.add(m["serial"])
    rows: list[dict] = []
    for serial, member in members.items():
        if not isinstance(member, dict):
            continue
        reachable = orbit.is_reachable_cached(serial)
        # The row is the live claim "you can reach this over the air right now",
        # so a member that is not reachable is not listed at all — whether it is
        # docked (its port row already shows it is present), landed (radios off),
        # or simply off WiFi. Only a currently-reachable watch earns a row.
        if not reachable:
            continue
        docked = serial in on_rig_serials or serial in docked_members
        cached = last_seen.get(serial) or {}
        machine = member.get("codename") or find_codename_for_serial(cfg, serial)
        observed = {"resolution": member.get("resolution")}
        display = exact_codename(machine, observed) if machine else (machine or serial)
        rows.append({
            "codename": display, "machine": machine, "serial": serial,
            "orbit": True, "empty": False,
            # Also sitting on a rig port right now (reachable both ways). The
            # flag lets the UI mark this as the "unplug me and I'm still here"
            # case rather than a watch that lives only over the air.
            "docked": docked,
            # The identity the watch's PORT row shows, when the two are linked.
            # A watch answers different serials on different channels, and the
            # one worth displaying is the one a user can match against the rig.
            "docked_serial": member.get("docked_serial"),
            # Brought down on purpose: its radios were switched off from here.
            # A landed watch is not reachable, so it is not listed; the flag is
            # carried only for a member that still answers while flagged.
            "landed": bool(member.get("landed")),
            "ip": member.get("ip"),
            # A reachable orbiting watch is a live SSH link, so the row and the
            # Control Center treat it exactly like a docked SSH watch.
            "adb": "ssh" if reachable else None,
            "reachable": reachable,
            # Reachable: the warmer's WiFi reading is live (coloured gauge).
            # Off WiFi: no live value — the row shows the last-known one stale.
            "battery": cached.get("battery") if reachable else None,
            "battery_cached": cached.get("battery"),
            "last_live_ts": cached.get("last_live_ts"),
            "geometry": cached.get("geometry"),
            "added": member.get("added"),
        })
    rows.sort(key=lambda r: (r["codename"] or "").lower())
    return {"location": "orbit",
            # Names the LINKS this section covers, not a vague proximity:
            # a watch is here because something answered it, and BT debug mode
            # is the second such link (see the BT-as-an-Orbit-link decision).
            "description": "watches on WiFi or BT debug mode",
            "ports": rows, "virtual": True, "hidden": False}


def _persist_exact_codenames(detected: dict) -> None:
    """Store newly-learned exact codenames in the config, once, under the lock.
    record_exact_codename is change-gated, so a fleet whose identities are all
    known writes nothing — the save happens only when something actually
    changed this pass."""
    if not detected:
        return
    try:
        with _config_lock:
            cfg = load_config()
            changed = False
            for serial, exact in detected.items():
                changed = record_exact_codename(cfg, serial, exact) or changed
            if changed:
                save_config(cfg)
    except OSError as exc:
        # Learning an exact codename is bookkeeping; the fleet view is the
        # product. This runs at the very END of building the status document,
        # so a full disk here used to throw away a complete, correct answer and
        # blank every watch in the UI — recurring on every 2s refresh for as
        # long as the disk stayed full, which is exactly when an operator most
        # needs to see the rig.
        log.warning("could not persist exact codenames: %s", exc)


