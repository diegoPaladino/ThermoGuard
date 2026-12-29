# Increment 03.2 — Autonomous acquisition, MCT and operator interface

Technical name: complete-core maximum with verified-path startup reconciliation.
MCT means Maximum Core Temperature. Nature: Engineering Adaptation of existing
WMI metadata, maximum reduction, COM ownership, atomic JSON, launch-intent locking
and Qt widgets. No scientific originality is claimed. Maturity: synthetically
validated with a separate local read-only acquisition/native GUI pilot; hardware
commissioning, human usability acceptance and unattended physical cooling are pending.

## Architecture, inputs and outputs

`thermoguard_app/mct.py` joins only OHM CPU core sensors and independently queries
`Win32_Processor.NumberOfCores`. Complete one-based coverage of one physical CPU
is required. Missing/invalid/duplicate/ambiguous cores fail conservatively; package
sensors never lower or average the result. Valid complete cores produce one virtual
MCT sample with the highest temperature. Original OHM values and identities remain
available only in local diagnostics. Physical measurement timestamp limitations persist.

`platform.py` performs worker-only local metadata queries, limited process-path reads
and USB enumeration. `startup.py` reuses a uniquely observed OHM process, pins the
readable path/MZ content hash in `settings.py`, or launches the pinned matching file.
The project-scoped OS lock covers recheck/intent/launch; a private atomic launch
ledger is flushed/fsynced before the side effect. Live/inaccessible PIDs and uncertain
records block duplicate attempts. Maximum two registered attempts and a 30 s cooldown
limit startup retries across restart. A newly created process is not WMI readiness.
No privilege escalation, process termination, service mutation or UAC bypass occurs.

The existing single telemetry worker provides latest-only snapshots and generation
invalidation, minimum 1 s polling and capped 30 s error backoff. `main.py` now uses
`thermoguard_app/gui.py`; earlier GUI classes remain for regression. The model and
published thermal/serial engines remain isolated; no native port is connected to the
controller. A prepared PySerial-compatible adapter is confined to the application
layer so the original serial-package no-native-backend regression remains intact.
Its native `open` always raises; only an explicitly injected test backend can run the
open/write/close contract. In-process exclusive leases prevent duplicate ownership
in tests and retain uncertain cleanup ownership. The closed native factory uses
`port=None`; it is not used during startup or executable validation.

Inputs: local settings, CPU topology/sensors, OHM process/path/hash, optional USB
identity, monotonic time and synthetic scenarios. Outputs: MCT/demand, immutable
readiness/failure snapshots, local preferences/launch intent, bounded chart/events
and sanitized AED artifacts. USB candidate discovery never proves deployed firmware
or readiness. With no commissioned identity, discovery reports that boundary and
memory serial still initializes/connects/reconnects autonomously.

## OMP, safety boundary and limits

Preferences use a minimal schema-checked JSON file with atomic replacement and
corrupt-byte backup. No connection/readiness/telemetry/physical state is restored.
The launch ledger records attempted effects rather than claiming a ready process.
No database is needed for these small records. Private state inherits filesystem
permissions, is unencrypted, has no automatic history retention and is not designed
for simultaneous independent preference editors. Directory-fsync/power-loss durability
is not guaranteed. A pin proves path/content continuity, not publisher authenticity.

Default startup is real read-only telemetry. Initial registration requires a running
OHM instance whose executable can be read; unknown paths are never guessed from public
machine-specific constants. Local verification used WMI plus limited QueryFullProcessImageName
fallback after WMI returned no executable path. No SeDebugPrivilege was enabled.
Multiple CPUs, unrecognized core naming and unavailable topology fail explicitly.
No initial incomplete inventory can redefine expected core count. OHM's absent
measurement timestamps and possible internal-null-to-zero publication remain limits.

Close stops Qt timers/memory transport and invalidates publication without joining
an arbitrary COM call. Cleanup and final AED output require that call to return;
daemon exit is not hard cancellation. Native OS/COM latency is not bounded by the
polling budget. The existing cooling arrangement is not altered. Firmware was only
inspected privately; no installed MCU, polarity, framing/ACK or physical safety is
established. Windows startup is a local launcher preparation, never an installed
Run key/task/service. Tray hiding is optional; explicit quit always requests stop.

