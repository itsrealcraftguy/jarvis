"""Bildersuche: Wikimedia Commons (frei lizenziert, ohne Konto). Claude schaut sich die Kandidaten an und waehlt passende aus,
bevor etwas verschickt wird. Ergebnis: [(jpeg_bytes, bildunterschrift)]"""
import asyncio, base64, json, re, subprocess, tempfile, logging, urllib.parse, urllib.request
log = logging.getLogger("jarvis.imagesearch")
API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "JarvisSelfHosted/1.0 (private home assistant)"}

def _get(url: str, params: dict | None = None, timeout=20) -> bytes:
    """urllib statt httpx: Wikimedia blockt httpx (Robot-Policy), urllib mit sauberem User-Agent geht."""
    if params: url += "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r: return r.read(15_000_000)

def _strip(html: str) -> str: return re.sub(r"<[^>]+>", "", html or "").strip()

def commons(q: str, limit: int = 12) -> list[dict]:
    p = {"action": "query", "format": "json", "generator": "search", "gsrsearch": f"filetype:bitmap {q}", "gsrnamespace": 6, "gsrlimit": limit,
         "prop": "imageinfo", "iiprop": "url|extmetadata|mime", "iiurlwidth": 1024}
    r = json.loads(_get(API, p, 15))
    out = []
    for pg in sorted((r.get("query", {}) or {}).get("pages", {}).values(), key=lambda x: x.get("index", 99)):
        ii = (pg.get("imageinfo") or [{}])[0]; md = ii.get("extmetadata", {})
        if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp"): continue
        out.append({"url": ii.get("thumburl") or ii.get("url"), "title": pg.get("title", "").removeprefix("File:").rsplit(".", 1)[0],
                    "author": _strip(md.get("Artist", {}).get("value", ""))[:60], "license": md.get("LicenseShortName", {}).get("value", "")})
    return out

def _jpeg(raw: bytes) -> bytes | None:
    with tempfile.NamedTemporaryFile(suffix=".img") as t:
        t.write(raw); t.flush()
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", t.name, "-frames:v", "1", "-vf", "scale='min(1024,iw)':-2", "-q:v", "4", "-f", "image2", "-c:v", "mjpeg", "pipe:1"], capture_output=True, timeout=30)
    return r.stdout if r.returncode == 0 and r.stdout else None

def _download(c: dict) -> bytes | None:
    try:
        return _jpeg(_get(c["url"]))
    except Exception: return None

async def find(query: str, n: int = 1) -> list[tuple[bytes, str]]:
    """Bis zu n passende Bilder. Sucht deutsch, dann (falls duenn) mit englischer Uebersetzung; Claude prueft die Kandidaten."""
    from jarvis.brain import claude_bridge
    n = max(1, min(4, n)); query = re.sub(r"^(einem|einer|einen|eine|ein|dem|der|den|die|das)\s+", "", query.strip(), flags=re.I)
    try:                                                  # Commons ist meist englisch beschriftet: beide Sprachen parallel
        en, _ = await claude_bridge.ask(f"Übersetze diesen Bild-Suchbegriff ins Englische, nur die Wörter, nichts sonst: {query}", context="", effort="low")
        en = en.strip().strip('".')
    except Exception: en = ""
    qs = [query] + ([en] if en and en.lower() != query.lower() else [])
    res = await asyncio.gather(*[asyncio.to_thread(commons, q, 8) for q in qs], return_exceptions=True)
    lists = [r for r in res if isinstance(r, list)]
    cands, seen = [], set()
    for i in range(8):                                    # abwechselnd aus beiden Listen
        for L2 in lists:
            if i < len(L2) and L2[i]["url"] not in seen: seen.add(L2[i]["url"]); cands.append(L2[i])
    cands = cands[:10]
    if not cands: return []
    imgs = await asyncio.gather(*[asyncio.to_thread(_download, c) for c in cands])
    pool = [(c, im) for c, im in zip(cands, imgs) if im]
    if not pool: return []
    # Claude schaut sich alle an und waehlt aus (passend, gute Qualitaet, nichts Unpassendes)
    prompt = (f"Der Boss möchte {n} Bild(er) zu: „{query}“. Hier sind {len(pool)} Kandidaten (Bild 1 bis {len(pool)} in dieser Reihenfolge, Titel: "
              + "; ".join(f"{i+1}: {c['title'][:60]}" for i, (c, _) in enumerate(pool))
              + f"). Wähle die {n} besten: wirklich zum Wunsch passend, gut erkennbar, schön, nichts Anstößiges. Bevorzuge ECHTE Fotos des Motivs selbst (z. B. ein lebendes Tier, das echte Gebäude) statt Statuen, Zeichnungen, Wappen, Karten, Diagramme oder Briefmarken, außer der Boss will genau das. "
              "Antworte NUR mit JSON: {\"wahl\": [Nummern, beste zuerst]}. Wenn keins passt: {\"wahl\": []}.")
    try:
        out, _ = await claude_bridge.ask(prompt, context="", effort="low", images=[("image/jpeg", base64.b64encode(im).decode()) for _, im in pool])
        pick = json.loads(re.search(r"\{.*\}", out, re.S).group(0)).get("wahl", [])
    except Exception as e:
        log.warning("auswahl: %s", str(e)[:100]); pick = list(range(1, n + 1))
    res = []
    for k in pick[:n]:
        if isinstance(k, int) and 1 <= k <= len(pool):
            c, im = pool[k - 1]
            cap = c["title"].replace("_", " ") + (f" · {c['author']}" if c["author"] else "") + (f" · {c['license']}" if c["license"] else "") + " · Wikimedia Commons"
            res.append((im, cap))
    return res
