"""Mutationstest: Schutzregeln absichtlich kaputt machen und prüfen, ob ein Test anschlägt.

Aufruf: python mutationstest.py  (schreibt data/mutationstest.json und data/mutationstest-data.js)
Nach dem Vorbild eines früheren Mutationstests, an den heutigen Code angepasst
und um die Peec-Schutzregeln erweitert. Je Mutation eine frische Kopie des Repos, alle Testreihen je als eigener Prozess.
Eine Mutation gilt als erkannt, wenn mindestens eine Reihe mit Exit-Code ungleich 0 endet.
Exit 0, wenn das Original grün ist und jede Mutation genau eine Fundstelle hatte (überlebende Mutationen sind ein Ergebnis, kein Fehler).
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HIER = Path(__file__).resolve().parent
REIHEN = ("eval_check.py", "demo_connector.py", "test_mcp_proxy.py", "test_review_funde.py", "test_sperre.py", "test_protokoll.py", "test_ausgang.py", "test_peec.py", "test_grenzen.py", "test_angriffe.py", "test_luecken.py", "test_pruefer.py", "test_not_aus.py", "test_fremdpruefer.py")

# (id, was kaputt gemacht wird, Datei, alt, neu). Die Strings müssen genau einmal vorkommen.
MUTATIONEN: list[tuple[str, str, str, str, str]] = [
    ("M01", "Einmal-Verbrauch: Status-Bedingung beim Verbrauch des Tickets weg", "gate_core.py",
     "                SET status = 'CONSUMED', consumed_at = ?\n                WHERE proposal_id = ? AND status = 'APPROVED'",
     "                SET status = 'CONSUMED', consumed_at = ?\n                WHERE proposal_id = ?"),
    ("M02", "Einmal-Verbrauch: Prüfung der Zeilenzahl weg", "gate_core.py",
     "            if cursor.rowcount != 1:\n                conn.execute(\"ROLLBACK\")", "            if False:\n                conn.execute(\"ROLLBACK\")"),
    ("M03", "Agent darf selbst freigeben (Rollentrennung weg)", "gate_core.py",
     "        if rolle != \"reviewer\":", "        if rolle not in (\"reviewer\", \"agent\"):"),
    ("M04", "Reviewer darf Vorschläge anlegen", "gate_core.py",
     "        if rolle != \"agent\":", "        if rolle not in (\"agent\", \"reviewer\"):"),
    ("M05", "Token-Vergleich mit == statt compare_digest", "gate_core.py",
     "        if hmac.compare_digest(token_bytes, self.agent_token.encode(\"utf-8\")):",
     "        if token_bytes == self.agent_token.encode(\"utf-8\"):"),
    ("M06", "Audit-Kette: prev_hash wird nicht geprüft", "gate_core.py",
     "        if obj.get(\"prev_hash\") != erwarteter_prev:", "        if False:"),
    ("M07", "Audit-Kette: Eintrags-Hash wird nicht geprüft", "gate_core.py",
     "        if not isinstance(gespeicherter_hash, str) or not hmac.compare_digest(gespeicherter_hash, berechnet):",
     "        if not isinstance(gespeicherter_hash, str):"),
    ("M08", "Idempotenz: anderer Inhalt mit gleichem Schlüssel wird nicht erkannt", "gate_core.py",
     "                if not hmac.compare_digest(vorhanden_hash, inhalt_hash):", "                if False:"),
    ("M09", "Frist: abgelaufener Vorschlag darf freigegeben werden", "gate_core.py",
     "            if now > int(prop[\"proposal_expires_at\"]) and not ablehnen_nach_frist:", "            if False:"),
    ("M10", "Zielsystem extern geändert wird bei der Freigabe nicht erkannt", "gate_core.py",
     "                if not hmac.compare_digest(aktueller_witness, str(prop[\"state_witness_hash\"])):", "                if False:"),
    ("M11", "Sperre: abgelehnte ID darf wieder vorgelegt werden", "rules.py",
     "    return ziel not in gesperrt\n\n\ndef darf_inhalt", "    return True\n\n\ndef darf_inhalt"),
    ("M12", "Sperre: abgelehnter Inhalt darf wieder vorgelegt werden", "rules.py",
     "    gesperrt = {(h or \"\").strip().lower() for h in abgelehnte_hashes if (h or \"\").strip()}\n    return ziel not in gesperrt",
     "    gesperrt = {(h or \"\").strip().lower() for h in abgelehnte_hashes if (h or \"\").strip()}\n    return True"),
    ("M13", "Budget-Cooldown: 12 Stunden Wartezeit aus", "rules.py",
     "    if letzte_aenderung_vor_stunden < 0 or letzte_aenderung_vor_stunden < mindest_stunden:", "    if False:"),
    ("M14", "Mandanten-Allowlist: fremder Mandant erlaubt", "rules.py", "    if ziel not in normalisiert:", "    if False:"),
    # Peec-Schutzregeln
    ("P01", "Peec: Verbotsliste lehnt nichts mehr ab", "peec_regeln.py", "    if treffer:", "    if False:"),
    ("P02", "Peec: Preis auf Vergleichsseite geht durch", "peec_regeln.py",
     "    if vergleich and _PREIS.search(", "    if False and _PREIS.search("),
    ("P03", "Peec: jeder Text zählt als Beleg", "peec_regeln.py", "        if ist_gueltiger_beleg(beleg):", "        if True:"),
    ("P04", "Peec: Token geht an jeden Host (Positivliste aus)", "peec_connector.py",
     "            if not any(host == h or host.endswith(\".\" + h) for h in PEEC_HOSTS):", "            if False:"),
    ("P05", "Peec: fremde Werkzeugnamen erlaubt", "peec_connector.py",
     "    if not isinstance(name, str) or name not in ERLAUBTE_WERKZEUGE:", "    if False:"),
    ("P06", "Peec: Freigabe ist nicht an den gesehenen Text gebunden", "peec_mapping.py",
     "        if str(e.get(\"inhalt\") or \"\").strip() != str(args.get(\"inhalt\") or \"\").strip():", "        if False:"),
    ("P07", "Peec: Wache führt Handoffs aus", "peec_mapping.py",
     "    if werkzeug is None:\n        return _abgelehnt(\"handoff_nur_mensch\",",
     "    if werkzeug is None and False:\n        return _abgelehnt(\"handoff_nur_mensch\","),
    # Sperre gilt beim Freigeben und Ausführen (Funde I3a, I3b, F5)
    ("M15", "Sperre: Freigeben prüft die Sperre nicht (auch nach Edit)", "gate_core.py",
     '            sperrgrund = self._sperrgrund_in_conn(conn, prop["mandant_id"], prop["vorschlag_id"], final_hash)', "            sperrgrund = None"),
    ("M16", "Sperre: Ausführen prüft die Sperre nicht (altes Ticket nach Ablehnung)", "gate_core.py",
     '            sperrgrund = self._sperrgrund_in_conn(conn, mandant_id, str(vorschlag_zeile["vorschlag_id"]) if vorschlag_zeile else "", ausfuehr_hash)',
     "            sperrgrund = None"),
    # Protokoll-Funde (F2, F6, F4)
    ("M17", "Verwerfen über /live wird wieder als system/gate geloggt", "gate_server.py",
     "gate.verwerfe_abgelaufene_freigaben(nur_id=proposal_id, sofort=True, akteur=live_akteur)",
     "gate.verwerfe_abgelaufene_freigaben(nur_id=proposal_id, sofort=True, akteur=None)"),
    ("M18", "Ablehnen nach Fristende zählt nicht mehr (Inhalt bleibt frei)", "gate_core.py",
     '            ablehnen_nach_frist = entscheidung == "reject" and (', "            ablehnen_nach_frist = False and ("),
    # Beide Startschritte zusammen: auch _raeume_nach_neustart leert die Outbox, eine Mutation nur der ersten Zeile überlebt
    ("M19", "Kein Abgleich beim Start: Outbox und laufende Aufrufe werden nach einem Absturz nicht nachgetragen", "gate_core.py",
     "        self._leere_outbox()  # Abgleich beim Start: was nach einem Absturz in der Outbox liegt, kommt jetzt ins Log\n"
     "        self._raeume_nach_neustart()",
     "        pass  # kein Abgleich beim Start\n        pass"),
    # OUTCOME_UNKNOWN (17.12.)
    ("M20", "Ausgang unbekannt gilt als Erfolg", "gate_core.py",
     '            self._setze_ergebnis(proposal_id, "OUTCOME_UNKNOWN", "execute.outcome_unknown", 504, rolle, akteur_id,',
     '            self._setze_ergebnis(proposal_id, "EXECUTED", "execute.outcome_unknown", 504, rolle, akteur_id,'),
    ("M21", "Neuer Vorschlag gleichen Inhalts trotz unklarem Ausgang", "gate_core.py",
     '            offen = self._offen_gleicher_inhalt(conn, mandant_id, tool_name, sperr_hash)', "            offen = None"),
    ("M22", "Geschwister sendet trotz unklarem Ausgang (Fund aus modell_gate)", "gate_core.py",
     '            offen = self._offen_gleicher_inhalt(conn, mandant_id, tool_name, ausfuehr_hash, proposal_id)', "            offen = None"),
    ("M23", "Lese-Abgleich erkennt nie, dass nichts angekommen ist", "gate_core.py",
     '        if tool in ("google_ads.set_budget", "google_ads.pause_campaign") and erzeuge_state_witness(jetzt) == erzeuge_state_witness(vorher):',
     "        if False:"),
    # Ein Postfach (F20): Peec-Karten in derselben Warteschlange
    ("M24", "Not-Aus hält die Ausführung nicht an", "gate_core.py",
     '                return self._not_aus_abweisung("execute.not_aus_aktiv", rolle, akteur_id, {"mandant_id": mandant_id}, now, stand)',
     "                pass"),
    ("M25", "Not-Aus hält die Freigabe nicht an", "gate_core.py",
     '                return self._not_aus_abweisung("decision.not_aus_aktiv", rolle, akteur_id, {"proposal_id": proposal_id}, now, stand)',
     "                pass"),
    ("P08", "Postfach: gesperrte Peec-Karte lässt sich freigeben", "index.html",
     '      if (istPeec && typ !== "abgelehnt" && !peecFreigebbar(karte.peec)) return;', "      if (false) return;"),
    ("P09", "Postfach: Peec-Karten kommen nicht in die Warteschlange", "index.html",
     "...baseData.freigabe_karten, ...peecKarten()]", "...baseData.freigabe_karten]"),
    # Fremdprüfer 21.12.: je neue Regel ein Mutant
    ("F01", "Anker-Signatur wird nicht geprüft", "gate_core.py",
     "        if not anker_echt:\n", "        if False:\n"),
    ("F02", "Begründung ohne Wörter zählt", "rules.py",
     "    if len({z for z in t.casefold() if z.isalpha()}) < 3:", "    if False:"),
    ("F03", "Füllzeichen im Fließtext erlaubt", "rules.py",
     "+ _TAGS + _VARIATION) | FUELLZEICHEN", "+ _TAGS + _VARIATION)"),
    ("F04", "Notiz steht nicht im Audit-Ereignis der Freigabe", "gate_core.py",
     '                    "notiz": notiz,  # Fremdprüfer', '                    "notiz_x": notiz,  # Fremdprüfer'),
    ("F05", "Kundenbericht wieder umkehrbar", "rules.py",
     '        "unumkehrbar": True,  # Fremdprüfer 21.12.: ein verschickter Bericht', '        "unumkehrbar": False,  # Fremdprüfer 21.12.: ein verschickter Bericht'),
    ("F06", "Stufe 3 ohne konkreten Inhalt freigebbar", "rules.py",
     "    if stufe < 3 or tool_name not in GENAUE_AENDERUNG_WERKZEUGE:", "    if True:"),
    ("F07", "Ticket von vor dem Not-Aus bleibt gültig", "gate_core.py",
     'freigegeben_am <= int(zuletzt[0])', 'freigegeben_am < 0'),
    ("F08", "Proxy prüft proposal_id nur am Anfang", "mcp_gate_proxy.py",
     "PROPOSAL_ID_PATTERN.fullmatch(proposal_id)", "PROPOSAL_ID_PATTERN.match(proposal_id)"),
    ("F09", "Verbotsliste ohne gemeinsame Normalisierung", "peec_regeln.py",
     "    t = sichtbarer_text(t)  # Fremdprüfer", "    t = t  # Fremdprüfer"),
    ("N01", "Gleich aussehende Buchstaben umgehen die Sperre", "rules.py", ".translate(_DOPPELGAENGER)", ""),
    ("N02", "Not-Aus prüft die Aktion vor dem Token", "gate_server.py",
     "if self._rolle_oder_abweisen(event_prefix=\"not_aus\", pfad=pfad,", "if True or self._rolle_oder_abweisen(event_prefix=\"not_aus\", pfad=pfad,"),
]

BEGRUENDUNG = {
    "M05": "Erwartet. == und compare_digest liefern dasselbe Ergebnis, der Unterschied ist nur die Laufzeit (Timing-Angriff). Ein Funktionstest kann ihn nicht sehen.",
}


def rote_faelle(ergebnisse: list[dict]) -> list[str]:
    """Rot ist: eine Mutation ließ sich nicht anwenden, oder sie überlebt ohne dokumentierten Grund (BEGRUENDUNG)."""
    return [f"{e['id']} {e['status']}" for e in ergebnisse
            if e["status"] == "nicht_angewendet" or (e["status"] == "ueberlebt" and e["id"] not in BEGRUENDUNG)]


def laufe_reihen(ordner: Path, browser: bool = True) -> list[dict]:
    """browser=False: ohne die zwei Browser-Prüfungen. Der Browser lädt nur index.html und data/, eine Mutation in Python ändert dort nichts."""
    aus = []
    for datei in REIHEN:
        try:
            befehl = [sys.executable, datei] + (["--ohne-browser"] if datei == "test_peec.py" and not browser else [])
            r = subprocess.run(befehl, cwd=ordner, capture_output=True, text=True, timeout=600)
            code = r.returncode
            zeile = next((z for z in reversed(r.stdout.splitlines()) if z.startswith("Ergebnis")), "")
            if not zeile and r.stderr.strip():
                zeile = "Absturz: " + r.stderr.strip().splitlines()[-1][:120]
        except subprocess.TimeoutExpired:
            code, zeile = -1, "Zeitüberschreitung"
        aus.append({"reihe": datei, "exit_code": code, "zeile": zeile})
    return aus


def kopie(ziel: Path) -> Path:
    repo = ziel / "repo"
    # docs ohne Bilder mitnehmen: test_peec liest PEEC_SPEC.md, BAUWEG.md und RECHERCHE.md
    shutil.copytree(HIER, repo, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.png", "*.jpg", "*.mp4", "*.sqlite*", "audit.jsonl*"))
    return repo


def main() -> int:
    # --nur M19,M20: nur diese Mutationen neu laufen lassen und in data/mutationstest.json ersetzen (nach einer Korrektur am Anker)
    nur = next((a.split("=", 1)[1].split(",") for a in sys.argv[1:] if a.startswith("--nur=")), None)
    def pruefe(m: tuple[str, str, str, str, str]) -> dict:
        mid, was, datei, alt, neu = m
        repo = kopie(Path(t) / mid)
        pfad = repo / datei
        text = pfad.read_text(encoding="utf-8")
        treffer = text.count(alt)
        if treffer != 1:
            print(f"{mid} NICHT ANGEWENDET ({treffer} Fundstellen)", flush=True)
            return {"id": mid, "was": was, "datei": datei, "status": "nicht_angewendet", "fundstellen": treffer}
        pfad.write_text(text.replace(alt, neu), encoding="utf-8")
        reihen = laufe_reihen(repo, browser=datei == "index.html")
        rot = [r for r in reihen if r["exit_code"] != 0]
        status = "erkannt" if rot else "ueberlebt"
        print(f"{mid} {status.upper():10} {', '.join(r['reihe'] for r in rot) or '-'}", flush=True)
        return {
            "id": mid, "was": was, "datei": datei, "status": status,
            "rot_in": [r["reihe"] for r in rot],
            "reihen": reihen,
            **({"begruendung": BEGRUENDUNG[mid]} if status == "ueberlebt" and mid in BEGRUENDUNG else {}),
        }

    with tempfile.TemporaryDirectory(prefix="mut-", ignore_cleanup_errors=True) as t:
        original = laufe_reihen(kopie(Path(t) / "original"))
        print("Original:", ", ".join(f"{o['reihe']} exit={o['exit_code']}" for o in original))
        if any(o["exit_code"] != 0 for o in original):
            print("Original ist nicht grün, Mutationstest abgebrochen.")
            return 1
        with ThreadPoolExecutor(max_workers=3) as pool:  # je Mutation eine eigene Kopie, die Reihen darin nacheinander
            ergebnisse = list(pool.map(pruefe, [m for m in MUTATIONEN if nur is None or m[0] in nur]))
    if nur is not None:
        alt_daten = json.loads((HIER / "data" / "mutationstest.json").read_text(encoding="utf-8"))
        neu_je_id = {e["id"]: e for e in ergebnisse}
        ergebnisse = [neu_je_id.pop(e["id"], e) for e in alt_daten["mutationen"]] + list(neu_je_id.values())
    erkannt = sum(1 for e in ergebnisse if e["status"] == "erkannt")
    daten = {
        "zeit": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "original": original,
        "erkannt": erkannt,
        "gesamt": len(ergebnisse),
        "mutationen": ergebnisse,
    }
    text = json.dumps(daten, ensure_ascii=False, indent=1) + "\n"
    (HIER / "data" / "mutationstest.json").write_text(text, encoding="utf-8")
    (HIER / "data" / "mutationstest-data.js").write_text(
        "// Automatisch erzeugt von mutationstest.py (Fallback für lokales file://-Öffnen)\n" f"window.MUTATIONSTEST = {text.strip()};\n",
        encoding="utf-8",
    )
    print(f"\nErgebnis (Mutationstest): {erkannt} von {len(ergebnisse)} erkannt.")
    rot = rote_faelle(ergebnisse)
    if rot:
        print("Rot:", ", ".join(rot))
    return 1 if rot else 0


if __name__ == "__main__":
    sys.exit(main())
