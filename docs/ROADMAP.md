# Jarvis 2.0 – Roadmap und Status

Stand: 10.12.2026. Diese Datei ist die **Übergabe-Datei** zwischen Claude Code und Codex.
Wer weiterarbeitet: zuerst „Aktueller Arbeitsstand“ (unten) lesen, dann die nächste offene Stufe nehmen.

**Status-Werte:** ✅ getestet · 🟢 vorhanden · 🟡 teilweise · 🔵 in Entwicklung · ⚪ fehlt · ⛔ blockiert (Grund steht dabei)

„getestet“ heißt: in dieser Runde mit echtem Aufruf oder Unit-Test geprüft. „vorhanden“ heißt: Code existiert und lief früher, in dieser Runde aber nicht erneut geprüft.

## Ausgangslage (geprüft am 10.12.2026)

| Was | Befund |
|---|---|
| Laufende Installation | Jarvis-VM, `/opt/jarvis`, Dienste core/phone/whatsapp/wabot/telegram aktiv |
| Codex-Arbeit (5.–10.12.) | lag **uncommittet** auf der VM (63 Dateien), jetzt gesichert als Commit `a50e1eb` |
| GitHub | 2 Codex-Commits (5. und 7.12.); VM ist neuer (z. B. `transcript.py`, `callbacks.py`); `clients/desktop` lag nur auf GitHub, ist jetzt auch auf der VM |
| KI-Backend | Codex hat von Claude CLI auf **ChatGPT über den Codex App Server** umgestellt (`jarvis/brain/codex_bridge.py`); Notbetrieb: Qwen3-8B auf PC-GPU → Qwen2.5-3B auf der VM (Gemini hat Codex bewusst aus dem Notbetrieb genommen; Test `test_unreachable_chatgpt_uses_local_without_gemini`) |
| Tests | vorher 98/101 ok; jetzt 100/100 ok. Codex hatte in `~/Projekte/Jarvis/server` (PC) zwei neuere Tests liegen, die übernommen wurden. Wakeword-Probe ist ein Skript, liegt jetzt in tools/ |
| Sicherung | Proxmox-Snapshot `vor_jarvis2_20261210` der Jarvis-VM + Komplett-Archiv auf der VM (`/var/tmp/vor-jarvis2.tar.zst`, 6,7 GB) |

### Server-Hardware (Proxmox-Host)
- CPU: Intel i7-12700T, 20 Threads
- RAM: 15 GB gesamt, **nur ca. 3 GB frei** (Jarvis-VM 8 GB, Discord-VM 2 GB, LXC 101)
- Speicher: LVM-thin ~290 GB frei, `local` ~33 GB frei
- Keine GPU im Server → lokale KI läuft auf der RTX 5070 im PC (oder klein auf CPU)

**Folge:** Eine Arch-Linux-Arbeits-VM mit KDE braucht realistisch 4–6 GB RAM. Ohne RAM-Aufrüstung (oder Verkleinern anderer VMs) ist Abschnitt 13 ⛔ blockiert.

## Entwicklungsreihenfolge (an Abhängigkeiten angepasst)

| Stufe | Inhalt | Hängt ab von | Status |
|---|---|---|---|
| 1 | Bestandsaufnahme, Sicherung, Testfehler, Stabilität | – | ✅ |
| 2 | Gedächtnis (Suchen/Bearbeiten/Zeitleiste), Aufgaben, Berechtigungen, ehrliche Erfolgsmeldungen | 1 | 🔵 |
| 3 | OmniRoute + Dual-Core (Cloud/Lokal) | 1 | 🔵 Backend fertig; Anbieter-Login durch Chef offen; Animation offen |
| 4 | Persönlichkeit „Chef“/Sie, Telefon, Mail Center, Benachrichtigungen | 2 | 🟡 |
| 5 | Coding Supervisor (Codex-Rückfragen, Limits) | 2 | 🟡 |
| 6 | Multi-Agenten + Mission Control | 2, 3, 5 | ✅ |
| 7 | 3D-Gehirn, Liquid Glass, HUD-Systeme | 2, 6 (echte Daten) | 🟡 |
| 8 | Computer Use, Vision | 3 | 🟡 |
| 9 | Web Access, Geräte, Watch-App, Health | 2 | 🟡 |
| 10 | Arbeits-VM (Arch) | RAM | ⛔ RAM |
| 11 | eigenes Betriebssystem-Adapter, weitere Module | 9 | 🟡 |

## Status je Bereich

### 2. Core und Intelligenz
| Funktion | Status | Notiz |
|---|---|---|
| Schnelle lokale Befehle ohne KI | 🟢 | `router.py`, viele Intents; Messung fehlt |
| Langzeitgedächtnis über Neustarts | 🟡 | `knowledge.py` (Markdown + SQLite-FTS5), `state.json` mit Backups |
| Erinnerungen suchen/bearbeiten/löschen | ✅ | „korrigiere <Stichwort>: <neu>“, „vergiss das mit <Stichwort>“ (einzelner Eintrag), „vergiss alles über <Thema>“; `knowledge.update_fact/forget_fact`, Tests `test_memory.py` |
| Gedächtnis-Zeitleiste | ✅ | „Gedächtnis-Zeitleiste“ / „was hast du dir zuletzt gemerkt“, echte Zeitpunkte aus der git-Historie der Wissensbasis |
| Widersprüche erkennen | ✅ | beim Merken: ≥60 % gleiche Wörter im selben Bereich, aber andere Angabe → alter Eintrag wird ersetzt und genannt (bleibt in git) |
| Ungenaue Befehle verstehen | 🟡 | Tippfehler-Korrektur, unscharfe Terminsuche |
| Langzeitaufträge / Hintergrund | 🟢 | `tasks.py`: Warteschlange, max. 2 parallel, Fortsetzen nach Neustart |
| Nie „erledigt“ ohne Erfolg | 🟢 | Systemprompt-Regel; PC-Programme öffnen prüft echt; **neu:** `core/honesty.py` – behauptet eine ChatGPT-Antwort „Ich habe … eingetragen/gesendet/geöffnet/geschaltet/gelöscht“ ohne passenden Werkzeugaufruf in diesem Zug (`codex_bridge.TOOLS`), hängt Jarvis einen ehrlichen Hinweis an + Log-Warnung. Tests `test_honesty.py` |
| Spezialisierte Agenten | 🟢 | `jarvis/agents/`: Recherche, Gedächtnis, Mail, Kalender, System, Coding – siehe Stufe 11–12 |

