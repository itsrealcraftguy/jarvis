# Jarvis für Desktop-Client

Jarvis bleibt auf der VM und beantwortet Anfragen dort. Die Desktop-Client-Oberfläche verbindet sich als Desktop-Client. Der Client braucht weder Plasma oder Wayland noch Zugriff auf das ChatGPT-Konto. Die Referenz benötigt Python 3.11+ und das Paket `websockets`. Das Protokoll kann später in jeder Sprache implementiert werden.

Für den ersten Meilenstein reichen ein Texteingabefeld und eine Anzeige für die Antwort. Danach kann Desktop-Client die vier optionalen Aktionen mit eigenen Systemfunktionen verbinden. Der Adapter führt selbst keine Systembefehle aus.

## Protokoll v1

Verbinde dich mit `/ws/voice?device=pc&protocol=1` und dem bestehenden PC-Gerätetoken als `Authorization: Bearer …`. Verwahre den Token außerhalb des Quellcodes. Nutze eine Testinstanz zum Entwickeln und WSS oder einen privaten Tunnel, wenn die Verbindung ein ungeschütztes Netz überquert. v1 nutzt denselben Desktop-Platz wie der KDE-Client. Wenn bereits ein Desktop verbunden ist, wird der zweite mit Status 4409 abgewiesen. Beim späteren Wechsel zuerst den bisherigen Client beenden.

1. Client meldet sich mit `{"type":"desktop_hello","actions":[]}` an. Die Liste enthält nur Aktionen, die Desktop-Client tatsächlich anbietet.
2. Server antwortet mit `{"type":"desktop_ready","version":1,"actions":[]}` und sendet danach den Status `mute`.
3. Client sendet etwa `{"type":"text","text":"Wie spät ist es?"}`. Er erhält `reply` mit dem Antworttext in `text`, `silent` für keine Antwort oder `desktop_error` mit `error`. Warte auf die Antwort, bevor du den nächsten Text schickst. Sende maximal 4000 Zeichen pro Anfrage.
4. Eine Desktop-Aktion kommt als `{"type":"pc","id":"…","action":"open_app","args":{"name":"firefox"}}`. Antworte mit derselben ID und `{"type":"pc_result","id":"…","result":{"ok":true,"result":"Firefox gestartet"}}`. Bei einem Fehler verwende `{"ok":false,"error":"…"}` in `result`. Der Client kann Aktionen auch erhalten, wenn er gerade keine Textanfrage gestellt hat.

| Aktion | Übergabe an Desktop-Client |
| --- | --- |
| `open_app` | `name`: bekannter App-Name, den Desktop-Client auf seine App-ID abbildet. Unbekannte Apps ablehnen. |
| `open_url` | `url`: HTTP- oder HTTPS-Adresse. Andere Schemas ablehnen. |
| `volume` | `pct` (0–100), `delta` in Prozentpunkten oder `mute` als Boolean. Änderungen auf 0–100 begrenzen. |
| `media` | `cmd`: `play`, `pause`, `next`, `prev` oder `toggle`. |

Bildschirmzugriff, Klicks, Tastatursteuerung und Audio sind in v1 nicht Teil der Desktop-Anbindung. Spracherkennung und Wiedergabe können ergänzt werden, sobald Desktop-Client seine Audio-Schnittstelle hat.

## Erster Verbindungstest

Im Server-Projektordner mit einer Testinstanz und gesetztem `JARVIS_TOKEN`:

```bash
python -m clients.desktop.desktop_client --url ws://127.0.0.1:8080/ws/voice 'Wie spät ist es?'
```

In Desktop-Client kann die Oberfläche `DesktopClient(url, token, actions=…)` als asynchronen Kontext verwenden. `await client.ask(text)` liefert den Antworttext. Jede in `actions` registrierte asynchrone Funktion erhält das jeweilige Argument-Objekt und sollte bei Erfolg ein JSON-kompatibles Ergebnis zurückgeben.
