# Peec-Anbindung und Oberfläche: was gilt und warum

Stand 27.12.2026. Was in früheren Runden anders war, steht in der Git-Historie dieser Datei.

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
                          index.html, Reiter „KI-Sichtbarkeit“ und „Offene Freigaben“
```

Die Stufe kommt nicht aus dem Mapping, sondern aus `rules.bewerte_risiko(rules.bestimme_server_risikofaktoren(werkzeug, hochstufung))`.
Das Mapping wählt nur Werkzeug und, wo nötig, eine Hochstufung. Eine Herabstufung ist dort technisch nicht möglich.

## Mapping Peec-Aktion zu Cockpit-Vorschlag

| Peec | Werkzeug im Cockpit | Stufe | Anzahl | Begründung |
|---|---|---|---|---|
| CONTENT_BRIEF | `cms.save_draft` | 1, läuft allein | 10 | Ein Entwurf ist intern, voll umkehrbar, kostet nichts. Er erscheint im Sammelbericht. Die Live-Schaltung ist ein eigener Vorschlag auf Stufe 3. |
| SEO_ISSUE an der eigenen Seite: llms.txt, Sitemap teilen, JSON-LD, Organization-Schema, Open Graph, Inhalt ohne JavaScript, Markdown für Agenten | `cms.update_site_meta` | 2, ein Klick | 8 | Öffentlich sichtbar für Crawler und KI, aber ohne Preis, ohne Werbeaussage, mit einem Deploy zurückzunehmen. Agent surface einer Seite (agentenlesbare Fassung, Menschen sehen das Original) fällt in dieselbe Klasse. |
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

`peec_pipeline.py` rechnet sie aus der Aufzeichnung, `test_peec.py` prüft jede Zahl. Die Seite zeigt eine Auswahl davon als Bericht.

- Vorher 6 von 924, nachher 24 von 1.194. Der Einordnungssatz steht wörtlich in den Daten.
- Gelesen gegen genannt: 192 von 2.118 gelesen, 30 von 2.118 genannt.
- Marken-Anteil: jede Marke „N von 2.118“.
- Nur in den Daten, nicht auf der Seite: Nennungen je Tag mit Nenner, Readiness, Zeitplan (7 und 14 Tage nach Freigabe, also 15.11. und 22.11.). Beide Termine fallen nach der Kündigung am 13.11., darum stehen sie als Lücke da, nie als 0 (`pruefe_messwert`).
- Beschriftungen messen, sie urteilen nicht: kein „Erfolg“, kein „stark“, keine Rate ohne Nenner.
- Peec liefert nur Messwerte. Der Vergleich gilt nur gegen den eigenen Vorher-Wert, er belegt keine Ursache.

## Connector (`peec_connector.py`)

- Erlaubte Werkzeuge als `frozenset`: `list_actions`, `get_action`, `get_optimize_content`, `get_brand_report`, `get_readiness`. Prüfung vor jedem Aufruf, in beiden Modi. Anderer Name: `PeecWerkzeugVerboten`, kein Netzaufruf.
- Replay (Standard, ohne `PEEC_MCP_URL`): liest `data/peec/<werkzeug>.json`. Jede Datei trägt `formerCall` mit dem Aufruf, der sie erzeugt hat. Argumente müssen zum `formerCall` passen, sonst Fehler statt stiller Ersatz.
- Live (mit `PEEC_MCP_URL`): MCP Streamable HTTP mit `urllib` (JSON-RPC 2.0, `initialize`, `notifications/initialized`, `tools/call`, Antwort als JSON oder SSE, `Mcp-Session-Id`). Token nur aus `PEEC_MCP_TOKEN`. `http://` nur für Loopback, sonst `https://`.
- Keine Weiterleitungen: eine 3xx-Antwort bricht ab, damit das Bearer-Token nie an einen fremden oder unverschlüsselten Host geht (Test).
- Token nie im Log, nie im Audit, nie in `repr`. Das Aufruf-Log hält Werkzeug, Argumente, Modus und Zeit.
- Lokale IDs `a01` bis `a46` statt Peec-Projekt-IDs.