### 3. OmniRoute und Dual-Core
| Funktion | Status | Notiz |
|---|---|---|
| ChatGPT als Hauptmodell | 🟢 | über Codex App Server mit ChatGPT-Login |
| OmniRoute-Gateway | ✅ | v3.8.54 (älteste ≥2 Wochen), Dienst `jarvis-omniroute` (Vorlage `deploy/jarvis-omniroute.service`), Node 24.23 nur dafür in `~/.local/node24`, nur 127.0.0.1:20128, API-Schlüssel Pflicht, MemoryMax 1,5 GB, Wächter überwacht ihn. Geheimnisse in `~/.config/jarvis/omniroute.env` (600). Jarvis-Schlüssel: Chef schickt „OmniRoute-Schlüssel: …“ → `secrets/omniroute_key` (wird vorher gegen /v1/models geprüft) |
| Fallbacks | ✅ | Cloud-Modus: ChatGPT → OmniRoute `auto` (zentral in `codex_bridge.ask_stream/ask_guest`, ohne Werkzeuge) → Qwen3-8B (PC) → Qwen2.5-3B (VM). Tests `test_dualcore.py` |
| Lokaler Modus, strikt ohne Cloud | 🟡 | ✅ „wechsel auf lokal/cloud“, „welcher Modus“ (`state.brain_mode`); KI: ChatGPT wirft sofort `local_mode`, OmniRoute gesperrt. ✅ Stimme: ElevenLabs/Gemini/Google/Edge gesperrt, stattdessen Piper (Dienst `jarvis-piper`, 127.0.0.1:5005, eigene venv wegen GPL-3.0, Stimme thorsten-high, erster Ton 0,79 s). Offen: Datenquellen (Google-Kalender/Gmail, Wetter) bleiben aktiv – bewusst, das sind Datenquellen, keine KI; Modellwahl durch den Chef |
| Umschaltanimation, grünes Terminal | ✅ | `jarvis/hud/lib/modeswitch.js` in App, HUD, Gehirn, Kontrollzentrum: Glas verschwimmt, grünes Terminal mit ECHTEN Schritten vom Server (`app.core_switch` → /ws/brain `core_switch`), Zeichenregen, WebAudio-Ton, Gehirn/Orb per Farbdrehung blau→grün, Spruch. Im Browser geprüft (10.12.) |
| Anzeige Modell/VRAM/Tokens pro s | ✅ | Modell + VRAM + Temperatur beim Umschalten; **dauerhaft:** `brain/metrics.py` misst jede Antwort (ChatGPT: Zeit bis 1. Satz + gesamt, Tokens aus Textlänge geschätzt „≈“; OmniRoute: Usage; PC-GPU + VM: echte llama.cpp-Werte `timings`). Live-Anzeige unten rechts auf allen HUD-Seiten (`modeswitch.js`, Ereignis `brain_metric`, nicht im Präsentationsmodus), `/api/brain/metrics`, `/health.brain_last`, Sprache: „Wie schnell denkst du?“. Live geprüft: PC-GPU 82–86 tok/s |

### 4. Neuronales 3D-Gehirn
| Funktion | Status | Notiz |
|---|---|---|
| 3D-Gehirn, drehbar, Knoten anklickbar/suchbar | 🟢 | `/brain` (three.js), echte Daten aus `brain_graph.py` |
| Echte Werkzeugaufrufe live | ✅ | `flows.py`; **neu:** jeder echte ChatGPT-Werkzeugaufruf (MCP + Websuche) als grüner Impuls „Werkzeug: …“ zur passenden Gehirn-Region (`codex_bridge.tool_flow`), Test `test_toolflow.py`; live geprüft (2× „Mails suchen“ → Mail-Region) |
| Memory Explorer (bearbeiten) | ✅ | `/memory` (Liquid Glass, Handy + PC): suchen mit Hervorhebung, Bereiche, ändern, löschen (mit Rückfrage, Schutz vor veralteter Ansicht), neu merken, Zeitleiste 90 Tage. API `/api/memory`, `/api/memory/action` mit Dash-Schlüssel. Link im Kontrollzentrum |
| Agentenansichten | ✅ | Mission Control → „Agenten“: Plan, je Agent Status (läuft pulsiert), Teilergebnisse, Ergebnis, Abbrechen; live per `/ws/brain` „agent_step“ |

