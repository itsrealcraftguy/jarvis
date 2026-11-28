"""Einmaliger Google-Login (laeuft am PC, Firefox oeffnet sich). Token geht danach direkt auf den Jarvis-Server."""
import glob, json, os, subprocess, sys
from google_auth_oauthlib.flow import InstalledAppFlow
SCOPES = ["https://www.googleapis.com/auth/calendar", "https://www.googleapis.com/auth/gmail.readonly",
          "https://www.googleapis.com/auth/gmail.compose", "https://www.googleapis.com/auth/gmail.send"]
cs = sorted(glob.glob(os.path.expanduser("~/jarvis-pc/secrets/google_client.json")) + glob.glob(os.path.expanduser("~/Downloads/client_secret*.json")))
if not cs: sys.exit("Keine client_secret-Datei gefunden.")
flow = InstalledAppFlow.from_client_secrets_file(cs[0], SCOPES)
creds = flow.run_local_server(port=0, open_browser=True, prompt="consent", access_type="offline")
tok = {"token": creds.token, "refresh_token": creds.refresh_token, "token_uri": creds.token_uri, "client_id": creds.client_id, "client_secret": creds.client_secret, "scopes": list(creds.scopes)}
p = "/tmp/google_token.json"; open(p, "w").write(json.dumps(tok)); os.chmod(p, 0o600)
subprocess.run(["ssh", "jarvis@jarvis.local", "mkdir -p /var/lib/jarvis/secrets && chmod 700 /var/lib/jarvis/secrets"], check=True)
subprocess.run(["scp", "-q", p, "jarvis@jarvis.local:/var/lib/jarvis/secrets/google_token.json"], check=True)
subprocess.run(["ssh", "jarvis@jarvis.local", "chmod 600 /var/lib/jarvis/secrets/google_token.json"], check=True)
os.remove(p); print("Token gespeichert (nur auf dem Jarvis-Server).")
