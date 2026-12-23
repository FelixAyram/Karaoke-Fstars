"""Motor de audio: corre en su propio proceso para que la interfaz nunca lo corte.

Habla con el servidor por un Pipe: recibe órdenes (dict con "c") y manda telemetría
~60 veces por segundo (posición, niveles, notas cantadas)."""
import collections
import gc
import math
import os
import sys
import threading
import time
import traceback
import wave

import numpy as np

from . import calibrar
from .dsp import (B, DEFAULTS, FS, Reverb, VoiceState, delay_block, limiter, mix_song, resample_read)

RSZ = 1 << 16
DRY = 864               # demora propia del procesado de la voz (18 ms, medida en test_grabacion)


def mix_rec(r, g):
    """Mezcla final: cada voz se adelanta su latencia para caer justo sobre la música que
    escuchabas al cantar, se iguala con el volumen de la música y se le ponen los efectos."""
    M = np.concatenate(r["m"]).astype(np.float64)
    n = len(M) // B
    M = M[:n * B]
    rms = lambda x: np.sqrt((x.reshape(n, -1) ** 2).mean(1))
    send, dels = np.zeros(n * B), np.zeros(n * B)
    for i in (0, 1):
        if not r["lat"][i]:
            continue
        z = np.zeros((B, 2), np.float32)
        V = np.concatenate([b[i] if b[i] is not None else z for b in r["v"][:n]]).astype(np.float64)
        k = int(max(0, np.median(r["lat"][i]) + DRY))
        V = np.concatenate([V[k:], np.zeros((min(k, len(V)), 2))])
        a = rms(V[:, 0])
        on = a > max(10 ** (-46 / 20), a.max() * .06)
        if not on.any():
            continue
        mus = np.sqrt((rms(M)[on] ** 2).mean())
        voz = np.sqrt((a[on] ** 2).mean())
        V *= min(6.0, max(.2, 1.15 * max(mus, .03) / voz))
        pan, rev, dly = r["p"][i]
        M[:, 0] += V[:, 0] * min(1.0, 1 - pan)
        M[:, 1] += V[:, 0] * min(1.0, 1 + pan)
        send += V[:, 1] * rev
        dels += V[:, 1] * dly
    L, R = M[:, 0].copy(), M[:, 1].copy()
    rv, lim, eco = Reverb(), np.ones(1), bool(dels.any())
    dl, dls = np.zeros((2, FS * 2)), np.array([float(FS * 2)])
    for j in range(0, n * B, B):
        q = slice(j, j + B)
        rv.run(send[q], g["rev_size"], g["rev_damp"], L[q], R[q])
        if eco:
            delay_block(dels[q], dl, dls, g["del_time"], g["del_fb"], L[q], R[q])
        limiter(L[q], R[q], lim)
    return np.stack([L, R], 1)


class Input:
    """Un dispositivo de entrada. Varios jugadores pueden compartirlo (canal izq/der)."""

    def __init__(self, sd, dev, exclusive):
        info = sd.query_devices(dev)
        self.ch = max(1, min(2, info["max_input_channels"]))
        self.ring = np.zeros((3, RSZ))         # 0 mezcla, 1 izq, 2 der
        self.w = 0
        extra = _extra(sd, dev, exclusive)
        self.stream = sd.InputStream(device=dev, channels=self.ch, samplerate=FS, blocksize=B,
                                     dtype="float32", latency="low", callback=self.cb, extra_settings=extra)
        self.stream.start()
        self.lat = self.stream.latency

    def cb(self, data, n, t, status):
        i = self.w & (RSZ - 1)
        a = data[:, 0]
        b = data[:, -1]
        k = min(n, RSZ - i)
        for row, v in ((0, (a + b) * 0.5), (1, a), (2, b)):
            self.ring[row, i:i + k] = v[:k]
            if k < n:
                self.ring[row, :n - k] = v[k:]
        self.w += n

    def close(self):
        try:
            self.stream.abort()
            self.stream.close()
        except Exception:
            pass