### 5. Gestensteuerung
| Funktion | Status | Notiz |
|---|---|---|
| Webcam-Gesten (Maus, Klick, Wischen) | 🟢 | `clients/pc/gestures.py`, Kamera nur bei „Gestensteuerung an“ |
| Gehirn drehen/zoomen per Hand | 🟢 | „Gehirn per Hand an/aus“ → `gestures.py` Modus `brain` (Webcam nur solange an, Bilder bleiben auf dem PC): offene Hand = drehen, Pinch + hoch/runter = zoomen, Faust 1 s = zurücksetzen; nur Bewegungswerte ~12/s an `/api/brain/gesture` → `/ws/brain` „brain_gesture“ → `brain.html` `handGesture`. Geprüft: Kamera startet/stoppt, künstliche Gesten drehen + zoomen. Echtes Hand-Gefühl: Chef testet |

### 6. Design und HUD-Systeme
| Funktion | Status | Notiz |
|---|---|---|
| Liquid-Glass-App + Panel | 🟢 | Android-App 1.5, `/app?mini=1` |
| Command Center | 🟢 | `/control` (Systeme, Chef, Heute, Listen, Aufträge, Beobachtungen, Erinnerungen, Orte, PC, Zuhause, Stimme, **Denken** (Ø Zeit/1. Satz/Tokens je KI), **Zugänge** (alle Wege, aktiv/inaktiv), Protokoll, Gedächtnis, Not-Aus) + Links zu Mission, Zeitleiste, Geräte, Gedächtnis, Gehirn, Präsentation |
| Red Alert | ✅ | Wächter (`ops/watchdog.py`) meldet kritische Probleme (Kern, Telefon, WhatsApp, Internet, Festplatte; 2× hintereinander) an `/api/redalert` → alle Oberflächen (`hud/lib/modeswitch.js`): roter pulsierender Rand, Kern rot, Glas-Banner mit Ursache, Dauer, Lösungsweg; Entwarnung automatisch. ChatGPT-Limit ist bewusst nicht kritisch |
| Interactive Timeline | ✅ | `/timeline` (`core/timeline.py`, `/api/timeline?days=`): Gespräche, Jarvis-Meldungen, Aktionen, Gedächtnis, Aufträge, Codex aus den echten Protokollen; Tage, Filter, Suche, Details. **Wichtig:** Testläufe schreiben seit 11.12. nicht mehr in echte Daten (`config.DATA` = Temp-Ordner, wenn unittest geladen ist; `JARVIS_REAL_DATA=1` hebt das auf). Ältere Test-Einträge stehen noch in Chatverlauf/Aktionsprotokoll |
| Presentation Mode | ✅ | `/present` (auch Strg+K): 8 Liquid-Glass-Folien (Geräte, Dual-Core mit als DEMO markierter Umschaltung, Gedächtnis, Telefon, Sicherheit, Live-Zahlen), Pfeiltasten/Auto/Vollbild. `/api/present` liefert nur Zahlen (Test sichert das ab) |
| Cinematic Boot | ✅ | `hud/lib/modeswitch.js` (`jarvisBoot`): einmal pro Sitzung in HUD, Kontrollzentrum und App (nicht im Schnell-Panel), echte Prüfungen aus `/health` + `/api/present` (Antwortzeit, Geräte, Denk-Kern/Limit, Red Alert, Gedächtnis), Begrüßung nach Tageszeit, Klick/Taste überspringt; `?boot=1` erzwingt |
| Device Radar | ✅ | `/radar` (Link im Kontrollzentrum): Glas-Radar mit Sweep, alle Geräte/Dienste mit echtem Status (Server, PC mit CPU/RAM/GPU/VRAM, Handy über WLAN/OwnTracks-Akku, Echo, Telefon, beide WhatsApp, ChatGPT-Limit, OmniRoute, lokale Stimme, Uhr = einzurichten), alle 10 s, `/api/devices` (Dash-Schlüssel), `core/devices.py`. Im Browser geprüft |
| Universal Command Palette | ✅ | Strg+K in allen Oberflächen (`hud/lib/modeswitch.js`): ~60 Befehle + Seiten aus `core/palette.py` (`/api/palette`), unscharfe Suche, Eingabe ergänzen („Timer …“), freier Text, Ja/Nein-Knöpfe bei Rückfragen, Ausführung über `/api/app/talk`. Test prüft: jeder Direkt-Befehl hat einen festen Router-Weg. Im Browser geprüft (Wetter) |
| Dynamic HUD, Floating Intelligence, Reactive Core, File Portal, Predictive Interface, Device Handoff, Visual Problem Solver, Live Network Map, Interactive Artifacts, Timeline, Presentation Mode | ✅ | Reactive Core teilweise (tanzender Glas-Tropfen in der App) |

### 7. Kommunikation und Persönlichkeit
| Funktion | Status | Notiz |
|---|---|---|
| Anrede „Chef“ + Sie-Form | ✅ | Systemprompt + Notfall-Modelle (Qwen PC/VM) siezen; „Boss“→„Chef“ (418 Stellen); ~150 feste Sätze von du auf Sie (Antworten, Meldungen, Telefon-Kurzantworten). Bewusst beim Du: KI-Anweisungen, Eingabe-Muster, Gäste am Telefon, Nachrichten an Freunde |
| Unterbrechen, Weiterreden ohne Wakeword | 🟡 | Gesprächsmodus in der App; PC: Sprechtaste |
| TTS-Ausfall → Ersatzstimme | 🟢 | ElevenLabs (nur wenn Kontingent fürs ganze Gespräch reicht, ≥1.500 Zeichen) → Google Chirp 3 HD (`voice/gctts.py`, Charon, gratis bis 1 Mio./Monat, Jarvis-Bremse bei 900.000, Cache, Schlüssel per WhatsApp „Google-Stimme-Schlüssel: …“) → Gemini → Google-Translate/Edge. Lokal-Modus: Piper. **Offen:** Schlüssel vom Chef (Google Cloud: Abrechnung + Text-to-Speech-API + eingeschränkter API-Key) |
| Doppelte Meldungen verhindern | 🟡 | Call Guard gebündelt, `notice_context.py` |

