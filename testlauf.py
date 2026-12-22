"""Führt alle Testreihen je als eigenen Prozess aus und schreibt Ergebnis und Exit-Code nach data/testlauf.json.

Aufruf: python testlauf.py
Die Architektur-Ansicht zeigt nur, was in dieser Datei steht. Keine Zahl wird von Hand eingetragen.
Exit 0 nur, wenn alle Reihen mit Exit 0 enden.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
REIHEN = ("eval_check.py", "demo_connector.py", "test_mcp_proxy.py", "test_review_funde.py", "test_sperre.py", "test_protokoll.py", "test_ausgang.py", "test_peec.py", "test_grenzen.py", "test_angriffe.py", "test_luecken.py", "test_pruefer.py", "test_not_aus.py", "test_fremdpruefer.py")
ERGEBNIS = re.compile(r"(\d+)/(\d+)")


def main() -> int:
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
    daten = {"zeit": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "laeufe": laeufe}
    text = json.dumps(daten, ensure_ascii=False, indent=2) + "\n"
    (HIER / "data" / "testlauf.json").write_text(text, encoding="utf-8")
    (HIER / "data" / "testlauf-data.js").write_text(
        "// Automatisch erzeugt von testlauf.py (Fallback für lokales file://-Öffnen)\n" f"window.TESTLAUF_DATA = {text.strip()};\n",
        encoding="utf-8",
    )
    return 0 if all(l["exit_code"] == 0 for l in laeufe) else 1


if __name__ == "__main__":
    sys.exit(main())
