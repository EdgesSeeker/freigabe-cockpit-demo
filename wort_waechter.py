"""Wort-Wächter (Satzprüfung 17.12.): heikle Wörter auf der Seite nur mit Grund.

Die Wörter "automatisch", "dauerhaft", "jede", "gemessen", "versiegelt", "heute" und "echt" stimmen fast nur dort,
wo es um das Gate oder die echte Peec-Messung geht. Auf der statischen Seite beschreiben sie oft nur, was das Gate täte.
Der Wächter listet jede Fundstelle in index.html und generate_data.py (Texte, die die Seite zeigt) und prüft sie gegen
eine kurze Erlaubt-Liste. Jede Zeile der Liste nennt einen Grund. Eine neue Fundstelle ohne Eintrag ist rot.

Bezeichner (heute_zuerst, renderHeuteZuerst), CSS und Kommentare zählen nicht.
"""

from __future__ import annotations

import pathlib
import re
import sys

HIER = pathlib.Path(__file__).resolve().parent
DATEIEN = ("index.html", "generate_data.py")
WOERTER = re.compile(r"(?<![\w-])(automatisch\w*|dauerhaft\w*|jede[rsmn]?|gemessen\w*|versiegelt\w*|heute\w*|echt\w*)(?![\w-])", re.I)

