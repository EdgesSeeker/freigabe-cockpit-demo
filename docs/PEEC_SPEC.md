<!-- Verdict: JUST RIGHT -->
<!-- Begründung: ein lesender Connector, eine Mapping-Tabelle, drei Mandanten-Regeln, eine Ansicht. Kein neuer Server, keine neue Bibliothek, keine Änderung an Schranken, Tickets oder Audit-Kette. -->

# Peec-Anbindung: Spec und Plan

Stand 16.12.2026.

## Unveränderliche Abnahmekriterien (EARS)

1. WENN keine `PEEC_MCP_URL` gesetzt ist, DANN liest der Connector nur `data/peec/`, und jede Zahl im Cockpit lässt sich auf eine Zeile dort zurückführen.
2. Der Connector ruft nur die fünf lesenden Werkzeuge. JEDER andere Werkzeugname wird abgewiesen, in Replay und Live (Test).
3. Jede der 46 Peec-Aktionen wird ein Vorschlag mit Peecs Titel wortgleich, Wirkungsband und Stufe. Keine verlässt das Cockpit ohne Freigabe, außer Stufe 1 intern.
4. KEIN TEMPLATE_ACTION-Vorschlag wird vom Agenten ausgeführt, auch nicht nach Freigabe (Handoff an einen Menschen).
5. WENN ein Live-Text ein Wort der Verbotsliste oder einen Preis auf einer Vergleichsseite enthält, DANN lehnt die Regel ab und nennt den Grund. Ein Fragen-Zitat wird nicht gesperrt.
6. Die Nachprüfung zeigt jede Zahl mit Nenner und den Einordnungssatz wörtlich. Das Wort „Erfolg“ kommt nicht vor.
7. eval_check 49/49, demo_connector 14/14, test_mcp_proxy 15/15, test_review_funde 29/29 bleiben grün (je als eigener Befehl, Exit-Code gelesen), dazu `test_peec.py`, der Kriterien 1 bis 6 prüft.

## Ziel

Peec AI misst KI-Sichtbarkeit: wie oft ChatGPT, Google AI Overview und Gemini eine Marke nennen und welche Seiten sie dabei lesen.
Peec liefert über seinen MCP-Server Befunde und Vorschläge. Der Agent macht daraus Vorschläge im Freigabe-Cockpit.
Die Schranken sortieren sie nach Risiko. Nach der Freigabe misst die Nachprüfung mit Peecs eigenen Zahlen vorher gegen nachher.

So sieht der Ablauf für eine Agentur aus:

```
Peec misst ─▶ Agent liest list_actions ─▶ Cockpit sortiert (Stufe 1, 2, 3, Handoff)
   ▲                                              │
   │                                              ▼
Nachprüfung zeigt Differenz mit Nenner ◀─ Peec misst nach ◀─ Agent setzt um ◀─ Mensch gibt frei
```

## Fakten (nur aus dem verdichteten Peec-Export)

- Mandant: Loadcast, eigene App. Messung 07. bis 13.11.2026. Test am 13.11. gekündigt.
- Eine Zeile ist eine Antwort eines Kanals (ChatGPT-Oberfläche, Google AI Overview, Gemini) auf eine Frage an einem Tag. Am 07.11. lief jede Frage je Kanal dreimal, ab 08.11. einmal. Fragen mit „Loadcast“ im Text sind herausgefiltert.
- Stichtag 08.11.2026 13:41 (Berlin): JSON-LD, Organization-Schema, llms.txt-Format live. 09.11. abends JSON-LD je Ratgeber- und Vergleichsseite plus kurze Antwort auf fünf Seiten. 10.11. Hyrox-Vergleich mit Tabelle.
- Vorher (07. bis 08.11.): 6 Nennungen von 924 Antworten. Nachher (09. bis 13.11.): 24 von 1.194.
- Einordnung: „24 Nennungen sind wenig, und der 13.11. fällt wieder auf 3. Ein Trend ist das noch nicht.“
- loadcast.app in 192 von 2.118 Antworten gelesen, Loadcast in 30 genannt.
- Readiness: Stufe 2 Findable. Für Stufe 3 Readable sind 2 von 3 Prüfungen bestanden, es blockiert nur `page.render_without_javascript`. Decke ist Stufe 5 Transactable.
- 46 Aktionen aus `list_actions`: 10 CONTENT_BRIEF, 11 SEO_ISSUE, 23 TEMPLATE_ACTION, 1 CONTENT_OPTIMISATION, 1 PDP_OPTIMISATION.

## Datenfluss

```
data/peec/*.json  (Replay, je Datei ein Feld formerCall)       PEEC_MCP_URL + PEEC_MCP_TOKEN (Live)
        │                                                              │
        └──────────────▶ peec_connector.py ◀────────────────────────────┘
                          feste Liste: list_actions, get_action, get_optimize_content,
                          get_brand_report, get_readiness. Alles andere: PeecWerkzeugVerboten.
                                   │
                                   ▼
                          peec_mapping.py  (Aktion ─▶ Vorschlag, Stufe über rules.py)
                          peec_regeln.py   (Verbotsliste, Preis auf Vergleichsseite, Wertung braucht Beleg)
                                   │
                                   ▼
                          peec_pipeline.py ─▶ data/peec-cockpit-data.js
                                   │
                                   ▼
                          index.html, Reiter „KI-Sichtbarkeit“
```

Die Stufe kommt nicht aus dem Mapping, sondern aus `rules.bewerte_risiko(rules.bestimme_server_risikofaktoren(werkzeug, hochstufung))`.
Das Mapping wählt nur Werkzeug und, wo nötig, eine Hochstufung. Eine Herabstufung ist dort technisch nicht möglich.

## Mapping Peec-Aktion zu Cockpit-Vorschlag

| Peec | Werkzeug im Cockpit | Stufe | Anzahl | Begründung |
|---|---|---|---|---|
| CONTENT_BRIEF | `cms.save_draft` | 1, läuft allein | 10 | Ein Entwurf ist intern, voll umkehrbar, kostet nichts. Er erscheint im Sammelbericht. Die Live-Schaltung ist ein eigener Vorschlag auf Stufe 3. |
| SEO_ISSUE an der eigenen Seite: llms.txt, Sitemap teilen, JSON-LD, Organization-Schema, Open Graph, Inhalt ohne JavaScript, Markdown für Agenten | `cms.update_site_meta` (neu) | 2, ein Klick | 8 | Öffentlich sichtbar für Crawler und KI, aber ohne Preis, ohne Werbeaussage, mit einem Deploy zurückzunehmen. Agent surface einer Seite (agentenlesbare Fassung, Menschen sehen das Original) fällt in dieselbe Klasse. |
| SEO_ISSUE: KI-Präferenzen in robots.txt | `cms.update_robots` | 3, Begründung Pflicht | 1 | Bestehende Regel: robots.txt kann Seiten aus dem Index nehmen (De-Indexierungs-Risiko). |
| SEO_ISSUE: Universal Commerce Protocol Profil, Datum im Preis- und Software-Schema | `cms.update_site_meta` mit Hochstufung | 3 | 2 | Beide schreiben Preis- oder Kaufdaten in maschinenlesbare Form. KI-Antworten zitieren solche Angaben weiter, ein späteres Zurücknehmen erreicht die Kopien nicht. |
| CONTENT_OPTIMISATION (Vergleichsseite) | `cms.publish_page` mit Hochstufung | 3 | 1 | Live-Text auf einer Vergleichsseite. Jeder der acht Optimize-Vorschläge läuft durch die Mandanten-Regeln. |
| PDP_OPTIMISATION (Produktdaten mit Preis) | `cms.publish_page` mit Hochstufung | 3 | 1 | Preisangabe, live, wird von KI gelesen und weitergetragen. |
| TEMPLATE_ACTION (Pitch, Kommentar, Reel im Namen des Kunden an fremde Seiten) | kein Werkzeug, Handoff | Handoff | 23 | Spricht im Namen des Kunden mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an. |

Summe: 10 + 8 + 5 + 23 = 46.

**SEO-Zuordnung fail-closed:** Stufe 2 bekommt nur ein SEO_ISSUE, dessen Titel einen bekannten Metadaten-Befund nennt (llms.txt, Sitemap, JSON-LD, Organization-Schema, Open Graph, Markdown-Fassung, initiales HTML, Agent surface).
Titel mit noindex, Weiterleitung, Canonical oder Löschen bekommen `deindexierungs_risiko` (Stufe 3, wie robots.txt). Unbekannte SEO-Titel aus einem Live-Lauf landen auf Stufe 3.

**Hochstufung** heißt: das Mapping setzt `unumkehrbar: True` in die Agenten-Faktoren. `rules.bestimme_server_risikofaktoren` lässt das zu, weil Agenten nur nach oben eskalieren dürfen.
Begründung im Datensatz: loadcast.app wurde in 192 Antworten gelesen. Was eine KI einmal gelesen und zitiert hat, holt man mit einem Deploy nicht zurück.

**Peec-Status** bleibt sichtbar. COMPLETED (3) und ACCEPTED (1) sind die Änderungen vom Stichtag. Sie stehen im Cockpit als „laut Peec umgesetzt“, und genau deren Wirkung misst die Nachprüfung.

## Vorschläge 1:1

Jeder Vorschlag trägt Peecs Originaltext wortgleich im Feld `peec_titel` (englisch, `lang="en"` in der Oberfläche).
Daneben steht eine deutsche Zeile `was_er_tut`, die sagt, was die Umsetzung tut. Sie ersetzt den Titel nicht.
Bei Brief A und B stehen Peecs deutsche Texte (Hauptfrage, H1-Optionen, Meta-Titel, Meta-Beschreibung, H2) wortgleich.
Autorennamen öffentlicher Artikel bleiben stehen, wenn Peec sie in den Titel geschrieben hat. Sonst stehen keine Personennamen in den Daten.

## Mandanten-Regeln (`peec_regeln.py`)

Reine Logik wie `rules.py`, keine Dateien, kein Netz. Jede Regel liefert `bestanden`, `status` (`ok`, `abgelehnt`, `gesperrt_bis_beleg`) und einen Grund.
Die Ergebnisse hängen als Vorprüfungen an der Karte. `rules.pruefe_karte_vorpruefungen` lässt eine Karte nur vorrücken, wenn alle bestanden sind. Das ist der bestehende Mechanismus, keine neue Schranke.

1. **Verbotsliste** (Peecs eigene Liste aus Brief A): die beste, am besten, führend, Nummer eins, garantiert, immer, nie, vollständig.
   Gilt für jeden Text, der live gehen soll. Ganze Wörter, ohne Groß- und Kleinschreibung, mit und ohne Umlaut-Umschrift.
   **Fragen-Zitat**: ein Abschnitt in Anführungszeichen („…“, “…”, "…"), der mit „?“ endet, ist die Frage eines Nutzers, kein Satz von uns. Er wird vor der Prüfung herausgenommen.
   Peecs Brief A trägt in der Hauptfrage „am besten“. Als Zitat geht sie durch, als eigener Satz nicht (Test).
2. **Keine Preise auf Vergleichsseiten** (Absicht vom 16.10.): Seite unter `/compare/` und Text mit Preisbezug (price, prices, Preis, Preise, EUR, €, $, Betrag mit Komma).
   Optimize-Vorschlag 1 „Why Loadcast prices vary by country“ wird abgelehnt.
