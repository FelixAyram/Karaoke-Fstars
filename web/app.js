"use strict";
if (!Element.prototype.replaceChildren) Element.prototype.replaceChildren = function (...n) { this.textContent = ""; this.append(...n) };   // visor web de Android 11 sin actualizar
const MOV = document.body.classList.contains("movil"), vista = v => document.body.className = (MOV ? "movil " : "") + v;
const K = document.body.dataset.k, $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const h = (t, a = {}, ...c) => { const e = document.createElement(t); for (const k in a) { const v = a[k]; if (v == null || v === false) continue; if (k.startsWith("on")) e[k] = v; else if (k === "c") e.className = v; else if (k === "style") e.style.cssText = v; else if (k in e && k !== "list") e[k] = v; else e.setAttribute(k, v) } e.append(...c.flat(9).filter(x => x != null && x !== false)); return e };
const api = (p, q = {}) => fetch(`/api/${p}?` + new URLSearchParams({ ...q, k: K })).then(async r => { if (!r.ok) throw Error(await r.text()); return r.json() });
const mmss = s => `${s / 60 | 0}:${String(s % 60 | 0).padStart(2, "0")}`, clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const NOTES = ["Do", "Do♯", "Re", "Re♯", "Mi", "Fa", "Fa♯", "Sol", "Sol♯", "La", "La♯", "Si"], nn = m => NOTES[((Math.round(m) % 12) + 12) % 12];
let S = null, dev = null, recent = [], ws, song = null, lv = [[0, -120, 0, 0], [0, -120, 0, 0]], lat = [null, null], queue = [], cur = null, view = "home", last = null;
const send = m => ws && ws.readyState === 1 && ws.send(JSON.stringify(m));
let tt; const toast = (m, bad) => { const t = $("#toast"); t.textContent = m; t.className = "on" + (bad ? " bad" : ""); clearTimeout(tt); tt = setTimeout(() => t.className = "", bad ? 7000 : 3000) };
const prof = i => S.profiles.find(p => p.id === S.players[i]) || { name: "Invitado", color: S.colors[i], icon: "🎤" };
const col = i => { const c = prof(i).color; return i && S.mics[0].on && c === prof(0).color ? S.colors.find(x => x !== c) : c };
const set = o => { Object.assign(S, o); clearTimeout(set.t); set.p = { ...set.p, ...o }; set.t = setTimeout(() => { send({ c: "set", s: set.p }); set.p = {} }, 60) };
const level = xp => { let l = 1, n = 400; while (xp >= n) { xp -= n; l++; n = 400 + l * 120 } return [l, xp / n] };

function connect() {
  ws = new WebSocket(`ws://${location.host}/ws?k=${K}`);
  ws.onmessage = e => { const m = JSON.parse(e.data); (H[m.ev] || (() => { }))(m) };
  ws.onclose = () => { toast("Se cortó la conexión con el motor. Reintentando…", 1); setTimeout(connect, 1500) };
}
const H = {
  hello(m) { S = m.s; dev = m.devices && { ...m.devices, ...m.devices.devices }; recent = m.recent; dock(); if (m.nueva) H.nueva(m.nueva); if (view === "home") home(); if (S.first) welcome() },
  nueva(m) { const b = $("#nueva"); b.hidden = false; b.textContent = `Actualizar a la ${m.v}`; b.onclick = () => send({ c: "nueva" });
    if (!m.lista || H.nueva.v === m.v || view !== "home") return; H.nueva.v = m.v;
    if (!MOV) return m.sola && toast(`La versión ${m.v} ya se bajó: se instala sola cuando cierres el karaoke.`);
    if ($("#cal") || !$("#prep").hidden) return; modal("Hay una versión nueva", h("p", {}, `La ${m.v} ya está lista. Android te va a pedir que confirmes. Tus perfiles, puntajes y grabaciones se conservan.`), h("div", { c: "line" }, h("button", { c: "go", onclick: () => { $("#cal").remove(); send({ c: "nueva" }) } }, "Actualizar ahora"), h("button", { onclick: () => $("#cal").remove() }, "Después"))) },
  settings(m) { const y = S && S.yt; S = m.s; dock(); const e = document.activeElement; if ($("#perfiles").classList.contains("on") && !(e.tagName === "INPUT" && e.closest("#perfiles"))) { clearTimeout(perfiles.t); perfiles.t = setTimeout(perfiles, Math.max(0, (perfiles.quieto || 0) - Date.now())) } if (y !== S.yt && stab === "yt" && $("#ajustes").classList.contains("on")) settings() },
  cuenta(m) { toast(m.msg, !m.ok); const v = entrar.v; entrar.v = null; if (m.ok && v && view === "home" && $("#prep").hidden) start(v) },
  devices(m) { dev = { ...m, ...m.devices }; (m.msgs || []).forEach(x => toast(x, 1)); dock(); if ($("#ajustes").classList.contains("on")) settings() },
  toast(m) { toast(m.msg, m.bad) },
  prep(m) { if ($("#prep").hidden) return; let li = $(`#prep li[data-k=${m.k}]`); if (!li) $("#prep ul").append(li = h("li", { "data-k": m.k })); li.textContent = m.txt; li.className = m.bad ? "ok bad" : m.done ? "ok" : "" },
  song(m) { if (cur && cur.id !== m.song.id) { cur = last = { ...cur, id: m.song.id, thumb: m.song.thumb }; $("#prep img").src = m.song.thumb || "" } $("#prep h2").textContent = m.song.title; $("#prep p").textContent = m.song.artist },
  fail(m) { const v = last; $("#prep").hidden = true; if (view === "sing") quit(); m.cuenta ? pideCuenta(m.cuenta, v) : toast(m.msg, 1) },
  video(m) { if (cur && m.id === cur.id) loadVideo(m.url) },
  ready(m) { if (!cur || cur.id !== m.song.id) return; const fresh = !song || song.id !== m.song.id || !$("#prep").hidden; song = { ...m, ...m.song }; layout(); if (fresh) begin(); else mix() },
  t: tick, result, cal(m) { calRes(m) }
};

/* ---------- inicio ---------- */
$("#tabs").onclick = e => { const t = e.target.dataset.t; if (!t) return; $$("#tabs button").forEach(b => b.classList.toggle("on", b === e.target)); $$(".tab").forEach(s => s.classList.toggle("on", s.id === t)); if (t !== "grabaciones") callar(); ({ buscar: home, ranking, grabaciones, perfiles, ajustes: settings })[t]() };
const card = v => h("div", { c: "wrap" }, h("button", { c: "card", onclick: () => start(v), onmouseenter: () => { clearTimeout(card.t); card.t = setTimeout(() => send({ c: "prefetch", id: v.id }), 300) } },
  h("div", { c: "im", style: v.thumb ? `background-image:url("${encodeURI(v.thumb)}")` : "" }, v.dur ? h("i", {}, mmss(v.dur)) : null, v.chart ? h("b", { title: "Tiene partitura UltraStar hecha a mano" }, "★ Con partitura") : null),
  h("strong", {}, v.song || v.title), h("span", {}, v.artist || v.channel || "", v.best ? ` · récord ${v.best}` : "")),
  h("div", { c: "acts" }, h("button", { title: "Agregar a la fila", onclick: () => { queue.push(v); drawQueue(); toast("Agregada a la fila") } }, "+ Fila"),
    h("button", { title: "Favorita", onclick: e => { const f = S.favs.some(x => x.id === v.id); set({ favs: f ? S.favs.filter(x => x.id !== v.id) : [v, ...S.favs] }); e.target.textContent = f ? "♡" : "♥" } }, S.favs.some(x => x.id === v.id) ? "♥" : "♡")));
