"""
Reine Entscheidungs- und Prüfregeln für das Freigabe-Cockpit.

Architektur-Prinzip:
Diese Datei enthält nur reine Logik (keine Dateien, kein Netzwerk, keine UI).
Dadurch prüft eval_check.py alle 49 Prüffälle direkt und reproduzierbar gegen
dieselbe Wahrheit, die auch Daten-Generator und HTTP-Gate nutzen.
"""

from typing import Any, Optional

PFLICHT_RISIKOFELDER = (
    "kostet_geld",
    "unumkehrbar",
    "oeffentlich_oder_kunde",
    "ungetestet",
)

# Serverseitige Mindest-Risikoklassen je Werkzeug (kein Agent darf ein Werkzeug herunterstufen).
WERKZEUG_RISIKO_TABELLE: dict[str, dict[str, bool]] = {
    "google_ads.set_budget": {
        "kostet_geld": True,
        "unumkehrbar": False,
        "oeffentlich_oder_kunde": True,
        "ungetestet": False,
    },
    "google_ads.pause_campaign": {
        "kostet_geld": True,
        "unumkehrbar": False,
        "oeffentlich_oder_kunde": True,
        "ungetestet": False,
    },
    "cms.update_robots": {
        "kostet_geld": False,
        "unumkehrbar": False,
        "oeffentlich_oder_kunde": True,
        "ungetestet": False,
        "deindexierungs_risiko": True,
    },
    "cms.publish_page": {
        "kostet_geld": False,
        "unumkehrbar": False,
        "oeffentlich_oder_kunde": True,
        "ungetestet": False,
    },
    "reporting.send_client_report": {
        "kostet_geld": False,
        "unumkehrbar": False,
        "oeffentlich_oder_kunde": True,
        "ungetestet": False,
    },
    "cms.save_draft": {
        "kostet_geld": False,
        "unumkehrbar": False,
        "oeffentlich_oder_kunde": False,
        "ungetestet": False,
    },
    "qa.mark_draft_links": {
        "kostet_geld": False,
        "unumkehrbar": False,
        "oeffentlich_oder_kunde": False,
        "ungetestet": False,
    },
    # Peec-Anbindung (docs/PEEC_SPEC.md): Metadaten der eigenen Seite (llms.txt, Sitemap, JSON-LD, Open Graph)
    "cms.update_site_meta": {
        "kostet_geld": False,
        "unumkehrbar": False,
        "oeffentlich_oder_kunde": True,
        "ungetestet": False,
    },
}


# Feste Argument-Schemas für JEDES bekannte Werkzeug (Senior-Review K1, R1).
# Je Feld: (Typ, Pflicht). Zusatzfelder, falsche Typen und unbekannte Werkzeuge werden mit 400 abgewiesen.
WERKZEUG_ARG_SCHEMA: dict[str, dict[str, tuple[type, bool]]] = {
    "google_ads.set_budget": {"campaign_id": (str, True), "daily_budget_eur": (int, True)},
    "google_ads.pause_campaign": {"campaign_id": (str, True)},
    "cms.update_robots": {"page": (str, True), "regel": (str, True)},
    "cms.publish_page": {"slug": (str, True), "titel": (str, False), "inhalt": (str, False), "enabled": (bool, False)},
    "reporting.send_client_report": {"report_id": (str, True), "empfaenger": (str, False)},
    "cms.save_draft": {"page": (str, True), "titel": (str, False), "inhalt": (str, False)},
    "qa.mark_draft_links": {"page": (str, True)},
    "cms.update_site_meta": {"page": (str, True), "aenderung": (str, True)},
}
if set(WERKZEUG_ARG_SCHEMA) != set(WERKZEUG_RISIKO_TABELLE):  # echtes raise, gilt auch unter python -O
    raise RuntimeError("Jedes Werkzeug in WERKZEUG_RISIKO_TABELLE braucht ein Schema in WERKZEUG_ARG_SCHEMA.")

