"""
Reine Entscheidungs- und Prüfregeln für das Freigabe-Cockpit.

Architektur-Prinzip:
Diese Datei enthält nur reine Logik (keine Dateien, kein Netzwerk, keine UI).
Dadurch prüft eval_check.py alle 17 Prüffälle direkt und reproduzierbar gegen
dieselbe Wahrheit, die auch der Daten-Generator nutzt.
"""

from typing import Any, Optional

PFLICHT_RISIKOFELDER = (
    "kostet_geld",
    "unumkehrbar",
    "oeffentlich_oder_kunde",
    "ungetestet",
)


def bewerte_risiko(fall: dict[str, Any]) -> dict[str, Any]:
    """Ordnet eine Agenten-Aktion einer von drei Freigabestufen zu.

    Fail-Closed: Fehlt ein Pflicht-Risikofeld, wird nie blind auf Stufe 1
    durchgewinkt, sondern sicherheitshalber auf Stufe 3 hochgestuft.
    Fehler in einem Routine-Lauf eskalieren sofort auf Stufe 2.
    """
    fehlende_felder = [f for f in PFLICHT_RISIKOFELDER if f not in fall or fall[f] is None]
    if fehlende_felder:
        return {
            "stufe": 3,
            "modus": "klick_mit_notiz",
            "label": "Stufe 3, Klick mit Pflicht-Notiz",
            "begruendung": (
                f"Risikoangabe unvollständig ({', '.join(fehlende_felder)} fehlt). "
                "Sicherheitshalber höchste Freigabestufe."
            ),
        }

    gruende: list[str] = []
    if fall["kostet_geld"]:
        gruende.append("verändert Budget oder löst Kosten aus")
    if fall["unumkehrbar"]:
        gruende.append("lässt sich nicht einfach rückgängig machen")

    if gruende:
        if fall.get("fehler"):
            gruende.append("zusätzlich Fehler im Lauf gemeldet")
        return {
            "stufe": 3,
            "modus": "klick_mit_notiz",
            "label": "Stufe 3, Klick mit Pflicht-Notiz",
            "begruendung": " und ".join(gruende).capitalize() + ".",
        }

    if fall.get("fehler"):
        return {
            "stufe": 2,
            "modus": "ein_klick",
            "label": "Stufe 2, Sofort-Prüfung (Fehler)",
            "begruendung": "Fehler im automatischen Lauf. Meldet sich sofort statt im Wochenbericht.",
        }

    if fall["oeffentlich_oder_kunde"]:
        gruende.append("sichtbar für Kunden oder öffentlich auf der Website")
    if fall["ungetestet"]:
        gruende.append("noch nicht gegen Prüfregeln gelaufen")

    if gruende:
        return {
            "stufe": 2,
            "modus": "ein_klick",
            "label": "Stufe 2, Freigabe per Klick",
            "begruendung": " und ".join(gruende).capitalize() + ".",
        }

    return {
        "stufe": 1,
        "modus": "automatisch",
        "label": "Stufe 1, Automatisch im Sammelbericht",
        "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft.",
    }


def pruefe_freigabe_entscheidung(stufe: int, entscheidung: str, notiz: str) -> dict[str, Any]:
    """Prüft auch auf Regel-Ebene (nicht nur am UI-Knopf), ob eine Freigabe zulässig ist."""
    bereinigt = (notiz or "").strip()
    if entscheidung == "freigegeben" and stufe >= 3 and len(bereinigt) < 5:
        return {
            "erlaubt": False,
            "grund": "Stufe 3 verlangt eine kurze Begründung (mindestens 5 Zeichen).",
        }
    return {"erlaubt": True, "grund": "Zulässig."}


def pruefe_messwert(wert: Optional[float], tage_ausfall: int = 0) -> dict[str, Any]:
    """Allgemeines Datenqualitäts-Prinzip: Fehlende Daten sind fehlend, nicht null."""
    if wert is None or tage_ausfall > 0:
        grund = (
            f"Datenlücke ({tage_ausfall} Tage API-Ausfall), kein echter Rückgang belegt."
            if tage_ausfall > 0
            else "Wert fehlt in der Quelle (nicht als 0 zählen)."
        )
        return {
            "status": "daten_fehlen",
            "anzeige": "Daten fehlen",
            "warnung": True,
            "grund": grund,
        }

    if wert == 0:
        return {
            "status": "gemessen_null",
            "anzeige": "0 (gemessen)",
            "warnung": False,
            "grund": "Quelle vollständig, Wert wurde wirklich als 0 gemessen.",
        }

    return {
        "status": "gemessen",
        "anzeige": str(wert),
        "warnung": False,
        "grund": "Quelle vollständig gemessen.",
    }


def darf_vorgeschlagen_werden(vorschlag_id: str, abgelehnte_ids: list[str]) -> bool:
    """Sperrt abgelehnte Vorschläge gegen erneutes Vorlegen (normalisiert gegen Umgehung)."""
    ziel = (vorschlag_id or "").strip().lower()
    gesperrt = {(a or "").strip().lower() for a in abgelehnte_ids}
    return ziel not in gesperrt


def berechne_agenten_score(protokoll: list[dict[str, Any]]) -> dict[str, Any]:
    """Berechnet zwei Kennzahlen für die Qualität der Agenten über das Protokoll.

    1. Trefferquote: Wie oft entschied der Mensch wie empfohlen?
    2. Wirkung: Wie oft hat sich die Zielzahl nach einer Freigabe wirklich verbessert?
    Fehlende Basiswerte bleiben None (nie als 0 % darstellen).
    """
    entschieden = [
        e for e in protokoll if e.get("entscheidung") in ("freigegeben", "abgelehnt")
    ]
    if entschieden:
        treffer = sum(
            1
            for e in entschieden
            if (e.get("empfehlung") == "freigeben" and e.get("entscheidung") == "freigegeben")
            or (e.get("empfehlung") == "ablehnen" and e.get("entscheidung") == "abgelehnt")
        )
        trefferquote_pct: Optional[int] = round((treffer / len(entschieden)) * 100)
    else:
        treffer = 0
        trefferquote_pct = None

    nachgeprueft = [
        e
        for e in protokoll
        if e.get("entscheidung") == "freigegeben"
        and e.get("live") is True
        and e.get("messwert_verbessert") is not None
    ]
    if nachgeprueft:
        verbessert = sum(1 for e in nachgeprueft if e.get("messwert_verbessert") is True)
        wirkung_pct: Optional[int] = round((verbessert / len(nachgeprueft)) * 100)
    else:
        verbessert = 0
        wirkung_pct = None

    return {
        "entscheidungen_gesamt": len(entschieden),
        "empfehlung_gefolgt": treffer,
        "trefferquote_pct": trefferquote_pct,
        "nachgeprueft_gesamt": len(nachgeprueft),
        "messwert_verbessert_anzahl": verbessert,
        "wirkung_pct": wirkung_pct,
    }
