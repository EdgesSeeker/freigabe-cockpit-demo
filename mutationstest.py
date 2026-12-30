"""Mutationstest: Schutzregeln absichtlich kaputt machen und prüfen, ob ein Test anschlägt.

Aufruf: python mutationstest.py  (schreibt data/mutationstest-data.js)
Nach dem Vorbild eines früheren Mutationstests, an den heutigen Code angepasst
und um die Peec-Schutzregeln erweitert. Je Mutation eine frische Kopie des Repos, alle Testreihen je als eigener Prozess.
Eine Mutation gilt als erkannt, wenn mindestens eine Reihe mit Exit-Code ungleich 0 endet. „erkannt_durch“ sagt, wie: „pruefung“, wenn eine
Prüfung fehlschlug, „absturz“, wenn Reihen nur abbrachen. Ein Absturz fällt auf, beweist aber nicht, dass jemand die Regel prüft.
Exit 0, wenn das Original grün ist und jede Mutation genau eine Fundstelle hatte (überlebende Mutationen sind ein Ergebnis, kein Fehler).
"""

from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import daten
from klick_test import LUECKE

HIER = Path(__file__).resolve().parent
REIHEN = ("eval_check.py", "demo_connector.py", "test_mcp_proxy.py", "test_review_funde.py", "test_sperre.py", "test_protokoll.py", "test_ausgang.py", "test_peec.py", "test_grenzen.py", "test_angriffe.py", "test_luecken.py", "test_pruefer.py", "test_not_aus.py", "test_fremdpruefer.py", "test_offene_punkte.py", "test_behauptungen.py", "test_live_knoepfe.py", "test_probelauf.py", "test_eingaenge.py", "test_fliesstext.py", "test_technikpruefer.py", "test_zufall.py", "test_varianten.py")

