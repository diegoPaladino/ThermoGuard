# Preparação de comissionamento — ThermoGuard 03.3

**SIMULATION MODE · atuação simulada · portas reais bloqueadas.**
O firmware candidato não controla GPIO ou relé. Placa, polaridade e parâmetros
físicos de segurança continuam NÃO COMISSIONADOS. Preserve o resfriamento existente.

## Iniciar e ensaiar

Na raiz do projeto, com Python 3.11 e as dependências existentes:

```powershell
python -B main.py
```

O início normal mantém MCT/OHM automático, somente leitura. Para usar exclusivamente
temperaturas simuladas, sem aquisição nativa:

```powershell
python -B main.py --simulate
```

Em **Configurações**, grupo **Avançado**, escolha **Preparar comissionamento · ensaio
sem hardware**. O assistente tem três etapas:

1. Leia o limite e marque que compreende que a conclusão não libera hardware.
2. Execute o ensaio em memória. Avançar só fica disponível após dez verificações
   de software passarem. Uma falha mantém a etapa incompleta e permite nova tentativa.
3. Confira os itens ainda pendentes e conclua a preparação. Nenhum dado de aceitação
   física ou prontidão é salvo. Pode cancelar a qualquer momento e repetir depois.

Use Tab/Shift+Tab, Espaço e os botões para navegar. O monitor continua atualizando
durante o assistente. Alt+1/2/3 acessa as abas do monitor; F1 abre a ajuda e Ctrl+Q
encerra o monitor. O assistente nunca abre COM, grava firmware ou aciona o cooler.

Em **Diagnóstico**, as linhas TG1 mostram o desejado, emitido em memória e ACK lógico
do emulador. O estado físico continua **DESCONHECIDO**, inclusive após ACK. O estado
`ready` significa somente sessão de protocolo em memória reconciliada. Não significa
equipamento identificado, comissionado ou fisicamente pronto. O diagnóstico anterior
de serial em memória permanece sem ACK verificado. Os históricos são limitados.

## Falhas e recuperação

Desconectar o transporte em memória nas Configurações também invalida a confirmação
TG1. Reconectar inicia nova identificação e envia a demanda atual. No ensaio, resets,
ACK perdido, watchdog e mensagens inválidas são introduzidos com relógio controlado.
Nenhuma dessas verificações acessa equipamento. Se o ensaio falhar, consulte os testes
e a documentação; a falha de software não libera uma alternativa de acesso físico.

```powershell
python -B -m unittest discover -s tests -v
python -B -m thermoguard_protocol.scenarios
python -B -m tools.smoke_commissioning
python -B -m tools.smoke_autonomous
```

Os smokes usam Qt e fontes injetadas, com fechamento automático. Para observar o
assistente em janela nativa durante o teste, acrescente `--desktop` a
`tools.smoke_commissioning`. Isso continua sendo um teste de software em memória.

## Antes de qualquer autorização física futura

Confirmar placa/MCU e firmware instalado, alimentação e isolamento, pinos/polaridade,
estado no boot/reset, DTR/RTS, exclusividade da porta, limites/watchdog e estado seguro.
Depois será necessária autorização separada e observação física supervisionada.
O candidato é fonte não compilada para uma placa específica e não está pronto para
uso como controlador de resfriamento. Não execute flash ou abra uma porta neste ciclo.
Nenhuma caixa marcada no assistente substitui essa confirmação ou autorização.

O contrato técnico e as limitações de temporização estão em [PROTOCOL.md](PROTOCOL.md).
As instruções MCT/OHM, persistência e bandeja continuam em [AUTONOMOUS.md](AUTONOMOUS.md).
