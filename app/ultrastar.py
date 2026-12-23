"""Archivos UltraStar: lectura, índice de repos públicos, carpeta propia y USDB."""
import asyncio
import hashlib
import html
import json
import os
import re
import time
import urllib.parse

from .textos import clean_title, main_artist, norm, similar, strip_feat

REPOS = ["razzertronic/usdx-songs", "derco0n/UltrastarSongs", "Vasil-Pahomov/UltraStarSongs", "UltraStar-Deluxe/songs-stream"]
UA = {"User-Agent": "karaoke-app/1.0"}
AUD = (".mp3", ".ogg", ".m4a", ".opus", ".flac", ".wav", ".webm", ".mp4", ".mkv", ".avi")


def decode(b):
    for e in ("utf-8-sig", "cp1251" if sum(c >= 0xC0 for c in b) > len(b) * .2 else "cp1252", "latin-1"):
        try:
            return b.decode(e)
        except UnicodeDecodeError:
            pass
    return b.decode("latin-1", "replace")


def youtube_id(v):
    v = urllib.parse.unquote(v or "")
    m = re.search(r"(?:v=|youtu\.be/|embed/|shorts/|^a=|,a=)([\w-]{11})(?![\w-])", v)
    return m[1] if m else None


def parse(txt):
    """Devuelve {title, artist, video, gap, lines:[{s,e,who,notes:[{s,e,p,t,x}]}]} en segundos."""
    h, body = {}, []
    for ln in txt.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if ln.startswith("#") and ":" in ln:
            k, v = ln[1:].split(":", 1)
            h.setdefault(k.strip().upper(), v.strip())
        elif ln.strip():
            body.append(ln)
    num = lambda k, d=0.0: float(re.sub(r"[^\d.,-]", "", h.get(k, "")).replace(",", ".") or d)
    bpm = num("BPM")
    if bpm <= 0:
        raise ValueError("el archivo no tiene BPM")
    gap = num("GAP") / 1000
    rel = h.get("RELATIVE", "").lower() == "yes"
    q = 60 / bpm / 4
    base, who = 0, 0
    lines, cur = [], []
    bases = {}

    def flush():
        nonlocal cur
        if cur:
            lines.append(dict(s=cur[0]["s"], e=max(n["e"] for n in cur), who=who, notes=cur))
        cur = []
    for ln in body:
        c = ln.lstrip()[:1]
        if c in ":*FRGfrg":
            m = re.match(r"\s*([:*FRGfrg])\s*(-?\d+)\s+(\d+)\s+(-?\d+)(?: (.*))?$", ln)
            if not m:
                continue
            s = gap + (base + int(m[2])) * q
            t = {":": "n", "*": "g", "F": "f", "R": "r", "G": "rg"}[m[1].upper()]
            cur.append(dict(s=s, e=s + max(1, int(m[3])) * q, p=60.0 + int(m[4]), t=t, x=m[5] if m[5] is not None else ""))
        elif c == "-":
            flush()
            n = re.findall(r"-?\d+", ln.replace("-", " ", 1))
            if rel and n:
                base += int(n[-1])
        elif re.match(r"\s*P\s*[1-3]", ln):
            flush()
            bases[who] = base
            who = {1: 1, 2: 2, 3: 0}[int(re.search(r"\d", ln)[0])]
            base = bases.get(who, 0)
        elif c == "E":
            flush()
            break
    flush()
    lines.sort(key=lambda l: l["s"])
    if not lines:
        raise ValueError("el archivo no tiene notas")
    for l in lines:                                  # «~» o espacios delante: une con la palabra anterior
        ns = l["notes"]
        for i, n in enumerate(ns):
            if i and n["x"].startswith(" "):
                n["x"] = n["x"][1:]
                if not ns[i - 1]["x"].endswith(" "):
                    ns[i - 1]["x"] += " "
    vid = youtube_id(h.get("VIDEO")) or youtube_id(h.get("AUDIOURL")) or youtube_id(h.get("VIDEOURL"))
    return dict(title=h.get("TITLE", ""), artist=h.get("ARTIST", ""), video=vid, head=h, lines=lines,
                audio=h.get("AUDIO") or h.get("MP3"), dur=max(l["e"] for l in lines), videogap=num("VIDEOGAP"))