3. **Wertungssatz braucht Beleg** (UWG-Regel der Seite): vergleichende Wertung („bessere Wahl“, „besser als“, „better choice“, „überlegen“) auf einer Vergleichsseite bleibt gesperrt, bis ein Beleg angehängt ist.
   Optimize-Vorschlag 8 „Was macht Loadcast zur besseren Wahl für Leser dieses Vergleichs“ ist gesperrt. Mit Beleg rückt er vor.

**Live-Text der Vergleichsseite:** In `cms.publish_page` landet nur Text, den Peec wörtlich liefert und der nicht abgelehnt ist. Optimize 2 bis 7 beschreiben nur, was fehlt. Sie stehen als „Text entwerfen“ und sind nicht frei, bis ein Text entworfen und geprüft ist.
Die Ausführungswache `peec_mapping.fuehre_aus` traut keinem Feld des Vorschlags. Sie rechnet Werkzeug aus Peec-Typ und Titel, Stufe über `rules.py`, Schema und Mandanten-Regeln auf dem `inhalt` neu. Ein nachträglich eingeschobener Preis oder eine gelogene Stufe 1 laufen darum nicht durch (Test).

## Nachprüfung vorher und nachher

- Nennung je Tag 07. bis 13.11. als Balken, unter jedem Balken „von N“. Linie am Stichtag 08.11. 13:41.
- Vorher 6 von 924, nachher 24 von 1.194. Direkt darunter der Einordnungssatz wörtlich.
- Gelesen gegen genannt: 192 von 2.118 gelesen, 30 von 2.118 genannt.
- Marken-Anteil: jede Marke „N von 2.118“.
- Readiness: Stufe 2 Findable, 2 von 3 Prüfungen für Stufe 3, blockiert nur `page.render_without_javascript`. Die zugehörige Peec-Aktion „Render page content in the initial HTML“ ist verlinkt (Stufe 2).
- Beschriftungen messen, sie urteilen nicht: kein „Erfolg“, kein „stark“, keine Rate ohne Nenner, keine Prozentzahl ohne „von N“. Die einzige Prozentzahl steht im wörtlichen Einordnungssatz.
- Zeitplan: 7 und 14 Tage nach Freigabe (Stichtag 08.11.: 15.11. und 22.11.). Beide fallen nach der Kündigung am 13.11. In den Daten stehen sie als Lücke, nie als 0 (Regel `pruefe_messwert`). Die Seite zeigt den Zeitplan nicht mehr.
  Hinweis daneben: Peec liefert nur Messwerte. Der Vergleich gilt nur gegen den eigenen Vorher-Wert, er belegt keine Ursache.

## Connector (`peec_connector.py`)

- Erlaubte Werkzeuge als `frozenset`: `list_actions`, `get_action`, `get_optimize_content`, `get_brand_report`, `get_readiness`. Prüfung vor jedem Aufruf, in beiden Modi. Anderer Name: `PeecWerkzeugVerboten`, kein Netzaufruf.
- Replay (Standard, ohne `PEEC_MCP_URL`): liest `data/peec/<werkzeug>.json`. Jede Datei trägt `formerCall` mit dem Aufruf, der sie erzeugt hat. Argumente müssen zum `formerCall` passen, sonst Fehler statt stiller Ersatz.
- Live (mit `PEEC_MCP_URL`): MCP Streamable HTTP mit `urllib` (JSON-RPC 2.0, `initialize`, `notifications/initialized`, `tools/call`, Antwort als JSON oder SSE, `Mcp-Session-Id`). Token nur aus `PEEC_MCP_TOKEN`. `http://` nur für Loopback, sonst `https://`.
- Keine Weiterleitungen: eine 3xx-Antwort bricht ab, damit das Bearer-Token nie an einen fremden oder unverschlüsselten Host geht (Test).
- Token nie im Log, nie im Audit, nie in `repr`. Das Aufruf-Log hält Werkzeug, Argumente, Modus und Zeit.
- Lokale IDs `a01` bis `a46` statt Peec-Projekt-IDs.

## Kernänderungen

Nur eine, in `rules.py`, über den vorgesehenen Erweiterungspunkt:

**Neues Werkzeug `cms.update_site_meta`** in `WERKZEUG_RISIKO_TABELLE` (öffentlich, sonst nichts) und `WERKZEUG_ARG_SCHEMA` (`page`, `aenderung`, beide Pflicht).
Warum nötig: Die SEO-Befunde von Peec (llms.txt, Sitemap, JSON-LD, Open Graph) sind keine Seiten. Sie über `cms.publish_page` zu schicken, würde einen Artikel-Livegang und eine Metadaten-Änderung in einen Topf werfen.
Warum keine Schwächung: Das Werkzeug landet serverseitig auf Stufe 2, nie darunter. Es hat ein festes Schema, fällt damit unter die Inhalts-Hash-Sperre und die Schema-Prüfung aus R1. Die Schleifentests in `test_review_funde.py` (Ablehnungs-Sperre, Standardwerte) laufen automatisch auch über das neue Werkzeug. `gate_core.py`, `handoff.py`, Tickets und Audit-Kette bleiben unberührt. Der Ausführungs-Dispatcher in `gate_core.py` protokolliert das neue Werkzeug nur, wie jedes andere ohne simuliertes Zielsystem.

Alles andere (Connector, Mapping, Regeln, Pipeline, Ansicht) liegt in neuen Dateien. `generate_data.py` und die vorhandenen Demo-Mandanten bleiben unverändert.

## Senior-Review vom 16.12.2026: jeder Fund behoben

Jeder Angriff aus dem Review ist ein Test in `test_peec.py` (Funktion `angriffe`).
Gegen den alten Stand 8e29ab5 sind 20 von 29 Angriffs-Tests rot, 9 hielt der alte Code schon ab. Jetzt sind alle grün.

| Fund | Behoben, wie |
|---|---|
| C1 | `fuehre_aus` leitet die erwarteten Argumente aus der Peec-Aktion ab. `page` und `aenderung` müssen gleich sein, frei ist nur `inhalt` bei `cms.publish_page`, und der läuft durch alle Regeln. |
| C2 | Die Wache holt die Aktion über `peec_id` aus der Quelle (`lade_quelle`, Connector). Typ, Titel und Ziel im Vorschlag zählen nicht. Entwürfe nur unter `entwurf/`. |
| W1 | Die Balkenhöhe ist der Anteil (genannt durch Antworten), beschriftet mit Zahl und Nenner. Ein Satz unter der Grafik nennt den dreifachen 07.11. |
| W2 | Der 08.11. ist als Übergangstag schraffiert, Legende und Satz sagen, dass er ganz zu vorher zählt. |
| W3 | Normalisierung vor jeder Regel (HTML-Entities, NFKC, unsichtbare Zeichen, Bindestriche). Mehr Preisformen (Dezimalpunkt, CHF, USD, £, Abo, Gebühr). „Nr. 1“, „bessre Wahl“, „schlägt“. Zitat-Ausnahme nur für Fragen, die wortgleich in Peecs Briefs stehen. Vergleichsseite fail-closed an `compare`, `vs`, `versus`, `alternative`, `vergleich` im Pfad. |
| W4 | Beleg nur als Link (`https://…`) oder Dateiverweis (`datei:….pdf`). Die Wache verlangt dazu den Namen. Beides steht im Audit-Feld des Ergebnisses. Die Ansicht fragt beides ab und zeigt den Grund bei Ablehnung. |
| W5 | Das Token geht nur an `peec.ai` und dessen Unterdomänen, nicht an IP-Adressen und nicht an URLs mit Benutzerdaten. Loopback bleibt nur für den Test-Server. |
| K1 | Gesamtfrist von 60 s für jede Antwort, gelesen in Stücken. Test mit einem Server, der Byte für Byte tröpfelt. |
| K2 | `WAS_ER_TUT` je Peec-ID, der Titel ist nur die Kontrolle. Weicht er ab, bleibt die Zeile mit einem Hinweis stehen. |
| K3 | Test: `template_action` in Kleinbuchstaben bleibt ein Handoff. |
| K4 bis K6 | Nur bestätigt, keine Änderung. |
| U1 | Oben drei Zeilen: Messwert mit Nenner, die Zahlen der Vorschläge, der Knopf „9 Freigaben ansehen“. Ablauf und Werkzeugliste liegen im Aufklapper „So funktioniert es“. |
| U2 | Siehe W1 und W2. |
| U3 | Eigene Gruppe „Schon live, wird nachgemessen“ für die 4 umgesetzten oder angenommenen Vorschläge, ohne Freigabe-Knopf (Test). |
| U4 | Der Grundsatz steht einmal im Gruppenkopf. Typ, Werkzeug, Ziel und Begründung liegen im Aufklapper „Details“ jeder Karte. |
| U5 | Knöpfe, Reiter, Gruppenköpfe und Eingabefelder mindestens 44 px hoch. Bei 390 gemessen: kein sichtbares Bedienelement darunter. |
| U6 | Am Handy blendet die Reiterleiste rechts aus, der aktive Reiter wird in Sicht gerollt. |
| U7 | Gruppen in der Reihenfolge Stufe 3, Stufe 2, Schon live, Stufe 1, Mensch. Nur die beiden Freigabe-Gruppen sind offen. Innerhalb jeder Gruppe nach Wirkung sortiert. |
| U8 | Der Gruppenkopf zeigt die Zahl und „aufklappen“ oder „zuklappen“. Der Knopf oben öffnet die Gruppe und springt hin. |
| U9 | Eigener Fokusring, 2 px #173456 mit 3 px Abstand. |
| U10 | Der Einordnungssatz steht als Hinweisblock direkt neben „24 von 1.194“. |
| U11 | Die deutsche Zeile ist fett und oben. Peecs Original steht klein darunter, wortgleich. |

Danach lief ein zweites Code-Review (high) auf den Review-Fix. Es meldete sechs Funde, alle behoben, je ein Test (`R2 …`), gegen 2cd58a2 rot, jetzt grün:

| Fund | Behoben, wie |
|---|---|
| Vergleichsseite zu eng | `vergleich`, `compar…` und `alternativ…` irgendwo im Pfad, `vs` und `versus` auch hinter `?`, `#`, `=`. |
| Deutsche Zeile live weg | Erst über die Peec-ID, dann über den wortgleichen Titel. |
| Wache las Replay im Live-Modus | `lade_quelle` nutzt `erstelle_client()`. Fehler der Quelle werden zu einer Ablehnung, nicht zu einer Ausnahme. |
| Freigabe nicht an den Text gebunden | Bei `cms.publish_page` muss die Entscheidung genau den Live-Text tragen, der freigegeben wurde. Die Ansicht speichert ihn mit. |
| Stufe-1-Entwurf mit Text abgewiesen | `inhalt` ist bei `cms.save_draft` frei, der Entwurf bleibt intern unter `entwurf/`. |
| Doppelgänger-Buchstaben | Live-Text mit Buchstaben außerhalb von Latein und Latin-1 (z. B. kyrillisches а, е) wird abgelehnt. |


## Handy-Test des Auftraggebers vom 16.12.2026

