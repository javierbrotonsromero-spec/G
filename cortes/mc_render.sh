#!/bin/bash
# Renderiza (retomando) todos los fotogramas de una config MasterCutter.
cd "$(dirname "$0")"
CFG=$1
NOMBRE=$(python3 -c "import json;print(json.load(open('$CFG'))['nombre'])")
DIR=trabajo/$NOMBRE/frames
mkdir -p $DIR
for intento in 1 2 3 4 5 6; do
  find $DIR -size 0 -delete 2>/dev/null
  python3 mastercutter.py $CFG >> trabajo_${NOMBRE}_render.log 2>&1
  TOTAL=$(python3 -c "import json;print(json.load(open('trabajo/$NOMBRE/eventos.json'))['frames'])")
  HECHOS=$(find $DIR -name '*.png' -size +0 | wc -l)
  echo "intento $intento: $HECHOS/$TOTAL"
  [ "$HECHOS" -ge "$TOTAL" ] && { echo RENDER_COMPLETO; break; }
done
