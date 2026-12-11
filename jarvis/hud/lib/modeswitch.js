/* Jarvis Dual-Core: Umschalt-Animation Cloud <-> Lokal.
   Zeigt NUR echte Schritte, die der Server per /ws/brain meldet ({type:"core_switch", ...}).
   Einbinden: <script src="/hud/lib/modeswitch.js"></script> (eigene WebSocket-Verbindung, keine Abhaengigkeiten). */
(() => {
  if (window.__jarvisModeSwitch) return; window.__jarvisModeSwitch = true;
  const css = `
  html.jv-local{--jv-accent:#3dff9a}
  html.jv-local canvas{filter:hue-rotate(-68deg) saturate(1.15);transition:filter 1.6s ease}
  html:not(.jv-local) canvas{transition:filter 1.6s ease}
  #jv-sw{position:fixed;inset:0;z-index:2147483000;display:flex;align-items:center;justify-content:center;pointer-events:none;
    backdrop-filter:blur(0px) saturate(1);-webkit-backdrop-filter:blur(0px);background:rgba(0,0,0,0);
    transition:backdrop-filter .9s ease,-webkit-backdrop-filter .9s ease,background .9s ease,opacity .6s ease;opacity:0}
  #jv-sw.on{opacity:1;pointer-events:auto;backdrop-filter:blur(18px) saturate(.6);-webkit-backdrop-filter:blur(18px) saturate(.6);background:rgba(0,8,4,.55)}
  #jv-sw .t{width:min(620px,calc(100vw - 32px));max-height:70vh;overflow:hidden;border-radius:14px;padding:18px 20px 16px;
    background:rgba(0,14,6,.82);border:1px solid rgba(61,255,154,.35);box-shadow:0 0 40px rgba(61,255,154,.18),inset 0 0 30px rgba(61,255,154,.06);
    font:13px/1.55 ui-monospace,"JetBrains Mono",Menlo,Consolas,monospace;color:#3dff9a;transform:translateY(14px) scale(.98);transition:transform .7s cubic-bezier(.2,.9,.2,1)}
  #jv-sw.on .t{transform:none}
  #jv-sw.cloud .t{color:#7fd6ff;border-color:rgba(127,214,255,.35);box-shadow:0 0 40px rgba(127,214,255,.18);background:rgba(2,10,20,.82)}
  #jv-sw .h{opacity:.6;margin-bottom:8px;letter-spacing:.08em}
  #jv-sw .l{white-space:pre-wrap;word-break:break-word}
  #jv-sw .l.bad{color:#ff6b6b}
  #jv-sw .l.say{margin-top:10px;color:#fff;font-family:inherit;opacity:.95}
  #jv-sw .cur{display:inline-block;width:.6em;height:1em;background:currentColor;vertical-align:-2px;animation:jvb 1s steps(1) infinite}
  @keyframes jvb{50%{opacity:0}}
  #jv-sw canvas.rain{position:absolute;inset:0;width:100%;height:100%;opacity:.18;filter:none!important}
  @media (prefers-reduced-motion:reduce){#jv-sw,#jv-sw .t{transition:none}}
  #jv-red{position:fixed;inset:0;pointer-events:none;z-index:2147482990;box-shadow:inset 0 0 0 2px rgba(255,60,80,.7),inset 0 0 90px rgba(255,30,60,.35);opacity:0;transition:opacity .6s}
  #jv-red.on{opacity:1;animation:jvred 2.4s ease-in-out infinite}
  @keyframes jvred{50%{box-shadow:inset 0 0 0 2px rgba(255,60,80,.95),inset 0 0 140px rgba(255,30,60,.5)}}
  #jv-redbox{position:fixed;top:max(12px,env(safe-area-inset-top));left:50%;transform:translateX(-50%) translateY(-20px);z-index:2147482995;width:min(560px,calc(100vw - 32px));
    background:rgba(40,4,10,.72);border:1px solid rgba(255,90,110,.55);border-radius:16px;padding:12px 14px 10px;color:#ffe3e7;
    font:13px/1.45 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;backdrop-filter:blur(18px) saturate(1.3);-webkit-backdrop-filter:blur(18px) saturate(1.3);
    box-shadow:0 0 40px rgba(255,40,70,.35);opacity:0;pointer-events:none;transition:opacity .5s,transform .5s}
  #jv-redbox.on{opacity:1;transform:translateX(-50%);pointer-events:auto}
  #jv-redbox h3{font-size:11px;letter-spacing:.32em;text-transform:uppercase;color:#ff8a9a;margin:0 0 6px;display:flex;align-items:center;gap:8px}
  #jv-redbox h3 button{margin-left:auto;background:none;border:0;color:#ffb3bd;font-size:16px;cursor:pointer;line-height:1}
  #jv-redbox .it{padding:6px 0;border-top:1px solid rgba(255,120,140,.18)}
  #jv-redbox .it:first-of-type{border-top:0}
  #jv-redbox .f{opacity:.8;font-size:12px;margin-top:2px}
  html.jv-alert canvas{filter:hue-rotate(150deg) saturate(1.4)!important}`;
  const st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);
  const box = document.createElement("div"); box.id = "jv-sw";
  box.innerHTML = '<canvas class="rain"></canvas><div class="t"><div class="h"></div><div class="b"></div><span class="cur"></span></div>';
  const mount = () => document.body && !box.isConnected && document.body.appendChild(box);
  mount(); document.addEventListener("DOMContentLoaded", mount);
  const B = box.querySelector(".b"), H = box.querySelector(".h"), rain = box.querySelector("canvas.rain");
  let queue = Promise.resolve(), hideT = 0, rainOn = false;

  const setTheme = m => document.documentElement.classList.toggle("jv-local", m === "local");
  fetch("/health").then(r => r.json()).then(d => setTheme(d.brain_mode)).catch(() => {});

  function sound(to) {                       // kurzer synthetischer Effekt, kein Download
    try {
      const A = new (window.AudioContext || window.webkitAudioContext)(), t = A.currentTime;
      const o = A.createOscillator(), g = A.createGain(), f = A.createBiquadFilter();
      o.type = "sawtooth"; f.type = "lowpass"; f.frequency.setValueAtTime(400, t); f.frequency.exponentialRampToValueAtTime(4000, t + .35);
      o.frequency.setValueAtTime(to === "local" ? 880 : 220, t); o.frequency.exponentialRampToValueAtTime(to === "local" ? 110 : 990, t + .45);
      g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(.12, t + .05); g.gain.exponentialRampToValueAtTime(.0001, t + .6);
      o.connect(f); f.connect(g); g.connect(A.destination); o.start(t); o.stop(t + .62);
      const b = A.createOscillator(), bg = A.createGain(); b.type = "sine"; b.frequency.value = to === "local" ? 1320 : 1760;
      bg.gain.setValueAtTime(.0001, t + .5); bg.gain.exponentialRampToValueAtTime(.08, t + .52); bg.gain.exponentialRampToValueAtTime(.0001, t + .8);
      b.connect(bg); bg.connect(A.destination); b.start(t + .5); b.stop(t + .82);
      setTimeout(() => A.close(), 1200);
    } catch (e) {}
  }
  function drawRain() {                       // dezenter Zeichenregen im Hintergrund, nur waehrend der Umschaltung
    const c = rain, x = c.getContext("2d"); c.width = innerWidth; c.height = innerHeight;
    const cols = Math.ceil(c.width / 14), y = new Array(cols).fill(0).map(() => Math.random() * c.height);
    rainOn = true;
    (function f() {
      if (!rainOn) return; x.fillStyle = "rgba(0,0,0,.08)"; x.fillRect(0, 0, c.width, c.height);
      x.fillStyle = box.classList.contains("cloud") ? "#7fd6ff" : "#3dff9a"; x.font = "12px monospace";
      for (let i = 0; i < cols; i++) { x.fillText(String.fromCharCode(0x30A0 + Math.random() * 96 | 0), i * 14, y[i]); y[i] = y[i] > c.height && Math.random() > .97 ? 0 : y[i] + 14; }
      requestAnimationFrame(f);
    })();
  }
  const typeNow = (text, cls) => new Promise(res => {
    const d = document.createElement("div"); d.className = "l" + (cls ? " " + cls : ""); B.appendChild(d);
    let i = 0; const step = () => { d.textContent = text.slice(0, i += 2); if (i < text.length) setTimeout(step, 12); else res(); }; step();
    while (B.children.length > 14) B.firstChild.remove();
  });
  const typeLine = (text, cls) => (queue = queue.then(() => typeNow(text, cls)));
  function start(to) {
    clearTimeout(hideT); mount(); B.innerHTML = "";
    box.classList.toggle("cloud", to === "cloud");
    H.textContent = to === "local" ? "JARVIS // DUAL-CORE  ▸  LOKALER KERN" : "JARVIS // DUAL-CORE  ▸  CLOUD-KERN";
    box.classList.add("on"); sound(to); drawRain();
  }
  function finish(to, say) {
    queue = queue.then(() => { setTheme(to); return say ? typeNow(say, "say") : null; })
      .then(() => { hideT = setTimeout(() => { box.classList.remove("on"); rainOn = false; }, 3500); });
  }
  function handle(m) {
    if (m.type !== "core_switch") return;
    if (m.phase === "start") start(m.to);
    else if (m.phase === "step") { if (!box.classList.contains("on")) start(m.to); typeLine((m.ok === false ? "✗ " : "✓ ") + m.text, m.ok === false ? "bad" : ""); }
    else if (m.phase === "done") finish(m.to, m.say);
  }
  const red = document.createElement("div"); red.id = "jv-red";
  const rbox = document.createElement("div"); rbox.id = "jv-redbox"; rbox.setAttribute("role", "alert");
  const mountRed = () => { if (document.body) { if (!red.isConnected) document.body.appendChild(red); if (!rbox.isConnected) document.body.appendChild(rbox); } };
  mountRed(); document.addEventListener("DOMContentLoaded", mountRed);
  let redSig = "", dismissed = "";
  const esc = t => String(t).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  function redAlert(items) {
    mountRed(); items = items || []; redSig = items.map(i => i.name + ":" + i.err).sort().join("|");
    const on = items.length > 0;
    document.documentElement.classList.toggle("jv-alert", on); red.classList.toggle("on", on);
    if (!on) { rbox.classList.remove("on"); dismissed = ""; return; }
    const ago = s => { const m = Math.max(1, Math.round((Date.now() / 1000 - s) / 60)); return m < 90 ? m + " Min" : Math.round(m / 60) + " Std"; };
    rbox.innerHTML = '<h3>⚠ Red Alert<button aria-label="Ausblenden" title="Ausblenden">×</button></h3>' +
      items.map(i => `<div class="it"><b>${esc(i.name)}</b> ${esc(i.err)} <span style="opacity:.6">· seit ${ago(i.since)}</span><div class="f">${esc(i.fix || "")}</div></div>`).join("");
    rbox.querySelector("button").onclick = () => { dismissed = redSig; rbox.classList.remove("on"); };
    rbox.classList.toggle("on", dismissed !== redSig);
    if (dismissed !== redSig) try { const A = new (window.AudioContext || window.webkitAudioContext)(), t = A.currentTime, o = A.createOscillator(), g = A.createGain();
      o.type = "square"; o.frequency.setValueAtTime(660, t); o.frequency.setValueAtTime(440, t + .18); g.gain.setValueAtTime(.05, t); g.gain.exponentialRampToValueAtTime(.0001, t + .4);
      o.connect(g); g.connect(A.destination); o.start(t); o.stop(t + .42); setTimeout(() => A.close(), 800); } catch (e) {}
  }
  // Denk-Anzeige: Modell, Zeit, Tokens/s der letzten echten Antwort (live per /ws/brain "brain_metric")
  function metric(m) {
    if (!m || document.documentElement.hasAttribute("data-nometrics")) return;
    let el = document.getElementById("jv-met");
    if (!el) {
      el = document.createElement("div"); el.id = "jv-met";
      el.style.cssText = "position:fixed;right:12px;bottom:10px;z-index:2147482000;font:11px/1.4 ui-monospace,Menlo,Consolas,monospace;" +
        "color:#7fd6ff;background:rgba(2,10,20,.55);border:1px solid rgba(127,214,255,.22);border-radius:999px;padding:3px 10px;" +
        "backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);pointer-events:none;opacity:.8;transition:box-shadow .6s ease";
      document.body.appendChild(el);
    }
    const de = x => String(x).replace(".", ",");
    const local = m.backend === "pc" || m.backend === "vm";
    el.style.color = local ? "#3dff9a" : "#7fd6ff";
    el.textContent = "● " + m.name + (m.model ? " · " + m.model : "") + " · " + de(m.total_s) + " s" +
      (m.first_s != null ? " (1. Satz " + de(m.first_s) + " s)" : "") + (m.tps ? " · " + (m.estimated ? "≈" : "") + Math.round(m.tps) + " tok/s" : "");
    el.style.boxShadow = "0 0 18px " + (local ? "rgba(61,255,154,.5)" : "rgba(127,214,255,.5)");
    setTimeout(() => { el.style.boxShadow = "none"; }, 900);
  }
  window.jarvisMetric = metric;
  fetch("/health").then(r => r.json()).then(d => { redAlert(d.red_alert); metric(d.brain_last); }).catch(() => {});

  /* ---------- Universal Command Palette (Strg+K) ---------- */
  const pst = document.createElement("style"); pst.textContent = `
  #jv-pal{position:fixed;inset:0;z-index:2147483100;display:none;align-items:flex-start;justify-content:center;padding-top:12vh;background:rgba(2,6,12,.35);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px)}
  #jv-pal.on{display:flex}
  #jv-pal .b{width:min(640px,calc(100vw - 32px));background:rgba(14,22,34,.78);border:1px solid rgba(200,230,255,.18);border-radius:18px;overflow:hidden;
    backdrop-filter:blur(22px) saturate(1.3);-webkit-backdrop-filter:blur(22px) saturate(1.3);box-shadow:0 20px 60px rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.08);
    color:#e8f1f8;font:14px/1.4 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}
  #jv-pal input{width:100%;border:0;outline:0;background:transparent;color:#fff;font:inherit;font-size:17px;padding:16px 18px;border-bottom:1px solid rgba(200,230,255,.12)}
  #jv-pal ul{list-style:none;margin:0;padding:6px;max-height:46vh;overflow:auto}
  #jv-pal li{display:flex;gap:10px;align-items:center;padding:9px 12px;border-radius:11px;cursor:pointer}
  #jv-pal li.sel{background:rgba(127,214,255,.14)}
  #jv-pal li small{margin-left:auto;opacity:.55;font-size:11px;letter-spacing:.08em;text-transform:uppercase}
  #jv-pal .out{padding:12px 18px 14px;border-top:1px solid rgba(200,230,255,.12);white-space:pre-wrap;display:none}
  #jv-pal .out.on{display:block}
  #jv-pal .out button{margin:10px 8px 0 0;font:inherit;font-size:13px;color:#fff;background:rgba(255,255,255,.07);border:1px solid rgba(200,230,255,.2);border-radius:10px;padding:6px 14px;cursor:pointer}
  #jv-pal .hint{padding:8px 18px;opacity:.5;font-size:12px}`;
  document.head.appendChild(pst);
  const pal = document.createElement("div"); pal.id = "jv-pal"; pal.setAttribute("role", "dialog"); pal.setAttribute("aria-label", "Jarvis Befehle");
  pal.innerHTML = '<div class="b"><input placeholder="Befehl suchen oder einfach schreiben …" aria-label="Befehl"><ul role="listbox"></ul><div class="out" aria-live="polite"></div><div class="hint">↑↓ wählen · Enter ausführen · Esc schließen</div></div>';
  const mountPal = () => document.body && !pal.isConnected && document.body.appendChild(pal);
  mountPal(); document.addEventListener("DOMContentLoaded", mountPal);
  const pin = pal.querySelector("input"), pul = pal.querySelector("ul"), pout = pal.querySelector(".out");
  let ITEMS = [], vis = [], sel = 0;
  const key = () => { try { return localStorage.getItem("dashKey") || ""; } catch (e) { return ""; } };
  const norm = t => t.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  function score(it, q) { const h = norm(it.title + " " + it.cat + " " + (it.say || "")); if (!q) return 1; let s = 0;
    for (const w of norm(q).split(/\s+/).filter(Boolean)) { if (!h.includes(w)) return 0; s += norm(it.title).startsWith(w) ? 3 : 1; } return s; }
  function renderPal() { const q = pin.value.trim();
    vis = ITEMS.map(it => [score(it, q), it]).filter(x => x[0] > 0).sort((a, b) => b[0] - a[0]).slice(0, 9).map(x => x[1]);
    const exact = vis.find(it => it.ask && norm(q).startsWith(norm(it.say.trim())) && q.length > it.say.trim().length);
    if (q && (!vis.length || exact)) vis = [{ title: `„${q}“ an Jarvis senden`, cat: "Ausführen", say: q, free: true }, ...vis.filter(it => it !== exact)];
    sel = Math.min(sel, Math.max(0, vis.length - 1));
    pul.innerHTML = vis.map((it, i) => `<li role="option" class="${i === sel ? "sel" : ""}" data-i="${i}">${esc(it.title)}<small>${esc(it.cat)}</small></li>`).join("");
    pul.querySelectorAll("li").forEach(li => li.onclick = () => { sel = +li.dataset.i; runSel(); }); }
  async function send(text) { pout.classList.add("on"); pout.textContent = "…";
    if (!key()) { pout.textContent = "Ohne Zugangsschlüssel geht das nicht. Einmal im Kontrollzentrum anmelden."; return; }
    try { const r = await fetch("/api/app/talk", { method: "POST", headers: { "X-Dash-Key": key(), "Content-Type": "application/json" }, body: JSON.stringify({ text, speak: false }) });
      if (r.status === 401) { pout.textContent = "Schlüssel ungültig. Bitte im Kontrollzentrum neu anmelden."; return; }
      const d = await r.json(); const rep = d.reply || "(keine Antwort)"; pout.textContent = rep;
      if (/(soll ich das tun|soll ich das so ausführen|jetzt senden\?|antworten sie mit ja)/i.test(rep)) {
        const y = document.createElement("button"); y.textContent = "Ja"; y.onclick = () => send("ja");
        const n = document.createElement("button"); n.textContent = "Nein"; n.onclick = () => send("nein"); pout.append(document.createElement("br"), y, n); y.focus(); }
    } catch (e) { pout.textContent = "Jarvis ist gerade nicht erreichbar."; } }
  function runSel() { const it = vis[sel]; if (!it) return;
    if (it.open) { location.href = it.open; return; }
    if (it.ask && !it.free) { pin.value = it.say; pin.focus(); sel = 0; renderPal(); return; }   // Eingabe ergaenzen lassen
    send(it.say); }
  function openPal() { mountPal(); pal.classList.add("on"); pin.value = ""; pout.classList.remove("on"); sel = 0;
    if (!ITEMS.length && key()) fetch("/api/palette", { headers: { "X-Dash-Key": key() } }).then(r => r.ok ? r.json() : { items: [] }).then(d => { ITEMS = d.items || []; renderPal(); }).catch(() => {});
    renderPal(); pin.focus(); setTimeout(() => pin.focus(), 0); }
  const closePal = () => pal.classList.remove("on");
  pin.addEventListener("input", () => { sel = 0; renderPal(); });
  pin.addEventListener("keydown", e => {
    if (e.key === "ArrowDown") { sel = Math.min(vis.length - 1, sel + 1); renderPal(); e.preventDefault(); }
    else if (e.key === "ArrowUp") { sel = Math.max(0, sel - 1); renderPal(); e.preventDefault(); }
    else if (e.key === "Enter") { if (vis.length) runSel(); else if (pin.value.trim()) send(pin.value.trim()); e.preventDefault(); }
    else if (e.key === "Escape") closePal(); });
  pal.addEventListener("click", e => { if (e.target === pal) closePal(); });
  document.addEventListener("keydown", e => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); pal.classList.contains("on") ? closePal() : openPal(); } });
  window.jarvisPalette = openPal;

  /* ---------- Cinematic Boot: einmal pro Sitzung, nur echte Pruefungen ---------- */
  const bst = document.createElement("style"); bst.textContent = `
  #jv-boot{position:fixed;inset:0;z-index:2147483200;background:radial-gradient(ellipse at 50% 45%,#0d1a28 0%,#03060a 70%);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:28px;
    color:#cfe9fb;font:13px/1.6 ui-monospace,"JetBrains Mono",Menlo,monospace;transition:opacity .8s ease,filter .8s ease;cursor:pointer}
  #jv-boot.out{opacity:0;filter:blur(8px);pointer-events:none}
  #jv-boot .core{position:relative;width:150px;height:150px}
  #jv-boot .core i{position:absolute;inset:0;border-radius:50%;border:1px solid rgba(127,214,255,.5);animation:jvring 2.4s cubic-bezier(.2,.8,.2,1) infinite}
  #jv-boot .core i:nth-child(2){animation-delay:.4s}#jv-boot .core i:nth-child(3){animation-delay:.8s}
  #jv-boot .core b{position:absolute;inset:52px;border-radius:50%;background:radial-gradient(circle,#fff 0%,#9fdcff 40%,rgba(127,214,255,0) 72%);box-shadow:0 0 40px rgba(127,214,255,.8);animation:jvpulse 1.6s ease-in-out infinite}
  @keyframes jvring{0%{transform:scale(.35);opacity:0}30%{opacity:1}100%{transform:scale(1.35);opacity:0}}
  @keyframes jvpulse{50%{transform:scale(1.15)}}
  #jv-boot .ttl{font:600 13px/1 ui-monospace,monospace;letter-spacing:.6em;color:#bfe9ff;text-shadow:0 0 16px rgba(127,214,255,.6)}
  #jv-boot .log{width:min(520px,88vw);min-height:9.6em}
  #jv-boot .log div{opacity:0;transform:translateY(4px);transition:opacity .3s,transform .3s;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  #jv-boot .log div.on{opacity:1;transform:none}
  #jv-boot .log .ok{color:#7dffb0}#jv-boot .log .warn{color:#ffd27a}#jv-boot .log .bad{color:#ff8a9a}
  #jv-boot .hi{font:300 clamp(22px,3.4vw,34px)/1.2 ui-sans-serif,system-ui;color:#fff;opacity:0;transition:opacity .6s}
  #jv-boot .hi.on{opacity:1}
  #jv-boot small{position:absolute;bottom:18px;opacity:.4}
  @media (prefers-reduced-motion:reduce){#jv-boot .core i,#jv-boot .core b{animation:none}}`;
  document.head.appendChild(bst);
  async function jarvisBoot(force) {
    try { if (!force && sessionStorage.getItem("jvBooted")) return; sessionStorage.setItem("jvBooted", "1"); } catch (e) {}
    const el = document.createElement("div"); el.id = "jv-boot"; el.setAttribute("role", "status");
    el.innerHTML = '<div class="core"><i></i><i></i><i></i><b></b></div><div class="ttl">J.A.R.V.I.S.</div><div class="log"></div><div class="hi"></div><small>Klick oder Taste zum Überspringen</small>';
    document.body.appendChild(el);
    let done = false; const end = () => { if (done) return; done = true; el.classList.add("out"); setTimeout(() => el.remove(), 900); removeEventListener("keydown", end); };
    el.addEventListener("click", end); addEventListener("keydown", end);
    const log = el.querySelector(".log");
    const line = (txt, cls) => new Promise(r => { if (done) return r(); const d = document.createElement("div"); d.className = cls || ""; d.textContent = txt; log.appendChild(d);
      requestAnimationFrame(() => d.classList.add("on")); setTimeout(r, 260); });
    const t0 = performance.now(); let h = null, p = null;
    try { h = await (await fetch("/health", { cache: "no-store" })).json(); } catch (e) {}
    const ms = Math.round(performance.now() - t0);
    try { p = await (await fetch("/api/present", { cache: "no-store" })).json(); } catch (e) {}
    await line("› Systemstart …");
    await line(h ? `✓ Kern online · Antwort in ${ms} ms` : "✗ Kern antwortet nicht", h ? "ok" : "bad");
    if (h) {
      await line(`✓ Verbundene Geräte: ${(h.clients || []).length}`, "ok");
      await line(h.brain_mode === "local" ? "✓ Denk-Kern: lokal (keine Cloud)" : (h.chatgpt_limited ? "! Denk-Kern: Cloud gesperrt → Notbetrieb" : "✓ Denk-Kern: Cloud bereit"), h.brain_mode !== "local" && h.chatgpt_limited ? "warn" : "ok");
      const ra = h.red_alert || [];
      await line(ra.length ? `✗ Warnungen: ${ra.map(x => x.name).join(", ")}` : "✓ Keine Warnungen", ra.length ? "bad" : "ok");
    }
    if (p) await line(`✓ Gedächtnis: ${p.memory} Einträge · ${p.tests} automatische Tests`, "ok");
    if (done) return;
    const hr = new Date().getHours(), hi = el.querySelector(".hi");
    hi.textContent = (hr < 5 ? "Noch wach, Chef?" : hr < 11 ? "Guten Morgen, Chef." : hr < 17 ? "Guten Tag, Chef." : hr < 22 ? "Guten Abend, Chef." : "Späte Schicht, Chef.");
    hi.classList.add("on"); setTimeout(end, 1500);
  }
  window.jarvisBoot = jarvisBoot;
  if (document.documentElement.hasAttribute("data-boot")) {
    const go = () => jarvisBoot(new URLSearchParams(location.search).has("boot"));
    document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", go) : go();
  }
  const _handle = handle;
  window.jarvisCoreSwitch = m => { if (m.type === "red_alert") redAlert(m.items); else if (m.type === "brain_metric") metric(m); else _handle(m); };            // fuer Seiten, die schon eine eigene /ws/brain-Verbindung haben
  (function connect() {
    try {
      const ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws/brain");
      ws.onmessage = ev => { try { window.jarvisCoreSwitch(JSON.parse(ev.data)); } catch (e) {} };
      ws.onclose = () => setTimeout(connect, 4000);
    } catch (e) {}
  })();
})();
