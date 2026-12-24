"""Búsqueda y descarga desde YouTube con yt-dlp."""
import glob
import itertools
import json
import os
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import sys

from . import MOVIL, cuenta

NOWIN = 0x08000000 if sys.platform == "win32" else 0


def ffmpeg():
    propio = os.path.join(os.path.dirname(sys.executable), "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
    f = shutil.which("ffmpeg") or (propio if os.path.exists(propio) else None)
    if f:
        return f
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        raise RuntimeError("Falta ffmpeg. Instalalo con: winget install Gyan.FFmpeg")


def _opts(**k):
    if MOVIL:
        o = dict(quiet=True, no_warnings=True, noprogress=True, noplaylist=True, socket_timeout=15, retries=5, fragment_retries=5,
                 concurrent_fragment_downloads=4, fixup="never", js_runtimes={"quickjs": {"path": os.environ.get("KARAOKE_QJS")}})
        return {**o, **k}
    deno = os.path.join(os.path.dirname(sys.executable), "deno.exe" if sys.platform == "win32" else "deno")
    o = dict(quiet=True, no_warnings=True, noprogress=True, noplaylist=True, socket_timeout=15, retries=5,
             fragment_retries=5, ffmpeg_location=ffmpeg(), concurrent_fragment_downloads=4)
    if os.path.exists(deno):
        o["js_runtimes"] = {"deno": {"path": deno}}
    o.update(k)
    return o


def js():
    """Comprueba el intérprete que resuelve los acertijos de YouTube en el celular."""
    try:
        r = subprocess.run([os.environ["KARAOKE_QJS"], "-e", "console.log(6*7)"], capture_output=True, timeout=10)
        return "anda" if r.stdout.strip() == b"42" else f"falla ({r.returncode}) {r.stderr[-200:]}"
    except Exception as e:
        return repr(e)


def search(q, n=20):
    with cuenta.ydl(_opts(extract_flat=True, skip_download=True)) as y:
        r = y.extract_info(f"ytsearch{n}:{q}", download=False)
    return [_ficha(e) for e in r.get("entries") or [] if _cantable(e)]


def _cantable(e):
    return bool(e and e.get("id") and e.get("duration") and 45 <= e["duration"] <= 1200)


def _ficha(e):
    return dict(id=e["id"], title=e.get("title") or "", channel=e.get("channel") or e.get("uploader") or "",
                dur=e["duration"], views=e.get("view_count") or 0, thumb=f"https://i.ytimg.com/vi/{e['id']}/mqdefault.jpg")


class Busqueda:
    """Resultados de a páginas: cada una sigue donde quedó la anterior, sin volver a pedir lo ya visto."""
    PAG = 20

    def __init__(self, q):
        self.q, self.t = q, time.time()
        self.pags, self.vistos, self.fin = [], set(), False
        self.lock, self.it = threading.Lock(), None

    def pagina(self, p):
        """(videos, ¿hay más?)"""
        with self.lock:
            while len(self.pags) <= p and not self.fin:
                self.pags.append(self._sigue())
            return (self.pags[p] if p < len(self.pags) else []), not self.fin or p + 1 < len(self.pags)

    def _sigue(self):
        from yt_dlp import YoutubeDL
        try:
            if self.it is None:                     # generador: YouTube se consulta recién al avanzar
                y = YoutubeDL(_opts(extract_flat=True, skip_download=True))
                r = y.extract_info(f"ytsearchall:{self.q}", download=False, process=False)
                self.it = iter(r.get("entries") or [])
            out = []
            nuevos = (e for e in self.it if e and e.get("id") not in self.vistos)
            for e in itertools.islice(nuevos, self.PAG * 4):        # tope por si casi nada sirve
                self.vistos.add(e.get("id"))
                if _cantable(e):
                    out.append(_ficha(e))
                    if len(out) == self.PAG:
                        return out
            if len(out) < self.PAG // 2:
                self.fin = True
            return out
        except Exception:
            self.it = None                          # un generador que falló no sigue: la próxima arranca otro
            raise


def info(vid, slow=False):
    u = f"https://www.youtube.com/watch?v={vid}"
    directo = cuenta.exige() and cuenta.activa()
    if not directo:
        try:
            return _info(u, slow)
        except Exception as e:
            if not cuenta.PIDE.search(str(e)):
                raise
            if cuenta.ROBOT.search(str(e)):
                cuenta.bloqueo()
            if not cuenta.activa():
                raise cuenta.Pide(e)
    try:
        with cuenta.ydl(_opts(skip_download=True), True) as y:
            return y.extract_info(u, download=False)
    except Exception as e:
        if directo:                        # quizás YouTube ya no exige la cuenta
            try:
                return _info(u, slow)
            except Exception:
                pass
        raise cuenta.Pide(e, True) if cuenta.PIDE.search(str(e)) else e


def _info(u, slow):
    try:                                   # cliente rápido (~2 s): no exige resolver JavaScript
        if slow:
            raise ValueError
        with cuenta.ydl(_opts(skip_download=True, extractor_args={"youtube": {"player_client": ["visionos"]}})) as y:
            i = y.extract_info(u, download=False)
        if any(f.get("acodec") not in (None, "none") and f.get("protocol") == "https" for f in i["formats"]):
            return i
    except Exception as e:
        if cuenta.PIDE.search(str(e)):     # insistir no ayuda: exige una cuenta
            raise
    with cuenta.ydl(_opts(skip_download=True)) as y:
        return y.extract_info(u, download=False)


def fetch(inf, folder, kind, height=720, hook=None):
    """kind: audio | video. Usa la info ya extraída para no volver a consultar la página."""
    from yt_dlp import YoutubeDL
    old = [f for f in glob.glob(os.path.join(folder, kind + ".*")) if not f.endswith((".part", ".ytdl", ".f32"))]
    if old:
        return old[0]
    if kind == "audio":
        f = "bestaudio[ext=m4a]/bestaudio/best"
    else:
        f = (f"bestvideo[height<={height}][vcodec^=avc1]/bestvideo[height<={height}][ext=webm]/"
             f"bestvideo[height<={height}]/best[height<={height}]/best")
    hooks = [lambda d: hook(d.get("downloaded_bytes") or 0, d.get("total_bytes") or d.get("total_bytes_estimate") or 0)] if hook else []
    with YoutubeDL(_opts(format=f, outtmpl=os.path.join(folder, kind + ".%(ext)s"), progress_hooks=hooks)) as y:
        i = json.loads(json.dumps(y.sanitize_info(inf)))
        for k in ("requested_formats", "requested_downloads", "format", "format_id", "url", "ext"):
            i.pop(k, None)
        y.process_ie_result(i, download=True)
    return [f for f in glob.glob(os.path.join(folder, kind + ".*")) if not f.endswith((".part", ".ytdl", ".f32"))][0]


def decode(src, dst48, dst16):
    """Decodifica a crudo: 48 kHz para reproducir y 16 kHz para medir la melodía."""
    if MOVIL and "KARAOKE_MOTOR" not in os.environ:
        from .nativo import decodificar
        return decodificar(src, dst48, dst16)
    c = [ffmpeg(), "-v", "error", "-y", "-i", src, "-map", "0:a:0", "-ac", "2", "-ar", "48000", "-f", "f32le", dst48]
    if dst16:
        c += ["-map", "0:a:0", "-ac", "2", "-ar", "16000", "-f", "f32le", dst16]
    r = subprocess.run(c, capture_output=True, creationflags=NOWIN)
    if r.returncode:
        raise RuntimeError("ffmpeg no pudo leer el audio: " + r.stderr.decode("utf8", "replace")[-300:])


def comprimir(wav):
    """Grabación .wav -> .m4a. Si algo sale mal, queda el .wav."""
    m4a = wav[:-4] + ".m4a"
    r = subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", wav, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", m4a],
                       capture_output=True, creationflags=NOWIN)
    if r.returncode or not os.path.exists(m4a) or os.path.getsize(m4a) < 1000:
        return wav
    os.remove(wav)
    return m4a


