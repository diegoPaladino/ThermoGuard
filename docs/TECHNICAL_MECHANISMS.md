# IFDM — Interactive Foreground Delivery Mechanism

Classification: Engineering Adaptation. Maturity: synthetic and partial operational
validation; foreground human visual acceptance pending. No scientific originality claim.

Problem: an instantaneous API observation can disagree with the operator's visible
experience. The operator explicitly reported background delivery despite the previous
report's foreground_confirmed=True. The old helper did not restore minimized windows
or verify focus after settling. The exact visual-failure cause remains unresolved.

Provenance: independent checkpoint 4bfd8adba67b04e2b8f314427b278dbd5a0041c3;
that checkpoint is not universal validation. Prior reports/evidence remain private and
unchanged. The public record now reconciles the discrepancy rather than claiming
foreground human acceptance.

Implementation: tools/finalize_feedback.py is a small adapter loading feedback/ifdm.py
from the registered AIAD_HOME, verified against the central SHA-256 manifest. Full
TKCP record and primary Microsoft references reside in central feedback/README.md;
the toolkit is not copied or published with this repository.

Inputs: private identity, canonical root, reviewed report filename/hash, increment.
Outputs: preserved report prefix, unique evidence directory, individual window/folder/
selection/foreground observations, failure classification and appended report.
The central helper initializes COM, performs native selection, restores minimized
Explorer, requests foreground through supported APIs, then independently rechecks
at three points across a bounded settling interval, with at most two attempts.

A sandbox account can be denied access to the operator's Explorer. Use authorized
interactive operator context. PowerShell execution policy is not changed; Python is
the delivery route. Background windows/API success/taskbar flashing are incomplete.
Automated verification must never be presented as human visual acceptance.

Validation: 19 central synthetic cases and 5 project adapter cases, using fake
backends and isolated files. A single current interactive pilot is recorded privately;
operator visual acceptance is requested in the resulting report. No hardware or
thermal operation is performed or certified by this mechanism.

For the Increment 03.0 simulation composition record, see
[SIMULATION_ENGINEERING.md](SIMULATION_ENGINEERING.md).
The Increment 03.1 read-only WMI adaptation is recorded in
[TELEMETRY_ENGINEERING.md](TELEMETRY_ENGINEERING.md).
Increment 03.2 MCT/startup/OMP and the ten-heuristic evaluation:
[AUTONOMOUS_ENGINEERING.md](AUTONOMOUS_ENGINEERING.md).

Reuse requires compatible Windows/COM/pywin32, trusted central identity/manifest and
authorized desktop execution. Other platforms require a compatible route. Windows
can deny activation; record incomplete AFDP/VFD and recovery path without changing
security/global focus settings, simulating keys, terminating Explorer or retrying
without bounds. Future work includes accessibility and additional session validation.
