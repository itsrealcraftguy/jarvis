"""Aktivierungs-Schnipsel (max 3 s) lokal, 7 Tage; 'falsch ausgeloest' -> dauerhaft in negatives/."""
import json, shutil, time, wave
from pathlib import Path
from jarvis.core.config import DATA
S = DATA / "snippets"; N = DATA / "negatives"; S.mkdir(exist_ok=True); N.mkdir(exist_ok=True)
def save(pcm16: bytes, meta: dict) -> str:
    day = S / time.strftime("%Y-%m-%d"); day.mkdir(exist_ok=True)
    name = time.strftime("%H%M%S") + f"_{int(time.time()*1000)%1000:03d}"
    with wave.open(str(day / f"{name}.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(pcm16[: 16000 * 2 * 3])
    (day / f"{name}.json").write_text(json.dumps(meta, ensure_ascii=False))
    return str(day / f"{name}.wav")
def mark_false(path: str):
    p = Path(path)
    if p.exists(): shutil.copy(p, N / (p.parent.name + "_" + p.name))
def cleanup(days=7):
    for d in S.iterdir():
        if d.is_dir() and time.time() - d.stat().st_mtime > days * 86400: shutil.rmtree(d, ignore_errors=True)
