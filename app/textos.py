"""Limpieza y comparación de títulos."""
import re
import unicodedata

_JUNK = re.compile(
    r"[\(\[\{【][^\)\]\}】]*(official|oficial|video|v[ií]deo|audio|lyric|letra|hd|4k|hq|remaster|visuali[sz]er|clip|mv|m/v|"
    r"karaoke|instrumental|live|en vivo|sub|explicit|prod|color coded|ao vivo|cover art|full album|20\d\d|19\d\d)[^\)\]\}】]*[\)\]\}】]", re.I)
_TAIL = re.compile(r"\s*[-|]?\s*\b(official|oficial)\s*(music|lyric|hd|4k)?\s*(video|audio|clip|visuali[sz]er)?.*$|"
                   r"\s+\b(video ?clip|lyrics?|letra|con letra|audio|hd|hq|4k|remastered)\b.*$", re.I)


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode() or (s or "")
    s = s.lower().replace("&", " and ")
    return re.sub(r"[^\w]+", " ", s).strip()


def clean_title(t):
    t = _JUNK.sub("", t or "")
    t = re.sub(r"[\(\[]\s*(feat|ft|featuring|con)\b[^\)\]]*[\)\]]", "", t, flags=re.I)
    t = re.sub(r"[\"“”]", "", t)
    t2 = _TAIL.sub("", t)
    t = t2 if len(t2.strip()) > 1 else t
    return re.sub(r"\s+", " ", t).strip(" -|·")


def split_artist(title, channel=""):
    """«Soda Stereo - De Música Ligera (Official Video)» -> (artista, tema)"""
    ch = re.sub(r"\s*(- Topic|VEVO|Official|Oficial|Channel|TV)\s*$", "", channel or "", flags=re.I).strip()
    t = clean_title(title)
    for sep in (" - ", " – ", " — ", " | ", ": "):
        if sep in t:
            a, b = [x.strip() for x in t.split(sep, 1)]
            if ch and similar(b, ch) > .85 and similar(a, ch) < .6:
                a, b = b, a
            return a, re.split(r"\s[|–—]\s", b)[0].strip()
    return ch, t


def main_artist(a):
    return re.split(r"\s*(?:,|&|;|\bfeat\.?|\bft\.?|\bcon\b|\bx\b|\band\b|\by\b)\s*", a or "", flags=re.I)[0].strip() or a


def similar(a, b):
    """Parecido 0..1 por palabras y por bigramas."""
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    A, Bb = set(a.split()), set(b.split())
    w = 2 * len(A & Bb) / (len(A) + len(Bb))
    x, y = a.replace(" ", ""), b.replace(" ", "")
    g = lambda s: [s[i:i + 2] for i in range(len(s) - 1)]
    p, q = g(x), g(y)
    if not p or not q:
        return w
    left = list(q)
    k = 0
    for i in p:
        if i in left:
            left.remove(i)
            k += 1
    return max(w, 2 * k / (len(p) + len(q)))


def strip_feat(t):
    return re.sub(r"\s*[\(\[]?\s*\b(feat|ft|con)\b\.?.*$", "", t or "", flags=re.I).strip() or t
