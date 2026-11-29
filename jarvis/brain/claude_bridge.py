"""Claude Code CLI (Abo-Login, keine API-Keys). Sonnet 5.5, mittlerer Effort."""
import asyncio, json, os, re, time
from pathlib import Path
from jarvis.core.config import DATA
PROMPT = (Path(__file__).parent / "system_prompt.md").read_text()
WORK = DATA / "brain-work"; WORK.mkdir(exist_ok=True)
LIMIT_FILE = DATA / "claude_limit.json"
LIMIT_RE = re.compile(r"(usage limit|rate limit|limit reached|resets? at|hit your [\w -]*limit|resets \d{1,2}(:\d{2})?\s*[ap]m)", re.I)

def limited_until() -> float:
    try: return json.loads(LIMIT_FILE.read_text()).get("until", 0)
    except Exception: return 0

# Vorgewaermte Claude-Prozesse: Start (Node, Login, MCP-Server) kostet ~0,7 s. Ein Prozess je Einstellung wartet schon auf die naechste Frage.
_POOL: dict = {}          # cmd-tuple -> (proc, gestartet, loop)
POOL_MAX_AGE = 900
def _stream_cmd(effort: str) -> list:
    return [os.path.expanduser("~/.local/bin/claude"), "-p", "--model", "claude-sonnet-5-5", "--effort", effort, "--input-format", "stream-json", "--output-format", "stream-json", "--include-partial-messages", "--verbose",
            "--system-prompt", PROMPT, "--tools", "WebSearch,WebFetch", "--allowedTools", "WebSearch", "WebFetch", "mcp__jarvis", "--mcp-config", "/etc/jarvis/mcp.json", "--strict-mcp-config", "--no-session-persistence"]
async def _spawn(cmd):
    return await asyncio.create_subprocess_exec(*cmd, cwd=WORK, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=1 << 22)
def _kill(p):
    try:
        if p.returncode is None: p.kill()
    except Exception: pass
async def _refill(key, delay=1.5):
    await asyncio.sleep(delay)
    if key in _POOL: return
    try: _POOL[key] = (await _spawn(list(key)), time.time(), asyncio.get_running_loop())
    except Exception: pass
async def _take(cmd):
    """Wartenden Prozess nehmen (oder neu starten) und gleich den naechsten vorwaermen. Nur in der Haupt-Schleife; Threads mit eigener Schleife starten kalt."""
    key = tuple(cmd); loop = asyncio.get_running_loop(); e = _POOL.get(key)
    if e and e[2] is not loop: return await _spawn(cmd)          # fremde Schleife (asyncio.run im Thread): Pool nicht anfassen
    e = _POOL.pop(key, None)
    if e and (e[0].returncode is not None or time.time() - e[1] > POOL_MAX_AGE): _kill(e[0]); e = None
    p = e[0] if e else await _spawn(cmd)
    asyncio.create_task(_refill(key))
    return p
async def prewarm(efforts=("low", "medium")):
    """Beim Start und regelmaessig: Prozesse bereitstellen, alte ersetzen."""
    for ef in efforts:
        key = tuple(_stream_cmd(ef)); e = _POOL.get(key)
        if e and (e[0].returncode is not None or time.time() - e[1] > POOL_MAX_AGE): _POOL.pop(key, None); _kill(e[0]); e = None
        if not e: await _refill(key, 0)

