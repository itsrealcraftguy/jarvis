"""Web Access von unterwegs: Cloudflare Quick Tunnel (kostenlos, ohne Konto) NUR bei Bedarf, auf einen abgeschotteten Eingang.

- Eingang: eigener Mini-Server 127.0.0.1:8099 mit genau fuenf Wegen (/w, Anmelden, Abmelden, Chat, Befehlssuche).
  Alles andere: 404. Nur Web-Sitzungen, der Kontrollzentrum-Schluessel wird hier abgewiesen. Anfragen max. 3 MB.
- Tunnel: startet mit "Web-Zugang", zufaellige https-Adresse (*.trycloudflare.com), stoppt von selbst, sobald weder
  ein Code noch eine Sitzung gueltig ist. Router/Firewall bleiben unveraendert (nur ausgehende Verbindung)."""
import asyncio, logging, os, re, time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from jarvis.core import state

log = logging.getLogger("jarvis.webtunnel")
PORT = 8099
BIN = Path.home() / ".local/bin/cloudflared"
URL_RX = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
MAX_BODY = 3 * 1024 * 1024
_proc = None

public = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@public.middleware("http")
async def _guard(request: Request, call_next):
    if int(request.headers.get("content-length") or 0) > MAX_BODY:
        return JSONResponse({"detail": "zu gross"}, status_code=413)
    if request.headers.get("x-dash-key"):                       # Kontrollzentrum-Schluessel hat hier nichts zu suchen
        return JSONResponse({"detail": "nicht erlaubt"}, status_code=403)
    resp = await call_next(request)
    resp.headers.update({"X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
                         "Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})
    return resp


def _need_session(request: Request):
    from jarvis.core import websession
    if not websession.valid(request.headers.get("x-web-session", "")): raise HTTPException(401)


@public.get("/w")
async def _page():
    return FileResponse(Path(__file__).parent.parent / "hud" / "web.html")


@public.post("/api/web/login")
async def _login(body: dict):
    from jarvis.core import app as A
    return await A.api_web_login(body)


@public.post("/api/web/logout")
async def _logout(request: Request):
    from jarvis.core import app as A
    return await A.api_web_logout(request)


@public.post("/api/app/talk")
async def _talk(request: Request):
    _need_session(request)
    from jarvis.core import app as A
    return await A.api_app_talk(request)


@public.get("/api/palette")
async def _palette(request: Request):
    _need_session(request)
    from jarvis.core import palette
    return {"items": palette.items()}


async def serve():
    """Abgeschotteter Eingang, nur lokal (der Tunnel ist der einzige Weg von aussen)."""
    try:
        import uvicorn
        cfg = uvicorn.Config(public, host="127.0.0.1", port=PORT, log_level="warning", access_log=False, lifespan="off")
        srv = uvicorn.Server(cfg); srv.install_signal_handlers = lambda: None
        await srv.serve()
    except Exception as e: log.warning("Web-Eingang: %s", str(e)[:120])


def running() -> str:
    t = state.get("web_tunnel") or {}
    return t.get("url", "") if _proc and _proc.returncode is None else ""


async def start(timeout: float = 40) -> str:
    """Tunnel starten (oder laufenden wiederverwenden) -> https-Adresse oder ''."""
    global _proc
    if running(): return running()
    if not BIN.exists(): return ""
    _proc = await asyncio.create_subprocess_exec(str(BIN), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{PORT}",
                                                 stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
    url, t0 = "", time.time()
    while time.time() - t0 < timeout:
        try: line = await asyncio.wait_for(_proc.stderr.readline(), timeout=5)
        except asyncio.TimeoutError: continue
        if not line: break
        m = URL_RX.search(line.decode(errors="replace"))
        if m: url = m.group(0); break
    if not url:
        await stop(); return ""
    asyncio.create_task(_drain(_proc))
    state.put("web_tunnel", {"url": url, "t": time.time()})
    log.info("Web-Tunnel offen: %s", url)
    return url


async def _drain(p):
    try:
        while await p.stderr.readline(): pass
    except Exception: pass


async def stop():
    global _proc
    if _proc and _proc.returncode is None:
        _proc.terminate()
        try: await asyncio.wait_for(_proc.wait(), 5)
        except asyncio.TimeoutError: _proc.kill()
        log.info("Web-Tunnel geschlossen")
    _proc = None; state.put("web_tunnel", {})


async def idle_check():
    """Minuetlich: Tunnel zu, sobald weder Code noch Sitzung gueltig ist."""
    if not running(): return
    from jarvis.core import websession
    if not websession.in_use(): await stop()
