"""Servidor local (solo 127.0.0.1): une la interfaz, YouTube, las letras y el motor de audio."""
import asyncio
import glob
import json
import multiprocessing as mp
import os
import re
import secrets
import shutil
import threading
import time
import traceback
import webbrowser
from concurrent.futures import ThreadPoolExecutor

import aiohttp
import numpy as np
from aiohttp import WSMsgType, web

from . import actualizar, analysis as an
from . import cancion, cuenta, engine, letras, textos, ultrastar
from . import youtube as yt
from . import EMPAQUETADO, HERE, MOVIL, VERSION, movil
from .datos import COLORS, Store, seal, unseal
from .juego import Game

DATA = os.path.join(HERE, "datos")
CACHE = os.path.join(DATA, "cache")
MALOS = re.compile(r"karaoke|instrumental|cover|reaction|reacci[oó]n|8d|slowed|nightcore|tutorial", re.I)
REC = os.path.join(HERE, "grabaciones")
SPEAKER = dict(aec=1, monitor=0, antifb=1)
HEAD = dict(aec=1, aec_supp=.35)   # también en auriculares: suelen filtrar música al micrófono


class App:
    def __init__(self):
        os.makedirs(CACHE, exist_ok=True)
        os.makedirs(os.path.join(DATA, "ultrastar"), exist_ok=True)
        os.makedirs(REC, exist_ok=True)
        self.st = Store(DATA)
        self.ix = ultrastar.Index(DATA, lambda: self.st.s)
        self.token = secrets.token_urlsafe(18)
        self.ws = set()
        self.job = None
        self.song = None
        self.game = None
        self.infos = {}
        self.busq = {}                   # búsquedas abiertas, para seguir cargando al bajar
        self.entrar = None               # abre la ventana de Google (la pone karaoke.py)
        self.entrando = False
        cuenta.poner(unseal(self.st.s["yt"]), False)
        cuenta.guardar = self.guardar_cuenta
        self.vistos = {}                 # id -> (artista, tema) de las búsquedas
        self.nueva = None                # versión nueva de la app, si hay: dict(v, url, sha, n)
        self.lista = None                # ya bajada, para instalar
        self.bajando = None
        self.salir = None                # cierra la ventana (la pone karaoke.py)
        self.reabrir = self.fondo = False
        self.pend = {}
        self.pool = ThreadPoolExecutor(6)
        self.devices = None
        self.pos, self.play = 0.0, False
        self.events = {}
        self.recpath = None
        self.port = 0
        self.key = 0
        self.t0 = time.time()

    # ---- motor ----------------------------------------------------------
    def start_engine(self):
        if MOVIL:
            from . import motor_movil
            self.pipe, child = movil.cables()
            threading.Thread(target=motor_movil.main, args=(child,), daemon=True).start()
            threading.Thread(target=self.reader, daemon=True).start()
            return
        ctx = mp.get_context("spawn")
        self.pipe, child = ctx.Pipe()
        self.proc = ctx.Process(target=engine.main, args=(child,), daemon=True)
        self.proc.start()
        child.close()
        threading.Thread(target=self.reader, daemon=True).start()

    def eng(self, c, **k):
        try:
            self.pipe.send(dict(k, c=c))
        except (OSError, ValueError):
            pass

    def reader(self):
        while True:
            try:
                m = self.pipe.recv()
            except (EOFError, OSError):
                self.loop.call_soon_threadsafe(self.cast, dict(ev="toast", bad=True, msg="El motor de audio se cerró. Reiniciá la app."))
                return
            self.loop.call_soon_threadsafe(self.on_engine, m)

    def on_engine(self, m):
        ev = m["ev"]
        if ev == "t":
            self.pos, self.play = m["pos"], m["play"]
            out = dict(ev="t", p=round(m["pos"], 3), on=m["play"], lv=[[round(x, 3) for x in l] for l in m["lv"]],
                       pk=round(m["pk"], 3), lat=m["lat"], xr=m["xr"], load=round(m["load"], 2))
            g = self.game
            if g and m["play"]:
                out["tr"] = [r for r in (g.frame(f) for f in m["fr"]) if r]
                ln = []
                for p in g.p:
                    if p:
                        ln += p.lines_done((p.last or 0))
                if ln:
                    out["ln"] = ln
                out["sc"] = [p.score() if p else None for p in g.p]
            if m.get("err"):
                print("MOTOR:", m["err"], flush=True)
            self.cast(out)
            if m.get("end"):
                asyncio.ensure_future(self.finish())
            return
        if ev == "ready":
            self.apply_audio()
        elif ev == "devices":
            self.devices = m
            if MOVIL:                            # el celular sabe si hay auriculares: el modo y el retardo van solos
                s = self.st.s
                s["mode"] = "parlantes" if m["ruta"] == "parlante" else "auriculares"
                s["rt"] = [s.setdefault("rtr", {}).get(m["ruta"], 0), 0]
                s["mics"][0]["on"], s["mics"][1]["on"] = True, False
                self.eng("rt", ms=s["rt"])
                self.apply_voice()
                self.cast(dict(ev="settings", s=self.pub()))
            self.cast(dict(m, ev="devices"))
        elif ev == "cal":
            if m["ok"]:
                s, i = self.st.s, m["m"]
                if m["base"]:
                    s["rt"][i] = m["base"]
                    if MOVIL:
                        s.setdefault("rtr", {})[self.devices["ruta"]] = m["base"]
                if m.get("full"):                # la prueba completa deja todo configurado
                    s["voice"][i] = {**s["voice"][i], **m["p"]}
                    if not MOVIL:
                        s["mode"] = m["modo"]
                    s["calib"][i] = dict(nota=m["nota"], t=int(time.time()), snr=round(m["med"]["snr"]), lo=m["med"]["grave"], hi=m["med"]["aguda"])
                    self.apply_voice()
                self.st.save()
                self.cast(dict(ev="settings", s=self.pub()))
            self.cast(m)
        elif ev == "error":
            print("MOTOR:", m["msg"], flush=True)
        e = self.events.pop(ev, None)
        if e and not e.done():
            e.set_result(m)

    def wait(self, ev):
        f = self.loop.create_future()
        self.events[ev] = f
        return f

    def cast(self, m):
        if not self.ws:
            return
        t = json.dumps(m, ensure_ascii=False)
        for q in list(self.ws):
            if q.qsize() < 200:
                q.put_nowait(t)

    def mics(self):
        s = self.st.s
        return [m if m.get("on") else None for m in s["mics"]]

    def apply_audio(self, rescan=False):
        s = self.st.s
        self.apply_voice()
        self.eng("mix", p=s["mix"])
        self.eng("rt", ms=s["rt"])
        for i in (0, 1):
            self.eng("offs", m=i, ms=s["offs"][i])
        self.eng("open", cfg=dict(out=s["out"], mics=self.mics(), margin=s["margin"], exclusive=s["exclusive"], rescan=rescan))

    def voice(self, i):
        s = self.st.s
        if MOVIL and (self.devices or {}).get("ruta") == "bt":      # Bluetooth atrasa: escucharse con eco molesta
            return {**engine.DEFAULTS, **s["voice"][i], **HEAD, "monitor": 0}
        return {**engine.DEFAULTS, **s["voice"][i], **(HEAD if s["mode"] != "parlantes" else dict(aec=1, antifb=1) if s["spkvoz"] else SPEAKER)}

    def apply_voice(self):
        for i in (0, 1):
            v = self.voice(i)
            if self.song and v["tune_mode"] == 0 and self.song.get("nopitch"):
                v["tune_mode"], v["tune_key"], v["tune_scale"] = 1, *self.song["key"]
            self.eng("voice", m=i, p=v)
            if self.game:
                self.game.gate[i] = v["gate_db"]

    # ---- preparación de canciones ----------------------------------------
    async def get_info(self, vid):
        c = self.infos.get(vid)
        if c and time.time() - c[0] < 3 * 3600:
            return c[1]
        if vid not in self.pend:
            async def go():
                try:
                    i = await self.loop.run_in_executor(self.pool, yt.info, vid)
                    self.infos[vid] = (time.time(), i)
                    return i
                finally:
                    self.pend.pop(vid, None)
            self.pend[vid] = asyncio.ensure_future(go())
        return await asyncio.shield(self.pend[vid])

    def step(self, key, txt, done=False, bad=False):
        if MOVIL and "%" not in txt:
            print(f"[{time.time() - self.t0:.1f}] {txt}", flush=True)
        self.cast(dict(ev="prep", k=key, txt=txt, done=done, bad=bad))

    async def prepare(self, req):
        """Todo en paralelo: audio, video, letras, partitura; el video puede llegar tarde."""
        t0 = self.t0 = time.time()
        run = lambda f, *a: self.loop.run_in_executor(self.pool, f, *a)
        sid = req["id"]
        loc = next((i for i in self.ix.local if i.get("id") == sid), None)
        if not loc and not re.fullmatch(r"[\w-]{11}", sid):
            raise ValueError("Video no válido")
        self.eng("stop")
        self.game = None
        d = os.path.join(CACHE, sid)
        os.makedirs(d, exist_ok=True)
        os.utime(d)
        self.step("audio", "Buscando el audio…")
        if loc:
            inf = None
            artist, title, thumb = loc["artist"], loc["title"], f"/cover/{sid}" if loc.get("cover") else None
            dur = 0
            src = loc["audio"]
        else:
            try:
                inf = await self.get_info(sid)
            except Exception as e:
                inf = self.guardado(d)            # ya la cantaste: no hace falta YouTube
                if not inf:
                    sid, inf = await self.otro_video(sid, req, e)
                    d = os.path.join(CACHE, sid)
                    os.makedirs(d, exist_ok=True)
            artist, title = textos.split_artist(inf.get("title") or "", inf.get("channel") or "")
            if inf.get("track") and inf.get("artist"):
                artist, title = inf["artist"].split(",")[0], inf["track"]
            elif not req.get("title"):
                try:
                    r = await asyncio.wait_for(letras.catalogo(self.http, inf.get("title") or "", inf.get("channel") or "", inf["duration"] or 0), 2)
                    artist, title = r or (artist, title)
                except Exception as e:
                    print("sin catálogo:", repr(e), flush=True)
            artist, title = req.get("artist") or artist, req.get("title") or title
            thumb = f"https://i.ytimg.com/vi/{sid}/mqdefault.jpg"
            dur = inf["duration"] or 0
        saved = self.st.offset(sid)
        song = dict(id=sid, artist=artist, title=title, thumb=thumb, dur=dur, local=bool(loc))
        self.cast(dict(ev="song", song=song))
        # letras y partitura arrancan ya, sin esperar el audio
        q = dict(id=sid, title=title, artist=artist, dur=dur, subs=(inf or {}).get("subtitles"), lang=(inf or {}).get("language"))

        async def buscar():
            q["cuts"] = song["cuts"] = await letras.sponsorblock(self.http, sid)
            return await letras.search_all(self.http, q)
        song["cuts"] = []
        t_lyr = asyncio.ensure_future(buscar()) if not loc else None
        t_us = asyncio.ensure_future(self.find_charts(artist, title, sid, loc, req.get("chart")))
        self.step("letra", "Consultando 10 fuentes de letra…")
        self.step("notas", "Buscando partitura UltraStar…")
        if not loc:
            last = [0]

            def hook(a, b):
                if b and time.time() - last[0] > .2:
                    last[0] = time.time()
                    self.loop.call_soon_threadsafe(self.step, "audio", f"Bajando el audio {100 * a // b} %")
            try:
                src = await run(yt.fetch, inf, d, "audio", 720, hook)
            except Exception:
                inf = await run(yt.info, sid, True)
                self.infos[sid] = (time.time(), inf)
                src = await run(yt.fetch, inf, d, "audio", 720, hook)
            with open(os.path.join(d, "info.json"), "w", encoding="utf8") as h:
                json.dump({k: inf.get(k) for k in ("id", "title", "channel", "artist", "track", "duration", "language")}, h, ensure_ascii=False)
        vtask = asyncio.ensure_future(self.get_video(sid, inf, d, loc))
        self.step("audio", "Decodificando…")
        a48, a16, ins = os.path.join(d, "a.f32"), os.path.join(d, "a16.f32"), os.path.join(d, "i.f32")
        meta = os.path.join(d, f"melodia{an.VER}.npz")
        need = not os.path.exists(meta)
        if not os.path.exists(a48) or need:
            await run(yt.decode, src, a48, a16 if need else None)
        song["dur"] = os.path.getsize(a48) / 8 / 48000
        self.step("audio", "Audio listo", True)
        self.step("voz", "Midiendo la melodía del cantante…")

        lyr, log = await t_lyr if t_lyr else ([], {})      # la letra guía la medición de la melodía
        ws = cancion.word_spans(lyr, song["dur"])

        def measure():
            if need:
                x = np.fromfile(a16, np.float32).reshape(-1, 2)
                m = an.melody(x, ws)
                m["width"] = np.float32(an.stereo_width(x))
                np.savez(meta, **m)
                os.remove(a16)
            else:
                m = dict(np.load(meta))
            return m

        def karaoke():
            try:
                an.instrumental(a48, ins)
                open(ins + ".ok", "w").close()
            except Exception:
                traceback.print_exc()
        gain = await run(lambda: an.loudness_gain(np.memmap(a48, np.float32, "r").reshape(-1, 2)))
        mel = await run(measure)
        ktask = None
        if not os.path.exists(ins + ".ok") or not os.path.exists(ins):
            with open(ins, "wb") as fh:
                fh.truncate(os.path.getsize(a48))
            ktask = asyncio.ensure_future(run(karaoke))   # va 40 veces más rápido que la canción
        song["ktask"] = ktask
        song["key"] = cancion.song_key(mel)
        song["mono"] = float(mel["width"]) < .004
        self.step("voz", "Melodía medida", True)
        charts = await t_us
        for i, c in enumerate(lyr):
            c["id"] = f"{c['source']}{i}"
        song.update(lyrics=lyr, log=log, mel=mel, charts=[], ms=saved["ms"] or 0, a48=a48, ins=ins, gain=gain)
        for sc, it in charts[:3]:
            try:
                p = ultrastar.parse(await self.ix.text(self.http, it))
                pn = cancion.pitch_notes(p["lines"])
                off, z, tr = await run(an.align_notes, pn, mel)
                if loc:
                    off = 0.0 if z < 4.5 else off
                ok = z > 5.2 or bool(loc) or p["video"] == sid and z > 3.5
                if ok:
                    song["charts"].append(dict(id=f"us{len(song['charts'])}", lines=cancion.shift(p["lines"], off), z=round(z, 1), off=round(off, 2),
                                               name={"repo": "UltraStar (público)", "local": "UltraStar (tu carpeta)", "usdb": "USDB"}[it["src"]]))
            except Exception as e:
                print("partitura descartada:", it.get("path"), repr(e), flush=True)
        song["charts"].sort(key=lambda c: -c["z"])
        self.step("notas", "Partitura UltraStar encontrada y alineada" if song["charts"] else "Sin partitura: uso las notas medidas", True)
        n = len({c["source"] for c in lyr})
        self.step("letra", f"Letra en {n} fuente{'s' if n != 1 else ''}" if n else "Sin letra sincronizada", True, not n and not song["charts"])
        self.song = song
        self.key = 0
        self.choose(saved["lyr"][3:] if (saved["lyr"] or "").startswith("v2:") else None)
        w = self.wait("loaded")
        self.eng("load", orig=a48, inst=ins, gain=gain)
        await asyncio.wait_for(w, 10)
        self.apply_voice()
        self.cast(self.song_msg())
        print(f"listo en {time.time() - t0:.1f}s: {artist} - {title} | {song['src']} | letras {log}", flush=True)
        self.prune(sid)
        del vtask

    @staticmethod
    def guardado(d):
        """Datos de una canción cuyo audio ya está en la PC."""
        try:
            if any(not f.endswith((".part", ".ytdl")) for f in glob.glob(os.path.join(glob.escape(d), "audio.*"))):
                return json.load(open(os.path.join(d, "info.json"), encoding="utf8"))
        except (OSError, ValueError):
            pass

    async def otro_video(self, sid, req, err):
        """El video elegido no se puede usar (edad, país, privado): busca otro del mismo tema."""
        if cuenta.ROBOT.search(str(err)):         # no es el video, es la conexión: con otro pasaría lo mismo
            raise err
        if not re.search(r"confirm your age|not available|unavailable|private video|removed|blocked", str(err), re.I):
            raise err
        a, t = req.get("artist"), req.get("title")
        if not t:
            a, t = self.vistos.get(sid) or (None, None)
        if not t:
            raise err
        self.step("audio", "Ese video no se puede usar. Busco otro del mismo tema…")
        n = 0
        for v in await self.loop.run_in_executor(self.pool, yt.search, f"{a} {t}", 12):
            if v["id"] == sid or textos.cubre(f"{a} {t}", f"{v['title']} {v['channel']}") < .8 or MALOS.search(v["title"]):
                continue
            try:
                return v["id"], await self.get_info(v["id"])
            except Exception:
                n += 1
                if n == 3:
                    break
        raise err

    async def find_charts(self, artist, title, sid, loc, chart):
        if loc:
            return [(2, loc)]
        r = []
        if chart:
            it = next((i for i in self.ix.local + self.ix.items if i.get("path") == chart), None)
            if it:
                r.append((3, it))
        r += self.ix.find(artist, title, sid)
        try:
            r += await asyncio.wait_for(self.ix.usdb_find(self.http, artist, title), 8)
        except Exception:
            pass
        seen, out = set(), []
        for s, i in sorted(r, key=lambda x: -x[0]):
            k = i.get("path") or i.get("sid")
            if k not in seen:
                seen.add(k)
                out.append((s, i))
        return out

    async def get_video(self, sid, inf, d, loc):
        try:
            if loc:
                p = loc.get("vfile")
            else:
                self.step("video", "Bajando el video…")
                run = lambda f, *a: self.loop.run_in_executor(self.pool, f, *a)
                try:
                    p = await run(yt.fetch, inf, d, "video", self.st.s["quality"], None)
                except Exception:                 # YouTube a veces rechaza el primer enlace
                    p = await run(yt.fetch, await run(yt.info, sid, True), d, "video", self.st.s["quality"], None)
            if p:
                self.vfile = (sid, p)
                self.step("video", "Video listo", True)
                self.cast(dict(ev="video", id=sid, url=f"/video/{sid}?k={self.token}"))
            else:
                self.step("video", "Sin video", True)
        except Exception as e:
            print("video:", repr(e), flush=True)
            self.step("video", "No se pudo bajar el video (se canta igual)", True, True)

    vfile = (None, None)
    ktask = None
    kwant = 0

    def choose(self, want=None):
        """Elige partitura/letra. Prioridad: UltraStar > palabra por palabra > por verso."""
        s = self.song
        opts = [(c["id"], c) for c in s["charts"]] + [(c["id"], c) for c in s["lyrics"]]
        pick = next((c for i, c in opts if i == want or (want and c.get("source") == want)), opts[0][1] if opts else None)
        s["auto"] = True
        s["nopitch"] = False
        if pick is None:
            s.update(lines=[], src="sin letra", sel=None)
        elif "source" in pick:
            base = pick["lines"]
            off = 0.0
            if abs((pick.get("dur") or s["dur"]) - s["dur"]) > 1.2 or pick["source"] == "yt":
                o, g = an.align_lines([(l["s"], l["e"]) for l in base], s["mel"])
                if g > 2.0 and abs(o) < 18:
                    off = o
            if pick["sync"] == "word":
                if abs(off) < .01:
                    o, g = an.fine_offset([w[0] for l in base for w in l["words"]], s["mel"])
                    off = o if g > 2.8 else 0.0
            lines = cancion.from_lyrics(base, s["mel"], off)
            s.update(lines=lines, src=f"{pick['name']} · {'por palabra' if pick['sync'] == 'word' else 'por verso'} · notas medidas", sel=pick["id"], auto_off=round(off, 2))
        else:
            s.update(lines=pick["lines"], src=pick["name"], sel=pick["id"], auto=False, auto_off=pick["off"])
        s["nopitch"] = not any(n.get("p") is not None for l in s["lines"] for n in l["notes"])
        self.build()

    def build(self):
        s, c = self.song, self.st.s
        two = bool(c["mics"][0]["on"] and c["mics"][1]["on"])
        lines = [l for l in cancion.shift(s["lines"], s["ms"] / 1000) if l["e"] > .1 and l["s"] < s["dur"]]
        lines = cancion.split_duet(lines, "dueto" if two and c["duet"] == "dueto" else "duelo")
        k = self.key
        if k:
            lines = [dict(l, notes=[dict(n, p=n["p"] + k, **({"a": n["a"] + k} if n.get("a") is not None else {}), **({"f": [[a, b, p + k] for a, b, p in n["f"]]} if n.get("f") else {})) if n.get("p") is not None else n for n in l["notes"]]) for l in lines]
        s["final"] = lines
        self.game = Game(lines, [m["on"] for m in c["mics"]], c["level"], s["auto"], [self.voice(i)["gate_db"] for i in (0, 1)], c["bleed"])
        n = int(s["dur"] * 100) + 2
        ts = []
        for i in (0, 1):
            t = np.full(n, -1.0)
            for l in lines:
                if l["who"] in (0, i + 1):
                    for x in l["notes"]:
                        if x.get("p") is not None and x["t"] in "ng":
                            for a, b, p in x.get("f") or [(x["s"], x["e"], x["p"])]:      # el autotune sigue la melodía fina
                                t[max(0, int(a * 100) - 4):int(b * 100) + 5] = p
            ts.append(t)
        self.eng("targets", t=ts)

    def song_msg(self):
        s = self.song
        return dict(ev="ready", song={k: s[k] for k in ("id", "title", "artist", "thumb", "dur", "src", "sel", "auto", "ms", "mono", "nopitch", "cuts")},
                    auto_off=s.get("auto_off", 0), key=self.key, songkey=s["key"], log=s["log"], lines=s["final"],
                    options=[dict(id=c["id"], name=c["name"], sync="notas") for c in s["charts"]] +
                            [dict(id=c["id"], name=c["name"], sync=c["sync"], n=len(c["lines"])) for c in s["lyrics"]],
                    video=f"/video/{s['id']}?k={self.token}" if self.vfile[0] == s["id"] else None)

    def prune(self, keep):
        ds = sorted((e for e in os.scandir(CACHE) if e.is_dir()), key=lambda e: -e.stat().st_mtime)
        tot = 0
        for i, e in enumerate(ds):
            fs = glob.glob(os.path.join(glob.escape(e.path), "*"))
            if e.name != keep and i >= 3:             # los crudos pesan mucho: solo los últimos
                for f in list(fs):
                    if f.endswith((".f32", ".tmp", ".ok")):
                        try:
                            os.remove(f)
                            fs.remove(f)
                        except OSError:
                            pass
            tot += sum(os.path.getsize(f) for f in fs if os.path.exists(f))
            if tot > self.st.s["cache_gb"] * 1e9 and e.name != keep and i >= 3:
                shutil.rmtree(e.path, ignore_errors=True)

    async def finish(self):
        g, s = self.game, self.song
        if not g or not s:
            return
        self.game = None
        self.eng("pause")
        res = []
        c = self.st.s
        for i, p in enumerate(g.p):
            if not p:
                res.append(None)
                continue
            for e in p.lines_done(1e9):
                del e
            r = p.result()
            pid = c["players"][i]
            if pid and self.st.profile(pid) and r["score"] > 0:
                r.update(self.st.add_play(s, pid, r, c["level"], c["duet"] if g.p[1] and g.p[0] else "solo", s["src"]))
            res.append(r)
        path = None
        if c["record"]:
            fn = re.sub(r'[<>:"/\\|?*]', "", f"{s['artist']} - {s['title']} {time.strftime('%Y-%m-%d %H.%M')}.{'m4a' if MOVIL else 'wav'}")
            path = os.path.join(REC, fn)
            w = self.wait("saved")
            self.eng("save", path=path)
            try:
                r = await asyncio.wait_for(w, 90 if MOVIL else 20)
                if r["ok"] and not MOVIL:            # comprimida ocupa diez veces menos
                    path = await self.loop.run_in_executor(self.pool, yt.comprimir, path)
                self.recpath = path if r["ok"] else None
            except asyncio.TimeoutError:
                self.recpath = None
        self.cast(dict(ev="result", res=res, song={k: s[k] for k in ("id", "title", "artist", "thumb", "src", "auto")},
                       rank=self.st.ranking(s["id"])[:6], rec=os.path.basename(path) if self.recpath and path else None,
                       recurl=f"/grabacion?k={self.token}&t={int(time.time())}" if self.recpath else None, settings=self.pub()))

    async def transpose(self, k):
        s = self.song
        k = int(max(-7, min(7, k)))
        self.kwant = k
        a, b = s["a48"], s["ins"]
        if k:
            if s.get("ktask"):
                await s["ktask"]
            d = os.path.dirname(a)
            na, nb = os.path.join(d, f"a{k}.f32"), os.path.join(d, f"i{k}.f32")
            if not os.path.exists(nb + ".ok"):
                ev, job = s.setdefault("kjobs", {}).get(k, (None, None))
                if job is None or job.done() and job.exception():
                    self.cast(dict(ev="toast", msg=f"Cambiando el tono {k:+d}…"))
                    ev = asyncio.Event()

                    def work():
                        yt.transpose([(a0, na), (b0, nb)], k, max(0, self.pos + 2), lambda: self.loop.call_soon_threadsafe(ev.set))
                        open(nb + ".ok", "w").close()
                    a0, b0 = a, b
                    job = self.loop.run_in_executor(self.pool, work)
                    s["kjobs"][k] = ev, job
                w = asyncio.ensure_future(ev.wait())
                await asyncio.wait([w, job], return_when=asyncio.FIRST_COMPLETED)
                w.cancel()
                if job.done():
                    job.result()
            a, b = na, nb
        if self.song is not s or self.kwant != k:          # cambió de tema o pidió otro tono mientras tanto
            return
        self.key = k
        self.eng("load", orig=a, inst=b, gain=s["gain"], keep=True)
        self.rebuild()

    def rebuild(self):
        """Rehace notas en medio de la canción sin perder los puntos ganados."""
        old = self.game
        self.build()
        if old:
            for a, b in zip(old.p, self.game.p):
                if a and b:
                    b.pts, b.bonus, b.combo, b.best, b.gold, b.perfect = a.pts, a.bonus, a.combo, a.best, a.gold, a.perfect
                    b.near, b.voiced, b.tot, b.cents, b.lo, b.hi = a.near, a.voiced, a.tot, a.cents, a.lo, a.hi
                    b.li = next((i for i, l in enumerate(b.lines) if l["e"] > self.pos), len(b.lines))
        self.cast(self.song_msg())

    # ---- mensajes de la interfaz -------------------------------------------
    def pub(self):
        s = dict(self.st.s)
        s["usdb_pw"] = bool(s["usdb_pw"])
        s["yt"] = cuenta.activa()
        s["yt_exige"] = cuenta.exige()
        s["usdb_state"] = self.ix.usdb_state
        s["defaults"] = engine.DEFAULTS
        s["movil"] = MOVIL
        s["version"] = VERSION
        s["actualiza"] = MOVIL or EMPAQUETADO
        s["colors"] = COLORS
        s["nlocal"] = len(self.ix.local)
        s["nindex"] = len(self.ix.items)
        return s

    async def on_ws(self, m):
        c = m.get("c")
        s = self.st.s
        if c == "start":
            if self.job and not self.job.done():
                self.job.cancel()

            async def go():
                try:
                    await self.prepare(m)
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    traceback.print_exc()
                    self.cast(dict(ev="fail", msg=friendly(e), cuenta=isinstance(e, cuenta.Pide) and (2 if e.vencida else 1)))
            self.job = asyncio.ensure_future(go())
        elif c == "cancel":
            if self.job:
                self.job.cancel()
            self.eng("stop")
            self.game = self.song = None
        elif c == "prefetch":
            # si YouTube exige cuenta, adelantar pedidos solo empeora las cosas
            if re.fullmatch(r"[\w-]{11}", m["id"]) and len(self.pend) < 3 and not cuenta.exige():
                asyncio.ensure_future(self.get_info(m["id"])).add_done_callback(lambda f: f.cancelled() or f.exception())
        elif c == "play":
            if s["record"] and self.pos < 1:
                self.eng("rec", on=True, en=REC)
            self.eng("play")
        elif c == "pause":
            self.eng("pause")
        elif c == "restart":
            self.eng("seek", t=0)
            self.build()
            self.eng("rec", on=bool(s["record"]), en=REC)
            self.eng("play")
        elif c == "seek":
            self.eng("seek", t=float(m["t"]))
            if self.game:
                for p in self.game.p:
                    if p:
                        p.k = 0
                        p.last = None
                        p.li = next((i for i, l in enumerate(p.lines) if l["e"] > m["t"]), len(p.lines))
        elif c == "finish":
            await self.finish()
        elif c == "lyric" and self.song:
            self.choose(m["id"])
            src = next((x.get("source", x["id"]) for x in self.song["lyrics"] + self.song["charts"] if x["id"] == m["id"]), None)
            self.st.offset(self.song["id"], lyr=f"v2:{src}")
            self.cast(self.song_msg())
        elif c == "ms" and self.song:
            self.song["ms"] = max(-20000, min(20000, float(m["ms"])))
            self.st.offset(self.song["id"], ms=self.song["ms"])
            self.rebuild()
        elif c == "key" and self.song:
            async def tr():
                try:
                    await self.transpose(m["k"])
                except Exception as e:
                    self.cast(dict(ev="toast", bad=True, msg=friendly(e)))
            self.ktask = asyncio.ensure_future(tr())       # en segundo plano: no frena otros comandos
        elif c == "set":
            old = json.dumps([s["out"], s["mics"], s["margin"], s["exclusive"]])
            for k, v in m["s"].items():
                if k in s and k not in ("usdb_pw", "yt", "profiles"):
                    s[k] = v
            self.st.save()
            if json.dumps([s["out"], s["mics"], s["margin"], s["exclusive"]]) != old:
                self.apply_audio()
            else:
                self.apply_voice()
                self.eng("mix", p=s["mix"])
                self.eng("rt", ms=s["rt"])
                for i in (0, 1):
                    self.eng("offs", m=i, ms=s["offs"][i])
            if self.song and {"level", "duet", "mics", "bleed"} & set(m["s"]):
                self.rebuild() if self.game else self.build()
            if "folders" in m["s"]:
                await asyncio.to_thread(self.ix.scan_local)
            self.cast(dict(ev="settings", s=self.pub()))
        elif c in ("perfil", "perfilx"):
            self.st.edit_profile(m) if c == "perfil" else self.st.del_profile(m["id"])
            self.cast(dict(ev="settings", s=self.pub()))
        elif c == "yt":
            asyncio.ensure_future(self.iniciar_sesion())
        elif c == "ytx":
            cuenta.poner("")
            self.infos.clear()
            self.cast(dict(ev="settings", s=self.pub()))
        elif c == "rescan":
            self.apply_audio(True)
        elif c == "cal":
            self.eng("cal", m=int(m["m"]), full=bool(m.get("full")))
        elif c == "calx":
            self.eng("calx")
        elif c == "recdel" and m["f"] in os.listdir(REC):
            await asyncio.to_thread(os.remove if MOVIL else papelera, os.path.join(REC, m["f"]))
        elif c == "recsh" and m["f"] in os.listdir(REC):
            movil.compartir(os.path.join(REC, m["f"]))
        elif c == "recdir" and not MOVIL:
            os.startfile(REC)
        elif c == "nueva" and self.nueva:
            asyncio.ensure_future(self.actualizar_ya())
        elif c == "usdb":
            s["usdb_user"] = m["user"]
            if m.get("pw"):
                s["usdb_pw"] = seal(m["pw"])
            self.st.save()
            await self.usdb()
            self.cast(dict(ev="settings", s=self.pub()))

    def guardar_cuenta(self, txt):
        self.st.s["yt"] = seal(txt)
        self.st.save()

    async def iniciar_sesion(self):
        """Abre la página de Google en una ventana aparte y espera a que la persona entre o la cierre."""
        if self.entrando:
            return
        f = movil.entrar if MOVIL else self.entrar
        if not f:
            return self.cast(dict(ev="cuenta", ok=False, msg="Para iniciar sesión, abrí la app en su ventana, no en el navegador."))
        self.entrando = True
        try:
            txt = await asyncio.to_thread(f, cuenta.URL)
            if MOVIL and txt:                      # Android da «nombre=valor; …» sin el resto
                txt = cuenta.netscape([(*x.strip().split("=", 1), ".youtube.com", "/", True, 0) for x in txt.split(";") if "=" in x])
            ok = bool(txt) and cuenta.sirve(txt)
            if ok:
                cuenta.poner(txt)
                self.infos.clear()
            self.cast(dict(ev="settings", s=self.pub()))
            self.cast(dict(ev="cuenta", ok=ok, msg="Sesión iniciada" if ok else "No se inició sesión."))
        except Exception as e:
            traceback.print_exc()
            self.cast(dict(ev="cuenta", ok=False, msg="No pude abrir la página de Google. " + friendly(e)))
        finally:
            self.entrando = False

    async def usdb(self):
        s = self.st.s
        pw = unseal(s["usdb_pw"])
        if s["usdb_user"] and pw:
            try:
                await self.ix.usdb_login(self.http, s["usdb_user"], pw)
            except Exception:
                self.ix.usdb_state = "sin conexión con USDB"

    # ---- rutas http ---------------------------------------------------------
    async def r_ws(self, r):
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=1 << 20)
        await ws.prepare(r)
        q = asyncio.Queue()
        self.ws.add(q)
        q.put_nowait(json.dumps(dict(ev="hello", s=self.pub(), devices=self.devices, recent=self.st.recent(), nueva=self.estado())))

        async def out():
            while True:
                await ws.send_str(await q.get())
        t = asyncio.ensure_future(out())
        try:
            async for m in ws:
                if m.type == WSMsgType.TEXT:
                    try:
                        await self.on_ws(json.loads(m.data))
                    except Exception as e:
                        traceback.print_exc()
                        self.cast(dict(ev="toast", bad=True, msg=friendly(e)))
        finally:
            t.cancel()
            self.ws.discard(q)
            if not self.ws:                      # se cerró o recargó la ventana
                self.eng("stop")
                self.game = self.song = None
        return ws

    async def r_search(self, r):
        q, p = r.query.get("q", "").strip(), max(0, min(50, int(r.query.get("p", 0))))
        if not q:
            return web.json_response(dict(videos=[], charts=[], mas=False))
        mas = False
        m = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})", q)
        if m:
            i = await self.get_info(m[1])
            res = [dict(id=m[1], title=i["title"], channel=i.get("channel") or "", dur=i["duration"], views=i.get("view_count") or 0, thumb=f"https://i.ytimg.com/vi/{m[1]}/mqdefault.jpg")]
        else:
            b = self.busq.pop(q, None)
            if not b or not p and time.time() - b.t > 1800:
                b = yt.Busqueda(q)
            self.busq[q] = b
            while len(self.busq) > 8:
                self.busq.pop(next(iter(self.busq)))
            res, mas = await self.loop.run_in_executor(self.pool, b.pagina, p)
            res = [dict(v) for v in res]
        for i, v in enumerate(res):
            v["artist"], v["song"] = self.vistos[v["id"]] = textos.split_artist(v["title"], v["channel"])
            f = self.ix.find(v["artist"], v["song"], v["id"], 1, .8)
            v["chart"] = bool(f)
            v["o"] = i + (0 if not MALOS.search(v["title"]) or MALOS.search(q) else 8) - (2 if v["chart"] else 0)
        res.sort(key=lambda v: v["o"])
        charts = [dict(path=i["path"], artist=i["artist"], title=i["title"], id=i.get("id"), src=i["src"], cover=f"/cover/{i['id']}" if i.get("cover") and i.get("id") else None,
                       video=i.get("video")) for i in self.ix.search(q, 8)] if not p else []
        return web.json_response(dict(videos=res, charts=charts, mas=mas))

    async def r_resolve(self, r):
        """Partitura elegida en la búsqueda -> mejor video para cantarla."""
        a, t = r.query["a"], r.query["t"]
        res = await self.loop.run_in_executor(self.pool, yt.search, f"{a} {t}", 6)
        if not res:
            raise web.HTTPNotFound(text="No encontré un video para esa canción")
        def pt(v):
            x, y = textos.split_artist(v["title"], v["channel"])
            return textos.similar(y, t) + .6 * textos.similar(x, a) - (.8 if re.search("karaoke|live|en vivo|cover", v["title"], re.I) else 0)
        return web.json_response(max(res, key=pt))

    async def r_suggest(self, r):
        try:
            async with self.http.get("https://suggestqueries.google.com/complete/search", params=dict(client="firefox", ds="yt", q=r.query.get("q", "")), headers=letras.UA) as x:
                return web.json_response(json.loads(await x.text())[1][:7])
        except Exception:
            return web.json_response([])

    async def r_video(self, r):
        sid = r.match_info["id"]
        if self.vfile[0] != sid or r.query.get("k") != self.token:
            raise web.HTTPNotFound()
        return web.FileResponse(self.vfile[1], headers={"Cache-Control": "no-store"})

    async def r_cover(self, r):
        it = next((i for i in self.ix.local if i.get("id") == r.match_info["id"] and i.get("cover")), None)
        if not it or not it["cover"].lower().endswith((".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")):
            raise web.HTTPNotFound()
        return web.FileResponse(it["cover"])

    async def r_rec(self, r):
        if not self.recpath or r.query.get("k") != self.token:
            raise web.HTTPNotFound()
        return web.FileResponse(self.recpath)

    async def r_recs(self, r):
        fs = [e for e in os.scandir(REC) if e.is_file() and e.name.lower().endswith((".m4a", ".wav"))]
        return web.json_response([dict(f=e.name, t=e.stat().st_mtime, b=e.stat().st_size) for e in sorted(fs, key=lambda e: -e.stat().st_mtime)])

    async def r_recf(self, r):
        if r.query.get("f") not in os.listdir(REC):
            raise web.HTTPNotFound()
        return web.FileResponse(os.path.join(REC, r.query["f"]))

    async def r_rank(self, r):
        return web.json_response(self.st.ranking())

    async def r_stats(self, r):
        return web.json_response(self.st.stats(r.query["p"]))

    async def r_index(self, r):
        if MOVIL and r.query.get("k") != self.token:      # en el celular otras apps también ven este puerto
            raise web.HTTPForbidden()
        t = open(os.path.join(HERE, "web", "index.html"), encoding="utf8").read().replace("%TOKEN%", self.token).replace("%CLASE%", "movil " if MOVIL else "")
        return web.Response(text=t, content_type="text/html", headers={"Cache-Control": "no-store"})

    @web.middleware
    async def guard(self, r, handler):
        # solo esta PC y solo nuestra página: evita que otra web abierta maneje el micrófono
        if r.host.split(":")[0] not in ("127.0.0.1", "localhost"):
            raise web.HTTPForbidden()
        o = r.headers.get("Origin")
        if o and o not in (f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}"):
            raise web.HTTPForbidden()
        if r.path.startswith(("/ws", "/api")) and r.query.get("k") != self.token:
            raise web.HTTPForbidden()
        x = await handler(r)
        if r.path.startswith("/web/"):
            x.headers["Cache-Control"] = "no-cache"
        return x

    async def boot(self, port=0):
        self.loop = asyncio.get_running_loop()
        self.http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20))
        a = web.Application(middlewares=[self.guard])
        a.add_routes([web.get("/", self.r_index), web.get("/ws", self.r_ws), web.get("/api/search", self.r_search),
                      web.get("/api/resolve", self.r_resolve), web.get("/api/suggest", self.r_suggest), web.get("/api/rank", self.r_rank),
                      web.get("/api/recs", self.r_recs), web.get("/api/rec", self.r_recf),
                      web.get("/api/stats", self.r_stats), web.get("/video/{id}", self.r_video), web.get("/cover/{id}", self.r_cover),
                      web.get("/grabacion", self.r_rec), web.static("/web", os.path.join(HERE, "web"))])
        rn = web.AppRunner(a, access_log=None)
        await rn.setup()
        site = web.TCPSite(rn, "127.0.0.1", port)
        await site.start()
        self.port = site._server.sockets[0].getsockname()[1]
        self.start_engine()

        async def bg():
            try:
                await self.ix.load(self.http)
                self.cast(dict(ev="settings", s=self.pub()))
                await self.usdb()
            except Exception:
                traceback.print_exc()
        self.bg = asyncio.ensure_future(bg())
        self.ver = asyncio.ensure_future(self.version())

        def warm():                      # deja listo lo pesado para que la primera canción arranque rápido
            import yt_dlp  # noqa: F401
            from yt_dlp.extractor import youtube  # noqa: F401
            m = an.melody(np.random.default_rng(0).standard_normal((32000, 2)).astype(np.float32) * .1)
            cancion.song_key(m)
            if MOVIL:
                print(f"precarga lista en {time.time() - self.t0:.1f} s; JavaScript: {yt.js()}", flush=True)
            try:
                actualizar.buscar()
            except Exception as e:
                print("sin actualizar yt-dlp:", repr(e), flush=True)
        self.loop.run_in_executor(self.pool, warm)
        return self.port

    # ---- versión nueva de la app ----------------------------------------------
    def estado(self):
        return self.nueva and dict(ev="nueva", v=self.nueva["v"], lista=bool(self.lista), sola=self.st.s["auto"])

    async def version(self):
        """¿Salió una versión nueva? Se baja sola y se instala al cerrar (en Android, cuando el sistema deje)."""
        if not EMPAQUETADO and not MOVIL:
            return
        await asyncio.to_thread(actualizar.limpiar)
        while True:
            try:
                r = await asyncio.to_thread(actualizar.version_nueva)
                if r and r != self.nueva:
                    self.nueva, self.lista = r, None
                    self.cast(self.estado())
                if r and r["url"] and not self.lista and self.st.s["auto"] and not (MOVIL and movil.datos_moviles()):
                    await self.bajar_app()
            except Exception as e:
                print("sin revisar versión:", repr(e), flush=True)
            await asyncio.sleep(6 * 3600)

    async def bajar_app(self, avisar=False):
        if not self.bajando or self.bajando.done():
            self.pct = -1

            def avance(p):
                if avisar and p // 5 != self.pct // 5:
                    self.loop.call_soon_threadsafe(self.cast, dict(ev="toast", msg=f"Bajando la versión {r['v']}: {p} %"))
                self.pct = p
            r = self.nueva
            self.bajando = asyncio.ensure_future(asyncio.to_thread(actualizar.bajar, r, avance))
        self.lista = await asyncio.shield(self.bajando)
        print("actualización lista:", self.nueva["v"], flush=True)
        self.cast(self.estado())

    async def actualizar_ya(self):
        """La persona tocó el botón: instala ahora mismo."""
        try:
            if not self.nueva["url"] or not MOVIL and not self.salir:
                u = actualizar.REPO + ("latest/download/Karaoke-Fstars.apk" if MOVIL else "latest")
                return movil.abrir(u) if MOVIL else webbrowser.open(u)
            if not self.lista:
                self.cast(dict(ev="toast", msg=f"Bajando la versión {self.nueva['v']}…"))
                await self.bajar_app(True)
            if MOVIL:
                await asyncio.to_thread(movil.instalar, self.lista, False)
            else:
                self.reabrir = True
                self.salir()
        except Exception as e:
            traceback.print_exc()
            self.cast(dict(ev="toast", bad=True, msg=friendly(e)))

    def actualizar_callada(self):
        """Android, con la app fuera de la pantalla y sin nadie cantando."""
        if self.fondo and self.lista and self.st.s["auto"] and not self.song and not self.entrando and movil.callada():
            self.loop.run_in_executor(self.pool, movil.instalar, self.lista, True)

    def al_cerrar(self):
        """Último paso antes de salir, en Windows."""
        if self.lista and (self.reabrir or self.st.s["auto"]) and EMPAQUETADO:
            try:
                print("instalando", self.nueva["v"], actualizar.instalar(self.nueva, self.lista, self.reabrir), flush=True)
            except Exception:
                traceback.print_exc()

    def close(self):
        self.eng("quit")
        if MOVIL:
            return
        self.proc.join(2)
        if self.proc.is_alive():
            self.proc.terminate()


