#!/usr/bin/env python3
"""
ViEm - Gera a rede e ajusta o programa semafórico automaticamente.

Este script:
1. Gera a rede com netconvert (sem o TLL, para descobrir o número de conexões)
2. Descobre quantas conexões o cruzamento tem
3. Gera o programa semafórico com o tamanho correto dos estados
4. Regenera a rede com o programa correto

Uso: python3 gerar_rede.py
"""

import subprocess
import xml.etree.ElementTree as ET
import os
import sys


def gerar_rede_sem_tll():
    """Gera a rede sem programa semafórico para descobrir as conexões."""
    subprocess.run([
        "netconvert",
        "--node-files", "cruzamento.nod.xml",
        "--edge-files", "cruzamento.edg.xml",
        "--connection-files", "cruzamento.con.xml",
        "--output-file", "cruzamento_temp.net.xml",
    ], check=True)


def contar_conexoes():
    """Conta as conexões controladas pelo semáforo no nó C."""
    tree = ET.parse("cruzamento_temp.net.xml")
    root = tree.getroot()

    # Contar links controlados pelo TL
    n_links = 0
    for conn in root.findall(".//connection"):
        if conn.get("tl") == "C":
            n_links += 1

    return n_links


def identificar_fases(net_file: str):
    """Identifica quais índices de link pertencem a cada fase (NS ou EW)."""
    tree = ET.parse(net_file)
    root = tree.getroot()

    ns_indices = []
    ew_indices = []

    for conn in root.findall(".//connection"):
        if conn.get("tl") != "C":
            continue
        link_idx = int(conn.get("linkIndex"))
        from_edge = conn.get("from")

        if from_edge in ("N_C", "S_C"):
            ns_indices.append(link_idx)
        elif from_edge in ("E_C", "W_C"):
            ew_indices.append(link_idx)

    return ns_indices, ew_indices


def gerar_tll_correto(n_links: int, ns_indices: list, ew_indices: list):
    """Gera o programa semafórico com estados do tamanho correto."""
    def fazer_estado(verde_indices: list, amarelo_indices: list = None) -> str:
        estado = ['r'] * n_links
        for i in verde_indices:
            estado[i] = 'G'
        if amarelo_indices:
            for i in amarelo_indices:
                estado[i] = 'y'
        return ''.join(estado)

    ns_verde = fazer_estado(ns_indices)
    ns_amarelo = ['r'] * n_links
    for i in ns_indices:
        ns_amarelo[i] = 'y'
    ns_amarelo = ''.join(ns_amarelo)

    ew_verde = fazer_estado(ew_indices)
    ew_amarelo = ['r'] * n_links
    for i in ew_indices:
        ew_amarelo[i] = 'y'
    ew_amarelo = ''.join(ew_amarelo)

    tudo_vermelho = 'r' * n_links

    # Gerar XML
    tll_xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<tlLogics>
    <tlLogic id="C" type="static" programID="tempo_fixo" offset="0">
        <phase duration="30" state="{ns_verde}"/>
        <phase duration="4"  state="{ns_amarelo}"/>
        <phase duration="2"  state="{tudo_vermelho}"/>
        <phase duration="30" state="{ew_verde}"/>
        <phase duration="4"  state="{ew_amarelo}"/>
        <phase duration="2"  state="{tudo_vermelho}"/>
    </tlLogic>
</tlLogics>
'''
    with open("cruzamento.tll.xml", "w") as f:
        f.write(tll_xml)

    # Também gerar constantes para o viem_traci.py
    config = f'''# Gerado automaticamente por gerar_rede.py
# Colar no topo do viem_traci.py se os estados padrão não funcionarem
N_LINKS = {n_links}
ESTADO_NS_VERDE = "{ns_verde}"
ESTADO_EW_VERDE = "{ew_verde}"
ESTADO_AMARELO_NS = "{ns_amarelo}"
ESTADO_AMARELO_EW = "{ew_amarelo}"
ESTADO_TUDO_VERMELHO = "{tudo_vermelho}"
'''
    with open("estados_gerados.py", "w") as f:
        f.write(config)

    return ns_verde, ew_verde, ns_amarelo, ew_amarelo, tudo_vermelho


def gerar_rede_final():
    """Gera a rede final com o programa semafórico correto."""
    subprocess.run([
        "netconvert",
        "--node-files", "cruzamento.nod.xml",
        "--edge-files", "cruzamento.edg.xml",
        "--connection-files", "cruzamento.con.xml",
        "--tllogic-files", "cruzamento.tll.xml",
        "--output-file", "cruzamento.net.xml",
    ], check=True)

    # Limpar temporário
    if os.path.exists("cruzamento_temp.net.xml"):
        os.remove("cruzamento_temp.net.xml")


def main():
    print("ViEm - Gerando rede do cruzamento")
    print("=" * 50)

    # Passo 1: gerar rede temporária
    print("1. Gerando rede temporária (sem TLL)...")
    gerar_rede_sem_tll()

    # Passo 2: contar conexões
    n_links = contar_conexoes()
    print(f"2. Conexões controladas pelo semáforo: {n_links}")

    # Passo 3: identificar fases
    ns_idx, ew_idx = identificar_fases("cruzamento_temp.net.xml")
    print(f"   Fase NS (índices): {ns_idx}")
    print(f"   Fase EW (índices): {ew_idx}")

    # Passo 4: gerar TLL correto
    print("3. Gerando programa semafórico...")
    estados = gerar_tll_correto(n_links, ns_idx, ew_idx)
    print(f"   NS verde:  {estados[0]}")
    print(f"   EW verde:  {estados[1]}")
    print(f"   Comprimento dos estados: {len(estados[0])} caracteres")

    # Passo 5: gerar rede final
    print("4. Gerando rede final...")
    gerar_rede_final()

    print("\nPronto! Arquivos gerados:")
    print("  cruzamento.net.xml   (rede)")
    print("  cruzamento.tll.xml   (programa semafórico atualizado)")
    print("  estados_gerados.py   (constantes para o viem_traci.py)")
    print()
    print("IMPORTANTE: se o viem_traci.py der erro nos estados do semáforo,")
    print("copie as constantes de estados_gerados.py para o topo do script.")


if __name__ == "__main__":
    main()
