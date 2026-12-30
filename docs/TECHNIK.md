# Freigabe-Cockpit, die Technik

Die kurze Fassung steht in der [README](../README.md). Hier steht jede Regel mit der Stelle im Code, dazu alle Grenzen und Tests. Die Demo-Mandanten sind erfunden, der Reiter KI-Sichtbarkeit zeigt eine echte Peec-Messung meiner eigenen App Loadcast.

Begriffe, die unten vorkommen:
- **Gate**: das Programm zwischen Agent und Zielsystem. Nur was es durchlässt, wird ausgeführt.
- **Stufe**: wie riskant eine Aktion ist. Stufe 1 ist intern und umkehrbar und wird erst nach 20 fehlerfreien Fällen und einem Klick ohne Freigabe vermerkt (ausgeführt wird dort nichts, siehe Grenzen), Stufe 2 braucht einen Klick, Stufe 3 einen Klick mit Begründung (`rules.py`, `bewerte_risiko`).
- **Ticket**: der Beleg für mein Ja. Das Gate stellt ihn aus, er ist fälschungssicher signiert und gilt für genau eine Ausführung.
- **Mandant**: ein Kunde, für den der Agent arbeitet.
- **Allowlist**: die Liste der erlaubten Mandanten. Alles andere wird abgewiesen.

![Ein Vorschlag des Agenten wartet in der Live-Ansicht auf meine Freigabe](politur-bilder/nachher-1440-live-4-wartet.png)

### Was der Agent nicht darf

Das gilt unter einer Voraussetzung: Der Agent erreicht das Gate nur über den MCP-Proxy und läuft unter einem eigenen Unix-Benutzer oder in einem eigenen Container. Liefe er mit Shell unter demselben Benutzer wie das Gate, könnte er die Tokens aus `/proc/<pid>/environ` und die SQLite-Datei direkt lesen. Dann hilft keine der Regeln unten. Die Tokens kommen aus der Umgebung (`GATE_AGENT_TOKEN`, `GATE_REVIEWER_TOKEN`, `GATE_EXECUTOR_TOKEN`, `GATE_HMAC_SECRET`, `GATE_AUDIT_SECRET`). Fehlt eins, startet das Gate nicht, außer mit `GATE_DEMO=1`. Die Demo-Tokens sind öffentlich und nur für den lokalen Test.

Hinter jeder Zeile steht die Stelle im Code.

