"""Coding Supervisor (PC): liest Codex' Sitzungsdateien mit (~/.codex/sessions/**/rollout-*.jsonl) und meldet Jarvis
nur echte Ereignisse: Rueckfragen (request_user_input_async oder Abschluss mit Frage), erreichte Limits mit Ruecksetzzeit,
Ende langer Aufgaben. Liest nur neue Zeilen (Dateiposition merken), keine GPU, kaum CPU.
Gleiche Ereignisse werden nur einmal gemeldet (Schluessel = Sitzung + Turn/Aufruf)."""
import glob, json, os, re, time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import httpx

ROOT = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "sessions"
STATE = Path.home() / ".config/jarvis/codewatch.json"
LONG_TURN_S = int(os.environ.get("JARVIS_CODEX_LONG_TURN_S", 480))      # "fertig" nur bei laengeren Aufgaben melden
QUESTION = re.compile(r"\?\s*$|\b(soll ich|möchtest du|willst du|sollen wir|welche[nrs]? (option|variante)|bitte (bestätige|entscheide))\b", re.I)


def _core() -> str:
    ws = urlsplit(os.environ.get("JARVIS_WS", "ws://jarvis.local:8080/ws/voice"))
    return urlunsplit(("https" if ws.scheme == "wss" else "http", ws.netloc, "", "", ""))


def send(ev: dict) -> bool:
    try:
        r = httpx.post(_core() + "/api/coding/event", json=ev, timeout=10,
                       headers={"Authorization": "Bearer " + os.environ.get("JARVIS_TOKEN", "")})
        return r.status_code == 200
    except httpx.HTTPError:
        return False


class Session:
    def __init__(self, path: str):
        self.path = path; self.pos = 0; self.id = ""; self.cwd = ""; self.turn_start = {}

    @property
    def project(self) -> str:
        return Path(self.cwd).name if self.cwd else "unbekannt"

    def feed(self, line: str, emit):
        try:
            d = json.loads(line)
        except ValueError:
            return
        p = d.get("payload") or {}
        t, pt = d.get("type"), p.get("type") if isinstance(p, dict) else None
        if t == "session_meta":
            self.id = p.get("id") or p.get("session_id") or self.id
            self.cwd = p.get("cwd") or self.cwd
        elif t == "turn_context":
            self.cwd = p.get("cwd") or self.cwd
        elif pt == "task_started":
            self.turn_start[p.get("turn_id")] = time.time()
        elif pt == "function_call" and p.get("name") == "request_user_input_async":
            try:
                qs = json.loads(p.get("arguments") or "{}").get("questions") or []
            except ValueError:
                qs = []
            for i, q in enumerate(qs[:3]):
                emit({"kind": "question", "key": f"{self.id}:{p.get('call_id')}:{i}", "session": self.id, "cwd": self.cwd,
                      "project": self.project, "text": str(q.get("title") or q.get("question") or "")[:600],
                      "options": [str(o)[:120] for o in (q.get("options") or [])][:6]})
        elif pt == "task_complete":
            msg = (p.get("last_agent_message") or "").strip()
            tail = msg[-400:]
            if msg and QUESTION.search(tail.splitlines()[-1] if tail else ""):
                emit({"kind": "question", "key": f"{self.id}:{p.get('turn_id')}:end", "session": self.id, "cwd": self.cwd,
                      "project": self.project, "text": tail[-600:], "options": []})
            else:
                started = self.turn_start.pop(p.get("turn_id"), None) or (float(p["started_at"]) if str(p.get("started_at", "")).isdigit() else None)
                if started and time.time() - started >= LONG_TURN_S:
                    emit({"kind": "done", "key": f"{self.id}:{p.get('turn_id')}:done", "session": self.id, "cwd": self.cwd,
                          "project": self.project, "text": msg[:500]})
        elif pt == "token_count":
            rl = p.get("rate_limits") or {}
            full = [(w.get("resets_at") or 0, name) for name, w in (("5-Stunden-Limit", rl.get("primary")), ("Wochenlimit", rl.get("secondary")))
                    if isinstance(w, dict) and (w.get("used_percent") or 0) >= 100]
            if full or rl.get("rate_limit_reached_type"):
                resets, window = max(full) if full else (0, "Limit")
                emit({"kind": "limit", "key": f"limit:{window}:{resets}", "session": self.id, "cwd": self.cwd,
                      "project": self.project, "window": window, "resets_at": resets})


def main():
    try:
        st = json.loads(STATE.read_text())
    except (OSError, ValueError):
        st = {}
    sent = set(st.get("sent", [])); sessions: dict[str, Session] = {}
    first = not st                                   # beim allerersten Start: alte Ereignisse nicht nachmelden
    pending = []

    def emit(ev):
        if ev["key"] not in sent and all(x["key"] != ev["key"] for x in pending): pending.append(ev)

    while True:
        cutoff = time.time() - 2 * 86400
        for f in glob.glob(str(ROOT / "*/*/*/rollout-*.jsonl")):
            try:
                if os.path.getmtime(f) < cutoff: continue
                s = sessions.get(f)
                if s is None:
                    s = sessions[f] = Session(f)
                    s.pos = 0
                size = os.path.getsize(f)
                if size <= s.pos: continue
                with open(f, encoding="utf-8", errors="replace") as fh:
                    fh.seek(s.pos)
                    for line in fh:
                        if not line.endswith("\n"): break
                        s.feed(line, emit); s.pos += len(line.encode("utf-8"))
            except OSError:
                continue
        keep = []
        for ev in pending:
            if first or send(ev): sent.add(ev["key"])
            else: keep.append(ev)                    # Server nicht erreichbar -> beim naechsten Durchlauf erneut
        pending[:] = keep[-50:]; first = False
        st["sent"] = sorted(sent)[-2000:]
        try:
            STATE.parent.mkdir(parents=True, exist_ok=True); STATE.write_text(json.dumps(st))
        except OSError:
            pass
        time.sleep(5)


if __name__ == "__main__":
    main()
