"""Single daemon owner, latest-only snapshots, bounded retries and sanitized diagnostics."""
from collections import deque
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import threading
import time
import uuid

from thermoguard_thermal import Sample
from .ohm import OHMReader, TelemetryError

ERROR_CODES = frozenset({
    'unsupported_platform', 'dependency_missing', 'permission_denied',
    'namespace_unavailable', 'provider_unavailable', 'query_failed',
    'inventory_limit', 'invalid_inventory', 'no_cpu_sensors',
    'sensor_missing', 'invalid_reading',
    'ambiguous_cpu_topology', 'ambiguous_cpu_discovery', 'missing_expected_cores',
    'invalid_core_reading', 'startup_owned_elsewhere', 'ambiguous_ohm_process',
    'ohm_path_unavailable', 'ohm_path_unverified', 'ohm_pin_mismatch',
    'ohm_launch_disabled', 'ohm_launch_budget_exhausted', 'ohm_launch_cooldown',
    'ohm_elevation_required', 'ohm_launch_failed',
    'ohm_launch_uncertain',
})


@dataclass(frozen=True)
class TelemetrySnapshot:
    sensors: tuple = ()
    selected: str | None = None
    sample: Sample | None = None
    code: str = 'inactive'
    attempts: int = 0
    duration: float | None = None
    next_poll: float | None = None
    generation: int = 0
    diagnostic_file: str | None = None
    diagnostic_failed: bool = False
    polling: bool = False


