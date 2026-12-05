"""The owner's project inbox. Entries are stored as text or validated images."""
import base64
import binascii
import re
import time
import uuid

from jarvis.core import state
from jarvis.core.config import DATA

DIR = DATA / "project-inbox"
KEY = "project_inbox"
RECENT = 15 * 60
KINDS = {"image/jpeg": (".jpg", b"\xff\xd8\xff"), "image/png": (".png", b"\x89PNG\r\n\x1a\n"),
         "image/webp": (".webp", b"RIFF")}
SAVE = re.compile(r"(?:leg(?:e)?|speicher(?:e)?|merk)\s+(?:(das|es|den link|das bild)\s+)?(?:fürs?|ins?)\s+(?:(?:das\s+)?projekt\s+)?([\w-]{1,48})(?:\s+ab)?(?:(?:\s*[:–]\s*|\s*\n\s*)(.+))?", re.I | re.S)
LIST = re.compile(r"(?:zeig(?:e)?(?: mir)?|öffne|was (?:liegt|ist))\s+(?:(?:den|meinen|im)\s+)?(?:projekt(?:eingang|ablage)|eingang)(?:\s+(?:für|von)\s+([\w-]{1,48}))?", re.I)
CANDIDATES = {}


def parse(text):
    if re.fullmatch(r"leg(?:e)? das(?: fürs projekt)? ab[.!]?", text.strip(), re.I):
        return "save", "Beispielprojekt", ""
    if re.fullmatch(r"zeig(?:e)?(?: mir)?,? was ich seit gestern gesammelt habe[.!]?", text.strip(), re.I):
        return "recent", None, ""
    if match := SAVE.fullmatch(text.strip().rstrip(".!?")):
        return "save", match[2], match[3] or ""
    if match := LIST.fullmatch(text.strip().rstrip(".!?")):
        return "list", match[1], ""


def remember(device, text):
    if (device in ("whatsapp", "telegram", "app") and text.strip() and not parse(text)
            and not re.search(r"passwort|api.?key|verifizierung|bestätigungscode|token", text, re.I)):
        CANDIDATES[device] = (time.monotonic(), text[:1600])


def entries(project=None):
    rows = state.get(KEY, [])
    return [row for row in reversed(rows) if project is None or row["project"].casefold() == project.casefold()]


def image_path(image_id):
    if not re.fullmatch(r"[a-f0-9]{32}", image_id):
        return None
    for ext, _ in KINDS.values():
        candidate = DIR / (image_id + ext)
        if candidate.is_file():
            return candidate


def save(project, text, *, device, image=None):
    if not text and image is None:
        candidate = CANDIDATES.get(device)
        if candidate and time.monotonic() - candidate[0] < RECENT:
            text = candidate[1]
    if not text and image is None:
        return "Sag oder schick mir, was ich ablegen soll. Zum Beispiel: „Leg für Beispielprojekt ab: Idee für das Startmenü“."
    image_id = None
    if image is not None:
        mime, encoded = image
        if mime not in KINDS or len(encoded) > 11_200_000:
            return "Das Bild kann ich nicht ablegen. Schick mir ein JPEG, PNG oder WebP unter 8 MB."
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error):
            return "Das Bild war beschädigt."
        ext, prefix = KINDS[mime]
        if len(raw) > 8 * 1024 * 1024 or not raw.startswith(prefix) or (ext == ".webp" and raw[8:12] != b"WEBP"):
            return "Das Bild war beschädigt oder zu groß."
        image_id = uuid.uuid4().hex
        DIR.mkdir(exist_ok=True, mode=0o700)
        with (DIR / (image_id + ext)).open("xb") as file:
            file.write(raw)
    now = time.time()
    row = {"project": project, "text": text.strip()[:1600], "image": image_id, "t": now}
    try:
        state.update(KEY, lambda rows: rows + [row], default=[])
    except Exception:
        if image_id and (path := image_path(image_id)):
            path.unlink(missing_ok=True)
        raise
    return f"Im Projekteingang für {project} abgelegt."


def listing(project=None, recent=False):
    rows = entries(project)
    if recent:
        import datetime as dt
        from zoneinfo import ZoneInfo
        tz = ZoneInfo("Europe/Berlin")
        yesterday = dt.datetime.now(tz).date() - dt.timedelta(days=1)
        cutoff = dt.datetime.combine(yesterday, dt.time(), tz).timestamp()
        rows = [row for row in rows if row["t"] >= cutoff]
    if not rows:
        return "Im Projekteingang liegt dazu noch nichts."
    lines = [f"• {row['project']}: {row['text'][:250] or 'Bild'}"
             + (" (Bild in der Handy-App)" if row["image"] else "") for row in rows[:8]]
    return "Zuletzt abgelegt:\n" + "\n".join(lines)
