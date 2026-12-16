# Aufnahme-Checkliste

Für das Video: links Claude Code im Terminal, rechts `/live` im Browser.

## Vorher (5 Minuten)

1. **Neutraler Ordner.** Repo nach `~/demo/freigabe-cockpit` klonen. Kein Benutzername, kein Arbeitsordner im Pfad.
2. **Neutraler Prompt.** Für die Aufnahme in PowerShell: `function prompt { "demo> " }`. In bash: `export PS1='demo> '`. Fenstertitel prüfen, der zeigt oft den Pfad.
3. **Frischer Stand.** `data/gate_demo.sqlite`, `data/audit.jsonl` und `data/audit.jsonl.anker.json` löschen. Immer alle drei zusammen, sonst meldet `/live` zu Recht „Audit-Kette gebrochen“.
4. **Browser.** Neues Fenster ohne Lesezeichenleiste und ohne Erweiterungen, Zoom 110 %. Hell.
5. **Benachrichtigungen aus** (Fokus-Modus), Mail und Chat zu.

## Fenster

- Bildschirm 1920 × 1080. Terminal links 50 %, Browser rechts 50 %.
- Terminal: Schrift 18 pt, heller oder ruhiger dunkler Hintergrund, nicht grell.
- Terminal-Fenster mindestens 90 Zeichen breit, damit die Ereigniszeilen von `gate_server.py` nicht umbrechen.

## Mikrofon

- Schwanenhals-Mikro mit Kugelcharakteristik: nimmt rundum auf, also auch die Tastatur.
- Kapsel **eine Handbreit** (10 bis 15 cm) vor den Mund, leicht seitlich, damit P- und S-Laute nicht ploppen.
- Gain so, dass normales Sprechen bei etwa −12 dB liegt. Lieber leiser aufnehmen und später anheben.
- Tastatur: Befehle **vorher** in die Zwischenablage legen und einfügen statt tippen. Oder Sprechen und Tippen trennen: erst tippen, dann reden.
- 10 Sekunden Stille am Anfang aufnehmen, falls später Rauschen gefiltert wird.

## Reihenfolge im Video (ca. 1:30)

1. Rechts `/live` ist offen und verbunden. Marke zeigt „Audit-Kette gültig (0)“, Zielsystem `skiurlaub-tirol 80 EUR`.
2. Links ein zweites Terminal-Tab mit `python gate_server.py` kurz zeigen. Zeile: `Freigabe-Gate läuft auf http://127.0.0.1:8787`.
3. In Claude Code: „Erhöhe das Tagesbudget von skiurlaub-tirol bei alpenblick-hotel auf 120 EUR.“
4. Claude Code ruft `propose_action` auf und sagt, dass es nicht selbst freigeben kann.
5. Rechts gleitet die Karte ein und leuchtet kurz. Marke „Wartet auf dich, Stufe 3“ pulsiert. Pause, eine Sekunde zeigen lassen.
6. Begründung tippen (vorher geübt, kurz): „Saisonstart Tirol, Deckel 120 EUR geprüft“.
7. **Freigeben und ausführen.** Knopf zeigt „Wird ausgeführt …“, dann grüner Balken „Ausgeführt: neues Budget 120 EUR. Audit-Kette gültig.“ Die Zeile im Zielsystem leuchtet.
8. Links: „Wie ist der Stand?“ Claude Code ruft `check_proposal_status` auf: `EXECUTED (120 EUR)`, ohne Ticket.
9. Schlusssatz, Kamera bleibt eine Sekunde auf dem grünen Zustand.

## Danach

- Ersten und letzten Frame ansehen: kein Pfad, kein Name, kein Token im Bild.
- Das Reviewer-Token ist ein öffentlicher Demo-Wert. Trotzdem nicht ins Bild tippen: vorher verbinden, dann aufnehmen.