- Er gibt nichts selbst frei. Nur ein Reviewer-Token darf entscheiden, ein Agent bekommt 403 (`gate_core.py`, `entscheide_proposal`).
- Er schreibt nichts ohne Ticket. Ein Schreibaufruf ohne Freigabe-Ticket wird mit 403 abgewiesen (`gate_core.py`, `fuehre_aus`).
- Er nutzt ein Ticket nur einmal. Beim Einlösen wird es verbraucht, ein zweites Senden ergibt 409. Ein verworfenes Ticket ergibt auch 409, mit eigenem Grund (`gate_core.py`, `fuehre_aus`, atomarer Verbrauch in `approvals.consumed_at`).
- Er schickt nur Werte, die sich nach RFC 8785 (JCS) kanonisieren lassen: Text, Ganzzahl bis ±(2^53 - 1), Wahrheitswert, null, Listen, Objekte. Kommazahlen und größere Zahlen ergeben 400 (`handoff.py`, `pruefe_jcs_teilmenge`). Ein Tagesbudget über 10.000 EUR ergibt 400 (`rules.py`, `BUDGET_MAX_EUR`).
- Er ändert den Inhalt nach der Freigabe nicht mehr. Weicht ein Parameter vom Siegel ab, stoppt das Gate (`handoff.py`, `pruefe_ticket`, Vergleich von `payload_hash`).
- Er ändert an einer Kampagne nichts, wenn sie sich inzwischen verändert hat. Das Gate bricht dann ab (`handoff.py`, `pruefe_ticket`, Vergleich von `state_witness_hash`).
- Er schickt keine falsche Aussage über das Zielsystem an mir vorbei. Schreibt er „diese Kampagne gibt es nicht“, „gibt es“ oder „das Budget ist 80“ in das Feld `behauptungen`, liest das Gate selbst nach. Stimmt es nicht, kommt 409 und keine Karte. Beim Freigeben und direkt vor dem Schreiben liest es noch einmal nach. Kann es nicht nachlesen, steht „Nicht geprüft“ auf der Karte. Als Quelle gelten nur `google_ads` und `cms`, jede andere Schreibweise ergibt 400 (`rules.py`, `QUELLEN`, `baue_pruefstand`; `test_behauptungen.py`).
- Er pausiert keine Kampagne, die es im Zielsystem nicht gibt (400). Das gilt von selbst für jedes neue Werkzeug, eine neue Kampagne anlegen kann nur `google_ads.set_budget`. Auch das geschieht nicht unbemerkt. Dann steht „gibt es noch nicht“ auf der Karte, auch wenn er es nicht erwähnt (`gate_core.py`, `_trockenlauf`).
- Er benutzt kein Werkzeug, das nicht in der festen Liste steht. Unbekannte Werkzeuge und Zusatzfelder werden als fehlerhafte Anfrage (400) zurückgegeben (`rules.py`, `pruefe_werkzeug_args`). Dasselbe gilt auf allen Wegen, auch für den Menschen: Jeder Weg kennt seine Felder, ein Textfeld nimmt nur Text, und `null` heißt nicht angegeben (`lies_anfrage`).
- Er stuft ein Risiko nicht herunter. Der Server legt die Stufe fest, der Agent darf sie nur erhöhen (`rules.py`, `bestimme_server_risikofaktoren`).
- Er arbeitet nur für Mandanten auf der Allowlist. Jeder andere Mandant wird mit 403 abgewiesen, beim Vorschlagen, Freigeben und Ausführen (`gate_core.py`, `DEFAULT_ERLAUBTE_MANDANTEN`; `rules.py`, `pruefe_mandanten_allowlist`).
- Er ändert ein Google-Ads-Budget nicht öfter als alle zwölf Stunden (`rules.py`, `pruefe_ads_budget_cooldown`). Eine Ausnahme: Nach einem falschen Ja darf er genau den Wert davor sofort vorschlagen, einmal je Änderung. Die Karte heißt dann „Korrektur“ und wartet wie jede andere auf einen Klick.
- Er legt einen abgelehnten Vorschlag nicht noch einmal vor, auch nicht unter neuer ID. Die Sperre gilt über den Inhalts-Hash. Unsichtbare Zeichen, andere Binde- und Gedankenstriche, die üblichen Anführungszeichen und die gängigen gleich aussehenden Buchstaben aus dem kyrillischen, griechischen und armenischen Alphabet ändern ihn nicht. Vollständig ist die Liste nicht: Ein Text mit einem „β“ statt „ß“ gilt als neu und landet noch einmal beim Menschen. Bei Kennungen und IDs zählen Groß und Klein gleich, bei jedem Feld und bei jedem Schritt, und `./seite` oder `seite/` nimmt das Gate gar nicht erst an (`gate_core.py`, `_sperrgrund_in_conn`, `_id_sperrschluessel`; `rules.py`, `erzeuge_sperr_hash`, `sperr_form`, `gleiche_kennung`).
- Er schickt keinen Bericht an eine fremde Adresse und legt keinen Entwurf außerhalb von `entwurf/` an. Jeder Mandant hat seine Empfängerliste (`rules.py`, `pruefe_ziel`, `REPORT_EMPFAENGER`).
- Er versteckt keinen Vorschlag hinter vielen anderen. Ab 50 offenen Vorschlägen je Mandant, ab 40 offenen eines Agenten je Mandant und ab 30 Vorschlägen pro Minute kommt 429. Die Liste wechselt reihum zwischen Agenten, so drängt ein Agent die anderen nicht nach hinten (`gate_core.py`, `MAX_OFFENE_JE_AGENT`; `gate_server.py`, `liste_offene_proposals`).
- Er ändert die Karte nicht nach dem Anzeigen. Freigeben geht nur mit dem `display_hash` der gezeigten Karte. Passt er nicht, kommt 409, fehlt er, kommt 400. Der Hash steht im signierten Ticket (`rules.py`, `berechne_display_hash`).
- Er bestimmt nicht, was die Karte zeigt. Die Karte kommt aus dem Werkzeug-Schema, Ziel zuerst. Unsichtbare Zeichen, Bidi-Steuerzeichen und überlange Felder weist das Gate ab, in jedem Feld und auf jeder Route (`test_eingaenge.py`). Eine Kennung wie Seite, Kampagne oder Empfänger darf nur aus a-z, A-Z, 0-9 und `. _ / @ + -` bestehen. Das gilt von selbst für jedes neue Textfeld, das nicht als Fließtext eingetragen ist (`FLIESSTEXT_FELDER`). Im Fließtext bleiben weicher Trennstrich, Emoji-Verbinder, Richtungsmarken und Zeilenumbruch erlaubt (`rules.py`, `baue_karte`, `pruefe_feldtext`).
- Er führt nichts selbst aus, auch nicht mit einem gültigen Ticket. Ausführen darf nur die Rolle `executor`, der Worker nach dem Klick. Auch der Reviewer, der freigibt, führt nicht selbst aus (`gate_core.py`, `fuehre_aus`).
- Er sieht nur eigene Vorschläge. Der Vorschlag eines anderen Agenten sieht für ihn aus wie nicht vorhanden (404), und ein `idempotency_key` gilt nur für den Agenten, der ihn schickt. Ablehnungen gelten für alle Agenten gemeinsam (`gate_server.py`, `lese_proposal_status`; `test_eingaenge.py`).
- Er liest das Gate nicht über eine fremde Seite. Host und Origin werden auch bei GET geprüft (`gate_server.py`, `_herkunft_ok`).
- Er hebt keinen Not-Aus auf. Ein Reviewer hält mit Grund alle Freigaben und Ausführungen auf einmal an, bis ein Reviewer ihn mit Grund aufhebt. Neue Vorschläge kommen weiter an und warten, Vorgänge mit unklarem Ausgang bleiben unberührt. Der Zustand liegt in SQLite und übersteht einen Neustart, beide Schritte stehen in der Audit-Kette. Agent und Worker bekommen 403, Freigaben und Ausführungen 423. Von den Entscheidungen geht im Not-Aus nur Ablehnen, eine neue Entscheidungsart ist damit von selbst angehalten (`gate_core.py`, `loese_not_aus`, `hebe_not_aus_auf`; `gate_server.py`, `/v1/not-aus`). Der MCP-Proxy hält nur das Agent-Token und bietet ihn nicht an.
- Hängt ein Vorgang auf `ESCALATED_MANUAL`, klärt ihn ein Mensch mit Begründung (`gate_core.py`, `klaere_manuell`). Abgleichen, Klären und Not-Aus haben in `/live` eigene Knöpfe (`test_live_knoepfe.py`, mit echten Klicks `test_browser.py`). Wie jeder Angriff abläuft, steht in [ANGRIFFE.md](../ANGRIFFE.md).
- Auch ein interner Schritt wartet zuerst auf einen Klick. Nach 20 Fällen, die ein Mensch unverändert freigegeben hat und die ohne Fehler durchliefen (Entwürfe werden hier nur protokolliert, es gibt kein CMS), kann ein Reviewer ihn in `/live` auf Stufe 1 stellen. Jede neue Ablehnung, Änderung oder gescheiterte Ausführung stellt ihn zurück, auch wenn die Freigabe dazu älter ist (`gate_core.py`, `_stufe1_stand`, `test_probelauf.py`). Läuft er allein, geht aus je zehn Fällen einer zufällig als Stichprobe an einen Menschen, der Agent erfährt nicht welcher. Ist sie noch ungesehen, wenn die nächsten zehn durch sind, wartet der nächste Fall wieder auf einen Klick (`_ziehe_stichprobe`).
- Ein Pflichtgrund hilft erst, wenn ihn später jemand liest. Sieben Tage nach einem Ja auf Stufe 3 zeigt `/live` ihn noch einmal, daneben was freigegeben wurde und was heute im Ziel steht. Die Frage ist nur, ob der Grund gestimmt hat, Ja oder Nein geht ins Protokoll, am Ziel ändert sich nichts. Höchstens einer am Tag und erst, wenn sonst nichts wartet (`_faelliger_rueckblick`).

