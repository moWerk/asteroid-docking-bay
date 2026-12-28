# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: 2026 Timo Könnecke (moWerk) <mo@mowerk.net>
# SPDX-FileCopyrightText: 2023 Ed Beroset <beroset@ieee.org>
"""argparse commands and the CLI entry point."""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import time
from pathlib import Path

from .util import log, setup_logging
from .adb import (_adb_state, adb_devices,
                  get_battery_level, get_watch_codename)
from .config import (CONFIG_FILE, ChargeConfig, charge_config, flash_config,
                     _resolve_targets, _store_smart_verdict, AmbiguousTargetError,
                     find_port_for_codename, find_ports_for_target,
                     find_serial_for_codename, resolve_single_port,
                     find_serial_for_loc_port, is_port_smart, is_slot_smart,
                     exact_codename_for_serial, hub_name_for, load_config,
                     register_hubs, save_config, seed_hub_names)
from .usb import (hub_vendors, test_port_power_switching,
                  discover_hubs, uhubctl_get_power, uhubctl_set_power)
from .events import event_log
from .fastboot import _fastboot_devices
from .ops import _flash_one_watch, charge_to_target
from . import oplock
from .tasks import active_op_on_slot
from .watchctl import wait_for_adb


def cmd_log(args, cfg: dict):
    """Record an externally-driven event on a watch's timeline.

    Flashes, boots and bench sessions run by other tools and sessions are
    invisible to the per-watch log, which leaves unexplained gaps ("why did
    this watch's uptime reset four times today?"). This lets an outside
    driver keep the history complete.

    Injected events are typed `external`, never a reading, so they cannot be
    mistaken for measured data — and they deliberately break the standby-drain
    chain, because an interval containing bench work was not passive standby.
    """
    codename = args.codename
    serial = args.serial or find_serial_for_codename(cfg, codename)
    if not serial:
        log.error("%s: no serial known — run 'discover', or pass --serial",
                  codename)
        return 1
    seats = [(hub["location"], port_str)
             for hub in cfg.get("hubs", [])
             for port_str, cname in (hub.get("ports") or {}).items()
             if cname.lower() == codename.lower()]
    if len(seats) > 1 and not args.serial:
        # Config keys on the MACHINE/image name, which several physically
        # different watches can share (tunny ships the skipjack image), so a
        # bare codename can be ambiguous. Say so rather than writing the note
        # to an arbitrary one of them.
        log.warning("%s is mapped to %d ports (%s) — logging against serial %s; "
                    "pass --serial to choose explicitly",
                    codename, len(seats),
                    ", ".join(f"{loc}:p{p}" for loc, p in seats), serial)
    event_log.log(serial, codename, "external",
                  note=args.message, source=args.source)
    print(f"{codename} ({serial}): logged \u2014 {args.message}")
    return 0


def cmd_compare_dumps(args, cfg: dict):
    """Verify a dump by comparing it with a second one, per partition.

    The method the dump manifest prescribes, made re-runnable. It was carried
    out once by hand for sol — 81 partitions, all matching — but the script
    that did it was never kept, so the check existed only as a report.

    Reads two local files and nothing else: no watch, no bus, no power.
    """
    from . import stockrom
    r = stockrom.compare_dumps(args.dump_a, args.dump_b)
    if not r.get("ok"):
        log.error("%s", r.get("error", "comparison failed"))
        return 1
    if getattr(args, "json", False):
        print(json.dumps(r, indent=2))
        return 0

    for part in r["partitions"]:
        mark = "same" if part["same"] else "DIFFERS"
        print(f"  {part['name']:<26} {part['mib']:>9.1f} MiB  {mark:<8} "
              f"{part['class']}")
    print()
    print(f"{r['same_count']} of {len(r['partitions'])} partitions identical")
    if r["expected_differ"]:
        # Not a fault: a dump taken while the watch runs cannot have a stable
        # userdata, and per-device state moves too.
        print(f"expected to differ (live filesystem / per-device state): "
              f"{', '.join(r['expected_differ'])}")
    if r["truncated"]:
        print(f"TRUNCATED — one image ends inside: {', '.join(r['truncated'])}")
    if r["differ"]:
        print(f"UNEXPECTED — these should have matched: {', '.join(r['differ'])}")
        print("A quiescent partition differing means the copy is unreliable, "
              "not that the watch changed.")
        return 2
    return 0


def cmd_serve(args, cfg: dict):
    """Start the web UI (bottle imported lazily inside webapp.serve)."""
    from .webapp import serve
    serve(args, cfg)


