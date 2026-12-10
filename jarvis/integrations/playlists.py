"""Eigene Playlists des Chefs: einmal den Spotify-Link schicken, Name kommt automatisch (oEmbed, ohne Schluessel).
Danach "spiel meine Playlist <Name>" - auch wenn der Name etwas verhoert wird (unscharfer Abgleich)."""
import re
import httpx
from rapidfuzz import fuzz, process
from jarvis.core import state
LINK = re.compile(r"open\.spotify\.com/(?:intl-[a-z]+/)?(playlist|album)/([A-Za-z0-9]{22})")

def _all() -> dict: return state.get("my_playlists", {}) or {}

def remember(text: str, name: str | None = None) -> str | None:
    m = LINK.search(text)
    if not m: return None
    kind, pid = m.group(1), m.group(2); uri = f"spotify:{kind}:{pid}"
    if not name:
        try: name = httpx.get("https://open.spotify.com/oembed", params={"url": f"https://open.spotify.com/{kind}/{pid}"}, timeout=8).json().get("title")
        except Exception: name = None
    name = (name or f"Playlist {len(_all()) + 1}").strip()
    P = _all(); P[name] = uri; state.put("my_playlists", P)
    return name

def match(q: str, cutoff: int = 70):
    """-> (name, uri) der passendsten eigenen Playlist oder None."""
    P = _all()
    if not P: return None
    q = re.sub(r"\b(meine?|die|playlist|liste|mix)\b", " ", q.lower()).strip()
    if not q: return None
    best = process.extractOne(q, {n: n.lower() for n in P}, scorer=fuzz.WRatio, score_cutoff=cutoff)
    return (best[2], P[best[2]]) if best else None

def listing() -> str:
    P = _all()
    return ("Deine Playlists: " + ", ".join(P) + ".") if P else "Ich kenne noch keine Ihrer Playlists. Schicken Sie mir in Spotify „Teilen → Link kopieren“, dann merke ich sie mir."

def forget(q: str) -> str:
    m = match(q, 75)
    if not m: return "Die Playlist kenne ich nicht."
    P = _all(); P.pop(m[0], None); state.put("my_playlists", P); return f"Playlist „{m[0]}“ vergessen."
