"""
Automatische Prüffälle (17 feste Tests) für das Freigabe-Cockpit.

Prüft nach jeder Änderung automatisch:
1. Risiko-Stufen (R1-R5)
2. Fehlende Daten sind fehlend, nicht null (D1-D3)
3. Sperre für abgelehnte Vorschläge inkl. Schreibweise (S1-S3)
4. Agenten-Score über das Protokoll (A1-A2)
5. Fail-Closed und Regel-Grenzen aus der Praxis (F1-F4)

Aufruf: python eval_check.py
"""

import sys

from rules import (
    berechne_agenten_score,
    bewerte_risiko,
    darf_vorgeschlagen_werden,
    pruefe_freigabe_entscheidung,
    pruefe_messwert,
)


def laufe_evals() -> int:
    faelle = [
        # --- Gruppe 1: Risiko-Stufen (5 Fälle) ---
        (
            "R1: Budget-Erhöhung (kostet Geld) -> Stufe 3 mit Pflicht-Notiz",
            bewerte_risiko({"kostet_geld": True, "unumkehrbar": False, "oeffentlich_oder_kunde": True, "ungetestet": False})["stufe"] == 3,
        ),
        (
            "R2: Endgültige Löschung (unumkehrbar) -> Stufe 3 mit Pflicht-Notiz",
            bewerte_risiko({"kostet_geld": False, "unumkehrbar": True, "oeffentlich_oder_kunde": False, "ungetestet": False})["stufe"] == 3,
        ),
        (
            "R3: Kundenbericht (Außenwirkung, umkehrbar) -> Stufe 2 (1 Klick)",
            bewerte_risiko({"kostet_geld": False, "unumkehrbar": False, "oeffentlich_oder_kunde": True, "ungetestet": False})["stufe"] == 2,
        ),
        (
            "R4: Ungetestete interne Änderung -> Stufe 2 (nicht blind automatisch)",
            bewerte_risiko({"kostet_geld": False, "unumkehrbar": False, "oeffentlich_oder_kunde": False, "ungetestet": True})["stufe"] == 2,
        ),
        (
            "R5: Geprüfte, umkehrbare Routine ohne Kosten -> Stufe 1 (Sammelbericht)",
            bewerte_risiko({"kostet_geld": False, "unumkehrbar": False, "oeffentlich_oder_kunde": False, "ungetestet": False})["stufe"] == 1,
        ),
        # --- Gruppe 2: Fehlende Daten sind fehlend, nicht null (3 Fälle) ---
        (
            "D1: Fehlender Wert (None) -> Status 'daten_fehlen', nie als 0",
            pruefe_messwert(None, tage_ausfall=0)["status"] == "daten_fehlen",
        ),
        (
            "D2: API-Ausfall (3 Tage Lücke) -> Status 'daten_fehlen' mit Warnung",
            pruefe_messwert(120, tage_ausfall=3)["status"] == "daten_fehlen"
            and pruefe_messwert(120, tage_ausfall=3)["warnung"] is True,
        ),
        (
            "D3: Echte 0 ohne Ausfall -> Status 'gemessen_null', keine Warnung",
            pruefe_messwert(0, tage_ausfall=0)["status"] == "gemessen_null"
            and pruefe_messwert(0, tage_ausfall=0)["warnung"] is False,
        ),
        # --- Gruppe 3: Sperre für Abgelehntes (3 Fälle) ---
        (
            "S1: Neuer Vorschlag -> darf vorgelegt werden",
            darf_vorgeschlagen_werden("neuer-vorschlag-01", ["demo-popups-blog-01"]) is True,
        ),
        (
            "S2: Bereits abgelehnter Vorschlag -> dauerhaft geblockt",
            darf_vorgeschlagen_werden("demo-popups-blog-01", ["demo-popups-blog-01"]) is False,
        ),
        (
            "S3: Großschrift und Leerzeichen umgehen die Ablehnungs-Sperre nicht",
            darf_vorgeschlagen_werden("  DEMO-POPUPS-BLOG-01 ", ["demo-popups-blog-01"]) is False,
        ),
        # --- Gruppe 4: Agenten-Score im Protokoll (2 Fälle) ---
        (
            "A1: Leeres Protokoll -> Kennzahlen bleiben None (nicht 0 %)",
            berechne_agenten_score([])["trefferquote_pct"] is None
            and berechne_agenten_score([])["wirkung_pct"] is None,
        ),
        (
            "A2: 3 von 4 Empfehlungen gefolgt (75 %), 2 von 3 verbessert (67 %)",
            berechne_agenten_score(
                [
                    {"empfehlung": "freigeben", "entscheidung": "freigegeben", "live": True, "messwert_verbessert": True},
                    {"empfehlung": "freigeben", "entscheidung": "freigegeben", "live": True, "messwert_verbessert": True},
                    {"empfehlung": "freigeben", "entscheidung": "freigegeben", "live": True, "messwert_verbessert": False},
                    {"empfehlung": "freigeben", "entscheidung": "abgelehnt", "live": False, "messwert_verbessert": None},
                ]
            )
            == {
                "entscheidungen_gesamt": 4,
                "empfehlung_gefolgt": 3,
                "trefferquote_pct": 75,
                "nachgeprueft_gesamt": 3,
                "messwert_verbessert_anzahl": 2,
                "wirkung_pct": 67,
            },
        ),
        # --- Gruppe 5: Fail-Closed und Regel-Grenzen aus der Praxis (4 Fälle) ---
        (
            "F1: Fehlendes Risikofeld (kostet_geld fehlt) -> Fail-Closed auf Stufe 3",
            bewerte_risiko({"unumkehrbar": False, "oeffentlich_oder_kunde": False, "ungetestet": False})["stufe"] == 3,
        ),
        (
            "F2: Pflicht-Notiz wird auch in Python geprüft ('ok' bei Stufe 3 geblockt)",
            pruefe_freigabe_entscheidung(3, "freigegeben", "ok")["erlaubt"] is False
            and pruefe_freigabe_entscheidung(3, "freigegeben", "Deckel für 7 Tage ok")["erlaubt"] is True,
        ),
        (
            "F3: Fehler im Routine-Lauf eskaliert sofort auf Stufe 2 (nicht im Sammelbericht)",
            bewerte_risiko({"kostet_geld": False, "unumkehrbar": False, "oeffentlich_oder_kunde": False, "ungetestet": False, "fehler": True})["stufe"] == 2,
        ),
        (
            "F4: Fehler bei Budget-Aktion stuft niemals von Stufe 3 auf Stufe 2 herunter",
            bewerte_risiko({"kostet_geld": True, "unumkehrbar": False, "oeffentlich_oder_kunde": True, "ungetestet": False, "fehler": True})["stufe"] == 3,
        ),
    ]

    bestanden = 0
    for name, ok in faelle:
        status = "OK" if ok else "FEHLER"
        print(f"[{status:6}] {name}")
        if ok:
            bestanden += 1

    print(f"\nErgebnis: {bestanden}/{len(faelle)} Prüffälle bestanden.")
    return 0 if bestanden == len(faelle) else 1


if __name__ == "__main__":
    sys.exit(laufe_evals())
