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


SHUT = re.compile(r"(fahr\w*|schalt\w*|mach\w*)\s+(\w+\s+){0,3}?(pc|rechner|computer)\s+(runter|aus|herunter)|\b(pc|rechner|computer)\s+(\w+\s+)?(ausschalten|ausmachen|abschalten|herunterfahren|runterfahren)\b")
REBOOT = re.compile(r"(start\w*)\s+(den |meinen |mein )?(pc|rechner|computer)\s+neu|\b(pc|rechner|computer)\s+neu ?starten\b")
WAKE = re.compile(r"(schalt\w*|mach\w*|fahr\w*|schmei\w*|wirf|werf\w*)\s+(\w+\s+){0,3}?(pc|rechner|computer)\s+(an|ein|hoch)\b|weck\w*\s+(den |meinen |mein )?(pc|rechner|computer)|\b(pc|rechner|computer)\s+(\w+\s+)?(einschalten|anschalten|anmachen|hochfahren|starten|aufwecken|wecken|anschmeißen|anwerfen)\b")
LOCK = re.compile(r"(sperr\w*|lock\w*)\s+(den |meinen |mein )?(pc|rechner|computer|bildschirm)|\b(pc|rechner|bildschirm)\s+sperren\b")
CANCEL = re.compile(r"(herunterfahren|ausschalten|neustart|shutdown)\s+abbrechen|(pc|rechner)\s+doch nicht\s+(aus|runter|ausschalten|neu)")


# Namen aus dem OpenCore-Menue (+ was der Chef dazu sagt) -> festes Ziel des Hilfsprogramms jarvis-bootnext
OS_PATTERNS = [
    ("xp", re.compile(r"\b(windows\s*xp|win\s*xp|xp)\b")),
    ("nt", re.compile(r"\b(windows\s*nt|win\s*nt|nt)\b")),
    ("macos", re.compile(r"\b(mac\s*os(\s*x)?|macos(\s*\d+)?|mac|osx|os x|hackintosh|sequoia|tahoe)\b")),
    ("windows", re.compile(r"\b(windows(\s*1[01])?|win\s*1[01]|win)\b")),
    ("arch", re.compile(r"\b(arch(\s*linux)?|linux|kde)\b")),
]
OS_NAME = {"arch": "Arch", "windows": "Windows 11", "xp": "Windows XP", "macos": "macOS", "nt": "Windows NT"}
BOOTABLE = {"arch", "windows", "xp", "macos"}
SWITCH = re.compile(r"\b(boot\w*|start\w*|wechsel\w*|fahr\w*\s+\w*\s*hoch)\b")


def os_of(t: str):
    for key, rx in OS_PATTERNS:
        if rx.search(t): return key
    return None


PHONE_ALIASES = [("arch", re.compile(r"^(arsch|ach|ark|ag)\b")), ("macos", re.compile(r"\b(mäc ?os|mäck|makos|mac o s)\b"))]


def answer_os(t: str):
    """Antwort auf "Welches System?" (auch typische Telefon-Verhoerer, nur in diesem Zusammenhang)."""
    return os_of(t) or next((k for k, rx in PHONE_ALIASES if rx.search(t)), None)


def parse(t: str):
    if CANCEL.search(t): return "cancel"
    if SWITCH.search(t) and os_of(t) and not WAKE.search(t) and not SHUT.search(t) and not re.search(r"\b(pc|rechner|computer)\s+(an|ein)\b", t): return "switch"
    if REBOOT.search(t): return "reboot"
    if SHUT.search(t): return "shutdown"
    if WAKE.search(t): return "wake"
    if LOCK.search(t): return "lock"
    return None
