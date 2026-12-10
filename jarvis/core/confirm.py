"""Bestaetigung kritischer Aktionen: 60 s gueltig, nur 'ja/mach/bestaetigt'."""
import re, time
_pending = {"fn": None, "until": 0, "desc": "", "meta": None}
def request(desc: str, fn, ttl: int = 60, meta: dict | None = None) -> str:
    _pending.update(fn=fn, until=time.time() + ttl, desc=desc, meta=meta)
    return f"{desc} Soll ich das tun, Chef?"
def handle(text: str):
    t = text.lower().strip(" .!?")
    meta = _pending.get("meta") or {}
    if not _pending["fn"]:
        if meta.get("edit_only") and re.fullmatch(r"(gar nicht|gar nichts|nichts|lass es|lass mal|abbrechen|stopp|doch nicht|vergiss es|nein|ne|nee|nö)", t):
            _pending["meta"] = None; return "Alles klar, Chef, ich schreibe nichts."
        return None
    if re.fullmatch(r"(ja|jap|jo|jawohl|ja klar|klar|mach das|mach|mach mal|bestätigt|bestätige|ja bitte|gerne|gern|los|okay|ok|okay mach|passt|genau|yes)", t):
        fn, ok = _pending["fn"], time.time() < _pending["until"]; _pending["fn"] = None; _pending["meta"] = None
        return fn() if ok else "Die Bestätigung ist abgelaufen, Chef. Sagen Sie es bitte noch einmal."
    if re.fullmatch(r"(gar nicht|gar nichts|nichts|lass es|lass mal|abbrechen|stopp|doch nicht|vergiss es)", t) or (re.fullmatch(r"(nein|ne|nee|nö|no|nope|nein danke)", t) and meta.get("kind") != "wa"):
        _pending["fn"] = None; _pending["meta"] = None; return "Abgebrochen, Chef."
    if re.fullmatch(r"(nein|ne|nee|nö|no|nope|nein danke|anders)", t) and meta.get("kind") == "wa":
        _pending["fn"] = None; _pending["meta"] = dict(meta, edit_only=True); _pending["until"] = time.time() + 900
        return "Okay, so nicht, Chef. Soll ich etwas anderes schreiben? Sagen Sie einfach „schreib lieber …“, oder „gar nicht“."
    return None

def pending_text() -> str:
    return _pending["desc"] if _pending["fn"] and time.time() < _pending["until"] else ""
