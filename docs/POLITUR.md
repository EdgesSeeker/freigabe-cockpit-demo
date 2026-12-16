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

Ole: „Jeder einzelne Fund geht komplett rein.“ Alle Funde sind drin. Prüfung in `test_review_funde.py` (16 Prüfungen, in CI). Gegen 419ac58: 1/16, Exit 1. Jetzt: 16/16, Exit 0. W2 ist ein Wettlauf zweier Threads und war gegen den alten Stand im ersten Lauf rot, im zweiten zufällig grün.

| Fund | Status | Commit | Fix | Test |
|---|---|---|---|---|
| K1 Ablehnungs-Sperre umgehbar | erledigt | 5157a8e | Schema je Google-Ads-Werkzeug, Texte getrimmt, auch für `edited_args` | K1a, K1b |
| K2 stiller Rückfall auf `skiurlaub-tirol` | erledigt | 5157a8e | `campaign_id` Pflicht | K2 |
| W1 Token an `HTTP_PROXY` | erledigt | 5157a8e | Verbindungen ohne Proxy | W1 |
| W2 paralleles decide | erledigt | 5157a8e | `UPDATE … WHERE status = 'PENDING_APPROVAL'`, sonst 409 plus Audit | W2 |
| W3 Nicht-ASCII-Signatur | erledigt | 5157a8e | Vergleich als Bytes | W3 |
| W4 Werkzeuge ohne Wirkung, Phantom-Kampagnen | erledigt | b1748fd | Dispatcher: set_budget, pause_campaign, sonst kein Ziel-Schreiben | W4 |
| W5 hängende Freigabe | erledigt | b1748fd, dieser Commit | Timeout 15 s, Status nach Fehler neu lesen, Route `POST /v1/live/retry`, Karte „Erneut ausführen“ auf `/live` | W5 |
| W6 Karte nach 409 gesperrt | erledigt | dieser Commit | Knöpfe wieder aktiv, Karte verschwindet nur, wenn der Vorschlag nicht mehr offen ist | W6/k8 |
| W7 kaputter Anker | erledigt | b1748fd | try/except, nachhinkender Anker als Hinweis, `fsync` | W7 |
| W8 Audit-Flut von fremden Webseiten | erledigt | b1748fd, dieser Commit | POST nur JSON (415), Host nur Loopback, fremder Origin 403, Fehlversuche je Minute gebündelt | W8 |
| k1 ROLLBACK ohne Transaktion | erledigt | b1748fd | `if conn.in_transaction`, POST-Handler antwortet immer mit 500-JSON plus Audit | nicht automatisch: braucht einen 10-s-SQLite-Lock, am Code geprüft |
| k2 Audit vor Commit | erledigt | b1748fd | erst `commit()`, dann Audit bei Ablehnen und Ablauf | nicht automatisch: Reihenfolge innerhalb einer Funktion, am Code geprüft |
| k3 `/v1/audit` 401 statt 403, `self.path` | erledigt | b1748fd | gemeinsame Rollenprüfung, überall `pfad` | k3 |
| k4 Stufe 1 ohne Ausführungspfad | erledigt | dieser Commit | Satz in README | Text, kein Test |
| k5 Versionen uneinheitlich | erledigt | b1748fd | V3/V4/V5 und Prozessnotiz entfernt | am Code geprüft |
| k6 Demo-Tokens still aktiv | erledigt | dieser Commit | Warnung auf stderr in Gate und Proxy | k6 |
| k7 Fallzahlen, CI | erledigt | dieser Commit | 49 und 14 gepinnt, CI-Namen ohne Zahlen, Actions per SHA, `permissions: read`, ruff für Syntaxfehler | k7 |
| k8 „Pflicht-Notiz“ bei Stufe 2 | erledigt | dieser Commit | Text „Begründung (optional)“ unter Stufe 3 | W6/k8 |
| k9 leerer 5xx-Body | erledigt | dieser Commit | klares Fehlerobjekt | k9 |
| k10 Audit O(n) je Eintrag | erledigt | b1748fd | letzter Hash und Anzahl im Speicher | k10 |

### Zweiter Senior-Durchgang (0ef3d19)

