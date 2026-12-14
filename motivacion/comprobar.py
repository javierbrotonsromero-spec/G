"""Comprueba que el ordenador tiene todo lo necesario: python comprobar.py"""
import asyncio, os, shutil, subprocess, sys

ok = True
def check(nombre, cond, ayuda=""):
    global ok
    print(("  OK   " if cond else "  FALTA ") + nombre + ("" if cond else f"  -> {ayuda}"))
    ok &= bool(cond)

print("Comprobando dependencias...")
check(f"Python {sys.version.split()[0]} (>= 3.9)", sys.version_info >= (3, 9), "instala Python 3.9 o superior")
for mod, pkg in [("cairo", "pycairo"), ("edge_tts", "edge-tts"), ("numpy", "numpy")]:
    try:
        __import__(mod); check(pkg, True)
    except ImportError:
        check(pkg, False, "pip install -r requirements.txt")
ff = shutil.which("ffmpeg")
check("ffmpeg en el PATH", ff, "instala ffmpeg (https://ffmpeg.org) y añádelo al PATH")
if ff:
    v = subprocess.run([ff, "-version"], capture_output=True, text=True).stdout.splitlines()[0]
    print("        " + v)
try:
    import edge_tts
    async def voz():
        c = edge_tts.Communicate("Hola.", "es-ES-AlvaroNeural", rate="-5%",
                                 proxy=os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy"))
        n = 0
        async for ch in c.stream():
            if ch["type"] == "audio": n += len(ch["data"])
        return n
    check("voz es-ES-AlvaroNeural (edge-tts, necesita internet)", asyncio.run(voz()) > 0, "revisa tu conexión")
except Exception as e:
    check("voz es-ES-AlvaroNeural (edge-tts, necesita internet)", False, str(e)[:120])
musica = [f for f in os.listdir(os.path.join(os.path.dirname(__file__), "assets", "musica")) if f.lower().endswith((".mp3", ".wav", ".m4a", ".ogg"))] if os.path.isdir(os.path.join(os.path.dirname(__file__), "assets", "musica")) else []
print(f"  INFO  música en assets/musica: {len(musica)} pista(s)" + ("" if musica else " (opcional: sin música el vídeo solo lleva voz)"))
print("\nTodo listo." if ok else "\nFalta algo: revisa las líneas marcadas con FALTA.")
