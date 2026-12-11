"""Teamleiter: zerlegt einen Auftrag in Teilaufgaben fuer die Spezial-Agenten (KI-Plan, sonst Stichwort-Plan),
laesst sie parallel arbeiten, fasst zusammen und meldet. Jeder Schritt ist echt und geht live an Mission Control
(/ws/brain "agent_step"). Laeufe in state agent_runs (letzte 30)."""
import asyncio, json, logging, re, time

from jarvis.agents import permissions as P
from jarvis.agents.specialists import AGENTS

log = logging.getLogger("jarvis.agents")
MAX_STEPS = 4
_TASKS: dict = {}

SYS_AGENT = ("Du bist {name} im Team von Jarvis, dem digitalen Butler des Chefs. Deine Aufgabe: {job}. "
             "Arbeite nur mit den Daten unten{web}. Erfinde nichts; fehlt etwas, sag es klar. Antworte auf Deutsch, sachlich, "
             "höchstens 200 Wörter, ohne Einleitung, keine Tabellen (kurze Spiegelstriche). Du kannst nichts senden, löschen oder steuern – schlag es höchstens vor.")
SYS_PLAN = ("Du bist der Teamleiter von Jarvis. Verteile den Auftrag auf passende Agenten. Verfügbare Agenten:\n{agents}\n"
            "Antworte NUR mit JSON: {{\"steps\":[{{\"agent\":\"<key>\",\"task\":\"<konkrete Teilaufgabe>\"}}]}}. "
            "1 bis {max} Schritte, nur nötige Agenten, jeder Agent höchstens einmal.")
SYS_SUM = ("Du bist Jarvis, der digitale Butler. Fasse die Ergebnisse deiner Agenten zu einer Antwort für den Chef zusammen "
           "(Sie-Form, „Chef“). Erst 1-2 Sätze Fazit, dann das Wichtigste knapp als Spiegelstriche, keine Tabellen. Widersprüche benennen. Nichts erfinden. Höchstens 250 Wörter.")

KEYWORDS = [("mail", r"mail|posteingang|e-?mail|nachricht von"), ("calendar", r"termin|kalender|woche|morgen|frei\b|zeit für"),
            ("system", r"server|pc|dienst|system|warnung|läuft"), ("coding", r"codex|coding|programmier|projekt"),
            ("memory", r"weißt du|erinner|über mich|meine[mn]? |vorlieb"), ("research", r"recherch|such|preis|vergleich|neu|aktuell|internet|wer |was ist")]


def _runs() -> list:
    from jarvis.core import state
    return state.get("agent_runs") or []


def _save(runs: list):
    from jarvis.core import state
    state.put("agent_runs", runs[-30:])


def _update(rid: int, fn):
    runs = _runs()
    for r in runs:
        if r["id"] == rid: fn(r)
    _save(runs)


async def _emit(rid: int, text: str, **kw):
    _update(rid, lambda r: r.setdefault("log", []).append({"t": time.time(), "text": text[:300]}))
    try:
        from jarvis.core import flows
        await flows.send({"type": "agent_step", "run": rid, "text": text[:300], **kw})
    except Exception:
        pass


async def _llm(prompt: str, system: str, web: bool = False, timeout: int = 120) -> str:
    from jarvis.brain import codex_bridge
    try:
        return (await codex_bridge.ask_guest(prompt, system, timeout=timeout, web_search=web) or "").strip()
    except RuntimeError:
        if web: raise                                  # Websuche gibt es nur ueber ChatGPT
        out = await _local(prompt, system)
        if out: return out
        raise


async def _local(prompt: str, system: str) -> str:
    """Notbetrieb: Agent ohne Websuche denkt auf der PC-Grafikkarte (sonst Modell auf der VM)."""
    t0 = time.monotonic()
    try:
        from jarvis.core.app import CLIENTS, pc_call
        if CLIENTS.get("pc"):
            res = await pc_call("llm", {"prompt": prompt[-11000:], "system": system, "max_tokens": 600, "stats": True}, timeout=90)
            r = res.get("result") if res.get("ok") else None
            txt = ((r.get("text") if isinstance(r, dict) else r) or "").strip()
            if txt:
                try:
                    from jarvis.brain import metrics
                    st = r if isinstance(r, dict) else {}
                    metrics.record("pc", "Qwen3-8B", time.monotonic() - t0, first_s=st.get("prompt_s"), tokens=st.get("tokens"), tps=st.get("tps"), chars=len(txt))
                except Exception: pass
                return re.sub(r"^(Jarvis|Chef)\s*:\s*", "", txt)
    except Exception as e:
        log.warning("Agent PC-Modell: %s", str(e)[:80])
    from jarvis.brain import local_llm
    return (await local_llm.ask(prompt[-6000:], 500, system=system) or "").strip() if local_llm.available() else ""