class Index:
    def __init__(self, folder, cfg):
        self.folder = folder
        self.cfg = cfg
        self.items = []            # {src, repo, path, artist, title, na, nt}
        self.local = []
        self.usdb_cookie = None
        self.usdb_state = ""

    def _add(self, lst, name, **k):
        name = re.sub(r"\s*\[[^\]]*\]", "", name)
        if " - " not in name:
            return
        a, t = name.split(" - ", 1)
        lst.append(dict(k, artist=a.strip(), title=t.strip()))

    async def load(self, s):
        p = os.path.join(self.folder, "indice.json")
        try:
            d = json.load(open(p, encoding="utf8"))
        except Exception:
            d = {"t": 0, "items": []}
        self.items = d["items"]
        if time.time() - d["t"] > 7 * 86400:
            items = []
            for r in REPOS:
                try:
                    async with s.get(f"https://api.github.com/repos/{r}/git/trees/HEAD?recursive=1", headers=UA) as q:
                        tree = (await q.json(content_type=None)).get("tree", [])
                    for f in tree:
                        pa = f["path"]
                        if not pa.lower().endswith(".txt") or re.search(r"(license|info|lyrics|readme|letra|слова)\.txt$|/odd/", pa, re.I):
                            continue
                        par = pa.split("/")
                        fn = par[-1][:-4]
                        self._add(items, fn if " - " in fn else (par[-2] if len(par) > 1 else fn), src="repo", repo=r, path=pa)
                except Exception:
                    items += [i for i in self.items if i.get("repo") == r]
            if items:
                self.items = items
                json.dump({"t": time.time(), "items": items}, open(p, "w", encoding="utf8"), ensure_ascii=False)
        await asyncio.to_thread(self.scan_local)

    def scan_local(self):
        out = []
        for root in [os.path.join(self.folder, "ultrastar")] + list(self.cfg().get("folders", [])):
            if not os.path.isdir(root):
                continue
            for d, _, fs in os.walk(root):
                for f in fs:
                    if f.lower().endswith(".txt"):
                        p = os.path.join(d, f)
                        try:
                            with open(p, "rb") as h:
                                head = decode(h.read(3000))
                            if "#BPM" not in head.upper():
                                continue
                            g = lambda k: (re.search(rf"^#{k}:(.*)$", head, re.M | re.I) or [0, ""])[1].strip()
                            it = dict(src="local", path=p, artist=g("ARTIST"), title=g("TITLE"),
                                      video=youtube_id(g("VIDEO")) or youtube_id(g("VIDEOURL")) or youtube_id(g("AUDIOURL")))
                            au = os.path.join(d, g("AUDIO") or g("MP3"))
                            if os.path.isfile(au) and au.lower().endswith(AUD):
                                it["audio"] = au
                                it["id"] = "local_" + hashlib.md5(p.encode()).hexdigest()[:12]
                                v = os.path.join(d, g("VIDEO"))
                                if g("VIDEO") and os.path.isfile(v):
                                    it["vfile"] = v
                                c = os.path.join(d, g("COVER"))
                                if g("COVER") and os.path.isfile(c):
                                    it["cover"] = c
                            if it["title"]:
                                out.append(it)
                        except OSError:
                            pass
        self.local = out

    def find(self, artist, title, vid=None, n=4, lo=.74):
        """Candidatos ordenados por parecido."""
        r = []
        t0, a0 = strip_feat(clean_title(title)), main_artist(artist)
        for it in self.local + self.items:
            if vid and it.get("video") == vid:
                r.append((2.0, it))
                continue
            st = similar(strip_feat(it["title"]), t0)
            if st < .7:
                continue
            m = .55 * st + .45 * max(similar(main_artist(it["artist"]), a0), similar(it["artist"], artist))
            if m >= lo:
                r.append((m + (.05 if it["src"] == "local" else 0), it))
        r.sort(key=lambda x: -x[0])
        return r[:n]

    def search(self, text, n=12):
        ws = norm(text).split()
        r = []
        for it in self.local + self.items:
            k = norm(it["artist"] + " " + it["title"])
            if ws and all(w in k for w in ws):
                r.append(it)
        seen, out = set(), []
        for it in r:
            k = norm(it["artist"] + it["title"])
            if k not in seen:
                seen.add(k)
                out.append(it)
        return out[:n]

    async def text(self, s, it):
        if it["src"] == "local":
            return decode(open(it["path"], "rb").read())
        if it["src"] == "usdb":
            return await self.usdb_text(s, it["sid"])
        u = f"https://raw.githubusercontent.com/{it['repo']}/HEAD/" + urllib.parse.quote(it["path"])
        async with s.get(u, headers=UA) as r:
            r.raise_for_status()
            return decode(await r.read())

    # ---- USDB (necesita la cuenta gratuita del usuario) ---------------------
    U = "https://usdb.animux.de/"

    async def usdb_login(self, s, user, pw):
        self.usdb_cookie = None
        async with s.post(self.U, data={"user": user, "pass": pw, "login": "Login"}) as r:
            ck = {k: v.value for k, v in r.cookies.items()}
            await r.read()
        if not ck:
            ck = {c.key: c.value for c in s.cookie_jar if "animux" in c["domain"]}
        async with s.get(self.U, params={"link": "profil"}, cookies=ck) as r:
            t = await r.text(errors="replace")
        ok = bool(re.search(r"<span class='gen'>([^<]+) <b>([^<]+)</b>", t))
        self.usdb_state = "conectado" if ok else "usuario o contraseña incorrectos"
        self.usdb_cookie = ck if ok else None
        return ok

    ROW = re.compile(r'<tr class="list_tr\d"\s+data-songid="(\d+)".*?</tr>', re.S)

    async def usdb_find(self, s, artist, title):
        if not self.usdb_cookie:
            return []
        async with s.post(self.U, params={"link": "list"}, cookies=self.usdb_cookie,
                          data=dict(interpret=main_artist(artist), title=strip_feat(title), order="views", ud="desc", limit="20", details="1")) as r:
            t = html.unescape(await r.text(encoding="utf-8", errors="replace"))
        out = []
        for m in self.ROW.finditer(t):
            td = [re.sub(r"<[^>]*>", "", x).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", m[0], re.S)]
            if len(td) >= 4:
                k = .55 * similar(td[3], title) + .45 * similar(td[2], artist)
                if k > .74:
                    out.append((k + .02, dict(src="usdb", sid=m[1], artist=td[2], title=td[3])))
        out.sort(key=lambda x: -x[0])
        return out[:3]

    async def usdb_text(self, s, sid):
        async with s.post(self.U + "index.php", params={"link": "gettxt", "id": sid}, data={"wd": "1"}, cookies=self.usdb_cookie) as r:
            t = await r.text(encoding="utf-8", errors="replace")
        m = re.search(r"<textarea[^>]*>(.*?)</textarea>", t, re.S)
        if not m:
            raise ValueError("USDB no devolvió el texto")
        x = html.unescape(m[1])
        d = os.path.join(self.folder, "ultrastar", "usdb")
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, f"{sid}.txt"), "w", encoding="utf8").write(x)
        return x
