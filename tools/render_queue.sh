#!/bin/bash
# Render the given short configs one after another (all CPU cores each).
cd "$(dirname "$0")/.."
for cfg in "$@"; do
  name=$(python3 -c "import yaml,sys;print(yaml.safe_load(open('$cfg'))['name'])")
  mkdir -p "work/$name"
  echo "=== $cfg $(date)" >> work/queue.log
  python3 shorts.py "$cfg" > "work/$name/render.log" 2>&1
  echo "=== done $cfg rc=$? $(date)" >> work/queue.log
done
