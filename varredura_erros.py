"""Varre o ciclo para os dois modos de falha da detecção, usando viem_traci_erros.py.

Modo D: a camada de detecção entrega a aproximação errada (erro de argmax de RSSI).
Modo E: a regra de passagem declara passagem com a viatura ainda a 200 m do centro.

Os resultados do Modo A (sem preempção) e do Modo B (preempção nominal) vêm da
varredura anterior, em resultados_ciclo/varredura.csv.

Uso: python varredura_erros.py [n_processos]
Gera resultados_erros/varredura_erros.csv.
"""
import csv, os, sys, io, contextlib, statistics, shutil, subprocess
import xml.etree.ElementTree as ET
from multiprocessing import Pool

import viem_traci_erros as V
try:
    import libsumo
    V.traci = libsumo
except ImportError:
    pass

CICLO = 72
INSTANTES = [300 + k for k in range(CICLO)]
SEMENTES = range(1, 11)
VOLUMES = ('leve', 'congestionado', 'saturado')
MODOS = ('D', 'E')
SAIDA = 'resultados_erros'


def rodar(args):
    modo, volume, seed, ev_time = args
    pasta = os.path.join(SAIDA, f't{ev_time}_{modo}')
    with contextlib.redirect_stdout(io.StringIO()):
        m = V.executar_simulacao(modo, volume, seed, ev_time, 900, False, pasta)
    trip = os.path.join(pasta, f'tripinfo_{modo}_{volume}_s{seed}.xml')
    perdas = [float(t.get('timeLoss')) for t in ET.parse(trip).getroot().iter('tripinfo')
              if t.get('id').startswith('bg_')]
    m['ev_time'] = ev_time
    m['timeloss_medio_fundo'] = statistics.mean(perdas)
    return m


def preparar_pastas():
    os.makedirs(SAIDA, exist_ok=True)
    rede = os.path.join(SAIDA, 'cruzamento.net.xml')
    if not os.path.exists(rede):
        subprocess.run(['netconvert', '--node-files', 'cruzamento.nod.xml',
                        '--edge-files', 'cruzamento.edg.xml',
                        '--connection-files', 'cruzamento.con.xml',
                        '--tllogic-files', 'cruzamento.tll.xml',
                        '--output-file', rede], check=True, capture_output=True)
    for t in INSTANTES:
        for m in MODOS:
            pasta = os.path.join(SAIDA, f't{t}_{m}')
            os.makedirs(pasta, exist_ok=True)
            shutil.copy(rede, os.path.join(pasta, 'cruzamento.net.xml'))


if __name__ == '__main__':
    preparar_pastas()
    jobs = [(m, v, s, t) for v in VOLUMES for t in INSTANTES
            for s in SEMENTES for m in MODOS]
    n = int(sys.argv[1]) if len(sys.argv) > 1 else os.cpu_count()
    with Pool(n) as pool:
        linhas = pool.map(rodar, jobs, chunksize=10)
    with open(os.path.join(SAIDA, 'varredura_erros.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=linhas[0].keys())
        w.writeheader()
        w.writerows(linhas)
    print(len(linhas), 'execuções')
