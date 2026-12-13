"""Ganho líquido esperado da preempção quando os erros de detecção são considerados.

Combina três execuções do SUMO por célula (volume, instante de chegada, semente):
  A  ciclo normal, sem preempção
  B  preempção nominal, detecção perfeita
  D  preempção com a aproximação errada (erro de argmax de RSSI)
  E  preempção encerrada cedo demais pela regra de passagem

O tempo de percurso esperado, para um dado fator K, é a mistura

  E[t] = p_dir * t_D + (1 - p_dir) * [ p_prem * t_E + (1 - p_prem) * t_B ]

com p_dir e p_prem lidos das simulações Monte Carlo (acerto_por_k.csv e passagem.csv).
Os dois erros são tratados como independentes; quando a direção está errada a viatura já
não recebe o verde, de modo que o encerramento prematuro pouco altera esse caso.

Uso: python analisar_erros.py
"""
import csv
import os, statistics as st
from collections import defaultdict

# caminho do viem-sim, por padrão clonado ao lado deste repositório.
# Ajuste com a variável de ambiente VIEM_SIM se ele estiver em outro lugar.
MC = os.environ.get('VIEM_SIM',
                    os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                 '..', 'viem-sim', 'rssi', 'resultados'))
VOLUMES = ('leve', 'congestionado', 'saturado')
KS = (10, 6, 3, 0, -3)


def probabilidades():
    """p_dir e p_prem por fator K, a partir dos resultados Monte Carlo."""
    p_dir = {}
    for l in csv.DictReader(open(f'{MC}/acerto_por_k.csv')):
        if int(l['distancia_m']) == 400 and int(l['pacotes']) == 3:
            p_dir[int(l['k_db'])] = 1 - float(l['acerto'])
    prem = defaultdict(list)
    for l in csv.DictReader(open(f'{MC}/passagem.csv')):
        prem[int(l['k_db'])].append(float(l['prematuro']))
    p_prem = {k: st.mean(v) for k, v in prem.items()}
    return p_dir, p_prem


def carregar():
    """tempo de percurso por (volume, instante, semente, modo)."""
    t = defaultdict(dict)
    for arq, modos in (('resultados_ciclo/varredura.csv', ('A', 'B')),
                       ('resultados_erros/varredura_erros.csv', ('D', 'E'))):
        for l in csv.DictReader(open(arq)):
            if l['modo'] in modos:
                chave = (l['volume'], int(float(l['ev_time'])), int(l['seed']))
                t[chave][l['modo']] = float(l['tempo_travessia_viatura'])
    return t


if __name__ == '__main__':
    p_dir, p_prem = probabilidades()
    t = carregar()
    print('Fator K | erro de direção | encerramento prematuro')
    for k in KS:
        print(f'{k:>6}  | {100*p_dir[k]:13.1f}% | {100*p_prem[k]:21.1f}%')

    linhas = []
    for vol in VOLUMES:
        celulas = [v for (c_vol, _, _), v in t.items() if c_vol == vol and len(v) == 4]
        bruto = st.mean(c['A'] - c['B'] for c in celulas)
        print(f'\n== {vol}  ({len(celulas)} células)')
        print(f'  ganho com detecção perfeita: {bruto:.1f} s')
        print('  K (dB) | ganho líquido | perda frente ao ideal | ganho retido')
        for k in KS:
            pd, pp = p_dir[k], p_prem[k]
            esperado = [pd * c['D'] + (1 - pd) * (pp * c['E'] + (1 - pp) * c['B']) for c in celulas]
            liquido = st.mean(a['A'] - e for a, e in zip(celulas, esperado))
            print(f'  {k:>5}  | {liquido:11.1f} s | {bruto - liquido:19.1f} s | {100*liquido/bruto:10.0f}%')
            linhas.append([vol, k, f'{bruto:.1f}', f'{liquido:.1f}', f'{100*liquido/bruto:.0f}'])

    with open('resultados_erros/ganho_liquido.csv', 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['volume', 'k_db', 'ganho_ideal_s', 'ganho_liquido_s', 'retido_pct'])
        w.writerows(linhas)
    print('\nresultados_erros/ganho_liquido.csv gerado')
