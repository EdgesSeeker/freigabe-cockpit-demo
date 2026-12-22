# Wie dieses Projekt entstanden ist

## 1. Zuerst fragen, ob sich der Bau überhaupt lohnt
Bevor ich einen Ablauf automatisiere, stelle ich drei einfache Fragen. Brauchen wir diesen Prozess überhaupt, löst er den echten Engpass und was passiert, wenn der Agent sich irrt. Ich kenne das Problem aus meiner eigenen täglichen Arbeit mit KI-Agenten. Sobald mehrere Agenten parallel liefern, werde ich als Mensch selbst zum Engpass und nicht das Modell. Wer jeden Tag dreißig kleine Meldungen wegklickt, übersieht irgendwann die eine Entscheidung, die Geld kostet oder Kunden direkt betrifft. Ich wollte deshalb zuerst die Regeln sauber schneiden und danach eine schlanke, laufende Demo bauen.

## 2. Drei Risikostufen und Prüfregeln vor dem Code
Ich verlasse mich bei Agenten nicht auf reine Text-Bitten, sondern auf feste Prüfregeln im Code. Deshalb habe ich die Freigabe-Logik vor der ersten Codezeile in drei Stufen geteilt.
Stufe 1 läuft automatisch und erscheint gebündelt im Sammelbericht. Das gilt nur für interne, voll umkehrbare Aufgaben ohne Kosten. Tritt dort ein Fehler auf, meldet er sich sofort statt erst eine Woche später.
Stufe 2 verlangt genau einen Klick oder eine kurze Auflage, die der Agent bei gleichem Umfang ohne zweiten Klick umsetzt. Das gilt für Änderungen mit Außenwirkung an Kunden oder auf Websites und für ungetestete Entwürfe.
Stufe 3 verlangt einen Klick plus eine kurze schriftliche Begründung. Das gilt immer dann, wenn Geld im Spiel ist oder eine Aktion nicht einfach rückgängig gemacht werden kann. Fehlt eine Risikoangabe ganz, stuft das System sicherheitshalber auf Stufe 3 hoch.

## 3. Warum Python, JSON, SQLite und eine statische Oberfläche
Ich wollte keinen offenen API-Schlüssel im Browser und keine Installations-Hürde beim Prüfen.
Deshalb läuft das gesamte Projekt mit reiner Python-Standardbibliothek und trennt die Aufgaben sauber.
Die Datei `rules.py` enthält nur reine Entscheidungsregeln inklusive serverseitiger Werkzeug-Risikotabelle, Mandanten-Allowlist, 12-Stunden-Budget-Cooldown, De-Indexierungs-Schutz und KPI-Berechnung.
Die Datei `handoff.py` versiegelt Freigaben mit kanonischem JSON, SHA-256, HMAC-SHA256, Ablaufzeit und State-Witness-Hash gegen nachträgliche Änderungen.
Die Dateien `gate_core.py`, `gate_server.py` und `demo_connector.py` bilden das lokale HTTP- und SQLite-Durchsetzungs-Gate mit getrennten Rollen-Tokens, Inhalts-Hash-Sperre, atomarem Einmal-Verbrauch in der Demo-Datenbank und hash-verkettetem `audit.jsonl` mit Integritätsprüfung.
Die Datei `eval_check.py` prüft 49 feste Prüffälle inklusive Positiv- und Negativ-Pärchen, Server-Risiko, Case-Normalisierung, Idempotenz-Konflikt, Rollentrennung in beide Richtungen, Frist und Zielsystem bei der Freigabe, 30 paralleler Anfragen, Audit-Hash-Kette, automatischer Karten-Vorprüfungen, Live-Lage-Satz und KPI-Berechnung.
Die Datei `generate_data.py` erzeugt parallel das statische JSON für `index.html`, damit die Oberfläche auf GitHub Pages jederzeit ohne Server sofort klickbar bleibt.

## 4. Datenqualität, Observe Mode und ehrlicher Outer Loop
In Berichten trenne ich fehlende Daten streng von einer echten Null. Fällt eine Schnittstelle drei Tage aus, steht im Bericht ausdrücklich, dass Daten fehlen, statt einen falschen Einbruch zu behaupten.
Jede Freigabe wandert mit Diff, Zeitpunkt und Notiz ins Protokoll und erhält eine automatische Wiedervorlage nach 7 oder 14 Tagen. Diese kurze Nachprüfung nutze ich bewusst als Schadens- und Anomalie-Frühwarnung (Tracking-Ausfall, Indexierungsverlust, Budget-Ausreißer) und nicht als blinden Kausal-Erfolgsbeweis. Kein Sprachmodell darf deshalb `rules.py` automatisch umschreiben.
Auf den Karten stehen roher Diff, Vorab-Prüfung (`validate_only`) und harte Zahlen absichtlich vor der Empfehlung des Agenten, damit überzeugende Prosa niemanden zum blinden Abnicken verleitet.
Neue Automatik-Regeln schalte ich nie blind live. Sie fahren zuerst im Observe Mode auf Stufe 2 mit und schreiben still ihr Schatten-Urteil an jede Karte. Erst bei 20 von 20 Übereinstimmungen ohne Abweichung schlägt das Cockpit die Scharfschaltung auf Stufe 1 vor. Tritt später im Sammelbericht ein echter Fehler auf, zieht eine gezielte Notbremse nur diese eine Regel zurück auf Stufe 2 und legt einen neuen Vorfall-Prüffall an, während alle Nachbar-Regeln ungestört weiterlaufen.

