# Politur-Runde 16.12.

Ziel: Form, Text und Rückmeldung polieren. Funktion, API und Sicherheitsgrenzen bleiben gleich (Token nur in `sessionStorage`, `esc()`/`textContent`, Fail-Closed, Rollenprüfung vor ID-Prüfung).

Bilder liegen in [`politur-bilder/`](politur-bilder/), immer als Paar `vorher-…` und `nachher-…`, je für 390 px (iPhone) und 1440 px (Browser).

## Was sich geändert hat

1. **Design wie die Webseite.** Papier `#F4F1EA`, Tinte `#141414`, Linien `#D9D3C7`, ein Akzent: klickbares Apricot `#A9541F`. Instrument Serif für Überschriften und große Zahlen, Inter Tight für den Rest. Status als ruhige Marken (gedecktes Grün, Ocker, Ziegelrot) mit Punkt statt greller Ampel.
2. **Echte Umlaute** in allem, was ein Mensch liest: Live-Seite, Fehlermeldungen (`grund`), Audit-Texte, MCP-Hinweise, Testausgaben. Bezeichner und JSON-Schlüssel (`gueltig`, `eintraege`, `ausgefuehrt`) bleiben ASCII, weil sie API sind.
3. **Kein `·` als Trenner** mehr in sichtbarem Text, kein Gedankenstrich als Verbinder.
4. **`/live` neu gebaut** (gleiche Endpunkte, gleiche Logik). Tabellen mit tabellarischen Zahlen, großer Zielwert im Vorschlag, Zustände ohne Ton lesbar (siehe unten).
5. **Terminal fürs Video.** `gate_server.py` schreibt jetzt eine ruhige Zeile pro Ereignis (Vorschlag eingegangen, freigegeben und ausgeführt, abgelehnt, abgewiesen). Nur in `main()`, Tests bleiben still. Der Proxy loggt mit kurzer Uhrzeit statt `[mcp_gate_proxy] INFO`. Testläufe zeigen `ok  Name` und darunter eingerückt das Detail.

## Begriffe (ein Wort je Sache)

| Sache | Wort im Tool |
|---|---|
| Was der Agent einreicht | Vorschlag |
| Die menschliche Entscheidung „ja“ | Freigabe / freigeben |
| Die serverseitige Durchsetzung | Gate (im Titel: Freigabe-Gate) |
| Automatische Checks vor dem Menschen | Vorprüfung |
| Pflichttext bei Stufe 3 | Begründung (früher gemischt: Pflicht-Notiz, Freigabe-Begründung) |
| Ausführung durch den Worker | ausführen / Ausgeführt |

Offen: `index.html` sagt an einigen Stellen noch „Pflicht-Notiz“ (Stufenbeschreibung). Das ist dort ein fester Begriff der Stufe und bleibt bis Oles Entscheidung.

## Inventar `/live` (Video rechts)

