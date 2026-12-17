"""Non-actuating thermal scenarios with fake transport, telemetry and clocks."""
from dataclasses import replace
import math
import unittest

from thermoguard_serial import Device, Identity, SerialEngine, State
from thermoguard_thermal import Controller, DemandEngine, Policy, Sample, ThermalState
from test_serial_engine import Clock, FakeTransport


class ThermalPolicy(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.value = 85.0
        self.sample = "fresh"
        self.engine = DemandEngine(self.provider, clock=self.clock)

    def provider(self):
        if isinstance(self.sample, Exception): raise self.sample
        return Sample(self.value, self.clock()) if self.sample == "fresh" else self.sample

    def evaluate(self, **kwargs):
        return self.engine.evaluate(ready=kwargs.get("ready", True), session=kwargs.get("session", 1))

    def cold_for(self, seconds):
        self.value = 40
        self.evaluate()
        for _ in range(seconds):
            self.clock.advance(1); result = self.evaluate()
        return result if seconds else self.engine.snapshot()

    def test_hot_cold_missing_startup(self):
        self.assertEqual(self.evaluate().desired_command, "ON")
        self.value = 20
        self.assertEqual(self.evaluate().state, ThermalState.OFF_PENDING)
        self.sample = None
        self.assertEqual(self.evaluate().state, ThermalState.FAIL_ON)

    def test_exact_threshold_boundaries(self):
        self.value = 70; self.assertEqual(self.evaluate().reason, "hot")
        self.value = self.engine.policy.off_threshold
        self.assertEqual(self.evaluate().state, ThermalState.OFF_PENDING)
        self.value += .001
        self.assertIsNone(self.evaluate().below_since)

    def test_continuous_sixty_second_delay(self):
        self.assertEqual(self.cold_for(59).desired_command, "ON")
        self.clock.advance(1)
        self.assertEqual(self.evaluate().desired_command, "OFF")

    def test_scheduler_gap_does_not_authorize_expired_timer(self):
        self.cold_for(1); self.clock.advance(60)
        snap = self.evaluate()
        self.assertEqual(snap.desired_command, "ON")
        self.assertEqual(snap.below_since, self.clock())

    def test_interrupted_countdown_restarts(self):
        self.cold_for(30); self.value = 55
        self.assertIsNone(self.evaluate().below_since)
        self.assertEqual(self.cold_for(59).desired_command, "ON")
        self.clock.advance(1); self.assertEqual(self.evaluate().desired_command, "OFF")

    def test_loss_during_countdown_never_off(self):
        self.cold_for(59); self.sample = None; self.clock.advance(1)
        snap = self.evaluate()
        self.assertEqual(snap.desired_command, "ON")
        self.assertIsNone(snap.below_since)
        self.sample = "fresh"
        self.assertEqual(self.evaluate().below_since, self.clock())

    def test_nonfinite_out_of_range_and_provider_failure(self):
        for sample in (Sample(float("nan"), 0), Sample(float("inf"), 0),
                       Sample(-1, 0), Sample(151, 0), Sample(40, float("nan")),
                       RuntimeError("synthetic private failure"), "invalid"):
            self.sample = sample
            snap = self.evaluate()
            self.assertEqual(snap.desired_command, "ON")
            self.assertEqual(snap.state, ThermalState.FAIL_ON)
            self.assertNotIn("private", snap.reason)

    def test_stale_and_exact_freshness_boundary(self):
        self.sample = Sample(40, 0); self.clock.advance(5)
        self.assertEqual(self.evaluate().validity, "valid")
        self.clock.advance(.001)
        self.assertEqual(self.evaluate().validity, "stale")

    def test_future_and_out_of_order_samples(self):
        self.sample = Sample(40, 1)
        self.assertEqual(self.evaluate().validity, "future_sample")
        self.clock.advance(2); self.sample = Sample(40, 2); self.evaluate()
        self.sample = Sample(40, 1)
        self.assertEqual(self.evaluate().validity, "out_of_order")

    def test_monotonic_rollback_cancels_countdown(self):
        self.cold_for(20); self.clock.now -= 1
        self.assertEqual(self.evaluate().validity, "clock_inconsistent")
        self.assertIsNone(self.engine.snapshot().below_since)

    def test_config_change_cancels_countdown_and_off(self):
        self.cold_for(60)
        old = self.engine.snapshot().revision
        self.engine.configure(Policy(on_c=75))
        self.assertEqual(self.engine.snapshot().desired_command, "ON")
        self.assertGreater(self.engine.snapshot().revision, old)
        self.assertEqual(self.evaluate().state, ThermalState.OFF_PENDING)

    def test_invalid_settings(self):
        for kwargs in ({"on_c": float("nan")}, {"off_c": 70}, {"off_factor": 1},
                       {"off_delay": 0}, {"freshness_timeout": float("inf")},
                       {"minimum_c": 80}, {"maximum_c": 60}, {"on_c": True}, {"on_c": 10**400}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError): Policy(**kwargs)

    def test_off_hysteresis_until_on_boundary(self):
        self.cold_for(60); self.value = 60
        self.assertEqual(self.evaluate().desired_command, "OFF")
        self.value = 70
        self.assertEqual(self.evaluate().desired_command, "ON")

    def test_session_change_and_unready_cancel_off(self):
        self.cold_for(60)
        self.assertEqual(self.evaluate(session=2).desired_command, "ON")
        self.cold_for(20)
        self.assertEqual(self.evaluate(ready=False).desired_command, "ON")
        self.assertIsNone(self.engine.snapshot().below_since)

    def test_stable_demand_revision_and_cold_off_revision(self):
        first = self.evaluate()
        self.clock.advance(1)
        self.assertEqual(self.evaluate().revision, first.revision)
        self.cold_for(60)
        self.assertGreater(self.engine.snapshot().revision, first.revision)


class SimulatedReconciliation(unittest.TestCase):
    def setUp(self):
        self.clock = Clock(); self.value = 85
        self.device = Device("SIMULATED", 1, 2, "synthetic")
        self.transports = []
        def factory(device):
            t = FakeTransport(); self.transports.append(t); return t
        self.serial = SerialEngine(Identity(1, 2), lambda: [self.device], factory, clock=self.clock)
        self.thermal = DemandEngine(lambda: Sample(self.value, self.clock()), clock=self.clock)
        self.controller = Controller(self.thermal, self.serial)

    def connected(self):
        for _ in range(4): self.result = self.controller.tick()
        self.assertEqual(self.result.serial.state, State.CONNECTED)
        return self.transports[-1]

    def reconnect(self):
        self.controller.tick()
        self.clock.now = self.serial.snapshot().retry_at
        for _ in range(4): self.result = self.controller.tick()
        self.assertEqual(self.result.serial.state, State.CONNECTED)

    def cold_off(self):
        self.value = 40; self.controller.tick()
        for _ in range(60): self.clock.advance(1); self.result = self.controller.tick()
        self.assertEqual(self.result.thermal.desired_command, "OFF")

    def test_reported_85c_stale_belief_after_reset_is_not_trusted(self):
        t = self.connected()
        legacy_is_cooling = True  # Synthetic stale belief; not an engine input.
        simulated_fans = "OFF"  # External simulation assumption, not sensor evidence.
        self.assertTrue(legacy_is_cooling)
        self.assertEqual(simulated_fans, "OFF")
        self.serial.invalidate_session()
        self.controller.tick()
        self.reconnect()
        self.assertEqual(self.transports[-1].writes, [b"ON\r\n"])
        self.assertEqual(self.result.thermal.desired_command, "ON")
        self.assertEqual(self.result.physical_cooling, "unknown")
        self.assertNotEqual(t, self.transports[-1])

    def test_completed_on_not_repeated_without_new_context(self):
        t = self.connected()
        for _ in range(20): self.controller.tick()
        self.assertEqual(t.writes, [b"ON\r\n"])

    def test_reconnect_with_hot_telemetry_invalidates_old_evidence(self):
        t = self.connected(); old = self.serial.snapshot().session
        t.is_open = False
        result = self.controller.tick()
        self.assertIsNone(result.current_transmission)
        self.reconnect()
        self.assertGreater(self.result.serial.session, old)
        self.assertEqual(self.result.current_transmission.session, self.result.serial.session)

    def test_wrong_session_reconciliation_rejected(self):
        self.connected(); revision = self.serial.set_demand("OFF")
        self.assertFalse(self.serial.reconcile(revision, session=0))

    def test_old_off_queue_replaced_before_write_when_hot(self):
        t = self.connected(); old = self.serial.set_demand("OFF")
        self.assertTrue(self.serial.reconcile(old, session=self.serial.snapshot().session))
        self.controller.tick()
        self.assertNotIn(b"OFF\r\n", t.writes)

    def test_receiver_buffer_survives_host_reconnect_limitation(self):
        buffer, accepted = bytearray(), []
        class RetainingReceiver(FakeTransport):
            def write(self, data):
                count = super().write(data)
                buffer.extend(data[:count])
                if b"\n" in buffer:
                    frame, _, rest = buffer.partition(b"\n")
                    buffer[:] = rest
                    command = bytes(frame).strip()
                    if command in (b"ON", b"OFF"):
                        accepted.append(command)
                return count
        def factory(device):
            t = RetainingReceiver(); self.transports.append(t); return t
        self.serial._factory = factory
        t = self.connected(); self.value = 40; self.controller.tick()
        for _ in range(59): self.clock.advance(1); self.controller.tick()
        t.plan = [1]; self.clock.advance(1); self.controller.tick()
        self.assertEqual(buffer, b"O")
        self.value = 85; self.controller.tick(); self.reconnect()
        # Host confirmed ON bytes, but receiver saw OON and rejected the frame.
        self.assertEqual(accepted, [b"ON"])
        self.assertEqual(self.result.current_transmission.command, "ON")
        self.assertEqual(self.result.physical_cooling, "unknown")

    def test_sensor_loss_after_off_queues_on_not_physical_success(self):
        t = self.connected(); self.cold_off()
        self.thermal.provider = lambda: None
        result = self.controller.tick()
        self.assertEqual(result.thermal.desired_command, "ON")
        self.assertEqual(t.writes[-1], b"ON\r\n")
        self.assertEqual(result.acknowledged_command, "unverified")
        self.assertEqual(result.physical_cooling, "unknown")

    def test_inflight_off_partial_replacement_is_uncertain_and_reconnects(self):
        t = self.connected(); self.value = 40
        self.controller.tick()
        for _ in range(59): self.clock.advance(1); self.controller.tick()
        t.plan = [1]
        self.clock.advance(1); partial = self.controller.tick()
        self.assertEqual(partial.current_transmission.confirmed_bytes, 1)
        self.assertFalse(partial.current_transmission.complete)
        self.value = 85; result = self.controller.tick()
        self.assertEqual(result.serial.state, State.DEGRADED)
        self.assertIsNone(result.current_transmission)
        self.reconnect()
        self.assertEqual(self.transports[-1].writes, [b"ON\r\n"])

    def test_mcu_reset_with_port_still_open_cancels_old_off(self):
        t = self.connected(); self.cold_off()
        self.serial.invalidate_session()
        self.assertTrue(self.serial.snapshot().readiness_invalidated)
        result = self.controller.tick()
        self.assertEqual(result.thermal.desired_command, "ON")
        self.assertEqual(result.serial.state, State.DEGRADED)
        self.assertEqual(t.closes, 1)
        self.reconnect()
        self.assertEqual(self.transports[-1].writes, [b"ON\r\n"])


if __name__ == "__main__": unittest.main()