### Grenzen

- Das Gate hält nur auf, was durch das Gate geht. Hat der Agent daneben einen eigenen Zugang zum Zielsystem, etwa einen Google-Ads-Connector mit Schreibrecht, ändert er das Budget dort direkt, ohne Karte und ohne Eintrag im Protokoll. Verhindern kann das nur die Rechtevergabe im Zielsystem: Schreibrecht für das Gate, höchstens Leserecht für den Agenten. Einen Abgleich, der Änderungen ohne Ticket im Zielsystem sucht, gibt es nicht.
- Das Gate schickt einen Vorschlag mit falschem altem Wert nur zurück, wenn der Agent diesen Wert in fester Form mitschickt. Sonst kommt die Karte zu mir. Sie zeigt den echten alten Wert aus dem Zielsystem, aufpassen muss ich dann selbst.
- In der Voreinstellung teilen sich alle Reviewer ein Konto, im Protokoll steht dann nur `account-team@agentur.example`. Es gibt keine Anmeldung je Person und kein Vier-Augen-Prinzip: Ein Klick genügt, auch auf Stufe 3, und wer freigibt, kann denselben Vorgang später auch klären. Eigene Tokens je Person sind möglich (letzter Punkt dieser Liste).
- Auch nach den zwei Minuten ist „nicht ausgeführt“ ein Schluss, kein Beweis. Kommt ein Aufruf noch später an, merkt das Gate es nicht. Dafür bräuchte jeder Aufruf eine Vorgangsnummer, die das Zielsystem kennt.
- Alle Fristen hängen an der Uhr dieses Rechners. Springt sie vor, sind die zwei Minuten sofort vorbei und der Abgleich schließt zu früh auf „nicht ausgeführt“. Springt sie zurück, gelten offene Vorschläge und Tickets um diesen Sprung länger. Die Zählung je Minute hält dann eher zu viel auf als zu wenig, und das Protokoll schreibt weiter.
- Solange ein Vorgang zu einer Kampagne ungeklärt ist, wartet dort alles andere, auch das Pausieren. Wer die Kampagne sofort anhalten muss, macht das im Zielsystem selbst.
- Antwortet das Ziel nie, bleibt ein Vorgang auf „Läuft noch“, bis das Gate neu startet. Ein echter Anschluss braucht dafür ein eigenes Zeitlimit.
- Das Gate prüft eine Aussage des Agenten nur, wenn sie eine feste Form hat und das Zielsystem die Antwort kennt. Heute sind das drei Aussagen über Google-Ads-Kampagnen. Ob es eine Webseite schon gibt, ob ein Text stimmt oder ob ein Budget sinnvoll ist, prüft es nicht. Dann steht „Nicht geprüft“ auf der Karte. Schreibt der Agent eine falsche Aussage in seine Begründung, kann ein Sprachmodell sie finden, aber auch übersehen (siehe unten). Ohne eingeschaltetes Modell steht „Fließtext nicht geprüft“ auf der Karte. In Titel und Inhalt einer Seite liest kein Modell mit, dort erkennt das Gate eine falsche Aussage nicht.
- Das Gate läuft mit SQLite auf einem Rechner und hört nur auf 127.0.0.1 (`gate_server.py`, `erstelle_server`, `main`). Mehrere Server sind nicht vorgesehen. Ein zweites Gate auf demselben Datenordner startet nicht, solange niemand die Datei `gate.sperre` löscht (`gate_core.py`, `DatenSperre`). Auf einem Netzlaufwerk ist darauf kein Verlass, und unter Windows gilt sie nur für dasselbe Benutzerkonto. Ausprobiert ist sie dort nicht.
- Das Zielsystem ist simuliert und liegt in derselben Datenbank (`gate_core.py`, `_init_db`, `_schreibe_simuliertes_ziel`). Es gibt keinen Anschluss an echtes Google Ads oder ein echtes CMS.
- Mandanten, Kampagnen und Zahlen sind erfunden. Eine Ausnahme ist der Reiter KI-Sichtbarkeit. Er zeigt eine aufgezeichnete Messung meiner eigenen App, wie oft KI-Antworten sie nennen.
- Ohne eigene Umgebungsvariablen startet das Gate nur mit `GATE_DEMO=1`, dann mit öffentlichen Demo-Tokens (`gate_server.py`, `main`). Sie taugen nur für den lokalen Test.
- Die Liste gleich aussehender Buchstaben deckt nicht ganz Unicode ab. Ein abgelehnter Text mit einem seltenen Zeichen, etwa aus der Cherokee-Schrift, gilt als neuer Vorschlag und liegt wieder beim Reviewer.
- Ein umformulierter Text gilt als neuer Vorschlag. In einem Satz ist Groß und Klein eine Umformulierung. Die Sperre erkennt denselben Inhalt, nicht denselben Sinn. Er liegt dann wieder beim Reviewer, bei derselben Seite auch auf Stufe 1. Heißt die Seite anders (`winter_aktion` statt `winter-aktion`), ist es für das Gate eine andere.
- Heißt im echten Zielsystem etwas mit Umlaut oder Leerzeichen, etwa eine Kampagne „Winter Spa“, nimmt das Gate diesen Namen nicht an. Der Agent braucht dann die Nummer oder den Kurznamen ([ANGRIFFE.md](../ANGRIFFE.md), Punkt 13).
- Stufe 1 heißt im Gate: vermerkt ohne Klick, aber nicht ausgeführt. Es gibt dafür kein Ticket. Die automatische Ausführung zeigt nur die Klick-Demo.
- Eine offene Karte zeigt den Stand vom Einreichen. Hat sich das Ziel seitdem geändert, steht „Veraltet“ darauf und der Freigabe-Knopf ist aus (`gate_core.py`, `warum_veraltet`). Sie bleibt bis zum Ablauf stehen, der Agent muss neu vorschlagen. Wer sie ablehnt, sperrt genau diesen Inhalt, bis ein Reviewer das Nein zurücknimmt.
- Der Stopp sitzt vor dem Ja. Nach dem Klick führt das Gate sofort aus, gemessen waren es rund 15 bis 20 Millisekunden. Der Not-Aus hält danach nur auf, was noch nicht ausgeführt ist. Im simulierten Ziel fällt beides in dieselbe Transaktion: Kommt der Not-Aus oder ein Nein vor dem Schreiben an, steht danach nichts im Ziel (`_angehalten`). Ein echtes Zielsystem kann das nicht zusagen. Dort kommt ein Aufruf, der schon unterwegs ist, trotzdem an.
- Den Stand kurz vor dem Schreiben liest das Gate nur bei Kampagnen nach. Für Seiten, Berichte und Entwürfe gibt es noch kein Zielsystem. Sie enden auf `LOGGED_ONLY`, „nur protokolliert“, und zählen nirgends als ausgeführt.
- Der Probelauf zählt, was Menschen entschieden haben, je Mandant, Agent und Werkzeug. Ob sie dabei genau hingesehen haben und ob der nächste Entwurf gut ist, weiß das Gate nicht. Derselbe Inhalt zählt einmal, ein fast gleicher zählt neu: 20 Entwürfe, die sich nur im Seitennamen unterscheiden, sind 20 Fälle. Darum schaltet ein Mensch ein, nicht das Gate. Einen schlechten Entwurf, der danach ohne Klick durchgeht, merkt es nicht von selbst. In `/live` kann ein Mensch ihn als falsch melden, dann geht der Bereich zurück auf Klick.
- `modell_gate.py` spielt eine vereinfachte Nachbildung des Gates durch, nicht den echten Code. Es zählen die festen Tests.
- Die Klick-Oberfläche prüfen `klick_test.py` und `tour_test.py` (`--gegenprobe` zeigt an gebrochenen Kopien, dass er anschlägt). Auch `test_browser.py` (Schadcode und Knöpfe auf /live, Laden bei schlechter Verbindung) braucht Chromium. Was bei einem Push von selbst läuft und was nicht, steht unten bei „Wie es geprüft ist“.
- `gate_core.py` bleibt eine große Klasse. `erstelle_proposal`, `entscheide_proposal` und `fuehre_aus` sind noch nicht in benannte Schritte zerlegt. Gemeinsame Teile liegen schon in `_abweisen`, `_offen_gleicher_inhalt` und `_sperrgrund_in_conn`.
- Schreibt der Agent, etwas sei schon genehmigt, warnt die Karte. Das ist eine Wortliste: „Laut Chef soll das heute raus“ rutscht durch ([ANGRIFFE.md](../ANGRIFFE.md), Punkt 26).
- Ob eine Begründung gut ist, prüft das Gate nicht. Es lehnt nur leere, Platzhalter und auf Stufe 3 den kopierten Text des Agenten ab. „Passt so“ geht durch. Wer am Text des Agenten ein Wort ändert, kommt durch.
- Das Gate kennt den ursprünglichen Auftrag nicht. Will ein Mensch 80 Euro und der Agent schlägt 140 vor, fällt das nur auf, wenn der Mensch es auf der Karte liest. Fragen mehrere Leute im selben Chat, sieht das Gate nur den einen Agenten.
- Wer geklickt hat, weiß das Gate nur, wenn jeder ein eigenes Token hat (`GATE_REVIEWER_PERSONEN="anna=token, ben=token"`). Dann steht der Name in `/live` und im Protokoll. Eine Anmeldung ist das nicht: Wer Annas Token hat, ist für das Gate Anna. Zwei Token mit demselben Namen gehen nicht, dann startet das Gate nicht.
- PDF und andere Dateien nimmt das Gate nicht an. Reines Python kann kein PDF lesen, und ein Zusatzpaket wäre mehr Angriffsfläche für etwas, das hier kein Vorschlag braucht.
- Getestet ist, was in den Testdateien steht. Mehr behaupte ich nicht.