async def ask(prompt: str, context: str | None = None, resume: str | None = None, effort: str = "medium", images=None, on_tool=None) -> tuple[str, str | None]:
    if context is None:
        from jarvis.brain import knowledge; context = knowledge.search(prompt)
    if time.time() < limited_until():
        raise RuntimeError("claude_limit")
    if not resume:                                   # schneller Weg ueber vorgewaermten Prozess, voller Text mit Absaetzen
        return await ask_stream(prompt, context=context or "", effort=effort, max_sent=10**6, max_chars=10**9, final_text=True, images=images, on_tool=on_tool), None
    cmd = [os.path.expanduser("~/.local/bin/claude"), "-p", "--model", "claude-sonnet-5-5", "--effort", effort,
           "--output-format", "json", "--system-prompt", PROMPT, "--tools", "WebSearch,WebFetch", "--allowedTools", "WebSearch", "WebFetch", "mcp__jarvis", "--mcp-config", "/etc/jarvis/mcp.json", "--strict-mcp-config", "--no-session-persistence" if not resume else "--resume"]
    if resume: cmd.append(resume)
    full = (f"Kontext aus deinem Wissensspeicher:\n{context}\n\n" if context else "") + prompt
    p = await asyncio.create_subprocess_exec(*cmd, full, cwd=WORK, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    out, err = await asyncio.wait_for(p.communicate(), 120)
    txt = (out + err).decode(errors="ignore")
    if p.returncode != 0 or LIMIT_RE.search(txt) and '"result"' not in txt:
        if LIMIT_RE.search(txt):
            LIMIT_FILE.write_text(json.dumps({"until": time.time() + 3600})); raise RuntimeError("claude_limit")
        raise RuntimeError("claude_error: " + txt[-300:])
    d = json.loads(out)
    res = re.sub(r"<(invoke|function_calls|parameter)[\s\S]*?(</\1>|$)", "", d.get("result", "")).strip()
    return res, d.get("session_id")


async def ask_stream(prompt: str, context: str | None = None, effort: str = "low", on_sentence=None, max_sent: int = 5, max_chars: int = 520, on_tool=None, final_text: bool = False, images=None) -> str:
    """Wie _ask_stream_once; kommt aus einem (vorgewaermten) Prozess gar nichts zurueck, einmal frisch wiederholen."""
    spoke = []
    async def cb(x):
        spoke.append(x)
        if on_sentence: await on_sentence(x)
    try: return await _ask_stream_once(prompt, context, effort, cb, max_sent, max_chars, on_tool, final_text, images=images)
    except RuntimeError as e:
        if "leer" not in str(e) or spoke: raise
        return await _ask_stream_once(prompt, context, effort, cb, max_sent, max_chars, on_tool, final_text, cold=True, images=images)

async def _ask_stream_once(prompt: str, context: str | None = None, effort: str = "low", on_sentence=None, max_sent: int = 5, max_chars: int = 520, on_tool=None, final_text: bool = False, cold: bool = False, images=None) -> str:
    """Wie ask(), aber gibt fertige Saetze sofort weiter (on_sentence), waehrend Claude noch schreibt: erster Ton nach ~2 s statt nach der ganzen Antwort."""
    if context is None:
        from jarvis.brain import knowledge; context = knowledge.search(prompt)
    if time.time() < limited_until(): raise RuntimeError("claude_limit")
    full = (f"Kontext aus deinem Wissensspeicher:\n{context}\n\n" if context else "") + prompt
    p = await (_spawn(_stream_cmd(effort)) if cold else _take(_stream_cmd(effort)))
    content = full if not images else [{"type": "image", "source": {"type": "base64", "media_type": mt, "data": b64}} for mt, b64 in images] + [{"type": "text", "text": full}]
    p.stdin.write((json.dumps({"type": "user", "message": {"role": "user", "content": content}}, ensure_ascii=False) + "\n").encode()); await p.stdin.drain()
    state = {"buf": "", "sent": [], "chars": 0, "final": None, "err": ""}
    async def emit(s: str) -> bool:
        s = s.strip()
        if not s or len(state["sent"]) >= max_sent or (state["sent"] and state["chars"] + len(s) > max_chars): return False
        state["sent"].append(s); state["chars"] += len(s)
        if on_sentence: await on_sentence(s)
        return True
    async def flush(final=False):
        while True:
            buf = state["buf"]; cut = None
            for m in re.finditer(r"[.!?](?:\s|$)", buf):
                if len(buf[:m.end()].strip()) >= 25 and not re.search(r"\b(z|d|u|bzw|ca|Dr|Nr|usw|ggf)\.$", buf[:m.end()].strip()): cut = m.end(); break
            if cut is None:
                if final and buf.strip(): await emit(buf); state["buf"] = ""
                return
            await emit(buf[:cut]); state["buf"] = buf[cut:]
    async def reader():
        async for line in p.stdout:
            try: ev = json.loads(line)
            except Exception: continue
            if ev.get("type") == "stream_event":
                d = ev.get("event", {}).get("delta", {})
                if d.get("type") == "text_delta": state["buf"] += d.get("text", ""); await flush()
                cb = ev.get("event", {}).get("content_block", {})
                if on_tool and ev.get("event", {}).get("type") == "content_block_start" and cb.get("type") in ("tool_use", "server_tool_use", "mcp_tool_use"):
                    try: await on_tool(cb.get("name", ""))
                    except Exception: pass
            elif ev.get("type") == "result":
                state["final"] = ev.get("result", ""); state["err"] = ev.get("result", "") if ev.get("is_error") else ""; break                      # Prozess wartet sonst auf weitere Eingaben
        await flush(final=True)
    try: await asyncio.wait_for(reader(), 120)
    finally:
        if p.returncode is None:
            try: p.kill()
            except Exception: pass
    _txt = (state["final"] or " ".join(state["sent"]) or "")
    if not state["err"] and len(_txt) < 200 and re.search(r"^(you.?ve|you have) hit your [\w -]*limit|^claude (ai )?usage limit reached", _txt.strip(), re.I): state["err"] = _txt          # Limit kam als "Antwort"
    if state["err"] and LIMIT_RE.search(state["err"]):
        LIMIT_FILE.write_text(json.dumps({"until": time.time() + 3600})); raise RuntimeError("claude_limit")
    if state["sent"] and not (final_text and state["final"]): return " ".join(state["sent"])
    if state["final"]: return re.sub(r"<(invoke|function_calls|parameter)[\s\S]*?(</\1>|$)", "", state["final"]).strip()
    raise RuntimeError("claude_error: leer")

async def ask_guest(prompt: str, system: str, timeout: int = 90) -> str:
    """Fuer Gaeste/Familie: Claude OHNE Jarvis-Werkzeuge (kein Kalender, keine Mails, kein WhatsApp), ohne Wissensspeicher, nur Websuche."""
    if time.time() < limited_until(): raise RuntimeError("claude_limit")
    cmd = [os.path.expanduser("~/.local/bin/claude"), "-p", "--model", "claude-sonnet-5-5", "--effort", "low", "--output-format", "json",
           "--system-prompt", system, "--tools", "WebSearch", "--allowedTools", "WebSearch", "--strict-mcp-config", "--no-session-persistence"]
    p = await asyncio.create_subprocess_exec(*cmd, prompt, cwd=WORK, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    out, err = await asyncio.wait_for(p.communicate(), timeout)
    try: return (json.loads(out.decode(errors="ignore")).get("result") or "").strip()
    except Exception: return ""
