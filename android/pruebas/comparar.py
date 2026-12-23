"""El motor nativo del celular tiene que dar lo mismo que el de la PC (numba). Uso: comparar.py <biblioteca>"""
import ctypes as C
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from app import analysis, dsp  # noqa: E402

K = C.CDLL(os.path.abspath(sys.argv[1]))
D = C.POINTER(C.c_double)
p = lambda a: a.ctypes.data_as(D)
K.kt_voz.restype = C.c_void_p
K.kt_correr.argtypes = [C.c_void_p, D, D, D, C.c_double, D, D]
mal = []


def ver(nombre, valor, tope, menor=True):
    ok = valor <= tope if menor else valor >= tope
    print(f"{'bien' if ok else 'MAL '}  {nombre}: {valor:.4g} (límite {tope})", flush=True)
    if not ok:
        mal.append(nombre)


rng = np.random.default_rng(1)
B, FS = dsp.B, dsp.FS
n = FS * 6 // B
t = np.arange(n * B) / FS
midi = 57 + 3 * np.floor(t * 1.5) % 9 + .3 * np.sin(2 * np.pi * 5.5 * t)
ph = 2 * np.pi * np.cumsum(440 * 2 ** ((midi - 69) / 12)) / FS
voz = sum(a * np.sin(h * ph) for h, a in ((1, .1), (2, .12), (3, .07), (4, .03))) * (np.sin(2 * np.pi * .4 * t) > -.6)
mus = np.cumsum(rng.standard_normal((2, n * B)), 1)
mus = np.stack([m - np.convolve(m, np.ones(200) / 200, "same") for m in mus]) * .02
ir = rng.standard_normal(3000) * np.exp(-np.arange(3000) / 500) * .05
eco = np.convolve(mus.sum(0), ir)[:n * B]
ruido = rng.standard_normal(n * B) * 1e-3

CASOS = {
    "natural": {}, "parlantes": dict(aec=1, antifb=1), "autotune": dict(tune=1, tune_speed=1), "escala": dict(tune=1, tune_mode=1, tune_key=2, tune_scale=1),
    "coro": dict(harm=4, harm_mix=.4, double=.4), "robot": dict(robot=1), "radio y saturación": dict(radio=1, drive=.3), "tonos": dict(eq_low=4, eq_high=-3, shift=5)}
for nombre, caso in CASOS.items():
    x = voz + ruido + (eco if caso.get("aec") else 0)
    v = dsp.VoiceState()
    v.set(caso)
    h = K.kt_voz()
    a, b, na, nb = [], [], [], []
    st = np.zeros(24)
    y = np.zeros(B)
    for i in range(n):
        q = slice(i * B, i * B + B)
        r = np.ascontiguousarray(mus[:, q])
        tg = float(round(midi[i * B]))
        f1 = v.run(x[q].copy(), r, tg)
        f2 = K.kt_correr(h, p(v.p), p(np.ascontiguousarray(x[q])), p(r), tg, p(y), p(st))
        assert bool(f1) == bool(f2)
        a.append(v.dry.copy())
        b.append(y.copy())
        na.append(v.st[4])
        nb.append(st[4])
    a, b, na, nb = np.concatenate(a), np.concatenate(b), np.array(na), np.array(nb)
    dif = np.abs(na - nb)
    ver(f"{nombre}: notas distintas (%)", (dif > .1).mean() * 100, 1.5)
    ra, rb = (np.sqrt((z.reshape(n, -1) ** 2).mean(1)) for z in (a, b))
    ver(f"{nombre}: diferencia de volumen (dB)", abs(20 * math.log10(np.sqrt((rb ** 2).mean()) / np.sqrt((ra ** 2).mean()))), .3)
    ver(f"{nombre}: parecido del sonido", np.corrcoef(a, b)[0, 1], .98 if nombre != "coro" else .95, False)
    if nombre == "parlantes":
        lim = lambda z: 10 * math.log10((z ** 2).mean())
        print(f"      eco que entra {lim(eco):.1f} dB")

m = np.abs(rng.standard_normal((300, 640))) ** 3
s1, s2 = np.zeros((300, analysis.NP)), np.zeros((300, analysis.NP))
analysis._salience(m, s1, 7.8125)
K.k_saliencia.argtypes = [D, C.c_int, C.c_int, C.c_double, D]
K.k_saliencia(p(m), 300, 640, 7.8125, p(s2))
ver("saliencia: diferencia", np.abs(s1 - s2).max() / s1.max(), 1e-9)
cam = np.zeros(300, np.int64)
K.k_viterbi.argtypes = [D, C.c_int, C.c_int, C.c_double, C.POINTER(C.c_int64)]
K.k_viterbi(p(s1), 300, analysis.NP, 1.6, cam.ctypes.data_as(C.POINTER(C.c_int64)))
ver("camino de la melodía: pasos distintos", (cam != analysis._viterbi(s1, 1.6)).sum(), 0)

F = C.POINTER(C.c_float)
fp = lambda z: z.ctypes.data_as(F)
K.k_remuestrear.argtypes = [F, C.c_int64, C.c_int, C.c_int, F, C.POINTER(C.c_int64)]
for a, b in ((44100, 48000), (44100, 16000), (48000, 16000), (24000, 48000)):
    f0 = 1000.
    x = np.sin(2 * np.pi * f0 * np.arange(a * 2) / a).astype(np.float32)
    x = np.stack([x, -x], 1).copy()
    y = np.zeros((b * 2 + 500, 2), np.float32)
    m = C.c_int64(len(y))
    K.k_remuestrear(fp(x), len(x), a, b, fp(y), C.byref(m))
    ver(f"{a}->{b}: largo de más", abs(m.value - 2 * b), 3)
    z = y[500:2 * b - 500]
    e = z[:, 0] - np.sin(2 * np.pi * f0 * np.arange(500, 2 * b - 500) / b)
    ver(f"{a}->{b}: error (dB)", 20 * math.log10(np.abs(e).max() + 1e-12), -60)
x = np.sin(2 * np.pi * 12000 * np.arange(88200) / 44100).astype(np.float32)
x = np.stack([x, x], 1).copy()
y = np.zeros((33000, 2), np.float32)
m = C.c_int64(33000)
K.k_remuestrear(fp(x), len(x), 44100, 16000, fp(y), C.byref(m))
ver("44100->16000: agudos que se cuelan (dB)", 20 * math.log10(np.abs(y[500:31000]).max() + 1e-12), -50)

K.k_tono.argtypes = [F, C.c_int64, C.c_double, F]
x = (.3 * np.sin(2 * np.pi * 440 * np.arange(FS * 4) / FS) * (np.arange(FS * 4) > FS * 2)).astype(np.float32)
x = np.stack([x, x], 1).copy()
y = np.zeros_like(x)
t0 = time.time()
K.k_tono(fp(x), len(x), 3.0, fp(y))
t1 = time.time() - t0
z = y[FS * 3 - 8192:FS * 3 + 8192, 0]
f = np.abs(np.fft.rfft(z * np.hanning(len(z)))).argmax() * FS / len(z)
ver("cambio de tono: error (Hz)", abs(f - 440 * 2 ** .25), 3)
ini = np.argmax(np.abs(y[:, 0]) > .1) / FS
ver("cambio de tono: corrimiento (ms)", abs(ini - 2) * 1000, 45)
print(f"      {4 / t1:.0f} veces más rápido que la canción")
print("TODO BIEN" if not mal else f"FALLAN {len(mal)}: {mal}")
sys.exit(bool(mal))
