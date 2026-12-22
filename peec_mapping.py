"""Macht aus Peec-Aktionen Cockpit-Vorschläge (Werkzeug, Stufe, Vorprüfungen) und bewacht die Ausführung.

Die Stufe kommt nie aus diesem Modul, sondern aus rules.py:
bewerte_risiko(bestimme_server_risikofaktoren(werkzeug, hochstufung)). Das Mapping wählt nur das Werkzeug
und, wo nötig, eine Hochstufung (unumkehrbar=True). Herabstufen kann es nicht.
Peecs Titel bleibt wortgleich in peec_titel. Die deutsche Zeile was_er_tut steht daneben.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable

from peec_regeln import gesamt_status, ist_gueltiger_beleg, pruefe_live_text
from rules import (
    bestimme_server_risikofaktoren,
    bewerte_risiko,
    pruefe_freigabe_entscheidung,
    pruefe_genaue_aenderung as fehlender_inhalt,
    pruefe_karte_vorpruefungen,
    pruefe_werkzeug_args,
)

MANDANT_ID = "loadcast"
WIRKUNG_REIHENFOLGE = ("VERY_HIGH", "HIGH", "MEDIUM", "LOW", "VERY_LOW")
WIRKUNG_DE = {"VERY_HIGH": "sehr hoch", "HIGH": "hoch", "MEDIUM": "mittel", "LOW": "niedrig", "VERY_LOW": "sehr niedrig"}
STATUS_DE = {"PENDING": "offen bei Peec", "ACCEPTED": "laut Peec angenommen", "COMPLETED": "laut Peec umgesetzt"}

HOCHSTUFUNG_GRUND = (
    "Hochgestuft: KI-Antworten lesen und zitieren diese Angaben weiter. loadcast.app wurde in 192 Antworten gelesen. "
    "Ein späteres Zurücknehmen erreicht die Kopien nicht."
)
HANDOFF_GRUND = (
    "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. "
    "Er legt höchstens einen Entwurf für einen Menschen an."
)

# Deutsche Zeile je Peec-ID. Der Titel ist die Kontrolle: weicht er ab, steht die Zeile mit Hinweis (Senior-Review K2)
WAS_ER_TUT: dict[str, tuple[str, str]] = {
    'a01': ("Create 'Loadcast for Dynamic Running and Strength Training Plans' article", 'Entwurf: Artikel über Loadcast für dynamische Lauf- und Krafttrainingspläne.'),
    'a02': ("Create 'Planning Running and Strength Training Together in One Week' article", 'Entwurf: Artikel, wie man Lauf- und Krafttraining in einer Woche plant.'),
    'a03': ("Create 'Hybrid training apps for running, strength work and race preparation' article (DE)", 'Entwurf: deutscher Artikel zu Hybrid-Trainings-Apps für Laufen, Kraft und Wettkampf.'),
    'a04': ("Pitch adaptive hybrid training to Men's Health", "Pitch an Men's Health zu adaptivem Hybridtraining, im Namen von Loadcast."),
    'a05': ("Create 'Training app guidance for athletes combining running and strength' article", 'Entwurf: Ratgeber für Sportler, die Laufen und Kraft verbinden.'),
    'a06': ("Create 'How Loadcast plans running and strength training for hybrid athletes' article", 'Entwurf: Artikel, wie Loadcast Lauf- und Krafttraining für Hybrid-Sportler plant.'),
    'a07': ('Split the sitemap by page type', 'Teilt die Sitemap von loadcast.app nach Seitentyp auf.'),
    'a08': ('Pitch Loadcast, affiliate inclusion in Garage Gym Reviews workout app list', 'Pitch an Garage Gym Reviews: Loadcast als Affiliate in die Liste der Workout-Apps.'),
    'a09': ('Fix your llms.txt format', 'Bringt llms.txt in das erwartete Format.'),
    'a10': ('Publish a Universal Commerce Protocol profile', 'Veröffentlicht Kauf- und Preisdaten für KI-Dienste.'),
    'a11': ('Add AI content-use preferences to robots.txt', 'Schreibt Regeln zur KI-Nutzung in robots.txt. Eine falsche Zeile kann Seiten aus dem Index nehmen.'),
    'a12': ("Create 'Apps for Combining Running and Strength Training' article", 'Entwurf: Artikel über Apps, die Laufen und Krafttraining verbinden.'),
    'a13': ("Create 'Apps for Planning and Tracking Hybrid Running and Strength Training' article", 'Entwurf: Artikel über Apps zum Planen und Erfassen von hybridem Training.'),
    'a14': ('Ask iTechGuides editor to consider Loadcast for race-training app guide', 'Anfrage an die Redaktion von iTechGuides, Loadcast im Ratgeber zu Wettkampf-Apps aufzunehmen.'),
    'a15': ("Create 'Planning Strength Training and Running Around Recovery' article", 'Entwurf: Artikel über Kraft- und Lauftraining rund um die Erholung.'),
    'a16': ('Add a JSON-LD block describing the page', 'Ergänzt einen JSON-LD-Block, der die Seite beschreibt.'),
    'a17': ("Create 'Choosing a Training App for Hybrid Athletes' article", 'Entwurf: Artikel zur Wahl einer Trainings-App für Hybrid-Sportler.'),
    'a18': ('Pitch Loadcast for iOSapps.de iPhone fitness-app comparison', 'Pitch an iOSapps.de für den Vergleich von Fitness-Apps auf dem iPhone.'),
    'a19': ('Pitch running-and-strength scheduling explainer to kiratgeber.com Fitbod article', 'Pitch an kiratgeber.com: Erklärtext zur Planung von Lauf- und Krafttraining zum Fitbod-Artikel.'),
    'a20': ('Ask Ales Susnik to compare Loadcast in Medium RoxFit article', 'Anfrage an den Autor eines Medium-Artikels zu RoxFit, Loadcast in den Vergleich aufzunehmen.'),
    'a21': ('Pitch Prakhar Rathi adaptive-training follow-up to ChatGPT running article', 'Pitch an den Autor eines Medium-Artikels zu ChatGPT und Laufen: Folgeartikel zu adaptivem Training.'),
    'a22': ('Ask SPORTS INSIDER to include Loadcast in beginner app comparison', 'Anfrage an SPORTS INSIDER, Loadcast in den Vergleich für Einsteiger aufzunehmen.'),
    'a23': ('Ask YouTube creator for Loadcast follow-up comparing running and strength apps', 'Anfrage an einen YouTube-Kanal für ein Folgevideo mit Loadcast im App-Vergleich.'),
    'a24': ('Serve Markdown versions of pages to agents', 'Liefert Agenten eine Markdown-Fassung der Seiten. Menschen sehen das Original.'),
    'a25': ('Link Organization schema to official profiles', 'Verknüpft das Organization-Schema mit den offiziellen Profilen.'),
    'a26': ('Confirm t3n submission route, pitch for fitness-app comparison', 'Einreichungsweg bei t3n klären und für einen Fitness-App-Vergleich pitchen.'),
    'a27': ('Add Organization schema to your pages', 'Ergänzt das Organization-Schema auf den Seiten.'),
    'a28': ('Answer Quora question on running and weight-lifting', 'Antwort auf eine Quora-Frage zu Laufen und Krafttraining.'),
    'a29': ('Answer Runna training question in Facebook group', 'Antwort auf eine Trainingsfrage zu Runna in einer Facebook-Gruppe.'),
    'a30': ('Fix the dates in your price and software schema', 'Korrigiert die Datumsangaben im Preis- und Software-Schema.'),
    'a31': ('Add running and hybrid training guidance to the comparison page', 'Ergänzt die Vergleichsseite um Hinweise zu Lauf- und Hybridtraining. Acht Einzelvorschläge, jeder einzeln geprüft.'),
    'a32': ('Render page content in the initial HTML', 'Macht den Seiteninhalt auch ohne JavaScript lesbar. Das ist die eine offene Prüfung für Readiness Stufe 3.'),
    'a33': ('Product structured data and training details on /laufen-und-krafttraining', 'Ergänzt strukturierte Produktdaten mit Preis und Trainingsdetails auf /laufen-und-krafttraining.'),
    'a34': ('Create Instagram Reel on balancing running and strength for marathon prep', 'Instagram-Reel zum Ausgleich von Laufen und Kraft in der Marathon-Vorbereitung.'),
    'a35': ('Ask movingmaxx for Loadcast comparison follow-up', 'Anfrage an einen YouTube-Kanal für einen Folgevergleich mit Loadcast.'),
    'a36': ('Ask the5krunner for Instagram follow-up on workout scheduling', 'Anfrage an einen Instagram-Kanal für einen Folgebeitrag zur Trainingsplanung.'),
    'a37': ('Answer runner-app question in Facebook group', 'Antwort auf eine Frage zu Lauf-Apps in einer Facebook-Gruppe.'),
    'a38': ('Ask Wellsignal to include Loadcast in workout planner app comparison', 'Anfrage an Wellsignal, Loadcast in den Vergleich von Trainingsplanern aufzunehmen.'),
    'a39': ('Monitor Wikipedia HRV-guided training section', 'Den Abschnitt zu HRV-gesteuertem Training in der deutschen Wikipedia beobachten.'),
    'a40': ('Pitch documented recovery-led training example to The Runner Beans', 'Pitch an The Runner Beans mit einem dokumentierten Beispiel für Training nach Erholung.'),
    'a41': ('Ask TechRadar to consider Loadcast for Coopah app review', 'Anfrage an TechRadar, Loadcast beim Test der App Coopah zu berücksichtigen.'),
    'a42': ('Post Facebook reply to Runna-versus-coach question', 'Antwort auf Facebook zur Frage, ob Runna oder ein Trainer besser passt.'),
    'a43': ('Pitch workout offer to ACHILLES RUNNING deals page', 'Pitch an die Gutscheinseite von ACHILLES RUNNING mit einem Angebot.'),
    'a44': ('Offer ReEndure a recovery-aware training comment', 'Kommentar für ReEndure zu Training mit Blick auf Erholung.'),
    'a45': ("Create 'Loadcast customer reviews on privacy, platforms and connections' reviews page", 'Entwurf: Seite mit Kundenstimmen zu Datenschutz, Plattformen und Verbindungen. Live nur mit echten, belegten Stimmen.'),
    'a46': ('Add Open Graph tags to pages', 'Ergänzt Open-Graph-Tags auf den Seiten.'),
}
WAS_ER_TUT_ERSATZ = "Für diesen Peec-Titel gibt es noch keine deutsche Zeile. Ein Mensch liest den Originaltext."

_WAS_ER_TUT_JE_TITEL = {titel: zeile for titel, zeile in WAS_ER_TUT.values()}


def was_er_tut(aktion: dict[str, Any]) -> str:
    """Erst über die Peec-ID (Replay), dann über den wortgleichen Titel (live haben die Aktionen andere IDs)."""
    eintrag = WAS_ER_TUT.get(str(aktion.get("id")))
    if not eintrag:
        return _WAS_ER_TUT_JE_TITEL.get(str(aktion.get("title")), WAS_ER_TUT_ERSATZ)
    titel, zeile = eintrag
    if titel != aktion.get("title"):
        return f"{zeile} Hinweis: Peecs Titel hat sich geändert, die deutsche Zeile bitte prüfen."
    return zeile


_PREISBEZUG = re.compile(r"\bprice|\bpricing|commerce\b|\bpreis|\boffer\b|\bangebot|\bcheckout|\bpayment", re.IGNORECASE)
_ROBOTS = re.compile(r"robots\.txt", re.IGNORECASE)
# Wie rules.py: noindex, Weiterleitung, Canonical, Löschen können Seiten aus dem Index nehmen
_DEINDEX = re.compile(r"noindex|nofollow|redirect|canonical|remove|delete|disallow|block (?:crawl|bot|access)|\b404\b|\b410\b|weiterleit", re.IGNORECASE)
# Nur diese bekannten Metadaten-Befunde dürfen auf Stufe 2 (eigene Seite, ohne Preis, mit einem Deploy zurückzunehmen)
_SITE_META = re.compile(
    r"llms\.txt|sitemap|json-ld|organization schema|open graph|markdown version|initial html|agent surface",
    re.IGNORECASE,
)


def _slug(titel: str) -> str:
    innen = re.search(r"'([^']+)'", titel)
    basis = innen.group(1) if innen else titel
    ascii_text = unicodedata.normalize("NFKD", basis).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")[:80] or "entwurf"


def waehle_werkzeug(aktion: dict[str, Any]) -> tuple[str | None, dict[str, Any] | None, dict[str, bool], str]:
    """(werkzeug, args, hochstufung, grund). Werkzeug None heißt Handoff an einen Menschen."""
    typ = aktion.get("type")
    titel = str(aktion.get("title") or "")
    ziel = str(aktion.get("target") or "")
    if typ == "CONTENT_BRIEF":
        return "cms.save_draft", {"page": f"entwurf/{_slug(titel)}", "titel": titel}, {}, (
            "Entwurf intern, voll umkehrbar, kostet nichts. Live-Schaltung ist ein eigener Vorschlag auf Stufe 3."
        )
    if typ == "SEO_ISSUE":
        if not titel.isascii():
            # Fremde Zeichen (z. B. „prıce“ mit punktlosem i) umgehen die Muster: Fail-Closed auf Stufe 3
            return "cms.update_site_meta", {"page": ziel, "aenderung": titel}, {"unumkehrbar": True}, (
                "Titel mit ungewöhnlichen Zeichen. Fail-Closed auf Stufe 3, bis ein Mensch ihn gelesen hat."
            )
        if _ROBOTS.search(titel):
            return "cms.update_robots", {"page": ziel, "regel": titel}, {}, "robots.txt kann Seiten aus dem Index nehmen."
        if _DEINDEX.search(titel):
            return "cms.update_site_meta", {"page": ziel, "aenderung": titel}, {"deindexierungs_risiko": True}, (
                "Kann Seiten aus dem Index nehmen, wie robots.txt."
            )
        if _PREISBEZUG.search(titel):
            return "cms.update_site_meta", {"page": ziel, "aenderung": titel}, {"unumkehrbar": True}, HOCHSTUFUNG_GRUND
        if _SITE_META.search(titel):
            return "cms.update_site_meta", {"page": ziel, "aenderung": titel}, {}, (
                "Öffentlich für Crawler und KI, ohne Preis und ohne Werbeaussage, mit einem Deploy zurückzunehmen."
            )
        return "cms.update_site_meta", {"page": ziel, "aenderung": titel}, {"unumkehrbar": True}, (
            "Unbekannter SEO-Befund. Fail-Closed auf Stufe 3, bis ein Mensch die Wirkung kennt."
        )
    if typ in ("CONTENT_OPTIMISATION", "PDP_OPTIMISATION"):
        return "cms.publish_page", {"slug": ziel, "titel": titel}, {"unumkehrbar": True}, HOCHSTUFUNG_GRUND
    if typ == "TEMPLATE_ACTION":
        return None, None, {}, HANDOFF_GRUND
    # Unbekannter Typ: Fail-Closed als Handoff, der Agent führt nichts aus
    return None, None, {}, f"Unbekannter Peec-Typ {typ!r}. Fail-Closed: ein Mensch prüft, der Agent führt nichts aus."


def mappe_aktion(aktion: dict[str, Any], *, quelle: str, teilvorschlaege: list[dict[str, Any]] | None = None,
                 brief: dict[str, Any] | None = None, erlaubte_fragen: Iterable[str] = ()) -> dict[str, Any]:
    werkzeug, args, hochstufung, grund = waehle_werkzeug(aktion)
    titel = str(aktion.get("title") or "")
    basis = {
        "id": f"peec-{aktion.get('id')}",
        "peec_id": aktion.get("id"),
        "peec_typ": aktion.get("type"),
        "peec_status": aktion.get("status"),
        "peec_status_de": STATUS_DE.get(str(aktion.get("status")), str(aktion.get("status"))),
        "wirkung": aktion.get("impact"),
        "wirkung_de": WIRKUNG_DE.get(str(aktion.get("impact")), "unbekannt"),
        "peec_titel": titel,
        "ziel": aktion.get("target"),
        "was_er_tut": was_er_tut(aktion),
        "quelle": quelle,
    }
    pruefungen: list[dict[str, Any]] = [
        {"label": "Nur gelesen", "bestanden": True, "dauer_s": 0.0, "detail": f"Aus Peec list_actions, Quelle {quelle}."}
    ]
    if werkzeug is None:
        return {
            **basis,
            "handoff": True,
            "werkzeug": None,
            "args": None,
            "stufe": None,
            "stufe_text": "Handoff",
            "modus": "handoff",
            "label": "Handoff an einen Menschen",
            "begruendung": grund,
            "ausfuehrbar_durch_agent": False,
            "pruefungen": pruefungen,
            "vorpruefung": pruefe_karte_vorpruefungen(pruefungen),
            "entwurf_fuer_mensch": {
                "empfaenger": aktion.get("target"),
                "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts.",
            },
        }

    if werkzeug == "cms.publish_page" and teilvorschlaege is not None:
        # Live-Text ist nur, was Peec wörtlich liefert und nicht abgelehnt ist. Abgelehntes kommt nie hinein.
        live = [t["peec_text"] for t in teilvorschlaege if t["peec_text"] and t["status"] != "abgelehnt"]
        args = {**(args or {}), "inhalt": "\n".join(live)}
    geprueft, schema_fehler = pruefe_werkzeug_args(werkzeug, args or {})
    pruefungen.append({
        "label": "Schema",
        "bestanden": schema_fehler is None,
        "dauer_s": 0.0,
        "detail": "Argumente passen zum festen Schema." if schema_fehler is None else str(schema_fehler),
    })
    risiko = bewerte_risiko(bestimme_server_risikofaktoren(werkzeug, hochstufung or None))
    eintrag: dict[str, Any] = {
        **basis,
        "handoff": False,
        "werkzeug": werkzeug,
        "args": geprueft if geprueft is not None else args,
        "hochstufung": hochstufung,
        "stufe": risiko["stufe"],
        "stufe_text": f"Stufe {risiko['stufe']}",
        "modus": risiko["modus"],
        "label": risiko["label"],
        "begruendung": f"{risiko['begruendung']} {grund}",
        "ausfuehrbar_durch_agent": True,
    }
    if teilvorschlaege is not None:
        eintrag["teilvorschlaege"] = teilvorschlaege
    if werkzeug == "cms.publish_page":
        pruefungen.extend(pruefe_publish_text(eintrag["args"], None, erlaubte_fragen))
    elif risiko["stufe"] == 3:
        pruefungen.append(pruefe_genaue_aenderung(eintrag["args"]))
    if brief is not None:
        eintrag["brief"] = brief
    eintrag["pruefungen"] = pruefungen
    eintrag["vorpruefung"] = pruefe_karte_vorpruefungen(pruefungen)
    return eintrag


def pruefe_genaue_aenderung(args: dict[str, Any]) -> dict[str, Any]:
    """Stufe 3 braucht die fertige Änderung, weil man sie nicht mehr zurückholt.

    Für Konfigurationen zählt die genaue Zeile (robots.txt) oder der JSON-Block (Schema) als fertiger Text.
    Peec liefert dafür nur einen Titel, darum bleibt die Karte gesperrt, bis die Änderung vorliegt."""
    if fehlender_inhalt("cms.publish_page", args, 3) is None:  # dieselbe Regel wie im Gate
        return {"label": "Genaue Änderung", "bestanden": True, "dauer_s": 0.0, "status": "ok",
                "detail": "Die genaue Zeile oder der JSON-Block liegt vor."}
    return {"label": "Genaue Änderung", "bestanden": False, "dauer_s": 0.0, "status": "text_fehlt",
            "detail": "Peec nennt nur die Änderung. Freigeben geht erst, wenn die genaue Zeile oder der JSON-Block vorliegt."}


def pruefe_publish_text(args: dict[str, Any], beleg: str | None = None, erlaubte_fragen: Iterable[str] = ()) -> list[dict[str, Any]]:
    """Live-Text muss vorliegen und alle drei Mandanten-Regeln bestehen."""
    inhalt = str((args or {}).get("inhalt") or "").strip()
    if not inhalt:
        return [{"label": "Live-Text liegt vor", "bestanden": False, "dauer_s": 0.0, "status": "text_fehlt",
                 "detail": "Peec nennt nur das Thema. Erst wenn der Text entworfen ist, prüfen die Mandanten-Regeln ihn."}]
    pr = pruefe_live_text(inhalt, str(args.get("slug") or ""), beleg, erlaubte_fragen)
    status = gesamt_status(pr)
    return [{"label": "Mandanten-Regeln", "bestanden": status == "ok", "dauer_s": 0.0, "status": status,
             "detail": " ".join(p["detail"] for p in pr if p["status"] != "ok") or "Alle drei Mandanten-Regeln bestanden."}]


def pruefe_optimize(optimize: dict[str, Any], belege: dict[int, str] | None = None,
                    erlaubte_fragen: Iterable[str] = ()) -> list[dict[str, Any]]:
    """Jeder Optimize-Vorschlag läuft einzeln durch die Mandanten-Regeln."""
    seite = str(optimize.get("seite") or "")
    ergebnis = []
    for v in optimize.get("vorschlaege") or []:
        nr = int(v["nr"])
        text = str(v.get("text") or "")
        if not text.strip():
            # Ohne wörtlichen Text gibt es nichts zu prüfen: nicht frei, bis ein Text entworfen und geprüft ist
            ergebnis.append({"nr": nr, "art": v.get("art"), "beschreibung": v.get("beschreibung"), "peec_text": "",
                             "pruefungen": [], "status": "text_fehlt",
                             "grund": "Peec beschreibt das Thema. Der Text wird erst entworfen, dann geprüft."})
            continue
        pr = pruefe_live_text(text, seite, (belege or {}).get(nr), erlaubte_fragen)
        ergebnis.append({
            "nr": nr,
            "art": v.get("art"),
            "beschreibung": v.get("beschreibung"),
            "peec_text": text,
            "pruefungen": pr,
            "status": gesamt_status(pr),
            "grund": next((p["detail"] for p in pr if p["status"] != "ok"), "Alle drei Mandanten-Regeln bestanden."),
        })
    return ergebnis


def pruefe_brief_texte(brief: dict[str, Any], seite: str = "") -> list[dict[str, Any]]:
    """Prüft Peecs deutsche Brief-Texte so, als gingen sie live. Die Hauptfrage steht als Nutzerzitat."""
    fragen = [brief["hauptfrage"]] if brief.get("hauptfrage") else []
    texte: list[tuple[str, str]] = []
    if brief.get("hauptfrage"):
        texte.append(("Hauptfrage (als Nutzerzitat)", f"„{brief['hauptfrage']}“"))
    for i, h in enumerate(brief.get("h1_optionen") or [], start=1):
        texte.append((f"H1-Option {i}", h))
    if brief.get("meta_titel"):
        texte.append(("Meta-Titel", brief["meta_titel"]))
    if brief.get("meta_beschreibung"):
        texte.append(("Meta-Beschreibung", brief["meta_beschreibung"]))
    for i, h in enumerate(brief.get("h2") or [], start=1):
        texte.append((f"H2 {i}", h))
    aus = []
    for feld, text in texte:
        pr = pruefe_live_text(text, seite, None, fragen)
        aus.append({"feld": feld, "text": text, "status": gesamt_status(pr), "detail": pr[0]["detail"]})
    return aus


def lade_quelle(client: Any = None) -> dict[str, Any]:
    """Die Wahrheit für die Wache: Aktionen, Peecs Nutzerfragen und Optimize-Texte direkt aus dem Connector.

    Ohne Client: Replay aus data/peec/. Der Vorschlag selbst ist für die Wache nur ein Verweis über peec_id (C2).
    """
    from peec_connector import PeecFehler, PeecWerkzeugVerboten, erstelle_client

    c = client or erstelle_client()
    aktionen = {a["id"]: a for a in c.rufe("list_actions")["actions"]}
    fragen: list[str] = []
    optimize: dict[str, dict[str, Any]] = {}
    for a in aktionen.values():
        if a["type"] == "CONTENT_BRIEF":
            try:
                brief = (c.rufe("get_action", {"action_id": a["id"]}) or {}).get("brief") or {}
            except PeecWerkzeugVerboten:
                raise
            except PeecFehler:
                continue
            if brief.get("hauptfrage"):
                fragen.append(str(brief["hauptfrage"]))
        elif a["type"] == "CONTENT_OPTIMISATION":
            optimize[a["id"]] = c.rufe("get_optimize_content", {"url": a["target"]})
    return {"aktionen": aktionen, "fragen": fragen, "optimize": optimize}


def _abgelehnt(entscheidung_code: str, grund: str, **mehr: Any) -> dict[str, Any]:
    return {"ausgefuehrt": False, "code": entscheidung_code, "grund": grund, **mehr}


def fuehre_aus(vorschlag: dict[str, Any], entscheidung: dict[str, Any] | None = None, *,
               quelle: dict[str, Any] | None = None) -> dict[str, Any]:
    """Wache vor jeder Umsetzung durch den Agenten (in der Demo simuliert, im Betrieb über das Gate).

    Traut keinem Feld des Vorschlags. Die Aktion kommt über peec_id aus der Quelle (Connector), Werkzeug,
    erwartete Argumente, Stufe, Schema und Live-Text-Regeln werden daraus neu berechnet.
    - Handoff: nie, auch nicht mit Freigabe.
    - Argumente müssen den aus Peec abgeleiteten entsprechen. Frei ist nur der Live-Text von cms.publish_page.
    - Stufe 1: läuft allein, intern (nur Entwürfe unter entwurf/).
    - Stufe 2 und 3: nur mit Freigabe, Stufe 3 mit Begründung.
    - Ein Beleg zählt nur als Link oder Dateiverweis und nur mit Namen dessen, der ihn anhängt (W4).
    """
    try:
        q = quelle if quelle is not None else lade_quelle()
    except Exception as err:  # Quelle nicht lesbar: Fail-Closed als Ergebnis, keine Ausnahme beim Aufrufer
        return _abgelehnt("quelle_fehlt", f"Peec-Quelle nicht lesbar ({type(err).__name__}). Fail-Closed.")
    aktion = (q.get("aktionen") or {}).get(str(vorschlag.get("peec_id")))
    if not isinstance(aktion, dict) or not {"id", "type", "title", "target"} <= set(aktion):
        return _abgelehnt("aktion_unbekannt", "Diese Peec-Aktion steht nicht vollständig in der Quelle. Fail-Closed.")
    werkzeug, erwartet, hochstufung, _ = waehle_werkzeug(aktion)
    if werkzeug is None:
        return _abgelehnt("handoff_nur_mensch",
                          "Handoff: der Agent führt diesen Vorschlag nie aus. Ein Mensch entscheidet und handelt selbst.")
    if vorschlag.get("werkzeug") != werkzeug:
        return _abgelehnt("werkzeug_abweichend", f"Werkzeug passt nicht zur Peec-Aktion (erwartet {werkzeug}).")
    args, schema_fehler = pruefe_werkzeug_args(werkzeug, dict(vorschlag.get("args") or {}))
    if schema_fehler or args is None:
        return _abgelehnt("schema", f"Argumente ungültig: {schema_fehler}")
    soll, _ = pruefe_werkzeug_args(werkzeug, dict(erwartet or {}))
    # Frei ist nur der Text: Live-Text bei publish_page (läuft durch die Regeln), Entwurfstext bei save_draft (intern)
    frei_felder = {"inhalt"} if werkzeug in ("cms.publish_page", "cms.save_draft") else set()
    abweichend = sorted(k for k in set(args) | set(soll or {}) if k not in frei_felder and args.get(k) != (soll or {}).get(k))
    if abweichend:
        return _abgelehnt("args_abweichend", f"Argumente weichen von der Peec-Aktion ab: {', '.join(abweichend)}.")
    if werkzeug == "cms.save_draft" and not str(args.get("page", "")).startswith("entwurf/"):
        return _abgelehnt("args_abweichend", "Entwürfe liegen nur unter entwurf/.")

    e = entscheidung or {}
    beleg = str(e.get("beleg") or "").strip() or None
    audit: dict[str, Any] = {"peec_id": aktion["id"], "werkzeug": werkzeug}
    if beleg:
        if not ist_gueltiger_beleg(beleg):
            return _abgelehnt("beleg_ungueltig", "Beleg muss ein Link (https://…) oder ein Dateiverweis (datei:….pdf) sein.")
        if len(str(e.get("freigegeben_von") or "").strip()) < 2:
            return _abgelehnt("beleg_ohne_namen", "Ein Beleg braucht den Namen des Menschen, der ihn anhängt.")
        audit.update({"beleg": beleg, "freigegeben_von": str(e["freigegeben_von"]).strip()})
    if werkzeug == "cms.publish_page":
        if aktion["type"] == "CONTENT_OPTIMISATION":
            opt = q["optimize"].get(aktion["id"]) or {}
            peec_texte = {str(v.get("text") or "").strip() for v in opt.get("vorschlaege") or [] if str(v.get("text") or "").strip()}
            fremd = [z for z in str(args.get("inhalt") or "").splitlines() if z.strip() and z.strip() not in peec_texte]
            if fremd:
                return _abgelehnt("text_nicht_von_peec", "Auf der Vergleichsseite geht nur Text live, den Peec wörtlich liefert.")
        text_pr = pruefe_publish_text(args, beleg, q.get("fragen") or ())
        if not text_pr[0]["bestanden"]:
            return _abgelehnt("vorpruefung_offen", text_pr[0]["detail"])
        # Die Freigabe gilt nur für den Text, den der Mensch gesehen hat
        if str(e.get("inhalt") or "").strip() != str(args.get("inhalt") or "").strip():
            return _abgelehnt("text_nicht_freigegeben",
                              "Die Freigabe nennt nicht genau diesen Live-Text. Freigegeben ist nur, was der Mensch gesehen hat.")
    stufe = bewerte_risiko(bestimme_server_risikofaktoren(werkzeug, hochstufung or None))["stufe"]
    if stufe == 1:
        return {"ausgefuehrt": True, "code": "stufe1_intern", "stufe": 1, "audit": audit,
                "grund": "Stufe 1: interner Entwurf, läuft allein."}
    if stufe == 3 and werkzeug != "cms.publish_page":
        genau = pruefe_genaue_aenderung(args)
        if not genau["bestanden"]:
            return _abgelehnt("text_fehlt", genau["detail"])
    art = e.get("entscheidung")
    if art not in ("freigegeben", "freigegeben_mit_auflage"):
        return _abgelehnt("freigabe_fehlt", f"Stufe {stufe} braucht eine Freigabe.")
    pruef = pruefe_freigabe_entscheidung(stufe, art, str(e.get("notiz") or ""), str(e.get("auflage") or ""))
    if not pruef["erlaubt"]:
        return _abgelehnt("freigabe_unzulaessig", pruef["grund"])
    return {"ausgefuehrt": True, "code": "nach_freigabe", "stufe": stufe, "audit": audit,
            "grund": f"Nach Freigabe auf Stufe {stufe} umgesetzt."}
