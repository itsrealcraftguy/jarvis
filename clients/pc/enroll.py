"""Aufnahme-Assistent: 60x 'Hey Jarvis' in verschiedenen Bedingungen + 3 min freies Sprechen (Sprecherprofil).
Aufruf: python enroll.py [pos|free|all]. Ergebnis -> ~/jarvis-pc/enroll/ -> wird auf den Server kopiert."""
import os, subprocess, sys, time, wave
MIC = os.environ.get("JARVIS_MIC", "alsa_input.usb-Logitech_G_series_G435_Wireless_Gaming_Headset_202105190004-00.mono-fallback")
OUT = os.path.expanduser("~/jarvis-pc/enroll"); os.makedirs(OUT + "/pos", exist_ok=True); os.makedirs(OUT + "/free", exist_ok=True)
CONDS = ["normal laut", "leise", "normal", "locker beiläufig", "etwas lauter", "schnell", "langsam und deutlich", "normal"]
def rec(path, secs):
    subprocess.run(["parec", f"--device={MIC}", "--format=s16le", "--rate=16000", "--channels=1", "--file-format=wav", path], timeout=secs, stderr=subprocess.DEVNULL) if False else None
    p = subprocess.Popen(["parecord", f"--device={MIC}", "--format=s16le", "--rate=16000", "--channels=1", "--file-format=wav", path])
    time.sleep(secs); p.terminate(); p.wait()
def beep(): subprocess.run(["paplay", "/usr/share/sounds/freedesktop/stereo/message.oga"], stderr=subprocess.DEVNULL)
def main(mode):
    if mode in ("pos", "all"):
        print("Du sagst gleich 60x 'Hey Jarvis' (englisch ausgesprochen wie bei Iron Man). Nach jedem Ton 3 Sekunden Zeit. Enter zum Start."); input()
        for i in range(60):
            c = CONDS[i % len(CONDS)]; dist = ["nah am Mikro", "Kopf leicht zurück", "Kopf etwa 50 cm weg"][(i // 8) % 3]
            if i % 10 == 0 and i: print("--- kurze Pause, Enter ---"); input()
            print(f"[{i+1}/60] {c}, {dist}"); time.sleep(0.8); beep(); rec(f"{OUT}/pos/{i:03d}.wav", 3.0)
    if mode in ("free", "all"):
        print("\nJetzt 3 Minuten frei sprechen (erzähl was du heute vorhast, lies etwas vor, egal). Enter zum Start."); input(); beep()
        for k in range(3): print(f"Minute {k+1}/3 ..."); rec(f"{OUT}/free/{k}.wav", 60)
        beep()
    print("Fertig. Kopiere zum Server ..."); subprocess.run(f"tar c -C {OUT} . | ssh jarvis@jarvis.local 'mkdir -p /var/lib/jarvis/enroll && tar x -C /var/lib/jarvis/enroll'", shell=True)
    print("Hochgeladen. Berechne Sprecherprofil ...")
    tv = os.path.expanduser("~/jarvis-pc/tv/bin/python"); subprocess.run(["systemctl", "--user", "stop", "jarvis-speaker"])
    subprocess.run([tv, os.path.expanduser("~/jarvis-pc/app/speaker_service.py"), "--enroll", f"{OUT}/pos", f"{OUT}/free"]); subprocess.run(["systemctl", "--user", "start", "jarvis-speaker"])
    print("Fertig. Danke, Boss. (Positivtest: wake_pos_eval.py im app-Ordner)")
if __name__ == "__main__": main(sys.argv[1] if len(sys.argv) > 1 else "all")
