"""Voice-Coding-Runner: startet Claude Code im Projektordner, meldet Ergebnis/Rueckfrage an Jarvis (Sprache + Telegram)."""
import glob, json, os, subprocess, sys, time, httpx
proj, task = sys.argv[1], sys.argv[2]
env = dict(l.split("=", 1) for l in open(os.path.expanduser("~/.config/jarvis/pc.env")).read().split("\n") if "=" in l)
CLAUDE = os.path.expanduser("~/.local/bin/claude")
def notify(text):
    try: httpx.post("http://jarvis.local:8080/api/announce", json={"text": text}, headers={"Authorization": "Bearer " + env["JARVIS_TOKEN"]}, timeout=15)
    except Exception as e: print("notify fehlgeschlagen", e)
DENY = ["Bash(rm -rf:*)", "Bash(rm -r:*)", "Bash(git push:*)", "Bash(git reset --hard:*)", "Bash(git clean:*)", "Bash(sudo:*)", "Bash(gh repo delete:*)"]
ALLOW = ["Bash(git status:*)", "Bash(git diff:*)", "Bash(git log:*)", "Bash(ls:*)", "Bash(npm test:*)", "Bash(npm run:*)", "Bash(pytest:*)", "Bash(python3:*)", "Bash(cargo:*)", "Bash(make:*)"]
cmd = [CLAUDE, "-p", task, "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits", "--allowedTools", *ALLOW, "--disallowedTools", *DENY]
print(f"== Jarvis Voice-Coding in {proj}\n== Auftrag: {task}\n", flush=True)
p = subprocess.Popen(cmd, cwd=proj, stdout=subprocess.PIPE, text=True); result = ""; denied = []; edits = set()
for line in p.stdout:
    try: d = json.loads(line)
    except Exception: continue
    if d.get("type") == "assistant":
        for c in d["message"].get("content", []):
            if c.get("type") == "text": print(c["text"], flush=True)
            if c.get("type") == "tool_use":
                print("->", c["name"], str(c.get("input", {}))[:100], flush=True)
                if c["name"] in ("Edit", "Write", "MultiEdit"): edits.add(c["input"].get("file_path", "?"))
    if d.get("type") == "result": result = d.get("result", ""); denied = d.get("permission_denials", []) or []
p.wait()
if denied: notify(f"Boss, Claude Code in {os.path.basename(proj)} braucht eine Freigabe für {len(denied)} Aktion, zum Beispiel {denied[0].get('tool_name', '?')}. Das habe ich blockiert. Sag mir, wie es weitergehen soll.")
else:
    short = (result or "Fertig.").strip().split("\n")[0][:300]
    notify(f"Boss, Claude Code ist in {os.path.basename(proj)} fertig. {len(edits)} Dateien geändert. {short}")
print("\n== fertig. Enter zum Schliessen", flush=True)
try: input()
except Exception: pass
