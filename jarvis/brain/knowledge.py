"""Zweites Gehirn: Markdown-Wissensbasis (git-versioniert) + SQLite-FTS5. Keine Passwoerter/Gesundheitsdaten."""
import os, re, sqlite3, subprocess, time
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
    if BLOCK.search(fact) or BLOCK.search(topic): return "Das speichere ich nicht, Chef. Es wirkt sensibel."
    replaced = ""
    try:
        for c in conflicts(fact, topic):
            if c["share"] >= 0.6 and c["area"] == area:
                _rewrite(c["id"], None); replaced = c["text"]; break
    except Exception: pass
    f = ROOT / area / (re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-") + ".md")
    new = not f.exists()
    with f.open("a") as fh: fh.write(("# " + topic + "\n" if new else "") + f"\n- {fact} ({time.strftime('%Y-%m-%d')})\n")
    _git("add", "-A"); _git("commit", "-qm", f"merke: {topic}"); reindex()
    try:
        from jarvis.core import flows; flows.emit("r:ich", "r:wissen", "Gelernt: " + topic + " – " + fact, "learn"); flows.dirty()
    except Exception: pass
    return f"Gemerkt, Chef. Den älteren Eintrag „{replaced[:80]}“ habe ich dafür ersetzt." if replaced else "Gemerkt, Chef."
def forget(topic: str) -> str:
    hit = [f for f in ROOT.rglob("*.md") if topic.lower().replace(" ", "-") in f.stem or topic.lower() in f.read_text().lower()]
    hit = [f for f in hit if f.parent.name == "notizen" or topic.lower().replace(" ", "-") in f.stem]   # Seeds nur per Name loeschbar
    if not hit: return "Dazu habe ich nichts, Chef."
    for f in hit: f.unlink()
    _git("add", "-A"); _git("commit", "-qm", f"vergessen: {topic}"); reindex(); return f"Vergessen, Chef: {', '.join(f.stem for f in hit)}."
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
    if not items: return "Ich habe noch nichts Dauerhaftes über Sie gespeichert, Chef."
    n = sum(len(v) for v in items.values())
    if spoken:
        parts = [f"{AREA.get(a, a)}: " + ", ".join(t for t, _ in v[:4]) for a, v in items.items()]
        return f"Ich habe {n} Einträge über Sie, Chef. " + ". ".join(parts) + ". Fragen Sie nach einem Thema für Details, oder sagen Sie „vergiss …“."
    out = [f"Das weiß ich über Sie, Chef ({n} Einträge):"]
    for a, v in items.items():
        out.append(f"\n{AREA.get(a, a)}")
        out += [f"• {t}: {x}" for t, x in v]
    out.append("\nFalsches löschen: „vergiss <Thema>“.")
    return "\n".join(out)

# ---- Gedaechtnis 2.0: einzelne Eintraege, Korrektur, Widersprueche, Zeitleiste (Jarvis 2.0, Stufe 2)
_ENTRY = re.compile(r"^\s*[-*]\s+(.*?)(?:\s+\((\d{4}-\d{2}-\d{2})\))?\s*$")
_W = re.compile(r"[a-zäöüß0-9]{3,}", re.I)
_SKIP = set("das die der den dem des ein eine einen und oder aber ist sind war hat haben wird mit von bei aus nach für auf zum zur dass nicht noch auch sehr jetzt mein meine dein deine sein seine boss chef".split()) | {os.environ.get("OWNER_NAME", "").lower()}

def _words(s: str) -> set:
    return {w.lower() for w in _W.findall(s) if w.lower() not in _SKIP}

def entries() -> list[dict]:
    """Alle Einzel-Eintraege: {id, path, topic, area, text, date}. id = 'pfad#zeile' (stabil bis zur naechsten Aenderung der Datei)."""
    init(); out = []
    for f in sorted(ROOT.rglob("*.md")):
        lines = f.read_text().splitlines(); topic = f.stem.replace("-", " ")
        for i, l in enumerate(lines):
            if l.startswith("#"): topic = l.lstrip("# ").strip() or topic; continue
            if not l.strip(): continue
            m = _ENTRY.match(l); text = (m.group(1) if m else l).strip(); date = m.group(2) if m and m.group(2) else ""
            out.append({"id": f"{f.relative_to(ROOT)}#{i}", "path": str(f.relative_to(ROOT)), "topic": topic, "area": f.parent.name, "text": text, "date": date})
    return out

def find_entries(hint: str, k: int = 5) -> list[dict]:
    """Eintraege, die am besten zu einer losen Beschreibung passen (Wortueberlappung, Thema zaehlt mit)."""
    q = _words(hint)
    if not q: return []
    scored = []
    for e in entries():
        w = _words(e["text"]) | _words(e["topic"])
        hit = len(q & w)
        if hit: scored.append((hit / len(q), hit, e))
    scored.sort(key=lambda x: (-x[0], -x[1]))
    return [e for s, h, e in scored if s >= 0.5][:k]

def _rewrite(entry_id: str, new_line: str | None) -> bool:
    path, _, idx = entry_id.partition("#"); f = ROOT / path
    if not f.exists() or not idx.isdigit(): return False
    lines = f.read_text().splitlines(); i = int(idx)
    if i >= len(lines): return False
    if new_line is None: del lines[i]
    else: lines[i] = new_line
    body = [l for l in lines if l.strip() and not l.startswith("#")]
    if body: f.write_text("\n".join(lines) + "\n")
    else: f.unlink()
    return True

def conflicts(fact: str, topic: str = "") -> list[dict]:
    """Moegliche Widersprueche: aehnlicher Eintrag (gleiches Thema/gleiche Woerter), aber andere Zahlen oder Namen."""
    new = _words(fact); out = []
    if len(new) < 2: return []
    for e in entries():
        old = _words(e["text"])
        if not old or e["text"].strip().lower() == fact.strip().lower(): continue
        share = len(new & old) / max(1, min(len(new), len(old)))
        same_topic = topic and topic.lower() in e["topic"].lower()
        if (share >= 0.5 or (same_topic and share >= 0.34)) and (new - old) and (old - new):
            out.append(dict(e, share=round(share, 2)))
    return out[:3]

def update_fact(hint: str, new_fact: str) -> str:
    """'Korrigier X: Y' -> den passendsten Eintrag ersetzen (Historie bleibt in git)."""
    if BLOCK.search(new_fact): return "Das speichere ich nicht, Chef. Es wirkt sensibel."
    hits = find_entries(hint, k=3)
    if not hits: return "Dazu finde ich keinen Eintrag, Chef. Sagen Sie mir ein Stichwort, das darin vorkommt."
    e = hits[0]
    _rewrite(e["id"], f"- {new_fact} ({time.strftime('%Y-%m-%d')})")
    _git("add", "-A"); _git("commit", "-qm", f"korrigiert: {e['topic']}"); reindex()
    return f"Korrigiert, Chef. Statt „{e['text'][:80]}“ steht jetzt „{new_fact[:80]}“."

def forget_fact(hint: str) -> str:
    """Einzelnen Eintrag loeschen. Passt die Beschreibung auf ein ganzes Thema, faellt es auf forget() zurueck."""
    hits = find_entries(hint, k=3)
    if not hits: return forget(hint)
    e = hits[0]; _rewrite(e["id"], None)
    _git("add", "-A"); _git("commit", "-qm", f"vergessen: {e['topic']} – {e['text'][:60]}"); reindex()
    return f"Vergessen, Chef: „{e['text'][:90]}“."

def timeline(days: int = 30, limit: int = 15) -> list[dict]:
    """Chronik aus der git-Historie der Wissensbasis (echte Zeitpunkte): gemerkt / korrigiert / vergessen."""
    init()
    r = subprocess.run(["git", "-C", str(ROOT), "log", f"--since={days} days ago", f"-{limit}", "--format=%ad\t%s", "--date=format:%Y-%m-%d %H:%M"], capture_output=True, text=True)
    out = []
    for line in r.stdout.splitlines():
        when, _, msg = line.partition("\t"); kind, _, what = msg.partition(": ")
        if kind not in ("merke", "korrigiert", "vergessen"): continue
        out.append({"when": when, "kind": {"merke": "gemerkt", "korrigiert": "korrigiert", "vergessen": "vergessen"}[kind], "what": what})
    return out

def timeline_text(days: int = 30, spoken: bool = True) -> str:
    t = timeline(days, limit=8 if spoken else 25)
    if not t: return f"In den letzten {days} Tagen hat sich in meinem Gedächtnis nichts geändert, Chef."
    if spoken:
        return "Zuletzt im Gedächtnis: " + "; ".join(f"am {x['when'][8:10]}.{x['when'][5:7]}. {x['what']} {x['kind']}" for x in t[:5]) + "."
    return "Gedächtnis-Zeitleiste:\n" + "\n".join(f"{x['when']}  {x['kind']}: {x['what']}" for x in t)


# ---- Memory Explorer (Web): Bearbeiten per ID, nur wenn der alte Text noch stimmt (keine veraltete Ansicht trifft den falschen Eintrag)
def _entry(entry_id: str) -> dict | None:
    return next((e for e in entries() if e["id"] == entry_id), None)

def edit_entry(entry_id: str, old_text: str, new_text: str) -> tuple[bool, str]:
    new_text = " ".join((new_text or "").split())
    if not new_text: return False, "Leerer Text."
    if BLOCK.search(new_text): return False, "Das wirkt sensibel und wird nicht gespeichert."
    e = _entry(entry_id)
    if not e or e["text"] != old_text: return False, "Der Eintrag hat sich inzwischen geändert. Bitte neu laden."
    _rewrite(entry_id, f"- {new_text} ({time.strftime('%Y-%m-%d')})")
    _git("add", "-A"); _git("commit", "-qm", f"korrigiert: {e['topic']}"); reindex()
    return True, "Gespeichert."

def delete_entry(entry_id: str, old_text: str) -> tuple[bool, str]:
    e = _entry(entry_id)
    if not e or e["text"] != old_text: return False, "Der Eintrag hat sich inzwischen geändert. Bitte neu laden."
    _rewrite(entry_id, None)
    _git("add", "-A"); _git("commit", "-qm", f"vergessen: {e['topic']} – {e['text'][:60]}"); reindex()
    return True, "Gelöscht. Die alte Fassung bleibt in der Versionsgeschichte."
