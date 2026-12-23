# GoldTextures: generador de Shorts "Gold <Objeto> vs 10 Textures"

Sistema reutilizable para generar Shorts verticales en los que un objeto de oro cae sobre un
obstáculo de hormigón a 10 niveles de blandura (10 %…100 % Soft). Usa Blender 5 como módulo de
Python (`pip install bpy==5.3.0 numpy pyyaml pillow numba scipy scikit-image contourpy`), Cycles en CPU y `ffmpeg`.

```bash
python3 shorts.py shorts/ball_hole.yaml              # vídeo completo + comprobaciones + .txt
python3 shorts.py shorts/ball_hole.yaml --sim-only   # solo física y métricas (minutos)
python3 shorts.py shorts/ball_hole.yaml --still 4:30 # un fotograma (nivel 4, fotograma 30 de su simulación)
python3 shorts.py shorts/ball_hole.yaml --set seed=7 --set number=5 --set "levels=[10,40,70,100]"
tools/render_queue.sh shorts/a.yaml shorts/b.yaml    # varios vídeos seguidos
python3 tools/compare.py ref/compare_XX.png render.png 29   # referencia | render
```

Salida en `videos/<nombre>/`: el MP4 (1080×1920, 30 fps, H.264 + AAC), el `.txt` (título,
descripción, hashtags y comentario fijado), `checks.json` (todas las comprobaciones) y
`review/` (fotogramas 0, 1 s y último en PNG). Las simulaciones y los fotogramas se guardan en
`work/<nombre>/`: si se interrumpe y se relanza, no se repite nada de lo ya hecho.

## Vídeo nuevo sin rehacer nada

Copia un YAML de `shorts/` y cambia solo lo necesario:

| Clave | Qué controla |
|---|---|
| `series`, `number` | Título: `"{series} #{number}"` (p. ej. "Gold Ball vs 10 Textures #5") |
| `object` | `{type: ball, radius}` o `{type: bar, radius, length}` |
| `stage` | `{type: hole}` (bloque con agujero avellanado), `{type: ridge}` (cresta con filo dorado), `{type: gap}` (dos bloques con hueco); cada uno con sus medidas |
| `levels` | Lista de % Soft, en orden de tensión creciente (lo más espectacular al final) |
| `seed`, `jitter` | Variación pequeña de giro e inclinación de cada caída |
| `softness_scale` | Limita la blandura efectiva en obstáculos con aristas (evita que la piel se rasgue); el rótulo no cambia |
| `timing` | `step` (s por nivel), `lead` (s de caída que se saltan al inicio y se reproducen al final para el bucle), `drop_height`, `drop_speed` |
| `text` | Plantilla del rótulo `"{pct}% Soft"`, pregunta del fotograma 0, tamaños y posición |
| `gold`, `concrete` | Sobrescriben la librería de materiales (color, rugosidad, relieve…) |
| `camera`, `lighting`, `render` | Plantilla de estudio (ver `bb/goldlib.py`) |
| `meta` | Descripción, hashtags y comentario fijado del `.txt` |

## Piezas

| Archivo | Qué es |
|---|---|
| `bb/plastic.py` | Simulador de metal blando / plastilina y **tabla `softness_params(% Soft)`** |
| `bb/goldlib.py` | Librería de materiales (oro, hormigón, remates) y plantilla de estudio (fondo, luces, HDRI, cámara, render) |
| `bb/stages.py` | Obstáculos (colisión + geometría de Blender) y objetos (bola, barra) |
| `shorts.py` | Generador: simulación → render → rótulos y sonido → MP4 → comprobaciones → `.txt` |
| `assets/` | Texturas CC0 de Poly Haven (ver `assets/LICENSES.txt`) |

### Física (por qué ya no rebota ni tiembla)

* **Malla de simulación ("cage")**: una rejilla de unos 2.500–3.700 nodos que llena el objeto,
  separada de la **malla de render** (10.000–28.000 vértices + Subdivision nivel 1 al renderizar).
  La malla de render va incrustada en la rejilla con pesos B-spline cuadráticos (continuos en la
  derivada), equivalente a un Mesh Deform, así que la superficie no tiene facetas.
* **Plasticidad**: si un grupo de nodos se deforma por encima de su límite elástico (`yield`), su
  forma de reposo pasa a ser la deformada. La abolladura se queda y no vuelve atrás.
