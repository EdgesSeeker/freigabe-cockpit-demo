# Freigabe-Cockpit

Ein KI-Agent schlägt etwas vor, mein Cockpit prüft es nach. Kostet es Geld oder sehen es Kunden, passiert erst etwas, wenn ein Mensch Ja sagt.

**[Selbst ausprobieren](https://edgesseeker.github.io/freigabe-cockpit-demo/)**, ohne Anmeldung, auch am Handy.

![Vier Schritte. Der Agent schlägt vor, von 120 auf 140 Euro. Das Cockpit liest nach, eingestellt sind 80 Euro. Ich entscheide mit Begründung. Die Änderung von 80 auf 140 Euro wird einmal ausgeführt.](docs/ablauf.png)

## Warum

KI-Agenten fragen oft. Wer jedes Mal antworten muss, sagt irgendwann einfach Ja. Mir ist das selbst passiert. Eine KI schlug mir vier Änderungen für die Bezahlseite meiner App vor, ich sagte zu allen auf einmal Ja. Am nächsten Tag stand dort ein Satz, der nicht stimmte.

Im Beispiel oben will der Agent mehr Werbebudget. Er schreibt 120 auf 140 Euro am Tag, das klingt nach 20 Euro mehr. Eingestellt sind aber 80. Es wären also 60 Euro mehr, im Monat 1.800. Das Cockpit liest selbst nach. Schickt der Agent den alten Wert in einem eigenen Feld mit, geht der Vorschlag zurück, bevor ich ihn sehe. Steht er nur im Text, sehe ich auf der Karte trotzdem den echten Wert.

## Wer entscheidet was

| Stufe | Beispiel | Was passiert |
|---|---|---|
| 1 | Interner Entwurf | Kommt ohne Klick durch, aber erst, wenn ein Mensch 20 solche Fälle unverändert freigegeben hat und es dann einschaltet. Einer von zehn wird ausgelost und landet trotzdem bei einem Menschen. |
| 2 | Seite veröffentlichen | Ein Mensch gibt frei. |
| 3 | Werbebudget ändern, Bericht an einen Kunden | Ein Mensch gibt frei und schreibt einen Grund dazu. |

## Was feststeht

- Ein Nein bleibt ein Nein. Derselbe Vorschlag kommt nicht noch einmal durch, bis ein Mensch das Nein zurücknimmt.
- Ein Ja gilt genau einmal und nur für das, was auf der Karte stand.
- Kommt keine klare Antwort zurück, steht der Vorgang unter „Ungeklärt“. Das Cockpit liest dann nur nach und sendet nicht noch einmal.
- Mit dem Not-Aus hält ein Mensch alle Freigaben auf einmal an.

## Was es nicht kann

- Es ist eine Arbeitsprobe. Die Kunden sind erfunden, das Werbekonto ist simuliert, echtes Geld hat es nie bewegt.
- Interne Entwürfe werden heute nur vermerkt. Es gibt dafür noch kein Zielsystem, in das etwas geschrieben wird.
- Es hilft nur, wenn es keinen Nebeneingang gibt. Hat der Agent daneben einen eigenen Zugang zum Werbekonto, etwa über einen Connector mit Schreibrecht, ändert er das Budget dort direkt, ohne Karte. Schreiben darf darum nur das Cockpit, der Agent darf höchstens lesen.
- Von selbst prüft es nur drei Aussagen: ob es eine Kampagne gibt, ob es sie nicht gibt und welches Budget eingestellt ist. Ob ein Budget sinnvoll ist, muss der Mensch wissen.
- Ohne weitere Einrichtung teilen sich alle Prüfer ein Konto. Eine zweite Unterschrift gibt es nicht, auch nicht bei Geld.
- Eine Fehlerquote aus dem echten Betrieb habe ich nicht.

Alle Grenzen stehen in [docs/TECHNIK.md](docs/TECHNIK.md#grenzen).

## Wie es entstanden ist

Die Stufen, Regeln und Grenzen entscheide ich. Den Code schreibt KI, zuerst Gemini, inzwischen Claude Code. Die Tests hat sie auch geschrieben, deshalb reicht mir ein grüner Haken nicht. Ein Skript baut absichtlich Fehler ein und schaut, ob ein Test sie merkt. Dazu sucht eine getrennte KI-Sitzung am laufenden Programm nach Lücken. Am 26.12. fand sie Stellen, an denen das Cockpit „nicht ausgeführt“ sagte, obwohl die Änderung geschrieben war. Alle Tests waren grün. Das ist behoben und hat jetzt eigene Tests.

## Selbst starten

Du brauchst Python 3.12 oder neuer, sonst nichts.

```
python eval_check.py
GATE_DEMO=1 python gate_server.py
```

Unter Windows lautet der zweite Befehl in der PowerShell so:

```
$env:GATE_DEMO=1; python gate_server.py
```

Der erste Befehl prüft 49 Fälle gegen die Regeln. Der zweite startet das Cockpit auf deinem Rechner. Öffne `http://127.0.0.1:8787/live` und gib das öffentliche Demo-Token `demo-reviewer-approver-token-99` ein. Wie du einen echten Agenten anschließt, steht in [docs/TECHNIK.md](docs/TECHNIK.md#lokal-mit-echtem-agenten-testen-mcp--live).

## Mehr lesen

- [docs/TECHNIK.md](docs/TECHNIK.md): alle Regeln mit der Stelle im Code, alle Grenzen, alle Tests
- [ANGRIFFE.md](ANGRIFFE.md): wie jemand das Cockpit austricksen könnte und was dagegen hilft
- [ZUSTAENDE.md](ZUSTAENDE.md): welche Zustände ein Vorgang haben kann
- [docs/BAUWEG.md](docs/BAUWEG.md): wie ich entschieden habe, Schritt für Schritt

Ein Projekt von Ole Fiegenbaum.
