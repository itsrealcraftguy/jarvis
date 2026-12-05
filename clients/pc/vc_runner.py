"""Startet Codex im Projekt und meldet das Ergebnis an Jarvis."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import httpx

DEFAULT_WS = "ws://jarvis.local:8080/ws/voice"


def notify(text: str):
    try:
        ws = urlsplit(os.environ.get("JARVIS_WS", DEFAULT_WS))
        url = urlunsplit(("https" if ws.scheme == "wss" else "http", ws.netloc, "/api/announce", "", ""))
        response = httpx.post(url, json={"text": text}, timeout=15,
                              headers={"Authorization": "Bearer " + os.environ["JARVIS_TOKEN"]})
        response.raise_for_status()
    except (httpx.HTTPError, KeyError) as error:
        print("Jarvis konnte die Rückmeldung nicht senden:", error, flush=True)


def run(codex: str, project: str, task: str):
    name = Path(project).name
    print(f"== Jarvis Voice-Coding in {project}\n== Auftrag: {task}", flush=True)
    env = os.environ.copy()
    for key in ("JARVIS_TOKEN", "OPENAI_API_KEY", "CODEX_ACCESS_TOKEN"):
        env.pop(key, None)
    with tempfile.TemporaryDirectory(prefix="jarvis-codex-") as tmp:
        result = Path(tmp) / "result.txt"
        command = [
            codex, "-a", "never", "exec", "--model", "gpt-6.1-sol",
            "--sandbox", "workspace-write",
            "--skip-git-repo-check", "--ignore-user-config", "--ephemeral",
            "-c", 'forced_login_method="chatgpt"',
            "-c", "sandbox_workspace_write.network_access=false",
            "-c", "features.apps=false", "-c", "features.plugins=false",
            "-c", "features.hooks=false",
            "--output-last-message", str(result), "--", task,
        ]
        try:
            completed = subprocess.run(command, cwd=project, env=env, stdin=subprocess.DEVNULL)
        except OSError as error:
            print(f"Codex konnte nicht starten: {error}", flush=True)
            notify(f"Boss, Codex konnte in {name} nicht starten.")
            return 1
        if completed.returncode:
            notify(f"Boss, Codex konnte den Auftrag in {name} nicht abschließen. Details stehen im Terminal.")
            return completed.returncode
        summary = result.read_text().strip() if result.is_file() else ""
        short = summary.splitlines()[0][:300] if summary else ""
        notify(f"Boss, Codex ist in {name} fertig. {short}".strip())
        return 0


if __name__ == "__main__":
    status = run(*sys.argv[1:])
    try:
        input("\n== Enter zum Schließen ")
    except (EOFError, KeyboardInterrupt):
        pass
    raise SystemExit(status)
