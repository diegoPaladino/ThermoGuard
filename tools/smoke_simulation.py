"""Explicit smoke of the NEW simulation GUI; never loads the legacy control GUI."""
import argparse
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desktop", action="store_true", help="Use the native Qt window instead of offscreen")
    parser.add_argument("--snapshot", type=Path, help="Optional private PNG output")
    args = parser.parse_args()
    if not args.desktop:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt5.QtCore import QTimer
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QScrollArea
    from thermoguard_serial import State
    from thermoguard_sim.gui import SimulationWindow
    from thermoguard_sim.model import Simulation

    app = QApplication(sys.argv[:1])

    class Clock:
        now = 100.0

        def __call__(self):
            return self.now

    clock = Clock()
    sim = Simulation(clock=clock)
    window = SimulationWindow(sim)
    window.show()
    checks = 0

    def check(condition, label):
        nonlocal checks
        if not condition:
            raise AssertionError(label)
        checks += 1
        print("PASS:", label)

    def advance(seconds=.1, count=1):
        for _ in range(count):
            clock.now += seconds
            window.refresh()
        app.processEvents()

    try:
        app.processEvents()
        check(window.banner.isVisible() and "SIMULATION MODE" in window.banner.text(), "permanent simulation indicator")
        window.input_temperature.setValue(80)
        advance(count=5)
        check(not sim.automatic and not window.auto.isChecked(), "manual temperature disables waveform")
        check(sim.snapshot.serial.state == State.CONNECTED, "memory connection established")
        check("ON" in window.values["transmitted"].text(), "transmitted state displayed separately")
        check("DESCONHECIDO" in window.values["physical"].text(), "physical state remains unknown")
        window.off_threshold.setValue(90)
        window.apply.click()
        check("rejeitada" in window.policy_message.text() and sim.thermal.policy.off_threshold == 50,
              "invalid policy rejected without changing active policy")
        window.off_threshold.setValue(50)
        window.delay.setValue(1)
        window.apply.click()
        window.input_temperature.setValue(40)
        advance(.5, 4)
        check(sim.snapshot.thermal.desired_command == "OFF", "countdown completes through GUI controls")
        window.telemetry.setCurrentIndex(1)
        advance()
        check(sim.snapshot.thermal.validity == "missing" and sim.countdown() is None,
              "missing telemetry cancels countdown")
        window.telemetry.setCurrentIndex(2)
        advance()
        check(sim.snapshot.thermal.validity == "stale", "expired telemetry shown")
        window.connection.click()
        advance()
        check(sim.snapshot.current_transmission is None, "disconnect clears current transmission")
        window.telemetry.setCurrentIndex(0)
        window.connection.click()
        advance(.5, 12)
        check(sim.snapshot.serial.state == State.CONNECTED and sim.snapshot.serial.session == 2,
              "reconnect uses a new session")
        window.resize(500, 420)
        app.processEvents()
        area = window.findChild(QScrollArea)
        area.verticalScrollBar().setValue(area.verticalScrollBar().maximum())
        app.processEvents()
        check(window.banner.isVisible() and window.banner.geometry().bottom() < area.geometry().top(),
              "banner stays outside scrolling content at minimum size")
        check(area.verticalScrollBar().maximum() > 0, "small window provides scrolling")
        window.resize(860, 820)
        area.verticalScrollBar().setValue(0)
        app.processEvents()
        if args.snapshot:
            check(window.grab().save(str(args.snapshot)), "snapshot saved")
        pulses = []
        heartbeat = QTimer()
        heartbeat.setInterval(20)
        heartbeat.timeout.connect(lambda: pulses.append(1))
        heartbeat.start()
        before = len(pulses)
        QTest.qWait(350)
        heartbeat.stop()
        check(len(pulses) - before >= 5, "event loop remains responsive during timer updates")
        check(window.timer.isActive(), "simulation timer active")
        window.close()
        app.processEvents()
        check(not window.timer.isActive() and sim.serial.snapshot().state == State.STOPPED,
              "window close stops timer and serial engine")
        check(all(not transport.is_open for transport in sim.transports), "all memory transports closed")
        window.shutdown()
        check(sim.stopped, "shutdown is idempotent")
        print(f"GUI_SMOKE_OK checks={checks} platform={app.platformName()}")
        return 0
    finally:
        window.shutdown()
        window.close()


if __name__ == "__main__":
    raise SystemExit(main())
