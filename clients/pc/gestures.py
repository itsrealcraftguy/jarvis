"""Gestensteuerung per Webcam (nur nach 'Gestensteuerung an'): Hand=Maus, Pinch=Klick/Drag, offene Hand wischen=Desktop, Faust 1 s=Pause.
Modus 'brain' (JARVIS_GESTURE_MODE=brain, "Gehirn per Hand an"): offene Hand bewegen = 3D-Gehirn drehen, Pinch + hoch/runter = zoomen,
Faust 1 s = Ansicht zuruecksetzen. Bilder bleiben auf dem PC; an Jarvis gehen nur Bewegungswerte (ca. 12x pro Sekunde)."""
import math, os, subprocess, sys, time
import cv2, numpy as np
import mediapipe as mp
from evdev import UInput, ecodes as e, AbsInfo

MODEL = os.path.expanduser("~/jarvis-pc/models/hand_landmarker.task")
CAM = int(os.environ.get("JARVIS_CAM", 0))
AREA = (0.2, 0.8, 0.15, 0.75)        # aktiver Bereich im Kamerabild (x0, x1, y0, y1)
PINCH_ON, PINCH_OFF, HOLD_S = 0.28, 0.40, 0.30

class OneEuro:
    def __init__(self, mincut=1.2, beta=0.02): self.mc, self.b, self.x, self.dx, self.t = mincut, beta, None, 0.0, None
    @staticmethod
    def _a(cut, dt): r = 2 * math.pi * cut * dt; return r / (r + 1)
    def __call__(self, x, t):
        if self.x is None: self.x, self.t = x, t; return x
        dt = max(t - self.t, 1e-3); dx = (x - self.x) / dt; self.dx += self._a(1.0, dt) * (dx - self.dx)
        cut = self.mc + self.b * abs(self.dx); self.x += self._a(cut, dt) * (x - self.x); self.t = t; return self.x

def dist(a, b): return math.hypot(a.x - b.x, a.y - b.y)
def finger_extended(lm, tip, pip): return dist(lm[tip], lm[0]) > dist(lm[pip], lm[0]) * 1.1
def classify(lm):
    ext = [finger_extended(lm, t, p) for t, p in ((8, 6), (12, 10), (16, 14), (20, 18))]
    thumb = dist(lm[4], lm[17]) > dist(lm[3], lm[17]) * 1.05
    if all(ext) and thumb: return "open"
    if not any(ext) and not thumb: return "fist"
    return "point"
def pinch_ratio(lm): return dist(lm[4], lm[8]) / max(dist(lm[0], lm[9]), 1e-6)

def screen_size():
    try:
        out = subprocess.run(["kscreen-doctor", "-o"], capture_output=True, text=True, timeout=5).stdout
        import re; m = re.search(r"Geometry: \d+,\d+ (\d+)x(\d+)", out) or re.search(r"(\d{3,5})x(\d{3,5})@", out)
        if m: return int(m.group(1)), int(m.group(2))
    except Exception: pass
    return 2560, 1440

def desktop_step(d): subprocess.run([sys.executable.replace("gv/bin/python", "venv/bin/python"), os.path.expanduser("~/jarvis-pc/app/pc_agent.py"), "desktop_step", f'{{"delta":{d}}}'], capture_output=True)

def brain_main():
    """3D-Gehirn per Hand: sendet nur Deltas an den Kern (/api/brain/gesture), keine Bilder."""
    import httpx
    from urllib.parse import urlsplit, urlunsplit
    ws = urlsplit(os.environ.get("JARVIS_WS", "ws://jarvis.local:8080/ws/voice"))
    url = urlunsplit(("https" if ws.scheme == "wss" else "http", ws.netloc, "/api/brain/gesture", "", ""))
    hdr = {"Authorization": "Bearer " + os.environ.get("JARVIS_TOKEN", "")}
    det = mp.solutions.hands.Hands(static_image_mode=False, max_num_hands=1, model_complexity=0, min_detection_confidence=0.6, min_tracking_confidence=0.6)
    cap = cv2.VideoCapture(CAM, cv2.CAP_V4L2); cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640); cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480); cap.set(cv2.CAP_PROP_FPS, 30)
    if not cap.isOpened(): print("Kamera nicht verfuegbar", flush=True); return 2
    fx, fy = OneEuro(mincut=2.0), OneEuro(mincut=2.0); last = None; acc = [0.0, 0.0, 0.0]; sent = 0.0; fist_t = None; reset = False
    cl = httpx.Client(timeout=2, verify=False)
    print("Gehirn-Gesten laufen", flush=True)
    try:
        while True:
            ok, fr = cap.read()
            if not ok: time.sleep(0.05); continue
            t = time.time(); res = det.process(cv2.cvtColor(cv2.flip(fr, 1), cv2.COLOR_BGR2RGB))
            if not res.multi_hand_landmarks: last = None; fist_t = None
            else:
                lm = res.multi_hand_landmarks[0].landmark; kind = classify(lm)
                x, y = fx(lm[9].x, t), fy(lm[9].y, t)
                if kind == "fist":
                    fist_t = fist_t or t; last = None
                    if t - fist_t > 1.0: reset = True; fist_t = t + 2
                else:
                    fist_t = None
                    pinch = pinch_ratio(lm) < PINCH_ON
                    if last is not None and last[2] == pinch:
                        dx, dy = x - last[0], y - last[1]
                        if pinch: acc[2] += dy                       # Pinch: hoch/runter = zoomen
                        else: acc[0] += dx; acc[1] += dy             # offene Hand: drehen
                    last = (x, y, pinch)
            if t - sent > 0.08 and (reset or any(abs(a) > 0.002 for a in acc)):
                try: cl.post(url, json={"dx": acc[0], "dy": acc[1], "dz": acc[2], "reset": reset}, headers=hdr)
                except Exception: pass
                acc = [0.0, 0.0, 0.0]; reset = False; sent = t
    except KeyboardInterrupt: pass
    finally:
        cap.release(); print("Gehirn-Gesten beendet", flush=True)

