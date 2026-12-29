# Increment 03.1 — Read-only OHM telemetry composition

Historical 03.1 record. The 03.2 main window adds MCT and verified OHM startup;
see [AUTONOMOUS_ENGINEERING.md](AUTONOMOUS_ENGINEERING.md).

Technical name: single-owner WMI telemetry with generation-bound latest snapshots.
Acronym: none introduced. Nature: Engineering Adaptation of established COM, WMI,
dependency injection and synchronized snapshot techniques. No originality claim.
Maturity: synthetically tested with a separate local read-only sensor/GUI check;
human usability acceptance and physical actuation remain unvalidated.

## Problem, inputs and architecture

The operator requested real CPU temperature input while preserving the 85-test
simulation baseline and memory-only actuation. `thermoguard_telemetry/ohm.py`
performs only local SELECT queries against `root\OpenHardwareMonitor`, joining
temperature sensors to exact CPU hardware parents. `worker.py` owns all external
telemetry calls on one lazily started daemon thread, initializes/releases COM in
that thread, and publishes one immutable latest snapshot behind a short lock.
No COM object crosses into the GUI. There is no task/result queue or worker pool.

Inputs: published OHM CPU hardware and temperature records, explicit sensor choice,
mode, monotonic clock and existing thermal policy. Outputs: bounded sensor inventory,
selected sample, fixed status/error codes, attempts/timing and sanitized diagnostics.
Queries are capped at 256 rows each; inventory identifiers are unique, text is bounded
and control characters are removed. Values must be finite numeric temperatures
within 0–150 °C; invalid values remain identifiable but cannot provide valid samples.
No temperature average or default sensor selection is performed.

`thermoguard_sim/model.py` adds only a cache-provider binding and resets thermal
evaluation when the source/selection changes. `gui.py` reads cached snapshots on its
existing 100 ms timer and presents two source modes, sensor identity, retrieval age,
temperature/demand and ongoing/retry state. The serial and thermal engines are
unchanged. Serial enumeration and transmission remain exclusively in memory.
`main.py` still starts in simulated telemetry mode; importing the new package never
connects to WMI. `tools/check_telemetry.py` is an explicitly invoked real inventory
check; `tools/smoke_telemetry.py` uses fakes unless `--real` is explicitly requested
with a sensor identifier. No legacy GUI import or launch is used.

## Ownership, latency, recovery and shutdown

The worker polls sequentially, with a minimum 1 s after completion and exponential
error backoff capped at 30 s. Input changes cannot bypass the background poll budget.
Generation changes invalidate late in-flight results and clear cached samples.
Metadata changes observed by the GUI require renewed selection. Poll duration is
included in sample age by timestamping the beginning of the query; delayed results
can therefore already be stale on arrival. Existing five-second freshness rules
conservatively demand ON and restart OFF continuity after recovery.

WMI's semisynchronous return/forward-only flags reduce collection overhead; they
are not a hard query timeout. ConnectServer's max-wait flag is likewise not a
short end-to-end latency guarantee. An OS/provider call may block indefinitely.
The GUI never joins that worker on close; it stops its timer/memory engine,
invalidates publication and signals stop. COM cleanup follows only if the call
returns. A daemon can be cut off during interpreter exit, so terminal diagnostic
completion, COM cleanup and bounded process exit are not guaranteed. No overlapping
or replacement worker, thread kill, provider restart or security change is used.

OHM exposes no measurement timestamp. Retrieval freshness cannot establish the
physical freshness of repeatedly returned constant values. The original OHM source
can map an internally missing sensor value to zero; that ambiguity is documented,
not inferred away. Sensor identifiers are provider/session identities, not immutable
physical identities. No physical safety, CPU-load/stress or fan behavior is certified.

## AED and privacy

One sanitized JSON file per failed session is updated atomically under ignored
`local/diagnostics/`; fixed error-code counts and in-memory events are bounded.
It records stage, expected/observed conditions, attempts, duration and retry/stop
decision, with recovery and final status when available. Raw exceptions, COM objects,
hostnames and sensor identities are excluded. Disk failure is surfaced separately.
Artifacts are not opened per poll. Previous session files are retained; the on-disk
session history has no automatic retention limit. GUI sensor names and the explicit
real-check output are local information; actual findings remain in ignored evidence
and the requested private report, not this public record.

## Validation, UHE and reuse

All 85 prior regression tests remain unchanged. Twenty-three additional tests in
`tests/test_telemetry.py` inject COM/readers and controlled clocks, covering exact
CPU joins, invalid readings, limits/duplicates, HRESULT sanitation, COM cleanup,
selection, stale/slow reception, source generations, non-overlap, bounded retries,
diagnostic consolidation/failure and nonblocking shutdown. Standard regression
imports neither Qt nor native WMI. Separate GUI smokes exercise explicit selection,
mode transitions, recovery and responsiveness during an injected blocked call.
A separate read-only real probe and native GUI check verified accessible CPU
sensors; exact values/timings and original outputs are in private evidence.

Focused VWS/UHE findings: the permanent banner distinguishes real telemetry from
simulated actuation, source/sensor controls are explicit, synthetic controls disable
in real mode, temperature/validity/demand are visible near the source controls,
and diagnostic/status text offers recovery without relying on color. Existing
scrolling and standard Qt keyboard controls remain. User study, screen-reader
evaluation, full DPI matrix and exhaustive ten-heuristic acceptance remain pending.
Portuguese first-use/recovery instructions: [TELEMETRY.md](TELEMETRY.md).

Request/validation ledger, original outputs, private sensor findings and subsequent
verified Git checkpoint reside in the Increment 03.1 private report/evidence.
Reuse requires Python 3.11, PyQt5 for the GUI, pywin32 for Windows real telemetry,
a running compatible OHM namespace and read permission. Simulation remains available
without pywin32 or OHM. Future work could assess process-isolated cancellation and
provider timestamps; this increment implements neither. Hardware integration remains
separately authorized work.

## Verified primary foundations

- [OHM WMI provider schema](https://openhardwaremonitor.org/wordpress/wp-content/uploads/2011/04/OpenHardwareMonitor-WMI.pdf): namespace, CPU hardware parent, sensor identity/type/value; no measurement timestamp.
- [Original OHM Sensor implementation](https://raw.githubusercontent.com/openhardwaremonitor/openhardwaremonitor/master/WMI/Sensor.cs): published fields and null-to-zero behavior.
- [Microsoft semisynchronous WMI](https://learn.microsoft.com/en-us/windows/win32/wmisdk/making-a-semisynchronous-call-with-vbscript): return/forward-only query flags.
- [Microsoft ConnectServer](https://learn.microsoft.com/en-us/windows/win32/wmisdk/swbemlocator-connectserver): local namespace connection and max-wait policy.
- [Microsoft COM initialization](https://learn.microsoft.com/en-us/windows/win32/api/combaseapi/nf-combaseapi-coinitializeex): thread-owned initialization and balanced cleanup.
- [Python 3.11 threading](https://docs.python.org/3.11/library/threading.html): daemon shutdown and cooperative events; no arbitrary thread cancellation.