# (Ausschnitt der Zeile, Grund). Der Ausschnitt muss in der Zeile stehen, in der das Wort vorkommt.
ERLAUBT: list[tuple[str, str]] = [
    # echt: echte Peec-Messung oder das echte Gate, ausdrücklich getrennt von der Demo
    ("Die Karten von Loadcast zeigen eine echte Peec-Messung", "Fußzeile trennt echt (Peec) von erfunden (Demo)"),
    ("Echte Vorschläge von Peec", "Schluss-Haken, Peecs Vorschläge sind echt"),
    ("Echt sind Peecs Messung und dieser Vorschlag", "Peec-Karte, sagt genau, was echt ist"),
    ("Echte Daten: Peec AI hat vom 07. bis 13.11. gemessen", "Einleitung KI-Reiter: aufgezeichnet, Test beendet, nichts ausgeführt"),
    ("wie jede Freigabe", "rules.py stuft Peec wie jede Freigabe"),
    ("für die echte Peec-Messung", "Architektur, echte Peec-Messung"),
    ("Im echten Betrieb stünden", "Nachprüfung: sagt, dass die Demo es nicht auslöst"),
    ("im echten Gate", "sagt ausdrücklich: gilt im echten Gate, nicht in der Demo"),
    ("Im echten Gate", "sagt ausdrücklich: gilt im echten Gate, nicht in der Demo"),
    ("im echten Gate dauerhaft", "dauerhaft gilt nur im Gate (gate_core.py), steht dabei"),
    ("Im echten Gate bleibt derselbe Inhalt dauerhaft", "dauerhaft gilt nur im Gate (gate_core.py), steht dabei"),
    ("Das echte Gate prüft", "Tour-Beleg (Fable), trennt Browser und Gate"),
    ("gegen die echte Seite", "Peec-Prüfungen: nichts lief gegen die echte Seite"),
    ("kein echter Lauf", "Prüfungszeile: Demo-Werte, kein echter Lauf"),
    ("Die echte Antwort liefert", "Gate-Prüfstand: hier nachgebaut, echt nur lokal"),
    ("erst das echte 403-Schloss", "Vorgehen: das echte Gate in gate_core.py"),
    ("V3: Echtes Gate", "Versionsname, V3 ist das echte Gate"),
    ("löst er den echten Engpass", "Wortbedeutung, kein Datenanspruch"),
    ("Sprache echter Nutzer", "Wortbedeutung, kein Datenanspruch"),
    ("aus einer echten Messung von Peec", "Tour-Text Schritt 1 (Fable), Peec-Messung ist echt"),
    # gemessen: echte Messung (Peec, Browser-Klickzeit) oder Methode
    ("Gemessen wird, wie oft eine KI-Antwort", "Peec-Nachprüfung, echt gemessen"),
    ("So wurde gemessen", "Vorgehen der echten Messung"),
    ("Grenze der Methode: Gemessen wird", "Methode der echten Messung"),
    ("je Frage gemessen", "fremde Studie (Nectiv) mit Quelle unter Wie gezählt"),
    ("f.peec ? \"gemessen\"", "CSS-Klasse, kein Text"),
    ("Klicks\"} gemessen", "Stempel-Alarm misst echt im Browser"),
    ("${gemessen}", "Variable, kein Text"),
    ("${gemessen === 1", "Variable, kein Text"),
    ("const gemessen", "Variable, kein Text"),
    ("gemessen: letzte.filter", "Variable, kein Text"),
    ("gemessen === 0", "Variable, kein Text"),
    ("Noch keine gemessenen Klicks", "Stempel-Alarm misst echt im Browser"),
    ("Wie das gemessen wird", "Stempel-Alarm misst echt im Browser"),
    ("Gemessen wird nur in diesem Browser", "Stempel-Alarm, sagt wo gemessen wird"),
    ("Gemessen wird keine Lesezeit", "sagt, was nicht gemessen wird"),
    ('status: "gemessen"', "Statuswert, kein Text"),
    ("Core Web Vitals für 12 Zielseiten gemessen", "erfundener Stufe-1-Lauf eines Demo-Mandanten"),
    # automatisch: Stufe 1 heißt per Definition ohne Klick, in der Demo als erfundener Lauf
    ("Automatisch auf Stufe 1", "Stufe 1 läuft per Definition ohne Klick, erfundener Demo-Lauf"),
    ("automatisch auf Stufe 1", "Stufe 1 läuft per Definition ohne Klick, erfundener Demo-Lauf"),
    ("Archiv automatisch gespeichert (Stufe 1)", "erfundener Stufe-1-Lauf"),
    ("Messwerte automatisch im Archiv gespeichert (Stufe 1)", "erfundener Stufe-1-Lauf"),
    ("Status automatisch im Sammelbericht protokolliert (Stufe 1)", "erfundener Stufe-1-Lauf"),
    ("Hinweise automatisch im Entwurf hinterlegt (Stufe 1)", "erfundener Stufe-1-Lauf"),
    ("Stufe 1 (automatisch im Sammelbericht)", "Definition von Stufe 1"),
    ("Stufe 1, Automatisch im Sammelbericht", "Definition von Stufe 1"),
    ('modus: "automatisch"', "Statuswert, kein Text"),
    ("läuft ab jetzt automatisch mit Notbremse", "Stufe 1 nach Scharfschalten, Definition"),
    ("Läuft ab sofort automatisch im Sammelbericht", "Stufe 1 nach Scharfschalten, Definition"),
    ("Automatisch ohne Klick ausgeführt", "Stufe-1-Lauf im Verlauf, Definition"),
    ("für automatische Stufe-1-Freischaltung", "Observe Mode, Definition"),
    ("Automatischer UTM-Check", "erfundener Stufe-1-Lauf eines Demo-Mandanten"),
    ("wird automatisch eine Stufe-2-Warnkarte", "erfundene Demo-Geschichte eines Stufe-1-Laufs"),
    ("wurde automatisch als Stufe-2-Karte", "erfundene Demo-Geschichte eines Stufe-1-Laufs"),
    ("49 automatische Prüffälle in eval_check.py", "eval_check.py läuft wirklich automatisch"),
    ("// Automatisch erzeugt von generate_data.py", "Dateikopf der erzeugten Datei"),
    # jede: Regel mit Test oder Methode
    ("Jede Zahl mit Nenner", "Regel, test_peec prüft Nenner"),
    ("jede Zahl mit Nenner", "Regel, test_peec prüft Nenner"),
    ("Jede Freigabe mit Ticket, Protokoll und Nachprüfung", "Schluss-Haken, beschreibt das Gate"),
    ("Jede Aktion bekommt ein Werkzeug", "peec_mapping.py ordnet jeder Aktion ein Werkzeug zu, K3"),
    ("Jeder Angriff ist jetzt ein Test", "test_review_funde.py, 29 von 29"),
    ("jeder Fund ist ein Test geworden", "Reviews, belegt durch die Testreihen"),
    ("Jede Zeile baut einen Fehler", "mutationstest.py, je Mutation eine Kopie"),
    ("Jede Zeile lässt sich aufklappen", "Bedienhinweis"),
    ("jede Reihe einzeln", "testlauf.py startet jede Reihe einzeln"),
    ("Jedes Glied trägt die Prüfsumme", "Tour Schritt 5 (Fable), Kette im Browser"),
    ("Jede Entscheidung steht im Protokoll.", "Postfach: jede Entscheidung läuft über entscheide() ins Protokoll"),
    ("Jede Entscheidung steht im Protokoll, auch dein Ja", "Tour-Text Schritt 5 (Fable), seit dem Postfach richtig"),
    ("Das Gate prüft jeden Vorschlag", "Tour-Text Schritt 2 (Fable), peec_regeln prüft jeden Teil"),
    ("jedem anderen Agent", "rules.py stuft Peec wie jeden Agenten"),
    ("wie bei jedem anderen", "rules.py stuft Peec wie jeden Agenten"),
    ("jedes andere wird abgewiesen", "peec_connector.py, K2"),
    ("jede Antwort einzeln zählen", "Methode der Messung"),
    ("Drei Regeln für jede Messung", "Methode der Messung"),
    ("Jeder Kommentar einzeln umkehrbar", "erfundener Stufe-1-Lauf eines Demo-Mandanten"),
    ("vergleicht jedes JSON-LD-Feld", "erfundener Demo-Lauf"),
    ("Jeder Fund behoben, jeder mit Test.", "Härtungsrunden: test_review_funde.py, 29 von 29"),
    ("Im echten Gate ist es versiegelt und gilt 5 Minuten", "Tour-Beleg (Fable): versiegelt wird nur im echten Gate, das steht dabei"),
    # heute: Klassen und Bezeichner im Markup
    ('class="heute"', "CSS-Klasse, kein Text"),
    ('ziel: [".heute"]', "Tour-Ziel, Selektor"),
]


