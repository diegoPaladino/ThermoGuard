"""Single-owner finite-state machine. I/O belongs exclusively to step()/run()."""
from collections import deque
from dataclasses import dataclass, replace
from enum import Enum
import math
import threading
import time
from typing import Callable, Protocol

from .discovery import Device, Enumerator, Identity, select_device


class State(str, Enum):
    INITIALIZING = "initializing"
    DISCOVERING = "discovering"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    DEGRADED = "degraded"
    RECONNECTING = "reconnecting"
    STOPPED = "stopped"


@dataclass(frozen=True)
class Config:
    baudrate: int = 9600
    initial_backoff: float = 1.0
    multiplier: float = 2.0
    max_backoff: float = 30.0
    poll_interval: float = 1.0
    write_timeout: float = 0.5
    command_ttl: float = 2.0
    worker_interval: float = 0.05
    event_limit: int = 128

    def __post_init__(self):
        for name in ("initial_backoff", "max_backoff", "poll_interval", "write_timeout",
                     "command_ttl", "worker_interval"):
            value = getattr(self, name)
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite and positive")
        if not math.isfinite(self.multiplier) or self.multiplier < 1:
            raise ValueError("multiplier must be finite and >= 1")
        if self.initial_backoff > self.max_backoff:
            raise ValueError("initial_backoff exceeds maximum")
        if type(self.baudrate) is not int or self.baudrate <= 0:
            raise ValueError("baudrate must be a positive integer")
        if type(self.event_limit) is not int or self.event_limit < 1:
            raise ValueError("event_limit must be a positive integer")


class Transport(Protocol):
    """Factory returns a CLOSED transport. Operations must have bounded latency.

    No real implementation is supplied/authorized in this increment. Future
    adapters must bound open/close/write and assess DTR/RTS and device reset.
    """
    @property
    def is_open(self) -> bool: ...
    def open(self, *, baudrate: int, write_timeout: float) -> None: ...
    def write(self, data: bytes) -> int: ...
    def close(self) -> None: ...


@dataclass(frozen=True)
class Event:
    timestamp: float
    code: str
    state: State
    count: int = 1


@dataclass(frozen=True)
class Transmission:
    command: str
    revision: int
    session: int
    confirmed_bytes: int
    complete: bool
    outcome: str


@dataclass(frozen=True)
class Snapshot:
    state: State
    desired_command: str | None
    demand_revision: int
    queued_command: str | None
    last_transmission: Transmission | None
    session: int
    retry_at: float | None
    next_backoff: float
    identity_verified: bool
    cleanup_failed: bool
    acknowledged_command: str = "unverified"
    physical_cooling: str = "unknown"
    readiness_invalidated: bool = False


@dataclass
class _Pending:
    command: str
    revision: int
    session: int
    expires: float
    offset: int = 0
    write_deadline: float | None = None
    writing: bool = False


