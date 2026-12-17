# Serial lifecycle — Increment 02.0

This independent package is a simulation-tested engineering adaptation of established
finite-state machines, dependency injection, bounded retry and connection ownership.
It is disconnected from the original thermal application. No real enumeration or
serial backend is supplied, imported or executed. The caller must explicitly inject
an enumerator and a factory returning a closed transport. No default hardware target
or private device identifier is embedded in source.

## Components and integration boundary

- `thermoguard_serial/discovery.py`: immutable device metadata, read-only enumerator
  protocol, VID/PID plus optional serial/interface selection; rejects ambiguity.
- `thermoguard_serial/engine.py`: configuration, transport protocol, lifecycle owner,
  bounded diagnostics, immutable snapshots and explicit demand reconciliation.
- `tests/test_serial_engine.py`: fake enumeration, fake transport, controlled clock
  and worker wait. Thread tests use events for synchronization, without sleeps.

Create one engine per independently owned connection. Run `run()` in a dedicated
worker, or call `step()` from a worker scheduler. Do not execute either on the GUI
thread. Future GUI integration can call `set_demand`, `reconcile`, `request_stop`
and poll `snapshot()`/`events()`; these never perform transport I/O or invoke GUI
callbacks. Snapshot locks are never held across transport operations. Concurrent
ticks use a nonblocking owner lock; a second tick cannot open a duplicate connection.
There is no process-wide or cross-instance port lock in this increment.

## State machine

| Current state | Condition | Next state |
| --- | --- | --- |
| Initializing | first worker tick | Discovering |
| Discovering | exactly one matching candidate | Connecting |
| Connecting | same metadata revalidated, open succeeds | Connected |
| Discovering / Connecting / Connected | enumeration, identity, health or I/O failure | Degraded after cleanup |
| Degraded | next tick | Reconnecting |
| Reconnecting | monotonic retry deadline reached | Discovering |
| Any active state | cancellation and owner cleanup | Stopped |
| Any active state | cleanup exception | Stopped, cleanup_failed |
| Stopped | subsequent ticks | Stopped (terminal) |

Connection changes clear pending commands. Discovery repeats after a bounded retry;
it never selects the first of several matches. A serial identity is pinned after
successful connection and follows port-number changes. Without serial metadata,
unique VID/PID selection is possible but `identity_verified` stays false: continuity
of an individual physical device cannot be established. Even a pinned USB serial
only verifies selected metadata, not MCU, firmware or physical cooling identity.

Default configuration: 9600 baud; retry delay 1 s, multiplier 2, maximum 30 s;
health enumeration every 1 s; write deadline/transport write timeout 0.5 s;
command TTL 2 s; worker tick 0.05 s; event capacity 128. Consecutive identical
event codes in the same state are coalesced with a saturated count. Diagnostics
contain fixed codes and monotonic timestamps, never raw exception text or device
identifiers. Full successful connection resets the retry delay. No jitter is added.

## Command evidence and stale work

`set_demand(ON/OFF/None)` changes desired intent and returns a revision; it does
not queue bytes. `reconcile(current_revision)` requires a connected session and
queues one current command with a deadline and connection generation. No demand is
automatically queued after connection or reconnection. Reconciliation is a caller
contract: the engine cannot independently validate real thermal demand.

Only ASCII `ON\r\n` and `OFF\r\n` frames are accepted. Each tick makes at most one
write. Partial returns retain the remaining suffix and confirmed-byte count;
invalid counts, exceptions and elapsed deadlines invalidate work. A changed/expired
partly written frame forces cleanup and reconnect instead of concatenating commands.
Changes during an in-flight partial write cannot replace that frame's queue slot.
A write exception records only previously confirmed bytes and an uncertain outcome;
the exception may have occurred after additional unknown bytes reached the driver.
Complete byte transmission remains historical evidence, not proof of acknowledgment.

Snapshots distinguish desired command, queued command, last transmission (revision,
session, byte count, completeness, outcome), acknowledgment (`unverified`) and
physical cooling (`unknown`). These last two fields never become verified here.
Cancellation cannot recall bytes already accepted by an in-flight write. It clears
pending work and the owner closes on its next tick. A cleanup exception stops
reconnection to avoid assigning ownership while an old connection may still exist.

## Foundations, validation and limitations (TKCP)

Technical name: serial connection lifecycle with demand reconciliation. No new
acronym or scientific originality is claimed. Inputs are injected metadata,
transport, clock, configuration, current-demand revisions and cancellation; outputs
are connection states, explicit byte-write attempts and bounded evidence snapshots.
Nature: Engineering Adaptation. Maturity: synthetically tested; no deployed,
hardware, live-GUI or human physical acceptance.

The private Increment 02 request and validation ledger are preserved separately in
`FEEDBACK_EVIDENCIAS`. The requested report records original test outputs, exit codes,
commit and publication outcome. The existing central IFDM adapter is reused without
modification; foreground human visual acceptance remains pending.

Primary references checked for this increment:

- [Python monotonic clock](https://docs.python.org/3/library/time.html#time.monotonic):
  monotonic deadlines rather than civil-time retry scheduling.
- [pySerial API](https://pyserial.readthedocs.io/en/latest/pyserial_api.html): writes
  return byte counts; write timeouts and port-open DTR/RTS side effects must be
  considered by a future adapter. A timeout does not prove no bytes were sent.
- [pySerial device metadata](https://pyserial.readthedocs.io/en/latest/tools.html#serial.tools.list_ports.ListPortInfo):
  USB metadata may be absent and port names alone cannot establish persistence.

No adapter latency has been measured: Python cannot forcibly interrupt an arbitrary
injected backend blocked in open/write/close/enumeration. Future adapters must
provide finite operation bounds and assess cancellation/reset behavior. Closing and
reopening a port does not establish that firmware discarded a partial line. Hardware
acceptance must resolve receiver framing, DTR/RTS resets and deployed firmware before
any real write. There is no firmware acknowledgment parser, physical feedback,
thermal policy, telemetry validity policy, GUI integration or hardware safety claim.

Reuse requires a single connection owner, truthful metadata, bounded backend calls,
monotonic clock and an external reconciler. Next increment: simulated telemetry
validity and demand reconciliation policy, followed by separately authorized adapter
and hardware acceptance. Future investigation may assess latency, fairness and
receiver resynchronization; these are engineering questions, not novelty claims.


## Increment 02.1 compatibility update

Explicit `reconcile(revision, session=...)` rejects an obsolete connection generation.
`invalidate_session()` reports possible reset/readiness loss without performing I/O;
new connections clear prior-session transmission evidence. The coordinator in
[thermal demand](THERMAL_DEMAND.md) reevaluates current policy before fake writes.
The receiver-buffer limitation remains unresolved; reconnect is not resynchronization.
The original 35 serial tests and 10 pre-existing adapter/characterization tests remain
unchanged. No live integration or real backend has been introduced.