* **Fraguado tras el impacto**: la amortiguación interna sube en `settle_time` segundos (después de
  `settle_delay`, que deja que lo muy blando se desparrame). Después, la forma actual pasa a ser la
  de reposo. Resultado: cero rebote y quieto en ≤10 fotogramas.
* **Volumen constante**: restricción global sobre la superficie (variación medida < 0,5 %).
* **Colisiones** con la superficie incrustada (no con la rejilla), con fricción y sin restitución.
* **Limpieza de render** (equivalente a Corrective Smooth): suavizado Taubin alternado con
  proyección fuera de los obstáculos, más fuerte cuanto más blando.

### Tabla % Soft → parámetros (`softness_params`)

| % Soft | rígido | alpha (rigidez) | beta (cizalla) | yield | flujo plástico | amortiguación | fricción | libre tras impacto (s) | fraguado (s) |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 1.00 | 0.900 | 0.35 | 0.300 | 0.00 | 0.060 | 0.70 | 0.00 | 0.10 |
| 10 | 0.47 | 0.862 | 0.39 | 0.253 | 0.19 | 0.057 | 0.66 | 0.00 | 0.11 |
| 20 | 0.14 | 0.757 | 0.44 | 0.191 | 0.25 | 0.055 | 0.62 | 0.01 | 0.12 |
| 25 | 0.05 | 0.687 | 0.46 | 0.161 | 0.28 | 0.054 | 0.60 | 0.02 | 0.13 |
| 30 | 0.00 | 0.610 | 0.49 | 0.135 | 0.32 | 0.052 | 0.58 | 0.02 | 0.13 |
| 40 | 0.00 | 0.451 | 0.56 | 0.091 | 0.39 | 0.050 | 0.54 | 0.04 | 0.15 |
| 50 | 0.00 | 0.306 | 0.62 | 0.058 | 0.47 | 0.048 | 0.50 | 0.06 | 0.16 |
| 60 | 0.00 | 0.190 | 0.69 | 0.036 | 0.55 | 0.045 | 0.46 | 0.08 | 0.18 |
| 70 | 0.00 | 0.109 | 0.77 | 0.022 | 0.63 | 0.042 | 0.42 | 0.11 | 0.20 |
| 75 | 0.00 | 0.079 | 0.80 | 0.017 | 0.67 | 0.041 | 0.40 | 0.13 | 0.20 |
| 80 | 0.00 | 0.057 | 0.84 | 0.013 | 0.72 | 0.040 | 0.38 | 0.14 | 0.21 |
| 90 | 0.00 | 0.027 | 0.92 | 0.007 | 0.81 | 0.037 | 0.34 | 0.18 | 0.23 |
| 100 | 0.00 | 0.012 | 1.00 | 0.004 | 0.90 | 0.035 | 0.30 | 0.22 | 0.25 |

*alpha*, *amortiguación* y *flujo* van por subpaso (8 por fotograma, 3–5 iteraciones según el
% Soft). La curva es continua: cualquier % intermedio es válido.

### Gancho y bucle

* El fotograma 0 ya muestra el objeto grande cayendo; el primer impacto llega hacia los 0,2 s.
* Cortes secos entre niveles. No hay desenfoque de movimiento en los fotogramas de corte.
* `lead`: los primeros fotogramas de la caída del primer nivel se reproducen al **final** del
  vídeo, así que el último fotograma enlaza con el primero (misma cámara y misma caída).
* Rótulo "XX% Soft" arriba (≈14 % de la altura) y pregunta solo durante el primer nivel. Todo
  queda fuera del 15 % inferior y de la franja derecha.

## Salida con la forma del agujero (`bb/extrude.py`)

`physics.dough.extrude_from: 50` activa la extrusión limpia en los niveles que pasan
(>= 50 %): el solver pone el impacto y el ritmo, y desde que el oro entra en el agujero
la piel se funde con una pieza de volumen exacto (cojín sobre la losa que llena toda la
figura + barra con su perfil + punta y techo redondeados). Los niveles atascados no cambian
ni se vuelven a simular. Usarlo SIEMPRE en los vídeos nuevos: sin él sale una bola con tiras
(#54 y #55 se entregaron así).