## Neues Werkzeug `cms.update_site_meta`

Für die Anbindung kam in `rules.py` nur dieses Werkzeug dazu, in `WERKZEUG_RISIKO_TABELLE` (öffentlich, sonst nichts) und `WERKZEUG_ARG_SCHEMA` (`page`, `aenderung`, beide Pflicht).
Warum nötig: Die SEO-Befunde von Peec (llms.txt, Sitemap, JSON-LD, Open Graph) sind keine Seiten. Sie über `cms.publish_page` zu schicken, würde einen Artikel-Livegang und eine Metadaten-Änderung in einen Topf werfen.
Warum keine Schwächung: Es landet serverseitig auf Stufe 2, nie darunter, und fällt mit seinem festen Schema unter Inhalts-Sperre und Schema-Prüfung. Die Schleifentests in `test_review_funde.py` laufen auch über dieses Werkzeug. Das Gate protokolliert es nur, wie jedes Werkzeug ohne simuliertes Zielsystem.

## Was die Wache und der Connector abwehren

Zwei Code-Reviews und eine weitere Prüfung vom 16.12.2026 haben die Anbindung angegriffen. Jeder Angriff ist ein Test in `test_peec.py` (Funktion `angriffe`, dazu `R2 …` und `AG …`).

| Angriff | Schutz |
|---|---|
| Andere Argumente als in der Peec-Aktion | `fuehre_aus` leitet die erwarteten Argumente aus der Peec-Aktion ab. `page` und `aenderung` müssen gleich sein. Frei ist nur `inhalt`: bei `cms.publish_page` läuft er durch alle Regeln, bei `cms.save_draft` bleibt der Entwurf intern. |
| Falscher Typ, Titel oder falsches Ziel im Vorschlag | Die Wache holt die Aktion über `peec_id` aus der Quelle (`lade_quelle`), live wie im Replay. Fehler der Quelle werden zu einer Ablehnung, nicht zu einer Ausnahme. Entwürfe gehen nur unter `entwurf/`. |
| `template_action` in Kleinbuchstaben | Bleibt ein Handoff. |
| Regeln mit anderer Schreibweise umgehen | Vor jeder Regel wird normalisiert: HTML-Entities, NFKC, unsichtbare Zeichen, Bindestriche. Erkannt werden auch Dezimalpunkt, CHF, USD, £, Abo, Gebühr, „Nr. 1“, „bessre Wahl“ und „schlägt“. Live-Text mit Buchstaben außerhalb von Latein und Latin-1, etwa kyrillischem а, wird abgelehnt. |
| Eigener Satz als Fragen-Zitat getarnt | Die Ausnahme gilt nur für Fragen, die wortgleich in Peecs Briefs stehen. |
| Vergleichsseite mit anderem Pfad | `compar…`, `alternativ…` und `vergleich` irgendwo im Pfad, `vs` und `versus` auch hinter `?`, `#` und `=`. |
| Wertung mit erfundenem Beleg | Als Beleg zählt nur ein Link (`https://…`) oder ein Dateiverweis (`datei:….pdf`), dazu der Name. Beides steht nach der Freigabe im Protokoll. Ob der Beleg stimmt, prüft niemand automatisch. |
| Anderer Text als der freigegebene | Bei `cms.publish_page` muss die Entscheidung genau den Live-Text tragen, der freigegeben wurde. |
| Token an fremde Hosts | Es geht nur an `peec.ai` und dessen Unterdomänen, nicht an IP-Adressen und nicht an URLs mit Benutzerdaten. Loopback bleibt nur für den Test-Server. |
| Punkt am Hostende (`http://localhost./mcp`) | Prüfung und Verbindung nutzen denselben normalisierten Host. Sonst wäre das Token im Klartext an einen Proxy gegangen. |
| Antwort Byte für Byte getröpfelt | 60 Sekunden Gesamtfrist für jede Antwort, gelesen in Stücken. |
| Titel in Peec geändert | Die deutsche Zeile hängt an der Peec-ID (`WAS_ER_TUT`), der wortgleiche Titel ist der zweite Weg. Weicht er ab, bleibt die Zeile mit einem Hinweis stehen. |

