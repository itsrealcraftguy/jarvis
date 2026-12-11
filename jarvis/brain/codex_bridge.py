"""ChatGPT per Codex App Server, mit dem ChatGPT-Login des Jarvis-Dienstes."""
import asyncio
import contextvars
import json
import os
import re
import signal
import sys
import time
from pathlib import Path

from jarvis.core.config import DATA

PROMPT = Path(__file__).with_name("system_prompt.md").read_text()
CODEX = Path.home() / ".local/bin/codex"
CODEX_HOME = Path.home() / ".config/jarvis/codex"
PROJECT = Path(__file__).resolve().parents[2]
WORK = DATA / "brain-work"
LIMIT_FILE = DATA / "codex_limit.json"
SENTENCE_END = re.compile(r"[.!?](?=\s)")
ABBREVIATION = re.compile(r"\b(z|d|u|bzw|ca|Dr|Nr|usw|ggf)\.$")
LIMIT_ERRORS = {"usageLimitExceeded", "rateLimitExceeded"}
_retry_after = 0.0
# Only the existing owner tools are authorized for the unattended voice flow.
OWNER_TOOLS = (
    "kalender_termine", "kalender_eintragen", "stundenplan", "proben_und_tests",
    "hausaufgaben", "gmail_suchen", "gmail_lesen", "gmail_entwurf",
    "whatsapp_vorschlagen", "whatsapp_sprachnachricht_vorschlagen", "jarvis_befehl",
    "pc_status", "pc_bildschirm", "pc_klicken", "pc_tippen", "pc_taste",
    "pc_scrollen", "pc_oeffnen", "musik_verlauf", "musik_jetzt",
)


def configured() -> bool:
    return CODEX.is_file() and (CODEX_HOME / "auth.json").is_file()


