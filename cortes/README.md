# Cortes ASMR 3D: fruta gigante vs cuchillo

Generador de Shorts en 3D (Blender + Cycles) con el estilo del canal de referencia: una fruta gigante en una mesa de madera, un cuchillo que la corta en rodajas cada vez más rápido, contador de cortes, título con palabra clave en amarillo y llamada final "Like = 10 more cuts next time". El sonido ASMR se sintetiza sincronizado con cada corte.

## Uso

```bash
# 1) fotogramas (retoma si se corta) + montaje final -> salida/<nombre>.mp4
./render_completo.sh configs/sandia.json

# varias en cola
./cola.sh configs/sandia.json configs/kiwi.json configs/naranja.json

# previsualización rápida (baja resolución, 1 de cada 16 fotogramas)
python3 animar.py configs/sandia.json --preview --paso 16 --salida /ruta/previa/
# fotogramas sueltos
python3 animar.py configs/sandia.json --preview --frames 1,120,300 --salida /ruta/previa
```

Requisitos: `pip install bpy numpy pillow` (Blender como módulo de Python), ffmpeg, fuentes Inter y Noto Color Emoji.

## Archivos

| archivo | qué hace |
|---|---|
| `escena.py` | mesa de madera, pared, luces, cámara, cuchillo, función `rebanar()` / `resto()` |
| `frutas/*.py` | cada fruta: forma + material de piel + material del interior (procedural) |
| `animar.py` | tiempos de los cortes (aceleran), cuchillo, caída en dominó, gotas de zumo, cámara que sigue; exporta `eventos.json` |
| `montar.py` | reescala a 1080×1920, contador, títulos con emoji, CTA, sonido ASMR y codificación final |
| `configs/*.json` | una config por vídeo |

## Config (`configs/*.json`)

```json
{
  "nombre": "sandia",              // nombre de salida
  "fruta": "sandia",               // módulo en frutas/
  "emoji": "🍉",                   // emoji del título
  "cortes": 36,                    // número de cortes
  "render_scale": 67, "samples": 14,
  "cam": [2.6, -4.6, 4.6], "target": [0.45, 0, 0.75],
  "separacion": 0.115,             // separación de las rodajas tumbadas (más = más inclinadas)
  "color_zumo": [0.55, 0.0, 0.02],
  "textos": [[0, "Giant *Watermelon* 🍉"], [3.5, "Wait for the *last cut* 😳"]],   // opcional
  "cta": "Like = *10 more cuts* next time"                                        // opcional
}
```
Entre asteriscos va la palabra resaltada en amarillo.

Opcionales de animación: `dur_inicial` (0.5 s del primer corte), `dur_min` (0.17), `aceleracion` (0.915), `dur_caida`, `gotas_por_corte`, `cola` (segundos tras el último corte).

## Añadir una fruta nueva

Crea `frutas/<fruta>.py` con `NOMBRE`, `crear(cfg)` (puedes usar `crear_elipsoide` de `frutas/base_fruta.py`), `cortes(n)` y dos materiales: piel (índice 0) e interior (índice 1). El interior se dibuja con el atributo `pos0` (posición original), así que la textura del corte sigue bien aunque la rodaja se mueva. `radial()` da la distancia al eje (0 centro, 1 piel) para hacer anillos, semillas, etc.

## Rendimiento

En 4 núcleos de CPU, unos 25-30 s por fotograma a 720×1280 (se reescala a 1080×1920 al montar): unas 2,5 h por vídeo de 11 s. Con GPU (CUDA/OptiX) es muchísimo más rápido: cambia `sc.cycles.device` a `"GPU"` en `escena.py`.

## Vídeo largo (recopilación horizontal)

```bash
python3 largo.py sandia kiwi naranja --objetivo 600
```
No renderiza 3D nuevo: usa los fotogramas de los Shorts y añade intro, tarjetas de ronda, pasada normal, cámara lenta ×0,5, ultra lenta ×0,25 del final (con interpolación de movimiento), paneles laterales (fruta, ronda, contador, velocidad), fondo desenfocado y cierre con llamada a comentar. Si no llega al objetivo, añade pasadas extra ×0,33. Tarda minutos.
