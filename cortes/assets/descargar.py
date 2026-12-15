"""Descarga los recursos CC0 de Poly Haven (HDRI de estudio y madera escaneada).
python assets/descargar.py"""
import json, os, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (asset-downloader)"}
abrir = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers=UA))
AQUI = os.path.dirname(os.path.abspath(__file__))
HDRIS = ["brown_photostudio_02", "studio_small_09"]
TEXTURAS = {"wood_table_001": ["Diffuse", "nor_gl", "Rough"], "kitchen_wood": ["Diffuse", "nor_gl", "Rough"]}

def bajar(url, dst):
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        return
    print("descargando", os.path.basename(dst))
    open(dst, "wb").write(abrir(url).read())

for h in HDRIS:
    d = json.load(abrir(f"https://api.polyhaven.com/files/{h}"))
    bajar(d["hdri"]["2k"]["exr"]["url"], os.path.join(AQUI, f"{h}_2k.exr"))
for t, mapas in TEXTURAS.items():
    d = json.load(abrir(f"https://api.polyhaven.com/files/{t}"))
    for m in mapas:
        url = d[m]["2k"]["jpg"]["url"] if "jpg" in d[m]["2k"] else d[m]["2k"]["png"]["url"]
        bajar(url, os.path.join(AQUI, f"{t}_{m}_2k.jpg"))
print("ok")
