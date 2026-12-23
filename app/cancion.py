"""Arma la partitura final (versos con notas) a partir de un UltraStar o de letra + melodía medida."""
import numpy as np

from .analysis import DT


def from_lyrics(lines, mel, off=0.0):
    """Cada palabra toma la nota que el cantante canta en ese momento en la grabación."""
    P, V = mel["pitch"], mel["voiced"]
    nf = len(P)
    out = []
    for ln in lines:
        notes = []
        ws = ln["words"]
        for w in ws:
            s, e, x = w[0] + off, w[1] + off, w[2]
            if e <= 0:
                continue
            a, b = max(0, int(round(s / DT))), min(nf, int(round(e / DT)))
            segs = segment(P[a:b], V[a:b]) if b - a >= 3 else []
            if not segs:
                notes.append(dict(s=round(s, 3), e=round(e, 3), p=None, t="r", x=x))
                continue
            for k, (i, j, p) in enumerate(segs):
                ns = s if k == 0 else (a + i) * DT
                ne = (a + segs[k + 1][0]) * DT if k + 1 < len(segs) else max((a + j) * DT, min(e, (a + j) * DT + .06))
                notes.append(dict(s=round(ns, 3), e=round(max(ne, ns + .06), 3), p=round(float(p), 2), t="n",
                                  x=x if len(segs) == 1 else (x.rstrip() if k == 0 else ("~ " if k == len(segs) - 1 and x.endswith(" ") else "~"))))
        if notes:
            for i in range(1, len(notes)):
                notes[i - 1]["e"] = min(notes[i - 1]["e"], max(notes[i]["s"], notes[i - 1]["s"] + .05))
            out.append(dict(s=notes[0]["s"], e=notes[-1]["e"], who=ln["who"], notes=notes))
    fold_octaves(out)
    smooth(out, mel)
    aplanar(out)
    alternatives(out, mel)
    golden(out)
    return out


CORTA = .17


def smooth(lines, mel):
    """Notas prolijas, como en una partitura: a la altura del semitono (según la afinación
    del tema) y sin escaloncitos entre notas vecinas."""
    ns = [n for l in lines for n in l["notes"] if n["p"] is not None]
    if not ns:
        return
    p, w = np.array([n["p"] for n in ns]), np.array([n["e"] - n["s"] for n in ns])
    tun = float(np.angle((w * np.exp(2j * np.pi * p)).sum()) / 2 / np.pi)
    for n in ns:
        n["p"] = float(round(n["p"] - tun))
    for l in lines:
        q = [n for n in l["notes"] if n["p"] is not None]
        for a, b, c in zip(q, q[1:], q[2:]):               # nota corta que se aparta un semitono y vuelve
            if a["p"] == c["p"] and abs(b["p"] - a["p"]) == 1 and b["e"] - b["s"] < .3:
                b["p"] = a["p"]
        r = []
        for n in l["notes"]:                               # misma palabra, misma nota: una sola barra
            if r and n["x"].strip() == "~" and n["p"] == r[-1]["p"] and n["s"] - r[-1]["e"] < .12:
                r[-1]["e"] = n["e"]
                if n["x"].endswith(" ") and not r[-1]["x"].endswith(" "):
                    r[-1]["x"] += " "
            else:
                r.append(n)
        # adornos cortos dentro de una palabra: se suman a la nota vecina más parecida
        while True:
            c = []
            for i, n in enumerate(r):
                d = n["e"] - n["s"]
                for j in (i - 1, i + 1):
                    if 0 <= j < len(r) and n["p"] is not None and r[j]["p"] is not None:
                        k = max(i, j)
                        h = abs(n["p"] - r[j]["p"])
                        if r[k]["x"].strip() == "~" and r[k]["s"] - r[k - 1]["e"] < .12 and d <= r[j]["e"] - r[j]["s"] \
                                and (d < CORTA or h <= 2 and d < CORTA * 1.6):
                            c.append((h, d, i, j))
            if not c:
                break
            _, _, i, j = min(c)
            a, b = r[min(i, j)], r[max(i, j)]
            a["p"], a["e"] = r[j]["p"], b["e"]
            if b["x"].endswith(" ") and not a["x"].endswith(" "):
                a["x"] += " "
            r.remove(b)
        l["notes"] = r
    for n in [n for l in lines for n in l["notes"] if n["p"] is not None]:
        n["p"] = round(n["p"] + tun, 2)


