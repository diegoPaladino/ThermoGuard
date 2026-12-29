# ThermoGuard 03.1 — Telemetria real, somente leitura

Registro da interface 03.1, preservada para regressão. O ponto de entrada principal
03.2 usa MCT e início automático: consulte [AUTONOMOUS.md](AUTONOMOUS.md).

## Preparar e iniciar

Na raiz do projeto, use Python 3.11 e o ambiente em que PyQt5 está instalado:

```powershell
python -B main.py
```

O programa inicia em **Telemetria simulada** e não consulta WMI nesse modo.
Para um ambiente novo no Windows, instale as dependências localmente:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-telemetry.txt
.\.venv\Scripts\python.exe -B main.py
```

`requirements.txt` basta para a simulação. `requirements-telemetry.txt` acrescenta
pywin32 no Windows. As versões fixadas correspondem às dependências verificadas;
não é necessário alterar pacotes globais já usados por outros programas.

O OpenHardwareMonitor precisa estar instalado, aberto pelo operador e expondo o
namespace local `root\OpenHardwareMonitor`. ThermoGuard não instala nem inicia o
OHM, não inicia serviços e não altera permissões. O adaptador não usa WMI remoto.

## Escolher o modo e o sensor

1. Em **Fonte de telemetria**, escolha **Telemetria real OHM/WMI — atuação simulada**.
   O indicador permanente passa a identificar telemetria real e atuação simulada.
2. Aguarde o inventário. Somente sensores `Temperature` cujo `Parent` corresponde
   exatamente a hardware do tipo `CPU` são oferecidos. O campo mostra o nome da CPU,
   o nome do sensor e seu identificador OHM. Não há média ou escolha automática,
   mesmo quando existe um único sensor.
3. Escolha explicitamente um sensor. Uma nova consulta alimenta o motor térmico;
   amostras da seleção anterior são descartadas. Alteração observada no nome,
   hardware pai ou identificação exige nova seleção. Identificadores OHM não
   constituem uma identidade física imutável entre sessões.
4. Observe perto dos controles a temperatura real, a validade de recepção e a
   demanda ON/OFF. O estado detalhado mostra também a contagem, a conexão em
   memória, os bytes transmitidos e o estado físico **DESCONHECIDO**.
5. Os controles de temperatura sintética ficam desabilitados no modo real. A
   desconexão/reconexão continua simulando somente o transporte em memória.
6. Volte para **Telemetria simulada** para restaurar os controles anteriores. Essa
   troca cancela a validade da amostra e da contagem anteriores. Uma chamada WMI
   já iniciada pode terminar depois, mas seu resultado é descartado.

## Falhas, frescor e recuperação

| Mensagem/condição | Comportamento e recuperação |
|---|---|
| Namespace indisponível | OHM pode estar ausente, fechado ou não registrado. Confira sua execução; nenhuma dessas causas é inferida como certeza. |
| Classes indisponíveis | O provedor não oferece as classes esperadas. Confira a configuração/versão do OHM. |
| Permissão negada | Leitura não realizada. O programa não muda permissões nem solicita elevação automática. |
| Nenhum sensor de CPU | Aguarda um inventário compatível; não substitui por GPU/placa-mãe. |
| Leitura inválida | Valores ausentes, não numéricos, não finitos ou fora de 0–150 °C não autorizam OFF. |
| Sensor desapareceu | A amostra é invalidada; escolha um sensor oferecido pelo novo inventário. |
| Recepção expirada | Após mais de 5 s desde o início da consulta da amostra, demanda conservadora ON e contagem cancelada. |

Cada consulta concluída é seguida por pelo menos 1 s. Falhas usam espera de
1, 2, 4, 8, 16 e até 30 s. Mudanças rápidas de modo/sensor não ultrapassam o orçamento
do worker. Uma única consulta fica em andamento; não existe fila de pedidos ou
worker substituto. Recuperação retoma o sensor explicitamente escolhido quando a
identidade observada continua a mesma; a contagem é reavaliada.

A idade exibida inclui a latência da consulta, não apenas o tempo desde seu retorno.
OHM não fornece timestamp físico de medição: uma consulta recente não prova que
um valor interno congelado foi atualizado. A implementação histórica do OHM também
pode representar uma leitura interna ausente como zero; o cliente não consegue
distinguir esse caso de um zero publicado. Não há garantia de validade física.

## Diagnóstico e encerramento

Falhas de leitura geram automaticamente um arquivo consolidado por sessão em
`local/diagnostics/telemetry_*.json`, ignorado pelo Git. Contém códigos sanitizados,
contagens, duração da consulta, etapa e condição observada. Não inclui mensagens
COM brutas, nomes/identificadores de sensores, hostname ou credenciais. Falhas de
gravação aparecem na GUI. O arquivo acompanha recuperações e encerramento quando
o worker consegue terminar. Não há abertura automática de Explorer por erro de sensor.
Arquivos de sessões anteriores são preservados; o histórico em disco não tem
retenção automática. O operador pode revisá-lo localmente antes de compartilhar.

Feche a janela para parar o temporizador e os transportes em memória, invalidar
resultados pendentes e solicitar a parada do worker. A GUI não espera a chamada COM.
Chamadas WMI/RPC podem permanecer bloqueadas: não existe cancelamento forçado nem
prazo estrito para a consulta, limpeza COM ou saída do processo. O worker é daemon;
se o processo sair durante uma chamada, a limpeza e a última atualização do
diagnóstico podem ficar incompletas. Nenhum novo worker é criado para contornar isso.

## Validar

```powershell
python -B -m unittest discover -s tests -v
python -B -m tools.smoke_simulation
python -B -m tools.smoke_telemetry
```

Esses comandos usam somente fakes para telemetria. O primeiro preserva os 85 testes
anteriores e acrescenta 23 casos de telemetria. Os dois smokes constroem somente
a nova GUI; nenhum importa o aplicativo legado. Para inventário real separado:

```powershell
python -B -m tools.check_telemetry --timeout 10
```

Esse comando faz uma consulta real, lista os sensores e não escolhe nenhum.
O timeout limita a espera do comando, sem prometer cancelamento da chamada WMI.
O código de saída é 0 com inventário de CPU disponível, ou 2 sem inventário/timeout.
Não inicie stress de CPU, abra portas COM, grave firmware ou teste ventiladores.
ON/OFF e transmissão em memória continuam sem confirmar ação física.
