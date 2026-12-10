"""Musikverlauf: was der Chef am PC (Spotify) hoert, alle 2 Minuten mitgeschrieben (nur Kuenstler + Titel + Zeit)."""
import collections, time, datetime as dt
from jarvis.core import state

def add(artist: str, title: str):
    if not (artist or title): return
    L = state.get("music_log", []) or []
    if L and L[-1]["a"] == artist and L[-1]["t"] == title and time.time() - L[-1]["ts"] < 20 * 60: return   # derselbe Song laeuft noch
    L.append({"ts": int(time.time()), "a": artist[:80], "t": title[:120]}); state.put("music_log", L[-3000:])

async def job(pc_call):
    try: r = await pc_call("spotify", {"cmd": "status"}, timeout=8)
    except Exception: return
    x = (r or {}).get("result") or {}
    if r.get("ok") and x.get("running") and x.get("status") == "Playing": add(x.get("artist", ""), x.get("title", ""))

def summary(days: int = 30) -> str:
    L = [x for x in (state.get("music_log", []) or []) if x["ts"] > time.time() - days * 86400]
    if not L: return f"In den letzten {days} Tagen habe ich noch keine Musik mitgeschrieben (der Verlauf läuft erst seit kurzem und nur, wenn Spotify am PC spielt)."
    arts = collections.Counter(x["a"] for x in L if x["a"]); songs = collections.Counter(f"{x['t']} – {x['a']}" for x in L)
    hours = collections.Counter(dt.datetime.fromtimestamp(x["ts"]).hour for x in L)
    since = dt.datetime.fromtimestamp(L[0]["ts"]).strftime("%d.%m.")
    out = [f"Musikverlauf seit {since}: {len(L)} Songs, {len(arts)} verschiedene Künstler."]
    out.append("Top-Künstler: " + ", ".join(f"{a} ({n}x)" for a, n in arts.most_common(10)) + ".")
    out.append("Top-Songs: " + "; ".join(f"{s} ({n}x)" for s, n in songs.most_common(8)) + ".")
    out.append("Meist gehört um: " + ", ".join(f"{h} Uhr" for h, _ in hours.most_common(3)) + ".")
    out.append("Zuletzt: " + "; ".join(f"{x['t']} – {x['a']}" for x in L[-8:][::-1]) + ".")
    return " ".join(out)
