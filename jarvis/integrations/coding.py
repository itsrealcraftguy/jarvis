"""Coding Supervisor (Server): Codex-Rueckfragen, Limits und Fertigmeldungen vom PC-Waechter (clients/pc/codewatch.py).

- Jede Rueckfrage bekommt eine kurze Nummer. Der Chef antwortet mit "Codex: <Antwort>" (letzte offene Frage)
  oder "Codex 2: <Antwort>" / "Codex 2 B" (Option B). Jarvis gibt die Antwort an GENAU diese Sitzung und prueft,
  ob Codex danach wirklich weiterarbeitet. Erst dann kommt "Antwort uebermittelt".
- Limit: einmal melden (mit echter Ruecksetzzeit). Nach Ablauf echten Status am PC pruefen, erst dann
  "Bitte weiterarbeiten" an die betroffenen Sitzungen schicken, Fortsetzung pruefen und erst dann melden.
- Nichts wird erfunden: ohne Bestaetigung keine Erfolgsmeldung.
"""
import time

from jarvis.core import state

KEY = "coding"


def _st() -> dict:
    d = state.get(KEY) or {}
    d.setdefault("q", []); d.setdefault("seen", []); d.setdefault("limit", {}); d.setdefault("n", 0)
    return d


def _save(d: dict):
    d["q"] = d["q"][-20:]; d["seen"] = d["seen"][-500:]
    state.put(KEY, d)


def _when(ts: float) -> str:
    lt = time.localtime(ts); days = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
    day = "heute" if time.strftime("%F", lt) == time.strftime("%F") else days[lt.tm_wday]
    return f"{day} {time.strftime('%H:%M', lt)}"


def handle_event(ev: dict) -> str | None:
    """-> Text fuer den Chef (oder None, wenn schon gemeldet/unwichtig)."""
    d = _st(); key = str(ev.get("key", ""))[:200]
    if not key or key in d["seen"]: return None
    d["seen"].append(key)
    kind, project = ev.get("kind"), str(ev.get("project") or "unbekannt")[:60]
    msg = None
    if kind == "question":
        d["n"] += 1; n = d["n"]
        opts = [str(o)[:120] for o in (ev.get("options") or [])][:6]
        d["q"].append({"n": n, "session": str(ev.get("session", ""))[:64], "cwd": str(ev.get("cwd", ""))[:300], "project": project,
                       "text": str(ev.get("text", ""))[:600], "options": opts, "t": time.time(), "status": "offen"})
        msg = (f"🧑‍💻 Chef, Codex hat eine Rückfrage zum Projekt {project}:\n„{str(ev.get('text', '')).strip()[:500]}“"
               + ("\n" + "\n".join(f"{chr(65 + i)}) {o}" for i, o in enumerate(opts)) if opts else "")
               + f"\n\nAntworten Sie mit „Codex {n}: …“" + (f" oder „Codex {n} A“." if opts else "."))
    elif kind == "limit":
        resets = float(ev.get("resets_at") or 0); lim = d["limit"]
        sess = {"session": str(ev.get("session", ""))[:64], "cwd": str(ev.get("cwd", ""))[:300], "project": project}
        if lim.get("resets_at") == resets and not lim.get("done"):
            if all(s["session"] != sess["session"] for s in lim.get("sessions", [])): lim.setdefault("sessions", []).append(sess)
        else:
            d["limit"] = {"resets_at": resets, "window": ev.get("window", "Limit"), "sessions": [sess], "done": False, "tries": 0}
            msg = (f"⏳ Codex hat das {ev.get('window', 'Limit')} erreicht (Projekt {project})."
                   + (f" Laut ChatGPT wieder frei ab {_when(resets)}." if resets else " Die Rücksetzzeit nennt ChatGPT nicht.")
                   + " Ich prüfe danach selbst, ob es wirklich wieder geht, und lasse Codex dann weiterarbeiten.")
    elif kind == "done":
        text = str(ev.get("text", "")).strip()
        msg = f"✅ Codex ist im Projekt {project} fertig." + (f"\n{text[:400]}" if text else "")
    _save(d)
    return msg


def open_questions() -> list[dict]:
    return [q for q in _st()["q"] if q["status"] == "offen" and time.time() - q["t"] < 3 * 86400]


def pick(n: int | None) -> dict | None:
    qs = open_questions()
    if n is None: return qs[-1] if qs else None
    return next((q for q in qs if q["n"] == n), None)


def resolve_answer(q: dict, answer: str) -> str:
    """'A'/'b'/'2' -> passende Option, sonst Freitext."""
    a = answer.strip()
    if q.get("options") and len(a) <= 2:
        i = ord(a.upper()[0]) - 65 if a[:1].isalpha() else (int(a) - 1 if a.isdigit() else -1)
        if 0 <= i < len(q["options"]): return q["options"][i]
    return a


def mark(n: int, status: str):
    d = _st()
    for q in d["q"]:
        if q["n"] == n: q["status"] = status
    _save(d)


def limit_due() -> dict | None:
    lim = _st()["limit"]
    if lim and not lim.get("done") and lim.get("resets_at") and time.time() >= float(lim["resets_at"]) + 60: return lim
    return None


def limit_update(**kw):
    d = _st(); d["limit"].update(kw); _save(d)
