"""Genera la voz de Santa (audio/santa.mp3) para un regalo.

Uso (desde la carpeta regalos-qr-final):
    python herramientas/generar_voz_santa.py pedidos/mi-cliente
    python herramientas/generar_voz_santa.py --pendientes      (todos los pedidos que aún no tienen voz)

Para cada regalo lee santa.mensaje de su datos.json, crea audio/santa.mp3 y
escribe "audio/santa.mp3" en santa.audio. Cada vez que cambies el nombre o el
mensaje, vuelve a correr el comando para esa carpeta.

Si pones tu propia risa grabada en herramientas/risa_santa.mp3 (o .wav), se usa
esa en lugar de la risa generada.

Requisitos (una sola vez):
    pip install kokoro-onnx soundfile numpy scipy
    y tener ffmpeg instalado (https://ffmpeg.org)
La primera vez baja el modelo de voz (~115 MB) a herramientas/modelos/.
"""
import glob, json, os, re, subprocess, sys, tempfile, urllib.request
import numpy as np, soundfile as sf
from scipy.signal import resample_poly
from kokoro_onnx import Kokoro

AQUI = os.path.dirname(os.path.abspath(__file__))
MODELOS = os.path.join(AQUI, "modelos")
BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
ARCHIVOS = ["kokoro-v1.0.int8.onnx", "voices-v1.0.bin"]
SR = 24000


def preparar_modelo():
    os.makedirs(MODELOS, exist_ok=True)
    for f in ARCHIVOS:
        ruta = os.path.join(MODELOS, f)
        if not os.path.exists(ruta):
            print("Descargando", f, "...")
            urllib.request.urlretrieve(BASE + f, ruta)
    return [os.path.join(MODELOS, f) for f in ARCHIVOS]


def recortar(a, umbral=.02):
    i = np.where(np.abs(a) > umbral * np.abs(a).max())[0]
    return a[i[0]:i[-1] + 1]


def risa_santa(kokoro):
    """Un 'jo-jo-jo' continuo: tres 'ho' que se solapan, cada uno un poco más grave."""
    propia = [p for p in glob.glob(os.path.join(AQUI, "risa_santa.*")) if p.lower().endswith((".mp3", ".wav"))]
    if propia:
        tmp = os.path.join(tempfile.gettempdir(), "risa_santa_tmp.wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", propia[0], "-ac", "1", "-ar", str(SR), tmp], check=True)
        return sf.read(tmp, dtype="float32")[0]
    ho, _ = kokoro.create("Hoo!", voice="am_santa", speed=.75, lang="en-us")
    ho = recortar(ho)
    salida = np.zeros(int(SR * 2.0), dtype="float32")
    t = 0
    for tono, volumen, avance in [(1.0, .95, .30), (.95, 1.0, .30), (.89, .9, 0)]:
        c = resample_poly(ho, 100, int(100 * tono)) if tono != 1 else ho.copy()
        c = c[:int(SR * .55)].copy()
        entrada, cola = int(SR * .012), int(SR * .16)
        c[:entrada] *= np.linspace(0, 1, entrada)
        c[-cola:] *= np.linspace(1, 0, cola)
        salida[t:t + len(c)] += c * volumen
        t += int(SR * avance)
    return recortar(salida)


def generar(kokoro, carpeta):
    ruta_json = os.path.join(carpeta, "datos.json")
    datos = json.load(open(ruta_json, encoding="utf-8"))
    mensaje = datos["santa"]["mensaje"]
    # El "Jo, jo, jo" inicial se hace con la risa; el resto se lee en español.
    resto = re.sub(r"^\s*[¡!]?\s*[jh]o[, ]+[jh]o[, ]+[jh]o\s*[!.]?\s*", "", mensaje, flags=re.I)
    partes = []
    for frase in re.split(r"(?<=[.!?:])\s+", resto):
        if frase.strip():
            a, _ = kokoro.create(frase.strip(), voice="em_santa", speed=.88, lang="es")
            partes += [a, np.zeros(int(SR * .28), dtype="float32")]
    todo = np.concatenate([risa_santa(kokoro), np.zeros(int(SR * .3), dtype="float32")] + partes).astype("float32")

    os.makedirs(os.path.join(carpeta, "audio"), exist_ok=True)
    crudo, salida = os.path.join(carpeta, "audio", "_santa_crudo.wav"), os.path.join(carpeta, "audio", "santa.mp3")
    sf.write(crudo, todo, SR)
    # Voz más grave y cálida, con un poco de eco de sala.
    filtros = ("rubberband=pitch=0.90:formant=preserved,equalizer=f=140:t=q:w=1:g=4,"
               "equalizer=f=4500:t=q:w=1:g=-3,aecho=0.8:0.6:45|90:0.22|0.12,"
               "acompressor=threshold=-18dB:ratio=3,loudnorm=I=-16:TP=-1.5")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", crudo, "-af", filtros,
                    "-ac", "1", "-ar", "44100", "-b:a", "96k", salida], check=True)
    os.remove(crudo)
    datos["santa"]["audio"] = "audio/santa.mp3"
    json.dump(datos, open(ruta_json, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("Listo:", salida)


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "plantillas/navidad-santa"
    if arg == "--pendientes":
        carpetas = []
        for j in sorted(glob.glob("pedidos/*/datos.json")):
            s = json.load(open(j, encoding="utf-8")).get("santa") or {}
            carpeta = os.path.dirname(j)
            if s.get("mensaje") and not (s.get("audio") and os.path.exists(os.path.join(carpeta, s["audio"]))):
                carpetas.append(carpeta)
        if not carpetas:
            print("No hay pedidos de Santa pendientes."); return
    else:
        carpetas = [arg]
    kokoro = Kokoro(*preparar_modelo())
    for c in carpetas:
        print("Generando", c)
        generar(kokoro, c)


if __name__ == "__main__":
    main()