class Reader:
    """Lee un Input al ritmo de la salida, corrigiendo la deriva entre relojes."""

    def __init__(self, inp, chan, margin):
        self.i, self.chan, self.margin = inp, chan, margin
        self.r = None
        self.fill = 0.0
        self.under = 0
        self.buf = np.zeros(B)

    def read(self):
        target = B + self.margin
        w = self.i.w
        if self.r is None:
            if w < target + 8:
                self.buf[:] = 0
                return self.buf
            self.r = float(w - target)
            self.fill = target
        f = w - self.r
        if f < B + 4 or f > target + 3000:
            if f < B + 4:
                self.under += 1
                if self.under > 1 and self.margin < 4800:   # micrófono a los saltos (wifi): más colchón, solo para él
                    self.margin += 192
                    target += 192
            self.r = float(max(4, w - target - (B if f < B + 4 else 0)))
            self.fill = w - self.r
            if w - self.r < B + 4:
                self.buf[:] = 0
                return self.buf
        self.fill += 0.01 * (f - self.fill)
        rate = 1.0 + max(-0.004, min(0.004, (self.fill - target) * 4e-6))
        self.r = resample_read(self.i.ring[self.chan], w, self.r, rate, self.buf)
        return self.buf


def _extra(sd, dev, exclusive):
    api = sd.query_hostapis(sd.query_devices(dev)["hostapi"])["name"]
    if "WASAPI" in api:
        return sd.WasapiSettings(exclusive=True) if exclusive else sd.WasapiSettings(auto_convert=True)
    return None


def list_devices(sd):
    apis = sd.query_hostapis()
    wi = next((i for i, a in enumerate(apis) if "WASAPI" in a["name"]), None)
    if wi is None:
        wi = sd.default.hostapi
    ins, outs = [], []
    for i, d in enumerate(sd.query_devices()):
        if d["hostapi"] != wi:
            continue
        it = {"id": i, "name": d["name"]}
        if d["max_input_channels"]:
            ins.append(it)
        if d["max_output_channels"]:
            outs.append(it)
    a = apis[wi]
    return {"in": ins, "out": outs, "def_in": a["default_input_device"], "def_out": a["default_output_device"]}


