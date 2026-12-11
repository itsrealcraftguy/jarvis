"""Echte Messwerte jeder KI-Antwort (Modell, Zeit bis zum ersten Satz, Gesamtzeit, Tokens/s) fuers HUD.
Lokale Modelle (llama.cpp) liefern echte Token-Zahlen; bei ChatGPT/OmniRoute ohne Zaehlung wird aus der Textlaenge
geschaetzt (estimated=True, Anzeige mit "≈"). Nur im Kern-Prozess, letzte 200 Werte zusaetzlich auf Platte."""
import collections, json, threading, time

from jarvis.core.config import DATA

F = DATA / "brain_metrics.json"
_LOCK = threading.Lock()
_ITEMS: collections.deque = collections.deque(maxlen=200)
_loaded = False
NAMES = {"chatgpt": "ChatGPT", "omniroute": "OmniRoute", "pc": "PC-GPU", "vm": "VM lokal"}


def _load():
    global _loaded
    if _loaded: return
    _loaded = True
    try:
        for x in json.loads(F.read_text())[-200:]: _ITEMS.append(x)
    except (OSError, ValueError):
        pass


def _persist():
    try:
        tmp = F.with_suffix(".tmp"); tmp.write_text(json.dumps(list(_ITEMS))); tmp.replace(F)
    except OSError:
        pass


def record(backend: str, model: str, total_s: float, *, first_s: float | None = None, tokens: int | None = None,
           tps: float | None = None, chars: int = 0) -> dict:
    estimated = False
    if tokens is None and chars:
        tokens = max(1, round(chars / 3.8)); estimated = True        # Deutsch: ~3,8 Zeichen pro Token
    if tps is None and tokens and total_s > 0:
        gen = total_s - (first_s or 0) if first_s and total_s - first_s > 0.3 else total_s
        tps = tokens / gen
    m = {"t": time.time(), "backend": backend, "name": NAMES.get(backend, backend), "model": str(model or "")[:60],
         "total_s": round(float(total_s), 2), "first_s": round(float(first_s), 2) if first_s is not None else None,
         "tokens": int(tokens) if tokens else None, "tps": round(float(tps), 1) if tps else None, "estimated": estimated}
    with _LOCK:
        _load(); _ITEMS.append(m); _persist()
    _push(m)
    return m


def _push(m: dict):
    """Live ans HUD (/ws/brain). Ohne laufende Schleife (Tests, Threads) still ueberspringen."""
    try:
        import asyncio
        from jarvis.core import flows
        loop = asyncio.get_running_loop()
        loop.create_task(flows.send({"type": "brain_metric", **m}))
    except Exception:
        pass


def last() -> dict | None:
    with _LOCK:
        _load(); return dict(_ITEMS[-1]) if _ITEMS else None


def summary(n: int = 20) -> dict:
    with _LOCK:
        _load(); items = list(_ITEMS)
    out = {}
    for b in dict.fromkeys(x["backend"] for x in items):
        xs = [x for x in items if x["backend"] == b][-n:]
        tp = [x["tps"] for x in xs if x.get("tps")]
        fs = [x["first_s"] for x in xs if x.get("first_s") is not None]
        out[b] = {"name": NAMES.get(b, b), "count": len(xs), "avg_total_s": round(sum(x["total_s"] for x in xs) / len(xs), 2),
                  "avg_first_s": round(sum(fs) / len(fs), 2) if fs else None, "avg_tps": round(sum(tp) / len(tp), 1) if tp else None,
                  "estimated": any(x.get("estimated") for x in xs), "model": xs[-1]["model"]}
    return {"last": items[-1] if items else None, "backends": out}


def _de(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def text() -> str:
    """Gesprochene Antwort auf 'wie schnell denkst du'."""
    s = summary(); l = s["last"]
    if not l: return "Dazu habe ich noch keine Messwerte, Chef."
    parts = []
    for b in s["backends"].values():
        tp = f", {'etwa ' if b['estimated'] else ''}{b['avg_tps']:.0f} Tokens pro Sekunde" if b["avg_tps"] else ""
        n = b["count"]
        parts.append(f"{b['name']}: im Schnitt {_de(b['avg_total_s'])} Sekunden{tp} ({n} Antwort{'' if n == 1 else 'en'})")
    return f"Zuletzt hat {l['name']} geantwortet ({l['model']}) in {_de(l['total_s'])} Sekunden, Chef. " + "; ".join(parts) + "."