### 8. Autonomous Core
| Funktion | Status | Notiz |
|---|---|---|
| Proaktive Hinweise, Nachtschicht, Wochenrückblick | 🟢 | `proactive.py` |
| Termine aus WhatsApp vorschlagen | 🟢 | `msgevents.py`, nur nach Ja |
| Freigegebene Chats auf offene Pläne prüfen | 🟢 | `integrations/chatplans.py`: nur ausdrücklich freigegebene Chats („Gib den Chat mit Max für Pläne frei“, „Welche Chats sind freigegeben?“, „Chat mit Max nicht mehr prüfen“). 12:30 + 19:30 lokal per Regeln (Zeitangabe + Plan-Wort, Absagen ausgenommen), keine KI, nichts verlässt den Server; jede Nachricht einmal; Vorschlag an den Chef, nichts wird selbst eingetragen. Quelle: WhatsApp-Bridge (48 h). Tests `test_chatplans.py`; echter Lauf offen (braucht Freigabe des Chefs) |
| Reservierungen vorbereiten | 🟡 | `business_calls.py` (Betriebe anrufen, Codex) |
| Fokus erkennen (Spiel/Coding) | ✅ | `pc_agent.activity` (nur /proc, ~4 ms): Steam/Proton-Spiel = echte Datei unter steamapps/common/<Spiel>, Minecraft (Java+net.minecraft), Coding (Editor/Codex aktiv). Job alle 2 Min → Spiel läuft = Fokus automatisch (rollend 6 Min), normale Meldungen gesammelt, danach „Ihre Runde X ist vorbei. Das kam in der Zwischenzeit: …“. Dringend kommt durch: Codex-Rückfragen, kritische Wächter-Meldungen, Anrufe. Manueller Fokus bleibt unangetastet |

### 9. Telefon
| Funktion | Status | Notiz |
|---|---|---|
| Ein-/ausgehend, Call Guard, Gast-Freigabe, Aufnahme mit Zustimmung | 🟢 | `sip_agent.py` |
| Interaktive Anrufe bei Betrieben | 🟡 | Codex, 7.12.; `test_business_calls` läuft inzwischen durch (11.12.); neu: Mailbox/Ansage beim Betrieb → nichts hinterlassen, auflegen, melden. Echter Betriebsanruf noch nicht geprüft |
| Mailbox erkennen, auf Piepton warten | ✅ | `phone/mailbox.py`: nach dem Abheben erst zuhören (`Call.screen`): Stille/kurzes „Hallo?“ = Mensch; lange Ansage mit Mailbox-Sätzen (DE/EN) oder Piepton = Mailbox. Piepton-Erkennung per FFT (reiner Ton 300–3000 Hz, ≥120 ms), sonst 2,5 s Stille nach der Ansage. Anruf beim Chef: „Hier ist Jarvis. …“ aufsprechen + auflegen (auch wenn die Mailbox erst im Gespräch erkannt wird); Nachricht an Kontakt: aufsprechen; Betrieb: nichts hinterlassen, auflegen, melden. Tests `test_mailbox.py` (synthetische Töne/Sprache). Echt geprüft 11.12. 14:10 (Vodafone-Mailbox: am Text erkannt, 8 s später Piepton erkannt, dann aufgesprochen). Erster Versuch zeigte: Freizeichen (425 Hz) aus der Klingelphase lag im Puffer und galt als Piep → Puffer beim Abheben leeren, 400–450 Hz ignorieren |
| Anrufbeantworter der Jarvis-Nummer | 🟢 | `phone/voicemail.py`: Call Guard bietet fremden Anrufern nach dem Ton eine Nachricht an (max. 90 s, Ende nach 3 s Stille), lokal abgeschrieben (kein ChatGPT), **nur Text gespeichert/gemeldet, Audio verworfen**; Meldung „📼 Anrufbeantworter …“ per WhatsApp/Telegram + Uhr. Gesperrte Nummern: nie; Dauer-Anrufer (3. Anruf in 1 h): nur Absage. „Was ist auf dem Anrufbeantworter?“, „Anrufbeantworter an/aus“, „lösch den Anrufbeantworter“. Tests `test_voicemail.py`; Abfrage live geprüft. Testmodus: „Teste den Anrufbeantworter“ → nächster eigener Anruf (5 Min) einmal wie fremd. Echte Tests 11.12.: 1. Aufnahme ok, aber Hänger nach Auflegen (behoben: `wait_speech_done` bricht bei aufgelegt ab, Speichern vor dem Danke); 2. keine Sprache erkannt → Fenster 10 s + Messwerte im Protokoll (`Anrufbeantworter-Aufnahme: …`). **Nächster Testanruf offen** |
| Doppelte Anrufmeldungen | 🟡 | |

### 10. Standort und Reisen
| Funktion | Status | Notiz |
|---|---|---|
| OwnTracks-Standort, Orte, Einkaufsliste am Markt | 🟢 | |
| MVV-Verbindungen, Losgeh-Warnung | 🟢 | |
| Flugüberwachung | ✅ | `integrations/flights.py` über ADS-B (api.adsb.lol, frei, ohne Schlüssel, nur Rufzeichen wird gesendet): „Verfolge Flug LH 1234“ (bis 24 h, Job alle 3 Min nur wenn etwas verfolgt wird → 🛫 Start / 🛬 Landung per WhatsApp), „Wo ist Flug …?“ (Höhe, km/h, Richtung, Steig-/Sinkflug, Typ, Karte), „Welche Flüge verfolgst du?“, „Flug … nicht mehr verfolgen“. IATA→ICAO für ~55 Airlines; Rufzeichen direkt (DLH7YF) geht auch; Quelle antwortet manchmal nicht → 1 Wiederholung. Grenze: Airlines mit abweichendem Rufzeichen. Live geprüft |