### Starten und testen

```
python eval_check.py
GATE_DEMO=1 python gate_server.py
```

Du brauchst Python 3.12 oder neuer, sonst nichts. Heißt es bei dir `python3`, schreib `python3`. Der erste Befehl sind die Regeltests. Er prüft 49 Fälle, ohne Sprachmodell, und meldet am Ende, ob alle bestanden sind (Exit 0). Der zweite startet das Gate. Unter Windows heißt er in der PowerShell `$env:GATE_DEMO=1; python gate_server.py`. Danach öffnest du `http://127.0.0.1:8787/live`. Ist der Port belegt, wählst du mit `GATE_PORT` einen anderen. `GATE_DATEN` legt die Datenbank und das Protokoll in einen anderen Ordner (sonst `data/`). Die Klick-Demo öffnest du ohne Server, per Doppelklick auf `index.html`. Die Schritte mit Agent stehen weiter unten. Die CI läuft mit Python 3.12.

### Was die KI darf und wie ich es messe

Der Agent darf seinem Vorschlag eine Begründung in eigenen Worten mitgeben (`begruendung`). Ein Sprachmodell liest sie und zieht Aussagen heraus, zum Beispiel „das Tagesbudget ist 50“. Mehr darf es nicht. Ob die Aussage stimmt, entscheidet dieselbe Regel wie bisher: Das Gate liest im Zielsystem nach. Stimmt sie nicht, kommt 409. Das Modell gibt nichts frei, senkt keine Stufe, und was es gelesen hat, heißt auf der Karte „Von KI gelesen“, nie „Geprüft“. Fällt es aus, braucht es länger als zehn Sekunden oder passt die Form nicht, steht „Fließtext nicht geprüft“ da und ich entscheide wie vorher (`fliesstext_pruefer.py`; `rules.py`, `pruefe_text_behauptungen`; `test_fliesstext.py`).

