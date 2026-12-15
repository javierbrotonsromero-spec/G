"""Librería de objetos de línea (trazo blanco fino, sin relleno) y el personaje.

Cada objeto es una función dibujar(ctx, p) que dibuja en coordenadas locales a
escala 1. Salvo que se indique, el origen (0, 0) es el CENTRO INFERIOR del
objeto (se apoya en el suelo) y el dibujo crece hacia arriba (y negativa).
Los objetos marcados como "centrado" tienen el origen en su centro.
`p` son parámetros opcionales del JSON (p. ej. horas del reloj, progreso de la
gráfica, brillo de la pantalla...).
"""
import math
from .base import grosor, rect_redondeado, fuente, texto, BLANCO

TRAZO = 2.6          # px de salida
CENTRADOS = {"reloj", "grafica", "bombilla", "calendario", "mancuerna", "bateria", "movil_grande"}


def _linea(ctx, *pts):
    ctx.move_to(*pts[0])
    for p in pts[1:]:
        ctx.line_to(*p)


def _trazar(ctx, a=0.95, px=TRAZO):
    ctx.set_source_rgba(1, 1, 1, a)
    ctx.set_line_width(grosor(ctx, px))
    ctx.set_line_cap(1)   # round
    ctx.set_line_join(1)  # round
    ctx.stroke()


def _brillo(ctx, x, y, r, a):
    """Halo de luz suave (para pantallas encendidas, bombillas...)."""
    import cairo
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, 1, 1, 1, a)
    g.add_color_stop_rgba(1, 1, 1, 1, 0)
    ctx.set_source(g)
    ctx.arc(x, y, r, 0, 2 * math.pi)
    ctx.fill()


# ------------------------------------------------------------------ muebles
def sofa(ctx, p):
    w, h = 420, 190
    rect_redondeado(ctx, -w / 2 + 40, -h, w - 80, 110, 22)             # respaldo
    rect_redondeado(ctx, -w / 2 + 40, -96, w - 80, 56, 14)             # asiento
    rect_redondeado(ctx, -w / 2, -140, 52, 112, 20)                    # brazos
    rect_redondeado(ctx, w / 2 - 52, -140, 52, 112, 20)
    _linea(ctx, (0, -96), (0, -40))                                    # cojines
    _linea(ctx, (-w / 2 + 20, -28), (w / 2 - 20, -28))
    for x in (-w / 2 + 36, w / 2 - 36):
        _linea(ctx, (x, -28), (x - 6 * (1 if x < 0 else -1), 0))      # patas
    _trazar(ctx)


def cama(ctx, p):
    w = 520
    rect_redondeado(ctx, -w / 2, -230, 34, 230, 10)                    # cabecero
    rect_redondeado(ctx, -w / 2 + 34, -110, w - 34, 64, 14)            # colchón
    rect_redondeado(ctx, -w / 2 + 52, -152, 120, 42, 18)               # almohada
    _linea(ctx, (-w / 2 + 190, -110), (-w / 2 + 230, -46))             # manta
    _linea(ctx, (-w / 2 + 34, -46), (w / 2, -46))
    for x in (-w / 2 + 50, w / 2 - 16):
        _linea(ctx, (x, -46), (x, 0))
    _linea(ctx, (w / 2, -110), (w / 2, -46))
    _trazar(ctx)


def escritorio(ctx, p):
    w = 380
    _linea(ctx, (-w / 2, -190), (w / 2, -190))
    _linea(ctx, (-w / 2 + 14, -190), (-w / 2 + 14, 0))
    _linea(ctx, (w / 2 - 14, -190), (w / 2 - 14, 0))
    rect_redondeado(ctx, w / 2 - 140, -184, 112, 70, 6)                # cajonera
    _linea(ctx, (w / 2 - 98, -150), (w / 2 - 70, -150))
    _trazar(ctx)
    if p.get("portatil", True):
        ctx.save(); ctx.translate(-50, -192); portatil(ctx, p); ctx.restore()
    if p.get("taza", False):
        ctx.save(); ctx.translate(110, -192); ctx.scale(0.7, 0.7); taza(ctx, p); ctx.restore()


