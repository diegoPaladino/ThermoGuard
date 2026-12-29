"""Synthetic telemetry tests: injected inventories/COM/readers only; no real WMI or Qt."""
import json
import math
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest

from thermoguard_sim.model import Simulation
from thermoguard_telemetry.ohm import (
    HARDWARE_QUERY, SENSOR_QUERY, OHMReader, Sensor, TelemetryError,
    classify_error, cpu_sensors,
)
from thermoguard_telemetry.worker import TelemetryWorker


def sensor(value=42, identifier='cpu/temp/1'):
    return Sensor(identifier, 'Synthetic core', 'cpu', 'Synthetic CPU', value)


class Clock:
    now = 100.0

    def __call__(self):
        return self.now

    def advance(self, value=1):
        self.now += value


class ManualWorker(TelemetryWorker):
    """No background runner; only injected readers are polled by the test owner."""
    def _run(self):
        pass


class OHMTests(unittest.TestCase):
    def inventory(self, values=(45, 62)):
        return cpu_sensors([{'Identifier': 'cpu', 'Name': 'Synthetic CPU'}], [
            {'Identifier': f'cpu/t/{i}', 'Parent': 'cpu', 'Name': f'Core {i}', 'Value': value}
            for i, value in enumerate(values)])

    def test_cpu_parent_join_excludes_gpu_and_does_not_average(self):
        result = cpu_sensors([{'Identifier': 'cpu', 'Name': 'Synthetic CPU'}], [
            {'Identifier': 'gpu/t', 'Parent': 'gpu', 'Name': 'CPU misleading name', 'Value': 99},
            {'Identifier': 'cpu/a', 'Parent': 'cpu', 'Name': 'Core A', 'Value': 42},
            {'Identifier': 'cpu/b', 'Parent': 'cpu', 'Name': 'Core B', 'Value': 61}])
        self.assertEqual([item.celsius for item in result], [42, 61])
        self.assertTrue(all('OpenHardwareMonitor' in item.source for item in result))

    def test_invalid_values_remain_selectable_without_valid_sample(self):
        readings = self.inventory((None, math.nan, math.inf, -1, 151, True, '55', 10**1000))
        self.assertEqual(len(readings), 8)
        self.assertTrue(all(item.celsius is None for item in readings))

    def test_boundaries_are_valid_and_no_cpu_is_empty(self):
        self.assertEqual([item.celsius for item in self.inventory((0, 150))], [0, 150])
        self.assertEqual(cpu_sensors([], []), ())

    def test_duplicate_identifiers_fail_closed(self):
        row = {'Identifier': 'cpu/t', 'Parent': 'cpu', 'Name': 'Core', 'Value': 50}
        with self.assertRaises(TelemetryError):
            cpu_sensors([{'Identifier': 'cpu', 'Name': 'CPU'}], [row, row])
        with self.assertRaises(TelemetryError):
            cpu_sensors([{'Identifier': 'cpu', 'Name': 'CPU'}] * 2, [])

    def test_inventory_and_text_limits(self):
        with self.assertRaisesRegex(TelemetryError, 'inventory_limit'):
            cpu_sensors([{'Identifier': str(i), 'Name': 'CPU'} for i in range(257)], [])
        with self.assertRaises(TelemetryError):
            cpu_sensors([{'Identifier': '\n', 'Name': 'CPU'}], [])
        with self.assertRaises(TelemetryError):
            cpu_sensors([{'Identifier': 'cpu', 'Name': 'x' * 257}], [])

    def test_hresult_classification_including_wrapped_wmi_error(self):
        for code, expected in ((0x80070005, 'permission_denied'),
                               (0x80041003, 'permission_denied'),
                               (0x8004100E, 'namespace_unavailable'),
                               (0x80041010, 'provider_unavailable')):
            error = SimpleNamespace(hresult=-2147352567, excepinfo=(0, None, 'private text', None, 0, code))
            self.assertEqual(classify_error(error), expected)
        self.assertEqual(classify_error(RuntimeError('private')), 'query_failed')

    def test_com_queries_are_select_only_and_cleanup_is_balanced(self):
        calls = []
        class Service:
            def ExecQuery(self, query, language, flags):
                calls.append((query, language, flags))
                rows = ([{'Identifier': 'cpu', 'Name': 'CPU'}] if query == HARDWARE_QUERY else
                        [{'Identifier': 'cpu/t', 'Name': 'Core', 'Parent': 'cpu', 'Value': 55}])
                return [SimpleNamespace(Properties_=lambda name, row=row: SimpleNamespace(Value=row[name])) for row in rows]
        lifecycle = []
        reader = OHMReader(lambda: Service(), lambda: lifecycle.append('init'), lambda: lifecycle.append('uninit'))
        self.assertEqual(reader()[0].celsius, 55)
        self.assertEqual(calls, [(HARDWARE_QUERY, 'WQL', 48), (SENSOR_QUERY, 'WQL', 48)])
        self.assertEqual(lifecycle, ['init', 'uninit'])

    def test_com_failure_sanitized_and_uninitialized(self):
        lifecycle = []
        def connect():
            raise RuntimeError('secret machine path')
        with self.assertRaisesRegex(TelemetryError, '^query_failed$'):
            OHMReader(connect, lambda: lifecycle.append('init'), lambda: lifecycle.append('uninit'))()
        self.assertEqual(lifecycle, ['init', 'uninit'])


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.clock = Clock()
        self.rows = (sensor(), sensor(62, 'cpu/temp/2'))
        self.failure = None
        def reader():
            if self.failure:
                raise self.failure
            return self.rows
        self.worker = ManualWorker(reader, clock=self.clock, diagnostic_dir=self.temp.name)
        self.worker.activate(True)
        self.worker.wait_stopped(.2)
        self.addCleanup(self.worker.stop)

    def test_no_selection_or_averaging_even_with_one_sensor(self):
        result = self.worker.poll_once()
        self.assertEqual(result.code, 'selection_required')
        self.assertIsNone(result.sample)
        self.worker.select('cpu/temp/2')
        result = self.worker.poll_once()
        self.assertEqual(result.sample.celsius, 62)
        self.assertEqual(result.selected, 'cpu/temp/2')

    def test_selection_change_clears_cached_sample_immediately(self):
        self.worker.select('cpu/temp/1')
        self.worker.poll_once()
        self.worker.select('cpu/temp/2')
        self.assertIsNone(self.worker.sample())
        self.assertEqual(self.worker.poll_once().sample.celsius, 62)

    def test_missing_invalid_and_empty_inventory(self):
        self.worker.select('cpu/temp/1')
        self.rows = (sensor(None),)
        self.assertEqual(self.worker.poll_once().code, 'invalid_reading')
        self.rows = (sensor(50, 'other'),)
        self.assertEqual(self.worker.poll_once().code, 'sensor_missing')
        self.rows = ()
        self.assertEqual(self.worker.poll_once().code, 'no_cpu_sensors')

    def test_errors_clear_reading_and_recovery_reuses_explicit_selection(self):
        self.worker.select('cpu/temp/1')
        self.worker.poll_once()
        for code in ('namespace_unavailable', 'permission_denied', 'provider_unavailable', 'dependency_missing'):
            self.failure = TelemetryError(code)
            observed = self.worker.poll_once()
            self.assertEqual(observed.code, code)
            self.assertIsNone(observed.sample)
            self.assertEqual(len(observed.sensors), 2)
        self.failure = None
        self.assertEqual(self.worker.poll_once().sample.celsius, 42)

    def test_backoff_caps_and_success_resets_interval(self):
        self.failure = RuntimeError('sensitive raw exception')
        delays = []
        for _ in range(9):
            observed = self.worker.poll_once()
            delays.append(observed.next_poll - self.clock())
            self.clock.advance(30)
        self.assertEqual(delays, [1, 2, 4, 8, 16, 30, 30, 30, 30])
        self.failure = None
        observed = self.worker.poll_once()
        self.assertEqual(observed.next_poll - self.clock(), 1)

    def test_stale_age_includes_query_latency_and_demand_stays_on(self):
        def delayed():
            self.clock.advance(6)
            return self.rows
        self.worker.reader = delayed
        self.worker.select('cpu/temp/1')
        observed = self.worker.poll_once()
        self.assertEqual(observed.duration, 6)
        sim = Simulation(clock=self.clock)
        self.addCleanup(sim.close)
        sim.set_sample_provider(self.worker.sample)
        for _ in range(5):
            snap = sim.tick()
        self.assertEqual(snap.thermal.validity, 'stale')
        self.assertEqual(snap.thermal.desired_command, 'ON')

    def test_later_gui_delay_makes_previously_fresh_sample_stale(self):
        self.worker.select('cpu/temp/1')
        self.worker.poll_once()
        self.clock.advance(5.1)
        sim = Simulation(clock=self.clock)
        self.addCleanup(sim.close)
        sim.set_sample_provider(self.worker.sample)
        self.assertEqual(sim.tick().thermal.validity, 'stale')

    def test_pause_and_stop_discard_cache_and_never_poll_again(self):
        self.worker.select('cpu/temp/1')
        self.worker.poll_once()
        self.worker.activate(False)
        self.assertIsNone(self.worker.sample())
        self.assertEqual(self.worker.poll_once().code, 'inactive')
        self.worker.stop()
        self.worker.activate(True)
        self.assertEqual(self.worker.poll_once().code, 'stopped')

    def test_aed_is_one_sanitized_file_with_recovery(self):
        self.failure = RuntimeError('private machine password sensor name')
        for _ in range(3):
            self.worker.poll_once()
        self.failure = None
        self.worker.poll_once()
        files = list(Path(self.temp.name).glob('*.json'))
        self.assertEqual(len(files), 1)
        payload = json.loads(files[0].read_text(encoding='utf-8'))
        self.assertEqual(payload['errors'], {'query_failed': 3})
        self.assertEqual(payload['observed'], 'selection_required')
        self.assertNotIn('password', files[0].read_text())
        self.assertNotIn('Synthetic', files[0].read_text())

    def test_diagnostics_and_error_counters_are_bounded(self):
        self.rows = ()
        for index in range(270):
            self.failure = TelemetryError('permission_denied') if index % 2 else None
            self.worker.poll_once()
        self.assertLessEqual(len(self.worker.events), 128)
        self.assertEqual(len(list(Path(self.temp.name).glob('*.json'))), 1)

    def test_diagnostic_write_failure_is_visible_without_raw_error(self):
        occupied = Path(self.temp.name) / 'occupied'
        occupied.write_text('synthetic file')
        worker = ManualWorker(lambda: (), diagnostic_dir=occupied)
        self.addCleanup(worker.stop)
        worker.activate(True)
        worker.wait_stopped(.2)
        worker.poll_once()
        self.assertTrue(worker.snapshot().diagnostic_failed)

    def test_invalid_polling_configuration(self):
        for kwargs in ({'interval': .1}, {'interval': math.nan}, {'interval': True},
                       {'maximum_backoff': 31}, {'maximum_backoff': math.inf}):
            with self.assertRaises(ValueError):
                TelemetryWorker(lambda: (), **kwargs)

    def test_single_owner_discards_result_after_selection_change(self):
        entered, release = threading.Event(), threading.Event()
        calls = []
        def blocked():
            calls.append(threading.get_ident())
            entered.set()
            release.wait(2)
            return self.rows
        self.worker.reader = blocked
        self.worker.select('cpu/temp/1')
        thread = threading.Thread(target=self.worker.poll_once)
        thread.start()
        try:
            self.assertTrue(entered.wait(1))
            self.worker.poll_once()
            self.worker.select('cpu/temp/2')
            self.assertEqual(len(calls), 1)
        finally:
            release.set()
            thread.join(1)
        self.assertIsNone(self.worker.sample())
        self.assertEqual(self.worker.snapshot().selected, 'cpu/temp/2')

    def test_real_worker_thread_is_lazy_single_and_stop_is_nonblocking(self):
        entered, release = threading.Event(), threading.Event()
        owners = []
        def blocked():
            owners.append(threading.get_ident())
            entered.set()
            release.wait(2)
            return self.rows
        worker = TelemetryWorker(blocked, diagnostic_dir=self.temp.name)
        self.assertFalse(worker.is_alive())
        worker.activate(True)
        try:
            self.assertTrue(entered.wait(1))
            self.assertNotEqual(owners[0], threading.get_ident())
            worker.activate(False)
            worker.activate(True)
            started = time.monotonic()
            worker.stop()
            self.assertLess(time.monotonic() - started, .2)
            self.assertEqual(len(owners), 1)
            self.assertFalse(worker.wait_stopped(.01))
        finally:
            release.set()
            worker.stop()
            self.assertTrue(worker.wait_stopped(1))
        self.assertIsNone(worker.sample())

    def test_reconfiguration_does_not_bypass_background_poll_budget(self):
        called = threading.Event()
        calls = []
        def reader():
            calls.append(1)
            called.set()
            return self.rows
        worker = TelemetryWorker(reader, diagnostic_dir=self.temp.name)
        worker.activate(True)
        try:
            self.assertTrue(called.wait(1))
            for _ in range(20):
                worker.activate(False)
                worker.activate(True)
                worker.select('cpu/temp/1')
            called.clear()
            self.assertFalse(called.wait(.08))
            self.assertEqual(len(calls), 1)
        finally:
            worker.stop()
            self.assertTrue(worker.wait_stopped(1))


if __name__ == '__main__':
    unittest.main()