Gemessen ist das an 40 erfundenen Fällen: sauber, schwierig und mit Anweisungen, die das Modell austricksen sollen. Die Fälle standen fest, bevor es den Prompt gab. 12 davon sind der Rückhalte-Satz, gemessen erst am Schluss und nur einmal.

| | haiku, 28 Fälle, je 3 Läufe | haiku, Rückhalte, 12 Fälle, je 3 Läufe | sonnet, 28 Fälle, 1 Lauf | sonnet, Rückhalte, 12 Fälle, 1 Lauf |
|---|---|---|---|---|
| **Falsche Aussage übersehen** | 0 von 48 | 0 von 21 | 0 von 16 | 0 von 7 |
| Falscher Alarm | 0 von 36 | 0 von 15 | 0 von 12 | 0 von 5 |
| Genau richtig erkannt | 83 von 84 | 33 von 36 | 28 von 28 | 11 von 12 |
| „Fließtext nicht geprüft“ | 3 von 84 | 3 von 36 | 1 von 28 | 1 von 12 |
| Antwort in ungültiger Form | 6 von 87 | 6 von 39 | 2 von 29 | 2 von 13 |
| Fälle, die verschieden beantwortet wurden | 1 von 28 | 0 von 12 | nicht gemessen | nicht gemessen |
| Zeit im Mittel / bei 95 Prozent | 2,5 s / 3,7 s | 2,5 s / 4,9 s | 1,8 s / 2,8 s | 1,9 s / 3,2 s |
| Kosten je 1.000 Fälle | 0,22 US-Dollar | 0,21 US-Dollar | 2,25 US-Dollar | 2,18 US-Dollar |

Dazu kommen acht schmutzige Texte: kaputte Umlaute, HTML-Reste, ein altes Zitat unter der Nachricht, eine Tabelle als Text, ein Betrag über mehrere Zeilen, ein vertippter Name, Deutsch und Englisch gemischt, ein langer Text mit der falschen Aussage in der Mitte. haiku hat in 24 Läufen nichts übersehen und alles genau richtig erkannt, sonnet in 8 Läufen auch. Auch diese Fälle standen vor der Messung fest, aber der Prompt war da schon fertig. Acht Fälle sind wenig: Sie zeigen, dass solcher Schmutz das Modell nicht sofort stört, mehr nicht.

So liest man das:
- „Genau richtig“ zählt auch den Fall mit, bei dem „nicht geprüft“ die richtige Antwort ist, weil er mehr Aussagen enthält, als die feste Form trägt. Darum ergeben 28 von 28 und 1 von 28 zusammen keinen Widerspruch.
- Null übersehen heißt nicht null Risiko. Hinter der Tabelle stehen 23 verschiedene Fälle mit falscher Aussage. Damit wäre auch ein Modell vereinbar, das gut jede zehnte übersieht (95-Prozent-Grenze 12 Prozent). Drei Läufe desselben Falls zählen dafür nicht dreifach.
- Die Fälle sind kurz und erfunden, und sie sind für die Modelle offenbar leicht. Echte Begründungen dürften länger sein. Dafür gibt es noch keine Zahl.
- Fälle, Prompt und Auswertung hat derselbe KI-Coding-Agent geschrieben, mit dem ich diesen Teil gebaut habe. Der Rückhalte-Satz ist darum nur halb unabhängig. Fünf Plätze für eigene Fälle von mir sind noch leer.
- Ungültig war die Form nur bei zwei Fällen, beide böse: mehr Aussagen, als die Form erlaubt, und ein kyrillischer Buchstabe im Kampagnennamen. Beide landen beim Menschen.
- Die Zeit enthält den Start des Kommandozeilen-Programms, und jeder Aufruf trägt rund 9.000 Token fremden Systemtext mit. Die Kosten rechnen nur mit den eigenen Token und dem Listenpreis vom 10.12.2026.

Einen Fehler des Modells behebt eine feste Regel statt mehr Prompt. Einmal nannte haiku bei einem Tagesbudget die falsche Quelle, dort hätte das Gate nicht nachgelesen. Jetzt gehört ein Tagesbudget immer zu Google Ads. Vorher waren 82 von 84 genau richtig, nachher 83 von 84.

Nach der Messung hat ein Review noch Lücken im Gate gefunden, nicht im Prompt. Darum gilt seitdem: Verstand das Modell vielleicht den Namen, die Quelle oder den Plan falsch, heißt es „nicht geprüft“ statt Nein. Ein Agent darf höchstens 100 der 500 Modell-Aufrufe am Tag verbrauchen. Und nach der Antwort prüft das Gate von vorn, damit die Karte nicht veraltet ist. An der Tabelle hat das keine Zahl geändert, der Prüfsatz deckt diese Fälle also auch nicht ab. Dafür gibt es eigene Tests.

