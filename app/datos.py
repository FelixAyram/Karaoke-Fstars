"""Perfiles, puntajes, favoritos y ajustes (JSON + SQLite, todo local)."""
import base64
import ctypes
import json
import os
import re
import sqlite3
import sys
import threading
import time

from . import MOVIL, movil

COLORS = ["#ffb020", "#26c6f9", "#ff5d73", "#5be38b", "#c79bff", "#ff8a3d", "#f4f1de", "#38e0c8"]
MIC = {"dev": None, "chan": 0}


def base_settings():
    return dict(profiles=[dict(id="p1", name="Jugador 1", color=COLORS[0], icon="🎤", xp=0),
                          dict(id="p2", name="Jugador 2", color=COLORS[1], icon="🎧", xp=0)],
                players=["p1", None], out=None, mics=[dict(MIC, on=True), dict(MIC, on=False)],
                mode="auriculares", exclusive=False, margin=384, rt=[0, 0], voice=[{}, {}],
                mix=dict(song=.8, master=.9, vocal=.15, rev_size=.5, rev_damp=.35, del_time=.28, del_fb=.3),
                offs=[0, 0], level="normal", duet="duelo", quality=720, dim=.3, bleed=True, folders=[],
                favs=[], usdb_user="", usdb_pw="", yt="", auto=True, cache_gb=4, record=True, first=True, spkvoz=False, skip=True, calib=[None, None])


