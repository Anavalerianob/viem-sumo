#!/usr/bin/env python3
"""
ViEm - Script TraCI para simulação de preempção semafórica.

Implementa a lógica do ViEm_Servidor como FSM de 4 estados,
controlando o semáforo do SUMO via TraCI.

Modos:
  A (normal):     semáforo opera em ciclo fixo, viatura sem prioridade
  B (preempcao):  ViEm_Servidor detecta a viatura e aciona preempção

Uso:
  python3 viem_traci.py --modo A --volume leve --seed 42
  python3 viem_traci.py --modo B --volume leve --seed 42
"""

import os
import sys
import csv
import argparse
import time
import xml.etree.ElementTree as ET
from enum import Enum
from collections import deque

# Verificar SUMO_HOME
if "SUMO_HOME" not in os.environ:
    sys.exit("Erro: variável SUMO_HOME não definida. Veja o README.")

sys.path.append(os.path.join(os.environ["SUMO_HOME"], "tools"))
import traci


# ============================================================
# Constantes da arquitetura (conforme capítulo 4 da monografia)
# ============================================================

TL_ID = "C"                    # ID do semáforo no SUMO
ZONA_DETECCAO = 400.0          # metros do centro do cruzamento (RNF2)
TEMPO_AMARELO = 4.0            # segundos (MBST Vol V: 3-5s)
TEMPO_VERM_GERAL = 2.0         # segundos (MBST Vol V: 1-3s)
TEMPO_ENTREVERDE = TEMPO_AMARELO + TEMPO_VERM_GERAL  # 6s
TEMPO_PREEMPCAO_MAX = 60.0     # segundos (fail-safe)
TEMPO_BLOQUEIO = 30.0          # segundos (anti-re-disparo)
FILA_MAX = 3                   # pedidos (seção 4.3; mesmo valor do modelo verificado)
INTERVALO_MIN = 72.0           # s de ciclo normal entre preempções (seção 4.4.1;
                               # INTERVALO_MIN da FSM verificada, igual a um ciclo)
DIST_PREMATURA = 200.0         # m do centro: distância mediana do encerramento prematuro (Tabela 8)
VIATURA_ID = "ev_0"            # ID da viatura na simulação

# Fases do programa semafórico (índices no .tll.xml)
# 0: NS verde   1: NS amarelo   2: tudo vermelho
# 3: EW verde   4: EW amarelo   5: tudo vermelho
FASE_NS_VERDE = 0
FASE_EW_VERDE = 3

# Definição das fases de preempção (strings de estado do SUMO).
# Valores padrão para 16 conexões. Se o netconvert gerar um número
# diferente, execute gerar_rede.py e copie as constantes de
# estados_gerados.py para cá, ou importe-as automaticamente.
try:
    from estados_gerados import (ESTADO_NS_VERDE, ESTADO_EW_VERDE,
                                  ESTADO_AMARELO_NS, ESTADO_AMARELO_EW,
                                  ESTADO_TUDO_VERMELHO)
except ImportError:
    ESTADO_NS_VERDE = "GGGgrrrrGGGgrrrr"
    ESTADO_EW_VERDE = "rrrrGGGgrrrrGGGg"
    ESTADO_AMARELO_NS = "yyyyrrrryyyyrrrr"
    ESTADO_AMARELO_EW = "rrrryyyyrrrryyyy"
    ESTADO_TUDO_VERMELHO = "rrrrrrrrrrrrrrrr"


class EstadoFSM(Enum):
    """Estados da FSM do modelo de decisão."""
    OCIOSO = "OCIOSO"
    EV_PRE = "EV_PRE"
    PREEMPCAO = "PREEMPCAO"
    EV_POS = "EV_POS"


class DirecaoViatura(Enum):
    """Direção de aproximação inferida."""
    NS = "NS"  # Norte-Sul
    EW = "EW"  # Leste-Oeste