def cmd_serve_backend(args, cfg: dict):
    """Start the RPC backend: the host-touching half of the container split.
    Owns the operations (resume + cache warmer) and serves the op table over
    a token-gated socket. No bottle dependency."""
    import signal
    import threading
    from .rpc import RpcServer, load_token
    from . import rpcops
    from .usb import _sysfs_switch_mode
    from .ops import _background_warmer, _resume_persisted_tasks

    token = load_token(args.token_file)
    if not token:
        log.error("serve-backend requires a token: pass --token-file PATH "
                  "or set ADB_RPC_TOKEN")
        sys.exit(1)

    # As container PID 1 the default signal dispositions don't apply —
    # without a handler, SIGTERM is ignored and every stop waits for the
    # runtime's kill timeout.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    _resume_persisted_tasks()
    threading.Thread(target=_background_warmer, daemon=True).start()
    log.info("Port switching: %s", _sysfs_switch_mode(cfg))
    log.info("RPC backend starting on %s:%d", args.host, args.port)
    try:
        RpcServer(args.host, args.port, token, rpcops.DISPATCH).serve_forever()
    except KeyboardInterrupt:
        log.info("RPC backend stopped.")


def cmd_status(args, cfg: dict):
    if getattr(args, "json", False):
        # Serve the SAME document the web UI renders, rather than a second
        # status implementation that can drift from it. It already resolves
        # fastboot, exact codenames, cached batteries and running ops.
        from . import rpcops
        print(json.dumps(rpcops.DISPATCH._data["status.get"]({}), indent=2))
        return
    devices = adb_devices()
    # A watch in the bootloader is absent from `adb devices`, so consulting
    # only adb reported it as "--" — indistinguishable from unplugged. During
    # a flash cycle that reads as "gone" when it is in fact sitting in
    # fastboot waiting, which is exactly the wrong conclusion.
    fb_devices = _fastboot_devices()
    rows: list[tuple] = []
    seen_serials: set[str] = set()
    has_dumb_port = False

    for hub in cfg.get("hubs", []):
        loc = hub["location"]
        for port_str, codename in sorted(hub.get("ports", {}).items(), key=lambda x: int(x[0])):
            port = int(port_str)
            power = uhubctl_get_power(loc, port)
            power_str = "ON " if power is True else ("OFF" if power is False else "---")

            smart = hub.get("port_smart", {}).get(port_str)
            if smart is True:
                smart_str = "yes"
            elif smart is False:
                smart_str = "NO!"
                has_dumb_port = True
            else:
                smart_str = "?"

            serial = find_serial_for_codename(cfg, codename)
            if serial and serial in fb_devices:
                adb_state = "fastboot"
            else:
                adb_state = (_adb_state(devices, serial) or "--") if serial else "--"
            if serial:
                seen_serials.add(serial)

            battery_str = "--"
            if adb_state == "device":
                level = get_battery_level(serial)
                battery_str = f"{level}%" if level is not None else "err"

            exact = exact_codename_for_serial(cfg, serial)
            shown = exact or codename
            rows.append((shown, f"{loc}:p{port}", power_str, smart_str, adb_state, battery_str))

    # Show ADB-visible watches not yet mapped to a hub port.
    for serial in devices:
        if serial in seen_serials:
            continue
        codename = cfg.get("serials", {}).get(serial) or get_watch_codename(serial) or serial
        # adb_devices() values are per-device dicts now, so pull the state
        # string through _adb_state like the mapped path above — formatting the
        # raw dict into the table column raises TypeError (cli.py:216).
        adb_state = _adb_state(devices, serial) or "--"
        rows.append((codename, "(unmapped)", "---", "--", adb_state, "--"))

    if not rows:
        print("No watches configured.  Run: asteroid-docking-bay map")
        return

    hdr = f"{'WATCH':<16}  {'PORT':<14}  {'POWER':<5}  {'SMART':<5}  {'ADB':<14}  BATTERY"
    sep = "-" * len(hdr)
    print(hdr)
    print(sep)
    for name, port, power, smart, adb, bat in rows:
        print(f"{name:<16}  {port:<14}  {power:<5}  {smart:<5}  {adb:<14}  {bat}")

    if has_dumb_port:
        print("\nNOTE: ports marked 'NO!' do not support power switching.")
        print("      Power on/off commands have no effect. Move to a smart hub port,")
        print("      or re-run 'asteroid-docking-bay test-ports' to recheck.")


