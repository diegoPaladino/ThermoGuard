"""Injected/offscreen wizard and TG1 GUI acceptance; no real telemetry or ports."""
import argparse
import os
from pathlib import Path
import tempfile
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--desktop', action='store_true')
    parser.add_argument('--snapshot', type=Path)
    args = parser.parse_args()
    if not args.desktop:
        os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    from PyQt5.QtCore import Qt, QTimer
    from PyQt5.QtTest import QTest
    from PyQt5.QtWidgets import QApplication, QWizard
    from thermoguard_app.commissioning import CommissioningWizard
    from thermoguard_app.gui import AutonomousWindow
    from thermoguard_app.mct import AutomaticTelemetryWorker, MCTSource
    from thermoguard_app.settings import SettingsStore
    from thermoguard_sim.model import Simulation
    class NoThreadWorker(AutomaticTelemetryWorker):
        def _run(self): pass
    app = QApplication([])
    checks = 0
    def check(value, name):
        nonlocal checks
        assert value, name
        checks += 1
        print('PASS:', name)
    with tempfile.TemporaryDirectory() as directory:
        source = MCTSource(reader=lambda: (), topology=lambda: 2)
        worker = NoThreadWorker(source, diagnostic_dir=Path(directory) / 'diagnostics')
        window = AutonomousWindow(SettingsStore(Path(directory) / 'settings.json'),
                                  source=source, worker=worker, model=Simulation(),
                                  force_simulation=True, enable_tray=False)
        window.show()
        wizard = CommissioningWizard(window)
        wizard.show()
        try:
            app.processEvents()
            check(not wizard.button(QWizard.NextButton).isEnabled(), 'limits acknowledgement required')
            wizard.understood.setFocus()
            QTest.keyClick(wizard.understood, Qt.Key_Space)
            wizard.next()
            app.processEvents()
            check(wizard.currentId() == 1, 'keyboard acknowledgement permits next stage')
            check(not wizard.button(QWizard.NextButton).isEnabled(), 'run required before continuation')
            # A failure must not leave a previous success enabled.
            from unittest.mock import patch
            with patch('thermoguard_app.commissioning.rehearse', side_effect=AssertionError('synthetic')):
                wizard.run.click()
            check(not wizard.verified.isChecked() and 'Falha' in wizard.result_label.text(), 'failure visible and incomplete')
            wizard.run.click()
            app.processEvents()
            check(wizard.verified.isChecked() and '10 verificações' in wizard.result_label.text(), 'ten memory checks verified')
            check(not wizard.verified.isEnabled(), 'operator cannot manufacture software pass')
            wizard.next()
            app.processEvents()
            check(wizard.currentId() == 2, 'final stage after verified rehearsal')
            check('hardware bloqueado' in wizard.currentPage().title(), 'completion preserves commissioning boundary')
            check(all('SIMULATION MODE' in wizard.page(i).subTitle() for i in wizard.pageIds()),
                  'all wizard stages retain simulation indicator')
            pulses = []
            pulse = QTimer()
            pulse.setInterval(20)
            pulse.timeout.connect(lambda: pulses.append(time.monotonic()))
            pulse.start()
            QTest.qWait(400)
            pulse.stop()
            check(len(pulses) >= 8, 'event loop remains responsive with wizard open')
            if args.snapshot:
                check(wizard.grab().save(str(args.snapshot)), 'wizard snapshot saved')
            wizard.accept()
            window.tabs.setCurrentIndex(2)
            for _ in range(5):
                window.refresh()
            check(window.protocol.host.acknowledged is not None, 'GUI demand reaches TG1 emulator')
            check('ACK lógico do emulador' in window.details.toPlainText(), 'diagnostics distinguish logical acknowledgment')
            window.model.set_connected(False)
            window.refresh()
            check(window.protocol.host.acknowledged is None, 'disconnect clears protocol confirmation')
            window.model.set_connected(True)
            for _ in range(5):
                window.refresh()
            check(window.protocol.host.acknowledged is not None, 'reconnect reconciles current demand')
            check(window.protocol.host.snapshot().physical == 'unknown', 'physical state always unknown')
            check(not (Path(directory) / 'settings.json').exists(), 'wizard persists no false readiness')
            wizard = CommissioningWizard(window)
            wizard.show()
            wizard.reject()
            check(wizard.result() == QWizard.Rejected, 'wizard cancellation available')
            window.shutdown()
            check(window.protocol.closed and not window.protocol.host.connected, 'clean protocol shutdown')
            print(f'COMMISSIONING_GUI_OK checks={checks} platform={app.platformName()}')
            return 0
        finally:
            wizard.close()
            window._quitting = True
            window.shutdown()
            window.close()
            worker.wait_stopped(.2)


if __name__ == '__main__':
    raise SystemExit(main())
