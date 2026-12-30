"""Führt alle Testreihen je als eigenen Prozess aus und schreibt Ergebnis und Exit-Code nach data/testlauf-data.js.

Aufruf: python testlauf.py
        python testlauf.py --zahlen  (führt nichts aus, vergleicht nur, ob README, TECHNIK.md, CI und beide Aufzeichnungen dieselben Zahlen nennen,
                                 ob jeder Text die Grenzen aus dem Code nennt und ob eine Liste beim Erweitern vergessen wurde)
Die Architektur-Ansicht zeigt nur, was in dieser Datei steht. Keine Zahl wird von Hand eingetragen.
Exit 0 nur, wenn alle Reihen mit Exit 0 enden.
"""

from __future__ import annotations

import datetime as dt
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import daten

HIER = Path(__file__).resolve().parent
REIHEN = ("eval_check.py", "demo_connector.py", "test_mcp_proxy.py", "test_review_funde.py", "test_sperre.py", "test_protokoll.py", "test_ausgang.py", "test_peec.py", "test_grenzen.py", "test_angriffe.py", "test_luecken.py", "test_pruefer.py", "test_not_aus.py", "test_fremdpruefer.py", "test_offene_punkte.py", "test_behauptungen.py", "test_live_knoepfe.py", "test_probelauf.py", "test_eingaenge.py", "test_fliesstext.py", "test_technikpruefer.py", "test_zufall.py", "test_varianten.py")
ERGEBNIS = re.compile(r"(\d+)/(\d+)")
# Grenzen, die im Code einmal stehen und in Texten von Hand. Je Zeile: Name der Konstante, wie die Texte sie nennen, wie viele
# Textstellen die Suche findet. § steht für die Zahl, als Ziffern oder Wort. Weicht die Anzahl ab, kam ein Satz dazu oder ist
# umformuliert: ansehen, dann hier ändern. Historische Sätze („Version 1 hatte 17 Prüffälle“) passen mit Absicht nicht.
WORTE = {"einer": 1, "ein": 1, "zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10,
         "elf": 11, "zwölf": 12, "fünfzehn": 15, "zwanzig": 20, "dreißig": 30, "vierzig": 40, "fünfzig": 50}
