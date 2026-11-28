"""Musik fuer die Echo: yt-dlp (Suche + direkte Audio-URL), Cover, synchroner Songtext (LRCLIB). Alles serverseitig."""
import asyncio, json, re, subprocess, httpx
YTDLP = "/opt/jarvis/.venv/bin/yt-dlp"
def _clean(t: str) -> str:
    t = re.sub(r"\s*[\(\[][^\)\]]*(official|audio|video|lyrics?|visuali[sz]er|hd|4k|remaster\w*)[^\)\]]*[\)\]]", "", t, flags=re.I)
    return re.sub(r"\s*(ft\.?|feat\.?)\s.*$", "", t, flags=re.I).strip(" -–")
def resolve(query: str) -> dict:
    out = subprocess.run([YTDLP, "-q", "--no-warnings", "-f", "bestaudio[ext=m4a]/bestaudio", "--no-playlist", "--print", "%(title)s|%(uploader)s|%(duration)s|%(thumbnail)s|%(artist)s|%(track)s", "--print", "urls", f"ytsearch1:{query}"],
                         capture_output=True, text=True, timeout=90).stdout.strip().split("\n")
    if len(out) < 2: raise RuntimeError("nichts gefunden")
    title, uploader, dur, thumb, artist, track = (out[0].split("|") + [""] * 6)[:6]
    artist = artist if artist not in ("", "NA") else re.sub(r" - Topic$", "", uploader)
    track = track if track not in ("", "NA") else _clean(title.split(" - ", 1)[-1])
    return {"title": track, "artist": artist, "duration": int(float(dur)) if dur not in ("", "NA") else 0, "cover": thumb, "url": out[1]}
async def lyrics(artist: str, title: str, duration: int) -> list[dict]:
    """[{t: Sekunden, line: Text}] synchron, sonst leer."""
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.get("https://lrclib.net/api/search", params={"track_name": title, "artist_name": artist})
            for it in r.json():
                if it.get("syncedLyrics") and (not duration or abs((it.get("duration") or duration) - duration) < 8):
                    return [{"t": int(m.group(1)) * 60 + float(m.group(2)), "line": m.group(3).strip()} for m in re.finditer(r"\[(\d+):([\d.]+)\](.*)", it["syncedLyrics"]) if m.group(3).strip()]
    except Exception: pass
    return []
async def prepare(query: str) -> dict:
    info = await asyncio.to_thread(resolve, query); info["lyrics"] = await lyrics(info["artist"], info["title"], info["duration"]); return info

def search_ids(query: str, n: int = 8) -> list[dict]:
    out = subprocess.run([YTDLP, "-q", "--no-warnings", "--flat-playlist", "--print", "%(id)s|%(title)s|%(duration)s", f"ytsearch{n}:{query}"], capture_output=True, text=True, timeout=60).stdout.strip().split("\n")
    res = []
    for l in out:
        p = l.split("|")
        if len(p) >= 3 and p[0]:
            try: dur = int(float(p[2]))
            except Exception: dur = 0
            if 60 <= dur <= 900: res.append({"id": p[0], "title": p[1]})
    return res
def resolve_id(vid: str) -> dict:
    out = subprocess.run([YTDLP, "-q", "--no-warnings", "-f", "bestaudio[ext=m4a]/bestaudio", "--no-playlist", "--print", "%(title)s|%(uploader)s|%(duration)s|%(thumbnail)s|%(artist)s|%(track)s", "--print", "urls", f"https://www.youtube.com/watch?v={vid}"],
                         capture_output=True, text=True, timeout=90).stdout.strip().split("\n")
    if len(out) < 2: raise RuntimeError("nicht abspielbar")
    title, uploader, dur, thumb, artist, track = (out[0].split("|") + [""] * 6)[:6]
    artist = artist if artist not in ("", "NA") else re.sub(r" - Topic$", "", uploader)
    track = track if track not in ("", "NA") else _clean(title.split(" - ", 1)[-1])
    return {"title": track, "artist": artist, "duration": int(float(dur)) if dur not in ("", "NA") else 0, "cover": thumb, "url": out[1]}
async def prepare_id(vid: str) -> dict:
    info = await asyncio.to_thread(resolve_id, vid); info["lyrics"] = await lyrics(info["artist"], info["title"], info["duration"]); return info
