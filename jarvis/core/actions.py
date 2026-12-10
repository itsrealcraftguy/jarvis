"""Aktionsprotokoll + Not-Aus.
- Jede echte Aktion (WhatsApp gesendet, Termin, Licht, Mail, Anruf, Status, Profilbild ...) landet in actions.jsonl (30 Tage).
- Not-Aus: blockiert alles, was Jarvis VON SICH AUS tut (Meldungen, geplante Nachrichten, Anrufe, Status). Direkte Befehle des Chefs gehen weiter.
install() haengt sich beim Start um die betroffenen Funktionen."""
import json, logging, time, datetime as dt
from jarvis.core import state
from jarvis.core.config import DATA
log_ = logging.getLogger("jarvis.actions")
F = DATA / "actions.jsonl"

def halted() -> bool: return bool(state.get("halt", False))
def halt(on: bool) -> str:
    state.put("halt", bool(on)); log("Not-Aus", "an" if on else "aus")
    return ("🛑 Not-Aus an, Chef. Ich mache nichts mehr von mir aus: keine Meldungen, keine geplanten Nachrichten, keine Anrufe, kein Status. "
            "Auf Ihre Befehle höre ich weiter. Sagen Sie „Not-Aus aus“, wenn ich wieder loslegen soll.") if on else "✅ Not-Aus aufgehoben, Chef. Ich bin wieder voll da."

def log(kind: str, desc: str):
    try:
        with F.open("a") as f: f.write(json.dumps({"ts": time.time(), "k": kind, "d": desc[:160]}, ensure_ascii=False) + "\n")
    except Exception as e: log_.warning("protokoll: %s", e)

def entries(days: float = 1.0) -> list[dict]:
    try: L = [json.loads(l) for l in F.read_text().splitlines() if l.strip()]
    except Exception: return []
    cut = time.time() - days * 86400
    return [x for x in L if x["ts"] >= cut]

def prune():
    try:
        keep = [l for l in F.read_text().splitlines() if l.strip() and json.loads(l)["ts"] > time.time() - 30 * 86400]
        F.write_text("\n".join(keep) + ("\n" if keep else ""))
    except Exception: pass

def today_text(spoken: bool = False) -> str:
    start = dt.datetime.combine(dt.date.today(), dt.time.min).timestamp()
    L = [x for x in entries(1) if x["ts"] >= start]
    if not L: return "Heute hab ich noch nichts von mir aus erledigt, Chef." + (" (Not-Aus ist an.)" if halted() else "")
    if spoken:
        from collections import Counter
        c = Counter(x["k"] for x in L)
        return "Heute: " + ", ".join(f"{n}× {k}" for k, n in c.most_common()) + "." + (" Not-Aus ist an." if halted() else "")
    return f"📋 Was ich heute gemacht habe ({len(L)}):\n" + "\n".join(f"{time.strftime('%H:%M', time.localtime(x['ts']))} {x['k']}: {x['d']}" for x in L[-40:]) + ("\n\n🛑 Not-Aus ist an." if halted() else "")

def _wrap(mod, name, kind, desc, block=False, ok=lambda r: True):
    f = getattr(mod, name)
    if getattr(f, "_wrapped", False): return
    def w(*a, **k):
        if block and halted():
            log(kind, "blockiert (Not-Aus): " + desc(a, k, None)); return None
        r = f(*a, **k)
        try:
            if ok(r): log(kind, desc(a, k, r))
        except Exception: pass
        return r
    w._wrapped = True; setattr(mod, name, w)

def install():
    from jarvis.integrations import whatsapp, google, lights
    from jarvis.core import notify
    _wrap(whatsapp, "send", "WhatsApp", lambda a, k, r: f"an {whatsapp._name_of(a[0])}: {a[1][:70]}", ok=lambda r: str(r).startswith("Gesendet"))
    _wrap(whatsapp, "send_job", "WhatsApp geplant", lambda a, k, r: f"an {whatsapp._name_of(a[0])}", block=True, ok=lambda r: False)
    _wrap(whatsapp, "send_voice", "Sprachnachricht", lambda a, k, r: f"an {whatsapp._name_of(a[0])}", ok=lambda r: "esendet" in str(r))
    _wrap(whatsapp, "bot_status_post", "Status", lambda a, k, r: a[0][:70].replace("\n", " "), block=True, ok=bool)
    _wrap(whatsapp, "bot_profile_pic", "Profilbild", lambda a, k, r: "neu gesetzt", ok=lambda r: str(r).startswith("Erledigt"))
    _wrap(google, "create_event", "Kalender", lambda a, k, r: f"eingetragen: {a[0]} ({a[1]:%d.%m. %H:%M})")
    _wrap(google, "create_allday", "Kalender", lambda a, k, r: f"eingetragen: {a[0]} ({a[1]:%d.%m.})")
    _wrap(google, "delete_event", "Kalender", lambda a, k, r: "Termin gelöscht")
    _wrap(google, "send_draft", "Mail", lambda a, k, r: "gesendet")
    _wrap(lights, "set_room", "Licht", lambda a, k, r: f"{a[0]} " + ("an" if k.get("on", a[1] if len(a) > 1 else None) else f"{k.get('pct')} %" if k.get("pct") is not None else "aus"))
    _wrap(notify, "call", "Anruf", lambda a, k, r: a[0][:70], block=True)
    orig = notify.text
    if not getattr(orig, "_wrapped", False):
        def text(msg: str, *a, **k):
            if halted(): log("Meldung", "unterdrückt (Not-Aus): " + msg[:60].replace("\n", " ")); return None
            return orig(msg, *a, **k)
        text._wrapped = True; notify.text = text
    log_.info("Aktionsprotokoll + Not-Aus aktiv")
