"""Fixed-project adapter for the independently maintained central DCR helper."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys


def load_helper(root):
    identity = json.loads((root / ".aiad/project.json").read_text(encoding="utf-8-sig"))
    if Path(identity["PROJECT_ROOT"]).resolve() != root.resolve():
        raise ValueError("Project identity mismatch")
    home = Path(identity["AIAD_HOME"])
    if not home.is_absolute():
        raise ValueError("AIAD_HOME must be absolute")
    helper = home / "checkpoint/dcr.py"
    manifest = {name.replace("\\", "/"): digest.lower()
                for digest, name in (line.split(None, 1) for line in
                    (home / "MANIFEST_SHA256.txt").read_text(encoding="utf-8-sig").splitlines())}
    if hashlib.sha256(helper.read_bytes()).hexdigest() != manifest.get("checkpoint/dcr.py"):
        raise ValueError("Central DCR integrity verification failed")
    spec = importlib.util.spec_from_file_location("aiad_central_dcr", helper)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main(argv=None):
    root = Path(__file__).resolve().parents[1]
    args = list(sys.argv[1:] if argv is None else argv)
    if any(arg == "--root" or arg.startswith("--root=") for arg in args):
        raise ValueError("Project adapter root is fixed")
    return load_helper(root).main(["--root", str(root), *args])


if __name__ == "__main__": raise SystemExit(main())