### 11.–12. Multi-Agenten und Mission Control
| Funktion | Status | Notiz |
|---|---|---|
| Agenten (Coding, Computer, Research, …) | ✅ | `agents/specialists.py` (6 Agenten, sammeln nur mit eigenen Rechten echte Daten, KI ohne Jarvis-Werkzeuge `ask_guest`), `agents/team.py` (Teamleiter: KI-Plan als JSON, sonst Stichwort-Plan; parallel; Zusammenfassung; Meldung per WhatsApp). Notbetrieb: Agenten ohne Websuche denken auf der PC-GPU. „Agenten: …“, „Mail-Agent: …“, „Welche Agenten?“, „Was machen die Agenten?“, „X-Agent an/aus“, „Brich Agenten-Auftrag 3 ab“. Live geprüft: System-Agent (PC-GPU) und Teamlauf mit ChatGPT (11.12. 15:15: Teamleiter → Mail- + Recherche-Agent parallel, Websuche, Zusammenfassung, Meldung). Ausgabe für WhatsApp ohne Tabellen (`wa_format`). Computer-Agent (PC steuern) bewusst nicht – nur über normale Befehle mit Ja |
| Mission Control | ✅ | `/mission` (`core/mission.py`, `/api/mission`): Wartet auf Sie (Ja-Rückfragen mit Knöpfen, Codex-Fragen), Blockaden (ChatGPT-/Codex-Limit, Wächter), Aufträge (Abbrechen; Pausieren/Fortsetzen nur wartende – ehrlich), Ihr Zeitplan (Timer/Wecker/Erinnerungen löschen), Hintergrundprozesse mit nächstem Lauf. Abhängigkeiten zwischen Aufträgen: offen (gibt es noch nicht als Konzept) |

### 13. Arbeits-VM (Arch Linux)
⛔ RAM (siehe Hardware). Vorschlag: RAM-Aufrüstung auf 32 GB oder Discord-VM/LXC verkleinern.

### 14. Coding Supervisor
| Funktion | Status | Notiz |
|---|---|---|
| Codex starten, Ergebnis melden | 🟢 | `clients/pc/vc_runner.py`; lange Aufgaben (≥8 Min) meldet codewatch als „fertig“ |
| Rückfragen erfassen, weiterleiten, Antwort zurück | ✅ | PC-Dienst `jarvis-codewatch` (`clients/pc/codewatch.py`, Vorlage `deploy/pc/`) liest `~/.codex/sessions/**/rollout-*.jsonl` mit: `request_user_input_async` (mit Optionen) und Abschluss mit Frage → `/api/coding/event` → WhatsApp „Codex N: …“. Antwort „Codex N: …“ / „Codex N B“ → `pc_agent.codex_resume` (`codex exec resume <Sitzung>`) → Erfolg erst, wenn in der Sitzungsdatei ein neuer Arbeitsschritt (`task_started`) auftaucht. Tests `test_coding.py`. Hinweis: Antwort läuft im Hintergrund über die CLI; die ChatGPT-App zeigt den neuen Schritt nach dem Neuladen **11.12.:** Ist die Sitzung in der Codex-App offen („thread … already has an active writer“), kann `codex exec resume` nicht schreiben → PC-Agent meldet `app_open`, Jarvis sagt das ehrlich, merkt die Antwort (`codex_pending`) und liefert sie 1 h lang alle 2 Min nach (`_codex_pending_job`). **Neu:** dann zuerst App-Weg `pc_agent.codex_app_answer`: `codex://threads/<id>` öffnen (startet die App), nur wenn das Codex-Fenster vorne ist (KWin-Skript `active_window`) einfügen + Enter, Zwischenablage zurück, Erfolg erst bei neuem Eintrag in der Sitzungsdatei. Live geprüft 11.12. 15:28 (Codex 8: „ja“ → Codex arbeitet). Fixes: `wl-copy` hing 15 s (Ausgaben nicht mehr abfangen, betraf auch Diktat), Sitzungsdatei mit 2. ID wird gefunden. |
| Limit-Status echt prüfen, einmal melden | ✅ | Jarvis selbst (ChatGPT): beim Limit `account/rateLimits/read` → echte Rücksetzzeit + Fenster (5 h / Woche) in `codex_limit.json`; Wächter meldet einmal mit Uhrzeit; Entwarnung erst nach bestätigter Verfügbarkeit (echte Antwort oder `ordinaryUsageAllowed`). Tests `test_limits.py` |
| Coding-Sitzungen nach Limit fortsetzen („Bitte weiterarbeiten“) | ✅ | Limit-Ereignis aus `token_count.rate_limits` (echte `resets_at`) → einmal melden → Job alle 5 Min nach Ablauf: `pc_agent.codex_limits` (`account/rateLimits/read`) bestätigt → „Bitte weiterarbeiten.“ an betroffene Sitzungen → nur bestätigte Fortsetzung wird gemeldet; noch gesperrt → neue echte Zeit, keine Meldung |