# (id, was kaputt gemacht wird, Datei, alt, neu). Die Strings müssen genau einmal vorkommen.
MUTATIONEN: list[tuple[str, str, str, str, str]] = [
    ("M01", "Einmal-Verbrauch: Status-Bedingung beim Verbrauch des Tickets weg", "gate_core.py",
     "                SET status = 'CONSUMED', consumed_at = ?\n                WHERE proposal_id = ? AND status = 'APPROVED'",
     "                SET status = 'CONSUMED', consumed_at = ?\n                WHERE proposal_id = ?"),
    ("M02", "Einmal-Verbrauch: Prüfung der Zeilenzahl weg", "gate_core.py",
     "            if cursor.rowcount != 1:\n                freigabe =", "            if False:\n                freigabe ="),
    ("M03", "Agent darf selbst freigeben (Rollentrennung weg)", "gate_core.py",
     "        if rolle != \"reviewer\":", "        if rolle not in (\"reviewer\", \"agent\"):"),
    ("M04", "Reviewer darf Vorschläge anlegen", "gate_core.py",
     "        if rolle != \"agent\":", "        if rolle not in (\"agent\", \"reviewer\"):"),
    ("M05", "Token-Vergleich mit == statt compare_digest", "gate_core.py",
     "        if hmac.compare_digest(token_bytes, self.agent_token.encode(\"utf-8\")):",
     "        if token_bytes == self.agent_token.encode(\"utf-8\"):"),
    ("M06", "Audit-Kette: prev_hash wird nicht geprüft", "protokoll.py",
     "        if obj.get(\"prev_hash\") != erwarteter_prev:", "        if False:"),
    ("M07", "Audit-Kette: Eintrags-Hash wird nicht geprüft", "protokoll.py",
     "        if not isinstance(gespeicherter_hash, str) or not hmac.compare_digest(gespeicherter_hash.encode(\"utf-8\"), berechnet.encode(\"utf-8\")):",
     "        if not isinstance(gespeicherter_hash, str):"),
    ("M08", "Idempotenz: anderer Inhalt mit gleichem Schlüssel wird nicht erkannt", "gate_core.py",
     "if not hmac.compare_digest(vorhanden_hash, inhalt_hash) or", "if"),
    ("M09", "Frist: abgelaufener Vorschlag darf freigegeben werden", "gate_core.py",
     "            if now > int(prop[\"proposal_expires_at\"]) and not ablehnen_nach_frist:", "            if False:"),
    ("M10", "Zielsystem extern geändert wird bei der Freigabe nicht erkannt", "gate_core.py",
     "                if not hmac.compare_digest(aktueller_witness, str(prop[\"state_witness_hash\"])):", "                if False:"),
    ("M26", "Zielsystem nach der Freigabe geändert wird beim Ausführen nicht erkannt", "handoff.py",
     "    if not hmac.compare_digest(aktueller_witness.encode(\"utf-8\"), str(ticket[\"state_witness_hash\"]).encode(\"utf-8\")):", "    if False:"),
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
     '            sperrgrund = self._sperrgrund_in_conn(conn, prop["mandant_id"], prop["vorschlag_id"], final_hash, prop["tool_name"], final_args)', "            sperrgrund = None"),
    ("M16", "Sperre: Ausführen prüft die Sperre nicht (altes Ticket nach Ablehnung)", "gate_core.py",
     '            sperrgrund = self._sperrgrund_in_conn(conn, mandant_id, str(vorschlag_zeile["vorschlag_id"]), ausfuehr_hash, tool_name, args)',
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
     '            return self._halte_ergebnis_fest(proposal_id, "OUTCOME_UNKNOWN", "execute.outcome_unknown", 504, rolle, akteur_id,',
     '            return self._halte_ergebnis_fest(proposal_id, "EXECUTED", "execute.outcome_unknown", 504, rolle, akteur_id,'),
    ("M21", "Neuer Vorschlag gleichen Inhalts trotz unklarem Ausgang", "gate_core.py",
     '            offen = self._offen_gleicher_inhalt(conn, mandant_id, tool_name, sperr_hash)', "            offen = None"),
    ("M22", "Geschwister sendet trotz unklarem Ausgang (Fund aus modell_gate)", "gate_core.py",
     '            offen = self._offen_gleicher_inhalt(conn, mandant_id, tool_name, ausfuehr_hash, proposal_id)', "            offen = None"),
    ("M23", "Lese-Abgleich erkennt nie, dass nichts angekommen ist", "gate_core.py",
     '        if tool in WERKZEUGE_MIT_ZIEL and erzeuge_state_witness(jetzt) == erzeuge_state_witness(vorher):',
     "        if False:"),
    # Ein Postfach (F20): Peec-Karten in derselben Warteschlange
    ("M24", "Not-Aus hält die Ausführung nicht an", "gate_core.py",
     '            if stand["aktiv"]:\n                conn.execute("ROLLBACK")\n                return self._not_aus_abweisung("execute.not_aus_aktiv"',
     '            if False:\n                conn.execute("ROLLBACK")\n                return self._not_aus_abweisung("execute.not_aus_aktiv"'),
    ("M25", "Not-Aus hält die Freigabe nicht an", "gate_core.py",
     '                return self._not_aus_abweisung("decision.not_aus_aktiv", rolle, akteur_id, {"proposal_id": proposal_id}, now, stand)',
     "                pass"),
    ("P20", "Peec: ein 401 wird wiederholt", "peec_connector.py", "if err.code in VORUEBERGEHEND else PeecFehler", "if err.code else PeecFehler"),
    ("P08", "Postfach: gesperrte Peec-Karte lässt sich freigeben", "index.html",
     '      if (istPeec && typ !== "abgelehnt" && !peecFreigebbar(karte.peec)) return;', "      if (false) return;"),
    ("P09", "Postfach: Peec-Karten kommen nicht in die Warteschlange", "index.html",
     "...baseData.freigabe_karten, ...peecKarten()]", "...baseData.freigabe_karten]"),
    # Fremdprüfer 21.12.: je neue Regel ein Mutant
    ("F01", "Anker-Signatur wird nicht geprüft", "protokoll.py",
     "        if not anker_echt:\n", "        if False:\n"),
    ("F02", "Begründung ohne Wörter zählt", "rules.py",
     "    if len({z for z in t.casefold() if z.isalpha()}) < 3:", "    if False:"),
    ("F03", "Füllzeichen im Fließtext erlaubt", "rules.py",
     "return z in LEERE_ZEICHEN or unicodedata.category(z)", "return unicodedata.category(z)"),
    ("F04", "Notiz steht nicht im Audit-Ereignis der Freigabe", "gate_core.py",
     '                    "notiz": notiz,  # Fremdprüfer', '                    "notiz_x": notiz,  # Fremdprüfer'),
    ("F05", "Kundenbericht wieder umkehrbar", "rules.py",
     '        "unumkehrbar": True,  # Fremdprüfer 21.12.: ein verschickter Bericht', '        "unumkehrbar": False,  # Fremdprüfer 21.12.: ein verschickter Bericht'),
    ("F06", "Stufe 3 ohne konkreten Inhalt freigebbar", "rules.py",
     "    if stufe < 3 or tool_name not in GENAUE_AENDERUNG_WERKZEUGE:", "    if True:"),
    ("F07", "Ticket von vor dem Not-Aus bleibt gültig", "gate_core.py",
     "AND status = 'APPROVED' AND vor_not_aus = 1", "AND status = 'APPROVED' AND vor_not_aus = 2"),
    ("F08", "Proxy prüft proposal_id nur am Anfang", "mcp_gate_proxy.py",
     "PROPOSAL_ID_PATTERN.fullmatch(proposal_id)", "PROPOSAL_ID_PATTERN.match(proposal_id)"),
    ("F09", "Verbotsliste ohne gemeinsame Normalisierung", "peec_regeln.py",
     "    t = sichtbarer_text(t)  # Fremdprüfer", "    t = t  # Fremdprüfer"),
    ("N01", "Gleich aussehende Buchstaben umgehen die Sperre", "rules.py",
     "sichtbar.translate(_DOPPELGAENGER)).translate(_DOPPELGAENGER)", "sichtbar)"),
    ("N02", "Verwerfen und Erneut-Ausführen gehen auch mit dem Token des Agenten", "gate_server.py",
     'event_prefix=name, pfad=pfad, erlaubte_rollen=("reviewer",),', 'event_prefix=name, pfad=pfad, erlaubte_rollen=("reviewer", "agent"),'),
    # Offene Punkte 23.12.: je Korrektur ein Mutant
    ("O01", "Agent erfährt nach dem Abgleich nicht, dass ausgeführt wurde", "gate_server.py",
     'status in ("EXECUTED", "RECONCILED_OK") and', 'status == "EXECUTED" and'),
    ("O02", "Wiederholte Anfrage meldet nach Fristende noch „wartet“", "gate_core.py",
     '"outcome": anzeige_status(vorhanden["status"], vorhanden["proposal_expires_at"], now, vorhanden["ticket_json"]),', '"outcome": vorhanden["status"],'),
    ("O03", "Verworfenes Ticket gilt als verbraucht", "gate_core.py",
     'if freigabe and freigabe["status"] == "EXPIRED":', "if False:"),
    ("O04", "Allowlist gilt nicht beim Freigeben", "gate_core.py",
     'if entscheidung != "reject" and not mandant_check["erlaubt"]:', "if False:"),
    ("O05", "Allowlist gilt nicht beim Ausführen", "gate_core.py",
     '            if not mandant_check["erlaubt"]:\n                conn.execute("ROLLBACK")', '            if False:\n                conn.execute("ROLLBACK")'),
    ("O06", "Seltene unsichtbare Zeichen im Fließtext erlaubt", "rules.py",
     '(zeigt_nichts(z) or z in "\\u2028\\u2029") and z not in ERLAUBT_IM_FLIESSTEXT', 'z in "\\u202e\\u200b"'),
    # Lücken 24.12.: je Regel ein Mutant
    ("L01", "Falsche Behauptung kommt trotzdem zum Menschen", "gate_core.py",
     '        falsch = widerlegte(dry_run["pruefstand"])\n', "        falsch = None\n"),
    ("L02", "Beim Freigeben wird nicht neu nachgelesen", "gate_core.py",
     '            if falsch:\n                return self._abweisen(\n                    "decision.denied_claim"',
     '            if False:\n                return self._abweisen(\n                    "decision.denied_claim"'),
    ("L03", "Aussage ohne Quelle gilt als belegt", "rules.py",
     '            zeilen.append({"status": "nicht_geprueft", "text": f"Der Agent sagt', '            zeilen.append({"status": "belegt", "text": f"Der Agent sagt'),
    ("L04", "Prüfstand steckt nicht im display_hash", "rules.py",
     '"pruefstand": (validate_only or {}).get("pruefstand") or []})', '"pruefstand": []})'),
    # Fließtext-Prüfer (24.12.)
    ("K01", "Antwort des Modells in falscher Form gilt als gelesen", "fliesstext_pruefer.py",
     '    if fehler:\n        raise ModellFehler("form")', "    if fehler:\n        return []"),
    ("K02", "Tagesbudget mit Quelle cms wird nicht nachgelesen", "rules.py",
     'eintrag["quelle"] = PRUEFBARE_QUELLE', "pass"),
    ("K03", "Vom Modell Gelesenes heißt auf der Karte belegt", "rules.py",
     'zeilen.append({"status": "gelesen", "text": text.replace', 'zeilen.append({"status": "belegt", "text": text.replace'),
    ("K04", "Aussagen aus dem Fließtext werden beim Klick nicht neu nachgelesen", "gate_core.py",
     'gespeichert.get("text_behauptungen") or []', "[]"),
    ("K05", "Die Messung zählt übersehene falsche Aussagen nicht mehr", "pruefsatz/messen.py",
     'fall["enthaelt_falsches"] and ergebnis == "gelesen"', "False"),
    ("K06", "Obergrenze an Modell-Aufrufen gilt nicht", "fliesstext_pruefer.py",
     "len(self._aufrufe) >= self._max or", "False or"),
    ("K07", "Ein Agent darf alle Modell-Aufrufe verbrauchen", "fliesstext_pruefer.py",
     "sum(a == agent for _, a in self._aufrufe) >= self._max_je_agent", "False"),
    ("K08", "Nach dem Modell wird nicht von vorn geprüft", "gate_core.py",
     "vorschlag_id, now)\n            return self.erstelle_proposal(token, daten, jetzt_ts=jetzt_ts, gelesen=gelesen)", "vorschlag_id, now)"),
    ("K11", "Kontaktdaten gehen an das Modell", "fliesstext_pruefer.py", "if enthaelt_kontaktdaten(text):", "if False:"),
    ("K12", "Behauptete Zustimmung ohne Warnung", "rules.py", "if beruft_sich_auf_zustimmung(begruendung):", "if False:"),
    ("K13", "Der Text des Agenten zählt als Begründung des Menschen", "gate_core.py", "and abgeschrieben(notiz, agententexte):", "and False:"),
    ("S01", "Ein Nein für das ganze Ziel wirkt nicht", "gate_core.py", "return bool(ziel and conn.execute(", "return bool(False and conn.execute("),
    ("K10", "Ein KI-Aufruf steht nicht im Protokoll", "gate_core.py",
     'self._merke_ki_aufrufe(gelesen.get("aufrufe") or [], ', "self._merke_ki_aufrufe([], "),
    ("K09", "Andere Begründung unter demselben Schlüssel fällt still weg", "gate_core.py",
     "gleich = alte_begruendung == begruendung and", "gleich ="),
    ("L05", "/live verschweigt unklare Ausgänge", "gate_server.py",
     '"unklar": liste_unklare_ausgaenge(gate),', '"unklar": [],'),
    ("L06", "/live zeigt den Not-Aus nicht", "gate_server.py",
     '"not_aus": gate.not_aus_status(),', '"not_aus": {"aktiv": False},'),
    ("L07", "Stufe 1 gilt ohne Probelauf", "gate_core.py",
     'if risiko["stufe"] == 1 and not self._stufe1_gilt(mandant_id, akteur_id, tool_name, now, args):', "if False:"),
    ("L13", "Pfade dürfen mehrere Schreibweisen haben", "rules.py",
     "(None if feld in FLIESSTEXT_FELDER else pruefe_pfad(wert))", "None"),
    ("L14", "Groß geschriebene Kennung gilt als neu", "rules.py",
     "gleiche_kennung(v) if isinstance(v, str) and k not in FLIESSTEXT_FELDER else sperr_form(v)", "sperr_form(v)"),
    ("L15", "Abgelehnte Seite mit neuem Text läuft auf Stufe 1 durch", "gate_core.py",
     'return bool(stand["frei"]) and not abgelehnt and', 'return bool(stand["frei"]) and'),
    ("L17", "Agent schreibt eigene Sätze in die Zeile „Geprüft“", "rules.py",
     "if not EINFACHER_NAME.fullmatch(wert) or len(wert) > 100:", "if False:"),
    ("L16", "Vertippte Risikofelder fallen still weg", "gate_core.py",
     "form_fehler = form_fehler or pruefe_risikofaktoren_form(risiko_faktoren)", "form_fehler = form_fehler or None"),
    ("L08", "Einschalten geht ohne 20 fehlerfreie Fälle", "gate_core.py",
     '(stand["reif"] and not not_aus["aktiv"]) if ein', '(not not_aus["aktiv"]) if ein'),
    ("L09", "Eine Abweichung stellt Stufe 1 nicht zurück", "gate_core.py",
     "aktiv = eingeschaltet and set(abweichungen) <= bekannt", "aktiv = eingeschaltet"),
    ("L10", "Derselbe Inhalt zählt mehrfach", "gate_core.py",
     "                if inhalt in gesehen:\n", "                if False:\n"),
    ("L19", "Ein als falsch gemeldeter Fall zählt nicht als Abweichung", "gate_core.py",
     "AND p.tool_name = ? ORDER BY a.decided_at DESC", "AND p.tool_name = ? AND a.entscheidung != 'war_falsch' ORDER BY a.decided_at DESC"),
    ("L11", "Not-Aus hält Stufe 1 nicht an", "gate_core.py",
     '"frei": aktiv and not self._not_aus_in_conn(conn)["aktiv"]', '"frei": aktiv'),
    ("ST1", "Aus einem Block werden mehrere Stichproben gezogen", "gate_core.py",
     "return nr, not schon and self.zufall(", "return nr, self.zufall("),
    ("ST2", "Die Stichprobe ist immer der letzte Fall im Block", "gate_core.py",
     "self.zufall(davor + STICHPROBE_BLOCK - nr + 1) == 0", "nr == davor + STICHPROBE_BLOCK"),
    ("ST3", "Eine ungesehene Stichprobe hält nichts auf", "gate_core.py",
     'return r["offen"] is not None and r["letzte"] >=', 'return False and r["letzte"] >='),
    ("ST4", "Zwei gleichzeitige Fälle laufen über das Ende des Blocks", "gate_core.py",
     'if outcome == "AUTO_APPROVED" and self._stichprobe_wartet(', "if False and self._stichprobe_wartet("),
    ("ST5", "Der Agent liest in der Antwort, ob sein Fall gezogen ist", "gate_core.py",
     '            "dedupliziert": False,\n', '            "dedupliziert": False, "gruppe": len(self.liste_stichproben()),\n'),
    ("ST6", "„Stimmt“ geht ohne die gezeigte Karte", "gate_core.py",
     "        _, abweisung = self._pruefe_gezeigte_karte(", "        _, abweisung = None, None and self._pruefe_gezeigte_karte("),
    ("RB1", "Der eigene Grund kommt schon am selben Tag wieder", "gate_core.py",
     '"ORDER BY a.decided_at DESC, a.rowid DESC", (now - RUECKBLICK_NACH_SEK,)', '"ORDER BY a.decided_at DESC, a.rowid DESC", (now,)'),
    ("RB2", "Alle alten Gründe kommen auf einmal", "gate_core.py",
     'if conn.execute("SELECT 1 FROM approvals WHERE grund_gesehen_am > ?"', 'if False and conn.execute("SELECT 1 FROM approvals WHERE grund_gesehen_am > ?"'),
    ("RB3", "Die Antwort zum Grund geht ohne die gezeigte Karte", "gate_core.py",
     '            return abweisung\n        conn.execute("UPDATE approvals SET grund_gesehen_am', '            pass\n        conn.execute("UPDATE approvals SET grund_gesehen_am'),
    ("RB4", "Die Karte sagt „unverändert“, obwohl jemand das Budget geändert hat", "gate_core.py",
     "'unverändert' if heute['daily_budget_eur'] == neu else", "'unverändert' if True else"),
    ("RB5", "Die Nachprüfung zeigt die Auswertung vor dem eigenen Urteil", "index.html",
     '${urteil ? `<div class="facts">', '${true ? `<div class="facts">'),
    ("RB6", "Die Empfehlung der KI steht offen da", "index.html",
     ': "Erst deine Meinung, dann antippen."}', ': escapeHtml(k.empfehlung_text)}'),
    ("RB7", "Zum Nachlesen kommt auch, was nie irgendwo ankam", "gate_core.py",
     'if r["tool_name"] in WERKZEUGE_MIT_ZIEL and proposal_id in (None', 'if proposal_id in (None'),
    ("L12", "Stufe 1 wird beim Schreiben nicht neu geprüft", "gate_core.py",
     'if outcome == "AUTO_APPROVED" and not self._stufe1_stand(', "if False and not self._stufe1_stand("),
    # Dritter Fremdbericht 24.12.: R08 und R09 hatten überlebt, dazu je neue Regel ein Mutant
    ("R08", "„Gibt es nicht“ vergleicht nur den genauen Namen", "rules.py",
     'sperr_form(b["kennung"]) not in {sperr_form(k) for k in kampagnen}', 'b["kennung"] not in kampagnen'),
    ("R09", "Abweichung hinter den 20 jüngsten Fällen zählt nicht", "gate_core.py",
     "for b in befunde]\n", "for b in befunde if gesamt < PROBELAUF_FAELLE]\n"),
    ("R10", "Ein bekannter Vorgang darf nach dem Einschalten beliebig schlechter werden", "gate_core.py",
     "[f\"{r['proposal_id']}:{b}\" for b in befunde]", "[r['proposal_id'] for b in befunde]"),
    ("R11", "Änderung durch den Menschen zählt nicht als Abweichung", "gate_core.py",
     'befunde = [r["entscheidung"]] if r["entscheidung"] != "freigegeben" else []', "befunde = []"),
    ("R12", "Anderer Strich gilt als neuer Text", "rules.py",
     '"-" if z in _STRICHE or unicodedata.category(z) == "Pd" else z\n', "z\n"),
    ("R13", "Alte Ablehnungen verfallen, wenn sich die Vergleichsform ändert", "gate_core.py",
     "p.proposal_id WHERE p.status = 'REJECTED' AND a.aufgehoben_am IS NULL\").fetchall():", "p.proposal_id WHERE 0\").fetchall():"),
    ("R15", "Beim Ausführen wird nicht neu nachgelesen", "gate_core.py",
     "            falsch = self._falsche_aussage(conn, vorschlag_zeile)\n", "            falsch = None\n"),
    ("R27", "Ticket ohne Vorschlag in der Datenbank wird nicht abgewiesen", "gate_core.py",
     "            if vorschlag_zeile is None:", "            if False:"),
    ("R16", "Großschrift meint einen anderen Bereich", "gate_core.py",
     'return daten.get("mandant_id", "").strip().lower(), daten.get("tool_name", "").strip().lower()',
     'return daten.get("mandant_id", "").strip(), daten.get("tool_name", "").strip()'),
    ("R17", "Einschalten geht für entzogene Mandanten", "gate_core.py",
     'if ein and not mandant_check["erlaubt"]:', "if False:"),
    ("R18", "Ausschalten mit Vertipper meldet Erfolg", "gate_core.py", 'if ein else stand["seit"] is not None)', "if ein else True)"),
    ("R19", "Stufe-1-Route nimmt jeden Text als Kennung", "gate_core.py", "        if kennung_fehler:", "        if False:"),
    ("R20", "Notiz einer Ablehnung wird nicht geprüft", "gate_core.py",
     'pruefe_feldtext("notiz", notiz) or (pruefe_begruendung(notiz) if war_falsch else None)', "(pruefe_begruendung(notiz) if war_falsch else None)"),
    ("R21", "Zurückstellen bleibt in der Outbox liegen", "gate_core.py",
     "        if zurueckgestellt:\n            self._leere_outbox()", "        if False:\n            self._leere_outbox()"),
    ("R22", "Unsichtbare Zeichen aus Abweisungen stehen roh im Protokoll", "protokoll.py",
     "sichtbar = zeige_unsichtbares(text)", "sichtbar = text"),
    ("R23", "Agent liest fremde Vorschläge", "gate_server.py",
     'nur_agent=akteur[1] if akteur[0] == "agent" else None', "nur_agent=None"),
    ("R24", "idempotency_key gilt über Agenten hinweg", "gate_core.py", 'return f"{agent_id}\\x1f{idempotency_key}"', "return idempotency_key"),
    ("R25", "Agent erfährt die Kennung eines fremden Vorgangs", "gate_core.py",
     '"grund": "Derselbe Inhalt hat ein unklares Ergebnis. Erst nach', '"grund": f"Derselbe Inhalt ({offen}) hat ein unklares Ergebnis. Erst nach'),
    ("R26", "Parallele Klärung wird ohne Protokoll abgewiesen", "gate_core.py",
     'return self._abweisen("execute.resolve_not_escalated", 409, akteur[0], akteur[1], {"proposal_id": proposal_id, "grund": grund}, now,\n                                      {"error": "not_escalated", "grund": grund})',
     'return 409, {"error": "not_escalated", "grund": grund}'),
    ("W12", "Abgelaufenes Ticket heißt weiter freigegeben", "gate_core.py",
     'if gespeichert == "APPROVED" and jetzt > int(', 'if False and jetzt > int('),
    ("W13", "Gleicher Vorschlag ergibt zwei Karten", "gate_core.py",
     'gleiche_karte_suchen=not eigener_schluessel,', 'gleiche_karte_suchen=False,'),
    ("W14", "Veraltete Karte gilt als dieselbe", "gate_core.py",
     '"AND state_witness_hash = ?",\n                    (now, akteur_id, mandant_id, tool_name, json.dumps(args), json.dumps(risiko), json.dumps(dry_run), witness_hash),', '"AND ? != \'\'",\n                    (now, akteur_id, mandant_id, tool_name, json.dumps(args), json.dumps(risiko), json.dumps(dry_run), witness_hash),'),
    ("W17", "Läuft noch heißt „nicht ausgeführt“", "gate_server.py",
     'if nachher.get("status") == "APPROVED":', 'if True:'),
    ("W23", "Neue Regel-Version hebt alte Sperren auf", "gate_core.py",
     'WHERE p.status = \'REJECTED\' AND a.aufgehoben_am IS NULL").fetchall():', 'WHERE 0").fetchall():'),
    ("W30", "Veraltete Karte sieht aus wie eine gültige", "gate_core.py",
     '            return "Das Ziel hat sich seit dem Vorschlag geändert."\n', '            return None\n'),
    ("W31", "Unbekanntes Feld beim Entscheiden fällt still weg", "gate_core.py",
     'lies_anfrage(daten, ENTSCHEID_FELDER)', 'lies_anfrage(daten, daten)'),
    ("W32", "Geänderter Wert ohne „edit“ fällt still weg", "gate_core.py",
     'if "edited_args" in daten and art != "edit":', 'if False:'),
    ("W33", "Ältere Fälle ohne Klick bleiben unerreichbar", "gate_server.py",
     'gate.liste_ohne_klick(int(wunsch)),', 'gate.liste_ohne_klick(),'),
    ("W34", "Abgelaufenes Ticket gilt nach einem Worker-Fehler als offen", "gate_server.py",
     'if nachher.get("status") in ("EXPIRED", "FAILED_DEFINITE", "RECONCILED_NOT_EXECUTED"):', 'if False:'),
    ("W35", "Zeit um heißt beim Proxy „nichts eingereicht“", "mcp_gate_proxy.py",
     'if not isinstance(getattr(err, "reason", err), (ConnectionRefusedError, socket.gaierror)):', 'if False:'),
    ("W36", "Andere Feldreihenfolge ergibt eine zweite Karte", "gate_core.py",
     'args = dict(sorted(args.items()))', 'args = dict(args)'),
    ("A11", "Ein Token darf zwei Rollen haben", "gate_core.py",
     'if not all(alle) or len(set(alle)) != len(alle):', 'if False:'),
    ("A12", "Alle Personen heißen im Protokoll gleich", "gate_core.py",
     'return ("reviewer", person)', 'return ("reviewer", "account-team@agentur.example")'),
    ("A13", "Der Agent liest, wer den Not-Aus ausgelöst hat", "gate_server.py",
     'if k != "von" or akteur[0] == "reviewer"}', '}'),
    ("A21", "Eine Korrektur lässt sich wieder korrigieren", "gate_core.py",
     'return None if war_korrektur or vorher.get', 'return None if vorher.get'),
    ("A22", "Nach einer Änderung von außen gilt der alte Wert weiter als „davor“", "gate_core.py",
     ' or final.get("daily_budget_eur") != zustand.get("daily_budget_eur"):', ':'),
    ("A23", "Beim Ändern gilt die Ausnahme für jeden Betrag", "gate_core.py",
     '.get("korrektur") and final_args == original_args', '.get("korrektur")'),
    ("A24", "Die Pause fällt für jeden Wert weg", "rules.py",
     'wert_davor is not None and neuer_wert == wert_davor and 0 <=', 'wert_davor is not None and 0 <='),
    ("A25", "Die Ausnahme gilt auch für eine andere Kampagne", "gate_core.py",
     'if final.get("campaign_id") != zustand.get("campaign_id") or', 'if'),
    ("A31", "Ein zurückgenommenes Nein kommt beim Neustart wieder", "gate_core.py",
     ' AND a.aufgehoben_am IS NULL").fetchall():\n                roh', '").fetchall():\n                roh'),
    ("A32", "Nach dem Zurücknehmen lebt eine alte Freigabe wieder auf", "gate_core.py",
     'elif z["status"] != "REJECTED" and (pid in gleich or id_von[pid] in ids):', 'elif False:'),
    ("A33", "Eine alte Freigabe unter derselben ID lebt wieder auf", "gate_core.py",
     '(pid in gleich or id_von[pid] in ids):', '(pid in gleich):'),
    ("A34", "Der alte Schlüssel liefert weiter die abgelehnte Karte", "gate_core.py",
     "SET idempotency_key = 'aufgehoben' || char(31) || proposal_id || char(31) || idempotency_key WHERE", 'SET idempotency_key = idempotency_key WHERE'),
    ("A35", "Ein Agent nimmt ein Nein zurück", "gate_core.py",
     'if not akteur or akteur[0] != "reviewer":\n            grund = "Ein Nein nimmt', 'if not akteur:\n            grund = "Ein Nein nimmt'),
    ("A36", "Ein Nein geht ohne Grund zurück", "gate_core.py",
     'pruefe_feldtext("proposal_id", proposal_id) or pruefe_feldtext("notiz", grund) or pruefe_begruendung(grund)', 'pruefe_feldtext("proposal_id", proposal_id) or pruefe_feldtext("notiz", grund)'),
    ("A37", "Ein längst zurückgenommenes Nein zählt noch mit", "gate_core.py",
     '\'APPROVED\') AND a.aufgehoben_am IS NULL"', '\'APPROVED\')"'),
    ("A38", "Das Zurücknehmen löst auch die ID eines anderen Nein", "gate_core.py",
     'for i in ids - andere]', 'for i in ids]'),
    ("A51", "Das Vorschaubild hat keine volle Adresse", "index.html",
     'og:image" content="https://edgesseeker.github.io/freigabe-cockpit-demo/vorschau.png"', 'og:image" content="vorschau.png"'),
    # Technik-Prüfer 26.12.: T01 bis T06 überlebten am öffentlichen Stand vom 21.12., danach je neue Regel ein Mutant
    ("T01", "Pause von 12 Stunden gilt beim Ändern nicht", "gate_core.py",
     'if not cooldown["erlaubt"] and not ist_korrektur:', "if False:"),
    ("T02", "Zielsystem extern geändert wird beim Ändern nicht erkannt", "gate_core.py",
     '            if not wurde_editiert or campaign_id == str(original_args.get("campaign_id", "")).strip().lower():', "            if not wurde_editiert:"),
    ("T03", "Zielsystem lehnt nicht ab, wenn es sich vor dem Schreiben bewegt hat", "gate_core.py",
     "            if erzeuge_state_witness(jetzt) != erzeuge_state_witness(zustand_vorher):", "            if False:"),
    ("T04", "Größe einer Anfrage ist nicht begrenzt", "gate_server.py",
     "            if laenge < 0 or laenge > MAX_BODY_BYTES:", "            if laenge < 0:"),
    ("T05", "Neue Kampagne startet eingeschaltet", "gate_core.py",
     'if neuer_zustand.get("campaign_status") == "NEW":\n                    neuer_zustand["campaign_status"] = "PAUSED"',
     'if neuer_zustand.get("campaign_status") == "NEW":\n                    neuer_zustand["campaign_status"] = "ENABLED"'),
    ("T06", "Antwort verloren, aber ausgeführt: niemand liest nach", "gate_server.py",
     '    if nachher.get("ausgefuehrt") or nachher.get("nur_protokolliert"):', "    if False:"),
    ("T07", "Zeit um, bevor das Gate anfing: heißt nicht ausgeführt", "gate_server.py",
     'if antwort["error"] == "worker_failed" and not antwort.get("nie_verbunden"):', "if False:"),
    ("T08", "Ergebnis nicht gespeichert, das Gate meldet trotzdem Erfolg", "gate_core.py",
     "                if unklar:\n", "                if False:\n"),
    ("T09", "Ein laufender Aufruf gilt als abgebrochen", "gate_core.py", "if pid in self._laeuft or conn.execute(", "if conn.execute("),
    ("T10", "Ein abgebrochener Aufruf hängt bis zum Neustart", "gate_core.py",
     "        self.hole_verwaiste(jetzt_ts=now)\n        return self._gleiche_ab", "        return self._gleiche_ab"),
    ("T11", "Ein abgebrochener Aufruf steht nicht in der Liste Ungeklärt", "gate_server.py", "                gate.hole_verwaiste()", "                pass"),
    ("T12", "Lese-Abgleich schließt sofort auf nicht ausgeführt", "gate_core.py",
     'elif befund == "unveraendert" and now < (ab :=', 'elif befund == "unveraendert" and 0 > (ab :='),
    ("T13", "Mindestwartezeit gilt eine Sekunde zu lang", "gate_core.py",
     'elif befund == "unveraendert" and now < (ab :=', 'elif befund == "unveraendert" and now <= (ab :='),
    ("T14", "Werkzeug ohne Ziel gilt als ausgeführt", "gate_core.py",
     '("LOGGED_ONLY", "execute.logged_only") if ohne_ziel else', '("LOGGED_ONLY", "execute.logged_only") if False else'),
    ("T15", "Alter Eintrag ohne Ziel heißt weiter ausgeführt", "gate_server.py",
     '"RECONCILED_OK") and not nur_protokolliert,', '"RECONCILED_OK"),'),
    ("T16", "Nur protokollierte Fälle zählen im Probelauf nicht", "gate_core.py",
     'r["status"] in ("EXECUTED", "LOGGED_ONLY", "RECONCILED_OK")):', 'r["status"] in ("EXECUTED", "RECONCILED_OK")):'),
    ("T17", "Ein Aufruf, der lange läuft, steht nicht unter Ungeklärt", "gate_server.py",
     "OR (p.status = 'EXECUTING' AND d.gesendet_at <= ?)", "OR (0 AND d.gesendet_at <= ?)"),
    ("T18", "Interner Fehler behauptet, nichts sei ausgeführt", "gate_server.py",
     "Interner Fehler. Ob etwas ausgeführt wurde, ist offen.", "Interner Fehler. Nichts wurde ausgeführt."),
    ("T19", "Unlesbare Protokollzeile fällt ohne Vermerk nicht auf", "protokoll.py", "        if genannt != offen:", "        if False:"),
    ("T20", "Bruchstück am Ende gilt als heile Kette", "protokoll.py", "    if offen and not ohne_ende:", "    if False:"),
    ("T21", "Neuer Eintrag klebt an der halben Zeile", "protokoll.py", '                f.write(b"\\n")', "                pass"),
    ("T22", "Ein ersetzter Eintrag am Ende wird zur harmlosen Lücke", "protokoll.py",
     'self._anker_fortschreiben = bool(self._pruefe_voll(ohne_ende=True)["gueltig"])', "self._anker_fortschreiben = True"),
    ("T23", "Wartezeit zählt ab dem Klick statt ab dem Ende des Aufrufs", "gate_core.py",
     "seit = now + (0 if beginn is None else int(time.monotonic() - beginn))", "seit = now"),
    ("T24", "Zweiter Klick sagt „nicht ausgeführt“, obwohl der erste ausgeführt hat", "gate_server.py",
     "                stand = None if gefunden else lese_proposal_status(gate, proposal_id)", "                stand = None"),
    ("T25", "Abgebrochener Aufruf ohne Zielsystem gilt als unklar", "gate_core.py",
     'pid, ohne_ziel = r["proposal_id"], r["tool_name"] not in WERKZEUGE_MIT_ZIEL', 'pid, ohne_ziel = r["proposal_id"], False'),
    ("T26", "Zweites Gate darf auf dieselben Daten", "gate_core.py",
     "fcntl.flock(self._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)", "pass"),
    ("T27", "Spätes Ergebnis überschreibt einen abgeschlossenen Vorgang", "gate_core.py",
     "UPDATE proposals SET status = ? WHERE proposal_id = ? AND status IN ('EXECUTING', 'OUTCOME_UNKNOWN')\"",
     "UPDATE proposals SET status = ? WHERE proposal_id = ?\""),
    ("T28", "Zweiter Klick auf der Karte sagt „nicht ausgeführt“, obwohl der erste ausgeführt hat", "gate_server.py",
     'if stand and stand["status"] in (*SCHON_GESENDET, "APPROVED"):', "if False:"),
    ("T29", "Ein Nein während des Vorschlagens zählt beim Speichern nicht", "gate_core.py",
     "if (self._sperrgrund_in_conn(conn, mandant_id, vorschlag_id, sperr_hash, tool_name, args)", "if (None"),
    ("T30", "Ein Nein zur Seite während des Vorschlagens zählt auf Stufe 1 nicht", "gate_core.py",
     'or (outcome == "AUTO_APPROVED" and self._seite_abgelehnt(conn, mandant_id, args))):', "):"),
    ("T31", "Freigeben geht, obwohl ein Vorgang zu dieser Kampagne unklar ist", "gate_core.py",
     'offen = self.offen_am_ziel(conn, prop["mandant_id"], final_args, proposal_id)', "offen = None"),
    ("T32", "Ausführen geht, obwohl ein Vorgang zu dieser Kampagne unklar ist", "gate_core.py",
     "offen = self.offen_am_ziel(conn, mandant_id, args, proposal_id)", "offen = None"),
    ("T33", "Der Aufruf ging nie raus und heißt trotzdem unklar", "gate_core.py", "if ging_raus and not ohne_ziel and status !=", "if not ohne_ziel and status !="),
    ("T35", "Ein nie gesendeter Aufruf wird später als unklar nachgetragen", "gate_core.py", "nie_gesendet = pid in self._nie_gesendet", "nie_gesendet = False"),
    ("T36", "Zwei Blicke auf den Stand widersprechen sich in einer Antwort", "gate_server.py", "nachher = stand or lese_proposal_status", "nachher = lese_proposal_status"),
    ("T37", "Der Not-Aus entwertet offene Tickets nicht", "gate_core.py",
     "            if aktiv:  # Jedes offene Ticket", "            if False:  # Jedes offene Ticket"),
    ("T38", "Alte Datenbank: Tickets von vor dem Not-Aus gelten nach dem Umstieg wieder", "gate_core.py",
     "AND EXISTS (SELECT 1 FROM not_aus)", "AND 0"),
    ("T39", "Ein laufender Aufruf heißt ungeklärt", "gate_core.py", '"laeuft": r["status"] == "EXECUTING" and', '"laeuft": False and'),
    ("T40", "Ein abgebrochener Aufruf heißt „läuft noch“", "gate_core.py", ' and r["proposal_id"] in self._laeuft', ""),
    # Funde vom 30.12.: je Regel ein Mutant
    ("V01", "Eine Kennung nimmt wieder jedes Zeichen", "rules.py", "    elif not KENNUNG.fullmatch(wert):", "    elif False:"),
    ("V02", "Groß und klein ergeben zwei Kennungen und zwei IDs", "rules.py", "return str(sperr_form(wert)).lower()", "return str(sperr_form(wert))"),
    ("V03", "Alte Datenbank: die Sperre einer ID mit Großbuchstaben geht beim Umstieg auf", "gate_core.py",
     "if trenner and (neu := _id_sperrschluessel(mandant, vorschlag)) != alt:", "if False:"),
    ("V04", "Alte Datenbank: die Sperre eines Ziels geht beim Umstieg auf", "gate_core.py",
     'if (neu := gleiche_kennung(r["ziel"])) not in ("", r["ziel"]):', "if False:"),
    ("V05", "Ein Leerzeichen macht aus einer ID eine zweite", "gate_core.py", 'r"[\\x21-\\x7e]{1,200}"', 'r"[\\x20-\\x7e]{1,200}"'),
    ("V06", "Ein unsichtbares Zeichen vor dem Akzent macht einen abgelehnten Text neu", "rules.py",
     "NFKC\", sichtbar.translate(_DOPPELGAENGER)).translate(_DOPPELGAENGER)\n                       if not z.isspace())",
     "NFKC\", wert.translate(_DOPPELGAENGER)).translate(_DOPPELGAENGER)\n                       if not z.isspace() and not zeigt_nichts(z))"),
    ("V07", "Unsichtbare Zeichen verstecken eine IBAN vor dem Filter", "fliesstext_pruefer.py", "for t in (text, gelesener_text(text)))", "for t in (text,))"),
    ("V08", "Im Not-Aus lässt sich eine geänderte Fassung freigeben", "gate_core.py", 'if art != "reject":  # nur Ablehnen', 'if art not in ("reject", "edit"):  # nur Ablehnen'),
    ("V09", "Das Zurücknehmen kennt nur die eine Schreibweise der ID", "gate_core.py",
     '{z["proposal_id"]: _id_sperrschluessel(mandant_id, z["vorschlag_id"]) for z in zeilen}', '{z["proposal_id"]: mandant_id + chr(31) + z["vorschlag_id"] for z in zeilen}'),
    ("V10", "Ein Text nur aus unsichtbaren Zeichen gilt als neuer Inhalt", "rules.py", '{k: v for k, v in form.items() if v != ""}', "form"),
    # Runde 2 vom 30.12.: Funde der erzeugten Varianten und was erzeugte Fehler überlebt hatte
    ("Y01", "Eine strengere Regel gilt nicht für eine alte Karte", "gate_core.py",
     '            if code:\n                grund = f"Seit dem Vorschlag', '            if False:\n                grund = f"Seit dem Vorschlag'),
    ("Y02", "Eine strengere Regel gilt nicht für ein altes Ticket", "gate_core.py",
     '            if code:\n                conn.execute("ROLLBACK")\n                grund = f"Seit der', '            if False:\n                conn.execute("ROLLBACK")\n                grund = f"Seit der'),
    ("Y03", "Eine Karte behält ihre alte Stufe, wenn das Werkzeug riskanter eingestuft wird", "rules.py",
     'return max(gespeichert, bewerte_risiko(bestimme_server_risikofaktoren(tool_name))["stufe"])', "return gespeichert"),
    ("Y04", "Eine falsch geschriebene Quelle macht aus einer falschen Aussage eine ungeprüfte", "rules.py", '        if eintrag["quelle"] not in QUELLEN:', "        if False:"),
    ("Y05", "Ein nachgereichtes Risiko fällt bei gleichem Schlüssel still weg", "gate_core.py", ' and alt.get("risiko_agent", gemeldet) == gemeldet', ""),
    ("Y06", "Eine Liste gilt als Begründung", "rules.py", "        if feld not in KEIN_TEXT and not isinstance(wert, str):\n            return {}, f", "        if False:\n            return {}, f"),
    ("Y07", "Ein unbekanntes Feld wird still übergangen", "rules.py", "    if set(daten) - set(erlaubt):", "    if False:"),
    ("Y08", "Eine Abweisung steht nicht im Protokoll", "gate_server.py", 'if self.command == "POST" and 400 <= status_code < 500 and', "if False and"),
    ("Y09", "Beim Ausführen zählt die Zeit vor dem Warten auf die Datenbank", "gate_core.py",
     "            now = _uhr(jetzt_ts)\n            # Not-Aus (21.12.)", "            # Not-Aus (21.12.)"),
    ("Y10", "Springt die Uhr zurück, bleibt das Protokoll stumm", "protokoll.py", "if not 0 <= jetzt - start < 60:", "if jetzt - start >= 60:"),
    ("Y11", "Zwei Token mit demselben Namen gehen durch", "gate_core.py", "        if len(set(namen)) != len(namen):", "        if False:"),
    ("Y12", "Ein neues Werkzeug legt eine Kampagne an, die es nicht gibt", "gate_core.py",
     'if tool_name in WERKZEUGE_MIT_ZIEL and ziel_zustand.get("campaign_status") == "NEW":', 'if tool_name == "google_ads.pause_campaign" and ziel_zustand.get("campaign_status") == "NEW":'),
    ("Y13", "Zweiter Klick auf etwas Abgeglichenes: die Antwort sagt nicht, was daraus wurde", "gate_server.py", '"OUTCOME_UNKNOWN", "RECONCILED_OK", "ESCALATED_MANUAL")', '"OUTCOME_UNKNOWN", "ESCALATED_MANUAL")'),
    ("Y14", "Ein Nein für ein Ziel verwirft auch fremde Freigaben", "gate_core.py", '            if ziel_einer_aktion(json.loads(r["final_args_json"])) != ziel:', "            if False:"),
    ("Y15", "Zurücknehmen verwirft auch eine Freigabe", "gate_core.py", "WHERE p.proposal_id = ? AND p.status = 'REJECTED' AND", "WHERE p.proposal_id = ? AND"),
    ("Y16", "Wird der erste Aufruf mitten im Vorschlagen unklar, kommt eine zweite Karte", "gate_core.py",
     "                    or self._offen_gleicher_inhalt(conn, mandant_id, tool_name, sperr_hash)\n", ""),
    ("Y17", "Ein Ergebnis nach „unklar“ zählt nicht mehr", "gate_core.py", "AND status IN ('EXECUTING', 'OUTCOME_UNKNOWN')\",\n", "AND status IN ('EXECUTING')\",\n"),
    ("Y18", "Der zweite Abgleich überschreibt den ersten", "gate_core.py", "WHERE proposal_id = ? AND status = 'OUTCOME_UNKNOWN'\"", "WHERE proposal_id = ?\""),
    ("Y19", "Das Aufräumen macht aus einem fertigen Aufruf einen unklaren", "gate_core.py", "UPDATE proposals SET status = ? WHERE proposal_id = ? AND status = 'EXECUTING'\"", "UPDATE proposals SET status = ? WHERE proposal_id = ?\""),
    ("Y20", "Ein laufender Aufruf zählt als Abweichung", "gate_core.py", '"EXPIRED", "EXECUTING", "EXECUTED", "LOGGED_ONLY", "RECONCILED_OK"})', '"EXPIRED", "EXECUTED", "LOGGED_ONLY", "RECONCILED_OK"})'),
    ("Y21", "Ein abgeglichener Fall zählt im Probelauf nicht", "gate_core.py", 'r["status"] in ("EXECUTED", "LOGGED_ONLY", "RECONCILED_OK")', 'r["status"] in ("EXECUTED", "LOGGED_ONLY")'),
    ("Y22", "Eine Fehlversuchs-Flut füllt das Protokoll", "protokoll.py", 'elif event.endswith(".unauthorized") or event in _GEDROSSELT:', 'elif event.endswith(".unauthorized"):'),
    ("T34", "Der Aufruf ging nie raus, die Meldung sagt das Gegenteil", "gate_core.py", "        if not ging_raus:\n", "        if False:\n"),
    ("Z01", "Der Not-Aus direkt vor dem Schreiben zählt nicht mehr", "gate_core.py", '        if self._not_aus_in_conn(conn)["aktiv"]:\n            return "kurz', '        if False:\n            return "kurz'),
    ("Z02", "Ein Nein direkt vor dem Schreiben zählt nicht mehr", "gate_core.py", "        return self._sperrgrund_in_conn(conn, mandant_id, vid, erzeuge_sperr_hash(mandant_id, tool_name, args), tool_name, args)", "        return None"),
    ("Z03", "Ein altes Nein geht mit dem alten Standardwert verloren", "gate_core.py", "pruefe_werkzeug_args(r[\"tool_name\"], roh)[0] or roh)", "roh)"),
    ("Z04", "Ein doppeltes Feld in einer Protokollzeile fällt nicht auf", "protokoll.py", 'if zeile.removesuffix(b"\\r") != json.dumps(', 'if False and zeile != json.dumps('),
    ("Z05", "Karten eines entzogenen Mandanten verdrängen die anderen aus der Liste", "gate_server.py", "LIMIT ? * (SELECT MAX(1, COUNT(DISTINCT mandant_id)) FROM proposals WHERE status = 'PENDING_APPROVAL')", "LIMIT ?"),
    ("Z06", "Eine Mailadresse mit (at) geht ans Modell", "fliesstext_pruefer.py", r"|[\[({]\s?at\s?[\])}]", ""),
    ("Z07", "Nur die Begründung des Agenten gilt als abgeschrieben, seine übrigen Texte nicht", "gate_core.py", '"\\n".join([zitat, *(str(v) for k, v in original_args.items() if k in FLIESSTEXT_FELDER)])', "zitat"),
]

