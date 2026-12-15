"""Monta el vídeo final a partir de los fotogramas renderizados.

python montar.py configs/sandia.json
 - reescala a 1080x1920 con enfoque suave
 - superpone contador de cortes, títulos con emoji y llamada a la acción
 - sintetiza el sonido ASMR sincronizado con trabajo/<nombre>/eventos.json
 - codifica H.264 + AAC en salida/<nombre>.mp4
"""
import glob
import json
import math
import os
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

AQUI = os.path.dirname(os.path.abspath(__file__))
W, H = 1080, 1920
FUENTE_NEGRA = next((p for p in ["/usr/share/fonts/opentype/inter/Inter-Black.otf", "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"] if os.path.exists(p)), None)
FUENTE_BOLD = next((p for p in ["/usr/share/fonts/opentype/inter/Inter-Bold.otf", "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf"] if os.path.exists(p)), FUENTE_NEGRA)
FUENTE_EMOJI = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
AMARILLO = (255, 212, 0)


def ease_out_back(t, s=1.7):
    t = max(0.0, min(1.0, t))
    return 1 + (s + 1) * (t - 1) ** 3 + s * (t - 1) ** 2


# ------------------------------------------------------------------ texto con emoji
_cache_emoji = {}


def emoji_img(ch, alto):
    key = (ch, alto)
    if key not in _cache_emoji:
        f = ImageFont.truetype(FUENTE_EMOJI, 109)
        im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((8, 8), ch, font=f, embedded_color=True)
        bb = im.getbbox() or (0, 0, 1, 1)
        im = im.crop(bb)
        _cache_emoji[key] = im.resize((int(im.width * alto / im.height), alto), Image.LANCZOS)
    return _cache_emoji[key]


def es_emoji(ch):
    return ord(ch) > 0x2600


def partes(texto):
    """'Giant *Watermelon* 🍉' -> [(txt, resaltado), ('🍉', 'emoji')]"""
    out, res, buf = [], False, ""
    for ch in texto:
        if ch == "*":
            if buf:
                out.append((buf, res)); buf = ""
            res = not res
        elif es_emoji(ch):
            if buf:
                out.append((buf, res)); buf = ""
            out.append((ch, "emoji"))
        elif ch == "️":
            continue
        else:
            buf += ch
    if buf:
        out.append((buf, res))
    return out


def render_linea(texto, tam, color=(255, 255, 255), contorno=6):
    """Devuelve una imagen RGBA con la línea (texto + emojis), con contorno y sombra."""
    f = ImageFont.truetype(FUENTE_NEGRA, tam)
    trozos = partes(texto)
    anchos = []
    for t, r in trozos:
        if r == "emoji":
            anchos.append(emoji_img(t, int(tam * 1.05)).width + int(tam * 0.12))
        else:
            anchos.append(int(f.getlength(t)))
    w = sum(anchos) + 2 * contorno + 20
    h = int(tam * 1.45) + 2 * contorno
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = contorno + 10
    base_y = contorno + int(tam * 0.1)
    for (t, r), aw in zip(trozos, anchos):
        if r == "emoji":
            e = emoji_img(t, int(tam * 1.05))
            im.alpha_composite(e, (x + int(tam * 0.08), base_y + int(tam * 0.02)))
        else:
            d.text((x, base_y), t, font=f, fill=AMARILLO if r else color, stroke_width=contorno, stroke_fill=(0, 0, 0, 255))
        x += aw
    sombra = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sombra.putalpha(im.getchannel("A").point(lambda a: int(a * 0.55)))
    sombra = sombra.filter(ImageFilter.GaussianBlur(8))
    final = Image.new("RGBA", (w + 12, h + 12), (0, 0, 0, 0))
    final.alpha_composite(sombra, (8, 10)); final.alpha_composite(im, (0, 0))
    return final