CAMBIO = .45


def aplanar(lines):
    """Escalones simples: cada verso queda en pocos niveles, el promedio de lo que canta la voz ahí.
    Solo hay escalón si vale la pena (nota larga o salto grande). La melodía fina queda en "f":
    el puntaje también la acepta y el autotune la sigue."""
    for l in lines:
        q = [n for n in l["notes"] if n["p"] is not None]
        if not q:
            continue
        ps = np.array([n["p"] for n in q])
        d = np.array([n["e"] - n["s"] for n in q])
        lv = np.unique(np.concatenate([ps, ps[:-1] / 2 + ps[1:] / 2]).round(1)) if len(ps) > 1 else ps
        C = d[:, None] * np.minimum(np.abs(ps[:, None] - lv[None]), 5)
        best, back = C[0].copy(), []
        for i in range(1, len(q)):
            j = int(best.argmin())
            gap = q[i]["s"] - q[i - 1]["e"]
            pen = CAMBIO * (1.7 if q[i]["x"].strip() == "~" else .4 if gap > .35 else 1)
            sw = best[j] + pen + .02 * np.abs(lv - lv[j])
            back.append(np.where(sw < best, j, np.arange(len(lv))))
            best = np.minimum(sw, best) + C[i]
        k = [int(best.argmin())]
        for b in reversed(back):
            k.append(int(b[k[-1]]))
        k.reverse()
        i = 0
        while i < len(q):                                   # nivel final: promedio pesado por duración
            j = i
            while j < len(q) and k[j] == k[i]:
                j += 1
            m = float(np.clip((ps[i:j] * d[i:j]).sum() / d[i:j].sum(), lv[k[i]] - .8, lv[k[i]] + .8))
            for n in q[i:j]:
                n["f"] = [[n["s"], n["e"], n["p"]]]
                n["p"] = round(m, 1)
            i = j
        r = []
        for n in l["notes"]:                                # una sola barra por palabra y nivel
            if r and n["x"].strip() == "~" and n["p"] is not None and n["p"] == r[-1]["p"] and n["s"] - r[-1]["e"] < .15:
                r[-1]["e"] = n["e"]
                r[-1]["f"] += n["f"]
                if n["x"].endswith(" ") and not r[-1]["x"].endswith(" "):
                    r[-1]["x"] += " "
            else:
                r.append(n)
        l["notes"] = r


def alternatives(lines, mel):
    """Si en la grabación suena casi igual de fuerte otra nota, también se acepta."""
    C = mel["chroma"]
    for l in lines:
        for n in l["notes"]:
            if n["p"] is None:
                continue
            c = C[int(n["s"] / DT):int(n["e"] / DT) + 1]
            if len(c) < 2:
                continue
            c = c.mean(0)
            pc = int(round(n["p"])) % 12
            c2 = c.copy()
            c2[[pc, (pc + 1) % 12, (pc - 1) % 12]] = 0
            k = int(c2.argmax())
            if c2[k] > .8 * c[pc]:
                n["a"] = n["p"] + ((k - n["p"] + 6) % 12) - 6


MINSTEP, MINLEN = 1.0, 8     # una nota nueva dentro de una palabra: 1 semitono y 160 ms como mínimo


