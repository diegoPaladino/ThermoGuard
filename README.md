# ThermoGuard

ThermoGuard 03.0 is an **executable simulation MVP** with a permanent
**SIMULATION MODE** indicator. It uses PyQt5 and the isolated serial and thermal
engines published in Increment 02.1. All telemetry and transport are synthetic;
no real serial backend, firmware operation or fan actuation is included.

## Included

- Executable simulation: `python -B main.py` from the repository root.
- Portuguese GUI with automatic/manual temperature, thresholds, countdown,
  disconnect/reconnect and missing/expired telemetry scenarios.
- Isolated serial lifecycle and thermal demand/session reconciliation packages.
- Deterministic fake-only tests for freshness, hysteresis, reconnect and framing limits.
- Synthetic legacy characterization using fake telemetry, transport and timers.
- A small adapter to the central Windows IFDM delivery helper with settled-state checks.

The original application and historical firmware are preserved privately, unchanged.
They are omitted from public Git because the application contains personal paths
and unresolved control hazards. No ancestor repository history is imported.

## Validation

For application startup, use Python 3.11 with PyQt5 available:

```powershell
python -B main.py
```

For a fresh environment (optional if PyQt5 is already installed):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B main.py
```

See the [Portuguese operator manual](docs/SIMULATION.md) for first use, scenarios,
recovery and limitations. Close the window to stop the timer and memory transports.

Use Python 3.11 or compatible Python and run:

```powershell
python -B -m unittest discover -s tests -v
python -B -m tools.smoke_simulation
```

All serial tests use fake enumeration/transport, controlled clocks and waits; no
real serial backend is shipped. See [serial lifecycle](docs/SERIAL_LIFECYCLE.md) and
[thermal demand and reconciliation](docs/THERMAL_DEMAND.md).
The regression suite uses the standard library: all 74 previous tests are preserved,
with 11 new simulation tests. The separate GUI smoke requires PyQt5 and constructs
only the NEW simulation window using offscreen Qt. Use
`python -B -m tools.smoke_simulation --desktop` for a native check with automatic
shutdown. The private legacy control GUI is never imported or launched.
Legacy characterization runs
only when the private original snapshot exists; public-only clones report an explicit
skip. The five characterization tests demonstrate existing defects, not fixes.
Actual desktop delivery additionally requires Windows, existing pywin32 and private
local project identity. It opens only the feedback folder and never runs thermal
control. The application requires only PyQt5; private identity and the central
toolkit are not needed to start the simulation. No global environment change is needed.

## Current limitations

The legacy application can block the GUI, confuse transmitted and physical state,
retain a shutdown countdown after telemetry loss and insert configured thresholds
as graph samples. USB bridge identity does not establish the MCU or installed
firmware. Historical ON/OFF firmware has no acknowledgment or physical fan feedback.
No hardware safety, cooling performance or live serial acceptance is claimed.

Desired demand, transmitted bytes in memory and unknown physical state are shown
separately. Conservative ON is a software demand policy, never proof of physical
safety. Settings and events are session-local. No persistence, chart, installer,
packaged executable or physical thermal model is included.

## Next increment

Prepare separately authorized bounded adapters and hardware acceptance after
confirming firmware identity, framing, reset behavior and physical relay/fan response.
The independent engines are integrated only with memory adapters; no live legacy
application integration is performed.
Confirm deployed firmware before a separately authorized hardware pilot.
Hardware validation remains outside the simulation scope.

See [assessment and validation strategy](docs/ASSESSMENT.md) and
[feedback mechanism record](docs/TECHNICAL_MECHANISMS.md).
The [simulation engineering record](docs/SIMULATION_ENGINEERING.md) describes the
implementation, focused usability review and validation boundary.

Foreground human visual acceptance remains pending: a prior instantaneous automated
observation was disputed by the operator. The central IFDM helper now restores and
rechecks the intended Explorer window after settling; API success alone is insufficient.

Development-task entry uses `python -B tools/checkpoint_preflight.py` with private
registered AIAD identity. It invokes the central date-aware preflight only when run;
no automatic agent-turn hook or automatic publication is claimed.
