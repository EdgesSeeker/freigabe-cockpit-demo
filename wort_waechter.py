"""Wort-Wächter (Satzprüfung 17.12.): heikle Wörter auf der Seite nur mit Grund.

Die Wörter "automatisch", "dauerhaft", "jede", "gemessen", "versiegelt", "heute" und "echt" stimmen fast nur dort,
wo es um das Gate oder die echte Peec-Messung geht. Auf der statischen Seite beschreiben sie oft nur, was das Gate täte.
Der Wächter listet jede Fundstelle in index.html, generate_data.py und gate_server.py (Texte, die die Seite zeigt) und prüft sie gegen
eine kurze Erlaubt-Liste. Jede Zeile der Liste nennt einen Grund. Eine neue Fundstelle ohne Eintrag ist rot.

Bezeichner (heute_zuerst, renderHeuteZuerst), CSS und Kommentare zählen nicht.
"""

from __future__ import annotations

import pathlib
import re
import sys

HIER = pathlib.Path(__file__).resolve().parent
DATEIEN = ("index.html", "generate_data.py", "gate_server.py")  # seit 24.12. auch /live
WOERTER = re.compile(r"(?<![\w-])(automatisch\w*|dauerhaft\w*|jede[rsmn]?|gemessen\w*|versiegelt\w*|heute\w*|echt\w*)(?![\w-])", re.I)

# (Ausschnitt der Zeile, Grund). Der Ausschnitt muss in der Zeile stehen, in der das Wort vorkommt.
ERLAUBT: list[tuple[str, str]] = [
    # echt: echte Peec-Messung oder das echte Gate, ausdrücklich getrennt von der Demo
    ("Die Karten von Loadcast zeigen eine echte Peec-Messung", "Fußzeile trennt echt (Peec) von erfunden (Demo)"),
    ("Nur was gemessen ist, steht als Zahl da", "Entscheidung aus BAUWEG 4, rules.pruefe_messwert"),
    ("Gemessen wurde vom", "Bericht KI-Sichtbarkeit: aufgezeichnete Messung der eigenen App"),
    ("lief jede Frage dreimal", "Peecs Zählregel, was_eine_zeile_ist im Export"),
    ("nur die gemessenen Klicks nennt", "Demo-Karte Monatsbericht, Zahlen stehen im Diff"),
    ("Echt sind Peecs Messung und dieser Vorschlag", "Peec-Karte, sagt genau, was echt ist"),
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
    ("löst er den echten Engpass", "Wortbedeutung, kein Datenanspruch"),
    ("aus einer echten Messung von Peec", "Tour-Text Schritt 1 (Fable), Peec-Messung ist echt"),
    # gemessen: echte Messung (Peec, Browser-Klickzeit) oder Methode
    ("Klicks\"} gemessen", "Stempel-Alarm misst echt im Browser"),
    ("${gemessen}", "Variable, kein Text"),
    ("${gemessen === 1", "Variable, kein Text"),
    ("const gemessen", "Variable, kein Text"),
    ("gemessen: letzte.filter", "Variable, kein Text"),
    ("gemessen === 0", "Variable, kein Text"),
    ("Wie das gemessen wird", "Stempel-Alarm misst echt im Browser"),
    ("Gemessen wird nur in diesem Browser", "Stempel-Alarm, sagt wo gemessen wird"),
    ('status: "gemessen"', "Statuswert, kein Text"),
    ("Core Web Vitals für 12 Zielseiten gemessen", "erfundener Stufe-1-Lauf eines Demo-Mandanten"),
    # automatisch: Stufe 1 heißt per Definition ohne Klick, in der Demo als erfundener Lauf
    ("Automatisch auf Stufe 1", "Stufe 1 läuft per Definition ohne Klick, erfundener Demo-Lauf"),
    ("automatisch auf Stufe 1", "Stufe 1 läuft per Definition ohne Klick, erfundener Demo-Lauf"),
    ("Archiv automatisch gespeichert (Stufe 1)", "erfundener Stufe-1-Lauf"),
    ("Messwerte automatisch im Archiv gespeichert (Stufe 1)", "erfundener Stufe-1-Lauf"),
    ("Status automatisch im Sammelbericht protokolliert (Stufe 1)", "erfundener Stufe-1-Lauf"),
    ("Hinweise automatisch im Entwurf hinterlegt (Stufe 1)", "erfundener Stufe-1-Lauf"),
    ("Stufe 1, Automatisch im Sammelbericht", "Definition von Stufe 1"),
    ('modus: "automatisch"', "Statuswert, kein Text"),
    ("Automatisch ohne Klick ausgeführt", "Stufe-1-Lauf im Verlauf, Definition"),
    ("Automatischer UTM-Check", "erfundener Stufe-1-Lauf eines Demo-Mandanten"),
    ("wird automatisch eine Stufe-2-Warnkarte", "erfundene Demo-Geschichte eines Stufe-1-Laufs"),
    ("wurde automatisch als Stufe-2-Karte", "erfundene Demo-Geschichte eines Stufe-1-Laufs"),
    ("49 automatische Prüffälle in eval_check.py", "eval_check.py läuft wirklich automatisch"),
    # jede: Regel mit Test oder Methode
    ("Jede Zahl mit Nenner", "Regel, test_peec prüft Nenner"),
    ("Jede Zeile baut einen Fehler", "mutationstest.py, je Mutation eine Kopie"),
    ("Jedes Glied trägt die Prüfsumme", "Tour Schritt 5 (Fable), Kette im Browser"),
    ("Jede Entscheidung steht im Protokoll, auch dein Ja", "Tour-Text Schritt 5 (Fable), seit dem Postfach richtig"),
    ("Das Gate prüft jeden Vorschlag", "Tour-Text Schritt 2 (Fable), peec_regeln prüft jeden Teil"),
    ("Jeder Kommentar einzeln umkehrbar", "erfundener Stufe-1-Lauf eines Demo-Mandanten"),
    ("vergleicht jedes JSON-LD-Feld", "erfundener Demo-Lauf"),
    ("Im echten Gate ist es versiegelt und gilt 5 Minuten", "Tour-Beleg (Fable): versiegelt wird nur im echten Gate, das steht dabei"),
    # /live und die Ausgabe im Terminal
    ("Liste fasst jede volle Warteschlange", "Kommentar zur Obergrenze der Liste"),
    ("Abgelehnt  Vorschlag dauerhaft gesperrt", "Terminalzeile des Gates, gilt dort (blocked_hashes)"),
    ("Für echten Betrieb alle fünf Variablen setzen", "Starthinweis im Terminal"),
    # heute: Klassen und Bezeichner im Markup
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