def keyword_plan(task: str) -> list[dict]:
    t = task.lower(); steps = []
    for key, rx in KEYWORDS:
        if re.search(rx, t) and P.enabled(key): steps.append({"agent": key, "task": task})
    return (steps or ([{"agent": "research", "task": task}] if P.enabled("research") else []))[:MAX_STEPS]


def parse_plan(txt: str, task: str) -> list[dict]:
    m = re.search(r"\{.*\}", txt or "", re.S)
    try:
        steps = json.loads(m.group(0))["steps"] if m else []
    except (ValueError, KeyError, TypeError):
        steps = []
    out, seen = [], set()
    for s in steps if isinstance(steps, list) else []:
        a = str((s or {}).get("agent", "")).strip().lower()
        if a in AGENTS and P.enabled(a) and a not in seen:
            seen.add(a); out.append({"agent": a, "task": str(s.get("task") or task)[:500]})
    return out[:MAX_STEPS] or keyword_plan(task)


async def run_agent(key: str, task: str, rid: int | None = None) -> str:
    a = AGENTS[key]
    if not P.enabled(key):
        raise PermissionError(f"{a.name} ist abgeschaltet")
    if rid: await _emit(rid, f"{a.emoji} {a.name}: sammle Daten", agent=key, state="läuft")
    data = await a.gather(task)
    if rid: await _emit(rid, f"{a.emoji} {a.name}: werte aus", agent=key, state="läuft")
    web = P.allowed(key, "web")
    prompt = f"Teilaufgabe: {task}\n\n" + (f"Daten:\n{data}" if data else "(Keine lokalen Daten – nutze die Websuche.)" if web else "(Keine Daten gefunden.)")
    return await _llm(prompt, SYS_AGENT.format(name=a.name, job=a.job, web=" und der Websuche" if web else ""), web=web)


async def _run(rid: int, task: str, only: str | None):
    try:
        if only:
            steps = [{"agent": only, "task": task}]
        else:
            await _emit(rid, "🧭 Teamleiter plant", state="plant")
            agents = "\n".join(f"- {k}: {a.job}" for k, a in AGENTS.items() if P.enabled(k))
            try:
                steps = parse_plan(await _llm(f"Auftrag: {task}", SYS_PLAN.format(agents=agents, max=MAX_STEPS), timeout=60), task)
            except Exception as e:
                log.warning("Plan per KI fehlgeschlagen: %s", str(e)[:80]); steps = keyword_plan(task)
        if not steps:
            raise RuntimeError("Kein passender Agent eingeschaltet")
        _update(rid, lambda r: r.update(steps=[{**s, "status": "wartet"} for s in steps]))
        await _emit(rid, "Plan: " + " · ".join(f"{AGENTS[s['agent']].emoji} {AGENTS[s['agent']].name}" for s in steps), state="läuft")

        async def one(i, s):
            _update(rid, lambda r: r["steps"][i].update(status="läuft", started=time.time()))
            try:
                res = await run_agent(s["agent"], s["task"], rid)
                _update(rid, lambda r: r["steps"][i].update(status="fertig", finished=time.time(), result=res[:3000]))
                await _emit(rid, f"{AGENTS[s['agent']].emoji} {AGENTS[s['agent']].name}: fertig", agent=s["agent"], state="fertig")
                return s["agent"], res
            except Exception as e:
                msg = str(e)[:200]
                _update(rid, lambda r: r["steps"][i].update(status="fehler", finished=time.time(), result=msg))
                await _emit(rid, f"{AGENTS[s['agent']].emoji} {AGENTS[s['agent']].name}: Fehler – {msg[:80]}", agent=s["agent"], state="fehler")
                return s["agent"], f"(Fehler: {msg})"

        results = await asyncio.gather(*(one(i, s) for i, s in enumerate(steps)))
        if len(results) == 1:
            final = results[0][1]
        else:
            await _emit(rid, "🧭 Teamleiter fasst zusammen", state="läuft")
            parts = "\n\n".join(f"## {AGENTS[k].name}\n{r}" for k, r in results)
            final = await _llm(f"Auftrag des Chefs: {task}\n\nErgebnisse der Agenten:\n{parts}", SYS_SUM, timeout=90)
        _update(rid, lambda r: r.update(status="fertig", finished=time.time(), result=final[:6000]))
        await _emit(rid, "✅ fertig", state="fertig")
        _deliver(rid, task, final)
    except asyncio.CancelledError:
        _update(rid, lambda r: r.update(status="abgebrochen", finished=time.time())); raise
    except Exception as e:
        msg = "ChatGPT ist gerade nicht verfügbar" if "chatgpt" in str(e).lower() or "local_mode" in str(e) else str(e)[:200]
        _update(rid, lambda r: r.update(status="fehler", finished=time.time(), result=msg))
        await _emit(rid, f"❌ {msg}", state="fehler")
        _deliver(rid, task, None, msg)
    finally:
        _TASKS.pop(rid, None)