def fundstellen() -> list[tuple[str, int, str, str, int, int]]:
    aus = []
    for datei in DATEIEN:
        im_style = False
        for nr, zeile in enumerate((HIER / datei).read_text(encoding="utf-8").splitlines(), 1):
            if "<style" in zeile:
                im_style = True
            if "</style>" in zeile:
                im_style = False
                continue
            if im_style:
                continue
            t = zeile.strip()
            if t.startswith(("//", "/*", "*", "<!--", "#")):
                continue
            t = re.sub(r"\s//\s.*$", "", t)
            for m in WOERTER.finditer(t):
                wort = m.group(1)
                if "_" in wort or re.search(r"[a-zäöü][A-ZÄÖÜ]", wort):
                    continue
                aus.append((datei, nr, wort, t, m.start(1), m.end(1)))
    return aus


def _erlaubt(f) -> bool:
    """Ein Eintrag gilt nur, wenn sein Ausschnitt genau diese Fundstelle umschließt (nicht nur dieselbe Zeile)."""
    _, _, _, t, von, bis = f
    for a, _grund in ERLAUBT:
        start = t.find(a)
        while start != -1:
            if start <= von and bis <= start + len(a):
                return True
            start = t.find(a, start + 1)
    return False


def pruefe() -> dict:
    funde = fundstellen()
    ohne = [f for f in funde if not _erlaubt(f)]
    benutzt = {a for a, _ in ERLAUBT if any(a in f[3] for f in funde)}
    tot = [a for a, _ in ERLAUBT if a not in benutzt]
    return {
        "ok": not ohne,
        "funde": len(funde),
        "ohne_grund": [f"{d}:{n} „{w}“: {t[max(0, v - 40):v + 50]}" for d, n, w, t, v, _ in ohne],
        "ungenutzt": tot,
    }


if __name__ == "__main__":
    e = pruefe()
    for z in e["ohne_grund"]:
        print("OHNE GRUND", z)
    if e["ungenutzt"]:
        print("Ungenutzte Einträge (dürfen weg):", e["ungenutzt"])
    print(f"Ergebnis (Wort-Wächter): {e['funde'] - len(e['ohne_grund'])}/{e['funde']} Fundstellen mit Grund.")
    sys.exit(0 if e["ok"] else 1)
