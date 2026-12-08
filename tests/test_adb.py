# SPDX-License-Identifier: GPL-3.0-only
"""Pure-logic tests for adb output parsing and per-serial state lookup."""

from asteroid_docking_bay.adb import _adb_state, parse_adb_devices

# Real `adb devices -l` output shapes, incl. beroset's -l extras (#1).
SAMPLE = """List of devices attached
411KPCA0121867         device usb:1-2.3.3.1 product:lenok model:G_Watch_R device:lenok transport_id:7
0393ed6402a24539       device usb:1-2.3.3.2 product:dory transport_id:9
TKQ7N17406001852       offline usb:1-2.3.3.3 transport_id:11
510KPWQ0314577         unauthorized
"""


def test_parse_full_line():
    devices = parse_adb_devices(SAMPLE)
    lenok = devices["411KPCA0121867"]
    assert lenok["status"] == "device"
    assert lenok["usb"] == "1-2.3.3.1"
    assert lenok["product"] == "lenok"
    assert lenok["model"] == "G_Watch_R"


def test_parse_states():
    devices = parse_adb_devices(SAMPLE)
    assert devices["TKQ7N17406001852"]["status"] == "offline"
    assert devices["510KPWQ0314577"]["status"] == "unauthorized"


def test_parse_empty_list():
    assert parse_adb_devices("List of devices attached\n") == {}
    assert parse_adb_devices("") == {}


def test_parse_ignores_noise():
    # Daemon-restart notices precede the header and must not become devices —
    # the pre-0.4 parser turned them into bogus "*" and "List" entries.
    noisy = ("* daemon not running; starting now at tcp:5037\n"
             "* daemon started successfully\n"
             "List of devices attached\n"
             "S1 device usb:1-2\n")
    devices = parse_adb_devices(noisy)
    assert list(devices) == ["S1"]
    # Stray short lines after the header are skipped, not crashed on.
    assert parse_adb_devices("List of devices attached\nX\n") == {}


def test_adb_state_present():
    devices = parse_adb_devices(SAMPLE)
    assert _adb_state(devices, "411KPCA0121867") == "device"
    assert _adb_state(devices, "TKQ7N17406001852") == "offline"


def test_adb_state_absent_is_none():
    # The normal "watch not present yet / went offline" case: must be
    # None-safe, never raise (this crashed once as devices.get(x)['status']).
    assert _adb_state({}, "nope") is None
    assert _adb_state(parse_adb_devices(SAMPLE), "unknown-serial") is None
    assert _adb_state({}, None) is None


def test_adb_state_plain_string_defensive():
    assert _adb_state({"s": "device"}, "s") == "device"


# ── battery_and_screen: parsing + the shell-quoting regression guard ──────────
#
# battery_and_screen packs battery + mce demo-mode state into one round-trip.
# The pipeline (`... | head; echo; mcetool | grep`) MUST run on the watch, not
# the host: _run uses shell=True, so an unquoted command has the host shell
# parse the pipes/semicolons and run `mcetool` on the *host* (where it doesn't
# exist), silently returning (None, False) — a stuck screen that reads "fine".
# This shipped once and was caught only on hardware; the quoting test pins it.

import asteroid_docking_bay.adb as adbmod
from asteroid_docking_bay.adb import battery_and_screen


def _fake_shell(rc, out):
    captured = {}

    def shell(serial, cmd, timeout=8):
        captured["cmd"] = cmd
        return rc, out, ""

    return shell, captured


def test_battery_and_screen_wraps_whole_pipeline_for_device(monkeypatch):
    shell, captured = _fake_shell(0, "100\n---SCR---\nBlank inhibit: stay-on")
    monkeypatch.setattr(adbmod, "adb_shell", shell)
    battery_and_screen("SERIAL")
    cmd = captured["cmd"]
    # The remote command is passed as a single quoted arg so the host shell
    # hands the entire pipeline to the device rather than running mcetool locally.
    assert cmd.startswith('"') and cmd.endswith('"'), cmd
    assert "mcetool" in cmd and "|" in cmd


def test_battery_and_screen_forced(monkeypatch):
    shell, _ = _fake_shell(0, "83\n---SCR---\nBlank inhibit:      stay-on\n---CHG---\nCharging")
    monkeypatch.setattr(adbmod, "adb_shell", shell)
    assert battery_and_screen("S") == (83, True, "Charging")