function home() {
  if ($("#q").value && $("#results").dataset.q) return;
  const r = $("#results"); r.dataset.q = ""; r.replaceChildren();
  if (S.favs.length) r.append(h("h3", {}, "Favoritas"), h("div", { c: "grid" }, S.favs.map(card)));
  if (recent.length) r.append(h("h3", {}, "Cantadas hace poco"), h("div", { c: "grid" }, recent.map(x => card({ ...x, song: x.title }))));
  if (!recent.length && !S.favs.length) r.append(h("p", { c: "load" }, "Buscá un tema y " + (MOV ? "tocalo" : "hacé clic") + ": en unos segundos está sonando con la letra."), h("div", { c: "chips" }, ["Soda Stereo De Música Ligera", "Queen Bohemian Rhapsody", "Mon Laferte Tu Falta de Querer", "Andrés Calamaro Flaca", "Lady Gaga Shallow"].map(q => h("button", { onclick: () => { $("#q").value = q; search() } }, q))));
}
function drawQueue() { const q = $("#queue"); q.hidden = !queue.length; q.replaceChildren(h("button", { c: "go", onclick: next }, `Cantar la fila (${queue.length})`), ...queue.map((v, i) => h("span", {}, v.song || v.title, h("button", { title: "Quitar", onclick: () => { queue.splice(i, 1); drawQueue() } }, "×")))) }
const next = () => { const v = queue.shift(); drawQueue(); v && start(v) };
let sq = 0;
async function search() {
  const q = $("#q").value.trim(); if (!q) { $("#results").dataset.q = ""; return home() } $("#sug").hidden = true; clearTimeout(sugT); const n = ++sq, r = $("#results"); r.dataset.q = q; r.replaceChildren(h("p", { c: "load" }, "Buscando…"));
  try {
    const d = await api("search", { q }); if (n !== sq) return; r.replaceChildren();
    if (d.charts.length) r.append(h("h3", {}, "Con partitura UltraStar", h("small", {}, "notas hechas a mano: el puntaje más preciso")), h("div", { c: "rows" }, d.charts.map(c => h("button", { onclick: () => startChart(c) }, h("b", {}, c.title), h("span", {}, c.artist), h("em", {}, c.src === "local" ? "Tu carpeta" : "★ Cantar")))));
    if (!d.videos.length) r.append(h("h3", {}, "YouTube"), h("p", { c: "load" }, "Sin resultados. Probá con «artista + tema».")); else masVideos(n, q, r, d);
    if (d.videos[0]) send({ c: "prefetch", id: d.videos[0].id });
  } catch (e) { if (n === sq) r.replaceChildren(h("p", { c: "load" }, "No pude buscar. Revisá la conexión y probá otra vez.")) }
}
/* al llegar abajo trae la página siguiente; con la pantalla sin llenar sigue solo */
const verFin = new IntersectionObserver(l => l.some(x => x.isIntersecting) && masVideos.sigue && masVideos.sigue(), { root: $("#home"), rootMargin: "0px 0px 700px" });
function masVideos(n, q, r, d) {
  const g = h("div", { c: "grid" }, d.videos.map(card)), fin = h("div", { c: "load fin" }), ya = new Set(d.videos.map(v => v.id)); let p = 0, yendo = false;
  verFin.disconnect(); r.append(h("h3", {}, "YouTube"), g, fin); if (!d.mas) return;
  const sigue = masVideos.sigue = async () => {
    if (yendo || n !== sq || !fin.isConnected) return; yendo = true; fin.textContent = "Cargando más…";
    try { const x = await api("search", { q, p: p + 1 }); if (n !== sq) return; p++; g.append(...x.videos.filter(v => !ya.has(v.id) && ya.add(v.id)).map(card)); fin.textContent = x.mas ? "" : "No hay más resultados."; verFin.unobserve(fin); if (x.mas) verFin.observe(fin) }
    catch (e) { verFin.unobserve(fin); fin.replaceChildren("No pude traer más. ", h("button", { onclick: sigue }, "Reintentar")) }
    yendo = false;
  };
  verFin.observe(fin);
}
async function startChart(c) { if (c.id) return start({ id: c.id, title: c.title, song: c.title, artist: c.artist, thumb: c.cover }); let v = c.video ? { id: c.video, thumb: `https://i.ytimg.com/vi/${c.video}/mqdefault.jpg` } : null; try { if (!v) { toast("Buscando el video para esa partitura…"); v = await api("resolve", { a: c.artist, t: c.title }) } start({ ...v, song: c.title, title: c.title, artist: c.artist, chart: c.path }, c) } catch (e) { toast(e.message, 1) } }
$("#sf").onsubmit = e => { e.preventDefault(); search() };
let sugT; $("#q").oninput = () => { clearTimeout(sugT); const q = $("#q").value.trim(); if (q.length < 2) return $("#sug").hidden = true; sugT = setTimeout(async () => { const l = await api("suggest", { q }).catch(() => []); if ($("#q").value.trim() !== q) return; $("#sug").replaceChildren(...l.map(x => h("button", { type: "button", onmousedown: e => { e.preventDefault(); $("#q").value = x; search() } }, x))); $("#sug").hidden = !l.length }, 160) };
$("#q").onblur = () => $("#sug").hidden = true;
$("#q").onkeydown = e => { if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return; const b = $$("#sug button"); if (!b.length) return; e.preventDefault(); let i = b.findIndex(x => x.className) + (e.key === "ArrowDown" ? 1 : -1); i = (i + b.length) % b.length; b.forEach((x, j) => x.className = i === j ? "sel" : ""); $("#q").value = b[i].textContent };

/* ---------- micrófonos abajo ---------- */
function dock() {
  if (!S) return;
  $("#dock").replaceChildren(...(MOV ? [0] : [0, 1]).map(i => { const p = prof(i), on = S.mics[i].on; return h("div", { c: "mic" + (on ? "" : " off"), style: `--c:${col(i)}`, "data-i": i },
    h("button", { c: "ic", title: "Elegir quién canta", "aria-label": `Elegir quién canta: ${p.name}`, onclick: () => quien(i) }, p.icon),
    h("div", { c: "inf" }, h("b", {}, p.name), h("div", { c: "vu" }, h("i")), h("small", {}, on ? (dev && dev.used && dev.used[i] && (MOV ? `Suena por: ${dev.suena || "–"}` : dev.used[i])) || "Sin micrófono" : "Micrófono apagado")),
    MOV ? h("button", { onclick: () => calib(0) }, "Calibrar") : h("input", { type: "checkbox", c: "sw", checked: on, title: on ? "Apagar micrófono" : "Encender micrófono", onchange: e => { const m = S.mics.map(x => ({ ...x })); m[i].on = e.target.checked; const pl = [...S.players]; if (m[i].on && !pl[i]) pl[i] = (S.profiles.find(x => x.id !== pl[1 - i]) || {}).id; if (m[i].on && !m[i].dev && dev && dev.in.length > 1) { const o = dev.used && dev.used[1 - i]; m[i].dev = (dev.in.find(d => d.name !== o && /WO Mic/i.test(d.name)) || dev.in.find(d => d.name !== o) || dev.in[0]).name } set({ mics: m, players: pl }); dock() } })) }),
    MOV ? "" : h("div", { id: "mode" }, [["auriculares", "Auriculares", "Te escuchás con efectos"], ["parlantes", "Parlantes", "Anti-eco activo, tu voz no sale por los parlantes"]].map(([k, t, d]) => h("button", { c: S.mode === k ? "on" : "", title: d, onclick: () => { set({ mode: k }); dock(); toast(d) } }, t))));
}