BEGRUENDUNG = {
    "M05": "Erwartet. == und compare_digest liefern dasselbe Ergebnis, der Unterschied ist nur die Laufzeit (Timing-Angriff). Ein Funktionstest kann ihn nicht sehen.",
}


def klingt_nach_luecke(mutationen: list[tuple[str, str, str, str, str]]) -> list[str]:
    """Die Seite zeigt Beschreibung und Begründung. Steht darin ein Wort des Lücken-Wächters, wird klick_test.py rot."""
    return [m[0] for m in mutationen if re.search(LUECKE, f"{m[1]} {BEGRUENDUNG.get(m[0], '')}", re.IGNORECASE)]


def rote_faelle(ergebnisse: list[dict]) -> list[str]:
    """Rot ist: eine Mutation ließ sich nicht anwenden, oder sie überlebt ohne dokumentierten Grund (BEGRUENDUNG)."""
    return [f"{e['id']} {e['status']}" for e in ergebnisse
            if e["status"] == "nicht_angewendet" or (e["status"] == "ueberlebt" and e["id"] not in BEGRUENDUNG)]


def laufe_reihen(ordner: Path, browser: bool = True) -> list[dict]:
    """browser=False: ohne die zwei Browser-Prüfungen. Der Browser lädt nur index.html und data/, eine Mutation in Python ändert dort nichts."""
    aus = []
    # Die Testreihen legen viele kleine Ordner an. Sie landen hier im Ordner der Mutation und gehen mit ihm weg, sonst läuft die Platte voll.
    ablage = ordner.parent / "tmp"
    ablage.mkdir()
    for datei in REIHEN:
        try:
            befehl = [sys.executable, datei] + (["--ohne-browser"] if datei == "test_peec.py" and not browser else [])
            r = subprocess.run(befehl, cwd=ordner, capture_output=True, text=True, timeout=600, env={**os.environ, "TMPDIR": str(ablage)})
            code = r.returncode
            zeile = next((z for z in reversed(r.stdout.splitlines()) if z.startswith("Ergebnis")), "")
            if not zeile and r.stderr.strip():
                zeile = "Absturz: " + r.stderr.strip().splitlines()[-1][:120]
        except subprocess.TimeoutExpired:
            code, zeile = -1, "Zeitüberschreitung"
        aus.append({"reihe": datei, "exit_code": code, "zeile": zeile})
    return aus