def portatil(ctx, p):
    pantalla = p.get("pantalla", 1.0)
    _linea(ctx, (-80, 0), (80, 0), (70, -10), (-70, -10), (-80, 0))   # base
    rect_redondeado(ctx, -64, -112, 128, 98, 7)                        # pantalla
    _trazar(ctx)
    if pantalla > 0:
        _brillo(ctx, 0, -62, 140, 0.10 * pantalla)
        for i, ln in enumerate((70, 90, 50, 80)):                     # "código"
            _linea(ctx, (-48, -92 + i * 16), (-48 + ln, -92 + i * 16))
        _trazar(ctx, 0.5 * pantalla, 2)


def movil(ctx, p):
    """Móvil de pie (origen centro inferior). p: pantalla, scroll (desplaza el feed)."""
    rect_redondeado(ctx, -32, -116, 64, 116, 12)
    _linea(ctx, (-8, -108), (8, -108))
    _trazar(ctx)
    pantalla = p.get("pantalla", 1.0)
    if pantalla > 0:
        _brillo(ctx, 0, -58, 110, 0.12 * pantalla)
        off = (p.get("scroll", 0) * 26) % 26
        ctx.save(); ctx.rectangle(-26, -100, 52, 88); ctx.clip()
        for i in range(-1, 5):
            y = -96 + i * 26 + off
            rect_redondeado(ctx, -22, y, 44, 18, 4)
        _trazar(ctx, 0.55 * pantalla, 2)
        ctx.restore()


def movil_grande(ctx, p):
    """Móvil grande en primer plano (centrado), para escenas de pantalla."""
    ctx.save(); ctx.translate(0, 58 * 2.6); ctx.scale(2.6, 2.6); movil(ctx, p); ctx.restore()


def tele(ctx, p):
    rect_redondeado(ctx, -150, -230, 300, 180, 10)
    _linea(ctx, (-40, -50), (-60, 0)); _linea(ctx, (40, -50), (60, 0))
    _linea(ctx, (-90, 0), (90, 0))
    _trazar(ctx)
    if p.get("pantalla", 1.0) > 0:
        _brillo(ctx, 0, -140, 240, 0.10 * p.get("pantalla", 1.0))


def puerta(ctx, p):
    ap = p.get("apertura", 0.0)
    rect_redondeado(ctx, -80, -310, 160, 310, 4)                       # marco
    _trazar(ctx)
    if ap > 0:                                                          # luz que sale
        _brillo(ctx, 0, -150, 260, 0.16 * ap)
        for k in range(5):
            a = -0.5 + k * 0.25
            _linea(ctx, (0 + 20 * a, -40 - 40 * k), (180 * math.cos(a) + 40, -40 - 40 * k + 60 * math.sin(a)))
        _trazar(ctx, 0.25 * ap, 2)
    w = 152 * (1 - 0.72 * ap)                                           # hoja en perspectiva
    _linea(ctx, (-76, -306), (-76 + w, -306 + 26 * ap), (-76 + w, -4 - 26 * ap), (-76, -4), (-76, -306))
    ctx.new_sub_path(); ctx.arc(-76 + w - 18 * (1 - ap * 0.6), -150, 6, 0, 2 * math.pi)
    _trazar(ctx)


def escaleras(ctx, p):
    n = int(p.get("peldanos", 6)); w, h = 360, 300
    sw, sh = w / n, h / n
    pts = [(-w / 2, 0)]
    for i in range(n):
        pts += [(-w / 2 + i * sw, -(i + 1) * sh), (-w / 2 + (i + 1) * sw, -(i + 1) * sh)]
    pts += [(w / 2, 0), (-w / 2, 0)]
    _linea(ctx, *pts)
    _trazar(ctx)
    if p.get("bandera", False):
        x, y = w / 2 - sw / 2, -h
        _linea(ctx, (x, y), (x, y - 90)); _linea(ctx, (x, y - 90), (x + 50, y - 76), (x, y - 62))
        _trazar(ctx)


