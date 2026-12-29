"""MCT: exact single-CPU physical-core coverage, no package/GPU/board mixing."""
from dataclasses import dataclass
import math
import re
import threading

from thermoguard_telemetry.ohm import OHMReader, Sensor, TelemetryError
from thermoguard_telemetry.worker import TelemetryWorker
from .platform import processor_cores

CORE_NAME = re.compile(r'(?:CPU\s+)?Core\s*#(\d+)', re.IGNORECASE)


@dataclass(frozen=True)
class MCTSnapshot:
    code: str = 'waiting'
    expected: int | None = None
    cores: tuple = ()
    maximum: float | None = None


def maximum_core_temperature(sensors, expected):
    if type(expected) is not int or not 1 <= expected <= 256:
        raise TelemetryError('ambiguous_cpu_topology')
    if not sensors:
        raise TelemetryError('missing_expected_cores')
    if len({sensor.parent for sensor in sensors}) != 1:
        raise TelemetryError('ambiguous_cpu_discovery')
    cores = {}
    for sensor in sensors:
        match = CORE_NAME.fullmatch(sensor.name.strip())
        if match:
            index = int(match.group(1))
            if index in cores or not 1 <= index <= expected:
                raise TelemetryError('ambiguous_cpu_discovery')
            cores[index] = sensor
    if set(cores) != set(range(1, expected + 1)):
        raise TelemetryError('missing_expected_cores')
    values = [sensor.celsius for sensor in cores.values()]
    try:
        invalid = any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                      or not 0 <= v <= 150 for v in values)
    except OverflowError:
        invalid = True
    if invalid:
        raise TelemetryError('invalid_core_reading')
    ordered = tuple(cores[index] for index in sorted(cores))
    return max(values), ordered


class MCTSource:
    def __init__(self, supervisor=None, reader=None, topology=processor_cores):
        self.supervisor = supervisor
        self.reader = reader if reader is not None else OHMReader()
        self.topology = topology
        self._lock = threading.Lock()
        self._snapshot = MCTSnapshot()

    def snapshot(self):
        with self._lock:
            return self._snapshot

    def __call__(self):
        sensors, expected = (), None
        try:
            if self.supervisor is not None:
                self.supervisor.ensure()
            expected = self.topology()
            sensors = self.reader()
            maximum, cores = maximum_core_temperature(sensors, expected)
            snapshot = MCTSnapshot('ok', expected, cores, maximum)
        except TelemetryError as error:
            with self._lock:
                self._snapshot = MCTSnapshot(error.code, expected, tuple(sensors))
            raise
        except Exception:
            with self._lock:
                self._snapshot = MCTSnapshot('query_failed', expected, tuple(sensors))
            raise TelemetryError('query_failed') from None
        with self._lock:
            self._snapshot = snapshot
        return (Sensor('MCT', 'Máxima dos núcleos físicos', cores[0].parent, cores[0].hardware_name, maximum),)


class AutomaticTelemetryWorker(TelemetryWorker):
    def __init__(self, *args, **kwargs):
        self.version = '03.2'
        super().__init__(*args, **kwargs)

    def activate(self, enabled):
        super().activate(enabled)
        if enabled:
            self.select('MCT')