### 15. Computer Use
| Funktion | Status | Notiz |
|---|---|---|
| Bildschirm, Klicken, Tippen, Programme öffnen (geprüft) | 🟢 | `pc_agent.py` |
| PC ein/aus/neu/sperren, Wake-on-LAN | 🟡 | ✅ „sperr den PC“, „fahr den PC runter“, „starte den PC neu“ (nur nach Ja, nennt laufende Arbeit: Codex, Spiele, Editoren; 60 s Vorlauf, „Herunterfahren abbrechen“), „schalte den PC an“ (Magic Packet vom Server, MAC lernt Jarvis vom PC, Erfolg nur bei echter Verbindung). ✅ NetworkManager `802-3-ethernet.wake-on-lan magic` gesetzt + angewendet (10.12., OK des Chefs), Karte meldet `wakeup enabled`. **Offen:** BIOS „Wake on LAN/Power On By PCI-E“ (Chef), danach echter Test aus dem ausgeschalteten Zustand |
| Systemwahl beim Einschalten (OpenCore) | 🟡 | Namen aus dem OpenCore-Menü: Arch (Boot0080), Windows 11 (Boot0000), Windows XP (Boot0001, XPHost), macOS (Boot0090, einmalig aus `efi-boot-device-data` angelegt); Aliase „macOS 27“, „Mac“, „XP“, „Linux“ …; „Windows NT“ = kein Eintrag (ehrliche Antwort). „Mach den PC an“ → Rückfrage; „… und boote macOS“ → Weckruf, Arch fährt hoch, BootNext, Neustart; „boote XP“ bei laufendem PC → nach Ja. Root-Hilfsprogramm `clients/pc/jarvis-bootnext` (nur feste Ziele) + sudo-Regel nur dafür. ✅ Hilfsprogramm installiert + sudo-Regel eng geprüft (10.12.), OpenCore-Timeout = 5 s (Chef). Erster Test: Neustart aus dem Dienst per systemctl → Polkit „Access denied“; außerdem liest OpenCore BootNext aus `OCBtNext`/`OCBt####` (OC-GUID), Linux schrieb in die globalen Variablen. Behoben: Hilfsprogramm v2 schreibt `OCBtNext`/`OCBt0090` direkt und räumt globale Reste auf; Neustart/Ausschalten über KDE-Sitzung (`org.kde.Shutdown`). **Offen:** v2 installieren (Chef), echter Test |

| Smart Downloads | ✅ | „Räum meine Downloads auf“ → Vorschau (Anzahl je Kategorie) → Ja → Unterordner in Downloads (Bilder, Videos, Musik, Dokumente, Archive, Programme, Abbilder, Code); bleibt liegen: jünger als 1 Tag, .part/.crdownload, unbekannte Endungen; nie überschreiben, nie löschen; „Downloads rückgängig“ (`pc_agent.downloads`) |

### 16.–17. eigenes Betriebssystem und Jarvis Everywhere
| Funktion | Status | Notiz |
|---|---|---|
| Plattformunabhängiges Client-Protokoll | 🟡 | `clients/desktop/protocol.py` (Codex) |
| Geräte: PC, Android, Echo, WhatsApp, Telegram, Telefon | 🟢 | |
| Windows-Client | 🟡 | `install.ps1` |
| Gemeinsame Zwischenablage, Handoff | 🟡 | ✅ „Schick mir die Zwischenablage“ (PC-Text → WhatsApp), „Kopier: …“ (Handy → PC-Zwischenablage, wl-clipboard), ✅ „Schick mir die neueste Datei“ (Downloads inkl. Unterordner, ≤15 MB, als WhatsApp-Dokument). Offen: Bilder in der Zwischenablage, Handoff laufender Gespräche (Gedächtnis ist schon geräteübergreifend) |

### 18.–20. Web Access, Watch, Health
| Funktion | Status | Notiz |
|---|---|---|
| Web-App (`/app`) im LAN/VPN | 🟢 | Zugriff per Token |
| Temporäre Sitzungen auf fremden Computern | 🟡 | ✅ `/w` (`core/websession.py`): „Web-Zugang“ per WhatsApp → 6-stelliger Einmal-Code (5 Min, 5 Fehlversuche), Sitzung max. 2 h nur im Tab, Hash-Speicherung, Meldung bei jeder Anmeldung, „Web-Sitzungen beenden“. Rechte: Chat, Bilder, Textdateien (bis 300 KB, als Daten markiert), Befehlssuche – kein Gedächtnis/Mission/Geräte. Ende-zu-Ende auf dem Server geprüft. ✅ Von unterwegs (`core/webtunnel.py`): Cloudflare Quick Tunnel (cloudflared 2026.11.2 in `~/.local/bin`, Prüfsumme geprüft, ohne Konto) startet nur mit „Web-Zugang“, schließt sich von selbst (Job jede Minute), sobald kein Code/keine Sitzung gültig ist, und bei „Web-Sitzungen beenden“. Abgeschotteter Eingang 127.0.0.1:8099 mit nur /w, Anmelden, Abmelden, Chat, Befehlssuche; alles andere 404, Dash-Schlüssel 403, >3 MB 413. Echt von außen geprüft (11.12.). Router/Firewall unverändert. **Offen:** PDFs **Uhr:** Aktion „Web-Code“ zeigt den Code groß + Adressen (zu Hause/unterwegs), Hinweis an den Chef ohne Code; „Web aus“ beendet alle Sitzungen + Tunnel (`/api/watch/web`). Auf der Uhr geprüft |
| Wear-OS-App | ✅ | `clients/android/watch` (`de.jarvis.watch`, nativ, ohne Zusatzbibliotheken): animierter Kern (ruhig/hört/denkt/spricht/Fehler), Lünette/Krone wählt Aktion (Sprechen, PC an/aus, Sperren, Status, Licht an/aus), Antippen führt aus, Sprechen nimmt bis zur Pause auf → `/api/app/talk` mit Konrad-Stimme + Vibration. HTTPS nur mit gepinntem Zertifikat, Dash-Schlüssel aus `keystore.properties`. Installiert auf Galaxy Watch4 Classic (WLAN-ADB), auf der Uhr geprüft: Lünette wählt, „Status“ → Antwort als Text + Konrad-Stimme. Ist die Antwort gescrollt, scrollt die Lünette den Text. **Kachel** (J.A.R.V.I.S., PC an/aus · Cloud/Lokal, letzte Meldung, Tasten Sprechen/Status) und **Meldungen**: Hintergrund-Dienst `FeedService` (Long-Poll `/api/watch/feed`, ~1 Anfrage/55 s, startet nach Neustart), alles was `notify.text` an den Chef schickt (nicht im Fokus zurückgehalten) kommt auf die Uhr; dringend = Red Alert (Benachrichtigung + 3× lang vibrieren), sonst kurz. Server: `core/watchfeed.py` (Datei-Warteschlange, prozessübergreifend), `/api/watch/tile`, Test `test_watchfeed.py`. Auf der Uhr geprüft (Red-Alert-Probe, Kachel-Status-Taste) |
| Health | ⛔ | Samsung-Health-Daten nur über Health Connect am Handy; braucht Handy-App-Erweiterung |

