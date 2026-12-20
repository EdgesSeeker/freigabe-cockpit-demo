# Walkthrough durch die Härtung

Diese Datei geht jede geänderte Stelle in der Reihenfolge durch, in der ein Request sie trifft. Sie ist nicht nach Dateien sortiert. Zeilen gelten für den Stand des Branches `vorschlag/cockpit-haertung-2012`. Die Angriffe dazu stehen in [ANGRIFFE.md](ANGRIFFE.md).

Jede Station hat drei Punkte: was dort passiert, warum es so gebaut ist und was bricht, wenn man es weglässt.

## Weg 1: Jeder Request kommt an

### `gate_server.py:821` und `gate_server.py:907` (`_herkunft_ok`, jetzt auch bei GET)
- **Was:** Vor jeder GET-Antwort prüft der Server, ob der Host 127.0.0.1 oder localhost ist und ob ein fremder Origin mitkommt. Die JSON-Pflicht gilt weiter nur für POST.
- **Warum:** Beim DNS-Rebinding zeigt eine fremde Seite kurz auf 127.0.0.1. Der Browser schickt dann ihren Namen als Host mit.
- **Ohne:** Eine fremde Webseite könnte das Audit-Log und die Liste offener Vorschläge mitlesen.

## Weg 2: Der Agent schlägt etwas vor (POST /v1/proposals)

### `rules.py:178` (`pruefe_werkzeug_args`) mit `rules.py:202`
- **Was:** Jedes Textfeld läuft zusätzlich durch `pruefe_feldtext`.
- **Warum:** Diese Prüfung gilt für jeden Weg, der Argumente prüft: Vorschlag, Edit und Peec. So muss niemand sie an mehreren Stellen einbauen.
- **Ohne:** Lange Felder und Steuerzeichen kämen über einen der Wege durch.

### `rules.py:119` (`pruefe_feldtext`) mit `rules.py:97`
- **Was:** Die Funktion lehnt Felder ab, die zu lang sind oder verbotene Zeichen enthalten. In Kennungen wie Seite oder Empfänger ist jedes unsichtbare Zeichen verboten, in Fließtext nur die Bidi-Umkehr.
- **Warum:** Bidi-Zeichen drehen die Anzeige um. Nullbreite-Zeichen lassen zwei verschiedene Seiten gleich aussehen. Emojis und weiche Trennstriche im Fließtext sind dagegen harmlos.
- **Ohne:** Auf der Karte stünde etwas anderes als das, was ausgeführt wird.

### `gate_core.py:632` (`pruefe_ziel` im Vorschlag), Code in `rules.py:150`
- **Was:** Ein Bericht geht nur an einen Empfänger von der Liste des Mandanten. Fehlt der Empfänger, wird der Vorschlag auch abgelehnt. Ein Entwurf muss mit `entwurf/` beginnen und darf kein `..` enthalten.
- **Warum:** Das Ziel einer Aktion ist der gefährlichste Teil, und der Agent wählt es selbst. Die Liste steht deshalb beim Server.
- **Ohne:** Kundendaten könnten an fremde Adressen gehen. Ein Stufe-1-„Entwurf“ würde dann ohne Klick eine echte Seite überschreiben.

### `gate_core.py:867` bis `gate_core.py:880` (`_speichere_proposal`)
- **Was:** In einer Schreib-Transaktion zählt das Gate zwei Dinge: die offenen Vorschläge dieses Mandanten und die Vorschläge dieses Agenten in den letzten 60 Sekunden. Ab 50 offenen oder 30 neuen pro Minute kommt `WarteschlangeVoll`.
- **Warum:** `BEGIN IMMEDIATE` sperrt vor dem Zählen. Parallele Aufrufe sehen sich deshalb gegenseitig. Das Limit gilt je Mandant, damit einer den anderen nicht blockiert.
- **Ohne:** Vorschlag 51 wäre angenommen, aber in der Liste unsichtbar. Gezählt ohne Sperre, rutschen parallele Aufrufe trotzdem durch.

### `gate_core.py:821` (`except WarteschlangeVoll`)
- **Was:** Der Agent bekommt 429 mit Grund, und der Versuch landet im Protokoll.
- **Warum:** Ein Agent soll warten, nicht still verlieren. Der Mensch soll die Flut im Audit sehen.
- **Ohne:** Die Abweisung wäre unsichtbar oder würde als Fehler 500 enden.

## Weg 3: Der Reviewer sieht die Karte (GET /v1/live/overview)

### `gate_server.py:139` (Liste offener Vorschläge)
- **Was:** Die Liste fasst 50 Vorschläge mal die Zahl der Mandanten.
- **Warum:** Das Gate nimmt nie mehr an, als die Liste zeigt.
- **Ohne:** Bei zwei vollen Mandanten wären 50 Vorschläge angenommen und trotzdem unsichtbar.

### `gate_server.py:151` mit `rules.py:130` (`baue_karte`) und `rules.py:102`
- **Was:** Der Server baut die Karte aus einer festen Feldliste je Werkzeug, mit dem Ziel zuerst. Wahrheitswerte werden „ja“ oder „nein“.
- **Warum:** Die Reihenfolge darf nicht vom Agenten kommen. Sonst schiebt er das Ziel ans Ende eines langen Textes.
- **Ohne:** Die Karte zeigt rohes JSON in der Reihenfolge des Agenten.

