"""Resume resultados_ciclo/varredura.csv: ganho da viatura por instante de chegada e impacto no fundo.

Uso: python analisar_ciclo.py
Gera resultados_ciclo/ganho_por_chegada.csv e imprime os números da tabela do ciclo.
"""
import csv, statistics as st
from collections import defaultdict

linhas = list(csv.DictReader(open('resultados_ciclo/varredura.csv')))
por = defaultdict(dict)
for l in linhas:
    por[(l['volume'], int(l['seed']), int(float(l['ev_time'])))][l['modo']] = l

val = lambda l, k: float(l[k])
with open('resultados_ciclo/ganho_por_chegada.csv', 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['volume', 'deslocamento_s', 'tempo_A', 'tempo_B', 'ganho_medio', 'delta_atraso_fundo'])
    for vol in ('leve', 'congestionado', 'saturado'):
        ganhos, deltas, dur, tA, tB, porfase = [], [], [], [], [], []
        for t in range(300, 372):
            pares = [por[(vol, s, t)] for s in range(1, 11)]
            g = [val(p['A'], 'tempo_travessia_viatura') - val(p['B'], 'tempo_travessia_viatura') for p in pares]
            d = [val(p['B'], 'timeloss_medio_fundo') - val(p['A'], 'timeloss_medio_fundo') for p in pares]
            a = [val(p['A'], 'tempo_travessia_viatura') for p in pares]
            b = [val(p['B'], 'tempo_travessia_viatura') for p in pares]
            ganhos += g; deltas += d; tA += a; tB += b
            dur += [val(p['B'], 'preempcao_duracao') for p in pares]
            porfase.append(st.mean(g))
            w.writerow([vol, t - 300, f'{st.mean(a):.1f}', f'{st.mean(b):.1f}', f'{st.mean(g):.1f}', f'{st.mean(d):.2f}'])
        ganhos.sort(); deltas.sort()
        q = lambda xs, p: xs[int(p * (len(xs) - 1))]
        print(f'== {vol}')
        print(f'  travessia A: {min(tA):.0f} a {max(tA):.0f} s | B: {min(tB):.0f} a {max(tB):.0f} s')
        print(f'  ganho: média {st.mean(ganhos):.1f} ± {st.stdev(ganhos):.1f} | mediana {q(ganhos,.5):.1f} | p90 {q(ganhos,.9):.1f} | min {ganhos[0]:.1f} | max {ganhos[-1]:.1f}')
        print(f'  instantes com ganho médio < 2 s: {sum(g < 2 for g in porfase)} de 72')
        print(f'  variação do atraso de fundo (timeLoss): média {st.mean(deltas):+.2f} s | p90 {q(deltas,.9):+.2f} s')
        print(f'  tempo em PREEMPÇÃO: {min(dur):.0f} a {max(dur):.0f} s (média {st.mean(dur):.1f})')
