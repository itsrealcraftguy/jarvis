"""Meldungen fuer die Uhr: kleine Datei-Warteschlange (prozessuebergreifend, auch Waechter/Planer schreiben hinein).
Die Uhr fragt per Long-Poll nach allem mit groesserer id. urgent -> starkes Vibrieren (Red Alert), sonst kurz."""
import fcntl, json, re, time
from jarvis.core.config import DATA

F = DATA / "watchfeed.json"
KEEP = 40


def _load() -> dict:
    try: return json.loads(F.read_text())
    except (OSError, ValueError): return {"seq": 0, "items": []}


def is_alert(text: str, urgent: bool) -> bool:
    """Red Alert (lang vibrieren) nur fuer echte Warnungen. 'urgent' allein heisst nur: am Fokus-Modus vorbei
    (z. B. Codex-Rueckfragen, Termin in 30 Min) -> normale kurze Vibration."""
    return bool(urgent) and str(text or "").lstrip().startswith(("⚠️", "🚨", "🔴", "❗", "🔥"))


def push(text: str, urgent: bool = False, kind: str = "") -> int:
    text = re.sub(r"https?://\S+", "", str(text or "")).strip()[:400]
    if not text: return 0
    F.parent.mkdir(parents=True, exist_ok=True)
    with open(str(F) + ".lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = _load(); d["seq"] = int(d.get("seq", 0)) + 1
        d["items"] = (d.get("items") or [])[-(KEEP - 1):] + [{"id": d["seq"], "t": time.time(), "text": text,
                                                              "urgent": bool(urgent), "kind": kind or ("alert" if urgent else "info")}]
        tmp = F.with_suffix(".tmp"); tmp.write_text(json.dumps(d, ensure_ascii=False)); tmp.replace(F)
    return d["seq"]


def since(after: int) -> list:
    return [i for i in _load().get("items", []) if int(i.get("id", 0)) > int(after)]


def last_id() -> int:
    return int(_load().get("seq", 0))