### 21. Mail Center
| Funktion | Status | Notiz |
|---|---|---|
| Gmail lesen/Entwurf/senden mit Ja | 🟢 | |
| Wirklich sortieren (Labels, Archiv, Rückgängig) | 🟡 | `integrations/mailcenter.py`: lokale Regeln ohne KI (Wichtig, Schule, Rechnungen, Bestellungen, Konten, Newsletter, Verdacht), 30 Tage/bis 300 Mails, Vorschau → „Ja“ → Labels „Jarvis/…“ + Archiv (nur gelesene Newsletter >7 Tage), Rückgängig-Protokoll, Phishing-Heuristik (nie archivieren), Newsletter-Übersicht (Abmelden macht der Chef). Live-Vorschau geprüft (16 Mails, 4,5 s). **Blockiert:** Ausführen braucht `gmail.modify` → Chef: „Google neu anmelden“ am PC (Scope ist im Login ergänzt) |
| Mehrere Konten, IMAP (GMX, Web.de, Outlook) | 🟡 | `integrations/imapmail.py` (nur lesen: readonly + BODY.PEEK, nichts wird verändert), ~20 Anbieter-Server bekannt; eingebunden in Mail-Wächter (wichtige Mails) und Mail-Agent. **Konto eintragen macht der Chef selbst:** `sudo -u jarvis /opt/jarvis/.venv/bin/python -m jarvis.integrations.imapmail add` (Passwort verdeckt, Test-Anmeldung vor dem Speichern, `imap.json` 600); `list`/`test`/`remove`. Tests `test_imapmail.py`. Noch kein Konto eingetragen |

### 22.–30. Research, Vision, 3D, Gaming, Automatisierung, Night Shift, Server, Zuverlässigkeit, Time Machine
| Funktion | Status | Notiz |
|---|---|---|
| Websuche über ChatGPT | 🟢 | |
| GitHub-/Webseiten-/Preis-Überwachung | 🟢 | `watch.py`, `pricewatch.py` |
| Bilder verstehen (WhatsApp, Kamera im Gespräch) | 🟢 | |
| Minecraft-Wächter | 🟢 | |
| Nachtschicht | 🟢 | `proactive.py` + `tasks.py` |
| Watchdog, Ausfallmeldung, Dienst-Neustart | 🟢 | `ops/watchdog.py`, Proxmox-Wächter |
| WhatsApp-Verbindungswächter | ✅ | 01.12. |
| Tägliche Backups | 🟢 | holt der PC täglich |
| Blender, Workflow-Editor, Plugin-Sandbox | ⚪ | |

### 31. Datenschutz und Berechtigungen
| Funktion | Status | Notiz |
|---|---|---|
| Rollen Boss/Familie/Gast per Stimme | 🟢 | `access.py`, `voiceid.py` |
| Not-Aus, Aktionsprotokoll | 🟢 | `actions.py` |
| Rückfrage vor Senden/Löschen | 🟢 | `confirm.py` |
| Zentraler Berechtigungsmanager pro Agent/Gerät | 🟢 | Agenten: `agents/permissions.py` (feste Fähigkeiten, „nie über Agenten“, einzeln abschaltbar). Geräte/Wege: `core/accessmap.py` – Übersicht aller Zugänge mit Rolle, Rechten und echtem Zustand (App, Uhr, Web-Sitzungen, Tunnel, Telefon eigene/freigegebene/fremde Nummern, Chats, PC-Agent, Echo, Agenten, Gastmodus), ohne Nummern/Schlüssel; „Wer hat gerade Zugriff?“, `/api/access`. Rechte zentral ändern: noch je Weg eigene Befehle |

## Entscheidungen, die der Chef treffen muss
1. ✅ OmniRoute installiert (10.12.). **Offen:** Chef meldet im Dashboard Anbieter an, legt einen API-Schlüssel an und schickt ihn Jarvis („OmniRoute-Schlüssel: …“).
2. **Arbeits-VM:** RAM aufrüsten oder andere VMs verkleinern.
3. **Wear-OS-App:** Entwicklermodus/ADB über WLAN an der Uhr aktivieren (zum Installieren).