def _busy_guard(codename: str, loc: str, port: int) -> bool:
    """True (and complains) when an operation owns this port.

    The CLI talks to the hardware directly rather than through the op table,
    so the web UI's protection does not cover it — and the registries live in
    the web service's memory, invisible here. active_op_on_slot falls through
    to the durable task store, which is the view a separate process has.

    This matters because a charge/drain/workbench does not fail loudly when
    disturbed: it keeps reporting, with falsified numbers. A drain test whose
    port is powered mid-run recharges the watch and quietly invents its own
    result — five hours of readings were destroyed exactly this way.
    """
    # The operation LOCK first, because it is the claim a separate process can
    # actually see: it lives in the config file, so it is readable here whether
    # or not the web service is running. It is what a dump, a wanze run or a
    # flash holds, and none of those appear in the task registries below — so
    # without this an interactive `off` or `cycle` cut VBUS underneath a
    # running 4 GB dump, which is the failure the lock exists to prevent.
    # (The systemd charge timer already covered this from the other side, via
    # `held` in /api/status — but only while the web service is up.)
    cfg = load_config()
    lock = oplock.held(cfg, find_serial_for_loc_port(cfg, loc, port))
    if lock:
        log.error("%s: this watch is held: %s — refusing.\n"
                  "  Release it first, or wait for it to expire.",
                  codename, oplock.describe(lock))
        return True
    kind = active_op_on_slot(f"{loc}:{port}")
    if kind is None:
        return False
    log.error("%s: a %s operation owns %s:p%d — refusing.\n"
              "  Stop it first (web UI, or '%s stop'), otherwise its readings "
              "are silently corrupted.", codename, kind, loc, port, kind)
    return True


def _label(d: dict) -> str:
    """How to name a resolved port in output: the exact codename if known,
    else the image name, else the serial."""
    return d.get("exact") or d.get("machine") or d.get("serial") or "?"


def _target_ports(codename_arg: str, cfg: dict) -> "list[dict]":
    """Port descriptors for a CLI target. 'all' expands to every configured
    port; anything else resolves to exactly one, addressed by serial, exact
    codename, or a unique image name. A shared image name raises
    AmbiguousTargetError (caught in main and shown as a pick-one message) —
    never a silent first-match, which on a power command is a foot-gun."""
    if codename_arg == "all":
        return find_ports_for_target(cfg, "all")
    d = resolve_single_port(cfg, codename_arg)
    if d is None:
        log.error("%s: no watch by that serial, exact codename, or image name",
                  codename_arg)
        return []
    return [d]


def cmd_on(args, cfg: dict):
    for d in _target_ports(args.codename, cfg):
        loc, port, label = d["loc"], d["port"], _label(d)
        smart = is_slot_smart(cfg, loc, port)
        if smart is False:
            log.warning("%s: port is NOT power-switchable — command will have no effect", label)
        elif smart is None:
            log.warning("%s: port switching not tested — run 'test-ports' to verify", label)
        if _busy_guard(label, loc, port):
            continue
        log.info("%s: powering on hub %s port %d", label, loc, port)
        uhubctl_set_power(loc, port, True)
        print(f"{label}: hub {loc} port {port} → ON")


def cmd_off(args, cfg: dict):
    targets = _target_ports(args.codename, cfg)

    if args.codename == "all" and not args.force:
        ans = input(f"Power off ALL {len(targets)} configured watches? [y/N] ").strip().lower()
        if ans != "y":
            print("Aborted.")
            return

    for d in targets:
        loc, port, label = d["loc"], d["port"], _label(d)
        smart = is_slot_smart(cfg, loc, port)
        if smart is False:
            # Aborting here is important: silently failing to power off a port
            # would leave the user thinking the watch is off when it is still on.
            log.error(
                "%s: port is NOT power-switchable — refusing 'off' to avoid confusion.\n"
                "  The watch would remain powered on. Move it to a smart hub port.",
                label,
            )
            continue
        if smart is None:
            log.warning("%s: port switching not tested — run 'test-ports' to verify first", label)
        if _busy_guard(label, loc, port):
            continue
        log.info("%s: powering off hub %s port %d", label, loc, port)
        uhubctl_set_power(loc, port, False)
        print(f"{label}: hub {loc} port {port} → OFF")


def cmd_cycle(args, cfg: dict):
    wait = args.wait
    for d in _target_ports(args.codename, cfg):
        loc, port, label = d["loc"], d["port"], _label(d)
        smart = is_slot_smart(cfg, loc, port)
        if smart is False:
            log.error(
                "%s: port is NOT power-switchable — cycle has no effect. Skipping.",
                label,
            )
            continue
        if smart is None:
            log.warning("%s: port switching not tested — run 'test-ports' to verify first", label)
        if _busy_guard(label, loc, port):
            continue
        log.info("%s: cycling hub %s port %d (off for %ds)", label, loc, port, wait)
        uhubctl_set_power(loc, port, False)
        print(f"{label}: OFF — waiting {wait}s…", flush=True)
        time.sleep(wait)
        uhubctl_set_power(loc, port, True)
        print(f"{label}: ON")


