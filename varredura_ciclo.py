"""Varre o instante de inserção da viatura por um ciclo inteiro (72 s) usando viem_traci.py.

Uso: python varredura_ciclo.py [n_processos]
Gera resultados_ciclo/varredura.csv. Usa libsumo quando disponível (bem mais rápido que traci).
"""
import csv, os, sys, io, contextlib, statistics, shutil, subprocess
import xml.etree.ElementTree as ET
from multiprocessing import Pool

import viem_traci
try:
    import libsumo
    viem_traci.traci = libsumo
except ImportError:
    pass

CICLO = 72
INSTANTES = [300 + k for k in range(CICLO)]
SEMENTES = range(1, 11)
SAIDA = 'resultados_ciclo'


def rodar(args):
    modo, volume, seed, ev_time = args
    pasta = os.path.join(SAIDA, f't{ev_time}_{modo}')
    os.makedirs(pasta, exist_ok=True)
    with contextlib.redirect_stdout(io.StringIO()):
        m = viem_traci.executar_simulacao(modo, volume, seed, ev_time, 900, False, pasta)
    trip = os.path.join(pasta, f'tripinfo_{modo}_{volume}_s{seed}.xml')
    perdas = [float(t.get('timeLoss')) for t in ET.parse(trip).getroot().iter('tripinfo')
              if t.get('id').startswith('bg_')]
    m['ev_time'] = ev_time
    m['timeloss_medio_fundo'] = statistics.mean(perdas)
    return m


def preparar_pastas():
    # A rede é gerada uma vez só e copiada para cada pasta. Se cada processo gerasse a sua,
    # dois processos na mesma pasta poderiam escrever o arquivo ao mesmo tempo.
    os.makedirs(SAIDA, exist_ok=True)
    rede = os.path.join(SAIDA, 'cruzamento.net.xml')
    subprocess.run(['netconvert', '--node-files', 'cruzamento.nod.xml',
                    '--edge-files', 'cruzamento.edg.xml',
                    '--connection-files', 'cruzamento.con.xml',
                    '--tllogic-files', 'cruzamento.tll.xml',
                    '--output-file', rede], check=True, capture_output=True)
    for t in INSTANTES:
        for m in ('A', 'B'):
            pasta = os.path.join(SAIDA, f't{t}_{m}')
            os.makedirs(pasta, exist_ok=True)
            shutil.copy(rede, os.path.join(pasta, 'cruzamento.net.xml'))


if __name__ == '__main__':
    preparar_pastas()
    jobs = [(m, v, s, t) for v in ('leve', 'congestionado', 'saturado') for t in INSTANTES
            for s in SEMENTES for m in ('A', 'B')]
    n = int(sys.argv[1]) if len(sys.argv) > 1 else os.cpu_count()
    with Pool(n) as pool:
        linhas = pool.map(rodar, jobs, chunksize=10)
    with open(os.path.join(SAIDA, 'varredura.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=linhas[0].keys())
        w.writeheader()
        w.writerows(linhas)
    print(len(linhas), 'execuções')
