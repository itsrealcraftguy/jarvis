"""PC ein/aus: Wake-on-LAN vom Server (Magic Packet, kein Zusatzprogramm) + Hilfen fuer Sperren/Herunterfahren/Neustart.
Die MAC-Adresse lernt Jarvis vom PC selbst (pc_agent.netinfo) und speichert sie nur im Zustand (nie im Code)."""
import re, socket

from jarvis.core import state


def magic_packet(mac: str) -> bytes:
    h = re.sub(r"[^0-9a-f]", "", mac.lower())
    if len(h) != 12: raise ValueError("MAC ungueltig")
    return b"\xff" * 6 + bytes.fromhex(h) * 16


def _lan_broadcast() -> str:
    """Broadcast-Adresse des eigenen Heimnetzes (/24) aus der eigenen IP, nichts fest im Code."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1)); ip = s.getsockname()[0]
        return ".".join(ip.split(".")[:3] + ["255"])
    except OSError:
        return "255.255.255.255"


def wake(mac: str | None = None) -> bool:
    mac = mac or (state.get("pc_net") or {}).get("mac", "")
    if not mac: return False
    pkt = magic_packet(mac)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for addr in ("255.255.255.255", _lan_broadcast()):
            for port in (9, 7):
                try: s.sendto(pkt, (addr, port))
                except OSError: pass
    return True


SHUT = re.compile(r"(fahr\w*|schalt\w*|mach\w*)\s+(den |meinen |mein )?(pc|rechner|computer)\s+(runter|aus|herunter)|\b(pc|rechner|computer)\s+(ausschalten|herunterfahren|runterfahren)\b")
REBOOT = re.compile(r"(start\w*)\s+(den |meinen |mein )?(pc|rechner|computer)\s+neu|\b(pc|rechner|computer)\s+neu ?starten\b")
WAKE = re.compile(r"(schalt\w*|mach\w*|fahr\w*)\s+(den |meinen |mein )?(pc|rechner|computer)\s+(an|ein|hoch)\b|weck\w*\s+(den |meinen |mein )?(pc|rechner|computer)|\b(pc|rechner|computer)\s+(einschalten|anschalten|hochfahren|starten)\b")
LOCK = re.compile(r"(sperr\w*|lock\w*)\s+(den |meinen |mein )?(pc|rechner|computer|bildschirm)|\b(pc|rechner|bildschirm)\s+sperren\b")
CANCEL = re.compile(r"(herunterfahren|ausschalten|neustart|shutdown)\s+abbrechen|(pc|rechner)\s+doch nicht\s+(aus|runter|ausschalten|neu)")


OS_WIN = re.compile(r"\bwindows\b|\bwin ?11\b")
OS_ARCH = re.compile(r"\b(arch|linux|kde)\b")
SWITCH = re.compile(r"(start\w*|boot\w*|wechsel\w*|geh\w*|fahr\w*)\s+(\w+\s+){0,3}(in|zu|auf|nach|ins)?\s*(windows|win ?11)\b|\b(windows|win ?11)\s+(starten|booten|hochfahren)\b")


def os_of(t: str):
    if OS_WIN.search(t): return "windows"
    if OS_ARCH.search(t): return "arch"
    return None


def parse(t: str):
    if CANCEL.search(t): return "cancel"
    if SWITCH.search(t) and not WAKE.search(t) and not SHUT.search(t): return "switch_windows"
    if REBOOT.search(t): return "reboot"
    if SHUT.search(t): return "shutdown"
    if WAKE.search(t): return "wake"
    if LOCK.search(t): return "lock"
    return None
