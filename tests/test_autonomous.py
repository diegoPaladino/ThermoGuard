"""Synthetic-only MCT/startup/settings/ownership checks; no Qt, native WMI or port open."""
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from thermoguard_app.mct import AutomaticTelemetryWorker, MCTSource, maximum_core_temperature
from thermoguard_app.settings import Settings, SettingsStore, executable_digest
from thermoguard_app.startup import StartupSupervisor, launch_lock
from thermoguard_app.windows_startup import prepare_launcher
from thermoguard_app import platform
from unittest.mock import patch
from thermoguard_serial import Device
from thermoguard_app.pyserial_adapter import CommissioningRequired, PySerialTransport
from thermoguard_sim.model import Simulation
from thermoguard_telemetry.ohm import Sensor, TelemetryError


def core(index, value=50, parent='cpu'):
    return Sensor(f'{parent}/t/{index}', f'CPU Core #{index}', parent, 'Synthetic CPU', value)


class MCTTests(unittest.TestCase):
    def test_maximum_ignores_package_sensor_without_averaging(self):
        maximum, cores = maximum_core_temperature((core(1, 42), core(2, 68),
            Sensor('package', 'CPU Package', 'cpu', 'CPU', 99)), 2)
        self.assertEqual(maximum, 68)
        self.assertEqual(len(cores), 2)

    def test_missing_expected_core_including_initial_incomplete_inventory(self):
        for rows in ((), (core(1),), (core(2),)):
            with self.assertRaisesRegex(TelemetryError, 'missing_expected_cores'):
                maximum_core_temperature(rows, 2)

    def test_invalid_core_never_uses_only_remaining_valid_core(self):
        for value in (None, math.nan, math.inf, -1, 151, True, '55', 10**1000):
            with self.assertRaisesRegex(TelemetryError, 'invalid_core_reading'):
                maximum_core_temperature((core(1, value), core(2, 40)), 2)

    def test_duplicate_out_of_range_and_mixed_cpu_are_ambiguous(self):
        for rows in ((core(1), core(1)), (core(1), core(3)), (core(1), core(2, parent='other'))):
            with self.assertRaisesRegex(TelemetryError, 'ambiguous_cpu_discovery'):
                maximum_core_temperature(rows, 2)

    def test_unknown_topology_and_names_fail_closed(self):
        for expected in (None, 0, True, 257):
            with self.assertRaises(TelemetryError):
                maximum_core_temperature((core(1),), expected)
        with self.assertRaises(TelemetryError):
            maximum_core_temperature((replace(core(1), name='Motherboard'),), 1)

    def test_mct_source_recovers_and_keeps_diagnostic_core_details(self):
        rows = [core(1, 42)]
        source = MCTSource(reader=lambda: tuple(rows), topology=lambda: 2)
        with self.assertRaises(TelemetryError): source()
        self.assertEqual(source.snapshot().expected, 2)
        rows.append(core(2, 61))
        self.assertEqual(source()[0].celsius, 61)
        self.assertEqual(source.snapshot().code, 'ok')

    def test_automatic_worker_binds_mct_without_user_selection(self):
        class Manual(AutomaticTelemetryWorker):
            def _run(self): pass
        with tempfile.TemporaryDirectory() as folder:
            worker = Manual(MCTSource(reader=lambda: (core(1, 60),), topology=lambda: 1), diagnostic_dir=folder)
            worker.activate(True)
            worker.wait_stopped(.2)
            try:
                self.assertEqual(worker.poll_once().sample.celsius, 60)
                self.assertEqual(worker.snapshot().selected, 'MCT')
            finally: worker.stop()

    def test_incomplete_mct_keeps_thermal_demand_on(self):
        source = MCTSource(reader=lambda: (core(1, 30),), topology=lambda: 2)
        simulation = Simulation()
        self.addCleanup(simulation.close)
        simulation.set_sample_provider(source)
        result = simulation.tick()
        self.assertEqual(result.thermal.desired_command, 'ON')
        self.assertIsNone(result.thermal.below_since)


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / 'settings.json'

    def test_roundtrip_only_validated_preferences(self):
        store = SettingsStore(self.path)
        store.update(on_c=80, off_c=55, off_delay=3, real_telemetry=False)
        restored = SettingsStore(self.path)
        self.assertEqual(restored.get().on_c, 80)
        self.assertFalse(restored.get().real_telemetry)
        self.assertNotIn('ready', self.path.read_text())

    def test_invalid_update_preserves_original_bytes_and_preferences(self):
        store = SettingsStore(self.path)
        store.update(on_c=75)
        before = self.path.read_bytes()
        with self.assertRaises(ValueError): store.update(off_c=90)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(store.get().on_c, 75)

    def test_corrupt_or_readiness_claim_is_preserved_but_never_restored(self):
        self.path.write_text('{"ready": true, "state": "connected"}')
        original = self.path.read_bytes()
        store = SettingsStore(self.path)
        self.assertEqual(store.status, 'invalid_settings')
        self.assertEqual(store.get(), Settings())
        self.assertEqual(next(self.root.glob('settings_invalid_*')).read_bytes(), original)

    def test_setting_types_identity_and_digest_pairs_validated(self):
        for kwargs in ({'real_telemetry': 1}, {'on_c': math.nan}, {'off_delay': 0},
                       {'ohm_path': 'x'}, {'ohm_path': 'relative.exe', 'ohm_sha256': 'a' * 64},
                       {'device_vid': 1}, {'device_vid': True, 'device_pid': 1}):
            with self.assertRaises(ValueError): Settings(**kwargs)

    def test_executable_verification_requires_mz_expected_name_and_absolute_path(self):
        exe = self.root / 'OpenHardwareMonitor.exe'
        exe.write_bytes(b'MZ' + b'synthetic')
        self.assertEqual(executable_digest(exe), hashlib.sha256(exe.read_bytes()).hexdigest())
        exe.write_bytes(b'not executable')
        with self.assertRaises(ValueError): executable_digest(exe)

    def test_launcher_only_prepares_local_file_without_os_activation(self):
        (self.root / 'main.py').write_text('# synthetic')
        launcher = prepare_launcher(self.root, self.root / 'python.exe')
        self.assertEqual(launcher.parent, self.root / 'local/startup')
        self.assertIn('--tray', launcher.read_text())
        self.assertFalse((self.root / 'Startup').exists())


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = SettingsStore(self.root / 'settings.json')
        self.exe = self.root / 'OpenHardwareMonitor.exe'
        self.exe.write_bytes(b'MZsynthetic')
        self.processes = []
        self.launches = []
        self.now = 100.0
        self.devices = ()
        self.child = SimpleNamespace(pid=123, poll=lambda: None)
        def launch(path):
            self.launches.append(path)
            return self.child
        self.supervisor = StartupSupervisor(self.store, processes=lambda: self.processes,
            launch=launch, enumerate_devices=lambda: self.devices, clock=lambda: self.now)
        self.supervisor.wall_clock = lambda: self.now
        self.supervisor.pid_alive = lambda pid: False

    def pin(self):
        self.store.update(ohm_path=str(self.exe), ohm_sha256=executable_digest(self.exe))

    def test_reuses_existing_process_pins_path_and_does_not_launch(self):
        self.processes = [{'ProcessId': 123, 'ExecutablePath': str(self.exe)}]
        self.supervisor.ensure()
        self.assertEqual(self.store.get().ohm_sha256, executable_digest(self.exe))
        self.assertEqual(self.launches, [])
        self.assertEqual(self.supervisor.snapshot().ohm, 'existing_verified')

    def test_no_path_no_launch_and_ambiguous_processes_fail_closed(self):
        with self.assertRaisesRegex(TelemetryError, 'ohm_path_unverified'): self.supervisor.ensure()
        self.processes = [{}, {}]
        with self.assertRaisesRegex(TelemetryError, 'ambiguous_ohm_process'): self.supervisor.ensure()
        self.assertEqual(self.launches, [])

    def test_verified_launch_once_waits_asynchronously_for_readiness(self):
        self.pin()
        self.supervisor.ensure()
        self.supervisor.ensure()
        self.assertEqual(len(self.launches), 1)
        self.assertEqual(self.supervisor.snapshot().ohm, 'waiting_wmi')
        self.processes = [{'ProcessId': 123, 'ExecutablePath': str(self.exe)}]
        self.supervisor.ensure()
        self.assertEqual(self.supervisor.snapshot().ohm, 'existing_verified')

    def test_launch_intent_survives_restart_and_blocks_uncertain_duplicate(self):
        self.pin()
        record = self.root / 'ohm-launch.json'
        record.write_text(json.dumps(dict(attempts=1, started=0, pid=None)))
        with self.assertRaisesRegex(TelemetryError, 'ohm_launch_uncertain'): self.supervisor.ensure()
        self.assertEqual(self.launches, [])

    def test_live_or_unreadable_reserved_pid_blocks_duplicate(self):
        self.pin()
        (self.root / 'ohm-launch.json').write_text(json.dumps(dict(attempts=1, started=0, pid=123)))
        for alive in (True, None):
            self.supervisor.pid_alive = lambda pid, alive=alive: alive
            with self.assertRaisesRegex(TelemetryError, 'ohm_launch_uncertain'): self.supervisor.ensure()

    def test_launch_budget_and_cooldown_are_preserved(self):
        self.pin()
        record = self.root / 'ohm-launch.json'
        record.write_text(json.dumps(dict(attempts=1, started=99, pid=123)))
        with self.assertRaisesRegex(TelemetryError, 'ohm_launch_cooldown'): self.supervisor.ensure()
        record.write_text(json.dumps(dict(attempts=2, started=0, pid=123)))
        with self.assertRaisesRegex(TelemetryError, 'ohm_launch_budget_exhausted'): self.supervisor.ensure()

    def test_modified_executable_is_never_started(self):
        self.pin()
        self.exe.write_bytes(b'MZchanged')
        with self.assertRaisesRegex(TelemetryError, 'ohm_pin_mismatch'): self.supervisor.ensure()
        self.assertEqual(self.launches, [])

    def test_launch_permission_error_does_not_bypass_uac(self):
        self.pin()
        def denied(path):
            error = OSError('private text')
            error.winerror = 740
            raise error
        self.supervisor.launch = denied
        with self.assertRaisesRegex(TelemetryError, 'ohm_elevation_required'): self.supervisor.ensure()

    def test_usb_discovery_never_implies_firmware_or_port_readiness(self):
        self.processes = [{'ProcessId': 123, 'ExecutablePath': str(self.exe)}]
        self.devices = (Device('FAKE', 1, 2),)
        self.supervisor.ensure()
        self.assertEqual(self.supervisor.snapshot().device, 'identity_not_configured')
        self.store.update(device_vid=1, device_pid=2)
        self.supervisor.ensure()
        self.assertEqual(self.supervisor.snapshot().device, 'candidate_uncommissioned')
        self.devices *= 2
        self.supervisor.ensure()
        self.assertEqual(self.supervisor.snapshot().device, 'ambiguous_device')

    def test_project_launch_lock_prevents_overlapping_launch_owners(self):
        with launch_lock(self.root / 'lock'):
            with self.assertRaises(TelemetryError):
                with launch_lock(self.root / 'lock'): pass

    def test_nonfinite_or_malformed_launch_history_never_authorizes_retry(self):
        self.pin()
        record = self.root / 'ohm-launch.json'
        for stamp in (math.nan, True, 'old'):
            record.write_text(json.dumps(dict(attempts=1, started=stamp, pid=123)))
            with self.assertRaisesRegex(TelemetryError, 'ohm_launch_uncertain'): self.supervisor.ensure()
        self.assertEqual(self.launches, [])

    def test_missing_wmi_path_uses_limited_read_fallback(self):
        with patch.object(platform, 'cim_rows', return_value=[{'ProcessId': 123, 'ExecutablePath': None}]), \
             patch.object(platform, 'process_path', return_value='synthetic executable') as fallback:
            self.assertEqual(platform.ohm_processes()[0]['ExecutablePath'], 'synthetic executable')
            fallback.assert_called_once_with(123)