def cmd_charge(args, cfg: dict):
    """Manual one-time charge cycle, bypassing the low_threshold check.
    Charges to high_threshold unless --duration forces a timed charge."""
    charge_cfg = charge_config(cfg)
    for codename in _resolve_targets(args.codename, cfg):
        _charge_one(codename, cfg, charge_cfg,
                    duration_minutes=args.duration, force=True)


def _charge_one(
    codename: str,
    cfg: dict,
    charge_cfg: ChargeConfig,
    duration_minutes: int | None = None,
    force: bool = False,
) -> bool:
    """
    Power on a watch and charge it, then power off.
    Returns True on success, False if the port is not mapped.

    Default is charge-to-target: poll the battery and stop at high_threshold.
    An explicit duration_minutes forces a timed charge instead.  If the port
    is confirmed non-smart, power cycling is skipped but ADB is still used to
    read the battery level (useful even without switching capability).
    """
    loc, port = find_port_for_codename(cfg, codename)
    if loc is None:
        log.error("%s: not mapped to any hub port", codename)
        return False

    # Charging POWERS THE PORT, so it is subject to the same claim check as
    # `on` / `off` / `cycle`. It had none at all: not the operation lock, and
    # not the task store — so `charge <watch>` during a dump cut the transfer,
    # and during a drain test it recharged the watch mid-run and let the test
    # go on to invent a result. That second failure is the one _busy_guard was
    # written for, and this was the path still walking around it.
    #
    # Only the interactive path reaches here. The systemd timer
    # (cmd_check_charge) is a separate entry point and is guarded from the
    # other side by _web_busy_slots, which reads `held` from /api/status.
    if _busy_guard(codename, loc, port):
        return False

    smart = is_port_smart(cfg, codename)
    can_switch = smart is not False

    high = charge_cfg.high_threshold

    if not can_switch:
        log.warning(
            "%s: port is NOT power-switchable — skipping power cycle, battery check only",
            codename,
        )
    else:
        if smart is None:
            log.warning("%s: port switching not tested — proceeding, but verify with 'test-ports'", codename)
        log.info("%s: starting charge cycle (hub %s port %d)", codename, loc, port)
        uhubctl_set_power(loc, port, True)

    serial = wait_for_adb(codename, cfg, charge_cfg)

    if serial:
        level = get_battery_level(serial)
        if level is not None:
            log.info("%s: battery at %d%%", codename, level)
            if not force and level >= high:
                log.info("%s: already at %d%% (≥%d%%), skipping charge", codename, level, high)
                if can_switch:
                    uhubctl_set_power(loc, port, False)
                return True
    elif not can_switch:
        log.warning("%s: ADB unavailable and port is non-smart — nothing to do", codename)
        return True

    if can_switch:
        if duration_minutes is not None:
            log.info("%s: timed charge for %d minutes…", codename, duration_minutes)
            time.sleep(duration_minutes * 60)
            if serial:
                level_after = get_battery_level(serial)
                if level_after is not None:
                    log.info("%s: battery now at %d%% after charging", codename, level_after)
        else:
            charge_to_target(codename, serial, charge_cfg, loc, port)

        uhubctl_set_power(loc, port, False)
        log.info("%s: port powered off, charge cycle complete", codename)

    return True


def _web_busy_slots(host: str = "127.0.0.1", port: int = 8080) -> set:
    """Slots the running web service is actively operating on (charge / drain /
    workbench / flash) or holding under an operation lock, read from its
    /api/status. Empty when the web service isn't up — then the timer runs
    standalone as before. This is the decision-level handoff: flock serialises
    bus access, but only this stops the timer from waking a watch the web
    service is mid-drain on.

    The operation lock matters most here, and it is the reason this reads
    `held`: this timer is a SEPARATE process fired by systemd, unattended, and
    it powers ports on and cuts them off again. The in-process guards in the web
    service cannot see it, so without this a periodic check would happily cut
    VBUS underneath a running 4 GB dump."""
    import json as _json
    import urllib.request
    try:
        with urllib.request.urlopen(
                f"http://{host}:{port}/api/status", timeout=3) as resp:
            data = _json.load(resp)
    except Exception:
        return set()
    busy = set()
    for hub in data.get("hubs", []):
        for p in hub.get("ports", []):
            if (p.get("charging_active") or p.get("flashing")
                    or p.get("held")
                    or (p.get("drain") or {}).get("active")
                    or (p.get("workbench") or {}).get("active")):
                busy.add(f"{hub['location']}:{p['port']}")
    return busy


