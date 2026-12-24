"""Dos cosas que se actualizan solas: yt-dlp (YouTube cambia seguido) y la app misma, desde GitHub."""
import glob
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from importlib import metadata

from . import HERE, MOVIL, VERSION

DIR = os.path.join(HERE, "datos", "ytdlp")


def num(v):
    return tuple(int(x) for x in re.findall(r"\d+", v))


def usar():
    """Antepone la versión bajada si es más nueva que la incluida. Se llama antes de importar yt_dlp."""
    ds = sorted((d for d in glob.glob(os.path.join(DIR, "*")) if num(os.path.basename(d)) and not d.endswith(".tmp")),
                key=lambda d: num(os.path.basename(d)))
    if ds and num(os.path.basename(ds[-1])) > num(metadata.version("yt-dlp")):
        sys.path.insert(0, ds[-1])
        ds.pop()
    for d in ds:
        shutil.rmtree(d, ignore_errors=True)


def _json(u):
    with urllib.request.urlopen(u, timeout=20) as r:
        return json.load(r)


def _rueda(d, destino):
    f = next(u for u in d["urls"] if u["filename"].endswith("-none-any.whl"))
    with urllib.request.urlopen(f["url"], timeout=60) as r:
        b = r.read()
    if hashlib.sha256(b).hexdigest() != f["digests"]["sha256"]:
        raise ValueError("descarga dañada: " + f["filename"])
    zipfile.ZipFile(io.BytesIO(b)).extractall(destino)


def buscar(cada=86400):
    """Como mucho una vez por día. Devuelve la versión nueva, o None."""
    os.makedirs(DIR, exist_ok=True)
    marca = os.path.join(DIR, "revisado.json")
    try:
        if time.time() - json.load(open(marca))["t"] < cada:
            return None
    except (OSError, ValueError, KeyError):
        pass
    d = _json("https://pypi.org/pypi/yt-dlp/json")
    v, nueva = d["info"]["version"], None
    if num(v) > num(metadata.version("yt-dlp")):        # la que está en uso, incluida o bajada
        fin, tmp = os.path.join(DIR, v), os.path.join(DIR, v + ".tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        _rueda(d, tmp)
        for q in d["info"]["requires_dist"] or []:
            m = re.match(r"yt-dlp-ejs==([\w.]+)", q)
            if m:
                _rueda(_json(f"https://pypi.org/pypi/yt-dlp-ejs/{m[1]}/json"), tmp)
                break
        shutil.rmtree(fin, ignore_errors=True)
        os.replace(tmp, fin)
        nueva = v
    with open(marca, "w") as h:
        json.dump(dict(t=time.time()), h)
    return nueva


# ---- la app ---------------------------------------------------------------
REPO = "https://github.com/FelixAyram/Karaoke-Fstars/releases/"
PRUEBA = os.environ.get("KARAOKE_NUEVA")            # solo para las pruebas automáticas: otra lista de versiones
NUEVA = os.path.join(HERE, "datos", "actualizacion")
INTENTOS = os.path.join(NUEVA, "intentos.json")


def version_nueva():
    """dict(v, url, sha, n) si hay una versión más nueva; url es None si solo se puede bajar a mano."""
    d = _json(PRUEBA or "https://api.github.com/repos/FelixAyram/Karaoke-Fstars/releases/latest")
    v = ".".join(map(str, num(d["tag_name"])))
    if num(v) <= num(VERSION):
        return None
    nombre = "Karaoke-Fstars.apk" if MOVIL else "Karaoke-Fstars-Instalador.exe"
    a = next((a for a in d["assets"] if a["name"] == nombre), {})
    url, sha = a.get("browser_download_url") or "", a.get("digest") or ""
    if not (PRUEBA or url.startswith(REPO + "download/")) or not re.fullmatch("sha256:[0-9a-f]{64}", sha) or intentos(v) >= 2:
        url = None
    return dict(v=v, url=url, sha=sha[7:], n=a.get("size") or 0)


def intentos(v, sumar=False):
    try:
        n = json.load(open(INTENTOS)).get(v, 0)
    except (OSError, ValueError):
        n = 0
    if sumar:
        with open(INTENTOS, "w") as h:
            json.dump({v: n + 1}, h)
    return n


def _sha(f):
    with open(f, "rb") as h:
        return hashlib.file_digest(h, "sha256").hexdigest()


def limpiar():
    """Saca los instaladores que ya se usaron."""
    for f in glob.glob(os.path.join(NUEVA, "*")):
        n = os.path.basename(f)
        if n.endswith(".part") or n.endswith((".exe", ".apk")) and num(n) <= num(VERSION):
            try:
                os.remove(f)
            except OSError:
                pass


def bajar(r, avance=lambda p: None):
    """Baja la versión r y comprueba que sea el archivo publicado. Devuelve su ruta."""
    os.makedirs(NUEVA, exist_ok=True)
    fin = os.path.join(NUEVA, r["v"] + (".apk" if MOVIL else ".exe"))
    if os.path.exists(fin) and _sha(fin) == r["sha"]:
        return fin
    if shutil.disk_usage(NUEVA).free < r["n"] * 2 + (4e8 if MOVIL else 1.5e9):
        raise RuntimeError("No hay espacio para actualizar.")
    m, tmp, t = hashlib.sha256(), fin + ".part", 0
    with urllib.request.urlopen(r["url"], timeout=30) as e, open(tmp, "wb") as h:
        while b := e.read(1 << 18):
            h.write(b)
            m.update(b)
            t += len(b)
            avance(100 * t // max(r["n"], t))
    if m.hexdigest() != r["sha"]:
        os.remove(tmp)
        raise RuntimeError("La actualización llegó dañada. Se vuelve a intentar más tarde.")
    os.replace(tmp, fin)
    return fin


def instalar(r, f, abrir):
    """Windows: lanza el instalador, que espera a que esta app termine de cerrarse. Se llama al salir."""
    import ctypes
    if ctypes.windll.user32.GetSystemMetrics(0x2000) or _sha(f) != r["sha"]:       # Windows se está apagando: otro día
        return False
    intentos(r["v"], True)
    c = [f, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/NOCANCEL", "/MERGETASKS=!escritorio", "/DIR=" + HERE]
    if not glob.glob(os.path.join(glob.escape(HERE), "unins*.exe")):               # versión portable: no se anota en Windows
        c.append("/PORTABLE=1")
    if abrir:
        c.append("/ABRIR=1")
    subprocess.Popen(c, cwd=os.path.dirname(f), close_fds=True, creationflags=0x8 | 0x200)
    return True
