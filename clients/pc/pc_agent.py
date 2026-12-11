"""PC-Steuerung unter KDE Plasma/Wayland: KWin-DBus, ydotool, wl-clipboard, spectacle, wpctl, playerctl."""
import json, os, re, shlex, shutil, subprocess, tempfile, time
SAFE_APPS = {"firefox": "firefox", "dolphin": "org.kde.dolphin", "konsole": "org.kde.konsole", "spotify": "spotify", "discord": "discord",
             "chatgpt": "chatgpt", "einstellungen": "systemsettings", "spectacle": "org.kde.spectacle", "kate": "org.kde.kate"}
GUI_KEYS = ("WAYLAND_DISPLAY", "DISPLAY", "XDG_SESSION_TYPE", "XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP", "DESKTOP_SESSION", "XAUTHORITY", "QT_QPA_PLATFORMTHEME", "KDE_FULL_SESSION")
def gui_env():
    """Der Dienst startet oft vor dem Desktop und kennt dann WAYLAND_DISPLAY nicht -> Fenster gehen nicht auf. Fehlende Werte aus der Sitzung nachladen."""
    if os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY"): return
    try:
        out = subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True, text=True, timeout=5).stdout
        for line in out.splitlines():
            k, _, v = line.partition("=")
            if k in GUI_KEYS and v and not os.environ.get(k): os.environ[k] = v
    except Exception: pass
    if not os.environ.get("WAYLAND_DISPLAY"):
        rd = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        for n in ("wayland-0", "wayland-1"):
            if os.path.exists(os.path.join(rd, n)): os.environ["WAYLAND_DISPLAY"] = n; break
def sh(*a, inp=None, timeout=15): 
    return subprocess.run(a, capture_output=True, text=True, input=inp, timeout=timeout)
def kwin(method, *args): return sh("qdbus6", "org.kde.KWin", "/KWin", f"org.kde.KWin.{method}", *map(str, args)).stdout.strip()

def desktops():
    r = sh("qdbus6", "org.kde.KWin", "/VirtualDesktopManager", "org.freedesktop.DBus.Properties.Get", "org.kde.KWin.VirtualDesktopManager", "desktops")
    return r.stdout.strip()
def desktop_count() -> int:
    return int(sh("qdbus6", "org.kde.KWin", "/VirtualDesktopManager", "org.freedesktop.DBus.Properties.Get", "org.kde.KWin.VirtualDesktopManager", "count").stdout.strip() or 1)
def desktop_set(n: int):
    cnt = desktop_count()
    while cnt < n: sh("qdbus6", "org.kde.KWin", "/VirtualDesktopManager", "org.kde.KWin.VirtualDesktopManager.createDesktop", str(cnt), f"Desktop {cnt+1}"); cnt += 1; time.sleep(0.2)
    kwin("setCurrentDesktop", n); return f"Desktop {n}"
def desktop_step(delta: int):
    cur = int(kwin("currentDesktop") or 1); n = max(1, min(desktop_count(), cur + delta)); kwin("setCurrentDesktop", n); return f"Desktop {n}"
