"""Ueberwachungen: neue Minecraft-Version, GitHub-Releases, Webseiten-Aenderungen (optional mit Bedingung, z. B. Preis unter X).
Alle 30 Min geprueft; Meldung per WhatsApp (bzw. Telegram). Webseiten: nur bei geaendertem Text wird (falls Bedingung) ChatGPT gefragt."""
import hashlib, html, json, logging, re, time, urllib.request
from jarvis.core import state
log = logging.getLogger("jarvis.watch")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) JarvisSelfHosted/1.0"}

def _get(url: str, timeout=20) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r: return r.read(3_000_000)
def _text(raw: bytes) -> str:
    s = raw.decode("utf-8", "ignore")
    s = re.sub(r"(?is)<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", s)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s)); return re.sub(r"\s+", " ", s).strip()

def all_() -> list: return state.get("watches", []) or []
def _save(L): state.put("watches", L)

def add(kind: str, target: str, cond: str = "", label: str = "") -> str:
    L = all_()
    if any(w["kind"] == kind and w["target"] == target and w.get("cond", "") == cond for w in L): return "Das beobachte ich schon, Chef."
    w = {"id": max([x["id"] for x in L] + [0]) + 1, "kind": kind, "target": target, "cond": cond, "label": label or target, "last": None, "t": time.time()}
    try: w["last"] = _current(w)
    except Exception as e: return f"Das kann ich gerade nicht abrufen, Chef ({str(e)[:60]})."
    L.append(w); _save(L)
    first = {"minecraft": f"Aktuell ist Minecraft {w['last']}.", "github": f"Aktuelles Release: {w['last']}."}.get(kind, "")
    return f"👀 Beobachte ich ab jetzt (Nr. {w['id']}): {w['label']}" + (f", Bedingung: {cond}" if cond else "") + f". {first}".rstrip() + " Ich sag Bescheid."

def remove(ref: str) -> str:
    L = all_(); keep = [w for w in L if not (str(w["id"]) == ref.strip() or ref.lower() in w["label"].lower())]
    _save(keep); n = len(L) - len(keep)
    return f"Okay, {n} Überwachung{'en' if n != 1 else ''} beendet." if n else "Die finde ich nicht, Chef."

def describe() -> str:
    L = all_()
    if not L: return "Ich beobachte gerade nichts für dich, Chef."
    return "👀 Ich beobachte:\n" + "\n".join(f"{w['id']}. {w['label']}" + (f" (wenn: {w['cond']})" if w.get("cond") else "") for w in L)

def _current(w) -> str:
    k = w["kind"]
    if k == "minecraft":
        j = json.loads(_get("https://launchermeta.mojang.com/mc/game/version_manifest_v2.json")); return j["latest"]["release"]
    if k == "github":
        try: j = json.loads(_get(f"https://api.github.com/repos/{w['target']}/releases/latest")); return j.get("tag_name") or j.get("name")
        except Exception:
            j = json.loads(_get(f"https://api.github.com/repos/{w['target']}/tags")); return j[0]["name"] if j else "keins"
    t = _text(_get(w["target"]))
    return hashlib.sha1(t.encode()).hexdigest()[:16] + "|" + t[:4000]

def _cond_met(w, text: str):
    import asyncio
    from jarvis.brain import codex_bridge
    p = (f"Webseite (Auszug): {text[:3500]}\n\nBedingung des Chefs: „{w['cond']}“. Ist sie JETZT erfüllt? "
         "Antworte NUR mit JSON: {\"erfuellt\": true/false, \"kurz\": \"ein Satz mit dem relevanten Wert, z. B. Preis jetzt 39,99 €\"}")
    out, _ = asyncio.run(codex_bridge.ask(p, context="", effort="low"))
    j = json.loads(re.search(r"\{.*\}", out, re.S).group(0)); return bool(j.get("erfuellt")), j.get("kurz", "")

def check_all():
    from jarvis.core import notify
    L = all_(); changed = False
    for w in L:
        try: cur = _current(w)
        except Exception as e: log.warning("watch %s: %s", w["id"], str(e)[:80]); continue
        if cur == w.get("last"): continue
        old = w.get("last"); w["last"] = cur; changed = True
        if w["kind"] == "minecraft": notify.text(f"🎮 Neues Minecraft-Update: {cur} (vorher {old}).")
        elif w["kind"] == "github": notify.text(f"📦 {w['label']}: neues Release {cur} (vorher {old}).\nhttps://github.com/{w['target']}/releases")
        else:
            text = cur.split("|", 1)[1]
            if w.get("cond"):
                try: ok, kurz = _cond_met(w, text)
                except Exception as e: log.warning("cond: %s", e); continue
                if ok and not w.get("met"): notify.text(f"🔔 {w['label']}: {kurz}\n{w['target']}"); w["met"] = True
                elif not ok: w["met"] = False
            else: notify.text(f"🔔 {w['label']} hat sich geändert.\n{w['target']}")
    if changed: _save(L)

async def job():
    import asyncio
    await asyncio.to_thread(check_all)
