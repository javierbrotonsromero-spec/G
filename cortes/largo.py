"""Vídeo largo horizontal (1920x1080) a partir de Shorts ya renderizados.

python largo.py sandia kiwi naranja [--objetivo 600] [--salida salida/largo.mp4]

Para cada Short usa sus fotogramas sin textos (trabajo/<nombre>/frames) y añade:
  tarjeta de ronda -> pasada normal -> cámara lenta x0.5 -> ultra lenta x0.25 del final
Con paneles laterales (fruta, ronda, contador de cortes, velocidad), fondo
desenfocado, intro, cierre y sonido ASMR re-sincronizado para cada velocidad.
Si con los Shorts dados no se llega al objetivo, añade pasadas extra en
cámara lenta (x0.33) hasta acercarse.
"""
import argparse
import glob
import json
import math
import os
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import montar as M

AQUI = os.path.dirname(os.path.abspath(__file__))
W, H = 1920, 1080
FPS = 30
FG_W, FG_H = 608, 1080


def fuente(tam, negra=True):
    return ImageFont.truetype(M.FUENTE_NEGRA if negra else M.FUENTE_BOLD, tam)


def texto_img(txt, tam, color=(255, 255, 255), negra=True, tracking=0):
    f = fuente(tam, negra)
    w = int(f.getlength(txt) + tracking * len(txt)) + 20
    im = Image.new("RGBA", (w, int(tam * 1.4)), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    x = 10
    for ch in (txt if tracking else [txt]):
        d.text((x, 4), ch, font=f, fill=color)
        x += f.getlength(ch) + tracking
    return im


# ------------------------------------------------------------------ fuentes de fotogramas
def leer_frames(nombre, vel=1.0, t0=0.0, t1=None):
    """Devuelve un generador de imágenes PIL (720x1280) a 30 fps de salida,
    ralentizando con interpolación de movimiento si vel < 1."""
    d = os.path.join(AQUI, "trabajo", nombre, "frames")
    archivos = sorted(f for f in glob.glob(os.path.join(d, "*.png")) if os.path.getsize(f) > 0)
    n = len(archivos)
    t1 = n / FPS if t1 is None else min(t1, n / FPS)
    a, b = int(t0 * FPS), int(t1 * FPS)
    if vel >= 0.999:
        for f in archivos[a:b]:
            yield Image.open(f).convert("RGB")
        return
    fps_int = FPS / vel
    w, h = Image.open(archivos[0]).size
    cmd = ["ffmpeg", "-v", "error", "-framerate", str(FPS), "-start_number", str(a + 1), "-i", os.path.join(d, "%04d.png"),
           "-frames:v", str(b - a), "-vf", f"minterpolate=fps={fps_int:.4f}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    tam = w * h * 3
    while True:
        buf = p.stdout.read(tam)
        if len(buf) < tam:
            break
        yield Image.frombuffer("RGB", (w, h), buf)
    p.wait()


# ------------------------------------------------------------------ composición
class Composicion:
    def __init__(self):
        self.cache = {}

    def base(self, fr):
        bg = fr.resize((54, 96), Image.BILINEAR).resize((W, int(W * 96 / 54)), Image.BILINEAR)
        top = (bg.height - H) // 2
        bg = bg.crop((0, top, W, top + H)).filter(ImageFilter.GaussianBlur(6))
        bg = Image.blend(bg, Image.new("RGB", (W, H), (0, 0, 0)), 0.45)
        fg = fr.resize((FG_W, FG_H), Image.LANCZOS)
        bg.paste(fg, ((W - FG_W) // 2, 0))
        lienzo = bg.convert("RGBA")
        if "sombra" not in self.cache:
            g = Image.linear_gradient("L").rotate(90, expand=True).resize((30, H))
            izq = Image.merge("RGBA", (*Image.new("RGB", (30, H)).split(), g.point(lambda v: int(v * 0.47))))
            self.cache["sombra"] = (izq, izq.transpose(Image.FLIP_LEFT_RIGHT))
        izq, der = self.cache["sombra"]
        lienzo.alpha_composite(der, ((W - FG_W) // 2 - 30, 0)); lienzo.alpha_composite(izq, ((W + FG_W) // 2, 0))
        return lienzo

    def panel_izq(self, lienzo, fruta, emoji, ronda, total):
        k = ("izq", fruta, ronda)
        if k not in self.cache:
            im = Image.new("RGBA", (560, 520), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
            e = M.emoji_img(emoji, 170); im.alpha_composite(e, ((560 - e.width) // 2, 0))
            t1 = texto_img("GIANT", 46, (255, 255, 255), True, 6); im.alpha_composite(t1, ((560 - t1.width) // 2, 200))
            t2 = texto_img(fruta.upper(), 70, M.AMARILLO); im.alpha_composite(t2, ((560 - t2.width) // 2, 255))
            t3 = texto_img(f"ROUND {ronda}/{total}", 36, (200, 200, 205), False, 4); im.alpha_composite(t3, ((560 - t3.width) // 2, 370))
            self.cache[k] = im
        lienzo.alpha_composite(self.cache[k], (((W - FG_W) // 2 - 560) // 2, 280))

    def panel_der(self, lienzo, cortes, etiqueta, pop):
        k = ("num", cortes)
        if k not in self.cache:
            im = Image.new("RGBA", (560, 300), (0, 0, 0, 0))
            t = texto_img(str(cortes), 190); im.alpha_composite(t, ((560 - t.width) // 2, 0))
            l = texto_img("CUTS", 40, (220, 220, 225), False, 10); im.alpha_composite(l, ((560 - l.width) // 2, 240))
            self.cache[k] = im
        x0 = (W + FG_W) // 2 + ((W - FG_W) // 2 - 560) // 2
        M.pegar_centrado(lienzo, self.cache[k], x0 + 280, 420, pop)
        if etiqueta:
            k2 = ("et", etiqueta)
            if k2 not in self.cache:
                t = texto_img(etiqueta, 40, (0, 0, 0), True, 3)
                pill = Image.new("RGBA", (t.width + 50, 84), (0, 0, 0, 0))
                ImageDraw.Draw(pill).rounded_rectangle((0, 0, pill.width - 1, 83), radius=42, fill=(255, 212, 0, 255))
                pill.alpha_composite(t, (25, 14)); self.cache[k2] = pill
            M.pegar_centrado(lienzo, self.cache[k2], x0 + 280, 700)

    def tarjeta(self, lienzo, lineas, u):
        """Texto grande centrado (intro, rondas, cierre). u = progreso 0-1 de la tarjeta."""
        velo = Image.new("RGBA", (W, H), (0, 0, 0, int(150 * min(1, u * 4, (1 - u) * 4 + 0.2))))
        lienzo.alpha_composite(velo)
        alturas = [int(t * 1.55) for _, t in lineas]
        y = H // 2 - sum(alturas) // 2 + alturas[0] // 2
        for i, (txt, tam) in enumerate(lineas):
            k = ("tj", txt, tam)
            if k not in self.cache:
                self.cache[k] = M.render_linea(txt, tam)
            e = M.ease_out_back(min(1, max(0, (u - 0.05 * i) * 3)))
            M.pegar_centrado(lienzo, self.cache[k], W / 2, y, 0.7 + 0.3 * e, min(1, e * 1.5))
            if i + 1 < len(lineas):
                y += (alturas[i] + alturas[i + 1]) // 2


def frame_en(s, t):
    t = max(0.0, min(t, s["dur"] - 2.0 / FPS))
    return next(leer_frames(s["nom"], 1.0, t, t + 2.0 / FPS))


# ------------------------------------------------------------------ audio por segmento
def audio_segmento(ev, vel, t0, t1, semilla):
    """ASMR para el tramo [t0, t1] del Short reproducido a velocidad vel."""
    evs = []
    for e in ev["eventos"]:
        if t0 <= e["t"] <= t1:
            evs.append({**e, "t": (e["t"] - t0) / vel})
    sub = {**ev, "eventos": evs, "fin_cortes": 1e9}
    dur = (t1 - t0) / vel
    st = M.sintetizar(sub, dur + 0.5, semilla)[: int(dur * M.SR)]
    return st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("nombres", nargs="+")
    ap.add_argument("--objetivo", type=float, default=600)
    ap.add_argument("--salida", default=None)
    args = ap.parse_args()
    shorts = []
    for nom in args.nombres:
        cfg = json.load(open(os.path.join(AQUI, "configs", nom + ".json")))
        ev = json.load(open(os.path.join(AQUI, "trabajo", nom, "eventos.json")))
        nfr = len([f for f in glob.glob(os.path.join(AQUI, "trabajo", nom, "frames", "*.png")) if os.path.getsize(f) > 0])
        shorts.append({"nom": nom, "cfg": cfg, "ev": ev, "dur": nfr / FPS})

    # ---------------- plan de segmentos
    plan = [("intro", None, 0, 0, 3.5)]
    for i, s in enumerate(shorts):
        fin = s["ev"]["fin_cortes"]
        plan += [("ronda", i, 0, 0, 2.5),
                 ("clip", i, 1.0, 0.0, s["dur"]),
                 ("clip", i, 0.5, 0.0, min(s["dur"], fin + 1.2)),
                 ("clip", i, 0.25, max(0, fin - 2.4), min(s["dur"], fin + 0.9))]
    dur_plan = lambda p: sum(x[4] if x[0] in ("intro", "ronda", "cierre") else (x[4] - x[3]) / x[2] for x in p)
    extra = 0
    while dur_plan(plan) + 6 < args.objetivo and extra < 50:     # relleno: pasadas extra lentas
        s = shorts[extra % len(shorts)]
        plan.append(("clip", extra % len(shorts), 0.33, 0.0, min(s["dur"], s["ev"]["fin_cortes"] + 1.0)))
        extra += 1
    plan.append(("cierre", None, 0, 0, 6.0))
    total = dur_plan(plan)
    print(f"plan: {len(plan)} segmentos, {total / 60:.1f} min (objetivo {args.objetivo / 60:.1f})")

    out = args.salida or os.path.join(AQUI, "salida", "largo_" + "_".join(args.nombres) + ".mp4")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    wavs = []
    comp = Composicion()
    vid_tmp = out + ".video.mp4"
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", vid_tmp], stdin=subprocess.PIPE)
    ultimo = None
    sem = 11
    for tipo, i, vel, t0, t1 in plan:
        sem += 1
        if tipo in ("intro", "ronda", "cierre"):
            d = t1
            if tipo == "intro":
                fondo = frame_en(shorts[0], 4.0)
                mins = max(1, round(total / 60))
                lineas = [(f"*{mins} MINUTE{'S' if mins > 1 else ''}* of", 64), ("GIANT FRUIT vs KNIFE 🔪", 84), ("Sound ON 🔊", 52)]
            elif tipo == "ronda":
                s = shorts[i]; fondo = frame_en(s, 0.0)
                lineas = [(f"ROUND {i + 1}", 60), (f"Giant *{s['ev']['fruta']}* {s['cfg'].get('emoji', '')}", 96)]
            else:
                fondo = ultimo or frame_en(shorts[-1], 0.0)
                lineas = [("Which one was the", 64), ("*most satisfying*? 👇", 84), ("Subscribe for daily cuts 🔪", 52)]
            base = comp.base(fondo)
            n = int(d * FPS)
            for k in range(n):
                lz = base.copy(); comp.tarjeta(lz, lineas, k / n)
                ff.stdin.write(lz.convert("RGB").tobytes())
            st = np.zeros((n * M.SR // FPS, 2))
            if tipo != "cierre":
                tt = np.arange(int(0.6 * M.SR)) / M.SR
                whoosh = np.random.default_rng(sem).uniform(-1, 1, len(tt)) * np.sin(np.pi * tt / 0.6) ** 2 * 0.12
                st[: len(tt), 0] += whoosh; st[: len(tt), 1] += whoosh
            wavs.append(st)
            continue
        s = shorts[i]
        ev = s["ev"]
        etiqueta = {1.0: "", 0.5: "SLOW MOTION ×0.5", 0.33: "SLOW MOTION ×0.33", 0.25: "ULTRA SLOW ×0.25"}.get(vel, "")
        n_out = 0
        for fr in leer_frames(s["nom"], vel, t0, t1):
            t_src = t0 + n_out / FPS * vel
            lz = comp.base(fr)
            cortes = sum(1 for tc in ev["t_cortes"] if tc <= t_src)
            ult = max([tc for tc in ev["t_cortes"] if tc <= t_src], default=-9)
            pop = 1 + 0.18 * math.exp(-(t_src - ult) / vel * 14) if (t_src - ult) / vel < 0.5 else 1.0
            comp.panel_izq(lz, ev["fruta"], s["cfg"].get("emoji", "🔪"), i + 1, len(shorts))
            comp.panel_der(lz, cortes, etiqueta, pop)
            ff.stdin.write(lz.convert("RGB").tobytes())
            n_out += 1
            ultimo = fr
        st = audio_segmento(ev, vel, t0, t0 + n_out / FPS * vel, sem)
        need = n_out * M.SR // FPS
        if len(st) < need:
            st = np.vstack([st, np.zeros((need - len(st), 2))])
        wavs.append(st[:need])
        print(f"  {s['nom']} x{vel}: {n_out / FPS:.1f}s")
    ff.stdin.close(); ff.wait()
    audio = np.vstack(wavs)
    # fundido final
    f = int(2.0 * M.SR); audio[-f:] *= np.linspace(1, 0, f)[:, None]
    wav = out + ".wav"; M.escribir_wav(wav, audio)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", vid_tmp, "-i", wav, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-shortest", "-movflags", "+faststart", out], check=True)
    os.remove(vid_tmp); os.remove(wav)
    print("listo:", out)


if __name__ == "__main__":
    main()