def test_battery_and_screen_not_forced(monkeypatch):
    shell, _ = _fake_shell(0, "83\n---SCR---\nBlank inhibit:      disabled\n---CHG---\nFull")
    monkeypatch.setattr(adbmod, "adb_shell", shell)
    assert battery_and_screen("S") == (83, False, "Full")


def test_battery_and_screen_no_mce(monkeypatch):
    # Watches without mce (or where the line is absent) read as not-forced.
    shell, _ = _fake_shell(0, "50\n---SCR---\n---CHG---\n")
    monkeypatch.setattr(adbmod, "adb_shell", shell)
    assert battery_and_screen("S") == (50, False, None)


def test_battery_and_screen_prefers_definite_charge_status(monkeypatch):
    # Two supplies report; the definite battery verdict beats a USB "Unknown".
    shell, _ = _fake_shell(0, "70\n---SCR---\n---CHG---\nUnknown\nDischarging")
    monkeypatch.setattr(adbmod, "adb_shell", shell)
    assert battery_and_screen("S") == (70, False, "Discharging")


def test_battery_and_screen_no_battery(monkeypatch):
    shell, _ = _fake_shell(0, "\n---SCR---\nBlank inhibit: stay-on\n---CHG---\nCharging")
    monkeypatch.setattr(adbmod, "adb_shell", shell)
    assert battery_and_screen("S") == (None, True, "Charging")


def test_battery_and_screen_rc_fail(monkeypatch):
    shell, _ = _fake_shell(1, "")
    monkeypatch.setattr(adbmod, "adb_shell", shell)
    assert battery_and_screen("S") == (None, False, None)


# ── _resolve_conn_state: the row connection-state priority (fastboot/ssh) ──────

from asteroid_docking_bay.adb import _resolve_conn_state


def test_conn_state_adb_wins():
    # A live adb status short-circuits everything, and the ssh probe (a sysfs
    # read) must not run for an already-on-adb port.
    calls = []
    assert _resolve_conn_state("device", True, lambda: calls.append(1) or True) == "device"
    assert calls == []


def test_conn_state_offline_is_a_status():
    # 'offline' is a real adb status, not "nothing there" — it wins over fastboot.
    assert _resolve_conn_state("offline", True, lambda: True) == "offline"


def test_conn_state_fastboot():
    assert _resolve_conn_state(None, True, lambda: False) == "fastboot"


def test_conn_state_fastboot_beats_ssh_probe():
    # In the bootloader we never fall through to the ssh probe.
    calls = []
    assert _resolve_conn_state(None, True, lambda: calls.append(1) or True) == "fastboot"
    assert calls == []


def test_conn_state_ssh():
    assert _resolve_conn_state(None, False, lambda: True) == "ssh"


def test_conn_state_nothing():
    assert _resolve_conn_state(None, False, lambda: False) is None


def test_get_battery_level_wraps_command_for_device(monkeypatch):
    # The read command carries a glob (nanohub_fuelgauge-*) and a pipe. It must
    # reach the device as a single quoted arg; unquoted, the host shell expands
    # the glob against the HOST's /sys (BAT0) and the watch gets a path it lacks,
    # so the read returns None and every drain/charge that relies on it silently
    # fails. This regression shipped with the fuel-gauge glob (921b713) and was
    # caught only on hardware — the quoting guard pins it, like the status path's.
    from asteroid_docking_bay.adb import get_battery_level
    shell, captured = _fake_shell(0, "100")
    monkeypatch.setattr(adbmod, "adb_shell", shell)
    assert get_battery_level("SERIAL") == 100
    cmd = captured["cmd"]
    assert cmd.startswith('"') and cmd.endswith('"'), cmd
    assert "*" in cmd and "|" in cmd   # glob + pipe must stay device-side


def test_battery_paths_prefer_fuel_gauge():
    # The named hardware fuel gauge must be read before the generic `battery`
    # node — on some watches `battery` is a separate, miscalibrated source.
    from asteroid_docking_bay.adb import _BATTERY_SYSFS_PATHS
    paths = list(_BATTERY_SYSFS_PATHS)
    fg  = next(i for i, p in enumerate(paths) if "nanohub_fuelgauge" in p)
    bat = next(i for i, p in enumerate(paths) if p.endswith("/battery/capacity"))
    assert fg < bat