ZAHL = r"(\d+(?:[._]\d{3})*|(?i:" + "|".join(sorted(WORTE, key=len, reverse=True)) + r")\b)"
TEXTSTELLEN = (
    # Andere Zahlen (20 Euro, 20 Millisekunden, 49 Fälle in eval_check.py) passen nicht.
    ("PROBELAUF_FAELLE", r"§ (?:(?:solche|neuen|fehlerfreien?|sauberen?|verschiedenen|jüngsten|übereinstimmenden) )+(?:Fällen?|Klicks|Entscheidungen)"
                         r"|§ Fällen?,? (?:die ein Mensch|ohne Abweichung|mit deiner Entscheidung)|sind § Fälle\b"
                         r"|§ (?:Mal ohne Fehler|Läufe im Probelauf|Entwürfe, die sich nur im Seitennamen)"
                         r"|§(?: von |/)§ (?:Übereinstimmungen|Treffern|im Probelauf|ohne Abweichung|ohne Fehler|bestätigt)", 34),
    ("UNKNOWN_FRIST_SEK", r"§ Minuten(?= steht der Vorgang| entscheidet|, weil ein Lese-Abgleich|\) vorbei)", 4),
    ("ABGLEICH_MINDESTWARTE_SEK", r"(?:Mindestwartezeit \(|(?:frühestens|erst) nach |(?:den|die) )§ Minuten|§ Minuten(?=, weil ein Aufruf)", 7),
    ("WORKER_WARTEN_SEK", r"der Worker selbst wartet \(§ Sekunden\)", 1),
    ("LAEUFT_NOCH_AB_SEK", r"nach § Sekunden „Läuft", 1),
    ("STICHPROBE_BLOCK", r"[Ee]iner von § wird ausgelost|aus je § Fällen|die nächsten § durch", 3),
    ("MAX_OFFENE_VORSCHLAEGE", r"§ harmlose Vorschläge|die § Plätze|[Aa]b § (?:offenen Vorschlägen|antwortet)|schon § offene Vorschläge für|unter §\. So bleiben", 7),
    ("MAX_OFFENE_VORSCHLAEGE + 1", r"Nummer §\b", 3),
    ("MAX_OFFENE_JE_AGENT", r"schon ab § \(`MAX_OFFENE_JE_AGENT|oder § offene dieses Agenten|ab § offenen eines Agenten", 3),
    ("MAX_OFFENE_VORSCHLAEGE - MAX_OFFENE_JE_AGENT", r"andere Agenten mindestens § Plätze", 1),
    ("RATE_LIMIT_PRO_MINUTE + 1", r"ab dem §\. kommt 429", 1),
    ("RATE_LIMIT_PRO_MINUTE", r"Rate-Limit von § je Minute|schon § Vorschläge dieses|ab § Vorschlägen pro Minute|ersten § kommen durch|§ statt \d+, weil die", 5),
    ("RUECKBLICK_NACH_SEK", r"nach § Tagen „Hat|§ Tage nach einem Ja", 2),
    ("ZEITLIMIT_SEKUNDEN", r"(?:länger als|zusammen) § Sekunden", 2),
    ("MAX_VERSUCHE", r"§ Versuche(?=, zusammen| sind)", 2),
    ("MAX_AUFRUFE", r"(?:der|[Mm]ehr als) § (?:Modell-)?Aufrufen?", 2),
    ("MAX_JE_AGENT", r"(?:seine|höchstens) § (?:Modell-Aufrufe|der \d)", 2),
    ("BUDGET_MAX_EUR", r"(?:Tagesbudget über|hält es bei höchstens) §\s(?:EUR|€)", 2),
    ("MAX_BEHAUPTUNGEN", r'"maxItems": §', 1),
    ("FELD_MAX_LAENGE begruendung", r'"maxLength": §', 1),
    ("FELD_MAX_LAENGE notiz", r'maxlength="§"', 6),
    ("MIN_TTL_SEKUNDEN", r'"minimum": §|zwischen § und \d+ Sekunden', 2),
    ("MAX_TTL_SEKUNDEN", r'"maximum": §|zwischen \d+ und § Sekunden', 2),
    ("pruefe_begruendung mindest", r"(?:mindestens|mind\.) § (?:sichtbare )?Zeichen|(?:notiz|value\.trim\(\)|\bt)\.length (?:<|>=) §\b"
                                     r"|§ Zeichen und drei verschiedene", 14),
    ("pruefe_ads_budget_cooldown mindest_stunden", r"(?:alle|Pause von|mehr als|innerhalb von|bis zu) § Stunden(?! am)|§ Stunden (?:Pause|bei Google)"
                                                   r"|§ ?h-(?:Google-Ads-)?Cooldown|§-Stunden-Cooldown|(?:stunden_her, |mindest_stunden=)(\d+)\.0", 13),
    ("ABWEISUNGEN_PRO_MINUTE", r"höchstens § Zeilen pro Minute", 1),
    ("eval_check.py Fälle", r'Gates \(§/§\)|Die § Regeltests|durch § automatische|"prueffaelle_anzahl": §|prueffaelle_anzahl\) \|\| §|alle § Prüffälle|prüft § Fälle', 14),
    ("Testreihen", r"(?:die|alle) § (?:Python-)?Testreihen", 2),
    ("AUSSAGEN", r"§ Aussagen(?!\w)(?=:| über)", 2),
)
DURCHSUCHT = ("*.md", "docs/*.md", "index.html", ".github/workflows/ci.yml", "generate_data.py", "stufe1_historie.py", "gate_core.py",
              "gate_server.py", "rules.py", "mcp_gate_proxy.py", "fliesstext_pruefer.py")


