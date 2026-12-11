"""Notfall-Sprachmodell: Qwen2.5-3B (llama.cpp) lokal auf der VM, nur wenn ChatGPT ausfaellt (Kontingent/Fehler).
Startet bei Bedarf (~5-10 s), beendet sich nach 10 Min ohne Nutzung -> belegt sonst keinen Speicher."""
import asyncio, logging, os, subprocess, time, httpx
from jarvis.core.config import DATA
log = logging.getLogger("jarvis.local_llm")
DIR = DATA / "llm"; PORT = 8091; IDLE = 600
_P = {"proc": None, "last": 0.0, "watch": None}
_startup_lock = asyncio.Lock()
_active_requests = 0
SYSTEM = ("Du bist Jarvis, ein souveräner digitaler Butler mit trockenem Humor. Du sprichst den Nutzer mit „Chef“ an und siezt ihn („Sie“, „Ihnen“, „Ihr“). "
          "Antworte auf Deutsch, kurz und natürlich (1 bis 4 Sätze), ohne Markdown. Erfinde keine Termine, Mails oder Fakten über den Chef; "
          "wenn du etwas nicht weißt oder nachschauen müsstest, sag ehrlich, dass das im Notbetrieb gerade nicht geht. Behaupte nie, etwas getan, gesendet oder gratuliert zu haben.")

def _bin():
    for root, _, files in os.walk(DIR / "bin"):
        if "llama-server" in files: return os.path.join(root, "llama-server")
    return None
def available() -> bool: return bool(_bin()) and (DIR / "qwen2.5-3b-instruct-q4_k_m.gguf").exists()

async def _healthy() -> bool:
    try:
        async with httpx.AsyncClient(timeout=2) as c: return (await c.get(f"http://127.0.0.1:{PORT}/health")).status_code == 200
    except Exception: return False

async def _ensure():
    async with _startup_lock:
        return await _start()

async def _start():
    if _P["proc"] and _P["proc"].poll() is None:
        if await _healthy():
            return True
        _P["proc"].terminate()
        try:
            await asyncio.to_thread(_P["proc"].wait, 3)
        except subprocess.TimeoutExpired:
            return False
    b = _bin()
    if not b or not available(): return False
    env = dict(os.environ, LD_LIBRARY_PATH=os.path.dirname(b))
    _P["proc"] = subprocess.Popen([b, "-m", str(DIR / "qwen2.5-3b-instruct-q4_k_m.gguf"), "--host", "127.0.0.1", "--port", str(PORT), "-c", "4096", "-t", "5", "--no-webui"],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
    log.info("Notfall-Modell startet")
    for _ in range(30):
        await asyncio.sleep(0.5)
        if _P["proc"].poll() is not None: log.error("Notfall-Modell beendet sich sofort"); return False
        if await _healthy(): break
    else:
        _P["proc"].terminate()
        return False
    if not _P["watch"] or _P["watch"].done(): _P["watch"] = asyncio.create_task(_idle_stop())
    return True

async def _idle_stop():
    while True:
        await asyncio.sleep(60)
        if not _active_requests and time.time() - _P["last"] > IDLE and _P["proc"] and _P["proc"].poll() is None:
            _P["proc"].terminate(); log.info("Notfall-Modell nach Leerlauf beendet"); _P["proc"] = None; return

async def ask(prompt: str, max_tokens: int = 320, *, system: str = SYSTEM) -> str | None:
    global _active_requests
    _active_requests += 1
    t0 = time.monotonic()
    try:
        if not await _ensure():
            return None
        async with httpx.AsyncClient(timeout=90) as c:
            r = await c.post(f"http://127.0.0.1:{PORT}/v1/chat/completions", json={"messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt[-6000:]}],
                                                                                   "max_tokens": max_tokens, "temperature": 0.6})
            r.raise_for_status()
        import re
        j = r.json(); out = j["choices"][0]["message"]["content"].strip(); tm = j.get("timings") or {}
        try:
            from jarvis.brain import metrics
            metrics.record("vm", "Qwen2.5-3B", time.monotonic() - t0, first_s=(tm.get("prompt_ms") or 0) / 1000 or None,
                           tokens=(j.get("usage") or {}).get("completion_tokens") or tm.get("predicted_n"), tps=tm.get("predicted_per_second"), chars=len(out))
        except Exception: pass
        return re.sub(r"^(Jarvis|Chef)\s*:\s*", "", out)
    except Exception as e:
        log.warning("Notfall-Modell: %s", str(e)[:100]); return None
    finally:
        _active_requests -= 1
        _P["last"] = time.time()