## Die Oberfläche

**Ein Postfach.** Alles, was ein Ja braucht, liegt unter „Offene Freigaben“: die vier Demo-Karten und die neun Peec-Vorschläge.
- Dieselbe Vorlage, dieselben Knöpfe, dieselbe Bestätigung. Eine Marke sagt, was Demo ist und was echt. Peec-Karten kommen in der Reihenfolge von `heute_zuerst` (`peec_pipeline.py`): Peecs Feld `impact`, dann unsere Stufe, ohne eigene Gewichtung. `test_peec.py` rechnet sie nach.
- Offen ist eine volle Karte, der Rest der Warteschlange steht als schmale Zeilen darunter.
- Was Peec nicht liefert, bekommt keine Zeile. „Mit Auflage“ gibt es bei Peec nicht.
- Fehlt der genaue Text oder ein Beleg, hält das Gate die Karte an und sagt oben warum. Ablehnen geht trotzdem.

**Die Karte** ist aus der Sicht der Person gebaut, die gerade freigibt.
- Offen steht seit 28.12. nur noch, was man zum Entscheiden braucht: für wen, welche Stufe und warum, was passiert, Jetzt und Danach, in einer Zeile was es kostet und ob es sich zurücknehmen lässt. Vorher standen fünf Zeilen mehr da, das wirkte überladen.
- Alles andere liegt hinter genau einem Tipp auf „Alles ansehen“: Diff, Prüfungen, Befund, Empfehlung, Verlauf. Unter dem Wort steht, was dahinter liegt und wie viele Prüfungen grün sind. **Eine rote Prüfung liegt nie dahinter, sie steht darüber.**
- Die Empfehlung ist auch dort noch einmal zu: erst die eigene Meinung, dann die der KI.
- Jetzt und Danach kommen aus dem Diff, also aus dem, was das Ticket bindet, bei Texten ohne den Code drumherum (`diffTextPaar`). Mehr als zwei Zeilen werden gezählt. Die Wirkung kommt aus `risiko_faktoren`, also aus denselben Faktoren, mit denen `rules.py` die Stufe bestimmt.
- **Gegenargument, das offen bleibt:** In einer Studie mit 80 Freiwilligen (arXiv 2611.28454, Vorabdruck) half es am meisten, die Regel und den Verlauf davor zu sehen. Der Verlauf liegt hier hinter dem Tipp. Ob das schadet, ist nicht gemessen.

**Nach einer Entscheidung** bleibt man, wo man ist.
- Die Karte wird an ihrem Platz zur Bestätigung, die nächste offene rückt nach. Gescrollt wird nur, wenn das Ziel nicht ganz zu sehen ist (`zeigeRuhig`), und ohne Bewegung bei `prefers-reduced-motion`.
- „Rückgängig“ öffnet eine freigegebene Karte wieder. Das Protokoll bekommt den neuen Eintrag „Zurückgenommen“, der alte bleibt. Es gibt kein Rückgängig nach einem Nein, nach dem Umstellen einer Regel auf Stufe 1 und nach allem, was die Karte „nicht zurücknehmen“ nennt, etwa einem verschickten Bericht.
- Eine leere Liste zeigt genau eine nächste Aktion. `klick_test.py` prüft das je Aktion am Handy und am Rechner.

**KI-Sichtbarkeit** ist ein Bericht: Titel mit Befund, ein echter Fall, dann Kapitel, die Methode zugeklappt am Ende.
- Entschieden wird dort nichts, der einzige Knopf führt zu den Freigaben.
- Abbildung 1 zeigt vier der 20 eigenen Fragen, nach fester Regel die am häufigsten gelesenen (`fragen` in `peec_pipeline.py`).
- Gezählt ist „gelesen und Loadcast nicht genannt“. Welche Apps die KI in genau diesen Antworten nennt, ist nicht gezählt und steht nirgends.
- Der Stichtag zählt ganz zu vorher. Ohne ihn sind es 3 von 693. Eine Kontrolle gegen andere Marken ist nicht möglich, weil deren Daten nur je Woche vorliegen. Beides steht in der Methode.