### `rules.py:113` (Startprüfung)
- **Was:** Fehlt einem Schemafeld der Kartenplatz, startet das Programm nicht.
- **Warum:** Ein neues Feld darf nie unsichtbar mitlaufen.
- **Ohne:** Jemand fügt ein Feld hinzu, und der Reviewer sieht es nie.

### `gate_server.py:518` (Karte im Browser)
- **Was:** Jedes Feld wird mit `esc` maskiert und als Zeile mit Beschriftung und Wert angezeigt.
- **Warum:** Werte bleiben immer Text, nie HTML.
- **Ohne:** Schadcode im Titel liefe im Browser des Reviewers.

## Weg 4: Der Reviewer entscheidet (POST /v1/proposals/{id}/decide)

### `gate_core.py:1098` bis `gate_core.py:1100` (Edit)
- **Was:** Nach einem Edit läuft `pruefe_ziel` noch einmal auf den endgültigen Argumenten.
- **Warum:** Auch ein Edit kann den Empfänger auf eine fremde Adresse drehen.
- **Ohne:** Über den Edit ginge die Allowlist verloren.

## Weg 5: Die Ausführung (POST /v1/execute)

### `gate_core.py:1323` (Rollenprüfung)
- **Was:** Ausführen darf nur das Reviewer-Token. Alles andere bekommt 403, bevor das Ticket angefasst wird.
- **Warum:** Das Ticket ist ein Beweis für eine Freigabe, aber kein Ausweis. Die Zeile ist absichtlich anders geschrieben als die Prüfung beim Entscheiden, damit der Mutationstest beide auseinanderhält.
- **Ohne:** Ein Agent mit einem durchgesickerten Ticket führt selbst aus.

### `gate_core.py:304` (Drosselung im Audit)
- **Was:** Abgewiesene Versuche mit gültigem Token bei Ausführen, Abgleich und Klären stehen höchstens einmal pro Minute im Protokoll. Die übrigen werden gezählt.
- **Warum:** Der Agent hat ein echtes Token und kann solche Versuche in Schleife schicken.
- **Ohne:** Das Audit-Log wächst ohne Grenze und wird langsam.

## Weg 6: Ein Ergebnis ist unklar (POST /v1/reconcile und /v1/resolve)

### `gate_server.py:1097` und `gate_server.py:1102`
- **Was:** Die zwei neuen Routen reichen an `gleiche_ab` und `klaere_manuell` weiter.
- **Warum:** Bisher ging der Abgleich nur aus Python. Den Ausgang aus ESCALATED_MANUAL gab es gar nicht.
- **Ohne:** Der Vorgang hängt für immer, und derselbe Inhalt kommt nie wieder durch.

### `gate_core.py:1578` und `gate_core.py:1647` (Format der proposal_id)
- **Was:** Vor allem anderen prüft das Gate die ID: höchstens 64 Zeichen aus Buchstaben, Ziffern, `-` und `_`.
- **Warum:** Die ID landet im Protokoll.
- **Ohne:** Zehn Aufrufe mit 60 KB machen das Log um 600 KB größer.

### `gate_core.py:1574` (`gleiche_ab`) mit `gate_core.py:1592` (`_nicht_unklar`)
- **Was:** Nur ein Reviewer darf abgleichen. Ein 409 `not_unknown` schreibt jetzt einen Eintrag ins Protokoll.
- **Warum:** Auch abgewiesene Versuche gehören ins Protokoll.
- **Ohne:** Ein Fehlversuch hinterlässt keine Spur.

### `gate_core.py:1599` (`_lies_abgleich`)
- **Was:** Die Funktion vergleicht das Ziel mit dem Zustand vorher und liefert „angekommen“, „unveraendert“ oder „unklar“.
- **Warum:** Abgleich und Klärung nutzen dieselbe Lesart. So können sie nicht auseinanderlaufen.
- **Ohne:** Zwei Kopien derselben Logik würden irgendwann verschieden entscheiden.

### `gate_core.py:1639` (`klaere_manuell`) bis `gate_core.py:1690`
- **Was:** Ein Reviewer klärt einen eskalierten Vorgang als „angekommen“ oder „nicht_ausgefuehrt“, mit Begründung von 5 bis 1.000 Zeichen. Zeigt der Abgleich eindeutig das Gegenteil, kommt 409. Danach schreibt das Gate `execute.resolved_manual` ins Protokoll.
- **Warum:** Ein Mensch soll den Fall abschließen können, aber nicht gegen den klaren Befund. Ans Ziel geschrieben wird dabei nie.
- **Ohne:** Der Vorgang bleibt für immer stehen. Ein Fehlklick könnte außerdem eine echte Änderung als „nicht ausgeführt“ markieren, und der Inhalt würde dann doppelt gesendet.

## Wie man das prüft

`python test_angriffe.py` spielt jeden Weg als Angriff durch. `python test_grenzen.py` prüft alle 84 Zellen aus Zustand und Ereignis. `python test_browser.py` öffnet /live in Chromium.
