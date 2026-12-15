#!/bin/bash
# Cola completa: Shorts (retoma) -> portadas -> vídeo largo. Idempotente.
cd "$(dirname "$0")"
./cola.sh configs/sandia.json configs/kiwi.json configs/naranja.json
for n in sandia kiwi naranja; do
  [ -f salida/$n.mp4 ] && [ ! -f salida/portada_$n.jpg ] && python3 portada.py short $n
done
if [ -f salida/naranja.mp4 ] && [ ! -f salida/largo_sandia_kiwi_naranja.mp4 ]; then
  python3 largo.py sandia kiwi naranja --objetivo 170
fi
echo TODO_TERMINADO
