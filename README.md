# Freigabe-Cockpit

*Arbeitsprobe von Ole. Ein Gate, das Aktionen von KI-Agenten freigibt oder blockiert. Die Demo-Mandanten sind erfunden, der Reiter KI-Sichtbarkeit zeigt eine echte Peec-Messung der eigenen App Loadcast.*

## Auf einen Blick

KI-Agenten liefern schneller, als ein Mensch prüfen kann. Wer alles freigibt, stempelt am Ende nur noch. Mein Gate sortiert deshalb vor: Routine läuft allein, alles mit Außenwirkung wartet auf ein Ja, und ohne Ja führt der Agent nichts aus.

Ein Beispiel aus der Demo. Der Agent will das Tagesbudget einer Werbekampagne von 80 auf 140 Euro erhöhen. Das Gate hält den Vorschlag an. Ich sehe die Karte, schreibe einen Grund und gebe frei. Erst dann wird die Änderung einmal ausgeführt.

![Der Ablauf in fünf Schritten: Der Agent schlägt vor, das Gate stuft ein, ich gebe frei, Google Ads wird einmal aufgerufen, erledigt](docs/ablauf-kurz.png)

Begriffe, die unten vorkommen:
- **Gate**: das Programm zwischen Agent und Zielsystem. Nur was es durchlässt, wird ausgeführt.
- **Stufe**: wie riskant eine Aktion ist. Stufe 1 ist intern und umkehrbar, Stufe 2 braucht einen Klick, Stufe 3 einen Klick mit Begründung (`rules.py`, `bewerte_risiko`).
- **Ticket**: der Beleg für mein Ja. Das Gate stellt ihn aus, er ist fälschungssicher signiert und gilt für genau eine Ausführung.
- **Mandant**: ein Kunde, für den der Agent arbeitet.
- **Allowlist**: die Liste der erlaubten Mandanten. Alles andere wird abgewiesen.

![Ein Vorschlag des Agenten wartet in der Live-Ansicht auf meine Freigabe](docs/politur-bilder/nachher-1440-live-4-wartet.png)

### Was der Agent nicht darf

Das gilt unter einer Voraussetzung: Der Agent erreicht das Gate nur über den MCP-Proxy und läuft unter einem eigenen Unix-Benutzer oder in einem eigenen Container. Liefe er mit Shell unter demselben Benutzer wie das Gate, könnte er die Tokens aus `/proc/<pid>/environ` und die SQLite-Datei direkt lesen. Dann hilft keine der Regeln unten. Die Tokens kommen aus der Umgebung (`GATE_AGENT_TOKEN`, `GATE_REVIEWER_TOKEN`, `GATE_EXECUTOR_TOKEN`, `GATE_HMAC_SECRET`, `GATE_AUDIT_SECRET`). Fehlt eins, startet das Gate nicht, außer mit `GATE_DEMO=1`. Die Demo-Tokens sind öffentlich und nur für den lokalen Test.

Hinter jeder Zeile steht die Stelle im Code.

