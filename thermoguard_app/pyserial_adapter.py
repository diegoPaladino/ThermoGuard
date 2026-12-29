"""Prepared application adapter; native opening is disabled in this increment."""
import threading


class CommissioningRequired(RuntimeError):
    pass


class PortOwnership:
    _lock = threading.Lock()
    _owners = set()

    @classmethod
    def acquire(cls, port):
        key = port.upper().removeprefix('\\\\.\\')
        with cls._lock:
            if key in cls._owners:
                raise RuntimeError('exclusive_port_owner_exists')
            cls._owners.add(key)
        return key

    @classmethod
    def release(cls, key):
        with cls._lock:
            cls._owners.discard(key)


class PySerialTransport:
    """SerialEngine-compatible contract, executable only with an injected test backend.

    No configuration/UI flag can enable native open. Windows native exclusivity,
    DTR/RTS/reset, framing and firmware remain commissioning prerequisites.
    """
    def __init__(self, port, *, test_backend_factory=None):
        self.port, self._factory = port, test_backend_factory
        self._backend = self._lease = None

    @property
    def is_open(self):
        return self._backend is not None and self._backend.is_open

    def open(self, *, baudrate, write_timeout):
        if self._factory is None:
            raise CommissioningRequired('real_port_opening_disabled')
        if self._lease is not None:
            raise RuntimeError('transport_already_owned')
        lease = PortOwnership.acquire(self.port)
        self._lease = lease
        try:
            # port=None prevents constructor-side opening; only injected fakes run here.
            self._backend = self._factory(port=None, baudrate=baudrate, timeout=.2,
                                          write_timeout=write_timeout, exclusive=True,
                                          rtscts=False, dsrdtr=False)
            self._backend.port = self.port
            self._backend.open()
        except Exception:
            # Retain ownership if cleanup is uncertain.
            self.close()
            raise

    def write(self, data):
        if not self.is_open:
            raise RuntimeError('transport_closed')
        return self._backend.write(data)

    def close(self):
        if self._backend is not None:
            self._backend.close()
        self._backend = None
        if self._lease is not None:
            PortOwnership.release(self._lease)
            self._lease = None

    @staticmethod
    def prepare_native_closed(*, baudrate=9600, write_timeout=.5):
        """Factory preparation only, never used by startup or tests against real ports."""
        import serial
        return serial.Serial(port=None, baudrate=baudrate, timeout=.2,
                             write_timeout=write_timeout, exclusive=True)
