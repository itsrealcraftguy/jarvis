"""Presentation Mode: nur zusammengefasste Zahlen, NIE private Inhalte (keine Namen, Termine, Nachrichten, Orte)."""
import re, subprocess, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_cache = {"t": 0.0, "v": {}}


def _count_tests() -> int:
    return sum(len(re.findall(r"^\s*(?:async )?def test_", p.read_text(), re.M)) for p in (ROOT / "tests").glob("test_*.py"))


def _commits() -> int:
    try: return int(subprocess.run(["git", "-C", str(ROOT), "rev-list", "--count", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip() or 0)
    except Exception: return 0


def _modules() -> int:
    return len([p for p in (ROOT / "jarvis").rglob("*.py") if p.name != "__init__.py"])


def stats(clients: dict) -> dict:
    if time.time() - _cache["t"] > 300:                       # teure Zaehlungen hoechstens alle 5 Minuten
        try:
            from jarvis.brain import knowledge; mem = len(knowledge.entries())
        except Exception: mem = 0
        try:
            from jarvis.core import palette; cmds = len([i for i in palette.items() if "say" in i])
        except Exception: cmds = 0
        _cache.update(t=time.time(), v={"tests": _count_tests(), "commits": _commits(), "modules": _modules(), "memory": mem, "commands": cmds})
    up = float(open("/proc/uptime").read().split()[0]) / 3600
    from jarvis.core import state
    return dict(_cache["v"], devices=len(clients), uptime_h=round(up, 1), mode=state.get("brain_mode", "cloud"))
