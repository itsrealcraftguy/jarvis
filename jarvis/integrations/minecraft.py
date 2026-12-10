import os
"""Minecraft-Wachter: Container 100 (MAC aa:bb:cc:dd:ee:ff) im LAN suchen, dann Status per Server-List-Ping."""
import asyncio, re, subprocess
from mcstatus import JavaServer
from jarvis.core import state
MAC = os.environ.get("MC_MAC", "aa:bb:cc:dd:ee:ff").lower(); PORT = 25565

def _find_ip() -> str | None:
    subprocess.run("for i in $(seq 20 200); do (ping -c1 -W1 ${LAN_PREFIX:-192.168.0}.$i >/dev/null 2>&1 &) ; done; sleep 2", shell=True)
    out = subprocess.run(["ip", "neigh"], capture_output=True, text=True).stdout.lower()
    for l in out.splitlines():
        if MAC in l and "failed" not in l and "incomplete" not in l: return l.split()[0]
    return None

async def status() -> dict:
    """{state: offline|starting|online, players, max, version, ip}"""
    ip = await asyncio.to_thread(_find_ip)
    if not ip: return {"state": "offline"}
    try:
        r = await JavaServer(ip, PORT, timeout=4).async_status()
        return {"state": "online", "players": r.players.online, "max": r.players.max, "version": r.version.name, "ip": ip}
    except Exception: return {"state": "starting", "ip": ip}

def speak(s: dict) -> str:
    if s["state"] == "offline": return "Dein Minecraft-Server ist aktuell offline, Chef."
    if s["state"] == "starting": return "Der Container läuft, aber der Minecraft-Server antwortet noch nicht, Chef."
    n = s["players"]; return f"Dein Minecraft-Server ist online, {'niemand ist' if n == 0 else '1 Spieler ist' if n == 1 else str(n) + ' Spieler sind'} drauf, Chef."

async def watch_once(notify_text):
    s = await status(); prev = state.get("mc_state"); state.put("mc_state", s["state"])
    if prev and prev != s["state"] and (prev == "offline" or s["state"] == "offline" or s["state"] == "online"):
        await notify_text(speak(s))
    return s
