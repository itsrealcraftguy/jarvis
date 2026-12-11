"""Weitere Mail-Konten per IMAP (GMX, Web.de, Outlook, T-Online, iCloud, ...), NUR LESEN: ungelesene Mails
(Absender, Betreff, Datum) fuer Mail-Waechter, Mail-Agent und "neue Mails". Kein Senden, Loeschen, Verschieben,
kein Als-gelesen-Markieren (BODY.PEEK, readonly). Zugangsdaten traegt der Chef selbst ein:
    sudo -u jarvis /opt/jarvis/.venv/bin/python -m jarvis.integrations.imapmail add
(Passwort-Eingabe verdeckt). Gespeichert in DATA/imap.json mit Rechten 600, nie im Chat oder im Repo."""
import email, email.header, email.utils, getpass, imaplib, json, os, sys

from jarvis.core.config import DATA

F = DATA / "imap.json"
HOSTS = {"gmx.de": "imap.gmx.net", "gmx.net": "imap.gmx.net", "gmx.at": "imap.gmx.net", "web.de": "imap.web.de",
         "outlook.com": "outlook.office365.com", "outlook.de": "outlook.office365.com", "hotmail.com": "outlook.office365.com",
         "hotmail.de": "outlook.office365.com", "live.de": "outlook.office365.com", "live.com": "outlook.office365.com",
         "t-online.de": "secureimap.t-online.de", "icloud.com": "imap.mail.me.com", "me.com": "imap.mail.me.com",
         "yahoo.com": "imap.mail.yahoo.com", "yahoo.de": "imap.mail.yahoo.com", "freenet.de": "mx.freenet.de",
         "posteo.de": "posteo.de", "mailbox.org": "imap.mailbox.org"}


def accounts() -> list[dict]:
    try: return json.loads(F.read_text())
    except (OSError, ValueError): return []


def _save(acc: list[dict]):
    F.parent.mkdir(parents=True, exist_ok=True)
    tmp = F.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f: json.dump(acc, f)
    os.replace(tmp, F); os.chmod(F, 0o600)


def host_for(addr: str) -> str | None:
    return HOSTS.get(addr.rsplit("@", 1)[-1].lower())


def _dec(v) -> str:
    try: return str(email.header.make_header(email.header.decode_header(v or "")))
    except Exception: return str(v or "")


def unread(acc: dict, limit: int = 15, timeout: int = 15) -> list[dict]:
    """Ungelesene Mails im Posteingang: [{account, from, subject, date}] (nur Kopfzeilen, nichts wird veraendert)."""
    M = imaplib.IMAP4_SSL(acc["host"], int(acc.get("port", 993)), timeout=timeout)
    try:
        M.login(acc["user"], acc["password"])
        M.select("INBOX", readonly=True)
        typ, data = M.search(None, "UNSEEN")
        ids = (data[0].split() if typ == "OK" and data and data[0] else [])[-limit:]
        out = []
        for i in reversed(ids):
            typ, msg = M.fetch(i, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            if typ != "OK" or not msg or not isinstance(msg[0], tuple): continue
            h = email.message_from_bytes(msg[0][1])
            name, addr = email.utils.parseaddr(_dec(h.get("From")))
            out.append({"account": acc["label"], "from": name or addr, "subject": _dec(h.get("Subject"))[:160], "date": h.get("Date", "")[:40]})
        return out
    finally:
        try: M.logout()
        except Exception: pass


def all_unread(limit: int = 15) -> list[dict]:
    out = []
    for a in accounts():
        try: out += unread(a, limit)
        except Exception as e: out.append({"account": a["label"], "error": type(e).__name__})
    return out


def _cli():
    if len(sys.argv) < 2 or sys.argv[1] not in ("add", "list", "remove", "test"):
        print("Nutzung: python -m jarvis.integrations.imapmail add|list|remove|test"); return 2
    acc = accounts()
    if sys.argv[1] == "list":
        for a in acc: print(f"- {a['label']} ({a['user']} @ {a['host']})")
        return 0 if acc else print("keine Konten") or 0
    if sys.argv[1] == "remove":
        user = input("Welche Adresse entfernen? ").strip().lower()
        _save([a for a in acc if a["user"].lower() != user]); print("entfernt (falls vorhanden)"); return 0
    if sys.argv[1] == "test":
        for a in acc:
            try: print(f"{a['label']}: {len(unread(a, 50))} ungelesen – ok")
            except Exception as e: print(f"{a['label']}: Fehler {type(e).__name__}: {str(e)[:120]}")
        return 0
    user = input("E-Mail-Adresse: ").strip()
    host = input(f"IMAP-Server [{host_for(user) or 'z. B. imap.gmx.net'}]: ").strip() or host_for(user)
    if not host: print("Server unbekannt – bitte angeben."); return 1
    label = input(f"Name für Jarvis [{user.split('@')[-1].split('.')[0].upper()}]: ").strip() or user.split("@")[-1].split(".")[0].upper()
    pw = getpass.getpass("Passwort (bzw. App-Passwort, Eingabe unsichtbar): ")
    a = {"label": label, "user": user, "host": host, "port": 993, "password": pw}
    try: n = len(unread(a, 50)); print(f"Verbindung ok, {n} ungelesene Mails.")
    except Exception as e: print(f"Anmeldung fehlgeschlagen ({type(e).__name__}): {str(e)[:150]}\nNicht gespeichert. Bei GMX/Web.de vorher IMAP im Postfach erlauben; bei Outlook/iCloud/Yahoo ein App-Passwort nutzen."); return 1
    _save([x for x in acc if x["user"].lower() != user.lower()] + [a]); print(f"Gespeichert als „{label}“ (nur lesen)."); return 0


if __name__ == "__main__":
    sys.exit(_cli())
