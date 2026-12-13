# Wie dieses Projekt entstanden ist

## 1. Zuerst fragen, ob sich der Bau überhaupt lohnt
Bevor ich einen Ablauf automatisiere, stelle ich drei einfache Fragen. Brauchen wir diesen Prozess überhaupt, löst er den echten Engpass und was passiert, wenn der Agent sich irrt. Ich kenne das Problem aus meiner eigenen täglichen Arbeit mit KI-Agenten. Sobald mehrere Agenten parallel liefern, werde ich als Mensch selbst zum Engpass und nicht das Modell. Wer jeden Tag dreißig kleine Meldungen wegklickt, übersieht irgendwann die eine Entscheidung, die Geld kostet oder Kunden direkt betrifft. Ich wollte deshalb zuerst die Regeln sauber schneiden und danach eine schlanke, laufende Demo bauen.

## 2. Drei Risikostufen und Prüfregeln vor dem Code
Ich verlasse mich bei Agenten nicht auf reine Text-Bitten, sondern auf feste Prüfregeln im Code. Deshalb habe ich die Freigabe-Logik vor der ersten Codezeile in drei Stufen geteilt.
Stufe 1 läuft automatisch und erscheint gebündelt im Wochen-Sammelbericht. Das gilt nur für interne, voll umkehrbare Aufgaben ohne Kosten. Tritt dort ein Fehler auf, meldet er sich sofort statt erst eine Woche später.
Stufe 2 verlangt genau einen Klick oder eine kurze Auflage, die der Agent bei gleichem Umfang ohne zweiten Klick umsetzt. Das gilt für Änderungen mit Außenwirkung an Kunden oder auf Websites und für ungetestete Entwürfe.
Stufe 3 verlangt einen Klick plus eine kurze schriftliche Begründung. Das gilt immer dann, wenn Geld im Spiel ist oder eine Aktion nicht einfach rückgängig gemacht werden kann. Fehlt eine Risikoangabe ganz, stuft das System sicherheitshalber auf Stufe 3 hoch.

## 3. Warum Python, JSON und eine statische Oberfläche
Ich wollte keinen offenen API-Schlüssel im Browser und keinen unnötigen Server für eine Demo.
Deshalb trenne ich das Projekt in vier klare Teile.
Die Datei `rules.py` enthält nur reine Entscheidungsregeln ohne Dateien und ohne Oberfläche.
Die Datei `eval_check.py` prüft diese Regeln mit 22 festen Prüffällen in unter einer Sekunde, einschließlich Fail-Closed bei fehlenden Risikofeldern, Schutz gegen Herabstufung von Stufe 3, Observe-Schwelle, gezielter Notbremse und Freigaben mit Auflage.
Die Datei `generate_data.py` schickt die erfundenen Beispiel-Fälle durch `rules.py` und schreibt `data/cockpit.json`.
Die Datei `index.html` liest dieses JSON, zeigt oben nur die offenen Entscheidungen und speichert Klicks in der Demo lokal im Browser. Im echten Betrieb würde an dieser Stelle eine kleine Datenbank hinter einem Webhook oder MCP-Tool sitzen.

## 4. Datenqualität, Observe Mode und Outer Loop
In Berichten trenne ich fehlende Daten streng von einer echten Null. Fällt eine Schnittstelle drei Tage aus, steht im Bericht ausdrücklich, dass Daten fehlen, statt einen falschen Einbruch zu behaupten.
Jede Freigabe wandert mit Diff, Zeitpunkt und Notiz ins Protokoll und erhält eine automatische Wiedervorlage nach 7 oder 14 Tagen. So bleibt jede Entscheidung mit Vorher- und Nachher-Werten sichtbar. Zwei Kennzahlen über dem Cockpit zeigen zusätzlich, wie oft der Mensch der Empfehlung folgt und wie oft sich die Zielzahl danach wirklich verbessert.
Neue Automatik-Regeln schalte ich nie blind live. Sie fahren zuerst im Observe Mode auf Stufe 2 mit und schreiben still ihr Schatten-Urteil an jede Karte. Erst bei 20 von 20 Übereinstimmungen ohne Abweichung schlägt das Cockpit die Scharfschaltung auf Stufe 1 vor. Tritt später im Sammelbericht ein echter Fehler auf, zieht eine gezielte Notbremse nur diese eine Regel zurück auf Stufe 2 und legt einen neuen Vorfall-Prüffall an, während alle Nachbar-Regeln ungestört weiterlaufen.

