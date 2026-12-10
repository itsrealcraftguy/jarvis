"""Auftrags-Warteschlange: Nachtauftraege (Bericht am Morgen) und Sofort-Auftraege im Hintergrund.
Status/Abbrechen per Befehl; nach Neustart werden unterbrochene Auftraege fortgesetzt; bei ChatGPT-Limit bleiben sie in der Schlange."""
import asyncio, datetime as dt, logging, re, time
from jarvis.core import state
log = logging.getLogger("jarvis.tasks")
PAR = 2                                   # hoechstens 2 Auftraege gleichzeitig
_sem = None; _running: dict = {}

def _all() -> list: return state.get("tasks", []) or []
def _save(L): state.put("tasks", L[-60:])
def _upd(tid, **kw):
    L = _all()
    for x in L:
        if x["id"] == tid: x.update(kw)
    _save(L)

def add(text: str, mode: str = "night") -> str:
    L = _all(); tid = max([x["id"] for x in L] + [0]) + 1
    text = text.strip().rstrip(".")
    L.append({"id": tid, "t": text, "mode": mode, "status": "wartet", "created": time.time()}); _save(L)
    if mode == "now":
        asyncio.get_event_loop().create_task(_run_one(tid)) if _loop_ok() else None
        return f"📝 Auftrag {tid} läuft im Hintergrund, Chef: {text.strip()[:80]}. Ich melde mich, wenn er fertig ist. Status mit „was machst du gerade“."
    when = "morgen früh um 7" if dt.date.today().weekday() < 4 or dt.date.today().weekday() == 6 else "morgen um halb 10"
    return f"🌙 Notiert als Nachtauftrag {tid}: {text.strip()[:80]}. Den Bericht bekommen Sie {when}."

def _loop_ok() -> bool:
    try: asyncio.get_running_loop(); return True
    except RuntimeError: return False

def status_text() -> str:
    L = [x for x in _all() if x["status"] in ("wartet", "läuft", "pausiert") or (x["status"] in ("fertig", "fehler") and time.time() - x.get("finished", 0) < 12 * 3600)]
    if not L: return "Gerade keine Aufträge, Chef. Geben Sie mir einen mit „Auftrag: …“ oder „Heute Nacht: …“."
    def line(x):
        s = x["status"]
        if s == "läuft": s = f"läuft seit {int((time.time() - x.get('started', time.time())) / 60)} Min"
        elif s == "wartet": s = "wartet auf die Nacht" if x["mode"] == "night" else "wartet"
        elif s == "pausiert": s = "pausiert"
        return f"{x['id']}. {x['t'][:70]} – {s}"
    return "📋 Aufträge:\n" + "\n".join(line(x) for x in L)

def cancel(ref: str) -> str:
    L = _all(); hit = [x for x in L if str(x["id"]) == ref.strip() and x["status"] in ("wartet", "läuft")]
    if not hit: return "Den Auftrag finde ich nicht (oder er ist schon fertig), Chef."
    for x in hit:
        x["status"] = "abgebrochen"; t = _running.pop(x["id"], None)
        if t: t.cancel()
    _save(L); return f"Auftrag {ref} abgebrochen."

async def _run_one(tid: int):
    global _sem
    if _sem is None: _sem = asyncio.Semaphore(PAR)
    async with _sem:
        x = next((y for y in _all() if y["id"] == tid), None)
        if not x or x["status"] not in ("wartet", "läuft"): return
        _upd(tid, status="läuft", started=time.time())
        _running[tid] = asyncio.current_task()
        from jarvis.brain import codex_bridge
        prompt = ("[Hintergrund-Auftrag des Chefs. Recherchiere gründlich im Web, vergleiche mehrere Quellen und prüfe die Fakten, bevor du antwortest. "
                  "Schreib einen gut lesbaren Bericht auf Deutsch: zuerst 2-3 Sätze Fazit, dann die Details (gern mit kurzen Zwischenüberschriften und Spiegelstrichen), am Ende „Quellen:“ mit den wichtigsten Links. Höchstens ca. 500 Wörter.] "
                  + x["t"])
        try:
            out, _ = await codex_bridge.ask(prompt, context="", effort="medium")
            _upd(tid, status="fertig", finished=time.time(), result=out)
            if x["mode"] == "now": await asyncio.to_thread(deliver, [tid])
        except asyncio.CancelledError: _upd(tid, status="abgebrochen"); raise
        except RuntimeError as e:
            _upd(tid, status="wartet", tries=x.get("tries", 0) + 1); log.warning("auftrag %s: %s", tid, str(e)[:80])
        except Exception as e:
            _upd(tid, status="fehler", finished=time.time(), result=str(e)[:200]); log.error("auftrag %s: %s", tid, e)
        finally: _running.pop(tid, None)

def deliver(ids: list[int] | None = None):
    """Fertige, noch nicht zugestellte Berichte schicken: kurze Nachricht + Bericht als Datei."""
    from jarvis.core import notify
    from jarvis.integrations import whatsapp
    L = _all(); out = [x for x in L if x["status"] == "fertig" and not x.get("sent") and (ids is None or x["id"] in ids)]
    for x in out:
        r = x.get("result", ""); wa = re.sub(r"\*\*(.+?)\*\*", r"*\1*", re.sub(r"(?m)^#{1,6}\s+(.+)$", r"*\1*", r)); first = re.split(r"\n\s*\n", wa.strip(), 1)[0][:500]
        name = re.sub(r"[^\w]+", "-", x["t"].lower())[:40].strip("-") + ".md"
        sent = False
        try: sent = whatsapp.bot_status().get("connected") and whatsapp.bot_document(f"# {x['t']}\n\n{r}\n".encode(), name)
        except Exception: sent = False
        notify.text(f"{'🌙' if x['mode'] == 'night' else '✅'} Auftrag {x['id']} fertig: {x['t'][:80]}\n\n{first}" + ("\n\n📎 Ganzer Bericht als Datei." if sent and len(r) > len(first) + 20 else ("\n\n" + wa[len(first):][:3000] if len(wa) > len(first) else "")))
        x["sent"] = True
    if out: _save(L)

async def night_run():
    for x in [y for y in _all() if y["status"] == "wartet" and y["mode"] == "night"][:8]:
        asyncio.get_running_loop().create_task(_run_one(x["id"]))

async def morning_deliver():
    await asyncio.to_thread(deliver)

async def resume():
    """Nach dem Start: unterbrochene Sofort-Auftraege weiterlaufen lassen."""
    L = _all(); ch = False
    for x in L:
        if x["status"] == "läuft": x["status"] = "wartet"; ch = True
    if ch: _save(L)
    for x in L:
        if x["status"] == "wartet" and x["mode"] == "now": asyncio.get_running_loop().create_task(_run_one(x["id"]))