def erkannt_durch(reihen: list[dict]) -> str | None:
    """Wie fiel der Fehler auf? „pruefung“: eine Reihe lief durch und zählte Fehler. „absturz“: Reihen brachen nur ab. None: gar nicht."""
    rot = [r for r in reihen if r["exit_code"] != 0]
    if not rot:
        return None
    return "pruefung" if any(r["zeile"].startswith("Ergebnis") for r in rot) else "absturz"


def fuehre_zusammen(alt_daten: dict, neu: list[dict], jetzt: str, gueltig: set[str]) -> list[dict]:
    """--nur: neue Ergebnisse ersetzen alte. Jedes trägt die Zeit seines eigenen Laufs, ein altes bekommt kein neues Datum (26.12.)."""
    neu_je_id = {e["id"]: {**e, "zeit": jetzt} for e in neu}
    alte = [{**e, "zeit": e.get("zeit", alt_daten.get("zeit"))} for e in alt_daten["mutationen"] if e["id"] in gueltig]
    return [neu_je_id.pop(e["id"], e) for e in alte] + list(neu_je_id.values())


def aelteste_zeit(ergebnisse: list[dict]) -> str:
    """Die Zeit über allem ist die des ältesten Ergebnisses. Neuer ist die Aufzeichnung als Ganzes nicht."""
    return min(e["zeit"] for e in ergebnisse)