| Knopf oder Übergang | Was passiert | Nonverbale Antwort (neu) | Befund vorher | Fix |
|---|---|---|---|---|
| Seite öffnen, kein Token | Token-Feld, Marke „Nicht verbunden“ | graue, umrandete Marke ohne Farbe: ruhig, nichts passiert | gelbe Marke „Nicht verbunden“ wirkte wie Warnung | neutrale Marke `pill-idle` |
| **Verbinden** mit leerem Feld | nichts wird gesendet | Fokus springt ins Feld | Klick ging ins Leere | Fokus statt Stille |
| **Verbinden** mit falschem Token | 401, Token wird verworfen | roter Balken blitzt kurz auf, Feld bleibt sichtbar | Balken ohne Bewegung | Aufblitzen (0,9 s) |
| **Verbinden** richtig | Live-Bereich erscheint, Abfrage alle 2 s | Titel wird „Verbunden als Reviewer“, Marke wird grün „Audit-Kette gültig (n)“ | Titel blieb „Reviewer-Token (nur im Tab-Speicher…)“ | Zustand im Titel |
| Leer, keine Vorschläge | Hinweiskarte | große Serifenzeile „Alles erledigt.“ | ASCII-Text „Vorschlaege“ | neue Leerkarte |
| Agent reicht ein | Karte erscheint ohne Neuladen | Karte gleitet ein, Apricot-Rahmen leuchtet 2 s nach, Marke „Wartet auf dich, Stufe 3“ pulsiert | Karte erschien hart, im Video leicht zu übersehen | Einblenden plus Leuchten plus Puls |
| Vorschlag lesen | alter und neuer Wert | alter Wert durchgestrichen und grau, neuer Wert groß in Serif, Prozent mit Komma | Fließtext „80 EUR → 120 EUR (50.0 %)“ | Diff-Zeile |
| **Freigeben** ohne Begründung (Stufe 3, unter 5 Zeichen) | nichts wird gesendet | Feld wackelt kurz, roter Rand, Fokus im Feld, Balken „Bitte zuerst eine kurze Begründung eintragen.“ | Server-Rundweg, Meldung „Abgewiesen: …“ | sofort im Browser, Server prüft weiter selbst |
| **Freigeben** mit zu kurzer Begründung | Gate antwortet 400 | roter Balken mit Grund, Knöpfe wieder aktiv | gleich | Text „Nicht ausgeführt: …“ |
| **Freigeben** richtig | Freigabe, Worker führt einmal aus | Knopf zeigt sofort „Wird ausgeführt …“, beide Knöpfe gesperrt, Karte blendet aus, grüner Balken blitzt „Ausgeführt: neues Budget 120 EUR. Audit-Kette gültig.“, Zeile im Zielsystem leuchtet Apricot, neue Zeile in „Letzte Entscheidungen“ leuchtet | nur gesperrte Knöpfe, dann harter Wechsel | Wartezustand, Ausblenden, Nachleuchten |
| **Ablehnen** | REJECTED, Inhalt gesperrt | „Wird abgelehnt …“, Karte blendet aus, neutraler Balken „Abgelehnt. Derselbe Vorschlag ist ab jetzt gesperrt.“ | grüner Erfolgsbalken für eine Ablehnung | neutraler Balken, Ablehnen ist kein Erfolg |
| Doppelklick / Konflikt 409 | zweiter Klick wird im Browser verworfen, Server gibt sonst 409 | Knöpfe bleiben gesperrt, roter Balken mit Grund | gleich | unverändert, Text auf Deutsch |
| Worker fällt aus (502) | Status bleibt APPROVED, Audit `live.worker_failed` | roter Balken „Nicht ausgeführt: Auto-Worker konnte …“ | gleich | Umlaute |
| Gate weg (Netz) | fetch wirft | roter Balken „Gate nicht erreichbar. Läuft gate_server.py noch?“ | unbehandelte Ausnahme, nichts sichtbar | **kleine Funktionsänderung**: `api()` fängt den Netzfehler ab, damit der Klick nicht ins Leere geht |
| Audit-Kette gebrochen | Marke rot | „Audit-Kette gebrochen“ | „Audit-Kette FEHLER“ in Versalien | ruhiger, klarer Text |
| **Aktualisieren** | lädt sofort | Knopf kurz gesperrt (0,3 s) | kein sichtbares Echo | kurzes Sperren als Echo |
| **Abmelden** | Token aus `sessionStorage` | Formular kommt zurück, Marke grau | hieß „Token loeschen“ | Wort „Abmelden“ |
| Statusnamen | EXECUTED usw. | deutsche Marke „Ausgeführt“, englischer Code im Tooltip | nur Englisch in Versalien | Übersetzung, Code bleibt sichtbar per Tooltip |
| Bewegung | alle Animationen | bei `prefers-reduced-motion` aus | keine | Rücksicht |
| Tippziele | alle Knöpfe und Felder | mindestens 44 px hoch | „Aktualisieren“, „Token loeschen“ 41 px | `min-height: 44px` |

## Inventar `index.html` (öffentliche Klick-Demo)

Die Logik der Klick-Demo ist unverändert. Geändert wurden Farben, Schriften, Trenner und Tippziele.