def papelera(f):
    """Borra mandando a la papelera de Windows, así se puede recuperar."""
    import ctypes
    from ctypes import wintypes as w

    class Op(ctypes.Structure):
        _fields_ = [("hwnd", w.HWND), ("func", w.UINT), ("de", w.LPCWSTR), ("a", w.LPCWSTR), ("flags", ctypes.c_ushort),
                    ("anulada", w.BOOL), ("mapa", ctypes.c_void_p), ("titulo", w.LPCWSTR)]
    o = Op(func=3, de=f + "\0", flags=0x40 | 0x10 | 0x400 | 0x4)
    if ctypes.windll.shell32.SHFileOperationW(ctypes.byref(o)):
        raise RuntimeError("No pude borrar la grabación. Fijate que no esté abierta en otro programa.")


def friendly(e):
    t = re.sub(r"\x1b\[[\d;]*m", "", str(e))
    if isinstance(e, cuenta.Pide) and e.vencida:
        return cuenta.VENCIDA + " o no alcanza para este video."
    for k, v in (("confirm your age", "Ese video pide una cuenta de YouTube con la edad confirmada."),
                 ("Sign in to confirm", "YouTube pide iniciar sesión."),
                 ("not available in your country", "Ese video no está disponible en tu país. Probá con otro."),
                 ("Private video", "Ese video es privado."), ("Video unavailable", "Ese video ya no está disponible."),
                 ("getaddrinfo", "No hay conexión a internet."), ("HTTP Error 403", "YouTube rechazó la descarga. Probá de nuevo. Si sigue, cerrá y volvé a abrir la app: se actualiza sola.")):
        if k in t:
            return v
    return t[:220] or type(e).__name__
