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
  @media (prefers-reduced-motion:reduce){#jv-sw,#jv-sw .t{transition:none}}`;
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
  window.jarvisCoreSwitch = handle;            // fuer Seiten, die schon eine eigene /ws/brain-Verbindung haben
  (function connect() {
    try {
      const ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws/brain");
      ws.onmessage = ev => { try { handle(JSON.parse(ev.data)); } catch (e) {} };
      ws.onclose = () => setTimeout(connect, 4000);
    } catch (e) {}
  })();
})();
