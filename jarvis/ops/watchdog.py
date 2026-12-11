"""Alle 2 Min: alle Systeme pruefen. Dienste neu starten; nach 2 Fehlschlaegen hintereinander kurz melden, bei Erholung Entwarnung.
Meldungen gehen ueber Jarvis' WhatsApp (faellt das aus: Telegram). Zustand in /var/lib/jarvis/wd.json."""
import json, os, shutil, socket, subprocess, time, httpx
from jarvis.core import notify
from jarvis.core.config import DATA
SERVICES = ["jarvis-core", "jarvis-telegram", "jarvis-phone", "jarvis-whatsapp", "jarvis-wabot", "jarvis-omniroute", "jarvis-piper"]
NICE = {"jarvis-core": "Mein Kern", "jarvis-telegram": "Telegram", "jarvis-phone": "Das Telefon", "jarvis-whatsapp": "WhatsApp (dein Konto)", "jarvis-wabot": "Mein WhatsApp", "jarvis-omniroute": "OmniRoute", "jarvis-piper": "Die lokale Stimme"}
F = DATA / "wd.json"
def _load_env():                                   # der Timer-Dienst bekommt /etc/jarvis/.env nicht mit -> selbst lesen
    try:
        for l in open("/etc/jarvis/.env"):
            if "=" in l and not l.startswith("#"): k, v = l.rstrip("\n").split("=", 1); os.environ.setdefault(k, v)
    except Exception: pass
_load_env()
def sh(*a): return subprocess.run(a, capture_output=True, text=True).stdout.strip()
def _tok(): return {"Authorization": "Bearer " + os.environ.get("INTERNAL_TOKEN", "")}

def checks(st) -> dict:
    """-> {name: fehlertext oder None}"""
    out = {}
    for s in SERVICES:
        if sh("systemctl", "is-active", s) != "active":
            subprocess.run(["sudo", "-n", "systemctl", "restart", s], capture_output=True)
            out[NICE[s]] = "ist abgestürzt (ich starte neu)"
        else: out[NICE[s]] = None
    health = {}
    try: health = httpx.get("http://127.0.0.1:8080/health", timeout=6).json(); out["Mein Kern"] = out["Mein Kern"] or (None if health.get("ok") else "meldet einen Fehler")
    except Exception:
        out["Mein Kern"] = "antwortet nicht"; subprocess.run(["sudo", "-n", "systemctl", "restart", "jarvis-core"], capture_output=True)
    try:
        ph = httpx.get("http://127.0.0.1:8081/status", timeout=4).json()
        out["Das Telefon"] = out["Das Telefon"] or (None if ph.get("reg") == "OK" else "ist nicht bei der FRITZ!Box angemeldet")
    except Exception: pass
    for port, name in ((8082, "WhatsApp (dein Konto)"), (8083, "Mein WhatsApp")):
        try:
            c = httpx.get(f"http://127.0.0.1:{port}/status", headers=_tok(), timeout=5).json().get("connected")
            out[name] = out[name] or (None if c else "ist getrennt")
        except Exception: out[name] = out[name] or "antwortet nicht"
    try: socket.create_connection(("1.1.1.1", 443), timeout=5).close(); out["Das Internet"] = None
    except Exception: out["Das Internet"] = "ist weg"
    try:
        from jarvis.integrations import lights
        import urllib.request; urllib.request.urlopen(lights.CCU.rsplit(":", 1)[0] + ":8181/", timeout=5); out["Die Lampen-Zentrale (Homematic)"] = None
    except Exception as e: out["Die Lampen-Zentrale (Homematic)"] = None if "HTTP Error" in str(e) else "ist nicht erreichbar"
    try:
        from jarvis.integrations import google
        google.cal().calendarList().list(maxResults=1).execute(); out["Google (Kalender/Mail)"] = None
    except Exception as e: out["Google (Kalender/Mail)"] = "geht nicht (Anmeldung abgelaufen?)" if ("invalid_grant" in str(e) or "401" in str(e)) else None
    try:
        b = sorted((DATA.parent.parent / "backups" / "jarvis").glob("jarvis-*.tar.zst"))
        age = (time.time() - b[-1].stat().st_mtime) / 3600 if b else 999
        out["Das Backup"] = None if age < 30 else f"ist {age:.0f} Stunden alt"
    except Exception: pass
    du = shutil.disk_usage("/"); pct = du.used / du.total * 100
    out["Die Festplatte"] = None if pct < 90 else f"ist {pct:.0f} % voll"
    try:
        from jarvis.brain import codex_bridge
        if not codex_bridge.configured(): out["ChatGPT"] = "Anmeldung fehlt"
        else:
            d = codex_bridge.limit_info()
            if d and not d.get("cleared") and time.time() >= float(d.get("until") or 0):
                try:                                    # Sperrzeit vorbei -> bei ChatGPT nachfragen, nicht raten
                    import asyncio; asyncio.run(asyncio.wait_for(codex_bridge.verify_available(), 45))
                except Exception: pass
                d = codex_bridge.limit_info()
            limited = bool(d) and not d.get("cleared")
            out["ChatGPT"] = f"Kontingent ist leer ({codex_bridge.limit_text()}). Bis dahin antworte ich im Notbetrieb" if limited else None
    except Exception: pass
    try:
        from jarvis.voice import eleven
        if eleven._key():
            left = 10000 - eleven.used()
            out["ElevenLabs-Stimme"] = f"hat nur noch {left} Zeichen, danach alte Stimme" if left < 1500 else None
    except Exception: pass
    return out