**Sammelbericht.** Fälle der Stufe 1 sind eine leise Liste, Einzelheiten stehen hinter einem Klick.
- Die Vertrauenszahl je Regel kommt nur aus `stufe1_historie.berechne_vertrauen()` über die einzelnen Läufe in `data/stufe1-historie-data.js`. Diese Läufe sind erfunden und als Demo gekennzeichnet (`demo: true`).
- Peec hat keine erfundene Historie und darum keine Vertrauenszahl.
- `test_peec.py` (`SB …`) rechnet die Läufe nach, sucht feste Zahlen im Text und prüft, dass ein Fehlertag ohne Lauf den Generator abbricht.

**Stempel-Alarm.** Die Idee stammt aus einer ungeprüften Recherche.
- Gemessen wird nur im Browser die Zeit bis zum Klick, ab dem späteren von „Karte wurde sichtbar“ und „vorige Entscheidung“. Das ist keine Lesezeit, und das Gate kennt sie nicht.
- Er geht an, wenn die letzten 3 oder mehr Entscheidungen einer Stufe alle unter 2 Sekunden lagen und keine abgelehnt wurde. Eine langsamere Entscheidung oder eine Ablehnung schaltet ihn aus. Die Schwellen sind eine Annahme (`PRUEFER_ANNAHME` in `index.html`).
- Die Tests `ST …` in `test_peec.py` führen genau diesen Code aus.

**Sprache und Form** gelten für alle Reiter.
- Vier Bausteine: Text, Abbildung mit Nummer und Unterschrift, Karte (nur für eine Entscheidung), Liste mit Aufklapper. Eine Spalte, eine Schriftskala in `:root`, je Reiter 4 bis 11 Kombinationen aus Größe, Schnitt und Farbe (gemessen am 27.12.). Farbe steht nur, wo sie etwas sagt.
- Eine Abbildung steht nur, wenn sie mindestens vier Werte vergleicht oder einen Ablauf mit mehreren Beteiligten zeigt.
- Die Seite spricht nicht über Lücken in den Daten. Was nicht vorliegt, wird weggelassen, nie als 0 gezeigt. Das prüft der Lücken-Wächter in `klick_test.py`. Leere Wochen einer Kennzahl sind `None`, die Linie lässt sie aus.
- Jeder Satz sagt, ob er die Demo oder das echte Gate beschreibt. `wort_waechter.py` verlangt für Wörter wie „automatisch“, „gemessen“ oder „echt“ je Fundstelle einen Grund.
- Texte über meine Arbeit stehen in der Ich-Form. Ein Modell steht nie als Urheber da, nur als Werkzeug. Prüf- und Mutationszahlen kommen aus den aufgezeichneten Läufen, im Text steht keine feste.
- Felder bleiben hell mit dunkler Schrift, auch wenn der Browser ein dunkles Farbschema vorgibt. Reiter und Hauptknöpfe sind mindestens 44 px hoch, Aufklapper, Textlinks und der Mikrofon-Knopf sind niedriger.
- Statisches Hosting: `noindex`, nur relative Pfade, `vercel.json` schaltet Git-Deploys ab.

## Entscheidungen am Kern

Die Zustände stehen in [ZUSTAENDE.md](../ZUSTAENDE.md), die Angriffe in [ANGRIFFE.md](../ANGRIFFE.md). Hier steht, warum es so gebaut ist.

