"""Supervised preparation wizard. Completion never authorizes hardware access."""
from PyQt5.QtWidgets import (
    QCheckBox, QLabel, QPushButton, QVBoxLayout, QWizard, QWizardPage,
)
from thermoguard_protocol.scenarios import rehearse


class CommissioningWizard(QWizard):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Preparação de comissionamento · somente simulação')
        self.setWizardStyle(QWizard.ModernStyle)
        self.resize(680, 500)
        self.setOption(QWizard.NoBackButtonOnStartPage)
        self.setButtonText(QWizard.NextButton, 'Próximo')
        self.setButtonText(QWizard.BackButton, 'Voltar')
        self.setButtonText(QWizard.CancelButton, 'Cancelar')
        self.setButtonText(QWizard.FinishButton, 'Concluir preparação')
        page = QWizardPage()
        page.setTitle('1. Limites da preparação')
        layout = QVBoxLayout(page)
        text = QLabel('SIMULATION MODE · Portas reais bloqueadas\n\n'
                      'Este assistente ensaia o protocolo TG1 em memória. Não identifica a placa conectada '
                      'e não comprova o firmware instalado, a polaridade do relé ou o funcionamento do cooler.\n\n'
                      'Mantenha o resfriamento existente. A autorização para abrir COM, gravar firmware '
                      'ou atuar fisicamente deverá ser concedida em uma etapa futura supervisionada.')
        text.setWordWrap(True)
        layout.addWidget(text)
        self.understood = QCheckBox('Compreendo que a conclusão não libera hardware')
        page.registerField('limits*', self.understood)
        layout.addWidget(self.understood)
        self.addPage(page)
        review = QWizardPage()
        review.setTitle('2. Ensaio automático sem hardware')
        rl = QVBoxLayout(review)
        self.run = QPushButton('Executar ensaio em memória')
        rl.addWidget(self.run)
        self.result_label = QLabel('Pendente: identidade, ACK, reconexão, reset, watchdog e quadros inválidos.')
        self.result_label.setWordWrap(True)
        self.result_label.setAccessibleName('Resultado do ensaio de comunicação simulado')
        rl.addWidget(self.result_label)
        # Mandatory field is changed only after verified checks, never by clicking Next.
        self.verified = QCheckBox('Ensaio concluído em memória · estado físico desconhecido')
        self.verified.setEnabled(False)
        review.registerField('rehearsal*', self.verified)
        rl.addWidget(self.verified)
        self.addPage(review)
        final = QWizardPage()
        final.setTitle('3. Preparação concluída · hardware bloqueado')
        fl = QVBoxLayout(final)
        checklist = QLabel('PENDENTE DE COMISSIONAMENTO FÍSICO\n\n'
                           '• Confirmar modelo da placa, MCU e firmware efetivamente instalado.\n'
                           '• Confirmar pinos, polaridade do relé e comportamento elétrico no boot/reset.\n'
                           '• Definir e aceitar watchdog, limites e estado seguro com supervisão.\n'
                           '• Validar alimentação, isolamento, DTR/RTS e propriedade exclusiva da porta.\n'
                           '• Obter autorização separada e verificar resposta física do cooler.\n\n'
                           'Nenhum desses itens foi confirmado pelo ensaio. ACK confirma aceitação lógica, '
                           'não movimento do ventilador. Manual local: docs/COMMISSIONING.md.')
        checklist.setWordWrap(True)
        fl.addWidget(checklist)
        self.addPage(final)
        for identifier in self.pageIds():
            self.page(identifier).setSubTitle('SIMULATION MODE · Ensaio em memória · Portas reais bloqueadas')
        self.run.clicked.connect(self.rehearse)

    def rehearse(self):
        self.verified.setChecked(False)
        try:
            results = rehearse()
        except Exception:
            self.result_label.setText('Falha no ensaio de software. Hardware permanece bloqueado. '
                                'Execute os testes de protocolo e consulte docs/COMMISSIONING.md.')
            return
        self.result_label.setText(f'{len(results)} verificações de software passaram. '
                            'Identidade e confirmações são do emulador; nenhum equipamento foi acessado.')
        self.verified.setChecked(True)