def casa(ctx, p):
    _linea(ctx, (-140, 0), (-140, -170), (0, -290), (140, -170), (140, 0), (-140, 0))
    _linea(ctx, (80, -222), (80, -270), (108, -270), (108, -198))       # chimenea
    rect_redondeado(ctx, -30, -110, 60, 110, 4)                         # puerta
    rect_redondeado(ctx, 56, -140, 56, 50, 4)                           # ventana
    _linea(ctx, (84, -140), (84, -90)); _linea(ctx, (56, -115), (112, -115))
    rect_redondeado(ctx, -112, -140, 56, 50, 4)
    _linea(ctx, (-84, -140), (-84, -90)); _linea(ctx, (-112, -115), (-56, -115))
    _trazar(ctx)
    if p.get("luz", 0) > 0:
        _brillo(ctx, 84, -115, 90, 0.2 * p["luz"]); _brillo(ctx, -84, -115, 90, 0.2 * p["luz"])


def coche(ctx, p):
    ctx.move_to(-200, -40)
    ctx.line_to(-200, -78); ctx.curve_to(-196, -92, -180, -96, -150, -98)
    ctx.line_to(-96, -104); ctx.curve_to(-70, -150, -40, -156, 20, -156)
    ctx.curve_to(70, -156, 96, -140, 124, -104)
    ctx.line_to(176, -96); ctx.curve_to(196, -92, 204, -80, 204, -60); ctx.line_to(204, -40)
    _linea(ctx, (-200, -40), (-152, -40)); _linea(ctx, (-58, -40), (102, -40)); _linea(ctx, (196, -40), (204, -40))
    ctx.move_to(-82, -106); ctx.curve_to(-62, -140, -40, -144, 10, -144); ctx.line_to(10, -106); ctx.close_path()
    ctx.move_to(24, -106); ctx.line_to(24, -144); ctx.curve_to(66, -144, 86, -132, 106, -106); ctx.close_path()
    _trazar(ctx)
    giro = p.get("ruedas", 0.0)
    for cx in (-105, 149):
        ctx.new_sub_path(); ctx.arc(cx, -40, 40, 0, 2 * math.pi)
        ctx.new_sub_path(); ctx.arc(cx, -40, 16, 0, 2 * math.pi)
        for k in range(3):
            a = giro + k * 2 * math.pi / 3
            _linea(ctx, (cx + 16 * math.cos(a), -40 + 16 * math.sin(a)), (cx + 36 * math.cos(a), -40 + 36 * math.sin(a)))
    _trazar(ctx)


# ------------------------------------------------------------------ objetos pequeños
def reloj(ctx, p):
    """Centrado. p: horas (float, 0-24) que mueve las agujas."""
    r = 92
    ctx.new_sub_path(); ctx.arc(0, 0, r, 0, 2 * math.pi)
    for k in range(12):
        a = k * math.pi / 6
        r0 = r - (14 if k % 3 == 0 else 8)
        _linea(ctx, (r0 * math.sin(a), -r0 * math.cos(a)), ((r - 3) * math.sin(a), -(r - 3) * math.cos(a)))
    _trazar(ctx)
    h = p.get("horas", 10.15)
    am = (h % 1) * 2 * math.pi; ah = (h % 12) / 12 * 2 * math.pi
    _linea(ctx, (0, 0), (46 * math.sin(ah), -46 * math.cos(ah))); _trazar(ctx, 0.95, 4.5)
    _linea(ctx, (0, 0), (70 * math.sin(am), -70 * math.cos(am))); _trazar(ctx, 0.95, 3)
    ctx.new_sub_path(); ctx.arc(0, 0, 5, 0, 2 * math.pi); ctx.set_source_rgba(1, 1, 1, 1); ctx.fill()


