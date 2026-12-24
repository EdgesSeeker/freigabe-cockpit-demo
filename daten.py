"""Schreibt und liest die erzeugten Daten der Seite unter data/.

Die Seite muss per Doppelklick laufen, ohne Server. Ein Browser lädt dann kein JSON nach, wohl aber ein Skript.
Darum liegen die Daten nur als Skript da, das eine Variable setzt, und Python liest dieselbe Datei.
Ein Eintrag je Zeile, damit eine Änderung im Diff genau die Zeilen zeigt, die sich geändert haben.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ORDNER = Path(__file__).resolve().parent / "data"
VARIABLE = {  # Name der Datei ohne "-data.js" und die Variable, die die Seite liest
    "cockpit": "COCKPIT_DATA",
    "peec-cockpit": "PEEC_DATA",
    "testlauf": "TESTLAUF_DATA",
    "stufe1-historie": "STUFE1_HISTORIE",
    "mutationstest": "MUTATIONSTEST",
}


def _kompakt(wert: Any) -> str:
    return json.dumps(wert, ensure_ascii=False)


def _feld(wert: Any) -> str:
    """Listen und Objekte bekommen je Eintrag eine Zeile, alles andere steht auf einer."""
    if isinstance(wert, list) and wert:
        return "[\n" + ",\n".join(f"  {_kompakt(e)}" for e in wert) + "\n ]"
    if isinstance(wert, dict) and wert:
        return "{\n" + ",\n".join(f"  {_kompakt(k)}: {_kompakt(v)}" for k, v in wert.items()) + "\n }"
    return _kompakt(wert)


def pfad(name: str) -> Path:
    return ORDNER / f"{name}-data.js"


def schreibe(name: str, daten: dict[str, Any], erzeugt_von: str) -> Path:
    felder = ",\n".join(f" {_kompakt(k)}: {_feld(v)}" for k, v in daten.items())
    ORDNER.mkdir(parents=True, exist_ok=True)
    pfad(name).write_text(
        f"// Automatisch erzeugt von {erzeugt_von}, nicht von Hand ändern\nwindow.{VARIABLE[name]} = {{\n{felder}\n}};\n",
        encoding="utf-8",
    )
    return pfad(name)


def lies(name: str) -> dict[str, Any]:
    text = pfad(name).read_text(encoding="utf-8")
    anfang = f"window.{VARIABLE[name]} = "
    return json.loads(text[text.index(anfang) + len(anfang):].rstrip().removesuffix(";"))