def limited_until() -> float:
    try:
        return float(json.loads(LIMIT_FILE.read_text()).get("until", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return 0


def limit_info() -> dict:
    """{'until', 'window', 'verified', 'cleared'} aus codex_limit.json ({} wenn nie limitiert)."""
    try:
        d = json.loads(LIMIT_FILE.read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_limit(**kw):
    d = limit_info(); d.update(kw)
    try:
        LIMIT_FILE.write_text(json.dumps(d))
    except OSError:
        pass


def _limit_from_rates(result: dict) -> dict | None:
    """Echte Ruecksetzzeit aus account/rateLimits/read: spaetestes Fenster, das voll ist (>=100 %)."""
    rl = (result or {}).get("rateLimits") or {}
    names = {"primary": "5-Stunden-Limit", "secondary": "Wochenlimit"}
    full = [(w.get("resetsAt") or 0, names.get(k, k)) for k, w in rl.items()
            if k in names and isinstance(w, dict) and (w.get("usedPercent") or 0) >= 100]
    if result.get("ordinaryUsageAllowed") and not full:
        return None
    if not full:
        return {"until": time.time() + 300, "window": "Limit", "verified": False}
    until, window = max(full)
    return {"until": float(until), "window": window, "verified": True}


async def _store_real_limit(server):
    """Beim Limit: echte Ruecksetzzeit abfragen statt einfach 5 Minuten anzunehmen."""
    try:
        res = await asyncio.wait_for(server.request("account/rateLimits/read", {}), 15)
        info = _limit_from_rates(res)
    except Exception:
        info = None
    if info:
        _save_limit(cleared=False, **info)


async def read_limits() -> dict:
    """Aktueller Limit-Status direkt von ChatGPT (eigener kurzer App-Server-Prozess, ohne Werkzeuge)."""
    process = None
    try:
        env = {key: os.environ[key] for key in ("HOME", "PATH", "LANG", "USER", "LOGNAME") if key in os.environ}
        env["CODEX_HOME"] = str(CODEX_HOME)
        WORK.mkdir(exist_ok=True)
        process = await asyncio.create_subprocess_exec(
            str(CODEX), "app-server", "-c", 'cli_auth_credentials_store="file"', "-c", 'forced_login_method="chatgpt"',
            cwd=WORK, env=env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, start_new_session=True, limit=1 << 24)
        server = _AppServer(process)
        await asyncio.wait_for(server.initialize(), 15)
        return await asyncio.wait_for(server.request("account/rateLimits/read", {}), 15)
    finally:
        if process:
            await _stop(process)


async def verify_available() -> bool:
    """Nach Ablauf der Sperrzeit: wirklich wieder frei? Nur dann gilt das Limit als aufgehoben."""
    res = await read_limits()
    info = _limit_from_rates(res)
    if info is None:
        _save_limit(cleared=True, until=0)
        return True
    _save_limit(cleared=False, **info)
    return False


def limit_text() -> str:
    """z. B. 'Wochenlimit, laut ChatGPT wieder frei ab Freitag 15:11'"""
    d = limit_info()
    if not d or d.get("cleared"):
        return ""
    until = float(d.get("until") or 0)
    if not d.get("verified"):
        return "Limit erreicht, Rücksetzzeit unbekannt"
    lt = time.localtime(until); days = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
    day = "heute" if time.strftime("%F", lt) == time.strftime("%F") else days[lt.tm_wday]
    return f"{d.get('window', 'Limit')}, laut ChatGPT wieder frei ab {day} {time.strftime('%H:%M', lt)}"


def _check_turn(turn):
    if turn["status"] == "completed":
        return
    error = turn.get("error") or {}
    code = error.get("codexErrorInfo")
    if isinstance(code, dict) and len(code) == 1:
        code = next(iter(code))
    if isinstance(code, str) and code in LIMIT_ERRORS:
        try:
            _save_limit(until=time.time() + 300, window="Limit", verified=False, cleared=False)
        except OSError:
            pass
        raise RuntimeError("chatgpt_limit")
    label = code if isinstance(code, str) else turn["status"]
    raise RuntimeError(f"ChatGPT-Anfrage fehlgeschlagen ({label}).")


class _AppServer:
    def __init__(self, process):
        self.process = process
        self.events = []
        self.request_id = 0

    async def initialize(self):
        await self.request("initialize", {
            "clientInfo": {"name": "jarvis", "version": "1.0"},
            "capabilities": {"experimentalApi": True},
        })
        await self.send({"method": "initialized"})

    async def send(self, message):
        self.process.stdin.write((json.dumps(message) + "\n").encode())
        await self.process.stdin.drain()

    async def receive(self):
        while line := await self.process.stdout.readline():
            message = json.loads(line)
            if "method" in message and "id" in message:
                await self.send({"id": message["id"], "error": {
                    "code": -32601, "message": "Jarvis erlaubt diese interaktive Aktion nicht."
                }})
            else:
                return message
        raise RuntimeError("Codex App Server hat die Verbindung beendet.")

    async def request(self, method, params):
        self.request_id += 1
        await self.send({"id": self.request_id, "method": method, "params": params})
        while True:
            message = await self.receive()
            if message.get("id") != self.request_id:
                self.events.append(message)
                continue
            if "error" in message:
                raise RuntimeError(f"Codex-Aufruf {method} fehlgeschlagen ({message['error'].get('code')}).")
            return message["result"]


async def _start(owner_tools, web_search=True):
    if not configured():
        raise RuntimeError("ChatGPT-Anmeldung für Jarvis fehlt.")
    if time.time() < limited_until():
        raise RuntimeError("chatgpt_limit")
    WORK.mkdir(exist_ok=True)
    env = {key: os.environ[key] for key in ("HOME", "PATH", "LANG", "USER", "LOGNAME") if key in os.environ}
    env["CODEX_HOME"] = str(CODEX_HOME)
    search_mode = "live" if web_search else "disabled"
    args = [
        str(CODEX), "app-server",
        "-c", 'cli_auth_credentials_store="file"',
        "-c", 'forced_login_method="chatgpt"',
        "-c", f'web_search="{search_mode}"',
        "-c", "features.shell_tool=false",
        "-c", "features.view_image=false",
        "-c", "features.apps=false",
        "-c", "features.plugins=false",
        "-c", "features.hooks=false",
        "-c", "features.memories=false",
    ]
    if owner_tools:
        args += [
            "-c", f"mcp_servers.jarvis.command={json.dumps(sys.executable)}",
            "-c", 'mcp_servers.jarvis.args=["-m", "jarvis.brain.mcp_server"]',
            "-c", f"mcp_servers.jarvis.cwd={json.dumps(str(PROJECT))}",
            "-c", "mcp_servers.jarvis.tool_timeout_sec=95",
            "-c", f"mcp_servers.jarvis.enabled_tools={json.dumps(OWNER_TOOLS)}",
        ]
        for tool in OWNER_TOOLS:
            args += ["-c", f'mcp_servers.jarvis.tools.{tool}.approval_mode="approve"']
    process = await asyncio.create_subprocess_exec(
        *args, cwd=WORK, env=env, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        start_new_session=True, limit=1 << 24,
    )
    return _AppServer(process)


async def _stop(process):
    process.stdin.close()
    try:
        await asyncio.wait_for(process.communicate(), 1)
    except TimeoutError:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await process.communicate()


async def _answer(prompt, *, system, owner_tools, effort, images, on_sentence, on_tool, timeout, web_search=True):
    global _retry_after
    if time.monotonic() < _retry_after:
        raise RuntimeError("chatgpt_unavailable")
    t_start = time.monotonic(); first = []
    if on_sentence:                                     # Zeit bis zum ersten gesprochenen Satz messen
        _say = on_sentence
        async def on_sentence(s, _say=_say):
            if not first: first.append(time.monotonic() - t_start)
            await _say(s)
    try:
        server = await _start(owner_tools, web_search)
    except OSError as error:
        _retry_after = time.monotonic() + 30
        raise RuntimeError("Codex App Server konnte nicht gestartet werden.") from error
    try:
        async with asyncio.timeout(timeout):
            await server.initialize()
            # No execution environment. Jarvis's stdio MCP server is a separate, global tool.
            thread_params = {
                "ephemeral": True, "baseInstructions": system,
                "approvalPolicy": "never", "sandbox": "read-only", "environments": [],
                "model": os.environ.get("JARVIS_CODEX_MODEL") or "gpt-6.1-sol",
            }
            thread = (await server.request("thread/start", thread_params))["thread"]["id"]
            inputs = [{"type": "text", "text": prompt, "text_elements": []}]
            inputs.extend({"type": "image", "url": f"data:{mime};base64,{data}"} for mime, data in images or ())
            await server.request("turn/start", {"threadId": thread, "input": inputs, "effort": effort})
            try:
                out = await _read_turn(server, on_sentence, on_tool)
            except RuntimeError as error:
                if str(error) == "chatgpt_limit":
                    await _store_real_limit(server)
                raise
            try:
                from jarvis.brain import metrics
                metrics.record("chatgpt", thread_params["model"], time.monotonic() - t_start, first_s=first[0] if first else None, chars=len(out or ""))
            except Exception: pass
            d = limit_info()
            if d and not d.get("cleared"):
                _save_limit(cleared=True, until=0)          # echte Antwort bekommen -> Limit nachweislich vorbei
            return out
    except (OSError, TimeoutError) as error:
        if timeout >= 20:
            _retry_after = time.monotonic() + 30
        raise RuntimeError("ChatGPT hat nicht rechtzeitig geantwortet oder die Verbindung beendet.") from error
    finally:
        await _stop(server.process)


async def _read_turn(server, on_sentence, on_tool):
    messages = {}
    pending = ""
    streamed = set()
    final = ""
    events, server.events = iter(server.events), []
    while True:
        event = next(events, None)
        if event is None:
            event = await server.receive()
        params = event.get("params", {})
        method = event.get("method")
        item = params.get("item", {})
        item_type = item.get("type")
        if method == "item/started" and item_type == "agentMessage":
            messages[item["id"]] = item.get("phase")
        elif method == "item/agentMessage/delta" and on_sentence and messages.get(params["itemId"]) == "final_answer":
            streamed.add(params["itemId"])
            pending += params["delta"]
            while match := next((m for m in SENTENCE_END.finditer(pending)
                                 if not ABBREVIATION.search(pending[:m.end()])), None):
                await on_sentence(pending[:match.end()].strip())
                pending = pending[match.end():].lstrip()
        elif method == "item/started" and item_type in ("mcpToolCall", "webSearch"):
            try:
                from jarvis.core import flows
                dst, label = tool_flow(item); flows.emit("r:ich", dst, label, "tool")       # live im 3D-Gehirn
            except Exception:
                pass
            _used = TOOLS.get()
            if _used is not None: _used.append(str(item.get("tool") or item_type))
            if on_tool:
                try:
                    await on_tool(item.get("tool", "WebSearch"))
                except Exception:
                    pass
        elif method == "item/completed" and item_type == "agentMessage" and item.get("phase") in (None, "final_answer"):
            final = item["text"].strip()
            if on_sentence:
                tail = pending if item["id"] in streamed else final
                if tail.strip():
                    await on_sentence(tail.strip())
                pending = ""
        elif method == "turn/completed":
            _check_turn(params["turn"])
            if final:
                return final
            raise RuntimeError("ChatGPT hat keine Antwort geliefert.")


TOOLS = contextvars.ContextVar("jarvis_tools", default=None)      # Werkzeuge dieses Zugs (fuer core/honesty.py)
TOOL_REGION = [("kalender", "r:kalender"), ("stundenplan", "r:schule"), ("proben", "r:schule"), ("hausaufgaben", "r:schule"),
               ("gmail", "r:mails"), ("whatsapp", "y:WhatsApp"), ("pc_", "y:PC"), ("musik", "r:ich"), ("jarvis_befehl", "r:zuhause"),
               ("websearch", "y:Web"), ("web_search", "y:Web")]
TOOL_LABEL = {"kalender_termine": "Kalender lesen", "kalender_eintragen": "Termin eintragen", "stundenplan": "Stundenplan", "proben_und_tests": "Proben/Tests",
              "hausaufgaben": "Hausaufgaben", "gmail_suchen": "Mails suchen", "gmail_lesen": "Mail lesen", "gmail_entwurf": "Mail-Entwurf",
              "whatsapp_vorschlagen": "WhatsApp vorschlagen", "whatsapp_sprachnachricht_vorschlagen": "Sprachnachricht vorschlagen",
              "jarvis_befehl": "Jarvis-Befehl", "pc_status": "PC-Status", "pc_bildschirm": "PC-Bildschirm ansehen", "pc_klicken": "PC klicken",
              "pc_tippen": "PC tippen", "pc_taste": "PC-Taste", "pc_scrollen": "PC scrollen", "pc_oeffnen": "PC öffnen",
              "musik_verlauf": "Musikverlauf", "musik_jetzt": "Läuft gerade", "WebSearch": "Websuche"}


def tool_flow(item: dict) -> tuple[str, str]:
    """Echter Werkzeugaufruf -> (Ziel im Gehirn, Beschriftung). Fuer die Live-Impulse auf /brain."""
    name = str(item.get("tool") or ("WebSearch" if item.get("type") == "webSearch" else "?"))
    low = name.lower()
    dst = next((r for k, r in TOOL_REGION if k in low), "y:Werkzeug")
    label = TOOL_LABEL.get(name, name)
    q = (item.get("query") or (item.get("arguments") or {}).get("suche") if isinstance(item.get("arguments"), dict) else item.get("query")) or ""
    return dst, ("Werkzeug: " + label + (f" „{str(q)[:60]}“" if q else ""))


def _with_context(prompt, context):
    if context is None:
        from jarvis.brain import knowledge
        context = knowledge.search(prompt)
    return f"Kontext aus deinem Wissensspeicher:\n{context}\n\n{prompt}" if context else prompt


async def ask(prompt, context=None, effort="medium", images=None, on_tool=None, *, timeout=120):
    text = await ask_stream(prompt, context=context, effort=effort, images=images, on_tool=on_tool, timeout=timeout)
    return text, None


async def _via_omniroute(prompt, system, images, on_sentence, timeout):
    """Cloud-Ausweichweg ueber OmniRoute (nur im Cloud-Modus, nur wenn eingerichtet). '' wenn nicht moeglich."""
    from jarvis.brain import omniroute
    if not omniroute.usable():
        return ""
    txt = await omniroute.ask(prompt, system=system + "\n(Hinweis: Du laeufst gerade ueber einen Ausweich-Anbieter ohne Kalender-, Mail- und PC-Werkzeuge. Sag das kurz, wenn eine Frage diese Werkzeuge braucht.)",
                              images=images, timeout=min(timeout, 45))
    if txt and on_sentence:
        for part in re.split(r"(?<=[.!?])\s+", txt):
            if part.strip():
                await on_sentence(part.strip())
    return txt


async def ask_stream(prompt, context=None, effort="low", on_sentence=None, on_tool=None, images=None, *, timeout=120):
    from jarvis.brain import omniroute
    if omniroute.brain_mode() == "local":
        raise RuntimeError("local_mode")                 # strikter Lokal-Modus: keine Cloud-KI
    system = PROMPT
    if on_sentence:
        system += "\nDas ist eine Live-Sprachantwort. Halte die Antwort bei höchstens fünf kurzen Sätzen."
    full = _with_context(prompt, context)
    try:
        return await _answer(full, system=system, owner_tools=context is None,
                             effort=effort, images=images, on_sentence=on_sentence, on_tool=on_tool, timeout=timeout)
    except RuntimeError:
        txt = await _via_omniroute(full, system, images, on_sentence, timeout)
        if txt:
            return txt
        raise


async def ask_guest(prompt, system, timeout=90, *, web_search=True):
    from jarvis.brain import omniroute
    if omniroute.brain_mode() == "local":
        raise RuntimeError("local_mode")
    try:
        return await _answer(prompt, system=system, owner_tools=False, effort="low", images=None,
                             on_sentence=None, on_tool=None, timeout=timeout, web_search=web_search)
    except RuntimeError:
        txt = await _via_omniroute(prompt, system, None, None, timeout)
        if txt:
            return txt
        raise