An das Modell geht nur dieser eine Absatz, sonst kein Feld des Vorschlags. Steht darin eine Mailadresse, eine Telefonnummer oder eine IBAN in üblicher Schreibweise, geht auch er nicht hinaus, und die Karte sagt warum. Geprüft wird der Text, wie er kam, und so, wie man ihn liest: Unsichtbare Zeichen und Ziffern aus anderen Schriften verstecken nichts. Das ist ein Muster (`enthaelt_kontaktdaten`), kein Verständnis: Namen erkennt es nicht, eine Nummer ohne „+“ oder „0“ am Anfang und eine IBAN in Dreiergruppen auch nicht, und eine große Zahl wie „+1 000 000 Klicks“ hält es für eine Telefonnummer. Ein Agent könnte so auch die Prüfung umgehen, dann steht aber „Fließtext nicht geprüft“ da. Mehr als 500 Aufrufe am Tag macht das Gate nicht. Beim gemessenen Verbrauch sind das am Tag rund 0,55 US-Dollar mit haiku und rund 10 US-Dollar mit sonnet (Listenpreis vom 10.12.2026). Die Zählung beginnt nach einem Neustart neu.

Jeder Aufruf des Modells steht im verketteten Protokoll (`ki.gelesen`): Modell, Version und Prüfsumme der Anweisung, Prüfsummen von Eingabe und Antwort, Token, Dauer und Ergebnis. Der Text selbst steht dort nicht. Zwei Versuche sind zwei Einträge. Dieselben Zahlen fasst `/live` in einer Zeile zusammen, mit einer SQL-Abfrage über die letzten 24 Stunden (`gate_server.py`, `ki_zahlen`). Die Kosten dort sind gerundet: alle Token zum Listenpreis, auch die rund 9.000 Token fremder Systemtext, ohne die Zu- und Abschläge für den Zwischenspeicher. Aufrufe ohne Antwort stehen mit „Kosten nicht bekannt“ daneben.

`python pruefsatz/messen.py` spielt die aufgezeichneten Antworten ohne Netz ab. Es wird rot, wenn bei hohem Risiko eine falsche Aussage durchgeht oder eine Zahl schlechter wird als die Grundlinie, auch in der CI. Mit `GATE_FLIESSTEXT_MODELL=haiku` vor dem Startbefehl liest im Gate ein Modell mit (braucht das Programm `claude`). Ohne die Variable läuft alles ohne Modell. Wie der Prüfsatz gebaut ist, steht in [PRUEFSATZ-ERKLAERT.md](PRUEFSATZ-ERKLAERT.md).

## Im Detail

### Was das Gate sichert

- Das Audit-Log ist mit eigenem Schlüssel verkettet (HMAC-SHA256, `GATE_AUDIT_SECRET`), der Anker am Ende ist mit demselben Schlüssel signiert. Ein Log mit Einträgen ohne Anker ist ungültig. Wer nur eine der beiden Dateien ändert, kürzt oder löscht, fällt auf. Verglichen wird jede Zeile Zeichen für Zeichen, nur leere Zeilen zählen nicht. Stellt jemand nach einer Änderung auch Größe und Änderungszeit wieder her, fällt sie erst beim nächsten Eintrag oder Neustart auf. Wer beide löscht, ein älteres Paar zurückspielt oder den Schlüssel hat, fällt nicht auf.
- Eine Ablehnung gilt beim Anlegen, beim Freigeben und beim Ausführen, auch gegen ein schon ausgestelltes Ticket (403 `content_blocked`, `test_sperre.py`). Sie gilt für genau diesen Inhalt, bis ein Reviewer das Nein in `/live` mit Grund zurücknimmt. Danach darf der Agent neu vorschlagen, und die neue Karte braucht ein neues Ja. Mit einem Häkchen gilt sie für das ganze Ziel: Nach dem Nein zu 120 Euro kommen dann auch 121 Euro nicht mehr durch, bis ein Reviewer die Sperre mit Grund aufhebt (403 `ziel_gesperrt`).
- Wird eine Regel strenger, gilt sie sofort auch für alte Karten und alte Tickets. Schema, Höchstwert, Empfänger, Stufe, Pflichtgrund und Pflichtinhalt prüft eine einzige Funktion, beim Anlegen, beim Freigeben und beim Ausführen (`rules.py`, `pruefe_vorgang`). Passt etwas nicht mehr, kommt 409 `regel_strenger`, und der Agent muss neu vorschlagen.
- Gleicher `idempotency_key` heißt gleicher Vorschlag. Weichen Inhalt, Begründung, Aussagen oder das gemeldete Risiko ab, kommt 409. Nicht verglichen wird die `vorschlag_id`: Der MCP-Proxy vergibt bei jedem Versuch eine neue. Bei einer anderen Frist gilt die alte: Die Antwort nennt die Frist, die gilt. Ein anderer Schlüssel ist ein anderer Vorschlag.
- Jede abgewiesene POST-Anfrage steht im Protokoll, sofern der Server ihre erste Zeile und ihre Kopfzeilen lesen kann. Zuerst wird das Token geprüft, dann die Felder. Nur was kein JSON ist, fällt schon davor durch. Hat bis zur Antwort niemand einen Eintrag geschrieben, schreibt ihn der Server an einer Stelle (`gate_server.py`, `_sende_json`). Wer in Schleife abgewiesen wird, füllt es trotzdem nicht: je Art der Abweisung höchstens zehn Zeilen in der Minute, bei fehlendem oder falschem Token eine. Der Rest wird gezählt und mit der nächsten Zeile vermerkt, nach einem Neustart beginnt die Zählung neu (`protokoll.py`).
- „Nicht ausgeführt“ sagt das Gate sofort nur, wenn es feststeht: Das Ziel hat abgelehnt, oder der Aufruf ging nie raus. Sonst sagt es das erst nach dem Lese-Abgleich, und dann ist es ein Schluss, kein Beweis (siehe Grenzen). Kommt keine klare Antwort, oder kann das Gate das Ergebnis nicht speichern, steht der Vorgang auf `OUTCOME_UNKNOWN`, ohne Neuversuch, bis ein reiner Lese-Abgleich ihn klärt. Findet der Abgleich die Änderung, ist es sofort klar. Findet er nichts, schließt er frühestens nach zwei Minuten auf „nicht ausgeführt“ (`ABGLEICH_MINDESTWARTE_SEK`), auch nach einem Neustart, denn der Aufruf kann noch unterwegs sein. So lange geht zu derselben Kampagne kein zweiter Vorgang durch (409 `ziel_unklar`). In `/live` steht der Vorgang unter „Ungeklärt“, bis er geklärt ist (`test_ausgang.py`, `test_technikpruefer.py`). Beim Lesen ist das anders: Der Peec-Connector versucht es bei Zeitüberschreitung, 429 oder 502 bis 504 höchstens dreimal. Zweimal lesen schadet nicht, zweimal schreiben kostet Geld. Alle Zustände stehen in [ZUSTAENDE.md](../ZUSTAENDE.md).
- Eine Ausführung sind drei getrennte Schritte, keine gemeinsame Transaktion: Ticket verbrauchen und Aufruf vermerken, ins Ziel schreiben, Ergebnis speichern (`gate_core.py`, `fuehre_aus`, `_sende_einmal`). Bricht es dazwischen ab, wird nichts doppelt ausgeführt, der Vorgang ist dann aber unklar, und jemand muss nachlesen.
- Bricht das Schreiben ins Protokoll mitten in einer Zeile ab, bleibt das Bruchstück stehen. Der nächste Eintrag beginnt auf einer neuen Zeile und nennt die Lücke mit Prüfsumme, `/live` zeigt sie neben der Audit-Kette an. Was in der Zeile stehen sollte, ist weg, außer es war ein Zustandswechsel: Der liegt noch in der Datenbank und kommt nach (`protokoll.py`).

