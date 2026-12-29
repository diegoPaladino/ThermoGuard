# ThermoGuard 03.2 — Manual de simulação

Na interface em abas, os controles de cenário ficam em Configurações.
O início real automático está documentado em [AUTONOMOUS.md](AUTONOMOUS.md).

## Iniciar

Abra o PowerShell na raiz deste repositório. Com Python 3.11 e PyQt5 instalados:

```powershell
python -B main.py --simulate
```

Se PyQt5 estiver ausente, crie um ambiente local e instale a dependência:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B main.py --simulate
```

A janela mostra permanentemente **SIMULATION MODE · ATUAÇÃO SIMULADA**;
o Painel identifica **TELEMETRIA SIMULADA**.
No modo inicial de telemetria simulada, nenhum dispositivo é consultado ou controlado.
A temperatura automática varia com
uma onda sintética entre 35 e 85 °C. Essa onda não representa um modelo físico.

## Explorar os cenários

1. Edite a temperatura manual entre 0 e 150 °C. A variação automática é desativada;
   marque novamente a opção para retomá-la. O campo manual conserva seu valor
   enquanto a variação automática está ativa; a leitura recebida aparece no estado.
2. Os valores ativos iniciais são ON a partir de 70 °C, limiar OFF de 50 °C e
   60 segundos contínuos abaixo desse limiar. Altere os campos e clique em
   **Aplicar configuração**. OFF deve ser menor que ON; configurações rejeitadas
   preservam a política ativa, exibida separadamente dos campos editáveis.
3. Use 40 °C para iniciar a contagem. Para uma exploração rápida, configure o
   atraso para 3 segundos. A demanda permanece ON até completar a contagem;
   depois passa a OFF. Entre os limiares, conserva a demanda anterior. No limiar
   ON ou acima, volta para ON. Mudar a configuração reinicia a avaliação.
4. Escolha telemetria **Ausente** ou **Expirada** para forçar demanda conservadora
   ON e cancelar a contagem. Expirada injeta uma amostra congelada com idade
   superior aos 5 segundos permitidos. Restaurar **Atualizada** reinicia a contagem
   se a temperatura estiver baixa.
5. Clique em **Desconectar simulação**. A transmissão atual é invalidada e a
   conexão entra em recuperação. Clique em **Reconectar simulação**; aguarde o
   backoff exibido, limitado a 30 segundos. A nova sessão reavalia a demanda atual.
6. Consulte os eventos recentes para acompanhar as mudanças. O registro é limitado
   a 128 entradas, usa códigos técnicos e não é salvo em disco.
7. Feche a janela para encerrar o temporizador e fechar os transportes em memória.

## Interpretar o estado

| Campo | Significado |
|---|---|
| Temperatura recebida | Amostra sintética; pode estar ausente ou expirada. |
| Estado desejado | Decisão ON/OFF do motor térmico isolado. |
| Transmissão atual em memória | Bytes aceitos pelo adaptador falso para a demanda e sessão atuais. |
| Estado físico | Sempre DESCONHECIDO; não há hardware nem confirmação ACK. |

ON conservador é uma política de demanda de software. Não comprova resfriamento
nem segurança física. Nenhum botão abre portas seriais, grava firmware, inicia o
aplicativo antigo ou aciona ventiladores. Fechar a simulação não envia comandos
a dispositivos. As configurações voltam aos padrões na próxima execução.

## Testar e recuperar

```powershell
python -B -m unittest discover -s tests -v
python -B -m tools.smoke_simulation
```

O teste da GUI é separado e usa somente a nova janela simulada. Para verificar a
janela nativa com encerramento automático, use `python -B -m tools.smoke_simulation --desktop`.
O backend offscreen pode não renderizar fontes em alguns ambientes Windows restritos;
isso exige verificação nativa, e não comprova um defeito da janela interativa.

Uma configuração inválida mostra uma mensagem local; corrija OFF para ficar abaixo
de ON e aplique novamente. Uma desconexão simulada se recupera pelo botão de
reconexão e pelo backoff. Se o Python não encontrar PyQt5, use o ambiente virtual
documentado acima. Não altere pacotes globais para corrigir dependências de outros
programas. Para parar a aplicação, feche a janela normalmente.

O modo opcional de telemetria real está documentado em [TELEMETRY.md](TELEMETRY.md).
A atuação continua sempre simulada. Sem persistência de configurações, gráfico,
modelo térmico físico ou instalador.
Não há validação de desempenho térmico, firmware, portas reais ou acessibilidade
em todas as escalas de tela. Aceitação humana da interface permanece pendente.