| Knopf | Was passiert | Nonverbale Antwort | Befund | Fix |
|---|---|---|---|---|
| Reiter (Übersicht, Offene Freigaben, Nachprüfung, Sammelbericht, Protokoll, Bauweg und Architektur) | wechselt die Ansicht | aktiver Reiter hell hinterlegt | auf 390 px scrollt die Leiste waagrecht, letzter Reiter angeschnitten; 42 px hoch | auf Touch-Geräten 44 px; Wischen bleibt (bewusst, sechs Reiter passen nicht) |
| **Zurücksetzen** | stellt Demo-Zustand her | Ansicht springt zurück | 38 px hoch | 44 px auf Touch |
| **4 offene Freigaben prüfen** | springt zu Offene Freigaben | Apricot-Knopf, einziger farbiger Knopf | vorher Marineblau | Akzentfarbe |
| **Wie ich das gebaut habe** | springt zu Bauweg | Umrandung | ok | keine |
| Kachel **Öffnen** (3×) | springt in die Ansicht | Zahl in Serif, Apricot | ok | Serif-Zahl |
| **Im Protokoll ansehen**, **Im Sammelbericht ansehen** | Sprung | unterstrichener Link | 24 px hoch, auf dem Handy schwer zu treffen | 10 px Innenabstand auf Touch |
| **Freigeben**, **Mit Auflage freigeben**, **Ablehnen** (Offene Freigaben) | ändert Karte, zählt Kennzahlen | Häkchen-Pop, Karte wandert | unverändert getestet, funktioniert | Farben |
| **Observe aktivieren**, **Notbremse** | Stufenwechsel | Marke wechselt | ok | Farben |
| **Übergabe-JSON anzeigen** | klappt JSON auf | Monospace-Block | ok | keine |
| Gate-Tests (Pillen) | zeigt Ablehnungsfall | HTTP-Code ohne `·` | `HTTP 403 · FORBIDDEN` | `HTTP 403 FORBIDDEN` |
| Diagramm Abb. 1 | Legende | „Apricot“ und „Grau“ | Legende sagte „Marineblau“ und „Orange“ | Legende passt zu neuen Farben |

Prüfung 390 px und 1440 px: kein waagrechtes Überlaufen der Seite (`scrollWidth` geprüft), alle Reiter klickbar.

## Funktionsänderungen mit Grund

- `/live`: Begründung wird bei Stufe 3 vor dem Senden im Browser auf mindestens 5 Zeichen geprüft, gleiche Regel wie `rules.py`. Grund: sofortige Antwort statt Rundweg. Der Server prüft unverändert selbst (Fail-Closed). Stufe 2 bleibt ohne Pflicht.
- `/live`: Schriften kommen lokal aus `fonts/` (OFL-Lizenz liegt bei) über eine feste Liste von vier Dateien in `GET /fonts/…`. Grund: die lokale Seite soll keine Anfrage an Dritte schicken (IP an Google, DSGVO). `index.html` lädt weiter Google Fonts wie vorher.
- `/live`: `api()` fängt Netzfehler ab und meldet sie. Grund: vorher ging der Klick bei gestopptem Gate ins Leere.
- `gate_server.py`: neue Ausgabezeile pro POST-Ereignis, nur wenn per `main()` gestartet. Keine Tokens, keine Tickets in der Zeile. Erst nach dem Senden der Antwort, in `try/except`, Steuerzeichen werden ersetzt (sonst könnte ein Agent über `mandant_id` das Terminal mit ANSI-Codes fälschen).

## Code-Review (`/code-review high`)

Vier Funde, alle behoben: Pflicht-Begründung galt im Browser fälschlich auch für Stufe 2. Agenten-Text konnte Steuerzeichen ins Terminal schreiben. Die Ereigniszeile lief vor dem Senden und hätte die Antwort bei einem Druckfehler blockiert. Google Fonts auf der lokalen Seite.
- Tests: Nur die Ausgabeform (`ok  Name`, Detail darunter) und Umlaute in Beschriftungen geändert. Keine Prüfbedingung geändert.

## Teststand

`python eval_check.py` 49/49, Exit 0. `python demo_connector.py` 14/14, Exit 0. `python test_mcp_proxy.py` 15/15, Exit 0.

## Offen (zu groß für heute Abend)

1. Dunkler Modus für beide Seiten (Website hat keinen, daher bewusst weggelassen).
2. Reiterleiste in `index.html` auf dem Handy als Auswahlmenü statt Wischleiste.
3. Restliche ASCII-Umlaute in Docstrings und Code-Kommentaren (liest kein Nutzer, nur Entwickler).
4. `index.html` ebenfalls mit lokalen Schriften ausliefern (auf GitHub Pages heute noch Google Fonts).
5. „Pflicht-Notiz“ in `index.html` auf „Begründung“ vereinheitlichen, wenn Ole zustimmt.

## Farbwechsel nach Oles Rückmeldung

