"""Textos de miniaturas.

python portada.py largo   [render_3d.png] [salida.jpg]   -> miniatura 1280x720 del vídeo largo
python portada.py short <nombre> [segundo]              -> portada 1080x1920 del Short (desde sus fotogramas)
"""
import glob
import json
import os
import sys

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

import montar as M

AQUI = os.path.dirname(os.path.abspath(__file__))


def realzar(im, sat=1.18, con=1.08):
    im = ImageEnhance.Color(im).enhance(sat)
    return ImageEnhance.Contrast(im).enhance(con)


def vineta(im, fuerza=0.45):
    w, h = im.size
    g = Image.radial_gradient("L").resize((w, h))
    mask = g.point(lambda v: int(min(255, max(0, (v - 110) * 2.2)) * fuerza))
    negro = Image.new("RGBA", (w, h), (0, 0, 0, 255)); negro.putalpha(mask)
    out = im.convert("RGBA"); out.alpha_composite(negro)
    return out


def miniatura_largo(src, dst):
    im = Image.open(src).convert("RGB").resize((1280, 720), Image.LANCZOS)
    im = vineta(realzar(im), 0.5)
    t1 = M.render_linea("GIANT FRUIT", 118, contorno=10)
    t2 = M.render_linea("*vs KNIFE* 🔪", 104, contorno=10)
    M.pegar_centrado(im, t1, 640, 92)
    M.pegar_centrado(im, t2, 640, 205)
    im.convert("RGB").save(dst, quality=95)
    print("miniatura:", dst)


def portada_short(nombre, seg=None):
    cfg = json.load(open(os.path.join(AQUI, "configs", nombre + ".json")))
    ev = json.load(open(os.path.join(AQUI, "trabajo", nombre, "eventos.json")))
    frames = sorted(f for f in glob.glob(os.path.join(AQUI, "trabajo", nombre, "frames", "*.png")) if os.path.getsize(f) > 0)
    t = seg if seg is not None else ev["t_cortes"][min(len(ev["t_cortes"]) - 1, int(len(ev["t_cortes"]) * 0.55))]
    f = frames[min(len(frames) - 1, int(t * ev["fps"]))]
    im = Image.open(f).convert("RGB").resize((1080, 1920), Image.LANCZOS).filter(ImageFilter.UnsharpMask(1.6, 55, 2))
    im = vineta(realzar(im), 0.35)
    M.pegar_centrado(im, M.render_linea("GIANT", 120, contorno=10), 540, 300)
    M.pegar_centrado(im, M.render_linea(f"*{ev['fruta'].upper()}* {cfg.get('emoji', '')}", 118, contorno=10), 540, 450)
    n = ev["cortes"]
    M.pegar_centrado(im, M.render_linea(f"vs {n} CUTS 🔪", 92, contorno=8), 540, 1620)
    dst = os.path.join(AQUI, "salida", f"portada_{nombre}.jpg")
    im.convert("RGB").save(dst, quality=95)
    print("portada:", dst)


if __name__ == "__main__":
    if sys.argv[1] == "largo":
        src = sys.argv[2] if len(sys.argv) > 2 else os.path.join(AQUI, "salida", "miniatura_largo_3d.png")
        dst = sys.argv[3] if len(sys.argv) > 3 else os.path.join(AQUI, "salida", "miniatura_largo.jpg")
        miniatura_largo(src, dst)
    else:
        portada_short(sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else None)