def grafica(ctx, p):
    """Centrada. p: valores (lista), progreso (0-1), tendencia (sube/baja)."""
    w, h = 380, 240
    x0, y0 = -w / 2, h / 2
    _linea(ctx, (x0, -h / 2), (x0, y0), (w / 2, y0))
    for k in range(1, 4):
        _linea(ctx, (x0 - 6, y0 - k * h / 4), (x0, y0 - k * h / 4))
    _trazar(ctx)
    vals = p.get("valores") or ([1, 1.4, 1.2, 2, 2.6, 2.4, 3.6, 4.4] if p.get("tendencia", "sube") == "sube" else [4.4, 4, 4.2, 3.2, 2.8, 3, 1.8, 1.1])
    lo, hi = min(vals), max(vals)
    pts = [(x0 + 18 + i * (w - 36) / (len(vals) - 1), y0 - 18 - (v - lo) / max(1e-6, hi - lo) * (h - 50)) for i, v in enumerate(vals)]
    pr = p.get("progreso", 1.0)
    if pr <= 0:
        return
    tot = (len(pts) - 1) * pr
    k = int(tot); f = tot - k
    seg = pts[:k + 1]
    if k < len(pts) - 1:
        a, b = pts[k], pts[k + 1]
        seg.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
    _linea(ctx, *seg); _trazar(ctx, 1, 3.5)
    ex, ey = seg[-1]
    _brillo(ctx, ex, ey, 34, 0.35)
    ctx.new_sub_path(); ctx.arc(ex, ey, 7, 0, 2 * math.pi); ctx.set_source_rgba(1, 1, 1, 1); ctx.fill()


def mancuerna(ctx, p):
    """Centrada."""
    _linea(ctx, (-60, 0), (60, 0))
    for s in (-1, 1):
        rect_redondeado(ctx, s * 60 - (14 if s > 0 else 0), -34, 14, 68, 4)
        rect_redondeado(ctx, s * 76 - (12 if s > 0 else 0), -24, 12, 48, 4)
    _trazar(ctx)


def libro(ctx, p):
    ctx.move_to(0, -10); ctx.curve_to(-40, -30, -90, -30, -120, -16); ctx.line_to(-120, -110)
    ctx.curve_to(-90, -124, -40, -124, 0, -104); ctx.close_path()
    ctx.move_to(0, -10); ctx.curve_to(40, -30, 90, -30, 120, -16); ctx.line_to(120, -110)
    ctx.curve_to(90, -124, 40, -124, 0, -104); ctx.close_path()
    _trazar(ctx)
    for s in (-1, 1):
        for k in range(4):
            _linea(ctx, (s * 22, -86 + k * 16), (s * 98, -90 + k * 16))
    _trazar(ctx, 0.5, 2)


def taza(ctx, p):
    _linea(ctx, (-40, -96), (-34, -6), (34, -6), (40, -96), (-40, -96))
    ctx.new_sub_path(); ctx.arc(46, -60, 20, -math.pi / 2, math.pi / 2)
    _trazar(ctx)
    t = p.get("t", 0)
    for k in (-14, 6):
        ctx.move_to(k, -110)
        for j in range(1, 6):
            ctx.line_to(k + 6 * math.sin(t * 3 + j + k), -110 - j * 9)
    _trazar(ctx, 0.5, 2)