def main():
    if os.environ.get("JARVIS_GESTURE_MODE") == "brain": return brain_main()
    W, H = screen_size()
    DRY = bool(os.environ.get("JARVIS_DRYRUN"))
    class _Dummy:
        def write(self, *a): pass
        def syn(self): pass
        def close(self): pass
    ui = _Dummy() if DRY else UInput({e.EV_KEY: [e.BTN_LEFT], e.EV_ABS: [(e.ABS_X, AbsInfo(0, 0, 65535, 0, 0, 0)), (e.ABS_Y, AbsInfo(0, 0, 65535, 0, 0, 0))]}, name="jarvis-gestures")
    det = mp.solutions.hands.Hands(static_image_mode=False, max_num_hands=1, model_complexity=0, min_detection_confidence=0.6, min_tracking_confidence=0.6)
    cap = cv2.VideoCapture(CAM, cv2.CAP_V4L2); cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640); cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480); cap.set(cv2.CAP_PROP_FPS, 30)
    if not cap.isOpened(): print("Kamera nicht verfuegbar", flush=True); return 2
    fx, fy = OneEuro(), OneEuro(); pinching = False; pinch_t = 0; dragging = False; paused = False; fist_t = None; trail = []; last_swipe = 0; t0 = time.time()
    def move(nx, ny): ui.write(e.EV_ABS, e.ABS_X, int(nx * 65535)); ui.write(e.EV_ABS, e.ABS_Y, int(ny * 65535)); ui.syn()
    def btn(v): ui.write(e.EV_KEY, e.BTN_LEFT, v); ui.syn()
    print("Gestensteuerung laeuft" + (" (Trockenlauf)" if DRY else ""), flush=True); frames = 0; tstart = time.time()
    try:
        while True:
            ok, fr = cap.read()
            if not ok: time.sleep(0.05); continue
            frames += 1
            if DRY and frames % 60 == 0: print(f"fps={frames/(time.time()-tstart):.1f}", flush=True)
            t = time.time(); res = det.process(cv2.cvtColor(cv2.flip(fr, 1), cv2.COLOR_BGR2RGB))
            if not res.multi_hand_landmarks:
                if dragging: btn(0); dragging = False
                pinching = False; fist_t = None; trail.clear(); continue
            lm = res.multi_hand_landmarks[0].landmark; kind = classify(lm)
            if DRY and int(t * 2) % 2 == 0: print(f"hand: {kind} pinch={pinch_ratio(lm):.2f} pos=({lm[8].x:.2f},{lm[8].y:.2f})", flush=True)
            if kind == "fist":
                fist_t = fist_t or t
                if t - fist_t > 1.0: paused = not paused; fist_t = t + 3; print("pause" if paused else "weiter", flush=True)
                continue
            fist_t = None
            if paused: continue
            if kind == "open":                                     # Wischen
                trail.append((t, lm[0].x)); trail[:] = [p for p in trail if t - p[0] < 0.35]
                if len(trail) > 4 and t - last_swipe > 1.0:
                    dx = trail[-1][1] - trail[0][1]
                    if abs(dx) > 0.35: desktop_step(1 if dx > 0 else -1); last_swipe = t; trail.clear(); print("wisch", dx, flush=True)
                continue
            trail.clear()
            x = (lm[8].x - AREA[0]) / (AREA[1] - AREA[0]); y = (lm[8].y - AREA[2]) / (AREA[3] - AREA[2])
            x, y = min(max(fx(x, t), 0), 1), min(max(fy(y, t), 0), 1)
            if not pinching: move(x, y)
            pr = pinch_ratio(lm)
            if not pinching and pr < PINCH_ON: pinching, pinch_t = True, t
            elif pinching and pr > PINCH_OFF:
                if dragging: btn(0); dragging = False
                elif t - pinch_t < HOLD_S: btn(1); btn(0)           # kurzer Pinch = Klick
                pinching = False
            if pinching:
                if not dragging and t - pinch_t > HOLD_S: btn(1); dragging = True
                if dragging: move(x, y)
    except KeyboardInterrupt: pass
    finally:
        if dragging: btn(0)
        cap.release(); ui.close(); print("Gestensteuerung beendet", flush=True)

if __name__ == "__main__": sys.exit(main() or 0)
