"""Portuguese simulation-only GUI. Never imports the private legacy application."""
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox,
    QLabel, QMainWindow, QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from .model import Simulation
from thermoguard_telemetry.worker import TelemetryWorker

TELEMETRY_LABELS = {
    'inactive': 'Inativa', 'waiting': 'Aguardando leitura WMI',
    'selection_required': 'Selecione explicitamente um sensor de CPU',
    'ok': 'Leitura WMI recebida', 'no_cpu_sensors': 'Nenhum sensor de temperatura de CPU disponível',
    'namespace_unavailable': 'Namespace indisponível: OHM ausente, fechado ou não registrado',
    'provider_unavailable': 'Classes WMI do OHM indisponíveis',
    'permission_denied': 'Permissão WMI negada; verifique a configuração do OHM',
    'dependency_missing': 'pywin32 ausente; consulte requirements-telemetry.txt',
    'unsupported_platform': 'Leitura WMI disponível somente no Windows',
    'query_failed': 'Falha na consulta WMI; nova tentativa limitada',
    'inventory_limit': 'Inventário excede o limite de 256 linhas por consulta',
    'invalid_inventory': 'Inventário WMI inválido ou ambíguo',
    'sensor_missing': 'Sensor escolhido não está mais disponível',
    'invalid_reading': 'Leitura inválida; demanda conservadora ON',
    'stopped': 'Worker encerrado',
}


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
    def __init__(self, simulation=None, telemetry_worker=None):
        super().__init__()
        self.simulation = simulation if simulation is not None else Simulation()
        self.telemetry_worker = telemetry_worker if telemetry_worker is not None else TelemetryWorker()
        self.real_mode = False
        self._sensor_items = None
        self.setWindowTitle("ThermoGuard 03.1 | SIMULATION MODE")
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

        source_group = QGroupBox("Fonte de telemetria — atuação sempre simulada")
        source_form = QFormLayout(source_group)
        self.source_mode = QComboBox()
        self.source_mode.addItem("Telemetria simulada", False)
        self.source_mode.addItem("Telemetria real OHM/WMI — atuação simulada", True)
        self.source_mode.currentIndexChanged.connect(self._source_changed)
        source_form.addRow("Modo:", self.source_mode)
        self.sensors = QComboBox()
        self.sensors.addItem("Selecione um sensor de CPU", None)
        self.sensors.setEnabled(False)
        self.sensors.currentIndexChanged.connect(self._sensor_changed)
        source_form.addRow("Sensor real:", self.sensors)
        self.source_status = QLabel("Telemetria simulada; nenhuma consulta WMI é iniciada.")
        self.source_status.setWordWrap(True)
        source_form.addRow(self.source_status)
        self.freshness = QLabel("Origem: gerador sintético")
        self.freshness.setWordWrap(True)
        source_form.addRow(self.freshness)
        self.live_summary = QLabel("Aguardando avaliação térmica")
        self.live_summary.setWordWrap(True)
        self.live_summary.setStyleSheet("font-size:16px;font-weight:bold;")
        source_form.addRow(self.live_summary)
        self.telemetry_diagnostics = QLabel("")
        self.telemetry_diagnostics.setWordWrap(True)
        source_form.addRow(self.telemetry_diagnostics)
        content.addWidget(source_group)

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
        self.synthetic_controls = (self.auto, self.input_temperature, self.telemetry)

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
            "No modo real, escolha um sensor de CPU; não há média automática. "
            "Feche a janela para encerrar. Manuais: docs/SIMULATION.md e docs/TELEMETRY.md.")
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

    def _source_changed(self, _index):
        self.real_mode = self.source_mode.currentData()
        self.telemetry_worker.activate(self.real_mode)
        self.simulation.set_sample_provider(self.telemetry_worker.sample if self.real_mode else None)
        for widget in self.synthetic_controls:
            widget.setEnabled(not self.real_mode)
        self.sensors.setEnabled(self.real_mode)
        self._sensor_items = None
        self.banner.setText(
            "SIMULATION MODE — ATUAÇÃO SIMULADA\nTELEMETRIA REAL OHM/WMI (SOMENTE LEITURA). Nenhum ventilador é controlado."
            if self.real_mode else
            "SIMULATION MODE — SOMENTE SIMULAÇÃO\nNenhum dispositivo ou ventilador é controlado.")
        self.setWindowTitle("ThermoGuard 03.1 | " + (
            "TELEMETRIA REAL / ATUAÇÃO SIMULADA" if self.real_mode else "SIMULATION MODE"))
        self.refresh()

    def _sensor_changed(self, _index):
        if self.real_mode:
            self.telemetry_worker.select(self.sensors.currentData())
            self.simulation.set_sample_provider(self.telemetry_worker.sample)
            self.refresh()

    def _refresh_source(self):
        if not self.real_mode:
            self.source_status.setText("Telemetria simulada; nenhuma nova consulta WMI é iniciada.")
            self.freshness.setText("Origem: gerador sintético | atuação em memória")
            self.telemetry_diagnostics.setText("")
            return
        observed = self.telemetry_worker.snapshot()
        items = tuple((sensor.identifier, sensor.name, sensor.hardware_name, sensor.parent)
                      for sensor in observed.sensors)
        if items != self._sensor_items:
            previous = {item[0]: item for item in self._sensor_items or ()}
            current = {item[0]: item for item in items}
            changed_identity = (observed.selected in previous and
                                previous[observed.selected] != current.get(observed.selected))
            self._sensor_items = items
            self.sensors.blockSignals(True)
            self.sensors.clear()
            self.sensors.addItem("Selecione um sensor de CPU (sem média automática)", None)
            for identifier, name, hardware, parent in items:
                self.sensors.addItem(f"{hardware} | {name} | {identifier}", identifier)
            index = self.sensors.findData(observed.selected)
            self.sensors.setCurrentIndex(max(0, index))
            self.sensors.blockSignals(False)
            if observed.selected is not None and (index < 0 or changed_identity):
                self.telemetry_worker.select(None)
                self.sensors.blockSignals(True)
                self.sensors.setCurrentIndex(0)
                self.sensors.blockSignals(False)
                self.simulation.set_sample_provider(self.telemetry_worker.sample)
                observed = self.telemetry_worker.snapshot()
        self.source_status.setText(TELEMETRY_LABELS.get(observed.code, "Estado de leitura desconhecido"))
        sample = observed.sample
        age = max(0, self.simulation.clock() - sample.timestamp) if sample else None
        if age is not None and age > self.simulation.thermal.policy.freshness_timeout:
            self.source_status.setText("Telemetria expirada; aguardando nova leitura WMI. Demanda conservadora ON.")
        progress = "consulta em andamento" if observed.polling else (
            f"próxima consulta em {max(0, observed.next_poll - self.simulation.clock()):.1f} s"
            if observed.next_poll is not None else "aguardando worker")
        self.source_status.setText(f"{self.source_status.text()} | {progress} | consultas: {observed.attempts}")
        age_text = f"idade da consulta: {age:.1f} s" if age is not None else "sem amostra selecionada"
        self.freshness.setText(f"Origem: OpenHardwareMonitor / WMI / root\\OpenHardwareMonitor | {age_text}. "
                               "Validade de recepção ≤ 5 s; OHM não informa a idade física da medição.")
        self.telemetry_diagnostics.setText(
            "Falha ao gravar diagnóstico local; sem detalhes sensíveis na GUI."
            if observed.diagnostic_failed else
            "Diagnóstico sanitizado desta sessão: local/diagnostics (um arquivo consolidado)."
            if observed.diagnostic_file else "")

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
        self._refresh_source()
        snap = self.simulation.tick()
        thermal, serial = snap.thermal, snap.serial
        self.values["temperature"].setText(
            f"{thermal.sample.celsius:.1f} °C ({'real OHM/WMI' if self.real_mode else 'sintética'})"
            if thermal.sample else "Sem amostra")
        self.live_summary.setText(
            f"{self.values['temperature'].text()} | {VALIDITY_LABELS.get(thermal.validity, thermal.validity)} "
            f"| demanda {thermal.desired_command} (atuação simulada)")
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
        self.telemetry_worker.stop()
        self.simulation.close()

    def closeEvent(self, event):
        self.shutdown()
        event.accept()
