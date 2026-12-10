#!/usr/bin/env python3
"""
ViEm - Gerador de rotas para simulação SUMO.

Gera o arquivo de rotas (.rou.xml) com tráfego de fundo e viatura de emergência.
Uso: python3 gerar_rotas.py --volume leve|congestionado|saturado --seed 42 --ev-time 300
"""

import argparse
import random
import xml.etree.ElementTree as ET
from xml.dom import minidom


def gerar_rotas(volume: str, seed: int, ev_time: float, output: str, duracao: int = 900):
    """
    Gera rotas de tráfego de fundo + viatura de emergência.

    Parâmetros:
    - volume: "leve" (~576 veic/h total), "congestionado" (~1.800 veic/h total)
      ou "saturado" (~1.305 veic/h por sentido nas quatro aproximações, v/c de 0,87)
    - seed: semente do gerador aleatório
    - ev_time: instante de inserção da viatura (segundos)
    - output: caminho do arquivo de saída
    - duracao: duração da simulação em segundos (padrão 900 = 15 min)
    """
    random.seed(seed)

    # Taxas de geração (veículos por segundo por rota)
    if volume == "leve":
        taxa_principal = 0.05   # ~180 veic/h por sentido NS
        taxa_secundaria = 0.03  # ~108 veic/h por sentido EW
        # Total: ~576 veic/h
    elif volume == "congestionado":
        taxa_principal = 0.15   # ~540 veic/h por sentido NS
        taxa_secundaria = 0.10  # ~360 veic/h por sentido EW
    elif volume == "saturado":
        # v/c de 0,87 nas duas vias: capacidade de 1.500 veic/h por aproximação
        # (1.800 veic/h por faixa x 2 faixas x 30 s de verde / 72 s de ciclo)
        taxa_principal = 0.3625  # ~1.305 veic/h por sentido
        taxa_secundaria = 0.3625
        # ~1.305 veic/h por sentido nas quatro aproximações
    else:
        raise ValueError(f"Volume desconhecido: {volume}. Use 'leve', 'congestionado' ou 'saturado'.")

    root = ET.Element("routes")

    # Tipos de veículos
    ET.SubElement(root, "vType", id="carro", accel="2.6", decel="4.5",
                  sigma="0.5", length="5.0", minGap="2.5",
                  maxSpeed="13.89", guiShape="passenger")

    ET.SubElement(root, "vType", id="viatura", accel="3.0", decel="5.0",
                  sigma="0.2", length="6.0", minGap="2.0",
                  maxSpeed="16.67", guiShape="emergency",
                  vClass="emergency", color="1,0,0")

    # Rotas possíveis para tráfego de fundo
    rotas_bg = [
        ("r_NS", "N_C C_S"),  # Norte -> Sul
        ("r_SN", "S_C C_N"),  # Sul -> Norte
        ("r_EW", "E_C C_W"),  # Leste -> Oeste
        ("r_WE", "W_C C_E"),  # Oeste -> Leste
    ]
    for rid, edges in rotas_bg:
        ET.SubElement(root, "route", id=rid, edges=edges)

    # Rota da viatura: vem do Sul, vai para o Norte
    ET.SubElement(root, "route", id="r_viatura", edges="S_C C_N")

    # Gerar veículos de fundo
    veh_id = 0
    veiculos = []

    for t in range(duracao):
        for rota_id, _ in rotas_bg:
            taxa = taxa_principal if rota_id in ("r_NS", "r_SN") else taxa_secundaria
            if random.random() < taxa:
                veiculos.append((float(t) + random.random(), f"bg_{veh_id}", "carro", rota_id))
                veh_id += 1

    # Adicionar viatura de emergência
    veiculos.append((ev_time, "ev_0", "viatura", "r_viatura"))

    # Ordenar por tempo de partida
    veiculos.sort(key=lambda x: x[0])

    for depart, vid, vtype, rota in veiculos:
        ET.SubElement(root, "vehicle", id=vid, type=vtype, route=rota,
                      depart=f"{depart:.2f}", departLane="best",
                      departSpeed="max")

    # Formatar e salvar
    xml_str = minidom.parseString(ET.tostring(root, encoding="unicode")).toprettyxml(indent="    ")
    # Remover declaração XML duplicada
    lines = xml_str.split("\n")
    lines = [l for l in lines if not l.strip().startswith("<?xml")]
    xml_str = '<?xml version="1.0" encoding="UTF-8"?>\n' + "\n".join(lines)

    with open(output, "w", encoding="utf-8") as f:
        f.write(xml_str)

    print(f"Rotas geradas: {output}")
    print(f"  Volume: {volume}")
    print(f"  Seed: {seed}")
    print(f"  Veículos de fundo: {veh_id}")
    print(f"  Viatura inserida em t={ev_time}s")
    print(f"  Duração: {duracao}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Gerador de rotas ViEm")
    parser.add_argument("--volume", choices=["leve", "congestionado", "saturado"], default="leve",
                        help="Volume de tráfego de fundo")
    parser.add_argument("--seed", type=int, default=42,
                        help="Semente do gerador aleatório")
    parser.add_argument("--ev-time", type=float, default=300.0,
                        help="Instante de inserção da viatura (segundos)")
    parser.add_argument("--output", default="rotas.rou.xml",
                        help="Arquivo de saída")
    parser.add_argument("--duracao", type=int, default=900,
                        help="Duração da simulação em segundos")
    args = parser.parse_args()

    gerar_rotas(args.volume, args.seed, args.ev_time, args.output, args.duracao)
