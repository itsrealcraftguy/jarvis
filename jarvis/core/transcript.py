"""Chronologischer TXT-Export der gespeicherten Besitzer-Chats."""
import datetime as dt
import json
import logging
import os
from threading import Lock
from zoneinfo import ZoneInfo

from jarvis.core.config import DATA

TZ = ZoneInfo("Europe/Berlin")
log = logging.getLogger(__name__)
_lock = Lock()


def append(device: str, user: str | None, jarvis: str | None):
    now = dt.datetime.now(TZ)
    row = {"at": now.isoformat(), "dev": device, "user": user, "jarvis": jarvis}
    try:
        with _lock:
            folder = DATA / "chat-history"
            folder.mkdir(mode=0o700, exist_ok=True)
            path = folder / f"{now.date().isoformat()}.jsonl"
            with open(path, "a", encoding="utf-8", opener=_private) as stream:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        log.exception("Jarvis-Chat konnte nicht gespeichert werden")


def _private(path, flags):
    return os.open(path, flags, 0o600)


def _read(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            try:
                row = json.loads(line)
                if isinstance(row, dict):
                    yield row
            except ValueError:
                continue


def export():
    yield "Jarvis – gespeicherter Chatverlauf\n\n"
    dates = sorted({path.name for folder in ("convlog", "chat-history")
                    for path in (DATA / folder).glob("????-??-??.jsonl")})
    for date in dates:
        rows = []
        with _lock:
            old, new = (DATA / folder / date for folder in ("convlog", "chat-history"))
            if old.exists():
                for row in _read(old):
                    if not row.get("archived") and isinstance(row.get("t"), str):
                        rows.append((date[:10] + "T" + row["t"], row))
            if new.exists():
                rows.extend((row["at"], row) for row in _read(new) if isinstance(row.get("at"), str))
        def instant(item):
            try:
                date = dt.datetime.fromisoformat(item[0])
                return (date if date.tzinfo else date.replace(tzinfo=TZ)).timestamp()
            except ValueError:
                return 0

        for stamp, row in sorted(rows, key=instant):
            yield f"[{stamp[:10]} {stamp[11:19]} | {row.get('dev', 'Chat')}]\n"
            for label, key in (("Du", "user"), ("Jarvis", "jarvis")):
                if isinstance(row.get(key), str):
                    yield f"{label}: {row[key]}\n"
            yield "\n"
