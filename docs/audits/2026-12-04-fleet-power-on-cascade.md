# 2026-12-04 — the whole fleet powers on by itself (power-on cascade)

## Summary

Over 2026-12-03/04 the rig repeatedly "lit up like a christmas tree": every
watch on the 1-3 cascade powered on and booted at once, unbidden, and then
churned for minutes. moWerk lost an evening to it and was right to call it
"completely broken." There turned out to be **two independent causes**, and for
most of the investigation this agent misdiagnosed both — blaming inherent hub
flakiness while overriding moWerk's correct, repeated observation that it was
new and that normal use triggered it. The diagnosis only converged once it
stopped theorising and went to the raw kernel log plus a controlled isolation
run by the meta-smartwatch (porting) session.

Both causes are now understood, evidenced, and neutralised. This record keeps
the dead ends because the process failure here is as important as the finding.

## Symptom

- All ports on the 1-3 cascade power on and the watches boot, with no operator
  power command issued.
- The kernel fills with `Not enough host controller resources … can't set
  config #1, error -12` — xHCI 32-slot exhaustion — and devices disconnect/
  reconnect for minutes until enough are powered down.
- First observed at this severity after ~6 months of development; "powering on
  a few watches at a time" had always been fine before.

## Root cause 1 — a-d-b autonomously actuating the bus (a regression, ours)

Three background behaviours actuated **port power with no user action**:

- the **re-shelve watchdog** in the warmer (`_maybe_reshelve_repowered`, added
  2026-11-27, commit 5324f26) — re-shelved any port it saw "re-powered" after a
  hub re-enumeration;
- the **stray-SSH realign + auto power-cycle**, fired both from the warmer
  (`_maybe_realign_stray_ssh`) and from *every* status poll
  (`_maybe_align_usb_mode` → `_recover_unreachable_ssh_watch`);
- the **fake-power self-heal cycle** (`_maybe_self_heal_fake_power`), also on
  every status poll.

On the RTS5411 cascade each actuation re-enumerates the hub (which re-powers
every port), so the watchdog saw "re-powered" ports and actuated again: a
feedback storm. The service log for 2026-12-03 19:20:29–19:22:04 shows it
powering off the entire fleet one watch every ~10 s, with the stray-SSH path
firing its own `automatic recovery cycle` in the middle. `/api/status` ran 801
times in 40 minutes, so the two status-path actuators fired constantly — a bare
hub event (a watch plug-in, a status poll) was enough to start the churn.

**Fix:** all three disabled (commits 4d90d95, 45b764d). The warmer and the
status build are now read-only; explicit ops (`port.set`, `port.cycle`,
charge, drain…) are untouched, so the UI powers ports exactly as before — a-d-b
simply never actuates the bus on its own. This is a stop-the-bleeding disable,
not a redesign; the recovery behaviours may return only reworked so they can
**never** run a bus-renegotiating op in reaction to a bus event.

## Root cause 2 — hoki's inbound NCM stream resets the 1-3 root port

Independently, the meta-smartwatch session's transfer test on **hoki**
(K6F1041337B1510, 1-3.2, CDC-NCM) triggered the cascade three times. The kernel
trigger, verbatim (2026-12-04 01:53:40.627):

```
usb usb1-port3: disabled by hub (EMI?), re-enabling...
usb 1-3: USB disconnect, device number 78
usb 1-3.2: USB disconnect   (hoki, cdc_ncm unregister)
usb 1-3.3 / 1-3.4 / 1-3.3.3 / 1-3.3.4: USB disconnect
usb 1-3 … "USB2.1 Hub" 0bda:5411 … hub found, 4 ports detected   (all hubs re-enumerate)
```

`usb1-port3` is the **root port** the entire 1-3 tree hangs off. The host
controller detected an electrical fault there and disabled+re-enabled it,
tearing the whole cascade off the bus (the RTS5411 hubs themselves
re-enumerated, `device 78 → 17`) and bringing every port back at
powered-default. That is the mechanism for "all watches lit": not a per-port
command, but the **root of the tree getting electrically reset once, at the
top**, followed by ~20 watches enumerating at once → xHCI exhaustion.

The porting session isolated it under control (its own journal + script
sequence `hostlink dhcp → scp 20 MB host→watch → scp watch→host`):

- The EMI reset fires at the **start of the watch→host (bulk IN) stream**,
  every time — never from link-up (3/3 clean), never from the ssh handshake,
  never from the host→watch upload.
- **Rate-independent:** throttling the upload to ~2 MB/s (`scp -l 16000`) ran
  clean; the reset still hit at the start of the IN stream. So it is signal
  integrity, not throughput — which is why "reduce the transfer speed" did not
  help.
