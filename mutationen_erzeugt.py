"""Mutationen aus dem Code statt von Hand: Was der Schutz aufzählt oder abfragt, wird einmal je Stelle weggenommen.

mutationstest.py kennt nur Fehler, die jemand aufgeschrieben hat. Hier liest ein Programm den Code und erzeugt sie:
  ELEMENT  je Eintrag in Tupeln, Mengen und Listen aus Texten (Entscheidungsarten, Zustände, Rollen, Werkzeuge) einmal weg
  SQL      je Eintrag in „IN ('A', 'B')“ und je fester Bedingung „AND x = 'Y'“ einmal weg
  SCHALTER je Ja oder Nein in der Risiko-Tabelle einmal umgedreht
  WENN     je Bedingung einmal ohne Wirkung. Bei „a or b“ und „a and b“ jeder Teil für sich
Kommt im Code eine Stelle dazu, kommt ihre Mutation von selbst dazu.

Aufruf: python mutationen_erzeugt.py --liste                 zeigt alle, führt nichts aus
        python mutationen_erzeugt.py ORDNER [TEIL ANZAHL]     lässt sie laufen, Ergebnisse als JSONL in ORDNER, setzt fort
Läuft lange (Stunden auf einem Kern), darum nicht in der CI. Es laufen nur Reihen, die die Zeile überhaupt berühren, die schnellen
zuerst. Schlägt eine an, ist die Mutation erkannt, und die nächste kommt dran. Was überlebt, sieht in Runde 2 auch die langsamen.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import NamedTuple

HIER = Path(__file__).resolve().parent
DATEIEN = ("handoff.py", "gate_core.py", "gate_server.py", "rules.py", "protokoll.py", "fliesstext_pruefer.py", "mcp_gate_proxy.py")
# Nur Anzeige, Demo-Rechnung oder Start auf der Kommandozeile: dort gibt es kein Versprechen, das bricht.
OHNE = {"_ereignis_zeile", "berechne_agenten_score", "berechne_lage_satz", "berechne_cockpit_kpis", "pruefe_messwert", "loese_notbremse_aus",
        "pruefe_karte_vorpruefungen", "main", "kosten_usd", "als_antwort", "rufe_claude_cli", "log_message", "simuliere_externe_aenderung"}
# Nach Dauer geordnet, die schnellen zuerst. Eine neue Reihe hier eintragen: main() meldet, was fehlt.
ZUERST = ("test_ausgang.py", "test_behauptungen.py", "test_sperre.py", "test_luecken.py", "test_mcp_proxy.py", "eval_check.py", "test_not_aus.py", "test_protokoll.py",
          "demo_connector.py", "test_angriffe.py", "test_fliesstext.py", "test_live_knoepfe.py", "test_grenzen.py", "test_fremdpruefer.py", "test_offene_punkte.py",
          "test_technikpruefer.py", "test_eingaenge.py")
VERGESSEN = "vergessen"  # keine Reihe, sondern der Teil von „testlauf.py --zahlen“, der vergessene Einträge meldet. Er läuft in der CI mit.
DANACH = ("test_probelauf.py", "test_review_funde.py", "test_zufall.py", "test_pruefer.py", "test_varianten.py", VERGESSEN)
NICHT = {"test_browser.py": "braucht Chromium", "test_peec.py": "prüft die Peec-Dateien, nicht das Gate"}
# Ein Testserver fragt sonst nur alle halbe Sekunde, ob er enden soll. Bei Hunderten Läufen wären das Stunden Warten.
FLOTT = "import socketserver\nsocketserver.BaseServer.serve_forever.__defaults__ = (0.02,)\n"
VORSATZ = """import atexit, os, sys
_z = set()
_o = os.environ["BERUEHRT_ORDNER"]
_w = os.environ["BERUEHRT_WURZEL"]
def _zeile(code, nr):
    if code.co_filename.startswith(_w):
        _z.add((os.path.basename(code.co_filename), nr))
    return sys.monitoring.DISABLE