def segment(p, v):
    """Divide la curva de afinación de una palabra en notas estables."""
    ok = v > .22
    if ok.sum() < max(3, .28 * len(p)):
        return []
    q = p.astype(float).copy()
    idx = np.flatnonzero(ok)
    d = np.abs(np.diff(q[idx]))
    if len(d) and (d > 1.2).mean() > .35:           # salta sin parar: no hay una nota clara
        return []
    q = np.interp(np.arange(len(p)), idx, q[idx])
    if len(q) >= 7:                                 # mediana de 140 ms: quita vibrato y saltos
        pad = np.pad(q, 3, mode="edge")
        q = np.median(np.lib.stride_tricks.sliding_window_view(pad, 7), axis=1)
    segs = []
    i = int(idx[0])
    end = int(idx[-1]) + 1
    st = i
    ref = q[i]
    for k in range(i + 1, end):
        cur = np.median(q[st:k])
        if abs(q[k] - cur) > MINSTEP and np.all(np.abs(q[k:k + 6] - cur) > MINSTEP - .1) and k - st >= MINLEN and end - k >= MINLEN:
            segs.append([st, k])
            st = k
    segs.append([st, end])
    del ref
    r = []
    for a, b in segs:
        c = q[a:b]
        m = np.median(c[len(c) // 5:max(len(c) // 5 + 1, len(c) - len(c) // 8)])
        if r and abs(m - r[-1][2]) < .5:
            r[-1][1] = b
        else:
            r.append([a, b, m])
    return r


def fold_octaves(lines):
    """Acerca notas sueltas que saltaron una octava a la zona de sus vecinas."""
    ns = [n for l in lines for n in l["notes"] if n["p"] is not None]
    if len(ns) < 5:
        return
    p = np.array([n["p"] for n in ns])
    for i, n in enumerate(ns):
        m = np.median(p[max(0, i - 6):i + 7])
        while n["p"] - m > 7.5:
            n["p"] = round(n["p"] - 12, 2)
        while m - n["p"] > 7.5:
            n["p"] = round(n["p"] + 12, 2)
        p[i] = n["p"]


def golden(lines, share=.07):
    c = sorted((n for l in lines for n in l["notes"] if n["p"] is not None and n["e"] - n["s"] > .35),
               key=lambda n: n["s"] - n["e"])
    tot = sum(n["e"] - n["s"] for l in lines for n in l["notes"]) or 1
    got = 0
    for n in c:
        if got > tot * share * 2:
            break
        n["t"] = "g"
        got += n["e"] - n["s"]


def shift(lines, off):
    return [dict(l, s=l["s"] + off, e=l["e"] + off, notes=[dict(n, s=round(n["s"] + off, 3), e=round(n["e"] + off, 3), **({"f": [[a + off, b + off, p] for a, b, p in n["f"]]} if n.get("f") else {})) for n in l["notes"]])
            for l in lines]


def pitch_notes(lines):
    return [(n["s"], n["e"], n["p"]) for l in lines for n in l["notes"] if n["t"] in "ng" and n["p"] is not None]


def agreement(notes, mel, tol=1.0):
    """% del tiempo de las notas en que la melodía medida coincide (sin contar octava)."""
    ok = tot = 0
    for s, e, p in notes:
        a, b = int(s / DT), int(e / DT) + 1
        x, v = mel["pitch"][a:b], mel["voiced"][a:b]
        x = x[v > .22]
        if len(x):
            d = np.abs((x - p + 6) % 12 - 6)
            ok += (d <= tol).sum()
            tot += len(d)
    return ok / tot if tot else 0.0


def song_key(mel):
    """Tonalidad (0-11, modo 0 mayor / 1 menor) con perfiles de Krumhansl."""
    c = mel["chroma"].sum(0)
    maj = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
    mi = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
    b = max(((np.corrcoef(np.roll(pr, k), c)[0, 1], k, m) for m, pr in enumerate((maj, mi)) for k in range(12)))
    return b[1], b[2]


def split_duet(lines, mode):
    """who final por verso. mode: 'duelo' (todos cantan todo) o 'dueto' (se reparten)."""
    if mode != "dueto":
        return [dict(l, who=0) for l in lines]
    if any(l["who"] for l in lines):
        return lines
    out, w, last = [], 1, None
    n = 0
    for l in lines:                                 # sin partes marcadas: alterna cada 2 versos o en pausas
        if last is not None and (n >= 2 or l["s"] - last > 4):
            w, n = 3 - w, 0
        out.append(dict(l, who=w))
        n += 1
        last = l["e"]
    return out


def word_spans(lyrics, dur):
    """Tramos cantados según la mejor letra cuya duración coincide con el video (None si ninguna)."""
    for l in lyrics:
        if l["source"] != "yt" and l.get("dur") and abs(l["dur"] - dur) <= 1.2:
            return [(w[0], w[1]) for ln in l["lines"] for w in ln["words"]]
    return None
