"""Führt alle Testreihen je als eigenen Prozess aus und schreibt Ergebnis und Exit-Code nach data/testlauf-data.js.

Aufruf: python testlauf.py
        python testlauf.py --zahlen  (führt nichts aus, vergleicht nur, ob README, TECHNIK.md, CI und beide Aufzeichnungen dieselben Zahlen nennen
                                 und ob jeder Text die Zahl der Probelauf-Fälle aus gate_core.py nennt)
Die Architektur-Ansicht zeigt nur, was in dieser Datei steht. Keine Zahl wird von Hand eingetragen.
Exit 0 nur, wenn alle Reihen mit Exit 0 enden.
"""

from __future__ import annotations

import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

import daten

HIER = Path(__file__).resolve().parent
REIHEN = ("eval_check.py", "demo_connector.py", "test_mcp_proxy.py", "test_review_funde.py", "test_sperre.py", "test_protokoll.py", "test_ausgang.py", "test_peec.py", "test_grenzen.py", "test_angriffe.py", "test_luecken.py", "test_pruefer.py", "test_not_aus.py", "test_fremdpruefer.py", "test_offene_punkte.py", "test_behauptungen.py", "test_live_knoepfe.py", "test_probelauf.py", "test_eingaenge.py", "test_fliesstext.py", "test_technikpruefer.py", "test_zufall.py")
ERGEBNIS = re.compile(r"(\d+)/(\d+)")
# So nennen die Texte die Zahl der Probelauf-Fälle. Andere Zahlen (20 Euro, 20 Millisekunden, 49 Fälle in eval_check.py) passen nicht.
PROBELAUF_IM_TEXT = re.compile(
    r"(\d+) (?:(?:solche|neuen|fehlerfreien?|sauberen?|verschiedenen|jüngsten|übereinstimmenden) )+(?:Fällen?|Klicks|Entscheidungen)"
    r"|(\d+) Fällen?,? (?:die ein Mensch|ohne Abweichung|mit deiner Entscheidung)|sind (\d+) Fälle\b"
    r"|(\d+) (?:Mal ohne Fehler|Läufe im Probelauf|Entwürfe, die sich nur im Seitennamen)"
    r"|(\d+)(?: von |/)(\d+) (?:Übereinstimmungen|Treffern|im Probelauf|ohne Abweichung|ohne Fehler|bestätigt)"
)
TEXTSTELLEN = 34  # so viele findet die Suche. Weicht das ab, kam ein Satz dazu oder ist umformuliert: ansehen, dann hier ändern.


def probelauf_im_text(noetig: int) -> tuple[int, list[str]]:
    """Sucht jede Stelle, an der ein Text die Zahl nennt. Gibt ihre Anzahl zurück und jede Zeile, die etwas anderes sagt als der Kern."""
    dateien = [*sorted(HIER.glob("*.md")), *sorted(HIER.glob("docs/*.md")), HIER / "index.html", HIER / ".github/workflows/ci.yml", HIER / "generate_data.py", HIER / "stufe1_historie.py"]
    stellen, falsch = 0, []
    for datei in dateien:
        for nummer, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            for treffer in PROBELAUF_IM_TEXT.finditer(zeile):
                stellen += 1
                if {int(z) for z in treffer.groups() if z} != {noetig}:
                    falsch.append(f"{datei.relative_to(HIER)}:{nummer} sagt „{treffer.group(0)}“, der Kern verlangt {noetig}")
    return stellen, falsch


def ordnung_der_angriffe(text: str) -> list[str]:
    """Jeder Abschnitt von ANGRIFFE.md steht genau einmal in der Tabelle oben. „Gesperrt“ ohne Rest heißt: kein „Was offen bleibt“."""
    abschnitte = {int(t.split(".", 1)[0]): t for t in text.split("\n## ")[1:]}
    tabelle = {z.split("|")[1].strip(): [int(n) for n in re.findall(r"\d+", z.split("|")[3])] for z in text.splitlines() if z.startswith("| ")}
    tabelle.pop("Wie sicher")
    genannt = sorted(n for nummern in tabelle.values() for n in nummern)
    fehler = [] if genannt == sorted(abschnitte) else [f"Tabelle nennt {genannt}, Abschnitte sind {sorted(abschnitte)}"]
    return fehler + [f"Punkt {n} gilt als gesperrt, hat aber einen Rest" for n in tabelle["Gesperrt"] if "**Was offen bleibt.**" in abschnitte.get(n, "")]