class TelemetryWorker:
    """No request queue and no thread replacement, even if a WMI call hangs.

    Only one poll is ever in flight. stop() never joins from the GUI. The daemon
    finishes COM cleanup if/when an OS call returns; Python cannot cancel that RPC.
    """
    def __init__(self, reader=None, *, clock=time.monotonic, interval=1.0,
                 maximum_backoff=30.0, diagnostic_dir=None):
        if (any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                for v in (interval, maximum_backoff))
                or interval < 1 or maximum_backoff < interval or maximum_backoff > 30):
            raise ValueError('Invalid polling interval/backoff')
        self.reader = reader if reader is not None else OHMReader()
        self.clock, self.interval, self.maximum_backoff = clock, interval, maximum_backoff
        self._lock = threading.Lock()
        self._poll_owner = threading.Lock()
        self._wake, self._stop = threading.Event(), threading.Event()
        self._enabled = False
        self._selected = None
        self._generation = self._attempts = 0
        self._snapshot = TelemetrySnapshot()
        self._thread = None
        self._delay = interval
        self._errors = {}
        self.events = deque(maxlen=128)
        self._directory = (Path(diagnostic_dir) if diagnostic_dir is not None else
                           Path(__file__).resolve().parents[1] / 'local/diagnostics')
        self._diagnostic = self._directory / ('telemetry_' + uuid.uuid4().hex + '.json')
        self._diagnostic_failed = False

    def activate(self, enabled):
        with self._lock:
            if self._stop.is_set():
                return
            if self._enabled == enabled:
                return
            self._enabled = bool(enabled)
            self._generation += 1
            self._selected = None
            self._delay = self.interval
            self._snapshot = TelemetrySnapshot(code='waiting' if enabled else 'inactive',
                                                generation=self._generation)
            if enabled and self._thread is None:
                self._thread = threading.Thread(target=self._run, name='ohm-read-only', daemon=True)
                self._thread.start()
        self._wake.set()

    def select(self, identifier):
        with self._lock:
            if identifier == self._selected:
                return
            self._selected = identifier
            self._generation += 1
            self._snapshot = TelemetrySnapshot(
                sensors=self._snapshot.sensors, selected=identifier,
                code='waiting' if identifier else 'selection_required', generation=self._generation)
        self._wake.set()

    def snapshot(self):
        with self._lock:
            return self._snapshot

    def sample(self):
        return self.snapshot().sample

    def poll_once(self):
        """Worker operation; direct invocation is only for injected-reader tests."""
        if not self._poll_owner.acquire(blocking=False):
            return self.snapshot()
        try:
            with self._lock:
                if not self._enabled or self._stop.is_set():
                    return self._snapshot
                generation, selected = self._generation, self._selected
                previous_sensors = self._snapshot.sensors
                self._attempts = min(self._attempts + 1, 2**31 - 1)
                attempts = self._attempts
                self._snapshot = replace(self._snapshot, polling=True, attempts=attempts)
            started = self.clock()
            sensors, sample = (), None
            try:
                sensors = tuple(self.reader())
                if not sensors:
                    code = 'no_cpu_sensors'
                elif selected is None:
                    code = 'selection_required'
                else:
                    matches = [sensor for sensor in sensors if sensor.identifier == selected]
                    if len(matches) != 1:
                        code = 'sensor_missing'
                    elif matches[0].celsius is None:
                        code = 'invalid_reading'
                    else:
                        # Conservative age includes the complete WMI query latency.
                        sample, code = Sample(matches[0].celsius, started), 'ok'
            except TelemetryError as error:
                sensors = previous_sensors
                code = error.code if error.code in ERROR_CODES else 'query_failed'
            except Exception:
                sensors = previous_sensors
                code = 'query_failed'
            finished = self.clock()
            with self._lock:
                if generation != self._generation or self._stop.is_set():
                    return self._snapshot  # A late result never crosses source/selection generations.
                error = code in ERROR_CODES
                delay = self._delay if error else self.interval
                self._delay = min(self.maximum_backoff, self._delay * 2) if error else self.interval
                if error:
                    self._errors[code] = min(self._errors.get(code, 0) + 1, 2**31 - 1)
                if not self.events or self.events[-1][1] != code:
                    self.events.append((finished, code))
                self._snapshot = TelemetrySnapshot(
                    sensors, selected, sample, code, attempts, max(0, finished - started),
                    finished + delay, generation,
                    str(self._diagnostic) if self._errors else None, self._diagnostic_failed)
            self._write_diagnostic('poll_completed')
            return self.snapshot()
        finally:
            self._poll_owner.release()

    def _write_diagnostic(self, stage):
        if not self._errors:
            return
        snapshot = self.snapshot()
        # Fixed fields/codes only: no sensor names, identifiers, hostname or raw COM text.
        payload = dict(schema=1, application='ThermoGuard ' + getattr(self, 'version', '03.1'), stage=stage,
                       timestamp_utc=datetime.now(timezone.utc).isoformat(),
                       expected='read_only_cpu_temperature', observed=snapshot.code,
                       attempts=snapshot.attempts, query_duration=snapshot.duration,
                       errors=dict(self._errors), decision='bounded_retry_or_stop',
                       selected=bool(snapshot.selected), physical_state='unknown')
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            temporary = self._diagnostic.with_suffix('.tmp')
            temporary.write_text(json.dumps(payload, indent=2), encoding='utf-8')
            temporary.replace(self._diagnostic)
        except OSError:
            self._diagnostic_failed = True
            with self._lock:
                self._snapshot = replace(self._snapshot, diagnostic_failed=True)

    def _run(self):
        next_allowed = 0.0
        try:
            while not self._stop.is_set():
                self._wake.clear()
                with self._lock:
                    enabled = self._enabled
                if enabled and self.clock() >= next_allowed:
                    snapshot = self.poll_once()
                    next_allowed = snapshot.next_poll or self.clock() + self.interval
                delay = max(0, next_allowed - self.clock()) if enabled else self.maximum_backoff
                self._wake.wait(delay)
        finally:
            self._write_diagnostic('worker_stopped')

    def stop(self):
        self._stop.set()
        self._wake.set()
        with self._lock:
            self._enabled = False
            self._generation += 1
            self._snapshot = replace(self._snapshot, sample=None, code='stopped',
                                     next_poll=None, generation=self._generation, polling=False)

    def is_alive(self):
        return self._thread is not None and self._thread.is_alive()

    def wait_stopped(self, timeout=.2):
        """For CLI/tests only. GUI shutdown deliberately never joins a COM worker."""
        if self._thread is not None:
            self._thread.join(timeout)
        return not self.is_alive()
