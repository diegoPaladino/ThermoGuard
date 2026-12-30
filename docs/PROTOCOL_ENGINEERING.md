# TG1 session reconciliation and non-actuating commissioning rehearsal

Technical name: bounded session reconciliation with logical acknowledgment.
Acronym: TG1 denotes the versioned ThermoGuard wire contract, not a novel algorithm.
Nature: Engineering Adaptation of bounded line framing, stop-and-wait responses,
sequence rejection, communication leases and Qt staged workflows. No scientific
originality is claimed. Maturity: software prototype and synthetic validation;
compiled ESP32 firmware, physical commissioning and human acceptance remain pending.

Problem/context: historical ON/OFF writes cannot identify a peer, prove acceptance
or reconcile MCU resets. The current monitor must retain MCT/OHM, conservative
thermal demand and all existing regression assertions while preventing physical
serial activation. The historical source remains private, byte-preserved and is
not evidence of the connected MCU, installed firmware or relay polarity.

Architecture/files: `thermoguard_protocol/link.py` implements bounded host/peer state
machines and framing; `simulation.py` connects both in memory to the current demand;
`scenarios.py` supplies deterministic fault rehearsal. Candidate firmware resides in
`firmware/thermoguard_candidate/`. `thermoguard_app/commissioning.py` prepares a
supervised Qt workflow; `gui.py` presents emulator-only diagnostics. The original
thermal/serial engines and native-open block are retained. Inputs are current demand,
monotonic time, transient boot/session tokens and bounded bytes. Outputs are at most
one host frame per tick, bounded peer responses, immutable knowledge snapshots,
fixed diagnostic codes and a preparation result with no hardware authorization.

Foundations: [protocol contract and primary Espressif API reference](PROTOCOL.md).
Stop-and-wait matching, timeout invalidation and sequence numbers are established
techniques. The device watchdog is a communication lease, not an independently
validated hardware safety mechanism. Receiving a successful ACK cannot establish
physical fan motion; candidate firmware intentionally has no GPIO actuation.

OMP: connection/ACK/boot/session knowledge is transient and never restored across
restart. No new configuration mechanism or persisted physical acceptance is introduced.
Existing local preferences remain separate from current authorization/readiness.
AED/VWS: errors are fixed codes with bounded session events; GUI diagnostics show
unknown state and recovery. Wizard failures keep the next stage incomplete, display
a sanitized error and permit an explicit retry. No raw port identities or exceptions
are published, and no unbounded report files are produced by memory rehearsals.

Validation: 30 new standard-library tests cover protocol transitions, framing, exact
ACK matching, obsolete sequences, loss/reset/watchdog/recovery, bounded operation,
fresh-instance state and memory-bridge shutdown. Standard regression imports no GUI,
WMI or PySerial backend. Separate Qt smoke verifies staged gating, keyboard use,
failure recovery, cancellation, truthful completion, diagnostics and shutdown.
All 137 baseline tests/engines remain unchanged. Original outputs, private source
provenance, request/validation ledger, actual totals, screenshots/performance results
and the subsequent verified checkpoint are retained in the private Increment 03.3
report/evidence. Public-only legacy characterization explicitly skips as before.

Usability inspection: visible step/status and permanent simulation label; Portuguese
language and physical-unknown explanation; cancel/back/retry; standard Qt buttons;
mandatory understanding and verified software result; visible pending checklist;
keyboard navigation; advanced placement keeps the dashboard concise; sanitized error
and recovery instructions; synchronized local manual. This applies all ten Nielsen
heuristics proportionally and retains the prior three-tab evaluation. It is not an
operator study, accessibility certification or hardware acceptance.

Limits: no hardware identity attestation, electrical calibration, compiled firmware
parity, real UART timing/reset/partial-I/O validation, physical feedback, long-run
availability or hard real-time safety guarantee. Timings are candidate values; native
opening is still blocked unconditionally. No compiler was available on PATH in this
cycle; source inspection is reported separately from Python emulator validation.
The protocol assumes a nonhostile local link and does not authenticate messages.
Reuse requires serialized state-machine calls, bounded reads, fresh tokens and
current demand rather than a stale command replay. Future work requires explicit
commissioning authority, a pinned board/toolchain, independent physical safe state,
OS-exclusive serial ownership and observed fan feedback before any deployment.
