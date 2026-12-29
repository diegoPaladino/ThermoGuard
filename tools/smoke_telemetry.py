"""New GUI telemetry smoke. Synthetic by default; real WMI requires --real explicitly."""
import argparse
import os
from pathlib import Path
import tempfile
import threading
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--desktop', action='store_true')
    parser.add_argument('--real', action='store_true', help='Explicit local read-only WMI check')
    parser.add_argument('--sensor', help='Explicit exact sensor identifier for --real')
    parser.add_argument('--snapshot', type=Path)
    args = parser.parse_args()
    if args.real and not args.sensor:
        parser.error('--real requires an explicit --sensor identifier; list with tools.check_telemetry')
    if not args.desktop:
        os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    from PyQt5.QtCore import QTimer
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication
    from thermoguard_sim.gui import SimulationWindow
    from thermoguard_sim.model import Simulation
    from thermoguard_telemetry.ohm import Sensor, TelemetryError
    from thermoguard_telemetry.worker import TelemetryWorker

    class Clock:
        now = 100.0
        def __call__(self):
            return self.now

    class ManualWorker(TelemetryWorker):
        def _run(self):
            pass

    clock = Clock()
    app = QApplication([])
    temp = tempfile.TemporaryDirectory()
    rows = [Sensor('synthetic/a', 'Core A', 'cpu', 'Synthetic CPU', 40),
            Sensor('synthetic/b', 'Core B', 'cpu', 'Synthetic CPU', 80)]
    worker = (TelemetryWorker() if args.real else
              ManualWorker(lambda: tuple(rows), clock=clock, diagnostic_dir=temp.name))
    sim = Simulation() if args.real else Simulation(clock=clock)
    window = SimulationWindow(sim, worker)
    window.show()
    checks = 0

    def check(condition, label):
        nonlocal checks
        if not condition:
            raise AssertionError(label)
        checks += 1
        print('PASS:', label)

    def advance(seconds=.1, count=1, poll=False):
        for _ in range(count):
            if not args.real:
                clock.now += seconds
                if poll:
                    worker.poll_once()
            window.refresh()
        app.processEvents()

    try:
        check(not worker.is_alive(), 'simulation starts without external telemetry worker')
        window.source_mode.setCurrentIndex(1)
        if args.real:
            deadline = time.monotonic() + 10
            while worker.snapshot().code == 'waiting' and time.monotonic() < deadline:
                QTest.qWait(25)
            advance()
        else:
            worker.wait_stopped(.2)
            advance(poll=True)
        check(window.real_mode and 'TELEMETRIA REAL' in window.banner.text(), 'real telemetry and simulated actuation identified')
        check(not window.input_temperature.isEnabled() and not window.auto.isEnabled(), 'synthetic editing disabled in real mode')
        check(window.sensors.currentData() is None and worker.sample() is None, 'inventory never silently chooses or averages sensors')
        identifier = args.sensor if args.real else 'synthetic/a'
        index = window.sensors.findData(identifier)
        check(index > 0, 'explicit sensor is present in enumerated CPU inventory')
        window.sensors.setCurrentIndex(index)
        if args.real:
            deadline = time.monotonic() + 10
            while worker.sample() is None and time.monotonic() < deadline:
                QTest.qWait(25)
            advance(count=5)
            check(worker.sample() is not None, 'selected real sensor delivers a sample')
            check(sim.snapshot.thermal.validity == 'valid', 'real sample is fresh for demand evaluation')
            print('REAL_READING:', worker.sample().celsius, 'C; query_duration:', worker.snapshot().duration)
        else:
            advance(count=5, poll=True)
            check(sim.snapshot.thermal.sample.celsius == 40, 'chosen core value feeds thermal engine without averaging')
            window.delay.setValue(1)
            window.apply.click()
            advance(.5, 4, poll=True)
            check(sim.snapshot.thermal.desired_command == 'OFF', 'fresh real-mode cache completes simulated OFF countdown')
            window.sensors.setCurrentIndex(window.sensors.findData('synthetic/b'))
            check(worker.sample() is None and sim.snapshot.thermal.desired_command == 'ON', 'sensor switch invalidates prior sample and OFF demand')
            advance(poll=True)
            check(sim.snapshot.thermal.sample.celsius == 80, 'second explicit core is used')
            clock.now += 6
            advance()
            check(sim.snapshot.thermal.validity == 'stale' and sim.snapshot.thermal.desired_command == 'ON', 'stalled reception becomes stale with conservative demand')
            def denied():
                raise TelemetryError('permission_denied')
            worker.reader = denied
            advance(poll=True)
            check('negada' in window.source_status.text() and worker.sample() is None, 'permission failure is visible and clears reading')
            worker.reader = lambda: tuple(rows)
            advance(poll=True)
            check(sim.snapshot.thermal.validity == 'valid', 'cached telemetry recovers after failure')
            rows[1] = Sensor('synthetic/b', 'Replaced Core', 'cpu', 'Different CPU', 41)
            advance(poll=True)
            check(window.sensors.currentData() is None and worker.sample() is None,
                  'changed identity metadata requires renewed explicit selection')
            window.sensors.setCurrentIndex(window.sensors.findData('synthetic/a'))
            advance(poll=True)
        check('real OHM/WMI' in window.live_summary.text(), 'real temperature and demand visible near mode controls')
        check('DESCONHECIDO' in window.values['physical'].text(), 'physical state stays unknown')
        if args.snapshot:
            check(window.grab().save(str(args.snapshot)), 'snapshot saved')
        window.source_mode.setCurrentIndex(0)
        check(sim.sample_provider is None and window.input_temperature.isEnabled(), 'simulation interface restored on source switch')
        check(worker.sample() is None, 'source switch discards cached real reading')
        if not args.real:
            # A separate injected blocked reader validates responsiveness without real RPC.
            entered, release = threading.Event(), threading.Event()
            def blocked():
                entered.set()
                release.wait(2)
                return tuple(rows)
            blocked_worker = TelemetryWorker(blocked, diagnostic_dir=temp.name)
            window.telemetry_worker = blocked_worker
            window.source_mode.setCurrentIndex(1)
            check(entered.wait(1), 'injected slow worker is active')
            pulses = []
            heartbeat = QTimer()
            heartbeat.setInterval(20)
            heartbeat.timeout.connect(lambda: pulses.append(1))
            heartbeat.start()
            QTest.qWait(350)
            heartbeat.stop()
            check(len(pulses) >= 5, 'GUI event loop responsive while telemetry worker blocks')
            start = time.monotonic()
            window.close()
            check(time.monotonic() - start < .2, 'GUI close does not wait for blocked WMI worker')
            check(blocked_worker.is_alive(), 'uncancellable-call shutdown limitation observed honestly')
            release.set()
            check(blocked_worker.wait_stopped(1), 'worker cleans up when injected call returns')
        else:
            window.close()
        check(sim.stopped and not window.timer.isActive(), 'timer and memory engine stopped cleanly')
        worker.stop()
        check(worker.wait_stopped(1), 'telemetry worker stopped after responsive read')
        print(f'TELEMETRY_GUI_SMOKE_OK checks={checks} real={args.real} platform={app.platformName()}')
        return 0
    finally:
        window.shutdown()
        window.close()
        worker.stop()
        worker.wait_stopped(.2)
        temp.cleanup()


if __name__ == '__main__':
    raise SystemExit(main())
