"""Preis-Alarm: "sag Bescheid, wenn GTA 6 unter 50 Euro kostet". Zweimal am Tag sucht ChatGPT (Websuche) den
guenstigsten aktuellen Preis in Deutschland; liegt er unter dem Limit, kommt eine Nachricht mit Shop + Link."""
import json, re, time
from jarvis.core import state

def _all() -> list: return state.get("price_watches", []) or []
def _num(s: str) -> float: return float(s.replace(".", "").replace(",", ".")) if "," in s else float(s)

def parse(t: str):
    m = re.search(r"(?:sag|gib)\w*\s+(?:mir\s+)?bescheid,?\s+(?:wenn|sobald|falls)\s+(?:es\s+)?(.+?)\s+(?:unter|für unter|weniger als|billiger als|günstiger als|für maximal|für höchstens)\s+(\d+(?:[.,]\d+)?)\s*(?:€|euro|eur)", t) \
        or re.search(r"preis-?alarm\s*(?:für\s+)?(.+?)\s+(?:unter|bei|ab)\s+(\d+(?:[.,]\d+)?)\s*(?:€|euro|eur)?", t)
    if m:
        item = re.sub(r"^(die|der|das|den|ein|eine|einen)\s+", "", re.sub(r"\s+(kostet|gibt|ist|wird|im angebot|im sale|reduziert)$", "", m.group(1).strip(" ,.")).strip())
        return ("add", item, _num(m.group(2)))
    if re.search(r"(welche|meine)\s+preis-?alarme|preis-?alarme\s+(anzeigen|liste)", t): return ("list",)
    m = re.search(r"(?:lösch|entfern|stopp)\w*\s+(?:den\s+)?preis-?alarm\s+(?:für\s+|nr\.?\s*)?(.+)", t)
    if m: return ("del", m.group(1).strip())
    return None

def add(item: str, maxp: float) -> str:
    L = _all(); L.append({"id": max([x["id"] for x in L] + [0]) + 1, "item": item, "max": maxp, "t": time.time(), "last": None}); state.put("price_watches", L)
    return f"💸 Preis-Alarm an: Ich schau zweimal am Tag nach „{item}“ und sag Bescheid, sobald es unter {maxp:g} Euro gibt."

def listing() -> str:
    L = _all()
    if not L: return "Sie haben keine Preis-Alarme. Sagen Sie z. B. „sag Bescheid, wenn GTA 6 unter 50 Euro kostet“."
    return "💸 Preis-Alarme: " + "; ".join(f"{x['id']}. {x['item']} unter {x['max']:g} €" + (f" (zuletzt {x['last']:g} €)" if x.get("last") else "") for x in L) + "."

def delete(ref: str) -> str:
    L = _all(); keep = [x for x in L if not (str(x["id"]) == ref.strip() or ref.lower() in x["item"].lower())]
    if len(keep) == len(L): return "Den Preis-Alarm finde ich nicht."
    state.put("price_watches", keep); return "Preis-Alarm gelöscht."

async def check():
    """Fuer jeden Alarm den guenstigsten Preis suchen; drunter -> melden und Alarm entfernen."""
    from jarvis.brain import codex_bridge
    from jarvis.core import notify, actions
    if actions.halted(): return
    L = _all(); keep = []
    for x in L:
        prompt = (f"Benutze unbedingt die Websuche (z. B. „{x['item']} preis idealo“ oder geizhals.de) und finde den aktuell günstigsten Neupreis in Deutschland für: „{x['item']}“ "
                  "(seriöse Shops oder Preisvergleich, Versand nach DE). Nimm den niedrigsten Preis, den du konkret findest. "
                  'Antworte am Ende NUR mit JSON: {"preis": <Zahl in Euro>, "shop": "<Shop>", "url": "<Link>"}; nur wenn es das Produkt wirklich nirgends zu kaufen gibt: {"preis": null}.')
        try:
            out, _ = await codex_bridge.ask(prompt, context="", effort="medium")
            j = json.loads(re.search(r"\{.*\}", out or "", re.S).group(0)); p = j.get("preis")
        except Exception: keep.append(x); continue
        if p is None: keep.append(x); continue
        p = float(p); x["last"] = p
        if p <= x["max"]:
            try: notify.text(f"💸 Preis-Alarm: „{x['item']}“ gibt's gerade für {p:g} € bei {j.get('shop', '?')} (dein Limit: {x['max']:g} €).\n{j.get('url', '')}")
            except Exception: pass
            actions.log("Preis-Alarm", f"{x['item']} {p:g} €")
        else: keep.append(x)
    state.put("price_watches", keep)
