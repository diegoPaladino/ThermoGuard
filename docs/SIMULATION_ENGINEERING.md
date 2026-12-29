# Increment 03.0 — Simulation composition record

Historical 03.0 scope. Increment 03.1 preserves this simulation and adds an opt-in
read-only telemetry cache; see [TELEMETRY_ENGINEERING.md](TELEMETRY_ENGINEERING.md).

Technical name: memory-adapter simulation with session-bound thermal reconciliation.
Acronym: none introduced. Nature: Engineering Adaptation of established Qt event-loop,
dependency-injection and finite-state-machine techniques; no originality claim.
Maturity: prototype, synthetically tested and exercised in a local native Qt smoke;
human acceptance and all physical-device behavior remain unvalidated.

## Problem, architecture and implementation

The request is an executable, non-actuating way to explore the published 02.1
engines while preserving their 74-test baseline. `main.py` creates the application;
`thermoguard_sim/gui.py` owns one 100 ms QTimer and the Portuguese interface.
`thermoguard_sim/model.py` composes the unchanged `DemandEngine`, `SerialEngine`
and `Controller` using a synthetic sample provider, constant-size fake device
enumeration, closed memory transport factory and a shared monotonic clock.

The simulation timer is the sole engine owner. No threads, blocking OS adapters,
sleep calls, network, WMI or serial backend occur in its update path. Each callback
performs one bounded engine step and renders bounded snapshots/events. This design
is specific to constant-time memory adapters; a future real adapter cannot be
substituted without revisiting thread ownership and latency. Delayed callbacks use
elapsed monotonic time; existing freshness/gap rules invalidate stale countdowns.

Inputs: manual temperature or elapsed-time waveform, telemetry mode, availability,
validated thresholds and delay. Outputs: current thermal/serial snapshots, countdown,
memory frames and bounded state-change events. Memory transmissions are never ACK
or physical feedback. A disconnect explicitly invalidates the session before the next
controller tick. Shutdown stops the Qt timer and executes serial-owner cleanup;
repeated shutdown is harmless. No physical OFF is implied by application exit.

Legacy inspection was read-only. Reused applicable elements are PyQt5 widgets,
timer-driven temperature/status presentation, configuration, connection action and
diagnostic view. No private source text is copied, imported or launched. Legacy
WMI/startup, serial discovery, plotting and physical toggle paths are not reused.
The private source hash is checked against its registered provenance.

## Validation and usability

All original 74 tests remain unchanged. Eleven new controlled-clock scenarios in
`tests/test_simulation.py` cover memory transmission, hysteresis/countdown, telemetry
loss/recovery, reconnect session invalidation, policy validation/reconfiguration,
manual/waveform modes, bounded diagnostics and shutdown. The standard regression
command imports neither Qt nor the legacy application.

`tools/smoke_simulation.py` separately constructs only the new simulated GUI. It
checks controls and observed states, invalid policy recovery, telemetry modes,
reconnect, persistent indicator at minimum size, scrolling, event-loop heartbeat
and clean/idempotent shutdown. Optional snapshots are private evidence, not human
acceptance. Offscreen and native rendering are different validation surfaces.

Focused UHE/VWS inspection: simulation, connection, validity and desired/transmitted/
physical states have explicit text; color alone carries no state. Editable fields
are distinct from the active policy, rejected input is recoverable, controls use
standard Qt keyboard behavior, and local Portuguese guidance covers workflows and
limitations. The banner sits outside scrolling content; the body scrolls at small
sizes. Remaining limits: no user study, screen-reader audit, full DPI matrix or
physical pilot. Technical event/reason codes remain English with Portuguese status
labels. No comprehensive ten-heuristic certification is claimed.

## Foundations, evidence and reuse

Primary reference: [Qt 5 QTimer](https://doc.qt.io/archives/qt-5.15/qtimer.html)
documents event-loop timing and thread affinity; timer accuracy is not a hard
real-time guarantee. [Qt spin-box input](https://doc.qt.io/archives/qt-5.15/qabstractspinbox.html)
documents the standard numeric editing interface. Both were consulted for this
increment. Engine policy/framing foundations remain in [THERMAL_DEMAND.md](THERMAL_DEMAND.md)
and [SERIAL_LIFECYCLE.md](SERIAL_LIFECYCLE.md).

The operator's Increment 03.0 request, original outputs/exit codes, snapshots,
privacy review, current Git checkpoint and delivery observations are retained in
the private increment report/evidence. This record cannot contain its own commit
hash; the subsequent verified checkpoint is recorded in that report.
Reuse requires Python 3.11, PyQt5 for the GUI, single-owner execution and exclusively
synthetic bounded adapters. A public clone requires no private identity or legacy
source to start the simulation. Future work may assess accessibility and additional
synthetic fault scenarios; hardware integration requires separate authorization.
