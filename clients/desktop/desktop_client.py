"""Platform-independent Jarvis client and one-shot text probe for Desktop-Client."""
import argparse
import asyncio
import json
import os
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from . import protocol


def desktop_url(url):
    parts = urlsplit(url)
    if parts.scheme not in ("ws", "wss") or not parts.hostname or parts.path.rstrip("/") != "/ws/voice":
        raise ValueError("Jarvis-Adresse muss auf ws(s)://…/ws/voice zeigen")
    query = dict(parse_qsl(parts.query))
    query.update(device="pc", protocol=str(protocol.VERSION))
    return urlunsplit((parts.scheme, parts.netloc, "/ws/voice", urlencode(query), ""))


class DesktopClient:
    """Open one session and handle one user request at a time."""

    def __init__(self, url, token, *, actions=None):
        self.url = desktop_url(url)
        self.token = token
        self.actions = dict(actions or {})
        protocol.read_hello(protocol.hello(self.actions))
        self.ws = None
        self.reader = None
        self.reply = None
        self.lock = asyncio.Lock()

    async def __aenter__(self):
        ws = await connect(self.url, additional_headers={"Authorization": f"Bearer {self.token}"})
        try:
            async with asyncio.timeout(8):
                await ws.send(json.dumps(protocol.hello(self.actions)))
                ready = json.loads(await ws.recv())
                if ready != {"type": "desktop_ready", "version": protocol.VERSION,
                             "actions": sorted(self.actions)}:
                    raise RuntimeError("Die VM hat Jarvis Desktop v1 nicht bestätigt.")
        except BaseException:
            await ws.close()
            raise
        self.ws = ws
        self.reader = asyncio.create_task(self._listen())
        return self

    async def __aexit__(self, *_):
        await self.ws.close()
        await self.reader
        self.ws = None

    async def _action(self, message):
        handler = self.actions.get(message.get("action"))
        if handler is None:
            result = {"ok": False, "error": "Diese Desktop-Aktion ist nicht verfügbar."}
        else:
            try:
                value = await asyncio.wait_for(handler(message["args"]), timeout=8)
                result = {"ok": True, "result": value}
            except Exception:
                result = {"ok": False, "error": "Die Desktop-Aktion konnte nicht ausgeführt werden."}
        await self.ws.send(json.dumps({"type": "pc_result", "id": message["id"], "result": result}))

    async def _listen(self):
        try:
            async for raw in self.ws:
                message = json.loads(raw)
                kind = message.get("type")
                if kind == "pc":
                    await self._action(message)
                elif self.reply is not None and not self.reply.done():
                    if kind == "reply":
                        self.reply.set_result(message["text"])
                    elif kind == "silent":
                        self.reply.set_result(None)
                    elif kind == "desktop_error":
                        self.reply.set_exception(RuntimeError(message["error"]))
        except ConnectionClosed:
            pass
        finally:
            if self.reply is not None and not self.reply.done():
                self.reply.set_exception(RuntimeError("Jarvis hat die Verbindung getrennt."))

    async def ask(self, text):
        text = protocol.command_text({"text": text})
        async with self.lock:
            if self.reader is None or self.reader.done():
                raise RuntimeError("Jarvis ist nicht verbunden.")
            self.reply = asyncio.get_running_loop().create_future()
            try:
                await self.ws.send(json.dumps({"type": "text", "text": text}))
                return await asyncio.wait_for(self.reply, timeout=180)
            except (TimeoutError, asyncio.CancelledError):
                # Replies carry no request ID. Close so a late reply cannot reach the next ask.
                await self.ws.close()
                raise
            finally:
                self.reply.cancel()
                self.reply = None


async def _probe(url, token, text):
    async with DesktopClient(url, token) as client:
        reply = await client.ask(text)
        if reply is not None:
            print(reply)


def main():
    parser = argparse.ArgumentParser(description="Texttest für den Jarvis-Adapter")
    parser.add_argument("text")
    parser.add_argument("--url", required=True, help="ws(s)://…/ws/voice einer Testinstanz")
    args = parser.parse_args()
    token = os.environ.get("JARVIS_TOKEN")
    if not token:
        parser.error("JARVIS_TOKEN fehlt")
    asyncio.run(_probe(args.url, token, args.text))


if __name__ == "__main__":
    main()