def bombilla(ctx, p):
    """Centrada. p: encendida (0-1), t (para los rayos)."""
    on = p.get("encendida", 1.0)
    if on > 0:
        _brillo(ctx, 0, -10, 200, 0.18 * on)
    ctx.move_to(-26, 40); ctx.curve_to(-30, 14, -62, -2, -62, -42)
    ctx.curve_to(-62, -82, -30, -104, 0, -104); ctx.curve_to(30, -104, 62, -82, 62, -42)
    ctx.curve_to(62, -2, 30, 14, 26, 40); ctx.close_path()
    _linea(ctx, (-22, 54), (22, 54)); _linea(ctx, (-16, 66), (16, 66))
    _linea(ctx, (-12, 40), (-10, 0), (0, -14), (10, 0), (12, 40))
    _trazar(ctx)
    if on > 0:
        t = p.get("t", 0)
        for k in range(7):
            a = -math.pi / 2 + (k - 3) * 0.5
            r0, r1 = 92, 116 + 8 * math.sin(t * 5 + k)
            _linea(ctx, (r0 * math.cos(a), -42 + r0 * math.sin(a)), (r1 * math.cos(a), -42 + r1 * math.sin(a)))
        _trazar(ctx, 0.8 * on)


def trofeo(ctx, p):
    ctx.move_to(-56, -220); ctx.line_to(56, -220); ctx.curve_to(56, -150, 30, -120, 0, -116)
    ctx.curve_to(-30, -120, -56, -150, -56, -220); ctx.close_path()
    ctx.new_sub_path(); ctx.arc(-56, -186, 26, math.pi / 2, 3 * math.pi / 2)
    ctx.new_sub_path(); ctx.arc(56, -186, 26, -math.pi / 2, math.pi / 2)
    _linea(ctx, (-8, -116), (-8, -60)); _linea(ctx, (8, -116), (8, -60))
    rect_redondeado(ctx, -44, -60, 88, 26, 4); rect_redondeado(ctx, -60, -34, 120, 34, 4)
    _trazar(ctx)