def pruefe_zahlen() -> list[str]:
    """Fund 11 (24.12.): die Aufzeichnung war einen Tag alt und nannte 15 Reihen, das README 18. Gibt jede Abweichung zurück."""
    import mutationstest
    from gate_core import PROBELAUF_FAELLE

    def lies(pfad: str) -> str:
        return (HIER / pfad).read_text(encoding="utf-8")
    fehler = []
    readme, technik, ci = lies("README.md"), lies("docs/TECHNIK.md"), lies(".github/workflows/ci.yml")
    lauf, mut = daten.lies("testlauf"), daten.lies("mutationstest")
    zeilen = {l["befehl"].split()[-1]: l["ergebnis_zeile"] for l in lauf["laeufe"]}
    eval_gesamt = next((l["gesamt"] for l in lauf["laeufe"] if l["befehl"].endswith("eval_check.py")), None)
    summe = sum(l["gesamt"] or 0 for l in lauf["laeufe"])  # die eine Zahl, die überall steht
    stellen, falsch = probelauf_im_text(PROBELAUF_FAELLE)
    for name, ok in (
        (f"TECHNIK.md nennt {len(REIHEN)} Python-Testreihen", f"führt die {len(REIHEN)} Python-Testreihen aus" in technik),
        (f"TECHNIK.md nennt {summe} Prüfungen zusammen", f"zusammen {summe} Prüfungen" in technik),
        (f"README und TECHNIK.md nennen {eval_gesamt} Fälle für eval_check.py", all(f"prüft {eval_gesamt} Fälle" in t for t in (readme, technik))),
        ("ANGRIFFE.md ordnet jeden Angriff genau einmal ein", not ordnung_der_angriffe(lies("ANGRIFFE.md"))),
        ("mutationstest.py kennt dieselben Reihen", mutationstest.REIHEN == REIHEN),
        ("ci.yml führt jede Reihe aus", all(f"python {d}" in ci for d in REIHEN)),
        ("die Aufzeichnung der Testreihen enthält genau diese Reihen", tuple(zeilen) == REIHEN),
        ("die Aufzeichnung der Testreihen ist ganz grün", all(l["exit_code"] == 0 and l["bestanden"] == l["gesamt"] for l in lauf["laeufe"])),
        ("die Aufzeichnung der Mutationen enthält genau diese Fehler", sorted(e["id"] for e in mut["mutationen"]) == sorted(m[0] for m in mutationstest.MUTATIONEN)),
        ("jeder eingebaute Fehler findet seine Stelle im Code genau einmal", all(lies(m[2]).count(m[3]) == 1 for m in mutationstest.MUTATIONEN)),
        ("die Aufzeichnung der Mutationen hat keinen ungeklärten Überlebenden", not mutationstest.rote_faelle(mut["mutationen"])),
        ("beide Läufe nennen je Reihe dasselbe Ergebnis", {o["reihe"]: o["zeile"] for o in mut["original"]} == zeilen),
        (f"jeder Text nennt für den Probelauf dieselbe Zahl wie der Kern: {PROBELAUF_FAELLE}", not falsch),
        (f"die Suche danach findet {TEXTSTELLEN} Textstellen, gefunden sind {stellen}", stellen == TEXTSTELLEN),
    ):
        print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
        if not ok:
            fehler.append(name)
    for zeile in falsch:
        print(f"          {zeile}")
    return fehler


def main() -> int:
    if "--zahlen" in sys.argv[1:]:
        return 1 if pruefe_zahlen() else 0
    laeufe = []
    for datei in REIHEN:
        lauf = subprocess.run([sys.executable, str(HIER / datei)], capture_output=True, text=True, cwd=HIER, timeout=900)
        zeilen = [z for z in lauf.stdout.splitlines() if z.startswith("Ergebnis")]
        zeile = zeilen[-1] if zeilen else ""
        treffer = ERGEBNIS.search(zeile)
        laeufe.append({
            "befehl": f"python {datei}",
            "exit_code": lauf.returncode,
            "ergebnis_zeile": zeile,
            "bestanden": int(treffer.group(1)) if treffer else None,
            "gesamt": int(treffer.group(2)) if treffer else None,
        })
        print(f"{datei:24} exit={lauf.returncode}  {zeile}")
    daten.schreibe("testlauf", {"zeit": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "laeufe": laeufe}, "testlauf.py")
    return 0 if all(l["exit_code"] == 0 for l in laeufe) else 1


if __name__ == "__main__":
    sys.exit(main())
