# ThermoGuard

Economic profile: ECONOMY MODE. This is an independent adoption of CoolerProprio
v11.2, currently an executable simulation MVP with synthetic tests and delivery governance.
Read private `.aiad/project.json` for PROJECT_ROOT, GITHUB_REMOTE and AIAD_HOME.
Consult the central AIAD_PROTOCOL_REGISTRY.md and relevant authoritative sections of
AI_DEVELOPMENT_PLAYBOOK.md; do not copy the toolkit or run its bootstrapper here.
Stop on identity conflict. Preserve the original ancestor repository and legacy tree.

Legacy sources and historical firmware are private under `.aiad/legacy/`. Preserve
byte integrity and provenance. Do not publish those sources, private identifiers,
absolute personal paths, feedback, caches or unreviewed legacy history. The historical
firmware has not been verified against the connected device; never assume its MCU.
No thermal-control changes, firmware writes, serial-port opens or stress tests are
authorized by adoption. Synthetic tests must never import/launch the control GUI.

Run `python -B -m unittest discover -s tests -v`. Legacy characterization requires
the private snapshot; public-only clones explicitly skip it. Passing characterization
reproduces existing defects and does not establish repaired or safe physical behavior.

Permanent delivery: `tools/finalize_feedback.py --increment VERSION --report REPORT.md
--expected-sha256 REVIEWED_HASH`. Validate the report, finish checks and publication,
then execute delivery as the final operational stage in the interactive operator
context. For Codex desktop delivery, use an authorized require_escalated invocation;
the sandbox account cannot access the operator's Explorer COM server. Never alter
execution policy, global focus settings or Windows security. Require independent
window, directory, exact selection and foreground observations; record sorting too.
FEEDBACK_ATUAL contains only requested current artifacts. Retain originals and new
per-execution evidence separately in ignored FEEDBACK_EVIDENCIAS.

Review every staged file and outgoing commit before a checkpoint. Never force push,
copy ancestor Git metadata, publish unrelated history or fabricate dates/activity.
Verify remote commit identity after successful publication.

IFDM centralization: the project finalizer is a thin manifest-checked adapter to
feedback/ifdm.py at private AIAD_HOME. Read the central feedback/README.md and IFDM
Playbook section. Do not duplicate the implementation. Mandatory automated acceptance
requires a valid visible/restored Explorer window, exact directory/selection and
foreground rechecked after settling. Human visual acceptance remains pending until
the operator confirms it; the prior instantaneous success report was disputed.
No global focus/security changes or simulated-key workarounds are allowed.

Increment 02 serial layer: thermoguard_serial/ is isolated from the legacy app.
Only injected fake enumeration, fake transport and controlled clocks are authorized
for executable validation. No real serial backend is included. Do not integrate or
actuate hardware without separate authorization. See docs/SERIAL_LIFECYCLE.md.


DCP v3.0: at EVERY development-task entry, run
`python -B tools/checkpoint_preflight.py` after verifying private identity and the
central manifest. The adapter invokes central checkpoint/dcr.py through AIAD_HOME,
uses America/Sao_Paulo on each invocation and keeps .aiad/dcp_state.json private.
Same-day reuse never bypasses identity/outgoing-change checks. The helper does not
intercept ChatGPT/Codex turns, commit or push; invocation is an agent requirement.
Increment 02.1 authorizes only isolated thermal demand and fake-serial integration.
Preserve the original 45 regression assertions. No real telemetry/serial/firmware,
live legacy execution, stress test or physical pilot is authorized. See
docs/THERMAL_DEMAND.md for policy, framing limitations and acceptance boundary.

Increment 03.0 adds main.py and thermoguard_sim/ for an exclusively synthetic PyQt5
GUI using the unchanged 02.1 engines. No real backend is present. The separate
`python -B -m tools.smoke_simulation` check may construct ONLY the new simulation
window; it must never import or launch the private legacy control GUI. Standard
regressions remain Qt-free and preserve all previous tests. See docs/SIMULATION.md
and docs/SIMULATION_ENGINEERING.md for startup, validation and limitations.

Increment 03.1 authorizes real read-only OpenHardwareMonitor telemetry through local
WMI, outside the GUI thread. Preserve the 85-test baseline and simulation interface.
thermoguard_telemetry/ uses SELECT-only queries, explicit CPU sensor selection and
bounded latest-only publication/retries. Synthetic tests must inject readers/COM;
real WMI checks are separate explicit operations. No OHM auto-launch, permission
changes, real serial backend, firmware write, fan actuation or stress test is allowed.
AED consolidates sanitized errors in ignored local/diagnostics; never publish runtime
sensor identities or raw exceptions. See docs/TELEMETRY.md and
docs/TELEMETRY_ENGINEERING.md for latency/shutdown and provider freshness limits.

Increment 03.2 adds autonomous read-only MCT acquisition and optional verified-path
OHM startup, plus local validated preferences and a three-tab UI. Native serial
opening remains disabled unconditionally; the prepared adapter lives in
thermoguard_app/pyserial_adapter.py and is validated only with injected fakes.
USB enumeration is metadata-only; a candidate is not commissioned hardware.
Do not restore readiness from settings or confuse a pinned OHM path/hash with
firmware identity. Prepare Windows startup locally only; do not activate OS startup
or unattended physical cooling. Preserve all 108 prior tests. See docs/AUTONOMOUS.md
and docs/AUTONOMOUS_ENGINEERING.md. Firmware inspection remains read-only/private.

Increment 03.3 adds thermoguard_protocol/ pure host/emulator state machines and an
in-memory TG1 bridge, plus a supervised preparation wizard. Preserve all 137 prior
tests and engine files. Candidate firmware is newly authored, uncommissioned and
non-actuating: no GPIO assignments/drivers or hardware-enable flag. No native serial
opening, flash or physical pilot is authorized. ACK is logical only; physical state
stays unknown. Wizard completion never grants authorization or persists readiness.
Standard tests remain GUI/native-import-free; use tools.smoke_commissioning separately.
See docs/PROTOCOL.md, docs/COMMISSIONING.md and docs/PROTOCOL_ENGINEERING.md.
