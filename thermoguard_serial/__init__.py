"""Isolated, dependency-injected serial lifecycle; no hardware backend is shipped."""
from .discovery import Device, Identity, select_device
from .engine import Config, SerialEngine, Snapshot, State, Transport

__all__ = ["Device", "Identity", "select_device", "Config", "SerialEngine",
           "Snapshot", "State", "Transport"]
