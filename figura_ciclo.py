"""Figura do ganho médio por instante de chegada (resultados_ciclo/ganho_chegada.pdf)."""
import csv
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

plt.rcParams.update({'font.family': 'serif', 'font.size': 9, 'axes.spines.top': False,
                     'axes.spines.right': False, 'axes.linewidth': 0.6})
dados = {'leve': ([], []), 'congestionado': ([], []), 'saturado': ([], [])}
for l in csv.DictReader(open('resultados_ciclo/ganho_por_chegada.csv')):
    dados[l['volume']][0].append(int(l['deslocamento_s']))
    dados[l['volume']][1].append(float(l['ganho_medio']))

fig, ax = plt.subplots(figsize=(15 / 2.54, 6.5 / 2.54))
ax.plot(*dados['leve'], color='black', lw=1.4, label='Volume leve')
ax.plot(*dados['congestionado'], color='0.45', lw=1.4, ls='--', label='Volume moderado')
ax.plot(*dados['saturado'], color='0.2', lw=1.2, ls=':', label='Próximo da saturação')
ax.axvline(0, color='0.6', lw=0.6, ls=':')
ax.annotate('chegada em $t$ = 300 s', xy=(0, 30), xytext=(3, 47), fontsize=8,
            arrowprops=dict(arrowstyle='-', color='0.5', lw=0.6))
ax.set_xlim(0, 71)
ax.set_ylim(-5, 55)
ax.set_xlabel('Deslocamento do instante de inserção da viatura em relação a $t$ = 300 s (s)')
ax.set_ylabel('Ganho médio no tempo de percurso (s)')
ax.grid(axis='y', color='0.88', lw=0.5)
ax.legend(frameon=False, loc='upper center', bbox_to_anchor=(0.5, 1.02))
fig.tight_layout()
fig.savefig('resultados_ciclo/ganho_chegada.pdf')
fig.savefig('resultados_ciclo/ganho_chegada.png', dpi=110)