def cmd_check_charge(args, cfg: dict):
    """
    Periodic charge check — called by the systemd timer.

    For each configured watch:
      - Wake it (power on).
      - Wait for ADB.
      - If battery < low_threshold: charge to high_threshold
        (charge_to_target; blind charge_duration_minutes fallback).
      - Power back off.
    Watches that are already powered on have their battery checked in-place;
    if they are above high_threshold they are powered down.
    """
    charge_cfg = charge_config(cfg)
    low = charge_cfg.low_threshold
    high = charge_cfg.high_threshold

    log.info("Periodic charge check starting")

    # Defer to a running web service: skip any watch it is actively operating
    # on, so the timer never wakes/charges a watch mid-drain or mid-workbench.
    busy_slots = _web_busy_slots(getattr(args, "host", "127.0.0.1"),
                                 getattr(args, "port", 8080))
    if busy_slots:
        log.info("web service busy on %d slot(s) — deferring those",
                 len(busy_slots))

    for hub in cfg.get("hubs", []):
        loc = hub["location"]
        for port_str, codename in hub.get("ports", {}).items():
            port = int(port_str)
            if f"{loc}:{port}" in busy_slots:
                log.info("%s: %s:%d busy in web service — deferring",
                         codename, loc, port)
                continue
            smart = hub.get("port_smart", {}).get(port_str)
            if smart is False:
                log.info(
                    "%s: skipping — port %s:%d is not power-switchable",
                    codename, loc, port,
                )
                continue
            if smart is None:
                log.warning(
                    "%s: port switching not tested — proceeding but results may be unreliable. "
                    "Run 'test-ports' to verify.",
                    codename,
                )
            power_was_on = uhubctl_get_power(loc, port)

            # Adaptive cadence: if the watch is off and its observed standby
            # drain projects it is not yet near low_threshold, skip waking it.
            if charge_cfg.adaptive_cadence and not power_was_on:
                known_serial = find_serial_for_loc_port(cfg, loc, port)
                due = event_log.next_due_ts(known_serial, codename, cfg)
                if due is not None and time.time() < due:
                    rate = event_log.standby_loss_rate(known_serial, codename) or 0
                    log.info("%s: not due — skipping (next in ~%.0f h, "
                             "standby %.2f%%/h)", codename,
                             (due - time.time()) / 3600, rate)
                    continue

            if not power_was_on:
                log.info("%s: waking to check battery", codename)
                uhubctl_set_power(loc, port, True)

            serial = wait_for_adb(codename, cfg, charge_cfg)

            if serial is None:
                if not power_was_on:
                    # Left powered on — operator should inspect.
                    log.warning(
                        "%s: ADB unavailable after wake — leaving port ON for manual check",
                        codename,
                    )
                continue

            level = get_battery_level(serial)
            if level is None:
                log.warning("%s: could not read battery level — leaving port state unchanged", codename)
                continue

            log.info("%s: battery at %d%%", codename, level)
            event_log.log(serial, codename, "check_reading", pct=level)

            if level >= high and power_was_on:
                log.info("%s: at %d%% (≥%d%%), powering off", codename, level, high)
                uhubctl_set_power(loc, port, False)
            elif level < low:
                log.info("%s: at %d%% (<%d%%), charging to %d%%", codename, level, low, high)
                charge_to_target(codename, serial, charge_cfg, loc, port)
                uhubctl_set_power(loc, port, False)
                log.info("%s: port powered off", codename)
            else:
                log.info("%s: battery OK (%d%% — between %d%%–%d%%)", codename, level, low, high)
                if not power_was_on:
                    uhubctl_set_power(loc, port, False)
                    log.info("%s: port powered off (was off before check)", codename)

    log.info("Periodic charge check complete")


