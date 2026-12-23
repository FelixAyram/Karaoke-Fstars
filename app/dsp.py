"""Procesamiento de voz en tiempo real (numba). Sin IA: todo es DSP clásico.

Cada bloque son 256 muestras a 48 kHz (5,3 ms). El estado de cada micrófono vive
en arreglos numpy (ver VoiceState) para que las funciones compiladas no toquen Python.
"""
import math
import numpy as np

from . import MOVIL
from numba import njit

FS = 48000
B = 256
NFFT = 512
NB = NFFT // 2 + 1
PART = 36              # particiones del cancelador: 36*256 = 192 ms de cola
RING = 8192            # buffer del afinador
NYIN = 1100            # historia a 16 kHz para detectar la nota

# ---- parámetros por micrófono (índices de un arreglo float64) -------------
PARAMS = [
    "gain", "monitor", "pan", "mute",
    "aec", "aec_supp", "denoise",
    "gate_db", "hpf", "eq_low", "eq_mid", "eq_high",
    "comp_thr", "comp_ratio", "makeup", "deess",
    "tune", "tune_speed", "tune_mode", "tune_key", "tune_scale",
    "shift", "robot", "double", "harm", "harm_mix",
    "reverb", "delay", "drive", "radio", "agc", "antifb",
]
IX = {n: i for i, n in enumerate(PARAMS)}
(P_GAIN, P_MON, P_PAN, P_MUTE, P_AEC, P_SUPP, P_DEN, P_GATE, P_HPF, P_EQL, P_EQM, P_EQH,
 P_CTHR, P_CRAT, P_MAKE, P_DEESS, P_TUNE, P_TSPD, P_TMODE, P_TKEY, P_TSCALE,
 P_SHIFT, P_ROBOT, P_DBL, P_HARM, P_HMIX, P_REV, P_DEL, P_DRIVE, P_RADIO, P_AGC, P_FB) = range(len(PARAMS))

DEFAULTS = dict(
    gain=0.0, monitor=0.8, pan=0.0, mute=0,
    aec=0, aec_supp=0.7, denoise=0.25,
    gate_db=-48.0, hpf=90.0, eq_low=0.0, eq_mid=1.0, eq_high=2.0,
    comp_thr=-22.0, comp_ratio=3.0, makeup=5.0, deess=0.3,
    tune=0.0, tune_speed=0.5, tune_mode=0, tune_key=0, tune_scale=0,
    shift=0.0, robot=0.0, double=0.0, harm=0.0, harm_mix=0.0,
    reverb=0.22, delay=0.0, drive=0.0, radio=0.0, agc=0.8, antifb=0)

SCALES = np.array([
    [1, 0, 1, 0, 1, 1, 0, 1, 0, 1, 0, 1],   # mayor
    [1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 1, 0],   # menor
    [1, 0, 0, 1, 0, 1, 0, 1, 0, 0, 1, 0],   # pentatónica menor
], dtype=np.int64)

