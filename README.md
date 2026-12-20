# Freigabe-Cockpit

*Arbeitsprobe von Ole. Ein Gate, das Aktionen von KI-Agenten freigibt oder blockiert. Die Demo-Mandanten sind erfunden, der Reiter KI-Sichtbarkeit zeigt eine echte Peec-Messung der eigenen App Loadcast.*

## Auf einen Blick

KI-Agenten liefern schneller, als ein Mensch prüfen kann. Wer alles freigibt, stempelt am Ende nur noch. Mein Gate sortiert deshalb vor: Routine läuft allein, alles mit Außenwirkung wartet auf ein Ja, und ohne Ja führt der Agent nichts aus.

Ein Beispiel aus der Demo. Der Agent will das Tagesbudget einer Werbekampagne von 80 auf 150 Euro erhöhen. Das Gate hält den Vorschlag an. Ich sehe die Karte, schreibe einen Grund und gebe frei. Erst dann wird die Änderung einmal ausgeführt.

![Der Ablauf in fünf Schritten: Der Agent schlägt vor, das Gate stuft ein, ich gebe frei, Google Ads wird einmal aufgerufen, erledigt](docs/ablauf-kurz.png)

Begriffe, die unten vorkommen:
- **Gate**: das Programm zwischen Agent und Zielsystem. Nur was es durchlässt, wird ausgeführt.
- **Stufe**: wie riskant eine Aktion ist. Stufe 1 ist intern und umkehrbar, Stufe 2 braucht einen Klick, Stufe 3 einen Klick mit Begründung (`rules.py:233-298`).
- **Ticket**: der Beleg für mein Ja. Das Gate stellt ihn aus, er ist fälschungssicher signiert und gilt für genau eine Ausführung.
- **Mandant**: ein Kunde, für den der Agent arbeitet.
- **Allowlist**: die Liste der erlaubten Mandanten. Alles andere wird abgewiesen.

![Ein Vorschlag des Agenten wartet in der Live-Ansicht auf meine Freigabe](docs/politur-bilder/nachher-1440-live-4-wartet.png)

### Was der Agent nicht darf

Hinter jeder Zeile steht die Stelle im Code.

- Er gibt nichts selbst frei. Nur ein Reviewer-Token darf entscheiden, ein Agent bekommt 403 (`gate_core.py:935-947`).
- Er schreibt nichts ohne Ticket. Ein Schreibaufruf ohne Freigabe-Ticket wird mit 403 abgewiesen (`gate_core.py:1339-1353`).
- Er nutzt ein Ticket nur einmal. Beim Einlösen wird es verbraucht, ein zweites Senden ergibt 409 (`gate_core.py:1430-1436`, `gate_core.py:1473`).
- Er ändert den Inhalt nach der Freigabe nicht mehr. Weicht ein Parameter vom Siegel ab, stoppt das Gate (`handoff.py:215-223`).
- Er ändert nichts, wenn sich das Zielsystem inzwischen verändert hat. Das Gate bricht dann ab (`handoff.py:225-231`).
- Er benutzt kein Werkzeug, das nicht in der festen Liste steht. Unbekannte Werkzeuge und Zusatzfelder werden als fehlerhafte Anfrage (400) zurückgegeben (`rules.py:178-184`, `gate_core.py:619-630`).
- Er stuft ein Risiko nicht herunter. Der Server legt die Stufe fest, der Agent darf sie nur erhöhen (`rules.py:209-230`).
- Er arbeitet nur für Mandanten auf der Allowlist. Jeder andere Mandant wird mit 403 abgewiesen (`gate_core.py:45`, `gate_core.py:659-672`).
- Er ändert ein Google-Ads-Budget nicht öfter als alle zwölf Stunden (`gate_core.py:766-782`, `rules.py:531-559`).
- Er legt einen abgelehnten Vorschlag nicht noch einmal vor, auch nicht unter neuer ID. Die Sperre gilt über den Inhalts-Hash (`gate_core.py:545-553`, `gate_core.py:712-732`).
- Er schickt keinen Bericht an eine fremde Adresse und legt keinen Entwurf außerhalb von `entwurf/` an. Jeder Mandant hat seine Empfängerliste (`rules.py:143-161`).
- Er versteckt keinen Vorschlag hinter vielen anderen. Ab 50 offenen Vorschlägen je Mandant und ab 30 Vorschlägen pro Minute kommt 429 (`gate_core.py:56-58`, `gate_core.py:847`).
- Er bestimmt nicht, was die Karte zeigt. Die Karte kommt aus dem Werkzeug-Schema, Ziel zuerst. Unsichtbare Zeichen, Bidi-Steuerzeichen und überlange Felder weist das Gate ab (`rules.py:102-140`).
- Er führt nichts selbst aus, auch nicht mit einem gültigen Ticket. Ausführen darf nur der Reviewer-Weg (`gate_core.py:1323`).
- Er liest das Gate nicht über eine fremde Seite. Host und Origin werden auch bei GET geprüft (`gate_server.py:821`, `gate_server.py:907`).
- Hängt ein Vorgang auf `ESCALATED_MANUAL`, klärt ihn ein Mensch mit Begründung (`gate_core.py:1639`). Wie jeder Angriff abläuft, steht in [ANGRIFFE.md](ANGRIFFE.md).