Wortlaut, verkürzt: mehr Luft im Reiter KI-Sichtbarkeit, jeder Fall der Freigaben in einem eigenen Kasten.
- Die Reiterleiste ist deckend, ohne Durchschimmern. Sie klebt oben bei 0. Den Abstand `env(safe-area-inset-top)` hat sie seit dem 25.12. nicht mehr, er stand in der Vorschau der App doppelt da.
- Jeder Fall in „Offene Freigaben“, im Sammelbericht und in der Nachprüfung ist eine Karte mit Rahmen und 24 px Abstand. Jeder Peec-Vorschlag im KI-Reiter ist eine Karte mit 16 px Abstand.
- Mehr Luft zwischen und in den Abschnitten (Gelesen gegen genannt, Readiness, Marken, Gruppen). Inhalt unverändert.
- Readiness sagt „Inhalt ohne JavaScript“, der Peec-Name `page.render_without_javascript` steht nur noch unter Details.
- „Am Stichtag gingen live: Peec-Vorschläge live: …“ heißt jetzt „Am Stichtag: Peec-Vorschläge live: …“, ohne doppeltes „live“.

## Zweiter Handy-Test des Auftraggebers vom 16.12.2026

- Übersicht: Der Stufen-Streifen und die drei Kacheln standen auf verschiedenen Spalten. Jetzt gibt es einen verbundenen Ablauf aus vier Kästchen auf derselben Kante: Stufe 1, Stufe 2, Stufe 3, Nachprüfung. Pfeile verbinden sie, am Handy untereinander. Jedes Kästchen nennt seine Zahl und führt zum passenden Reiter.
- Kopf entschlackt. Entfernt: das Abzeichen „Demo mit erfundenen Daten“, die Zeile „Arbeitsprobe von Ole Fiegenbaum“, der Zusatz „Alle 21 Beispiel-Vorprüfungen sind grün“ und die Angabe „Geld-Entscheidung offen“. Hinweis und Autor stehen jetzt in der Fußzeile. Die Überschrift ist unverändert.
- Bauweg und Architektur: drei neue Kästen oben. Der Weg von der Peec-Messung bis zur Nachprüfung in sieben Schritten, die drei Reviews mit ihren Funden in Klartext und der letzte Testlauf.
- Testzahlen stehen nur noch so in der Ansicht, wie `python testlauf.py` sie schreibt. Das Skript startet jede der fünf Reihen als eigenen Prozess und liest den Exit-Code (`data/testlauf-data.js`).

## Fund aus einer zweiten Prüfung (16.12.2026)

`LiveClient` prüfte den Host normalisiert (`rstrip(".")`), wählte den Opener aber nach dem rohen Hostnamen. `http://localhost./mcp` und `http://127.0.0.1./mcp` galten darum als Loopback, unverschlüsseltes http war erlaubt, und trotzdem lief die Anfrage über einen Proxy aus der Umgebung. Das Bearer-Token wäre im Klartext an den Proxy gegangen.
Behoben: Der Opener richtet sich nach demselben normalisierten Host wie die Prüfung. Test `AG Punkt am Hostende`, gegen 605dae8 rot, jetzt grün.

## Sammelbericht als Sammlung (Runde 16.12.2026)

- Stufe-1-Fälle sind keine großen Karten mehr, sondern eine leise Liste. Eine Zeile je Fall zeigt was, Regel und Mandant und die Vertrauenszahl. Details, Prüfungen, Änderung, Verlauf und „Fehler melden & zurückrollen“ stehen erst beim Aufklappen. Eine gezogene Notbremse wird rot und bleibt offen.
- Oben ein entlastender Satz, ohne Doppelpunkt und Gedankenstrich.
- Vertrauenszahl je Regel, zum Beispiel „N von M ohne Fehler“, mit Fehlerliste (Datum, Mandant, wo). Sie kommt nur aus `stufe1_historie.berechne_vertrauen()` über die einzelnen Läufe in `data/stufe1-historie-data.js`. Die Läufe der Demo-Regeln sind erfunden und als Demo gekennzeichnet (`demo: true`, Hinweis unter der Liste und in der Fußzeile).
- Peec hat keine erfundene Historie. Die zehn Peec-Entwürfe auf Stufe 1 zeigen „noch keine Läufe“.
- Tests in `test_peec.py` (`SB …`): Zahl rechnet die Läufe nach, Datei ist aktuell, jede Regel hat Historie, keine Peec-Läufe, keine feste Zahl im Text, ein Fehlertag ohne Lauf bricht den Generator ab.

## Startseite aus zwei Handy-Bildern (Runde 16.12.2026)

Ziel: das Beste aus beiden Bildern für die Startseite übernehmen.
- Aus dem Entwurf: nummerierte Zeitleiste 1 bis 4 mit durchgehender Linie (Handy senkrecht links, breit waagrecht oben), Icon-Kachel je Karte, ruhige graue Pille „STUFE N“, fette Zahl im Fuß, weiche Knöpfe „Öffnen ›“ ohne harten Rahmen.
- Aus dem Stand: Farbe als Risiko-Signal, aber nur im Punkt der Zeitleiste, im Icon und im Status (grün für Stufe 1 mit Haken bei „erledigt“, blau für Stufe 2, rot für Stufe 3, grau für die Nachprüfung).
- Eigene Icons je Schritt: Blitz für automatisch, Mauszeiger mit Klick für ein Klick, Sprechblase mit Text für die Begründung, Kalender mit Haken für die Nachprüfung. Die Personen-, Balken- und Uhr-Icons aus dem Entwurf sind nicht übernommen.
- Gemessen: linke Kante 264 und 16, vier gleich breite Karten, alle Knöpfe 44 px, keine seitliche Scrollbewegung.

## Listen klar getrennt (Runde 16.12.2026)

- Sammelbericht: jede Zeile eine eigene flache Zeile mit Rahmen, leisem Hintergrund und 8 px Abstand, leiser als die Karten der Stufen 2 und 3. Links ein grüner Nummernkreis wie auf der Startseite, bei gezogener Notbremse rot mit „!“. Vertrauenszahl rechts, am Handy unter dem Titel.
- Kein stehenbleibendes Grau nach dem Antippen: Hover-Farben nur noch mit `(hover: hover) and (pointer: fine)`, dazu `-webkit-tap-highlight-color: transparent`. Im iPhone-13-Profil geprüft, nach Antippen transparent.
- Protokoll: jeder Eintrag eine eigene Karte mit Rahmen und 12 px Abstand. Offene Freigaben hatten das schon (Runde 1 am Handy).

## Startseite ohne Icons, Abbildung 1 im Bauweg (Runde 16.12.2026)

- Die Icon-Kacheln der vier Karten sind entfernt. Die Karte trägt sich über Leiste, Nummer, Stufen-Pille und Titel. Farbe nur noch im Kreis der Leiste und im Status. Einziges Zeichen ist der Haken vor „erledigt“. Der Sammelbericht nutzt die Nummer der Leiste, kein Icon.
- Bauweg und Architektur: oben „Abbildung 1, Das ganze Cockpit in fünf Schritten“, neu gezeichnet als SVG nach dem Lernbuch (`figs.py`, `g0()`), Bezeichner gegen `gate_core.py` geprüft. Abweichungen zum Lernbuch: Die Antwort von `fuehre_aus` ist „200, sonst 403, 409 oder 410“ (nicht nur 409), die Antwort von `erstelle_proposal` ist 200 oder 202. Seitenweg Stufe 1: `AUTO_APPROVED`, kein Ticket, das Gate führt nichts aus. Die Nachprüfung liegt nicht im Gate, sondern in den Cockpit-Daten und in `peec_pipeline.py`. Am Handy lässt sich die Abbildung in ihrem Kasten seitlich schieben, die Seite selbst nicht.

## Weniger Grün (Version 8)

Ruhig im Normalbetrieb, Farbe nur, wo sie etwas sagt.
- Nummernkreise im Sammelbericht neutral (hellgrau mit Rand, Ziffer dunkelgrau). Rot nur bei gezogener Notbremse.
- Vertrauenszahl ohne Füllung als grauer Text, davor ein dünner grüner Haken. Das ist das einzige Grün je Zeile.
- Regeln mit Fehlern: bernsteinfarbener Punkt und „2 Fehler in 60 Läufen“, berechnet aus der Historie.
- Gleiche Haken-Sprache auf der Startseite („8 erledigt“) und im Protokoll („Freigegeben“).

## Stempel-Alarm und Mutationstest (Runde 16./17.12.2026)

**Stempel-Alarm**. Idee aus einer ungeprüften Recherche.
- Gemessen wird in der Oberfläche die Zeit bis zum Klick, ab dem späteren von „Karte wurde sichtbar“ und „vorige Entscheidung“. Das ist keine Lesezeit. Das Gate bekommt kein `shown_at`, der Kern bleibt unberührt.
- Alarm, wenn die letzten 3 oder mehr Entscheidungen einer Stufe alle unter 2 Sekunden lagen und keine abgelehnt wurde. Eine langsamere Entscheidung oder eine Ablehnung schaltet ihn aus. Schwellen als einstellbare Annahme in `pruefer_gesundheit.py`, keine Studienzahl im Cockpit.
- Sichtbar als ruhige Zeile „Prüfer-Gesundheit“ im Protokoll, bei Alarm ein Hinweis in Bernstein dort und über „Offene Freigaben“. Selbst auslösen: drei Freigaben auf Stufe 2 schnell klicken.
- Tests `ST …` in `test_peec.py`: an, aus nach langsamer Entscheidung, aus nach Ablehnung, wieder an, ungemessen zählt nicht, gleiche Annahmen und gleiche Rechnung in der Oberfläche (per node).

**Mutationstest** (`mutationstest.py`). Je Mutation eine frische Kopie, alle Testreihen aus `testlauf.py` (die zwei Browser-Prüfungen nur bei Mutationen in `index.html`), erkannt heißt mindestens eine Reihe mit Exit ungleich 0.
- M01 bis M14 an den heutigen Code angepasst (M01 und M05 hatten neue Fundstellen), dazu P01 bis P07 für die Peec-Schutzregeln (Verbotsliste, Preis auf Vergleichsseite, Beleg, Host-Positivliste, Werkzeugliste, Freigabe an Text gebunden, Handoff-Sperre).
- Erster Lauf: P07 überlebte, weil die Schema-Prüfung den Handoff zusätzlich abfängt. Neuer Test prüft die erste Schicht (Code `handoff_nur_mensch`). Danach 20 von 21 erkannt, nur M05 überlebt (Laufzeit-Unterschied, kein Funktionstest sieht ihn). Ergebnis in `data/mutationstest-data.js`, Tabelle im Bauweg.

## Runde 17.12.: Tour, Lesertest, Kürzen

- Kurze Tour mit fünf Schritten (Ruhe, Du entscheidest, Spannung, Peec gegen die eigene Regel, Notbremse), ohne Bibliothek. `tour_test.py` prüft bei 390 und 1440, dass jeder Schritt sein Element findet und das Tour-Feld nichts verdeckt. Ticket, Hash-Glied und 409 werden im Browser als Demo gezeigt. Belegt sind sie durch eval_check H1, H10, H11, demo_connector S7 und eval_check O4.
- Stoppuhr: `python tour_test.py --stoppuhr` misst bei 390 mit 4 s Lesepause je Schritt 22,9 s, der Knopf hieß darum „Kurze Tour, 23 Sekunden“. Nach der überarbeiteten Tour (b6ffcf0) waren es 24,9 s, mit der Live-Kette (f4a914b/1e206d6) 25,4 und 25,5 s. Der Knopf heißt „Kurze Tour, 25 Sekunden“.
- Spar-Rechner (`rechner.py`, gleiche Formel in index.html, per node verglichen), als Annahme beschriftet. In Runde 17.12. d wieder entfernt.
- Lesertest:
  - Die Zählung 10+4+9+23=46 ist geprüft.
  - Das Vorher-Fenster enthält den Stichtag. Ohne ihn sind es 3 von 693, aus je_tag nachgerechnet.
  - Eine Kontrolle gegen andere Marken ist nicht möglich, weil die Marken-Daten nur je Woche vorliegen. Das wird offen benannt.