## 5. Entwicklung in vier Ausbaustufen und was bewusst fehlt
Ich habe das Cockpit absichtlich in vier klaren Ausbaustufen aufgebaut statt alles auf einmal zu mischen. Version 1 legte das Grundgerüst mit den drei Risikostufen, Fail-Closed auf Stufe 3, 17 Prüffällen, Diff und 7-Tage-Nachprüfung. In Version 2 kamen nach dem eigenen Durchklicken der Observe Mode, die gezielte Notbremse im Sammelbericht, Freigaben mit Auflage, das 4-Tabellen-Modell und 5 weitere Prüffälle dazu. In Version 3 schloss ich die Durchsetzungs-Lücke durch das kryptografische HMAC-Gate (`handoff.py`), das lokale HTTP- und SQLite-Gate (`gate_core.py`, `gate_server.py`, `demo_connector.py`), vier Agentur-Schutzregeln und eine sichtbare GitHub-Actions-Prüfung.
In Version 4 habe ich das gesamte Cockpit nach einem unabhängigen Gegen-Review mit Claude Opus 5.5 gehärtet und geschärft. Neu dazugekommen sind die serverseitige Risiko-Ableitung je Werkzeug, die Inhalts-Hash-Sperre, das hash-verkettete Audit-Log inklusive abgewiesener Anfragen, der Parallelitäts-Test mit 30 gleichzeitigen HTTP-Anfragen, vier aus dem 30-Tage-Demo-Protokoll berechnete Cockpit-KPIs mit Woche-3-Knick, ein 1-Satz-Lage-Blick ganz oben, fallspezifische Vorprüfungen, ein einheitlicher Pull-Request-Verlauf über alle Ansichten, acht Stufe-1-Aufgaben im Sammelbericht sowie eine ruhige Oberfläche ohne gestapelte Balken. Jeder Protokoll-Eintrag hält Entscheidung, Begründung und Nachprüfung fest, ähnlich wie ein kleines ADR für Marketing-Freigaben.
Neue Sprachmodelle teste ich nicht über abstrakte Benchmarks, sondern an echten, isolierten Aufgaben. Ich habe Stufen, Regeln und Prüffälle festgelegt, den Code mit Google Gemini 4 Neon umgesetzt, durch 49 feste Python-Prüffälle und 14 lokale HTTP-Szenarien abgesichert und unabhängig mit Claude Opus 5.5 gegenprüfen lassen. Die Funde aus dem Gegen-Review habe ich direkt in Version 4 behoben. So bleibe ich unabhängig von einem einzelnen Anbieter und decke blinde Flecken früh auf.
Der Appetit je Version war vorher begrenzt: Version 1 eine Runde (17 Prüffälle), Version 2 zwei Runden (22), Version 3 drei Runden (35 Prüffälle und 13 Szenarien am Gate). Version 4 kam nach dem Gegen-Review dazu (49 Prüffälle und 14 Szenarien, Stand bei Version 4).
Bewusst weggelassen habe ich eigenes Enterprise-IAM, echte Produktions-API-Keys, Live-KI-Aufrufe im Browser und echte Kundendaten. Die Mandanten der Demo, ihre Pakete und ihre Messwerte sind frei erfunden. Eine Ausnahme kam später dazu, die aufgezeichnete Peec-Messung meiner eigenen App Loadcast.

