"""Three-tab startup/MCT GUI check; real metadata requires the explicit --real flag."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import threading
import time


def resident_bytes():
    if os.name != 'nt':
        return None
    import ctypes
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_ = [('cb', wintypes.DWORD), ('faults', wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in ('peak', 'working', 'peak_paged', 'paged',
                                               'peak_nonpaged', 'nonpaged', 'pagefile', 'peak_pagefile')]
    kernel = ctypes.WinDLL('kernel32')
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    psapi = ctypes.WinDLL('psapi')
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    counter = Counters()
    counter.cb = ctypes.sizeof(counter)
    if psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counter), counter.cb):
        return counter.working
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--desktop', action='store_true')
    parser.add_argument('--real', action='store_true')
    parser.add_argument('--snapshot', type=Path)
    parser.add_argument('--metrics', type=Path)
    args = parser.parse_args()
    if not args.desktop:
        os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    from PyQt5.QtCore import QTimer, Qt
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication
    from thermoguard_app.gui import AutonomousWindow
    from thermoguard_app.mct import AutomaticTelemetryWorker, MCTSource
    from thermoguard_app.settings import SettingsStore
    from thermoguard_sim.model import Simulation
    from thermoguard_telemetry.ohm import Sensor

    class Clock:
        now = 100.0
        def __call__(self): return self.now

    class ManualWorker(AutomaticTelemetryWorker):
        def _run(self): pass

    app = QApplication([])
    temp = tempfile.TemporaryDirectory()
    clock = Clock()
    rows = [Sensor('cpu/1', 'CPU Core #1', 'cpu', 'Synthetic CPU', 40),
            Sensor('cpu/2', 'CPU Core #2', 'cpu', 'Synthetic CPU', 45)]
    store = SettingsStore() if args.real else SettingsStore(Path(temp.name) / 'settings.json')
    source = None if args.real else MCTSource(reader=lambda: tuple(rows), topology=lambda: 2)
    worker = None if args.real else ManualWorker(source, clock=clock, diagnostic_dir=Path(temp.name) / 'diagnostics')
    model = Simulation() if args.real else Simulation(clock=clock)
    started, memory_before = time.monotonic(), resident_bytes()
    window = AutonomousWindow(store, source=source, worker=worker, model=model, enable_tray=args.desktop)
    window.show()
    checks = 0
    def check(condition, label):
        nonlocal checks
        if not condition: raise AssertionError(label)
        checks += 1
        print('PASS:', label)

    def advance(seconds=.1, count=1, poll=True):
        for _ in range(count):
            if not args.real:
                clock.now += seconds
                if poll: window.worker.poll_once()
            window.refresh()
        app.processEvents()

    try:
        if args.real:
            deadline = time.monotonic() + 15
            while window.worker.sample() is None and time.monotonic() < deadline:
                QTest.qWait(30)
        else:
            window.worker.wait_stopped(.2)
        advance(count=5)
        check(window.tabs.count() == 3, 'three Portuguese tabs')
        app.setActiveWindow(window)
        QTest.keyClick(window, Qt.Key_2, Qt.AltModifier)
        app.processEvents()
        check(window.tabs.currentIndex() == 1, 'keyboard shortcut reaches settings tab')
        window.tabs.setCurrentIndex(0)
        check('SIMULATION MODE' in window.banner.text(), 'permanent physical-actuation gate')
        check(window.worker.sample() is not None, 'automatic MCT without sensor selection')
        check(window.model.snapshot.thermal.validity == 'valid', 'complete core coverage provides fresh telemetry')
        check('DESCONHECIDO' in window.verified.text(), 'physical state stays unknown')
        check(not window.countdown.isVisible() or window.model.snapshot.thermal.state.value == 'off_pending',
              'OFF countdown displayed only while active')
        if args.real:
            discovery = window.source.snapshot()
            print('REAL_MCT:', discovery.maximum, 'expected_cores:', discovery.expected,
                  'startup:', window.supervisor.snapshot())
            for sensor in discovery.cores:
                print('REAL_CORE:', sensor.name, sensor.celsius)
        else:
            check(window.worker.sample().celsius == 45, 'maximum core chosen, no averaging')
            rows.pop()
            advance()
            check(window.model.snapshot.thermal.desired_command == 'ON' and window.worker.sample() is None,
                  'missing expected core fails conservatively')
            rows.append(Sensor('cpu/2', 'CPU Core #2', 'cpu', 'Synthetic CPU', 45))
            advance()
            check(window.worker.sample().celsius == 45, 'automatic recovery after core return')
            window.tabs.setCurrentIndex(1)
            window.off.setValue(90)
            window.apply.click()
            check('Não foi possível' in window.settings_message.text(), 'invalid preference is rejected visibly')
            window.off.setValue(50)
            window.delay.setValue(1)
            window.apply.click()
            check(SettingsStore(store.path).get().off_delay == 1, 'validated preferences persist')
            window.tabs.setCurrentIndex(0)
            advance(.5, 4)
            check(window.model.snapshot.thermal.desired_command == 'OFF' and not window.countdown.isVisible(),
                  'countdown completes and hides')
            window.mode.setCurrentIndex(1)
            window.apply.click()
            check(window.model.sample_provider is None, 'simulation mode is recoverable from settings')
            window.manual_temperature.setValue(80)
            advance()
            check(window.model.snapshot.thermal.desired_command == 'ON', 'manual simulation retained')
            for _ in range(610):
                advance(1, poll=False)
            check(len(window.chart.points) == 600 and len(window._events) <= 128, 'chart and events bounded')
        window.tabs.setCurrentIndex(2)
        advance()
        check('ACK: não verificado' in window.details.toPlainText(), 'diagnostics separate transmission and physical state')
        window.tabs.setCurrentIndex(0)
        window.resize(600, 480)
        app.processEvents()
        check(window.banner.isVisible(), 'indicator visible at minimum window size')
        window.resize(920, 760)
        app.processEvents()
        if args.snapshot:
            check(window.grab().save(str(args.snapshot)), 'native or offscreen snapshot saved')
        pulses = []
        heartbeat = QTimer()
        heartbeat.setInterval(20)
        heartbeat.timeout.connect(lambda: pulses.append(time.monotonic()))
        cpu_start, wall_start = time.process_time(), time.monotonic()
        heartbeat.start()
        QTest.qWait(1800)
        heartbeat.stop()
        elapsed, cpu = time.monotonic() - wall_start, time.process_time() - cpu_start
        gaps = [b - a for a, b in zip(pulses, pulses[1:])]
        metrics = dict(real=args.real, checks=checks, platform=app.platformName(),
                       startup_to_checks_seconds=wall_start - started, measured_seconds=elapsed,
                       cpu_seconds=cpu, cpu_percent_one_core=100 * cpu / elapsed,
                       heartbeat_samples=len(pulses), heartbeat_max_ms=1000 * max(gaps, default=0),
                       heartbeat_p95_ms=1000 * sorted(gaps)[int(.95 * (len(gaps) - 1))] if gaps else None,
                       resident_before_bytes=memory_before, resident_after_bytes=resident_bytes(),
                       chart_points=len(window.chart.points), event_count=len(window._events))
        check(len(pulses) >= 20, 'event loop heartbeat measured during ordinary GUI activity')
        check(max(gaps, default=1) < .5, 'observed event loop gap below 500 ms')
        if window.tray is not None:
            previous_close = store.get().close_to_tray
            store.update(close_to_tray=True)
            window.close()
            check(not window.isVisible() and not window._stopped, 'configured tray close retains monitor')
            window.show_panel()
            check(window.isVisible(), 'tray restore exposes panel')
            store.update(close_to_tray=previous_close)
        window.quit()
        check(window._stopped and not window.timer.isActive(), 'explicit exit stops timer and memory engine')
        check(window.worker.wait_stopped(2), 'worker completes after responsive call')
        metrics['checks'] = checks
        if args.metrics:
            args.metrics.write_text(json.dumps(metrics, indent=2), encoding='utf-8')
        print('METRICS:', json.dumps(metrics))
        print(f'AUTONOMOUS_GUI_OK checks={checks} real={args.real}')
        return 0
    finally:
        window._quitting = True
        window.shutdown()
        window.close()
        window.worker.wait_stopped(.2)
        temp.cleanup()


if __name__ == '__main__': raise SystemExit(main())