def test_maybe_heal_wedged_adb_restarts_only_on_a_persistent_wedge(monkeypatch):
    """The adb server can list nothing while watches are enumerated in adb mode
    (seen live 2026-07-24). maybe_heal_wedged_adb must restart it — but only once
    the wedge PERSISTS across two checks (so a just-plugged watch's enumeration
    race is not a false restart) and at most once per cooldown, since a restart
    briefly drops every watch (audit A2)."""
    import asteroid_docking_bay.adb as adbmod
    from asteroid_docking_bay import config as cfgmod
    from asteroid_docking_bay import usb as usbmod
    ran = []
    monkeypatch.setattr(adbmod, "_run", lambda cmd, **k: (ran.append(cmd), (0, "", ""))[1])
    monkeypatch.setattr(adbmod, "adb_devices_checked", lambda: {})       # server blind
    monkeypatch.setattr(usbmod, "_sysfs_adb_serials", lambda: {"S1"})    # S1 on the bus
    # No locks: the heal consults them now, and reading the host's real config
    # would make this test depend on whether the rig has a dump running.
    monkeypatch.setattr(cfgmod, "load_config", lambda: {})
    monkeypatch.setattr(adbmod, "_prev_adb_missing", set())
    monkeypatch.setattr(adbmod, "_last_adb_heal", 0.0)
    # first check: wedge seen but not yet persistent → no restart
    assert adbmod.maybe_heal_wedged_adb() is False and ran == []
    # second check: still wedged → persistent → restart
    assert adbmod.maybe_heal_wedged_adb() is True
    assert any("kill-server" in c for c in ran) and any("start-server" in c for c in ran)
    # third check within cooldown → no repeat restart
    ran.clear()
    assert adbmod.maybe_heal_wedged_adb() is False and ran == []
    # server now sees S1 → not a wedge
    monkeypatch.setattr(adbmod, "adb_devices_checked", lambda: {"S1": "device"})
    assert adbmod.maybe_heal_wedged_adb() is False


def test_the_adb_heal_will_not_restart_the_server_under_a_held_watch(monkeypatch):
    """A dump streams through the local adb server (`adb -s X exec-out dd`), so
    kill-server severs it mid-copy. The wedge that triggers this heal can be
    spurious — one watch enumerating oddly hides others from the server for two
    checks — and killing a 4 GB read to fix a maybe-wedge is the wrong trade.
    Defer while a watch is held; the TTL bounds the wait."""
    import time as _t

    import asteroid_docking_bay.adb as adbmod
    from asteroid_docking_bay import config as cfgmod
    from asteroid_docking_bay import usb as usbmod
    now = _t.time()
    ran = []
    monkeypatch.setattr(adbmod, "_run", lambda cmd, **k: (ran.append(cmd), (0, "", ""))[1])
    monkeypatch.setattr(adbmod, "adb_devices_checked", lambda: {})
    monkeypatch.setattr(usbmod, "_sysfs_adb_serials", lambda: {"S1"})
    monkeypatch.setattr(cfgmod, "load_config", lambda: {"op_locks": {
        "S1": {"kind": "dump", "since": now, "until": now + 600}}})
    monkeypatch.setattr(adbmod, "_prev_adb_missing", set())
    monkeypatch.setattr(adbmod, "_last_adb_heal", 0.0)

    adbmod.maybe_heal_wedged_adb()                      # arm persistence
    assert adbmod.maybe_heal_wedged_adb() is False
    assert not any("kill-server" in c for c in ran), \
        "restarted the adb server under a running dump — the transfer dies"

    # Once the lock is gone the heal works again: the guard defers, never disables.
    monkeypatch.setattr(cfgmod, "load_config", lambda: {})
    monkeypatch.setattr(adbmod, "_last_adb_heal", 0.0)
    monkeypatch.setattr(adbmod, "_prev_adb_missing", {"S1"})
    assert adbmod.maybe_heal_wedged_adb() is True
    assert any("kill-server" in c for c in ran)


