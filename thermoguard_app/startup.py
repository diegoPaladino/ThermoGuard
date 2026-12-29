"""Verified OHM reuse/start and metadata discovery, called only by the telemetry worker."""
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import threading
import time
import json
import math
import os

from thermoguard_telemetry.ohm import TelemetryError
from . import platform
from .settings import executable_digest


@contextmanager
def launch_lock(path):
    """Project-scoped OS-released lock around recheck + launch; never kill processes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as stream:
        stream.seek(0, 2)
        if stream.tell() == 0:
            stream.write(b'0')
            stream.flush()
        stream.seek(0)
        try:
            if __import__('sys').platform == 'win32':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise TelemetryError('startup_owned_elsewhere') from None
        try:
            yield
        finally:
            stream.seek(0)
            if __import__('sys').platform == 'win32':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


@dataclass(frozen=True)
class StartupSnapshot:
    ohm: str = 'waiting'
    device: str = 'not_checked'
    candidates: int = 0
    launch_attempts: int = 0


class StartupSupervisor:
    def __init__(self, store, *, processes=platform.ohm_processes, launch=platform.launch_ohm,
                 enumerate_devices=platform.serial_metadata, digest=executable_digest, clock=time.monotonic):
        self.store, self.processes, self.launch = store, processes, launch
        self.enumerate_devices, self.digest, self.clock = enumerate_devices, digest, clock
        self._lock = threading.Lock()
        self._snapshot = StartupSnapshot()
        self._attempts = 0
        self._last_launch = None
        self._child = None
        self.pid_alive = platform.process_alive
        self.wall_clock = time.time

    def snapshot(self):
        with self._lock:
            return self._snapshot

    def _publish(self, ohm, device, count):
        with self._lock:
            self._snapshot = StartupSnapshot(ohm, device, count, self._attempts)

    def ensure(self):
        settings = self.store.get()
        device, count = 'disabled', 0
        if settings.discover_devices:
            try:
                devices = self.enumerate_devices()
                count = len(devices)
                matches = [d for d in devices if (d.vid, d.pid) == (settings.device_vid, settings.device_pid)]
                device = ('identity_not_configured' if settings.device_vid is None else
                          'candidate_uncommissioned' if len(matches) == 1 else
                          'device_missing' if not matches else 'ambiguous_device')
            except Exception:
                device = 'device_inventory_failed'
        try:
            with launch_lock(self.store.path.parent / 'ohm-startup.lock'):
                existing = self.processes()
                if len(existing) > 1:
                    raise TelemetryError('ambiguous_ohm_process')
                if existing:
                    path = existing[0].get('ExecutablePath')
                    if not path:
                        raise TelemetryError('ohm_path_unavailable')
                    try:
                        digest = self.digest(path)
                    except (ValueError, OSError):
                        raise TelemetryError('ohm_path_unverified') from None
                    if settings.ohm_path:
                        if Path(path).resolve() != Path(settings.ohm_path).resolve() or digest != settings.ohm_sha256:
                            raise TelemetryError('ohm_pin_mismatch')
                    else:
                        self.store.update(ohm_path=str(Path(path).resolve()), ohm_sha256=digest)
                    self._publish('existing_verified', device, count)
                    return
                # A launched child still alive also prevents a second launch while WMI catches up.
                if self._child is not None and self._child.poll() is None:
                    self._publish('waiting_wmi', device, count)
                    return
                if not settings.automatic_ohm:
                    raise TelemetryError('ohm_launch_disabled')
                if not settings.ohm_path:
                    raise TelemetryError('ohm_path_unverified')
                if self.digest(settings.ohm_path) != settings.ohm_sha256:
                    raise TelemetryError('ohm_pin_mismatch')
                record_path = self.store.path.parent / 'ohm-launch.json'
                previous = {}
                if record_path.exists():
                    try:
                        if record_path.stat().st_size > 4096:
                            raise ValueError('Oversized launch ledger')
                        previous = json.loads(record_path.read_text(encoding='utf-8'))
                        if (type(previous['attempts']) is not int or not 1 <= previous['attempts'] <= 2
                                or type(previous['started']) not in (int, float)
                                or not math.isfinite(previous['started'])
                                or previous.get('pid') is not None and
                                (type(previous['pid']) is not int or previous['pid'] <= 0)):
                            raise ValueError('Invalid launch ledger')
                    except (ValueError, KeyError, TypeError):
                        raise TelemetryError('ohm_launch_uncertain') from None
                    self._attempts = max(self._attempts, previous['attempts'])
                    if previous.get('pid') is None:
                        raise TelemetryError('ohm_launch_uncertain')
                    if self.pid_alive(previous['pid']) is not False:
                        raise TelemetryError('ohm_launch_uncertain')
                    if self.wall_clock() - previous['started'] < 30:
                        raise TelemetryError('ohm_launch_cooldown')
                if self._attempts >= 2:
                    raise TelemetryError('ohm_launch_budget_exhausted')
                if self._last_launch is not None and self.clock() - self._last_launch < 30:
                    raise TelemetryError('ohm_launch_cooldown')
                self._attempts += 1
                self._last_launch = self.clock()
                def save_record(pid):
                    temporary = record_path.with_suffix('.tmp')
                    with temporary.open('w', encoding='utf-8') as stream:
                        json.dump(dict(attempts=self._attempts, started=self.wall_clock(), pid=pid), stream)
                        stream.flush()
                        os.fsync(stream.fileno())
                    temporary.replace(record_path)
                # Durable intent before side effect: interruption never silently retries a launch.
                save_record(None)
                try:
                    self._child = self.launch(Path(settings.ohm_path))
                except OSError as error:
                    raise TelemetryError('ohm_elevation_required' if getattr(error, 'winerror', None) == 740
                                         else 'ohm_launch_failed') from None
                save_record(self._child.pid)
                self._publish('waiting_wmi', device, count)
        except TelemetryError as error:
            self._publish(error.code, device, count)
            raise
        except (OSError, ValueError):
            self._publish('ohm_path_unverified', device, count)
            raise TelemetryError('ohm_path_unverified') from None
