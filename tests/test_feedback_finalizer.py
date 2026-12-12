"""Pure helper tests; no Explorer, application, hardware or legacy tests are run."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('feedback', Path(__file__).resolve().parents[1] / 'tools/finalize_feedback.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class FinalizerSafety(unittest.TestCase):
    def test_success_requires_all_four_independent_observations(self):
        keys = ['window_confirmed', 'directory_confirmed', 'selection_confirmed', 'foreground_confirmed']
        for missing in keys:
            state = dict.fromkeys(keys, True)
            state[missing] = False
            self.assertFalse(module.complete(state))
        self.assertTrue(module.complete(dict.fromkeys(keys, True)))
        self.assertFalse(module.complete({'native_hresult': 0, 'fallback_pid': 123}))

    def test_report_cannot_escape_feedback(self):
        with tempfile.TemporaryDirectory() as temp:
            for name in ['../private.md', r'..\private.md', '/private.md', '']:
                with self.assertRaises(ValueError):
                    module.report_path(Path(temp), name)

    def test_missing_report_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                module.report_path(Path(temp), 'missing.md')

    def test_each_run_preserves_previous_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            first = module.unique_run(Path(temp))
            original = first / 'delivery.json'
            original.write_text('original evidence')
            second = module.unique_run(Path(temp))
            self.assertNotEqual(first, second)
            self.assertEqual(original.read_text(), 'original evidence')