- Er gibt nichts selbst frei. Nur ein Reviewer-Token darf entscheiden, ein Agent bekommt 403 (`gate_core.py`, `entscheide_proposal`).
- Er schreibt nichts ohne Ticket. Ein Schreibaufruf ohne Freigabe-Ticket wird mit 403 abgewiesen (`gate_core.py`, `fuehre_aus`).
- Er nutzt ein Ticket nur einmal. Beim Einlösen wird es verbraucht, ein zweites Senden ergibt 409 (`gate_core.py`, `fuehre_aus`, atomarer Verbrauch in `approvals.consumed_at`).
- Er schickt nur Werte, die sich nach RFC 8785 (JCS) kanonisieren lassen: Text, Ganzzahl bis ±(2^53 - 1), Wahrheitswert, null, Listen, Objekte. Kommazahlen und größere Zahlen ergeben 400 (`handoff.py`, `pruefe_jcs_teilmenge`). Ein Tagesbudget über 10.000 EUR ergibt 400 (`rules.py`, `BUDGET_MAX_EUR`).
- Er ändert den Inhalt nach der Freigabe nicht mehr. Weicht ein Parameter vom Siegel ab, stoppt das Gate (`handoff.py`, `pruefe_ticket`, Vergleich von `payload_hash`).
- Er ändert nichts, wenn sich das Zielsystem inzwischen verändert hat. Das Gate bricht dann ab (`handoff.py`, `pruefe_ticket`, Vergleich von `state_witness_hash`).
- Er benutzt kein Werkzeug, das nicht in der festen Liste steht. Unbekannte Werkzeuge und Zusatzfelder werden als fehlerhafte Anfrage (400) zurückgegeben (`rules.py`, `pruefe_werkzeug_args`).
- Er stuft ein Risiko nicht herunter. Der Server legt die Stufe fest, der Agent darf sie nur erhöhen (`rules.py`, `bestimme_server_risikofaktoren`).
- Er arbeitet nur für Mandanten auf der Allowlist. Jeder andere Mandant wird mit 403 abgewiesen (`gate_core.py`, `DEFAULT_ERLAUBTE_MANDANTEN`; `rules.py`, `pruefe_mandanten_allowlist`).
- Er ändert ein Google-Ads-Budget nicht öfter als alle zwölf Stunden (`rules.py`, `pruefe_ads_budget_cooldown`).
- Er legt einen abgelehnten Vorschlag nicht noch einmal vor, auch nicht unter neuer ID. Die Sperre gilt über den Inhalts-Hash. Unsichtbare Zeichen und gleich aussehende Buchstaben aus dem kyrillischen oder griechischen Alphabet ändern ihn nicht (`gate_core.py`, `_sperrgrund_in_conn`; `rules.py`, `erzeuge_sperr_hash`, `sperr_form`).
- Er schickt keinen Bericht an eine fremde Adresse und legt keinen Entwurf außerhalb von `entwurf/` an. Jeder Mandant hat seine Empfängerliste (`rules.py`, `pruefe_ziel`, `REPORT_EMPFAENGER`).
- Er versteckt keinen Vorschlag hinter vielen anderen. Ab 50 offenen Vorschlägen je Mandant, ab 40 offenen eines Agenten je Mandant und ab 30 Vorschlägen pro Minute kommt 429. Die Liste wechselt reihum zwischen Agenten, so drängt ein Agent die anderen nicht nach hinten (`gate_core.py`, `MAX_OFFENE_JE_AGENT`; `gate_server.py`, `liste_offene_proposals`).
- Er ändert die Karte nicht nach dem Anzeigen. Freigeben geht nur mit dem `display_hash` der gezeigten Karte, sonst 409. Der Hash steht im signierten Ticket (`rules.py`, `berechne_display_hash`).
- Er bestimmt nicht, was die Karte zeigt. Die Karte kommt aus dem Werkzeug-Schema, Ziel zuerst. Unsichtbare Zeichen, Bidi-Steuerzeichen und überlange Felder weist das Gate ab (`rules.py`, `baue_karte`, `pruefe_feldtext`).
- Er führt nichts selbst aus, auch nicht mit einem gültigen Ticket. Ausführen darf nur die Rolle `executor`, der Worker nach dem Klick. Auch der Reviewer, der freigibt, führt nicht selbst aus (`gate_core.py`, `fuehre_aus`).
- Er liest das Gate nicht über eine fremde Seite. Host und Origin werden auch bei GET geprüft (`gate_server.py`, `_herkunft_ok`).
- Er hebt keinen Not-Aus auf. Ein Reviewer hält mit Grund alle Freigaben und Ausführungen auf einmal an, bis ein Reviewer ihn mit Grund aufhebt. Neue Vorschläge kommen weiter an und warten, Vorgänge mit unklarem Ausgang bleiben unberührt. Der Zustand liegt in SQLite und übersteht einen Neustart, beide Schritte stehen in der Audit-Kette. Agent und Worker bekommen 403, Freigaben und Ausführungen 423 (`gate_core.py`, `loese_not_aus`, `hebe_not_aus_auf`; `gate_server.py`, `/v1/not-aus`). Der MCP-Proxy hält nur das Agent-Token und bietet ihn nicht an.
- Hängt ein Vorgang auf `ESCALATED_MANUAL`, klärt ihn ein Mensch mit Begründung (`gate_core.py`, `klaere_manuell`). Wie jeder Angriff abläuft, steht in [ANGRIFFE.md](ANGRIFFE.md).

### Grenzen