def test_wait_serial_online_skips_recovery_cycle_when_another_watch_is_seated(monkeypatch):
    """The recovery power-cycle targets recover_loc_port, fixed at op start. If
    the watch moved and a DIFFERENT watch now sits at that seat, cycling it
    would bounce the innocent one (audit A4). Skip the cycle unless the seat is
    empty or holds our own serial."""
    import asteroid_docking_bay.adb as adbmod
    from asteroid_docking_bay import usb as usbmod
    monkeypatch.setattr(adbmod, "adb_devices_checked", lambda: {})   # target never online
    cycled = []
    monkeypatch.setattr(usbmod, "uhubctl_cycle", lambda l, p: cycled.append((l, p)))
    # a different watch is seated at the recovery seat → no cycle
    monkeypatch.setattr(usbmod, "_sysfs_serial_at", lambda l, p: "OTHER")
    assert adbmod.wait_serial_online("TARGET", 0, 1, recover_loc_port=("1-2", 1)) is False
    assert cycled == [], "cycled a port holding a different watch"
    # empty seat → cycle is allowed
    monkeypatch.setattr(usbmod, "_sysfs_serial_at", lambda l, p: None)
    adbmod.wait_serial_online("TARGET", 0, 1, recover_loc_port=("1-2", 1))
    assert cycled == [("1-2", 1)], "did not cycle an empty seat"


def test_a_non_answer_is_not_accepted_as_an_identity(monkeypatch):
    """`hostname` prints "(none)" when none is set. That was taken as a codename
    and persisted, so a half-ported watch was named "(none)" in the config.
    Only `localhost` and the empty string were rejected before."""
    import asteroid_docking_bay.adb as adbmod
    assert adbmod.is_a_codename("sol") and adbmod.is_a_codename("nemo")
    for junk in ("(none)", "none", "localhost", "", "  ", "UNKNOWN", "(None)"):
        assert not adbmod.is_a_codename(junk), f"{junk!r} accepted as a codename"

    # And the resolver must not return one from its hostname fallback.
    monkeypatch.setattr(adbmod, "adb_shell",
                        lambda s, cmd, **k: (0, "(none)", "") if cmd == "hostname" else (1, "", ""))
    assert adbmod.get_watch_codename("S1") is None, \
        "the resolver handed back a non-answer as the watch's name"


def test_the_device_listing_cannot_hang_forever(monkeypatch):
    """`adb devices -l` runs on the status path, and _run defaults to no
    timeout at all — so a hung adb server would block the thread for ever
    rather than failing. The listing must be bounded.

    The bound is safe only because the failure is already handled correctly:
    a timeout comes back rc != 0, which adb_devices_checked reads as "the call
    failed" (None), NOT as "no devices". That distinction is what stops a
    stuck adb server from reading as a fleet that vanished — which would in
    turn drive recovery cycles that switch VBUS."""
    from asteroid_docking_bay import adb as a

    seen = {}

    def fake_run(cmd, check=True, timeout=None):
        seen["cmd"], seen["timeout"] = cmd, timeout
        return 0, "List of devices attached\n", ""
    monkeypatch.setattr(a, "_run", fake_run)
    a.adb_devices_checked()
    assert "adb devices" in seen["cmd"]
    assert seen["timeout"], "the device listing is unbounded — a hung adb server wedges the caller"

    # a timeout must read as "call failed", never as "no devices"
    monkeypatch.setattr(a, "_run", lambda *x, **k: (1, "", "timeout"))
    assert a.adb_devices_checked() is None, (
        "a timed-out listing was reported as a successful empty result — every "
        "watch would read as gone")
    assert a.adb_devices() == {}, "the {}-on-failure contract changed"