### Grenzen

- Das Gate läuft mit SQLite auf einem Rechner und hört nur auf 127.0.0.1 (`gate_server.py:734`, `gate_server.py:1130`). Mehrere Server sind nicht vorgesehen.
- Das Zielsystem ist simuliert und liegt in derselben Datenbank (`gate_core.py:162`, `gate_core.py:1537`). Es gibt keinen Anschluss an echtes Google Ads oder ein echtes CMS.
- Mandanten, Kampagnen und Zahlen sind erfunden. Eine Ausnahme ist der Reiter KI-Sichtbarkeit. Er zeigt eine aufgezeichnete Messung meiner eigenen App, wie oft KI-Antworten sie nennen.
- Ohne eigene Umgebungsvariablen gelten öffentliche Demo-Tokens (`gate_server.py:1127-1128`). Sie taugen nur für den lokalen Test.
- Stufe 1 stellt bisher kein Ticket aus. Die automatische Ausführung zeigt nur die Klick-Demo.
- `modell_gate.py` spielt eine vereinfachte Nachbildung des Gates durch, nicht den echten Code. Es zählen die festen Tests.
- Die Klick-Oberfläche prüfen `klick_test.py` und `tour_test.py`. Auch `test_browser.py` (Schadcode auf /live) braucht Chromium. Alle drei laufen nicht in der CI (`.github/workflows/ci.yml`).
- Getestet ist, was in den Testdateien steht. Mehr behaupte ich nicht.

### Starten und testen

```
python eval_check.py
python gate_server.py
```

Der erste Befehl prüft 49 Fälle und meldet am Ende, ob alle bestanden sind (Exit 0). Der zweite startet das Gate. Danach öffnest du `http://127.0.0.1:8787/live`. Die Schritte mit Agent stehen weiter unten. Die CI läuft mit Python 3.12.

## Im Detail

