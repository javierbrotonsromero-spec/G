#!/bin/bash
# Renderiza y monta en cola todas las configs indicadas (retoma si se interrumpe).
cd "$(dirname "$0")"
for cfg in "$@"; do
  nombre=$(python3 -c "import json;print(json.load(open('$cfg'))['nombre'])")
  [ -f salida/$nombre.mp4 ] && { echo "ya existe salida/$nombre.mp4"; continue; }
  ./render_completo.sh $cfg
done
echo COLA_TERMINADA