def grenzen_aus_dem_code(eval_faelle: int) -> dict[str, int]:
    import inspect

    import fliesstext_pruefer as fp
    import gate_core as core
    import gate_server
    import protokoll
    import rules

    def standard(funktion, name: str) -> int:
        return int(inspect.signature(funktion).parameters[name].default)
    werte = {n: getattr(m, n) for m, namen in (
        (core, ("PROBELAUF_FAELLE", "STICHPROBE_BLOCK", "MAX_OFFENE_VORSCHLAEGE", "MAX_OFFENE_JE_AGENT", "RATE_LIMIT_PRO_MINUTE",
                "MIN_TTL_SEKUNDEN", "MAX_TTL_SEKUNDEN")),
        (gate_server, ("WORKER_WARTEN_SEK", "LAEUFT_NOCH_AB_SEK")),
        (fp, ("ZEITLIMIT_SEKUNDEN", "MAX_VERSUCHE", "MAX_AUFRUFE", "MAX_JE_AGENT")),
        (rules, ("BUDGET_MAX_EUR", "MAX_BEHAUPTUNGEN")),
        (protokoll, ("ABWEISUNGEN_PRO_MINUTE",)),
    ) for n in namen}
    return werte | {
        "UNKNOWN_FRIST_SEK": core.UNKNOWN_FRIST_SEK / 60, "ABGLEICH_MINDESTWARTE_SEK": core.ABGLEICH_MINDESTWARTE_SEK / 60,
        "RUECKBLICK_NACH_SEK": core.RUECKBLICK_NACH_SEK / 86_400, "MAX_OFFENE_VORSCHLAEGE + 1": core.MAX_OFFENE_VORSCHLAEGE + 1,
        "MAX_OFFENE_VORSCHLAEGE - MAX_OFFENE_JE_AGENT": core.MAX_OFFENE_VORSCHLAEGE - core.MAX_OFFENE_JE_AGENT,
        "RATE_LIMIT_PRO_MINUTE + 1": core.RATE_LIMIT_PRO_MINUTE + 1,
        "FELD_MAX_LAENGE begruendung": rules.FELD_MAX_LAENGE["begruendung"], "FELD_MAX_LAENGE notiz": rules.FELD_MAX_LAENGE["notiz"],
        "pruefe_begruendung mindest": standard(rules.pruefe_begruendung, "mindest"),
        "pruefe_ads_budget_cooldown mindest_stunden": standard(rules.pruefe_ads_budget_cooldown, "mindest_stunden"),
        "eval_check.py Fälle": eval_faelle, "Testreihen": len(REIHEN), "AUSSAGEN": len(rules.AUSSAGEN),
    }


def als_zahl(text: str) -> int:
    return WORTE.get(text.lower()) or int(text.replace(".", "").replace("_", ""))


def zahlen_im_text(werte: dict[str, int]) -> tuple[list[str], list[str]]:
    """Sucht jede Stelle, an der ein Text eine Grenze nennt. Gibt die Zeilen mit anderer Zahl und die abweichenden Anzahlen zurück."""
    dateien = [(d.relative_to(HIER), d.read_text(encoding="utf-8").splitlines()) for muster in DURCHSUCHT for d in sorted(HIER.glob(muster))]
    falsch, anzahl = [], []
    for name, muster, erwartet in TEXTSTELLEN:
        suche, stellen = re.compile(muster.replace("§", ZAHL)), 0
        for datei, zeilen in dateien:
            for nummer, zeile in enumerate(zeilen, 1):
                for treffer in suche.finditer(zeile):
                    stellen += 1
                    if {als_zahl(z) for z in treffer.groups() if z} != {werte[name]}:
                        falsch.append(f"{datei}:{nummer} sagt „{treffer.group(0)}“, {name} ergibt {werte[name]:g}")
        if stellen != erwartet:
            anzahl.append(f"{name}: die Suche erwartet {erwartet} Textstellen, gefunden sind {stellen}")
    return falsch, anzahl


# Beide Listen sagen mit Absicht „braucht es hier nicht“. Ein neues Werkzeug steht in keiner und muss sich erklären.
NUR_PROTOKOLLIERT = {"cms.update_robots", "cms.publish_page", "reporting.send_client_report", "cms.save_draft", "qa.mark_draft_links", "cms.update_site_meta"}
OHNE_TEXT_ZUM_LESEN = {"google_ads.set_budget", "google_ads.pause_campaign", "reporting.send_client_report"}


