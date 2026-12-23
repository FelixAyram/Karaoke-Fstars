"""Mide la melodía del cantante y atenúa su voz. Todo con señal clásica, sin IA:
canal central del estéreo -> picos espectrales -> suma de armónicos -> camino óptimo.
También alinea archivos UltraStar y letras con el audio real del video."""
import math
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import MOVIL
from numba import njit

SR = 16000
HOP = 320                       # 20 ms
DT = HOP / SR
N = 2048
CENTS = 20                      # resolución: 5 casillas por semitono
F0 = 73.4162                    # Re2 (midi 38)
M0 = 38.0
VER = 3                         # subir al cambiar melody(): invalida lo guardado
HP, HT, HF, WB = 1.2, 4, 8, 1.5   # filtros de melody(), elegidos con pruebas/exp_voz.py
NP = 240                        # 38 .. 86


@njit(cache=True, nogil=True, fastmath=True)
def _salience(mag, out, hz):
    nf, nb = mag.shape
    wt = np.array([0.0, 1.0, .85, .72, .61, .52, .44, .37, .32, .27, .23])
    for f in range(nf):
        m = mag[f]
        mx = 0.0
        for k in range(8, nb - 1):
            if m[k] > mx:
                mx = m[k]
        if mx < 1e-4:
            continue
        for k in range(8, nb - 1):
            v = m[k]
            if v > m[k - 1] and v >= m[k + 1] and v > mx * 0.012:
                a, b, c = math.log(m[k - 1] + 1e-9), math.log(v + 1e-9), math.log(m[k + 1] + 1e-9)
                d = a - 2 * b + c
                s = 0.5 * (a - c) / d if d < -1e-9 else 0.0
                fr = (k + s) * hz
                amp = v ** 0.55
                for h in range(1, 11):
                    p = 12 * math.log2(fr / h / F0) * (100 / CENTS)
                    if p < 0:
                        break
                    if p > NP + 3:
                        continue
                    i0 = int(round(p))
                    for i in range(max(0, i0 - 3), min(NP, i0 + 4)):
                        x = (i - p) / 3.5
                        if abs(x) < 1:
                            w = math.cos(x * math.pi / 2)
                            out[f, i] += wt[h] * amp * w * w


@njit(cache=True, nogil=True, fastmath=True)
def _viterbi(S, jump):
    nf, n = S.shape
    back = np.zeros((nf, n), np.int16)
    cur = S[0].copy()
    nxt = np.empty(n)
    R = 9
    for f in range(1, nf):
        bi = 0
        for i in range(n):
            if cur[i] > cur[bi]:
                bi = i
        far = cur[bi] - jump
        for i in range(n):
            b, bj = far, bi
            for j in range(max(0, i - R), min(n, i + R + 1)):
                v = cur[j] - 0.035 * abs(i - j)
                if v > b:
                    b, bj = v, j
            nxt[i] = b + S[f, i]
            back[f, i] = bj
        cur, nxt = nxt, cur
        m = cur.max()
        for i in range(n):
            cur[i] -= m
    path = np.empty(nf, np.int64)
    path[nf - 1] = cur.argmax()
    for f in range(nf - 1, 0, -1):
        path[f - 1] = back[f, path[f]]
    return path


EB = np.unique(np.round(np.geomspace(200, 4600, 19) / (SR / N)).astype(int))


def onsets(BA):
    """Cuánto arranca una sílaba en cada instante: subida de energía de la voz, banda por banda."""
    L = np.log1p(BA / (np.percentile(BA, 90, 0) * .1 + 1e-9))
    L = (np.roll(L, 1, 0) + L * 2 + np.roll(L, -1, 0)) / 4
    f = np.maximum(0, np.roll(L, -2, 0) - np.roll(L, 2, 0)).mean(1)
    f[:3] = f[-3:] = 0
    return (f / (np.percentile(f, 95) + 1e-9)).astype(np.float32)


