# ThermoGuard

ThermoGuard is an early, independent adoption of the legacy CoolerProprio v11.2
thermal-control project. This repository currently publishes a **non-actuating
engineering checkpoint**, not an operational cooling application or runnable release.

## Included

- Legacy reliability findings and a focused implementation plan.
- Isolated serial lifecycle and thermal demand/session reconciliation packages.
- Deterministic fake-only tests for freshness, hysteresis, reconnect and framing limits.
- Synthetic legacy characterization using fake telemetry, transport and timers.
- A small adapter to the central Windows IFDM delivery helper with settled-state checks.

The original application and historical firmware are preserved privately, unchanged.
They are omitted from public Git because the application contains personal paths
and unresolved control hazards. No ancestor repository history is imported.

## Validation

Use Python 3.11 or compatible Python and run:

```powershell
python -B -m unittest discover -s tests -v
```

All serial tests use fake enumeration/transport, controlled clocks and waits; no
real serial backend is shipped. See [serial lifecycle](docs/SERIAL_LIFECYCLE.md) and
[thermal demand and reconciliation](docs/THERMAL_DEMAND.md).
The serial engine and finalizer adapter use the standard library. Legacy characterization runs
only when the private original snapshot exists; public-only clones report an explicit
skip. The five characterization tests demonstrate existing defects, not fixes.
Actual desktop delivery additionally requires Windows, existing pywin32 and private
local project identity. It opens only the feedback folder and never runs thermal
control. No package installation or global environment change is part of adoption.

## Current limitations

The legacy application can block the GUI, confuse transmitted and physical state,
retain a shutdown countdown after telemetry loss and insert configured thresholds
as graph samples. USB bridge identity does not establish the MCU or installed
firmware. Historical ON/OFF firmware has no acknowledgment or physical fan feedback.
No hardware safety, cooling performance or live serial acceptance is claimed.

## Next increment

Prepare separately authorized bounded adapters and hardware acceptance after
confirming firmware identity, framing, reset behavior and physical relay/fan response.
The independent serial layer is not integrated with the live application; thermal
control and timer lifecycle changes remain deferred.
Confirm deployed firmware before a separately authorized hardware pilot. Interface
redesign and broad refactoring remain outside the adoption scope.

See [assessment and validation strategy](docs/ASSESSMENT.md) and
[feedback mechanism record](docs/TECHNICAL_MECHANISMS.md).

Foreground human visual acceptance remains pending: a prior instantaneous automated
observation was disputed by the operator. The central IFDM helper now restores and
rechecks the intended Explorer window after settling; API success alone is insufficient.

Development-task entry uses `python -B tools/checkpoint_preflight.py` with private
registered AIAD identity. It invokes the central date-aware preflight only when run;
no automatic agent-turn hook or automatic publication is claimed.