- Statisches Hosting: noindex, nur relative Pfade, `vercel.json` schaltet Git-Deploys ab.
- Keine Kernänderung an gate_core.py, rules.py oder handoff.py.

## Runde 17.12. b: Form nach einer Design-Vorlage

Vorlage: 14 Bildschirmfotos einer Agenturseite. Übernommen ist nur die Form, keine Zahl und kein 1:1-Nachbau.
- Startseite:
  - Kachel „Allein erledigt“ mit einem Strich je Peec-Vorschlag (10 allein, 13 brauchen ein Ja, davon 4 schon live, 23 macht ein Mensch), echte Zählung.
  - Spar-Rechner als Kachel, beschriftet mit „Annahme, keine Messung“. In Runde 17.12. d wieder entfernt.
  - Keine Konfidenz-Zahl, weil es keine gibt.
- Freigaben: nur eine volle Karte mit Belegzeile („6 von 6 Prüfungen grün“), der Rest der Warteschlange als schmale Zeilen. Am Handy steht der Knopf im ersten Bild. Seit Runde 17.12. j gilt das Karten-Konzept unten: die Belegzeile ist in der Zeile „Prüfungen“ aufgegangen, und am Handy steht der Knopf nicht mehr im ersten Bild.
- Protokoll: ruhige Tabelle mit den Etiketten Freigegeben, Mit Auflage, Abgelehnt und Zurückgenommen. Jede Zeile lässt sich aufklappen. Am Handy sind die Zeilen gestapelt.
- Bauweg: Liste „Was das Cockpit nachweislich kann“ mit fünf Punkten. test_peec prüft, dass es jeden genannten Testfall gibt.
- Schluss auf der Startseite und am Ende der Tour: eine Frage, vier Haken, eine Aktion und ein Platzhalter für den Weg zum Autor, ohne Mailadresse.
- Tour: Esc beendet sie, „Tour beenden“ steht in jedem Schritt. Die Stoppuhr maß damals 23,1 s (Knopf 23 Sekunden), nach der überarbeiteten Tour 24,9 s, mit der Live-Kette in Schritt 5 (f4a914b/1e206d6) 25,4 und 25,5 s. Der Knopf bleibt bei 25 Sekunden. Die Notbremse ist nicht mehr Teil der Tour, Schritt 5 ist das Protokoll.
- Kein „ · “ mehr als Trenner, auch nicht in den Demo-Daten (generate_data.py).
- Keine Kernänderung.

## Runde 17.12. c: Die richtige Zahl groß, eine Sache zuerst

Frage: Wirken 22 % und 2,2 Stunden nicht zu klein, und überfordern die vielen offenen Aufgaben?
- Die große Zahl der Kachel ist jetzt „9 brauchen dein Ja“, also das, was auf dem Tisch landet.
- Der Balken hat vier Farben: allein 10, schon live 4, dein Ja 9, Mensch 23, zusammen 46.
- Die Quote steht klein darunter, mit dem richtigen Nenner: 10 von 23 Vorschlägen, die eine Maschine überhaupt tun darf. Die 23 Kontakte zu fremden Seiten sind Menschenarbeit.
- Rechner: keine große Zahl mehr, als Annahme beschriftet. In Runde 17.12. d ganz entfernt.
- KI-Reiter: „Heute zuerst“ zeigt eine Sache mit Grund, zwei weitere als Zeilen, und der Rest steht als „Später“.
  - Die Reihenfolge baut peec_pipeline.py (`heute_zuerst`) nur aus Peecs Feld impact und unserer Stufe, ohne eigene Gewichtung.
  - test_peec rechnet sie nach (HZ).
  - Die eine Hauptaktion ist „Diesen Vorschlag prüfen“. Sie springt direkt zur Karte.
- Die Tour bleibt hier unverändert.

## Klick-Runde 17.12.: Was nach einer Entscheidung passiert

Auftrag: zeigen, was nach einer Freigabe passiert.

Bestandsaufnahme (Playwright, 390 und 1440):
- Freigeben, Ablehnen, Mit Auflage: Die Seite sprang bei 390 um rund 620 px nach unten (97 auf 718) zur erledigten Karte unter der Warteschlange. Die nächste offene Karte lag außer Sicht. Bei 1440 sprang sie um rund 420 px.
- Stufe 3 mit Begründung: Sprung 0 auf 670 bei 390.
- Notbremse: Die Karte klappte groß auf, die Rückmeldung stand unten, der Kopf der Karte lag außer Sicht (top -118 bei 390).
- Nachprüfung: Die Seite sprang nach oben (459 auf 20), danach gab es keine nächste Aktion.
- KI-Reiter: Freigeben und Ablehnen blieben ruhig, aber "Heute zuerst" zeigte weiter den schon entschiedenen Vorschlag. Es gab keinen Weg zum nächsten.
- Einen automatischen Reiterwechsel nach einer Entscheidung gab es nicht.

Leitlinie und Umsetzung:
- Der Nutzer bleibt, wo er ist, ohne Reiterwechsel.
- Die entschiedene Karte wird an ihrem Platz zu einer Bestätigungszeile ("Freigegeben, Ticket ausgestellt") mit "Rückgängig" und einem leisen Link "Im Protokoll ansehen".
- Die nächste offene Karte rückt sanft darunter nach und ist die neue Hauptaktion.
- Älteres Erledigtes steht unter "Heute erledigt".
- Rückgängig öffnet die Karte wieder. Das Protokoll bekommt einen neuen Eintrag "Zurückgenommen", der alte bleibt stehen. Nach dem Scharfschalten einer Regel gibt es kein Rückgängig, ebenso nach allem, was die Karte „nicht zurücknehmen“ nennt, etwa einem verschickten Bericht.
- Gescrollt wird nur, wenn das Ziel nicht ganz zwischen Reiterleiste und Unterkante steht (`zeigeRuhig`).
- Mit prefers-reduced-motion gibt es keine Bewegung.
- Reiter-Zähler leuchten kurz auf, wenn sie sich ändern.
- Leere Warteschlange oder leere Nachprüfung: ein Leerzustand mit genau einer nächsten Aktion.
- Notbremse: Die Rückmeldung steht oben in der Karte.
- KI: "Heute zuerst" überspringt Entschiedenes, und an der Karte steht "Weiter zum nächsten Vorschlag".
- Test: klick_test.py (in test_peec als KL) prüft je Aktion bei 390 und 1440: kein Reiterwechsel, Bestätigung sichtbar, nächste Aktion sichtbar, dazu den Leerzustand. Das sind 20 Fälle.
- Die Tour-IDs bleiben: #card-<id> mit .card-done-main, approve-Knöpfe, data-breaker, tourErgebnis. Tour-Code und tour_test.py sind nicht angefasst, tour_test.py ist grün.
- Keine Kernänderung.

## Runde 17.12. d: Rechner entfernt

Die Karte „Prüfzeit, selbst eingestellt“ fliegt raus. Die Kachel „9 von 46 brauchen dein Ja“ sagt den Nutzen schon mit einer gezählten Zahl. Die Karte setzte eine angenommene Zahl (Minuten je Prüfung) daneben, und die wirkte klein.
- Entfernt sind die Karte mit den drei Reglern samt JS (renderRechner, bindRechner, gesparteStundenMonat) und CSS (.rechner-grid, .rechner-zeile).
- Entfernt ist auch rechner.py. Nichts sonst nannte es, also gibt es keinen Grund, es als Beleg zu behalten.
- Tests: Die zwei Rechner-Prüfungen sind ersetzt durch eine Prüfung, dass es keinen Rechner und keine angenommene Prüfzeit mehr gibt (RE).
- Die Übersicht hat jetzt eine Zahlen-Kachel, höchstens 760 px breit.
- Gesucht wurde nach 2,2 Stunden, 22 Prozent, Rechner, Prüfzeit und Spar-Rechner. Treffer gab es nur in index.html, test_peec.py, rechner.py und in diesem Dokument. Der Bauweg-Reiter und die FAQ nannten den Rechner nicht.

## Runde 17.12. e: Bauweg-Karte in der Ich-Form

Texte über meine Arbeit stehen in der Ich-Form. Ein Modell steht nie als Urheber da, nur als Werkzeug.
- Die Überschrift heißt jetzt „Was ich entschieden habe und womit ich gebaut habe“.
- Die Unterüberschriften heißen „Meine Entscheidungen“ (sieben Zeilen, unverändert) und „Meine Werkzeuge“ (drei Sätze in der Ich-Form).
- Die Modellnamen stehen so, wie sie in docs/BAUWEG.md, Abschnitt 5 stehen. Es gibt keinen Superlativ ohne Beleg.
- Der Schlusssatz „Was hier keinen Beleg im Repo hat, steht hier nicht.“ ist entfernt.
- Gesucht nach der dritten Person, „Die KI hat gebaut“ und „was die KI gebaut hat“: Treffer gab es nur in der Karte in index.html. Keine Tests, Docs oder Tour-Stellen.

## Runde 17.12. f: „So bin ich vorgegangen“ oben im Bauweg

Ziel: das Vorgehen vor dem Code zeigen (Shape Up, Appetit, Recherche).
- Neue Karte ganz oben im Bauweg-Reiter. Sie hat fünf Schritte, je einen Satz in der Ich-Form und je eine Belegzeile:
  1. Drei Fragen (BAUWEG §1).
  2. Appetit und No-Gos nach Shape Up (Bauweg-Text „Mein Bauweg vor dem Code“).
  3. Recherche mit Perplexity Deep Research (docs/RECHERCHE.md).
  4. Regeln vor dem Code (BAUWEG §2).
  5. Bauen und prüfen (BAUWEG §5, data/testlauf-data.js, data/mutationstest-data.js).
- Die Prüf- und Mutationszahlen in Schritt 5 kommen zur Laufzeit aus den aufgezeichneten Läufen. Im Text steht keine feste Zahl.
- docs/RECHERCHE.md ist ein kurzer Auszug aus der Perplexity-Recherche vom 11.12.2026 und enthält nur Muster und Beispiele. Die Quellen hat Perplexity genannt, einzeln geprüft sind sie nicht, und das steht oben im Auszug. Es gibt keine Fall- oder Personennamen.
- „Meine Werkzeuge“ hat eine neue erste Zeile: Recherche mit Perplexity Deep Research.
- Test VG prüft: fünf Schritte, Zahlen aus den Läufen, keine feste Zahl, Recherche als ungeprüft markiert, keine Fall- oder Personennamen, kein Superlativ.

## Runde 17.12. g: Bauweg-Reiter aufgeräumt

