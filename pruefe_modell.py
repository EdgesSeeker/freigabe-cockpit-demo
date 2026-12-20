"""Prüft modell_gate.py gegen modell_erwartungen.json (Muster wie tobi/qmd, test/formal/expectations.json).

Je Variante: Exit-Code und die Namen der verletzten Regeln. "ok" heißt Exit 0 ohne Verletzung. Eine Liste heißt Exit 1,
und jede genannte Regel muss verletzt sein. Bleibt eine erwartete Verletzung aus, ist der Lauf rot: dann prüft das Modell
den Fehler nicht mehr, den es zeigen soll.
Läuft ohne Zusatzpakete: python pruefe_modell.py
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent


def main() -> int:
    erwartungen = json.loads((HIER / "modell_erwartungen.json").read_text(encoding="utf-8"))["varianten"]
    gut = 0
    for v in erwartungen:
        lauf = subprocess.run([sys.executable, str(HIER / "modell_gate.py"), *v["aufruf"]], capture_output=True, text=True, timeout=600)
        verletzt = set(re.findall(r"VERLETZT (\S+)", lauf.stdout))
        if v["erwartet"] == "ok":
            ok = lauf.returncode == 0 and not verletzt
            soll = "ok"
        else:
            ok = lauf.returncode == 1 and set(v["erwartet"]) <= verletzt
            soll = ", ".join(v["erwartet"])
        gut += ok
        print(f"  {'ok    ' if ok else 'FEHLER'}  {v['name']}: erwartet {soll}, bekommen Exit {lauf.returncode}, verletzt {sorted(verletzt) or 'nichts'}")
    print(f"\nErgebnis (Modell-Erwartungen): {gut}/{len(erwartungen)} Varianten wie erwartet.")
    return 0 if gut == len(erwartungen) else 1


if __name__ == "__main__":
    sys.exit(main())
