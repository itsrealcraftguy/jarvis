"""Themen, zu denen Jarvis nichts mehr melden soll ("Melde nichts mehr wegen der Echo"). Dauerhaft in state.json."""
import re
from jarvis.core import state
TOPICS = {"echo": ("der Echo", r"echo|show"), "pc": ("deines PCs", r"\bpc\b|computer|rechner"), "minecraft": ("des Minecraft-Servers", r"minecraft|mc[- ]?server"),
          "charon": ("Charon", r"charon|stimme|kontingent"), "telefon": ("des Telefons", r"telefon|anruf|sip"), "schule": ("der Schule", r"schule|edupage|stundenplan")}
def muted(topic: str) -> bool: return topic in state.get("muted_topics", [])
def _find(t: str):
    for k, (_, rx) in TOPICS.items():
        if re.search(rx, t): return k
def handle(t: str):
    """Sprach-/Textbefehl -> Antwort oder None."""
    t = t.lower().strip(" .!?")
    if re.search(r"(was|welche themen).*(ignorierst|meldest du nicht|stumm)", t):
        m = state.get("muted_topics", []); return "Ich melde nichts wegen " + ", ".join(TOPICS[x][0] for x in m) + "." if m else "Ich melde zu allem, Boss."
    wieder = re.search(r"(wieder|doch)\b", t) and re.search(r"(melde|meld|sag|schreib|informier)", t)
    nichts = re.search(r"(melde|meld|sag|schreib|informier|nerv|spamm)\w*.*(nichts|nicht|kein\w*|nie)\b.*(mehr|wegen|zu|über|von|bei)?", t) or re.search(r"(ignorier\w*|ist mir egal|egal)\b", t) or re.search(r"(hör auf|hoer auf).*(echo|pc|minecraft|charon|telefon|schule)", t)
    k = _find(t)
    if not k or not (wieder or nichts): return None
    m = state.get("muted_topics", []); name = TOPICS[k][0]
    if wieder:
        if k in m: m.remove(k)
        state.put("muted_topics", m); return f"Alles klar, Boss. Ich melde mich wieder wegen {name}."
    if k not in m: m.append(k)
    state.put("muted_topics", m); return f"Alles klar, Boss. Ich melde nichts mehr wegen {name}."
