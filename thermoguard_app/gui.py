"""Portuguese three-tab monitor. All real actuation remains disabled."""
from collections import deque
from pathlib import Path

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QColor, QKeySequence, QPainter, QPen, QPolygonF
from PyQt5.QtCore import QPointF
from PyQt5.QtWidgets import (
    QAction, QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QApplication, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea,
    QShortcut, QStyle, QSystemTrayIcon, QTabWidget, QVBoxLayout, QWidget,
)

from thermoguard_sim.gui import TELEMETRY_LABELS, THERMAL_LABELS, SERIAL_LABELS, spin
from thermoguard_sim.model import Simulation
from thermoguard_thermal import Policy, ThermalState
from .mct import AutomaticTelemetryWorker, MCTSource
from .settings import Settings, SettingsStore
from .startup import StartupSupervisor
from .windows_startup import prepare_launcher
from .commissioning import CommissioningWizard
from thermoguard_protocol.simulation import ProtocolSimulation

STATUS = dict(TELEMETRY_LABELS, **{
    'ambiguous_cpu_topology': 'Topologia de CPU não identificada com segurança',
    'ambiguous_cpu_discovery': 'Descoberta de núcleos ambígua',
    'missing_expected_cores': 'Núcleo esperado ausente; demanda conservadora ON',
    'invalid_core_reading': 'Leitura de núcleo inválida; demanda conservadora ON',
    'ohm_path_unverified': 'Caminho do OHM ainda não verificado',
    'ohm_path_unavailable': 'Sem permissão para verificar o caminho do OHM',
    'ohm_pin_mismatch': 'Executável OHM difere do caminho/hash verificados',
    'ambiguous_ohm_process': 'Mais de uma instância OHM; nenhuma nova instância iniciada',
    'ohm_elevation_required': 'OHM requer autorização do Windows; UAC não contornado',
    'ohm_launch_disabled': 'Início automático do OHM desabilitado',
    'ohm_launch_failed': 'Falha ao iniciar OHM; consulte o diagnóstico',
    'ohm_launch_cooldown': 'Aguardando intervalo para nova tentativa de início',
    'ohm_launch_budget_exhausted': 'Limite de tentativas de início do OHM atingido',
    'startup_owned_elsewhere': 'Outra instância está verificando o início do OHM',
    'ohm_launch_uncertain': 'Início anterior incerto; nova execução bloqueada',
})


class ThermalChart(QWidget):
    def __init__(self):
        super().__init__()
        self.points = deque(maxlen=600)
        self.setMinimumHeight(150)
        self.setAccessibleName('Histórico de temperatura da CPU em graus Celsius')

    def append(self, stamp, value):
        if self.points and stamp - self.points[-1][0] < 1:
            return
        self.points.append((stamp, value))
        self.setAccessibleDescription(f'{len(self.points)} amostras; última temperatura: {value}')
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor('#ffffff'))
        left, top, width, height = 42, 14, max(1, self.width() - 60), max(1, self.height() - 42)
        painter.setPen(QColor('#667085'))
        painter.drawText(5, top + 5, '150°C')
        painter.drawText(12, top + height, '0°C')
        painter.drawText(left, self.height() - 5, 'Histórico recente · 1 amostra/s · lacunas = sem leitura válida')
        painter.setPen(QPen(QColor('#e4e7ec'), 1))
        painter.drawRect(left, top, width, height)
        if len(self.points) < 2:
            return
        first, last = self.points[0][0], self.points[-1][0]
        span = max(1, last - first)
        painter.setPen(QPen(QColor('#175cd3'), 2))
        segment = []
        for stamp, value in self.points:
            if value is None:
                if len(segment) > 1:
                    painter.drawPolyline(QPolygonF(segment))
                segment = []
            else:
                segment.append(QPointF(left + width * (stamp - first) / span,
                                       top + height * (1 - value / 150)))
        if len(segment) > 1:
            painter.drawPolyline(QPolygonF(segment))
        elif segment:
            painter.drawEllipse(segment[0], 3, 3)


def scroll_page():
    body = QWidget()
    layout = QVBoxLayout(body)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(body)
    return area, layout