def kopie(ziel: Path) -> Path:
    repo = ziel / "repo"
    # docs ohne Bilder mitnehmen: test_peec liest PEEC_SPEC.md, BAUWEG.md und RECHERCHE.md
    shutil.copytree(HIER, repo, ignore=shutil.ignore_patterns(".git", "__pycache__", "politur-bilder", "*.jpg", "*.mp4", "*.sqlite*", "audit.jsonl*"))
    return repo


def main() -> int:
    # --nur M19,M20: nur diese Mutationen neu laufen lassen und in data/mutationstest-data.js ersetzen (nach einer Korrektur am Anker)
    nur = next((a.split("=", 1)[1].split(",") for a in sys.argv[1:] if a.startswith("--nur=")), None)
    if luecken := klingt_nach_luecke(MUTATIONEN):  # vor dem langen Lauf, nicht erst auf der Seite
        print(f"Beschreibung klingt nach einer Datenlücke, bitte anders schreiben: {', '.join(luecken)}")
        return 1

    def pruefe(m: tuple[str, str, str, str, str]) -> dict:
        mid, was, datei, alt, neu = m
        if shutil.disk_usage(t).free < 500_000_000:  # ein Absturz bei voller Platte sähe aus wie "erkannt"
            raise RuntimeError(f"{mid}: weniger als 500 MB frei, Mutationstest abgebrochen")
        repo = kopie(Path(t) / mid)
        pfad = repo / datei
        text = pfad.read_text(encoding="utf-8")
        treffer = text.count(alt)
        if treffer != 1:
            print(f"{mid} NICHT ANGEWENDET ({treffer} Fundstellen)", flush=True)
            return {"id": mid, "was": was, "datei": datei, "status": "nicht_angewendet", "fundstellen": treffer}
        pfad.write_text(text.replace(alt, neu), encoding="utf-8")
        reihen = laufe_reihen(repo, browser=datei == "index.html")
        shutil.rmtree(repo.parent, ignore_errors=True)
        rot = [r for r in reihen if r["exit_code"] != 0]
        wie = erkannt_durch(reihen)
        status = "erkannt" if wie else "ueberlebt"
        print(f"{mid} {status.upper():10} {wie or '-':9} {', '.join(r['reihe'] for r in rot) or '-'}", flush=True)
        return {
            "id": mid, "was": was, "datei": datei, "status": status,
            "rot_in": [r["reihe"] for r in rot],
            "erkannt_durch": wie,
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
    jetzt = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    alt_daten = daten.lies("mutationstest") if nur is not None else {"mutationen": []}
    ergebnisse = fuehre_zusammen(alt_daten, ergebnisse, jetzt, {m[0] for m in MUTATIONEN})
    erkannt = sum(1 for e in ergebnisse if e["status"] == "erkannt")
    nur_absturz = sum(1 for e in ergebnisse if e.get("erkannt_durch") == "absturz")
    daten.schreibe("mutationstest", {
        "zeit": aelteste_zeit(ergebnisse),
        "original": original,
        "erkannt": erkannt,
        "nur_absturz": nur_absturz,
        "gesamt": len(ergebnisse),
        "mutationen": ergebnisse,
    }, "mutationstest.py")
    print(f"\nErgebnis (Mutationstest): {erkannt} von {len(ergebnisse)} erkannt, davon {nur_absturz} nur durch einen Absturz.")
    rot = rote_faelle(ergebnisse)
    if rot:
        print("Rot:", ", ".join(rot))
    return 1 if rot else 0


if __name__ == "__main__":
    sys.exit(main())