## 6. So würde es im echten Betrieb weitergehen
Das bisherige System läuft bewusst schlank als statische Demo ohne offenen API-Schlüssel. Wenn ich dieses Cockpit im nächsten Schritt in den echten Betrieb überführen würde, sähe die Anbindung so aus.
Erstens schickt jeder Agent oder n8n-Ablauf seinen Vorschlag als festes JSON an einen eigenen Endpunkt. Dort prüft `rules.py` die Risikostufe und speichert offene Fälle in einer Datenbank.
Zweitens sendet das Cockpit nach einem Klick ein unterschriebenes Übergabe-JSON per Webhook an den ausführenden Agenten. Ein Beispiel dafür liegt im Protokoll unter jedem Eintrag. Erst mit diesem Signal darf eine Änderung live gehen.
Drittens prüft ein täglicher Zeitplan alle fälligen Wiedervorlagen, zieht die frischen Kennzahlen aus GA4, Ads oder der GEO-Messung und legt die Nachprüfung automatisch ins Cockpit.
Für Datenschutz und Sicherheit gilt dabei immer das Prinzip minimaler Rechte. Kein Agent erhält mehr Zugriff als nötig, jede Aktion wird protokolliert und Änderungen an Regeln laufen vor dem Livegang durch feste automatische Prüfungen.
Den dünnen MCP-Proxy gibt es inzwischen (`mcp_gate_proxy.py`, geprüft mit `test_mcp_proxy.py`). Geplant ist ein kleines Werkzeug, das alte Fälle im Schattenbetrieb noch einmal durchspielt. Das gibt es noch nicht.

## 7. Fünf Technik-Fragen für den Produktivbetrieb
Wer setzt die vier Risikofelder und was passiert bei neuen Werkzeugen? Kein Agent schätzt sein eigenes Risiko herunter. In `rules.py` ordnet eine feste Tabelle auf dem Server jedes Werkzeug seiner Mindest-Risikoklasse zu, zum Beispiel setzt `google_ads.set_budget` immer `kostet_geld` auf wahr. Der Agent darf ein Risiko höchstens nach oben eskalieren. Fehlt ein neues Werkzeug in der Tabelle, greift `rules.py` sicherheitshalber sofort mit Stufe 3.

Wie verhindert das System, dass ein Agent am Cockpit vorbei direkt live ändert? Nach dem Prinzip minimaler Rechte hat der planende Agent nur Leserechte und darf Vorschläge ins Cockpit schicken. Schreibrechte auf Google Ads, CMS oder Mail-Versand liegen ausschließlich beim nachgelagerten Ausführungs-Workflow, der erst nach dem freigegebenen Übergabe-JSON startet.

Was ersetzt im Betrieb die JSON-Datei und was passiert bei einem Doppelklick? Im Betrieb ersetzen vier PostgreSQL-Tabellen (`regeln`, `vorgaenge`, `nachpruefungen`, `vorfaelle_evals`) die lokale JSON-Datei. Jede Freigabe trägt eine eindeutige Vorgangs-ID, damit ein doppelter Klick oder ein wiederholter Webhook dieselbe Budget-Änderung nie zweimal ausführt.

| Tabelle | Zweck | Felder |
|---|---|---|
| `regeln` | Werkzeug, vier Risikofelder, Status (observe, aktiv, pausiert_nach_fehler) und Trefferzähler im Observe Mode | regel_id, werkzeug, risiko_felder, status, aktive_stufe, observe_treffer, schwelle |
| `vorgaenge` | Offene und entschiedene Karten mit Vorgangs-ID gegen Doppelklicks, Hash und optionaler Auflage | vorgangs_id, mandant_id, regel_id, stufe, schatten_urteil, entscheidung, auflage, freigegeben_von, fassung_hash |
| `nachpruefungen` | Nachprüfung nach 7 oder 14 Tagen, vorher gegen nachher je KPI | vorgangs_id, faellig_am, kpi_name, wert_vorher, wert_nachher, ergebnis |
| `vorfaelle_evals` | Fehler, Rücknahmen und Ablehnungen als neue Prüffälle. In der Demo ist das simuliert, es entsteht kein Test. | vorfall_id, regel_id, ursache, erwartete_stufe, erstellt_am |

Wie wächst Stufe 1 sicher und was passiert bei einem echten Fehler? Jede neue Automatik-Regel fährt zuerst im Observe Mode mit und wird erst nach 20 von 20 Treffern ohne Abweichung für Stufe 1 vorgeschlagen. Tritt später ein echter Fehler auf, stuft die Notbremse genau diese eine Regel zurück auf Stufe 2 und speichert den Fund als neuen Prüffall, während alle übrigen Stufe-1-Regeln weiterlaufen.

Warum ist die 7- oder 14-Tage-Nachprüfung eine Frühwarnung und kein automatischer Erfolgs-Optimizer? Kurzfristige 7-Tage-Zahlen beweisen bei Ads, SEO oder GEO noch keinen kausalen Erfolg, zeigen aber sofort akute Schäden wie Tracking-Ausfälle, Indexierungsverlust oder Budget-Ausreißer. Deshalb schreibt kein Sprachmodell blind `rules.py` um, sondern echte Fehler wandern als Positiv- und Negativ-Prüffall über einen Pull Request in `eval_check.py`.