def transpose(pares, semis, desde=0.0, listo=None):
    """Cambia el tono sin cambiar la velocidad. pares: [(origen, destino)]. Va en trozos paralelos
    empezando por el segundo `desde`; llama a listo() cuando lo que viene ya se puede escuchar."""
    fs, m, cola = 48000, 960, 12000                         # uniones de 20 ms, 0,25 s de margen
    paso = fs * 12
    X, Y, tareas = [], [], []
    for src, dst in pares:
        x = np.memmap(src, np.float32, "r").reshape(-1, 2)
        with open(dst, "wb") as h:
            h.truncate(x.size * 4)
        X.append(x)
        Y.append(np.memmap(dst, np.float32, "r+").reshape(-1, 2))
        tareas += [(a, len(X) - 1) for a in range(0, len(x), paso)]
    p0 = int(desde * fs) // paso * paso
    tareas.sort(key=lambda t: (t[0] < p0, t[0]))
    lock = threading.Lock()

    def trozo(t):
        a, q = t
        n = len(X[q])
        i, b = max(0, a - cola), min(n, a + paso + cola)
        if MOVIL:
            from .nativo import tono
            return pegar(a, q, i, b, n, tono(X[q][i:b], semis))
        r = subprocess.run([ffmpeg(), "-v", "error", "-f", "f32le", "-ar", str(fs), "-ac", "2", "-i", "-", "-af",
                            f"rubberband=pitch={2 ** (semis / 12):.6f}:pitchq=speed:channels=together",
                            "-f", "f32le", "-"], input=X[q][i:b].tobytes(), capture_output=True, creationflags=NOWIN)
        if r.returncode:
            raise RuntimeError("no se pudo cambiar el tono: " + r.stderr.decode("utf8", "replace")[-300:])
        pegar(a, q, i, b, n, np.frombuffer(r.stdout, np.float32).reshape(-1, 2))

    def pegar(a, q, i, b, n, z):
        k = np.zeros((b - i, 2), np.float32)
        k[:min(len(z), b - i)] = z[:b - i]
        ini, fin = max(0, a - m), min(n, a + paso)
        k = k[ini - i:fin - i]
        g = np.linspace(0, 1, m, dtype=np.float32)[:, None]
        if a:
            k[:m] *= g
        if fin < n:
            k[-m:] *= 1 - g
        with lock:                                          # cada trozo suma su parte del fundido
            Y[q][ini:fin] += k
    with ThreadPoolExecutor(6) as ex:
        for j, _ in enumerate(ex.map(trozo, tareas)):
            if listo and j == min(len(tareas), 3 * len(pares)) - 1:
                listo()
    for y in Y:
        y.flush()