def wege_ins_ziel() -> list[str]:
    """Geht mit jedem Werkzeug mit Zielsystem den ganzen Weg an einem Wegwerf-Gate: Trockenlauf, Schreiben, Lese-Abgleich, Rückblick.
    Fehlt ein Schritt, fällt er hier auf und nicht erst an einer echten Kampagne (30.12.)."""
    import gate_core as core
    import rules

    fehler = []
    with tempfile.TemporaryDirectory(prefix="wege-", ignore_cleanup_errors=True) as t:
        for name in core.WERKZEUGE_MIT_ZIEL:
            gate = core.FreigabeGate(db_pfad=Path(t) / f"{name}.sqlite", audit_pfad=Path(t) / f"{name}.jsonl")
            with gate._connect() as conn:
                conn.execute("UPDATE target_state SET state_json = json_set(state_json, '$.campaign_status', 'PAUSED') WHERE resource_key LIKE '%:winter-spa-tirol'")
            geaendert = False
            for kampagne in ("skiurlaub-tirol", "winter-spa-tirol", "gibt-es-nicht"):  # läuft, ist pausiert, gibt es nicht
                args = {f: 90 if typ is int else kampagne for f, (typ, _) in rules.WERKZEUG_ARG_SCHEMA[name].items()}
                vorher = gate.lese_ziel_zustand("alpenblick-hotel", kampagne)
                if not gate._trockenlauf(name, vorher, args)["validate_only_ok"]:
                    continue
                if vorher["campaign_status"] == "NEW" and name != "google_ads.set_budget":  # nur ein Budget legt eine Kampagne an
                    fehler.append(f"{name}: der Trockenlauf lässt eine Kampagne durch, die es nicht gibt (_trockenlauf)")
                    continue
                try:
                    neu = gate._schreibe_simuliertes_ziel(mandant_id="alpenblick-hotel", tool_name=name, args=args, campaign_id=kampagne,
                                                          zustand_vorher=vorher, proposal_id="weg", jetzt_ts=1)
                except core.ZielAbgelehnt as err:
                    fehler.append(f"{name}: {err} (_schreibe_simuliertes_ziel)")
                    break
                if vorher["campaign_status"] == "NEW" and neu["campaign_status"] != "PAUSED":
                    fehler.append(f"{name}: legt eine Kampagne an, die sofort läuft (_schreibe_simuliertes_ziel)")
                if neu == vorher:
                    continue
                geaendert = True
                if gate._lies_abgleich(name, args, vorher, neu) != "angekommen":
                    fehler.append(f"{name}: der Lese-Abgleich erkennt die Änderung nicht (_lies_abgleich)")
                    break
                core.RUECKBLICK_TEXT[name](args, vorher, neu)
            else:
                if not geaendert:
                    fehler.append(f"{name}: schreibt nichts ins Ziel (_schreibe_simuliertes_ziel)")
    return fehler