# Karten und Felder (20.12.): unsichtbare Zeichen wie im Peec-Weg (peec_regeln._UNSICHTBAR) plus Bidi-Steuerzeichen.
# Sie können auf der Karte etwas anderes zeigen, als ausgeführt wird. Darum lehnt das Gate sie bei der Annahme ab.
_UNSICHTBAR_PEEC = "\u00ad\u200b\u200c\u200d\u2060\ufeff\u180e"
_BIDI = "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069\u061c"
# Unicode-Tags U+E0000 bis U+E007F (ASCII Smuggling): unsichtbar, ein Modell liest sie aber als Text. Verboten in jedem Feld,
# auch im Fließtext. Folge: Flaggen-Emoji mit Tag-Folge (etwa England) gehen nicht durch, das ist bewusst.
_TAGS = "".join(chr(c) for c in range(0xE0000, 0xE0080))
VERBOTENE_ZEICHEN = frozenset(_UNSICHTBAR_PEEC + _BIDI + _TAGS)
# Fließtext darf weiche Trennstriche, Emoji-ZWJ und Richtungsmarken (LRM, RLM) tragen. Verboten bleiben dort die Bidi-Überschreibungen
# und Isolate, denn nur sie drehen die Anzeige um. Kennungen (Seite, Empfänger, Kampagne) bleiben ganz ohne unsichtbare Zeichen.
FLIESSTEXT_FELDER = frozenset({"inhalt", "titel", "regel", "aenderung", "notiz"})
VERBOTEN_IM_FLIESSTEXT = frozenset("\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069" + _TAGS)
# Längenlimit je Feld bei der Annahme. Ohne Eintrag gilt FELD_MAX_STANDARD.
FELD_MAX_LAENGE: dict[str, int] = {"inhalt": 20_000, "titel": 300, "regel": 1_000, "aenderung": 2_000, "notiz": 1_000}
FELD_MAX_STANDARD = 200
# Feste Feldreihenfolge der Karte je Werkzeug: erst das Ziel, dann die Wirkung, dann der Rest. Beschriftung auf Deutsch.
KARTEN_FELDER: dict[str, tuple[tuple[str, str], ...]] = {
    "google_ads.set_budget": (("campaign_id", "Kampagne"), ("daily_budget_eur", "Neues Tagesbudget (EUR)")),
    "google_ads.pause_campaign": (("campaign_id", "Kampagne"),),
    "cms.update_robots": (("page", "Seite"), ("regel", "Neue Regel")),
    "cms.publish_page": (("slug", "Seite"), ("enabled", "Sofort live"), ("titel", "Titel"), ("inhalt", "Inhalt")),
    "reporting.send_client_report": (("empfaenger", "Empfänger"), ("report_id", "Bericht")),
    "cms.save_draft": (("page", "Entwurf"), ("titel", "Titel"), ("inhalt", "Inhalt")),
    "qa.mark_draft_links": (("page", "Entwurf"),),
    "cms.update_site_meta": (("page", "Seite"), ("aenderung", "Änderung")),
}

if set(KARTEN_FELDER) != set(WERKZEUG_ARG_SCHEMA) or any(
    {f for f, _ in KARTEN_FELDER[t]} != set(WERKZEUG_ARG_SCHEMA[t]) for t in KARTEN_FELDER
):  # die Karte zeigt jedes Feld des Schemas, sonst könnte ein Feld unsichtbar mitlaufen
    raise RuntimeError("Jedes Werkzeug braucht Kartenfelder für genau die Felder seines Schemas.")


def pruefe_feldtext(feld: str, wert: str) -> str | None:
    """Gibt den Grund zurück, wenn ein Text unsichtbare oder Bidi-Zeichen enthält oder zu lang ist."""
    verboten = VERBOTEN_IM_FLIESSTEXT if feld in FLIESSTEXT_FELDER else VERBOTENE_ZEICHEN
    if any(z in verboten for z in wert):
        return f"Feld '{feld}' enthält unsichtbare oder Bidi-Steuerzeichen."
    grenze = FELD_MAX_LAENGE.get(feld, FELD_MAX_STANDARD)
    if len(wert) > grenze:
        return f"Feld '{feld}' ist länger als {grenze} Zeichen."
    return None


