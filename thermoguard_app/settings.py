"""Minimal local OMP: validated preferences only, never connection/readiness state."""
from dataclasses import asdict, dataclass, replace
import hashlib
import json
from pathlib import Path
import threading
import uuid
import shutil

from thermoguard_thermal import Policy


@dataclass(frozen=True)
class Settings:
    schema: int = 1
    real_telemetry: bool = True
    automatic_ohm: bool = True
    discover_devices: bool = True
    close_to_tray: bool = False
    on_c: float = 70.0
    off_c: float = 50.0
    off_delay: float = 60.0
    ohm_path: str = ''
    ohm_sha256: str = ''
    device_vid: int | None = None
    device_pid: int | None = None

    def __post_init__(self):
        if type(self.schema) is not int or self.schema != 1:
            raise ValueError('Unsupported settings schema')
        for value in (self.real_telemetry, self.automatic_ohm, self.discover_devices, self.close_to_tray):
            if type(value) is not bool:
                raise ValueError('Boolean preference required')
        Policy(on_c=self.on_c, off_c=self.off_c, off_delay=self.off_delay)
        if not isinstance(self.ohm_path, str) or len(self.ohm_path) > 4096:
            raise ValueError('Invalid OHM path')
        if self.ohm_path and not Path(self.ohm_path).is_absolute():
            raise ValueError('OHM path must be absolute')
        if (not isinstance(self.ohm_sha256, str) or
                self.ohm_sha256 and (len(self.ohm_sha256) != 64 or
                                    any(c not in '0123456789abcdef' for c in self.ohm_sha256))):
            raise ValueError('Invalid OHM digest')
        if bool(self.ohm_path) != bool(self.ohm_sha256):
            raise ValueError('OHM path and reviewed digest must be paired')
        if (self.device_vid is None) != (self.device_pid is None):
            raise ValueError('VID/PID must be paired')
        for value in (self.device_vid, self.device_pid):
            if value is not None and (type(value) is not int or not 0 <= value <= 65535):
                raise ValueError('Invalid USB identity')


class SettingsStore:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else Path(__file__).resolve().parents[1] / 'local/settings.json'
        self._lock = threading.RLock()
        self.status = 'defaults'
        self._settings = Settings()
        if self.path.exists():
            try:
                if self.path.stat().st_size > 16384:
                    raise ValueError('Oversized settings')
                self._settings = Settings(**json.loads(self.path.read_text(encoding='utf-8')))
                self.status = 'loaded'
            except (ValueError, TypeError, OSError):
                self.status = 'invalid_settings'
                # Preserve original bytes without restoring any purported readiness.
                try:
                    backup = self.path.with_name('settings_invalid_' + uuid.uuid4().hex + '.json')
                    shutil.copyfile(self.path, backup)
                except OSError:
                    self.status = 'settings_backup_failed'

    def get(self):
        with self._lock:
            return self._settings

    def update(self, **changes):
        with self._lock:
            settings = replace(self._settings, **changes)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix('.tmp')
            temporary.write_text(json.dumps(asdict(settings), indent=2), encoding='utf-8', newline='\n')
            temporary.replace(self.path)
            self._settings, self.status = settings, 'saved'
            return settings


def executable_digest(path):
    path = Path(path)
    if (not path.is_absolute() or path.name.lower() != 'openhardwaremonitor.exe'
            or not path.is_file() or path.is_symlink()):
        raise ValueError('Unverified OHM executable')
    with path.open('rb') as stream:
        if stream.read(2) != b'MZ':
            raise ValueError('Not a Windows executable')
        stream.seek(0)
        return hashlib.file_digest(stream, 'sha256').hexdigest()