Anlass: zu viele Nummerierungen, die Abbildung war schwer zu finden, manches stand doppelt.
- Reihenfolge: Einstiegssatz, Sprungzeile („Wie es läuft“, „Wie ich vorgegangen bin“, „Wie es geprüft ist“), Abbildung 1, Abbildung 2, „So bin ich vorgegangen“, Belege (Nachweise, Tests, Peec-Runde, Reviews, Prüfstand), Hintergrund zuletzt.
- Abbildung 1 ist am Handy ein Sequenzdiagramm. Es hat drei Bahnen (Agent, Gate, Mensch) und waagerechte Pfeile, gestrichelt für die Antwort. Der Satz steht in Klartext am Pfeil, der Code-Name klein darunter. Die Abzweige stehen kompakt darunter. Dieselben Daten wie das SVG (SEQ mit neuem Feld `bahn`). Die Ziffern 1 bis 5 bleiben. Bei 360 und 390 lesbar, ohne Querscrollen.
- Die Vorgehens-Karte und „Was ich entschieden habe und womit ich gebaut habe“ sind zu einer Karte zusammengelegt. Die fünf Schritte haben Überschriften statt Ziffern.
  - Schritt 3 trägt das Werkzeug Perplexity.
  - Schritt 4 trägt die sieben Entscheidungen, aufklappbar.
  - Schritt 5 trägt die Werkzeuge Gemini 4 Neon, Claude Opus 5.5 und Claude Code, aufklappbar.
  - Die Zahlen kommen aus den Läufen.
- Ziffern-Kreise trägt nur noch Abbildung 1. Entfernt sind sie bei Abbildung 2, bei den Nachweisen, beim Peec-Weg und in der Vorgehens-Karte.
- Gestrichen, weil doppelt:
  - Die alte Karte „Was ich entschieden habe und womit ich gebaut habe“ (steckt jetzt in der Vorgehens-Karte).
  - Der Hintergrund-Abschnitt „Mein Bauweg vor dem Code“ (drei Fragen, Appetit, No-Gos und Werkzeuge stehen in den Schritten 1, 2 und 5). Sein einziger eigener Inhalt, „das Riskanteste zuerst“, steht jetzt in Schritt 5.
  - Die lange Einleitung im Hintergrund (sie wiederholte den Marktvergleich, der als eigener Abschnitt darunter steht).
- Ein überzähliges schließendes `</article>` in renderPeecBauweg ist entfernt.

## Runde 17.12. h: helle Felder und eine Sprache im KI-Reiter

Fund 1: In einer Einbettung war das Begründungsfeld dunkelgrau.
- Die Ursache: Die Peec-Felder (pk-notiz, pk-beleg, pk-beleg-von) hatten keinen eigenen Hintergrund. Gibt die Einbettung ein dunkles Farbschema vor, malt der Browser sie dunkel.
- Jetzt tragen alle Text-Felder Hintergrund und Schrift aus den Tokens, dazu gilt `color-scheme: light` auf :root.
- klick_test.py erzwingt ein dunkles Schema von außen und prüft jedes sichtbare Feld in Freigaben und KI-Reiter. Die Gegenprobe ohne die Regel ist rot, genau mit pk-notiz-peec-a10.

Fund 2: Gleiche Dinge sahen verschieden aus, es fehlte eine klare Designsprache.
- Jeder Abschnitt folgt einem Muster:
  - Etikett im .q-titel-Stil.
  - Eine Überschriftengröße.
  - Ein Satz.
  - Eine Grafik.
  - Das Kleingedruckte zugeklappt unter „Wie gezählt“.
- Grafik-Wortschatz:
  - Säulen für die Zeitreihe.
  - Ein und derselbe waagerechte Balken für jeden Vergleich: 12 px, am Datenende 4 px gerundet, die eigene Marke marineblau, andere grau, am Ende die Zahl „x von y“.
  - Readiness bleibt die einzige Stufen-Leiste.
  - Vorher und nachher bleiben zwei ruhige Kennzahlen, denn als Balken wären 0,6 und 2 Prozent nicht lesbar. Abnahmekriterium 6 verlangt den Einordnungssatz direkt unter diesen Zahlen.
- Reihenfolge: Kopf mit Heute zuerst, Nachprüfung, Wo Loadcast steht (gelesen und genannt, Marken, Readiness zusammen), Zeitplan, Vorschläge.
- Die Vorschlagsgruppen sind zu Beginn zu. Offen ist nur die Gruppe mit dem empfohlenen Vorschlag. Hat der Nutzer etwas angesteuert, bleibt seine Wahl offen, damit sich nach einer Entscheidung nichts darüber öffnet. Während der Tour sind alle Gruppen offen, damit Tour-Schritt 2 sein Ziel findet.
- „Heute zuerst“ bleibt als einziger Kasten, weil es die eine Handlung der Seite ist.
- Gestrichen ist nichts Inhaltliches. Verschoben ins Zugeklappte sind die Zählweise, der Übergangstag, die fehlende Kontrolle, der Grafik-Hinweis, der Stichtag, die Fragen mit Namen, der Readiness-Code und -Stand sowie die Gründe im Zeitplan.

## Runde 17.12. i: KI-Reiter in Klartext

Drei Stellen nach der Durchsicht von b44cd89.
- Zählsatz: Der Satz unter „Heute zuerst“ trug acht Zahlen in drei Sätzen und stand bündig mit dem Kartenrand. Er ist jetzt eine ruhige Zahlenreihe am Fuß der Karte, bündig mit dem Inhalt: Vorgeschlagen, Erledigt der Agent allein, Macht ein Mensch, Warten auf dein Ja. Die Rechnung (Freigaben je Stufe, davon schon live) steht unter „Wie gezählt“. Die Zeile „Später: ...“ ist gekürzt auf „Die übrigen n Freigaben stehen unten, nach Risiko sortiert.“, denn die Menschen-Zahl steht jetzt in der Reihe. Während der Tour ist der Zahlen-Fuß ausgeblendet, damit Schritt 1 die Karte bei 390 ganz zeigt.
- Nachprüfung: Die Überschrift ist eine Frage („Hat die Änderung vom 08.11. etwas gebracht?“). Darunter stehen ein Satz, was gemessen wird, und vorher und nachher je in einem eigenen Satz, dann der Einordnungssatz (K6). Säulen, Stichtag und Übergangstag stehen zugeklappt unter „Wie gezählt“.
- Readiness: „Stufe 2 von 5: KI-Agenten finden die Seite. Für Stufe 3, Agenten können sie lesen, fehlt noch eine Prüfung: der Inhalt ohne JavaScript.“ Die Leiste zeigt die deutschen Namen. Peecs englische Namen stehen unter „Wie gezählt“. Für Stufe 1 und 4 liefert Peec keinen Namen, dort steht nur die Zahl.

## Runde 17.12. j: Konzept der Freigabe-Karte

Gedacht aus der Sicht der Person, die gerade freigibt. Eine Vorlage für Stufe 2 und 3, in Tour und Cockpit gleich.

Das Konzept in fünf Sätzen:

1. Die Karte beantwortet in dieser Reihenfolge, was die freigebende Person wissen muss: für wen und auf welcher Stufe, was passiert, was es kostet oder wo Daten fehlen, was sich ändert, was es bewirkt, ob die Prüfungen grün sind, und erst zuletzt, was der Agent empfiehlt.
2. Alles für die Entscheidung steht ohne Klick da, je Zeile ein Satz, und am Handy gibt es keinen Schalter „Details zeigen“ mehr.
3. Der Diff zeigt zugeklappt die erste entfernte und die erste neue Zeile, ein Klick zeigt alle Zeilen.
4. Mehr Tiefe liegt immer genau einen Klick hinter der Zeile, zu der sie gehört: der Befund hinter „Änderung“, die einzelnen Prüfungen hinter „Prüfungen“, die Begründung hinter „Empfehlung“.
5. Der Verlauf bleibt immer zugeklappt als eine Zeile mit der Zahl der Schritte, aufgeklappt ist er unverändert.

Umsetzung und Grenzen:

- Reihenfolge der Zeilen: Budget (nur wenn es Geld kostet), Datenqualität (nur bei Warnung), Änderung, Diff, Wirkung, Prüfungen, Verlauf, Empfehlung, dann die Knöpfe.
- „Wirkung“ ist neu und erfindet nichts: der Satz kommt aus `risiko_faktoren` der Karte (`unumkehrbar`, `oeffentlich_oder_kunde`), also aus denselben Faktoren, mit denen `rules.py` die Stufe bestimmt.
- Die zweite Zeile „Änderung“ heißt in der Freigabe-Karte jetzt „Diff“. Im Sammelbericht bleibt die Zeile, wie sie war.
- Die Belegzeile unter dem Titel ist entfallen, sie stand doppelt zur Zeile „Prüfungen“.
- Am Handy ist die Karte rund 1000 px hoch, das sind etwa anderthalb Bildschirme bis Freigeben (vorher mit offenem Verlauf rund 1870 px). Der Knopf steht damit nicht mehr im ersten Bild, das war das Ziel des Lesertests und ist bewusst getauscht gegen sichtbare Fakten.
- Nach „Rückgängig“ fährt die Seite am Handy bis zu den Knöpfen der wieder geöffneten Karte, weil sie schon gelesen ist. So bleibt die Regel der Klick-Runde gültig, dass die nächste Aktion sichtbar ist (klick_test, Fall rueckgaengig).
- Tour-Schritt 3 nutzt dieselbe Karte ohne Sonderansicht. Stoppuhr zweimal 26,3 s, der Knopf heißt „Kurze Tour, 26 Sekunden“.
- `tour_test.py` prüft Reihenfolge, Diff-Vorschau, Wirkung gegen die Daten, Verlauf zu, und dass Diff und Prüfungen auf einen Klick aufgehen.

## Runde 17.12. k: frischer Blick auf die Tour (T1 bis T6)

- T1 und T3, eine Regel: in der Tour tut im Ziel nur etwas, was zum Schritt gehört (der eine Knopf, die Kette, die Aufklapper der Karte). Jeder andere Knopf im Ziel ist sichtbar ruhig gestellt (blass, nicht klickbar, nicht per Tab erreichbar). Betroffen waren „Diesen Vorschlag prüfen“ und die Zeilen darunter in Schritt 1, „Ablehnen“ in Schritt 3, „Rückgängig“ und „Im Protokoll ansehen“ nach dem Klick. „Mit Auflage freigeben“ ist in der Tour ausgeblendet.
- T2: die Lage-Zeile über den Karten ist in der Tour unsichtbar, ein hohes Ziel rückt dicht unter die Reiterleiste. Fehlen einer Karte nur wenige Pixel, rutscht sie in den Rand des Streifens statt in den Scroll-Modus. Bei 990 mal 900 und 1440 mal 900 steht die Karte von Schritt 3 damit ganz im Bild, Freigeben inklusive.
- T4: das Ticket „gilt 5 Minuten“ statt „300 Sekunden“ (Standard `ticket_ttl_seconds` 300 in gate_core.py). Text nach dem Klick: „Freigegeben, an der Karte steht jetzt dein Ticket, es gilt 5 Minuten. Danach verfällt es, und wer später ausführen will, braucht ein neues Ja.“
- T5: Schritt 5 lädt ein: „Probier es: Klick auf Ein Zeichen ändern.“ Der Knopf pulsiert ruhig, bleibt freiwillig, „Zum Schluss“ geht weiter ohne ihn.
- T6: der Knopf heißt „Kurze Tour, fünf Schritte“, ohne Sekundenzahl. Die Stoppuhr misst einen schnellen Durchlauf, ein Mensch liest länger.
- `tour_test.py` prüft die Klassen: kein toter Knopf im Ziel und höchstens ein werbender Knopf in jedem Zustand, ein Klick auf einen ruhig gestellten Knopf ändert nichts, keine fremde Textzeile unter der Rahmenkante, keine Sekundenzahl in Knopf und Tour.
- Nachtrag: die Fahrt endet so, dass über dem Ziel keine Textzeile halb unter der Reiterleiste steht. Die Zeile verschwindet ganz hinter der Leiste oder steht ganz im Bild (`tourGanzeZeile`). `tour_test.py` prüft das zeilengenau in jedem Zustand, auf dem Stand davor fand die Prüfung fünf halbe Zeilen.