class AutonomousWindow(QMainWindow):
    def __init__(self, store=None, *, model=None, worker=None, source=None,
                 enable_tray=True, force_simulation=False):
        super().__init__()
        self.store = store if store is not None else SettingsStore()
        self._initial_settings_status = self.store.status
        self.model = model if model is not None else Simulation()
        self.protocol = ProtocolSimulation(self.model.clock)
        self.supervisor = StartupSupervisor(self.store)
        self.source = source if source is not None else MCTSource(self.supervisor)
        self.worker = worker if worker is not None else AutomaticTelemetryWorker(self.source)
        self._stopped = self._quitting = False
        self._last_diag = None
        self._events = deque(maxlen=128)
        self._last_event = None
        self.setWindowTitle('ThermoGuard 03.3 — Monitor de CPU')
        self.resize(920, 760)
        self.setMinimumSize(600, 480)
        self.setStyleSheet('QMainWindow{background:#f2f4f7;} QGroupBox{font-weight:600;padding-top:14px;}'
                          'QPushButton{padding:7px;} QTabBar::tab{padding:10px 24px;}'
                          'QLabel{color:#101828;} QSpinBox,QDoubleSpinBox,QComboBox{padding:4px;}')
        central = QWidget()
        root = QVBoxLayout(central)
        self.banner = QLabel('SIMULATION MODE · ATUAÇÃO SIMULADA · Portas reais bloqueadas')
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet('background:#713900;color:white;font-weight:bold;padding:12px;')
        root.addWidget(self.banner)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)
        self.setCentralWidget(central)

        dashboard, panel = scroll_page()
        self.mode_label = QLabel('Inicializando aquisição automática')
        panel.addWidget(self.mode_label)
        self.temperature = QLabel('— °C')
        self.temperature.setStyleSheet('font-size:56px;font-weight:700;color:#175cd3;')
        self.temperature.setAccessibleName('Temperatura máxima atual dos núcleos da CPU')
        panel.addWidget(self.temperature)
        self.demand = QLabel('Demanda: ON · aguardando telemetria')
        self.demand.setStyleSheet('font-size:22px;font-weight:600;')
        panel.addWidget(self.demand)
        self.verified = QLabel('Estado físico: DESCONHECIDO · sem confirmação do ventilador')
        self.verified.setWordWrap(True)
        panel.addWidget(self.verified)
        self.telemetry_status = QLabel('Aguardando aquisição')
        self.telemetry_status.setWordWrap(True)
        panel.addWidget(self.telemetry_status)
        self.connection = QLabel('Conexão em memória: inicializando')
        panel.addWidget(self.connection)
        self.countdown = QLabel()
        panel.addWidget(self.countdown)
        self.chart = ThermalChart()
        panel.addWidget(self.chart, 1)
        panel.addWidget(QLabel('Nenhuma porta COM é aberta. O arranjo de resfriamento existente não é alterado.'))
        self.tabs.addTab(dashboard, '&Painel')

        settings_page, settings_layout = scroll_page()
        preferences = QGroupBox('Preferências')
        form = QFormLayout(preferences)
        self.mode = QComboBox()
        self.mode.addItem('Telemetria real automática · MCT', True)
        self.mode.addItem('Telemetria simulada', False)
        form.addRow('Fonte de temperatura:', self.mode)
        self.on = spin(70, .1, 150, ' °C')
        self.off = spin(50, 0, 149.9, ' °C')
        self.delay = spin(60, .1, 3600, ' s')
        form.addRow('Solicitar ON a partir de:', self.on)
        form.addRow('Contagem OFF até:', self.off)
        form.addRow('Tempo contínuo para OFF:', self.delay)
        self.auto_ohm = QCheckBox('Iniciar OHM automaticamente pelo caminho verificado')
        self.auto_devices = QCheckBox('Descobrir candidatos USB automaticamente (sem abrir portas)')
        self.close_tray = QCheckBox('Ao fechar, manter monitor na bandeja, se disponível')
        for widget in (self.auto_ohm, self.auto_devices, self.close_tray):
            form.addRow(widget)
        actions = QHBoxLayout()
        self.apply = QPushButton('&Aplicar e salvar')
        self.reset = QPushButton('Restaurar &padrões nos campos')
        actions.addWidget(self.apply)
        actions.addWidget(self.reset)
        form.addRow(actions)
        self.settings_message = QLabel('Preferências locais; prontidão de conexão nunca é restaurada.')
        if self.store.status in ('invalid_settings', 'settings_backup_failed'):
            self.settings_message.setText('Preferências inválidas: padrões restaurados. Verifique local/ e o diagnóstico; prontidão não foi recuperada.')
        self.settings_message.setWordWrap(True)
        form.addRow(self.settings_message)
        self.active_policy = QLabel()
        self.active_policy.setWordWrap(True)
        form.addRow(self.active_policy)
        settings_layout.addWidget(preferences)

        synthetic = QGroupBox('Exploração de simulação')
        sf = QFormLayout(synthetic)
        self.automatic = QCheckBox('Variação automática de temperatura')
        self.automatic.setChecked(True)
        self.manual_temperature = spin(65, 0, 150, ' °C')
        self.telemetry_mode = QComboBox()
        for title, value in (('Atualizada', 'fresh'), ('Ausente', 'missing'), ('Expirada', 'stale')):
            self.telemetry_mode.addItem(title, value)
        self.disconnect = QPushButton('Desconectar transporte em memória')
        sf.addRow(self.automatic)
        sf.addRow('Temperatura manual:', self.manual_temperature)
        sf.addRow('Recepção simulada:', self.telemetry_mode)
        sf.addRow(self.disconnect)
        settings_layout.addWidget(synthetic)
        self.synthetic_group = synthetic
        advanced = QGroupBox('Avançado · integração preparada, sem comissionamento')
        af = QFormLayout(advanced)
        self.advanced_status = QLabel('VID/PID e firmware não estabelecem autorização para abrir portas.')
        self.advanced_status.setWordWrap(True)
        af.addRow(self.advanced_status)
        self.commissioning = QPushButton('Preparar comissionamento · ensaio sem hardware')
        self.commissioning.setToolTip('Protocolo TG1 em memória; nenhuma conclusão libera portas reais.')
        af.addRow(self.commissioning)
        self.commissioning.clicked.connect(self.prepare_commissioning)
        self.prepare_startup = QPushButton('Preparar arquivo local para início com Windows')
        af.addRow(self.prepare_startup)
        self.startup_message = QLabel('Preparação não instala tarefa, chave Run ou atalho de inicialização.')
        self.startup_message.setWordWrap(True)
        af.addRow(self.startup_message)
        settings_layout.addWidget(advanced)
        self.tabs.addTab(settings_page, '&Configurações')

        diagnostics_page, diagnostic_layout = scroll_page()
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setMaximumBlockCount(256)
        self.details.setAccessibleName('Detalhes de sensores, WMI, conexão e recuperação')
        diagnostic_layout.addWidget(self.details)
        self.events = QPlainTextEdit()
        self.events.setReadOnly(True)
        self.events.setMaximumBlockCount(128)
        self.events.setAccessibleName('Histórico limitado de mudanças de estado')
        diagnostic_layout.addWidget(self.events)
        self.tabs.addTab(diagnostics_page, '&Diagnóstico')
        for index in range(3):
            QShortcut(QKeySequence(f'Alt+{index + 1}'), self, activated=lambda index=index: self.tabs.setCurrentIndex(index))
        help_action = QAction('&Ajuda local', self)
        help_action.setShortcut('F1')
        help_action.triggered.connect(self.help)
        self.menuBar().addAction(help_action)
        self.quit_action = QAction('&Encerrar', self)
        self.quit_action.setShortcut('Ctrl+Q')
        self.quit_action.triggered.connect(self.quit)
        self.menuBar().addAction(self.quit_action)
        self.tray = None
        if enable_tray and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.style().standardIcon(QStyle.SP_ComputerIcon), self)
            self.tray.setToolTip('ThermoGuard · atuação simulada / hardware bloqueado')
            menu = QMenu(self)
            show = menu.addAction('Mostrar painel')
            show.triggered.connect(self.show_panel)
            menu.addAction(self.quit_action)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(lambda reason: self.show_panel() if reason == QSystemTrayIcon.Trigger else None)
            self.tray.show()
        self.close_tray.setEnabled(self.tray is not None)
        self.apply.clicked.connect(self.apply_settings)
        self.reset.clicked.connect(lambda: self.load_fields(Settings()))
        self.prepare_startup.clicked.connect(self.prepare_windows_startup)
        self.manual_temperature.valueChanged.connect(self._manual)
        self.automatic.toggled.connect(lambda enabled: setattr(self.model, 'automatic', enabled))
        self.telemetry_mode.currentIndexChanged.connect(lambda _: self.model.set_telemetry(self.telemetry_mode.currentData()))
        self.disconnect.clicked.connect(self._disconnect)
        current = self.store.get()
        self.load_fields(current)
        self.real_mode = current.real_telemetry and not force_simulation
        self.mode.setCurrentIndex(0 if self.real_mode else 1)
        self._bind_mode()
        self.model.configure(on_c=current.on_c, off_c=current.off_c, off_delay=current.off_delay)
        self.active_policy.setText(f'Política ativa: ON ≥ {current.on_c:.1f} °C; OFF ≤ {current.off_c:.1f} °C por {current.off_delay:.1f} s.')
        for widget in (self.on, self.off, self.delay):
            widget.valueChanged.connect(self._pending)
        self.mode.currentIndexChanged.connect(self._pending)
        for widget in (self.auto_ohm, self.auto_devices, self.close_tray):
            widget.toggled.connect(self._pending)
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.refresh()

    def load_fields(self, settings):
        self.mode.setCurrentIndex(0 if settings.real_telemetry else 1)
        self.on.setValue(settings.on_c)
        self.off.setValue(settings.off_c)
        self.delay.setValue(settings.off_delay)
        self.auto_ohm.setChecked(settings.automatic_ohm)
        self.auto_devices.setChecked(settings.discover_devices)
        self.close_tray.setChecked(settings.close_to_tray)

    def _pending(self, *_args):
        self.settings_message.setText('Alterações ainda não aplicadas. A política ativa foi preservada; use Aplicar e salvar.')

    def _bind_mode(self):
        self.worker.activate(self.real_mode)
        self.model.set_sample_provider(self.worker.sample if self.real_mode else None)
        for widget in (self.automatic, self.manual_temperature, self.telemetry_mode):
            widget.setEnabled(not self.real_mode)
        self.mode_label.setText('TELEMETRIA REAL · Máxima dos núcleos físicos (MCT)' if self.real_mode else 'TELEMETRIA SIMULADA')

    def apply_settings(self):
        try:
            Policy(on_c=self.on.value(), off_c=self.off.value(), off_delay=self.delay.value())
            settings = self.store.update(real_telemetry=self.mode.currentData(), on_c=self.on.value(),
                                         off_c=self.off.value(), off_delay=self.delay.value(),
                                         automatic_ohm=self.auto_ohm.isChecked(),
                                         discover_devices=self.auto_devices.isChecked(), close_to_tray=self.close_tray.isChecked())
        except (ValueError, OSError):
            self.settings_message.setText('Não foi possível aplicar: OFF deve ser menor que ON e a pasta local deve permitir gravação. Preferências ativas preservadas.')
            return
        changed = self.real_mode != settings.real_telemetry
        self.real_mode = settings.real_telemetry
        if changed:
            self.chart.points.clear()
            self._bind_mode()
        self.model.configure(on_c=settings.on_c, off_c=settings.off_c, off_delay=settings.off_delay)
        self.active_policy.setText(f'Política ativa: ON ≥ {settings.on_c:.1f} °C; OFF ≤ {settings.off_c:.1f} °C por {settings.off_delay:.1f} s.')
        self.settings_message.setText('Preferências salvas e aplicadas. Contagem reavaliada; estado físico continua desconhecido.')
        self.refresh()

    def _manual(self, value):
        self.model.set_temperature(value)
        self.automatic.setChecked(False)

    def _disconnect(self):
        self.model.set_connected(not self.model.connected)
        self.disconnect.setText('Desconectar transporte em memória' if self.model.connected else 'Reconectar transporte em memória')

    def refresh(self):
        if self._stopped:
            return
        control = self.model.tick()
        demand, serial = control.thermal, control.serial
        protocol = self.protocol.step(demand.desired_command, self.model.connected)
        telemetry = self.worker.snapshot()
        good = demand.validity == 'valid'
        value = demand.sample.celsius if demand.sample is not None and good else None
        self.temperature.setText(f'{value:.1f} °C' if value is not None else '— °C')
        self.demand.setText(f'Demanda {demand.desired_command} · {THERMAL_LABELS[demand.state.value]}')
        message = STATUS.get(telemetry.code, 'Aguardando aquisição') if self.real_mode else 'Gerador de temperatura sintética'
        if self.real_mode and demand.validity == 'stale':
            message = 'Recepção expirada; demanda conservadora ON'
        self.telemetry_status.setText(message)
        self.connection.setText(f'Atuação simulada · {SERIAL_LABELS[serial.state.value]} · hardware bloqueado')
        remaining = self.model.countdown()
        self.countdown.setVisible(demand.state == ThermalState.OFF_PENDING)
        self.countdown.setText(f'OFF em {remaining:.1f} s de temperatura continuamente baixa' if remaining is not None else '')
        self.chart.append(self.model.clock(), value)
        status = (telemetry.code if self.real_mode else 'simulated', demand.state.value, serial.state.value,
                  'TG1:' + protocol.state)
        if status != self._last_event:
            self._events.append(f'{self.model.clock() - self.model.started:.1f}s | ' + ' / '.join(status))
            self._last_event = status
            self.events.setPlainText('\n'.join(self._events))
        if self.tabs.currentIndex() == 2:
            mct = self.source.snapshot()
            startup = self.supervisor.snapshot()
            rows = [f'Modo: {self.mode_label.text()}', f'WMI: {telemetry.code} | consultas: {telemetry.attempts}',
                    f'Duração: {telemetry.duration} s | em andamento: {telemetry.polling}',
                    f'OHM: {startup.ohm} | tentativas de início: {startup.launch_attempts}',
                    f'Descoberta USB: {startup.device} | candidatos: {startup.candidates}',
                    f'MCT: {mct.code} | núcleos esperados: {mct.expected}',
                    f'Conexão em memória: {serial.state.value} | sessão: {serial.session}',
                    f'Transmissão atual: {control.current_transmission}',
                    'ACK: não verificado | estado físico: desconhecido',
                    f'TG1 em memória: {protocol.state} | desejado: {protocol.desired}',
                    f'TG1 emitido: {protocol.transmitted} | ACK lógico do emulador: {protocol.acknowledged}',
                    'TG1 físico: DESCONHECIDO | candidato não comissionado | serial nativa bloqueada',
                    f'TG1 quadros rejeitados: host={self.protocol.host.framer.errors}, emulador={self.protocol.device.framer.errors}',
                    'TG1 eventos recentes: ' + ', '.join(tuple(self.protocol.host.events)[-8:]),
                    f'Preferências: {self.store.status} | estado inicial: {self._initial_settings_status}',
                    'Frescor: idade da consulta ≤ 5 s; OHM não informa timestamp físico.',
                    'Chamadas COM bloqueadas não podem ser canceladas; nenhum worker substituto é criado.',
                    f'AED: {"falha de gravação" if telemetry.diagnostic_failed else "local/diagnostics, se houver falhas"}']
            rows += [f'{sensor.hardware_name} | {sensor.name} | {sensor.identifier} | {sensor.celsius} °C' for sensor in mct.cores]
            text = '\n'.join(rows)
            if text != self._last_diag:
                self.details.setPlainText(text)
                self._last_diag = text

    def prepare_windows_startup(self):
        try:
            prepare_launcher(Path(__file__).resolve().parents[1])
            self.startup_message.setText('Preparado em local/startup/ThermoGuard.cmd. Não ativado no Windows; atuação física permanece bloqueada.')
        except (OSError, ValueError):
            self.startup_message.setText('Falha ao preparar arquivo local; verifique permissão da pasta. Nenhuma configuração do Windows foi alterada.')

    def prepare_commissioning(self):
        wizard = CommissioningWizard(self)
        wizard.exec_()

    def help(self):
        QMessageBox.information(self, 'Ajuda — ThermoGuard',
            'O Painel acompanha a máxima dos núcleos físicos. Núcleos ausentes ou inválidos mantêm demanda ON.\n\n'
            'Configurações: edite os limiares e aplique; OFF deve ser menor que ON. O início do OHM usa somente o executável verificado.\n\n'
            'Diagnóstico: identidade dos sensores, falhas e recuperação. Nenhuma porta real é aberta.\n\n'
            'Alt+1/2/3: abas. F1: ajuda. Ctrl+Q: encerrar. Fechar pode manter na bandeja somente se configurado.\n'
            'Manual completo local: docs/AUTONOMOUS.md.')

    def show_panel(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit(self):
        self._quitting = True
        self.close()
        if QApplication.instance() is not None:
            QApplication.instance().quit()

    def shutdown(self):
        if not self._stopped:
            self.timer.stop()
            self.worker.stop()
            self.model.close()
            self.protocol.close()
            if self.tray is not None:
                self.tray.hide()
            self._stopped = True

    def closeEvent(self, event):
        if not self._quitting and self.store.get().close_to_tray and self.tray is not None:
            self.hide()
            event.ignore()
            return
        self.shutdown()
        event.accept()
