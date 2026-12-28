"""Portuguese simulation-only GUI. Never imports the private legacy application."""
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox,
    QLabel, QMainWindow, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from .model import Simulation


SERIAL_LABELS = {
    "initializing": "Inicializando", "discovering": "Procurando adaptador simulado",
    "connecting": "Conectando em memória", "connected": "Conectado em memória",
    "degraded": "Conexão degradada", "reconnecting": "Aguardando reconexão",
    "stopped": "Encerrado",
}
THERMAL_LABELS = {
    "fail_on": "Demanda conservadora ON", "on": "Resfriamento solicitado",
    "off_pending": "Contagem para OFF", "off": "Resfriamento dispensado",
}
VALIDITY_LABELS = {
    "valid": "Atualizada", "missing": "Ausente", "stale": "Expirada",
    "reevaluation_required": "Reavaliação pendente",
}


def spin(value, minimum, maximum, suffix):
    widget = QDoubleSpinBox()
    widget.setRange(minimum, maximum)
    widget.setDecimals(1)
    widget.setSingleStep(1)
    widget.setValue(value)
    widget.setSuffix(suffix)
    return widget


class SimulationWindow(QMainWindow):
    def __init__(self, simulation=None):
        super().__init__()
        self.simulation = simulation if simulation is not None else Simulation()
        self.setWindowTitle("ThermoGuard 03.0 | SIMULATION MODE")
        self.resize(860, 820)
        self.setMinimumSize(500, 420)
        root = QWidget()
        layout = QVBoxLayout(root)
        self.banner = QLabel("SIMULATION MODE — SOMENTE SIMULAÇÃO\nNenhum dispositivo ou ventilador é controlado.")
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet("background:#713900;color:white;font-size:18px;font-weight:bold;padding:14px;")
        layout.addWidget(self.banner)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        content = QVBoxLayout(body)
        scroll.setWidget(body)
        layout.addWidget(scroll)
        self.setCentralWidget(root)

        scenario = QGroupBox("1. Cenário sintético")
        form = QFormLayout(scenario)
        self.auto = QCheckBox("Variação automática (onda sintética, sem modelo físico)")
        self.auto.setChecked(self.simulation.automatic)
        self.auto.toggled.connect(self._automatic)
        form.addRow(self.auto)
        self.input_temperature = spin(65, 0, 150, " °C")
        self.input_temperature.setAccessibleName("Temperatura manual simulada")
        self.input_temperature.setToolTip("Editar desativa a variação automática. Faixa: 0 a 150 °C.")
        self.input_temperature.valueChanged.connect(self._temperature)
        form.addRow("Temperatura manual:", self.input_temperature)
        self.telemetry = QComboBox()
        for label, mode in (("Atualizada", "fresh"), ("Ausente", "missing"), ("Expirada (amostra congelada)", "stale")):
            self.telemetry.addItem(label, mode)
        self.telemetry.currentIndexChanged.connect(
            lambda _index: self.simulation.set_telemetry(self.telemetry.currentData()))
        form.addRow("Telemetria simulada:", self.telemetry)
        self.connection = QPushButton("Desconectar simulação")
        self.connection.clicked.connect(self._connection)
        form.addRow(self.connection)
        content.addWidget(scenario)

        policy = QGroupBox("2. Limiares e histerese")
        form = QFormLayout(policy)
        self.on_threshold = spin(70, 0.1, 150, " °C")
        self.off_threshold = spin(50, 0, 149.9, " °C")
        self.delay = spin(60, 0.1, 3600, " s")
        form.addRow("Solicitar ON a partir de:", self.on_threshold)
        form.addRow("Iniciar contagem OFF até:", self.off_threshold)
        form.addRow("Tempo contínuo abaixo do limiar OFF:", self.delay)
        self.apply = QPushButton("Aplicar configuração")
        self.apply.clicked.connect(self._configure)
        form.addRow(self.apply)
        self.configuration = QLabel("Ativa: ON ≥ 70.0 °C | OFF ≤ 50.0 °C por 60.0 s")
        self.configuration.setWordWrap(True)
        form.addRow(self.configuration)
        self.policy_message = QLabel("Entre os limiares, a demanda anterior é mantida.")
        self.policy_message.setWordWrap(True)
        form.addRow(self.policy_message)
        content.addWidget(policy)

        status = QGroupBox("3. Estado observado da simulação")
        form = QFormLayout(status)
        self.values = {}
        for key, caption in (
            ("temperature", "Temperatura recebida:"), ("telemetry", "Validade da telemetria:"),
            ("serial", "Conexão serial simulada:"), ("thermal", "Avaliação térmica:"),
            ("countdown", "Contagem OFF:"), ("desired", "Estado desejado:"),
            ("transmitted", "Transmissão atual em memória:"),
            ("physical", "Estado físico:"),
        ):
            label = QLabel("Aguardando avaliação")
            label.setWordWrap(True)
            form.addRow(caption, label)
            self.values[key] = label
        self.values["physical"].setText("DESCONHECIDO — sem hardware e sem confirmação (ACK)")
        content.addWidget(status)

        help_text = QLabel(
            "Como explorar: desative a variação automática e escolha uma temperatura. "
            "Abaixo do limiar OFF, aguarde a contagem. Use telemetria ausente/expirada "
            "ou desconecte para interrompê-la; restaure a condição para reiniciar. "
            "ON/OFF são apenas demandas. Transmissão em memória não confirma ação física. "
            "Feche a janela para encerrar. Manual: docs/SIMULATION.md.")
        help_text.setWordWrap(True)
        content.addWidget(help_text)
        content.addWidget(QLabel("Eventos recentes (limite de 128; códigos técnicos):"))
        self.diagnostics = QPlainTextEdit()
        self.diagnostics.setReadOnly(True)
        self.diagnostics.setMaximumBlockCount(128)
        self.diagnostics.setMinimumHeight(110)
        content.addWidget(self.diagnostics)
        self._diagnostic_text = None
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.refresh()

    def _automatic(self, enabled):
        self.simulation.automatic = enabled

    def _temperature(self, value):
        self.simulation.set_temperature(value)
        self.auto.setChecked(False)

    def _connection(self):
        self.simulation.set_connected(not self.simulation.connected)
        self.connection.setText("Desconectar simulação" if self.simulation.connected else "Reconectar simulação")
        self.refresh()

    def _configure(self):
        try:
            self.simulation.configure(on_c=self.on_threshold.value(),
                                      off_c=self.off_threshold.value(), off_delay=self.delay.value())
        except ValueError:
            self.policy_message.setText("Configuração rejeitada: OFF deve ser menor que ON. A configuração ativa foi preservada.")
            return
        policy = self.simulation.thermal.policy
        self.configuration.setText(
            f"Ativa: ON ≥ {policy.on_c:.1f} °C | OFF ≤ {policy.off_threshold:.1f} °C por {policy.off_delay:.1f} s")
        self.policy_message.setText("Configuração aplicada. Demanda e contagem reavaliadas; faixa entre limiares mantém a demanda.")
        self.refresh()

    def refresh(self):
        if self.simulation.stopped:
            return
        snap = self.simulation.tick()
        thermal, serial = snap.thermal, snap.serial
        self.values["temperature"].setText(
            f"{thermal.sample.celsius:.1f} °C (sintética)" if thermal.sample else "Sem amostra")
        self.values["telemetry"].setText(VALIDITY_LABELS.get(thermal.validity, thermal.validity))
        remaining = max(0, serial.retry_at - self.simulation.clock()) if serial.retry_at else None
        retry = f" | nova tentativa em {remaining:.1f} s" if remaining is not None else ""
        self.values["serial"].setText(f"{SERIAL_LABELS[serial.state.value]} | sessão {serial.session}{retry}")
        self.values["thermal"].setText(f"{THERMAL_LABELS[thermal.state.value]} ({thermal.reason})")
        countdown = self.simulation.countdown()
        self.values["countdown"].setText(f"{countdown:.1f} s" if countdown is not None else "Inativa")
        self.values["desired"].setText(thermal.desired_command + " (somente demanda simulada)")
        tx = snap.current_transmission
        self.values["transmitted"].setText(
            f"{tx.command} | {tx.confirmed_bytes} bytes | sessão {tx.session} | {tx.outcome}"
            if tx else "Nenhuma transmissão válida para a demanda/sessão atual")
        rows = [f"{stamp - self.simulation.started:7.1f}s | {' / '.join(str(v) for v in event)}"
                for stamp, event in self.simulation.events]
        text = "\n".join(rows)
        if text != self._diagnostic_text:
            self.diagnostics.setPlainText(text)
            self.diagnostics.verticalScrollBar().setValue(self.diagnostics.verticalScrollBar().maximum())
            self._diagnostic_text = text

    def shutdown(self):
        self.timer.stop()
        self.simulation.close()

    def closeEvent(self, event):
        self.shutdown()
        event.accept()