class ViEmServidor:
    """
    Implementação da FSM do ViEm_Servidor para simulação TraCI.

    Simula a detecção por zona de alcance (em vez de RSSI real) e implementa a FSM
    de 4 estados com entreverde, intervalo mínimo, fail-safe e bloqueio por
    identificador.

    A fila de pedidos existe para alinhar a estrutura à FSM verificada, mas não é
    exercitada: a simulação usa uma viatura por execução (seção 5.2), então nada é
    enfileirado em nenhuma das execuções.
    """

    def __init__(self, falha=None):
        # falha=None: operação nominal (Modo B)
        # falha="direcao": a camada de detecção entrega a aproximação errada
        # falha="prematuro": a regra de passagem declara passagem cedo demais
        self.falha = falha
        self.estado = EstadoFSM.OCIOSO
        self.direcao_atual = None
        self.tempo_estado = 0.0
        # Sem maxlen de propósito: um deque cheio descarta o mais ANTIGO, e a seção 4.3
        # especifica o contrário, que o pedido NOVO é descartado. O limite é checado na
        # inserção, se um dia houver mais de uma viatura por execução.
        self.fila = deque()
        self.bloqueados = {}  # id_viatura -> tempo_desbloqueio
        # o intervalo mínimo é contado a partir do retorno ao ciclo normal, e não da posição
        # do ciclo, porque a retomada pode cair no meio dele
        self.fim_ultima_preempcao = None
        self.inicio_preempcao = None
        self.n_preempcoes = 0
        self.fase_antes_preempcao = None
        self.log_eventos = []

    def _intervalo_cumprido(self, tempo_sim: float) -> bool:
        """Regra do intervalo mínimo (seção 4.4.1): uma nova preempção só abre depois de
        INTERVALO_MIN segundos de ciclo normal desde o retorno da anterior. Sem ela, um
        encerramento prematuro faz a viatura parada na fila reabrir a preempção em seguida."""
        if self.fim_ultima_preempcao is None:
            return True
        return tempo_sim - self.fim_ultima_preempcao >= INTERVALO_MIN

    def _fase_corrente_eh_da_viatura(self, direcao: DirecaoViatura) -> bool:
        """Verifica se a fase corrente já é a da viatura."""
        fase_idx = traci.trafficlight.getPhase(TL_ID)
        if direcao == DirecaoViatura.NS:
            return fase_idx == FASE_NS_VERDE
        else:
            return fase_idx == FASE_EW_VERDE

    def _inferir_direcao(self, via_id: str) -> DirecaoViatura:
        """Infere a direção a partir da via de aproximação.

        Com falha="direcao", devolve a aproximação conflitante, reproduzindo um erro de
        argmax de RSSI: a preempção abre o verde na fase errada.
        """
        real = DirecaoViatura.NS if via_id in ("N_C", "S_C") else DirecaoViatura.EW
        if self.falha == "direcao":
            return DirecaoViatura.EW if real == DirecaoViatura.NS else DirecaoViatura.NS
        return real

    def _iniciar_entreverde_pre(self, direcao: DirecaoViatura, tempo_sim: float):
        """Transição OCIOSO -> EV_PRÉ: inicia entreverde antes da preempção."""
        self.estado = EstadoFSM.EV_PRE
        self.direcao_atual = direcao
        self.tempo_estado = 0.0

        # Guardar fase atual
        self.fase_antes_preempcao = traci.trafficlight.getPhase(TL_ID)

        # Colocar amarelo na fase corrente
        # Amarelo na fase ativa, que é a que está com verde OU com amarelo. A FSM verificada
        # reinicia o amarelo inteiro nesse caso, então cortar o amarelo em curso deixaria o
        # código diferente do modelo e violaria a P1 quando a fase interrompida é a conflitante.
        # Fases: 0 NS verde, 1 NS amarelo, 2 vermelho geral, 3 EW verde, 4 EW amarelo, 5 vermelho geral
        fase_idx = traci.trafficlight.getPhase(TL_ID)
        if fase_idx in (FASE_NS_VERDE, FASE_NS_VERDE + 1):
            traci.trafficlight.setRedYellowGreenState(TL_ID, ESTADO_AMARELO_NS)
        elif fase_idx in (FASE_EW_VERDE, FASE_EW_VERDE + 1):
            traci.trafficlight.setRedYellowGreenState(TL_ID, ESTADO_AMARELO_EW)
        else:
            # vermelho geral do ciclo: não há fase ativa para amarelar
            traci.trafficlight.setRedYellowGreenState(TL_ID, ESTADO_TUDO_VERMELHO)

    def _iniciar_preempcao(self, tempo_sim: float):
        """Transição EV_PRÉ -> PREEMPÇÃO: abre verde na fase da viatura."""
        self.estado = EstadoFSM.PREEMPCAO
        self.tempo_estado = 0.0
        self.inicio_preempcao = tempo_sim
        self.n_preempcoes += 1

        if self.direcao_atual == DirecaoViatura.NS:
            traci.trafficlight.setRedYellowGreenState(TL_ID, ESTADO_NS_VERDE)
        else:
            traci.trafficlight.setRedYellowGreenState(TL_ID, ESTADO_EW_VERDE)

    def _iniciar_entreverde_pos(self, motivo: str, tempo_sim: float):
        """Transição PREEMPÇÃO -> EV_PÓS: entreverde de retorno."""
        self.estado = EstadoFSM.EV_POS
        self.tempo_estado = 0.0

        # Registrar evento
        self.log_eventos.append({
            "tempo_inicio": self.inicio_preempcao,
            "tempo_fim": tempo_sim,
            "direcao": self.direcao_atual.value if self.direcao_atual else "?",
            "motivo_fim": motivo,
        })

        # Amarelo na fase de preempção
        if self.direcao_atual == DirecaoViatura.NS:
            traci.trafficlight.setRedYellowGreenState(TL_ID, ESTADO_AMARELO_NS)
        else:
            traci.trafficlight.setRedYellowGreenState(TL_ID, ESTADO_AMARELO_EW)

    def _retornar_ciclo_normal(self, tempo_sim: float):
        """Transição EV_PÓS -> OCIOSO: retorna ao ciclo fixo."""
        # Bloquear viatura atendida
        if VIATURA_ID not in self.bloqueados:
            self.bloqueados[VIATURA_ID] = tempo_sim + TEMPO_BLOQUEIO

        # Regra 4 (seção 4.4.1): o ciclo volta pela fase seguinte à preemptada, para que a
        # aproximação que ficou fechada, e acumulou fila, receba o verde primeiro
        fase_retomada = FASE_EW_VERDE if self.direcao_atual == DirecaoViatura.NS else FASE_NS_VERDE

        self.fim_ultima_preempcao = tempo_sim

        self.estado = EstadoFSM.OCIOSO
        self.direcao_atual = None
        self.tempo_estado = 0.0

        traci.trafficlight.setProgram(TL_ID, "tempo_fixo")
        traci.trafficlight.setPhase(TL_ID, fase_retomada)

    def _viatura_na_zona(self, tempo_sim: float):
        """Verifica se a viatura está na zona de detecção."""
        try:
            pos = traci.vehicle.getPosition(VIATURA_ID)
            # o netconvert desloca a rede; o centro vem da posição real do nó C
            cx, cy = traci.junction.getPosition(TL_ID)
            dist = ((pos[0] - cx)**2 + (pos[1] - cy)**2) ** 0.5
            return dist <= ZONA_DETECCAO
        except traci.TraCIException:
            return False

    def _dist_centro(self):
        """Distância da viatura ao centro do cruzamento, em metros."""
        pos = traci.vehicle.getPosition(VIATURA_ID)
        cx, cy = traci.junction.getPosition(TL_ID)
        return ((pos[0] - cx) ** 2 + (pos[1] - cy) ** 2) ** 0.5

    def _passagem_prematura(self):
        """Com falha='prematuro', a regra declara passagem ainda na aproximação."""
        if self.falha != "prematuro":
            return False
        try:
            pos = traci.vehicle.getPosition(VIATURA_ID)
            cy = traci.junction.getPosition(TL_ID)[1]
            if pos[1] > cy:          # já cruzou: não é prematuro
                return False
            return self._dist_centro() <= DIST_PREMATURA
        except traci.TraCIException:
            return False

    def _viatura_passou(self):
        """Verifica se a viatura já passou pelo cruzamento (saiu da zona)."""
        try:
            pos = traci.vehicle.getPosition(VIATURA_ID)
            dist = (pos[0]**2 + pos[1]**2) ** 0.5
            # A viatura entrou pelo Sul (y negativo) e sai pelo Norte (y positivo)
            # Passou se y > 50 (já cruzou o centro)
            cy = traci.junction.getPosition(TL_ID)[1]
            return pos[1] > cy + 50.0
        except traci.TraCIException:
            # Viatura saiu da simulação = já passou
            return True

    def _viatura_existe(self):
        """Verifica se a viatura ainda está na simulação."""
        return VIATURA_ID in traci.vehicle.getIDList()

    def step(self, tempo_sim: float, dt: float = 1.0):
        """Executa um passo da FSM."""
        self.tempo_estado += dt

        # Limpar bloqueios expirados
        self.bloqueados = {k: v for k, v in self.bloqueados.items() if v > tempo_sim}

        if self.estado == EstadoFSM.OCIOSO:
            # Durante o intervalo mínimo o pedido aguarda na fila, como na FSM verificada
            if not self._intervalo_cumprido(tempo_sim):
                return

            # Verificar se há pedidos na fila
            if self.fila:
                direcao = self.fila.popleft()
                if self._fase_corrente_eh_da_viatura(direcao):
                    # Fase já está correta, pular entreverde
                    self.direcao_atual = direcao
                    self._iniciar_preempcao(tempo_sim)
                else:
                    self._iniciar_entreverde_pre(direcao, tempo_sim)
                return

            # Verificar detecção de viatura
            if self._viatura_na_zona(tempo_sim) and self._viatura_existe():
                if VIATURA_ID not in self.bloqueados:
                    via = traci.vehicle.getRoadID(VIATURA_ID)
                    direcao = self._inferir_direcao(via)

                    if self._fase_corrente_eh_da_viatura(direcao):
                        self.direcao_atual = direcao
                        self._iniciar_preempcao(tempo_sim)
                    else:
                        self._iniciar_entreverde_pre(direcao, tempo_sim)

        elif self.estado == EstadoFSM.EV_PRE:
            if self.tempo_estado >= TEMPO_AMARELO:
                # Tudo vermelho
                traci.trafficlight.setRedYellowGreenState(TL_ID, ESTADO_TUDO_VERMELHO)
            if self.tempo_estado >= TEMPO_ENTREVERDE:
                self._iniciar_preempcao(tempo_sim)

        elif self.estado == EstadoFSM.PREEMPCAO:
            # Encerramento prematuro declarado pela regra de passagem
            if self._passagem_prematura():
                self._iniciar_entreverde_pos("prematuro", tempo_sim)
            # Verificar passagem da viatura
            elif self._viatura_passou():
                self._iniciar_entreverde_pos("passagem", tempo_sim)
            # Fail-safe: tempo máximo
            elif self.tempo_estado >= TEMPO_PREEMPCAO_MAX:
                self._iniciar_entreverde_pos("timeout", tempo_sim)

        elif self.estado == EstadoFSM.EV_POS:
            if self.tempo_estado >= TEMPO_AMARELO:
                traci.trafficlight.setRedYellowGreenState(TL_ID, ESTADO_TUDO_VERMELHO)
            if self.tempo_estado >= TEMPO_ENTREVERDE:
                self._retornar_ciclo_normal(tempo_sim)


