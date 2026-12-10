"""Stimmerkennung auf dem Server (WeSpeaker ResNet34, ONNX, CPU, ~0,1 s). Nichts geht ins Internet.
- Chef-Profil lernt nebenbei: Saetze aus vertrauenswuerdigen Quellen (seine App, sein Handy am Telefon) fliessen ein,
  solange sie sicher zu ihm passen (Anfangsphase: die ersten Saetze bauen das Profil auf).
- Weitere Personen (z. B. Schwester) mit Rolle "familie" - nur nach Bestaetigung durch den Chef.
- identify(pcm) -> {"name", "role": boss|familie|gast, "score"}"""
import json, threading, time
from pathlib import Path
import numpy as np
D = Path("/var/lib/jarvis/voiceid"); MODEL = D / "wespeaker_resnet34.onnx"; PROF = D / "profiles.json"
BOSS_MIN = 6            # so viele Saetze braucht das Chef-Profil, bevor es entscheidet
TH_BOSS = 0.50          # ab hier ist es der Chef (wird unten aus den Daten feinjustiert)
TH_LEARN = 0.62         # nur sehr sichere Treffer verfeinern das Profil weiter
TH_OTHER = 0.50
_S = None; _L = threading.Lock()

def _sess():
    global _S
    if _S is None:
        import onnxruntime as ort
        o = ort.SessionOptions(); o.intra_op_num_threads = 2
        _S = ort.InferenceSession(str(MODEL), o, providers=["CPUExecutionProvider"])
    return _S

def available() -> bool: return MODEL.exists()

# ---- Kaldi-kompatible Fbank (80 Mel, 25 ms / 10 ms) ----
def _mel(n_mels=80, n_fft=512, sr=16000, lo=20.0, hi=8000.0):
    m = lambda f: 1127.0 * np.log(1 + f / 700.0)
    mlo, mhi = m(lo), m(hi); pts = np.linspace(mlo, mhi, n_mels + 2)
    freqs = np.arange(n_fft // 2 + 1) * sr / n_fft; mf = m(freqs); fb = np.zeros((n_mels, len(freqs)), np.float32)
    for i in range(n_mels):
        l, c, r = pts[i], pts[i + 1], pts[i + 2]
        up = (mf - l) / (c - l); dn = (r - mf) / (r - c); fb[i] = np.maximum(0, np.minimum(up, dn))
    return fb
_FB = None
def fbank(pcm16: bytes) -> np.ndarray:
    global _FB
    if _FB is None: _FB = _mel()
    x = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32)          # Kaldi-Skala (int16)
    if len(x) < 400 + 160 * 20: return np.zeros((0, 80), np.float32)
    n = 1 + (len(x) - 400) // 160; idx = np.arange(400)[None, :] + 160 * np.arange(n)[:, None]
    f = x[idx]; f = f - f.mean(1, keepdims=True)
    f = np.concatenate([f[:, :1] * (1 - 0.97), f[:, 1:] - 0.97 * f[:, :-1]], 1)
    win = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(400) / 399)) ** 0.85
    spec = np.abs(np.fft.rfft(f * win, 512)) ** 2
    fe = np.log(np.maximum(spec @ _FB.T, 1.1920929e-07))
    return (fe - fe.mean(0, keepdims=True)).astype(np.float32)              # CMN