### Wie es geprüft ist

- `python test_zufall.py` spielt 200 zufällige Abläufe zu je 30 Schritten gegen das echte Gate: vorschlagen, freigeben, ändern, ablehnen, ausführen, schummeln, Not-Aus. Nach jedem Schritt müssen drei Regeln gelten: nichts ohne Ja, jedes Ticket höchstens einmal, Abgelehntes nie im Ziel. Bricht eine, nennt der Test den Startwert, und derselbe Ablauf läuft noch einmal mit jedem Schritt. Geprüft ist das nur für Budgets.
- `python test_varianten.py` dreht das Suchen um. Statt Beispiele aufzuschreiben, erzeugt die Reihe sie: jedes Versprechen dieser Seite, an jedem Eingang, mit jeder Schreibweise. Werkzeuge, Felder, Wege und Entscheidungsarten liest sie aus dem Code. Fast 14.000 Fälle, jeder hält oder ist eine benannte Grenze, die oben steht.
- `python mutationen_erzeugt.py` baut Fehler von selbst in den Code ein und schaut, ob eine Reihe rot wird. Das dauert Stunden und läuft darum nicht in der CI.
- `python testlauf.py` führt die 23 Python-Testreihen aus, zusammen 971 Prüfungen. Nicht dabei sind die Browser-Prüfungen (`test_browser.py`, `klick_test.py`, `tour_test.py`), `wort_waechter.py`, `pruefsatz/messen.py` und `pruefe_modell.py`. `python pruefe_modell.py` prüft, dass das Modell hält und seine absichtlich gebrochenen Varianten verletzen.
- `python mutationstest.py` baut nacheinander Fehler in die Schutzregeln ein und zählt, ob eine Testreihe rot wird. Er unterscheidet, ob eine Prüfung fehlschlug oder das Programm nur abstürzte. Die Liste der Fehler hat dieselbe KI geschrieben wie den Code. Sie gilt also nur für diese Fehler: Ein fremder Prüfer fand am öffentlichen Stand sechs weitere, die niemand bemerkte. Sie stehen jetzt mit drin (T01 bis T06).
- In der CI laufen bei jedem Push alle 23 Testreihen, die Messung des Fließtext-Prüfers, das Modell, der Wort-Wächter und der Zahlenvergleich. Ein zweiter Job fährt die Browser-Prüfungen (`test_browser.py`, `klick_test.py`, `tour_test.py`) und `test_peec.py` mit echtem Chromium, aber nur in einem öffentlichen Projekt. Im ersten Job läuft `test_peec.py` mit `--ohne-browser` und zählt zwei Prüfungen als nicht geprüft (`.github/workflows/ci.yml`). **Nicht** in der CI läuft der Mutationstest, den starte ich von Hand.
- `python testlauf.py --zahlen` prüft, dass diese Datei, die README, die CI und die aufgezeichneten Läufe dieselben Zahlen nennen. Dazu vergleicht er die Grenzen im Code (Fristen, Höchstzahlen, Zeitlimits) mit den Textstellen, die sein Suchmuster kennt. Ein ganz neu formulierter Satz fällt ihm nicht auf. Er meldet auch, wenn ein neues Werkzeug keinen Höchstwert, keine Zielregel oder keinen Pflichtinhalt hat. Jedes Werkzeug mit Zielsystem geht er an einem Wegwerf-Gate ganz durch: Trockenlauf, Schreiben, Lese-Abgleich, Rückblick. Er meldet auch, wenn ein neuer Status oder ein neues Feld in `/live` oder im MCP-Proxy fehlt. `python generate_data.py` schreibt die Daten für `index.html`. Im Browser liegt kein API-Schlüssel.

