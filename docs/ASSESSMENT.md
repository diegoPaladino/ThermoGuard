# Increment 01.0 assessment and safe validation

This is legacy adoption, not a new-project bootstrap. No application behavior was
changed. The authoritative private assessment is delivered separately; this file
contains only portable engineering guidance.

## Synthetic strategy

Run `python -B -m unittest discover -s tests -v` from this directory. Tests extract
selected legacy methods through AST and bind only fake widgets, timers, telemetry
and serial transport. They never import the application, construct Qt, query live
telemetry or open a serial port. Passing tests document existing hazards, not fixes
or hardware acceptance. In Increment 02, replace characterization expectations
with safe-behavior assertions as each defect is fixed.

Cover dropped/stale/nonfinite telemetry during countdown, manual OFF during an
active timer, repeated failed writes, target edits, reconnect ownership, partial
writes, acknowledgments and shutdown with pending work. Use a fake monotonic clock
for boundary timing. Integration tests must prevent every real transport operation.

## Increment 02 proposal

1. Independent repository adoption is established; preserve its non-actuating baseline.
2. Define a telemetry-validity policy and physical fail-safe policy with the operator;
   stop stale timers and validate finite, sensible configuration values.
3. Give the countdown one explicit lifecycle across manual commands, errors,
   reconnection, configuration changes and shutdown.
4. Separate requested, transmitted, acknowledged and physically observed states.
   Confirm the installed firmware/protocol before any live pilot.
5. Move bounded serial/WMI/startup work away from the GUI thread; introduce explicit
   connection ownership, discovery identity and bounded retry/logging.
6. Redraw graph artists selectively without injecting target values as measurements;
   persist only validated user settings, never connection readiness.

## Measurement plan

Do not run the legacy application solely to collect a baseline: its polling may
actuate cooling. First build an isolated fake-transport/telemetry harness. For fixed
idle, 1 Hz telemetry, missing-data and reconnect scenarios, measure process CPU time
over elapsed monotonic time (state normalization), RSS and private bytes where
available, GUI heartbeat delay, WMI/write/render latency and log growth. Record
sample duration, warmup, environment and percentiles. Compare the same synthetic
workload before/after; no CPU stress or physical cooling changes. A diagnostic
collector's resource use is not an application baseline.

## Permanent feedback delivery

Use `tools/finalize_feedback.py --increment VERSION --report REPORT.md
--expected-sha256 REVIEWED_HASH` with the active interpreter after completing all
other work. The caller must run in the interactive operator context. A sandbox
account can see Explorer processes while access to the operator's shell COM server
is denied. In Codex, use an authorized execution outside the sandbox for this
explicitly requested desktop action; preserve execution policy and focus settings.

The finalizer validates identity, reviewed report content, the single-artifact
delivery folder and legacy source integrity. It initializes COM before native
selection, then independently observes the Explorer window, directory, selected
report and foreground handle. Exit 0 requires all four. Exit 2 means delivery is
partial or blocked; process launch/API success does not count as visual proof.
Evidence and a pre-delivery report copy are saved in a new private directory each
time; delivery outcomes are appended to the same report. No application test runs
are part of finalization. Use the Python entry point where PowerShell scripts are
blocked; never disable execution policy to run a delivery wrapper.


## Independent adoption

The public checkout intentionally excludes the legacy application and historical firmware.
Local characterization reads the private preserved snapshot under `.aiad/legacy/source/`;
public-only clones explicitly skip those five cases. No original source was refactored.


## IFDM central adoption

The project finalizer now verifies and loads the single central feedback/ifdm.py
implementation through AIAD_HOME. Its central tests cover settled foreground and
false-success prevention; project tests cover adapter identity/integrity. Preserve
the previous disputed foreground evidence. The corrected mechanism restores minimized
Explorer and rechecks exact folder/selection/foreground after settling; automated
results remain distinct from pending operator visual acceptance.
