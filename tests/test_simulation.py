"""New simulation only: controlled clock, memory transport, no Qt or legacy imports."""
import math
import unittest

from thermoguard_serial import State
from thermoguard_sim.model import MemoryTransport, Simulation


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now

    def advance(self, seconds=.1):
        self.now += seconds


class SimulationTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.sim = Simulation(clock=self.clock)
        self.sim.set_temperature(80)
        self.addCleanup(self.sim.close)

    def ticks(self, count=1, interval=.1):
        for _ in range(count):
            self.clock.advance(interval)
            result = self.sim.tick()
        return result

    def connect(self):
        result = self.ticks(5)
        self.assertEqual(result.serial.state, State.CONNECTED)
        return result

    def test_startup_transmits_only_to_memory(self):
        result = self.connect()
        self.assertEqual(result.thermal.desired_command, "ON")
        self.assertEqual(result.current_transmission.command, "ON")
        self.assertEqual(result.physical_cooling, "unknown")
        self.assertEqual(result.acknowledged_command, "unverified")
        self.assertEqual(list(self.sim.transports[-1].frames), [b"ON\r\n"])

    def test_countdown_hysteresis_and_hot_reactivation(self):
        self.connect()
        self.sim.configure(on_c=70, off_c=50, off_delay=2)
        self.sim.set_temperature(40)
        self.ticks()
        self.assertAlmostEqual(self.sim.countdown(), 2)
        result = self.ticks(5, .5)
        self.assertEqual(result.thermal.desired_command, "OFF")
        self.assertEqual(result.current_transmission.command, "OFF")
        self.sim.set_temperature(60)
        self.assertEqual(self.ticks().thermal.desired_command, "OFF")
        self.sim.set_temperature(70)
        self.assertEqual(self.ticks().thermal.desired_command, "ON")

    def test_missing_and_stale_invalidate_off_and_recover(self):
        self.connect()
        self.sim.configure(on_c=70, off_c=50, off_delay=1)
        self.sim.set_temperature(40)
        self.ticks(4, .5)
        for mode in ("missing", "stale"):
            self.sim.set_telemetry(mode)
            result = self.ticks()
            self.assertEqual(result.thermal.validity, mode)
            self.assertEqual(result.thermal.desired_command, "ON")
            self.assertIsNone(self.sim.countdown())
            self.sim.set_telemetry("fresh")
            self.ticks()
            self.assertAlmostEqual(self.sim.countdown(), 1)

    def test_disconnect_invalidates_transmission_and_reconnects_new_session(self):
        old = self.connect()
        self.sim.set_connected(False)
        result = self.ticks()
        self.assertIsNone(result.current_transmission)
        self.assertEqual(result.thermal.desired_command, "ON")
        self.assertFalse(self.sim.transports[-1].is_open)
        self.ticks(10, .5)
        self.assertNotEqual(self.sim.snapshot.serial.state, State.CONNECTED)
        self.sim.set_connected(True)
        result = self.ticks(25, .5)
        self.assertEqual(result.serial.state, State.CONNECTED)
        self.assertGreater(result.serial.session, old.serial.session)
        self.assertEqual(result.current_transmission.session, result.serial.session)

    def test_configuration_rejection_preserves_policy(self):
        old = self.sim.thermal.policy
        with self.assertRaises(ValueError):
            self.sim.configure(on_c=40, off_c=50, off_delay=1)
        self.assertEqual(self.sim.thermal.policy, old)

    def test_policy_change_restarts_countdown(self):
        self.connect()
        self.sim.set_temperature(40)
        self.ticks(5, .5)
        self.sim.configure(on_c=75, off_c=45, off_delay=5)
        self.ticks()
        self.assertAlmostEqual(self.sim.countdown(), 5)

    def test_invalid_manual_temperature_and_modes(self):
        for value in (-1, 151, math.nan, math.inf, True, "70"):
            with self.assertRaises(ValueError):
                self.sim.set_temperature(value)
        with self.assertRaises(ValueError):
            self.sim.set_telemetry("real")
        with self.assertRaises(TypeError):
            self.sim.set_connected("COM1")

    def test_waveform_uses_elapsed_time_and_manual_stops_it(self):
        self.sim.automatic = True
        self.clock.advance(15 * math.pi / 2)
        self.sim.tick()
        self.assertAlmostEqual(self.sim.temperature, 85)
        self.sim.set_temperature(42)
        self.ticks(10)
        self.assertEqual(self.sim.temperature, 42)

    def test_bounded_diagnostics_and_transmissions(self):
        self.connect()
        for i in range(400):
            self.sim.set_telemetry("missing" if i % 2 else "fresh")
            self.ticks()
        self.assertEqual(len(self.sim.events), 128)
        self.assertLessEqual(len(self.sim.serial.events()), 128)
        self.assertLessEqual(len(self.sim.transports[-1].frames), 128)
        self.assertNotIn("SIMULATED_MEMORY", repr(self.sim.events))

    def test_shutdown_is_idempotent_and_stops_all_work(self):
        self.connect()
        snapshot = self.sim.snapshot
        self.sim.close()
        self.sim.close()
        self.assertEqual(self.sim.serial.snapshot().state, State.STOPPED)
        self.assertTrue(all(not t.is_open for t in self.sim.transports))
        self.assertIs(self.sim.tick(), snapshot)

    def test_memory_transport_disconnect_is_bounded(self):
        transport = MemoryTransport(lambda: False)
        with self.assertRaises(OSError):
            transport.open()
        self.assertFalse(transport.is_open)


if __name__ == "__main__":
    unittest.main()