| Fund | Status | Fix | Test |
|---|---|---|---|
| R1 Schema nur für Google Ads | erledigt | Zentral über Schema und Normalisierung, Schleifentest über alle registrierten Werkzeuge (Zusatzfeld, Leerzeichen im Wert, Leerzeichen im Schlüssel). Werkzeuge auf Stufe 1 werden nie abgelehnt, die Schleife überspringt sie. Schema für jedes der 7 Werkzeuge, Schlüssel getrimmt, unbekanntes Werkzeug 400. **Verhaltensänderung:** Prüffall H8 erwartete bisher 202 auf Stufe 3 für ein unbekanntes Werkzeug, jetzt 400 (strenger, Fail-Closed). Test angepasst. | R1, K1b |
| R2 Default-Ziel `skiurlaub-tirol` | erledigt | Defaults raus, ohne Kampagne Ziel `{"ziel": None}` | R2 |
| R3 hängende Freigabe nach Ticket-Ablauf | erledigt | `verwerfe_abgelaufene_freigaben()` setzt EXPIRED plus Audit, läuft bei Übersicht und Retry. Dazu Knopf „Verwerfen“ auf `/live` über `POST /v1/live/discard` (nur Reviewer). | R3 (2 Prüfungen) |
| R4 Google Fonts auf der Startseite | erledigt | lokale `@font-face` aus `fonts/` | R4 |
| R5 Testqualität | erledigt | W2 mit erzwungenem Wettlauf, W1 auch MCP-Proxy, k1 und k2 per Mock. W6 jetzt als Browser-Test (Playwright im Testlauf: 409 nach externer Änderung, Knöpfe bleiben aktiv). Ohne node und Playwright, etwa in CI, wird W6 sichtbar übersprungen und aus der Sollzahl genommen. k7 als Verhalten: eine Kopie von `eval_check.py` mit einem Prüffall weniger endet mit Exit 1 trotz 48/48. | W1, W2, W6, k1, k2, k7 |
| n1 Docstring-Schlüssel | erledigt | `gueltig` im Docstring zurück | am Code |
| n2 zwei Schreiber | erledigt | Größe und Änderungszeit der Datei vor jedem Anhängen prüfen, sonst neu einlesen | n2 |
| n3 GET ohne Catch-all | erledigt | `do_GET` antwortet immer mit 500-JSON plus Audit | am Code |
| n4 CSP und nosniff | erledigt | `/live` mit CSP (Script nur per Nonce, Verbindungen nur zum Gate), `nosniff`, `no-referrer` | n4 |
| n5 Zähler-Grenzen | erledigt | im Code dokumentiert: global je Ereignis, nach Neustart leer | am Code |
| n6 Arbeitsverzeichnis, 8 s Wartezeit | erledigt | Pfade über `__file__`, Lauschschleife per Event beendet, Lauf jetzt etwa 2,5 s | Lauf aus `/tmp` |
| n7 `::1` | erledigt | aus `LOOPBACK_HOSTS` entfernt, passt zur Host-Prüfung im Gate | am Code |
| n8 Kopf-Docstring | erledigt | `/v1/live/retry`, `/fonts/` und die POST-Regeln ergänzt | am Code |

Gegenprobe mit 27 Prüfungen: gegen 419ac58 18 rot plus Abbruch (Exit 1), gegen 0805d17 rot bei „Verwerfen“ (Exit 1), jetzt 27/27 (Exit 0). Frühere Gegenprobe mit 24 Prüfungen: gegen 419ac58 rot (Exit 1), gegen 0ef3d19 rot bei R1 und R2 und danach Abbruch an der neuen Funktion von R3 (Exit 1), jetzt 24/24 (Exit 0).

### Dritter Senior-Durchgang (0805d17): 0 kritisch, 0 wichtig, 4 klein

| Fund | Status | Fix | Test |
|---|---|---|---|
| Optionales Feld mit Standardwert umgeht die Sperre (`enabled: false`) | erledigt | optionale Felder mit Standardwert (`""`, `false`, `0`) werden vor dem Hash weggelassen, „fehlt“ und „Standard“ ergeben denselben Hash | Schleife über alle Werkzeuge mit optionalen Feldern |
| W6 und k7 prüfen Quelltext | erledigt in 0e0bb5d | W6 im Browser, k7 über den Exit-Code einer gekürzten Kopie | W6, k7 |
| `assert` in `rules.py` fällt unter `python -O` weg | erledigt | `if … raise RuntimeError` | Kopie mit einem Werkzeug ohne Schema, `python -O`: Abbruch |
| H8 prüft nur den Code 400 | erledigt | prüft zusätzlich den Grund „Unbekanntes Werkzeug“ und dass kein Vorschlag gespeichert wurde. Docstring in `rules.py` nennt die 400 vor der Stufe 3. | H8 |

Gegenprobe: gegen 0e0bb5d Exit 1, jetzt 29/29.

Teststand: `eval_check.py` 49/49, `demo_connector.py` 14/14, `test_mcp_proxy.py` 15/15, `test_review_funde.py` 29/29, alle Exit 0. `ruff` sauber.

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

## Letzte Design-Runde Startseite (`index.html`)

Leser: Agenturinhaber, Handy, 10 Sekunden. Danach ist das Design fest.

- Überschrift einzeilig, fett, eine Farbe: „Der Agent schlägt vor. Du gibst frei.“ Das Argument mit dem Engpass steht im ersten Satz darunter. Höchstens zwei Sätze Fließtext.
- Eine Schrift auf der ganzen Seite (Inter Tight), kein Serif, kein Monospace auf der Startseite.
- Ein Blau `#173456`. Grün nur für den Status. Das Braun und Gelb der Kennzahlen und die farbigen Streifen links sind weg.
- Eine linke Kante für alles. Karten ohne Rahmen, nur eine Linie oben. Abstände aus 8, 16, 24 und 48 px.
- Fachwörter für Entwickler aus allem, was ein Agenturinhaber sieht: Diff, PR-Verlauf, Revert, Observe-Probefahrt, De-Indexierung, „Gate im 1. Anlauf grün“, `rules.py` und `handoff.py`. Sie stehen nur noch im Tab „Bauweg und Architektur“ und in der Fußzeile. „Pflicht-Notiz“ heißt überall „Begründung“. Ausgenommen sind die Namen der Prüffälle in `eval_check.py`, die nur Entwickler sehen.
- Stufen als drei kurze Zeilen mit je einem Beispiel aus dem Agenturalltag. Kennzahlen mit Titel, Zahl und einem Satz. Den Hinweis „erfundene Demo-Daten“ gibt es einmal für den ganzen Block.
- Zweiter Knopf heißt „So habe ich es gebaut“.

Belege (Playwright, linke Kante der ersten Textzeile je Abschnitt):
- 1440 px: alles bei 264 px (Logo, Reiter, Lagezeile, Eyebrow, Überschrift, Knopf, Stufen, Kachel, Kennzahlen, Kennzahl-Karte, Fußzeile). Überschrift eine Zeile. Schrift nur „Inter Tight“, kein Monospace.
- 390 px: alles bei 16 px, Überschrift eine Zeile, kein waagrechtes Überlaufen.
