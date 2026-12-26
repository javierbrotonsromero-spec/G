"""Writes shorts/egg_slicer.yaml (#64) from the countdown base and egg_slicer_base.yaml."""
import os, sys
import yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shorts import deep_merge

base = yaml.safe_load(open(os.path.join(ROOT, "shorts/countdown.yaml")))
for k in ("level_overrides", "burst"):
    base.pop(k)
base["stage"].pop("parts", None)
cfg = deep_merge(base, yaml.safe_load(open(os.path.join(ROOT, "shorts/egg_slicer_base.yaml"))))
with open(os.path.join(ROOT, "shorts/egg_slicer.yaml"), "w") as fh:
    fh.write("# #64: written by tools/egg_slicer_cfg.py from egg_slicer_base.yaml\n")
    yaml.safe_dump(cfg, fh, sort_keys=False, allow_unicode=True, width=1000)