## Runde 17.12. l: frischer Blick auf die Seite (S1 bis S13)

Die Seite wurde bei etwa 990 x 900 frisch geöffnet. Kernsemantik (gate_core.py, rules.py, handoff.py) bleibt unberührt.

- Kopf: „Freigabe-Cockpit“ ist jetzt ein Markenzeichen (kleines Quadrat, 15 px), keine zweite Überschrift. „Zurücksetzen“ ist ein leiser Textknopf mit Symbol.
- Die Lagezeile („4 Freigaben warten, 1 kostet Geld …“) schwebt nicht mehr über dem Hero. Sie steht unter „So läuft ein Fall durch das Cockpit“. Auf „Offene Freigaben“ erscheint sie nur, solange Karten offen sind. So gibt es am Ende nur eine Erledigt-Meldung. Im KI-Reiter gab es schon nur eine.
- Hero-Satz nach rules.bewerte_risiko: Stufe 3 bei Kosten, Unumkehrbarkeit, Deindexierungsrisiko oder fehlenden Angaben, Stufe 2 bei Fehlern und Öffentlichem. Neu: „lässt Routine allein laufen und legt dir vor, was Geld kostet, Kunden erreicht oder sich nicht zurücknehmen lässt“.
- Zweiter Knopf heißt nach seinem Ziel: „Direkt zu den Freigaben“.
- Erster Bildschirm ganz: bei 990 x 900, 1366 x 768 und 1440 x 900 stehen die vier Stufenkarten vollständig im Bild. Unter 820 px Höhe fallen die Nummernkreise weg, der Fuß der Karte wird einzeilig.
- Stufe 3 sagt, warum begründet wird: „Wer begründen muss, denkt nach, statt nur zu klicken.“
- Datenqualität in der Freigabe-Karte ist ein normaler Wert, nicht mehr blau und fett.
- Nach einer eigenen Freigabe scrollt auch der KI-Reiter mit zeigeRuhig, der Abstand unter der Reiterleiste ist 16 px. klick_test prüft den Fall nach der Tour (Esc) bei 390 und 1440, im Reiter Offene Freigaben und im KI-Reiter: Bestätigung mindestens 4 px unter der Reiterleiste. 28 Fälle.
- Protokoll-Details als Liste aus Begriff und Wert in zwei Spalten, bündig unter dem Text der Zeile. Der Verlauf darunter nutzt dieselben Spalten und dieselbe Schrift, auch bei 390.
- KI-Reiter: ein Einleitungssatz vor jeder Zahl. Er sagt, dass hier echt gemessen wird und die Vorschläge durch dieselben Regeln laufen.
- Geschlossen: `peec_regeln.ABSICHT_KEINE_PREISE` lautet jetzt: „Auf Vergleichsseiten steht seit 16.10. kein Preis. Loadcasts Preis wechselt je App-Store-Land, und eine fremde Zahl kommt nur mit Beleg auf die Seite.“ Die Einleitung im KI-Reiter sagt jetzt: aufgezeichnet, Test beendet, ausgeführt wird nichts.

## Runde 17.12. m: ein Postfach für alle Freigaben (F20) und die Satzprüfung

Ein Postfach für alle Freigaben, Peec als echt markiert. Freigeben und Ablehnen soll immer derselbe Ablauf sein.

- Ein Postfach: Die 9 Peec-Vorschläge, die ein Ja brauchen (heute_zuerst aus peec_pipeline.py), sind Karten unter „Offene Freigaben“, nach den 4 Demo-Karten. Gleiche Vorlage wie die Demo-Karte, gleiche Knöpfe, gleiche Bestätigung an der Karte, gleiches Rückgängig. Entschieden wird über `entscheide()`, also landet jede Peec-Entscheidung im Protokoll, mit dem gesehenen Text und den Belegen (wie `peec_mapping.fuehre_aus`). `peecState.entscheidungen` gibt es nicht mehr, `peecState.belege` bleibt.
- Herkunft: Jede Karte trägt vorn eine Marke. „Echte Daten, Loadcast“ ist gefüllt (marineblau, grüner Punkt), „Demo“ ist nur gestrichelt umrandet. In der Warteschlange und im Protokoll steht kurz „Echt“ oder „Demo“. Peec-Karten haben dazu einen Balken am linken Rand.
- Was Peec nicht liefert, steht als „Fehlt“: kein Diff, kein Verlauf, keine eigene Empfehlung. Ist ein Vorschlag nicht freigebbar (a31 Teil 8 ohne Beleg, a33 ohne Live-Text), bleibt Freigeben gesperrt, mit Grund. Ablehnen geht. Mit Auflage gibt es bei Peec nicht.
- Reiter KI-Sichtbarkeit ohne Freigabe-Knopf: oben die Einleitung, dann die Messung und die Karte „Daraus für dich“ mit „N Vorschläge daraus warten bei den Freigaben“ (N aus state, nicht fest) und dem Sprung „Zu den Freigaben“ auf die erste wartende Karte. Danach Nachprüfung, dann zwei neue Abschnitte: „Vier Wege, in einer KI-Antwort vorzukommen“ und „So wurde gemessen, und was daraus folgt“. Am Ende die 37 Vorschläge ohne Ja (allein, schon live, Mensch), nur zum Lesen.
- Fachinhalt. Übernommen: vier Formen von Sichtbarkeit, Drittquellen, Query Fan-out, die drei Messregeln, Vorgehen und Maßnahmen für loadcast.app, was sich automatisieren lässt. Zahlen aus zwei fremden Studien standen mit Quelle dabei, seit dem 21.12. sind sie nicht mehr auf der Seite.
- Kernänderung rules.py: Der Trend der Kennzahlen setzte leere Wochen auf 100 (direkt, schadenfrei) oder 0 (auto, gate). Jetzt `None`, die Sparkline lässt sie aus. Heute ohne sichtbare Wirkung, alle Wochen haben Daten. Schranken, Tickets und Audit-Kette sind unberührt.
- Satzprüfung (30 Funde): Jeder Satz sagt jetzt, ob er die Demo oder das echte Gate beschreibt. Neu ist `wort_waechter.py`: Er listet „automatisch“, „dauerhaft“, „jede“, „gemessen“, „versiegelt“, „heute“ und „echt“ in index.html und generate_data.py. Jede Fundstelle braucht einen Ausschnitt mit Grund, der genau dieses Wort umschließt. test_peec prüft das als WW.
- Tests: klick_test hat 30 Fälle (Peec freigeben und ablehnen im Postfach, Sprung aus dem KI-Reiter, nach der Tour mit Begründung, Leerzustand mit 13 Karten). test_peec hat 102 Prüfungen (PF für das Postfach, WW). Der Mutationstest hat P08 und P09 für das Postfach.
- Tour: Schritt 2 zielte auf #pk-peec-a31 im KI-Reiter. Die Karte ist jetzt #card-peec-a31 unter „Offene Freigaben“, die Einzelvorschläge stehen in `.pk-teile-block`. Die Tour wird nachgezogen. Bis dahin ist TR in test_peec und tour_test rot.

## Runde 17.12. n: Tour nach dem gemeinsamen Postfach, vier Sätze aus der Satzprüfung

- Schritt 1 bleibt im Reiter KI-Sichtbarkeit auf der Karte „Daraus für dich“. Text: „Der Agent zieht seine Vorschläge aus einer echten Messung von Peec und legt sie dir sortiert vor. Von 46 Vorschlägen warten nur 9 auf dein Ja, du suchst nichts selbst zusammen.“ Der Knopf „Zu den Freigaben“ ist in der Tour ruhig gestellt.
- Schritt 2 liegt jetzt in Offene Freigaben auf der Peec-Karte `#card-peec-a31` (über `queueFokus`). Die Tour zeigt Kopf, Titel und die Zeile Einzelvorschläge mit genau dem abgelehnten Teil, am Handy in knapper Ansicht.
- Satzprüfung Nr. 2: die Prüfsumme am Beleg in Schritt 3 ist genau das Glied, das Schritt 5 für dieses Ja rechnet (dieselbe Rechnung ab GENESIS). `tour_test.py` vergleicht beide.
- Nr. 3: statt „So fällt jede spätere Änderung auf“ steht „Verbergen ließe sich das nur, wenn jemand die Prüfsummen danach neu rechnet und im echten Gate auch den Anker fälscht.“ Im Schluss: „Alles landet im Protokoll, eine spätere Änderung bricht die Kette.“
- Nr. 4: am Beleg steht „Im echten Gate ist es versiegelt und gilt 5 Minuten.“, im Text „im echten Gate gilt es 5 Minuten“.
- Nr. 30: Schritt 4 sagt „die Demo zeigt dir, was im echten Gate darauf folgt“ statt „schau, was das Gate antwortet“.
- Zwei Fehler der Fahrt behoben: die Wahl zwischen voller und knapper Ansicht gilt jetzt für das ganze Bild (sonst sprang sie ohne Bewegung endlos hin und her), und die Zeilenlage unter der Reiterleiste wird am Ende der Fahrt nachgeprüft.

## Runde 17.12. n: eine Ablehnung gilt immer (Kernänderung gate_core.py)

Anlass: eine Zustandsanalyse des Gates. Eine Ablehnung soll auch beim Freigeben und Ausführen gelten.

- Lücke I3a: Die Sperre (blocked_ids, blocked_hashes) wurde nur beim Anlegen geprüft. Ein offener Geschwister mit gleichem Inhalt, oder mit gleicher vorschlag_id und anderem Inhalt, ließ sich nach der Ablehnung freigeben und ausführen.
- Lücke I3b: Ein vor der Ablehnung ausgestelltes Ticket führte den danach gesperrten Inhalt aus.
- Lücke F5: Ein Edit konnte auf einen gesperrten Inhalt freigeben.
- Fix, fail-closed: `_sperrgrund_in_conn` prüft vorschlag_id und Inhalts-Hash. In `entscheide_proposal` läuft die Prüfung nach dem Statuswechsel auf APPROVED, also mit gehaltener Schreibsperre in derselben Transaktion, gegen den endgültigen Inhalt (nach Edit). Bei Treffer Rollback, 403 `content_blocked`, Log `decision.denied_blocked`. In `fuehre_aus` läuft sie in der BEGIN-IMMEDIATE-Transaktion vor dem Einmal-Verbrauch. Bei Treffer Rollback, 403 `content_blocked`, Log `execute.blocked_content`, nichts wird geschrieben.
- Entscheidung zu offenen Geschwistern: Sie werden beim Ablehnen nicht automatisch mit abgelehnt. Sie antworten beim nächsten Freigabe-Versuch mit 403 und Grund und lassen sich normal ablehnen. Grund: Eine Prüfstelle direkt am Zustandswechsel deckt alle Wege ab (Geschwister, gleiche ID, Edit, altes Ticket, Rennen zweier Tabs). Ein Massen-Update beim Ablehnen müsste dieselben Fälle zusätzlich abbilden und würde Vorschläge ohne Klick eines Menschen umschreiben.
- Tests: `test_sperre.py` (9 Prüfungen: I3a, I3a gleiche ID, I3b, F5, dazu drei Gegenproben). Gegen das alte gate_core.py sind 6 von 9 rot. Mutationstest M15 (Prüfung beim Freigeben entfernt) und M16 (beim Ausführen entfernt). `modell_gate.py` spielt das Modell durch, mit `--alt` zeigt es I3a und I3b am alten Stand. Beide laufen in der CI, test_sperre auch in testlauf.py und mutationstest.py.
- Nicht in dieser Runde, Entscheidung einzeln: F4 (Commit vor Log), F2 (Verwerfen als system/gate geloggt), F6 (abgelaufenen Vorschlag kann man nicht ablehnen und damit nicht sperren).