def test_external_power_reads_the_kernel_not_dumpsys(monkeypatch):
    """The corroborating half of the PPPS verdict has to work on the OS this
    fleet actually runs.

    It asked `dumpsys battery` -- an Android command. AsteroidOS is plain Linux
    and has none, so this returned None on every AsteroidOS watch and the
    branch that catches a hub which did NOT cut VBUS could never fire: the
    check answered "unknown" every single time, which reads as caution while
    verifying nothing.

    Two more things pinned here, both measured on sturgeon 2026-08-16:

    - The glob MUST be escaped. adb_shell hands its command to a host shell,
      so a bare `*` expands against the laptop's own /sys and ships the host's
      supply names (AC, BAT0) to the watch, which answers "No such file". That
      failure is silent: it looks exactly like a watch with no power_supply.
    - `usb/online` reports POWER PRESENT, not charging, so a Full battery must
      still read as externally powered -- otherwise every topped-up watch on
      the rig would be read as having lost VBUS.
    """
    import asteroid_docking_bay.adb as a
    seen = []

    def fake(serial, cmd, timeout=8):
        seen.append(cmd)
        if "power_supply" in cmd:
            assert "\\*" in cmd, (
                "the glob was not escaped -- the host shell will expand it "
                "against the laptop's own /sys before the watch sees it")
            return 0, "0\n1", ""          # battery not a supply, usb powered
        return 0, "", ""
    monkeypatch.setattr(a, "adb_shell", fake)
    assert a.adb_external_power("S1") is True
    assert not any("dumpsys" in c for c in seen), (
        "fell through to the Android command on a watch that answered")

    # a watch on no external power -- the verdict that proves a real VBUS cut
    monkeypatch.setattr(a, "adb_shell",
                        lambda s, c, timeout=8: (0, "0\n0", ""))
    assert a.adb_external_power("S1") is False

    # Wear OS reference units have no power_supply readout and keep dumpsys
    def wear(serial, cmd, timeout=8):
        if "power_supply" in cmd:
            return 0, "cat: not found", ""
        return 0, "  AC powered: false\n  USB powered: true\n", ""
    monkeypatch.setattr(a, "adb_shell", wear)
    assert a.adb_external_power("S1") is True


# --- the stalled-charge pair ----------------------------------------------

def _supplies(currents=None, types=None) -> str:
    """The power-supply readout as sol and aurora actually answer it.

    Note the shape, which is the whole point: FIVE supplies report a type and
    only FOUR report a current — `bms` has no `current_now` — so the two lists
    are different lengths and slide out of step partway down. A fixture with
    tidy matching lists is what let a positional reader pass its tests while
    misattributing every value below the first on real hardware.
    """
    types = types if types is not None else [
        ("battery", "Battery"), ("bms", "Mains"), ("qcom_usb", "USB_CDP"),
        ("sw5100_bms", "Unknown"), ("usb", "USB_CDP")]
    currents = currents if currents is not None else [
        ("battery", "0"), ("qcom_usb", "177443"),
        ("sw5100_bms", "0"), ("usb", "174956")]
    lines = [f"/sys/class/power_supply/{n}/type:{v}" for n, v in types]
    lines += [f"/sys/class/power_supply/{n}/current_now:{v}" for n, v in currents]
    return "\n".join(lines) + "\n"


def test_charge_flow_ties_each_current_to_the_supply_it_came_from(monkeypatch):
    """Either number alone is ambiguous, and the watch's own `status` cannot
    settle it: aurora reported "Charging" for a day while putting nothing into
    its pack.

    Values must be keyed by supply NAME. Reading the type list and the current
    list in parallel is wrong on every watch on the rig, because not every
    supply exposes `current_now`.
    """
    import asteroid_docking_bay.adb as a
    captured = {}

    def shell(serial, cmd, timeout=8):
        captured["cmd"] = cmd
        return 0, _supplies(), ""

    monkeypatch.setattr(a, "adb_shell", shell)
    bat, usb = a.charge_flow("S")
    assert bat == 0, "the battery current was not found by supply type"
    # The battery is first in both lists, so a positional reader gets it right
    # by luck — the slide only shows on the supplies below it. That is why the
    # USB assertion below, not this one, is the guard that matters.
    assert usb == 174956, (
        "expected the current of the supply named `usb`; 177443 means the "
        "reader slid onto qcom_usb, and any other value means it paired the "
        "two lists positionally across a supply that has no current_now")