class SerialEngine:
    def __init__(self, identity: Identity, enumerate_devices: Enumerator,
                 transport_factory: Callable[[Device], Transport], *,
                 config: Config = Config(), clock: Callable[[], float] = time.monotonic):
        self.identity, self.config = identity, config
        self._enumerate, self._factory, self._clock = enumerate_devices, transport_factory, clock
        self._lock, self._owner = threading.RLock(), threading.Lock()
        self._cancel = threading.Event()
        self._reset = threading.Event()
        self._state = State.INITIALIZING
        self._transport = self._device = self._pending = self._last = None
        self._desired = None
        self._revision = self._session = 0
        self._retry_at = None
        self._delay = config.initial_backoff
        self._poll_at = 0.0
        self._cleanup_failed = False
        self._events = deque(maxlen=config.event_limit)

    def _event(self, code):
        with self._lock:
            item = Event(self._clock(), code, self._state)
            if self._events and (self._events[-1].code, self._events[-1].state) == (code, self._state):
                item = replace(item, count=min(self._events.pop().count + 1, 2**31 - 1))
            self._events.append(item)

    def _transition(self, state):
        with self._lock:
            self._state = state
            self._event("state_changed")

    def snapshot(self):
        # Never hold this lock across injected I/O. GUI callers only read snapshots.
        with self._lock:
            return Snapshot(self._state, self._desired, self._revision,
                            self._pending.command if self._pending else None, self._last,
                            self._session, self._retry_at, self._delay,
                            self.identity.serial_number is not None, self._cleanup_failed,
                            readiness_invalidated=self._reset.is_set())

    def events(self):
        with self._lock:
            return tuple(self._events)

    def set_demand(self, command: str | None) -> int:
        if command not in (None, "ON", "OFF"):
            raise ValueError("Only ON, OFF or no demand is supported")
        with self._lock:
            self._revision += 1
            self._desired = command
            # Replacing a partly written frame requires a new connection: the
            # receiver's line buffer must never concatenate different commands.
            if self._pending and self._pending.offset:
                self._event("partial_demand_invalidated")
            if self._pending and not self._pending.offset and not self._pending.writing:
                self._pending = None
            return self._revision

    def reconcile(self, revision: int, *, session: int | None = None) -> bool:
        """Explicit current-demand authorization for this connection generation."""
        with self._lock:
            if (self._cancel.is_set() or self._reset.is_set() or self._state != State.CONNECTED
                    or session is not None and session != self._session
                    or revision != self._revision or self._desired is None
                    or self._pending is not None):
                self._event("reconciliation_rejected")
                return False
            self._pending = _Pending(self._desired, revision, self._session,
                                     self._clock() + self.config.command_ttl)
            self._event("command_queued")
            return True

    def invalidate_session(self):
        """Report possible MCU reset/readiness loss; never infer a physical reset."""
        self._reset.set()
        with self._lock:
            self._pending = self._last = None

    def request_stop(self):
        """Nonblocking cancellation; the owner performs cleanup on its next step."""
        self._cancel.set()
        with self._lock:
            self._pending = None

    def _close(self):
        if self._transport is None:
            return True
        try:
            self._transport.close()
        except Exception:
            with self._lock:
                self._cleanup_failed = True
            self._event("cleanup_failed")
            self._transition(State.STOPPED)
            return False  # Do not reconnect while ownership cleanup is uncertain.
        self._transport = None
        return True

    def _fail(self, code):
        with self._lock:
            self._pending = None
            self._retry_at = self._clock() + self._delay
            self._delay = min(self.config.max_backoff, self._delay * self.config.multiplier)
        self._event(code)  # Fixed codes only; no device identifiers/raw exceptions.
        if self._close():
            self._transition(State.DEGRADED)

    def step(self):
        """One bounded worker tick; overlapping calls never duplicate ownership."""
        if not self._owner.acquire(blocking=False):
            return self.snapshot()
        try:
            if self._state == State.STOPPED:
                return self.snapshot()
            if self._cancel.is_set():
                self._close()
                self._transition(State.STOPPED)
            elif self._reset.is_set():
                self._reset.clear()
                self._fail("session_invalidated")
            elif self._state == State.INITIALIZING:
                self._transition(State.DISCOVERING)
            elif self._state == State.DISCOVERING:
                self._discover()
            elif self._state == State.CONNECTING:
                self._connect()
            elif self._state == State.CONNECTED:
                self._communicate()
            elif self._state == State.DEGRADED:
                self._transition(State.RECONNECTING)
            elif self._state == State.RECONNECTING and self._clock() >= self._retry_at:
                self._transition(State.DISCOVERING)
            return self.snapshot()
        finally:
            self._owner.release()

    def _discover(self):
        try:
            device, outcome = select_device(self._enumerate(), self.identity)
        except Exception:
            self._fail("enumeration_failed")
            return
        if device is None:
            self._fail("device_" + outcome)
            return
        self._device = device
        self._transition(State.CONNECTING)

    def _connect(self):
        try:
            current, _ = select_device(self._enumerate(), self.identity)
            if current != self._device:
                self._fail("discovery_changed_before_open")
                return
            self._transport = self._factory(self._device)
            self._transport.open(baudrate=self.config.baudrate, write_timeout=self.config.write_timeout)
            if not self._transport.is_open:
                raise OSError("closed after open")
        except Exception:
            self._fail("connection_failed")
            return
        if self._cancel.is_set():
            self._close()
            self._transition(State.STOPPED)
            return
        with self._lock:
            if self._device.serial_number is not None:
                self.identity = replace(self.identity, serial_number=self._device.serial_number,
                                        interface=self._device.interface)
            self._session += 1
            self._last = None
            self._pending = None
            self._retry_at = None
            self._delay = self.config.initial_backoff
            self._poll_at = self._clock()
        self._transition(State.CONNECTED)

    def _communicate(self):
        try:
            if not self._transport.is_open:
                self._fail("disconnected")
                return
            if self._clock() >= self._poll_at:
                current, outcome = select_device(self._enumerate(), self.identity)
                if current != self._device:
                    self._fail("device_" + outcome if current is None else "device_changed")
                    return
                self._poll_at = self._clock() + self.config.poll_interval
        except Exception:
            self._fail("health_check_failed")
            return
        with self._lock:
            pending = self._pending
            if pending is None or self._cancel.is_set():
                return
            stale = (pending.revision != self._revision or pending.session != self._session
                     or self._clock() >= pending.expires)
            if pending.write_deadline is None:
                pending.write_deadline = self._clock() + self.config.write_timeout
            expired = self._clock() >= pending.write_deadline
            if not stale and not expired:
                pending.writing = True
        if stale or expired:
            # A partial frame cannot safely be abandoned on the same connection.
            if pending.offset:
                self._fail("partial_frame_invalidated")
            else:
                with self._lock:
                    if self._pending is pending:
                        self._pending = None
                self._event("stale_command_rejected" if stale else "write_timeout")
            return
        data = (pending.command + "\r\n").encode("ascii")
        try:
            count = self._transport.write(data[pending.offset:])
            if type(count) is not int or not 0 <= count <= len(data) - pending.offset:
                raise OSError("invalid write count")
        except Exception:
            with self._lock:
                self._last = Transmission(pending.command, pending.revision, pending.session,
                                          pending.offset, False, "uncertain")
            self._fail("write_failed")
            return
        with self._lock:
            pending.writing = False
            pending.offset += count
            complete = pending.offset == len(data)
            late = self._clock() >= pending.write_deadline
            self._last = Transmission(pending.command, pending.revision, pending.session,
                                      pending.offset, complete, "transmitted" if complete else "partial")
            if complete and self._pending is pending:
                self._pending = None
        if late:
            self._fail("write_deadline_exceeded")
        else:
            self._event("bytes_transmitted" if complete else "partial_write")

    def run(self, wait=None):
        """Run in ONE dedicated worker. Default wait is cancellation-interruptible.

        Inject a controlled wait/clock for deterministic simulation. No GUI callbacks
        are invoked; poll immutable snapshots/events from the future GUI thread.
        """
        wait = self._cancel.wait if wait is None else wait
        try:
            while self.snapshot().state != State.STOPPED:
                self.step()
                if self.snapshot().state != State.STOPPED:
                    wait(self.config.worker_interval)
        finally:
            self.request_stop()
            self.step()