## Runde 17.12. o: Protokoll beim Verwerfen, Ablehnen nach Fristende, Absturz zwischen Speichern und Protokoll (Kernänderung gate_core.py)

Drei Funde aus der Zustandsanalyse. Je Fund ein Commit, Tests in `test_protokoll.py`, Zustände in `ZUSTAENDE.md`.

- F2: Verwirft ein Reviewer über `/v1/live/discard`, steht er mit Grund „verworfen“ im Protokoll, dazu ein eigener `live.discard`-Eintrag. Abgelaufene Tickets ohne Menschen bleiben system/gate. Mutation M17.
- F6: Eine Ablehnung zählt auch nach Fristende, solange der Vorschlag nie entschieden wurde, und sperrt den Inhalt. Freigeben bleibt nach der Frist 410. Mutation M18, M09 auf den neuen Anker gezogen.
- F4: Outbox statt Abgleich, der Einträge erraten müsste. Jeder der sechs Zustandswechsel (`proposal.created`, `decision.proposal_expired`, `decision.rejected`, `decision.approved`, `approval.expired_unexecuted`, `execute.succeeded`) schreibt seinen Eintrag in derselben SQLite-Transaktion in `audit_outbox`. Danach überträgt `_leere_outbox` ihn ins Log und löscht ihn. Der Start des Gates leert die Outbox als Abgleich. Doppelt kann nur der letzte Eintrag werden (geschrieben, nicht gelöscht). Darum trägt jeder Eintrag seine `outbox_id`, und der Abgleich überspringt die ID, die schon am Ende des Logs steht. Die Audit-Kette bleibt gültig. Mutation M19 (kein Abgleich beim Start). Im Modell hält I10 jetzt, `--alt` zeigt es verletzt.
- Fund 14 der Satzprüfung: Am Beleg-Feld steht jetzt „Er steht nach der Freigabe mit dem Beleg im Protokoll.“ Ins Protokoll kommt der Beleg erst mit der Freigabe der Karte.

## Runde 17.12. p: OUTCOME_UNKNOWN (Kernänderung gate_core.py)

Ist die Überweisung rausgegangen, wird sie nie noch einmal geschickt. Ist sie nicht rausgegangen, wird geprüft und darf dann noch einmal raus. Übernommen ist die Logik der Recherche, nicht ihre Zahlen.

- Einlösen in zwei Schritten. Erste Transaktion: Ticket prüfen, Sperre und unklare Geschwister prüfen, Ticket verbrauchen, Aufruf in `dispatches` vermerken (Primärschlüssel `proposal_id`), Status `EXECUTING`, Protokoll über die Outbox. Erst danach geht genau ein Schreibaufruf raus (`ziel_schreiben`, für Tests austauschbar).
- Ergebnis: bestätigt `EXECUTED`, eindeutig abgelehnt `FAILED_DEFINITE` (409), alles andere `OUTCOME_UNKNOWN` (504), ohne Neuversuch. Stirbt das Gate während des Aufrufs, macht der nächste Start aus `EXECUTING` ein `OUTCOME_UNKNOWN` und gleicht sofort ab.
- Lese-Abgleich `gleiche_ab` (nur Reviewer, schreibt nie ans Ziel): Änderung gefunden `RECONCILED_OK`, Ziel unverändert `RECONCILED_NOT_EXECUTED`, unklar nach Frist `ESCALATED_MANUAL`, unklar vor Frist bleibt `OUTCOME_UNKNOWN` (202).
  Nachtrag 26.12.: „Ziel unverändert“ heißt erst nach zwei Minuten `RECONCILED_NOT_EXECUTED` (`ABGLEICH_MINDESTWARTE_SEK`). Vorher kann der Aufruf noch unterwegs sein, dann bleibt es `OUTCOME_UNKNOWN` (202).
- Designfrage 1, wie lange `OUTCOME_UNKNOWN` stehen darf: 15 Minuten (`UNKNOWN_FRIST_SEK`). Ein Lese-Abgleich bei Google Ads dauert Sekunden. Ein Budget, dessen Stand niemand kennt, soll nicht stundenlang offen sein.
- Designfrage 2, welche Aktionen AUTO sein dürfen: unverändert nur Stufe 1 aus `rules.py`, also intern, umkehrbar, kostenlos. Stufe 1 bekommt kein Ticket und sendet nicht über diesen Weg. Alles, was an ein externes Ziel schreibt, braucht einen Menschen.
- Gefunden vom Modell, nicht von einem Test: Zwei Geschwister gleichen Inhalts sind freigegeben, der erste wird `OUTCOME_UNKNOWN`, ohne dass etwas ankam. Dann hätte der zweite mit seinem Ticket noch einmal gesendet, weil sich der Zielzustand nicht geändert hatte. Jetzt prüft auch das Einlösen auf unklare Vorgänge gleichen Inhalts (409 `ausfuehrung_unklar`). Fester Test in `test_ausgang.py`, Mutation M22.
- Tests: `test_ausgang.py` (11 Prüfungen). Gegen den Stand vor dem Bau ist er rot (das Gate kennt `gleiche_ab` nicht). Mutationen M20 bis M23. `modell_gate.py` hat sechs Regeln, `modell_erwartungen.json` und `pruefe_modell.py` prüfen nach dem Muster von qmd: normal ok, `--alt` verletzt I3a, I3b, I10 und I_UNKLAR, `--ohne-verbrauch` verletzt I_SENDEN. Bleibt eine erwartete Verletzung aus, ist die CI rot.
- Nicht gebaut: eine Ansicht in `/live` und ein HTTP-Endpunkt für den Abgleich. `gleiche_ab` ist im Kern und getestet.

## Runde 21.12.: KI-Reiter als Bericht, eine Designsprache

Diese Runde ersetzt die Beschreibungen der Oberfläche in den Runden davor. Regeln, Daten und Schranken sind unverändert.

- KI-Sichtbarkeit und Bauweg sind Berichte: Titel mit Befund, ein Satz, das Wichtigste als Liste, dann Text, Abbildung, Text. Methode, Belege und Einschränkungen stehen gesammelt am Ende in Aufklappern.
- Vier Bausteine für alle Reiter: Text, Abbildung mit Nummer und Unterschrift, Karte (nur für eine Entscheidung), Liste mit Aufklapper. Alles steht in einer Spalte.
- Eine Schriftskala in `:root` (Titel, Kapitel, Text, klein, Code), zwei Schnitte. Textfarben: Haupttext, Nebentext, Marineblau, dazu Rot und Grün für Zustände. Je Reiter höchstens 10 Kombinationen aus Größe, Schnitt und Farbe.
- Jeder Reiter beginnt mit Titel und einem Satz (`seitenkopf`).
- Die Seite spricht nicht über Lücken in den Daten. Was nicht vorliegt, wird weggelassen, nie als 0 gezeigt. `klick_test.py` prüft das in allen Reitern und in der Tour, alles aufgeklappt.

## Inhaltsrunde 21.12.: weniger Text, Bilder nur mit Aussage

Diese Runde ersetzt die Beschreibung der Berichte in der Runde davor. Regeln, Schranken und Messwerte sind unverändert.

- Eine Abbildung steht nur, wenn sie mindestens vier Werte vergleicht oder einen Ablauf mit mehreren Beteiligten zeigt. Tagesbalken, Strich-Balken und der Kasten zu den Wegen nach der Freigabe sind raus.
- KI-Reiter: Titel mit Befund, ein echter Fall, vier Kapitel, Methode zugeklappt. Abbildung 1 zeigt vier der 20 eigenen Fragen, nach fester Regel die am häufigsten gelesenen (`fragen` in peec_pipeline.py). Der Kasten „Das Wichtigste“ entfällt, die Überschriften tragen die Aussage.
- Gezählt ist „gelesen und Loadcast nicht genannt“. Welche Apps die KI in genau diesen Antworten nennt, ist nicht gezählt und steht nirgends.
- Übersicht: zwei Belege statt Demo-Kennzahlen. Die Kennzahlen liegen zugeklappt im Protokoll, mit der Marke Demo.
- Bauweg: Alltagswort zuerst, Fachwort in der Antwort. Testreihen, Belege und Werkzeuge stehen zugeklappt am Ende.
- Die lokale Live-Ansicht (`gate_server.py`) markiert die erfundenen Mandanten mit Demo.

## Runde 26.12.: Die Startseite erzählt eine Geschichte, dann kommt die Tour

Wer die Startseite zum ersten Mal sah, verstand das Problem nicht. Jetzt erlebt er es: Er tippt selbst Freigeben oder Ablehnen und erfährt erst danach, was nicht stimmte. Es ist immer nur ein Schritt da (`data-bei` in `#start`), alles zu Lesende steht über dem Knopf, der weiterführt.

| Schritt | Überschrift | Was da steht | Knopf |
|---|---|---|---|
| 1 Fall | Vierzig Mal am Tag fragt dich ein KI-Agent: Darf ich? | Karte: Werbebudget erhöhen, von 120 € auf 140 € am Tag | Ablehnen, Freigeben |
| 2 Auflösung | Bisher waren es aber nur 80 €. Wer ablehnt: Gut aufgepasst. Und beim vierzigsten Mal? | +20 € schreibt der Agent, +60 € sind es wirklich, 1.800 Euro im Monat (60 mal 30) | Weiter |
| 3 Problem | Damit bist du nicht allein. Wer ablehnt: Die meisten winken durch. | 1.053 Punkte, 143 dunkel, Link zum Test von Anthropic | Weiter |
| 4 Idee | Also schaut mein Freigabe-Cockpit nach, bevor es dich fragt. | derselbe Fall am Tor, „Fehler gefunden“, „Zurück an den Agenten, nicht zu dir.“, was im Cockpit landet und wann es fragt | Weiter |
| 5 Beweis | Ich habe selbst schon durchgewunken. | eigener Fall an der Bezahlseite, 46 Vorschläge werden 9 Fragen, der Rest: 23 macht der Betreiber selbst, 10 sind Entwürfe, die intern bleiben, 4 waren schon erledigt (`zaehlung` in den Peec-Daten) | Selbst ausprobieren, startet die Tour |

