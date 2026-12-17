"""Worker-only coordination of current demand and injected serial transport."""
from dataclasses import dataclass

from thermoguard_serial.engine import SerialEngine, Snapshot, State, Transmission
from .demand import DemandEngine, DemandSnapshot


@dataclass(frozen=True)
class ControlSnapshot:
    thermal: DemandSnapshot
    serial: Snapshot
    current_transmission: Transmission | None
    acknowledged_command: str = "unverified"
    physical_cooling: str = "unknown"


class Controller:
    """Call tick() from one worker; never attach this to the live legacy app yet.

    Every tick evaluates current telemetry BEFORE any serial write. A connection
    session, demand revision or readiness change invalidates the previous binding.
    """
    def __init__(self, thermal: DemandEngine, serial: SerialEngine):
        self.thermal, self.serial = thermal, serial
        self._binding = None
        self._serial_revision = None

    def tick(self):
        before = self.serial.snapshot()
        ready = before.state == State.CONNECTED and not before.readiness_invalidated
        demand = self.thermal.evaluate(ready=ready, session=before.session)
        binding = (demand.revision, before.session, ready)
        if (binding != self._binding or before.demand_revision != self._serial_revision
                or before.desired_command != demand.desired_command):
            self._serial_revision = self.serial.set_demand(demand.desired_command)
            self._binding = binding
        last = before.last_transmission
        already_sent = (last is not None and last.complete and last.outcome == "transmitted"
                        and last.revision == self._serial_revision and last.session == before.session
                        and last.command == demand.desired_command)
        if ready and not already_sent and self.serial.snapshot().queued_command is None:
            self.serial.reconcile(self._serial_revision, session=before.session)
        after = self.serial.step()
        last = after.last_transmission
        current = (last if ready and after.state == State.CONNECTED
                   and after.session == demand.session and not after.readiness_invalidated
                   and last is not None and last.revision == self._serial_revision
                   and last.session == after.session else None)
        return ControlSnapshot(demand, after, current)