/* ---------- ajustes ---------- */
const slider = (t, v, a, b, st, fmt, fn, hint) => { const o = h("output", {}, fmt(v)); return h("label", { c: "sl" }, h("span", {}, t), o, h("input", { type: "range", min: a, max: b, step: st, value: v, oninput: e => { const x = +e.target.value; o.textContent = fmt(x); fn(x) } }), hint ? h("small", {}, hint) : null) };
const pct = x => Math.round(x * 100) + " %", dB = x => (x > 0 ? "+" : "") + x + " dB", sw = (t, v, fn, hint) => h("div", { c: "line" }, h("span", {}, t, hint ? h("p", {}, hint) : null), h("input", { type: "checkbox", c: "sw", checked: v, "aria-label": t, onchange: e => fn(e.target.checked) }));
const pick = (t, v, o, fn) => h("div", { c: "line" }, h("span", {}, t), h("select", { "aria-label": t, onchange: e => fn(e.target.value) }, o.map(([k, x]) => h("option", { value: k, selected: String(k) === String(v) }, x))));
const V = i => ({ ...S.defaults, ...S.voice[i] }), setV = (i, o) => { const v = S.voice.map(x => ({ ...x })); Object.assign(v[i], o); set({ voice: v }) };
const FX = { tune: 0, tune_speed: .5, shift: 0, robot: 0, double: 0, harm: 0, harm_mix: 0, reverb: .22, delay: 0, drive: 0, radio: 0 };
const PRE = { Natural: {}, Seco: { reverb: 0 }, Estudio: { double: .25, reverb: .3 }, "Ayuda suave": { tune: .6, tune_speed: .35 }, "Autotune pop": { tune: 1, tune_speed: .75, double: .2 }, "Autotune extremo": { tune: 1, tune_speed: 1, reverb: .3 }, "Con coro": { harm: 4, harm_mix: .4, double: .4, tune: .7, reverb: .35 }, Estadio: { reverb: .6, delay: .22 }, Catedral: { reverb: .95 }, Robot: { robot: 1, tune_speed: 1, double: .3 }, Ardilla: { shift: 8 }, Monstruo: { shift: -8, drive: .15 }, "Radio vieja": { radio: 1, reverb: 0 }, Rockero: { drive: .35, reverb: .3 } };
const presets = i => h("div", { c: "chips", style: `--c:${col(i)}` }, Object.keys(PRE).map(n => h("button", { c: S.voice[i].preset === n ? "on" : "", onclick: e => { setV(i, { ...FX, ...PRE[n], preset: n }); [...e.target.parentNode.children].forEach(b => b.className = b === e.target ? "on" : ""); const p = e.target.closest("[data-re]"); if (p) setTimeout(p.dataset.re === "s" ? settings : mix, 80) } }, n)));
let stab = "m0";
function settings() {
  const v = $("#ajustes"), tabs = [...MOV ? [["m0", "Micrófono"]] : [["m0", "Micrófono 1"], ["m1", "Micrófono 2"]], ["son", "Sonido y eco"], ["jue", "Juego"], ["fue", "Letras y partituras"], ["yt", "Cuenta de YouTube"]];
  v.replaceChildren(h("div", { c: "sub" }, tabs.map(([k, t]) => h("button", { c: stab === k ? "on" : "", onclick: () => { stab = k; settings() } }, t))), stab[0] === "m" ? micPanel(+stab[1]) : { son: sound, jue: gameP, fue: sources, yt: cuentaP }[stab]());
}
function micPanel(i) {
  const v = V(i), s = (t, k, a, b, st, f, hint) => slider(t, v[k], a, b, st, f, x => setV(i, { [k]: x }), hint), m = S.mics[i], sm = o => { const l = S.mics.map(x => ({ ...x })); Object.assign(l[i], o); set({ mics: l }); dock() };
  return h("div", { c: "cols", style: `--c:${col(i)}`, "data-re": "s" },
    h("div", { c: "panel" }, h("h3", {}, "Entrada"), h("div", { c: "line" }, h("button", { c: "go", onclick: () => { if (!S.mics[i].on) return toast("Primero activá este micrófono.", 1); calib(i) } }, "Calibrar automáticamente"), S.calib && S.calib[i] ? h("small", {}, `Calidad ${S.calib[i].nota}/100`) : null), MOV ? null : [pick("Dispositivo", m.dev || "", [["", "El de Windows por defecto"], ...(dev ? dev.in.map(d => [d.name, d.name]) : [])], x => sm({ dev: x || null })),
      pick("Canal", m.chan, [[0, "Los dos"], [1, "Solo izquierdo"], [2, "Solo derecho"]], x => sm({ chan: +x })), h("p", {}, "Si tu receptor trae dos micrófonos en un solo USB, elegí el mismo dispositivo en los dos jugadores, uno con el izquierdo y otro con el derecho.")],
      h("div", { c: "tuner", "data-i": i }, h("b", {}, "–"), h("div", {}, h("i"))), h("div", { c: "vu", "data-i": i }, h("i")),
      s("Nivel automático", "agc", 0, 1, .05, pct, "Empareja tu volumen: ni grito saturado ni susurro perdido."), s("Ganancia", "gain", -20, 30, 1, dB, "Cantá fuerte: la barra no tiene que ponerse roja."), s("Puerta de ruido", "gate_db", -80, -20, 1, x => x + " dB", "Por debajo de este nivel el micrófono se calla y no puntúa."), s("Reducir ruido de fondo", "denoise", 0, 1, .05, pct, "Ventilador, calle, zumbido.")),
    h("div", { c: "panel" }, h("h3", {}, "Ayuda y efectos"), presets(i), s("Autotune", "tune", 0, 1, .05, pct, "Cuánto te lleva a la nota correcta. No cambia el puntaje: se mide tu voz real."), s("Velocidad del autotune", "tune_speed", 0, 1, .05, x => x > .85 ? "robótica" : x > .55 ? "rápida" : "natural"),
      pick("Corregir hacia", v.tune_mode, [[0, "La nota de la canción"], [1, "Una escala"], [2, "La nota más cercana"]], x => setV(i, { tune_mode: +x })),
      h("div", { c: "line" }, h("span", {}, "Escala"), h("select", { "aria-label": "Tónica", onchange: e => setV(i, { tune_key: +e.target.value }) }, NOTES.map((n, k) => h("option", { value: k, selected: k === v.tune_key }, n))), h("select", { "aria-label": "Tipo de escala", onchange: e => setV(i, { tune_scale: +e.target.value }) }, ["mayor", "menor", "pentatónica"].map((n, k) => h("option", { value: k, selected: k === v.tune_scale }, n)))),
      s("Reverb", "reverb", 0, 1, .02, pct), s("Repetición (delay)", "delay", 0, .8, .02, pct), s("Doblar la voz", "double", 0, 1, .05, pct), s("Volumen del coro", "harm_mix", 0, 1, .05, pct), s("Intervalo del coro", "harm", -12, 12, 1, x => (x > 0 ? "+" : "") + x + " semitonos"), s("Voz más grave / más aguda", "shift", -12, 12, 1, x => (x > 0 ? "+" : "") + x), s("Saturación", "drive", 0, 1, .05, pct)),
    h("div", { c: "panel" }, h("h3", {}, "Tono y volumen"), s("Mi voz en los auriculares", "monitor", 0, 1.5, .05, pct, MOV ? "Solo con auriculares de cable. Por el parlante o Bluetooth queda en cero: haría eco." : "En modo parlantes queda en cero para que no se acople."), s("Posición", "pan", -1, 1, .1, x => x === 0 ? "centro" : x < 0 ? "izquierda" : "derecha"), s("Cortar graves", "hpf", 40, 300, 5, x => x + " Hz"), s("Graves", "eq_low", -12, 12, 1, dB), s("Medios (claridad)", "eq_mid", -12, 12, 1, dB), s("Agudos (aire)", "eq_high", -12, 12, 1, dB), s("Suavizar las eses", "deess", 0, 1, .05, pct), s("Compresor: umbral", "comp_thr", -50, 0, 1, x => x + " dB"), s("Compresor: fuerza", "comp_ratio", 1, 12, .5, x => x + ":1"), s("Compresor: volumen final", "makeup", 0, 18, 1, dB), h("div", { c: "line" }, h("button", { onclick: () => { const l = S.voice.map(x => ({ ...x })); l[i] = {}; set({ voice: l }); setTimeout(settings, 100) } }, "Volver a los valores iniciales"))));
}
const calBtn = i => h("button", { onclick: () => { toast(MOV ? "Vas a escuchar 5 pitidos. Con auriculares, acercá uno al micrófono del celular." : "Vas a escuchar 5 pitidos. Dejá el micrófono cerca del parlante o apoyado en el auricular."); send({ c: "cal", m: i }) } }, MOV ? "Medir el retardo" : `Medir con micrófono ${i + 1}`);
/* prueba guiada: silencio 2,5 s, pitidos 5,6 s, voz 9 s (mismos tiempos que app/calibrar.py) */
const CAL = [[0, 2.5, "Silencio", "No hables: mido el ruido del cuarto."], [2.5, 8.1, "Pitidos", "Van a sonar 5 pitidos: mido el retardo y cuánto se mete el parlante."], [8.1, 17.1, "Tu voz", "Cantá «aaa» de grave a agudo y después algo bien fuerte, como en un estribillo."]];
function calib(i) {
  let el = $("#cal"); if (!el) document.body.append(el = h("div", { id: "cal", role: "dialog", "aria-label": "Calibrar micrófono" })); clearInterval(calib.t);
  const close = () => { clearInterval(calib.t); send({ c: "calx" }); el.remove() }, box = (...c) => { el.style.setProperty("--c", col(i)); el.replaceChildren(h("div", { c: "box" }, ...c)) };
  box(h("h2", {}, MOV ? "Calibrar" : `Calibrar micrófono ${i + 1}`), h("p", {}, `${MOV ? "" : (S.mics[i].dev || "Micrófono por defecto") + ". "}Dura 17 segundos y deja todo configurado: volumen, ruido, eco, retardo y tono.`), h("p", {}, "Ponete como cuando vas a cantar: con los auriculares puestos, " + (MOV ? "o con el celular suelto y el volumen de siempre." : "o con los parlantes al volumen de siempre.")), h("div", { c: "line" }, h("button", { c: "go", onclick: run }, "Empezar"), h("button", { onclick: close }, "Cancelar")));
  function run() {
    send({ c: "cal", m: i, full: true }); const t0 = performance.now(), li = CAL.map(x => h("li", {}, h("b", {}, x[2]), h("span", {}, x[3]), h("div", {}, h("i")))), vu = h("div", { c: "vu", "data-i": i }, h("i"));
    box(h("h2", {}, MOV ? "Calibrando" : `Calibrando micrófono ${i + 1}`), h("ol", {}, li), vu, h("button", { onclick: close }, "Cancelar"));
    calib.t = setInterval(() => { const t = (performance.now() - t0) / 1000; CAL.forEach((x, k) => { li[k].className = t > x[1] ? "ok" : t > x[0] ? "on" : ""; li[k].querySelector("i").style.width = clamp((t - x[0]) / (x[1] - x[0]), 0, 1) * 100 + "%" }); if (t > 26) { clearInterval(calib.t); show({ ok: false, m: i, msg: "El micrófono dejó de responder. Revisá que siga conectado." }) } }, 60);
  }
  const show = calib.show = m => {
    clearInterval(calib.t); const r = m.med, again = h("button", { onclick: run }, "Repetir"), other = S.mics[1 - i].on && !(S.calib || [])[1 - i];
    if (!m.ok) return box(h("h2", {}, "No se pudo calibrar"), h("p", {}, m.msg || (m.avisos || [])[0]), h("div", { c: "line" }, again, h("button", { onclick: close }, "Cerrar")));
    const w = m.nota > 80 ? "Excelente" : m.nota > 62 ? "Buena" : m.nota > 42 ? "Aceptable" : "Floja";
    box(h("h2", {}, `Calidad: ${w} `, h("small", {}, `${m.nota}/100`)), h("dl", {}, ...[["Tu voz sobre el ruido", `${Math.round(r.snr)} dB`], ["Agudos hasta", `${(r.agudos / 1000).toFixed(1)} kHz`], ["Retardo", r.lag != null ? `${Math.round(m.ms)} ms` : "estimado"], ["Escuchás por", m.modo], r.grave ? ["Tu rango en la prueba", `${nn(r.grave)}${Math.floor(r.grave / 12) - 1} a ${nn(r.aguda)}${Math.floor(r.aguda / 12) - 1}`] : null, ["Ganancia", dB(m.p.gain)], ["Limpieza de ruido", pct(m.p.denoise)]].filter(Boolean).flatMap(([a, b]) => [h("dt", {}, a), h("dd", {}, b)])),
      h("ul", {}, m.avisos.map(x => h("li", {}, x))), h("div", { c: "line" }, h("button", { c: "go", onclick: () => { close(); if (other) calib(1 - i); else if ($("#ajustes").classList.contains("on")) settings() } }, other ? `Seguir con el micrófono ${2 - i}` : "Listo"), again));
  };
}
function calRes(m) { if (m.full) { if ($("#cal")) calib.show(m); return } toast(m.ok ? `Listo: ${m.ms.toFixed(0)} ms de ida y vuelta. Quedó guardado.` : m.msg, !m.ok); if (m.ok) { S.rt[m.m] = m.base; if ($("#ajustes").classList.contains("on")) settings() } }
const mixS = (t, k, a, b, st, f, hint) => slider(t, S.mix[k], a, b, st, f, x => set({ mix: { ...S.mix, [k]: x } }), hint);
function sound() {
  const v = V(0);
  return h("div", { c: "cols" }, h("div", { c: "panel" }, h("h3", {}, "Salida"), MOV ? null : [pick("Por dónde suena", S.out || "", [["", "La de Windows por defecto"], ...(dev ? dev.out.map(d => [d.name, d.name]) : [])], x => set({ out: x || null })), h("div", { c: "line" }, h("button", { onclick: () => send({ c: "rescan" }) }, "Volver a buscar dispositivos"))], mixS("Volumen general", "master", 0, 1.2, .02, pct), mixS("Música", "song", 0, 1.2, .02, pct), mixS("Voz original del cantante", "vocal", 0, 1, .02, pct, "En 0 se atenúa todo lo posible. No siempre desaparece del todo."), mixS("Tamaño de la reverb", "rev_size", 0, 1, .05, pct), mixS("Tiempo de la repetición", "del_time", .08, .8, .02, x => Math.round(x * 1000) + " ms")),
    h("div", { c: "panel" }, h("h3", {}, "Eco"), h("p", {}, MOV ? "Sin auriculares, la app resta del micrófono la música que suena, así no suma puntos sola. Con auriculares anda mejor todavía." : "En modo Parlantes la app resta del micrófono la música que está sonando, así no vuelve a entrar ni suma puntos sola."), slider("Fuerza del anti-eco", v.aec_supp, 0, 1, .05, pct, x => { const l = S.voice.map(y => ({ ...y, aec_supp: x })); set({ voice: l }) }, "Más fuerza limpia más, pero puede opacar tu voz."), MOV ? null : [sw("Escuchar mi voz por los parlantes", S.spkvoz, x => set({ spkvoz: x }), "Apagado es más limpio. Encendido depende del anti-eco: calibrá primero."), sw("Ignorar la voz del otro", S.bleed, x => set({ bleed: x }), "Si cantan cerca, tu micrófono no suma con la voz ajena.")]),
    h("div", { c: "panel" }, h("h3", {}, "Retardo"), h("p", {}, "Medilo una vez por cada equipo de audio: alinea tu voz con las notas y mejora el anti-eco. " + (MOV ? "Se guarda aparte para el parlante, el cable y el Bluetooth." : "Con un celular (WO Mic) es imprescindible: por wifi llega más tarde que un micrófono USB.")), h("p", {}, S.mics.map((m, i) => m.on ? `${MOV ? "Ahora" : "Micrófono " + (i + 1)}: ${Math.round(lat[i] || 0) + (S.rt[i] ? " ms medidos" : " ms estimados")}` : "").filter(Boolean).join(" · ") || "Sin micrófono"), h("div", { c: "line" }, S.mics.map((m, i) => m.on ? calBtn(i) : null), S.rt.some(x => x) ? h("button", { onclick: () => { set({ rt: [0, 0] }); settings() } }, "Olvidar") : null), slider("Colchón de audio", S.margin, 64, 2048, 64, x => Math.round(x / 48) + " ms", x => { clearTimeout(sound.t); sound.t = setTimeout(() => set({ margin: x }), 400) }, "Menos = te escuchás más rápido. Si hay cortes o clics, subilo."), MOV ? null : sw("Modo exclusivo", S.exclusive, x => set({ exclusive: x }), "Menor retardo, pero ninguna otra app puede sonar."), (MOV ? [0] : [0, 1]).map(i => slider(MOV ? "Ajuste fino" : `Ajuste fino del micrófono ${i + 1}`, S.offs[i], -200, 200, 5, x => x + " ms", x => { const o = [...S.offs]; o[i] = x; set({ offs: o }) }))));
}
function gameP() { return h("div", { c: "cols" }, h("div", { c: "panel" }, h("h3", {}, "Partida"), pick("Dificultad", S.level, [["facil", "Fácil"], ["normal", "Normal"], ["dificil", "Difícil"]], x => set({ level: x })), MOV ? null : pick("Con dos personas", S.duet, [["duelo", "Duelo: cantan todo los dos"], ["dueto", "Dueto: se reparten los versos"]], x => set({ duet: x })), sw("Saltar partes sin música y avisos", S.skip, x => set({ skip: x }), "Las marca la comunidad de SponsorBlock."), sw("Grabar cada actuación", S.record, x => set({ record: x }), MOV ? "Quedan en la pestaña Grabaciones." : "Se guarda en la carpeta «grabaciones».")), h("div", { c: "panel" }, h("h3", {}, "Video"), pick("Calidad", S.quality, [[360, "360p"], [480, "480p"], [720, "720p"], [1080, "1080p"]], x => set({ quality: +x })), slider("Oscurecer el fondo", S.dim, 0, .95, .05, pct, x => { set({ dim: x }); shade() }), slider("Espacio para canciones guardadas", S.cache_gb, 1, 40, 1, x => x + " GB", x => set({ cache_gb: x }))),
    h("div", { c: "panel" }, h("h3", {}, "Versión"), h("p", {}, `Tenés la ${S.version}.`), S.actualiza ? sw("Actualizar sola", S.auto, x => set({ auto: x }), MOV ? "Baja las versiones nuevas con wifi. Android te puede pedir que confirmes." : "Baja las versiones nuevas y las instala cuando cerrás la app.") : null)) }