## Aktueller Arbeitsstand
*(wird nach jedem Schritt aktualisiert – hier weitermachen)*

- 10.12.: Sicherung erledigt (Snapshot + Archiv), Codex-Stand committet, Roadmap erstellt.
- 10.12.: Stufe 1 erledigt: Codex-Tests aus der PC-Kopie übernommen (kein Gemini im Notbetrieb, Telefon-Dialog mit Zustimmungsschritt); `tests/test_wakecheck.py` → `tools/wakecheck_probe.py`. Fehler der letzten 4 Tage: fast nur Internet-/DNS-Ausfälle (8.12.).
- Regel für alle: Codex arbeitet teils direkt auf der VM und teils in `~/Projekte/Jarvis/server` auf dem PC. Vor dem Überschreiben immer beide vergleichen.
- 10.12.: Gedächtnis 2.0 (korrigieren, einzeln vergessen, Widersprüche, Zeitleiste) + Persönlichkeit Chef/Sie (Prompt, Konfig, feste Sätze Boss→Chef). Live geprüft: „Hallo“ → „Chef. Was steht an?“.
- 10.12. 13:45: **ChatGPT-Wochenlimit (Plus) zu 100 % verbraucht, frei ab Fr 11.12. 15:11** – Jarvis läuft bis dahin im Notbetrieb (Qwen3-8B auf PC-GPU). Jarvis und Codex-Coding teilen sich dasselbe Konto. Früher meldete der Wächter nach 5 Min fälschlich „läuft wieder“ – behoben (echte Rücksetzzeit).
- 10.12. abends: OmniRoute installiert + eingebunden, Dual-Core-Schalter (lokal/cloud). Live: „welcher Modus“ → „Cloud-Modus … ChatGPT gesperrt (Wochenlimit …), ich denke deshalb lokal“.
- 10.12. nachmittags: Sie-Form ✅, Memory Explorer ✅, Coding Supervisor ✅ (PC-Dateien in `~/Projekte/Jarvis/pc/app` = laufende Fassung, jetzt mit Repo `clients/pc` abgeglichen).
- 10.12.: Mail Center gebaut (Vorschau läuft live; Ausführen wartet auf neue Google-Berechtigung).
- 10.12.: PC-Steuerung ein/aus/neu/sperren gebaut, MAC gelernt.
- 10.12.: Red Alert ✅.
- 10.12.: Device Radar ✅.
- 10.12.: Command Palette ✅; Stimme: Google Chirp eingebaut (wartet auf Schlüssel/Karte), lokale GPU-Stimme gemessen und verworfen (4,4 GB VRAM dauerhaft oder 2 Min Ladezeit).
- 10.12.: Mission Control ✅.
- 10.12.: Web Access (Heimnetz) ✅.
- 11.12.: Web Access von unterwegs ✅ (Tunnel nur bei Bedarf).
- 11.12.: Uhr: Web-Code anzeigen / Web aus ✅.
- 11.12.: IMAP-Konten (nur lesen) vorbereitet, wartet auf Eintrag durch den Chef.
- 11.12.: Freigegebene Chats auf Pläne prüfen 🟢.
- 11.12.: Zugangs-Übersicht („Wer hat gerade Zugriff?“) + Command Center (Denken, Zugänge) 🟢.
- 11.12.: Werkzeugaufrufe live im Gehirn, Ehrlichkeits-Prüfung („nie erledigt ohne Erfolg“) 🟢.
- 11.12.: Flugüberwachung ✅.
- 11.12.: Multi-Agenten (6 Spezial-Agenten, Teamleiter, Rechte, Mission-Control-Ansicht) 🟢; Uhr im Geräte-Radar echt.
- 11.12.: Denk-Anzeige (Modell, Zeit, Tokens/s) ✅.
- 11.12.: Anrufbeantworter für die Jarvis-Nummer (🟢; Testanruf mit Messwerten offen, Chef testet später).
- 11.12.: Telefon: Mailbox-Erkennung bei ausgehenden Anrufen ✅ (echter Anruf geprüft).
- 11.12.: Uhr: Kachel + Red-Alert/Meldungen ✅.
- 11.12.: Uhr-App gebaut (Modul `watch`), auf der Uhr installiert und geprüft. Telefon: „PC anmachen“ u. a. erkannt.
- 11.12.: Uhr-App verschoben (Uhr-Einrichtung hängt beim Chef ohne Android-Handy). Automatischer Spiel-Fokus ✅.
- 11.12.: Timeline ✅, Test-Isolation der Daten ✅.
- 11.12.: Presentation Mode ✅, Test-Altlasten im Chatverlauf bereinigt (Sicherung: `/var/lib/jarvis/sicherung-vor-testbereinigung-20261211-0713`).
- 11.12.: Uhr vibrierte bei jeder Codex-Rückfrage im Red-Alert-Muster → Red Alert nur noch bei ⚠️/🚨-Warnungen (`watchfeed.is_alert`), Uhr vibriert pro Abruf max. 1×, kurz max. alle 30 s. Gehirn per Hand 🟢.
- 11.12.: WhatsApp-Formatierung zentral (`core/waformat.py`: **fett**/Überschriften/Tabellen → WhatsApp) in `notify.text` + `bot_text`; Codex-Antworten bei offener Codex-App: ehrlich + Nachliefern.
- 11.12. 15:15: ChatGPT wieder frei; Agenten-Teamlauf + Werkzeug-Impulse live geprüft ✅.
- Als Nächstes: Anrufbeantworter-Testanruf (Messwerte), IMAP-Konto (Chef trägt ein), Gehirn per Hand (braucht Kamera-Zustimmung).