def baue_karte(tool_name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
    """Karte aus Gate-Daten: feste Reihenfolge aus KARTEN_FELDER, nur Felder des Schemas, nie rohes JSON."""
    karte = []
    for feld, label in KARTEN_FELDER.get(tool_name, ()):
        if feld in args:
            wert = args[feld]
            if isinstance(wert, bool):
                wert = "ja" if wert else "nein"
            karte.append({"feld": feld, "label": label, "wert": str(wert)})
    return karte


# Ziel-Allowlist je Mandant (20.12.): ein Bericht geht nur an Adressen, die der Mandant hinterlegt hat. Erfundene Demo-Adressen.
REPORT_EMPFAENGER: dict[str, tuple[str, ...]] = {
    "alpenblick-hotel": ("marketing@alpenblick-hotel.example", "gf@alpenblick-hotel.example"),
    "bergwerk-sport": ("team@bergwerk-sport.example",),
}
ENTWURF_PRAEFIX = "entwurf/"


def pruefe_ziel(mandant_id: str, tool_name: str, args: dict[str, Any]) -> str | None:
    """Prüft das Ziel einer Aktion gegen den Mandanten. Gibt den Grund zurück oder None, wenn das Ziel erlaubt ist."""
    if tool_name == "reporting.send_client_report":
        # Ohne Empfänger würde die Liste nie greifen (Review 20.12.): fehlt er, ist das Ziel nicht erlaubt
        if str(args.get("empfaenger", "")).strip().lower() not in REPORT_EMPFAENGER.get(mandant_id, ()):
            return "Empfänger steht nicht auf der Liste dieses Mandanten."
    if tool_name == "cms.save_draft":
        seite = str(args.get("page", ""))
        if not seite.startswith(ENTWURF_PRAEFIX) or len(seite) == len(ENTWURF_PRAEFIX) or ".." in seite or "\\" in seite:
            return "Entwürfe liegen nur unter entwurf/ und ohne '..'."
    return None


# Standardwerte optionaler Felder: „fehlt“ und „Standardwert“ ergeben denselben Inhalts-Hash
STANDARDWERTE: dict[type, Any] = {str: "", bool: False, int: 0}


def _normalisiere_texte(wert: Any) -> Any:
    """Schneidet Leerzeichen an Texten und Schlüsseln ab, damit 'Hallo' und 'Hallo ' denselben Inhalts-Hash haben."""
    if isinstance(wert, str):
        return wert.strip()
    if isinstance(wert, list):
        return [_normalisiere_texte(el) for el in wert]
    if isinstance(wert, dict):
        return {str(k).strip(): _normalisiere_texte(v) for k, v in wert.items()}
    return wert


def pruefe_werkzeug_args(tool_name: str, args: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """Normalisiert Argumente und prüft sie gegen das Schema des Werkzeugs. Gibt (args, None) oder (None, grund)."""
    schema = WERKZEUG_ARG_SCHEMA.get(tool_name)
    if schema is None:
        return None, f"Unbekanntes Werkzeug '{tool_name}'. Erlaubt sind nur Werkzeuge mit festem Schema."
    if len({str(k).strip() for k in args}) != len(args):
        return None, "Doppelte Feldnamen nach dem Trimmen."
    bereinigt = _normalisiere_texte(dict(args))
    unbekannt = sorted(set(bereinigt) - set(schema))
    if unbekannt:
        return None, f"Unbekannte Felder für {tool_name}: {', '.join(unbekannt)}."
    for feld, (typ, pflicht) in schema.items():
        if feld not in bereinigt:
            if pflicht:
                return None, f"Pflichtfeld '{feld}' fehlt."
            continue
        wert = bereinigt[feld]
        if not pflicht and type(wert) is typ and wert == STANDARDWERTE.get(typ):
            del bereinigt[feld]  # optionales Feld mit Standardwert wird weggelassen
            continue
        typ_falsch = (isinstance(wert, bool) and typ is not bool) or not isinstance(wert, typ)
        if typ_falsch or (typ is str and not wert):
            return None, f"Feld '{feld}' hat den falschen Typ ({typ.__name__} erwartet)."
        if typ is str:
            text_fehler = pruefe_feldtext(feld, wert)
            if text_fehler:
                return None, text_fehler
    if "campaign_id" in bereinigt:
        bereinigt["campaign_id"] = bereinigt["campaign_id"].lower()
    return bereinigt, None

def bestimme_server_risikofaktoren(
    tool_name: str,
    agent_faktoren: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Leitet die Risikofelder serverseitig aus dem Werkzeugnamen ab.

    - Bekannte Werkzeuge erhalten ihre feste Mindest-Risikoklasse vom Server.
    - Ein Agent darf Risiko-Flags nur nach oben eskalieren (True), niemals nach unten (False).
    - Unbekannte Werkzeuge liefern ein leeres Risikodict -> bewerte_risiko() greift Fail-Closed mit Stufe 3.
      Das Gate weist sie schon vorher mit 400 ab (kein Schema), die Stufe 3 bleibt die zweite Linie.
    """
    ziel = (tool_name or "").strip().lower()
    basis = WERKZEUG_RISIKO_TABELLE.get(ziel)
    if basis is None:
        return {}

    ergebnis: dict[str, Any] = dict(basis)
    if isinstance(agent_faktoren, dict):
        for feld in (*PFLICHT_RISIKOFELDER, "deindexierungs_risiko", "fehler"):
            if agent_faktoren.get(feld) is True:
                ergebnis[feld] = True
    return ergebnis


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
            "label": "Stufe 3, Klick mit Begründung",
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
            "label": "Stufe 3, Klick mit Begründung",
            "begruendung": text[0].upper() + text[1:] + ".",
        }

    if fall.get("fehler"):
        return {
            "stufe": 2,
            "modus": "ein_klick",
            "label": "Stufe 2, Sofort-Prüfung (Fehler)",
            "begruendung": "Fehler im automatischen Lauf. Meldet sich sofort statt im Sammelbericht.",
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
    """Gezielter Circuit Breaker (eine Regel anhalten statt das ganze System).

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


def darf_inhalt_vorgeschlagen_werden(payload_hash: str, abgelehnte_hashes: list[str]) -> bool:
    """Sperrt inhaltlich identische abgelehnte Vorschläge über ihren Payload-Hash (unabhängig von der ID)."""
    ziel = (payload_hash or "").strip().lower()
    if not ziel:
        return False
    gesperrt = {(h or "").strip().lower() for h in abgelehnte_hashes if (h or "").strip()}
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
                f"{round(max(0.0, letzte_aenderung_vor_stunden), 1)} Stunden (mind. {int(mindest_stunden)} h, noch {rest} h)."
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
        f" Alle {pruefungen_gesamt} Beispiel-Vorprüfungen sind grün."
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


def berechne_cockpit_kpis(eintraege: list[dict[str, Any]]) -> dict[str, Any]:
    """Berechnet die vier Cockpit-KPIs und Wochen-Trends direkt aus Protokoll-Einträgen.

    Jeder Eintrag beschreibt einen Lauf mit:
      - woche (int, 1..4)
      - stufe (1, 2 oder 3)
      - gate_erster_lauf_gruen (bool)
      - direkt_freigegeben (Optional[bool], nur bei Stufe 2/3 relevant)
      - nachgeprüft (bool)
      - schaden_oder_revert (bool)
    """
    gesamt = len(eintraege)
    if gesamt == 0:
        return {
            "laeufe_gesamt": 0,
            "stufe1_auto_anzahl": 0,
            "gate_erster_lauf_gruen": 0,
            "gate_abgefangen": 0,
            "direkt_freigegeben_basis": 0,
            "entschieden_basis": 0,
            "fruehwarn_ohne_schaden": 0,
            "fruehwarn_geprueft": 0,
            "reverts_30t": 0,
            "trends": {"auto_pct": [], "gate_pct": [], "direkt_pct": [], "schadenfrei_pct": []},
        }

    stufe1 = [e for e in eintraege if e.get("stufe") == 1]
    gate_gruen = [e for e in eintraege if e.get("gate_erster_lauf_gruen") is True]
    mensch_entschieden = [e for e in eintraege if e.get("direkt_freigegeben") is not None]
    direkt_frei = [e for e in mensch_entschieden if e.get("direkt_freigegeben") is True]
    nachgeprueft = [e for e in eintraege if e.get("nachgeprueft") is True]
    schadenfrei = [e for e in nachgeprueft if e.get("schaden_oder_revert") is False]
    reverts = [e for e in nachgeprueft if e.get("schaden_oder_revert") is True]

    wochen = sorted({int(e.get("woche", 1)) for e in eintraege})
    trend_auto: list[int | None] = []
    trend_gate: list[int | None] = []
    trend_direkt: list[int | None] = []
    trend_schadenfrei: list[int | None] = []

    for w in wochen:
        sub = [e for e in eintraege if int(e.get("woche", 1)) == w]
        sub_s1 = sum(1 for e in sub if e.get("stufe") == 1)
        sub_gate = sum(1 for e in sub if e.get("gate_erster_lauf_gruen") is True)
        sub_m = [e for e in sub if e.get("direkt_freigegeben") is not None]
        sub_df = sum(1 for e in sub_m if e.get("direkt_freigegeben") is True)
        sub_np = [e for e in sub if e.get("nachgeprueft") is True]
        sub_sf = sum(1 for e in sub_np if e.get("schaden_oder_revert") is False)

        # Woche ohne Daten bleibt leer (None), nie 0 und nie 100 (Satzprüfung 17.12., Nr. 26)
        trend_auto.append(round((sub_s1 / len(sub)) * 100) if sub else None)
        trend_gate.append(round((sub_gate / len(sub)) * 100) if sub else None)
        trend_direkt.append(round((sub_df / len(sub_m)) * 100) if sub_m else None)
        trend_schadenfrei.append(round((sub_sf / len(sub_np)) * 100) if sub_np else None)

    return {
        "laeufe_gesamt": gesamt,
        "stufe1_auto_anzahl": len(stufe1),
        "gate_erster_lauf_gruen": len(gate_gruen),
        "gate_abgefangen": gesamt - len(gate_gruen),
        "direkt_freigegeben_basis": len(direkt_frei),
        "entschieden_basis": len(mensch_entschieden),
        "fruehwarn_ohne_schaden": len(schadenfrei),
        "fruehwarn_geprueft": len(nachgeprueft),
        "reverts_30t": len(reverts),
        "trends": {
            "auto_pct": trend_auto,
            "gate_pct": trend_gate,
            "direkt_pct": trend_direkt,
            "schadenfrei_pct": trend_schadenfrei,
        },
    }
