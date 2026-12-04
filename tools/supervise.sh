#!/usr/bin/env bash
# Keeps slicer renders alive: for each config, (re)starts slicer.py whenever it is
# not running and the video is not finished. Frames already rendered are kept,
# so a restart resumes where it stopped. Then rewrites the .txt (latest meta).
#   nohup tools/supervise.sh shorts/a.yaml shorts/b.yaml >> work/supervise.log 2>&1 &
cd "$(dirname "$0")/.." || exit 1
for cfg in "$@"; do
  name=$(python3 -c "import yaml,sys;print(yaml.safe_load(open(sys.argv[1]))['name'])" "$cfg")
  mkdir -p "work/$name"
  # soft-body configs (stage:) use shorts.py, cutter configs (grid:) use slicer.py
  script=$(python3 -c "import yaml,sys;print('shorts.py' if 'stage' in yaml.safe_load(open(sys.argv[1])) else 'slicer.py')" "$cfg")
  tries=0
  while [ ! -f "videos/$name/checks.json" ] || [ "videos/$name/checks.json" -ot "videos/$name/.started" ]; do
    if ! pgrep -f "$script $cfg" >/dev/null; then
      if [ -f "videos/$name/checks.json" ] && [ ! -f "videos/$name/.started" ]; then break; fi
      tries=$((tries + 1))
      if [ $tries -gt 8 ]; then echo "$(date -u) giving up on $cfg"; break; fi
      echo "$(date -u) start $cfg (attempt $tries)"
      nohup python3 $script "$cfg" >> "work/$name/render.log" 2>&1 &
      sleep 20
    fi
    sleep 60
  done
  if [ "$script" = slicer.py ]; then python3 slicer.py "$cfg" --txt-only > /dev/null 2>&1; fi
  echo "$(date -u) done $cfg"
done
echo "$(date -u) queue finished"
