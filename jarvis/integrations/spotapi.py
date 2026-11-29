"""Spotify-Suche ueber die offizielle Web-API (Client-Credentials, kostenlos, ohne Nutzer-Login, ohne KI).
Zugangsdaten: SPOTIFY_CLIENT_ID / SPOTIFY_CLIENT_SECRET in /etc/jarvis/.env (per WhatsApp: "Spotify-Schlüssel <ID> <Secret>")."""
import base64, os, re, time
import httpx
ENV = "/etc/jarvis/.env"; _TOK = {"t": "", "exp": 0.0}
MOOD = re.compile(r"\b(lofi|chill|beats|zum lernen|lernen|gaming|party|workout|sport|entspann|schlaf|einschlafen|focus|fokus|playlist|mix|hits|deutschrap|rap|phonk|rock|pop|techno|house|jazz|klassik|abend|morgen|motivation|sommer|winter|weihnacht|traurig|gute laune|vibes)\b", re.I)

def available() -> bool: return bool(os.environ.get("SPOTIFY_CLIENT_ID") and os.environ.get("SPOTIFY_CLIENT_SECRET"))

def _token() -> str:
    if _TOK["t"] and time.time() < _TOK["exp"] - 60: return _TOK["t"]
    auth = base64.b64encode(f"{os.environ['SPOTIFY_CLIENT_ID']}:{os.environ['SPOTIFY_CLIENT_SECRET']}".encode()).decode()
    r = httpx.post("https://accounts.spotify.com/api/token", data={"grant_type": "client_credentials"}, headers={"Authorization": "Basic " + auth}, timeout=10)
    r.raise_for_status(); j = r.json(); _TOK.update(t=j["access_token"], exp=time.time() + j.get("expires_in", 3600)); return _TOK["t"]

def search(q: str) -> str | None:
    """-> spotify:...-URI. Stimmung -> Playlist, Kuenstler (exakter Name) -> Kuenstler, sonst bester Track."""
    if not available(): return None
    h = {"Authorization": "Bearer " + _token()}
    types = "playlist" if MOOD.search(q) else "track,artist"
    j = httpx.get("https://api.spotify.com/v1/search", params={"q": q, "type": types, "limit": 5, "market": "DE"}, headers=h, timeout=10).json()
    if types == "playlist":
        pl = [p for p in (j.get("playlists") or {}).get("items") or [] if p]
        return pl[0]["uri"] if pl else None
    norm = lambda s: re.sub(r"[^a-z0-9äöüß]", "", s.lower())
    for a in (j.get("artists") or {}).get("items") or []:
        if a and norm(a["name"]) == norm(q): return a["uri"]          # "spiel Linkin Park" -> Kuenstler
    tr = [t for t in (j.get("tracks") or {}).get("items") or [] if t]
    return tr[0]["uri"] if tr else None

def save_keys(cid: str, secret: str) -> bool:
    """Schreibt die Zugangsdaten nach /etc/jarvis/.env (nur fuer Jarvis lesbar) und prueft sie."""
    os.environ["SPOTIFY_CLIENT_ID"], os.environ["SPOTIFY_CLIENT_SECRET"] = cid, secret; _TOK.update(t="", exp=0)
    try: _token()
    except Exception: os.environ.pop("SPOTIFY_CLIENT_ID", None); os.environ.pop("SPOTIFY_CLIENT_SECRET", None); return False
    lines = [l for l in open(ENV).read().splitlines() if not l.startswith(("SPOTIFY_CLIENT_ID=", "SPOTIFY_CLIENT_SECRET="))]
    lines += [f"SPOTIFY_CLIENT_ID={cid}", f"SPOTIFY_CLIENT_SECRET={secret}"]
    tmp = ENV + ".tmp"; open(tmp, "w").write("\n".join(lines) + "\n"); os.chmod(tmp, 0o600); os.replace(tmp, ENV); return True
