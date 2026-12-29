"""Prepare a local launcher only. Never edit Run keys, Startup folders or scheduled tasks."""
from pathlib import Path
import sys


def prepare_launcher(root, python=None):
    root = Path(root).resolve()
    interpreter = Path(python or sys.executable).resolve()
    windowed = interpreter.with_name('pythonw.exe')
    if windowed.is_file():
        interpreter = windowed
    if not (root / 'main.py').is_file():
        raise ValueError('Application entry point missing')
    for value in (str(root), str(interpreter)):
        if any(c in value for c in ('\r', '\n', '"')):
            raise ValueError('Unsafe launcher path')
    output = root / 'local/startup/ThermoGuard.cmd'
    output.parent.mkdir(parents=True, exist_ok=True)
    # Escape literal percent signs in batch files; quote every filesystem argument.
    exe, app = str(interpreter).replace('%', '%%'), str(root / 'main.py').replace('%', '%%')
    output.write_text(f'@echo off\n"{exe}" -B "{app}" --tray\n', encoding='utf-8', newline='\r\n')
    return output
