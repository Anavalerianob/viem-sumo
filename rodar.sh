#!/usr/bin/env bash
# Roda os experimentos do capítulo 5.
#   ./rodar.sh             batelada de referência + varredura do ciclo + figura
#   ./rodar.sh referencia  só a batelada de referência (40 execuções, ~1 min)
#   ./rodar.sh ciclo       só a varredura do ciclo (2.880 execuções)
# Número de processos da varredura: PROCESSOS=4 ./rodar.sh ciclo
set -euo pipefail
cd "$(dirname "$0")"

PY=${PYTHON:-python3}

if [ -z "${SUMO_HOME:-}" ]; then
    # SUMO instalado pelo pip (eclipse-sumo)
    SUMO_HOME=$($PY -c "import sumo; print(sumo.SUMO_HOME)" 2>/dev/null || true)
    [ -z "$SUMO_HOME" ] && { echo "SUMO_HOME não definida e o pacote eclipse-sumo não foi encontrado."; exit 1; }
    export SUMO_HOME
fi
export PATH="$SUMO_HOME/bin:$PATH"
command -v netconvert >/dev/null || { echo "netconvert não encontrado. Confira o SUMO_HOME: $SUMO_HOME"; exit 1; }
$PY -c "import matplotlib" 2>/dev/null || { echo "Falta o matplotlib: $PY -m pip install matplotlib"; exit 1; }

ETAPA=${1:-tudo}
PROCESSOS=${PROCESSOS:-$(nproc 2>/dev/null || echo 2)}

if [ "$ETAPA" = "tudo" ] || [ "$ETAPA" = "referencia" ]; then
    echo "== Batelada de referência (viatura em t = 300 s)"
    $PY viem_traci.py --batelada > resultados_batelada.log 2>&1
    $PY analisar_resultados.py | tee resultados/resumo.txt
fi

if [ "$ETAPA" = "tudo" ] || [ "$ETAPA" = "ciclo" ]; then
    echo "== Varredura do ciclo com $PROCESSOS processos"
    rm -rf resultados_ciclo/t*_*
    $PY varredura_ciclo.py "$PROCESSOS" > resultados_varredura.log 2>&1
    $PY analisar_ciclo.py | tee resultados_ciclo/resumo.txt
    $PY figura_ciclo.py
    echo "Figura: resultados_ciclo/ganho_chegada.pdf (vai para img/ no Overleaf)"
fi
