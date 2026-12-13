"""Synthetic adapter identity/integrity checks; never call native delivery."""
import importlib.util
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('adapter',Path(__file__).resolve().parents[1]/'tools/finalize_feedback.py')
adapter=importlib.util.module_from_spec(spec);spec.loader.exec_module(adapter)

class AdapterIdentity(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.root=Path(self.temp.name).resolve();(self.root/'.aiad').mkdir()
  self.home=self.root/'central';(self.home/'feedback').mkdir(parents=True)
  self.helper=self.home/'feedback/ifdm.py';self.helper.write_text('marker = "synthetic"\n')
  self.identity={'PROJECT_ROOT':str(self.root),'AIAD_HOME':str(self.home)}
  self.write_identity();self.manifest()
 def write_identity(self):(self.root/'.aiad/project.json').write_text(json.dumps(self.identity))
 def manifest(self):(self.home/'MANIFEST_SHA256.txt').write_text(hashlib.sha256(self.helper.read_bytes()).hexdigest()+'  feedback/ifdm.py\n')
 def test_valid_manifest_helper(self):self.assertEqual(adapter.load_helper(self.root).marker,'synthetic')
 def test_changed_helper_rejected(self):
  self.helper.write_text('marker = "changed"\n')
  with self.assertRaises(ValueError):adapter.load_helper(self.root)
 def test_wrong_project_rejected(self):
  self.identity['PROJECT_ROOT']=str(self.root/'other');self.write_identity()
  with self.assertRaises(ValueError):adapter.load_helper(self.root)
 def test_missing_helper_rejected(self):
  self.helper.unlink()
  with self.assertRaises(FileNotFoundError):adapter.load_helper(self.root)
 def test_missing_private_identity_is_explicit(self):
  (self.root/'.aiad/project.json').unlink()
  with self.assertRaises(FileNotFoundError):adapter.load_helper(self.root)
