# Verified native feedback delivery

Nature: Engineering Adaptation of established Windows Shell/COM and foreground APIs;
no scientific originality claim. Maturity: locally operational in the legacy checkout;
independent-root delivery acceptance is recorded privately per execution.

Problem: creating a script or launching Explorer does not prove that the operator
can see the requested artifact. A sandbox account can be denied access to the
interactive user's shell even in the same Windows session.

Implementation: `tools/finalize_feedback.py` checks local identity and report/source
integrity, initializes COM, requests native folder/file selection, observes the
Explorer window, directory, selection and foreground handle, and records a unique
evidence run. Date-modified sorting is requested only for the relevant folder.
Inputs: private project identity, reviewed report filename/hash and increment.
Outputs: preserved report prefix, appended delivery status, private JSON evidence
and integrity manifest. Exit 0 requires all four independent delivery observations.

Evidence: four isolated helper tests cover success gating, path escape, missing
artifacts and preservation of earlier runs. Prior native execution verified all four
observations and folder sorting; current-root results remain separate. No hardware
or human-perception acceptance follows from helper tests or API return codes.

Limitations: Windows session permissions and foreground rules can block delivery;
use only authorized interactive-user execution and permitted taskbar/folder fallback.
The helper requires private local identity and preserved source, not distributed in
a public-only clone. No security policy changes, shell termination or coordinate
input automation are allowed. Public documentation is a mechanism record, not a
copy of private request/validation ledgers, which remain in local feedback evidence.

Reuse only where identity, private evidence retention, report selection and desktop
permissions are compatible. Broader platform portability and accessibility testing
are future work, not established capabilities. Foundations are the native Windows
Shell selection APIs, COM initialization and observation of actual window handles;
this increment reuses validated local code without changing those API contracts.