def test_charge_flow_lets_the_watch_expand_the_glob_not_the_host(monkeypatch):
    """Three states, and only the middle one works:

        unquoted            -> the HOST shell expands it against this laptop's
                               /sys and ships our supply names to the watch
        quoted              -> reaches the watch intact, the WATCH expands it
        quoted + backslash  -> nobody expands it; the watch looks for a
                               directory literally named `*` and finds none

    The third is not hypothetical: charge_flow shipped that way and returned
    (None, None) on every watch. So this asserts what the WATCH receives after
    the host shell has had its turn, rather than what the source looks like —
    an assertion on the source text is what blessed the broken version.
    """
    import subprocess
    import asteroid_docking_bay.adb as a
    captured = {}
    monkeypatch.setattr(a, "adb_shell",
                        lambda s, c, timeout=8: (captured.setdefault("cmd", c),
                                                 0, _supplies(), "")[1:])
    a.charge_flow("S")
    # Push it through a real shell exactly as _run(shell=True) would.
    delivered = subprocess.run(f"printf '%s' {captured['cmd']}", shell=True,
                               capture_output=True, text=True).stdout
    assert "/power_supply/*/type" in delivered, (
        f"the watch would receive {delivered!r} — the glob must arrive as a "
        "bare `*` for the watch's own shell to expand it")
    assert "\\*" not in delivered, (
        "the glob reaches the watch backslash-escaped, so the watch expands "
        "nothing and looks for a directory literally named `*`")


def test_charge_flow_survives_a_watch_that_answers_nothing(monkeypatch):
    """A missing field must cost the field, never the read — the same rule the
    probe itself follows."""
    import asteroid_docking_bay.adb as a
    monkeypatch.setattr(a, "adb_shell", lambda s, c, timeout=8: (0, "", ""))
    assert a.charge_flow("S") == (None, None)
    monkeypatch.setattr(a, "adb_shell", lambda s, c, timeout=8: (1, "boom", ""))
    assert a.charge_flow("S") == (None, None)
    # A FAILED read that still printed plausible lines before dying must be
    # discarded, not parsed. Garbage happens to parse to (None, None) on its
    # own, so only this case makes the rc check load-bearing: half an answer
    # from a broken round trip would otherwise be reported as a measurement.
    monkeypatch.setattr(a, "adb_shell", lambda s, c, timeout=8:
                        (1, _supplies(), ""))
    assert a.charge_flow("S") == (None, None), (
        "a non-zero rc was parsed anyway — a partial answer from a failed "
        "read is being reported as if it were measured")
    # A supply that reports a type but no current costs only that supply.
    monkeypatch.setattr(a, "adb_shell", lambda s, c, timeout=8:
                        (0, _supplies(currents=[("usb", "7")]), ""))
    assert a.charge_flow("S") == (None, 7)
    # A non-numeric value is skipped rather than crashing the read.
    monkeypatch.setattr(a, "adb_shell", lambda s, c, timeout=8:
                        (0, _supplies(currents=[("battery", "n/a"),
                                                ("usb", "7")]), ""))
    assert a.charge_flow("S") == (None, 7)


# --- the port's identity file, whichever OS wrote it -----------------------

def _codename_shell(files, getprop="", hostname=""):
    """A fake transport answering `cat <path>` from a dict, plus the two
    fallbacks at the end of the chain."""
    def shell(cmd, timeout=8):
        for path, body in files.items():
            if f"cat {path} " in cmd or cmd.endswith(f"cat {path}"):
                return 0, body, ""
        if "getprop" in cmd:
            return (0, getprop, "") if getprop else (1, "", "")
        if "hostname" in cmd:
            return (0, hostname, "") if hostname else (1, "", "")
        return 1, "", ""
    return shell


def test_codename_prefers_hw_release_over_the_vendor_name(monkeypatch):
    """A hybris device answers getprop with the VENDOR codename, which is a
    different name for the same hardware: `pioneer` where SailfishOS, ssu and
    the porting community all say `h4113`. The port's own file must win, or
    the device is filed under a name nothing else on the rig uses.
    """
    import asteroid_docking_bay.adb as a
    shell = _codename_shell(
        {"/etc/hw-release": '# analogous to os-release\n'
                            'NAME="Sony Xperia XA2 - Dual SIM"\n'
                            'ID=h4113\nMER_HA_DEVICE=h4113\n'
                            'VERSION_ID=1.0.0.7\n'},
        getprop="pioneer", hostname="mosen-xa2")
    assert a.get_watch_codename("S", shell=shell) == "h4113"


