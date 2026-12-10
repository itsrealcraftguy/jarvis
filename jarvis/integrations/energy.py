"""Stromverbrauch des Hauses ueber den Shelly Pro 3EM (lokal, ohne Cloud). SHELLY_EM_URL in /etc/jarvis/.env."""
import datetime as dt, os, time, zoneinfo, httpx
from jarvis.core import state
TZ = zoneinfo.ZoneInfo("Europe/Berlin")
def _url() -> str: return os.environ.get("SHELLY_EM_URL", "").rstrip("/")
def now_w() -> float:
    return float(httpx.get(_url() + "/rpc/EM.GetStatus?id=0", timeout=5).json()["total_act_power"])
def total_kwh() -> float:
    return float(httpx.get(_url() + "/rpc/EMData.GetStatus?id=0", timeout=5).json()["total_act"]) / 1000.0
def snapshot():
    """Jede Stunde: Zaehlerstand merken (fuer 'heute' und 'gestern')."""
    if not _url(): return
    try: k = total_kwh()
    except Exception: return
    d = dt.date.today().isoformat(); S = state.get("energy_days", {}) or {}
    S.setdefault(d, k); S = dict(sorted(S.items())[-10:]); state.put("energy_days", S); state.put("energy_last", [time.time(), k])
def _num(x: float, dec=1) -> str: return f"{x:.{dec}f}".replace(".", ",")
def describe(what: str = "now") -> str:
    if not _url(): return "Der Stromzähler ist nicht eingerichtet, Chef."
    try: w = now_w(); k = total_kwh()
    except Exception: return "Der Stromzähler antwortet gerade nicht, Chef."
    S = state.get("energy_days", {}) or {}; d = dt.date.today()
    start = S.get(d.isoformat()); y0 = S.get((d - dt.timedelta(days=1)).isoformat())
    today = (k - start) if start is not None else None
    yest = (start - y0) if (start is not None and y0 is not None) else None
    if what == "today":
        if today is None: return f"Den Tagesverbrauch messe ich erst ab jetzt, Chef. Gerade ziehen wir {round(w)} Watt."
        return f"Heute bisher {_num(today)} Kilowattstunden, Chef" + (f", gestern waren es {_num(yest)}." if yest is not None else ".") + f" Gerade sind es {round(w)} Watt."
    hint = " Das ist ziemlich viel, da läuft wohl gerade Herd, Wasserkocher oder Waschmaschine." if w > 2500 else " Das ist sparsam." if w < 300 else ""
    return f"Gerade verbrauchen wir {round(w)} Watt, Chef." + hint + (f" Heute bisher {_num(today)} Kilowattstunden." if today is not None else "")