class PreparedSerialTests(unittest.TestCase):
    class Backend:
        def __init__(self, **kwargs):
            self.kwargs, self.is_open = kwargs, False
        def open(self): self.is_open = True
        def close(self): self.is_open = False
        def write(self, data): return len(data)

    def test_native_open_always_blocked_before_backend_creation(self):
        transport = PySerialTransport('FAKE')
        with self.assertRaises(CommissioningRequired): transport.open(baudrate=9600, write_timeout=.5)
        self.assertFalse(transport.is_open)

    def test_injected_backend_is_created_closed_and_exclusively_owned(self):
        first = PySerialTransport('FAKE', test_backend_factory=self.Backend)
        second = PySerialTransport('fake', test_backend_factory=self.Backend)
        try:
            first.open(baudrate=9600, write_timeout=.5)
            self.assertIsNone(first._backend.kwargs['port'])
            self.assertTrue(first._backend.kwargs['exclusive'])
            with self.assertRaises(RuntimeError): second.open(baudrate=9600, write_timeout=.5)
            self.assertEqual(first.write(b'ON\r\n'), 4)
            first.close()
            second.open(baudrate=9600, write_timeout=.5)
        finally:
            first.close()
            second.close()

    def test_failed_constructor_releases_owner(self):
        def broken(**kwargs): raise RuntimeError('synthetic')
        first = PySerialTransport('FAKE', test_backend_factory=broken)
        with self.assertRaises(RuntimeError): first.open(baudrate=9600, write_timeout=.5)
        second = PySerialTransport('FAKE', test_backend_factory=self.Backend)
        try: second.open(baudrate=9600, write_timeout=.5)
        finally: second.close()


if __name__ == '__main__': unittest.main()