def pegar_centrado(base, img, cx, cy, escala=1.0, alpha=1.0):
    if escala <= 0.01 or alpha <= 0.01:
        return
    if abs(escala - 1) > 1e-3:
        img = img.resize((max(1, int(img.width * escala)), max(1, int(img.height * escala))), Image.LANCZOS)
    if alpha < 1:
        a = img.getchannel("A").point(lambda v: int(v * alpha)); img = img.copy(); img.putalpha(a)
    base.alpha_composite(img, (int(cx - img.width / 2), int(cy - img.height / 2)))


# ------------------------------------------------------------------ capas de interfaz
class Interfaz:
    def __init__(self, cfg, ev):
        self.cfg, self.ev = cfg, ev
        self.t_cortes = ev["t_cortes"]
        self.fin = ev["fin_cortes"]
        fr = ev["fruta"]
        self.textos = cfg.get("textos") or [
            [0.0, f"Giant *{fr}* {cfg.get('emoji', '😳')}"],
            [self.fin * 0.42, "Wait for the *last cut* 😳"],
        ]
        self.cache = {}
        self.f_num = ImageFont.truetype(FUENTE_NEGRA, 150)
        self.f_lbl = ImageFont.truetype(FUENTE_BOLD, 34)

    def linea(self, txt, tam):
        k = (txt, tam)
        if k not in self.cache:
            self.cache[k] = render_linea(txt, tam)
        return self.cache[k]

    def contador(self, base, t):
        n = sum(1 for tc in self.t_cortes if tc <= t)
        ultimo = max([tc for tc in self.t_cortes if tc <= t], default=-9)
        pop = 1 + 0.22 * math.exp(-(t - ultimo) * 14) if t - ultimo < 0.5 else 1.0
        k = ("num", n)
        if k not in self.cache:
            im = Image.new("RGBA", (420, 240), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
            s = str(n); w = self.f_num.getlength(s)
            d.text((210 - w / 2, 10), s, font=self.f_num, fill=(255, 255, 255), stroke_width=5, stroke_fill=(0, 0, 0))
            lbl = "C U T S"; wl = self.f_lbl.getlength(lbl)
            d.text((210 - wl / 2, 182), lbl, font=self.f_lbl, fill=(255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0))
            sh = Image.new("RGBA", im.size, (0, 0, 0, 0)); sh.putalpha(im.getchannel("A").point(lambda a: int(a * 0.5)))
            sh = sh.filter(ImageFilter.GaussianBlur(10))
            out = Image.new("RGBA", im.size, (0, 0, 0, 0)); out.alpha_composite(sh, (0, 6)); out.alpha_composite(im)
            self.cache[k] = out
        pegar_centrado(base, self.cache[k], W / 2, 215, pop)

    def titulo(self, base, t):
        if t > self.fin + 0.35:
            return
        actual, t0 = None, 0
        for ts, txt in self.textos:
            if t >= ts:
                actual, t0 = txt, ts
        if actual is None:
            return
        img = self.linea(actual, 74)
        e = ease_out_back((t - t0) / 0.35) if t - t0 < 0.35 else 1.0
        fade = 1.0 if t < self.fin else max(0.0, 1 - (t - self.fin) / 0.35)
        # franja translúcida detrás del texto
        banda = Image.new("RGBA", (W, img.height + 18), (0, 0, 0, int(95 * fade)))
        base.alpha_composite(banda, (0, int(420 - banda.height / 2)))
        pegar_centrado(base, img, W / 2, 420, 0.75 + 0.25 * e, fade)

    def cta(self, base, t):
        t0 = self.fin + 0.45
        if t < t0:
            return
        u = (t - t0) / 0.4
        k = "cta"
        if k not in self.cache:
            txt = self.cfg.get("cta", "Like = *10 more cuts* next time")
            linea = render_linea(txt, 58, contorno=0)
            pw, ph = linea.width + 150, 128
            im = Image.new("RGBA", (pw, ph), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
            d.rounded_rectangle((0, 0, pw - 1, ph - 1), radius=ph // 2, fill=(14, 14, 16, 235))
            im.alpha_composite(linea, (128, (ph - linea.height) // 2 + 4))
            self.cache[k] = im
        pill = self.cache[k]
        cy = 1500
        pegar_centrado(base, pill, W / 2, cy, 0.6 + 0.4 * ease_out_back(u), min(1, u * 2))
        # pulgar que "pulsa" en bucle
        fase = (t - t0) % 1.2
        pulsa = 1 - 0.18 * math.exp(-((fase - 0.6) ** 2) / 0.006)
        x_icono = W / 2 - pill.width / 2 * (0.6 + 0.4 * ease_out_back(u)) + 70
        circulo = Image.new("RGBA", (112, 112), (0, 0, 0, 0))
        dc = ImageDraw.Draw(circulo)
        roja = fase > 0.6
        dc.ellipse((0, 0, 111, 111), fill=(255, 48, 64, 255) if roja else (255, 255, 255, 255))
        e = emoji_img("👍", 64)
        circulo.alpha_composite(e, ((112 - e.width) // 2, (112 - e.height) // 2 - 2))
        pegar_centrado(base, circulo, x_icono, cy, pulsa * (0.6 + 0.4 * ease_out_back(u)), min(1, u * 2))

    def dibujar(self, base, t):
        self.contador(base, t)
        self.titulo(base, t)
        self.cta(base, t)


# ------------------------------------------------------------------ sonido ASMR
SR = 48000


def sintetizar(ev, dur, semilla=7):
    rng = np.random.default_rng(semilla)
    n = int(dur * SR) + SR
    L = np.zeros(n); R = np.zeros(n)

    def add(t, sig, pan=0.0, g=1.0):
        i = int(t * SR)
        if i >= n or i < 0:
            return
        j = min(n, i + len(sig)); s = sig[:j - i] * g
        L[i:j] += s * math.cos((pan + 1) * math.pi / 4) * 1.41
        R[i:j] += s * math.sin((pan + 1) * math.pi / 4) * 1.41

    def T(d):
        return np.arange(int(d * SR)) / SR

    def biquad_bp(x, f0, q):
        w0 = 2 * math.pi * f0 / SR; al = math.sin(w0) / (2 * q)
        b0, b1, b2 = al, 0, -al; a0, a1, a2 = 1 + al, -2 * math.cos(w0), 1 - al
        y = np.zeros_like(x); x1 = x2 = y1 = y2 = 0.0
        for i in range(len(x)):
            yi = (b0 * x[i] + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2) / a0
            x2, x1, y2, y1 = x1, x[i], y1, yi; y[i] = yi
        return y

    def lp(x, k):
        y = np.empty_like(x); a = 0.0
        for i in range(len(x)):
            a += (x[i] - a) * k; y[i] = a
        return y

    def crujido(dur_s, fuerza):
        """Corteza que cruje: granos aleatorios filtrados 2-6 kHz."""
        t = T(dur_s); m = len(t)
        granos = np.zeros(m)
        for _ in range(int(60 * dur_s * 10)):
            i = rng.integers(0, m); a = rng.uniform(0.3, 1.0)
            ln = rng.integers(20, 120)
            seg = rng.uniform(-1, 1, ln) * np.exp(-np.arange(ln) / (ln / 4)) * a
            granos[i:i + ln] += seg[:m - i]
        s = biquad_bp(granos, rng.uniform(2800, 4200), 0.9) * 2.2
        env = np.minimum(1, t / 0.004) * np.exp(-t / (dur_s * 0.6))
        return s * env * fuerza

    def jugoso(dur_s, fuerza):
        """Hoja atravesando la pulpa: ruido húmedo con resonancia que se mueve."""
        t = T(dur_s); m = len(t)
        ruido = rng.uniform(-1, 1, m)
        mod = 0.5 + 0.5 * np.sin(2 * np.pi * rng.uniform(25, 45) * t + rng.uniform(0, 6))
        s = biquad_bp(ruido, rng.uniform(1300, 1900), 1.4) * (0.6 + 0.6 * mod)
        s += lp(ruido, 0.06) * 0.8
        env = np.minimum(1, t / 0.01) * np.clip((dur_s - t) / 0.03, 0, 1)
        return s * env * fuerza * 0.6

    def golpe_tabla():
        t = T(0.25)
        s = (np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.045) + 0.5 * np.sin(2 * np.pi * 430 * t) * np.exp(-t / 0.025)
             + 0.25 * np.sin(2 * np.pi * 870 * t) * np.exp(-t / 0.012))
        click = rng.uniform(-1, 1, len(t)) * np.exp(-t / 0.002) * 0.8
        return (s + click) * 0.75

    def caida():
        t = T(0.3)
        thud = np.sin(2 * np.pi * np.cumsum(70 + 80 * np.exp(-t / 0.03)) / SR) * np.exp(-t / 0.07)
        slap = lp(rng.uniform(-1, 1, len(t)), 0.25) * np.exp(-t / 0.035) * 1.4
        return (thud * 0.9 + slap) * 0.55

    def gota():
        t = T(0.08); f = rng.uniform(1400, 2400) * np.exp(-t / 0.03)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.02) * 0.12

    def pop():
        t = T(0.18); f = 500 + 900 * (1 - np.exp(-t / 0.02))
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.05) * 0.35

    eventos = ev["eventos"]
    entra = {e["k"]: e["t"] for e in eventos if e["tipo"] == "entra"}
    golpe = {e["k"]: e["t"] for e in eventos if e["tipo"] == "golpe"}
    n_c = len(golpe)
    for k in range(n_c):
        pan = 0.25 - 0.5 * k / max(1, n_c - 1)
        fz = 0.8 + 0.4 * math.sin(math.pi * k / max(1, n_c - 1))       # más fuerte en el centro (rodajas grandes)
        te, tg = entra[k], golpe[k]
        add(te, crujido(0.09, fz), pan, 1.0)
        add(te + 0.02, jugoso(max(0.04, tg - te - 0.01), fz), pan)
        add(tg, golpe_tabla(), pan, 0.9)
    for e in eventos:
        if e["tipo"] == "cae":
            add(e["t"], caida(), 0.35, 0.8)
        elif e["tipo"] == "gota":
            add(e["t"], gota(), rng.uniform(-0.6, 0.6))
    add(ev["fin_cortes"] + 0.45, pop(), 0, 1.0)
    # tono de sala muy suave (evita silencio digital)
    room = lp(rng.uniform(-1, 1, n), 0.02) * 0.012
    L += room; R += room
    st = np.stack([L, R], 1)[: int(dur * SR)]
    st /= max(1e-9, np.abs(st).max()) / 0.89
    return st


def escribir_wav(path, st):
    w = wave.open(path, "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(st, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()


# ------------------------------------------------------------------ principal
def main():
    cfg = json.load(open(sys.argv[1]))
    nombre = cfg["nombre"]
    base = os.path.join(AQUI, "trabajo", nombre)
    ev = json.load(open(os.path.join(base, "eventos.json")))
    frames = sorted(glob.glob(os.path.join(base, "frames", "*.png")))
    frames = [f for f in frames if os.path.getsize(f) > 0]
    fps = ev["fps"]
    dur = len(frames) / fps
    os.makedirs(os.path.join(AQUI, "salida"), exist_ok=True)
    wav = os.path.join(base, "audio.wav")
    escribir_wav(wav, sintetizar(ev, dur))
    out = os.path.join(AQUI, "salida", f"{nombre}.mp4")
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                           "-i", wav, "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    ui = Interfaz(cfg, ev)
    for i, f in enumerate(frames):
        t = i / fps
        im = Image.open(f).convert("RGB")
        if im.size != (W, H):
            im = im.resize((W, H), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.6, percent=55, threshold=2))
        lienzo = im.convert("RGBA")
        ui.dibujar(lienzo, t)
        ff.stdin.write(lienzo.convert("RGB").tobytes())
    ff.stdin.close(); ff.wait()
    print("listo:", out, f"{dur:.2f}s")


if __name__ == "__main__":
    main()
