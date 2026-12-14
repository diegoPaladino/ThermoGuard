"""Read-only metadata selection. Never import pyserial or enumerate on import."""
from dataclasses import dataclass, field
from typing import Iterable, Protocol


@dataclass(frozen=True)
class Device:
    port: str = field(repr=False)
    vid: int
    pid: int
    serial_number: str | None = field(default=None, repr=False)
    interface: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class Identity:
    vid: int
    pid: int
    serial_number: str | None = field(default=None, repr=False)
    interface: str | None = field(default=None, repr=False)


class Enumerator(Protocol):
    def __call__(self) -> Iterable[Device]: ...


def select_device(devices: Iterable[Device], identity: Identity) -> tuple[Device | None, str]:
    matches = [d for d in devices if (d.vid, d.pid) == (identity.vid, identity.pid)
               and (identity.serial_number is None or d.serial_number == identity.serial_number)
               and (identity.interface is None or d.interface == identity.interface)]
    if len(matches) != 1:
        return None, "missing" if not matches else "ambiguous"
    return matches[0], "selected"
