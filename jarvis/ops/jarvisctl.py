"""jarvisctl status | mute | unmute | ask "Text" | restore DATUM - Kurzdiagnose des Gesamtsystems."""
import json, os, subprocess, sys, time, httpx
from pathlib import Path
def env():
    for l in Path("/etc/jarvis/.env").read_text().splitlines():
        if "=" in l: k, v = l.split("=", 1); os.environ.setdefault(k, v)
def sh(*a): return subprocess.run(a, capture_output=True, text=True).stdout.strip()
def status():
    env(); rows = []
    for s in ("jarvis-core", "jarvis-telegram", "jarvis-phone", "nftables", "qemu-guest-agent"): rows.append((s, sh("systemctl", "is-active", s)))
    try: h = httpx.get("http://127.0.0.1:8080/health", timeout=4).json(); rows += [("Clients", ", ".join(h["clients"]) or "keine"), ("stumm", str(h["muted"])), ("ChatGPT", "Limit" if h["chatgpt_limited"] else "bereit" if h["chatgpt_configured"] else "Anmeldung fehlt"), ("Gemini frei", str(h["gemini"]))]
    except Exception as e: rows.append(("Core-Health", "FEHLER " + str(e)[:60]))
    try: rows.append(("Telefon", httpx.get("http://127.0.0.1:8081/status", timeout=3).json()["reg"]))
    except Exception: rows.append(("Telefon", "FEHLER"))
    try:
        t = os.environ["TELEGRAM_TOKEN"]; rows.append(("Telegram", "ok" if httpx.get(f"https://api.telegram.org/bot{t}/getMe", timeout=8).json().get("ok") else "FEHLER"))
    except Exception: rows.append(("Telegram", "FEHLER"))
    tok = Path("/var/lib/jarvis/secrets/google_token.json"); rows.append(("Google-Token Alter", f"{(time.time()-tok.stat().st_mtime)/86400:.1f} Tage (Limit 7)" if tok.exists() else "fehlt"))
    du = os.statvfs("/"); rows.append(("Platte frei", f"{du.f_bavail*du.f_frsize/1e9:.0f} GB"))
    bk = sorted(Path("/var/backups/jarvis").glob("jarvis-*.tar.zst")); rows.append(("letztes Backup", bk[-1].name if bk else "keins"))
    w = max(len(r[0]) for r in rows)
    for k, v in rows: print(f"{k:<{w}}  {v}")
def main():
    c = sys.argv[1] if len(sys.argv) > 1 else "status"
    if c == "status": status()
    elif c in ("mute", "unmute"):
        from jarvis.core import state; state.put("mute_until", -1 if c == "mute" else 0); print(c, "ok")
    elif c == "ask": env(); print(httpx.post("http://127.0.0.1:8080/api/ask", json={"text": " ".join(sys.argv[2:])}, headers={"Authorization": "Bearer " + os.environ["INTERNAL_TOKEN"]}, timeout=120).json()["reply"])
    elif c == "restore": subprocess.run(["jarvis-restore", *sys.argv[2:]])
    else: print(__doc__)
if __name__ == "__main__": main()
