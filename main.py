"""ThermoGuard entry point: autonomous read-only telemetry, simulated actuation."""
import sys
import argparse


def main():
    parser = argparse.ArgumentParser(description='ThermoGuard — atuação física bloqueada')
    parser.add_argument('--simulate', action='store_true', help='Iniciar com telemetria sintética')
    parser.add_argument('--tray', action='store_true', help='Iniciar na bandeja, se disponível')
    parser.add_argument('--prepare-startup', action='store_true', help='Preparar arquivo local; não ativar início com Windows')
    args, qt_args = parser.parse_known_args()
    if args.prepare_startup:
        from pathlib import Path
        from thermoguard_app.windows_startup import prepare_launcher
        print(prepare_launcher(Path(__file__).resolve().parent))
        return 0
    try:
        from PyQt5.QtWidgets import QApplication
    except ImportError:
        print("PyQt5 ausente. Instale requirements.txt em um ambiente virtual.", file=sys.stderr)
        return 1
    from thermoguard_app.gui import AutonomousWindow
    app = QApplication([sys.argv[0], *qt_args])
    app.setApplicationName("ThermoGuard - SIMULATION MODE")
    window = AutonomousWindow(force_simulation=args.simulate)
    app.aboutToQuit.connect(window.shutdown)
    window.show()
    if args.tray and window.tray is not None:
        window.hide()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
