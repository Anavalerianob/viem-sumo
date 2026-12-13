============================================================
ViEm - Guia de Simulação SUMO
============================================================

CONTEÚDO DESTE PACOTE
---------------------
cruzamento.nod.xml    Nós (vértices) da rede
cruzamento.edg.xml    Arestas (vias) da rede
cruzamento.con.xml    Conexões de conversão no cruzamento
cruzamento.tll.xml    Programa semafórico de tempo fixo (2 estágios)
gerar_rede.py         Gerador da rede a partir dos quatro XML acima
gerar_rotas.py        Gerador de rotas (tráfego de fundo + viatura)
viem_traci.py         Script TraCI principal (FSM do ViEm_Servidor)
viem_traci_erros.py   O mesmo, com os dois modos de falha da detecção
rodar.sh              Executa as bateladas de ponta a ponta
varredura_ciclo.py    Varredura dos 72 instantes de chegada
varredura_erros.py    Varredura dos dois modos de falha
analisar_resultados.py  Análise da batelada de referência
analisar_ciclo.py     Análise da varredura do ciclo
analisar_erros.py     Composição do ganho líquido por fator K
figura_ciclo.py       Gráfico do ganho por instante de chegada
viem.sumocfg          Configuração para abrir no sumo-gui (opcional)
README.txt            Este arquivo

resultados/           Saída da batelada de referência
resultados_ciclo/     Saída da varredura do ciclo e o gráfico
resultados_erros/     Saída dos modos de falha e o ganho líquido


============================================================
ONDE CADA NÚMERO DO TCC É GERADO
============================================================

Tabela de resultados da simulação (3 volumes x 2 modos, n = 10)
  ./rodar.sh                      -> resultados/resultados.csv
  python3 analisar_resultados.py

Tabela da varredura do ciclo e o gráfico de ganho por instante
  ./rodar.sh ciclo                -> resultados_ciclo/varredura.csv
  python3 analisar_ciclo.py          resultados_ciclo/ganho_por_chegada.csv
  python3 figura_ciclo.py            resultados_ciclo/ganho_chegada.pdf

Tabela do ganho líquido por fator K
  python3 varredura_erros.py 2    -> resultados_erros/varredura_erros.csv
  python3 analisar_erros.py          resultados_erros/ganho_liquido.csv

As estatísticas de dispersão da varredura (desvio, mediana, percentil 90
e máximo) são calculadas sobre os 720 pares A-B de cada volume, e não
sobre as 72 médias por instante de chegada.

O ganho líquido precisa de acerto_por_k.csv e passagem.csv, que vêm do
repositório viem-sim.


============================================================
PASSO 1: INSTALAR O SUMO
============================================================

