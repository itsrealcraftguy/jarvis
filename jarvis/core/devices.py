"""Device Radar: echter Status aller Jarvis-Geraete und -Dienste (nichts geschaetzt, nichts erfunden).
Jeder Eintrag: id, name, kind, status (ok|warn|off|setup), detail, metrics{...}, seen (Unix-Zeit der letzten echten Meldung)."""
import os, shutil, subprocess, time

import httpx

from jarvis.core import state


def _svc(name: str) -> bool:
    try: return subprocess.run(["systemctl", "is-active", name], capture_output=True, text=True, timeout=3).stdout.strip() == "active"
    except Exception: return False


def _get(url: str, headers=None, timeout=3):
    try: return httpx.get(url, headers=headers or {}, timeout=timeout).json()
    except Exception: return None


def server() -> dict:
    load = os.getloadavg()[0]; cores = os.cpu_count() or 1
    mem = {}
    for line in open("/proc/meminfo"):
        k, v = line.split(":", 1); mem[k] = int(v.split()[0])
    ram_used = (mem["MemTotal"] - mem["MemAvailable"]) / 1048576; ram_tot = mem["MemTotal"] / 1048576
    du = shutil.disk_usage("/"); up = float(open("/proc/uptime").read().split()[0]) / 3600
    disk = du.used / du.total * 100
    st = "warn" if disk > 90 or ram_used / ram_tot > 0.92 or load / cores > 1.5 else "ok"
    try:
        from jarvis.core import tasks; running = len([t for t in tasks._all() if t.get("status") in ("laeuft", "läuft", "running")])
    except Exception: running = 0
    return {"id": "server", "name": "Jarvis-Server", "kind": "server", "status": st, "seen": time.time(),
            "detail": f"Last {load:.2f} · RAM {ram_used:.1f}/{ram_tot:.1f} GB · Platte {disk:.0f} %",
            "metrics": {"cpu_load": round(load / cores * 100), "ram_pct": round(ram_used / ram_tot * 100), "disk_pct": round(disk), "uptime_h": round(up, 1), "tasks": running}}


