"""Bounded, single-owner simulation using the unchanged production-independent engines."""
from collections import deque
import math
import time

from thermoguard_serial import Device, Identity, SerialEngine
from thermoguard_thermal import Controller, DemandEngine, Policy, Sample


class MemoryTransport:
    """Closed in-memory sink. No OS handle, port or device is ever acquired."""
    def __init__(self, available):
        self.available = available
        self.is_open = False
        self.frames = deque(maxlen=128)

    def open(self, **_kwargs):
        if not self.available():
            raise OSError("simulated_disconnect")
        self.is_open = True

    def write(self, data):
        if not self.is_open or not self.available():
            raise OSError("simulated_disconnect")
        self.frames.append(bytes(data))
        return len(data)

    def close(self):
        self.is_open = False


class Simulation:
    """Only constant-time memory adapters run on the Qt timer's owning thread.

    The clock is injectable for tests; runtime uses monotonic elapsed time.
    Waveform is a synthetic scenario, never a physical thermal model.
    """
    MODES = ("fresh", "missing", "stale")

    def __init__(self, *, clock=time.monotonic):
        self.clock = clock
        self.started = clock()
        self.temperature = 65.0
        self.automatic = True
        self.connected = True
        self.telemetry = "fresh"
        self.sample_provider = None
        self._frozen = None
        self.stopped = False
        self.events = deque(maxlen=128)
        self._last_status = None
        self.transports = deque(maxlen=4)
        device = Device("SIMULATED_MEMORY", 0xFFFF, 0xFFFF, "SIMULATION")

        def factory(_device):
            transport = MemoryTransport(lambda: self.connected)
            self.transports.append(transport)
            return transport

        self.serial = SerialEngine(
            Identity(device.vid, device.pid, device.serial_number),
            lambda: (device,) if self.connected else (), factory, clock=clock)
        self.thermal = DemandEngine(self._sample, policy=Policy(off_c=50.0), clock=clock)
        self.controller = Controller(self.thermal, self.serial)
        self.snapshot = None

    def _sample(self):
        if self.sample_provider is not None:
            return self.sample_provider()
        if self.telemetry == "missing":
            return None
        if self.telemetry == "stale":
            return self._frozen
        return Sample(self.temperature, self.clock())

    def set_sample_provider(self, provider):
        """Bind a cache-only provider; never call external telemetry from this owner."""
        self.sample_provider = provider
        self.thermal.configure(self.thermal.policy)

    def set_temperature(self, value):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 150:
            raise ValueError("Temperature must be finite and within 0..150")
        self.temperature = float(value)
        self.automatic = False

    def set_telemetry(self, mode):
        if mode not in self.MODES:
            raise ValueError("Unknown telemetry mode")
        if mode == "stale" and self.telemetry != "stale":
            # Explicitly inject an already expired sample for immediate visibility.
            self._frozen = Sample(self.temperature,
                                  self.clock() - self.thermal.policy.freshness_timeout - 1)
        self.telemetry = mode

    def set_connected(self, connected):
        if type(connected) is not bool:
            raise TypeError("Expected bool")
        if self.connected and not connected:
            self.serial.invalidate_session()
        self.connected = connected

    def configure(self, *, on_c, off_c, off_delay):
        policy = Policy(on_c=on_c, off_c=off_c, off_delay=off_delay)
        self.thermal.configure(policy)

    def tick(self):
        if self.stopped:
            return self.snapshot
        if self.automatic and self.sample_provider is None:
            self.temperature = 60 + 25 * math.sin((self.clock() - self.started) / 15)
        self.snapshot = self.controller.tick()
        snap = self.snapshot
        status = (snap.serial.state.value, snap.serial.session, snap.thermal.state.value,
                  snap.thermal.validity, snap.thermal.desired_command,
                  snap.current_transmission.command if snap.current_transmission else None)
        if status != self._last_status:
            self.events.append((self.clock(), status))
            self._last_status = status
        return snap

    def countdown(self):
        if self.snapshot is None or self.snapshot.thermal.below_since is None:
            return None
        return max(0.0, self.thermal.policy.off_delay -
                   (self.clock() - self.snapshot.thermal.below_since))

    def close(self):
        if not self.stopped:
            self.serial.request_stop()
            self.serial.step()
            self.stopped = True
