"""Motor de audio del celular: las mismas órdenes que engine.py, pero el sonido lo hace la biblioteca nativa."""
import ctypes as C
import os
import threading
import time
import traceback

import numpy as np

from . import calibrar, movil
from .dsp import DEFAULTS, FS, PARAMS
from .engine import B, Engine
from .nativo import L, d, f

NOMBRE = dict(parlante="Parlante del celular", cable="Auriculares con cable", bt="Bluetooth")


class Lector:
    fill = B


class Motor(Engine):
    demo = False

    def __init__(self, pipe):                                # sin el del padre: no hay sounddevice
        self.pipe = pipe
        self.g = dict(song=.8, master=.9, vocal=0., rev_size=.5, rev_damp=.35, del_time=.28, del_fb=.3)
        self.p = {}
        self.offs = self.rt = 0.
        self.readers = [Lector(), None]
        self.v = [self]
        self.song = self.cal = self.crudo = None
        self.cfg = dict(margin=384)
        self.e, self.fr = np.zeros(15), np.zeros((256, 5))
        self.ruta = "parlante"
        self.despierto = True
        self.playing = False
        if os.environ.get("KARAOKE_DEMO"):
            L.k_demo(1)

    def reset_aec(self):
        L.k_aec0()

    def abrir(self):
        msg = C.create_string_buffer(200)
        self.ruta = movil.ruta()
        r = L.k_abrir(int(self.cfg.get("margin", 384)), msg)
        if msg.value:
            print("AUDIO:", msg.value.decode("utf8", "replace"), flush=True)
        av = []
        if not r & 1:
            av.append("No pude abrir el micrófono. Revisá que la app tenga permiso y que no lo esté usando otra.")
        if not r & 2:
            av.append("No pude abrir la salida de audio.")
        self.tell(ev="devices", devices={"in": [], "out": [], "def_in": 0, "def_out": 0}, ruta=self.ruta,
                  used=["Micrófono del celular" if r & 1 else None, None], suena=NOMBRE.get(self.ruta), msgs=av)

    def start_cal(self, m, full=False):
        n = int(.06 * FS)
        t = np.arange(n) / FS
        ch = np.sin(2 * np.pi * (700 * t + (5000 - 700) / (2 * .06) * t * t)) * np.hanning(n) * .35
        t0 = calibrar.T_RUIDO if full else 0.
        sig = np.zeros(int(FS * (t0 + calibrar.T_PITIDOS + (calibrar.T_VOZ if full else 0))))
        at = [int(FS * (t0 + .3 + .95 * k)) for k in range(5)]
        for a in at:
            sig[a:a + n] += ch
        rec = np.zeros(len(sig), np.float32)
        movil.foco(True)
        self.cal = dict(m=0, sig=sig, at=at, ch=ch, x=rec, full=full)
        L.k_prueba(d(sig), len(sig), f(rec))

    def cmd(self, m):
        c = m["c"]
        if c == "open":
            self.cfg = m["cfg"]
            if self.despierto:
                self.abrir()
        elif c == "reabrir":
            self.despierto = True
            self.abrir()
        elif c == "dormir":
            self.despierto = False
            L.k_play(0)
            L.k_prueba(None, 0, None)
            self.cal = None
            time.sleep(.05)
            L.k_cerrar()
            movil.foco(False)
        elif c == "voice":
            if m["m"] == 0:
                self.p = {**DEFAULTS, **m["p"]}
                L.k_voz(d(np.array([float(self.p[k]) for k in PARAMS])))
        elif c == "mix":
            self.g.update({k: float(v) for k, v in m["p"].items() if k in self.g})
            L.k_mezcla(d(np.array(list(self.g.values()))))
        elif c == "offs":
            if m["m"] == 0:
                self.offs = float(m["ms"])
                L.k_retardos(self.offs, self.rt)
        elif c == "rt":
            self.rt = float(m["ms"][0]) * FS / 1000
            L.k_retardos(self.offs, self.rt)
        elif c == "load":
            o = np.memmap(m["orig"], np.float32, "r").reshape(-1, 2)
            i = np.memmap(m["inst"], np.float32, "r").reshape(-1, 2) if m.get("inst") else o
            n = min(len(o), len(i))
            vieja = self.song
            L.k_cancion(f(o), f(i), n, float(m.get("gain", 1)), int(bool(m.get("keep"))))
            time.sleep(.3)                                   # el audio suelta la anterior antes de cerrarla
            self.song = (o, i)
            del vieja
            self.tell(ev="loaded", dur=n / FS)
        elif c == "targets":
            t = np.ascontiguousarray(m["t"][0], np.float64)
            L.k_notas(d(t), len(t))
        elif c == "play":
            movil.foco(True)
            L.k_play(1)
        elif c == "pause":
            L.k_play(0)
        elif c == "seek":
            L.k_ir(float(m["t"]))
        elif c == "stop":
            L.k_play(0)
            L.k_grabar(None)
            L.k_cancion(None, None, 0, 1., 0)
            L.k_notas(d(np.full(1, -1.)), 1)
            time.sleep(.3)
            self.song = None
            movil.foco(False)
        elif c == "rec":
            self.crudo = os.path.join(os.path.dirname(m["en"]), "datos", "crudo.tmp") if m["on"] else None
            L.k_grabar(os.fsencode(self.crudo) if self.crudo else None)
        elif c == "save":
            L.k_grabar(None)
            ok, path = False, m["path"]
            if self.crudo:
                p, g, msg = self.p, self.g, C.create_string_buffer(200)
                ok = bool(L.k_mezclar(os.fsencode(self.crudo), os.fsencode(path), d(np.array(
                    [g["rev_size"], g["rev_damp"], g["del_time"], g["del_fb"], p["pan"], p["reverb"], p["delay"]], np.float64)), msg))
                if msg.value:
                    print("GRABACIÓN:", msg.value.decode("utf8", "replace"), flush=True)
                os.path.exists(self.crudo) and os.remove(self.crudo)
                if not ok and os.path.exists(path):
                    os.remove(path)
                self.crudo = None
            self.tell(ev="saved", path=path, ok=ok)
        elif c == "calx":
            L.k_prueba(None, 0, None)
            self.cal = None
        elif c == "cal":
            self.start_cal(0, bool(m.get("full")))
        elif c == "quit":
            L.k_cerrar()

    def telemetry(self):
        roto = 0
        while True:
            time.sleep(.016)
            try:
                n = L.k_estado(d(self.e), d(self.fr), len(self.fr))
                e = self.e
                c = self.cal
                if c and not L.k_probando():
                    self.cal = None
                    self.readers[0].fill = float(e[14])
                    c["rec"] = [c["x"].astype(np.float64)]
                    threading.Thread(target=self.cierra_cal, args=(c,), daemon=True).start()
                self.tell(ev="t", pos=float(e[0]), play=bool(e[1]), fr=[(0, *map(float, x)) for x in self.fr[:n]],
                          lv=[[float(x) for x in e[2:6]], [0, -120, 0, 0]], pk=float(e[6]), xr=int(e[7]), load=float(e[8]),
                          lat=[round(float(e[9]) / FS * 1000, 1), None], un=[int(e[10]), 0], **({"end": True} if e[11] else {}))
                if e[12] and self.despierto and time.time() - roto > 1.5:      # Android cortó el audio (cambio de auriculares)
                    roto = time.time()
                    self.pipe.b.put(dict(c="reabrir"))
            except Exception:
                traceback.print_exc()
                time.sleep(1)

    def cierra_cal(self, c):
        rt, self.rt = self.rt, [0.]                          # finish_cal() anota el retardo en una lista
        self.finish_cal(c)
        self.rt = self.rt[0] or rt
        L.k_retardos(self.offs, self.rt)


def main(pipe):
    e = Motor(pipe)
    e.tell(ev="ready", defaults=DEFAULTS)
    threading.Thread(target=e.telemetry, daemon=True).start()
    while True:
        try:
            e.cmd(pipe.recv())
        except Exception:
            e.tell(ev="error", msg=traceback.format_exc())
