"""Calibración automática del micrófono: mide el ruido del cuarto, cuánto se mete el parlante,
el retardo y cómo es tu voz, y de ahí saca todos los ajustes. Sin IA: niveles y espectros."""
import numpy as np

from . import MOVIL

from .dsp import DEC, FS, NYIN, yin

NW = 2048
FR = np.fft.rfftfreq(NW, 1 / FS)
T_RUIDO, T_PITIDOS, T_VOZ = 2.5, 5.6, 9.0
BANDAS = [(100, 300), (300, 1000), (1000, 3000), (3000, 6000), (6000, 10000), (10000, 16000)]
# balance típico de una voz cantada bien captada, en dB contra la banda 300-1000 Hz
IDEAL = np.array([-3.0, 0.0, -8.0, -17.0, -23.0, -33.0])


def db(p):
    return 10 * np.log10(np.maximum(p, 1e-14))


def pasa_altos(x, fc=70.0):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / FS)
    return np.fft.irfft(X * (f / fc) ** 2 / (1 + (f / fc) ** 2), len(x))


def espectros(x):
    n = (len(x) - NW) // (NW // 2)
    i = np.arange(max(0, n))[:, None] * (NW // 2) + np.arange(NW)
    return np.abs(np.fft.rfft(x[i] * np.hanning(NW), axis=1)) ** 2


def niveles(x, b=960):
    n = len(x) // b
    return db((x[:n * b].reshape(n, b) ** 2).mean(1))


def pitidos(x, ch, at):
    """Retardo de ida y vuelta (muestras o None) y cuánto del parlante vuelve al micrófono (dB)."""
    n = 1 << int(np.ceil(np.log2(len(x) + len(ch))))
    r = np.abs(np.fft.irfft(np.fft.rfft(x, n) * np.conj(np.fft.rfft(ch, n)), n))[:len(x)] / (ch ** 2).sum()
    lags, pk = [], []
    for a in at:
        s = r[a:a + int(0.9 * FS)]
        if len(s) > 1000 and s.max() > 9 * np.median(s) + 1e-7:
            lags.append(int(s.argmax()))
            pk.append(s.max())
    if len(lags) >= 3:
        lags, pk = np.array(lags), np.array(pk)
        ok = np.abs(lags - np.median(lags)) < 400          # el wifi puede variar unos ms
        if ok.sum() >= 3:
            return float(np.median(lags[ok])), float(20 * np.log10(np.median(pk[ok]) + 1e-9))
    return None, -120.0


def notas(x):
    q = np.convolve(x, DEC, "same")[::3]
    q = np.ascontiguousarray(q)
    r = []
    for i in range(NYIN, len(q), 320):
        f, c = yin(q[i - NYIN:i].copy(), 0.15)
        r.append((69 + 12 * np.log2(f / 440)) if f > 0 and c > .7 else np.nan)
    return np.array(r)


def analizar(ruido, eco, voz, ch, at):
    """Mide las tres partes de la prueba. Todo en dBFS a la entrada, sin ganancia."""
    r = {}
    ru, vo = pasa_altos(ruido), pasa_altos(voz)
    r["ruido"] = float(np.percentile(niveles(ru), 60))
    R = np.median(espectros(ruido), 0) + 1e-14
    zum = [(FR > f - 26) & (FR < f + 26) for f in (50, 60, 100, 120)]
    lado = R[(FR > 250) & (FR < 500)].mean()
    r["zumbido"] = float(max(db(R[z].max()) for z in zum) - db(lado))
    r["mudo"] = bool(np.abs(np.concatenate([ruido, voz])).max() < 1e-5)
    r["lag"], r["parlante"] = pitidos(eco, ch, at)
    nv = niveles(vo)
    corte = max(r["ruido"] + 8, np.percentile(nv, 95) - 22)
    act = nv > corte
    r["segundos"] = float(act.sum() * .02)
    if r["segundos"] < 1.2 or r["mudo"]:
        r["voz"] = None
        return r
    r["voz"] = float(np.median(nv[act]))
    r["fuerte"] = float(np.percentile(nv[act], 95))
    r["pico"] = float(20 * np.log10(np.abs(voz).max() + 1e-9))
    top = np.abs(voz).max()
    pegadas = np.abs(voz) > .985 * top                     # varias muestras seguidas clavadas en el tope
    seg = pegadas[:-2] & pegadas[1:-1] & pegadas[2:]
    r["recorte"] = float(seg.mean() * 100) if top > .5 else 0.0
    r["snr"] = r["voz"] - r["ruido"]
    E = espectros(voz)
    e = db(E[:, (FR > 100) & (FR < 8000)].mean(1))
    P = np.maximum(E[e > np.percentile(e, 60)].mean(0) - R, 1e-14)
    b = np.array([db(P[(FR >= lo) & (FR < hi)].sum()) for lo, hi in BANDAS])
    r["balance"] = (b - b[1] - IDEAL).round(1).tolist()
    # hasta dónde llega el micrófono: última franja de 500 Hz con señal real por encima del ruido
    ref = db(P[(FR > 300) & (FR < 3000)].mean())
    alto = 1000
    for lo in range(1000, 20000, 500):
        m = (FR >= lo) & (FR < lo + 500)
        if db(P[m].mean()) > max(db(R[m].mean()) - 1, ref - 62):
            alto = lo + 500
        elif lo > alto + 1500:
            break
    r["agudos"] = alto
    m = notas(vo)
    ok = m[~np.isnan(m)]
    r["grave"], r["aguda"] = (float(np.percentile(ok, 4)), float(np.percentile(ok, 96))) if len(ok) > 25 else (None, None)
    d = np.abs(np.diff(m))
    d = d[~np.isnan(d)]
    r["firme"] = float((d < 1).mean() * 100) if len(d) else 0.0
    return r


def ajustar(r):
    """Medidas -> ajustes del micrófono, modo de escucha, nota de calidad y consejos."""
    p, av = {}, []
    oye = r["lag"] is not None
    # la música suena cerca de -20 dBFS: lo que vuelve al micrófono es eso más el acople medido
    eco = -20 + r["parlante"] if oye else -120
    modo = "parlantes" if oye and eco > r["ruido"] + 3 else "auriculares"
    if r["voz"] is None:
        av.append("El micrófono no manda nada: revisá que no esté silenciado y que la app tenga permiso para usarlo." if r["mudo"]
                  else "Casi no te escuché cantar. Acercate y repetí la prueba.")
        return dict(ok=False, p={}, modo=modo, nota=0, avisos=av, med=r)
    g = np.clip(-22 - r["voz"], -20, 30)
    g = min(g, -1.5 - r["pico"] + 6)                       # deja lugar para los gritos
    p["gain"] = float(round(g))
    ru, vo = r["ruido"] + p["gain"], r["voz"] + p["gain"]
    p["gate_db"] = float(np.clip(round(min(ru + max(6, .35 * (vo - ru)), vo - 14)), -75, -25))
    s = r["snr"]
    p["denoise"] = float(np.interp(s, [12, 20, 30, 40, 50], [.75, .6, .4, .2, .1]).round(2))
    baja = 440 * 2 ** ((r["grave"] - 69) / 12) if r["grave"] else 130
    p["hpf"] = float(round(np.clip(.75 * baja, 70, 180 if r["zumbido"] > 15 else 120) / 5) * 5)
    b = np.array(r["balance"])
    c = lambda x: float(np.clip(round(-.5 * x), -6, 6))
    p["eq_low"], p["eq_mid"] = c(b[0]), c(b[2]) + 1
    p["eq_high"] = min(c((b[3] + b[4]) / 2) + 1, 2.0 if s < 25 or r["agudos"] < 7000 else 6.0)
    p["deess"] = float(np.clip(.3 + .03 * b[4], .1, .8).round(2))
    din = r["fuerte"] - r["voz"]
    p["comp_ratio"] = float(np.clip(round(2 + din / 5, 1), 2, 5))
    p["agc"] = .8
    dif = eco - r["voz"]                                   # eco contra tu voz
    p["aec_supp"] = float(np.interp(dif, [-35, -20, -8, 3], [.35, .55, .75, .95]).round(2))
    # nota: señal limpia, sin saturar, con agudos y con el tono bien legible
    q = np.interp(s, [8, 20, 35, 48], [0, 15, 32, 40]) + np.interp(r["agudos"], [3000, 7000, 12000], [4, 14, 25]) \
        + np.interp(r["recorte"], [0, .02, .5], [15, 9, 0]) + np.interp(r["firme"], [50, 80, 93], [0, 12, 20])
    q = min(q, np.interp(r["recorte"], [.02, .3], [100, 40]), np.interp(s, [8, 25], [30, 100]))
    if r["recorte"] > .02:
        av.append("Tu voz satura el micrófono: " + ("" if MOVIL else "bajá su volumen en Windows (o la perilla) o ") + "alejate un poco, y repetí la prueba. Lo que satura en el micrófono no se arregla después.")
    if s < 20:
        av.append("Hay mucho ruido comparado con tu voz: acercate al micrófono o apagá ventiladores.")
    if r["zumbido"] > 25:
        av.append("Hay un zumbido eléctrico. Lo filtro, pero probá otro puerto USB u otro cable.")
    if r["agudos"] < 7000 and not MOVIL:
        av.append("Este micrófono no transmite los agudos (típico de celular o Bluetooth): suena apagado, pero la nota se mide igual.")
    if modo == "parlantes" and dif > -6:
        av.append("El parlante entra casi tan fuerte como tu voz: bajá el volumen o acercate al micrófono.")
    if oye and r["lag"] / FS > .25:
        av.append(f"Este micrófono llega {r['lag'] / 48:.0f} ms tarde. El puntaje ya lo compensa, pero escucharte por los auriculares va a molestar: conviene ponerlo en 0.")
        p["monitor"] = 0.0
    if not oye:
        av.append("No escuché los pitidos: es lo normal con auriculares. El retardo queda estimado.")
    return dict(ok=True, p=p, modo=modo, nota=int(round(q)), avisos=av, med=r)