def vergessene_eintraege() -> list[str]:
    """Listen, die man beim Erweitern vergessen kann, ohne dass eine Testreihe rot wird. Testdateien prüft test_pruefer.py (F)."""
    import gate_core as core
    import mcp_gate_proxy as proxy
    import rules

    def lies(pfad: str) -> str:
        return (HIER / pfad).read_text(encoding="utf-8")

    def schluessel(konstante: str) -> set[str]:
        """Die Namen aus einem Objekt in der Oberfläche von /live."""
        block = re.search(rf"const {konstante} = \{{(.*?)\}};", seite, re.S)
        return set(re.findall(r"(\w+):", block.group(1))) if block else set()
    seite, kern = lies("gate_server.py"), lies("gate_core.py")
    fehler = []
    for name, schema in rules.WERKZEUG_ARG_SCHEMA.items():
        stufe = rules.bewerte_risiko(rules.bestimme_server_risikofaktoren(name))["stufe"]
        oeffentlich = rules.WERKZEUG_RISIKO_TABELLE[name]["oeffentlich_oder_kunde"]
        fehler += [f"{name}: Zahlfeld {f} hat keinen Höchstwert in INT_HOECHSTWERTE" for f, (typ, _) in schema.items()
                   if typ is int and f not in rules.INT_HOECHSTWERTE]
        if oeffentlich and name not in rules.GENAUE_AENDERUNG_WERKZEUGE | OHNE_TEXT_ZUM_LESEN:
            fehler.append(f"{name}: öffentlich, fehlt in GENAUE_AENDERUNG_WERKZEUGE (oder hier in OHNE_TEXT_ZUM_LESEN)")
        if name not in NUR_PROTOKOLLIERT ^ set(core.WERKZEUGE_MIT_ZIEL):
            fehler.append(f"{name}: steht nicht in WERKZEUGE_MIT_ZIEL, wird also nie ausgeführt (sonst hier in NUR_PROTOKOLLIERT eintragen)")
        if stufe == 1 and not rules.pruefe_ziel("", name, {"page": "impressum"}):
            fehler.append(f"{name}: Stufe 1, aber pruefe_ziel lässt jede Seite zu")
    fehler += wege_ins_ziel()
    # Jedes großgeschriebene Wort in Anführungszeichen im Kern ist ein Status, außer diesen.
    status = set(re.findall(r"[\"']([A-Z]{4,}(?:_[A-Z]+)*)[\"']", kern)) - {"COMMIT", "ROLLBACK", "DENY", "ENABLED", "PAUSED", "CONSUMED"}
    beschreibung = next(t["description"] for t in proxy.TOOLS if t["name"] == "check_proposal_status")
    felder = next(t["inputSchema"]["properties"] for t in proxy.TOOLS if t["name"] == "propose_action")
    erfunden = set(re.findall(r'"([\w-]+)"', re.search(r"const ERFUNDEN = new Set\(\[(.*?)\]\)", seite).group(1)))
    for name, fehlt in (
        ("STATUS_TEXT in /live: Status ohne deutschen Namen", status - {"PENDING_APPROVAL"} - schluessel("STATUS_TEXT")),
        ("check_proposal_status erklärt dem Agenten diese Status nicht", {s for s in status if not re.search(rf"\b{s}\b", beschreibung)}),
        ("PRUEF_TEXT in /live: Prüfstand-Zeile ohne deutschen Namen",
         set(re.findall(r'"status": "(\w+)", "text"', lies("rules.py") + kern)) - schluessel("PRUEF_TEXT")),
        ("Felder, die Gate und MCP-Proxy nicht beide kennen", core.PROPOSAL_FELDER ^ set(proxy.ERLAUBTE_PROPOSAL_FELDER)),
        ("Felder, die der MCP-Proxy dem Agenten nicht beschreibt", set(proxy.ERLAUBTE_PROPOSAL_FELDER) ^ set(felder)),
        ("Aussagearten, die Gate und MCP-Proxy nicht beide kennen", set(rules.AUSSAGEN) ^ set(felder["behauptungen"]["items"]["properties"]["aussage"]["enum"])),
        ("Demo-Mandanten ohne „Demo“-Marke in /live", set(core.DEFAULT_ERLAUBTE_MANDANTEN) ^ erfunden),
    ):
        if fehlt:
            fehler.append(f"{name}: {', '.join(sorted(fehlt))}")
    return fehler


def ordnung_der_angriffe(text: str) -> list[str]:
    """Jeder Abschnitt von ANGRIFFE.md steht genau einmal in der Tabelle oben. „Gesperrt“ ohne Rest heißt: kein „Was offen bleibt“."""
    abschnitte = {int(t.split(".", 1)[0]): t for t in text.split("\n## ")[1:]}
    tabelle = {z.split("|")[1].strip(): [int(n) for n in re.findall(r"\d+", z.split("|")[3])] for z in text.splitlines() if z.startswith("| ")}
    tabelle.pop("Wie sicher")
    genannt = sorted(n for nummern in tabelle.values() for n in nummern)
    fehler = [] if genannt == sorted(abschnitte) else [f"Tabelle nennt {genannt}, Abschnitte sind {sorted(abschnitte)}"]
    return fehler + [f"Punkt {n} gilt als gesperrt, hat aber einen Rest" for n in tabelle["Gesperrt"] if "**Was offen bleibt.**" in abschnitte.get(n, "")]


