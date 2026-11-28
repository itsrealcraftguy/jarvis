# Jarvis

Ein selbst gehosteter, deutschsprachiger Sprachassistent im Stil eines Butlers: Er sagt „Boss“ und antwortet kurz und ehrlich.
Das Gehirn läuft auf einem kleinen Heimserver (VM). Clients sind der PC, Telegram, WhatsApp, das normale Telefon (SIP über eine FRITZ!Box) und ein Echo Show mit eigenem Launcher.
Als Sprachmodell dient die Claude-CLI mit Abo-Login, ein API-Key ist nicht nötig. Einfache Dinge erledigt ein lokaler Intent-Router ohne Cloud.

*English: a self-hosted German voice assistant with a central brain on a home server and clients for PC, Telegram, WhatsApp, phone calls (SIP) and an Android smart display. Local intent routing first, Claude CLI for everything else.*

## Funktionen

- **Wakeword „Hey Jarvis“** in zwei Stufen:
  - Stufe A: openWakeWord.
  - Stufe B: faster-whisper mit Wortwahrscheinlichkeit.
  - Optional eine Sprecherprüfung (ECAPA).
- **Telefon:**
  - Man kann Jarvis anrufen, und er ruft bei wichtigen Ereignissen selbst an. Er läuft dafür als IP-Telefon (pjsua2) an der FRITZ!Box.
  - Während er nachschaut, sagt er an, was er tut, zum Beispiel „ich schaue kurz in deinen Kalender“.
  - Ein Bestätigungsmodus nimmt Code-Anrufe an, drückt die angesagte Taste und meldet den Code.
- **WhatsApp** (Baileys, verknüpftes Gerät):
  - Jarvis schreibt in deinem Namen, aber nur nach deinem „Ja“.
  - Er verschickt Sprachnachrichten mit kurzer Ansage und gratuliert zum Geburtstag.
  - Optional bekommt er ein eigenes Konto, auf dem nur der Besitzer mit ihm chattet.
- **Kalender, Mail, Schule:**
  - Google Kalender und Gmail, auch Termine eintragen per Sprache oder Chat.
  - EduPage: Stundenplan, Vertretung, Proben, Hausaufgaben.
  - Morgenbriefing und Wochenrückblick.
- **Claude-Werkzeuge:** Ein lokaler MCP-Server gibt Claude Zugriff auf Kalender, Schule und Mail. Senden und Löschen gehen nur über eine Bestätigung.
- **Gehirn-Seite** (`/brain`): ein 3D-Gehirn mit anklickbaren Polen und Live-Lichtströmen, die zeigen, was gerade wohin fließt.
- **Proaktiv:** Rückfragen mit „Ja“, eine Nachtschicht für Recherchen und ein Reisemodus.
- **Zweites Gehirn:** eine Markdown-Wissensbasis mit Volltextsuche, die aus Gesprächen lernt. Sensibles wird herausgefiltert.
- **PC-Steuerung (Wayland/KDE):** Programme, Fenster, Desktops, Diktat, Gestensteuerung und Voice-Coding.
- **Smart Home:** Lampen über Homematic (CCU), ein Wächter für den Minecraft-Server, Timer, Wecker und Notizen.
- **Betrieb:** systemd-Dienste, Watchdog, Backup/Restore und ein HUD.

## Architektur

```
PC / Echo / Telegram / WhatsApp / Telefon (SIP)
                 │
        jarvis-core (FastAPI, Intent-Router, Planer, /brain, /hud)
        ├── voice/         STT, TTS, Wake-Prüfung, Phrasenbank
        ├── brain/         Claude-Bridge (vorgewärmte Prozesse), Systemprompt, Wissensbasis, MCP-Server
        ├── integrations/  Google, EduPage, Homematic, Minecraft, WhatsApp, Musik
        ├── phone/         SIP-Agent (pjsua2)
        └── telegram/      Bot
whatsapp/                  Node-Dienst (Baileys) für Besitzer-Konto und Jarvis-Konto
```

Verzeichnisse:
- `jarvis/`: der Server
- `clients/pc`: die PC-Dienste
- `clients/echo`: die Android-App
- `whatsapp/`: der WhatsApp-Dienst
- `deploy/`: systemd-Units und Beispielkonfiguration
- `tests/` und `tools/`

## Installation (Kurzfassung)

1. **Server einrichten:** Debian-VM mit Python 3.13. Lege mit `python3 -m venv .venv` eine Umgebung an und installiere die Pakete (FastAPI, uvicorn, faster-whisper, openwakeword, edge-tts, python-telegram-bot, google-api-python-client, edupage-api, apscheduler, pjsua2 u. a.).
2. **Geheimnisse:** Lege sie in `/etc/jarvis/.env` ab, niemals ins Repo. Als Vorlage dient `deploy/env.example`.
3. **Lampen:** Trage sie in `/etc/jarvis/lights.json` ein. Als Vorlage dient `deploy/lights.example.json`.
4. **WhatsApp-Dienst:** In `whatsapp/` den Befehl `npm install` ausführen. Danach koppelst du per Sprache oder Chat mit „WhatsApp koppeln“.
5. **Dienste starten:** Kopiere die Units aus `deploy/` nach `/etc/systemd/system/` und aktiviere sie.
6. **3D-Gehirn:** Das Gehirnmodell gehört nicht zum Repo. `tools/gifti2bin.py` erzeugt `jarvis/hud/lib/brain.bin` aus dem fsaverage5-Datensatz, der im nilearn-Paket liegt. Beachte dabei die FreeSurfer-Lizenz.
7. **PC-Client:** Richte `clients/pc` als `systemd --user`-Dienste ein.

Der Code stammt aus einem laufenden Privatsystem. Pfade, Hostnamen (`jarvis.local`, `fritz.box`, `homematic.local`) und Beispielwerte musst du anpassen.

## Hinweise

- **Zugangsdaten:** Sie gehören nicht ins Repo. Tokens gehören in Umgebungsvariablen, niemals in URLs oder Logs. Bestätigungscodes aus Mails werden maskiert.
- **Stimmen:** Die Google-Translate-Stimme nutzt einen inoffiziellen Endpunkt, die Nutzung geschieht auf eigene Verantwortung. Die Charon-Stimme kommt über die Gemini-API und hat ein Tageskontingent.
- **WhatsApp:** Baileys ist ein inoffizieller Client. Halte dich an die WhatsApp-Bedingungen und verschicke keine Massen- oder Werbenachrichten.
- **Lizenzen:** Prüfe die Lizenzen der verwendeten Modelle und Bibliotheken selbst, insbesondere das Wakeword-Modell `hey_jarvis` von openWakeWord, PJSIP und die FreeSurfer-Daten.
- **Keine Verbindung:** Dieses Projekt ist nicht mit Marvel, Amazon, Google, Meta, Anthropic oder AVM verbunden.

## Lizenz

MIT, siehe [LICENSE](LICENSE).
