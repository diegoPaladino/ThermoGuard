"""Synthetic central DCR adapter tests; no real Git inspection or publication."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("checkpoint_adapter",
    Path(__file__).resolve().parents[1] / "tools/checkpoint_preflight.py")
adapter = importlib.util.module_from_spec(spec); spec.loader.exec_module(adapter)


class CheckpointAdapter(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve(); (self.root / ".aiad").mkdir()
        self.home = self.root / "central"; (self.home / "checkpoint").mkdir(parents=True)
        self.helper = self.home / "checkpoint/dcr.py"
        self.helper.write_text('marker = "synthetic"\n')
        self.identity = dict(PROJECT_ROOT=str(self.root), AIAD_HOME=str(self.home))
        self.write_identity()
        (self.home / "MANIFEST_SHA256.txt").write_text(
            hashlib.sha256(self.helper.read_bytes()).hexdigest() + "  checkpoint/dcr.py\n")

    def write_identity(self):
        (self.root / ".aiad/project.json").write_text(json.dumps(self.identity))

    def test_manifest_verified_helper(self):
        self.assertEqual(adapter.load_helper(self.root).marker, "synthetic")

    def test_changed_helper_rejected(self):
        self.helper.write_text("raise AssertionError('must not execute')")
        with self.assertRaises(ValueError): adapter.load_helper(self.root)

    def test_wrong_project_identity_rejected(self):
        self.identity["PROJECT_ROOT"] = str(self.root / "wrong"); self.write_identity()
        with self.assertRaises(ValueError): adapter.load_helper(self.root)

    def test_missing_identity_is_explicit(self):
        (self.root / ".aiad/project.json").unlink()
        with self.assertRaises(FileNotFoundError): adapter.load_helper(self.root)

    def test_root_override_rejected(self):
        with self.assertRaises(ValueError): adapter.main(["--root", str(self.root)])


if __name__ == "__main__": unittest.main()
