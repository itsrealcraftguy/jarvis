"""PC-Ueberwachung: Temperaturen, Auslastung, SSD-Gesundheit, Speicher, Internet.
Daten kommen vom pc_agent (Aktion sysinfo). Meldet sich nur bei echten Problemen (mit Pause, damit es nicht nervt)."""
import logging, time
from jarvis.core import state
log = logging.getLogger("jarvis.pcmon")

LIMITS = {"gpu_temp": 85, "cpu_temp": 90, "ssd_temp": 70, "free_gb": 10, "ssd_wear": 80, "loss": 50}
COOLDOWN = 3 * 3600

def _n(x): return str(x).replace(".", ",").removesuffix(",0")
def summary(i: dict, short: bool = False) -> str:
    if not i: return "Vom PC kommen gerade keine Werte, Boss."
    p = []
    g = i.get("gpu") or {}
    if "cpu_temp" in i: p.append(f"CPU {i['cpu_temp']} Grad bei {i.get('cpu_pct', 0)} Prozent")
    if g: p.append(f"Grafikkarte {g['temp']} Grad bei {g['util']} Prozent, {_n(round(g['vram_used_mb'] / 1024, 1))} von {round(g['vram_total_mb'] / 1024)} Gigabyte Grafikspeicher, {g['power_w']} Watt")
    p.append(f"Arbeitsspeicher {_n(i['ram_used_gb'])} von {round(i['ram_total_gb'])} Gigabyte")
    if short: return "Am PC: " + ", ".join(p) + "."
    for s in i.get("ssd") or []:
        p.append(f"SSD {s['temp']} Grad, {s['wear_pct']} Prozent abgenutzt, {s['media_errors']} Fehler")
    for d in i.get("disks") or []:
        p.append(f"{'System' if d['mount'] == '/' else 'Home'} noch {d['free_gb']} Gigabyte frei")
    n = i.get("net") or {}
    p.append("Internet weg" if n.get("loss_pct", 100) >= 100 else f"Internet {n.get('ping_ms')} Millisekunden Ping" + (f", {n['loss_pct']} Prozent Verlust" if n.get("loss_pct") else ""))
    top = [t["name"] for t in (i.get("top") or [])[:3]]
    return "Dein PC: " + ", ".join(p) + "." + (f" Am meisten zieht gerade {', '.join(top)}." if top else "")

def problems(i: dict) -> list[tuple[str, str]]:
    out = []; g = i.get("gpu") or {}
    if g.get("temp", 0) >= LIMITS["gpu_temp"]: out.append(("gpu_temp", f"Deine Grafikkarte ist {g['temp']} Grad heiß"))
    if i.get("cpu_temp", 0) >= LIMITS["cpu_temp"]: out.append(("cpu_temp", f"Deine CPU ist {i['cpu_temp']} Grad heiß"))
    for s in i.get("ssd") or []:
        if (s.get("temp") or 0) >= LIMITS["ssd_temp"]: out.append(("ssd_temp", f"Die SSD ist {s['temp']} Grad heiß"))
        if s.get("wear_pct", 0) >= LIMITS["ssd_wear"]: out.append(("ssd_wear", f"Die SSD ist zu {s['wear_pct']} Prozent abgenutzt, Zeit für ein Backup und Ersatz"))
        if s.get("media_errors", 0) > 0: out.append(("ssd_err", f"Die SSD meldet {s['media_errors']} Lesefehler, mach bitte bald ein Backup"))
        if s.get("spare_pct", 100) <= 20: out.append(("ssd_spare", f"Die SSD hat nur noch {s['spare_pct']} Prozent Reserve"))
    for d in i.get("disks") or []:
        if d["free_gb"] < LIMITS["free_gb"]: out.append(("disk" + d["mount"], f"Auf {'der Systempartition' if d['mount'] == '/' else 'Home'} sind nur noch {d['free_gb']} Gigabyte frei"))
    n = i.get("net") or {}
    if n.get("loss_pct", 0) >= LIMITS["loss"]: out.append(("net", "Das Internet am PC hakt gerade (viele Paketverluste)"))
    return out

async def check(pc_call):
    """Alle 10 Minuten: Werte holen, Verlauf speichern, bei Problemen melden (je Problem hoechstens alle 3 Stunden)."""
    from jarvis.core import actions
    from jarvis.core import notify
    try: r = await pc_call("sysinfo", {}, timeout=20)
    except Exception: return
    if not r or not r.get("ok"): return
    i = r["result"]; state.put("pc_last", {"ts": time.time(), "i": i})
    hist = (state.get("pc_hist", []) or [])[-143:]
    hist.append({"ts": int(time.time()), "gpu": (i.get("gpu") or {}).get("temp"), "cpu": i.get("cpu_temp"), "ping": (i.get("net") or {}).get("ping_ms")})
    state.put("pc_hist", hist)
    if actions.halted(): return
    seen = state.get("pc_alerts", {}) or {}; now = time.time(); new = []
    netbad = (i.get("net") or {}).get("loss_pct", 0) >= LIMITS["loss"]
    streak = (state.get("pc_net_bad", 0) or 0) + 1 if netbad else 0; state.put("pc_net_bad", streak)
    for k, msg in problems(i):
        if k == "net" and streak < 2: continue          # einzelner Ausreisser (2 von 4 Pings weg) ist kein Internetproblem
        if now - seen.get(k, 0) > COOLDOWN: new.append(msg); seen[k] = now
    state.put("pc_alerts", seen)
    if new:
        txt = "🖥️ " + ". ".join(new) + "."
        try: notify.text(txt, urgent=True); actions.log("PC-Warnung", txt)
        except Exception as e: log.warning("pc warnung: %s", e)