Papierton gefiel nicht. Jetzt weiß nach dem TikTok-Post „Every week, in review.“: Marineblau `#173456` als einzige Akzentfarbe, Überschriften in Serif marineblau, kursives Wort mit blaugrauer Markierung `#CFD9E2` und dünnen Strichen links und rechts, Vorschlags-Wert auf Marineblau-Verlauf `#0E3F67` zu `#28618C`, auf `/live` ein Hauch Gitter. Schriften bleiben.

## Review-Funde (Senior-Review 419ac58)

Neue Testdatei `test_review_funde.py` (6 Prüfungen, auch in CI). Gegen 419ac58 gelaufen: 0/6, Exit 1 (rot). Nach den Fixes: 6/6, Exit 0 (grün).

| Fund | Fix | Test |
|---|---|---|
| **K1** Ablehnungs-Sperre mit Zusatzfeld oder Leerzeichen umgehbar | festes Argument-Schema je Google-Ads-Werkzeug in `rules.py` (`WERKZEUG_ARG_SCHEMA`), Zusatzfelder 400, Texte vor dem Hash getrimmt, gilt auch für `edited_args` | K1a, K1b |
| **K2** fehlende `campaign_id` schrieb still auf `skiurlaub-tirol` | `campaign_id` ist für `google_ads.*` Pflicht (400) | K2 |
| **W1** Tokens und Ticket gingen an `HTTP_PROXY` | Worker in `gate_server.py` und `mcp_gate_proxy.py` öffnen ohne Proxy | W1 (Fallen-Proxy sieht nichts) |
| **W2** paralleles decide endete mit IntegrityError | `UPDATE … WHERE status = 'PENDING_APPROVAL'` mit Zeilenprüfung, zweiter Klick bekommt 409 plus Audit | W2 (zwei Threads: 200 und 409) |
| **W3** Signatur mit Umlaut brach Execute ab | `compare_digest` auf Bytes (Signatur, Payload-Hash, Witness) | W3 (403 statt Absturz) |
| **W5 (Teil)** Worker-Timeout kürzer als SQLite-Lock | 5 s auf 15 s | ohne eigenen Test |

Noch offen: W4 Werkzeug-Dispatcher (pause_campaign, Phantom-Zeilen), W5 Retry nach Worker-Ausfall, W6 Karte nach 409 entsperren, W7 kaputter Anker, W8 Content-Type/Host/Origin-Prüfung, kleine Funde k1 bis k10.

Nachtrag (ganzer TikTok-Post v8): Überschriften zweizeilig, erste Zeile hell `#7085A4`, zweite dunkel auf Markierung. Status-Kapseln marineblau mit weißer Schrift (Ausgeführt), hell (Wartet), umrandet (Abgelehnt). Tabellen: Mandant in gesperrten Versalien, Betrag in Serif. Marke klein und fett unten links auf `/live`.

## Design-Review `/live` (Oles Rückmeldung: zu viele Schriften, zu viele Blautöne, Hauptknopf zu hart)

| Befund | Fix |
|---|---|
| Drei Schriften (Serif, Sans, Mono) | nur noch Inter Tight, IDs mit tabellarischen Ziffern statt Monospace |
| Vier Blautöne (Überschrift hell, Markierung, Verlauf, Knopf) | ein Blau `#173456` plus eine Tönung `#EDF1F6`, Verlauf und Gitter entfernt |
| Hauptknopf hart dunkel auf weiß | getönte Fläche mit blauer Schrift, wird erst beim Überfahren dunkel |
| Zweizeilige Serif-Überschrift wirkt wie Plakat, nicht wie Werkzeug | einzeilig „Freigabe-Gate“, 22 px fett, Untertitel in einer Zeile |
| Abschnittstitel in Serif konkurrieren mit Zahlen | kleine gesperrte Versalien in Grau, Zahl bleibt das Größte |
| Vorschlags-Wert in farbiger Box | ruhige Zeile zwischen zwei Linien, neuer Wert fett, alter durchgestrichen |
| Erfolgs- und Fehlerbalken vollflächig farbig | weiße Karte mit farbigem Rand links |
| Status-Kapseln mal gefüllt, mal umrandet | alle gleich gebaut, nur Farbe unterscheidet: Grün ausgeführt, Rot abgelehnt, Blau wartet |

Die Klick-Demo `index.html` (Freigabe-Cockpit) bleibt, Ole ist damit zufrieden.