class Engine:
    def __init__(self, pipe):
        import sounddevice as sd
        self.sd = sd
        self.pipe = pipe
        self.v = [VoiceState(), VoiceState()]
        self.readers = [None, None]
        self.inputs = {}
        self.out = None
        self.rev = Reverb()
        self.dl = np.zeros((2, FS * 2))
        self.dls = np.array([float(FS * 2)])
        self.lim = np.ones(1)
        self.g = dict(song=0.8, master=0.9, vocal=0.0, rev_size=0.5, rev_damp=0.35, del_time=0.28,
                      del_fb=0.3, bleed=0.6)
        self.orig = self.inst = np.zeros((1, 2), np.float32)
        self.sgain = 1.0
        self.pos = 0
        self.fade = 0.0
        self.playing = False
        self.ended = False
        self.targ = [np.full(1, -1.0), np.full(1, -1.0)]
        self.offs = [0.0, 0.0]                 # corrección manual por micrófono (ms)
        self.rt = [0.0, 0.0]                   # ida y vuelta medida de cada micrófono (muestras)
        self.L, self.R = np.zeros(B), np.zeros(B)
        self.hist = np.zeros((2, 1 << 16))          # referencia para el cancelador
        self.hw = 0
        self.frames = collections.deque(maxlen=4000)
        self.xr = 0
        self.outlat = 0.02
        self.load = 0.0
        self.pk = 0.0
        self.rec = None
        self.cal = None
        self.back = [0, 0]
        self.cfg = {}
        self.err = None
        self.lock = threading.Lock()
        self.zero = np.zeros(B)
        self.zero2 = np.zeros((2, B))
        self.howl = np.ones(2)
        self.hot = [0, 0]
        self.extra = 0.0
        self.send = np.zeros(B)
        self.carry = np.zeros((0, 2), np.float32)
        self.warm()

    def warm(self):
        x = np.zeros(B)
        for v in self.v:
            v.set(dict(aec=1, tune=1, double=.1, harm=4, harm_mix=.1, radio=.1, drive=.1, robot=.1))
            v.p[7] = -200
            for _ in range(4):
                v.run(x + 1e-3 * np.sin(np.arange(B) / 9), x, 60)
            v.__init__()
        self.rev.run(x, .5, .3, self.L, self.R)
        delay_block(x, self.dl, self.dls, .2, .1, self.L, self.R)
        limiter(self.L, self.R, self.lim)
        o = np.zeros((4, 2), np.float32)
        mix_song(o, o, 0, .5, 1., 0., .1, False, self.L, self.R)
        resample_read(np.zeros(RSZ), 0, 10.0, 1.0, x.copy())

    # ---- bucle de audio -------------------------------------------------
    def lat(self, i):
        """Muestras entre lo que se está generando y lo que se está capturando."""
        r = self.readers[i]
        if self.rt[i] != 0:                     # medido: parte fija + colchón actual
            return self.rt[i] + (r.fill if r else B)
        return (self.outlat + (r.i.lat if r else 0.01)) * FS + (r.fill if r else B)

    def block(self):
        L, R = self.L, self.R
        L[:] = 0
        R[:] = 0
        g = self.g
        p0 = self.pos
        song_on = self.playing or self.fade > 0
        if song_on:
            self.pos, self.fade = mix_song(self.orig, self.inst, self.pos, g["vocal"], g["song"] * self.sgain,
                                           self.fade, 1 / 960, self.playing, L, R)
            if self.playing and self.pos >= len(self.orig):
                self.playing = False
                self.ended = True
        rec = self.rec if song_on else None
        if rec is not None:                         # música y voces por separado: la voz va aunque no salga por los parlantes
            rec["m"].append(np.stack([L, R], 1).astype(np.float32))
            nv = [None, None]
            rec["v"].append(nv)
        send = self.send
        send[:] = 0
        dels = 0.0
        for i, v in enumerate(self.v):
            rd = self.readers[i]
            if rd is None:
                continue
            x = rd.read().copy()
            if self.demo:
                x = self.fake(i, p0)
            if self.cal is not None and self.cal["m"] == i:
                self.cal["rec"].append(x.copy())
            back = int(max(0, self.lat(i) - 700)) if v.p[4] > 0 else 0
            if abs(back - self.back[i]) > 300:      # la referencia no se mueve por variaciones chicas
                self.back[i] = back
            back = self.back[i]
            k = (self.hw - back - B)
            ref = np.take(self.hist, np.arange(k, k + B), axis=1, mode="wrap") if v.p[4] > 0 else self.zero2
            sp = p0 - self.lat(i) - self.offs[i] * FS / 1000 - 0.029 * FS
            ti = int((sp + 0.029 * FS) / 480)
            tt = self.targ[i]
            tgt = tt[ti] if 0 <= ti < len(tt) else -1.0
            fresh = v.run(x, ref, tgt)
            if fresh:
                self.frames.append((i, sp / FS, v.st[4], v.st[5], v.st[1], 10 * math.log10(v.st[19] + 1e-12)))
            if rec is not None and v.p[3] <= 0:
                nv[i] = np.stack([v.dry, v.wet], 1).astype(np.float32)
                rec["lat"][i].append(self.lat(i))
                rec["p"][i] = (v.p[2], v.p[26], v.p[27])
            if v.p[3] > 0 or v.p[1] <= 0:
                continue
            # acople: voz fuerte y sostenida sin pausas, creciendo -> baja sola hasta que corta
            self.hot[i] = self.hot[i] + 1 if v.st[1] > -9 and v.p[1] > 0 else max(0, self.hot[i] - 3)
            self.howl[i] = max(.05, self.howl[i] * .985) if self.hot[i] > 170 else min(1.0, self.howl[i] * 1.0008)
            m = v.p[1] * self.howl[i]
            pan = v.p[2]
            a, b = min(1.0, 1 - pan) * m, min(1.0, 1 + pan) * m
            L += v.dry * a
            R += v.dry * b
            send += v.wet * (v.p[26] * m)
            if v.p[27] > 0:
                dels += v.wet * (v.p[27] * m)
        self.rev.run(send, g["rev_size"], g["rev_damp"], L, R)
        if not isinstance(dels, float) or self.dtail > 0:
            self.dtail = FS * 3 // B if not isinstance(dels, float) else self.dtail - 1
            delay_block(self.zero if isinstance(dels, float) else dels, self.dl, self.dls,
                        g["del_time"], g["del_fb"], L, R)
        L *= g["master"]
        R *= g["master"]
        c = self.cal
        if c is not None:
            L[:] = 0
            R[:] = 0
            q = c["pos"]
            s = c["sig"][q:q + B]
            L[:len(s)] = s
            R[:len(s)] = s
            c["pos"] += B
            if q >= len(c["sig"]):
                self.cal = None
                threading.Thread(target=self.finish_cal, args=(c,), daemon=True).start()
        self.pk = max(self.pk * 0.9, limiter(L, R, self.lim))
        j = self.hw & 0xFFFF
        self.hist[0, j:j + B] = L
        self.hist[1, j:j + B] = R
        self.hw += B

    dtail = 0
    demo = bool(os.environ.get("KARAOKE_DEMO"))
    fph = [0.0, 0.0]

    def fake(self, i, p0):
        """Cantante sintético para pruebas: sigue la partitura con errores."""
        t = (p0 - self.lat(i)) / FS
        k = int(t * 100)
        tg = self.targ[i][k] if 0 <= k < len(self.targ[i]) and self.playing else -1
        if tg <= 0:
            return np.random.randn(B) * 2e-4
        bad = math.sin(t * (.5 + .3 * i)) > (.75 if i == 0 else .2)
        m = tg + .25 * math.sin(2 * math.pi * 5.5 * t) + (2.6 if bad else 0) - (12 if i == 0 and tg > 62 else 0)
        f = 440 * 2 ** ((m - 69) / 12)
        ph = self.fph[i] + 2 * math.pi * f / FS * np.arange(1, B + 1)
        self.fph[i] = float(ph[-1] % (2 * math.pi))
        return sum(np.sin(h * ph) * a for h, a in ((1, .1), (2, .12), (3, .07), (4, .03)))

    def cb(self, out, n, t, status):
        a = time.perf_counter()
        if status and status.output_underflow:
            self.xr += 1
        d = t.outputBufferDacTime - t.currentTime
        if 0 < d < 0.5:
            self.outlat += 0.02 * (d - self.outlat)
        try:
            k = 0
            if len(self.carry):
                k = min(n, len(self.carry))
                out[:k, :2] = self.carry[:k]
                self.carry = self.carry[k:]
            while k < n:
                self.block()
                m = min(B, n - k)
                y = np.stack([self.L, self.R], 1)
                out[k:k + m, :2] = y[:m]
                if m < B:
                    self.carry = y[m:].astype(np.float32)
                k += m
        except Exception:
            out[:] = 0
            self.err = traceback.format_exc()
        self.load += 0.03 * ((time.perf_counter() - a) * FS / n - self.load)

    # ---- dispositivos ---------------------------------------------------
    def open(self, cfg):
        """cfg: {out, mics:[{dev, chan}|None x2], margin, exclusive}"""
        with self.lock:
            self.cfg = cfg
            self.stop_streams()
            if cfg.get("rescan"):
                self.sd._terminate()
                self.sd._initialize()
            devs = list_devices(self.sd)
            msgs = []
            ex = bool(cfg.get("exclusive"))

            def find(kind, want, default):
                ls = devs[kind]
                for d in ls:
                    if want and d["name"] == want:
                        return d["id"]
                if want:
                    msgs.append(f"No encuentro «{want}», uso el dispositivo por defecto.")
                return default if default >= 0 else (ls[0]["id"] if ls else None)

            used = []
            for i, m in enumerate(cfg.get("mics", [None, None])):
                self.readers[i] = None
                used.append(None)
                if not m:
                    continue
                dev = find("in", m.get("dev"), devs["def_in"])
                if dev is None:
                    msgs.append("No hay ningún micrófono conectado.")
                    continue
                try:
                    if dev not in self.inputs:
                        try:
                            self.inputs[dev] = Input(self.sd, dev, ex)
                        except Exception:
                            if not ex:
                                raise
                            self.inputs[dev] = Input(self.sd, dev, False)
                    self.readers[i] = Reader(self.inputs[dev], int(m.get("chan", 0)), int(cfg.get("margin", 384)))
                    used[i] = next(d["name"] for d in devs["in"] if d["id"] == dev)
                except Exception as e:
                    msgs.append(f"No pude abrir el micrófono {i + 1}: {e}. Revisá Configuración > Privacidad > Micrófono.")
                self.v[i].reset_aec()
            dev = find("out", cfg.get("out"), devs["def_out"])
            outname = None
            if dev is None:
                msgs.append("No hay ninguna salida de audio.")
            else:
                for e in ([True, False] if ex else [False]):
                    try:
                        self.out = self.sd.OutputStream(device=dev, channels=2, samplerate=FS, blocksize=B,
                                                        dtype="float32", latency="low", callback=self.cb,
                                                        extra_settings=_extra(self.sd, dev, e))
                        self.out.start()
                        self.outlat = self.out.latency
                        outname = next(d["name"] for d in devs["out"] if d["id"] == dev)
                        break
                    except Exception as er:
                        last = er
                else:
                    msgs.append(f"No pude abrir la salida de audio: {last}")
            self.tell(ev="devices", devices=devs, used=used, out=outname, msgs=msgs)

    def stop_streams(self):
        if self.out:
            try:
                self.out.abort()
                self.out.close()
            except Exception:
                pass
            self.out = None
        for i in self.inputs.values():
            i.close()
        self.inputs = {}

    # ---- calibración ----------------------------------------------------
    def start_cal(self, m, full=False):
        """full: silencio + pitidos + voz (prueba completa). Si no, solo el retardo."""
        if self.readers[m] is None or self.out is None:
            return self.tell(ev="cal", ok=False, m=m, full=full, msg="Primero elegí un micrófono y una salida.")
        n = int(0.06 * FS)
        t = np.arange(n) / FS
        ch = np.sin(2 * np.pi * (700 * t + (5000 - 700) / (2 * 0.06) * t * t)) * np.hanning(n) * 0.35
        t0 = calibrar.T_RUIDO if full else 0.0
        total = t0 + calibrar.T_PITIDOS + (calibrar.T_VOZ if full else 0)
        sig = np.zeros(int(FS * total))
        at = [int(FS * (t0 + 0.3 + 0.95 * k)) for k in range(5)]
        for a in at:
            sig[a:a + n] += ch
        self.playing = False
        self.cal = {"m": m, "sig": sig, "at": at, "ch": ch, "pos": 0, "rec": [], "full": full}

    def finish_cal(self, c):
        try:
            x = np.concatenate(c["rec"])
            i = c["m"]
            a, b = (int(FS * calibrar.T_RUIDO), int(FS * (calibrar.T_RUIDO + calibrar.T_PITIDOS))) if c["full"] else (0, len(x))
            at = [k - a for k in c["at"]]
            if not c["full"]:
                lag, _ = calibrar.pitidos(x, c["ch"], at)
                if lag is None:
                    return self.tell(ev="cal", ok=False, m=i, msg="No escuché los pitidos. Subí el volumen o acercá el micrófono al auricular/parlante y probá otra vez.")
                r = dict(ok=True)
            else:
                r = calibrar.ajustar(calibrar.analizar(x[FS // 2:a], x[a:b], x[b + FS // 5:], c["ch"], at))
                lag = r["med"]["lag"]
            if lag is not None:
                fill = getattr(self.readers[i], "fill", B)
                self.rt[i] = lag - fill or 1.0
                self.v[i].reset_aec()
            self.tell(ev="cal", m=i, full=c["full"], ms=lag / FS * 1000 if lag is not None else 0,
                      base=self.rt[i] / FS * 1000 if lag is not None else 0, **r)
        except Exception as e:
            self.tell(ev="error", msg=traceback.format_exc())
            self.tell(ev="cal", ok=False, m=c["m"], full=c["full"], msg=f"La prueba falló: {e}")

    # ---- órdenes --------------------------------------------------------
    def tell(self, **k):
        try:
            self.pipe.send(k)
        except Exception:
            pass

    def cmd(self, m):
        c = m["c"]
        if c == "open":
            self.open(m["cfg"])
        elif c == "voice":
            self.v[m["m"]].set(m["p"])
        elif c == "mix":
            self.g.update({k: float(v) for k, v in m["p"].items() if k in self.g})
        elif c == "offs":
            self.offs[m["m"]] = float(m["ms"])
        elif c == "rt":
            self.rt = [float(x) * FS / 1000 for x in m["ms"]]
        elif c == "load":
            o = np.memmap(m["orig"], np.float32, "r").reshape(-1, 2)
            i = np.memmap(m["inst"], np.float32, "r").reshape(-1, 2) if m.get("inst") else o
            n = min(len(o), len(i))
            if not m.get("keep"):
                self.playing = False
                time.sleep(0.03)
                self.pos, self.fade, self.ended = 0, 0.0, False
            self.orig, self.inst, self.sgain = o[:n], i[:n], float(m.get("gain", 1))
            self.tell(ev="loaded", dur=n / FS)
        elif c == "targets":
            self.targ = [np.asarray(a, np.float64) for a in m["t"]]
        elif c == "play":
            self.ended = False
            self.playing = True
        elif c == "pause":
            self.playing = False
        elif c == "seek":
            was, self.playing = self.playing, False
            time.sleep(0.03)
            self.pos = int(max(0, min(m["t"] * FS, len(self.orig) - 1)))
            self.playing = was
        elif c == "stop":
            self.playing = False
            self.rec = None                     # otro tema o salir: la grabación termina ahí
            time.sleep(0.03)
            self.orig = self.inst = np.zeros((1, 2), np.float32)
            self.pos = 0
            self.targ = [np.full(1, -1.0)] * 2
        elif c == "rec":
            self.rec = dict(m=[], v=[], lat=[[], []], p=[None, None]) if m["on"] else None
        elif c == "save":
            r, self.rec = self.rec, None
            ok = bool(r and r["m"])
            if ok:
                y = (np.clip(mix_rec(r, dict(self.g)), -1, 1) * 32767).astype("<i2")
                with wave.open(m["path"], "wb") as w:
                    w.setnchannels(2)
                    w.setsampwidth(2)
                    w.setframerate(FS)
                    w.writeframes(y.tobytes())
            self.tell(ev="saved", path=m["path"], ok=ok)
        elif c == "calx":
            self.cal = None
        elif c == "cal":
            self.start_cal(m["m"], bool(m.get("full")))
        elif c == "quit":
            self.stop_streams()
            sys.exit(0)

    def telemetry(self):
        while True:
            time.sleep(0.015)
            fr = []
            while self.frames:
                fr.append(self.frames.popleft())
            m = dict(ev="t", pos=max(0.0, (self.pos - self.outlat * FS) / FS), play=self.playing, fr=fr,
                     lv=[[float(v.st[0]), float(v.st[1]), float(v.st[4]), float(v.st[10])] for v in self.v],
                     pk=float(self.pk), xr=self.xr, load=self.load,
                     lat=[round(self.lat(i) / FS * 1000, 1) if self.readers[i] else None for i in range(2)],
                     un=[r.under if r else 0 for r in self.readers])
            if self.ended:
                self.ended = False
                m["end"] = True
            if self.err:
                m["err"], self.err = self.err, None
            try:
                self.pipe.send(m)
            except Exception:
                os._exit(0)


def main(pipe):
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x80)
        ctypes.windll.ole32.CoInitializeEx(None, 0)
    sys.setswitchinterval(0.001)
    e = Engine(pipe)
    gc.collect()
    gc.freeze()
    e.tell(ev="ready", defaults=DEFAULTS)
    threading.Thread(target=e.telemetry, daemon=True).start()
    while True:
        try:
            m = pipe.recv()
        except (EOFError, OSError):
            break
        try:
            e.cmd(m)
        except SystemExit:
            break
        except Exception:
            e.tell(ev="error", msg=traceback.format_exc())