def pruefe_zahlen() -> list[str]:
    """Fund 11 (24.12.): die Aufzeichnung war einen Tag alt und nannte 15 Reihen, das README 18. Gibt jede Abweichung zurück."""
    import mutationstest

    def lies(pfad: str) -> str:
        return (HIER / pfad).read_text(encoding="utf-8")
    fehler = []
    readme, technik, ci = lies("README.md"), lies("docs/TECHNIK.md"), lies(".github/workflows/ci.yml")
    lauf, mut = daten.lies("testlauf"), daten.lies("mutationstest")
    zeilen = {l["befehl"].split()[-1]: l["ergebnis_zeile"] for l in lauf["laeufe"]}
    eval_gesamt = next((l["gesamt"] for l in lauf["laeufe"] if l["befehl"].endswith("eval_check.py")), None)
    summe = sum(l["gesamt"] or 0 for l in lauf["laeufe"])  # die eine Zahl, die überall steht
    falsch, anzahl = zahlen_im_text(grenzen_aus_dem_code(eval_gesamt))
    vergessen = vergessene_eintraege()
    for name, ok in (
        (f"TECHNIK.md nennt {len(REIHEN)} Python-Testreihen", f"führt die {len(REIHEN)} Python-Testreihen aus" in technik),
        (f"TECHNIK.md nennt {summe} Prüfungen zusammen", f"zusammen {summe} Prüfungen" in technik),
        (f"README und TECHNIK.md nennen {eval_gesamt} Fälle für eval_check.py", all(f"prüft {eval_gesamt} Fälle" in t for t in (readme, technik))),
        ("ANGRIFFE.md ordnet jeden Angriff genau einmal ein", not ordnung_der_angriffe(lies("ANGRIFFE.md"))),
        ("mutationstest.py kennt dieselben Reihen", mutationstest.REIHEN == REIHEN),
        ("ci.yml führt jede Reihe aus", all(f"python {d}" in ci for d in REIHEN)),
        ("die Aufzeichnung der Testreihen enthält genau diese Reihen", tuple(zeilen) == REIHEN),
        ("die Aufzeichnung der Testreihen ist ganz grün", all(l["exit_code"] == 0 and l["bestanden"] == l["gesamt"] for l in lauf["laeufe"])),
        ("die Aufzeichnung der Mutationen enthält genau diese Fehler", sorted(e["id"] for e in mut["mutationen"]) == sorted(m[0] for m in mutationstest.MUTATIONEN)),
        ("jeder eingebaute Fehler findet seine Stelle im Code genau einmal", all(lies(m[2]).count(m[3]) == 1 for m in mutationstest.MUTATIONEN)),
        ("die Aufzeichnung der Mutationen hat keinen ungeklärten Überlebenden", not mutationstest.rote_faelle(mut["mutationen"])),
        ("beide Läufe nennen je Reihe dasselbe Ergebnis", {o["reihe"]: o["zeile"] for o in mut["original"]} == zeilen),
        (f"jeder Text nennt dieselben Grenzen wie der Code ({len(TEXTSTELLEN)} Grenzen)", not falsch),
        ("die Suche danach findet je Grenze so viele Textstellen wie erwartet", not anzahl),
        ("keine Liste wurde beim Erweitern vergessen", not vergessen),
    ):
        print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
        if not ok:
            fehler.append(name)
    for zeile in (*falsch, *anzahl, *vergessen):
        print(f"          {zeile}")
    return fehler


def main() -> int:
    if "--zahlen" in sys.argv[1:]:
        return 1 if pruefe_zahlen() else 0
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
    daten.schreibe("testlauf", {"zeit": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "laeufe": laeufe}, "testlauf.py")
    return 0 if all(l["exit_code"] == 0 for l in laeufe) else 1


if __name__ == "__main__":
    sys.exit(main())
