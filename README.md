# Jarvis

*von [itsrealcraftguy](https://github.com/itsrealcraftguy) · Apache 2.0 · Nutzung erlaubt mit Namensnennung*

Ein selbst gehosteter, deutschsprachiger Sprachassistent im Stil eines Butlers: Er sagt „Boss“ und antwortet kurz und ehrlich.
Das Gehirn läuft auf einem kleinen Heimserver (VM). Clients sind der PC, Telegram, WhatsApp, das normale Telefon (SIP über eine FRITZ!Box) und ein Echo Show mit eigenem Launcher.
Für KI-Antworten nutzt Jarvis Codex mit einer ChatGPT-Anmeldung. Der Standard ist `gpt-6.1-sol`. Mit `JARVIS_CODEX_MODEL` lässt sich das Modell auf dem Server überschreiben. Einfache Dinge erledigt ein lokaler Intent-Router ohne Cloud.

*English: a self-hosted German voice assistant with a central brain on a home server and clients for PC, Telegram, WhatsApp, phone calls (SIP) and an Android smart display. Local intent routing first, Codex with ChatGPT sign-in for AI replies.*

## Funktionen

- **Wakeword „Hey Jarvis“** in zwei Stufen:
  - Stufe A: openWakeWord.
  - Stufe B: faster-whisper mit Wortwahrscheinlichkeit.
  - Optional eine Sprecherprüfung (ECAPA).
- **Telefon:**
  - Man kann Jarvis anrufen, und er ruft bei wichtigen Ereignissen selbst an. Er läuft dafür als IP-Telefon (pjsua2) an der FRITZ!Box.
  - Während er nachschaut, sagt er an, was er tut, zum Beispiel „ich schaue kurz in deinen Kalender“.
  - Ein Bestätigungsmodus nimmt Code-Anrufe an, drückt die angesagte Taste und meldet den Code.
  - Jarvis kann freigegebenen Kontakten eine kurze Nachricht am Telefon vorlesen. Für Betriebe zeigt er zuerst einen Anrufvorschlag. Während des Gesprächs kann er per WhatsApp oder Telegram nachfragen und spricht nach deiner Antwort weiter.
- **WhatsApp** (Baileys, verknüpftes Gerät):
  - Jarvis schreibt in deinem Namen, aber nur nach deinem „Ja“.
  - Er verschickt Sprachnachrichten mit kurzer Ansage und gratuliert zum Geburtstag.
  - Optional bekommt er ein eigenes Konto, auf dem nur der Besitzer mit ihm chattet.
- **Kalender, Mail, Schule:**
  - Google Kalender und Gmail, auch Termine eintragen per Sprache oder Chat.
  - EduPage: aktuelle Schuländerungen und neue Hausaufgaben, tagsüber alle fünf Minuten geprüft.
  - Morgenbriefing und Wochenrückblick.
- **KI-Werkzeuge:** Ein lokaler MCP-Server gibt Codex Zugriff auf Kalender, Schule und Mail. Senden und Löschen gehen nur über eine Bestätigung.
- **Gehirn-Seite** (`/brain`): ein 3D-Gehirn mit anklickbaren Polen und Live-Lichtströmen, die zeigen, was gerade wohin fließt.
- **Proaktiv:** Rückfragen mit „Ja“, eine Nachtschicht für Recherchen und ein Reisemodus.
- **Zweites Gehirn:** eine Markdown-Wissensbasis mit Volltextsuche, die aus Gesprächen lernt. Sensibles wird herausgefiltert.
- **PC-Steuerung (Wayland/KDE):** Programme, Fenster, Desktops, Diktat, Gestensteuerung und Voice-Coding.
- **Alltag:** Fokusmodus mit Zusammenfassung, Projekteingang für Notizen und Bilder und schnelle lokale Musikbefehle. Sprachbefehle lassen sich vor dem Senden prüfen.
- **Smart Home:** Lampen über Homematic (CCU), ein Wächter für den Minecraft-Server, Timer, Wecker und Notizen.
- **Betrieb:** systemd-Dienste, Watchdog, Backup/Restore und ein HUD.

## Architektur

```
PC / Echo / Telegram / WhatsApp / Telefon (SIP)
                 │
        jarvis-core (FastAPI, Intent-Router, Planer, /brain, /hud)
        ├── voice/         STT, TTS, Wake-Prüfung, Phrasenbank
        ├── brain/         Codex App Server, Systemprompt, Wissensbasis, MCP-Server
        ├── integrations/  Google, EduPage, Homematic, Minecraft, WhatsApp, Musik
        ├── phone/         SIP-Agent (pjsua2)
        └── telegram/      Bot
whatsapp/                  Node-Dienst (Baileys) für Besitzer-Konto und Jarvis-Konto
```

Verzeichnisse:
- `jarvis/`: der Server
- `clients/pc`: die PC-Dienste mit Codex für Voice-Coding
- `clients/desktop`: [Desktop-Protokoll und Referenzclient](clients/desktop/README.md)
- `clients/echo`: die Android-App
- `whatsapp/`: der WhatsApp-Dienst
- `deploy/`: systemd-Units und Beispielkonfiguration
- `tests/` und `tools/`

## Installation

### Linux-Server, Raspberry Pi, Proxmox (empfohlen)

Ein Befehl, danach führt dich der Installer durch alles:

```bash
curl -fsSL https://raw.githubusercontent.com/itsrealcraftguy/jarvis/main/install.sh | bash
```

Der Installer fragt zuerst, **wo Jarvis laufen soll**:

| Auswahl | Wann | Was passiert |
|---|---|---|
| **Server** | Du hast ein Gerät, das rund um die Uhr läuft (Mini-PC, Raspberry Pi 5, VM, LXC) | Jarvis wird direkt dort installiert. **Empfohlen.** |
| **Proxmox** | Der Befehl läuft auf einem Proxmox-Host | Er legt einen eigenen Debian-Container an und installiert Jarvis darin |
| **Kein Server** | Du hast nur deinen PC | Jarvis läuft auf dem PC. **Achtung:** Ist der PC aus, kann Jarvis nicht reden. Handy-App, WhatsApp, Telefon und Erinnerungen gehen dann nicht. |

Danach wählst du die Funktionen aus (Telegram, WhatsApp, Telefon über FRITZ!Box, Google, EduPage, Homematic, ElevenLabs) und gibst die nötigen Zugangsdaten ein. Sie landen nur auf deinem Gerät in `/etc/jarvis/.env` (nur für Jarvis lesbar).

Voraussetzungen: Debian 12/13, Ubuntu 22.04+ oder Raspberry Pi OS (64 bit), mindestens 3 GB RAM (4 GB+ empfohlen). Der Installer richtet Codex ein. Melde den Server mit einem ChatGPT-Konto an, das Zugriff auf Codex hat:

```bash
sudo -u jarvis -i env CODEX_HOME=/home/jarvis/.config/jarvis/codex \
  /home/jarvis/.local/bin/codex login --device-auth -c 'cli_auth_credentials_store="file"'
sudo systemctl restart jarvis-core
```

Ohne Rückfragen (zum Beispiel für Skripte): `curl -fsSL …/install.sh | JARVIS_MODE=server JARVIS_YES=1 bash`. Zum **Aktualisieren** den Befehl einfach noch mal ausführen, deine Einstellungen bleiben erhalten.

### Windows

PowerShell **als Administrator** öffnen:

```powershell
irm https://raw.githubusercontent.com/itsrealcraftguy/jarvis/main/install.ps1 | iex
```

Jarvis braucht Linux. Unter Windows richtet das Skript **WSL2 mit Debian** ein, macht Jarvis im Heimnetz erreichbar (Ports 8080/8443, nur privates Netz) und startet ihn beim Anmelden automatisch. Auch hier gilt: Ist der PC aus, ist Jarvis weg. Hast du einen Server, führ dort den Linux-Befehl aus.

### Nach der Installation

- **Kontrollzentrum:** `http://<IP>:8080/control?k=<DASH_KEY>`. Der Installer zeigt dir den fertigen Link.
- **Handy-App / Assistent:** `https://<IP>:8443/app?k=<DASH_KEY>`. Die Android-App liegt in `clients/android`.
- **WhatsApp koppeln:** Schreib Jarvis „WhatsApp koppeln“ oder nutze das Kontrollzentrum.
- **Telefon:** Lege in der FRITZ!Box ein IP-Telefon an und trag Benutzer und Passwort beim Installer ein. Der Installer baut dafür pjsua2 (10–15 Minuten).
  - Für Ansagen an Kontakte trägst du nach Bestätigung der deutschen Handy-Flatrate `JARVIS_MOBILE_FLAT_CONFIRMED=1` und die freigegebenen Kontakte in `JARVIS_CALL_CONTACTS` ein.
  - Für Betriebsanrufe hinterlegst du in `JARVIS_BUSINESS_LANDLINE_COUNTRIES` die Länder, deren normale Festnetznummern im Tarif der ausgehenden FRITZ!Box-Leitung enthalten sind. Derzeit werden `de` und `it` unterstützt. Jarvis fragt vor dem Anruf und vor einer verbindlichen Reservierung jeweils nach deiner Freigabe.
  - Diese Einstellungen gehören in `/etc/jarvis/.env`. Starte nach Änderungen `jarvis-core` und `jarvis-phone` neu.
- **Lampen:** Trag sie in `/etc/jarvis/lights.json` ein. Als Vorlage dient `deploy/lights.example.json`.
- **3D-Gehirn (optional):** `tools/gifti2bin.py` erzeugt `jarvis/hud/lib/brain.bin` aus dem fsaverage5-Datensatz (nilearn). Beachte dabei die FreeSurfer-Lizenz.
- **PC-Client (Linux/KDE):** Sprechtaste, PC-Steuerung und Überwachung in `clients/pc`, als `systemd --user`-Dienste.

Log: `sudo journalctl -u jarvis-core -f` · Einstellungen: `/etc/jarvis/.env` und `/etc/jarvis/config.yaml`

Der Code stammt aus einem laufenden Privatsystem. Pfade, Hostnamen (`fritz.box`, `homematic.local`) und Beispielwerte musst du gegebenenfalls anpassen.

## Hinweise

- **Zugangsdaten:** Sie gehören nicht ins Repo. Tokens gehören in Umgebungsvariablen, niemals in URLs oder Logs. Bestätigungscodes aus Mails werden maskiert.
- **Stimmen:** Die Google-Translate-Stimme nutzt einen inoffiziellen Endpunkt, die Nutzung geschieht auf eigene Verantwortung. Die Charon-Stimme kommt über die Gemini-API und hat ein Tageskontingent.
- **WhatsApp:** Baileys ist ein inoffizieller Client. Halte dich an die WhatsApp-Bedingungen und verschicke keine Massen- oder Werbenachrichten.
- **Lizenzen:** Prüfe die Lizenzen der verwendeten Modelle und Bibliotheken selbst, insbesondere das Wakeword-Modell `hey_jarvis` von openWakeWord, PJSIP und die FreeSurfer-Daten.
- **Keine Verbindung:** Dieses Projekt ist nicht mit Marvel, Amazon, Google, Meta, OpenAI oder AVM verbunden.

## Lizenz

[Apache License 2.0](LICENSE). Du darfst Jarvis frei nutzen, verändern und weitergeben, auch kommerziell. Bedingung: Nenne den Ursprung. Liefere dazu die Datei [NOTICE](NOTICE) mit und schreib sichtbar dazu, zum Beispiel in deine README oder in die App:

> Basiert auf „Jarvis“ von [itsrealcraftguy](https://github.com/itsrealcraftguy/jarvis)

© 2026 itsrealcraftguy
