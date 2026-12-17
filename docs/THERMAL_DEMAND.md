# Thermal demand and serial reconciliation - Increment 02.1

This is an isolated, deterministic simulation layer, disconnected from live telemetry,
the historical GUI and real serial hardware. All executable validation uses fake
transport, telemetry and monotonic clocks. It does not certify physical cooling safety.

## Policy and state machine

`thermoguard_thermal/demand.py` separates Sample (temperature and monotonic timestamp),
validity/freshness, desired command, revision, readiness and connection generation.
`reconcile.py` binds the current policy revision to the serial revision and explicit
session before each worker write. One worker owns evaluator, reconciler and serial
ticks; no real OpenHardwareMonitor or pyserial adapter is included or imported.

Defaults: ON at >= 70 C; cold threshold <= 70 * 0.714 = 49.98 C; continuous cold
duration 60 s; telemetry freshness 5 s (inclusive at exactly 5 s); accepted simulation
range 0..150 C. All settings are finite and validated; an explicit OFF threshold may
replace the factor-derived threshold. These are conservative simulation defaults,
not empirically validated sampling, sensor bounds or hardware safety parameters.

| Condition | State / demand |
| --- | --- |
| Startup, missing/invalid/stale/out-of-order/future sample, provider error, bad clock, unready session | Fail-on / ON |
| Temperature >= ON threshold | ON; cancel cold countdown |
| Temperature <= OFF threshold, ready session, fresh continuity < delay | OFF pending / ON |
| Same conditions continuously observed for >= delay | OFF |
| Hysteresis band after verified policy OFF decision | retain OFF until ON boundary |
| Hysteresis band while demanding ON | retain ON; cancel countdown |

Continuity requires evaluated fresh samples with observation gaps <= freshness timeout.
A long scheduler gap restarts the delay even if a new sample is fresh. No expired GUI
timer authorizes OFF. Config/readiness/session changes invalidate the timer and demand
ON before reevaluation. Invalid sensor data cancels a countdown and demands ON. Sampling
cannot prove temperatures between observations. A monotonic rollback remains fail-on
until the previous watermark is reached; invalid data is never evidence for OFF.

## Reconciliation and command evidence

Every tick evaluates current thermal demand before serial I/O. Policy/context changes
create a current revision; unchanged demand avoids repeated byte transmissions. The
coordinator also detects an unexpected serial revision/desired-command change and
invalidates it. Serial reconciliation accepts an explicit session; mismatches reject
the queue request. New sessions clear old transmission evidence and require a fresh
policy reconciliation. An externally reported possible MCU reset uses
`SerialEngine.invalidate_session()` to invalidate readiness and queue without I/O.
This is NOT an automatic detector for an MCU reset with an otherwise open USB port.

Desired ON, queued ON, complete byte transmission, acknowledgment and physical cooling
are distinct. `ControlSnapshot.current_transmission` excludes evidence from obsolete
sessions/revisions or disconnected transport. ACK remains unverified and physical
cooling remains unknown, even after a complete ON write. No stale host cooling flag
can establish that fans are running. The synthetic hot/reset scenario exercises
reconciliation despite a stale legacy cooling belief; it does not establish the cause
of the operator's physical incident.

## Receiver framing limitation

Historical source reads newline-delimited ASCII ON/OFF and does not send ACK. A host
close/reopen cannot prove the MCU discarded a partial frame. The retaining-receiver
test deliberately preserves an `O` prefix across reconnection: new `ON\r\n` bytes
can become `OON`, which the historical parser would not recognize as ON. Host byte
transmission then remains complete while device acceptance is UNKNOWN. Reconnection
does not solve this protocol limitation. No flush, invented ACK, firmware change or
unverified synchronization preamble is implemented. The engine remains simulation-only.

## TKCP, implementation and acceptance boundary

Technical name: thermal demand hysteresis with session-bound reconciliation.
Nature: Engineering Adaptation; no new acronym or scientific originality claim.
Inputs: injected temperature/timestamps, validated policy, monotonic clock, serial
readiness/session and transmission evidence. Outputs: immutable demand/control
snapshots and explicitly queued fake transport frames. Maturity: synthetically tested,
not live integrated, physically accepted or deployed. Files: `thermoguard_thermal/`,
`thermoguard_serial/engine.py`, `tests/test_thermal_demand.py`. Request and original
validation ledger/checkpoint are preserved in private project evidence and report.

Reusable conditions: one worker, shared monotonic time domain, bounded truthful
telemetry/transport providers and explicit session invalidation. Limitations include
no physical feedback, no ACK, no receiver synchronization guarantee, no automatic MCU
reset detection, and no interrupted-I/O byte recall. Future work: bounded real adapters,
firmware identity, framing and separately authorized hardware-pilot acceptance.

Before any pilot: prohibit simultaneous controllers, confirm exclusive ownership,
verify deployed firmware and DTR/RTS/reset behavior, establish framing and ACK
compatibility, independently verify relay polarity/startup state, observe both fans
manually, define recovery/stop criteria and retain independent cooling availability.
Do not run a pilot, flash firmware or stress the CPU as part of this increment.