def cmd_flash_all(args, cfg: dict):
    """
    Flash AsteroidOS nightlies to all (or a specified) configured watches.

    For each watch in sequence:
      1. Download + verify nightly images (cached; skips if already current).
      2. Power on the hub port.
      3. Wait for ADB.  If the watch is in SSH/RNDIS mode, alert the user.
      4. adb reboot bootloader.
      5. Wait for fastboot device.
      6. fastboot flash userdata + boot, then fastboot continue.
      7. Remove stale SSH known_hosts entries for the next SSH session.
    """
    targets = _resolve_targets(args.codename, cfg)
    if not targets:
        print("No watches configured. Run: asteroid-docking-bay map")
        return

    dry_run   = args.dry_run
    local_dir = Path(args.local) if args.local else None
    flash_cfg = flash_config(cfg)
    if args.download_dir:
        flash_cfg = dataclasses.replace(flash_cfg, download_dir=args.download_dir)

    print()
    print("   ✨  ⋆  ˚  ✦   asteroid-docking-bay   ✦  ˚  ⋆  ✨")
    print("   ──────────────── flash sequence ─────────────────")
    print(f"          {len(targets)} watch(es) queued  {'[DRY RUN]' if dry_run else ''}")
    print()

    results: dict[str, str] = {}
    for codename in targets:
        loc, port = find_port_for_codename(cfg, codename)
        if loc is not None:
            print(f"\n── {codename}  (hub {loc} port {port}) ──")
        results[codename] = _flash_one_watch(
            codename, cfg, flash_cfg,
            dry_run=dry_run,
            local_dir=local_dir,
            channel=getattr(args, "channel", None),
            force_dl=args.force_download,
        )

    print("\n=== Flash results ===\n")
    for codename, result in results.items():
        icon = "✓" if result == "ok" else "✗"
        print(f"  {icon}  {codename:<16}  {result}")
    if any(r != "ok" for r in results.values()):
        print("\nFailed watches remain powered on for manual inspection.")



def cmd_map(args, cfg: dict):
    """
    Map the hub topology: register every USB2-side hub so it and its ports
    appear in the UI, and auto-name the physical boxes. No power is switched and
    no watches are probed — watches are detected live as they dock, and a port's
    PPPS switchability is verified at runtime the first time it is toggled with a
    watch present. Existing watch mappings and per-port verdicts are preserved.
    """
    print()
    print("   \u2728  \u22c6  \u02da  \u2726   asteroid-docking-bay   \u2726  \u02da  \u22c6  \u2728")
    print("   \u2500\u2500\u2500\u2500\u2500\u2500 hub topology mapping \u2500\u2500\u2500\u2500\u2500\u2500")
    print()

    # From sysfs, NOT uhubctl: uhubctl reports only hubs that can switch port
    # power, so a non-PPPS box (the Sabrent's Genesys chips) was invisible here
    # and could not be registered at all. discover_hubs() already keeps to the
    # USB 2.0 side, since watches never enumerate on the 3.x bus.
    found = discover_hubs()
    # Chipset-internal hubs carry no sockets; registering them would add rows
    # no watch can ever appear on. Reported rather than silently dropped.
    hubs = [hub for hub in found if not hub.get("internal")]
    skipped = [hub for hub in found if hub.get("internal")]
    if not hubs:
        print("No USB hubs found in sysfs.")
        print("See udev/70-asteroid-docking-bay.rules for permission setup.")
        return

    switchable = sum(1 for hub in hubs if hub.get("ppps"))
    print(f"Found {len(hubs)} hub(s), {switchable} of them power-switchable:")
    for hub in hubs:
        flag = "ppps" if hub.get("ppps") else "no ppps"
        print(f"  {hub['location']:12}  {hub['description'] or '(no product string)':44}"
              f"  ({len(hub['ports'])} ports, {flag})")
    if switchable < len(hubs):
        print("\n  Hubs without PPPS are registered so their watches appear and")
        print("  can be worked with; their power controls stay inert, because")
        print("  nothing on the host can cut VBUS on them.")
    for hub in skipped:
        print(f"\n  Skipped {hub['location']} — chipset-internal hub "
              f"({len(hub['ports'])} ports, no physical sockets).")

    # (Re)register each hub, preserving everything already learned for it — watch
    # mappings, per-port smart verdicts, socket labels, excludes — and refreshing
    # only the advertised ppps flag. Config entries for hubs not in this scan
    # (temporarily unplugged) are kept untouched.
    register_hubs(cfg, hubs)

    # Auto-name the physical boxes (idempotent — only fills an unset map).
    if seed_hub_names(cfg, hub_vendors()):
        print(f"\nNamed physical hubs: {cfg['hub_names']}")

    save_config(cfg)

    print("\n=== Mapped hubs ===")
    for hub in sorted(cfg["hubs"], key=lambda h: h["location"]):
        name = hub_name_for(cfg, hub["location"])
        label = f"[{name}] " if name else ""
        mapped = len(hub.get("ports", {}))
        print(f"  {label}{hub['location']:14}  {mapped} watch(es) mapped")
    print(f"\nConfig saved to {CONFIG_FILE}")
    print("Watches show up live as they dock; PPPS is verified per port at runtime.")
    print("Run 'asteroid-docking-bay status' to verify.")