def coletar_metricas(viatura_entrou: float, viatura_saiu: float,
                     atrasos: list, filas: list, preempcao_duracao: float):
    """Organiza as métricas coletadas."""
    import statistics

    tempo_travessia = viatura_saiu - viatura_entrou if viatura_saiu else None
    atraso_medio = statistics.mean(atrasos) if atrasos else 0.0
    atraso_std = statistics.stdev(atrasos) if len(atrasos) > 1 else 0.0
    fila_media = statistics.mean(filas) if filas else 0.0

    return {
        "tempo_travessia_viatura": tempo_travessia,
        "atraso_medio_fundo": atraso_medio,
        "atraso_std_fundo": atraso_std,
        "fila_media": fila_media,
        "preempcao_duracao": preempcao_duracao,
        "n_veiculos_fundo": len(atrasos),
    }


def executar_simulacao(modo: str, volume: str, seed: int, ev_time: float,
                       duracao: int, gui: bool, output_dir: str, fim: int = None):
    """
    Executa uma simulação completa.

    Parâmetros:
    - modo: "A" (normal) ou "B" (preempção)
    - volume: "leve" ou "congestionado"
    - seed: semente aleatória
    - ev_time: instante da viatura
    - duracao: duração em segundos
    - gui: True para abrir sumo-gui
    - output_dir: diretório de saída
    """
    import subprocess

    # Gerar rotas
    rotas_file = os.path.join(output_dir, f"rotas_{volume}_s{seed}.rou.xml")
    subprocess.run([
        sys.executable, "gerar_rotas.py",
        "--volume", volume,
        "--seed", str(seed),
        "--ev-time", str(ev_time),
        "--output", rotas_file,
        "--duracao", str(duracao),
    ], check=True)

    # Gerar rede (se não existe)
    net_file = os.path.join(output_dir, "cruzamento.net.xml")
    if not os.path.exists(net_file):
        subprocess.run([
            "netconvert",
            "--node-files", "cruzamento.nod.xml",
            "--edge-files", "cruzamento.edg.xml",
            "--connection-files", "cruzamento.con.xml",
            "--tllogic-files", "cruzamento.tll.xml",
            "--output-file", net_file,
        ], check=True)
        print(f"Rede gerada: {net_file}")

    # Configuração SUMO
    sumo_cmd = "sumo-gui" if gui else "sumo"
    tripinfo_file = os.path.join(output_dir, f"tripinfo_{modo}_{volume}_s{seed}.xml")
    sumo_args = [
        sumo_cmd,
        "--net-file", net_file,
        "--route-files", rotas_file,
        "--begin", "0",
        "--end", str(fim or duracao),
        "--step-length", "1.0",
        "--seed", str(seed),
        "--no-warnings", "true",
        "--time-to-teleport", "-1",
        "--tripinfo-output", tripinfo_file,
    ]

    # Iniciar TraCI
    traci.start(sumo_args)
    print(f"\nSimulação iniciada: Modo {modo}, Volume {volume}, Seed {seed}")

    # FSM (só ativa no Modo B)
    FALHA = {"B": None, "D": "direcao", "E": "prematuro"}
    servidor = ViEmServidor(FALHA[modo]) if modo in FALHA else None

    # Variáveis de coleta
    viatura_entrou = None
    viatura_saiu = None
    atrasos_fundo = []
    filas_por_step = []
    preempcao_inicio = None
    preempcao_total = 0.0
    viatura_vista = False

    step = 0
    limite = fim or duracao
    while step < limite:
        traci.simulationStep()
        tempo_sim = traci.simulation.getTime()
        step += 1

        # Atualizar FSM (Modo B)
        if servidor:
            servidor.step(tempo_sim)
            # Rastrear duração da preempção
            if servidor.estado == EstadoFSM.PREEMPCAO:
                if preempcao_inicio is None:
                    preempcao_inicio = tempo_sim
            else:
                if preempcao_inicio is not None:
                    preempcao_total += tempo_sim - preempcao_inicio
                    preempcao_inicio = None

        # Monitorar viatura
        if VIATURA_ID in traci.vehicle.getIDList():
            if not viatura_vista:
                viatura_vista = True
                viatura_entrou = tempo_sim
                print(f"  Viatura entrou na simulação em t={tempo_sim:.0f}s")

        elif viatura_vista and viatura_saiu is None:
            viatura_saiu = tempo_sim
            print(f"  Viatura saiu da simulação em t={tempo_sim:.0f}s")

        # Coletar atrasos dos veículos de fundo que saem da simulação
        for veh_id in traci.simulation.getArrivedIDList():
            if veh_id.startswith("bg_"):
                try:
                    # O waiting time acumulado já foi registrado
                    pass
                except:
                    pass

        # Coletar atrasos de veículos ativos
        if step % 60 == 0:  # A cada 60 passos
            vehs = traci.vehicle.getIDList()
            fila_total = 0
            for veh_id in vehs:
                if veh_id.startswith("bg_"):
                    speed = traci.vehicle.getSpeed(veh_id)
                    if speed < 0.1:
                        fila_total += 1
            filas_por_step.append(fila_total)

    # Fechar
    traci.close()

    # Extrair atrasos do tripinfo
    atraso_medio_fundo = 0.0
    atraso_std_fundo = 0.0
    n_veiculos_fundo = 0
    timeloss_medio_fundo = 0.0
    if os.path.exists(tripinfo_file):
        try:
            tree = ET.parse(tripinfo_file)
            atrasos = []
            perdas = []
            for trip in tree.getroot().findall("tripinfo"):
                vid = trip.get("id")
                if vid.startswith("bg_"):
                    # waitingTime = tempo total parado em semáforos e filas
                    wt = float(trip.get("waitingTime", "0"))
                    atrasos.append(wt)
                    # timeLoss = tempo perdido em relação ao fluxo livre (definição do texto)
                    perdas.append(float(trip.get("timeLoss", "0")))
            if atrasos:
                import statistics
                atraso_medio_fundo = statistics.mean(atrasos)
                atraso_std_fundo = statistics.stdev(atrasos) if len(atrasos) > 1 else 0.0
                n_veiculos_fundo = len(atrasos)
                timeloss_medio_fundo = statistics.mean(perdas)
        except Exception as e:
            print(f"  Aviso: erro ao ler tripinfo: {e}")

    # Calcular métricas
    metricas = {
        "modo": modo,
        "volume": volume,
        "seed": seed,
        "tempo_travessia_viatura": (viatura_saiu - viatura_entrou) if (viatura_entrou and viatura_saiu) else None,
        "atraso_medio_fundo": atraso_medio_fundo,
        "atraso_std_fundo": atraso_std_fundo,
        "fila_media": sum(filas_por_step) / len(filas_por_step) if filas_por_step else 0,
        "preempcao_duracao": preempcao_total,
        # contagem explícita: sem ela, preempções repetidas não aparecem em nenhuma métrica
        "n_preempcoes": servidor.n_preempcoes if servidor else 0,
        "n_veiculos_fundo": n_veiculos_fundo,
        "timeloss_medio_fundo": timeloss_medio_fundo,
    }

    print(f"\n--- Resultados (Modo {modo}, {volume}, seed {seed}) ---")
    for k, v in metricas.items():
        if isinstance(v, float):
            print(f"  {k}: {v:.2f}")
        else:
            print(f"  {k}: {v}")

    return metricas


