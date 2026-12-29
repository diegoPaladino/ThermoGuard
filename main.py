"""ThermoGuard entry point. Actuation is always simulated; telemetry is opt-in."""
import sys


def main():
    try:
        from PyQt5.QtWidgets import QApplication
    except ImportError:
        print("PyQt5 ausente. Instale requirements.txt em um ambiente virtual.", file=sys.stderr)
        return 1
    from thermoguard_sim.gui import SimulationWindow
    app = QApplication(sys.argv)
    app.setApplicationName("ThermoGuard - SIMULATION MODE")
    window = SimulationWindow()
    app.aboutToQuit.connect(window.shutdown)
    window.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
