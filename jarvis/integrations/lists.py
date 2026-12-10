"""Listen: Einkaufsliste (kommt automatisch, wenn der Chef beim Supermarkt ist), Packlisten (von ChatGPT erstellt), beliebige eigene Listen."""
import re, time
from jarvis.core import state
SHOPS = re.compile(r"edeka|rewe|aldi|lidl|netto|penny|kaufland|norma|supermarkt|dm\b|rossmann|müller|getränke", re.I)

def _all() -> dict: return state.get("lists", {}) or {}
def _save(d): state.put("lists", d)
def norm(name: str) -> str:
    n = (name or "einkauf").lower().strip()
    n = re.sub(r"(liste|list)$", "", re.sub(r"[^\wäöüß ]", "", n)).strip()
    return {"einkaufs": "einkauf", "einkaufen": "einkauf", "shopping": "einkauf", "": "einkauf"}.get(n, n)
def _cap(x: str) -> str: return " ".join(w if w in ("und", "oder", "zu", "bei", "am", "im") else w[:1].upper() + w[1:] for w in x.split())
def title(n: str) -> str: return "Einkaufsliste" if n == "einkauf" else ("Packliste " + _cap(n[4:].strip()) if n.startswith("pack") else _cap(n) + "-Liste")

def split_items(text: str) -> list[str]:
    parts = re.split(r",|\bund\b|\bsowie\b|\+|;|\n", text)
    return [re.sub(r"^\s*(?:noch |auch |bitte |etwas |ein paar |eine? |einen |zwei |drei )*", "", p).strip(" .!?").strip() for p in parts if p.strip(" .!?")]

def add(items: list[str], name: str = "einkauf") -> str:
    d = _all(); n = norm(name); L = d.get(n, [])
    have = {x["t"].lower() for x in L}
    new = [i[0].upper() + i[1:] for i in items if i and i.lower() not in have]
    L += [{"t": i, "ts": time.time()} for i in new]; d[n] = L; _save(d)
    if not new: return f"Steht schon auf der {title(n)}, Chef."
    return f"Auf der {title(n)}: {', '.join(new)}. Jetzt {len(L)} {'Sache' if len(L) == 1 else 'Sachen'}."

def remove(items: list[str], name: str = "einkauf") -> str:
    d = _all(); n = norm(name); L = d.get(n, []); gone = []
    for i in items:
        hit = [x for x in L if i.lower() in x["t"].lower() or x["t"].lower() in i.lower()]
        for x in hit: L.remove(x); gone.append(x["t"])
    d[n] = L; _save(d)
    return f"Abgehakt: {', '.join(gone)}." + (f" Noch {len(L)} offen." if L else " Liste ist leer.") if gone else "Das steht nicht drauf, Chef."

def remove_any(items: list[str]) -> str:
    d = _all()
    for n in ["einkauf"] + [k for k in d if k != "einkauf"]:
        L = d.get(n, [])
        if any(i.lower() in x["t"].lower() or x["t"].lower() in i.lower() for i in items for x in L): return remove(items, n)
    return "Das steht auf keiner Liste, Chef."
def clear(name: str = "einkauf") -> str:
    d = _all(); n = norm(name); k = len(d.get(n, [])); d[n] = []; _save(d)
    return f"{title(n)} geleert ({k} Sachen)."

def show(name: str = "einkauf", spoken: bool = False) -> str:
    n = norm(name); L = _all().get(n, [])
    if not L: return f"Die {title(n)} ist leer, Chef."
    if spoken: return f"Auf der {title(n)} stehen {len(L)} Sachen: " + ", ".join(x["t"] for x in L) + "."
    return f"{'🛒' if n == 'einkauf' else '🎒' if n.startswith('pack') else '📝'} {title(n)} ({len(L)}):\n" + "\n".join(f"☐ {x['t']}" for x in L)

def names() -> list[str]: return [k for k, v in _all().items() if v]

def at_shop(region: str):
    """Beim Betreten eines Supermarkts: Einkaufsliste schicken (hoechstens alle 2 h)."""
    if not SHOPS.search(region): return None
    L = _all().get("einkauf", [])
    if not L or time.time() - float(state.get("shoplist_sent", 0) or 0) < 7200: return None
    state.put("shoplist_sent", time.time())
    return f"🛒 Sie sind bei {region}, Chef. Ihre Einkaufsliste:\n" + "\n".join(f"☐ {x['t']}" for x in L) + "\n\nSchreiben Sie „hab Milch“ zum Abhaken oder „Einkauf erledigt“."

def packlist(spec: str) -> str:
    """ChatGPT erstellt eine Packliste (Ziel, Dauer, Wetter, Anlass) und speichert sie."""
    import asyncio
    from jarvis.brain import codex_bridge
    prompt = (f"Erstelle eine praktische Packliste für einen Jugendlichen: {spec}. Denk an Wetter/Jahreszeit (jetzt: {time.strftime('%B')}), Dauer und Anlass. "
              "Nur die Gegenstände, einer pro Zeile, ohne Nummern, ohne Überschriften, höchstens 25 Zeilen, Mengen in Klammern wenn sinnvoll (z. B. „T-Shirts (3)“).")
    out, _ = asyncio.run(codex_bridge.ask(prompt, context="", effort="low"))
    items = [re.sub(r"^[\-•*☐\d.)\s]+", "", l).strip() for l in out.splitlines() if l.strip()]
    items = [i for i in items if 1 < len(i) < 80][:25]
    n = "pack " + re.sub(r"\b(für|nach|zu|zum|zur|\d+\s*tage?)\b", " ", spec.lower()).split(",")[0].strip()[:30]
    d = _all(); d[norm(n)] = [{"t": i, "ts": time.time()} for i in items]; _save(d)
    return f"🎒 {title(norm(n))} ({len(items)}):\n" + "\n".join(f"☐ {i}" for i in items) + "\n\nAbhaken mit „hab Ladekabel gepackt“."
