"""Explicit local read-only OHM inventory check. Never launches OHM or opens serial."""
import argparse
from dataclasses import asdict
import json
import time

from thermoguard_telemetry.worker import TelemetryWorker


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timeout', type=float, default=10)
    args = parser.parse_args()
    if not 1 <= args.timeout <= 30:
        parser.error('timeout must be within 1..30 seconds')
    worker = TelemetryWorker()
    started = time.monotonic()
    worker.activate(True)
    while time.monotonic() - started < args.timeout:
        snapshot = worker.snapshot()
        if snapshot.code != 'waiting':
            break
        time.sleep(.02)
    snapshot = worker.snapshot()
    timed_out = snapshot.code == 'waiting'
    worker.stop()
    stopped = worker.wait_stopped(.2)
    print(json.dumps(dict(
        source='OpenHardwareMonitor / local WMI / root\\OpenHardwareMonitor',
        status='query_timeout' if timed_out else snapshot.code,
        sensors=[asdict(sensor) for sensor in snapshot.sensors],
        query_duration=snapshot.duration, worker_stopped=stopped,
        interpretation='Inventory only; no averaging, automatic selection or actuation.',
        freshness_limit='WMI retrieval age only; provider exposes no measurement timestamp.',
    ), ensure_ascii=True, indent=2))
    return 0 if snapshot.sensors and not timed_out else 2


if __name__ == '__main__':
    raise SystemExit(main())
