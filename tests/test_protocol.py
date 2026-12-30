"""Synthetic TG1 regression only; no GUI, serial backend or connected device."""
from pathlib import Path
import unittest

from thermoguard_protocol import Host, Emulator, Framer, encode
from thermoguard_protocol.link import MAX_SEQUENCE
from thermoguard_protocol.scenarios import rehearse


class Protocol(unittest.TestCase):
    def setUp(self):
        self.now = 100.
        self.counter = 0
        self.clock = lambda: self.now
        self.host = Host(self.clock, self.token)
        self.device = Emulator(self.clock, self.token)

    def token(self):
        self.counter += 1
        return f'{self.counter:016X}'

    def exchange(self, desired='ON', count=4):
        for _ in range(count):
            self.host.feed(self.device.feed(self.host.tick(desired)))
            self.now += .1

    def ready(self, desired='ON'):
        self.host.connect()
        self.exchange(desired)

    def test_rehearsal(self):
        self.assertEqual(len(rehearse()), 10)

    def test_identity_sync_and_ack(self):
        self.ready()
        self.assertEqual(self.host.snapshot().state, 'ready')
        self.assertEqual(self.host.acknowledged, 'ON')
        self.assertEqual(self.device.logical, 'ON')

    def test_no_command_before_ready(self):
        self.host.connect()
        self.assertIn(b'HELLO', self.host.tick('OFF'))
        self.assertIsNone(self.host.transmitted)
        self.assertEqual(self.host.tick('OFF'), b'')

    def test_ack_is_never_physical(self):
        self.ready('OFF')
        snapshot = self.host.snapshot()
        self.assertEqual((snapshot.desired, snapshot.transmitted, snapshot.acknowledged), ('OFF',) * 3)
        self.assertEqual(snapshot.physical, 'unknown')
        self.assertFalse(snapshot.native_enabled)

    def test_fragmentation(self):
        packet = encode('HELLO', self.token())
        f = Framer()
        output = []
        for byte in packet:
            output.extend(f.feed(bytes([byte])))
        self.assertEqual(len(output), 1)
        self.assertEqual(f.errors, 0)

    def test_overflow_discards_tail_and_recovers(self):
        f = Framer()
        packet = encode('HELLO', self.token())
        self.assertEqual(f.feed(b'X' * 128 + packet), ())
        self.assertEqual(len(f.feed(packet)), 1)
        self.assertLessEqual(len(f.buffer), 127)

    def test_bulk_input_bound(self):
        f = Framer()
        packet = encode('HELLO', self.token())
        self.assertEqual(f.feed(b'X' * 4097), ())
        self.assertEqual(f.feed(packet), ())
        self.assertEqual(len(f.feed(packet)), 1)
        self.assertEqual(len(f.feed(packet * 40)), 32)
        self.assertGreater(f.errors, 1)

    def test_malformed_grammar(self):
        f = Framer()
        session, boot = self.token(), self.token()
        lines = ['ON', 'TG2 HELLO ' + session, 'TG1  HELLO ' + session,
                 'TG1 HELLO ' + session + ' ', 'TG1 HELLO short',
                 f'TG1 SET {session} {boot} 0 ON', f'TG1 SET {session} {boot} 01 ON',
                 f'TG1 SET {session} {boot} 2147483648 ON',
                 f'TG1 SET {session} {boot} 1 INVALID',
                 f'TG1 ID {session} {boot} OTHER COMMISSIONED']
        for line in lines:
            with self.subTest(line=line):
                self.assertEqual(f.feed(line.encode() + b'\n'), ())
        self.assertEqual(f.feed(b'\x00\n\xff\n\r\n'), ())

    def test_wrong_direction_message_ignored(self):
        self.host.connect()
        self.host.tick('ON')
        self.host.feed(encode('HELLO', self.host.session))
        self.assertEqual(self.host.state, 'identifying')

    def test_wrong_identity_cannot_become_ready(self):
        self.host.connect()
        self.host.tick('ON')
        self.host.feed(f'TG1 ID {self.host.session} {self.device.boot} LEGACY UNCOMMISSIONED\n'.encode())
        self.assertIsNone(self.host.boot)

    def test_wrong_session_boot_sequence_command_ack_ignored(self):
        self.ready()
        self.host.tick('OFF')
        for session, boot, seq, cmd in (
            (self.token(), self.host.boot, self.host.sequence, 'OFF'),
            (self.host.session, self.token(), self.host.sequence, 'OFF'),
            (self.host.session, self.host.boot, self.host.sequence + 1, 'OFF'),
            (self.host.session, self.host.boot, self.host.sequence, 'ON'),
        ):
            self.host.feed(encode('ACK', session, boot, seq, cmd))
            self.assertIsNone(self.host.acknowledged)

    def test_response_at_deadline_rejected(self):
        self.host.connect()
        packet = self.host.tick('ON')
        reply = self.device.feed(packet)
        self.now += 1
        self.host.feed(reply)
        self.assertEqual(self.host.state, 'late_response')
        self.assertIsNone(self.host.session)

    def test_missing_ack_recovers_current_demand(self):
        self.ready()
        self.device.feed(self.host.tick('OFF'))
        self.now += 1
        self.host.tick('OFF')
        self.assertEqual(self.host.state, 'response_timeout')
        self.assertIsNone(self.host.transmitted)
        self.now += 1
        self.exchange('ON')
        self.assertEqual(self.host.acknowledged, 'ON')

    def test_demand_change_invalidates_pending_set(self):
        self.ready()
        reply = self.device.feed(self.host.tick('OFF'))
        self.host.tick('ON')
        self.host.feed(reply)
        self.assertEqual(self.host.state, 'demand_changed_pending')
        self.assertIsNone(self.host.acknowledged)

    def test_watchdog_at_boundary_and_old_set_rejected(self):
        self.ready('OFF')
        old = encode('SET', self.host.session, self.host.boot, self.host.sequence + 1, 'OFF')
        self.now = self.device.last_activity + 3
        response = self.device.feed(old)
        self.assertIn(b'FAULT', response)
        self.assertNotIn(b'ACK', response)
        self.assertFalse(self.device.ready)
        self.assertEqual(self.device.logical, 'ON')

    def test_duplicate_command_idempotent_no_lease_renewal(self):
        self.ready('OFF')
        stamp = self.device.last_activity
        packet = encode('SET', self.host.session, self.host.boot, self.host.sequence, 'OFF')
        self.now += 1
        self.assertIn(b'ACK', self.device.feed(packet))
        self.assertEqual(self.device.last_activity, stamp)
        conflict = encode('SET', self.host.session, self.host.boot, self.host.sequence, 'ON')
        self.assertEqual(self.device.feed(conflict), b'')
        self.assertEqual(self.device.logical, 'OFF')

    def test_old_sequence_and_previous_session_rejected(self):
        self.ready('OFF')
        old = encode('SET', self.host.session, self.host.boot, self.host.sequence, 'OFF')
        self.exchange('ON')
        self.assertEqual(self.device.feed(old), b'')
        self.host.connect()
        self.exchange('ON')
        self.assertEqual(self.device.feed(old), b'')
        self.assertEqual(self.device.logical, 'ON')

    def test_reset_boot_must_reconcile(self):
        self.ready('OFF')
        old_boot = self.host.boot
        self.device.reset()
        self.now += .6
        self.exchange('ON', 1)
        self.now += 1.1
        self.host.tick('ON')
        self.now += 1.1
        self.exchange('ON')
        self.assertNotEqual(old_boot, self.host.boot)
        self.assertEqual(self.host.acknowledged, 'ON')

    def test_heartbeat_maintains_lease(self):
        self.ready('OFF')
        for _ in range(20):
            self.now += .5
            self.exchange('OFF', 1)
        self.assertTrue(self.device.ready)
        self.assertEqual(self.device.logical, 'OFF')

    def test_heartbeat_loss_clears_host_confirmation(self):
        self.ready()
        self.now += .6
        self.assertIn(b'PING', self.host.tick('ON'))
        self.now += 1
        self.host.tick('ON')
        self.assertIsNone(self.host.acknowledged)

    def test_disconnect_invalidates_cached_ready(self):
        self.ready()
        self.host.disconnect()
        self.assertIsNone(self.host.acknowledged)
        self.assertEqual(self.host.tick('OFF'), b'')
        self.host.connect()
        self.assertIsNone(self.host.snapshot().acknowledged)

    def test_bounded_history_no_command_queue(self):
        self.ready()
        for _ in range(300):
            self.now += .6
            self.exchange(count=1)
        self.assertEqual(len(self.host.events), 128)
        self.assertIsNone(self.host.pending)

    def test_sequence_exhaustion_reconciles(self):
        self.ready()
        self.host.sequence = MAX_SEQUENCE
        self.host.tick('OFF')
        self.assertEqual(self.host.state, 'sequence_exhausted')

    def test_clock_failure_disconnects(self):
        self.ready()
        self.now = float('nan')
        with self.assertRaises(ValueError):
            self.host.tick('ON')
        self.assertFalse(self.host.connected)
        self.assertIsNone(self.host.acknowledged)

    def test_invalid_demand_and_factory(self):
        with self.assertRaises(ValueError):
            self.host.tick('MAYBE')
        host = Host(self.clock, lambda: 'invalid')
        host.connect()
        with self.assertRaises(ValueError):
            host.tick('ON')

    def test_candidate_firmware_has_no_actuation_api(self):
        source = (Path(__file__).resolve().parents[1] / 'firmware/thermoguard_candidate/thermoguard_candidate.ino').read_text()
        # Source inspection only, explicitly not a compiler/board acceptance test.
        import re
        code = re.sub(r'/\*.*?\*/|//[^\n]*', '', source, flags=re.S)
        for api in ('pinMode', 'digitalWrite', 'analogWrite', 'ledcWrite'):
            self.assertNotIn(api + '(', code)
        self.assertIn('UNCOMMISSIONED', source)
        self.assertIn('CANDIDATE_WATCHDOG_MS = 3000', source)

    def test_memory_bridge_current_demand_disconnect_and_shutdown(self):
        from thermoguard_protocol.simulation import ProtocolSimulation
        link = ProtocolSimulation(self.clock)
        for _ in range(4):
            link.step('OFF', True)
        self.assertEqual(link.host.acknowledged, 'OFF')
        link.step('ON', False)
        self.assertIsNone(link.host.acknowledged)
        self.assertEqual(link.host.snapshot().desired, 'ON')
        for _ in range(4):
            link.step('ON', True)
        self.assertEqual(link.host.acknowledged, 'ON')
        link.close()
        self.assertEqual(link.step('OFF', True).state, 'disconnected')

    def test_duplicate_sync_cannot_renew_watchdog(self):
        self.ready('OFF')
        stamp = self.device.last_activity
        self.now += 1
        self.assertEqual(self.device.feed(encode('SYNC', self.host.session, self.host.boot)), b'')
        self.assertEqual(self.device.last_activity, stamp)

    def test_device_fault_invalidates_host_then_recovers(self):
        self.ready('OFF')
        self.now += 3.1
        self.host.feed(self.device.tick())
        self.assertEqual(self.host.state, 'device_watchdog')
        self.assertIsNone(self.host.acknowledged)
        self.now += 1.1
        self.exchange('ON')
        self.assertEqual(self.host.acknowledged, 'ON')

    def test_fresh_instance_restores_no_readiness(self):
        self.ready('OFF')
        replacement = Host(self.clock, self.token)
        self.assertEqual(replacement.snapshot().state, 'disconnected')
        self.assertIsNone(replacement.acknowledged)


if __name__ == '__main__':
    unittest.main()