def _trim(pcm16: bytes) -> bytes:
    """Stille an den Raendern weg (Energie), damit nur Stimme zaehlt."""
    a = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32); fr = 320
    if len(a) < fr * 10: return pcm16
    e = np.sqrt((a[: len(a) // fr * fr].reshape(-1, fr) ** 2).mean(1)); thr = max(150.0, np.percentile(e, 30) * 2)
    v = np.where(e > thr)[0]
    if len(v) < 10: return pcm16
    return a[max(0, (v[0] - 5) * fr): (v[-1] + 5) * fr].astype(np.int16).tobytes()

def embed(pcm16: bytes) -> np.ndarray | None:
    pcm16 = _trim(pcm16); fe = fbank(pcm16)
    if len(fe) < 50: return None                                            # < 0,5 s Sprache
    with _L: e = _sess().run(None, {"feats": fe[None]})[0][0]
    return e / (np.linalg.norm(e) + 1e-9)

# ---- Profile ----
def _load() -> dict:
    try: return json.loads(PROF.read_text())
    except Exception: return {}
def _save(P: dict):
    tmp = PROF.with_suffix(".tmp"); tmp.write_text(json.dumps(P)); tmp.replace(PROF)

def _update(P, name, role, e, maxn=60):
    p = P.get(name) or {"role": role, "embs": []}
    p["embs"] = (p["embs"] + [e.round(5).tolist()])[-maxn:]; p["role"] = role; p["t"] = time.time(); P[name] = p

def _score(p, e) -> float:
    E = np.array(p["embs"], np.float32); c = E.mean(0); c /= np.linalg.norm(c) + 1e-9
    return float(max(e @ c, np.sort(E @ e)[-3:].mean() if len(E) >= 3 else e @ c))

def boss_ready() -> bool: return len((_load().get("boss") or {}).get("embs", [])) >= BOSS_MIN

# ---- Lernen NUR auf Ansage des Chefs ("lern meine Stimme"), 10 Minuten lang ----
LEARN_WIN = 600
SENTENCES = ["Morgen fahre ich mit der S-Bahn nach München.", "Nach der Schule spiele ich gern Minecraft mit meinen Freunden.",
             "Jarvis, wie wird das Wetter am Wochenende?", "Ich hätte heute Abend richtig Lust auf Pizza.",
             "Erinnere mich bitte morgen früh an meine Hausaufgaben.", "Mach mal das Licht im Wohnzimmer etwas heller.", "Wann sind eigentlich die nächsten Ferien?"]
def start_learning():
    from jarvis.core import state
    P = _load(); P.pop("boss", None); _save(P)                  # frisch anfangen
    state.put("voice_learn_until", time.time() + LEARN_WIN)
def learning_active() -> bool:
    from jarvis.core import state
    return time.time() < float(state.get("voice_learn_until", 0) or 0)
def _stop_learning():
    from jarvis.core import state
    state.put("voice_learn_until", 0)
def _prune(p) -> int:
    """Ausreisser (andere Stimme, Rauschen) raus: alles, was nicht zum Rest passt."""
    E = np.array(p["embs"], np.float32)
    if len(E) < 3: return len(E)
    c = E.mean(0); c /= np.linalg.norm(c) + 1e-9; keep = (E @ c) >= 0.45
    p["embs"] = [e for e, k in zip(p["embs"], keep) if k]; return len(p["embs"])

def identify(pcm16: bytes, trusted: bool = False) -> dict:
    """trusted = Quelle gehoert sicher dem Chef (seine App/sein Handy) -> darf das Chef-Profil aufbauen/verfeinern."""
    e = embed(pcm16)
    if e is None: return {"name": None, "role": "unbekannt", "score": None, "reason": "zu kurz"}
    P = _load(); boss = P.get("boss")
    if learning_active() and trusted:                                       # nur auf Ansage: "lern meine Stimme"
        _update(P, "boss", "boss", e); n = _prune(P["boss"]); _save(P)
        from jarvis.core import state as _s; _s.put("voice_learn_until", time.time() + LEARN_WIN)          # jedes Stueck verlaengert das Fenster
        if n >= BOSS_MIN: _stop_learning(); return {"name": "boss", "role": "boss", "score": None, "learned_now": True}
        return {"name": "boss", "role": "boss", "score": None, "learning": n}
    if not boss or len(boss["embs"]) < BOSS_MIN:                            # noch kein Profil: wie bisher (alle = Chef), aber NICHTS lernen
        return {"name": "boss", "role": "boss", "score": None, "no_profile": True}
    sb = _score(boss, e)
    best = ("boss", "boss", sb)
    for n, p in P.items():
        if n != "boss" and p.get("embs"):
            s = _score(p, e)
            if s > best[2]: best = (n, p["role"], s)
    if best[0] == "boss" and sb >= TH_BOSS:
        if trusted and sb >= TH_LEARN: _update(P, "boss", "boss", e); _save(P)
        return {"name": "boss", "role": "boss", "score": round(sb, 3)}
    if best[0] != "boss" and best[2] >= TH_OTHER:
        if best[2] >= TH_LEARN: _update(P, best[0], best[1], e); _save(P)
        return {"name": best[0], "role": best[1], "score": round(best[2], 3), "boss_score": round(sb, 3)}
    return {"name": None, "role": "gast", "score": round(sb, 3)}

# ---- unbekannte Stimmen merken, damit der Chef sie benennen kann ----
_LAST_UNKNOWN = {"e": None, "t": 0.0}
def remember_unknown(pcm16: bytes):
    e = embed(pcm16)
    if e is not None: _LAST_UNKNOWN.update(e=e, t=time.time())
def enroll_last_unknown(name: str, role: str = "familie") -> bool:
    if _LAST_UNKNOWN["e"] is None or time.time() - _LAST_UNKNOWN["t"] > 3600: return False
    P = _load(); _update(P, name.strip().lower(), role, _LAST_UNKNOWN["e"]); _save(P); return True
def enroll_last_unknown_as_boss() -> bool:
    """'Das war ich': die zuletzt als fremd eingestufte Stimme gehoert doch dem Chef -> ins Chef-Profil."""
    if _LAST_UNKNOWN["e"] is None or time.time() - _LAST_UNKNOWN["t"] > 3600: return False
    P = _load()
    if "boss" not in P: return False
    _update(P, "boss", "boss", _LAST_UNKNOWN["e"]); _save(P); _LAST_UNKNOWN.update(e=None, t=0.0); return True

def people() -> dict:
    P = _load(); return {n: {"role": p["role"], "samples": len(p["embs"])} for n, p in P.items()}
def forget(name: str) -> bool:
    P = _load()
    if name in P: del P[name]; _save(P); return True
    return False
