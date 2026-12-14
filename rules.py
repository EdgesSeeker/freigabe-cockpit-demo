"""
Reine Entscheidungs- und Prüfregeln für das Freigabe-Cockpit.

Architektur-Prinzip:
Diese Datei enthält nur reine Logik (keine Dateien, kein Netzwerk, keine UI).
Dadurch prüft eval_check.py alle 39 Prüffälle direkt und reproduzierbar gegen
dieselbe Wahrheit, die auch Daten-Generator und HTTP-Gate nutzen.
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
    if fall.get("deindexierungs_risiko"):
        gruende.append("kann Seiten aus dem Suchindex entfernen (z. B. noindex, robots.txt oder Redirect-Import)")

    if gruende:
        if fall.get("fehler"):
            gruende.append("zusätzlich Fehler im Lauf gemeldet")
        text = " und ".join(gruende)
        return {
            "stufe": 3,
            "modus": "klick_mit_notiz",
            "label": "Stufe 3, Klick mit Pflicht-Notiz",
            "begruendung": text[0].upper() + text[1:] + ".",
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
        text = " und ".join(gruende)
        return {
            "stufe": 2,
            "modus": "ein_klick",
            "label": "Stufe 2, Freigabe per Klick",
            "begruendung": text[0].upper() + text[1:] + ".",
        }

    return {
        "stufe": 1,
        "modus": "automatisch",
        "label": "Stufe 1, Automatisch im Sammelbericht",
        "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft.",
    }


def pruefe_freigabe_entscheidung(
    stufe: int,
    entscheidung: str,
    notiz: str,
    auflage: str = "",
) -> dict[str, Any]:
    """Prüft auch auf Regel-Ebene (nicht nur am UI-Knopf), ob eine Freigabe zulässig ist."""
    bereinigt = (notiz or "").strip()
    auflage_bereinigt = (auflage or "").strip()

    if entscheidung == "freigegeben_mit_auflage":
        if len(auflage_bereinigt) < 5:
            return {
                "erlaubt": False,
                "grund": "Freigabe mit Auflage verlangt eine klare Vorgabe (mindestens 5 Zeichen).",
            }
        return {
            "erlaubt": True,
            "grund": "Zulässig mit Auflage. Kein zweiter Klick nötig, solange der Agent im selben Scope bleibt.",
            "kein_zweiter_klick_bei_gleichem_scope": True,
        }

    if entscheidung == "freigegeben" and stufe >= 3 and len(bereinigt) < 5:
        return {
            "erlaubt": False,
            "grund": "Stufe 3 verlangt eine kurze Begründung (mindestens 5 Zeichen).",
        }
    return {"erlaubt": True, "grund": "Zulässig."}


def bewerte_observe_status(
    uebereinstimmungen: int,
    gesamt: int,
    schwelle: int = 20,
) -> dict[str, Any]:
    """Prüft für eine Regel im Schattenmodus (Observe Mode), ob sie reif für Stufe 1 ist.

    Nur 100 % Übereinstimmung zwischen Schatten-Urteil und Mensch über mindestens
    `schwelle` Fälle erlaubt den Vorschlag zur Scharfschaltung auf Stufe 1.
    """
    if gesamt < 0 or uebereinstimmungen < 0 or uebereinstimmungen > gesamt:
        return {
            "status": "ungueltig",
            "reif_fuer_stufe_1": False,
            "quote_pct": None,
            "fehlend": schwelle,
            "hinweis": "Ungültige Zählwerte im Observe-Modus. Bleibt sicherheitshalber auf Stufe 2.",
        }

    quote_pct = round((uebereinstimmungen / gesamt) * 100) if gesamt > 0 else None
    abweichungen = gesamt - uebereinstimmungen
    reif = gesamt >= schwelle and abweichungen == 0

    if reif:
        hinweis = f"{uebereinstimmungen}/{gesamt} ohne Abweichung. Bereit zur Scharfschaltung auf Stufe 1."
    elif abweichungen > 0:
        hinweis = f"{uebereinstimmungen}/{gesamt} ({abweichungen} Abweichung). Noch nicht reif für Stufe 1."
    else:
        hinweis = f"{uebereinstimmungen}/{schwelle} Übereinstimmungen. Noch {schwelle - gesamt} Fall bis zur Prüfung."

    return {
        "status": "bereit_fuer_stufe_1" if reif else "in_beobachtung",
        "reif_fuer_stufe_1": reif,
        "quote_pct": quote_pct,
        "fehlend": max(0, schwelle - gesamt),
        "hinweis": hinweis,
    }


def loese_notbremse_aus(
    regeln: list[dict[str, Any]],
    betroffene_regel_id: str,
    grund: str,
) -> dict[str, Any]:
    """Gezielter Circuit Breaker (Küchen-Sicherung statt Stromausfall).

    Stuft ausschließlich die betroffene Regel von Stufe 1 auf Stufe 2 zurück
    (`pausiert_nach_fehler`) und lässt alle anderen Regeln unberührt weiterlaufen.
    Erzeugt gleichzeitig einen neuen Outcome-Vorfall-Prüffall.
    """
    ziel = (betroffene_regel_id or "").strip().lower()
    aktualisiert: list[dict[str, Any]] = []
    ausgeloest = False

    for regel in regeln:
        kopie = dict(regel)
        if (kopie.get("regel_id") or "").strip().lower() == ziel:
            kopie["status"] = "pausiert_nach_fehler"
            kopie["aktive_stufe"] = 2
            kopie["letzter_fehler"] = (grund or "Fehler im Nachlauf gemeldet.").strip()
            ausgeloest = True
        aktualisiert.append(kopie)

    return {
        "ausgeloest": ausgeloest,
        "betroffene_regel_id": betroffene_regel_id,
        "regeln": aktualisiert,
        "neuer_vorfall_prueffall": {
            "regel_id": betroffene_regel_id,
            "grund": (grund or "Fehler im Nachlauf gemeldet.").strip(),
            "erwartete_stufe_ab_sofort": 2,
        }
        if ausgeloest
        else None,
    }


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
    freigabe_typen = ("freigegeben", "freigegeben_mit_auflage")
    entschieden = [
        e for e in protokoll if e.get("entscheidung") in (*freigabe_typen, "abgelehnt")
    ]
    if entschieden:
        treffer = sum(
            1
            for e in entschieden
            if (e.get("empfehlung") == "freigeben" and e.get("entscheidung") in freigabe_typen)
            or (e.get("empfehlung") == "ablehnen" and e.get("entscheidung") == "abgelehnt")
        )
        trefferquote_pct: Optional[int] = round((treffer / len(entschieden)) * 100)
    else:
        treffer = 0
        trefferquote_pct = None

    nachgeprueft = [
        e
        for e in protokoll
        if e.get("entscheidung") in freigabe_typen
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


def pruefe_mandanten_allowlist(
    mandant_id: str,
    erlaubte_mandanten: list[str] | tuple[str, ...] | set[str] | None,
) -> dict[str, Any]:
    """Prüft Fail-Closed, ob ein Mandant für diesen Agenten überhaupt freigegeben ist."""
    ziel = (mandant_id or "").strip().lower()
    if not ziel or not erlaubte_mandanten:
        return {
            "erlaubt": False,
            "status_code": 403,
            "code": "mandant_nicht_erlaubt",
            "grund": "Mandanten-Allowlist leer oder Mandant fehlt (Fail-Closed blockiert).",
        }
    normalisiert = {(m or "").strip().lower() for m in erlaubte_mandanten if (m or "").strip()}
    if ziel not in normalisiert:
        return {
            "erlaubt": False,
            "status_code": 403,
            "code": "mandant_nicht_erlaubt",
            "grund": f"Mandant '{mandant_id}' steht nicht in der Allowlist dieses Agenten.",
        }
    return {
        "erlaubt": True,
        "status_code": 200,
        "code": "ok",
        "grund": "Mandant ist in der Allowlist zugelassen.",
    }


def pruefe_ads_budget_cooldown(
    letzte_aenderung_vor_stunden: Optional[float],
    mindest_stunden: float = 12.0,
) -> dict[str, Any]:
    """Erzwingt den 12-Stunden-Cooldown zwischen zwei Google-Ads-Budget-Änderungen."""
    if letzte_aenderung_vor_stunden is None:
        return {
            "erlaubt": True,
            "status_code": 200,
            "code": "ok",
            "grund": "Keine vorherige Budget-Änderung bekannt, Cooldown frei.",
        }
    if letzte_aenderung_vor_stunden < 0 or letzte_aenderung_vor_stunden < mindest_stunden:
        rest = max(0.0, round(mindest_stunden - max(0.0, letzte_aenderung_vor_stunden), 1))
        return {
            "erlaubt": False,
            "status_code": 409,
            "code": "ads_budget_cooldown",
            "grund": (
                f"Google-Ads-Cooldown aktiv: letzte Budget-Änderung erst vor "
                f"{round(max(0.0, letzte_aenderung_vor_stunden), 1)} Stunden (mind. {int(mindest_stunden)} h, noch ca. {rest} h)."
            ),
        }
    return {
        "erlaubt": True,
        "status_code": 200,
        "code": "ok",
        "grund": f"Cooldown erfüllt ({round(letzte_aenderung_vor_stunden, 1)} h >= {int(mindest_stunden)} h).",
    }


def pruefe_validate_only_ergebnis(
    validate_only_ok: Optional[bool],
    fehler_text: str = "",
) -> dict[str, Any]:
    """Prüft Fail-Closed, ob der vorgeschaltete Plattform-Trockenlauf bestanden wurde."""
    if validate_only_ok is True:
        return {
            "erlaubt": True,
            "status_code": 200,
            "code": "ok",
            "grund": "Plattform-Trockenlauf (validate_only) erfolgreich bestanden.",
        }
    grund = fehler_text.strip() or "Plattform-Trockenlauf (validate_only) fehlgeschlagen oder fehlt."
    return {
        "erlaubt": False,
        "status_code": 400,
        "code": "validate_only_failed",
        "grund": grund,
    }


def pruefe_karte_vorpruefungen(
    pruefungen: Optional[list[dict[str, Any]]],
) -> dict[str, Any]:
    """Prüft Fail-Closed, ob alle automatischen Vorprüfungen einer Karte bestanden sind.

    Eine Freigabe-Karte darf erst dann zur menschlichen Entscheidung vorrücken,
    wenn mindestens eine Vorprüfung vorliegt und jede einzelne bestanden ist.
    """
    if not pruefungen or not isinstance(pruefungen, list):
        return {
            "alle_bestanden": False,
            "anzahl_bestanden": 0,
            "anzahl_gesamt": 0,
            "fehlgeschlagen": ["keine_vorpruefungen"],
            "grund": "Keine automatischen Vorprüfungen vorhanden (Fail-Closed blockiert).",
        }

    fehlgeschlagen: list[str] = []
    bestanden_anzahl = 0
    gesamt_dauer_s = 0.0
    for eintrag in pruefungen:
        if not isinstance(eintrag, dict):
            fehlgeschlagen.append("ungueltiger_eintrag")
            continue
        label = str(eintrag.get("label") or "").strip() or "unbenannte_pruefung"
        dauer = eintrag.get("dauer_s")
        if isinstance(dauer, (int, float)) and not isinstance(dauer, bool) and dauer >= 0:
            gesamt_dauer_s += float(dauer)
        if eintrag.get("bestanden") is True:
            bestanden_anzahl += 1
        else:
            fehlgeschlagen.append(label)

    alle_ok = len(fehlgeschlagen) == 0 and bestanden_anzahl == len(pruefungen)
    return {
        "alle_bestanden": alle_ok,
        "anzahl_bestanden": bestanden_anzahl,
        "anzahl_gesamt": len(pruefungen),
        "gesamt_dauer_s": round(gesamt_dauer_s, 1),
        "fehlgeschlagen": fehlgeschlagen,
        "grund": (
            f"Alle {bestanden_anzahl}/{len(pruefungen)} automatischen Vorprüfungen bestanden."
            if alle_ok
            else f"Vorprüfung nicht bestanden: {', '.join(fehlgeschlagen)}."
        ),
    }


def berechne_lage_satz(offene_karten: list[dict[str, Any]]) -> dict[str, Any]:
    """Erzeugt einen kurzen Lage-Satz über alle offenen Freigaben.

    Ziel: In zwei Sekunden sichtbar machen, ob Handlungsbedarf besteht und ob
    eine Entscheidung Geld kostet.
    """
    anzahl = len(offene_karten)
    if anzahl == 0:
        return {
            "status": "erledigt",
            "offene_anzahl": 0,
            "geld_anzahl": 0,
            "pruefungen_gesamt": 0,
            "text": "Alle Freigaben für heute sind erledigt. Kein offener Handlungsbedarf.",
        }

    geld_karten = [
        k
        for k in offene_karten
        if (k.get("kosten_wirkung") or {}).get("kostet_geld") is True
        or (k.get("risiko_faktoren") or {}).get("kostet_geld") is True
    ]
    geld_anzahl = len(geld_karten)
    pruefungen_gesamt = sum(
        len([p for p in (k.get("pruefungen") or []) if isinstance(p, dict) and p.get("bestanden") is True])
        for k in offene_karten
    )

    wort = "Freigabe wartet" if anzahl == 1 else "Freigaben warten"
    if geld_anzahl == 1:
        kurz = ((geld_karten[0].get("kosten_wirkung") or {}).get("kurz") or "").strip()
        geld_teil = f"1 kostet Geld ({kurz})" if kurz else "1 kostet Geld"
        status = "geld"
    elif geld_anzahl > 1:
        geld_teil = f"{geld_anzahl} kosten Geld"
        status = "geld"
    else:
        geld_teil = "keine kostet Geld"
        status = "normal"

    gate_teil = (
        f" Alle {pruefungen_gesamt} automatischen Vorprüfungen sind grün."
        if pruefungen_gesamt > 0
        else ""
    )
    return {
        "status": status,
        "offene_anzahl": anzahl,
        "geld_anzahl": geld_anzahl,
        "pruefungen_gesamt": pruefungen_gesamt,
        "text": f"{anzahl} {wort}, {geld_teil}.{gate_teil}",
    }