- **Eine Ablehnung gilt immer.** Die Sperre wird beim Anlegen, beim Freigeben und beim Ausführen geprüft, jeweils in der Transaktion, die den Zustand ändert, und gegen den endgültigen Inhalt nach einem Edit. Offene Geschwister lehnt das Gate nicht mit ab. Sie antworten beim Freigeben mit 403. Eine Prüfstelle direkt am Zustandswechsel deckt alle Wege ab: Geschwister, gleiche ID, Edit, altes Ticket, zwei Tabs. Ein Massen-Update müsste dieselben Fälle zusätzlich abbilden und würde Vorschläge ohne Klick eines Menschen umschreiben.
- **Eine Ablehnung zählt auch nach Fristende**, solange der Vorschlag nie entschieden wurde. Freigeben bleibt dann 410.
- **Protokoll über eine Outbox.** Ein Zustandswechsel und sein Eintrag entstehen in derselben SQLite-Transaktion, danach geht der Eintrag ins Log. Ein Abgleich, der fehlende Einträge erst erraten müsste, entfällt. Doppelt werden kann nur der letzte Eintrag. Darum trägt jeder seine `outbox_id`, und was schon am Ende des Logs steht, wird übersprungen.
- **Höchstens ein Schreibaufruf je Ticket.** Ist die Überweisung rausgegangen, wird sie nie noch einmal geschickt. Ist sie nicht rausgegangen, wird geprüft und darf dann noch einmal raus. Das Ticket ist verbraucht und der Aufruf vermerkt, bevor er rausgeht. Ohne eindeutige Antwort heißt der Vorgang `OUTCOME_UNKNOWN`, ohne Neuversuch.
- **„Ziel unverändert“ heißt erst nach zwei Minuten „nicht ausgeführt“** (`ABGLEICH_MINDESTWARTE_SEK`). Vorher kann der Aufruf noch unterwegs sein.
- **Nach 15 Minuten entscheidet ein Mensch** (`UNKNOWN_FRIST_SEK`). Ein Lese-Abgleich bei Google Ads dauert Sekunden. Ein Budget, dessen Stand niemand kennt, soll nicht stundenlang offen sein.
- **Ohne Klick läuft nur Stufe 1**, also Internes, Umkehrbares, Kostenloses. Sie bekommt kein Ticket. Alles, was an ein externes Ziel schreibt, braucht einen Menschen.
- **Ein Modell sucht mit** (`modell_gate.py`, `pruefe_modell.py`). Es fand einen Fall, den kein Test kannte: Zwei Vorgänge mit gleichem Inhalt sind freigegeben, der erste geht ungeklärt aus, der zweite hätte noch einmal gesendet. Jetzt hält ihn 409 `ausfuehrung_unklar`. Bleibt eine erwartete Verletzung im Modell aus, ist die CI rot.

## Startseite: eine Geschichte in fünf Schritten

Wer zum ersten Mal kommt, soll das Problem erleben, nicht lesen: Er tippt selbst Freigeben oder Ablehnen und erfährt erst danach, was nicht stimmte. Es ist immer nur ein Schritt da (`data-bei` in `#start`), alles zu Lesende steht über dem Knopf, der weiterführt.

Jeder Schritt hat eine Überschrift, einen Textblock und einen Knopf, dazu ein Bild. Text gibt es in zwei Größen, Überschrift und Text (am Handy 26 und 16 px, am Rechner 38 und 18 px). Der Betreiber sah am 28.12. fünf Textblöcke übereinander: „zu viel Text“. Nur der Satz „Beim Ausprobieren passiert nichts Echtes.“ steht kleiner, direkt am Knopf.

