"""Panel de administrador (local). Crea el pedido de un cliente: sube fotos, audios y textos,
genera datos.json y el QR, y lo publica en GitHub.

Uso (desde la carpeta regalos-qr-final):
    pip install flask "qrcode[pil]"
    python herramientas/admin/admin.py
Se abre en http://127.0.0.1:5000 (solo en tu computador; no queda público).
"""
import json, os, random, re, shutil, string, subprocess, sys, threading, webbrowser
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory
from werkzeug.utils import secure_filename

ROOT = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent
BASE_URL = "https://danielabg77.github.io/regalos-qr-final/pedidos/"   # dirección pública de tus pedidos
IMG, AUD, VID = {".jpg", ".jpeg", ".png", ".webp", ".gif"}, {".mp3", ".m4a", ".wav", ".ogg", ".aac"}, {".mp4", ".webm", ".mov", ".m4v"}
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 400 * 1024 * 1024


def leer(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def leer_seguro(p):
    try:
        d = leer(p)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def guardar_archivo(f, carpeta, sub, nombre, permitidas):
    """Guarda un archivo subido en pedidos/<codigo>/<sub>/ y devuelve su ruta relativa al pedido (p. ej. 'fotos/foto01.jpg')."""
    ext = Path(secure_filename(f.filename or "")).suffix.lower()
    if ext not in permitidas:
        raise ValueError(f"'{f.filename}' no es un formato permitido ({', '.join(sorted(permitidas))}). Si es HEIC, conviértela a JPG.")
    destino = ROOT / carpeta / sub / (nombre + ext)
    destino.parent.mkdir(parents=True, exist_ok=True)
    f.save(destino)
    return f"{sub}/{nombre}{ext}"


def cancion(form, files, pref, carpeta):
    c = {"titulo": form.get(pref + "titulo", "").strip(), "artista": form.get(pref + "artista", "").strip(),
         "enlace": form.get(pref + "enlace", "").strip(), "portada": "", "audio": ""}
    a, p = files.get(pref + "audio"), files.get(pref + "portada")
    n = pref.strip("_") or "cancion"
    if a and a.filename: c["audio"] = guardar_archivo(a, carpeta, "audio", n, AUD)
    if p and p.filename: c["portada"] = guardar_archivo(p, carpeta, "fotos", n + "_portada", IMG)
    return c if (c["titulo"] or c["audio"] or c["enlace"]) else None


@app.get("/")
def inicio():
    return send_from_directory(AQUI, "panel.html")


@app.get("/api/plantillas")
def plantillas():
    out = []
    for j in sorted((ROOT / "plantillas").glob("*/datos.json")):
        d = leer_seguro(j)
        out.append({"id": j.parent.name, "nombre": d.get("nombre_plantilla", j.parent.name), "claves": list(d.keys())})
    return jsonify(out)


@app.get("/api/pedidos")
def pedidos():
    out = []
    for j in sorted((ROOT / "pedidos").glob("*/datos.json"), key=os.path.getmtime, reverse=True):
        d = leer_seguro(j)
        out.append({"codigo": j.parent.name, "para": d.get("para", ""), "plantilla": d.get("nombre_plantilla", d.get("plantilla", "")), "url": BASE_URL + j.parent.name + "/"})
    return jsonify(out)


@app.post("/api/crear")
def crear():
    f, fl = request.form, request.files
    pid = f.get("plantilla", "").strip()
    # Aceptar únicamente identificadores de carpeta seguros y existentes.
    if not re.fullmatch(r"[a-z0-9-]+", pid):
        return jsonify(error="Elige una plantilla válida."), 400
    carpeta_plantilla = ROOT / "plantillas" / pid
    try:
        base = leer(carpeta_plantilla / "datos.json")
        if not (carpeta_plantilla / "index.html").is_file():
            raise FileNotFoundError("La plantilla no contiene index.html.")
    except Exception:
        return jsonify(error="La plantilla seleccionada no existe o está incompleta."), 400
    codigo = "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(6))
    while (ROOT / "pedidos" / codigo).exists():
        codigo = "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(6))
    carpeta = f"pedidos/{codigo}"
    try:
        (ROOT / carpeta).mkdir(parents=True)
        # Copiar también los recursos estáticos de la plantilla (fotos, portadas, etc.).
        # datos.json se genera de nuevo con la personalización del pedido.
        # Amor conserva sus fotos y discos de base; las demás plantillas no arrastran su contenido de ejemplo.
        ignorar = ["datos.json"] if pid == "amor" else ["datos.json", "fotos", "audio", "videos", "discos"]
        shutil.copytree(carpeta_plantilla, ROOT / carpeta, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns(*ignorar))
        d = {k: v for k, v in base.items() if k != "demo"}
        d["para"] = f.get("para", "").strip()
        if "titulo" in base:
            d["titulo"] = f.get("titulo", "").strip() or base.get("titulo", "")
        if "subtitulo" in base:
            d["subtitulo"] = f.get("subtitulo", "").strip() or base.get("subtitulo", "")
        if "tituloCanciones" in base:
            d["tituloCanciones"] = f.get("tituloCanciones", "").strip() or base.get("tituloCanciones", "")
        msg = f.get("mensaje", "").replace("\r\n", "\n").strip()
        if "santa" in base: d["santa"] = {"mensaje": msg, "audio": ""}
        elif "dedicatoria" in base: d["dedicatoria"] = msg
        if "firma" in base: d["firma"] = f.get("firma", "").strip()
        for k in ("desde", "hasta"):
            if k in base: d[k] = f.get(k, "").strip()
            if k + "_texto" in base and f.get(k + "_texto", "").strip(): d[k + "_texto"] = f.get(k + "_texto").strip()
        if "carta" in base: d["carta"] = f.get("carta", "").replace("\r\n", "\n").strip()
        if "linea_tiempo" in base:
            d["linea_tiempo"] = [{"fecha": a, "texto": t.strip()} for a, t in zip(f.getlist("tl_fecha"), f.getlist("tl_texto")) if a and t.strip()]
        if "fotos" in base:
            fotos = []
            for i, (arch, txt) in enumerate(zip(fl.getlist("fotos"), f.getlist("fotos_texto")), 1):
                if not arch.filename: continue
                ext = Path(arch.filename).suffix.lower()
                if ext in VID:
                    fotos.append({"video": guardar_archivo(arch, carpeta, "videos", f"video{i:02d}", VID), "texto": txt.strip()})
                else:
                    fotos.append({"src": guardar_archivo(arch, carpeta, "fotos", f"foto{i:02d}", IMG), "texto": txt.strip()})
            d["fotos"] = fotos
        if "cancion" in base: d["cancion"] = cancion(f, fl, "cancion_", carpeta)
        if "canciones" in base:
            extras = [c for c in (cancion(f, fl, f"extra{i}_", carpeta) for i in range(1, 6)) if c]
            # La plantilla Amor usa enlaces de YouTube y portadas por canción.
            # Si no se agregan canciones nuevas, conserva la lista de ejemplo/base.
            if extras:
                canciones = []
                for c in extras:
                    enlace = (c.get("enlace") or "").strip()
                    match = re.search(r"(?:youtu\\.be/|youtube\\.com/(?:watch\\?v=|embed/|shorts/))([A-Za-z0-9_-]{11})", enlace)
                    youtube = match.group(1) if match else (enlace if re.fullmatch(r"[A-Za-z0-9_-]{11}", enlace) else "")
                    canciones.append({
                        "titulo": c.get("titulo", ""),
                        "artista": c.get("artista", ""),
                        "youtube": youtube,
                        "foto": c.get("portada") or base.get("fotoCanciones", "")
                    })
                d["canciones"] = canciones
        if "nota_de_voz" in base:
            v = fl.get("voz")
            d["nota_de_voz"] = guardar_archivo(v, carpeta, "audio", "voz", AUD) if v and v.filename else ""
        if "sorpresa" in base:
            sp = {"titulo": f.get("sorpresa_titulo", "").strip() or "Rasca para descubrir", "texto": f.get("sorpresa_texto", "").strip()}
            sf = fl.get("sorpresa_foto")
            if sf and sf.filename: sp["foto"] = guardar_archivo(sf, carpeta, "fotos", "sorpresa", IMG)
            if sp["texto"] or sp.get("foto"): d["sorpresa"] = sp
            else: d.pop("sorpresa")
        if "pregunta" in base:
            q = dict(base["pregunta"])
            if f.get("pregunta_texto", "").strip():
                q["texto"] = f["pregunta_texto"].strip()
                q["whatsapp"] = "".join(ch for ch in f.get("pregunta_whatsapp", "") if ch.isdigit())
                if f.get("pregunta_mensaje_si", "").strip(): q["mensaje_si"] = f["pregunta_mensaje_si"].strip()
                d["pregunta"] = q
            else: d.pop("pregunta")
        (ROOT / carpeta / "datos.json").write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")

        aviso = ""
        if "santa" in base and f.get("voz_santa") == "1":
            try:
                sys.path.insert(0, str(ROOT / "herramientas"))
                import generar_voz_santa as gv
                gv.generar(gv.Kokoro(*gv.preparar_modelo()), str(ROOT / carpeta))
            except Exception as e:
                aviso = f"El pedido se creó, pero no se pudo generar la voz de Santa: {e}"
        import qrcode
        url = BASE_URL + codigo + "/"
        qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=12, border=3)
        qr.add_data(url); qr.make(fit=True)
        qr.make_image(fill_color="black", back_color="white").save(ROOT / carpeta / "qr.png")
    except Exception as e:
        shutil.rmtree(ROOT / carpeta, ignore_errors=True)
        return jsonify(error=str(e)), 400
    return jsonify(codigo=codigo, url=url, aviso=aviso)