## 5. Entwicklung in zwei Ausbaustufen und was bewusst fehlt
Ich habe das Cockpit absichtlich in zwei klaren Stufen aufgebaut statt alles auf einmal zu mischen. Version 1 legte das Grundgerüst mit den drei Risikostufen, Fail-Closed auf Stufe 3, 17 Prüffällen, Diff und 7-Tage-Nachprüfung. In Version 2 kamen nach dem eigenen Durchklicken der Observe Mode, die gezielte Notbremse im Sammelbericht, Freigaben mit Auflage, das 4-Tabellen-Modell und 5 weitere Prüffälle dazu.
Bewusst weggelassen habe ich echte Schnittstellen, einen Login, eine Live-KI im Browser und echte Kundendaten. Alle Mandanten, Pakete und Messwerte sind frei erfunden.

## 6. So würde es im echten Betrieb weitergehen
Das bisherige System läuft bewusst schlank als statische Demo ohne offenen API-Schlüssel. Wenn ich dieses Cockpit im nächsten Schritt in den echten Betrieb überführen würde, sähe die Anbindung so aus.
Erstens schickt jeder Agent oder n8n-Ablauf seinen Vorschlag als festes JSON an einen eigenen Endpunkt. Dort prüft `rules.py` die Risikostufe und speichert offene Fälle in einer Datenbank.
Zweitens sendet das Cockpit nach einem Klick ein unterschriebenes Übergabe-JSON per Webhook an den ausführenden Agenten. Ein Beispiel dafür liegt im Protokoll unter jedem Eintrag. Erst mit diesem Signal darf eine Änderung live gehen.
Drittens prüft ein täglicher Zeitplan alle fälligen Wiedervorlagen, zieht die frischen Kennzahlen aus GA4, Ads oder der GEO-Messung und legt die Nachprüfung automatisch ins Cockpit.
Für Datenschutz und Sicherheit gilt dabei immer das Prinzip minimaler Rechte. Kein Agent erhält mehr Zugriff als nötig, jede Aktion wird protokolliert und Änderungen an Regeln laufen vor dem Livegang durch feste automatische Prüfungen.

## 7. Vier Technik-Fragen für den Produktivbetrieb
Wer setzt die vier Risikofelder und was passiert bei neuen Werkzeugen? Im echten Betrieb schätzt kein Agent sein eigenes Risiko ein. Jeder angebundene Konnektor und jedes Werkzeug wird beim Anschließen einmal fest einer Risikoklasse zugeordnet, zum Beispiel setzt `google_ads.set_budget` im Workflow immer `kostet_geld` auf wahr. Fehlt bei einem neuen Werkzeug diese Zuordnung, greift `rules.py` sicherheitshalber sofort mit Stufe 3.

Wie verhindert das System, dass ein Agent am Cockpit vorbei direkt live ändert? Nach dem Prinzip minimaler Rechte hat der planende Agent nur Leserechte und darf Vorschläge ins Cockpit schicken. Schreibrechte auf Google Ads, CMS oder Mail-Versand liegen ausschließlich beim nachgelagerten Ausführungs-Workflow, der erst nach dem freigegebenen Übergabe-JSON startet.

Was ersetzt im Betrieb die JSON-Datei und was passiert bei einem Doppelklick? Im Betrieb ersetzen vier PostgreSQL-Tabellen (`regeln`, `vorgaenge`, `nachpruefungen`, `vorfaelle_evals`) die lokale JSON-Datei. Jede Freigabe trägt eine eindeutige Vorgangs-ID, damit ein doppelter Klick oder ein wiederholter Webhook dieselbe Budget-Änderung nie zweimal ausführt.

Wie wächst Stufe 1 sicher und was passiert bei einem echten Fehler? Jede neue Automatik-Regel fährt zuerst im Observe Mode mit und wird erst nach 20 von 20 Treffern ohne Abweichung für Stufe 1 vorgeschlagen. Tritt später ein echter Fehler auf, stuft die Notbremse wie eine einzelne Sicherung genau diese eine Regel zurück auf Stufe 2 und speichert den Fund als neuen Prüffall, während alle übrigen Stufe-1-Regeln weiterlaufen.

