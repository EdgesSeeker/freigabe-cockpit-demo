# Wie dieses Projekt entstanden ist

## 1. Zuerst fragen, ob sich der Bau überhaupt lohnt
Bevor ich einen Ablauf automatisiere, stelle ich drei einfache Fragen. Brauchen wir diesen Prozess überhaupt, löst er den echten Engpass und was passiert, wenn der Agent sich irrt. Ich kenne das Problem aus meiner eigenen täglichen Arbeit mit KI-Agenten. Sobald mehrere Agenten parallel liefern, werde ich als Mensch selbst zum Engpass und nicht das Modell. Wer jeden Tag dreißig kleine Meldungen wegklickt, übersieht irgendwann die eine Entscheidung, die Geld kostet oder Kunden direkt betrifft. Ich wollte deshalb zuerst die Regeln sauber schneiden und danach eine schlanke, laufende Demo bauen.

## 2. Drei Risikostufen und Prüfregeln vor dem Code
Ich verlasse mich bei Agenten nicht auf reine Text-Bitten, sondern auf feste Prüfregeln im Code. Deshalb habe ich die Freigabe-Logik vor der ersten Codezeile in drei Stufen geteilt.
Stufe 1 läuft automatisch und erscheint gebündelt im Wochen-Sammelbericht. Das gilt nur für interne, voll umkehrbare Aufgaben ohne Kosten. Tritt dort ein Fehler auf, meldet er sich sofort statt erst eine Woche später.
Stufe 2 verlangt genau einen Klick. Das gilt für Änderungen mit Außenwirkung an Kunden oder auf Websites und für ungetestete Entwürfe.
Stufe 3 verlangt einen Klick plus eine kurze schriftliche Begründung. Das gilt immer dann, wenn Geld im Spiel ist oder eine Aktion nicht einfach rückgängig gemacht werden kann. Fehlt eine Risikoangabe ganz, stuft das System sicherheitshalber auf Stufe 3 hoch.

## 3. Warum Python, JSON und eine statische Oberfläche
Ich wollte keinen offenen API-Schlüssel im Browser und keinen unnötigen Server für eine Demo.
Deshalb trenne ich das Projekt in vier klare Teile.
Die Datei `rules.py` enthält nur reine Entscheidungsregeln ohne Dateien und ohne Oberfläche.
Die Datei `eval_check.py` prüft diese Regeln mit 17 festen Prüffällen in unter einer Sekunde, einschließlich Fail-Closed bei fehlenden Risikofeldern und Schutz davor, dass ein Fehler eine Stufe-3-Aktion auf Stufe 2 herunterstuft.
Die Datei `generate_data.py` schickt die erfundenen Beispiel-Fälle durch `rules.py` und schreibt `data/cockpit.json`.
Die Datei `index.html` liest dieses JSON, zeigt oben nur die offenen Entscheidungen und speichert Klicks in der Demo lokal im Browser. Im echten Betrieb würde an dieser Stelle eine kleine Datenbank hinter einem Webhook oder MCP-Tool sitzen.

## 4. Datenqualität und Nachprüfung
In Berichten trenne ich fehlende Daten streng von einer echten Null. Fällt eine Schnittstelle drei Tage aus, steht im Bericht ausdrücklich, dass Daten fehlen, statt einen falschen Einbruch zu behaupten.
Jede Freigabe wandert mit Diff, Zeitpunkt und Notiz ins Protokoll und erhält eine automatische Wiedervorlage nach 7 oder 14 Tagen. So bleibt jede Entscheidung mit Vorher- und Nachher-Werten sichtbar. Zwei Kennzahlen über dem Cockpit zeigen zusätzlich, wie oft der Mensch der Empfehlung folgt und wie oft sich die Zielzahl danach wirklich verbessert.

## 5. Bewusst weggelassen
Ich habe bewusst keine echten Schnittstellen, keinen Login, keine Live-KI im Browser und keine echten Kundendaten eingebaut. Alle Mandanten, Pakete und Messwerte sind frei erfunden.

## 6. So würde es im echten Betrieb weitergehen
Das bisherige System läuft bewusst schlank als statische Demo ohne offenen API-Schlüssel. Wenn ich dieses Cockpit im nächsten Schritt in den echten Betrieb überführen würde, sähe die Anbindung so aus.
Erstens schickt jeder Agent oder n8n-Ablauf seinen Vorschlag als festes JSON an einen eigenen Endpunkt. Dort prüft `rules.py` die Risikostufe und speichert offene Fälle in einer Datenbank.
Zweitens sendet das Cockpit nach einem Klick ein unterschriebenes Übergabe-JSON per Webhook an den ausführenden Agenten. Ein Beispiel dafür liegt im Protokoll unter jedem Eintrag. Erst mit diesem Signal darf eine Änderung live gehen.
Drittens prüft ein täglicher Zeitplan alle fälligen Wiedervorlagen, zieht die frischen Kennzahlen aus GA4, Ads oder der GEO-Messung und legt die Nachprüfung automatisch ins Cockpit.
Für Datenschutz und Sicherheit gilt dabei immer das Prinzip minimaler Rechte. Kein Agent erhält mehr Zugriff als nötig, jede Aktion wird protokolliert und Änderungen an Regeln laufen vor dem Livegang durch feste automatische Prüfungen.

## 7. Drei Technik-Fragen für den Produktivbetrieb
Wer setzt die vier Risikofelder und was passiert bei neuen Werkzeugen? Im echten Betrieb schätzt kein Agent sein eigenes Risiko ein. Jeder angebundene Konnektor und jedes Werkzeug wird beim Anschließen einmal fest einer Risikoklasse zugeordnet, zum Beispiel setzt `google_ads.set_budget` im Workflow immer `kostet_geld` auf wahr. Fehlt bei einem neuen Werkzeug diese Zuordnung, greift `rules.py` sicherheitshalber sofort mit Stufe 3.

Wie verhindert das System, dass ein Agent am Cockpit vorbei direkt live ändert? Nach dem Prinzip minimaler Rechte hat der planende Agent nur Leserechte und darf Vorschläge ins Cockpit schicken. Schreibrechte auf Google Ads, CMS oder Mail-Versand liegen ausschließlich beim nachgelagerten Ausführungs-Workflow, der erst nach dem freigegebenen Übergabe-JSON startet.

Was ersetzt im Betrieb die JSON-Datei und was passiert bei einem Doppelklick? Im Betrieb ersetzt eine Datenbank wie PostgreSQL die lokale JSON-Datei für offene Fälle, Protokoll und Ablehnungs-Sperren. Jede Freigabe trägt eine eindeutige Vorgangs-ID, damit ein doppelter Klick oder ein wiederholter Webhook dieselbe Budget-Änderung nie zweimal ausführt.