CRITICAL = {"Mein Kern", "Das Telefon", "WhatsApp (dein Konto)", "Mein WhatsApp", "Das Internet", "Die Festplatte"}
FIX = {
    "Mein Kern": "Ich starte den Kern automatisch neu. Bleibt er weg: in Proxmox die VM 110 prüfen.",
    "Das Telefon": "Ich starte den Telefondienst neu. Bleibt es: in der FRITZ!Box das IP-Telefon „Jarvis“ prüfen.",
    "WhatsApp (dein Konto)": "Ich verbinde neu. Bleibt es getrennt: „WhatsApp koppeln“.",
    "Mein WhatsApp": "Ich verbinde neu. Bleibt es getrennt: „WhatsApp koppeln“ für die Jarvis-Nummer.",
    "Das Internet": "Router und Leitung prüfen. Lokales läuft weiter (Licht, Timer, Notbetrieb-KI auf der Grafikkarte).",
    "Die Festplatte": "Alte Backups und Logs auf der Jarvis-VM aufräumen oder die Platte in Proxmox vergrößern.",
}

def _red_alert(st, now):
    """Kritische Probleme (2x hintereinander) an den Kern melden, nur bei Aenderung. Der Kern zeigt sie als Red Alert im HUD."""
    items = [{"name": n, "err": b["err"], "since": b["since"], "fix": FIX.get(n, "")} for n, b in st["bad"].items() if n in CRITICAL and b.get("n", 0) >= 2]
    sig = "|".join(sorted(f"{i['name']}:{i['err']}" for i in items))
    if sig == st.get("red_sig"): return
    try:
        r = httpx.post("http://127.0.0.1:8080/api/redalert", json={"items": items}, headers={"Authorization": "Bearer " + os.environ.get("INTERNAL_TOKEN", "")}, timeout=5)
        if r.status_code == 200: st["red_sig"] = sig
    except Exception: pass

def _ago(sec):
    m = int(sec // 60); return f"{m} Min" if m < 90 else f"{m // 60} Std"

def main():
    st = json.loads(F.read_text()) if F.exists() else {}
    st.setdefault("bad", {}); st.setdefault("alerted", {}); now = time.time()
    try: res = checks(st)
    except Exception as e: res = {}; print("checks:", e)
    for name, err in res.items():
        b = st["bad"].get(name)
        if err:
            if not b: st["bad"][name] = {"since": now, "n": 1, "err": err}; continue
            b["n"] += 1; b["err"] = err
            if b["n"] >= 2 and not st["alerted"].get(name):
                st["alerted"][name] = now
                try: notify.text(f"⚠️ {name} {err}.", urgent=name in CRITICAL)
                except Exception: pass
        elif b:
            if st["alerted"].get(name):
                try: notify.text(f"✅ {name} läuft wieder (war {_ago(now - b['since'])} weg).")
                except Exception: pass
            st["bad"].pop(name, None); st["alerted"].pop(name, None)
    _red_alert(st, now)
    F.write_text(json.dumps(st))
if __name__ == "__main__": main()