def collect(clients: dict) -> list[dict]:
    out = [server()]
    tok = {"Authorization": "Bearer " + os.environ.get("INTERNAL_TOKEN", "")}
    # PC
    pl = state.get("pc_last") or {}; i = pl.get("i") or {}; online = "pc" in clients
    g = i.get("gpu") or {}
    m = {"cpu_pct": i.get("cpu_pct"), "cpu_temp": i.get("cpu_temp"), "ram_pct": round(i["ram_used_gb"] / i["ram_total_gb"] * 100) if i.get("ram_total_gb") else None,
         "gpu_pct": g.get("util"), "gpu_temp": g.get("temp"), "vram_pct": round(g["vram_used_mb"] / g["vram_total_mb"] * 100) if g.get("vram_total_mb") else None}
    hot = (i.get("cpu_temp") or 0) > 90 or (g.get("temp") or 0) > 85
    out.append({"id": "pc", "name": "PC", "kind": "pc", "status": ("warn" if hot else "ok") if online else "off", "seen": pl.get("ts", 0) if pl else 0,
                "detail": ("verbunden" if online else "aus oder nicht verbunden") + (f" · CPU {m['cpu_pct']} % · GPU {m['gpu_pct']} %" if online and m["cpu_pct"] is not None else ""),
                "metrics": {k: v for k, v in m.items() if v is not None} if online else {}})
    # Handy
    try:
        from jarvis.integrations import presence
        ps = presence.status()
    except Exception:
        ps = {}
    loc = state.get("loc_last"); batt = loc[5] if loc and len(loc) > 5 and loc[5] is not None else None
    fresh = bool(loc) and time.time() - loc[2] < 3 * 3600
    home = ps.get("home")
    out.append({"id": "phone", "name": "Handy", "kind": "phone", "status": "ok" if (ps.get("enabled") or fresh) else "setup",
                "seen": max(ps.get("last_seen", 0) or 0, loc[2] if loc else 0),
                "detail": ("zu Hause (WLAN)" if home else "unterwegs (nicht im Heim-WLAN)" if home is False else "Anwesenheit unbekannt") + (f" · Akku {batt} %" if batt is not None and fresh else " · Akku: OwnTracks sendet gerade nicht"),
                "metrics": {"battery": batt} if batt is not None and fresh else {}})
    # Echo
    out.append({"id": "echo", "name": "Echo Show", "kind": "display", "status": "ok" if "echo" in clients else "off", "seen": time.time() if "echo" in clients else 0,
                "detail": "verbunden" if "echo" in clients else "aus oder nicht verbunden", "metrics": {}})
    # Desktop-Clients (eigenes OS/Windows/Web) – nur echte Verbindungen
    for k in clients:
        if k not in ("pc", "echo"):
            out.append({"id": "client:" + k, "name": k, "kind": "client", "status": "ok", "seen": time.time(), "detail": "verbunden", "metrics": {}})
    # Telefon
    ph = _get("http://127.0.0.1:8081/status")
    out.append({"id": "sip", "name": "Telefon (FRITZ!Box)", "kind": "phone_line", "status": "ok" if ph and ph.get("reg") == "OK" else "warn" if ph else "off",
                "seen": time.time() if ph else 0, "detail": "angemeldet" if ph and ph.get("reg") == "OK" else "nicht angemeldet" if ph else "Dienst antwortet nicht", "metrics": {}})
    # WhatsApp
    for port, name in ((8082, "WhatsApp (Ihr Konto)"), (8083, "WhatsApp (Jarvis)")):
        w = _get(f"http://127.0.0.1:{port}/status", tok)
        out.append({"id": f"wa{port}", "name": name, "kind": "messenger", "status": "ok" if w and w.get("connected") else "warn" if w else "off",
                    "seen": time.time() if w else 0, "detail": "verbunden" if w and w.get("connected") else "getrennt" if w else "Dienst antwortet nicht", "metrics": {}})
    # KI und Stimme
    try:
        from jarvis.brain import codex_bridge
        lt = codex_bridge.limit_text()
        out.append({"id": "chatgpt", "name": "ChatGPT", "kind": "ai", "status": "warn" if lt else ("ok" if codex_bridge.configured() else "setup"), "seen": time.time(),
                    "detail": lt or ("bereit" if codex_bridge.configured() else "Anmeldung fehlt"), "metrics": {}})
    except Exception: pass
    try:
        from jarvis.brain import omniroute
        o = omniroute.status()
        out.append({"id": "omniroute", "name": "OmniRoute", "kind": "ai", "status": "ok" if o["running"] and o["key"] else "setup" if o["running"] else "off",
                    "seen": time.time(), "detail": "Ausweichweg aktiv" if o["running"] and o["key"] else "läuft, Anbieter/Schlüssel fehlen" if o["running"] else "nicht erreichbar", "metrics": {}})
    except Exception: pass
    out.append({"id": "piper", "name": "Lokale Stimme", "kind": "ai", "status": "ok" if _svc("jarvis-piper") else "off", "seen": time.time(),
                "detail": "bereit (Piper)" if _svc("jarvis-piper") else "aus", "metrics": {}})
    ws = float(state.get("watch_seen") or 0)            # letzte Meldungs-Abfrage der Uhr-App (Long-Poll ~1/Min)
    age = time.time() - ws if ws else None
    if age is None: wst, wdet = "setup", "Uhr-App noch nie verbunden"
    elif age < 180: wst, wdet = "ok", "verbunden · Meldungen + Red Alert aktiv"
    elif age < 3600: wst, wdet = "warn", f"zuletzt vor {int(age // 60)} Min (Uhr schläft oder kein WLAN)"
    else: wst, wdet = "off", "nicht verbunden (aus, kein WLAN oder Akku leer)"
    out.append({"id": "watch", "name": "Galaxy Watch", "kind": "watch", "status": wst, "seen": ws, "detail": wdet, "metrics": {}})
    return out