_n = np.arange(NFFT)
TW = np.exp(-2j * np.pi * np.arange(NFFT // 2) / NFFT)
REV = np.array([int(format(i, "09b")[::-1], 2) for i in range(NFFT)], dtype=np.int64)
WIN = np.sqrt(0.5 - 0.5 * np.cos(2 * np.pi * _n / NFFT))
_t = np.arange(48) - 23.5
DEC = np.sinc(_t * 2 * 6500 / FS) * np.hamming(48)
DEC = DEC / DEC.sum()


@njit(cache=True, nogil=True, fastmath=True)
def fft(x, inv, out):
    n = NFFT
    for i in range(n):
        out[REV[i]] = x[i]
    size = 2
    while size <= n:
        half = size >> 1
        step = n // size
        for s in range(0, n, size):
            k = 0
            for j in range(s, s + half):
                w = TW[k]
                if inv:
                    w = complex(w.real, -w.imag)
                a = out[j]
                b = out[j + half] * w
                out[j] = a + b
                out[j + half] = a - b
                k += step
        size <<= 1
    if inv:
        for i in range(n):
            out[i] = out[i] / n


@njit(cache=True, nogil=True, fastmath=True)
def spec_to_time(S, tmp, out):
    for k in range(NB):
        tmp[k] = S[k]
    for k in range(1, NB - 1):
        c = S[k]
        tmp[NFFT - k] = complex(c.real, -c.imag)
    fft(tmp, True, out)


@njit(cache=True, nogil=True, fastmath=True)
def aec_block(x, refs, X, W, Pk, A, tmp, tmp2, e_out, Yf):
    """Cancelador de eco: filtro de Kalman por particiones en frecuencia (Enzner y Vary)
    con dos referencias, izquierda y derecha. La ganancia de Kalman baja sola cuando
    cantás encima y sube cuando solo queda eco, sin detector de doble habla.
    A: 0 puntero, 1 Ee, 2 Ex, 3 partición a restringir, 4 fuga, 5.. psd residual, luego refs previas"""
    ptr = (int(A[0]) - 1) % PART
    A[0] = ptr
    pw = 0.0
    for ch in range(2):
        o = 5 + NB + ch * B
        for i in range(B):
            v = refs[ch, i]
            tmp[i] = A[o + i]
            tmp[B + i] = v
            A[o + i] = v
            pw += v * v
        fft(tmp, False, tmp2)
        for k in range(NB):
            X[ch, ptr, k] = tmp2[k]
    for k in range(NB):
        Yf[k] = 0
    for ch in range(2):
        for m in range(PART):
            q = (ptr + m) % PART
            for k in range(NB):
                Yf[k] += W[ch, m, k] * X[ch, q, k]
    spec_to_time(Yf, tmp, tmp2)
    Ee = 0.0
    Ex = 0.0
    for i in range(B):
        e_out[i] = x[i] - tmp2[B + i].real
        Ee += e_out[i] * e_out[i]
        Ex += x[i] * x[i]
    A[1] = 0.95 * A[1] + 0.05 * Ee
    A[2] = 0.95 * A[2] + 0.05 * Ex
    if A[1] > 2.0 * A[2] + 1e-8:                 # empeora: volver a empezar
        W[:, :, :] = 0
        Pk[:, :, :] = 0.05
        A[1] = A[2]
        e_out[:] = x
        for k in range(NB):
            Yf[k] = 0
        return
    if pw < 1e-8:
        return
    for i in range(B):
        tmp[i] = 0
        tmp[B + i] = e_out[i]
    fft(tmp, False, tmp2)
    E = tmp2[:NB].copy()
    G = np.empty(NB)
    for k in range(NB):
        c = E[k]
        A[5 + k] = 0.8 * A[5 + k] + 0.2 * (c.real * c.real + c.imag * c.imag)
        G[k] = A[5 + k] * 1.0 + 1e-7
    for ch in range(2):
        for m in range(PART):
            q = (ptr + m) % PART
            for k in range(NB):
                c = X[ch, q, k]
                G[k] += 0.5 * Pk[ch, m, k] * (c.real * c.real + c.imag * c.imag)
    for ch in range(2):
        for m in range(PART):
            q = (ptr + m) % PART
            for k in range(NB):
                c = X[ch, q, k]
                p = Pk[ch, m, k]
                g = p / G[k]
                W[ch, m, k] += g * complex(c.real, -c.imag) * E[k]
                w = W[ch, m, k]
                Pk[ch, m, k] = (0.9999 * (1.0 - 0.5 * g * (c.real * c.real + c.imag * c.imag)) * p
                                + 0.00012 * (w.real * w.real + w.imag * w.imag) + 1e-9)
    for r in range(8):                           # restricción temporal, por turnos
        j = int(A[3])
        A[3] = (j + 1) % (2 * PART)
        ch, m = j // PART, j % PART
        spec_to_time(W[ch, m], tmp, tmp2)
        for i in range(B):
            tmp[i] = tmp2[i].real
            tmp[B + i] = 0
        fft(tmp, False, tmp2)
        for k in range(NB):
            W[ch, m, k] = tmp2[k]


@njit(cache=True, nogil=True, fastmath=True)
def spectral_block(x, Yf, supp, den, S, tmp, tmp2):
    """Reduce eco residual y ruido de fondo (WOLA, suma 5,3 ms).
    S filas: 0 entrada previa, 1 cola de salida, 2 ganancia, 3 ruido, 4 potencia, 5 eco"""
    for i in range(B):
        tmp[i] = S[0, i] * WIN[i]
        tmp[B + i] = x[i] * WIN[B + i]
        S[0, i] = x[i]
    fft(tmp, False, tmp2)
    G = np.empty(NB, np.complex128)
    for k in range(NB):
        c = tmp2[k]
        p = c.real * c.real + c.imag * c.imag
        S[4, k] = 0.7 * S[4, k] + 0.3 * p
        ps = S[4, k]
        nf = S[3, k]
        if ps < nf or nf == 0:
            nf = 0.8 * nf + 0.2 * ps if nf > 0 else ps
        else:
            nf = min(nf * 1.0025 + 1e-13, ps)
        S[3, k] = nf
        y = Yf[k]
        S[5, k] = max(0.75 * S[5, k], y.real * y.real + y.imag * y.imag)
        g = 1.0
        if den > 0:
            g = min(g, max(1.0 - 3.0 * den * 2.0 * nf / (ps + 1e-15), 1.0 - 0.94 * den))
        if supp > 0:
            r = ps / (S[5, k] + 1e-12)
            lk = S[6, k]                  # mínimo lento del cociente: cuánto eco se escapa
            lk = lk + 0.05 * (r - lk) if r < lk else min(lk * 1.0015 + 1e-6, 1.0)
            S[6, k] = lk
            g = min(g, max(1.0 - supp * 4.0 * lk * S[5, k] / (ps + 1e-15), 1.0 - 0.97 * supp))
        g = max(g, 0.03)
        old = S[2, k]
        a = 0.5 if g > old else 0.3
        old = a * old + (1 - a) * g
        S[2, k] = old
        G[k] = c * old
    spec_to_time(G, tmp, tmp2)
    for i in range(B):
        x[i] = tmp2[i].real * WIN[i] + S[1, i]
        S[1, i] = tmp2[B + i].real * WIN[B + i]


@njit(cache=True, nogil=True, fastmath=True)
def yin(h, thr):
    """Nota de la voz: YIN sobre 16 kHz. Devuelve (frecuencia, claridad 0..1)."""
    W = 560
    tmin, tmax = 14, 232           # 1140 Hz .. 69 Hz
    base = h[NYIN - W - tmax:]
    d = np.empty(tmax + 1)
    e = 0.0
    for i in range(W):
        e += base[tmax + i] * base[tmax + i]
    if e / W < 1e-9:
        return 0.0, 0.0
    d[0] = 1
    acc = 0.0
    for t in range(1, tmax + 1):
        s = 0.0
        o = tmax - t
        for i in range(W):
            v = base[tmax + i] - base[o + i]
            s += v * v
        acc += s
        d[t] = s * t / (acc + 1e-15)
    best = -1
    t = tmin
    while t < tmax:
        if d[t] < thr:
            while t + 1 < tmax and d[t + 1] < d[t]:
                t += 1
            best = t
            break
        t += 1
    if best < 0:
        best = tmin
        for t in range(tmin, tmax):
            if d[t] < d[best]:
                best = t
        if d[best] > 0.45:
            return 0.0, 1.0 - min(1.0, d[best])
    a, b, c = d[best - 1], d[best], d[best + 1]
    den = a - 2 * b + c
    sh = 0.5 * (a - c) / den if abs(den) > 1e-12 else 0.0
    sh = max(-0.5, min(0.5, sh))
    return (FS / 3) / (best + sh), 1.0 - min(1.0, b)


@njit(cache=True, nogil=True, fastmath=True)
def seguir(h, tk):
    """Nota de la voz en vivo: varias candidatas por medición (mínimos de YIN en 50 ms) y se
    queda con la que mejor continúa lo que venías cantando. Lee también voz soplada o con ruido,
    donde YIN solo se rinde. tk: memoria [candidatas, costos]. Devuelve (Hz, claridad 0..1)."""
    W, TX, K = 800, 232, 6
    b = len(h) - W
    e = 0.0
    for i in range(W):
        e += h[b + i] * h[b + i]
    pn, m = int(tk[2, 0]), 0
    cm, cc, cd = np.zeros(K), np.full(K, 1e9), np.ones(K)
    if e / W > 1e-9:
        d = np.empty(TX + 1)
        d[0] = 1
        acc = 0.0
        for t in range(1, TX + 1):
            s = 0.0
            for i in range(W):
                v = h[b + i] - h[b + i - t]
                s += v * v
            acc += s
            d[t] = s * t / (acc + 1e-15)
        for t in range(14, TX):
            if d[t] < 0.7 and d[t] <= d[t - 1] and d[t] < d[t + 1]:
                den = d[t - 1] - 2 * d[t] + d[t + 1]
                sh = 0.5 * (d[t - 1] - d[t + 1]) / den if abs(den) > 1e-12 else 0.0
                v = d[t] + 0.03 * math.log2(t / 14)
                j = -1
                if m < K:
                    j = m
                    m += 1
                else:
                    w = int(np.argmax(cc))
                    if cc[w] > v:
                        j = w
                if j >= 0:
                    cm[j] = 69 + 12 * math.log2(FS / 3 / (t + max(-0.5, min(0.5, sh))) / 440)
                    cc[j] = v
                    cd[j] = d[t]
    if m == 0:
        tk[2, 1] += 1
        if tk[2, 1] > 8:
            tk[2, 0] = 0
        return 0.0, 0.0
    nc = np.empty(m)
    for j in range(m):
        o = 1.0
        for i in range(pn):
            o = min(o, tk[1, i] + min(1.0, 0.12 * max(0.0, abs(cm[j] - tk[0, i]) - 0.3)))
        nc[j] = cc[j] + (0.85 * o if pn else 0.0)
    j = int(np.argmin(nc))
    for i in range(m):
        tk[0, i] = cm[i]
        tk[1, i] = nc[i] - nc[j]
    tk[2, 0], tk[2, 1] = m, 0
    return 440 * 2 ** ((cm[j] - 69) / 12), 1.0 - min(1.0, cd[j])


@njit(cache=True, nogil=True, fastmath=True)
def cubic(buf, mask, pos):
    i = int(math.floor(pos))
    f = pos - i
    a, b, c, d = buf[(i - 1) & mask], buf[i & mask], buf[(i + 1) & mask], buf[(i + 2) & mask]
    return b + 0.5 * f * (c - a + f * (2 * a - 5 * b + 4 * c - d + f * (3 * (b - c) + d - a)))


@njit(cache=True, nogil=True, fastmath=True)
def shifter(ring, wpos, h, ratio, period, out):
    """Cambia la afinación saltando de a un período entero (baja latencia).
    h: 0 retardo, 1 retardo nuevo, 2 muestras restantes de fundido, 3 largo, 4 ratio"""
    P = min(max(period, 44.0), 720.0)
    for i in range(B):
        h[4] += 0.02 * (ratio - h[4])
        r = h[4]
        L = min(P, 260.0)
        dmin = 6.0 + L * max(0.0, r - 1.0)
        w = wpos + i
        if h[2] <= 0:
            if h[0] < dmin:
                k = math.ceil((dmin - h[0]) / P + 0.01)
                h[1] = h[0] + k * P
                h[2] = h[3] = L
            elif h[0] > dmin + 1.25 * P + 8:
                k = max(1.0, math.floor((h[0] - dmin - 2) / P))
                h[1] = h[0] - k * P
                h[2] = h[3] = L
        y = cubic(ring, RING - 1, w - h[0] - 2)
        if h[2] > 0:
            f = 1.0 - h[2] / h[3]
            f = f * f * (3 - 2 * f)
            y = y * (1 - f) + f * cubic(ring, RING - 1, w - h[1] - 2)
            h[1] += 1.0 - r
            h[2] -= 1
            if h[2] <= 0:
                h[0] = h[1]
                out[i] = y
                continue
        h[0] += 1.0 - r
        out[i] = y


@njit(cache=True, nogil=True, fastmath=True)
def biquads(x, C, Z):
    for s in range(C.shape[0]):
        b0, b1, b2, a1, a2 = C[s, 0], C[s, 1], C[s, 2], C[s, 3], C[s, 4]
        if b0 == 1.0 and b1 == 0.0 and a1 == 0.0:
            continue
        z1, z2 = Z[s, 0], Z[s, 1]
        for i in range(B):
            v = x[i]
            y = b0 * v + z1
            z1 = b1 * v - a1 * y + z2
            z2 = b2 * v - a2 * y
            x[i] = y
        Z[s, 0], Z[s, 1] = z1, z2


@njit(cache=True, nogil=True, fastmath=True)
def snap_note(m, mode, key, scale, target):
    """Nota a la que corregir: 0 = la de la canción, 1 = escala, 2 = cromática."""
    if mode == 0 and target > 0:
        return target + 12.0 * round((m - target) / 12.0)
    if mode == 1 or mode == 0:
        if mode == 0:
            return m                     # sin nota de referencia no corrige
        best, bd = m, 99.0
        c = int(round(m))
        for n in range(c - 3, c + 4):
            if SCALES[scale, (n - key) % 12] and abs(n - m) < bd:
                bd = abs(n - m)
                best = float(n)
        return best
    return float(round(m))


@njit(cache=True, nogil=True, fastmath=True)
def voice_block(x, refs, p, target, st, X, W, Pk, A, S, yh, rg, H, C, Z, cx1, cx2, raw16, dry, wet, tk):
    """Cadena completa de un micrófono. x entra crudo; `dry` sale procesado (mono),
    `wet` es lo que va a reverb/eco. st: estado escalar (ver VoiceState)."""
    g = 10 ** (p[P_GAIN] / 20)
    pk = 0.0
    for i in range(B):
        x[i] *= g
        pk = max(pk, abs(x[i]))
    st[0] = max(pk, st[0] * 0.92)              # medidor de entrada
    # paso alto fijo a 60 Hz antes de todo (golpes, zumbido)
    biquads(x, C[0:1], Z[0:1])
    Yf = np.zeros(NB, np.complex128)
    if p[P_AEC] > 0:
        e = np.empty(B)
        aec_block(x, refs, X, W, Pk, A, cx1, cx2, e, Yf)
        x[:] = e
        ye = 0.0
        for k in range(8, 170):
            ye += Yf[k].real ** 2 + Yf[k].imag ** 2
        # eco estimado (dB): el juego no acepta como canto lo que no lo supera con claridad
        st[19] = 0.7 * st[19] + 0.3 * ye * 2 / NFFT / NFFT
    else:
        st[19] = 0.0
    if p[P_DEN] > 0.01 or p[P_AEC] > 0:
        spectral_block(x, Yf, p[P_SUPP] if p[P_AEC] > 0 else 0.0, p[P_DEN], S, cx1, cx2)
    rms = 0.0
    for i in range(B):
        rms += x[i] * x[i]
    st[9] = 0.6 * st[9] + 0.4 * rms / B
    db = 10 * math.log10(st[9] + 1e-12)
    st[1] = db
    # --- detección de nota (16 kHz) ---
    n16 = 0
    dl = yh[NYIN:]                             # línea de retardo del diezmador (48)
    ph = int(st[2])
    for i in range(B):
        for j in range(47):
            dl[j] = dl[j + 1]
        dl[47] = x[i]
        ph += 1
        if ph == 3:
            ph = 0
            s = 0.0
            for j in range(48):
                s += DEC[j] * dl[j]
            raw16[n16] = s
            n16 += 1
    st[2] = ph
    for i in range(NYIN - n16):
        yh[i] = yh[i + n16]
    for i in range(n16):
        yh[NYIN - n16 + i] = raw16[i]
    st[3] += 1
    fresh = False
    if int(st[3]) % 2 == 0:
        fresh = True
        f, cl = seguir(yh[:NYIN], tk)
        if db < p[P_GATE]:
            f = 0.0
        if f > 0:
            st[4] = 69 + 12 * math.log2(f / 440)
            if cl > 0.5:
                st[7] = FS / f
        else:
            st[4] = 0
        st[5] = cl
    midi = st[4] if st[5] > 0.5 else 0.0       # el autotune solo corrige cuando la nota es clara
    # --- puerta ---
    thr = p[P_GATE]
    if db > thr:
        st[8] = 40
    elif st[8] > 0:
        st[8] -= 1
    tg = 1.0 if st[8] > 0 else 0.0
    gg = st[10]
    for i in range(B):
        gg += (0.01 if tg > gg else 0.0006) * (tg - gg)
        x[i] *= gg
    st[10] = gg
    # --- nivel automático: lleva la voz a un volumen parejo aunque grites o susurres ---
    if p[P_AGC] > 0:
        if st[8] > 30 and midi > 0:
            want = max(-18.0, min(0.0 if p[P_FB] > 0 else 15.0, -24.0 - db))
            st[20] += (0.02 if want < st[20] else 0.0025) * (want - st[20])
        ag = 10 ** (st[20] * p[P_AGC] / 20)
        for i in range(B):
            st[21] += 0.002 * (ag - st[21])
            x[i] *= st[21]
    # --- ecualizador ---
    biquads(x, C[1:], Z[1:])
    # --- de-esser + compresor ---
    if p[P_DEESS] > 0:
        lp, env = st[11], st[12]
        for i in range(B):
            lp += 0.45 * (x[i] - lp)           # ~5 kHz
            hi = x[i] - lp
            env = max(abs(hi), env * 0.997)
            gd = 1.0
            if env > 0.03:
                gd = 1.0 - p[P_DEESS] * (1.0 - 0.03 / env)
            x[i] = lp + hi * gd
        st[11], st[12] = lp, env
    env = st[13]
    thr, sl, mk = p[P_CTHR], 1.0 - 1.0 / max(1.0, p[P_CRAT]), 10 ** (p[P_MAKE] / 20)
    for i in range(B):
        a = abs(x[i])
        env += (0.008 if a > env else 0.00025) * (a - env)
        lv = 20 * math.log10(env + 1e-9) + 3.0
        x[i] *= mk * (10 ** (-sl * (lv - thr) / 20) if lv > thr else 1.0)
    st[13] = env
    if p[P_DRIVE] > 0:
        k = 1 + 14 * p[P_DRIVE]
        for i in range(B):
            x[i] = math.tanh(x[i] * k) / (1 + 0.45 * (k - 1)) * 1.4
    # --- autotune / cambio de voz ---
    wp = int(st[14])
    for i in range(B):
        rg[(wp + i) & (RING - 1)] = x[i]
    st[14] = wp + B
    corr = 0.0
    if midi > 0 and p[P_TUNE] > 0:
        goal = snap_note(midi, int(p[P_TMODE]), int(p[P_TKEY]), int(p[P_TSCALE]), target)
        corr = (goal - midi) * p[P_TUNE]
        if abs(goal - midi) > 5.5:
            corr = 0.0
    sp = p[P_TSPD]
    k = 1.0 - math.exp(-B / FS / (0.002 + 0.16 * (1 - sp) ** 2))
    st[15] += (k if midi > 0 else 0.08) * (corr - st[15])
    if p[P_ROBOT] > 0 and midi > 0:            # robot: voz clavada en una sola nota
        base = target if target > 0 else 48.0
        base = base + 12 * round((midi - base) / 12)
        st[15] = (1 - p[P_ROBOT]) * st[15] + p[P_ROBOT] * (base - midi)
    tot = st[15] + p[P_SHIFT]
    st[16] = st[15]
    per = st[7] if st[7] > 0 else 300.0
    if abs(tot) > 0.01 or p[P_TUNE] > 0 or abs(p[P_SHIFT]) > 0 or p[P_ROBOT] > 0:
        shifter(rg, wp, H[0], 2 ** (tot / 12), per, dry)
    else:
        for i in range(B):
            dry[i] = x[i]
    # --- dobles y armonía ---
    if p[P_DBL] > 0:
        t2 = np.empty(B)
        shifter(rg, wp - 900, H[1], 2 ** ((tot + 0.13) / 12), per, t2)
        for i in range(B):
            dry[i] += 0.6 * p[P_DBL] * t2[i]
        shifter(rg, wp - 1300, H[2], 2 ** ((tot - 0.11) / 12), per, t2)
        for i in range(B):
            dry[i] += 0.5 * p[P_DBL] * t2[i]
    if p[P_HMIX] > 0 and p[P_HARM] != 0:
        t2 = np.empty(B)
        shifter(rg, wp - 300, H[3], 2 ** ((tot + p[P_HARM]) / 12), per, t2)
        for i in range(B):
            dry[i] += p[P_HMIX] * t2[i]
    if p[P_RADIO] > 0:
        a, b = st[17], st[18]
        for i in range(B):
            a += 0.045 * (dry[i] - a)
            hp = dry[i] - a
            b += 0.33 * (hp - b)
            dry[i] = dry[i] * (1 - p[P_RADIO]) + p[P_RADIO] * math.tanh(b * 5) * 0.5
        st[17], st[18] = a, b
    # --- limitador propio: la voz nunca satura la mezcla ---
    lg = st[22]
    for i in range(B):
        a = abs(dry[i])
        need = 0.6 / a if a > 0.6 else 1.0
        lg += (0.35 if need < lg else 0.0002) * (need - lg)
        y = dry[i] * lg
        if abs(y) > 0.6:
            y = math.copysign(0.6 + 0.25 * math.tanh((abs(y) - 0.6) / 0.25), y)
        dry[i] = y
        wet[i] = y
    st[22] = lg
    return fresh


COMB = np.array([1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617], dtype=np.int64) * 48 // 44
APS = np.array([556, 441, 341, 225], dtype=np.int64) * 48 // 44


@njit(cache=True, nogil=True, fastmath=True)
def reverb_block(x, size, damp, cb, cs, ab, idx, L, R):
    fb = 0.7 + 0.28 * size
    for ch in range(2):
        o = L if ch == 0 else R
        for i in range(B):
            inp = x[i] * 0.018
            s = 0.0
            for c in range(8):
                n = COMB[c] + 23 * ch
                k = idx[ch, c]
                y = cb[ch, c, k]
                cs[ch, c] = y * (1 - damp) + cs[ch, c] * damp
                cb[ch, c, k] = inp + cs[ch, c] * fb
                idx[ch, c] = k + 1 if k + 1 < n else 0
                s += y
            for c in range(4):
                n = APS[c] + 23 * ch
                k = idx[ch, 8 + c]
                y = ab[ch, c, k]
                ab[ch, c, k] = s + y * 0.5
                s = y - s
                idx[ch, 8 + c] = k + 1 if k + 1 < n else 0
            o[i] += s


@njit(cache=True, nogil=True, fastmath=True)
def delay_block(x, buf, st, time_s, fb, L, R):
    n = buf.shape[1]
    w = int(st[0])
    d = int(time_s * FS)
    for i in range(B):
        a = buf[0, (w - d) % n]
        b = buf[1, (w - d) % n]
        buf[0, w % n] = x[i] + b * fb
        buf[1, w % n] = a * 0.9
        L[i] += a
        R[i] += b
        w += 1
    st[0] = w % n + n


@njit(cache=True, nogil=True, fastmath=True)
def mix_song(orig, inst, pos, vocal, gain, fade, step, playing, L, R):
    """Mezcla original/instrumental. Devuelve (posición, fundido). La voz original
    aparece mezclando la pista entera con la que tiene la voz atenuada."""
    n = orig.shape[0]
    for i in range(B):
        fade = min(1.0, fade + step) if playing else max(0.0, fade - step)
        if fade <= 0.0 or pos >= n:
            if not playing or pos >= n:
                continue
        g = gain * fade
        L[i] += g * (vocal * orig[pos, 0] + (1 - vocal) * inst[pos, 0])
        R[i] += g * (vocal * orig[pos, 1] + (1 - vocal) * inst[pos, 1])
        pos += 1
    return pos, fade


@njit(cache=True, nogil=True, fastmath=True)
def limiter(L, R, st):
    g = st[0]
    pk = 0.0
    for i in range(B):
        a = max(abs(L[i]), abs(R[i]))
        need = 0.94 / a if a > 0.94 else 1.0
        g = need if need < g else g + 0.00008 * (1.0 - g)
        L[i] *= g
        R[i] *= g
        pk = max(pk, abs(L[i]), abs(R[i]))
    st[0] = g
    return pk


@njit(cache=True, nogil=True, fastmath=True)
def resample_read(ring, w, r, rate, out):
    mask = ring.shape[0] - 1
    for i in range(B):
        out[i] = cubic(ring, mask, r)
        r += rate
    return r


def _shelf(f, db, high):
    if abs(db) < 0.05:
        return [1, 0, 0, 0, 0]
    A = 10 ** (db / 40)
    w = 2 * math.pi * f / FS
    c, s = math.cos(w), math.sin(w) / 2 * math.sqrt(2)
    q = 2 * math.sqrt(A) * s
    k = -1 if high else 1
    b0 = A * ((A + 1) - k * (A - 1) * c + q)
    b1 = k * 2 * A * ((A - 1) - k * (A + 1) * c)
    b2 = A * ((A + 1) - k * (A - 1) * c - q)
    a0 = (A + 1) + k * (A - 1) * c + q
    a1 = -k * 2 * ((A - 1) + k * (A + 1) * c)
    a2 = (A + 1) + k * (A - 1) * c - q
    return [b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0]


def _hpf(f):
    w = 2 * math.pi * f / FS
    c, al = math.cos(w), math.sin(w) / math.sqrt(2)
    a0 = 1 + al
    return [(1 + c) / 2 / a0, -(1 + c) / a0, (1 + c) / 2 / a0, -2 * c / a0, (1 - al) / a0]


def _peak(f, db, q=0.9):
    if abs(db) < 0.05:
        return [1, 0, 0, 0, 0]
    A = 10 ** (db / 40)
    w = 2 * math.pi * f / FS
    c, al = math.cos(w), math.sin(w) / (2 * q)
    a0 = 1 + al / A
    return [(1 + al * A) / a0, -2 * c / a0, (1 - al * A) / a0, -2 * c / a0, (1 - al / A) / a0]


class VoiceState:
    def __init__(self):
        self.p = np.array([float(DEFAULTS[n]) for n in PARAMS])
        self.st = np.zeros(24)
        self.st[21] = self.st[22] = 1
        self.X = np.zeros((2, PART, NB), np.complex128)
        self.W = np.zeros((2, PART, NB), np.complex128)
        self.Pk = np.full((2, PART, NB), 0.05)
        self.A = np.zeros(5 + NB + 2 * B)
        self.S = np.zeros((7, NB))
        self.S[2] = 1
        self.S[6] = 0.1
        self.yh = np.zeros(NYIN + 48)
        self.tk = np.zeros((3, 6))
        self.rg = np.zeros(RING)
        self.H = np.zeros((4, 5))
        self.H[:, 0] = 20
        self.H[:, 4] = 1
        self.st[14] = RING * 4
        self.C = np.zeros((5, 5))
        self.Z = np.zeros((5, 2))
        self.c1 = np.zeros(NFFT, np.complex128)
        self.c2 = np.zeros(NFFT, np.complex128)
        self.r16 = np.zeros(B)
        self.dry = np.zeros(B)
        self.wet = np.zeros(B)
        self.coefs()

    def set(self, d):
        for k, v in d.items():
            if k in IX:
                self.p[IX[k]] = float(v)
        self.coefs()

    def coefs(self):
        p = self.p
        self.C[:] = [_hpf(60), _hpf(max(30.0, p[P_HPF])), _shelf(220, p[P_EQL], False),
                     _peak(2800, p[P_EQM]), _shelf(7500, p[P_EQH], True)]

    def run(self, x, ref, target=-1.0):
        if ref.ndim == 1:
            ref = np.stack([ref, ref])
        return voice_block(x, ref, self.p, float(target), self.st, self.X, self.W, self.Pk, self.A,
                           self.S, self.yh, self.rg, self.H, self.C, self.Z, self.c1, self.c2,
                           self.r16, self.dry, self.wet, self.tk)

    def reset_aec(self):
        self.X[:] = 0
        self.W[:] = 0
        self.Pk[:] = 0.05
        self.A[:] = 0


class Reverb:
    def __init__(self):
        self.cb = np.zeros((2, 8, 2048))
        self.cs = np.zeros((2, 8))
        self.ab = np.zeros((2, 4, 1024))
        self.idx = np.zeros((2, 12), np.int64)

    def run(self, x, size, damp, L, R):
        reverb_block(x, size, damp, self.cb, self.cs, self.ab, self.idx, L, R)


if MOVIL:
    from .nativo import yin  # noqa: F811