def test_codename_does_not_take_version_id_for_the_id(monkeypatch):
    """`VERSION_ID=` must not satisfy a prefix test for `ID=`, and the NAME
    line must not be mistaken for it either."""
    import asteroid_docking_bay.adb as a
    shell = _codename_shell(
        {"/etc/hw-release": 'VERSION_ID=1.0.0.7\nNAME="Xperia"\nID=h4113\n'})
    assert a.get_watch_codename("S", shell=shell) == "h4113"


def test_asteroid_release_still_wins_where_it_exists(monkeypatch):
    """Adding a second identity file must not disturb the first."""
    import asteroid_docking_bay.adb as a
    shell = _codename_shell(
        {"/etc/asteroid-release": "MACHINE=sturgeon\n",
         "/etc/hw-release": "ID=h4113\n"},
        getprop="pioneer")
    assert a.get_watch_codename("S", shell=shell) == "sturgeon"


def test_an_identity_file_holding_a_non_codename_is_refused(monkeypatch):
    """A half-ported device can leave `(none)` or `localhost` in these files.
    Returning it would freeze the device under that name, which is exactly how
    a watch once got stuck being called "(none)"."""
    import asteroid_docking_bay.adb as a
    shell = _codename_shell({"/etc/hw-release": "ID=(none)\n"},
                            getprop="pioneer")
    assert a.get_watch_codename("S", shell=shell) == "pioneer"


def test_is_a_codename_rejects_leaked_noise():
    """A codename is a single token; whitespace or shell-dangerous characters
    mean noise leaked into the read. catfish's config entry became a multi-line
    linker warning because the old gate only blocklisted a few literals
    (2026-11-27)."""
    from asteroid_docking_bay.adb import is_a_codename
    assert is_a_codename("catfish")
    assert is_a_codename("catfish_ext")
    assert is_a_codename("belugaxl")
    assert not is_a_codename("WARNING: linker ld.config\ncatfish")
    assert not is_a_codename("foo bar")
    assert not is_a_codename("sys=tempart")
    assert not is_a_codename("")
    assert not is_a_codename(None)
    assert not is_a_codename("localhost")


def test_getprop_codename_ignores_linker_warnings():
    """On a hybris watch the shell can print linker warnings into stdout before
    the value; the read must take the value, not the warnings."""
    from asteroid_docking_bay.adb import get_watch_codename
    noisy = ("WARNING: linker /system/etc/ld.config.txt:21: redefinition\n"
             "WARNING: linker more\nsturgeon")

    def shell(cmd):
        if "getprop ro.product.device" in cmd:
            return 0, noisy, ""
        return 1, "", ""        # no asteroid-release / hw-release / os-release

    assert get_watch_codename("S1", shell=shell) == "sturgeon"


def test_ensure_adb_server_starts_under_the_lock(monkeypatch, tmp_path):
    """ensure_adb_server keeps one server alive by running `adb start-server`
    under the cross-process lock, so a-d-b's concurrent status-sweep clients
    never both spawn a server and SIGABRT on 'Address already in use'
    (2026-12-08). It holds the flock for the spawn and releases it after."""
    import asteroid_docking_bay.adb as adbmod
    calls = []
    monkeypatch.setattr(adbmod, "_run",
                        lambda cmd, **k: calls.append(cmd) or (0, "", ""))
    # isolate the lockfile so the test never touches the real one
    monkeypatch.setattr(adbmod, "_ADB_LOCKFILE", tmp_path / "adb.lock")
    monkeypatch.setattr(adbmod, "_adb_lock_fd", None)

    adbmod.ensure_adb_server()
    assert calls == ["adb start-server"], calls
    # the fd is opened and the flock is released (re-acquirable) — a second
    # call must not deadlock or raise.
    adbmod.ensure_adb_server()
    assert calls == ["adb start-server", "adb start-server"]


def test_ensure_adb_server_never_raises(monkeypatch, tmp_path):
    """Best-effort: a failing start-server or lock must not propagate (it runs
    in the warmer, which must not die)."""
    import asteroid_docking_bay.adb as adbmod
    monkeypatch.setattr(adbmod, "_ADB_LOCKFILE", tmp_path / "adb.lock")
    monkeypatch.setattr(adbmod, "_adb_lock_fd", None)
    def boom(cmd, **k): raise OSError("no adb")
    monkeypatch.setattr(adbmod, "_run", boom)
    adbmod.ensure_adb_server()   # must not raise