def calendario(ctx, p):
    """Centrado. p: tachados (cuántos días tachados), dia (texto grande opcional)."""
    w, h = 220, 220
    rect_redondeado(ctx, -w / 2, -h / 2, w, h, 14)
    _linea(ctx, (-w / 2, -h / 2 + 50), (w / 2, -h / 2 + 50))
    for x in (-60, 60):
        _linea(ctx, (x, -h / 2 - 14), (x, -h / 2 + 14))
    _trazar(ctx)
    tach = int(p.get("tachados", 0))
    for i in range(15):
        cx, cy = -w / 2 + 30 + (i % 5) * 40, -h / 2 + 78 + (i // 5) * 44
        rect_redondeado(ctx, cx - 12, cy - 12, 24, 24, 4)
        if i < tach:
            _linea(ctx, (cx - 9, cy - 9), (cx + 9, cy + 9)); _linea(ctx, (cx + 9, cy - 9), (cx - 9, cy + 9))
    _trazar(ctx, 0.85, 2)


def monedas(ctx, p):
    n = max(1, int(p.get("cantidad", 5)))
    for i in range(n):
        y = -i * 16
        ctx.save(); ctx.translate(0, y - 8); ctx.scale(1, 0.32); ctx.new_sub_path(); ctx.arc(0, 0, 50, 0, 2 * math.pi); ctx.restore()
        _linea(ctx, (-50, y - 8), (-50, y + 0)); _linea(ctx, (50, y - 8), (50, y + 0))
    _trazar(ctx)


def montana(ctx, p):
    _linea(ctx, (-240, 0), (-60, -260), (10, -170), (80, -300), (240, 0), (-240, 0))
    _linea(ctx, (-110, -188), (-60, -150), (-20, -205)); _linea(ctx, (40, -232), (80, -200), (120, -236))
    _linea(ctx, (80, -300), (80, -380)); _linea(ctx, (80, -380), (130, -366), (80, -352))
    _trazar(ctx)


def bateria(ctx, p):
    """Centrada. p: nivel (0-1)."""
    rect_redondeado(ctx, -90, -40, 170, 80, 12)
    rect_redondeado(ctx, 80, -16, 12, 32, 4)
    _trazar(ctx)
    nivel = max(0.0, min(1.0, p.get("nivel", 1.0)))
    n = round(nivel * 5)
    for k in range(n):
        rect_redondeado(ctx, -78 + k * 31, -28, 24, 56, 5)
    ctx.set_source_rgba(1, 1, 1, 0.85); ctx.fill()


def maleta(ctx, p):
    rect_redondeado(ctx, -110, -170, 220, 150, 14)
    rect_redondeado(ctx, -34, -196, 68, 26, 8)
    _linea(ctx, (-60, -170), (-60, -20)); _linea(ctx, (60, -170), (60, -20))
    for x in (-80, 80):
        ctx.new_sub_path(); ctx.arc(x, -10, 10, 0, 2 * math.pi)
    _trazar(ctx)


def zapatillas(ctx, p):
    for dx in (-70, 70):
        ctx.move_to(dx - 64, 0); ctx.line_to(dx + 64, 0); ctx.curve_to(dx + 70, -20, dx + 50, -30, dx + 20, -34)
        ctx.line_to(dx - 10, -60); ctx.line_to(dx - 56, -60); ctx.line_to(dx - 64, 0)
        for k in range(3):
            _linea(ctx, (dx - 6 - k * 10, -50 + k * 6), (dx + 10 - k * 10, -46 + k * 6))
    _trazar(ctx)


OBJETOS = {
    "sofa": sofa, "cama": cama, "escritorio": escritorio, "portatil": portatil, "movil": movil,
    "movil_grande": movil_grande, "tele": tele, "puerta": puerta, "escaleras": escaleras, "casa": casa,
    "coche": coche, "reloj": reloj, "grafica": grafica, "mancuerna": mancuerna, "libro": libro,
    "taza": taza, "bombilla": bombilla, "trofeo": trofeo, "calendario": calendario, "monedas": monedas,
    "montana": montana, "bateria": bateria, "maleta": maleta, "zapatillas": zapatillas,
}


# ------------------------------------------------------------------ personaje
def personaje(ctx, p):
    """Figura blanca con resplandor: cabeza circular + cuerpo cápsula, sin cara.
    Origen: entre los pies (sobre el suelo). p: pose, accion, t, energia."""
    import cairo
    pose = p.get("pose", "de_pie")
    accion = p.get("accion", "nada")
    t = p.get("t", 0.0)
    energia = p.get("energia", 1.0)          # <1 = apagado/gris, >1 = más brillo

    respira = math.sin(t * 2.2) * 2.5
    bw, bh, hr = 104, 196, 50                # ancho/alto del cuerpo, radio cabeza
    ctx.save()
    if pose == "tumbado":
        ctx.translate(0, -bw / 2 - 4); ctx.rotate(-math.pi / 2); ctx.translate(0, bw / 2)
    inclinacion = {"encorvado": 0.20, "sentado_encorvado": 0.26}.get(pose, 0.0)
    salto = 0.0
    if pose == "andando":
        salto = abs(math.sin(t * 6)) * 10
    if pose == "saltando":
        salto = abs(math.sin(t * 4)) * 60
    sentado = pose.startswith("sentado")
    alto_cuerpo = bh * (0.72 if sentado else 1.0)

    # resplandor general
    cy = -alto_cuerpo / 2 - salto
    g = cairo.RadialGradient(0, cy - 40, 10, 0, cy - 40, 300)
    g.add_color_stop_rgba(0, 1, 1, 1, 0.16 * energia)
    g.add_color_stop_rgba(1, 1, 1, 1, 0)
    ctx.set_source(g); ctx.arc(0, cy - 40, 300, 0, 2 * math.pi); ctx.fill()

    ctx.translate(0, -salto)
    ctx.rotate(inclinacion)

    def forma():
        rect_redondeado(ctx, -bw / 2, -alto_cuerpo + respira * 0.3, bw, alto_cuerpo - respira * 0.3, bw / 2)
        cab_y = -alto_cuerpo - 14 - hr + respira
        cab_x = 0
        if accion == "movil" or pose in ("encorvado", "sentado_encorvado"):
            cab_x, cab_y = 14, cab_y + 18
        ctx.new_sub_path(); ctx.arc(cab_x, cab_y, hr, 0, 2 * math.pi)
        if sentado:                                               # muslos
            rect_redondeado(ctx, -bw / 2 + 6, -bw * 0.62, bw * 1.25, bw * 0.62, bw * 0.31)
        return cab_x, cab_y

    brillo = 0.55 + 0.45 * min(1.0, energia)
    for w, a in ((46, 0.035), (28, 0.06), (14, 0.10)):           # glow por capas
        forma(); ctx.set_source_rgba(1, 1, 1, a * energia); ctx.set_line_width(w); ctx.set_line_join(1); ctx.stroke()
    cab_x, cab_y = forma()
    ctx.set_source_rgba(brillo, brillo, brillo * 1.0, 1); ctx.fill()

    # brazos según la acción (trazos gruesos redondeados)
    hombro = (bw * 0.18, -alto_cuerpo * 0.78)
    ctx.set_line_cap(1); ctx.set_source_rgba(brillo, brillo, brillo, 1)

    def brazo(x0, y0, x1, y1, x2, y2):
        for w, a in ((40, 0.05), (24, 0.10)):
            ctx.move_to(x0, y0); ctx.curve_to(x1, y1, x1, y1, x2, y2); ctx.set_source_rgba(1, 1, 1, a * energia); ctx.set_line_width(w); ctx.stroke()
        ctx.move_to(x0, y0); ctx.curve_to(x1, y1, x1, y1, x2, y2); ctx.set_source_rgba(brillo, brillo, brillo, 1); ctx.set_line_width(16); ctx.stroke()

    if accion == "movil":
        hx, hy = 70, cab_y + 70
        brazo(hombro[0], hombro[1], 60, hombro[1] + 40, hx, hy)
        ctx.save(); ctx.translate(hx + 8, hy + 18); ctx.rotate(-0.35); ctx.scale(0.62, 0.62)
        movil(ctx, {"pantalla": 1, "scroll": t * 1.6}); ctx.restore()
        _brillo(ctx, cab_x + 30, cab_y + 20, 90, 0.20)              # luz de la pantalla en la cara
    elif accion == "portatil":
        brazo(hombro[0], hombro[1], 70, hombro[1] + 50, 118, hombro[1] + 70 + 3 * math.sin(t * 14))
    elif accion == "pesas":
        sube = (math.sin(t * 3) + 1) / 2
        hy = hombro[1] - 40 - 70 * sube
        brazo(-hombro[0], hombro[1], -70, hombro[1] - 10, -70, hy)
        brazo(hombro[0], hombro[1], 70, hombro[1] - 10, 70, hy)
        ctx.save(); ctx.translate(0, hy); ctx.scale(1.25, 1.25); mancuerna(ctx, {}); ctx.restore()
    elif accion == "libro":
        hx, hy = 66, hombro[1] + 30
        brazo(hombro[0], hombro[1], 50, hombro[1] + 50, hx, hy)
        ctx.save(); ctx.translate(hx + 30, hy + 30); ctx.rotate(-0.2); ctx.scale(0.7, 0.7); libro(ctx, {}); ctx.restore()
    elif accion == "correr":
        fase = math.sin(t * 9)
        brazo(0, hombro[1], 40 * fase, hombro[1] + 40, 60 * fase, hombro[1] + 80)
    elif accion == "brazos_arriba":
        brazo(-hombro[0], hombro[1], -80, hombro[1] - 60, -96, hombro[1] - 150)
        brazo(hombro[0], hombro[1], 80, hombro[1] - 60, 96, hombro[1] - 150)
    ctx.restore()


ALTURA_PERSONAJE = 196 + 14 + 100          # para colocar bocadillos sobre la cabeza