function sources() {
  const u = h("input", { type: "text", value: S.usdb_user, placeholder: "Usuario", "aria-label": "Usuario de USDB" }), p = h("input", { type: "password", placeholder: S.usdb_pw ? "Contraseña guardada" : "Contraseña", "aria-label": "Contraseña de USDB" }), f = h("input", { type: "text", placeholder: "Por ejemplo D:\\UltraStar\\songs", "aria-label": "Carpeta", style: "flex:1" });
  return h("div", { c: "cols" }, h("div", { c: "panel" }, h("h3", {}, "Partituras UltraStar"), h("p", {}, `${S.nindex} en repositorios públicos y ${S.nlocal} en tus carpetas. Se buscan solas en cada tema y se alinean con el audio del video.`), MOV ? null : [h("h4", {}, "Tus carpetas"), h("p", {}, "Por ejemplo, donde guarda las canciones USDB Syncer. Si la carpeta trae audio y video propios, se usan esos."), S.folders.map(x => h("div", { c: "line" }, h("span", {}, x), h("button", { onclick: () => { set({ folders: S.folders.filter(y => y !== x) }); settings() } }, "Quitar"))), h("div", { c: "line" }, f, h("button", { onclick: () => { if (f.value.trim()) { set({ folders: [...S.folders, f.value.trim().replace(/^"|"$/g, "")] }); setTimeout(settings, 700) } } }, "Agregar"))]),
    h("div", { c: "panel" }, h("h3", {}, "Cuenta de USDB"), h("p", {}, "usdb.animux.de tiene unas 30.000 partituras, pero exige una cuenta gratuita. Con tu usuario, la app las busca y las baja sola."), h("div", { c: "line" }, u, p, h("button", { c: "go", onclick: () => { send({ c: "usdb", user: u.value.trim(), pw: p.value }); toast("Conectando con USDB…"); setTimeout(settings, 3500) } }, "Conectar")), h("p", {}, S.usdb_state ? `Estado: ${S.usdb_state}` : "Sin conectar."), h("p", {}, MOV ? "La contraseña se guarda cifrada en el celular." : "La contraseña se guarda cifrada con tu usuario de Windows.")),
    h("div", { c: "panel" }, h("h3", {}, "Fuentes de letra"), h("p", {}, "Better Lyrics, YouLy+ y LRC.RED (Apple), QQ Music, YouTube Music, LRCLIB, Unison, NetEase, KuGou y los subtítulos de YouTube, todas a la vez. Gana la que tiene tiempo por palabra y dura lo mismo que el video. Se puede cambiar mientras cantás, en Controles.")));
}
async function ranking() { const r = await api("rank"), v = $("#ranking"), nm = id => S.profiles.find(p => p.id === id); v.replaceChildren(r.length ? h("table", {}, h("tr", {}, ["", "Cantante", "Tema", "Puntos", "Afinación"].map(x => h("th", {}, x))), r.map((x, i) => { const p = nm(x.profile); return h("tr", {}, h("td", {}, i + 1), h("td", { style: `color:${p ? p.color : "inherit"}` }, p ? `${p.icon} ${p.name}` : "Perfil borrado"), h("td", {}, `${x.title} · ${x.artist}`), h("td", {}, h("b", {}, x.score)), h("td", {}, x.acc + " %")) })) : h("p", { c: "load" }, "Todavía no hay puntajes. Cantá algo y aparecés acá.")) }
const callar = () => $$("#grabaciones audio").forEach(a => a.pause());
async function grabaciones() {
  const r = await api("recs"), v = $("#grabaciones"), url = f => `/api/rec?` + new URLSearchParams({ f, k: K });
  if (!r.length) return v.replaceChildren(h("p", { c: "load" }, "Todavía no hay grabaciones. Al terminar una canción, tu actuación queda guardada acá."));
  v.replaceChildren(h("div", { c: "line" }, h("span", { style: "color:var(--dim)" }, `${r.length} ${r.length === 1 ? "grabación" : "grabaciones"} · ${Math.round(r.reduce((a, x) => a + x.b, 0) / 1e6)} MB`), MOV ? null : h("button", { onclick: () => send({ c: "recdir" }) }, "Abrir la carpeta")),
    ...r.map(x => { const m = x.f.replace(/\.\w+$/, "").match(/^(.*?)\s*\d{4}-\d\d-\d\d \d\d\.\d\d$/), au = h("audio", { controls: true, preload: "metadata", src: url(x.f), onplay: () => $$("#grabaciones audio").forEach(a => a !== au && a.pause()) });
      const fila = h("div", { c: "rec" }, h("div", {}, h("b", {}, m ? m[1] : x.f), h("small", {}, new Date(x.t * 1000).toLocaleString("es-AR", { dateStyle: "long", timeStyle: "short" }))), au,
        MOV ? h("button", { onclick: () => send({ c: "recsh", f: x.f }) }, "Compartir") : null, h("button", { c: "quiet", onclick: e => { if (!e.target.dataset.s) { e.target.dataset.s = 1; e.target.textContent = "¿Seguro?"; return } au.pause(); au.removeAttribute("src"); au.load(); setTimeout(() => { send({ c: "recdel", f: x.f }); setTimeout(grabaciones, 500) }, 150) } }, "Borrar")); return fila }));
}
const ICONS = [..."🎤🎧🎸🎷🥁🎹🎻🎺🔥⭐🌙🌈⚡💎👑🚀🦊🐸🦄🐱🐶🐼🐯🐧🦁🐙🦋🌵🌸🍕🍓🍩⚽🎮😎🤠👻🤖👽🥷"];
const primera = t => Intl.Segmenter ? [...new Intl.Segmenter("es").segment(t.trim())].map(x => x.segment)[0] || "" : t.trim().slice(0, 8);      // un emoji puede ser varias letras
const nuevo = () => { const u = S.profiles.map(p => p.color), n = u.length, p = { id: "p" + Date.now(), name: "Cantante " + (n + 1), color: S.colors.find(c => !u.includes(c)) || S.colors[n % S.colors.length], icon: ICONS[n % ICONS.length] }; send({ c: "perfil", ...p }); S.profiles.push({ ...p, xp: 0 }); return p.id };
const num = x => Math.round(x || 0).toLocaleString("es-AR"), nota8 = m => `${nn(m)}${Math.floor(Math.round(m) / 12) - 1}`;
let psel = null, pn = 0;
async function perfiles() {
  const n = ++pn, v = $("#perfiles"); if (!S.profiles.some(p => p.id === psel)) psel = (S.profiles.find(p => p.id === S.players[0]) || S.profiles[0]).id;
  const p = S.profiles.find(x => x.id === psel), s = await api("stats", { p: psel }).catch(() => null); if (n !== pn) return; if (!s) return v.replaceChildren(h("p", { c: "load" }, "No pude leer las estadísticas."));
  const up = o => send({ c: "perfil", id: psel, ...o }), [l, f] = level(p.xp || 0), ir = id => { psel = id; perfiles() }, tile = (t, x) => h("div", {}, h("b", {}, x), h("span", {}, t));
  const lista = (t, l, d) => l.length ? [h("h4", {}, t), l.map(x => h("button", { c: "tema", title: "Cantarla", onclick: () => start({ id: x.song, title: x.title, song: x.title, artist: x.artist, thumb: x.thumb }) }, h("span", {}, h("b", {}, x.title), h("small", {}, x.artist + (d ? " · " + new Date(x.t * 1000).toLocaleDateString("es-AR", { day: "numeric", month: "short" }) : ""))), h("em", {}, num(x.score))))] : null;
  v.replaceChildren(h("div", { c: "cant" }, S.profiles.map(x => h("button", { c: x.id === psel ? "on" : "", style: `--c:${x.color}`, onclick: () => ir(x.id) }, h("i", {}, x.icon), h("span", {}, h("b", {}, x.name), h("small", {}, `Nivel ${level(x.xp || 0)[0]}`)))), h("button", { onclick: () => { psel = nuevo(); perfiles.foco = true; perfiles() } }, h("i", {}, "+"), h("span", {}, h("b", {}, "Nuevo cantante")))),
    h("div", { c: "cols", style: `--c:${p.color}` }, h("div", { c: "panel" }, h("div", { c: "prof" }, h("div", { c: "ic" }, p.icon), h("div", { style: "flex:1;min-width:0" }, h("label", { c: "campo" }, "Nombre", h("input", { type: "text", id: "pnom", value: p.name, maxLength: 24, onfocus: e => e.target.select(), oninput: e => { clearTimeout(up.t); const x = e.target.value; up.t = setTimeout(() => x.trim() && up({ name: x }), 400) }, onkeydown: e => e.key === "Enter" && e.target.blur(), onblur: e => { clearTimeout(up.t); perfiles.quieto = Date.now() + 300; const x = e.target.value; if (!x.trim()) e.target.value = p.name; else if (x !== p.name) up({ name: x }) } })), h("div", { c: "xp", title: `${num(p.xp)} de experiencia` }, h("i", { style: `width:${f * 100}%` })), h("small", {}, `Nivel ${l} · ${num(p.xp)} de experiencia`))),
      h("h4", {}, "Ícono"), h("div", { c: "chips icos" }, ICONS.map(x => h("button", { c: x === p.icon ? "on" : "", "aria-label": "Ícono " + x, onclick: () => up({ icon: x }) }, x)), h("input", { type: "text", placeholder: "Otro", "aria-label": "Otro emoji", title: MOV ? "Escribí un emoji" : "Escribí un emoji (Windows + punto)", value: ICONS.includes(p.icon) ? "" : p.icon, onchange: e => { const x = primera(e.target.value); e.target.blur(); if (x) up({ icon: x }) } })),
      h("h4", {}, "Color"), h("div", { c: "chips" }, S.colors.map((c, k) => h("button", { c: "col" + (c === p.color ? " on" : ""), "aria-label": `Color ${k + 1}`, style: `background:${c}`, onclick: () => up({ color: c }) }))),
      h("div", { c: "line" }, (MOV ? [0] : [0, 1]).map(i => h("button", { c: S.players[i] === p.id ? "on" : "", onclick: () => canta(i, p.id) }, S.players[i] === p.id ? (MOV ? "✓ Canta ahora" : `✓ Micrófono ${i + 1}`) : MOV ? "Que cante" : `Usar en el micrófono ${i + 1}`)),
        S.profiles.length > 1 ? h("button", { c: "quiet", style: "margin-left:auto", onclick: e => { if (!e.target.dataset.s) { e.target.dataset.s = 1; e.target.textContent = "¿Seguro? Tocá otra vez"; return } send({ c: "perfilx", id: p.id }) } }, "Borrar perfil") : null)),
      h("div", { c: "panel" }, h("h3", {}, "Estadísticas"), s.n ? [h("div", { c: "tiles" }, tile("Mejor puntaje", num(s.best)), tile("Promedio", num(s.avg)), tile("Afinación media", Math.round(s.acc) + " %"), tile(s.n === 1 ? "Vez que cantó" : "Veces que cantó", num(s.n)), tile(s.songs === 1 ? "Canción distinta" : "Canciones distintas", num(s.songs)), tile("Temas donde va primero", num(s.records))),
        h("dl", {}, [["Versos perfectos", num(s.perfect)], ["Notas doradas", num(s.gold)], ["Mejor racha", `${s.combo} ${s.combo === 1 ? "verso" : "versos"}`], s.artist ? ["Lo que más canta", s.artist] : null, p.hi ? ["Rango de voz", `${nota8(p.lo)} a ${nota8(p.hi)}`] : null].filter(Boolean).map(([a, b]) => [h("dt", {}, a), h("dd", {}, b)]))] : h("p", {}, `Todavía no hay datos. ${p.name} tiene que cantar una canción hasta el final.`)),
      s.n ? h("div", { c: "panel" }, h("h3", {}, "Canciones"), lista("Lo mejor", s.top), lista("Lo último", s.last.slice(0, 6), 1)) : null));
  if (perfiles.foco) { perfiles.foco = false; const x = $("#pnom"); x && x.focus() }
}
/* pone a cantar un perfil en un micrófono; si estaba en el otro, se cambian */
function canta(i, id) { const pl = [...S.players]; if (id && pl[1 - i] === id) pl[1 - i] = pl[i]; pl[i] = id; set({ players: pl }); dock(); if ($("#perfiles").classList.contains("on")) perfiles() }
function modal(t, ...c) { const v = $("#cal"); if (v) v.remove(); const el = h("div", { id: "cal", role: "dialog", "aria-label": t, onclick: e => e.target === el && el.remove() }, h("div", { c: "box" }, h("h2", {}, t), ...c)); document.body.append(el); return el }
function quien(i) {
  const cerrar = () => $("#cal").remove(), fila = (ic, t, d, on, fn) => h("button", { c: on ? "on" : "", onclick: () => { cerrar(); fn() } }, h("i", {}, ic), h("span", {}, h("b", {}, t), h("small", {}, d)));
  modal(MOV ? "¿Quién canta?" : `¿Quién canta en el micrófono ${i + 1}?`, h("div", { c: "cant alto" }, S.profiles.map(p => { const b = fila(p.icon, p.name, `Nivel ${level(p.xp || 0)[0]}` + (!MOV && S.players[1 - i] === p.id && S.mics[1 - i].on ? ` · ahora en el micrófono ${2 - i}` : ""), S.players[i] === p.id, () => canta(i, p.id)); b.style.setProperty("--c", p.color); return b }),
    fila("👤", "Invitado", "No guarda puntaje", !prof(i).id, () => canta(i, null))),
    h("div", { c: "line" }, h("button", { onclick: () => { cerrar(); psel = nuevo(); perfiles.foco = true; canta(i, psel); $("#tabs [data-t=perfiles]").click() } }, "Nuevo cantante"), h("button", { onclick: () => { cerrar(); psel = prof(i).id || psel; $("#tabs [data-t=perfiles]").click() } }, "Editar perfiles"), h("button", { c: "quiet", onclick: cerrar }, "Cerrar")));
}

