"""Thin project adapter for the manifest-verified central IFDM helper."""
import importlib.util
import json
from pathlib import Path
import hashlib

def load_helper(root):
    identity=json.loads((root/'.aiad/project.json').read_text(encoding='utf-8-sig'))
    if Path(identity['PROJECT_ROOT']).resolve()!=root.resolve():
        raise ValueError('Project identity mismatch')
    home=Path(identity['AIAD_HOME'])
    if not home.is_absolute():raise ValueError('AIAD_HOME must be absolute')
    helper=home/'feedback/ifdm.py'
    manifest={}
    for line in (home/'MANIFEST_SHA256.txt').read_text(encoding='utf-8-sig').splitlines():
        digest,name=line.split(None,1);manifest[name.replace('\\','/')]=digest.lower()
    if hashlib.sha256(helper.read_bytes()).hexdigest()!=manifest.get('feedback/ifdm.py'):
        raise ValueError('Central IFDM integrity verification failed')
    spec=importlib.util.spec_from_file_location('aiad_central_ifdm',helper)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

def main(argv=None):
    root=Path(__file__).resolve().parents[1]
    return load_helper(root).finalize(root,argv)

if __name__=='__main__':
    raise SystemExit(main())