def open_app(name: str):
    key = name.lower().strip()
    if key not in SAFE_APPS: return f"'{name}' steht nicht auf der Liste erlaubter Programme"
    gui_env()
    proc = {"spotify": "spotify", "discord": "discord", "firefox": "firefox", "dolphin": "dolphin", "konsole": "konsole", "chatgpt": "ChatGPT", "einstellungen": "systemsettings", "kate": "kate", "spectacle": "spectacle"}.get(key, key)
    before = sh("pgrep", "-x", proc).returncode == 0
    p = subprocess.Popen(["gtk-launch", SAFE_APPS[key]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try: rc = p.wait(timeout=5)
    except subprocess.TimeoutExpired: rc = 0
    if rc != 0:
        exe = shutil.which("chatgpt" if key == "chatgpt" else proc)
        if not exe: return f"FEHLER: {name} ist auf dem PC nicht installiert"
        subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    if before: return f"{name} war schon offen und ist jetzt vorne"
    for _ in range(24):
        time.sleep(0.5)
        if sh("pgrep", "-x", proc).returncode == 0: return f"{name} gestartet"
    return f"FEHLER: {name} ist nicht aufgegangen"
def open_url(url: str):
    if not re.match(r"https?://", url): return "nur http(s)"
    subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); return "geöffnet"
def screenshot(mode="full") -> str:
    p = os.path.expanduser(f"~/Bilder/jarvis-{int(time.time())}.png")
    sh("spectacle", "-b", "-n", "-f" if mode == "full" else "-a", "-o", p, timeout=20); return p if os.path.exists(p) else ""
def volume(pct=None, delta=None, mute=None):
    if mute is not None: sh("wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1" if mute else "0")
    if pct is not None: sh("wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{max(0,min(100,pct))/100:.2f}")
    if delta: sh("wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", f"{abs(delta)}%{'+' if delta>0 else '-'}")
    return sh("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@").stdout.strip()
def media(cmd: str): return sh("playerctl", {"play": "play", "pause": "pause", "next": "next", "prev": "previous", "toggle": "play-pause"}[cmd]).stdout.strip() or cmd
def clip_set(text: str):
    """Zwischenablage setzen. wl-copy laeuft im Hintergrund weiter -> Ausgaben NICHT abfangen, sonst haengt der Aufruf."""
    subprocess.run(["wl-copy"], input=text, text=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
def type_text(text: str):
    """Diktat: Text ueber Zwischenablage + Strg+V (robust fuer Umlaute)."""
    clip_set(text); time.sleep(0.15)
    sh("ydotool", "key", "29:1", "47:1", "47:0", "29:0"); return f"{len(text)} Zeichen getippt"
def key(combo: str):
    codes = {"enter": 28, "tab": 15, "esc": 1, "backspace": 14, "ctrl": 29, "alt": 56, "shift": 42, "super": 125, "space": 57, "left": 105, "right": 106, "up": 103, "down": 108,
             "delete": 111, "home": 102, "end": 107, "pageup": 104, "pagedown": 109, "altgr": 100, "print": 99}
    codes.update({f"f{i}": 58 + i for i in range(1, 11)}); codes.update({"f11": 87, "f12": 88}); codes.update({str(i): 1 + i for i in range(1, 10)}); codes["0"] = 11
    codes.update(dict(zip("qwertzuiopasdfghjklyxcvbnm", [16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 30, 31, 32, 33, 34, 35, 36, 37, 38, 44, 45, 46, 47, 48, 49, 50])))   # deutsches Layout (z/y getauscht)
    codes.update({"strg": 29, "entf": 111, "eingabe": 28, "win": 125, "meta": 125})
    seq = [codes[k] for k in combo.lower().split("+")]
    sh("ydotool", "key", *[f"{c}:1" for c in seq], *[f"{c}:0" for c in reversed(seq)]); return combo
def run_readonly(cmd: str):
    if not re.match(r"^(ls|cat|df|free|uptime|date|whoami|pwd|ip|uname|lsblk|systemctl (status|is-active)|journalctl|ps|top -bn1|nvidia-smi|sensors)\b", cmd) or re.search(r"[;&|><`$]", cmd.replace("|", "", 0)) and False:
        return "nur lesende Befehle erlaubt"
    if re.search(r"[;&|><`$]", cmd): return "keine Verkettung erlaubt"
    r = sh(*shlex.split(cmd), timeout=20); return (r.stdout + r.stderr)[:1500]
def _find_project(name: str):
    norm = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
    for root in ("~/Projekte", "~/Dokumente/Projekte", "~/projects", "~/Documents", "~"):
        r = os.path.expanduser(root)
        if not os.path.isdir(r): continue
        for d in sorted(os.listdir(r)):
            if os.path.isdir(os.path.join(r, d)) and norm(d) == norm(name): return os.path.join(r, d)
    return None
def voice_code(project: str, task: str):
    d = _find_project(project)
    if not d: return f"Ich finde keinen Ordner für {project}, Chef. Legen Sie ihn bitte unter Projekte an oder nennen Sie mir den Pfad."
    codex = shutil.which("codex") or shutil.which("/usr/lib/chatgpt/resources/codex")
    if not codex: return "Die ChatGPT-CLI Codex ist auf dem PC nicht installiert, Chef."
    gui_env()
    subprocess.Popen(["konsole", "-e", os.path.expanduser("~/jarvis-pc/gv/bin/python"), os.path.expanduser("~/jarvis-pc/app/vc_runner.py"), codex, d, task], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return "ok"
def google_reauth():
    subprocess.Popen([os.path.expanduser("~/jarvis-pc/venv/bin/python"), os.path.expanduser("~/jarvis-pc/app/google_auth.py")], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return "ok"
NEWS_URL = "https://www.worldmonitor.app/"
def news(on: bool):
    """Weltlage (World Monitor, Open Source) als Firefox-Kiosk mit eigenem Profil."""
    if on:
        subprocess.Popen(["firefox", "--no-remote", "-P", "jarvis-news", "--kiosk", NEWS_URL], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); return "ok"
    subprocess.run(["pkill", "-f", "jarvis-news"]); return "ok"
_gest = None
def gestures(on: bool, mode: str = "mouse"):
    global _gest
    if on and _gest is not None and _gest.poll() is None and getattr(_gest, "mode", "mouse") != mode:
        _gest.terminate(); _gest.wait(timeout=3); _gest = None   # Modus wechseln (Maus <-> Gehirn)
    if on and (_gest is None or _gest.poll() is not None):
        env = dict(os.environ, JARVIS_GESTURE_MODE=mode)
        _gest = subprocess.Popen([os.path.expanduser("~/jarvis-pc/gv/bin/python"), os.path.expanduser("~/jarvis-pc/app/gestures.py")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, env=env)
        _gest.mode = mode
        return "an"
    if not on and _gest is not None and _gest.poll() is None:
        _gest.terminate()
        try: _gest.wait(timeout=3)                     # aufraeumen, sonst bleibt ein Zombie-Prozess
        except subprocess.TimeoutExpired: _gest.kill(); _gest.wait(timeout=3)
        _gest = None
    return "an" if on else "aus"
def workspaces(plan, dry=False):
    """plan = [[desktop, app], ...]: pro Desktop wechseln, App starten (neue Fenster landen auf dem aktuellen Desktop)."""
    done = []
    for n, app in plan:
        if dry: done.append(f"{n}:{app}"); continue
        desktop_set(int(n)); r = open_app(app); done.append(f"{n}:{app}"); time.sleep(3.5)
    if not dry: desktop_set(int(plan[0][0]))
    return ", ".join(done)
def spotify(a: dict):
    """Dein Spotify am PC steuern (MPRIS/playerctl, kein Spotify-Login noetig)."""
    import time
    cmd = a.get("cmd", "status"); P = ["playerctl", "-p", "spotify"]
    running = sh(*P, "status").returncode == 0
    if cmd == "open":
        if not running:
            subprocess.Popen(["setsid", "spotify"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(30):
                time.sleep(0.5)
                if sh(*P, "status").returncode == 0: break
            time.sleep(2)
        sh(*P, "open", a["uri"]); time.sleep(1.5); sh(*P, "play")
    elif cmd == "search":                         # Suche in Spotify oeffnen (ohne KI/Schluessel); laufende Musik bleibt
        if not running:
            subprocess.Popen(["setsid", "spotify"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(6)
        subprocess.Popen(["xdg-open", "spotify:search:" + a["query"]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1.5)
        return {"running": True, "searched": a["query"]}
    elif not running: return {"running": False}
    elif cmd in ("play", "pause", "next", "previous", "play-pause"): sh(*P, cmd); time.sleep(0.6)
    elif cmd == "volume": sh(*P, "volume", str(max(0.0, min(1.0, float(a["value"])))))
    elif cmd == "volstep":
        cur = float(sh(*P, "volume").stdout.strip() or 0.5); sh(*P, "volume", str(max(0.0, min(1.0, cur + float(a["delta"])))))
    md = sh(*P, "metadata", "--format", "{{artist}}|{{title}}|{{status}}").stdout.strip().split("|")
    vol = sh(*P, "volume").stdout.strip()
    return {"running": True, "artist": md[0] if md else "", "title": md[1] if len(md) > 1 else "", "status": md[2] if len(md) > 2 else "", "volume": vol}
# ---------- PC-Ueberwachung ----------
def _cpu_pct():
    def rd():
        f = open("/proc/stat").readline().split()[1:]; v = list(map(int, f)); return sum(v), v[3] + v[4]
    t1, i1 = rd(); time.sleep(0.4); t2, i2 = rd(); return round(100 * (1 - (i2 - i1) / max(1, t2 - t1)))
def sysinfo():
    out = {}
    try:
        d = json.loads(sh("sensors", "-j").stdout)
        ct = d.get("coretemp-isa-0000", {}); pk = ct.get("Package id 0", {})
        out["cpu_temp"] = round(next(v for k, v in pk.items() if k.endswith("_input")))
        nv = next((v for k, v in d.items() if k.startswith("nvme")), {}).get("Composite", {})
        out["_nvme_temp"] = round(next(v for k, v in nv.items() if k.endswith("_input")))
    except Exception: pass
    out["cpu_pct"] = _cpu_pct(); out["load"] = round(os.getloadavg()[0], 2); out["cores"] = os.cpu_count()
    mi = {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo")}
    out["ram_used_gb"] = round((mi["MemTotal"] - mi["MemAvailable"]) / 1048576, 1); out["ram_total_gb"] = round(mi["MemTotal"] / 1048576, 1)
    try:
        g = sh("nvidia-smi", "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total,power.draw,fan.speed", "--format=csv,noheader,nounits").stdout.strip().split(", ")
        out["gpu"] = {"name": g[0], "temp": int(float(g[1])), "util": int(float(g[2])), "vram_used_mb": int(float(g[3])), "vram_total_mb": int(float(g[4])), "power_w": round(float(g[5])), "fan": g[6]}
    except Exception: pass
    try:
        drv = [l.split()[0] for l in sh("busctl", "--system", "tree", "--list", "org.freedesktop.UDisks2").stdout.split() if "/drives/" in l]
        for dp in drv[:2]:
            r = sh("busctl", "--system", "call", "org.freedesktop.UDisks2", dp, "org.freedesktop.UDisks2.NVMe.Controller", "SmartGetAttributes", "a{sv}", "0").stdout
            g = lambda k: (re.search(rf'"{k}" \w+ (\d+)', r) or [None, None])[1]
            if g("percent_used") is None: continue
            t = int(g("temp_sensors") or 0) if False else None
            temps = re.search(r'"temp_sensors" aq \d+ ((?:\d+ ?)+)', r); temps = [int(x) - 273 for x in temps.group(1).split() if int(x) > 0] if temps else []
            out.setdefault("ssd", []).append({"name": dp.rsplit("/", 1)[1].rsplit("_", 1)[0].replace("_", " "), "wear_pct": int(g("percent_used")), "spare_pct": int(g("avail_spare")),
                                             "media_errors": int(g("media_errors")), "unsafe_shutdowns": int(g("unsafe_shutdowns")), "temp": out.pop("_nvme_temp", None),
                                             "written_tb": round(int(g("total_data_written")) / 1e12, 1)})
    except Exception: pass
    out["disks"] = []
    for m in ("/", "/home"):
        try:
            u = shutil.disk_usage(m); out["disks"].append({"mount": m, "free_gb": round(u.free / 1e9), "total_gb": round(u.total / 1e9), "used_pct": round(100 * u.used / u.total)})
        except Exception: pass
    out["uptime_h"] = round(float(open("/proc/uptime").read().split()[0]) / 3600, 1)
    try:
        r = sh("ping", "-c", "4", "-i", "0.25", "-W", "2", "1.1.1.1", timeout=8).stdout
        loss = re.search(r"(\d+)% packet loss", r); avg = re.search(r"= [\d.]+/([\d.]+)/", r)
        out["net"] = {"loss_pct": int(loss.group(1)) if loss else 100, "ping_ms": round(float(avg.group(1))) if avg else None}
    except Exception: out["net"] = {"loss_pct": 100, "ping_ms": None}
    try:
        ps = sh("ps", "-eo", "comm,%cpu,%mem", "--sort=-%cpu", "--no-headers").stdout.splitlines()[:5]
        out["top"] = [dict(zip(("name", "cpu", "mem"), l.split())) for l in ps]
    except Exception: pass
    return out

# ---------- PC bedienen (Computer Use) ----------
def monitors():
    d = json.loads(sh("kscreen-doctor", "-j").stdout); M = []
    for o in d["outputs"]:
        if not o.get("enabled"): continue
        m = next(x for x in o["modes"] if x["id"] == o["currentModeId"])
        M.append({"name": o["name"], "x": o["pos"]["x"], "y": o["pos"]["y"], "w": m["size"]["width"], "h": m["size"]["height"]})
    return sorted(M, key=lambda m: (m["x"], m["y"]))
_CP_JS = os.path.expanduser("~/.cache/jarvis-curpos.js")
def cursor_pos():
    os.makedirs(os.path.dirname(_CP_JS), exist_ok=True); tag = f"JCUR{os.getpid()}{int(time.time()*1000)%100000}"
    open(_CP_JS, "w").write(f'print("{tag} " + workspace.cursorPos.x + " " + workspace.cursorPos.y);')
    name = "jcur" + tag[4:]
    sid = sh("qdbus6", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.loadScript", _CP_JS, name).stdout.strip()
    sh("qdbus6", "org.kde.KWin", f"/Scripting/Script{sid}", "org.kde.kwin.Script.run"); time.sleep(0.15)
    sh("qdbus6", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.unloadScript", name)
    for _ in range(6):
        m = re.search(tag + r" (-?\d+) (-?\d+)", sh("journalctl", "--user", "-n", "80", "-o", "cat", "--since", "-10s").stdout)
        if m: return int(m.group(1)), int(m.group(2))
        time.sleep(0.1)
    return None
def _kwin_print(expr: str, timeout: float = 1.5) -> str | None:
    """Einen JS-Ausdruck in KWin auswerten (z. B. aktives Fenster) und das Ergebnis zurueckgeben."""
    os.makedirs(os.path.dirname(_CP_JS), exist_ok=True); tag = f"JKW{os.getpid()}{int(time.time()*1000)%1000000}"
    js = os.path.expanduser(f"~/.cache/jarvis-kw-{tag}.js")
    open(js, "w").write(f'print("{tag} " + ({expr}));')
    name = "jkw" + tag[3:]
    sid = sh("qdbus6", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.loadScript", js, name).stdout.strip()
    sh("qdbus6", "org.kde.KWin", f"/Scripting/Script{sid}", "org.kde.kwin.Script.run"); time.sleep(0.15)
    sh("qdbus6", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.unloadScript", name)
    try: os.remove(js)
    except OSError: pass
    t0 = time.time()
    while time.time() - t0 < timeout:
        m = re.search(tag + r" (.*)", sh("journalctl", "--user", "-n", "120", "-o", "cat", "--since", "-15s").stdout)
        if m: return m.group(1).strip()
        time.sleep(0.1)
    return None
def active_window() -> dict:
    r = _kwin_print('workspace.activeWindow ? workspace.activeWindow.resourceClass + "\\t" + workspace.activeWindow.caption : "-\\t-"') or "-\t-"
    c, _, cap = r.partition("\t")
    return {"class": c, "caption": cap}
def _flat_accel():
    try:
        for d in sh("qdbus6", "org.kde.KWin", "/org/kde/KWin/InputDevice", "org.kde.KWin.InputDeviceManager.ListPointers").stdout.split():
            P = f"/org/kde/KWin/InputDevice/{d}"
            if "ydotoold" in sh("busctl", "--user", "get-property", "org.kde.KWin", P, "org.kde.KWin.InputDevice", "name").stdout:
                sh("busctl", "--user", "set-property", "org.kde.KWin", P, "org.kde.KWin.InputDevice", "pointerAccelerationProfileFlat", "b", "true")
                sh("busctl", "--user", "set-property", "org.kde.KWin", P, "org.kde.KWin.InputDevice", "pointerAcceleration", "d", "0")
    except Exception: pass
def move_to(x: int, y: int):
    _flat_accel()
    sh("ydotool", "mousemove", "-x", "-20000", "-y", "-20000"); sh("ydotool", "mousemove", "-x", str(x), "-y", str(y))
    for _ in range(2):
        p = cursor_pos()
        if not p or (abs(p[0] - x) <= 2 and abs(p[1] - y) <= 2): break
        sh("ydotool", "mousemove", "-x", str(x - p[0]), "-y", str(y - p[1]))
    return cursor_pos()
SHOT_W = 1456
def screen(monitor=1):
    """Bildschirmfoto eines Monitors (1 = links), verkleinert, als JPEG-Base64. Koordinaten fuer Klicks beziehen sich auf DIESES Bild."""
    import base64, io
    from PIL import Image
    M = monitors(); monitor = max(1, min(len(M), int(monitor))); m = M[monitor - 1]
    p = os.path.expanduser("~/.cache/jarvis-shot.png")
    if os.path.exists(p): os.remove(p)
    sh("spectacle", "-b", "-n", "-f", "-o", p, timeout=20)
    im = Image.open(p).convert("RGB"); os.remove(p)
    ox = m["x"] - min(x["x"] for x in M); im = im.crop((ox, m["y"], ox + m["w"], m["y"] + m["h"]))
    sc = SHOT_W / m["w"]; im = im.resize((SHOT_W, round(m["h"] * sc)))
    b = io.BytesIO(); im.save(b, "JPEG", quality=70)
    cur = cursor_pos()
    return {"b64": base64.b64encode(b.getvalue()).decode(), "w": im.width, "h": im.height, "monitor": monitor, "monitors": len(M),
            "cursor": [round((cur[0] - m["x"]) * sc), round((cur[1] - m["y"]) * sc)] if cur and m["x"] <= cur[0] < m["x"] + m["w"] else None}
def _abs(monitor, x, y):
    M = monitors(); m = M[max(1, min(len(M), int(monitor))) - 1]; sc = m["w"] / SHOT_W
    return round(m["x"] + float(x) * sc), round(m["y"] + float(y) * sc)
def click(monitor, x, y, button="left", double=False):
    ax, ay = _abs(monitor, x, y); move_to(ax, ay); time.sleep(0.05)
    code = {"left": "0xC0", "right": "0xC1", "middle": "0xC2"}[button]
    sh("ydotool", "click", *(["-r", "2", "-D", "60"] if double else []), code); return f"{'Doppel' if double else ''}klick {button} bei {x},{y} (Monitor {monitor})"
def scroll(amount: int):
    sh("ydotool", "mousemove", "-w", "-x", "0", "-y", str(-int(amount))); return f"gescrollt {amount}"

# ---------- Notbetrieb-Gehirn auf der Grafikkarte (Qwen3-8B, llama.cpp Vulkan) ----------
LLM_DIR = os.path.expanduser("~/jarvis-pc/llm"); LLM_PORT = 8092; LLM_IDLE = 900
_llm = {"p": None, "last": 0.0}
def _gpu_busy() -> bool:
    try: return int(sh("nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits").stdout.strip().split()[0]) >= 60
    except Exception: return False
def _llm_up() -> bool:
    import urllib.request
    try: return urllib.request.urlopen(f"http://127.0.0.1:{LLM_PORT}/health", timeout=1).status == 200
    except Exception: return False
def _llm_start():
    if _llm["p"] and _llm["p"].poll() is None and _llm_up(): return True
    exe = os.path.join(LLM_DIR, "bin", "llama-b12387", "llama-server"); model = os.path.join(LLM_DIR, "Qwen3-8B-Q4_K_M.gguf")
    if not (os.path.exists(exe) and os.path.exists(model)): raise RuntimeError("Modell fehlt")
    _llm["p"] = subprocess.Popen([exe, "-m", model, "--host", "127.0.0.1", "--port", str(LLM_PORT), "-ngl", "99", "-c", "8192", "--jinja", "--reasoning-budget", "0", "-np", "1"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=os.path.dirname(exe))
    t0 = time.time()
    while time.time() - t0 < 60:
        if _llm_up(): return True
        if _llm["p"].poll() is not None: raise RuntimeError("llama-server beendet")
        time.sleep(0.5)
    raise RuntimeError("Start dauert zu lange")
def _llm_watch():
    while True:
        time.sleep(30)
        p = _llm["p"]
        if p and p.poll() is None and time.time() - _llm["last"] > LLM_IDLE: p.terminate(); _llm["p"] = None
import threading as _th; _th.Thread(target=_llm_watch, daemon=True).start()
def llm(a: dict):
    """Antwort vom lokalen Modell. Nicht, wenn die Grafikkarte gerade ausgelastet ist (Zocken) und das Modell noch nicht laeuft."""
    import urllib.request
    if not (_llm["p"] and _llm["p"].poll() is None) and _gpu_busy(): raise RuntimeError("Grafikkarte ausgelastet")
    _llm["last"] = time.time(); _llm_start()
    body = {"messages": [{"role": "system", "content": a.get("system", "")}, {"role": "user", "content": a["prompt"][-12000:] + " /no_think"}],
            "max_tokens": int(a.get("max_tokens", 600)), "temperature": 0.6, "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(f"http://127.0.0.1:{LLM_PORT}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    j = json.loads(urllib.request.urlopen(req, timeout=90).read())
    out = re.sub(r"<think>.*?</think>", "", j["choices"][0]["message"]["content"], flags=re.S).strip()
    _llm["last"] = time.time()
    if not a.get("stats"): return out
    tm = j.get("timings") or {}                       # echte llama.cpp-Werte fuers HUD
    return {"text": out, "tokens": (j.get("usage") or {}).get("completion_tokens") or tm.get("predicted_n"),
            "tps": tm.get("predicted_per_second"), "prompt_s": (tm.get("prompt_ms") or 0) / 1000 or None}

CODEX_BIN = shutil.which("codex") or "/usr/lib/chatgpt/resources/codex"
def _codex_env():
    env = os.environ.copy()
    for k in ("JARVIS_TOKEN", "OPENAI_API_KEY", "CODEX_ACCESS_TOKEN"): env.pop(k, None)
    return env
def _rollout(session: str):
    import glob
    L = glob.glob(os.path.expanduser(f"~/.codex/sessions/*/*/*/rollout-*{session}*.jsonl"))   # Codex-App haengt teils eine 2. ID an
    return max(L, key=os.path.getmtime) if L else None
def codex_resume(a: dict):
    """Antwort des Chefs an GENAU diese Codex-Sitzung geben (codex exec resume) und pruefen, ob Codex wirklich weiterarbeitet."""
    session, text = str(a["session"]), str(a["text"])[:2000]
    if not re.fullmatch(r"[0-9a-f-]{20,64}", session): return {"started": False, "error": "ungueltige Sitzung"}
    cwd = a.get("cwd") or os.path.expanduser("~")
    if not os.path.isdir(cwd): cwd = os.path.expanduser("~")
    roll = _rollout(session); before = os.path.getsize(roll) if roll else 0
    log = os.path.expanduser(f"~/.cache/jarvis/codex-resume-{session[:8]}.log"); os.makedirs(os.path.dirname(log), exist_ok=True)
    cmd = [CODEX_BIN, "exec", "resume", "--skip-git-repo-check", "-c", 'sandbox_mode="workspace-write"', "-c", 'approval_policy="never"', session, text]
    log_before = os.path.getsize(log) if os.path.exists(log) else 0
    with open(log, "ab") as fh:
        proc = subprocess.Popen(cmd, cwd=cwd, env=_codex_env(), stdin=subprocess.DEVNULL, stdout=fh, stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(45):                               # bis zu 45 s auf einen neuen Turn in der Sitzungsdatei warten
        time.sleep(1)
        if proc.poll() is not None and proc.returncode != 0:          # sofort gescheitert: Grund aus dem Log
            try:
                with open(log, encoding="utf-8", errors="replace") as fh: fh.seek(log_before); out = fh.read()
            except OSError: out = ""
            if "active writer" in out: return {"started": False, "error": "app_open"}     # Sitzung ist in der Codex-App offen
            if "usage" in out.lower() and "limit" in out.lower(): return {"started": False, "error": "limit"}
            return {"started": False, "error": "codex_fehler", "log": out[-300:]}
        roll = roll or _rollout(session)
        if roll and os.path.getsize(roll) > before:
            with open(roll, encoding="utf-8", errors="replace") as fh:
                fh.seek(before); new = fh.read()
            if '"task_started"' in new: return {"started": True}
            if '"usageLimitExceeded"' in new or '"rate_limit_reached' in new: return {"started": False, "error": "limit"}
    tail = ""
    try: tail = open(log, encoding="utf-8", errors="replace").read()[-300:]
    except OSError: pass
    return {"started": False, "error": "kein neuer Arbeitsschritt", "log": tail}
def codex_app_answer(a: dict):
    """Antwort ueber die Codex-App geben (wenn die App die Sitzung haelt): Sitzung per codex://threads/<id> oeffnen
    (startet die App bei Bedarf), NUR wenn das Codex-Fenster wirklich vorne ist: einfuegen + Enter. Zwischenablage
    wird wiederhergestellt. Erfolg erst, wenn in der Sitzungsdatei ein neuer Arbeitsschritt steht."""
    session, text = str(a["session"]), str(a["text"])[:2000]
    if not re.fullmatch(r"[0-9a-f-]{20,64}", session): return {"started": False, "error": "ungueltige Sitzung"}
    gui_env()
    roll = _rollout(session); before = os.path.getsize(roll) if roll else 0
    subprocess.Popen(["xdg-open", f"codex://threads/{session}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    ok = False
    for _ in range(40):                                # bis 20 s: App starten/nach vorne holen
        time.sleep(0.5)
        if active_window()["class"].lower() in ("chatgpt", "codex"): ok = True; break
    if not ok: return {"started": False, "error": "fenster", "active": active_window()["class"]}
    time.sleep(2.0)                                    # Sitzung laden, Eingabefeld bekommt den Fokus
    if active_window()["class"].lower() not in ("chatgpt", "codex"): return {"started": False, "error": "fenster"}
    try: old_clip = sh("wl-paste", "-n", "-t", "text").stdout      # nur Text sichern, bleibt lokal, wird gleich zurueckgelegt
    except Exception: old_clip = ""
    type_text(text); time.sleep(0.4)
    if active_window()["class"].lower() not in ("chatgpt", "codex"):        # Fokus verloren -> nicht abschicken
        return {"started": False, "error": "fenster"}
    key("enter")
    time.sleep(0.3)
    if old_clip: clip_set(old_clip)
    for _ in range(30):                                # bis 30 s auf den neuen Arbeitsschritt warten
        time.sleep(1)
        roll = roll or _rollout(session)
        if roll and os.path.getsize(roll) > before:
            with open(roll, encoding="utf-8", errors="replace") as fh:
                fh.seek(before); new = fh.read()
            if '"task_started"' in new or '"user_message"' in new: return {"started": True, "via": "app"}
    return {"started": False, "error": "kein neuer Arbeitsschritt (Eingabefeld hatte evtl. keinen Fokus)"}
def codex_limits(a: dict):
    """Echter Limit-Stand ueber Codex' App-Server (account/rateLimits/read)."""
    p = subprocess.Popen([CODEX_BIN, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=_codex_env(), text=True, start_new_session=True)
    def rpc(i, method, params=None):
        p.stdin.write(json.dumps({"id": i, "method": method, "params": params or {}}) + "\n"); p.stdin.flush()
        t0 = time.time()
        while time.time() - t0 < 20:
            line = p.stdout.readline()
            if not line: break
            m = json.loads(line)
            if m.get("id") == i: return m.get("result") or {"error": m.get("error")}
        return {"error": "timeout"}
    try:
        rpc(1, "initialize", {"clientInfo": {"name": "jarvis", "version": "1.0"}, "capabilities": {"experimentalApi": True}})
        p.stdin.write(json.dumps({"method": "initialized"}) + "\n"); p.stdin.flush()
        return rpc(2, "account/rateLimits/read")
    finally:
        try: p.kill()
        except Exception: pass
_POWER = {"timer": None, "cmd": ""}
def session_power(kind: str) -> bool:
    """Neustart/Ausschalten zuverlaessig: 'sudo -n systemctl reboot|poweroff' (enge sudo-Regel nur fuer diese zwei Befehle).
    Vorher hat Jarvis schon nach Ja gefragt und offene Arbeit genannt. Ohne Regel: plain systemctl (geht nur in der aktiven Sitzung)."""
    act = "reboot" if kind == "reboot" else "poweroff"
    r = subprocess.run(["sudo", "-n", "/usr/bin/systemctl", act], capture_output=True, text=True)
    if r.returncode == 0: return True
    return subprocess.run(["systemctl", act], capture_output=True).returncode == 0
def busy() -> list:
    """Was beim Ausschalten verloren gehen koennte: laufende Codex-Arbeit, Spiele, offene Editoren (echte Prozesse/Dateien)."""
    import glob
    out = []
    L = glob.glob(os.path.expanduser("~/.codex/sessions/*/*/*/rollout-*.jsonl"))
    if any(time.time() - os.path.getmtime(f) < 120 for f in L): out.append("Codex arbeitet gerade")
    ps = sh("ps", "-eo", "comm=").stdout.split()
    names = {"kate": "Kate", "kwrite": "KWrite", "code": "VS Code", "codium": "VSCodium", "gimp": "GIMP", "blender": "Blender", "libreoffice": "LibreOffice",
             "soffice.bin": "LibreOffice", "obs": "OBS", "java": "Minecraft/Java", "steam": "Steam", "kdenlive": "Kdenlive"}
    for p_, n in names.items():
        if p_ in ps and n not in out: out.append(n)
    if any(x.endswith(".exe") or x in ("wine", "wineserver", "proton") for x in ps): out.append("ein Spiel (Proton/Wine)")
    return out
def power(a: dict):
    cmd = a.get("cmd")
    if cmd == "lock":
        r = sh("loginctl", "lock-session")
        if r.returncode: sh("qdbus6", "org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver.Lock")
        return {"done": "locked"}
    if cmd == "busy": return {"busy": busy()}
    if cmd == "cancel":
        t = _POWER["timer"]
        if t: t.cancel(); _POWER.update(timer=None, cmd=""); return {"done": "cancelled"}
        return {"done": "nothing"}
    if cmd in ("shutdown", "reboot"):
        import threading
        if _POWER["timer"]: _POWER["timer"].cancel()
        delay = max(10, min(600, int(a.get("delay", 60))))
        t = threading.Timer(delay, lambda: session_power(cmd))
        t.daemon = True; t.start(); _POWER.update(timer=t, cmd=cmd)
        try: sh("notify-send", "-u", "critical", "Jarvis", ("Herunterfahren" if cmd == "shutdown" else "Neustart") + f" in {delay} Sekunden. „Abbrechen“ sagen oder schreiben stoppt es.")
        except Exception: pass
        return {"scheduled": cmd, "delay": delay}
    return {"error": "unbekannt"}
def netinfo(a: dict):
    """MAC/IP der kabelgebundenen Hauptverbindung (fuer Wake-on-LAN vom Server)."""
    r = sh("ip", "-o", "route", "get", "1.1.1.1").stdout.split()
    dev = r[r.index("dev") + 1] if "dev" in r else ""
    wired = [d for d in os.listdir("/sys/class/net") if d.startswith(("en", "eth"))]
    dev = dev if dev in wired else (wired[0] if wired else dev)
    mac = open(f"/sys/class/net/{dev}/address").read().strip() if dev else ""
    return {"dev": dev, "mac": mac}
def boot_entries(a: dict = None):
    """UEFI-Booteintraege (efibootmgr, ohne Root lesbar) -> {name: nummer}. Windows = erster 'Windows Boot Manager'."""
    out = {}
    for line in sh("efibootmgr").stdout.splitlines():
        m = re.match(r"Boot([0-9A-F]{4})\*?\s+(.+?)\t", line + "\t")
        if m and m.group(2) not in out: out[m.group(2).strip()] = m.group(1)
    return out
def boot_os(a: dict):
    """Naechsten Start auf ein festes System setzen (Hilfsprogramm jarvis-bootnext, root, sudo ohne Passwort) und neu starten.
    Ziele: arch, windows, xp, macos."""
    key = str(a.get("os", "")).lower()
    if key not in ("arch", "windows", "xp", "macos"): return {"ok": False, "error": "unbekanntes System"}
    helper = "/usr/local/bin/jarvis-bootnext"
    if os.path.exists(helper):
        r = subprocess.run(["sudo", "-n", helper, key], capture_output=True, text=True)
    elif key == "windows":
        r = subprocess.run(["sudo", "-n", "/usr/bin/efibootmgr", "--bootnext", "0000"], capture_output=True, text=True)
    else:
        return {"ok": False, "error": "Hilfsprogramm jarvis-bootnext fehlt"}
    if r.returncode != 0:
        err = (r.stderr or r.stdout or "").strip()
        return {"ok": False, "error": "sudo-Regel fehlt" if "password" in err.lower() or "passwort" in err.lower() else err[:200]}
    if a.get("reboot", True):
        import threading
        threading.Timer(int(a.get("delay", 8)), lambda: session_power("reboot")).start()
    return {"ok": True, "info": (r.stdout or "").strip()[:80]}

def activity(a: dict = None):
    """Was macht der Chef gerade am PC? Nur echte Prozesse: ein Programm-Argument, das eine echte Datei in einem
    Steam-Spielordner ist (steamapps/common/<Spiel>/…), Minecraft (Java mit net.minecraft), Coding (Editor laeuft oder
    Codex hat in den letzten 2 Minuten gearbeitet). Leicht: liest nur /proc."""
    import glob
    SKIP = ("Proton", "Steamworks", "SteamLinuxRuntime", "Steam Linux Runtime")
    game, coding = "", False
    for d in glob.glob("/proc/[0-9]*/cmdline"):
        try: argv = [x.decode(errors="replace") for x in open(d, "rb").read().split(b"\0") if x]
        except OSError: continue
        if not argv: continue
        exe = os.path.basename(argv[0])
        for arg in argv[:4]:
            m = re.search(r"/steamapps/common/([^/]+)/", arg)
            if m and not m.group(1).startswith(SKIP) and os.path.isfile(arg):
                game = game or m.group(1); break
        if not game and exe == "java" and any("net.minecraft" in x for x in argv): game = "Minecraft"
        if exe in ("code", "codium", "kate", "idea", "pycharm", "nvim", "zed"): coding = True
    L = glob.glob(os.path.expanduser("~/.codex/sessions/*/*/*/rollout-*.jsonl"))
    if any(time.time() - os.path.getmtime(f) < 120 for f in L): coding = True
    return {"gaming": game, "coding": coding}
DL_CATS = {"Bilder": "jpg jpeg png gif webp heic bmp svg icns tif tiff avif", "Videos": "mp4 mkv webm mov avi m4v",
           "Musik": "mp3 flac wav ogg m4a opus aac", "Dokumente": "pdf doc docx odt xls xlsx ods ppt pptx odp txt md csv rtf epub log",
           "Archive": "zip 7z rar tar gz xz bz2 zst tgz", "Programme": "deb rpm appimage exe msi dmg pkg flatpakref run sh",
           "Abbilder": "iso img", "Code": "py js ts json html css java c cpp h rs go kt"}
DL_EXT = {e: c for c, es in DL_CATS.items() for e in es.split()}
DL_UNDO = os.path.expanduser("~/.config/jarvis/downloads_undo.json")
def _dl_dir():
    r = sh("xdg-user-dir", "DOWNLOAD"); d = r.stdout.strip() if r.returncode == 0 else ""
    return d if d and os.path.isdir(d) else os.path.expanduser("~/Downloads")
def _dl_plan():
    d = _dl_dir(); plan = []
    for name in sorted(os.listdir(d)):
        src = os.path.join(d, name)
        if name.startswith(".") or not os.path.isfile(src) or os.path.islink(src): continue
        if name.endswith((".part", ".crdownload", ".download", ".tmp")): continue                 # laeuft noch
        if time.time() - os.path.getmtime(src) < 86400: continue                                  # juenger als 1 Tag: liegen lassen
        cat = DL_EXT.get(name.rsplit(".", 1)[-1].lower()) if "." in name else None
        if cat: plan.append((src, os.path.join(d, cat, name), cat))                               # Unbekanntes bleibt liegen
    return d, plan
def downloads(a: dict):
    """Download-Ordner aufraeumen: 'plan' (nur zaehlen), 'apply' (verschieben in Unterordner, mit Rueckgaengig-Protokoll), 'undo'."""
    import json, shutil, collections
    cmd = a.get("cmd", "plan")
    if cmd == "undo":
        try: log = json.load(open(DL_UNDO))
        except (OSError, ValueError): return {"undone": 0, "missing": 0}
        back = miss = 0
        for src, dst in reversed(log.get("moves", [])):
            if os.path.exists(dst) and not os.path.exists(src): shutil.move(dst, src); back += 1
            else: miss += 1
        os.remove(DL_UNDO)
        for cat in DL_CATS:                                                    # leer gewordene Kategorie-Ordner wieder weg
            p_ = os.path.join(_dl_dir(), cat)
            if os.path.isdir(p_) and not os.listdir(p_): os.rmdir(p_)
        return {"undone": back, "missing": miss}
    d, plan = _dl_plan()
    counts = dict(collections.Counter(c for _, _, c in plan))
    left = len([n for n in os.listdir(d) if os.path.isfile(os.path.join(d, n)) and not n.startswith(".")]) - len(plan)
    if cmd == "plan": return {"dir": os.path.basename(d), "counts": counts, "total": len(plan), "stay": left}
    moves = []
    for src, dst, _ in plan:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        base, ext = os.path.splitext(dst); k = 2
        while os.path.exists(dst): dst = f"{base} ({k}){ext}"; k += 1                             # nie ueberschreiben
        shutil.move(src, dst); moves.append((src, dst))
    os.makedirs(os.path.dirname(DL_UNDO), exist_ok=True)
    json.dump({"t": time.time(), "moves": moves}, open(DL_UNDO, "w"))
    return {"moved": len(moves), "counts": counts, "stay": left}
def clipboard(a: dict):
    """Gemeinsame Zwischenablage: 'get' liest Text (max. 4000 Zeichen), 'set' legt Text ab (wl-clipboard)."""
    gui_env()
    if a.get("cmd") == "set":
        t = str(a.get("text", ""))[:20000]
        p = subprocess.Popen(["wl-copy"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        p.communicate(t.encode(), timeout=5)
        return {"ok": p.returncode == 0, "chars": len(t)}
    types = sh("wl-paste", "--list-types").stdout.split()
    if not any(x.startswith("text/") or x in ("UTF8_STRING", "STRING", "TEXT") for x in types):
        return {"text": "", "kind": "image" if any(x.startswith("image/") for x in types) else "leer"}
    r = sh("wl-paste", "--no-newline", "--type", "text")
    return {"text": r.stdout[:4000], "cut": len(r.stdout) > 4000, "kind": "text"}
def latest_file(a: dict):
    """Neueste fertige Datei im Download-Ordner (auch in den Kategorie-Unterordnern) als Base64, max. 15 MB."""
    import base64
    d = _dl_dir(); best = None
    for root, dirs, files in os.walk(d):
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        for n in files:
            if n.startswith(".") or n.endswith((".part", ".crdownload", ".download", ".tmp")): continue
            p_ = os.path.join(root, n)
            if os.path.isfile(p_) and (best is None or os.path.getmtime(p_) > os.path.getmtime(best)): best = p_
    if not best: return {"error": "leer"}
    size = os.path.getsize(best)
    if size > 15 * 1024 * 1024: return {"error": "zu groß", "name": os.path.basename(best), "size": size}
    return {"name": os.path.basename(best), "size": size, "b64": base64.b64encode(open(best, "rb").read()).decode()}
ACTIONS = {"llm": llm, "sysinfo": lambda a: sysinfo(), "screen": lambda a: screen(a.get("monitor", 1)), "click": lambda a: click(a.get("monitor", 1), a["x"], a["y"], a.get("button", "left"), bool(a.get("double"))), "move": lambda a: move_to(*_abs(a.get("monitor", 1), a["x"], a["y"])), "scroll": lambda a: scroll(a["amount"]), "spotify": spotify, "news": lambda a: news(bool(a["on"])), "google_reauth": lambda a: google_reauth(), "voice_code": lambda a: voice_code(a["project"], a["task"]), "workspaces": lambda a: workspaces(a["plan"], a.get("dry", False)), "gestures": lambda a: gestures(bool(a["on"]), a.get("mode", "mouse")), "desktop": lambda a: desktop_set(int(a["n"])), "desktop_step": lambda a: desktop_step(int(a["delta"])), "open_app": lambda a: open_app(a["name"]), "codex_resume": codex_resume, "codex_app_answer": codex_app_answer, "codex_limits": codex_limits, "power": power, "netinfo": netinfo, "boot_os": boot_os, "boot_entries": boot_entries, "activity": activity, "downloads": downloads, "clipboard": clipboard, "latest_file": latest_file,
           "open_url": lambda a: open_url(a["url"]), "screenshot": lambda a: screenshot(a.get("mode", "full")), "volume": lambda a: volume(a.get("pct"), a.get("delta"), a.get("mute")),
           "media": lambda a: media(a["cmd"]), "type": lambda a: type_text(a["text"]), "key": lambda a: key(a["combo"]), "shell_ro": lambda a: run_readonly(a["cmd"])}
def do(action: str, args: dict):
    gui_env()
    try: return {"ok": True, "result": ACTIONS[action](args)}
    except Exception as e: return {"ok": False, "error": str(e)[:200]}
if __name__ == "__main__":
    import sys; print(json.dumps(do(sys.argv[1], json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}), ensure_ascii=False))
