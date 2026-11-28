"""Alle 2 Min: Dienste/Health pruefen, neu starten, Telegram bei Problemen, Anruf bei laengerem Totalausfall. Zustand in /var/lib/jarvis/wd.json."""
import json, shutil, subprocess, time, httpx
from jarvis.core import notify
from jarvis.core.config import DATA
SERVICES = ["jarvis-core", "jarvis-telegram", "jarvis-phone"]
RESTARTABLE = {"jarvis-core", "jarvis-telegram", "jarvis-phone"}
F = DATA / "wd.json"
def sh(*a): return subprocess.run(a, capture_output=True, text=True).stdout.strip()
def main():
    st = json.loads(F.read_text()) if F.exists() else {"fails": {}, "alerted": {}, "down_since": {}}
    st.setdefault("down_since", {}); problems = []; now = time.time()
    for s in SERVICES:
        if sh("systemctl", "is-active", s) != "active":
            n = st["fails"].get(s, 0) + 1; st["fails"][s] = n; st["down_since"].setdefault(s, now)
            if s in RESTARTABLE: subprocess.run(["sudo", "systemctl", "restart", s])
            problems.append(f"{s} war aus (Neustart {n})")
            if n >= 3 and now - st["down_since"][s] > 600: problems.append(f"{s} laeuft trotz Neustarts seit ueber 10 Minuten nicht")
        else: st["fails"][s] = 0; st["down_since"].pop(s, None)
    health = {}
    try:
        health = httpx.get("http://127.0.0.1:8080/health", timeout=5).json()
        if not health.get("ok"): problems.append("Core-Health nicht ok")
    except Exception:
        problems.append("Core antwortet nicht"); subprocess.run(["sudo", "systemctl", "restart", "jarvis-core"])
    try:
        ph = httpx.get("http://127.0.0.1:8081/status", timeout=4).json()
        if ph.get("reg") != "OK": problems.append(f"Telefon nicht bei der FRITZ!Box angemeldet ({ph.get('reg')})")
    except Exception: pass
    if health and "echo" not in health.get("clients", []) and now - st.get("echo_seen", now) > 900: problems.append("Echo Show ist seit ueber 15 Minuten nicht verbunden")
    if health and "echo" in health.get("clients", []): st["echo_seen"] = now
    du = shutil.disk_usage("/"); pct = du.used / du.total * 100
    if pct > 90: problems.append(f"Platte {pct:.0f}% voll")
    from jarvis.core import topics
    problems = [p for p in problems if not ((("Echo" in p) and topics.muted("echo")) or (("Telefon" in p) and topics.muted("telefon")))]
    critical = [p for p in problems if "seit ueber 10 Minuten" in p or "Platte" in p and pct > 95]
    for p in problems:
        if now - st["alerted"].get(p, 0) > 1800:
            st["alerted"][p] = now
            try: notify.text(f"Watchdog, Boss: {p}.")
            except Exception: pass
    if critical and now - st.get("call_alert", 0) > 3600:
        st["call_alert"] = now
        try: notify.call("Ein Kerndienst von mir ist ausgefallen und startet nicht mehr.", urgent=False)
        except Exception: pass
    F.write_text(json.dumps(st))
if __name__ == "__main__": main()