def executar_batelada(modos, volumes, seeds, ev_time, duracao, gui, output_dir):
    """Executa todas as combinações e salva CSV."""
    os.makedirs(output_dir, exist_ok=True)
    resultados = []

    total = len(modos) * len(volumes) * len(seeds)
    atual = 0

    for volume in volumes:
        for seed in seeds:
            for modo in modos:
                atual += 1
                print(f"\n{'='*60}")
                print(f"Execução {atual}/{total}: Modo {modo}, {volume}, seed {seed}")
                print(f"{'='*60}")

                metricas = executar_simulacao(
                    modo=modo, volume=volume, seed=seed,
                    ev_time=ev_time, duracao=duracao,
                    gui=gui, output_dir=output_dir,
                )
                resultados.append(metricas)

    # Salvar CSV
    csv_file = os.path.join(output_dir, "resultados.csv")
    if resultados:
        keys = resultados[0].keys()
        with open(csv_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            writer.writerows(resultados)
        print(f"\nResultados salvos em: {csv_file}")

    return resultados


def main():
    parser = argparse.ArgumentParser(
        description="ViEm - Simulação TraCI de preempção semafórica",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  # Execução única, Modo B, volume leve, com interface gráfica:
  python3 viem_traci.py --modo B --volume leve --seed 42 --gui

  # Batelada completa (Modo A e B, leve e congestionado, 10 seeds):
  python3 viem_traci.py --batelada

  # Batelada com seeds específicos:
  python3 viem_traci.py --batelada --seeds 1 2 3 4 5
        """,
    )

    parser.add_argument("--modo", choices=["A", "B", "D", "E"], default="B",
                        help="Modo A=normal, B=preempção (padrão: B)")
    parser.add_argument("--volume", choices=["leve", "congestionado", "saturado"], default="leve",
                        help="Volume de tráfego (padrão: leve)")
    parser.add_argument("--seed", type=int, default=42,
                        help="Seed aleatória (padrão: 42)")
    parser.add_argument("--ev-time", type=float, default=300.0,
                        help="Instante da viatura em segundos (padrão: 300)")
    parser.add_argument("--duracao", type=int, default=900,
                        help="Duração da simulação em segundos (padrão: 900)")
    parser.add_argument("--gui", action="store_true",
                        help="Abrir sumo-gui (interface gráfica)")
    parser.add_argument("--output", default="resultados",
                        help="Diretório de saída (padrão: resultados)")
    parser.add_argument("--batelada", action="store_true",
                        help="Executar batelada completa (A e B, leve e congestionado)")
    parser.add_argument("--seeds", nargs="+", type=int,
                        default=list(range(1, 11)),
                        help="Seeds para batelada (padrão: 1 a 10)")

    args = parser.parse_args()

    if args.batelada:
        executar_batelada(
            modos=["A", "B"],
            volumes=["leve", "congestionado", "saturado"],
            seeds=args.seeds,
            ev_time=args.ev_time,
            duracao=args.duracao,
            gui=False,  # Batelada sempre sem GUI
            output_dir=args.output,
        )
    else:
        os.makedirs(args.output, exist_ok=True)
        executar_simulacao(
            modo=args.modo,
            volume=args.volume,
            seed=args.seed,
            ev_time=args.ev_time,
            duracao=args.duracao,
            gui=args.gui,
            output_dir=args.output,
        )


if __name__ == "__main__":
    main()
