"""Utilidades comunes: easing, colores, tiempos y texto con Cairo."""
import math
import cairo

# --- paleta -----------------------------------------------------------------
FONDO = (0x0b / 255, 0x0b / 255, 0x0d / 255)
BLANCO = (1.0, 1.0, 1.0)
GRIS = (0.56, 0.56, 0.60)
GRIS_OSCURO = (0.32, 0.32, 0.35)
ROJO = (1.0, 0.36, 0.36)
VERDE = (0.29, 0.87, 0.50)

# Familias de letra (se usa la primera que exista en el sistema; Cairo cae a una
# sans-serif por defecto si ninguna está instalada).
FUENTE = "Inter"
FUENTE_FUERTE = "Inter Black"
FUENTE_DISPLAY = "Inter Display"

# Tamaño lógico del lienzo de diseño (todas las coordenadas del JSON están en él)
ANCHO, ALTO = 1080, 1920
SUELO_Y = 1240


# --- easing -----------------------------------------------------------------
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ease_in_out_cubic(t):
    t = clamp(t)
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_out_cubic(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def ease_out_back(t, s=1.6):
    t = clamp(t)
    return 1 + (s + 1) * (t - 1) ** 3 + s * (t - 1) ** 2


def lerp(a, b, t):
    return a + (b - a) * t


def progreso(t, t0, dur, easing=ease_in_out_cubic):
    if dur <= 0:
        return 1.0 if t >= t0 else 0.0
    return easing((t - t0) / dur)


def tiempo(v, dur_escena, defecto=0.0):
    """Convierte un tiempo del JSON: número (segundos), "50%" (de la escena),
    o "fin-1.5" (segundos antes del final)."""
    if v is None:
        return defecto
    if isinstance(v, (int, float)):
        return float(v)
    v = str(v).strip()
    if v.endswith("%"):
        return float(v[:-1]) / 100.0 * dur_escena
    if v.startswith("fin"):
        resto = v[3:].strip() or "0"
        return dur_escena + float(resto)
    return float(v)


def color(v, defecto=BLANCO):
    if v is None:
        return defecto
    if isinstance(v, (list, tuple)):
        return tuple(float(c) for c in v[:3])
    nombres = {"blanco": BLANCO, "gris": GRIS, "rojo": ROJO, "verde": VERDE, "negro": (0, 0, 0)}
    if v in nombres:
        return nombres[v]
    v = v.lstrip("#")
    return tuple(int(v[i:i + 2], 16) / 255 for i in (0, 2, 4))


# --- texto ------------------------------------------------------------------
def fuente(ctx, tam, peso="normal", familia=None):
    fam = familia or (FUENTE_FUERTE if peso == "black" else FUENTE_DISPLAY if peso == "display" else FUENTE)
    w = cairo.FONT_WEIGHT_BOLD if peso in ("bold", "display") else cairo.FONT_WEIGHT_NORMAL
    ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, w)
    ctx.set_font_size(tam)


def ancho_texto(ctx, texto, tracking=0.0):
    if not texto:
        return 0.0
    if tracking == 0:
        return ctx.text_extents(texto).x_advance
    return sum(ctx.text_extents(ch).x_advance for ch in texto) + tracking * (len(texto) - 1)


def texto(ctx, s, x, y, alinear="centro", tracking=0.0):
    """Dibuja texto con la línea base en y. alinear: izquierda | centro | derecha."""
    w = ancho_texto(ctx, s, tracking)
    x0 = x - w / 2 if alinear == "centro" else x - w if alinear == "derecha" else x
    if tracking == 0:
        ctx.move_to(x0, y)
        ctx.show_text(s)
        return w
    cx = x0
    for ch in s:
        ctx.move_to(cx, y)
        ctx.show_text(ch)
        cx += ctx.text_extents(ch).x_advance + tracking
    return w


def partir_lineas(ctx, s, ancho_max, tracking=0.0):
    palabras, lineas, actual = s.split(), [], ""
    for p in palabras:
        prueba = (actual + " " + p).strip()
        if actual and ancho_texto(ctx, prueba, tracking) > ancho_max:
            lineas.append(actual)
            actual = p
        else:
            actual = prueba
    if actual:
        lineas.append(actual)
    return lineas


def rect_redondeado(ctx, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def grosor(ctx, px):
    """Grosor de línea en píxeles de salida, sea cual sea la escala actual."""
    dx, dy = ctx.device_to_user_distance(px, 0)
    return math.hypot(dx, dy)