| Schritt | Überschrift | Textblock | Bild | Knopf |
|---|---|---|---|---|
| 1 Fall | Vierzig Mal am Tag fragt dich ein KI-Agent: Darf ich? | keiner | Karte: Werbebudget erhöhen, von 120 € auf 140 € am Tag | Ablehnen, Freigeben |
| 2 Auflösung | Bisher waren es aber nur 80 €. Wer ablehnt: Gut aufgepasst. Und beim vierzigsten Mal? | 1.800 Euro mehr im Monat (60 mal 30), und auf der Karte stand davon nichts | +20 € schreibt der Agent, +60 € sind es wirklich | Weiter |
| 3 Problem | Damit bist du nicht allein. Wer ablehnt: Die meisten winken durch. | Test von Anthropic mit Link, 1.053 Menschen, ein Befehl war mit Absicht gefährlich | 1.053 Punkte, an beiden Gruppen steht, wer das ist: 143 Menschen stoppten den Befehl, 910 ließen ihn durch | Weiter |
| 4 Idee | wechselt mit dem, was am Tor passiert, siehe unten | erst ein Satz, dann die drei Stufen, am Ende die Grenze | fünf Vorschläge am Tor | siehe unten |
| 5 Beweis | Ich habe selbst schon durchgewunken. | der eigene Fall an der Bezahlseite in einem Absatz, letzter Satz: Heute entscheide ich bei derselben App Karte für Karte. | das Tor mit der Karte „Meine App, Bezahlseite, Änderung 1 von 4“ | Selbst ausprobieren, führt zu den Offenen Freigaben |

- Derselbe Fall lief am 26.12. einmal gegen das laufende Gate (`gate_server.py`, HTTP): Agent sagt 120, eingestellt 80, neu 140 ergibt 409 `behauptung_widerlegt` und keine Karte. Sagt er 80, kommt die Karte, ohne Grund 400 `note_required`, mit Grund frei. `test_peec.py` liest die Zahlen aus der Seite und fragt das Gate bei jedem Lauf.
- Der Hauptknopf sitzt in allen fünf Schritten auf derselben Höhe, am Handy 16 px über dem unteren Rand des ersten Bildschirms. Der Inhalt verteilt sich darüber, der Fuß beginnt erst darunter. So verrät der Fuß („Werbebudget und Vorschläge am Tor sind erfunden“) unter Schritt 1 die Auflösung nicht. Auf sehr kurzen Schirmen (320 mal 568, 844 quer) darf der Knopf nach unten rutschen, abgeschnitten ist nichts. Schritt 4 passt auch bei 320 mal 568 ganz auf den Schirm. In Schritt 5 steht das Tor am Handy unter dem Text, bei weniger als 621 px Höhe fehlt es.
- Rechner ab 900 px Breite (und 481 px Höhe): links Überschrift, Text und Knopf, rechts das Bild (Karte, Zahlen, Punkte, Tor). Alles sitzt in einem Rahmen von 500 px Höhe, mittig auf der Seite. Weil die Höhe fest ist, steht der Knopf in jedem Schritt an derselben Stelle. Die Größen sind dieselben Tokens, in `#start` höher gesetzt: Überschrift 36 bis 38 px, Text 18 px. Das Tor rechnet in Hundertsteln seiner Breite. Texte und Teile sind dieselben wie am Handy.
- Schritt 5 nennt keine eigenen Zahlen. Bis zum 28.12. standen dort erst 46 Vorschläge aus den Peec-Daten, dann die ersten Karten aus der eigenen App. Beides war zu dünn, um etwas zu beweisen. „Karte für Karte“ stimmt: In der App des Betreibers liegt jede Entscheidung als eigene Karte in der Datenbank.
- Ein Schritt nimmt 400 ms lang keinen zweiten Klick an, darum überspringt ein Doppeltipp nichts. „Zurück“ geht einen Schritt zurück, „Demo zurücksetzen“ auf Schritt 1. Ein anderer Reiter hält das Tor an, danach steht Schritt 4 wieder am Anfang und wartet. Von den Offenen Freigaben zurück steht Schritt 5 da. Der Fokus liegt nach jedem Schritt auf der neuen Überschrift.

## Schritt 4: fünf Vorschläge am Tor

