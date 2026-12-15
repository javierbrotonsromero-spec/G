"""Montaje MasterCutter: fotogramas -> MP4 final 1080x1920 a 60 fps con textos y sonido.

python mc_montar.py configs/mc_naranja.json

Zona segura Shorts/TikTok: nada en el 20 % inferior (y > 1536) ni en la franja
derecha (x > 900). El contador va arriba centrado y hace "pop" (1.0 -> 1.15 -> 1.0
en 6 fotogramas) en el fotograma exacto en que el filo atraviesa el objeto.
"""
import glob
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import montar as M

AQUI = os.path.dirname(os.path.abspath(__file__))
W, H = 1080, 1920
AMARILLO = (255, 210, 63)          # #FFD23F
M.AMARILLO = AMARILLO
X_TEXTO = 465                       # centro de los textos (lejos de la franja de botones)
ANCHO_MAX = 820
Y_SEGURO = int(H * 0.8)             # límite superior del 20 % inferior


def ajustar(img, ancho_max=ANCHO_MAX):
    if img.width <= ancho_max:
        return img
    k = ancho_max / img.width
    return img.resize((int(img.width * k), int(img.height * k)), Image.LANCZOS)


class Textos:
    def __init__(self, cfg, ev):
        self.cfg, self.ev = cfg, ev
        self.fps = ev["fps"]
        self.f_golpe = [int(round(t * self.fps)) for t in ev["t_cortes"]]
        self.dur = ev["duracion"]
        self.cache = {}
        self.f_num = ImageFont.truetype(M.FUENTE_NEGRA, 160)
        self.f_lbl = ImageFont.truetype(M.FUENTE_NEGRA, 40)
        obj = cfg.get("objeto", ev["fruta"])
        self.bloques = [
            (0.0, 4.0, f"Giant *{obj}* 😳", 360),
            (4.0, 8.0, "Have you ever tried it? 👇", 360),
        ]
        t_cta = max(8.2, self.dur - 4.0)
        self.cta = [(t_cta, t_cta + 2.0, "Like = *10 more cuts* next time"),
                    (t_cta + 2.0, self.dur + 1, "Comment what to cut next 👇")]

    def linea(self, txt, tam, contorno=8):
        k = (txt, tam, contorno)
        if k not in self.cache:
            self.cache[k] = ajustar(M.render_linea(txt, tam, contorno=contorno))
        return self.cache[k]

    def contador(self, base, f):
        n = sum(1 for g in self.f_golpe if g <= f)
        ult = max([g for g in self.f_golpe if g <= f], default=-99)
        df = f - ult
        esc = 1 + 0.15 * math.sin(math.pi * df / 5) if 0 <= df <= 5 else 1.0
        k = ("n", n)
        if k not in self.cache:
            im = Image.new("RGBA", (520, 290), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
            s = str(n); w = self.f_num.getlength(s)
            d.text((260 - w / 2, 0), s, font=self.f_num, fill=(255, 255, 255), stroke_width=4, stroke_fill=(20, 20, 20))
            lbl = "C U T S"; wl = self.f_lbl.getlength(lbl)
            d.text((260 - wl / 2, 200), lbl, font=self.f_lbl, fill=(255, 255, 255), stroke_width=3, stroke_fill=(20, 20, 20))
            sh = Image.new("RGBA", im.size, (0, 0, 0, 0)); sh.putalpha(im.getchannel("A").point(lambda a: int(a * 0.55)))
            sh = sh.filter(ImageFilter.GaussianBlur(12))
            out = Image.new("RGBA", (im.width, im.height + 20), (0, 0, 0, 0)); out.alpha_composite(sh, (0, 10)); out.alpha_composite(im)
            self.cache[k] = out
        M.pegar_centrado(base, self.cache[k], W / 2, 200, esc)

    def titulos(self, base, t):
        for t0, t1, txt, y in self.bloques:
            if t0 <= t < t1:
                img = self.linea(txt, 80)
                e = M.ease_out_back((t - t0) / 0.3) if t - t0 < 0.3 else 1.0
                fade = min(1.0, (t1 - t) / 0.2)
                M.pegar_centrado(base, img, X_TEXTO, y + 30, 0.8 + 0.2 * e, max(0, fade))

    def llamadas(self, base, t):
        for t0, t1, txt in self.cta:
            if not (t0 <= t < t1):
                continue
            k = ("cta", txt)
            if k not in self.cache:
                linea = M.render_linea(txt, 49, contorno=0)
                pw = min(ANCHO_MAX, linea.width + 150 if "Like" in txt else linea.width + 70); ph = 124
                linea = ajustar(linea, pw - (150 if "Like" in txt else 70))
                im = Image.new("RGBA", (pw, ph), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
                d.rounded_rectangle((0, 0, pw - 1, ph - 1), radius=ph // 2, fill=(14, 14, 16, 232))
                x0 = 125 if "Like" in txt else 35
                im.alpha_composite(linea, (x0, (ph - linea.height) // 2 + 3))
                self.cache[k] = im
            pill = self.cache[k]
            u = (t - t0) / 0.35
            esc = 0.6 + 0.4 * M.ease_out_back(u)
            cy = Y_SEGURO - 110                  # encima del 20 % inferior
            M.pegar_centrado(base, pill, X_TEXTO, cy, esc, min(1, u * 2))
            if "Like" in txt:
                fase = (t - t0) % 1.0
                pulsa = 1 - 0.18 * math.exp(-((fase - 0.5) ** 2) / 0.005)
                c = Image.new("RGBA", (110, 110), (0, 0, 0, 0)); dc = ImageDraw.Draw(c)
                dc.ellipse((0, 0, 109, 109), fill=(255, 48, 64, 255) if fase > 0.5 else (255, 255, 255, 255))
                e = M.emoji_img("👍", 62); c.alpha_composite(e, ((110 - e.width) // 2, (110 - e.height) // 2 - 2))
                M.pegar_centrado(base, c, X_TEXTO - pill.width / 2 * esc + 66 * esc, cy, pulsa * esc, min(1, u * 2))

    def dibujar(self, base, f):
        t = f / self.fps
        self.contador(base, f)
        self.titulos(base, t)
        self.llamadas(base, t)


def whoosh(dur=0.45, seed=5):
    rng = np.random.default_rng(seed)
    n = int(dur * M.SR); t = np.arange(n) / M.SR
    x = rng.uniform(-1, 1, n)
    y = np.zeros(n); a = 0.0
    for i in range(n):
        k = 0.02 + 0.5 * (t[i] / dur) ** 2
        a += (x[i] - a) * k; y[i] = a
    env = np.sin(np.pi * t / dur) ** 2
    return y * env * 0.9


def main():
    cfg = json.load(open(sys.argv[1]))
    nombre = cfg["nombre"]
    base = os.path.join(AQUI, "trabajo", nombre)
    ev = json.load(open(os.path.join(base, "eventos.json")))
    frames = sorted(f for f in glob.glob(os.path.join(base, "frames", "*.png")) if os.path.getsize(f) > 0)
    fps = ev["fps"]
    dur = len(frames) / fps
    # sonido: ASMR sincronizado + whoosh del bucle; la cola se pliega al inicio
    st = M.sintetizar(ev, dur + 1.0)
    N = int(dur * M.SR)
    wh = whoosh()
    i0 = N - int(len(wh) * 0.6)
    j = min(len(st), i0 + len(wh))
    st[i0:j, 0] += wh[: j - i0]; st[i0:j, 1] += wh[: j - i0]
    cola = st[N:].copy(); st = st[:N]; st[: len(cola)] += cola[:N]
    st /= max(1e-9, np.abs(st).max()) / 0.89
    wav = os.path.join(base, "audio.wav"); M.escribir_wav(wav, st)
    os.makedirs(os.path.join(AQUI, "salida"), exist_ok=True)
    out = os.path.join(AQUI, "salida", f"{nombre}.mp4")
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                           "-i", wav, "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    tx = Textos(cfg, ev)
    for f, fp in enumerate(frames):
        im = Image.open(fp).convert("RGB")
        if im.size != (W, H):
            im = im.resize((W, H), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.8, percent=60, threshold=2))
        lz = im.convert("RGBA")
        tx.dibujar(lz, f)
        ff.stdin.write(lz.convert("RGB").tobytes())
    ff.stdin.close(); ff.wait()
    print("listo:", out, f"{dur:.2f}s")


if __name__ == "__main__":
    main()
