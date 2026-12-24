"""Sesión de YouTube: la persona entra en la página de Google; acá solo quedan las cookies de youtube.com, cifradas.
La contraseña nunca pasa por la app. Se usa solo cuando YouTube la exige."""
import io
import re
import threading
import time
from contextlib import contextmanager

URL = ("https://accounts.google.com/ServiceLogin?service=youtube&continue="
       "https%3A%2F%2Fwww.youtube.com%2Fsignin%3Faction_handle_signin%3Dtrue%26app%3Ddesktop%26next%3D%252F")
PIDE = re.compile(r"sign in to confirm|not a bot|confirm your age|login required|account cookies", re.I)
ROBOT = re.compile(r"not a bot", re.I)
VENCIDA = "La sesión de YouTube venció"

_lock = threading.Lock()
_txt = ""
_hasta = 0.0                    # hasta cuándo YouTube está exigiendo cuenta en esta conexión
guardar = None                  # la pone el servidor: guarda las cookies cifradas


class Pide(RuntimeError):
    """YouTube exige una cuenta. vencida: ya había una y no la aceptó."""
    def __init__(self, e, vencida=False):
        super().__init__(str(e))
        self.vencida = vencida


def netscape(cs):
    """[(nombre, valor, dominio, ruta, segura, vence)] -> formato que lee yt-dlp. Solo youtube.com."""
    out = ["# Netscape HTTP Cookie File"]
    for n, v, d, p, s, t in cs:
        if d.lstrip(".") != "youtube.com" and not d.endswith(".youtube.com") or re.search(r"[\t\r\n]", n + v):
            continue
        out.append("\t".join((d, "TRUE" if d.startswith(".") else "FALSE", p or "/", "TRUE" if s else "FALSE", str(int(t or time.time() + 365 * 86400)), n, v)))
    return "\n".join(out) + "\n"


def sirve(txt):
    """¿Son las cookies de una sesión iniciada?"""
    n = {l.split("\t")[5] for l in txt.splitlines() if l.count("\t") == 6}
    return "LOGIN_INFO" in n and bool(n & {"SAPISID", "__Secure-3PAPISID", "__Secure-1PAPISID"})


def poner(txt, avisar=True):
    if txt and not sirve(txt):          # guardada a medias o dañada
        txt = ""
    global _txt
    with _lock:
        cambio, _txt = txt != _txt, txt
    if cambio and avisar and guardar:
        guardar(txt)


def activa():
    return bool(_txt)


def exige():
    """YouTube pidió cuenta hace poco: no conviene seguir preguntando sin ella."""
    return time.time() < _hasta


def bloqueo(horas=1):
    global _hasta
    _hasta = time.time() + horas * 3600


@contextmanager
def ydl(opts, con=False):
    """YoutubeDL, con o sin la cuenta. YouTube renueva las cookies: se guardan las nuevas."""
    from yt_dlp import YoutubeDL
    antes = _txt
    f = io.StringIO(antes) if con and antes else None
    with YoutubeDL({**opts, "cookiefile": f} if f else opts) as y:
        yield y
    if f:
        t = f.getvalue().lstrip("\0")
        if sirve(t) and _txt == antes:              # si mientras tanto cerró sesión, no se revive
            poner(t)
