"""TG1 communication candidate; pure memory state machines, no native I/O."""
from .link import Host, Emulator, Framer, encode

__all__ = ['Host', 'Emulator', 'Framer', 'encode']