/* ---------- cuenta de YouTube ---------- */
function pideCuenta(modo, v) {
  modal(modo > 1 ? "Volvé a iniciar sesión" : "YouTube pide iniciar sesión", h("p", {}, modo > 1 ? "YouTube no aceptó la sesión guardada: puede haber vencido, o ese video pide una cuenta con la edad confirmada." : "A veces YouTube desconfía de una conexión a internet y exige una cuenta para dejar escuchar las canciones. Entrás una sola vez y seguís cantando."),
    h("p", {}, "Se abre la página de Google. La app no ve tu contraseña: guarda solo la sesión, cifrada " + (MOV ? "en este celular." : "en esta PC.")), h("p", {}, "Si podés, usá una cuenta secundaria: YouTube puede limitar las que se usan fuera de su app."),
    h("div", { c: "line" }, h("button", { c: "go", onclick: () => { $("#cal").remove(); entrar(v) } }, "Iniciar sesión"), h("button", { onclick: () => $("#cal").remove() }, "Ahora no")));
}
function entrar(v) { entrar.v = v; toast("Abriendo la página de Google…"); send({ c: "yt" }) }
function cuentaP() {
  return h("div", { c: "cols" }, h("div", { c: "panel" }, h("h3", {}, "Cuenta de YouTube"), h("p", {}, S.yt ? "Hay una sesión iniciada. La app la usa solo cuando YouTube la exige." : S.yt_exige ? "YouTube está pidiendo una cuenta en esta conexión. Iniciá sesión para seguir cantando." : "No hace falta para cantar. Sirve si aparece el aviso «YouTube pide iniciar sesión», o para videos con límite de edad."),
    h("div", { c: "line" }, h("button", { c: S.yt ? "" : "go", onclick: () => entrar() }, S.yt ? "Cambiar de cuenta" : "Iniciar sesión"), S.yt ? h("button", { onclick: () => send({ c: "ytx" }) }, "Cerrar sesión") : null),
    h("p", {}, "Entrás en la página de Google y la app no ve tu contraseña. La sesión queda cifrada " + (MOV ? "en este celular" : "en esta PC") + " y solo se usa con YouTube."), h("p", {}, "Si podés, usá una cuenta secundaria: YouTube puede limitar las que se usan fuera de su app.")));
}
function welcome() {
  S.first = false; set({ first: false }); const el = h("div", { id: "cal" }); document.body.append(el);
  el.append(h("div", { c: "box" }, h("h2", {}, "Antes de cantar"), h("p", {}, "Calibrá el micrófono: en 17 segundos la app mide el ruido, el eco y tu voz, y se configura sola."), h("p", {}, MOV ? "Con auriculares de cable te escuchás con efectos. Sin auriculares también anda: la app saca la música de tu micrófono." : "Si cantan de a dos, encendé el segundo micrófono abajo. Ahí mismo elegís auriculares o parlantes."), h("div", { c: "line" }, h("button", { c: "go", onclick: () => { el.remove(); calib(0) } }, "Calibrar ahora"), h("button", { onclick: () => el.remove() }, "Después"))));
}