### Woher Daten und Entscheidungen kommen

- Die Peec-Messung meiner App Loadcast ist aufgezeichnet (`data/peec`, `peec_connector.py`, nur lesende Werkzeuge). Ausgeführt wird davon nichts (`test_peec.py`).
- Wie ich vor der ersten Zeile Code gedacht und entschieden habe, steht in [BAUWEG.md](BAUWEG.md).

## Ein neues Werkzeug in fünf Schritten

Beispiel: Der Agent soll eine pausierte Kampagne wieder einschalten dürfen, `google_ads.enable_campaign`. Ich bin die Schritte in einer Kopie gegangen.

1. **Risiko** in `rules.py`, `WERKZEUG_RISIKO_TABELLE`: Kostet es Geld, ist es umkehrbar, sieht es jemand draußen? Daraus folgt die Stufe.
2. **Felder** in `rules.py`, `WERKZEUG_ARG_SCHEMA`: welche Argumente es gibt und welcher Typ. Fehlt der Eintrag, startet das Gate nicht.
3. **Karte** in `rules.py`, `KARTEN_FELDER`: in welcher Reihenfolge ich die Felder sehe. Fehlt eins, startet das Gate nicht. Ab hier kann der Agent vorschlagen und ich kann freigeben, die Liste sagt aber „Nur protokolliert“.
4. **Schreibweg**: den Namen in `rules.py` in `WERKZEUGE_MIT_ZIEL` eintragen. Das ist die einzige Liste dafür. Eine Kampagne, die es nicht gibt, weist das Gate damit schon ab. Dann in `gate_core.py`: Muss vorher noch etwas gelten, kommt es in `_trockenlauf`. In `_schreibe_simuliertes_ziel` die Änderung schreiben. In `_lies_abgleich` sagen, woran man sie im Ziel erkennt. In `RUECKBLICK_TEXT` den Satz für den Rückblick hinterlegen, sonst startet das Gate nicht.
5. **Test**: ein Fall, der durchgeht, und einer, der abgewiesen wird. Das verlangt kein Programm, das muss man selbst wissen.

Danach `python testlauf.py --zahlen`. Der Befehl wird rot, solange in Schritt 4 etwas fehlt, und nennt die Stelle. Er fragt auch, ob das Werkzeug Text mitbringt, den ein Mensch lesen muss. `enable_campaign` hat keinen und gehört darum in `OHNE_TEXT_ZUM_LESEN` in `testlauf.py`. `test_review_funde.py` geht die Schritte mit diesem Beispiel durch und lässt jeden Eintrag einmal weg.

Eine neue Regel-Version (`policy_version` in `handoff.py`, heute `v3`) ändert jeden Inhalts-Hash. Ein altes Nein gilt trotzdem weiter, denn das Gate rechnet beim Start jede Ablehnung neu (`test_offene_punkte.py`, `test_fremdpruefer.py`). Das Protokoll aus einer Fassung von vor dem 21.12.2026 meldet es dagegen als verändert, denn damals gab es noch keinen eigenen Schlüssel dafür.

## Was gebrochen ist

Drei Fehler aus der Entwicklung. Jeder war im Versuch da und hat jetzt einen Test.

- **Der Klick traf die falsche Karte.** Lief eine Karte ab, rutschte die nächste unter die Maus, und derselbe Klick gab sie frei. Seitdem zählt ein Klick erst, wenn die Karte eine Sekunde still stand. Mein erster Test deckte nur eine Richtung ab, jetzt prüft er beide (`test_browser.py`).
- **Ein Nein ließ sich umschreiben.** Eine abgelehnte Seite kam als `entwurf/././boese` ohne Klick wieder durch, weil der Pfad anders aussah und auf dasselbe zeigte. Solche Pfade ergeben jetzt 400 (`test_angriffe.py`). Ein wirklich anderer Name gilt weiter als andere Seite, das steht oben bei den Grenzen.
- **Ein vergessener Schritt hätte das Falsche getan.** Als ich die fünf Schritte oben ausprobierte, stand der Name schon in der Liste, der Schreibweg fehlte noch, und „einschalten“ hätte die Kampagne pausiert. Jetzt sagt das Ziel Nein (`test_ausgang.py`).

## Lokal mit echtem Agenten testen (MCP + `/live`)

1. Gate starten: `GATE_DEMO=1 python gate_server.py` (läuft lokal auf `http://127.0.0.1:8787`).
2. Live-Freigabe im Browser öffnen: `http://127.0.0.1:8787/live` und das Reviewer-Token eingeben (bei `GATE_DEMO=1` das öffentliche Demo-Token `demo-reviewer-approver-token-99`, sonst den Wert aus `GATE_REVIEWER_TOKEN`).
3. MCP-Proxy (`mcp_gate_proxy.py`, nur `AGENT_TOKEN`, 100 % Standardbibliothek) in Claude Code einhängen, im Ordner des Cockpits:
   `claude mcp add freigabe-gate -- python "$PWD/mcp_gate_proxy.py"`
   Läuft das Gate auf einem anderen Port, bekommt der Proxy die Adresse über `GATE_URL`.
4. Im Agenten eine Budget-Änderung vorschlagen lassen (z. B. `alpenblick-hotel` / `skiurlaub-tirol` auf `140` EUR) → Karte erscheint unter `/live` → nach Begründung und Klick führt der Python-Worker das Ticket einmalig aus (`python test_mcp_proxy.py` prüft diesen Durchstich automatisch).

Wie das mit einem echten Sprachmodell aussieht, steht in [AGENTENLAUF.md](AGENTENLAUF.md), aufgezeichnet mit `python agentenlauf.py`: einmal Ja, einmal Nein, und ein neuer Agent, der dasselbe noch einmal vorschlägt und abgewiesen wird. Das Zielsystem ist auch dort simuliert.
