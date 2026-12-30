# ThermoGuard

ThermoGuard 03.3 is an executable monitor with **automatic real read-only CPU core
telemetry (MCT)** or simulated telemetry. Actuation always remains
simulated, with a permanent **SIMULATION MODE** indicator. It uses PyQt5 and the
unchanged isolated serial and thermal engines published in Increment 02.1.
No enabled real serial transport, firmware write or fan actuation is included.

## Included

- Executable monitor: `python -B main.py` from the repository root.
- Portuguese GUI with automatic/manual temperature, thresholds, countdown,
  disconnect/reconnect and missing/expired telemetry scenarios.
- Read-only WMI worker, reception freshness and bounded recovery/diagnostics.
  Complete core discovery and a maximum reduction replace routine sensor selection.
- The primary 03.2 window discovers physical cores automatically, uses their maximum
  validated temperature, and separates Panel, Settings and Diagnostics tabs. The
  previous explicit-selection interface remains available to regression smokes.
- Verified-path OHM reuse/start, metadata-only USB discovery, validated local settings,
  a lightweight chart and optional tray integration. Physical serial opening is blocked.
- Isolated serial lifecycle and thermal demand/session reconciliation packages.
- Deterministic fake-only tests for freshness, hysteresis, reconnect and framing limits.
- Synthetic legacy characterization using fake telemetry, transport and timers.
- A small adapter to the central Windows IFDM delivery helper with settled-state checks.
- Versioned TG1 host/ESP32 emulator, a non-actuating firmware candidate and a
  supervised preparation wizard in Settings. [Protocol](docs/PROTOCOL.md) and
  [Portuguese commissioning preparation](docs/COMMISSIONING.md) explain the boundary.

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
For autonomous telemetry on Windows, install `requirements-autonomous.txt` in the
local environment if dependencies are absent. The application reuses an OHM process
and pins its readable executable path/hash. Subsequent startup can launch that exact
verified executable without bypassing UAC. A new machine needs an existing readable
OHM instance for initial registration. See [autonomous instructions](docs/AUTONOMOUS.md).
For synthetic-only startup without native acquisition, use `python -B main.py --simulate`.

Use Python 3.11 or compatible Python and run:

```powershell
python -B -m unittest discover -s tests -v
python -B -m tools.smoke_simulation
python -B -m tools.smoke_telemetry
python -B -m tools.smoke_autonomous
python -B -m tools.smoke_commissioning
python -B -m thermoguard_protocol.scenarios
```

All serial tests use fake enumeration/transport, controlled clocks and waits; no
real serial backend is shipped. See [serial lifecycle](docs/SERIAL_LIFECYCLE.md) and
[thermal demand and reconciliation](docs/THERMAL_DEMAND.md).
The regression suite uses the standard library: all 137 previous tests are preserved,
with 30 new TG1 communication tests (167 total). The separate GUI smokes require PyQt5 and construct
only the NEW simulation window using offscreen Qt. Use
`python -B -m tools.smoke_simulation --desktop` for a native check with automatic
shutdown. The private legacy control GUI is never imported or launched.
Legacy characterization runs
only when the private original snapshot exists; public-only clones report an explicit
skip. The five characterization tests demonstrate existing defects, not fixes.
Actual desktop delivery additionally requires Windows, existing pywin32 and private
local project identity. It opens only the feedback folder and never runs thermal
control. Simulation requires only PyQt5; private identity and the central
toolkit are not needed to start the application. Real telemetry additionally uses
pywin32 on Windows and pySerial for USB metadata; simulation does not require them.
No global environment change is needed.

## Current limitations

The legacy application can block the GUI, confuse transmitted and physical state,
retain a shutdown countdown after telemetry loss and insert configured thresholds
as graph samples. USB bridge identity does not establish the MCU or installed
firmware. Historical ON/OFF firmware has no acknowledgment or physical fan feedback.
No hardware safety, cooling performance or live serial acceptance is claimed.

Desired demand, transmitted bytes in memory and unknown physical state are shown
separately. Conservative ON is a software demand policy, never proof of physical
safety. Validated preferences persist under ignored `local/settings.json`; current
readiness, telemetry and physical state never persist. Simulation events are session-local. Telemetry failures produce
one sanitized session diagnostic under ignored `local/diagnostics/`; no raw COM
messages or sensor identities are written there. A bounded thermal chart is included;
no installer, packaged executable or physical thermal model is included.

One daemon worker performs sequential WMI polls, publishing a single latest snapshot.
Calls cannot be forcibly cancelled by Python. Closing the GUI invalidates results
and requests stop immediately; COM cleanup and terminal diagnostic completion are
only possible if a pending OS call returns. This is not hard real-time or a strict
process-shutdown guarantee. OHM does not expose a physical measurement timestamp;
freshness measures retrieval age and cannot detect every frozen provider value.

## Next increment

Prepare separately authorized bounded adapters and hardware acceptance after
confirming firmware identity, framing, reset behavior and physical relay/fan response.
The independent engines use real telemetry only through the read-only cache;
serial transport remains in memory. No live legacy application integration is performed.
Confirm deployed firmware before a separately authorized hardware pilot.
Hardware validation remains outside the simulation scope.

See [assessment and validation strategy](docs/ASSESSMENT.md) and
[feedback mechanism record](docs/TECHNICAL_MECHANISMS.md).
The [simulation engineering record](docs/SIMULATION_ENGINEERING.md) describes the
implementation, focused usability review and validation boundary.
See the [autonomous startup/MCT engineering record](docs/AUTONOMOUS_ENGINEERING.md)
and the historical [read-only telemetry engineering record](docs/TELEMETRY_ENGINEERING.md)
for worker ownership, diagnostics, freshness and shutdown limits.

Foreground human visual acceptance remains pending: a prior instantaneous automated
observation was disputed by the operator. The central IFDM helper now restores and
rechecks the intended Explorer window after settling; API success alone is insufficient.

Development-task entry uses `python -B tools/checkpoint_preflight.py` with private
registered AIAD identity. It invokes the central date-aware preflight only when run;
no automatic agent-turn hook or automatic publication is claimed.
