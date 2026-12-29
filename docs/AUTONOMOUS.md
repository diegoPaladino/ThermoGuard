# ThermoGuard 03.2 — Início automático e painel

## Iniciar

Na raiz do projeto, com Python 3.11 e dependências disponíveis:

```powershell
python -B main.py
```

Em um ambiente local novo no Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-autonomous.txt
.\.venv\Scripts\python.exe -B main.py
```

O padrão é telemetria real automática e **atuação simulada**. O programa não abre
portas COM e não altera o resfriamento existente. Para iniciar somente com fakes:

```powershell
python -B main.py --simulate
```

## Aquisição sem seleção manual

O worker identifica a quantidade de núcleos físicos pelo Windows e os sensores de
núcleo da mesma CPU no OHM. O MCT é a máxima entre todos os núcleos esperados com
leituras válidas, sem média. Sensores Package, GPU e placa-mãe não são combinados.
Núcleo ausente, inválido, duplicado, número não reconhecido ou topologia ambígua
impedem uma amostra completa e mantêm a demanda conservadora ON. Não se aprende
uma quantidade menor de núcleos a partir de um inventário inicialmente incompleto.

Esta versão aceita uma CPU física, com nomes OHM `CPU Core #1`/`Core #1` e sequência
de núcleos de 1 até `NumberOfCores`. Outras convenções e múltiplos soquetes ficam
explicitamente indisponíveis. A exigência de cobertura completa é conservadora.
Frescor mede a idade desde o começo da consulta, com limite de 5 s, e não o instante
físico da medição: OHM não informa esse timestamp e pode publicar zero para uma
leitura interna ausente. Consulte o diagnóstico para detalhes.

## OHM e descoberta USB

Na primeira execução, mantenha o OHM já aberto. O programa consulta seu processo
e verifica o caminho com WMI ou direitos limitados de leitura. Registra localmente
o caminho absoluto e SHA-256 do executável MZ com nome esperado. Isso é uma
verificação de caminho/integridade, sem atestar o editor por assinatura digital.

Nas execuções seguintes, reutiliza a instância existente. Se não houver instância,
pode iniciar somente o executável registrado com o mesmo hash, por chamada direta,
sem shell, credenciais, elevação automática ou contorno de UAC. A prontidão depende
de uma nova consulta WMI; iniciar um processo não significa telemetria pronta.

O início usa um lock do projeto e registro de intenção antes da execução. Um PID
vivo, inacessível ou uma tentativa anterior de resultado incerto bloqueiam duplicação.
São permitidas no máximo duas tentativas registradas, com intervalo mínimo de 30 s.
Histórico inválido/incerto exige revisão local do diagnóstico; o programa não apaga
esse histórico para tentar novamente. Iniciar o OHM manualmente permite sua
detecção na consulta seguinte, desde que caminho/hash correspondam. Caminho ausente,
mudança de hash e UAC necessário aparecem como falhas recuperáveis, sem bypass.

A descoberta USB consulta somente metadados, sem abrir portas. Um VID/PID configurado
com correspondência única identifica apenas um candidato não comissionado. Sem
identidade definida, dispositivos observados permanecem candidatos desconhecidos.
VID/PID não prova MCU, firmware, protocolo ou autorização de atuação. O transporte
automático de demanda e sua reconexão continuam exclusivamente em memória.

## As três abas

- **Painel:** temperatura máxima, demanda, estado físico desconhecido, recepção e
  conexão resumidas. O gráfico conserva até 600 pontos, um por segundo; lacunas
  indicam ausência de leitura válida. Não mostra limiares como medições. A contagem
  OFF aparece somente enquanto está ativa. Não há log ou contadores técnicos no painel.
- **Configurações:** fonte real/simulada, limiares, atraso, início OHM, descoberta USB
  e preferência da bandeja. Altere os campos e use **Aplicar e salvar**. A política
  ativa permanece separada de alterações pendentes. OFF precisa ser menor que ON.
  Restaurar padrões muda os campos; somente Aplicar efetiva a mudança. Os controles
  sintéticos permitem testar temperatura, ausência/expiração e desconexão em memória.
- **Diagnóstico:** sensores/núcleos, WMI, aquisição, descoberta USB, ciclo serial,
  transmissão, ACK não verificado e eventos limitados a 128 mudanças. Falhas geram
  um JSON sanitizado por sessão em `local/diagnostics`, separado dos detalhes locais.

Atalhos: **Alt+1/2/3** para abas, **F1** para ajuda local, **Ctrl+Q** para encerrar.
Os controles usam navegação padrão do Qt; estados têm texto e não dependem de cores.
As páginas rolam em janelas pequenas. Avaliação humana e matriz completa de DPI e
leitores de tela continuam pendentes.

## Preferências, bandeja e Windows

`local/settings.json` contém somente preferências validadas e o registro do executável.
Não contém sessão serial, última temperatura, conexão pronta ou autorização física.
Arquivo inválido é preservado em backup e os padrões são usados. Arquivos de histórico
e diagnóstico são privados/ignorados, sem limpeza automática; não os publique sem revisão.
O mecanismo é local, sem criptografia ou garantia de consistência entre vários
editores simultâneos. Há substituição atômica; não há garantia contra toda perda de energia.

O ícone da bandeja oferece Mostrar painel e Encerrar quando o sistema o suporta.
Fechar normalmente encerra. A opção **Ao fechar, manter monitor na bandeja** deve
ser aplicada explicitamente para mudar esse comportamento. **Ctrl+Q/Encerrar** sempre
solicita a parada. Nenhum desses fluxos controla fisicamente ventiladores.

Para preparar um arquivo local de início com Windows:

```powershell
python -B main.py --prepare-startup
```

Isso gera `local/startup/ThermoGuard.cmd`, usando o Python atual e `--tray`.
Não instala tarefa, serviço, chave Run ou atalho no Startup. A ativação no Windows
continua uma decisão separada; o arquivo preparado pode ser revisado localmente.
O caminho de implantação validado nesta execução usa caracteres ASCII.

## Limites de latência e encerramento

Todas as consultas WMI, descoberta nativa e partida OHM ficam no worker. Não há fila
de tarefas, consultas sobrepostas ou workers substitutos. O intervalo após consulta
é de pelo menos 1 s, com backoff de falhas até 30 s. Chamadas COM podem bloquear;
fechar a GUI invalida os resultados e solicita parada sem aguardar a chamada.
Limpeza COM e diagnóstico terminal só completam quando ela retorna. O worker daemon
pode ser interrompido na saída; não há prazo rígido de consulta ou encerramento.
O programa nunca termina o OHM ou a aplicação antiga para recuperar telemetria.

## Testar

```powershell
python -B -m unittest discover -s tests -v
python -B -m tools.smoke_autonomous
```

O primeiro preserva 108 testes e acrescenta 29 (137 no total), somente com injeções.
O smoke usa fakes e mede heartbeat/CPU/memória por uma janela curta de GUI comum,
sem stress de CPU. Smokes antigos continuam disponíveis para as interfaces anteriores.
Consultas reais separadas exigem `--real` no smoke e devem preservar o resfriamento.
Não grave firmware, abra portas reais ou use o adaptador preparado para atuar:
comissionamento de hardware permanece pendente e a abertura nativa está bloqueada.
