"""Peec misst, der Agent liest, das Cockpit sortiert: erzeugt data/peec-cockpit.json und data/peec-cockpit-data.js.

Aufruf: python peec_pipeline.py
Ohne PEEC_MCP_URL liest der Connector nur data/peec/ (Replay). Jede Zahl im Ergebnis trägt ihre Quelle
(Datei und Feld). Abgeleitete Zählungen (Stufen, Typen) stehen unter "zaehlung" und rechnen nur list_actions nach.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

from peec_connector import ERLAUBTE_WERKZEUGE, PeecFehler, PeecWerkzeugVerboten, erstelle_client
from peec_mapping import MANDANT_ID, WIRKUNG_REIHENFOLGE, mappe_aktion, pruefe_brief_texte, pruefe_optimize
from rules import pruefe_messwert

MARKE = "Loadcast"
DOMAIN = "loadcast.app"
MESSUNG_VON = "2026-11-07"
MESSUNG_BIS = "2026-11-13"
NACHPRUEFUNG_TAGE = (7, 14)
EINORDNUNG_HINWEIS = (
    "Peec liefert nur Messwerte. Der Vergleich gilt nur gegen den eigenen Vorher-Wert. "
    "Er zeigt eine Differenz, keine Ursache."
)
PRUEFUNG_DE = {"page.render_without_javascript": "Inhalt ohne JavaScript"}
KONTROLLE_HINWEIS = (
    "Die Zahlen der anderen Apps gelten für die ganze Woche. "
    "Ob in den letzten Tagen alle öfter genannt wurden, zeigt diese Messung nicht."
)
FRAGEN_GEZEIGT = 4  # so viele der 20 eigenen Fragen zeigt der Bericht, die am häufigsten gelesenen
GRAFIK_HINWEIS = (
    "Die Balkenhöhe ist der Anteil der Antworten mit Nennung, nicht die Rohzahl. Am 07.11. lief jede Frage dreimal, "
    "darum ist der Nenner dort größer. Der 08.11. ist Übergangstag: Er zählt ganz zu vorher, auch nach 13:41."
)
ABLAUF = [
    {"schritt": "Peec misst", "detail": "ChatGPT, Google AI Overview und Gemini, je Frage und Tag."},
    {"schritt": "Agent liest list_actions", "detail": "Nur lesende Werkzeuge, feste Liste."},
    {"schritt": "Cockpit sortiert", "detail": "Stufe 1, 2, 3 oder Handoff, serverseitig aus rules.py."},
    {"schritt": "Mensch gibt frei", "detail": "Stufe 2 ein Klick, Stufe 3 mit Begründung."},
    {"schritt": "Agent setzt um", "detail": "Nur Freigegebenes, nie ein Handoff."},
    {"schritt": "Peec misst nach", "detail": "Dieselben Fragen, dieselben Kanäle."},
    {"schritt": "Nachprüfung", "detail": "Differenz mit Nenner, ohne Urteil."},
]


def _q(datei: str, feld: str) -> str:
    return f"{datei}#{feld}"


def baue_nachpruefung(report: dict[str, Any], readiness: dict[str, Any]) -> dict[str, Any]:
    rd = report["_datei"]
    rr = readiness["_datei"]
    vn = report["vorher_nachher"]
    gl = report["gelesen_aber_nicht_genannt"]
    stichtag = dt.datetime.fromisoformat(report["stichtag"]["zeit"])
    letzter_messtag = max(dt.date.fromisoformat(t["datum"]) for t in report["je_tag"])
    zeitplan = []
    for tage in NACHPRUEFUNG_TAGE:
        faellig = stichtag.date() + dt.timedelta(days=tage)
        gemessen = faellig <= letzter_messtag
        check = pruefe_messwert(None)  # nur genutzt, wenn nicht gemessen: fehlt, nicht 0
        zeitplan.append({
            "tage_nach_freigabe": tage,
            "faellig_am": faellig.isoformat(),
            "faellig_anzeige": faellig.strftime("%d.%m."),
            "status": "gemessen" if gemessen else check["status"],
            "anzeige": "gemessen" if gemessen else check["anzeige"],
            "grund": (
                f"Fällig nach dem letzten Messtag am {letzter_messtag.strftime('%d.%m.')} "
                "Der Peec-Test ist gekündigt. Der Wert fehlt, er ist nicht 0."
            ) if not gemessen else "Im Messzeitraum.",
        })
    return {
        "zeitraum": {"von": MESSUNG_VON, "bis": MESSUNG_BIS},
        "was_eine_zeile_ist": report["was_eine_zeile_ist"],
        "stichtag": {**report["stichtag"], "quelle": _q(rd, "stichtag")},
        "je_tag": [{**t, "quelle": _q(rd, f"je_tag[{i}]")} for i, t in enumerate(report["je_tag"])],
        "vorher": {**vn["vorher"], "quelle": _q(rd, "vorher_nachher.vorher")},
        # Lesertest: das Vorher-Fenster enthält den Stichtag. Sauberes Vorher nur aus Tagen vor dem Stichtag-Tag.
        "vorher_ohne_uebergang": {
            "tage": ", ".join(t["tag"] for t in report["je_tag"] if t["datum"] < stichtag.date().isoformat()),
            "genannt": sum(t["genannt"] for t in report["je_tag"] if t["datum"] < stichtag.date().isoformat()),
            "antworten": sum(t["antworten"] for t in report["je_tag"] if t["datum"] < stichtag.date().isoformat()),
            "quelle": _q(rd, "je_tag (Tage vor dem Stichtag)"),
        },
        "kontrolle_hinweis": KONTROLLE_HINWEIS,
        "nachher": {**vn["nachher"], "quelle": _q(rd, "vorher_nachher.nachher")},
        "einordnung_woertlich": vn["einordnung_woertlich"],
        "grafik_hinweis": GRAFIK_HINWEIS,
        "gelesen_gegen_genannt": {
            "gelesen": gl["loadcast_app_gelesen_in_antworten"],
            "genannt": gl["loadcast_genannt"],
            "nenner": gl["nenner"],
            "satz": gl["satz"],
            "quelle": _q(rd, "gelesen_aber_nicht_genannt"),
        },
        # Auswahl nach fester Regel: am häufigsten gelesen, bei Gleichstand seltener genannt, dann seltener zitiert
        "fragen": {
            "gesamt": len(report["unsere20_fragen"]["zeilen"]),
            "zeilen": sorted(report["unsere20_fragen"]["zeilen"],
                             key=lambda f: (-f["gelesen"], f["genannt"], f["zitiert"]))[:FRAGEN_GEZEIGT],
            "quelle": _q(rd, "unsere20_fragen"),
        },
        "mit_namen_in_der_frage": {**report["mit_namen_in_der_frage"], "quelle": _q(rd, "mit_namen_in_der_frage")},
        "marken_anteil": [{**m, "quelle": _q(rd, f"marken_anteil[{i}]")} for i, m in enumerate(report["marken_anteil"])],
        "marken_nenner": report["marken_nenner"],
        "readiness": {
            "stufe": readiness["stufe"],
            "name": readiness["name"],
            "naechste": {**readiness["naechste"],
                          "blockiert_durch_text": PRUEFUNG_DE.get(readiness["naechste"].get("blockiert_durch"), "eine technische Prüfung")},
            "decke": readiness["decke"],
            "stand": readiness["stand"],
            "am_07_11": readiness["am_07_11"],
            "quelle": _q(rr, "stufe"),
        },
        "zeitplan": zeitplan,
        "zeitplan_hinweis": EINORDNUNG_HINWEIS,
    }


def baue_peec_daten(client=None) -> dict[str, Any]:
    client = client or erstelle_client()
    la = client.rufe("list_actions")
    aktionen = la["actions"]
    quelle = la["_datei"] if "_datei" in la else "Peec-MCP live: list_actions"

    briefs: dict[str, dict[str, Any] | None] = {}
    for a in aktionen:
        if a["type"] == "CONTENT_BRIEF":
            try:
                briefs[a["id"]] = client.rufe("get_action", {"action_id": a["id"]})
            except PeecWerkzeugVerboten:
                raise
            except PeecFehler:
                briefs[a["id"]] = None  # fehlt (keine Aufzeichnung oder Peec meldet Fehler), nicht leer

    optimize: dict[str, dict[str, Any]] = {}
    for a in aktionen:
        if a["type"] == "CONTENT_OPTIMISATION":
            optimize[a["id"]] = client.rufe("get_optimize_content", {"url": a["target"]})

    report = client.rufe("get_brand_report", {"brand": MARKE, "von": MESSUNG_VON, "bis": MESSUNG_BIS})
    readiness = client.rufe("get_readiness", {"domain": DOMAIN})
    report.setdefault("_datei", "Peec-MCP live: get_brand_report")
    readiness.setdefault("_datei", "Peec-MCP live: get_readiness")

    # Nur diese Fragen dürfen als Nutzerzitat im Live-Text stehen (W3)
    fragen = [str(d["brief"]["hauptfrage"]) for d in briefs.values()
              if d and isinstance(d.get("brief"), dict) and d["brief"].get("hauptfrage")]

    vorschlaege = []
    for a in aktionen:
        teil = pruefe_optimize(optimize[a["id"]], None, fragen) if a["id"] in optimize else None
        detail = briefs.get(a["id"])
        brief = None
        if detail and isinstance(detail.get("brief"), dict):
            b = detail["brief"]
            brief = {**b, "texte_geprueft": pruefe_brief_texte(b), "quelle": detail.get("_datei", "Peec-MCP live: get_action")}
        elif a["type"] == "CONTENT_BRIEF":
            brief = {"fehlt": True}
        vorschlaege.append(mappe_aktion(a, quelle=quelle, teilvorschlaege=teil, brief=brief, erlaubte_fragen=fragen))

    rang = {w: i for i, w in enumerate(WIRKUNG_REIHENFOLGE)}
    gruppen = [
        {"schluessel": "stufe3", "titel": "Stufe 3, Ja mit Begründung", "offen": True,
         "untertitel": "robots.txt, Live-Text und Preisdaten. Was einmal von KI gelesen ist, holt kein Deploy zurück."},
        {"schluessel": "stufe2", "titel": "Stufe 2, ein Klick", "offen": True,
         "untertitel": "Technik an der eigenen Seite. Öffentlich für Crawler und KI, ohne Preis und ohne Werbeaussage, mit einem Deploy zurückzunehmen."},
        {"schluessel": "schon_live", "titel": "Schon live, wird nachgemessen", "offen": False,
         "untertitel": "Laut Peec umgesetzt oder angenommen. Keine Freigabe nötig, die Nachprüfung oben misst ihre Wirkung."},
        {"schluessel": "stufe1", "titel": "Stufe 1, läuft allein", "offen": False,
         "untertitel": "Interne Entwürfe. Erscheinen im Sammelbericht, live geht keiner ohne eigene Freigabe."},
        {"schluessel": "handoff", "titel": "Macht ein Mensch", "offen": False,
         "untertitel": "Pitches und Antworten im Namen von Loadcast. Der Agent führt sie nie aus, auch nicht nach Freigabe."},
    ]

    def gruppe(v: dict[str, Any]) -> str:
        if v["handoff"]:
            return "handoff"
        if v["peec_status"] in ("COMPLETED", "ACCEPTED"):
            return "schon_live"
        return f"stufe{v['stufe']}"

    for g in gruppen:
        g["ids"] = [v["id"] for v in sorted(
            (v for v in vorschlaege if gruppe(v) == g["schluessel"]),
            key=lambda v: (rang.get(v["wirkung"], 99), v["peec_id"]),
        )]

    zaehlung = {
        "gesamt": len(vorschlaege),
        "stufe_1": sum(1 for v in vorschlaege if v["stufe"] == 1),
        "stufe_2": sum(1 for v in vorschlaege if v["stufe"] == 2),
        "stufe_3": sum(1 for v in vorschlaege if v["stufe"] == 3),
        "handoff": sum(1 for v in vorschlaege if v["handoff"]),
        "je_typ": {t: sum(1 for a in aktionen if a["type"] == t) for t in sorted({a["type"] for a in aktionen})},
        "laut_peec_umgesetzt": sum(1 for a in aktionen if a["status"] in ("COMPLETED", "ACCEPTED")),
    }
    zaehlung["brauchen_freigabe"] = sum(1 for v in vorschlaege if gruppe(v) in ("stufe2", "stufe3"))

    # Heute zuerst (Runde 17.12. c): was ein Ja braucht, nach Peecs Wirkung, bei Gleichstand höhere Stufe zuerst.
    # Keine eigene Gewichtung, nur Peecs Feld "impact" und unsere Stufe. test_peec rechnet die Reihenfolge nach.
    heute_zuerst = [
        {"id": v["id"], "grund": f"Wirkung laut Peec {v['wirkung_de']}, Stufe {v['stufe']}"
                                  + (", braucht eine Begründung" if v["stufe"] == 3 else ", ein Klick")}
        for v in sorted((v for v in vorschlaege if gruppe(v) in ("stufe2", "stufe3")),
                        key=lambda v: (rang.get(v["wirkung"], 99), -v["stufe"], v["peec_id"]))
    ]

    opt_id = next(iter(optimize), None)
    return {
        "meta": {
            "fall": "KI-Sichtbarkeit",
            "mandant": MARKE,
            "mandant_id": MANDANT_ID,
            "untertitel": "Eigene App, echte Peec-Messung 07. bis 13.11.2026",
            "modus": client.modus,
            "modus_text": "Replay der aufgezeichneten Peec-Antworten" if client.modus == "replay" else "Live gegen den Peec-MCP",
            "quelle": la.get("quelle", ""),
            "aufrufe": [{"werkzeug": c["werkzeug"], "arguments": c["arguments"], "modus": c["modus"]} for c in client.aufrufe],
            "erlaubte_werkzeuge": sorted(ERLAUBTE_WERKZEUGE),
        },
        "ablauf": ABLAUF,
        "zaehlung": zaehlung,
        "gruppen": gruppen,
        "heute_zuerst": heute_zuerst,
        "vorschlaege": vorschlaege,
        "optimize": {
            "aktion_id": f"peec-{opt_id}" if opt_id else None,
            "seite": optimize[opt_id]["seite"] if opt_id else None,
            "wirkung": optimize[opt_id]["wirkung"] if opt_id else None,
            "eigene_grenzen": optimize[opt_id].get("eigene_grenzen", {}) if opt_id else {},
            "quelle": optimize[opt_id].get("_datei") if opt_id else None,
        },
        "nachpruefung": baue_nachpruefung(report, readiness),
    }


def main() -> int:
    basis = Path(__file__).resolve().parent
    daten = baue_peec_daten()
    text = json.dumps(daten, ensure_ascii=False, indent=2) + "\n"
    (basis / "data" / "peec-cockpit.json").write_text(text, encoding="utf-8")
    (basis / "data" / "peec-cockpit-data.js").write_text(
        "// Automatisch erzeugt von peec_pipeline.py (Fallback für lokales file://-Öffnen)\n"
        f"window.PEEC_DATA = {text.strip()};\n",
        encoding="utf-8",
    )
    z = daten["zaehlung"]
    print(f"OK ({daten['meta']['modus']}): {z['gesamt']} Peec-Aktionen, Stufe 1: {z['stufe_1']}, Stufe 2: {z['stufe_2']}, "
          f"Stufe 3: {z['stufe_3']}, Handoff: {z['handoff']}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