/* ---------- cantar ---------- */
const mute = () => $$("#res audio").forEach(a => a.pause());   // corta la grabación que se esté escuchando
function start(v) { mute(); callar(); cur = v; song = null; last = v; $("#res").hidden = true; $("#prep").hidden = false; $("#prep img").src = v.thumb || ""; $("#prep h2").textContent = v.song || v.title; $("#prep p").textContent = v.artist || v.channel || ""; $("#prep ul").replaceChildren(); const V = $("#vid"); V.pause(); V.removeAttribute("src"); V.load(); V.className = ""; $("#bg").style.backgroundImage = v.thumb ? `url("${encodeURI(v.thumb)}")` : ""; send({ c: "start", id: v.id, chart: v.chart && typeof v.chart === "string" ? v.chart : null, artist: v.chart && typeof v.chart === "string" ? v.artist : null, title: v.chart && typeof v.chart === "string" ? v.song : null }) }
$("#prepX").onclick = () => { $("#prep").hidden = true; send({ c: "cancel" }); cur = null; if (view === "sing") quit() };
const shade = () => $("#shade").style.opacity = S.dim;
function loadVideo(u) { const v = $("#vid"); if (v.dataset.u === u && v.src) return; v.dataset.u = u; v.src = u; v.oncanplay = () => { v.oncanplay = null; v.className = "on"; syncV(true) } }
function begin() { $("#prep").hidden = true; view = "sing"; vista("v-sing"); $("#pause").hidden = true; $("#mix").hidden = true; $("#tt b").textContent = `${song.title} · ${song.artist}`; $("#tt span").textContent = song.src; shade(); if (song.video) loadVideo(song.video); reset(); if (!song.lines.length) toast("No encontré letra sincronizada para este video. Probá con otra versión del tema.", 1); send({ c: "play" }); wake(); requestAnimationFrame(draw) }
const reset = () => { trace = [[], []]; sv[0] = { t: 0 }; sv[1] = { t: 0 }; score = [0, 0]; shown = [0, 0]; pop = []; sparks = [] };
function quit() { mute(); view = "home"; vista("v-home"); send({ c: "cancel" }); $("#vid").pause(); $("#res").hidden = true; song = cur = null; api("rank").catch(() => 0); home() }
let P = 0, PT = 0, on = false, trace = [[], []], score = [0, 0], shown = [0, 0], pop = [], sparks = [], sm = 0;
const now = () => on ? P + (performance.now() - PT) / 1000 : P;
const sv = [{ t: 0 }, { t: 0 }];
/* r = [micrófono, tiempo, nota, acierto] -> agrega r[4]: escalón dibujado, r[5]: acierto sin parpadeo */
function soft(r) {
  const s = sv[r[0]], dt = r[1] - s.t; if (dt > .2 || dt < 0) { s.q = []; s.h = s.lv = s.c = 0 } s.q = s.q || []; s.t = r[1]; if (!(r[2] > 0)) { r[4] = r[5] = 0; if ((s.g = (s.g || 0) + 1) > 14) { s.lv = 0; s.q = [] } return } s.g = 0;
  const L = lanes.find(l => l.i === r[0]); if (L) { if (L.k == null || !L.notes[L.k] || L.notes[L.k].s > r[1]) L.k = 0; while (L.k < L.notes.length - 1 && L.notes[L.k].e <= r[1]) L.k++ }
  const n = L && L.notes[L.k], on = n && n.p != null && n.s <= r[1] && n.e >= r[1]; s.h = (s.h || 0) + ((r[3] ? 1 : 0) - (s.h || 0)) * .25;
  s.q.push(r[2]); if (s.q.length > 21) s.q.shift(); const med = [...s.q].sort((a, b) => a - b)[s.q.length >> 1];      // mediana de 0,2 s
  if (on && s.h > .4) { s.lv = n.p; s.c = 0; r[4] = n.p; r[5] = 1; return }                                            // acertada: pinta la nota
  if (!s.lv) s.lv = Math.round(med); else if (Math.abs(med - s.lv) > .9) { if (++s.c > 9) { s.lv = Math.round(med); s.c = 0 } } else s.c = 0;
  r[4] = s.lv; r[5] = 0;
}
function tick(m) {
  const t = performance.now(), e = now(); on = m.on; P = Math.abs(m.p - e) > .08 || !m.on ? m.p : e + (m.p - e) * .08; PT = t; lv = m.lv; lat = m.lat;
  for (const r of m.tr || []) { const a = trace[r[0]]; soft(r); a.push(r); if (a.length > 900) a.splice(0, 300); if (r[3] && Math.random() < .14) sparks.push({ i: r[0], t: r[1], m: r[4] || r[2], b: t, vx: Math.random() * 60 - 90, vy: Math.random() * 90 - 60 }) }
  for (const l of m.ln || []) pop.push({ ...l, b: t }); if (m.sc) score = m.sc;
  if (view === "home") meters();
}
function meters() {
  [0, 1].forEach(i => { const l = lv[i], w = l[0] > .001 ? clamp((20 * Math.log10(l[0]) + 60) / 60, 0, 1) * 100 : 0; for (const e of $$(`.mic[data-i="${i}"] .vu i,.vu[data-i="${i}"] i`)) { e.style.width = (S && S.mics[i].on ? w : 0) + "%"; e.className = l[0] > .97 ? "clip" : "" } const t = $(`.tuner[data-i="${i}"]`); if (t) { t.firstChild.textContent = l[2] ? nn(l[2]) : "–"; t.querySelector("i").style.left = 50 + (l[2] ? (l[2] - Math.round(l[2])) * 100 : 0) + "%" } });
}
function syncV(hard) { const v = $("#vid"); if (!v.src || v.readyState < 2) return; const t = now(); if (!on) { if (!v.paused) v.pause(); if (Math.abs(v.currentTime - t) > .1 && !v.seeking) v.currentTime = t; return } if (v.paused && t < v.duration) v.play().catch(() => { }); const d = t - v.currentTime; if ((hard || Math.abs(d) > .4) && !v.seeking) { v.currentTime = t + .05; v.playbackRate = 1 } else v.playbackRate = Math.abs(d) > .025 ? clamp(1 + d * .6, .9, 1.1) : 1 }
setInterval(() => view === "sing" && syncV(), 250);