- **hoki-specific, and not a rate/volume effect:** triggerfish, aurora and
  medaka each ran 20 MB watch→host on the *same* cascade with no EMI — and
  crucially aurora (2026-12-04 ~03:35) did it **fast**, ~13.7 MB/s in 1.46 s,
  still clean, while hoki trips at the *start* of its IN stream regardless of
  rate. So it is neither bulk-IN volume nor speed; it is hoki's own gadget/NCM
  behaviour (the `NO ZLP` quirk, or its electrical draw under TX).

**Lead (watch-side, not confirmed cause):** the host registers hoki as
`cdc_ncm … CDC NCM (NO ZLP)`. A no-zero-length-packet gadget quirk under a
sustained IN stream is a classic signal-integrity provoker on a long hub chain.
That half is gadget/firmware — the porting session's domain — recorded as the
lead, not a conclusion.

This is the **same `disabled by hub (EMI?)` signature as the 2026-08-15
fleet-power-on incident**, which was caused by repeated bulk transfers against
hoki. Same port family, same watch, same provocation: sustained transfer
traffic on the shared cascade.

**Fix:** the trigger is removed — the porting session has stopped hoki work on
the 1-3 cascade. hoki's transfer test needs its **own root port / host
controller**, off the shared cascade. No a-d-b code change fixes this; the
hostlink op (built 2026-12-02) merely made the transfer test possible, which is
what first exposed hoki's quirk.

## Why it looked "new" — and why it compounded

- Root cause 1 (the watchdog) literally did not exist before 2026-11-27.
- Root cause 2 (bulk IN transfer over a watch's own NCM link) only became
  possible with the 2026-12-02 hostlink op; nobody pushed transfers through
  hoki before.
- A single root-port reset would once have settled harmlessly. Now, with ~20
  watches on one host controller, the forced re-enumeration blows the 32-slot
  xHCI budget (the brittleness named in the 2026-07-25 audit), turning a
  one-off reset into a sustained storm.

## Methodology and dead ends (the part that matters)

This agent reached the right answer slowly and badly, and the failure is worth
recording:

1. **Blamed inherent hub flakiness, repeatedly.** moWerk said from the first
   report that it felt broken, that it worked weeks ago, that normal use set it
   off. Each time this agent reached past that and attributed it to "volatile
   PPPS, always been there." moWerk had the correct read — *something changed* —
   from the start, and it was overridden with a prior theory.
2. **"sysfs power-off is not cutting VBUS" (wrong).** A plausible-sounding
   regression hypothesis, refuted immediately by moWerk's ground truth: the
   watches were physically OFF (LEDs dark), not desynced.
3. **"too many watches / xHCI topology" (wrong as root cause).** Refuted by
   moWerk's logic: powered-off watches draw no slots, so powering on one port
   can only enumerate one watch — it cannot explain all ports lighting. Correct;
   the slot exhaustion is a *consequence* of the root-port reset, not the cause.
4. **"fire the ops too fast / add pacing" (wrong fix).** Proposed a settle-floor
   throttle; the evidence then showed a single operation triggers it, not a
   burst, so pacing would have done nothing.

What actually worked: stopping the a-d-b service to isolate it (proving a-d-b
issued zero power ops during a cascade), reading the **raw** kernel log at the
exact trigger instant (the `disabled by hub (EMI?)` line), and the porting
session's **controlled isolation** of the IN-stream-start trigger. Evidence and
one operator who refuses to be talked out of what he observed — not a prior
model — settled it.

**Lesson (binding):** when the operator reports that something that worked now
breaks on normal use, that is primary evidence of a regression. Treat it as
such first; do not fit it to a known-fragility story. Go to the raw log before
theorising. This agent's project exists precisely to catch an agent
over-trusting its own model, and here the agent was the thing that needed
catching.

## State after this audit

- a-d-b is **zero-touch on the bus**: no autonomous power actuation, no libusb
  sweeps; the warmer and status build read via sysfs only. The web UI's
  explicit power controls work unchanged.
- The charge timer is stopped (autonomous charging); re-enable when the rig is
  confirmed calm.
- The hoki trigger is removed (porting session stopped hoki work on 1-3).

## Open items

- **Redesign the recovery behaviours** (watchdog, stray-SSH realign, fake-power
  self-heal) so they can never run a bus-renegotiating op in reaction to a bus
  event — or drop them. Until then they stay disabled. (moWerk's call.)
- **Topology:** hoki's (and any bulk-IN) transfer testing needs its own root
  port / controller, off the shelved fleet's cascade. The 32-slot ceiling means
  the shelved fleet and active transfer work cannot share one controller.
- **Watch-side lead:** the `CDC NCM (NO ZLP)` quirk on hoki — porting session to
  investigate whether it is the IN-stream provoker and whether other hubs/ports
  tolerate it.
- **Unverified second instance:** 2026-12-03 ~20:08, hoki flapped 72× with
  `1-3-port2: disabled by hub (EMI?)` on enumeration alone (no transfer), after
  which all 1-6.x/1-9 ports read powered. Same EMI family, hoki again; whether
  `usb1-port3` also reset was not checked. Watch for a recurrence.
