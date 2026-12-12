"""Synthetic hazard characterization; no legacy imports or hardware access."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest

SOURCE = Path(__file__).resolve().parents[1] / '.aiad/legacy/source/SpeedFunProprio-4-202512231011.py'
if not SOURCE.is_file():
    raise unittest.SkipTest('Private legacy snapshot is not distributed in the public checkpoint')
TREE = ast.parse(SOURCE.read_text(encoding='utf-8-sig'))
CLASS = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == 'CoolerProprio')


def method(name):
    node = next(n for n in CLASS.body if isinstance(n, ast.FunctionDef) and n.name == name)
    namespace = {'HISTERESE_SEGUNDOS': 60, 'HISTERESE_FATOR': .714}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), 'exec'), namespace)
    return namespace[name]


class Widget:
    def setText(self, value):
        self.text = value

    def setValue(self, value):
        self.value = value

    def setFormat(self, value):
        self.format = value


class Characterization(unittest.TestCase):
    def state(self):
        return SimpleNamespace(status_label=Widget(), temp_label=Widget(),
                               hysteresis_bar=Widget(), log_msg=lambda msg: None)

    def test_missing_telemetry_does_not_prevent_pending_off(self):
        state = self.state()
        writes = []
        state.get_cpu_temp = lambda: None
        state.hysteresis_counter = 0
        state.hysteresis_timer = SimpleNamespace(stop=lambda: None)
        state.deactivate_cooling = lambda: writes.append('OFF')
        method('update_temp')(state)
        method('update_hysteresis')(state)
        self.assertEqual(writes, ['OFF'])

    def test_successful_manual_off_leaves_timer_running(self):
        state = self.state()
        stops = []
        state.hysteresis_timer = SimpleNamespace(stop=lambda: stops.append(True))
        state.send_serial = lambda command: True
        method('deactivate_cooling')(state)
        self.assertFalse(state.is_cooling)
        self.assertFalse(state.hysteresis_active)
        self.assertEqual(stops, [])

    def test_target_change_inserts_false_sample(self):
        state = self.state()
        samples = []
        state.target_input = SimpleNamespace(text=lambda: '75')
        state.update_graph = samples.append
        method('set_target_temp')(state)
        self.assertEqual(samples, [75.0])

    def test_nonfinite_target_is_accepted(self):
        state = self.state()
        state.target_input = SimpleNamespace(text=lambda: 'nan')
        state.update_graph = lambda temp: None
        method('set_target_temp')(state)
        self.assertNotEqual(state.temp_target, state.temp_target)

    def test_hot_samples_repeat_failed_on_attempts(self):
        state = self.state()
        attempts = []
        state.temp_target, state.temp_desligar = 70, 49.98
        state.is_cooling = state.hysteresis_active = False
        state.get_cpu_temp = lambda: 80
        state.send_serial = lambda cmd: attempts.append(cmd) or False
        state.activate_cooling = lambda: method('activate_cooling')(state)
        state.update_graph = lambda temp: None
        for _ in range(3):
            method('update_temp')(state)
        self.assertEqual(attempts, ['ON', 'ON', 'ON'])


if __name__ == '__main__':
    unittest.main()
