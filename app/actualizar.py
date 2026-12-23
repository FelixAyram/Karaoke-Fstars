"""YouTube cambia seguido: baja solo la última versión de yt-dlp desde PyPI y la usa al abrir la próxima vez."""
import glob
import hashlib
import io
import json
import os
import re
import shutil
import sys
import time
import urllib.request
import zipfile
from importlib import metadata

from . import HERE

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