## Ten Nielsen heuristics — scoped engineering evaluation

| Heuristic | Implemented treatment and evidence | Remaining limit |
|---|---|---|
| Visibility of status | Panel temperature/demand/source/physical-unknown text; countdown only while active; diagnostics show readiness/errors. | Physical state cannot be verified. |
| Match to real world | Portuguese labels, °C and seconds, physical-core maximum, clear real telemetry versus simulated actuation. | Provider core names remain source-language identifiers. |
| User control/freedom | Simulation switch, editable settings, explicit apply, restore fields, tray restore and unconditional quit action. | An in-flight COM call is not forcibly cancellable. |
| Consistency/standards | Three named tabs, native Qt controls, standard shortcuts and stable state wording. | Cross-platform/DPI matrix incomplete. |
| Error prevention | Validated policy, complete-core coverage, hash pin, duplicate launch guard and unconditional native-open gate. | Commissioning and provider calibration are unvalidated. |
| Recognition over recall | Separate active/pending policy, local help, diagnostic explanations; no sensor choice in routine startup. | First-machine OHM registration still needs a readable running instance. |
| Flexibility/efficiency | Autonomous acquisition, tray, Alt+1/2/3, F1 and Ctrl+Q; advanced controls separated. | Startup installation remains deliberately unactivated. |
| Minimalist design | Large temperature and concise state; counters/sensor details/events moved to Diagnostics; bounded lightweight chart. | No user study or aesthetic acceptance claim. |
| Error recognition/recovery | Fixed error codes with Portuguese explanations, automatic bounded telemetry retry, corrupt settings backup and conservative demand. | Uncertain launch records intentionally require review. |
| Help/documentation | In-app Portuguese F1 guidance and synchronized local AUTONOMOUS.md workflows/recovery. | Screen-reader audit and comprehensive operator testing pending. |

This table applies every heuristic; it is an engineering inspection, not universal
usability certification. Keyboard/tab navigation, minimum size, tray restore, chart,
settings validation and shutdown were exercised separately in the new GUI smoke.

## Validation, provenance and reuse

All 108 existing test files/assertions remain unchanged. Twenty-nine new tests use
injected topology, inventories, process/launch factories and transports. They cover
MCT coverage/maximum/errors, settings/recovery, launch pin/budgets/intent/locking,
limited-path fallback and exclusive prepared-adapter behavior. GUI smokes use injected
readers by default. Real native acquisition separately reused OHM, discovered cores
automatically and enumerated USB metadata without opening a port. Short heartbeat,
process CPU-time and resident-memory measurements are execution observations, not
stress tests or long-run performance guarantees. Exact readings/metrics, historical
firmware provenance/hash, failures/fixes and verified checkpoint stay in the private
Increment 03.2 report/evidence; no legacy source or private path is published here.

Reuse requires Python 3.11/PyQt5; Windows, pywin32 and a compatible readable OHM
installation for real acquisition; pySerial for metadata/preparation. Simulation
needs no native acquisition. Future work may address additional core naming/topologies,
process-isolated cancellation, accessibility and separately authorized commissioning.

## Consulted primary foundations

- [OHM WMI schema](https://openhardwaremonitor.org/wordpress/wp-content/uploads/2011/04/OpenHardwareMonitor-WMI.pdf): CPU hardware/sensor parent relationships.
- [Win32_Processor](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-processor): physical-core inventory.
- [QueryFullProcessImageName](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-queryfullprocessimagenamew) and [process access rights](https://learn.microsoft.com/en-us/windows/win32/procthread/process-security-and-access-rights): limited read-only executable-path fallback without privilege changes.
- [pySerial API](https://pyserial.readthedocs.io/en/latest/pyserial_api.html): closed construction with port=None; exclusive argument is POSIX-specific, not a Windows exclusivity claim.
- [Qt tray icon](https://doc.qt.io/archives/qt-5.15/qsystemtrayicon.html): availability, actions and visibility.
- [Nielsen's ten heuristics](https://www.nngroup.com/articles/ten-usability-heuristics/): source of the scoped evaluation above.