class Store:
    def __init__(self, folder):
        self.f = os.path.join(folder, "ajustes.json")
        self.lock = threading.Lock()
        self.s = base_settings()
        try:
            d = json.load(open(self.f, encoding="utf8"))
            for k, v in d.items():
                if isinstance(self.s.get(k), dict) and isinstance(v, dict):
                    self.s[k].update(v)
                else:
                    self.s[k] = v
            if not isinstance(self.s["rt"], list):
                self.s["rt"] = [0, 0]
        except FileNotFoundError:
            pass
        except ValueError:                       # archivo dañado: se guarda aparte
            os.replace(self.f, self.f + ".roto")
        self.db = sqlite3.connect(os.path.join(folder, "puntajes.db"), check_same_thread=False)
        self.db.executescript("""
          create table if not exists plays(id integer primary key, t real, song text, title text, artist text, thumb text,
            profile text, score int, acc int, level text, mode text, src text, extra text);
          create index if not exists i1 on plays(song); create index if not exists i2 on plays(profile);
          create table if not exists offs(song text primary key, ms real, lyr text);""")

    def save(self):
        with self.lock:
            t = self.f + ".tmp"
            with open(t, "w", encoding="utf8") as h:
                json.dump(self.s, h, ensure_ascii=False, indent=1)
            os.replace(t, self.f)

    def profile(self, pid):
        return next((p for p in self.s["profiles"] if p["id"] == pid), None)

    def edit_profile(self, m):
        """Crea o cambia un perfil. Solo nombre, ícono y color: la experiencia y el rango los lleva la app."""
        ps = self.s["profiles"]
        p = self.profile(m["id"])
        if not p:
            if not re.fullmatch(r"p\d{1,16}", m["id"]):
                raise ValueError("Perfil no válido")
            n = len(ps)
            p = dict(id=m["id"], name=f"Cantante {n + 1}", color=next((c for c in COLORS if c not in [x["color"] for x in ps]), COLORS[n % len(COLORS)]), icon="🎤", xp=0)
            ps.append(p)
        if "name" in m:
            p["name"] = " ".join(str(m["name"]).split())[:24] or "Sin nombre"
        if str(m.get("icon") or "").strip():
            p["icon"] = str(m["icon"]).strip()[:16]
        if re.fullmatch(r"#[0-9a-fA-F]{6}", str(m.get("color"))):
            p["color"] = m["color"]
        self.save()

    def del_profile(self, pid):
        s = self.s
        if len(s["profiles"]) < 2 or not self.profile(pid):
            return
        s["profiles"] = [p for p in s["profiles"] if p["id"] != pid]
        s["players"] = [None if x == pid else x for x in s["players"]]
        if not s["players"][0]:                   # el primer micrófono siempre canta con un perfil
            s["players"][0] = next((p["id"] for p in s["profiles"] if p["id"] != s["players"][1]), None)
        self.save()

    def _q(self, q, a=()):
        with self.lock:
            c = self.db.execute(q, a)
            cols = [d[0] for d in c.description or []]
            r = [dict(zip(cols, x)) for x in c.fetchall()]
            self.db.commit()
            return r

    def add_play(self, song, pid, res, level, mode, src):
        best = self._q("select max(score) m from plays where song=? and profile=?", (song["id"], pid))[0]["m"]
        self._q("insert into plays(t,song,title,artist,thumb,profile,score,acc,level,mode,src,extra) values(?,?,?,?,?,?,?,?,?,?,?,?)",
                (time.time(), song["id"], song["title"], song["artist"], song.get("thumb"), pid, res["score"], res["acc"], level, mode, src, json.dumps(res)))
        p = self.profile(pid)
        gain = res["score"] // 20 + (50 if best is None else 0) + (100 if best is not None and res["score"] > best else 0)
        if p:
            p["xp"] = p.get("xp", 0) + gain
            if res.get("hi") and res["acc"] > 30:
                p["hi"] = max(p.get("hi", 0), min(res["hi"], 86))
                p["lo"] = min(p.get("lo", 200), res["lo"])
            self.save()
        return dict(record=best is None or res["score"] > best, prev=best, xp=gain)

    def ranking(self, song=None):
        w, a = ("where song=?", (song,)) if song else ("", ())
        return self._q(f"select profile, title, artist, thumb, song, max(score) score, acc, level, t from plays {w} group by profile, song order by score desc limit 60", a)

    def recent(self):
        return self._q("select song id, title, artist, thumb, max(t) t, max(score) best, count(*) n from plays group by song order by t desc limit 24")

    def stats(self, pid):
        r = self._q("select count(*) n, coalesce(max(score),0) best, coalesce(avg(score),0) avg, coalesce(avg(acc),0) acc, count(distinct song) songs from plays where profile=?", (pid,))[0]
        r["last"] = self._q("select title, artist, thumb, song, score, acc, t from plays where profile=? order by t desc limit 12", (pid,))
        r["top"] = self._q("select title, artist, thumb, song, max(score) score from plays where profile=? group by song order by score desc limit 6", (pid,))
        r["artist"] = next((x["artist"] for x in self._q("select artist, count(*) n from plays where profile=? and artist<>'' group by artist order by n desc, max(t) desc limit 1", (pid,))), None)
        r["records"] = self._q("""select count(*) n from (select song, max(score) m from plays where profile=? group by song) a
            where m > 0 and m >= (select max(score) from plays b where b.song=a.song)""", (pid,))[0]["n"]
        ex = [json.loads(x["extra"] or "{}") for x in self._q("select extra from plays where profile=?", (pid,))]
        r["perfect"], r["gold"] = (sum(x.get(k) or 0 for x in ex) for k in ("perfect", "gold"))
        r["combo"] = max([x.get("combo") or 0 for x in ex], default=0)
        return r

    def offset(self, song, ms=None, lyr=None):
        r = self._q("select ms, lyr from offs where song=?", (song,))
        cur = r[0] if r else dict(ms=0, lyr=None)
        if ms is not None or lyr is not None:
            cur = dict(ms=cur["ms"] if ms is None else ms, lyr=cur["lyr"] if lyr is None else lyr)
            self._q("insert or replace into offs values(?,?,?)", (song, cur["ms"], cur["lyr"]))
        return cur


# ---- contraseña de USDB cifrada con la cuenta de Windows (DPAPI) -----------
class _Blob(ctypes.Structure):
    _fields_ = [("n", ctypes.c_uint32), ("p", ctypes.POINTER(ctypes.c_char))]


def _dp(data, enc):
    a = _Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char)))
    b = _Blob()
    f = ctypes.windll.crypt32.CryptProtectData if enc else ctypes.windll.crypt32.CryptUnprotectData
    if not f(ctypes.byref(a), None, None, None, None, 0, ctypes.byref(b)):
        raise OSError("DPAPI")
    r = ctypes.string_at(b.p, b.n)
    ctypes.windll.kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    ctypes.windll.kernel32.LocalFree(b.p)
    return r


def seal(t):
    if MOVIL:                              # Android: clave guardada en el almacén seguro del sistema
        return movil.guardar(t) if t else ""
    return base64.b64encode(_dp(t.encode(), True)).decode() if t and sys.platform == "win32" else ""


def unseal(t):
    try:
        if MOVIL:
            return movil.leer(t) if t else ""
        return _dp(base64.b64decode(t), False).decode() if t else ""
    except Exception:
        return ""
