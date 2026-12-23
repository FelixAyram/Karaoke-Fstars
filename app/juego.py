"""Puntaje en vivo. 10.000 puntos: 9.000 por notas y 1.000 por versos completos."""

TOPE, FINA, CLARA = 1.5, 1.0, .35      # tolerancia máxima con notas medidas, sobre la melodía fina, y claridad mínima
LEVELS = {                       # tolerancia (semitonos), parte de la nota que hay que cubrir
    "facil": (2.0, .55), "normal": (1.25, .7), "dificil": (.7, .85)}
WORDS = [(.95, "¡PERFECTO!"), (.8, "¡Genial!"), (.6, "¡Muy bien!"), (.4, "Bien"), (.2, "Casi…"), (0, "Uh…")]


class Player:
    def __init__(self, i, lines, level, auto):
        self.i = i
        tol, self.need = LEVELS.get(level, LEVELS["normal"])
        self.tol = min(tol, TOPE) if auto else tol
        self.tf = min(self.tol, FINA)
        self.lines = [l for l in lines if l["who"] in (0, i + 1)]
        self.notes = []
        for li, l in enumerate(self.lines):
            for n in l["notes"]:
                if n["t"] == "f":
                    continue
                w = 2.0 if n["t"] in ("g", "rg") else 1.0
                self.notes.append([n["s"], n["e"], n.get("p") if n["t"] in ("n", "g") else None, w, li, 0.0, n.get("a"), n.get("f")])
        self.total = sum((n[1] - n[0]) * n[3] for n in self.notes) or 1.0
        self.lt = [0.0] * len(self.lines)
        self.lg = [0.0] * len(self.lines)
        for n in self.notes:
            self.lt[n[4]] += (n[1] - n[0]) * n[3]
        self.nl = sum(1 for t in self.lt if t > 0) or 1
        self.k = self.li = 0
        self.last = None
        self.pts = self.bonus = 0.0
        self.combo = self.best = self.gold = self.perfect = 0
        self.near = self.voiced = self.tot = 0.0
        self.lo, self.hi, self.cents = 999.0, 0.0, []
        self.held = self.hm = 0.0
        self.lh = (-9.0, None, 0.0)                         # último acierto: tiempo, nota, altura

    def score(self):
        return int(round(min(9000, self.pts) + self.bonus))

    def feed(self, t, midi, clar, db, active):
        """Una medición de la voz. Devuelve (nota dibujada, acierto) para la interfaz."""
        dt = 0.0107 if self.last is None else max(0.0, min(.05, t - self.last))
        self.last = t
        ns = self.notes
        while self.k < len(ns) and ns[self.k][1] <= t:
            self.k += 1
        n = ns[self.k] if self.k < len(ns) and ns[self.k][0] <= t else None
        sung = active and midi > 0
        if sung:
            # rango de voz: solo notas sostenidas, no saltos sueltos del detector
            self.held = self.held + dt if abs(midi - self.hm) < 1 else 0.0
            self.hm += .3 * (midi - self.hm) if self.held else midi - self.hm
            if self.held > .3 and clar > .6:
                self.lo, self.hi = min(self.lo, self.hm), max(self.hi, self.hm)
        if n is None:
            return (midi if sung else 0, 0)
        self.tot += dt
        hit, show = 0, midi if sung else 0
        if n[2] is None:
            hit = 1 if active else 0
        elif sung:
            d = (midi - n[2] + 6) % 12 - 6
            show = n[2] + d
            if abs(d) <= self.tol:
                hit = 1
            elif n[6] is not None:
                d2 = (midi - n[6] + 6) % 12 - 6
                if abs(d2) <= self.tol:
                    hit, show = 1, n[2] + max(-.6, min(.6, d2))
            c = abs(d)
            if n[7]:                                        # la melodía fina también vale (±120 ms)
                df = min([abs((midi - q[2] + 6) % 12 - 6) for q in n[7] if q[0] - .12 <= t <= q[1] + .12] or [9.0])
                c = min(c, df)
                if not hit and df <= self.tf:
                    hit, show = 1, n[2] + max(-.6, min(.6, d))
            if hit:
                self.lh = (t, self.k, show)
                self.cents.append(c * 100 if c <= self.tol else 60)
        elif active and self.lh[1] == self.k and t - self.lh[0] < .14:
            hit, show = 1, self.lh[2]                       # consonante en medio de la nota: no la corta
        if sung or hit:
            self.voiced += dt
        if hit:
            self.near += dt
            dur = n[1] - n[0]
            g = min(dt / self.need, dur - n[5])
            if g > 0:
                n[5] += g
                self.pts += 9000 * g * n[3] / self.total
                self.lg[n[4]] += g * n[3]
                if n[3] > 1 and n[5] >= dur * .98 > n[5] - g:           # recién completada
                    self.gold += 1
        return (show, hit)

    def lines_done(self, t):
        """Versos que terminaron desde la última vez, con su calificación."""
        ev = []
        while self.li < len(self.lines) and self.lines[self.li]["e"] + .12 < t:
            tt = self.lt[self.li]
            if tt > 0:
                r = self.lg[self.li] / tt
                self.bonus += 1000 / self.nl * max(0.0, min(1.0, (r - .2) / .7))
                self.combo = self.combo + 1 if r >= .6 else 0
                self.best = max(self.best, self.combo)
                if r >= .95:
                    self.perfect += 1
                ev.append(dict(pl=self.i, r=round(r, 2), w=next(w for k, w in WORDS if r >= k), combo=self.combo))
            self.li += 1
        return ev

    def result(self):
        c = sorted(self.cents)
        s = self.score()
        return dict(score=s, acc=round(100 * self.near / self.tot) if self.tot else 0, combo=self.best, gold=self.gold,
                    golds=sum(1 for n in self.notes if n[3] > 1), perfect=self.perfect, lines=self.nl,
                    sang=round(100 * min(1, self.voiced / self.tot)) if self.tot else 0,
                    cents=round(c[len(c) // 2]) if c else None,
                    lo=round(self.lo, 1) if self.hi else None, hi=round(self.hi, 1) if self.hi else None,
                    stars=min(5, sum(s >= k for k in (1500, 3500, 5500, 7000, 8500))),
                    rank=next(n for k, n in [(9000, "Leyenda"), (8000, "Superestrella"), (6500, "Estrella"), (5000, "Cantante de gira"),
                                             (3500, "Voz del barrio"), (1500, "Cantante de ducha"), (0, "Calentando la garganta")] if s >= k))

    def reset(self, t=0.0):
        self.__init_state(t)

    def __init_state(self, t):
        self.lh = (-9.0, None, 0.0)
        for n in self.notes:
            n[5] = 0.0
        self.lg = [0.0] * len(self.lines)
        self.k = 0
        self.li = next((i for i, l in enumerate(self.lines) if l["e"] > t), len(self.lines))
        self.last = None
        self.pts = self.bonus = 0.0
        self.combo = self.best = self.gold = self.perfect = 0
        self.near = self.voiced = self.tot = 0.0
        self.cents = []


class Game:
    def __init__(self, lines, players, level, auto, gates, bleed=True):
        self.p = [Player(i, lines, level, auto) if on else None for i, on in enumerate(players)]
        self.gate = gates
        self.bleed = bleed
        self.db = [-120.0, -120.0]
        self.midi = [0.0, 0.0]
        self.floor = [-60.0, -60.0]          # ruido de la habitación, medido en vivo

    def frame(self, f):
        i, t, midi, clar, db = f[:5]
        self.db[i], self.midi[i] = db, midi
        p = self.p[i]
        if p is None:
            return None
        fl = self.floor[i]
        self.floor[i] = max(-85.0, fl + (.12 * (db - fl) if db < fl else .004))
        act = db > max(self.gate[i], self.floor[i] + 9) and (clar > CLARA or db > self.floor[i] + 20)
        if len(f) > 5 and db < f[5] - 9:         # es la música que vuelve, no una voz
            act = False
        if clar < CLARA:
            midi = 0.0
        o = 1 - i
        # si el otro canta mucho más fuerte, lo que entra acá es su voz filtrándose
        if act and self.bleed and self.p[o] is not None and self.db[o] - db > 14:
            act = False
        show, hit = p.feed(t, midi, clar, db, act)
        return [i, round(t, 3), round(show, 2), hit]