- Das Gate läuft mit SQLite auf einem Rechner und hört nur auf 127.0.0.1 (`gate_server.py`, `erstelle_server`, `main`). Mehrere Server sind nicht vorgesehen.
- Das Zielsystem ist simuliert und liegt in derselben Datenbank (`gate_core.py`, `_init_db`, `_schreibe_simuliertes_ziel`). Es gibt keinen Anschluss an echtes Google Ads oder ein echtes CMS.
- Mandanten, Kampagnen und Zahlen sind erfunden. Eine Ausnahme ist der Reiter KI-Sichtbarkeit. Er zeigt eine aufgezeichnete Messung meiner eigenen App, wie oft KI-Antworten sie nennen.
- Ohne eigene Umgebungsvariablen startet das Gate nur mit `GATE_DEMO=1`, dann mit öffentlichen Demo-Tokens (`gate_server.py`, `main`). Sie taugen nur für den lokalen Test.
- Ein umformulierter Text gilt als neuer Vorschlag. Die Sperre erkennt denselben Inhalt, nicht denselben Sinn. Er liegt dann wieder beim Reviewer.
- Kennungen wie ein Seitenname dürfen noch Buchstaben aus anderen Schriften enthalten ([ANGRIFFE.md](ANGRIFFE.md), Punkt 13).
- Stufe 1 stellt bisher kein Ticket aus. Die automatische Ausführung zeigt nur die Klick-Demo.
- `modell_gate.py` spielt eine vereinfachte Nachbildung des Gates durch, nicht den echten Code. Es zählen die festen Tests.
- Die Klick-Oberfläche prüfen `klick_test.py` und `tour_test.py`. Auch `test_browser.py` (Schadcode auf /live, Laden bei schlechter Verbindung) braucht Chromium. Alle drei laufen nicht in der CI, dort läuft `test_peec.py --ohne-browser` und zählt die zwei Browser-Prüfungen als nicht geprüft (`.github/workflows/ci.yml`).
- `gate_core.py` bleibt eine große Klasse. `erstelle_proposal`, `entscheide_proposal` und `fuehre_aus` sind noch nicht in benannte Schritte zerlegt. Gemeinsame Teile liegen schon in `_abweisen`, `_offen_gleicher_inhalt` und `_sperrgrund_in_conn`.
- Getestet ist, was in den Testdateien steht. Mehr behaupte ich nicht.

### Starten und testen

```
python eval_check.py
GATE_DEMO=1 python gate_server.py
```

Der erste Befehl prüft 49 Fälle und meldet am Ende, ob alle bestanden sind (Exit 0). Der zweite startet das Gate. Danach öffnest du `http://127.0.0.1:8787/live`. Die Schritte mit Agent stehen weiter unten. Die CI läuft mit Python 3.12.

## Im Detail

- Das Audit-Log ist mit eigenem Schlüssel verkettet (HMAC-SHA256, `GATE_AUDIT_SECRET`), der Anker am Ende ist mit demselben Schlüssel signiert. Ein Log mit Einträgen ohne Anker ist ungültig. Wer nur eine der beiden Dateien ändert, kürzt oder löscht, fällt auf. Wer beide löscht, ein älteres Paar zurückspielt oder den Schlüssel hat, fällt nicht auf.
- Eine Ablehnung gilt beim Anlegen, beim Freigeben und beim Ausführen, auch gegen ein schon ausgestelltes Ticket (403 `content_blocked`, `test_sperre.py`).
- Kommt beim Ausführen keine klare Antwort, steht der Vorgang auf `OUTCOME_UNKNOWN`, ohne Neuversuch, bis ein reiner Lese-Abgleich ihn klärt (`test_ausgang.py`). Alle Zustände stehen in [ZUSTAENDE.md](ZUSTAENDE.md).
- Weil das simulierte Zielsystem in derselben Datenbank liegt, greift der Einmal-Verbrauch dort atomar. Ein echter externer Aufruf bräuchte zusätzlich einen Rückweg, der Fehler protokolliert und bei Bedarf zurückrollt.
- `python testlauf.py` führt alle Testreihen außer `test_browser.py` aus. `python pruefe_modell.py` prüft, dass das Modell hält und seine absichtlich gebrochenen Varianten verletzen.
- `python generate_data.py` schreibt die Daten für `index.html`. Im Browser liegt kein API-Schlüssel.
- Die Peec-Messung meiner App Loadcast ist aufgezeichnet (`data/peec`, `peec_connector.py`, nur lesende Werkzeuge). Ausgeführt wird davon nichts (`test_peec.py`).
- Wie ich vor der ersten Zeile Code gedacht und entschieden habe, steht in [docs/BAUWEG.md](docs/BAUWEG.md).

## Lokal mit echtem Agenten testen (MCP + `/live`)

1. Gate starten: `GATE_DEMO=1 python gate_server.py` (läuft lokal auf `http://127.0.0.1:8787`).
2. Live-Freigabe im Browser öffnen: `http://127.0.0.1:8787/live` und das Reviewer-Token eingeben (bei `GATE_DEMO=1` das öffentliche Demo-Token aus `gate_core.py`, sonst den Wert aus `GATE_REVIEWER_TOKEN`).
3. MCP-Proxy (`mcp_gate_proxy.py`, nur `AGENT_TOKEN`, 100 % Standardbibliothek) in Claude Code einhängen:
   `claude mcp add freigabe-gate -- python mcp_gate_proxy.py`
4. Im Agenten eine Budget-Änderung vorschlagen lassen (z. B. `alpenblick-hotel` / `skiurlaub-tirol` auf `140` EUR) → Karte erscheint unter `/live` → nach Begründung und Klick führt der Python-Worker das Ticket einmalig aus (`python test_mcp_proxy.py` prüft diesen Durchstich automatisch).