const cv = $("#cv"), g = cv.getContext("2d"); let W, HH, D, lanes = [], lyr = [];
function layout() { if (!song) return; const two = S.mics[0].on && S.mics[1].on; lanes = (two ? [0, 1] : S.mics[1].on ? [1] : [0]).map(i => ({ i, lines: song.lines.filter(l => !l.who || l.who === i + 1), lo: 55, hi: 70 })); for (const L of lanes) L.notes = L.lines.flatMap(l => l.notes).filter(n => n.t !== "f"); lyr = song.lines }
const size = () => { D = Math.min(2, devicePixelRatio || 1); const w = innerWidth, x = innerHeight; if (cv.width !== (w * D | 0) || cv.height !== (x * D | 0)) { cv.width = w * D | 0; cv.height = x * D | 0 } W = w; HH = x; g.setTransform(D, 0, 0, D, 0, 0) };
const rr = (x, y, w, q, r) => { g.beginPath(); g.roundRect(x, y, w, q, Math.min(r, w / 2, q / 2)) }, F = (s, w = 700) => `${w} ${s}px "Bahnschrift SemiCondensed",Bahnschrift,"Arial Narrow",sans-serif-condensed,sans-serif`;
const chica = () => W < 760 || HH < 480;
function draw() {
  if (view !== "sing" || !song) return; requestAnimationFrame(draw); size(); g.clearRect(0, 0, W, HH); const t = now(), T = performance.now();
  $("#bar i").style.width = clamp(t / song.dur, 0, 1) * 100 + "%"; const fl = song.lines[0]; $("#skip").hidden = !(on && fl && fl.s - t > 9);
  if (on && S.skip) for (const c of song.cuts || []) if (t > c[0] + .15 && t < c[1] - 1 && !c[3]) { c[3] = 1; if (!song.lines.some(l => l.s < c[1] && l.e > c[0])) { send({ c: "seek", t: c[1] }); toast(c[2] === "music_offtopic" ? "Salteo una parte sin música" : "Salteo un aviso") } }
  const top = chica() ? 56 : 78, bot = HH * .6, each = (bot - top) / lanes.length; lanes.forEach((L, k) => lane(L, top + k * each, each - 16, t, T)); lyrics(t);
}
function lane(L, y, H, t, T) {
  const c = col(L.i), px = W * .24, pps = W / (W < 760 ? 4.2 : 7.5), X = s => px + (s - t) * pps, vis = L.notes.filter(n => n.e > t - 2.2 && n.s < t + 6.2), pit = vis.filter(n => n.p != null);
  if (pit.length) { let a = Math.min(...pit.map(n => n.p)) - 3, b = Math.max(...pit.map(n => n.p)) + 3; if (b - a < 18) { const m = (a + b) / 2; a = m - 9; b = m + 9 } L.lo += (a - L.lo) * .04; L.hi += (b - L.hi) * .04 }
  const pie = H > 150 ? 30 : 0, Y = m => y + H - pie - (m - L.lo) / (L.hi - L.lo) * (H - pie), nh = clamp(H / (L.hi - L.lo) * 1.5, 11, 26);
  g.fillStyle = "#070b0e8c"; rr(-20, y, W + 40, H, 0); g.fill(); g.strokeStyle = "#ffffff12"; g.lineWidth = 1; g.beginPath(); for (let m = Math.ceil(L.lo / 2) * 2; m < L.hi; m += 2) { g.moveTo(0, Y(m)); g.lineTo(W, Y(m)) } g.stroke();
  g.save(); g.beginPath(); g.rect(0, y, W, H); g.clip();
  const base = y + H - 12, words = H > 150, R = nh * .32;
  for (const n of vis) { const x = X(n.s), w = Math.max(5, (n.e - n.s) * pps - 3), gold = n.t === "g" || n.t === "rg", past = n.e < t; if (n.p == null) { g.fillStyle = past ? "#ffffff1c" : "#ffffff33"; rr(x, y + H - 38, w, 9, 4); g.fill(); continue }
    g.fillStyle = gold ? (past ? "#ffd84d55" : "#ffd84dd0") : past ? "#ffffff30" : "#ffffff80"; rr(x, Y(n.p) - nh / 2, w, nh, R); g.fill() }
  if (words) { g.font = F(17, 600); g.textAlign = "left"; let fin = -1e9; for (const n of vis) { const w = (n.x || "").replace(/~/g, "").trim(); if (!w) continue; const x0 = X(n.s), x = Math.max(x0, fin + 6); if (x - x0 > 45) continue; g.fillStyle = n.e < t ? "#ffffff60" : n.s <= t ? c : "#ffffffd0"; g.fillText(w, x, base); fin = x + g.measureText(w).width } }
  /* tu voz: barras rectas; si acertás, rellena la nota */
  const tr = trace[L.i]; let k0 = tr.length; while (k0 > 0 && tr[k0 - 1][1] > t - 2.3) k0--;
  let run = null; const end = () => { if (!run) return; const x0 = X(run.a), w = X(run.b) - x0; if (run.b - run.a > (run.h ? .02 : .09)) { const hh = run.h ? nh * .74 : nh * .34; g.fillStyle = run.h ? c : c + "80"; rr(x0, Y(run.p) - hh / 2, Math.max(4, w), hh, Math.min(hh / 2, R)); g.fill() } run = null };
  for (let k = k0; k < tr.length; k++) { const r = tr[k]; if (r[3] && !(r[2] > 0)) { g.fillStyle = c; g.fillRect(X(r[1]), y + H - 38, 4, 9) } if (!(r[4] > 0)) continue; if (run && (r[1] - run.b > .16 || run.p !== r[4] || run.h !== r[5])) end(); if (!run) run = { a: r[1], b: r[1], p: r[4], h: r[5] }; run.b = r[1] } end();
  g.fillStyle = c; for (const s of sparks) if (s.i === L.i) { const a = (T - s.b) / 650; if (a < 1) { g.globalAlpha = 1 - a; g.beginPath(); g.arc(X(s.t) + s.vx * a, Y(s.m) + s.vy * a + 40 * a * a, 3.2 * (1 - a) + 1, 0, 7); g.fill() } } g.globalAlpha = 1;
  g.restore(); { const a = Math.min(300, W * .34), f = g.createLinearGradient(W - a, 0, W - a * .4, 0); f.addColorStop(0, "#070b0e00"); f.addColorStop(1, "#070b0ed8"); g.fillStyle = f; g.fillRect(W - a, y, a, H) }
  g.fillStyle = "#ffffffcc"; g.fillRect(px - 1, y, 2, H); const q = lv[L.i]; const lr = tr[tr.length - 1]; let mm = lr && t - lr[1] < .35 && lr[4] > 0 ? lr[4] : q[2]; if (q[2] > 0 && mm > 0 && q[1] > V(L.i).gate_db) { while (mm < L.lo) mm += 12; while (mm > L.hi) mm -= 12; g.fillStyle = c; g.beginPath(); g.arc(px, clamp(Y(mm), y + 8, y + H - 8), 9, 0, 7); g.fill(); g.strokeStyle = "#fff"; g.lineWidth = 2.5; g.stroke() }
  shown[L.i] += ((score[L.i] || 0) - shown[L.i]) * .12; g.textAlign = "right"; g.shadowColor = "#000"; g.shadowBlur = 10; const z = chica() ? .64 : 1; g.font = F(50 * z); g.fillStyle = c; g.fillText(Math.round(shown[L.i]).toLocaleString("es-AR"), W - 26 * z, y + 48 * z); g.font = F(19 * Math.max(z, .8), 600); g.fillStyle = "#fff"; g.fillText(prof(L.i).name, W - 26 * z, y + 72 * z);
  const pp = pop.filter(p => p.pl === L.i && T - p.b < 1500).pop(); if (pp) { const a = (T - pp.b) / 1500, e = Math.min(1, a * 9); g.globalAlpha = a > .7 ? (1 - a) / .3 : 1; g.textAlign = "center"; g.font = F((34 + 16 * pp.r * e) * (chica() ? .72 : 1)); g.fillStyle = pp.r > .8 ? "#5be38b" : pp.r > .4 ? c : "#cfd8dd"; g.fillText(pp.w + (pp.combo > 2 ? `  ×${pp.combo}` : ""), W * .5, y + 50 - a * 14); g.globalAlpha = 1 } g.shadowBlur = 0; sparks = sparks.filter(s => T - s.b < 650);
}
let hops = [], fin = 0;
function lyrics(t) {
  let i = lyr.findIndex((l, k) => t < (lyr[k + 1] ? Math.min(l.e + .35, Math.max(l.e, lyr[k + 1].s - .3)) : l.e + .35)); if (i < 0) return; const L = lyr[i], nx = lyr.slice(i + 1, i + 3), y0 = HH * .73, big = Math.min(clamp(W / (W < HH ? 13 : 23), 26, 74), HH * .11), wait = L.s - t; g.fillStyle = "#05080ba6"; g.fillRect(0, HH * .62, W, HH * .33);
  const line = (l, y, s, live) => { const txt = l.notes.map(n => n.x.replace(/^~+\s?$/, m => /\s$/.test(m) ? " " : "").replace(/~/g, "")); g.font = F(s); let w = txt.map(x => g.measureText(x).width), tot = w.reduce((a, b) => a + b, 0), k = Math.min(1, W * .88 / tot); if (k < 1) { g.font = F(s * k); w = w.map(x => x * k); tot *= k } let x = (W - tot) / 2; if (live) { hops = []; let z = x; l.notes.forEach((n, j) => { if (txt[j].trim()) hops.push([n.s, z + g.measureText(txt[j].trimEnd()).width / 2]); z += w[j] }); fin = z } g.textAlign = "left"; g.lineJoin = "round"; const cc = l.who === 1 ? col(0) : l.who === 2 ? col(1) : lanes.length > 1 ? "#ffd84d" : col(lanes[0].i);
    l.notes.forEach((n, j) => { const f = live ? clamp((t - n.s) / Math.max(.05, n.e - n.s), 0, 1) : 0; g.strokeStyle = "#000c"; g.lineWidth = s * k * .12; g.strokeText(txt[j], x, y); g.fillStyle = live ? "#fff" : l.who ? cc + "b0" : "#c4ced4"; if (n.t === "f") g.fillStyle = "#ffffff80"; g.fillText(txt[j], x, y); if (f > 0) { g.save(); g.beginPath(); g.rect(x - 2, y - s * 1.2, (w[j] + (f === 1 ? 3 : 2)) * f, s * 1.7); g.clip(); g.fillStyle = cc; g.fillText(txt[j], x, y); g.restore() } x += w[j] }); return (W - tot) / 2 };
  const x0 = line(L, y0, big, true); nx.forEach((l, k) => l.s - L.e < 12 && line(l, y0 + big * (1.08 + k * .82), big * .56));
  /* guía: una línea se acerca a la primera palabra y la pelota salta de palabra en palabra */
  if (!hops.length) return; const pc = L.who ? col(L.who - 1) : lanes.length > 1 ? "#ffd84d" : col(lanes[0].i), top = y0 - big * .98, rb = clamp(big * .17, 7, 13); let bx, by = top;
  const prev = lyr[i - 1], libre = prev ? L.s - prev.e : 99, run = Math.min(4, libre - .1), arco = .34;
  if (wait > 0) {
    if (libre > 12 && wait > 4) { g.font = F(big * .5); g.textAlign = "center"; g.fillStyle = "#ffffffb0"; g.fillText(Math.ceil(wait) + " s", W / 2, top) }
    if (run > .7) { if (wait > run) return; const f = 1 - Math.max(0, wait - arco) / (run - arco), x1 = x0 - big * .35, xb = x1 * f, yb = y0 - big * .34, h = Math.max(5, big * .13);
      g.fillStyle = "#ffffff30"; rr(0, yb - h / 2, x1, h, h / 2); g.fill(); g.fillStyle = pc; rr(-h, yb - h / 2, xb + h, h, h / 2); g.fill();
      if (wait > arco) { bx = xb; by = yb } else { const u = 1 - wait / arco; bx = x1 + (hops[0][1] - x1) * u; by = yb + (top - yb) * u - big * .75 * Math.sin(Math.PI * u) } }
    else { const u = 1 - clamp(wait / arco, 0, 1); bx = hops[0][1] - big * 1.2 * (1 - u); by = top - big * .75 * Math.sin(Math.PI * u) }
  } else { let j = hops.length - 1; while (j > 0 && hops[j][0] > t) j--; const p = hops[j], q = hops[j + 1]; bx = p[1];
    if (q) { const d = Math.min(arco, q[0] - p[0]), u = clamp(1 - (q[0] - t) / d, 0, 1); bx = p[1] + (q[1] - p[1]) * u; by = top - big * Math.min(.6, .2 + d) * Math.sin(Math.PI * u) } else if (t > L.e) g.globalAlpha = clamp(1 - (t - L.e) / .3, 0, 1) }
  g.fillStyle = pc; g.strokeStyle = "#fff"; g.lineWidth = 2.5; g.beginPath(); g.arc(bx, by, rb, 0, 7); g.fill(); g.stroke(); g.globalAlpha = 1;
}
/* controles */
let it; const wake = () => { $("#sing").classList.remove("idle"); clearTimeout(it); it = setTimeout(() => $("#mix").hidden && $("#pause").hidden && $("#sing").classList.add("idle"), 2500) }; $("#sing").onmousemove = $("#sing").ontouchstart = wake;
const pause = p => { send({ c: p ? "pause" : "play" }); $("#pause").hidden = !p; wake() };
$("#pause").onclick = e => { const a = e.target.dataset.a; if (a === "play") pause(0); if (a === "restart") { reset(); (song.cuts || []).forEach(c => c[3] = 0); send({ c: "restart" }); $("#pause").hidden = true } if (a === "finish") { $("#pause").hidden = true; send({ c: "finish" }) } if (a === "quit") quit() };
$("#bBack").onclick = () => pause(1); $("#bMix").onclick = () => { $("#mix").hidden = !$("#mix").hidden; mix() }; const full = () => window.pywebview ? pywebview.api.full() : document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen(); $("#bFull").onclick = full;
const seek = t => { trace = [[], []]; send({ c: "seek", t }) }; $("#skip").onclick = () => seek(song.lines[0].s - 4); $("#bar").onclick = e => seek(e.clientX / innerWidth * song.dur);
let mt; const nudge = d => { song.ms += d; toast(`Letra y notas ${song.ms > 0 ? "+" : ""}${song.ms} ms`); clearTimeout(mt); mt = setTimeout(() => send({ c: "ms", ms: song.ms }), 250); const o = $("#msv"); if (o) o.textContent = song.ms + " ms" };
function mix() {
  if (!song || $("#mix").hidden) return; const keep = $("#mix").scrollTop;
  $("#mix").replaceChildren(h("h4", {}, "Mezcla"), mixS("Voz original del cantante", "vocal", 0, 1, .02, pct, song.mono ? "Este audio es mono: la voz original no se puede separar." : null), mixS("Música", "song", 0, 1.2, .02, pct),
    ...lanes.map(({ i }) => { const v = V(i); return h("div", { "data-re": "m", style: `--c:${col(i)}` }, h("h4", { style: `color:${col(i)}` }, prof(i).name), slider("Mi voz", v.monitor, 0, 1.5, .05, pct, x => setV(i, { monitor: x }), S.mode === "parlantes" ? (MOV ? "Sin auriculares no se reproduce: haría eco." : "En modo parlantes no se reproduce.") : null), slider("Autotune", v.tune, 0, 1, .05, pct, x => setV(i, { tune: x })), slider("Reverb", v.reverb, 0, 1, .02, pct, x => setV(i, { reverb: x })), presets(i)) }),
    h("h4", {}, "Canción"), h("div", { c: "line" }, h("span", {}, "Tono"), h("button", { onclick: () => send({ c: "key", k: song.key - 1 }) }, "−"), h("b", {}, (song.key > 0 ? "+" : "") + song.key), h("button", { onclick: () => send({ c: "key", k: song.key + 1 }) }, "+")),
    h("div", { c: "line" }, h("span", {}, "Sincronía"), h("button", { title: "Adelantar (←)", onclick: () => nudge(-50) }, "−"), h("b", { id: "msv" }, song.ms + " ms"), h("button", { title: "Atrasar (→)", onclick: () => nudge(50) }, "+")),
    h("h4", {}, "Fuente de letra y notas"), h("select", { style: "width:100%", "aria-label": "Fuente", onchange: e => { reset(); send({ c: "lyric", id: e.target.value }) } }, song.options.map(o => h("option", { value: o.id, selected: o.id === song.sel }, `${o.name} · ${{ notas: "partitura", word: "por palabra", line: "por verso" }[o.sync]}`))),
    slider("Oscurecer el video", S.dim, 0, .95, .05, pct, x => { set({ dim: x }); shade() })); $("#mix").scrollTop = keep; $("#tt span").textContent = song.src;
}
document.onkeydown = e => { if (/INPUT|SELECT/.test(e.target.tagName) && e.target.type !== "range") return; if (e.key === "f" || e.key === "F11") { e.preventDefault(); return full() } if (view !== "sing" || !$("#prep").hidden || !$("#res").hidden) return; if (e.key === " ") { e.preventDefault(); pause($("#pause").hidden) } else if (e.key === "Escape") pause($("#pause").hidden); else if (e.key === "c") $("#bMix").click(); else if (e.target.type !== "range" && e.key === "ArrowLeft") nudge(-50); else if (e.target.type !== "range" && e.key === "ArrowRight") nudge(50) };