--- Windows ---
1. Baixar o instalador em: https://eclipse.dev/sumo/
   (Link direto: https://sumo.dlr.de/releases/)
   Os CSV deste repositório foram gerados com o SUMO 1.29. Use essa
   versão se quiser reproduzir os números do TCC célula a célula.
   Versões diferentes mudam alguns valores na primeira casa decimal,
   porque o modelo de perseguição e o escoamento da fila mudam entre
   releases. As médias por cenário variam pouco, mas as execuções
   individuais não batem.
2. Executar o instalador. Marcar a opção "Add SUMO to PATH".
3. Após a instalação, abrir um terminal (cmd ou PowerShell) e testar:
     sumo --version
     netconvert --version
4. Se não reconhecer o comando, adicionar manualmente ao PATH:
     - Painel de Controle > Sistema > Configurações avançadas > Variáveis de Ambiente
     - Na variável PATH, adicionar: C:\Program Files (x86)\Eclipse\Sumo\bin
5. Definir a variável SUMO_HOME:
     - Nova variável de sistema: SUMO_HOME = C:\Program Files (x86)\Eclipse\Sumo

--- Linux (Ubuntu/Debian) ---
  sudo add-apt-repository ppa:sumo/stable
  sudo apt update
  sudo apt install sumo sumo-tools sumo-gui

  Definir SUMO_HOME (adicionar ao ~/.bashrc):
  export SUMO_HOME=/usr/share/sumo

--- macOS (Homebrew) ---
  brew install sumo

  Definir SUMO_HOME (adicionar ao ~/.zshrc):
  export SUMO_HOME=$(brew --prefix sumo)/share/sumo

--- Verificar a instalação ---
  sumo --version
  python3 -c "import sys; sys.path.append('$SUMO_HOME/tools'); import traci; print('TraCI OK')"


============================================================
PASSO 2: GERAR A REDE
============================================================

Abrir um terminal NA PASTA deste pacote e executar:

  netconvert \
    --node-files cruzamento.nod.xml \
    --edge-files cruzamento.edg.xml \
    --connection-files cruzamento.con.xml \
    --tllogic-files cruzamento.tll.xml \
    --output-file cruzamento.net.xml

No Windows (uma linha só):
  netconvert --node-files cruzamento.nod.xml --edge-files cruzamento.edg.xml --connection-files cruzamento.con.xml --tllogic-files cruzamento.tll.xml --output-file cruzamento.net.xml

Isso gera o arquivo cruzamento.net.xml. Só precisa fazer isso uma vez.


============================================================
PASSO 3: TESTAR COM A INTERFACE GRÁFICA (OPCIONAL)
============================================================

Para visualizar o cruzamento antes de rodar a simulação completa:

1. Gerar um arquivo de rotas de teste:
   python3 gerar_rotas.py --volume leve --seed 42 --output rotas.rou.xml

2. Abrir no sumo-gui:
   sumo-gui -c viem.sumocfg

3. Clicar no botão Play (triângulo verde) para iniciar.
   A viatura (vermelha) aparece em t=300s.


============================================================
PASSO 4: EXECUTAR A SIMULAÇÃO
============================================================

--- Execução única (para testar) ---

Modo A (sem preempção, ciclo normal):
  python3 viem_traci.py --modo A --volume leve --seed 42

Modo B (com preempção ViEm):
  python3 viem_traci.py --modo B --volume leve --seed 42

Com interface gráfica (para ver o que está acontecendo):
  python3 viem_traci.py --modo B --volume leve --seed 42 --gui


--- Batelada completa (para a monografia) ---

A batelada executa todas as combinações:
  - 2 modos (A e B)
  - 3 volumes (leve, congestionado e saturado)
  - 10 seeds (1 a 10)
  = 60 execuções no total

Comando:
  python3 viem_traci.py --batelada

Com seeds personalizados:
  python3 viem_traci.py --batelada --seeds 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15

Os resultados são salvos em resultados/resultados.csv.

TEMPO ESTIMADO: cada execução leva ~10-30 segundos.
Batelada completa (60 execuções): ~15-30 minutos.


============================================================
PASSO 5: ANALISAR OS RESULTADOS
============================================================

Após a batelada:
  python3 analisar_resultados.py

Isso imprime:
  - Média e desvio padrão do tempo de travessia por (modo, volume)
  - Redução percentual (Modo B vs Modo A)
  - Fila média de veículos parados
  - Duração da preempção
  - Tabela LaTeX pronta para colar na monografia

O CSV pode ser aberto no Excel/LibreOffice para análise adicional.


============================================================
O QUE CADA MÉTRICA SIGNIFICA
============================================================

1. Tempo de travessia da viatura (H1)
   Intervalo entre a entrada da viatura na simulação e sua saída.
   É a métrica principal para responder H1.
   Espera-se: Modo B < Modo A (a viatura passa mais rápido com preempção).

2. Fila média
   Número médio de veículos parados no cruzamento, amostrado a cada 60s.
   Serve para avaliar o impacto no tráfego de fundo.
   Espera-se: Modo B ligeiramente maior que A no curto prazo
   (a preempção interrompe o ciclo), mas retorna ao normal.

3. Duração da preempção
   Quanto tempo o semáforo ficou fora do ciclo normal.
   Só se aplica ao Modo B.


============================================================
O QUE REPORTAR NA MONOGRAFIA (Seção 5.2.4)
============================================================

1. Número de repetições e seeds usados (ex: 10 seeds, de 1 a 10)
2. Volumes de tráfego testados (leve, congestionado e saturado)
3. Tempo de travessia: média ± desvio padrão, por modo e volume
4. Redução percentual do Modo B em relação ao Modo A
5. Fila média e duração da preempção
6. Nota: os ganhos são válidos sob as premissas do modelo (tráfego
   sintético, cruzamento isolado, sem perda de pacotes). Os resultados
   indicam o comportamento esperado da arquitetura, não o desempenho
   em campo.

Para a discussão (Seção 5.2.5):
- Comparar com Bairi et al. (2025) e Ajayi et al. (2020) quando
  disponíveis na seção de trabalhos relacionados.
- Discutir limitações do modelo de simulação vs campo real.


============================================================
PARÂMETROS DA SIMULAÇÃO
============================================================

Cruzamento:
  - 2 vias, 2 faixas por sentido
  - Velocidade: 50 km/h (13.89 m/s)
  - Vias: 500m de comprimento em cada direção

Semáforo (tempo fixo, 2 estágios):
  - Verde: 30s por fase
  - Amarelo: 4s (MBST: 3-5s)
  - Vermelho geral: 2s (MBST: 1-3s)
  - Ciclo total: 72s

ViEm_Servidor (FSM):
  - Zona de detecção: 400m do centro
  - Entreverde: 6s (4s amarelo + 2s vermelho)
  - Intervalo mínimo entre preempções: 72s (um ciclo)
  - Preempção máxima: 60s (fail-safe)
  - Bloqueio anti-re-disparo: 30s

Viatura:
  - maxSpeed do vType: 60 km/h (16.67 m/s), mas as vias são de 50 km/h
    (13.89 m/s), então ela percorre a rota de 1.000 m a 50 km/h; o fluxo
    livre da rota é de 72 s, que é o piso do tempo de travessia
  - Entra pela via Sul (S_C), sai pela via Norte (C_N)
  - Inserida em t=300s (5 min, após o tráfego estabilizar)

Tráfego de fundo:
  - Leve: ~576 veíc/h total (180 por sentido NS, 108 por sentido EW)
  - Congestionado: ~1800 veíc/h total (540 por sentido NS, 360 por sentido EW)
  - Saturado: ~1305 veíc/h por sentido nas quatro aproximações, o que dá
    v/c de 0,87 para a capacidade de 1500 veíc/h por aproximação
  - Distribuição nos dois primeiros: ~60% nas vias NS, ~40% nas vias EW

Simulação:
  - Duração: 900s (15 minutos)
  - Passo: 1s
  - Sem teleporte (time-to-teleport = -1)


============================================================
ESTRUTURA DE DIRETÓRIOS APÓS A BATELADA
============================================================

sumo_viem/
  cruzamento.nod.xml
  cruzamento.edg.xml
  cruzamento.con.xml
  cruzamento.tll.xml
  cruzamento.net.xml          (gerado pelo netconvert)
  gerar_rotas.py
  viem_traci.py
  analisar_resultados.py
  viem.sumocfg
  README.txt
  resultados/
    rotas_leve_s1.rou.xml     (gerado automaticamente)
    rotas_leve_s2.rou.xml
    ...
    rotas_congestionado_s1.rou.xml
    ...
    resultados.csv            (CSV com todas as métricas)


============================================================
PROBLEMAS COMUNS
============================================================

"SUMO_HOME não definida"
  -> Definir a variável conforme o Passo 1.

"netconvert: command not found"
  -> Adicionar o diretório bin do SUMO ao PATH.

"Error: no vehicles loaded"
  -> Gerar as rotas primeiro (Passo 2 ou deixar o viem_traci.py gerar).

"TraCI: connection refused"
  -> Verificar se o SUMO está instalado e no PATH.
  -> No Windows, pode ser necessário usar "sumo.exe" em vez de "sumo".

Viatura não aparece
  -> Verificar o parâmetro --ev-time (padrão: 300s = 5 min).
  -> Na GUI, avançar até t=300s.

Números estranhos no tempo de travessia
  -> Verificar se a viatura está sendo inserida corretamente.
  -> Rodar com --gui para visualizar.


============================================================
CORREÇÃO DO CENTRO DO CRUZAMENTO (nov/2026)
============================================================

O netconvert desloca a rede para coordenadas positivas (netOffset
500,500). A primeira versão do viem_traci.py media a distância da
viatura até (0,0) e, com isso, nunca detectava a viatura: no Modo B a
preempção durava 0 s e a travessia era igual à do Modo A.

Agora o centro vem de traci.junction.getPosition("C"), tanto na
detecção quanto na verificação de passagem. A versão sem a correção
ficou em viem_traci_zip_original.py só para registro.


============================================================
VARREDURA DO CICLO (capítulo 5, seção de resultados ao longo do ciclo)
============================================================

A batelada de referência insere a viatura sempre em t=300 s. A
varredura repete tudo para 72 instantes de inserção (300 a 371 s, um
ciclo inteiro), 10 seeds, 3 volumes e 2 modos = 4.320 execuções.

  ./rodar.sh ciclo                  (ou PROCESSOS=4 ./rodar.sh ciclo)

ou, passo a passo:

  python3 varredura_ciclo.py 2       (2 = número de processos)
  python3 analisar_ciclo.py
  python3 figura_ciclo.py

Para rodar tudo de uma vez (batelada de referência, varredura e
figura): ./rodar.sh

Com libsumo leva uns 15 minutos em 2 núcleos. Sem libsumo usa o traci
normal e fica bem mais lento.

O atraso de fundo usado no texto é o timeLoss do tripinfo (tempo
perdido em relação ao fluxo livre), salvo na coluna
timeloss_medio_fundo. A coluna atraso_medio_fundo continua sendo o
waitingTime (tempo parado).


GANHO LÍQUIDO COM OS ERROS DE DETECÇÃO (seção 5.2.7 da monografia)

A varredura do ciclo supõe detecção perfeita. Para estimar quanto do
ganho sobra quando a detecção erra, dois modos de falha foram
acrescentados em viem_traci_erros.py:

  D  a camada de detecção entrega a aproximação conflitante
     (erro de argmax de RSSI); a preempção abre a fase errada
  E  a regra de passagem declara a travessia com a viatura ainda
     a 200 m do centro; a preempção termina cedo demais

O CSV traz a coluna n_preempcoes, que conta quantas preempções cada
execução abriu. Ela existe por causa de um erro que passou despercebido
na primeira rodada: o controlador não tinha o intervalo mínimo de 72 s,
só o bloqueio de 30 s por viatura, então depois de um encerramento
prematuro a viatura parada na fila reabria a preempção. Nenhuma métrica
contava preempções, então isso não aparecia em lugar nenhum. Todas as
2.160 execuções do modo E abriram entre 9 e 27 preempções.

Depois da correção, cada execução abre uma ou duas preempções, nunca
mais que isso. Na rodada publicada aqui, o modo D deu 2.084 execuções
com uma e 76 com duas, e o modo E deu 1.184 com uma e 976 com duas. A
segunda preempção é o comportamento previsto: a viatura não foi
atendida, continua na zona de alcance e, cumpridos os 72 s de ciclo
normal, o pedido dela é aceito de novo. Se aparecer execução com três
ou mais, aí sim tem outra causa.

  python3 varredura_erros.py 2      (2 = número de processos)
  python3 analisar_erros.py

varredura_erros.py roda os dois modos sobre a mesma grade da
varredura do ciclo (72 instantes x 10 seeds x 3 volumes = 2.160
execuções por modo). Os modos A e B vêm da varredura anterior, em
resultados_ciclo/varredura.csv, e não são reexecutados.

analisar_erros.py compõe os quatro resultados na mistura

  E[t] = p_dir * t_D + (1 - p_dir) * [ p_prem * t_E + (1 - p_prem) * t_B ]

com p_dir e p_prem lidos de acerto_por_k.csv e passagem.csv (do
repositório viem-sim), e grava resultados_erros/ganho_liquido.csv.

Observação sobre as células não concluídas: na primeira rodada, 45 das
720 execuções do modo E no volume saturado não terminavam dentro dos
900 s, e foram reexecutadas à mão com a janela estendida para 2.400 s,
procedimento que não ficou no código. Era sintoma do erro do intervalo
mínimo: a viatura reabria a preempção indefinidamente e nunca cruzava.
Com o intervalo corrigido isso não ocorre mais: na rodada publicada
aqui, nenhuma das 4.320 execuções dos dois modos passou dos 900 s. Se
alguma estourar, é para investigar, não para estender a janela.

Observação sobre as simulações Monte Carlo: em monte_carlo_rssi.py e
monte_carlo_passagem.py o gerador aleatório é criado uma vez no módulo
e consumido em sequência, de modo que os resultados dependem da ordem
das chamadas. Rodando os scripts como estão, os números são
reproduzíveis; ao chamar as funções isoladamente, ou em outra ordem,
os valores mudam na segunda casa. Para tornar cada célula independente
da ordem seria preciso semear por célula, o que mudaria todos os
números já reportados.