def wa_format(md: str) -> str:
    """Markdown -> WhatsApp: Ueberschriften/**fett** -> *fett*, Tabellen -> Zeilen, Links bleiben."""
    out = []
    for line in (md or "").splitlines():
        if re.fullmatch(r"\s*\|?\s*:?-{2,}.*", line): continue                    # Tabellen-Trennlinie
        if line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|") if c.strip()]
            line = "• " + " – ".join(cells)
        line = re.sub(r"^#{1,6}\s+(.+)$", r"*\1*", line)
        line = re.sub(r"\*\*(.+?)\*\*", r"*\1*", line)
        out.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def _deliver(rid: int, task: str, final: str | None, err: str = ""):
    import threading
    from jarvis.core import notify
    txt = (f"🤖 Agenten-Auftrag {rid} fertig, Chef: {task[:80]}\n\n{wa_format(final)[:3300]}" if final
           else f"🤖 Agenten-Auftrag {rid} ist fehlgeschlagen: {err}")
    threading.Thread(target=notify.text, args=(txt,), daemon=True).start()


def start(task: str, only: str | None = None) -> str:
    task = task.strip().rstrip(".")
    if not task: return "Was sollen die Agenten tun, Chef?"
    if only and not P.enabled(only): return f"Der {AGENTS[only].name} ist abgeschaltet, Chef. Einschalten mit „{AGENTS[only].name} an“."
    runs = _runs(); rid = max([r["id"] for r in runs] + [0]) + 1
    runs.append({"id": rid, "task": task[:500], "only": only, "status": "läuft", "created": time.time(), "steps": [], "log": []})
    _save(runs)
    try:
        _TASKS[rid] = asyncio.get_running_loop().create_task(_run(rid, task, only))
    except RuntimeError:
        _update(rid, lambda r: r.update(status="fehler", result="kein Ereignis-Loop")); return "Das kann ich gerade nicht starten, Chef."
    who = f"Der {AGENTS[only].name}" if only else "Das Agenten-Team"
    return f"🤖 {who} legt los (Auftrag {rid}): {task[:80]}. Ich melde mich mit dem Ergebnis; live zu sehen in Mission Control."


def cancel(rid: int) -> str:
    t = _TASKS.get(rid)
    if not t: return "Der Agenten-Auftrag läuft nicht (mehr), Chef."
    t.cancel(); return f"Agenten-Auftrag {rid} abgebrochen."


def recent(n: int = 10) -> list:
    return list(reversed(_runs()[-n:]))


def describe() -> str:
    rows = [f"{AGENTS[x['agent']].emoji} {AGENTS[x['agent']].name}{'' if x['on'] else ' (aus)'}: {', '.join(x['caps'])}" for x in P.table()]
    return ("Mein Team, Chef:\n" + "\n".join(rows) + "\nNie über Agenten: " + ", ".join(P.NEVER) +
            ".\nAuftrag mit „Agenten: …“, einzeln z. B. „Mail-Agent: …“.")


NAMES = {"recherche": "research", "research": "research", "gedächtnis": "memory", "mail": "mail", "kalender": "calendar",
         "system": "system", "coding": "coding", "code": "coding"}


def handle(t: str, raw: str):
    """Sprachbefehle. -> Antworttext oder None."""
    m = re.match(r"^\s*(?:agenten(?:-?team)?|team|lass die agenten)\s*[:,]?\s*(.{4,})$", raw, re.I)
    if m and not re.search(r"^(welche|was machen|status|liste)", m.group(1).strip().lower()):
        return start(m.group(1))
    m = re.match(r"^\s*(recherche|research|gedächtnis|mail|kalender|system|coding|code)[- ]?agent\s*[:,]\s*(.{4,})$", raw, re.I)
    if m:
        return start(m.group(2), NAMES[m.group(1).lower()])
    m = re.search(r"\b(recherche|research|gedächtnis|mail|kalender|system|coding|code)[- ]?agent\w*\s+(an|aus|einschalten|ausschalten|abschalten)\b", t)
    if m:
        key = NAMES[m.group(1)]; on = m.group(2) in ("an", "einschalten")
        P.set_enabled(key, on); return f"{AGENTS[key].name} ist {'an' if on else 'aus'}, Chef."
    if re.search(r"welche agenten|deine agenten|agenten[- ]?(rechte|liste|team)\b|was dürfen (die|deine) agenten", t):
        return describe()
    if re.search(r"was machen (die|deine) agenten|agenten[- ]?status|stand der agenten", t):
        r = recent(5)
        if not r: return "Die Agenten hatten noch keinen Auftrag, Chef."
        return "Agenten-Aufträge:\n" + "\n".join(f"{x['id']}. {x['task'][:60]} – {x['status']}" for x in r)
    m = re.search(r"(?:brich|stopp?)\w*\s+(?:den\s+)?agenten[- ]?auftrag\s+(\d+)", t)
    if m:
        return cancel(int(m.group(1)))
    return None