def git(*a):
    r = subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


@app.post("/api/publicar")
def publicar():
    codigo = "".join(ch for ch in (request.get_json(silent=True) or {}).get("codigo", "") if ch.isalnum() or ch in "-_")
    if not codigo or not (ROOT / "pedidos" / codigo).is_dir():
        return jsonify(ok=False, log="Ese pedido no existe."), 400
    log = []
    for paso in (("add", f"pedidos/{codigo}"), ("commit", "-m", f"Pedido {codigo}")):
        rc, out = git(*paso); log.append(out)
        if rc and paso[0] == "add": return jsonify(ok=False, log="\n".join(log))
    rc, out = git("push", "origin", "main"); log.append(out)
    if rc and ("rejected" in out or "fetch first" in out):
        rc, out = git("pull", "origin", "main", "--rebase"); log.append(out)
        if not rc: rc, out = git("push", "origin", "main"); log.append(out)
    return jsonify(ok=(rc == 0), log="\n".join(x for x in log if x))


@app.get("/sitio/")
@app.get("/sitio/<path:p>")
def sitio(p="index.html"):
    """Vista previa local del proyecto (para ensayar antes de publicar)."""
    if p.endswith("/") or not p: p += "index.html"
    if (ROOT / p).is_dir(): p = p.rstrip("/") + "/index.html"
    return send_from_directory(ROOT, p)


if __name__ == "__main__":
    threading.Timer(1.0, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(host="127.0.0.1", port=5000)
