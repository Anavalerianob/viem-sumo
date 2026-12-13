#!/usr/bin/env python3
"""
ViEm - Análise dos resultados da simulação.

Lê o CSV gerado pela batelada e calcula:
- Média e desvio padrão por (modo, volume)
- Redução percentual do tempo de travessia (Modo B vs Modo A)
- Tabela formatada para inclusão na monografia

Uso: python3 analisar_resultados.py [--csv resultados/resultados.csv]
"""

import csv
import statistics
import argparse


def carregar_resultados(csv_file: str) -> list:
    """Carrega o CSV de resultados."""
    resultados = []
    with open(csv_file, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Converter tipos
            row["seed"] = int(row["seed"])
            row["tempo_travessia_viatura"] = (
                float(row["tempo_travessia_viatura"])
                if row["tempo_travessia_viatura"] not in ("None", "")
                else None
            )
            row["atraso_medio_fundo"] = float(row.get("atraso_medio_fundo", "0"))
            row["timeloss_medio_fundo"] = float(row.get("timeloss_medio_fundo") or "0")
            row["fila_media"] = float(row["fila_media"])
            row["preempcao_duracao"] = float(row["preempcao_duracao"])
            resultados.append(row)
    return resultados


def agrupar(resultados: list, modo: str, volume: str) -> list:
    """Filtra resultados por modo e volume."""
    return [r for r in resultados if r["modo"] == modo and r["volume"] == volume]


def resumo(grupo: list, metrica: str) -> dict:
    """Calcula média e desvio padrão de uma métrica."""
    valores = [r[metrica] for r in grupo if r[metrica] is not None]
    if not valores:
        return {"media": None, "std": None, "n": 0}
    return {
        "media": statistics.mean(valores),
        "std": statistics.stdev(valores) if len(valores) > 1 else 0.0,
        "n": len(valores),
    }


def analisar(csv_file: str):
    """Análise principal."""
    resultados = carregar_resultados(csv_file)

    print("=" * 70)
    print("ViEm - Análise dos resultados da simulação")
    print("=" * 70)

    for volume in ["leve", "congestionado", "saturado"]:
        print(f"\n{'─' * 70}")
        print(f"VOLUME: {volume.upper()}")
        print(f"{'─' * 70}")

        grupo_a = agrupar(resultados, "A", volume)
        grupo_b = agrupar(resultados, "B", volume)

        if not grupo_a or not grupo_b:
            print(f"  (Dados insuficientes para volume '{volume}')")
            continue

        # Tempo de travessia da viatura
        trav_a = resumo(grupo_a, "tempo_travessia_viatura")
        trav_b = resumo(grupo_b, "tempo_travessia_viatura")

        print(f"\n  Tempo de travessia da viatura:")
        print(f"    Modo A (normal):     {trav_a['media']:.2f} ± {trav_a['std']:.2f} s  (n={trav_a['n']})")
        print(f"    Modo B (preempção):  {trav_b['media']:.2f} ± {trav_b['std']:.2f} s  (n={trav_b['n']})")

        if trav_a["media"] and trav_b["media"] and trav_a["media"] > 0:
            reducao = ((trav_a["media"] - trav_b["media"]) / trav_a["media"]) * 100
            print(f"    Redução: {reducao:.1f}%")

        # Atraso médio de fundo (timeLoss do tripinfo, definição usada no texto)
        atr_a = resumo(grupo_a, "timeloss_medio_fundo")
        atr_b = resumo(grupo_b, "timeloss_medio_fundo")

        print(f"\n  Atraso médio dos veículos de fundo (timeLoss):")
        print(f"    Modo A: {atr_a['media']:.2f} ± {atr_a['std']:.2f} s")
        print(f"    Modo B: {atr_b['media']:.2f} ± {atr_b['std']:.2f} s")

        # Fila média
        fila_a = resumo(grupo_a, "fila_media")
        fila_b = resumo(grupo_b, "fila_media")

        print(f"\n  Fila média (veículos parados, amostrada a cada 60s):")
        print(f"    Modo A: {fila_a['media']:.2f} ± {fila_a['std']:.2f}")
        print(f"    Modo B: {fila_b['media']:.2f} ± {fila_b['std']:.2f}")

        # Duração da preempção (só Modo B)
        dur_b = resumo(grupo_b, "preempcao_duracao")
        print(f"\n  Duração da preempção (Modo B): {dur_b['media']:.2f} ± {dur_b['std']:.2f} s")

    # Tabela LaTeX
    print(f"\n{'=' * 70}")
    print("TABELA LATEX (copiar para a monografia)")
    print(f"{'=' * 70}\n")

    print(r"\begin{table}[htb]")
    print(r"\caption{Resultados da simulação}")
    print(r"\label{tab:resultados_simulacao}")
    print(r"\centering")
    print(r"\begin{tabular}{l c c c c c}")
    print(r"\hline")
    print(r"Volume & Modo & Travessia (s) & Atraso fundo (s) & Fila média & Preempção (s) \\")
    print(r"\hline")

    for volume in ["leve", "congestionado", "saturado"]:
        vol_label = {"leve": "Leve", "congestionado": "Congestionado",
                     "saturado": "Próximo da saturação"}[volume]
        for modo in ["A", "B"]:
            grupo = agrupar(resultados, modo, volume)
            if not grupo:
                continue
            trav = resumo(grupo, "tempo_travessia_viatura")
            atr = resumo(grupo, "timeloss_medio_fundo")
            fila = resumo(grupo, "fila_media")
            dur = resumo(grupo, "preempcao_duracao")

            trav_str = f"{trav['media']:.1f} $\\pm$ {trav['std']:.1f}" if trav['media'] else "---"
            atr_str = f"{atr['media']:.1f} $\\pm$ {atr['std']:.1f}" if atr['media'] is not None else "---"
            fila_str = f"{fila['media']:.1f} $\\pm$ {fila['std']:.1f}"
            dur_str = f"{dur['media']:.1f}" if modo == "B" and dur['media'] else "---"

            print(f"{vol_label} & {modo} & {trav_str} & {atr_str} & {fila_str} & {dur_str} \\\\")

    print(r"\hline")
    print(r"\end{tabular}")
    print(r"\legend{Fonte: Elaborado pela autora (2026).}")
    print(r"\end{table}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Análise dos resultados ViEm")
    parser.add_argument("--csv", default="resultados/resultados.csv",
                        help="Arquivo CSV de resultados")
    args = parser.parse_args()

    analisar(args.csv)