def cmd_test_ports(args, cfg: dict):
    """
    Re-test per-port power switching for all configured ports (or a specific watch).
    Updates the config with the results.  Useful after moving watches between ports
    or if the initial 'map' test was skipped.
    """
    wanted = _resolve_targets(args.codename, cfg)
    if not wanted:
        print("No watches configured. Run: asteroid-docking-bay map")
        return

    # Iterate mapped ports, not codenames: a codename can be mapped on more
    # than one port (two units of the same watch), and a per-codename lookup
    # only ever finds the first.
    targets = [(hub["location"], int(p), cn)
               for hub in cfg.get("hubs", [])
               for p, cn in hub.get("ports", {}).items()
               if cn in wanted]

    print(f"Testing per-port power switching for: "
          f"{', '.join(f'{cn}@{loc}:p{port}' for loc, port, cn in targets)}")
    print("Each port is toggled off then on (up to ~30 s per port).\n")

    results: list[tuple[str, str, int, bool, str]] = []

    for loc, port, codename in targets:
        print(f"  {codename} (hub {loc} port {port})… ", end="", flush=True)
        try:
            smart, msg = test_port_power_switching(
                loc, port, find_serial_for_loc_port(cfg, loc, port))
        except RuntimeError as e:
            smart, msg = False, str(e)

        icon = ("SMART  [OK]" if smart
                else "NOT SMART [!!]" if smart is False else "UNVERIFIED [?]")
        print(f"{icon}  — {msg}")
        results.append((codename, loc, port, smart, msg))

        for hub in cfg.get("hubs", []):
            if hub["location"] == loc:
                _store_smart_verdict(hub, port, smart)
                break

    if results:
        save_config(cfg)
        print(f"\nResults saved to {CONFIG_FILE}")

        non_smart = [(c, loc, p) for c, loc, p, s, _ in results if s is False]
        if non_smart:
            print("\nNOT power-switchable:")
            for codename, loc, port in non_smart:
                print(f"  • {codename} (hub {loc} port {port})")
            print("Battery management requires moving these watches to a smart hub port.")


def cmd_discover(args, cfg: dict):
    """Scan for ADB-connected watches and show codename + serial."""
    print("Scanning for ADB-connected watches…\n")
    devices = adb_devices()
    if not devices:
        print("No ADB devices found.")
        return

    print(f"{'SERIAL':<24}  {'STATE':<14} {'USB':<12} {'ASTEROID':<10} CODENAME")
    print("-" * 74)
    for serial, state in sorted(devices.items()):
        usb = codename = "--"
        asteroid = False
        if state['status'] == "device":
            usb = state.get('usb', '--')
            try:
                codename = state['product']
            except KeyError:
                codename = get_watch_codename(serial)
                if codename:
                    asteroid = True
                else:
                    codename = "--"
        known = cfg.get("serials", {}).get(serial)
        if known and known != codename:
            codename += f"  (config: {known})"
        print(f"{serial:<24}  {state['status']:<14} {usb:<12} {asteroid!s:10} {codename}")



# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        prog="asteroid-docking-bay",
        description="USB hub power manager for AsteroidOS smartwatches",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Hub mapping:    asteroid-docking-bay map\n"
            "Quick start:    asteroid-docking-bay status\n"
            "Config file:    ~/.config/asteroid-docking-bay/config.json\n"
        ),
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="verbose/debug output")

    sub = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)

    p_cmp = sub.add_parser("compare-dumps",
                           help="verify a dump against a second one, per partition")
    p_cmp.add_argument("dump_a", help="first whole-disk dump")
    p_cmp.add_argument("dump_b", help="second dump of the SAME watch")
    p_cmp.add_argument("--json", action="store_true",
                       help="emit the full comparison as JSON")

    p_st = sub.add_parser("status",
                          help="show all watches: port, power, ADB state, battery")
    p_st.add_argument("--json", action="store_true",
                      help="emit the full status document as JSON (same data "
                           "the web UI uses) for scripts and agents")

    p_on = sub.add_parser("on", help="power on a watch's USB port")
    p_on.add_argument("codename", help="watch codename, or 'all'")

    p_off = sub.add_parser("off", help="power off a watch's USB port")
    p_off.add_argument("codename", help="watch codename, or 'all'")
    p_off.add_argument("-f", "--force", action="store_true", help="skip confirmation for 'all'")

    p_cy = sub.add_parser("cycle", help="power-cycle a watch's USB port")
    p_cy.add_argument("codename", help="watch codename, or 'all'")
    p_cy.add_argument("--wait", type=int, default=5, metavar="SEC",
                      help="seconds to leave port off (default: 5)")

    p_ch = sub.add_parser("charge", help="manual one-time charge cycle (ignores high_threshold)")
    p_ch.add_argument("codename", help="watch codename, or 'all'")
    p_ch.add_argument("--duration", type=int, metavar="MIN",
                      help="charge duration in minutes (overrides config)")

    sub.add_parser(
        "check-charge",
        help="periodic charge check — run by systemd timer, safe to run manually",
    )

    sub.add_parser("map", help="interactive wizard: assign codenames, test switching, discover serials")

    p_tp = sub.add_parser(
        "test-ports",
        help="re-test per-port power switching for configured ports",
    )
    p_tp.add_argument(
        "codename", nargs="?", default="all",
        help="watch codename, or 'all' (default)",
    )

    p_lg = sub.add_parser(
        "log", help="record an external event on a watch's timeline")
    p_lg.add_argument("codename")
    p_lg.add_argument("message", help="what happened, e.g. 'flashed asteroid-image 20260719'")
    p_lg.add_argument("--source", default="external",
                      help="who is logging (e.g. 'ui-track session')")
    p_lg.add_argument("--serial", help="disambiguate when a codename maps to several watches")

    sub.add_parser("discover", help="scan for ADB-connected watches and show codenames")

    p_sv = sub.add_parser("serve", help="start the web UI (requires the bottle package)")
    p_sv.add_argument(
        "--host", default="127.0.0.1", metavar="HOST",
        help="bind address (default: 127.0.0.1)",
    )
    p_sv.add_argument(
        "--port", type=int, default=8080, metavar="PORT",
        help="port to listen on (default: 8080)",
    )
    p_sv.add_argument(
        "--backend", metavar="HOST:PORT",
        help="proxy all operations to a remote RPC backend (split mode) "
             "instead of running them in-process",
    )
    p_sv.add_argument(
        "--token-file", metavar="PATH",
        help="shared secret for --backend (else the ADB_RPC_TOKEN env var)",
    )

    p_sb = sub.add_parser(
        "serve-backend",
        help="start the RPC backend (host-touching half of the container split)",
    )
    p_sb.add_argument("--host", default="127.0.0.1", metavar="HOST",
                      help="bind address (default: 127.0.0.1)")
    p_sb.add_argument("--port", type=int, default=8099, metavar="PORT",
                      help="RPC port to listen on (default: 8099)")
    p_sb.add_argument("--token-file", metavar="PATH",
                      help="file holding the shared secret token "
                           "(else read from the ADB_RPC_TOKEN env var)")

    p_fa = sub.add_parser(
        "flash",
        help="flash AsteroidOS nightlies to all (or a specified) configured watches",
    )
    p_fa.add_argument(
        "codename", nargs="?", default="all",
        help="watch codename, or 'all' (default)",
    )
    p_fa.add_argument(
        "--local", metavar="DIR",
        help="use image files from DIR instead of downloading nightlies",
    )
    p_fa.add_argument(
        "--channel", metavar="RELEASE",
        help="flash a released channel (e.g. 1.0, 2.0, 2.1) instead of the "
             "nightlies. The web UI could already do this and the CLI could "
             "not, so a release flash was only reachable from a browser.",
    )
    p_fa.add_argument(
        "--dry-run", action="store_true",
        help="print fastboot commands without executing them",
    )
    p_fa.add_argument(
        "--force-download", action="store_true",
        help="re-download images even if the cached copy passes SHA512 verification",
    )
    p_fa.add_argument(
        "--download-dir", metavar="DIR",
        help="override the nightly download cache directory",
    )

    args = parser.parse_args()
    setup_logging(args.verbose)
    cfg = load_config()

    dispatch = {
        "status": cmd_status,
        "compare-dumps": cmd_compare_dumps,
        "on": cmd_on,
        "off": cmd_off,
        "cycle": cmd_cycle,
        "charge": cmd_charge,
        "check-charge": cmd_check_charge,
        "map": cmd_map,
        "test-ports": cmd_test_ports,
        "discover": cmd_discover,
        "log": cmd_log,
        "flash": cmd_flash_all,
        "serve": cmd_serve,
        "serve-backend": cmd_serve_backend,
    }

    try:
        # Propagate the command's exit code. It used to be discarded, so a
        # command that returned 1 to say it had failed still exited 0 — `log`
        # with no known serial reported failure to a human and success to
        # `$?`. Anything scripting this tool was reading the wrong answer.
        # None (the common case) means "fine", so `or 0` keeps that.
        sys.exit(dispatch[args.command](args, cfg) or 0)
    except KeyboardInterrupt:
        print("\nInterrupted.")
        sys.exit(1)
    except AmbiguousTargetError as e:
        log.error("%s", e)
        sys.exit(2)
    except RuntimeError as e:
        log.error("%s", e)
        sys.exit(1)


if __name__ == "__main__":
    main()