Wenn KI-Agenten liefern, wird das Prüfen zum Engpass. Ich habe dieses kleine Demo-Cockpit gebaut, um sichere Routine im Sammelbericht zu bündeln und echte Risiken sauber freizugeben.
Das Python-Skript `rules.py` leitet die Mindest-Risikostufe serverseitig aus dem Werkzeug ab, trennt jede Aktion in drei Risikostufen, prüft Mandanten-Allowlist, 12-Stunden-Ads-Cooldown, De-Indexierungs-Risiken und neue Automatik-Regeln zuerst im Observe Mode, zieht bei Fehlern eine gezielte Notbremse je Einzelregel, markiert fehlende Daten sauber statt sie als 0 auszugeben und sperrt abgelehnte Vorschläge dauerhaft über ihren Inhalts-Hash.
Alle 49 automatischen Prüffälle laufen ohne Zusatzpakete über `python eval_check.py`, und `python demo_connector.py` startet das lokale HTTP- und SQLite-Durchsetzungs-Gate (`handoff.py`, `gate_core.py`, `gate_server.py`) und prüft 14 lokale Sicherheits-Szenarien inklusive HMAC-Siegel, TOCTOU, Replay, 30 gleichzeitiger Anfragen, Ablaufzeit, State-Witness und hash-verkettetem Audit-Log mit Integritätsprüfung.
Stufe 1 heißt im lokalen Gate nur „automatisch freigegeben“: Das Gate stellt dafür bewusst noch kein Ausführungs-Ticket aus, die automatische Ausführung zeigt bisher nur die Klick-Demo. `python test_review_funde.py` prüft zusätzlich die Funde aus einem strengen Senior-Review. Eine Ablehnung gilt im Gate immer: beim Anlegen, beim Freigeben (auch nach einem Edit, auf den endgültigen Inhalt) und beim Ausführen, auch gegen ein schon ausgestelltes Ticket (Antwort 403 `content_blocked`). `python test_sperre.py` hält die gefundenen Abläufe als feste Fälle fest. `python modell_gate.py` spielt ein kleines Modell von Vorschlag, Ticket und Sperre in allen Reihenfolgen bis Tiefe 6 durch und prüft sechs Regeln (unter anderem: gesperrter Inhalt wird nie freigegeben oder gesendet, kein Zustandswechsel ohne Protokoll-Eintrag, nie zwei Schreibaufrufe pro Ticket). Es prüft das Modell, nicht den Code. Modell und Code können auseinanderlaufen, deshalb zählen die festen Tests. Die Zustände von Vorschlag, Ticket, Sperre, Protokoll und Ausgang stehen kurz in [ZUSTAENDE.md](ZUSTAENDE.md). Kommt beim Ausführen keine klare Antwort, steht der Vorgang auf `OUTCOME_UNKNOWN`, ohne Neuversuch, bis ein reiner Lese-Abgleich ihn klärt (`python test_ausgang.py`). `python pruefe_modell.py` prüft, dass das Modell normal hält und seine absichtlich gebrochenen Varianten wirklich verletzen. `python test_protokoll.py` prüft das Verwerfen mit dem Menschen im Protokoll, das Ablehnen nach Fristende und den Absturz zwischen Speichern und Protokoll (Outbox, Abgleich beim Start).
In dieser Demo liegt das simulierte Zielsystem in derselben SQLite-Datenbank, weshalb der Einmal-Verbrauch dort atomar greift. Im echten Betrieb mit einem externen Aufruf an Google Ads oder n8n braucht es zusätzlich einen klaren Rückweg, der fehlgeschlagene Aufrufe als Fehler protokolliert, nicht still wiederholt und bei Bedarf sauber zurückrollt.
Jeder Protokoll-Eintrag hält Entscheidung, Begründung und Nachprüfung fest, ähnlich wie ein kleines ADR für Marketing-Freigaben.
Ohne gesetzte Umgebungsvariablen `GATE_AGENT_TOKEN`, `GATE_REVIEWER_TOKEN` und `GATE_HMAC_SECRET` gelten die öffentlichen Demo-Werte, die ausschließlich für den lokalen Test gedacht sind.
Parallel schreibt `python generate_data.py` das statische JSON für die sofort klickbare Oberfläche `index.html`, ganz ohne offenen API-Schlüssel im Browser.
Alle Mandanten, Pakete, Zahlen, Vorprüfungs-Laufzeiten und 30-Tage-Protokoll-Einträge in dieser Demo sind erfunden, und die vier Cockpit-Kennzahlen werden direkt aus diesem Demo-Protokoll berechnet.
Eine Ausnahme: Der Reiter KI-Sichtbarkeit zeigt eine echte, aufgezeichnete Messung der eigenen App Loadcast mit Peec AI (`peec_connector.py`, `peec_pipeline.py`, nur lesende Werkzeuge, Replay aus `data/peec`). Die Vorschläge daraus, die ein Ja brauchen, liegen als Karten mit der Marke „Echte Daten, Loadcast“ unter Offene Freigaben, neben den Demo-Karten. Die Stufen rechnet das Cockpit, ausgeführt wird nichts. `python test_peec.py` prüft diesen Teil.
Wie ich vor der ersten Zeile Code gedacht und entschieden habe, habe ich kurz in [docs/BAUWEG.md](docs/BAUWEG.md) aufgeschrieben.

## Lokal mit echtem Agenten testen (MCP + `/live`)

1. Gate starten: `python gate_server.py` (läuft lokal auf `http://127.0.0.1:8787`).
2. Live-Freigabe im Browser öffnen: `http://127.0.0.1:8787/live` und das Demo-Reviewer-Token (`demo-reviewer-approver-token-99`) eingeben.
3. MCP-Proxy (`mcp_gate_proxy.py`, nur `AGENT_TOKEN`, 100 % Standardbibliothek) in Claude Code einhängen:
   `claude mcp add freigabe-gate -- python mcp_gate_proxy.py`
4. Im Agenten eine Budget-Änderung vorschlagen lassen (z. B. `alpenblick-hotel` / `skiurlaub-tirol` auf `120` EUR) → Karte erscheint unter `/live` → nach Begründung und Klick führt der Python-Worker das Ticket einmalig aus (`python test_mcp_proxy.py` prüft diesen Durchstich automatisch).
