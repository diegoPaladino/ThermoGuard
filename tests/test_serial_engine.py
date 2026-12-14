"""Synthetic-only regression: fake enumeration, transport, clocks and wait."""
import ast
from dataclasses import replace
import importlib
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

from thermoguard_serial import Config, Device, Identity, SerialEngine, State, select_device


class Clock:
    def __init__(self): self.now = 0.0
    def __call__(self): return self.now
    def advance(self, seconds): self.now += seconds


class FakeTransport:
    def __init__(self):
        self.is_open = False
        self.writes, self.plan = [], []
        self.opens = self.closes = 0
        self.open_error = self.close_error = False
        self.on_open = self.on_write = None

    def open(self, **kwargs):
        self.opens += 1
        self.options = kwargs
        if self.on_open: self.on_open()
        if self.open_error: raise OSError("synthetic open failure")
        self.is_open = True

    def write(self, data):
        self.writes.append(data)
        if self.on_write: self.on_write()
        result = self.plan.pop(0) if self.plan else len(data)
        if isinstance(result, Exception): raise result
        return result

    def close(self):
        self.closes += 1
        if self.close_error: raise OSError("synthetic cleanup failure")
        self.is_open = False


class SerialLifecycle(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.device = Device("FAKE-A", 0x1234, 0x5678, "synthetic-identity")
        self.devices = [self.device]
        self.transports = []
        self.prepared = []
        self.enumerations = 0
        self.engine = SerialEngine(Identity(self.device.vid, self.device.pid),
                                   self.enumerate, self.factory, clock=self.clock)

    def enumerate(self):
        self.enumerations += 1
        return list(self.devices)

    def factory(self, device):
        transport = self.prepared.pop(0) if self.prepared else FakeTransport()
        self.transports.append(transport)
        return transport

    def connect(self):
        for _ in range(3): self.engine.step()
        self.assertEqual(self.engine.snapshot().state, State.CONNECTED)
        return self.transports[-1]

    def queue(self, command="ON"):
        revision = self.engine.set_demand(command)
        self.assertTrue(self.engine.reconcile(revision))
        return revision

    def reconnect(self):
        self.engine.step()  # degraded -> reconnecting
        self.clock.now = self.engine.snapshot().retry_at
        for _ in range(3): self.engine.step()
        self.assertEqual(self.engine.snapshot().state, State.CONNECTED)

    def test_startup_available_and_configurable_baud(self):
        self.engine.config = replace(self.engine.config, baudrate=19200)
        t = self.connect()
        self.assertEqual(t.options, {"baudrate": 19200, "write_timeout": 0.5})
        self.assertTrue(self.engine.snapshot().identity_verified)
        self.assertEqual([e.state for e in self.engine.events()],
                         [State.DISCOVERING, State.CONNECTING, State.CONNECTED])

    def test_missing_startup_and_eventual_appearance(self):
        self.devices = []
        self.engine.step(); self.engine.step()
        self.assertEqual(self.engine.snapshot().state, State.DEGRADED)
        self.assertFalse(self.transports)
        self.devices = [self.device]
        self.reconnect()

    def test_ambiguity_never_opens(self):
        self.devices.append(replace(self.device, port="FAKE-B"))
        self.engine.step(); self.engine.step()
        self.assertFalse(self.transports)
        self.assertIn("device_ambiguous", [e.code for e in self.engine.events()])

    def test_port_alone_never_matches(self):
        self.devices = [replace(self.device, vid=99)]
        self.engine.step(); self.engine.step()
        self.assertFalse(self.transports)

    def test_identity_follows_changed_port_and_no_stale_replay(self):
        t = self.connect(); self.queue()
        self.devices = [replace(self.device, port="FAKE-B")]
        self.engine.step()
        self.assertEqual(t.closes, 1)
        self.reconnect()
        self.engine.step()
        self.assertFalse(self.transports[-1].writes)
        self.assertIsNone(self.engine.snapshot().queued_command)
        self.assertTrue(self.engine.reconcile(self.engine.snapshot().demand_revision))
        self.engine.step()
        self.assertEqual(self.transports[-1].writes, [b"ON\r\n"])

    def test_different_serial_not_accepted_after_pin(self):
        self.connect()
        self.devices = [replace(self.device, serial_number="synthetic-other")]
        self.engine.step()
        self.assertEqual(self.engine.snapshot().state, State.DEGRADED)
        self.assertEqual(len(self.transports), 1)

    def test_interface_ambiguity_is_explicit(self):
        devices = [replace(self.device, interface="A"), replace(self.device, interface="B")]
        self.assertEqual(select_device(devices, Identity(0x1234, 0x5678))[1], "ambiguous")
        self.assertEqual(select_device(devices, Identity(0x1234, 0x5678, interface="A"))[1], "selected")

    def test_weak_metadata_never_claims_verified_identity(self):
        self.devices = [replace(self.device, serial_number=None)]
        self.connect()
        self.assertFalse(self.engine.snapshot().identity_verified)

    def test_connection_failure_closes_and_recovers(self):
        t = FakeTransport(); t.open_error = True; self.prepared = [t]
        for _ in range(3): self.engine.step()
        self.assertEqual(t.closes, 1)
        self.assertEqual(self.engine.snapshot().state, State.DEGRADED)
        self.reconnect()

    def test_discovery_changes_before_open(self):
        self.engine.step(); self.engine.step()
        self.devices = []
        self.engine.step()
        self.assertFalse(self.transports)

    def test_enumeration_failure_is_sanitized(self):
        self.engine._enumerate = lambda: (_ for _ in ()).throw(OSError("private-device-id"))
        self.engine.step(); self.engine.step()
        self.assertEqual(self.engine.snapshot().state, State.DEGRADED)
        self.assertNotIn("private-device-id", repr(self.engine.events()))

    def test_backoff_bounded_without_early_enumeration(self):
        self.devices = []
        self.engine.step()
        observed = []
        for _ in range(8):
            self.engine.step()
            snap = self.engine.snapshot()
            observed.append(snap.retry_at - self.clock())
            self.engine.step()
            calls = self.enumerations
            for _ in range(20): self.engine.step()
            self.assertEqual(self.enumerations, calls)
            self.clock.now = snap.retry_at
            self.engine.step()
        self.assertEqual(observed, [1, 2, 4, 8, 16, 30, 30, 30])

    def test_disconnect_during_write_is_uncertain(self):
        t = self.connect(); t.plan = [OSError("synthetic disconnect")]
        self.queue(); self.engine.step()
        snap = self.engine.snapshot()
        self.assertEqual(snap.state, State.DEGRADED)
        self.assertEqual(snap.last_transmission.outcome, "uncertain")
        self.assertEqual(snap.last_transmission.confirmed_bytes, 0)
        self.assertIsNone(snap.queued_command)

    def test_partial_writes_finish_exact_frame(self):
        t = self.connect(); t.plan = [1, 1, 2]
        self.queue()
        self.engine.step()
        self.assertEqual(self.engine.snapshot().last_transmission.confirmed_bytes, 1)
        self.engine.step(); self.engine.step()
        self.assertEqual(t.writes, [b"ON\r\n", b"N\r\n", b"\r\n"])
        self.assertTrue(self.engine.snapshot().last_transmission.complete)

    def test_write_exception_timeout_drops_queue(self):
        t = self.connect(); t.plan = [TimeoutError("synthetic timeout")]
        self.queue(); self.engine.step()
        self.assertEqual(self.engine.snapshot().state, State.DEGRADED)
        self.assertIsNone(self.engine.snapshot().queued_command)

    def test_zero_write_is_bounded_by_deadline(self):
        t = self.connect(); t.plan = [0]
        self.queue(); self.engine.step()
        self.clock.advance(0.5); self.engine.step()
        self.assertEqual(len(t.writes), 1)
        self.assertIsNone(self.engine.snapshot().queued_command)

    def test_partial_timeout_forces_reconnection(self):
        t = self.connect(); t.plan = [1]
        self.queue(); self.engine.step()
        self.clock.advance(0.5); self.engine.step()
        self.assertEqual(self.engine.snapshot().state, State.DEGRADED)
        self.assertEqual(t.closes, 1)

    def test_slow_backend_result_records_bytes_but_degrades(self):
        t = self.connect(); t.on_write = lambda: self.clock.advance(1)
        self.queue(); self.engine.step()
        self.assertTrue(self.engine.snapshot().last_transmission.complete)
        self.assertEqual(self.engine.snapshot().state, State.DEGRADED)

    def test_invalid_write_count_rejected(self):
        for count in (-1, 100, None, True):
            with self.subTest(count=count):
                self.setUp(); t = self.connect(); t.plan = [count]
                self.queue(); self.engine.step()
                self.assertEqual(self.engine.snapshot().state, State.DEGRADED)

    def test_stale_queue_expiry_rejected(self):
        t = self.connect(); self.queue()
        self.clock.advance(2); self.engine.step()
        self.assertFalse(t.writes)
        self.assertIsNone(self.engine.snapshot().queued_command)

    def test_current_revision_required_and_new_demand_clears_queue(self):
        t = self.connect(); old = self.queue()
        new = self.engine.set_demand("OFF")
        self.assertFalse(self.engine.reconcile(old))
        self.assertTrue(self.engine.reconcile(new))
        self.engine.step()
        self.assertEqual(t.writes, [b"OFF\r\n"])

    def test_changed_demand_after_partial_does_not_concatenate(self):
        t = self.connect(); t.plan = [1]
        self.queue(); self.engine.step()
        self.engine.set_demand("OFF"); self.engine.step()
        self.assertEqual(t.writes, [b"ON\r\n"])
        self.assertEqual(self.engine.snapshot().state, State.DEGRADED)

    def test_demand_change_during_inflight_partial_cannot_replace_frame(self):
        t = self.connect(); t.plan = [1]
        self.queue()
        def change_demand():
            revision = self.engine.set_demand("OFF")
            self.assertFalse(self.engine.reconcile(revision))
        t.on_write = change_demand
        self.engine.step(); self.engine.step()
        self.assertEqual(t.writes, [b"ON\r\n"])
        self.assertEqual(self.engine.snapshot().state, State.DEGRADED)

    def test_demand_before_connection_requires_reconciliation(self):
        revision = self.engine.set_demand("ON")
        self.assertFalse(self.engine.reconcile(revision))
        t = self.connect(); self.engine.step()
        self.assertFalse(t.writes)
        self.assertTrue(self.engine.reconcile(revision))

    def test_duplicate_connection_prevention(self):
        t = FakeTransport(); t.on_open = self.engine.step; self.prepared = [t]
        self.connect()
        for _ in range(20): self.engine.step()
        self.assertEqual(len(self.transports), 1)
        self.assertEqual(t.opens, 1)

    def test_cancel_initial_and_backoff(self):
        for missing in (False, True):
            self.setUp()
            if missing:
                self.devices = []; self.engine.step(); self.engine.step()
            self.engine.request_stop(); self.engine.step()
            self.assertEqual(self.engine.snapshot().state, State.STOPPED)
            self.assertFalse(self.transports)

    def test_cancel_while_opening_closes_once(self):
        t = FakeTransport(); t.on_open = self.engine.request_stop; self.prepared = [t]
        for _ in range(5): self.engine.step()
        self.assertEqual(t.closes, 1)
        self.assertEqual(self.engine.snapshot().state, State.STOPPED)

    def test_shutdown_pending_command_never_transmits(self):
        t = self.connect(); self.queue()
        self.engine.request_stop(); self.engine.step(); self.engine.step()
        self.assertFalse(t.writes)
        self.assertEqual(t.closes, 1)
        self.assertIsNone(self.engine.snapshot().queued_command)

    def test_close_failure_stops_instead_of_duplicate_connection(self):
        t = self.connect(); t.close_error = True; t.is_open = False
        self.engine.step()
        for _ in range(20): self.clock.advance(30); self.engine.step()
        self.assertTrue(self.engine.snapshot().cleanup_failed)
        self.assertEqual(self.engine.snapshot().state, State.STOPPED)
        self.assertEqual(len(self.transports), 1)

    def test_snapshots_and_cancellation_do_not_wait_for_io(self):
        t = self.connect(); self.queue()
        entered, release = threading.Event(), threading.Event()
        def blocked_write():
            entered.set()
            if not release.wait(2): raise AssertionError("test synchronization timeout")
        t.on_write = blocked_write
        worker = threading.Thread(target=self.engine.step)
        worker.start()
        try:
            self.assertTrue(entered.wait(2))
            self.assertEqual(self.engine.snapshot().state, State.CONNECTED)
            self.engine.request_stop()
            self.engine.step()  # Does not acquire another I/O owner.
        finally:
            release.set(); worker.join(2)
        self.assertFalse(worker.is_alive())
        self.engine.step()
        self.assertEqual(self.engine.snapshot().state, State.STOPPED)
        self.assertEqual(t.closes, 1)

    def test_worker_uses_controlled_wait_and_cancellation(self):
        waits = []
        def wait(seconds):
            waits.append(seconds); self.clock.advance(seconds)
            if len(waits) == 6: self.engine.request_stop()
        self.engine.run(wait=wait)
        self.assertEqual(len(waits), 6)
        self.assertEqual(self.engine.snapshot().state, State.STOPPED)

    def test_diagnostics_bounded_deduplicated_and_sanitized(self):
        self.engine = SerialEngine(Identity(1, 2), self.enumerate, self.factory,
                                   clock=self.clock, config=Config(event_limit=3))
        for _ in range(1000): self.engine.reconcile(99)
        self.assertEqual(len(self.engine.events()), 1)
        self.assertEqual(self.engine.events()[0].count, 1000)
        for _ in range(20):
            self.engine.step(); self.clock.advance(30)
        self.assertLessEqual(len(self.engine.events()), 3)
        self.assertNotIn("synthetic-identity", repr(self.engine.events()))
        self.assertNotIn("FAKE-A", repr(self.device))

    def test_ack_and_physical_state_always_unverified(self):
        self.connect(); self.queue(); self.engine.step()
        snap = self.engine.snapshot()
        self.assertEqual(snap.desired_command, "ON")
        self.assertEqual(snap.last_transmission.outcome, "transmitted")
        self.assertEqual(snap.acknowledged_command, "unverified")
        self.assertEqual(snap.physical_cooling, "unknown")

    def test_import_and_source_have_no_real_serial_backend(self):
        with patch.dict(sys.modules, {"serial": None, "serial.tools": None}):
            importlib.reload(importlib.import_module("thermoguard_serial"))
            self.connect(); self.queue(); self.engine.step()
        package = Path(__file__).resolve().parents[1] / "thermoguard_serial"
        for path in package.glob("*.py"):
            tree = ast.parse(path.read_text())
            imports = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
            for node in imports:
                names = [n.name for n in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                self.assertFalse(any(n.split(".")[0] in {"serial", "subprocess", "ctypes"} for n in names))

    def test_invalid_configuration_and_command(self):
        for kwargs in ({"baudrate": 0}, {"baudrate": True}, {"event_limit": 0},
                       {"initial_backoff": 31}, {"multiplier": .5},
                       {"write_timeout": 0}, {"poll_interval": float("nan")},
                       {"command_ttl": float("inf")}, {"worker_interval": -1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError): Config(**kwargs)
        with self.assertRaises(ValueError): self.engine.set_demand("ON\r\nOFF")


if __name__ == "__main__": unittest.main()