- Botschaft: Das Cockpit nimmt dir das Kleine ab und fragt nur, wo es auf dich ankommt. Bis zum 28.12. zeigte Schritt 4 nur den Fehlerfall, und eine Tour hinter Schritt 5 zeigte Stufe 2 und 1. Der Betreiber klickte beides durch und sah den Nutzen erst spät und das Tor doppelt. Seitdem stehen alle drei Stufen in Schritt 4, die Tour ist weg.
- Es steht alles still, bis der Leser tippt. Das Schild auf dem Balken nennt die Stufe, die Überschrift, was gerade passiert, der Knopf, was du tust. Unter dem Tor stehen die drei Stufen, die gerade am Tor ist, steht dunkel da. Auf jeder Karte steht oben der Ort (Website, Google Ads), die Stufe steht nur am Tor.
- Die Stufen: „Stufe 1 Klein und 20 Mal ohne Fehler. Läuft allein.“, „Stufe 2 Kunden sehen es. Ein Klick.“, „Stufe 3 Es kostet Geld. Nur mit Grund.“

| Schild | Überschrift | Text | Knopf | Was am Tor passiert |
|---|---|---|---|---|
| Freigabe | Also schaut mein Freigabe-Cockpit nach, bevor es dich fragt. | Der Agent hat fünf Vorschläge. | Vorschläge prüfen | ist zu, „Defekter Link“ wartet davor |
| Stufe 1 | Drei kleine laufen allein durch. | die Stufen | keiner | geht auf, „Defekter Link“, „Tippfehler“, „Alter Bildtext“ fahren durch, dann schließt es |
| Stufe 2 | Das sehen Kunden. Also fragt es dich. | die Stufen | Freigeben | „Skiservice-Zeiten“, jetzt bis 17 Uhr, danach bis 19 Uhr, nach dem Klick auf und durch |
| Stufe 3 | Jetzt die Karte vom Anfang. | die Stufen | Vorschlag prüfen | Budget auf 140 €, der Agent sagt „bisher 120 €“ |
| Fehler gefunden | Diesmal merkt es das Cockpit. | die Stufen | Zurück an den Agenten | bleibt zu, „Eingestellt: 80 €“ erscheint, alles rot |
| Stufe 3 | Jetzt stimmt die Zahl. Jetzt fragt es dich. | die Stufen, nach dem Klick der Grund im Feld | Mit Begründung freigeben | „bisher 80 €“, stimmt. Erst wenn der Grund im Feld steht, geht das Tor auf |
| Freigegeben | Von fünf brauchten dich nur zwei. | Zahlen prüft es selbst nach. Ob ein Satz stimmt, liest du. | Weiter | ist offen, die Karte ist durch |