def word_mask(words, nf):
    m = np.zeros(nf, bool)
    for a, b in words:
        m[max(0, int(a / DT) - 3):max(0, int(b / DT) + 3)] = True
    return m


def background(M, S, low, mask, ex, k=21):
    """Acompañamiento bajo la voz, sin IA (idea de REPET-SIM / Kernel Additive Modelling):
    cada instante se compara con el resto del tema por lo que suena a los costados y en los
    graves, donde casi no hay voz, y se toma la mediana de los más parecidos. La letra dice
    dónde NO se canta, y esos momentos tienen prioridad: ahí el fondo está solo."""
    nf = len(M)
    eb = np.r_[0:40:4, 40:120:8, 120:320:20, 320:640:40]
    f = lambda A: np.log1p(20 * np.add.reduceat(A, eb, 1) / (A.mean() * 8 + 1e-9))
    X = np.concatenate([f(S), 2 * f(low)], 1)
    X -= X.mean(1, keepdims=True)
    X = np.concatenate([np.roll(X, j, 0) for j in (-6, 0, 6)], 1)
    X = (X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)).astype(np.float32)
    out = np.empty_like(M)
    pen = np.where(mask, 0.12, 0).astype(np.float32) if (~mask).sum() > 300 else np.zeros(nf, np.float32)

    def part(a):
        b = min(nf, a + 240)
        fi = np.arange(a, b, 3)                            # el fondo cambia lento: 1 de cada 3 tramas
        C = X[fi] @ X.T - pen
        for r, j in enumerate(fi):                         # no vale compararse consigo mismo
            C[r, max(0, j - 40):j + 41] = -1
        ix = np.argpartition(-C, k, 1)[:, :k]
        out[a:b] = np.repeat(np.partition(M[ix], k // 2, 1)[:, k // 2], 3, 0)[:b - a]
    list(ex.map(part, range(0, nf, 240)))
    return out


def melody(x16, words=None):
    """x16: (n,2) a 16 kHz; words: [(inicio, fin)] de la letra, si hay. Devuelve dict con
    pitch (midi), fuerza de voz y croma. No usa IA."""
    n = len(x16)
    nf = max(1, n // HOP)
    pad = np.zeros((N // 2, 2), np.float32)
    x = np.concatenate([pad, x16.astype(np.float32), pad, pad])
    win = np.hanning(N).astype(np.float32)
    hz = SR / N
    k1 = int(5000 / hz)
    S = np.zeros((nf, NP), np.float32)
    fr = np.arange(k1) * hz
    band = (fr > 250) & (fr < 4000)
    M, side, low = (np.empty((nf, k1), np.float32) for _ in range(3))
    mask = word_mask(words, nf) if words else None
    if mask is not None and mask.sum() < 200:
        mask = None

    def espectro(a):
        b = min(nf, a + 400)
        idx = np.arange(a, b)[:, None] * HOP + np.arange(N)[None]
        L = np.fft.rfft(x[idx, 0] * win, axis=1)[:, :k1]
        R = np.fft.rfft(x[idx, 1] * win, axis=1)[:, :k1]
        C = np.abs(L + R) * 0.5
        M[a:b] = C * center_mask(L, R)
        side[a:b] = np.abs(L - R)
        low[a:b] = C * (fr < 180)

    with ThreadPoolExecutor(6) as ex:
        tr = range(0, nf, 400)
        list(ex.map(espectro, tr))
        if nf > 500:
            BG = background(M, side, low, mask if mask is not None else np.zeros(nf, bool), ex)
        else:
            BG = np.zeros_like(M)
        T0 = np.pad(M, ((2 * HT, 2 * HT), (0, 0)), mode="edge")

        def saliencia(a):
            b = min(nf, a + 400)
            m, g = M[a:b], BG[a:b]
            r = np.maximum(0, m - g)
            G = r * r / (r * r + (WB * g) ** 2 + 1e-12)
            y = m * (.05 + .95 * G)
            # lo armónico dura en el tiempo; los golpes de batería ocupan todo el espectro
            t = np.partition(np.stack([T0[a + j * HT:b + j * HT] for j in range(5)]), 2, 0)[2]
            v = np.partition(np.stack([np.roll(m, j * HF, 1) for j in range(-2, 3)]), 2, 0)[2]
            y = y * (t * t / (t * t + (HP * v) ** 2 + 1e-12))
            vocal[a:b] = np.sqrt((y[:, band] ** 2).sum(1))
            BA[a:b] = np.add.reduceat(y, EB, 1)[:, :-1]
            out = np.zeros((b - a, NP))
            _salience((y * np.clip(fr / 300, 0.15, 1.0)).astype(np.float64), out, hz)
            S[a:b] = out
        vocal = np.zeros(nf, np.float32)
        BA = np.zeros((nf, len(EB) - 1), np.float32)
        list(ex.map(saliencia, tr))
    mid = M0 + np.arange(NP) * CENTS / 100
    prior = np.exp(-0.5 * (np.maximum(0, np.abs(mid - 61) - 8) / 9) ** 2)
    P = S * prior
    if mask is not None:                   # rango de este cantante, aprendido donde hay letra
        q = P[mask]
        h = np.zeros(NP)
        np.add.at(h, q.argmax(1), q.max(1))
        c = np.cumsum(h) / (h.sum() + 1e-12)
        lo, hi = mid[min(NP - 1, np.searchsorted(c, .12))], mid[min(NP - 1, np.searchsorted(c, .88))]
        P = P * np.exp(-0.5 * (np.maximum(0, np.maximum(lo - 2 - mid, mid - hi - 2)) / 5) ** 2)
    mx = P.max(1, keepdims=True)
    loc = np.maximum(mx, 0.25 * np.percentile(mx, 90) + 1e-9)
    E = P / loc if mask is None else P / loc * np.where(mask, 1, .25)[:, None]
    path = _viterbi(E.astype(np.float64), 1.6)
    f = np.arange(nf)
    i = np.clip(path, 1, NP - 2)
    a, b, c = S[f, i - 1], S[f, i], S[f, i + 1]
    d = a - 2 * b + c
    sh = np.where(np.abs(d) > 1e-9, 0.5 * (a - c) / np.where(np.abs(d) > 1e-9, d, 1), 0)
    pitch = M0 + (i + np.clip(sh, -.5, .5)) * CENTS / 100
    ref = np.percentile(b, 85) + 1e-9
    clear = b / (S.mean(1) * 1.0 + 0.05 * ref)
    # umbral relativo a la propia mezcla: en temas con muchas guitarras el pico destaca menos
    lo, hi = np.percentile(clear, 12), np.percentile(clear, 75)
    voiced = np.clip((clear - lo) / (hi - lo + 1e-9), 0, 1) * np.clip(b / ref * 4, 0, 1)
    chroma = S.reshape(nf, NP // 60, 60).sum(1).reshape(nf, 12, 5)[:, :, :]
    # croma centrado en semitonos (la casilla 0 es el semitono exacto; -2..+2 alrededor)
    full = chroma.reshape(nf, 60)
    ch = sum(np.roll(full, k, 1) for k in (-1, 0, 1))[:, ::5]
    ch = np.roll(ch, int(M0) % 12, 1)          # índice = clase de nota (0 = Do)
    return dict(onset=onsets(BA), pitch=pitch.astype(np.float32), voiced=voiced.astype(np.float32),
                chroma=(ch / (ch.max(1, keepdims=True) + 0.1 * np.percentile(ch.max(1), 90) + 1e-9)).astype(np.float32),
                vocal=(vocal / (np.percentile(vocal, 95) + 1e-9)).astype(np.float32))


def center_mask(L, R):
    """1 donde el sonido está en el centro (casi siempre la voz), 0 a los costados."""
    d = np.abs(L - R) ** 2
    s = np.abs(L) ** 2 + np.abs(R) ** 2 + 1e-12
    return np.clip(1 - 1.6 * d / s, 0, 1)


def stereo_width(x):
    x = x[::7]
    m = ((x[:, 0] + x[:, 1]) ** 2).mean()
    return float(((x[:, 0] - x[:, 1]) ** 2).mean() / (m + 1e-12))


def instrumental(path_in, path_out, fs=48000):
    """Atenúa la voz central entre 140 Hz y 11 kHz; deja bajo, bombo y lo estéreo."""
    x = np.memmap(path_in, np.float32, "r").reshape(-1, 2)
    n = len(x)
    out = np.memmap(path_out, np.float32, "r+" if os.path.exists(path_out) and os.path.getsize(path_out) == n * 8 else "w+", shape=(n, 2))
    NF, H = 4096, 1024
    win = np.sqrt(np.hanning(NF + 1)[:-1]).astype(np.float32)
    fr = np.arange(NF // 2 + 1) * fs / NF
    amt = np.clip((fr - 110) / 90, 0, 1) * np.clip((13000 - fr) / 3000, 0, 1)
    CH = 96                                   # bloques de 96 tramas con solape

    def part(k0):
        nfr = CH
        st = k0 * H - NF
        seg = np.zeros((nfr * H + NF, 2), np.float32)
        a, b = max(0, st), min(n, st + len(seg))
        if b <= a:
            return None
        seg[a - st:b - st] = x[a:b]
        idx = np.arange(nfr)[:, None] * H + np.arange(NF)[None]
        L = np.fft.rfft(seg[idx, 0] * win, axis=1)
        R = np.fft.rfft(seg[idx, 1] * win, axis=1)
        m = center_mask(L, R)
        m[1:-1] = (m[:-2] + 2 * m[1:-1] + m[2:]) / 4
        # los golpes (energía que sube de repente en toda la banda) no son voz: se conservan
        e = np.log(np.abs(L + R) + 1e-3)
        fl = np.zeros(nfr)
        fl[1:] = np.maximum(0, e[1:] - e[:-1])[:, 200:].mean(1)
        keep = np.clip((fl - 0.55) / 0.6, 0, 0.6)[:, None]
        c = (L + R) * 0.5 * m * amt * (1 - keep) * 0.97
        yl = np.fft.irfft(L - c, axis=1).astype(np.float32) * win * 0.5
        yr = np.fft.irfft(R - c, axis=1).astype(np.float32) * win * 0.5
        o = np.zeros_like(seg)
        for i in range(nfr):
            o[i * H:i * H + NF, 0] += yl[i]
            o[i * H:i * H + NF, 1] += yr[i]
        return st, o

    ks = range(0, (n + NF) // H + 2, CH)
    tail = np.zeros((NF, 2), np.float32)
    with ThreadPoolExecutor(4) as ex:
        for r in ex.map(part, ks):
            if r is None:
                continue
            st, o = r
            o[:NF] += tail
            tail = o[CH * H:].copy()
            body = o[:CH * H]
            a, b = max(0, st), min(n, st + len(body))
            if b > a:
                out[a:b] = body[a - st:b - st]
    out.flush()


def loudness_gain(x):
    y = x[::5].astype(np.float32)
    k = len(y) // 1920
    if k < 4:
        return 1.0
    e = np.sort((y[:k * 1920].reshape(k, -1) ** 2).mean(1))
    return float(np.clip(0.14 / (math.sqrt(e[int(k * .5):].mean()) + 1e-6), 0.25, 3.0))


# ---- alineación ----------------------------------------------------------

def _xcorr(a, b, n):
    return np.fft.irfft(np.fft.rfft(a, n, axis=0) * np.conj(np.fft.rfft(b, n, axis=0)), n, axis=0)


def align_notes(notes, mel, maxoff=45.0):
    """Busca el corrimiento (s) que mejor hace coincidir las notas del archivo con la
    melodía del audio. notes: [(ini, fin, midi)]. Devuelve (corrimiento, confianza, transporte)."""
    ch = mel["chroma"]
    nf = len(ch)
    if len(notes) < 8:
        return 0.0, 0.0, 0
    end = int(max(n[1] for n in notes) / DT) + 2
    M = np.zeros((end, 12), np.float32)
    for s, e, p in notes:
        M[max(0, int(s / DT)):int(e / DT) + 1, int(round(p)) % 12] = 1
    tot = M.sum()
    C = ch - ch.mean(1, keepdims=True)
    n = 1 << int(np.ceil(np.log2(nf + end + 1)))
    mo = int(maxoff / DT)
    best = (0.0, -9.0, 0)
    A = np.fft.rfft(C, n, axis=0)
    BB = np.conj(np.fft.rfft(M, n, axis=0))
    for tr in range(12):
        r = np.fft.irfft((np.roll(A, -tr, 1) * BB).sum(1), n)
        r = np.concatenate([r[-mo:], r[:mo + 1]]) / tot
        i = int(r.argmax())
        z = (r[i] - r.mean()) / (r.std() + 1e-9)
        sc = z * (1.0 if tr == 0 else 0.8)
        if sc > best[1]:
            best = ((i - mo) * DT, float(sc), tr)
    return best


def align_lines(lines, mel, maxoff=20.0):
    """Lo mismo para letras sin notas: usa cuándo hay voz y cuándo no."""
    v = np.clip(mel["vocal"], 0, 1) * (0.4 + 0.6 * mel["voiced"])
    nf = len(v)
    m = np.zeros(nf + 1, np.float32)
    for s, e in lines:
        m[max(0, int(s / DT)):max(0, min(nf, int(e / DT)))] = 1
    if m.sum() < 50:
        return 0.0, 0.0
    # además premia que el comienzo de cada verso coincida con una subida de la voz
    k = np.ones(15) / 15
    vs = np.convolve(v, k, "same")
    up = np.maximum(0, np.roll(vs, -8) - np.roll(vs, 8))
    on = np.zeros(nf + 1, np.float32)
    for s, e in lines:
        i = int(s / DT)
        if 0 <= i < nf:
            on[i] = 1
    n = 1 << int(np.ceil(np.log2(2 * nf + 2)))
    mo = int(maxoff / DT)
    r = _xcorr(v - v.mean(), m - m.mean(), n) / m.sum()
    q = _xcorr(up - up.mean(), on - on.mean(), n) / max(1, on.sum())
    z = lambda a: (a - a.mean()) / (a.std() + 1e-9)
    f = lambda a: np.concatenate([a[-mo:], a[:mo + 1]])
    t = z(f(r)) + z(f(q))
    i = int(t.argmax())
    return (i - mo) * DT, float(t[i] - t[mo])


def fine_offset(starts, mel, rng=.45):
    """Corrimiento chico (s) que mejor hace coincidir los comienzos de palabra con los arranques
    de la voz, y cuánto destaca. Para letras por palabra: ya vienen bien, falta la última décima."""
    O = mel["onset"]
    i = np.round(np.asarray(starts) / DT).astype(int)
    m = int(rng / DT)
    i = i[(i > m) & (i < len(O) - m - 1)]
    if len(i) < 20:
        return 0.0, 0.0
    c = np.array([O[i + k].mean() for k in range(-m, m + 1)])
    c = np.convolve(np.pad(c, 1, mode="edge"), [.25, .5, .25], "valid")
    k = int(c.argmax())
    return (k - m) * DT, float((c[k] - np.median(c)) / (c.std() + 1e-9))


if MOVIL:
    from .nativo import saliencia as _salience, viterbi as _viterbi  # noqa: F811
