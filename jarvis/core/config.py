import socket as _socket
_gai = _socket.getaddrinfo
def _gai_v4(host, port, family=0, type=0, proto=0, flags=0):
    """IPv6 zu Google & Co. laeuft auf dieser VM ins Leere (3-17 s Timeout): nur IPv4-Adressen nutzen, wenn vorhanden."""
    r = _gai(host, port, family, type, proto, flags)
    v4 = [x for x in r if x[0] == _socket.AF_INET]
    return v4 or r
_socket.getaddrinfo = _gai_v4
import os, yaml
from pathlib import Path
def load_env(path="/etc/jarvis/.env"):
    for l in Path(path).read_text().splitlines():
        if "=" in l and not l.startswith("#"):
            k, v = l.split("=", 1); os.environ.setdefault(k, v)
load_env()
CFG = yaml.safe_load(Path("/etc/jarvis/config.yaml").read_text())
import sys as _sys, tempfile as _tmp
if "unittest" in _sys.modules and os.environ.get("JARVIS_REAL_DATA") != "1":
    DATA = Path(_tmp.mkdtemp(prefix="jarvis-test-"))        # Testlaeufe schreiben NIE in die echten Daten (Protokolle, Chatverlauf, Gedaechtnis)
else:
    DATA = Path("/var/lib/jarvis"); DATA.mkdir(exist_ok=True)