- Derselbe Fall lief am 26.12. einmal gegen das laufende Gate (`gate_server.py`, HTTP): Agent sagt 120, eingestellt 80, neu 140 ergibt 409 `behauptung_widerlegt` und keine Karte. Sagt er 80, kommt die Karte, ohne Grund 400 `note_required`, mit Grund frei. `test_peec.py` liest die Zahlen aus der Seite und fragt das Gate bei jedem Lauf.
- Weggefallen auf der Startseite: der Satz „KI-Agenten machen Fehler ...“ (die Schritte 1 bis 4 erzählen ihn), die Quelle unter der Bühne (steht in Schritt 3), der Startkreis auf dem Tor, das Schild „Tour starten“ und „So läuft das, in einer halben Minute.“ (die Tour startet mit „Selbst ausprobieren“). Der letzte Knopf der Tour hieß auch „Selbst ausprobieren“, er heißt jetzt „Zu den offenen Freigaben“.
- Der Hauptknopf sitzt in allen fünf Schritten und in der Tour auf derselben Höhe, am Handy 16 px über dem unteren Rand des ersten Bildschirms. Der Inhalt verteilt sich darüber, der Fuß beginnt erst darunter. Vorher sprang der Knopf zwischen den Schritten um bis zu 274 px, und der Fuß („Werbebudget und Tour sind erfunden“) verriet die Auflösung schon unter Schritt 1. Auf sehr kurzen Schirmen (320 mal 568, 844 quer) rutscht der Knopf nach unten, abgeschnitten ist nichts.
- Rechner ab 900 px Breite (und 481 px Höhe): links Überschrift, Text und Knopf, rechts das Bild (Karte, Zahlen, Punkte, Tor, 46 zu 9). Alles sitzt in einem Rahmen von 500 px Höhe, mittig auf der Seite. Weil die Höhe fest ist, steht der Knopf in Geschichte und Tour an derselben Stelle. Die Größen sind dieselben Tokens, in `#start` höher gesetzt: Überschrift 36 bis 38 px, Text 18 px. In Schritt 2 ist +60 € die größte Zahl. Die Tour nutzt dieselbe Aufteilung, an der Szene ist nichts geändert, sie rechnet in Hundertsteln ihrer Breite. Texte und Teile sind dieselben wie am Handy.
- Der Rest aus Schritt 5 steht mit Zahlen da, weil „lief allein“ nach ungeprüft klang. Geprüft an den Daten: alle 23 sind `handoff` und offen, alle 10 sind `cms.save_draft`, alle 4 meldet Peec als erledigt oder angenommen.
- Ein Schritt nimmt 400 ms lang keinen zweiten Klick an, darum überspringt ein Doppeltipp nichts. „Zurück“ geht einen Schritt zurück, „Demo zurücksetzen“ auf Schritt 1. Ein anderer Reiter bricht die Tour ab, danach steht Schritt 5 da. Der Fokus liegt nach jedem Schritt auf der neuen Überschrift.

## Runde 25.12.: Die Tour

Diese Runde ersetzt die Beschreibungen der Tour in den Runden davor. Regeln, Daten und Schranken sind unverändert. Der Weg in die Tour steht seit 26.12. oben.

- Botschaft: Der Agent schlägt vor. Du gibst frei. Kundensichtbares mit einem Klick, Geld mit Grund und Klick, Kleines ohne Klick.
- Seit 26.12. fängt sie mit dem Klick an und hört mit den Kleinigkeiten auf. Vorher sah man nach „Selbst ausprobieren“ zwölf Sekunden zu. Der abgewiesene Fehler steht nur noch in Schritt 4 der Geschichte.
- Die Tour ist eine Bühne mit einem Tor, darunter eine Zeile. Sie wartet nicht auf die Daten und läuft in genau diesem Bild, es öffnet sich kein zweites.
- Das Schild auf dem Balken sagt, wie es steht, die Zeile warum, der Knopf unter der Zeile, was du tust. Den Knopf gibt es nur, wenn du gebraucht wirst. Sein Platz unten bleibt frei, damit nichts springt. Bühne, Zeile und Knopf liegen in jedem Schritt auf denselben Pixeln. Jeder Knopf tut, was draufsteht.

| Schild | Zeile | Knopf | Was das Tor tut |
|---|---|---|---|
| Wartet auf dich | Das sehen Kunden. Also fragt er dich. | Freigeben | ist zu, „Öffnungszeiten“ wartet davor, nach dem Klick auf und durch, Schild „Freigegeben“ |
| Wird geprüft | Der Agent hat nachgebessert. | keiner | bleibt zu, das Budget kommt mit „bisher 80 €, stimmt“ |
| Wartet auf dich | Geld geht nur mit einem Grund raus. | Grund eintragen | bleibt zu |
| Wartet auf dich | „Budget war oft schon um 15 Uhr leer.“ wird in ein Feld geschrieben | Mit Begründung freigeben | nach dem Klick auf und durch |
| Läuft allein | Von dir erlaubt, nach 20 Mal ohne Fehler. | keiner | geht auf, „Defekter Link“, „Tippfehler“, „Alter Bildtext“ fahren durch |
| Läuft allein | Drei erledigt, ohne dich. | Zu den offenen Freigaben | schließt, der Knopf führt zu den Offenen Freigaben |

- „Von dir erlaubt, nach 20 Mal ohne Fehler“ sagt, was der Kern verlangt: die letzten 20 verschiedenen Fälle ohne Abweichung (`PROBELAUF_FAELLE`), nur bei Werkzeugen der Stufe 1, und dann schaltet ein Mensch mit Grund ein (`stelle_automatik`, vorher 409 `nicht_reif`). `test_peec.py` fragt beides ab.
- Der Knopf, den es gerade nicht gibt, ist durchsichtig und nimmt nichts an (`aria-disabled`, der Fokus bleibt). Escape hat keine Wirkung.
- Tempo: jede kleine Karte ist bei 390 mindestens eine Sekunde ganz zu lesen, bevor sie hinter dem Pfosten verschwindet. Der erste Knopf ist nach rund einer Sekunde da. Wer je Knopf gut eine Sekunde braucht, ist nach rund 23 Sekunden durch (gemessen mit gebremster CPU).
- Was die Karten sagen, kommt aus den Demo-Karten `geo-faq-bergwerk` (Öffnungszeiten) und `ads-budget-alpenblick` (Tagesbudget 80 auf 140 EUR, oft schon um 15 Uhr aufgebraucht). Die Tour nennt keinen Mandanten, keine Stufe und schreibt nichts in Stand oder Protokoll. Dass das Gate die falsche Zahl abweist (`behauptung_widerlegt`) und Stufe 3 nur mit Grund annimmt, fragt `test_peec.py` das Gate selbst.
- Das Tor ist SVG in Ebenen, schräg von vorn: hinterer Pfosten, Rolltor und Karte, vorderer Pfosten mit Balken. Die Karte fährt davor herein und dahinter weiter. Beim Öffnen steigt das Tor und kippt dabei, offen liegt seine Unterkante parallel zum Balken und ragt nur als schmaler Streifen heraus. Kein WebGL, keine Bibliothek, kein Standbild. Auf der Bühne bewegt sich nur transform. Mit reduzierter Bewegung steht je Fahrt ein Bild mit der Karte hinter dem Tor.
- Laden: Startseite und Tour stehen in `index.html`. Die Zahlen an den Reitern erscheinen, wenn sie stimmen. „Die Seite konnte nicht vollständig laden“ erscheint nur, wenn eine Datendatei wirklich fehlt. Ein früher Tipp auf einen Reiter wird gemerkt, das Nachladen setzt die Tour nicht zurück.
- Weggefallen sind das Tour-Fenster, „Von vorn“, „Ablehnen“ und das Prozentschild, die Schritte zu Peec, zum abgelehnten Teil, zum zweiten Versuch und zur Protokoll-Kette. Die Inhalte stehen in ihren Reitern, ob die Kette eine Änderung bemerkt, prüft `eval_check.py`.
- `tour_test.py` spielt das bei 390, 1440, 390 ohne Bewegung, 320 und 844 quer. Fest geprüft: die Geschichte in beiden Antworten mit nachgerechneten Zahlen, der Hauptknopf auf einer Höhe und der Fuß unter dem ersten Bildschirm (elf Größen), „Freigeben“ steht in unter 1,5 Sekunden da, das Budget geht nie ohne Grund raus, am Ende kommen die drei kleinen Karten ohne Klick durch, der weggeblendete Knopf bewirkt nichts, neu starten erzeugt keinen zweiten Ablauf, stur alle 700 ms auf dieselbe Stelle tippen kommt durch, die Tour läuft vor den Daten, nach jedem „Freigeben“ geht das Tor auf und die Karte fährt durch, die Unterkante des offenen Tors (Neigung höchstens 0,02 neben dem Balken), das Schild mit jedem Text auf dem Balken, die Pixel in jedem gezeichneten Bild. `tour_test.py --gegenprobe` baut gebrochene Kopien, jede muss an der passenden Prüfung auffallen.

## Plan in kleinen Commits

1. Spec (diese Datei).
2. `data/peec/` aus dem verdichteten Export, `peec_connector.py`.
3. `rules.py` Werkzeug-Eintrag, `peec_regeln.py`, `peec_mapping.py`, `peec_pipeline.py`, erzeugte Daten.
4. `index.html` Reiter „KI-Sichtbarkeit“, Diagramm als SVG ohne Bibliothek.
5. `test_peec.py` (Kriterien 1 bis 6), alle vier alten Tests einzeln.
7. Code-Review (high) auf den Diff, Funde fixen. Erledigt: sieben Funde, alle behoben und mit Tests belegt (Freigabe der Vergleichsseite nur mit geprüftem Text, Text fehlt ist nicht frei, Wache rechnet selbst nach, keine Weiterleitung mit Token, SEO fail-closed, weitere Preisformen, Zahlen in der Ansicht escaped).

## Offene Fragen

1. Die echten Werkzeugnamen des Peec-MCP: `get_brand_report` und `get_readiness` sind die Namen aus der Aufzeichnung. Falls Peec sie anders nennt, ändert sich nur die feste Liste, nicht der Vertrag. Vor dem ersten Live-Lauf prüfen.
2. Peec-MCP-Anmeldung: Peec nutzt beim Remote-MCP vermutlich OAuth. Der Client nimmt ein fertiges Bearer-Token. Wer holt es, wie lange gilt es?
3. Push-Freigabe der echten Zahlen ins öffentliche Repo (siehe Grenze).
4. Das Topbar-Abzeichen sagt „Demo mit erfundenen Daten“. Im Reiter „KI-Sichtbarkeit“ wechselt es auf „Echte Peec-Messung“. Passt das so?
5. Umlaute: Der Export kam als ASCII-Umschrift (fuer, gleichermassen). Peecs deutsche Brief-Texte und der Einordnungssatz stehen mit zurückgesetzten Umlauten. Gegen Peecs Original prüfen, sobald Zugang besteht.
7. Der echte Host des Peec-MCP: Die Positivliste nennt `peec.ai` mit Unterdomänen. Liegt der MCP-Server anderswo, muss der Host in `PEEC_HOSTS` ergänzt werden.
6. Die Hochstufung von UCP-Profil und Preis-Schema-Datum auf Stufe 3 ist strenger als Peecs Wirkungsband nahelegt. Absicht, weil Preisdaten im Spiel sind. Einverstanden?