sys.monitoring.use_tool_id(3, "beruehrt")
sys.monitoring.register_callback(3, sys.monitoring.events.LINE, _zeile)
sys.monitoring.set_events(3, sys.monitoring.events.LINE)
@atexit.register
def _ende():
    with open(os.path.join(_o, f"{os.getpid()}.txt"), "w") as f:
        f.writelines(f"{d}:{n}\\n" for d, n in _z)
"""


class Mutation(NamedTuple):
    kennung: str  # bleibt gleich, solange sich die Stelle nicht ändert
    art: str
    datei: str
    zeile: int
    ort: str
    was: str
    von: int
    bis: int
    neu: str
    schuetzt: bool = True  # bei WENN: im Zweig danach endet etwas (return, raise, continue). Diese laufen zuerst.


def _stellen(quelle: str) -> list[int]:
    aus = [0]
    for z in quelle.splitlines(keepends=True):
        aus.append(aus[-1] + len(z))
    return aus


def erzeuge(datei: str) -> list[Mutation]:
    quelle = (HIER / datei).read_text(encoding="utf-8")
    zeilen, anfang = quelle.splitlines(keepends=True), _stellen(quelle)
    baum = ast.parse(quelle)
    aus: list[Mutation] = []

    def pos(zeile: int, spalte: int) -> int:  # ast zählt Spalten in Bytes
        return anfang[zeile - 1] + len(zeilen[zeile - 1].encode("utf-8")[:spalte].decode("utf-8"))

    def bereich(n: ast.AST) -> tuple[int, int]:
        return pos(n.lineno, n.col_offset), pos(n.end_lineno, n.end_col_offset)

    def dazu(art: str, n: ast.AST, ort: str, was: str, von: int, bis: int, neu: str, schuetzt: bool = True) -> None:
        marke = hashlib.sha256(f"{art}|{datei}|{ort}|{was}|{sum(m.art == art and m.ort == ort and m.was == was for m in aus)}".encode()).hexdigest()[:8]
        aus.append(Mutation(marke, art, datei, n.lineno, ort, was, von, bis, neu, schuetzt))

    def text(n: ast.AST) -> str:
        return " ".join((ast.get_source_segment(quelle, n) or "").split())

    def aufzaehlung(n: ast.AST, ort: str, grund: str) -> None:
        elemente = n.elts
        if len(elemente) < 2 or not any(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in elemente):
            return
        for i, e in enumerate(elemente):
            if i + 1 < len(elemente):
                von, bis = bereich(e)[0], bereich(elemente[i + 1])[0]
            else:
                von, bis = bereich(elemente[i - 1])[1], bereich(e)[1]
            neu = "," if isinstance(n, ast.Tuple) and len(elemente) == 2 and i == 1 else ""
            if isinstance(n, ast.Tuple) and len(elemente) == 2 and i == 0:
                bis_ende = bereich(elemente[1])[1]
                dazu("ELEMENT", e, ort, f"{text(e)} aus {grund} {text(n)[:90]}", von, bis_ende, text(elemente[1]) + ",")
            else:
                dazu("ELEMENT", e, ort, f"{text(e)} aus {grund} {text(n)[:90]}", von, bis, neu)

    def bedingung(test: ast.AST, ort: str, schuetzt: bool, oder: bool = True) -> None:
        if isinstance(test, ast.BoolOp):
            for teil in test.values:
                bedingung(teil, ort, schuetzt, isinstance(test.op, ast.Or))
            return
        von, bis = bereich(test)
        roh = quelle[von:bis]
        dazu("WENN", test, ort, f"{'nie' if oder else 'immer'}: {text(test)[:150]}", von, bis, f"(({roh}) and False)" if oder else f"(({roh}) or True)", schuetzt)

    def gehe(n: ast.AST, ort: str) -> None:
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            if n.name in OHNE:
                return
            ort = n.name if ort == "Datei" or isinstance(n, ast.FunctionDef) else ort
        if isinstance(n, ast.Compare) and isinstance(n.ops[0], (ast.In, ast.NotIn)) and isinstance(n.comparators[0], (ast.Tuple, ast.Set, ast.List)):
            aufzaehlung(n.comparators[0], ort, text(n.left)[:40] + " in")
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("frozenset", "set") and n.args and isinstance(n.args[0], (ast.Set, ast.Tuple, ast.List)):
            aufzaehlung(n.args[0], ort, "Menge")
        if isinstance(n, ast.For) and isinstance(n.iter, (ast.Tuple, ast.List)):
            aufzaehlung(n.iter, ort, "for über")
        if ort == "Datei" and isinstance(n, (ast.Assign, ast.AnnAssign)) and isinstance(n.value, (ast.Tuple, ast.List)):
            ziel = n.targets[0] if isinstance(n, ast.Assign) else n.target
            aufzaehlung(n.value, ort, text(ziel))
        if ort == "Datei" and isinstance(n, ast.AnnAssign) and text(n.target) == "WERKZEUG_RISIKO_TABELLE":
            for name, felder in zip(n.value.keys, n.value.values):
                for feld, wert in zip(felder.keys, felder.values):
                    dazu("SCHALTER", wert, ort, f"{name.value}: {feld.value} umgedreht von {wert.value}", *bereich(wert), str(not wert.value))
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and re.search(r"\b(SELECT|UPDATE|DELETE|WHERE)\b", n.value):
            von, bis = bereich(n)
            roh = quelle[von:bis]
            for m in re.finditer(r"IN \(('[A-Z_a-z.]+'(?:, '[A-Z_a-z.]+')+)\)", roh):
                werte = m.group(1).split(", ")
                for i, w in enumerate(werte):
                    dazu("SQL", n, ort, f"{w} aus {m.group(0)}", von + m.start(1), von + m.end(1), ", ".join(werte[:i] + werte[i + 1:]))
            for m in re.finditer(r" AND [a-z_.]+ (?:(?:=|!=|>=|<=|>) (?:'[A-Z_a-z.]+'|\d+)|IS NULL|IS NOT NULL)", roh):
                dazu("SQL", n, ort, f"ohne{m.group(0)}", von + m.start(), von + m.end(), "")
        if isinstance(n, (ast.If, ast.While)) and ort != "Datei":
            bedingung(n.test, ort, any(isinstance(k, (ast.Return, ast.Raise, ast.Continue)) for z in n.body for k in ast.walk(z)))
        for kind in ast.iter_child_nodes(n):
            gehe(kind, ort)

    gehe(baum, "Datei")
    for m in aus:  # jede Mutation muss sich noch lesen lassen
        ast.parse(quelle[:m.von] + m.neu + quelle[m.bis:])
    return aus


def kopie(ziel: Path) -> Path:
    shutil.copytree(HIER, ziel, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.sqlite*", "audit.jsonl*", "gate.sperre"))
    return ziel


def laufe(ordner: Path, reihe: str, tmp: Path, umgebung: dict[str, str] | None = None) -> int:
    befehl = ["-c", "import sys, testlauf; sys.exit(bool(testlauf.vergessene_eintraege()))"] if reihe == VERGESSEN else [reihe]
    vorne = tmp / "vorne"
    vorne.mkdir(exist_ok=True)
    (vorne / "sitecustomize.py").write_text(FLOTT, encoding="utf-8")
    with tempfile.TemporaryDirectory(dir=tmp) as t:
        try:
            return subprocess.run([sys.executable, *befehl], cwd=ordner, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120,
                                  env={**os.environ, "TMPDIR": t, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(vorne), **(umgebung or {})}).returncode
        except subprocess.TimeoutExpired:
            return 124


def beruehrte_zeilen(ordner: Path, tmp: Path, ablage: Path) -> dict[str, set[str]]:
    """Welche Reihe führt welche Zeile aus? Einmal gemessen, danach gemerkt."""
    if ablage.exists():
        return {k: set(v) for k, v in json.loads(ablage.read_text(encoding="utf-8")).items()}
    aus: dict[str, set[str]] = {}
    for reihe in (*ZUERST, *DANACH[:-1]):
        with tempfile.TemporaryDirectory(dir=tmp) as vor, tempfile.TemporaryDirectory(dir=tmp) as ab:
            (Path(vor) / "sitecustomize.py").write_text(FLOTT + VORSATZ, encoding="utf-8")
            rc = laufe(ordner, reihe, tmp, {"PYTHONPATH": vor, "BERUEHRT_ORDNER": ab, "BERUEHRT_WURZEL": str(ordner)})
            if rc:
                raise SystemExit(f"{reihe} ist schon ohne Mutation rot ({rc}).")
            aus[reihe] = {z for f in Path(ab).iterdir() for z in f.read_text(encoding="utf-8").split()}
    ablage.write_text(json.dumps({k: sorted(v) for k, v in aus.items()}), encoding="utf-8")
    return aus


def main() -> int:
    alle = [m for d in DATEIEN for m in erzeuge(d)]
    if sys.argv[1:] == ["--liste"]:
        for m in alle:
            print(f"{m.kennung}  {m.art:8} {m.datei}:{m.zeile}  {m.ort}  {m.was}")
        print(f"{len(alle)} Mutationen.")
        return 0
    fehlt = {p.name for p in HIER.glob("test_*.py")} - set(ZUERST) - set(DANACH) - set(NICHT)
    if fehlt:
        raise SystemExit(f"Neue Testreihe, hier noch nicht eingetragen: {', '.join(sorted(fehlt))}")
    ziel = Path(sys.argv[1]).resolve()
    ziel.mkdir(parents=True, exist_ok=True)
    teil, anzahl = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (0, 1)
    ablage = ziel / "ergebnis.jsonl"
    alle.sort(key=lambda m: (m.art == "WENN", not m.schuetzt, DATEIEN.index(m.datei)))  # die Aufzählungen zuerst, dort fehlte bisher am meisten

    def bisher() -> dict[str, dict]:
        return {(e := json.loads(z))["kennung"]: e for z in (ablage.read_text(encoding="utf-8").splitlines() if ablage.exists() else [])}

    with tempfile.TemporaryDirectory(dir=ziel, prefix=f"lauf{teil}-") as t:
        tmp = Path(t)
        ordner = kopie(tmp / "repo")
        beruehrt = {VERGESSEN: set(), **beruehrte_zeilen(ordner, tmp, ziel / "beruehrt.json")}
        for runde, reihen in enumerate((ZUERST, DANACH), start=1):  # Runde 2 nur für das, was Runde 1 überlebt hat
            for i, m in enumerate(alle):
                alt = bisher().get(m.kennung)
                if i % anzahl != teil or (alt and (alt["erkannt"] or alt["runde"] >= runde)):
                    continue
                echt = (ordner / m.datei).read_text(encoding="utf-8")
                (ordner / m.datei).write_text(echt[:m.von] + m.neu + echt[m.bis:], encoding="utf-8")
                start, rot, gelaufen = time.monotonic(), None, 0
                for reihe in reihen:
                    if m.ort != "Datei" and reihe != VERGESSEN and not any(f"{m.datei}:{z}" in beruehrt[reihe] for z in range(m.zeile - 3, m.zeile + 1)):
                        continue
                    gelaufen += 1
                    if rc := laufe(ordner, reihe, tmp):
                        rot = [reihe, rc]
                        break
                (ordner / m.datei).write_text(echt, encoding="utf-8")
                with ablage.open("a", encoding="utf-8") as f:
                    f.write(json.dumps({"kennung": m.kennung, "art": m.art, "datei": m.datei, "zeile": m.zeile, "ort": m.ort, "was": m.was, "erkannt": rot, "runde": runde,
                                        "zeit": time.strftime("%H:%M:%S"), "reihen": gelaufen + (alt or {}).get("reihen", 0), "sekunden": round(time.monotonic() - start, 1)}, ensure_ascii=False) + "\n")
    aus = bisher()
    print(f"{len(aus)} von {len(alle)} gelaufen, {sum(bool(e['erkannt']) for e in aus.values())} erkannt.")
    for e in aus.values():
        if not e["erkannt"]:
            print(f"  überlebt  {e['datei']}:{e['zeile']}  {e['ort']}  {e['was']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
