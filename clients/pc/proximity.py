"""Handy-Naehe -> Bildschirm entsperren (nur entsperren, nie sperren). Misst die Bluetooth-Signalstaerke (RSSI) des gekoppelten Handys.
Konfig: ~/.config/jarvis/proximity.json {"mac": "AA:BB:...", "near": -68, "samples": 4}. Ohne Konfig passiert nichts. 'python proximity.py --calibrate' zeigt Messwerte."""
import json, os, re, statistics, subprocess, sys, time
CFG_F = os.path.expanduser("~/.config/jarvis/proximity.json")
def sh(*a, t=6):
    try: return subprocess.run(a, capture_output=True, text=True, timeout=t).stdout
    except Exception: return ""
def rssi(mac: str):
    """RSSI in dBm oder None. Verbindung aufbauen, falls gekoppelt aber nicht verbunden."""
    info = sh("bluetoothctl", "info", mac)
    if "Connected: yes" not in info: sh("bluetoothctl", "connect", mac, t=10); info = sh("bluetoothctl", "info", mac)
    m = re.search(r"RSSI:\s*(?:0x[0-9a-f]+\s*)?\(?(-?\d+)\)?", info)
    if m: return int(m.group(1))
    out = sh("hcitool", "rssi", mac)
    m = re.search(r"RSSI return value:\s*(-?\d+)", out); return int(m.group(1)) if m else None
def locked() -> bool:
    sid = os.environ.get("XDG_SESSION_ID") or sh("loginctl", "show-user", os.environ.get("USER", ""), "-p", "Display", "--value").strip()
    return "LockedHint=yes" in sh("loginctl", "show-session", sid, "-p", "LockedHint")
def main():
    cal = "--calibrate" in sys.argv
    cfg = json.load(open(CFG_F)) if os.path.exists(CFG_F) else {}
    if not cfg.get("mac"): print("keine Konfiguration (mac fehlt) - nichts zu tun"); time.sleep(3600); return
    near = cfg.get("near", -68); buf = []; was_near = False
    while True:
        r = rssi(cfg["mac"])
        if r is not None: buf = (buf + [r])[-cfg.get("samples", 4):]
        avg = statistics.mean(buf) if buf else None
        if cal: print(f"RSSI {r} dBm, Mittel {avg}", flush=True)
        is_near = avg is not None and avg >= near
        if is_near and not was_near and locked() and not cal:
            print(f"Handy nah ({avg:.0f} dBm >= {near}) -> entsperre", flush=True); sh("loginctl", "unlock-session")
        was_near = is_near; time.sleep(2)
if __name__ == "__main__": main()
