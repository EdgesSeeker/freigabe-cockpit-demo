"""Vertrauenszahl je Stufe-1-Regel: wie oft lief sie schon, wie oft ohne Fehler, und wo gab es Fehler.

Aufruf: python stufe1_historie.py  (schreibt data/stufe1-historie.json und data/stufe1-historie-data.js)

- Die Zahl im Sammelbericht kommt nur aus berechne_vertrauen() über die einzelnen Läufe in der Datei.
  Kein Satz in der Oberfläche enthält eine fest eingetippte Zahl.
- Die Läufe der Demo-Regeln sind ERFUNDEN (demo: true), wie alle Demo-Mandanten.
- Für echte Peec-Daten gibt es hier keinen einzigen Lauf. Was nie live lief, hat keine Zahl ("noch keine Läufe").
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

HIER = Path(__file__).resolve().parent
ZEITRAUM_ENDE = dt.date(2026, 12, 15)
ZEITRAUM_TAGE = 60

# Erfundene Demo-Historie: je Regel Mandant, Takt (alle n Tage) und die Fehler mit Ort. Daraus entstehen einzelne Läufe.
DEMO_REGELN: dict[str, dict[str, Any]] = {
    "regel-broken-links": {"mandanten": ["Alpenblick Hotel"], "alle_tage": 1, "fehler": {}},
    "regel-geo-prompts": {"mandanten": ["Alpenblick Hotel", "Bergwerk Sport"], "alle_tage": 7, "fehler": {}},
    "regel-alt-texte-sport": {"mandanten": ["Bergwerk Sport"], "alle_tage": 2, "fehler": {
        "2026-11-20": "Ein Alt-Text beschrieb das falsche Produktbild. Im Entwurf korrigiert, nichts war live.",
    }},
    "regel-negativ-keywords": {"mandanten": ["Alpenblick Hotel"], "alle_tage": 1, "fehler": {}},
    "regel-utm-entwuerfe": {"mandanten": ["Bergwerk Sport"], "alle_tage": 3, "fehler": {}},
    "regel-cwv-messung": {"mandanten": ["Alpenblick Hotel"], "alle_tage": 1, "fehler": {
        "2026-11-04": "Messung lief in eine Zeitüberschreitung. Kein Wert archiviert, als Datenlücke markiert.",
        "2026-12-02": "Messung lief in eine Zeitüberschreitung. Kein Wert archiviert, als Datenlücke markiert.",
    }},
    "regel-ga4-health": {"mandanten": ["Bergwerk Sport"], "alle_tage": 1, "fehler": {}},
    # Neue Regel: erst seit dieser Woche auf Stufe 1, darum nur ein Lauf
    "regel-h2-struktur": {"mandanten": ["Alpenblick Hotel"], "alle_tage": None, "erster_lauf": "2026-12-11", "fehler": {}},
}


def erzeuge_demo_laeufe() -> list[dict[str, Any]]:
    laeufe: list[dict[str, Any]] = []
    start = ZEITRAUM_ENDE - dt.timedelta(days=ZEITRAUM_TAGE - 1)
    for regel_id, spec in DEMO_REGELN.items():
        if spec["alle_tage"] is None:
            tage = [dt.date.fromisoformat(spec["erster_lauf"])]
        else:
            tage = [start + dt.timedelta(days=i) for i in range(0, ZEITRAUM_TAGE, spec["alle_tage"])]
        fehlende = sorted(set(spec["fehler"]) - {t.isoformat() for t in tage})
        if fehlende:  # ein Fehlertag ohne Lauf würde still verschwinden
            raise ValueError(f"{regel_id}: Fehlertag ohne Lauf {fehlende}")
        for tag in tage:
            for mandant in spec["mandanten"]:
                wo = spec["fehler"].get(tag.isoformat()) if mandant == spec["mandanten"][0] else None
                laeufe.append({
                    "regel_id": regel_id,
                    "datum": tag.isoformat(),
                    "mandant": mandant,
                    "ergebnis": "fehler" if wo else "ok",
                    **({"wo": wo} if wo else {}),
                })
    return laeufe


def berechne_vertrauen(laeufe: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Je Regel: Läufe gesamt, ohne Fehler, Fehlerliste mit Datum, Mandant und Ort. Reine Logik."""
    aus: dict[str, dict[str, Any]] = {}
    for lauf in laeufe:
        r = aus.setdefault(lauf["regel_id"], {"laeufe": 0, "ohne_fehler": 0, "fehler": [], "erster": lauf["datum"], "letzter": lauf["datum"]})
        r["laeufe"] += 1
        r["erster"] = min(r["erster"], lauf["datum"])
        r["letzter"] = max(r["letzter"], lauf["datum"])
        if lauf.get("ergebnis") == "ok":
            r["ohne_fehler"] += 1
        else:
            r["fehler"].append({"datum": lauf["datum"], "mandant": lauf.get("mandant", ""), "wo": lauf.get("wo", "Ort nicht angegeben")})
    return aus


def main() -> int:
    laeufe = erzeuge_demo_laeufe()
    daten = {
        "hinweis": "Erfundene Demo-Historie der Stufe-1-Regeln. Für die echte Peec-Messung gibt es hier keinen Lauf.",
        "demo": True,
        "zeitraum": {"bis": ZEITRAUM_ENDE.isoformat(), "tage": ZEITRAUM_TAGE},
        "laeufe": laeufe,
        "je_regel": berechne_vertrauen(laeufe),
    }
    text = json.dumps(daten, ensure_ascii=False, indent=1) + "\n"
    (HIER / "data" / "stufe1-historie.json").write_text(text, encoding="utf-8")
    (HIER / "data" / "stufe1-historie-data.js").write_text(
        "// Automatisch erzeugt von stufe1_historie.py (Fallback für lokales file://-Öffnen)\n" f"window.STUFE1_HISTORIE = {text.strip()};\n",
        encoding="utf-8",
    )
    for regel_id, r in daten["je_regel"].items():
        print(f"{regel_id:28} {r['ohne_fehler']} von {r['laeufe']} ohne Fehler")
    return 0


if __name__ == "__main__":
    sys.exit(main())
