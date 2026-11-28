"""PC-Steuerung unter KDE Plasma/Wayland: KWin-DBus, ydotool, wl-clipboard, spectacle, wpctl, playerctl."""
import json, os, re, shlex, subprocess, tempfile, time
SAFE_APPS = {"firefox": "firefox", "dolphin": "org.kde.dolphin", "konsole": "org.kde.konsole", "spotify": "spotify", "discord": "discord",
             "claude": "claude-desktop", "einstellungen": "systemsettings", "spectacle": "org.kde.spectacle", "kate": "org.kde.kate"}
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
    subprocess.Popen(["gtk-launch", SAFE_APPS[key]], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); return f"{name} gestartet"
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
def type_text(text: str):
    """Diktat: Text ueber Zwischenablage + Strg+V (robust fuer Umlaute)."""
    sh("wl-copy", inp=text); time.sleep(0.05)
    sh("ydotool", "key", "29:1", "47:1", "47:0", "29:0"); return f"{len(text)} Zeichen getippt"
def key(combo: str):
    codes = {"enter": 28, "tab": 15, "esc": 1, "backspace": 14, "ctrl": 29, "alt": 56, "shift": 42, "super": 125, "space": 57, "left": 105, "right": 106, "up": 103, "down": 108, "f5": 63}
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
    if not d: return f"Ich finde keinen Ordner für {project}, Boss. Leg ihn bitte unter Projekte an oder sag mir den Pfad."
    if not os.path.exists(os.path.expanduser("~/.local/bin/claude")): return "Claude Code ist auf dem PC nicht installiert, Boss."
    subprocess.Popen(["konsole", "-e", os.path.expanduser("~/jarvis-pc/gv/bin/python"), os.path.expanduser("~/jarvis-pc/app/vc_runner.py"), d, task], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
def gestures(on: bool):
    global _gest
    if on and (_gest is None or _gest.poll() is not None):
        _gest = subprocess.Popen([os.path.expanduser("~/jarvis-pc/gv/bin/python"), os.path.expanduser("~/jarvis-pc/app/gestures.py")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return "an"
    if not on and _gest is not None and _gest.poll() is None: _gest.terminate(); _gest = None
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
    elif not running: return {"running": False}
    elif cmd in ("play", "pause", "next", "previous", "play-pause"): sh(*P, cmd); time.sleep(0.6)
    elif cmd == "volume": sh(*P, "volume", str(max(0.0, min(1.0, float(a["value"])))))
    elif cmd == "volstep":
        cur = float(sh(*P, "volume").stdout.strip() or 0.5); sh(*P, "volume", str(max(0.0, min(1.0, cur + float(a["delta"])))))
    md = sh(*P, "metadata", "--format", "{{artist}}|{{title}}|{{status}}").stdout.strip().split("|")
    vol = sh(*P, "volume").stdout.strip()
    return {"running": True, "artist": md[0] if md else "", "title": md[1] if len(md) > 1 else "", "status": md[2] if len(md) > 2 else "", "volume": vol}
ACTIONS = {"spotify": spotify, "news": lambda a: news(bool(a["on"])), "google_reauth": lambda a: google_reauth(), "voice_code": lambda a: voice_code(a["project"], a["task"]), "workspaces": lambda a: workspaces(a["plan"], a.get("dry", False)), "gestures": lambda a: gestures(bool(a["on"])), "desktop": lambda a: desktop_set(int(a["n"])), "desktop_step": lambda a: desktop_step(int(a["delta"])), "open_app": lambda a: open_app(a["name"]),
           "open_url": lambda a: open_url(a["url"]), "screenshot": lambda a: screenshot(a.get("mode", "full")), "volume": lambda a: volume(a.get("pct"), a.get("delta"), a.get("mute")),
           "media": lambda a: media(a["cmd"]), "type": lambda a: type_text(a["text"]), "key": lambda a: key(a["combo"]), "shell_ro": lambda a: run_readonly(a["cmd"])}
def do(action: str, args: dict):
    try: return {"ok": True, "result": ACTIONS[action](args)}
    except Exception as e: return {"ok": False, "error": str(e)[:200]}
if __name__ == "__main__":
    import sys; print(json.dumps(do(sys.argv[1], json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}), ensure_ascii=False))
