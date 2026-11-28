"""Zweites Gehirn: Markdown-Wissensbasis (git-versioniert) + SQLite-FTS5. Keine Passwoerter/Gesundheitsdaten."""
import re, sqlite3, subprocess, time
from pathlib import Path
from jarvis.core.config import DATA
ROOT = DATA / "brain"; DB = DATA / "brain.sqlite"
DIRS = ["projekte", "schule", "plaene", "vorlieben", "entscheidungen", "personen", "notizen"]
BLOCK = re.compile(r"(passwort|password|kennwort|token|api[- ]?key|iban|pin\b|\bcode\b|geheim|diagnose|krankheit|medikament|arzt|therapie|\b\d{6,}\b)", re.I)

def _git(*a): subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True)
def init():
    for d in DIRS: (ROOT / d).mkdir(parents=True, exist_ok=True)
    if not (ROOT / ".git").exists(): _git("init", "-q"); _git("config", "user.email", "jarvis@local"); _git("config", "user.name", "Jarvis")
def reindex():
    con = sqlite3.connect(DB); con.execute("DROP TABLE IF EXISTS k"); con.execute("CREATE VIRTUAL TABLE k USING fts5(path, title, body, tokenize='unicode61 remove_diacritics 2')")
    for f in ROOT.rglob("*.md"):
        txt = f.read_text()
        for sec in re.split(r"\n(?=#+ )", txt):
            title = sec.split("\n", 1)[0].lstrip("# ").strip()
            if sec.strip(): con.execute("INSERT INTO k VALUES (?,?,?)", (str(f.relative_to(ROOT)), title, sec))
    con.commit(); con.close()
def search(q: str, k=5, maxchars=1800) -> str:
    STOP = set("das die der den dem des ein eine einen einem und oder aber ist sind war wie was wer wo wann wann warum wieso nicht noch auch mal mir mich dir dich ich du er sie wir ihr bitte kannst kann mach machen sag sage sagen gib gibst hast habe haben wird werden wurde für mit von bei aus nach vor über unter auf zum zur dass dann doch schon nur sehr hier dort heute morgen jetzt gerade etwas alles".split())
    words = [w for w in re.findall(r"\w{4,}", q.lower()) if w not in STOP]
    if not words or not DB.exists(): return ""
    con = sqlite3.connect(DB)
    try: rows = con.execute("SELECT path, body FROM k WHERE k MATCH ? ORDER BY bm25(k) LIMIT ?", (" OR ".join(words), k)).fetchall()
    except sqlite3.OperationalError: rows = []
    out, n = [], 0
    for p, b in rows:
        if n + len(b) > maxchars: break
        out.append(f"[{p}]\n{b.strip()}"); n += len(b)
    return "\n\n".join(out)
def remember(topic: str, fact: str, area="notizen") -> str:
    if BLOCK.search(fact) or BLOCK.search(topic): return "Das speichere ich nicht, Boss. Es wirkt sensibel."
    f = ROOT / area / (re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-") + ".md")
    new = not f.exists()
    with f.open("a") as fh: fh.write(("# " + topic + "\n" if new else "") + f"\n- {fact} ({time.strftime('%Y-%m-%d')})\n")
    _git("add", "-A"); _git("commit", "-qm", f"merke: {topic}"); reindex()
    try:
        from jarvis.core import flows; flows.emit("r:ich", "r:wissen", "Gelernt: " + topic + " – " + fact, "learn"); flows.dirty()
    except Exception: pass
    return "Gemerkt, Boss."
def forget(topic: str) -> str:
    hit = [f for f in ROOT.rglob("*.md") if topic.lower().replace(" ", "-") in f.stem or topic.lower() in f.read_text().lower()]
    hit = [f for f in hit if f.parent.name == "notizen" or topic.lower().replace(" ", "-") in f.stem]   # Seeds nur per Name loeschbar
    if not hit: return "Dazu habe ich nichts, Boss."
    for f in hit: f.unlink()
    _git("add", "-A"); _git("commit", "-qm", f"vergessen: {topic}"); reindex(); return f"Vergessen, Boss: {', '.join(f.stem for f in hit)}."
def seed():
    init()
    seeds = {"projekte/beispiel.md": "# Beispielprojekt\nHier stehen Fakten zu einem Projekt des Boss (Name, Ziel, Pfad).\n",
             "vorlieben/jarvis.md": "# Jarvis-Vorlieben\nAnrede Boss, kurze Antworten, kein Komma vor Boss beim Sprechen. Wakeword soll nie falsch auslösen.\n",
             "schule/schule.md": "# Schule\nName der Schule und EduPage-Subdomain (siehe EDUPAGE_SCHOOL).\n"}
    for p, t in seeds.items():
        f = ROOT / p
        if not f.exists(): f.write_text(t)
    _git("add", "-A"); _git("commit", "-qm", "seed"); reindex()

AREA = {"projekte": "Projekte", "schule": "Schule", "plaene": "Pläne", "vorlieben": "Vorlieben", "entscheidungen": "Entscheidungen", "personen": "Personen", "notizen": "Notizen"}
def about_me(spoken: bool = True) -> str:
    """'Was weisst du ueber mich?' -> alles Gespeicherte, nach Bereichen. Gesprochen kurz, im Chat als Liste."""
    init(); items = {}
    for f in sorted(ROOT.rglob("*.md")):
        body = [l.strip("-* ").strip() for l in f.read_text().splitlines() if l.strip() and not l.startswith("#")]
        if not body: continue
        first = re.split(r"(?<=[.!?])\s", " ".join(body))[0]
        items.setdefault(f.parent.name, []).append((f.stem.replace("-", " "), first))
    if not items: return "Ich habe noch nichts Dauerhaftes über dich gespeichert, Boss."
    n = sum(len(v) for v in items.values())
    if spoken:
        parts = [f"{AREA.get(a, a)}: " + ", ".join(t for t, _ in v[:4]) for a, v in items.items()]
        return f"Ich habe {n} Einträge über dich, Boss. " + ". ".join(parts) + ". Frag nach einem Thema für Details, oder sag „vergiss …“."
    out = [f"Das weiß ich über dich, Boss ({n} Einträge):"]
    for a, v in items.items():
        out.append(f"\n{AREA.get(a, a)}")
        out += [f"• {t}: {x}" for t, x in v]
    out.append("\nFalsches löschen: „vergiss <Thema>“.")
    return "\n".join(out)
