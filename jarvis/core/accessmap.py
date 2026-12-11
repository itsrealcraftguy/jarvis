"""Zugangs-Uebersicht (Berechtigungsmanager pro Geraet/Weg): wer kann Jarvis gerade wie erreichen und was darf er.
Nur lesend und nur echte Zustaende. Zeigt keine Schluessel, Nummern oder Tokens."""
import os, time

from jarvis.core import state


def _ago(ts: float) -> str:
    if not ts: return "nie"
    d = time.time() - ts
    return "gerade eben" if d < 90 else f"vor {int(d // 60)} Min" if d < 5400 else f"vor {int(d // 3600)} Std" if d < 172800 else f"vor {int(d // 86400)} Tagen"


def collect(clients: dict | None = None) -> list[dict]:
    clients = clients or {}
    out = []
    def add(way, role, rights, active, detail, revoke=""):
        out.append({"way": way, "role": role, "rights": rights, "active": bool(active), "detail": detail, "revoke": revoke})
    add("Jarvis-App (Handy) + Kontrollzentrum", "Chef", "alles", True, "Dash-Schlüssel, nur mit angepinntem Zertifikat (HTTPS)")
    ws = float(state.get("watch_seen") or 0)
    add("Galaxy Watch", "Chef", "Sprechen, PC an/aus/sperren (mit Ja), Status, Meldungen", time.time() - ws < 180, f"zuletzt {_ago(ws)}")
    S = [s for s in (state.get("web_sessions") or {}).values() if time.time() < float(s.get("until", 0))]
    c = state.get("web_code") or {}
    code = bool(c) and time.time() < float(c.get("until", 0))
    add("Web-Zugang (fremde Computer)", "Chef, eingeschränkt", "Chat, Bilder, Befehle suchen – kein Gedächtnis-Bearbeiten, keine Mission-Control-Aktionen",
        bool(S) or code, f"{len(S)} Sitzung(en) aktiv" + (", Einmal-Code offen" if code else ""), "„Web-Sitzungen beenden“")
    try:
        from jarvis.core import webtunnel
        tun = webtunnel.running()
    except Exception:
        tun = ""
    add("Tunnel von unterwegs", "–", "leitet nur zum Web-Zugang weiter", bool(tun), "offen" if tun else "zu (öffnet nur bei Bedarf)")
    allow = [x for x in os.environ.get("OWNER_MOBILE", "").split(",") if x.strip()]
    add("Telefon: Ihre Nummer(n)", "Chef", "volles Gespräch, Befehle", True, f"{len(allow)} Nummer(n) freigegeben")
    passes = {k: v for k, v in (state.get("guard_pass") or {}).items() if time.time() < float(v)}
    add("Telefon: einmal freigegebene Anrufer", "Gast", "genau eine Frage, nichts Privates", bool(passes), f"{len(passes)} Freigabe(n) offen")
    add("Telefon: fremde Nummern", "fremd", "nur Absage" + (" + Anrufbeantworter (Text an Sie)" if state.get("voicemail_on", True) is not False else ""), True,
        f"{len(state.get('call_block') or {})} Nummer(n) gesperrt", "„sperr die Nummer“")
    add("WhatsApp / Telegram (Ihr Chat)", "Chef", "alles", True, "nur Ihr eigener Chat wird als Chef erkannt")
    add("PC-Agent", "Gerät", "führt PC-Aktionen aus, die Jarvis schickt (Öffnen, Sperren, Ausschalten nur nach Ja)", bool(clients.get("pc")),
        "verbunden" if clients.get("pc") else "nicht verbunden")
    add("Echo Show", "Gerät", "Sprechen, Musik", bool(clients.get("echo")), "verbunden" if clients.get("echo") else "nicht verbunden")
    try:
        from jarvis.agents import permissions as P
        on = [x["agent"] for x in P.table() if x["on"]]
        add("Agenten", "intern", "nur lesen + denken (je Agent fest), nie senden/löschen/steuern", True, f"{len(on)} von {len(P.AGENT_CAPS)} an", "„X-Agent aus“")
    except Exception:
        pass
    add("Stimmerkennung (Gastmodus)", "–", "fremde Stimmen bekommen nichts Privates", bool(state.get("guest_mode", False)),
        "Gastmodus an" if state.get("guest_mode", False) else "Gastmodus aus")
    return out


def text(clients: dict | None = None) -> str:
    rows = collect(clients)
    act = [r for r in rows if r["active"]]
    lines = [f"{'🟢' if r['active'] else '⚪'} {r['way']} – {r['role']}: {r['detail']}" + (f" (ändern mit {r['revoke']})" if r["revoke"] and r["active"] else "") for r in rows]
    return f"Zugänge zu mir, Chef ({len(act)} gerade aktiv):\n" + "\n".join(lines)