- Die Überschrift hat immer Platz für drei Zeilen und der Text für drei, darum springt beim Wechsel nichts. Vorgelesen wird nur die Überschrift (`aria-live`).
- Der Text am Ende nennt die Grenze: Das Gate vergleicht Zahlen und Zustände mit dem Ziel, den Sinn eines Satzes prüft es nicht.
- Der Budget-Fall kommt bewusst vom Anfang wieder, denn genau das prüft das Gate wirklich (`behauptung_widerlegt`). Was eingestellt ist, erscheint erst mit der Prüfung auf der Karte: Das hat nicht der Agent gesagt, das hat das Cockpit nachgesehen.
- Der Schlusssatz ist gezählt: fünf Vorschläge, bei zweien wird der Mensch gefragt. `tour_test.py` zählt das bei jedem Lauf nach.
- „20 Mal ohne Fehler“ sagt, was der Kern verlangt: die letzten 20 verschiedenen Fälle ohne Abweichung (`PROBELAUF_FAELLE`), nur bei Werkzeugen der Stufe 1, und dann schaltet ein Mensch mit Grund ein (`stelle_automatik`, vorher 409 `nicht_reif`). `test_peec.py` fragt beides ab.
- Der Knopf, den es gerade nicht gibt, ist durchsichtig und nimmt nichts an (`aria-disabled`, der Fokus bleibt). Escape hat keine Wirkung.
- Tempo: jede kleine Karte ist bei 390 mindestens eine Sekunde ganz zu lesen, bevor sie hinter dem Pfosten verschwindet. Der Knopf zu Stufe 2 kommt frühestens nach 0,9 Sekunden, damit ein Doppeltipp nichts freigibt.
- Was die Karten sagen, kommt aus den Demo-Karten `geo-faq-bergwerk` (Skiservice-Zeiten, 17 statt 19 Uhr) und `ads-budget-alpenblick` (Tagesbudget 80 auf 140 EUR, oft schon um 15 Uhr aufgebraucht). Schritt 4 nennt keinen Mandanten und schreibt nichts in Stand oder Protokoll. Dass das Gate die falsche Zahl abweist und Stufe 3 nur mit Grund annimmt, fragt `test_peec.py` das Gate selbst.
- Das Tor ist SVG in Ebenen, schräg von vorn: hinterer Pfosten, Rolltor und Karte, vorderer Pfosten mit Balken. Die Karte fährt davor herein und dahinter weiter. Beim Öffnen steigt das Tor und kippt dabei, offen liegt seine Unterkante parallel zum Balken und ragt nur als schmaler Streifen heraus. Kein WebGL, keine Bibliothek, kein Standbild. Auf der Bühne bewegt sich nur transform. Mit reduzierter Bewegung steht je Fahrt ein Bild mit der Karte hinter dem Tor.
- Laden: Die Startseite steht in `index.html` und wartet nicht auf die Daten. Die Zahlen an den Reitern erscheinen, wenn sie stimmen. „Die Seite konnte nicht vollständig laden“ erscheint nur, wenn eine Datendatei wirklich fehlt. Ein früher Tipp auf einen Reiter wird gemerkt, das Nachladen setzt Schritt 4 nicht zurück.
- Ob die Protokoll-Kette eine Änderung bemerkt, zeigt nicht die Startseite, das prüft `eval_check.py`.
- `tour_test.py` spielt das bei 390, 1440, 390 ohne Bewegung, 320 und 844 quer. Fest geprüft: je Schritt eine Überschrift, höchstens ein Textblock und zwei Schriftgrößen, die Geschichte in beiden Antworten mit nachgerechneten Zahlen, der Hauptknopf auf einer Höhe und der Fuß unter dem ersten Bildschirm (zwölf Größen), nach einem Klick kommen die drei kleinen Karten ohne weiteren Klick durch, das Budget geht nie ohne Grund raus, der weggeblendete Knopf bewirkt nichts, am Ende steht die Grenze da und nichts verdeckt sie, neu starten erzeugt keinen zweiten Ablauf, stur alle 700 ms auf den Hauptknopf tippen kommt durch und zeigt jede Karte genau einmal, das Tor läuft vor den Daten, nach jedem „Freigeben“ geht es auf und die Karte fährt durch, die Unterkante des offenen Tors (Neigung höchstens 0,02 neben dem Balken), das Schild mit jedem Text auf dem Balken, die Pixel in jedem gezeichneten Bild. `tour_test.py --gegenprobe` baut gebrochene Kopien, jede muss an der passenden Prüfung auffallen.

## Offene Fragen

1. Die echten Werkzeugnamen des Peec-MCP: `get_brand_report` und `get_readiness` sind die Namen aus der Aufzeichnung. Falls Peec sie anders nennt, ändert sich nur die feste Liste, nicht der Vertrag. Vor dem ersten Live-Lauf prüfen.
2. Peec-MCP-Anmeldung: Peec nutzt beim Remote-MCP vermutlich OAuth. Der Client nimmt ein fertiges Bearer-Token. Wer holt es, wie lange gilt es?
3. Der echte Host des Peec-MCP: Die Positivliste nennt `peec.ai` mit Unterdomänen. Liegt der MCP-Server anderswo, muss der Host in `PEEC_HOSTS` ergänzt werden.
4. Umlaute: Der Export kam als ASCII-Umschrift. Peecs deutsche Brief-Texte und der Einordnungssatz stehen mit zurückgesetzten Umlauten. Gegen Peecs Original prüfen, sobald Zugang besteht.
5. Die Hochstufung von UCP-Profil und Preis-Schema-Datum auf Stufe 3 ist strenger, als Peecs Wirkungsband nahelegt. Das ist Absicht, weil Preisdaten im Spiel sind.