/* botón Atrás del celular: true si había algo que cerrar */
window.atras = () => {
  if ($("#cal")) { [...$$("#cal button")].pop().click(); return true }
  if (!$("#prep").hidden) { $("#prepX").click(); return true }
  if (!$("#res").hidden) { quit(); return true }
  if (view === "sing") { if (!$("#mix").hidden) $("#mix").hidden = true; else pause($("#pause").hidden); return true }
  if (!$("#buscar").classList.contains("on")) { $("#tabs button").click(); return true }
  if ($("#results").dataset.q) { $("#q").value = ""; home(); return true }
  return false;
};
window.toast2 = t => toast(t, 1);
window.pausar = () => { callar(); mute(); if (view === "sing" && $("#prep").hidden && $("#res").hidden) pause(1) };

/* ---------- resultados ---------- */
function result(m) {
  S = m.settings; recent = [{ id: m.song.id, title: m.song.title, artist: m.song.artist, thumb: m.song.thumb, best: Math.max(...m.res.map(r => r ? r.score : 0)) }, ...recent.filter(x => x.id !== m.song.id)]; const R = $("#res"), both = m.res.filter(Boolean).length > 1, win = both ? (m.res[0].score === m.res[1].score ? -1 : m.res[0].score > m.res[1].score ? 0 : 1) : -1; R.hidden = false; $("#pause").hidden = true;
  R.replaceChildren(h("h2", {}, both ? (win < 0 ? "¡Empate!" : `¡Gana ${prof(win).name}!`) : m.song.title), h("p", { style: "color:var(--dim)" }, `${both ? m.song.title + " · " : ""}${m.song.artist} · ${m.song.src}`),
    h("div", { c: "who" }, m.res.map((r, i) => { if (!r) return null; const n = h("div", { c: "n" }, "0"), t0 = performance.now(), f = () => { const a = Math.min(1, (performance.now() - t0) / 1800); n.textContent = Math.round(r.score * (1 - (1 - a) ** 3)).toLocaleString("es-AR"); if (a < 1) requestAnimationFrame(f) }; f();
      return h("div", { c: "sc", style: `--c:${col(i)}` }, h("b", {}, `${prof(i).icon} ${prof(i).name}`), n, h("div", { c: "stars", title: r.stars + " de 5" }, "★".repeat(r.stars), h("s", {}, "★".repeat(5 - r.stars))), h("div", { c: "rk" }, r.rank, " ", r.record && r.score ? h("span", { c: "new" }, r.prev == null ? "Primer puntaje" : "Récord nuevo") : null),
        h("dl", {}, [["Afinación", r.acc + " %"], ["Desvío típico", r.cents == null ? "–" : `${r.cents} centésimas de semitono`], ["Cantaste", r.sang + " % de las notas"], ["Mejor racha", r.combo + (r.combo === 1 ? " verso" : " versos")], ["Versos perfectos", `${r.perfect} de ${r.lines}`], ["Notas doradas", `${r.gold} de ${r.golds}`], ["Tu rango", r.lo ? `${nn(r.lo)} a ${nn(r.hi)}` : "–"], ["Experiencia", "+" + (r.xp || 0)]].map(([a, b]) => [h("dt", {}, a), h("dd", {}, b)]))) })),
    ...m.rank.length ? [h("h3", {}, "Mejores en este tema"), h("table", {}, m.rank.map((x, i) => { const p = S.profiles.find(q => q.id === x.profile); return h("tr", {}, h("td", {}, i + 1), h("td", {}, p ? p.icon + " " + p.name : "Perfil borrado"), h("td", {}, h("b", {}, x.score))) }))] : [],
    h("div", { c: "foot" }, queue.length ? h("button", { c: "go", onclick: next }, `Siguiente: ${queue[0].song || queue[0].title}`) : null, h("button", { c: queue.length ? "" : "go", onclick: () => start(last) }, "Cantarla otra vez"), h("button", { onclick: quit }, "Elegir otra"), m.recurl ? h("audio", { controls: true, src: m.recurl, title: m.rec }) : null, m.rec ? h("small", { style: "color:var(--dim)" }, `Grabación: ${m.rec}`) : null));
}
connect();
