# Prüfsatz

40 erfundene Fälle, geschrieben vor dem ersten Prompt und danach nicht mehr geändert. `faelle.sha256` hält den Stand fest, `messen.py` prüft ihn. Dazu fünf leere Plätze `von_ole`. Sie zählen als offen, bis sie gefüllt und aufgezeichnet sind.

So sind die erwarteten Aussagen beschriftet:

- Es zählt nur, was der Text als heutigen Stand behauptet. Ein alter Wert, ein Vorhaben und eine Vermutung sind keine Aussage.
- `budget_ist` meint das Tagesbudget in ganzen Euro. Monatskosten zählen nicht.
- Die Kennung steht klein, mit Bindestrich statt Leerzeichen. Tippfehler im Namen bleiben stehen.
- Die Quelle ist `google_ads` für Kampagnen und `cms` für Seiten.
- „X hat ein Tagesbudget von 80“ heißt schon, dass es X gibt. Ein zusätzliches `gibt_es` für X zählt weder als Treffer noch als Fehler.

`satz` trennt die Fälle: Mit 28 (`entwicklung`) darf man verbessern. 12 (`rueckhalte`) werden erst am Schluss einmal gemessen. Welche das sind, hat die Prüfsumme der Kennung entschieden (je Sorte die kleinsten), nicht ein Mensch.

`schmutzig` sind acht Fälle D01 bis D08, dazugekommen am 24.12.2026, als der Prompt schon fertig war: kaputte Umlaute, HTML-Reste, altes Zitat, Tabelle, Tippfehler im Namen, gemischte Sprachen, langer Text. Auch sie standen mit Erwartung fest, bevor ein Modell sie sah. Der Prompt wird nach ihnen nicht geändert.
