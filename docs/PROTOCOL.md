# TG1 candidate communication contract — Increment 03.3

Status: software candidate, uncommissioned. The production serial opening gate
remains unconditional. No deployed board, firmware, relay polarity, safety timeout
or physical cooling response has been verified. A TG1 ACK means **logical command
acceptance**, never a physically verified fan state. Physical state is always unknown.

## Wire contract

Candidate speed: 9600 baud, 8N1. LF terminates a frame; CR, nonprintable bytes,
non-ASCII input, empty tokens and extra fields are rejected. Single ASCII spaces
separate tokens. Maximum 127 bytes before LF; overflow/control bytes discard the
entire line through LF. No permissive legacy ON/OFF fallback exists.

`S` is a fresh host session and `B` a fresh boot token: exactly 16 uppercase hex
characters. Random tokens distinguish sessions; they are neither authentication nor
proof of unique hardware identity. `N` is canonical decimal 1..2147483647 without
leading zeros. `C` is exactly ON or OFF. All messages start with `TG1`.

| Direction | Frame after TG1 | Meaning |
|---|---|---|
| Host → peer | `HELLO S` | Invalidate prior logical command/session and request identity. |
| Peer → host | `ID S B TGESP32-CANDIDATE UNCOMMISSIONED` | Candidate family/version identity and current boot; no installed-device attestation. |
| Host → peer | `SYNC S B` | Explicitly reconcile the identified session/boot. |
| Peer → host | `READY S B` | Protocol session ready in memory, physical readiness unverified. |
| Host → peer | `SET S B N C` | Accept current desired logical command with increasing sequence. |
| Peer → host | `ACK S B N C` | Echo exact accepted sequence and command. |
| Host → peer | `PING S B N` | Renew communication lease using a newer sequence. |
| Peer → host | `PONG S B N` | Exact heartbeat response. |
| Peer → host | `FAULT S B WATCHDOG` | Communication lease expired; session invalidated. |

Both sides reject unsupported identity/grammar, obsolete session/boot and mismatched
response fields. The device accepts only increasing SET/PING sequences. An identical
duplicate of the latest SET returns the same ACK without renewing the lease; a
conflicting duplicate, older SET, repeated SYNC or repeated PING cannot extend it.
Sequence exhaustion requires a new handshake. HELLO invalidates the old session
even if received during an existing one; a delayed HELLO may interrupt availability
but cannot establish physical authorization. There is no persistent command journal.

## Host and peer lifecycle

`thermoguard_protocol/link.py` is a pure, single-owner state machine with no native
I/O or background thread. `Host.tick(current_demand)` emits at most one frame.
The caller must use `feed(bytes)` for received responses; emitted bytes do not prove
transport completion. Exactly one operation may await a response; no command queue
or automatic replay exists. The reference bridge passes bytes synchronously in memory.

Handshake and response timeout is 1 s; handshake retries wait at least 1 s after
invalidation. Idle heartbeat is due after 0.5 s. Invalid/late/missing responses leave
the pending operation to expire; expired responses cannot revive readiness. A changed
demand while SET is pending invalidates that session immediately. After disconnect,
reset, watchdog, timeout or sequence exhaustion, transmitted/acknowledged knowledge
is cleared; recovery identifies a new session and sends the **current** demand.
These timings are provisional software choices, not hardware safety acceptance.

The reference peer expires its lease at 3 s, before processing incoming commands.
It clears readiness/session and returns to conservative logical ON. This does not
energize an output. A paused GUI/host does not prove that physical cooling continues.
The protocol is not a certified safety system, hostile-link defense or reliable
delivery guarantee; there is no checksum/authentication, and corrupted bytes that
form another valid command cannot universally be detected. Physical feedback needs
separately designed and accepted sensors and electrical behavior.

Python framing processes at most 4096 input bytes and 32 messages per call. Larger
chunks are rejected wholesale and require LF resynchronization; a native adapter
must use bounded reads. Buffer length is 127, host event history 128, one pending
operation, no unbounded queues. Firmware uses fixed arrays, a 256-byte RX budget per
loop and no String/readStringUntil/delay. Its nonblocking TX capacity check drops
responses when full, causing host timeout/reconciliation rather than queue growth.
Timing depends on caller scheduling and actual UART implementation, not hard real-time.

## Candidate firmware and integration boundary

`firmware/thermoguard_candidate/thermoguard_candidate.ino` is newly authored for the
Arduino ESP32 API. It implements the same TG1 grammar/session/sequence/watchdog
semantics. There are no GPIO assignments, pin writes, relay drivers or hardware-enable
flags. Board, relay polarity, boot behavior and safe-state parameters remain
**UNCOMMISSIONED**. It is not a deployable cooling controller. It has not been
compiled with an ESP32 toolchain or run on a board in this increment. Source review
and Python emulation do not establish compiled-firmware equivalence or electrical safety.

The old isolated serial and thermal packages remain unchanged. The application
continues its original memory-only serial controller and additionally supplies the
current thermal demand to `thermoguard_protocol/simulation.py`, a separate in-memory
TG1 host/emulator bridge. Diagnostics distinguishes the original unverified serial
write from the emulator's logical ACK and the unknown physical state. Connection
simulation also disconnects/reconciles the TG1 bridge. Neither path calls the native
PySerial adapter. Historical firmware is privately preserved and never copied here;
its unversioned ON/OFF behavior is incompatible with TG1 and is not auto-detected.

## Validation and reuse

Run `python -B -m unittest discover -s tests -v` and
`python -B -m thermoguard_protocol.scenarios`. Protocol tests inject time/tokens,
cover fragmentation/overflow, incorrect identity/session/boot/sequence/ACK, malformed
commands, missing/late ACK, duplicate handling, heartbeat loss, watchdog boundary,
reset, interruption, current-demand recovery, bounded history and shutdown. The
candidate source check verifies absence of actuation APIs; it is not a compiler.
Qt tests live separately in `tools/smoke_commissioning.py` to keep standard regression
discovery free from GUI/native imports. See [operator preparation](COMMISSIONING.md).

Native integration remains future work: supervised board identity, compiler/core
version, UART/DTR/RTS reset behavior, exclusive OS ownership, bounded partial writes
and reads, electrical polarity, independent safe state, physical observation and
explicit operator authorization. No software rehearsal or local setting unlocks it.

Primary API foundation: [Espressif Arduino ESP32 Serial API](https://docs.espressif.com/projects/arduino-esp32/en/latest/libraries/serial.html)
for available/read/write/availableForWrite. This API reference supports source design,
not actual board performance or this candidate's compilation/physical acceptance.
