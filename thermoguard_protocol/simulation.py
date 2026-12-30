"""One bounded memory exchange per GUI tick; no worker or transport backend."""
from .link import Host, Emulator


class ProtocolSimulation:
    def __init__(self, clock):
        self.host = Host(clock)
        self.device = Emulator(clock)
        self.closed = False

    def step(self, desired, connected):
        if self.closed:
            return self.host.snapshot()
        if connected and not self.host.connected:
            self.host.connect()
        elif not connected and self.host.connected:
            self.host.disconnect()
        fault = self.device.tick()
        if connected:
            self.host.feed(fault)
        packet = self.host.tick(desired)  # desired remains current even while disconnected
        if connected:
            self.host.feed(self.device.feed(packet))
        return self.host.snapshot()

    def close(self):
        self.closed = True
        self.host.disconnect()
