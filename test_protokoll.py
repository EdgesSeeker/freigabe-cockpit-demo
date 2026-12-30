"""Testreihe Protokoll und Sperre, Teil 2 (17.12.): die drei kleineren Funde aus der Zustandsanalyse.

F2  Verwerfen über /v1/live/discard steht mit dem Reviewer im Protokoll, nicht als system/gate, dazu live.discard.
F6  Ein abgelaufener Vorschlag lässt sich ablehnen, die Ablehnung sperrt den Inhalt. Freigeben bleibt 410.
F4  Ein Absturz zwischen Speichern und Protokoll lässt keinen Zustandswechsel ohne Eintrag zurück (Outbox, Abgleich beim Start).
Jeder Fall hat eine Gegenprobe: ohne den Fix ist er rot (warum es so gebaut ist: docs/PEEC_SPEC.md, Entscheidungen am Kern).
Läuft ohne Zusatzpakete: python test_protokoll.py
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path

from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import DEMO_EXECUTOR_TOKEN as EXECUTOR
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from gate_core import FreigabeGate

ERWARTETE_ANZAHL = 13
ergebnisse: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok, detail))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail:
        print(f"          {detail}")


def neues_gate(ordner: Path | None = None) -> FreigabeGate:
    t = ordner or Path(tempfile.mkdtemp(prefix="protokoll-"))
    return FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl")


def vorschlag(g: FreigabeGate, vid: str, budget: int, **extra) -> tuple[int, dict]:
    return g.erstelle_proposal(AGENT, {
        "mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "vorschlag_id": vid,
        "idempotency_key": vid, "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": budget},
    }, **extra)


def post(port: int, pfad: str, daten: dict, token: str) -> tuple[int, dict]:
    req = urllib.request.Request(f"http://127.0.0.1:{port}{pfad}", data=json.dumps(daten).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Api-Token": token})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def drosselung() -> None:
    """30.12.: Wer in Schleife abgewiesen wird, füllt das Protokoll nicht. Und eine Uhr, die zurückspringt, macht es nicht stumm."""
    def zeilen(event: str, zeiten: list[int], code: int = 403, wer: str = "a", **details: object) -> list[dict]:
        g = neues_gate()
        for t in zeiten:
            g._log_audit(event=event, status_code=code, akteur_rolle="agent", akteur_id=wer, details=dict(details), jetzt_ts=t)
        return [{k: e.get(k) for k in ("ts", "zusammengefasst_vorher")} for e in g.lese_audit_log()]

    einmal = ("proposal.unauthorized", "execute.forbidden_role", "execute.reconcile.forbidden_role", "execute.resolve.forbidden_role", "http.internal_error")
    falsch = {e: z for e in einmal if (z := zeilen(e, [1000] * 30 + [1059, 1060])) != [{"ts": 1000, "zusammengefasst_vorher": None}, {"ts": 1060, "zusammengefasst_vorher": 30}]}
    check("Ohne gültiges Token oder mit falscher Rolle: eine Zeile je Minute, der Rest wird gezählt", not falsch, str(falsch) if falsch else "")
    z = zeilen("http.abgewiesen", [1000] * 30 + [1060])
    check("Andere Abweisungen: zehn Zeilen je Minute, der Rest wird gezählt", len(z) == 11 and z[-1] == {"ts": 1060, "zusammengefasst_vorher": 20}, str(z[-1]))
    check("Ein Zustandswechsel aus der Outbox wird nie gedrosselt", len(zeilen("approval.expired_unexecuted", [1000] * 30, code=410, outbox_id=1)) == 30)
    zurueck = [len(zeilen(e, [5000] * 30 + [1000])) for e in ("proposal.unauthorized", "http.abgewiesen")]
    check("Springt die Uhr zurück, schreibt das Protokoll weiter", zurueck == [2, 11], str(zurueck))


def main() -> int:
    print("Testreihe Protokoll: Verwerfen, Ablehnen nach Fristende, Absturz zwischen Speichern und Protokoll")

    # F2: Verwerfen über /live durch einen Menschen
    import gate_server

    g = neues_gate()
    _, p = vorschlag(g, "d1", 110)
    g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "Worker fällt aus"})
    server = gate_server.erstelle_server(g, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        code, antwort = post(server.server_address[1], "/v1/live/discard", {"proposal_id": p["proposal_id"]}, REVIEWER)
    finally:
        server.shutdown()
    log = g.lese_audit_log()
    verwerfen = [e for e in log if e["event"] == "approval.expired_unexecuted" and e.get("proposal_id") == p["proposal_id"]]
    live = [e for e in log if e["event"] == "live.discard"]
    check("F2 Verwerfen über /live: der Reviewer steht im Protokoll, Grund verworfen, nicht system/gate",
          code == 200 and len(verwerfen) == 1 and verwerfen[0]["akteur_rolle"] == "reviewer" and "verworfen" in verwerfen[0]["grund"],
          f"HTTP {code}, Eintrag {[(e['akteur_rolle'], e['akteur_id'], e['grund']) for e in verwerfen]}")
    check("F2 dazu ein eigener live.discard-Eintrag mit dem Reviewer, die Kette bleibt gültig",
          len(live) == 1 and live[0]["akteur_rolle"] == "reviewer" and g.pruefe_audit_kette()["gueltig"],
          f"{[(e['akteur_rolle'], e.get('grund')) for e in live]}")

    # F6: Ablehnen nach Fristende zählt und sperrt
    import time

    g = neues_gate()
    alt = time.time() - 120
    _, p = g.erstelle_proposal(AGENT, {
        "mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "vorschlag_id": "y1", "idempotency_key": "y1",
        "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 140}, "proposal_ttl_seconds": 60}, jetzt_ts=alt)
    c_rej, d_rej = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"decision": "reject", "notiz": "nie wieder"})
    c_neu, _ = vorschlag(g, "y2", 140)
    check("F6 Ablehnen eines abgelaufenen Vorschlags: 200, der Inhalt ist danach gesperrt (neu anlegen 403)",
          c_rej == 200 and d_rej.get("gesperrt_gegen_wiederholung") is True and c_neu == 403, f"reject {c_rej}, neu {c_neu}")

    g = neues_gate()
    alt = time.time() - 120
    _, p = g.erstelle_proposal(AGENT, {
        "mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "vorschlag_id": "z1", "idempotency_key": "z1",
        "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 145}, "proposal_ttl_seconds": 60}, jetzt_ts=alt)
    c_app, _ = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "zu spät"})
    c_rej, _ = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"decision": "reject", "notiz": "dann eben nein"})
    c_neu, _ = vorschlag(g, "z2", 145)
    check("F6 Freigeben nach Fristende bleibt 410, ein Ablehnen danach sperrt trotzdem",
          c_app == 410 and c_rej == 200 and c_neu == 403, f"approve {c_app}, reject {c_rej}, neu {c_neu}")

    g = neues_gate()
    _, p = vorschlag(g, "w1", 111)
    g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "gleich verwerfen"})
    g.verwerfe_abgelaufene_freigaben(nur_id=p["proposal_id"], sofort=True, akteur=("reviewer", "test"))
    c_rej, _ = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"decision": "reject", "notiz": "nachträglich"})
    check("F6 Gegenprobe: eine schon freigegebene, dann verworfene Freigabe bleibt entschieden (409), die Kette ist gültig",
          c_rej == 409 and g.pruefe_audit_kette()["gueltig"], f"reject {c_rej}")

    # F4: Absturz zwischen Commit und Log
    import sqlite3

    def absturz_bei(gate: FreigabeGate, ereignis: str) -> None:
        original = gate._log_audit

        def kaputt(**kw):
            if kw.get("event") == ereignis:
                raise OSError("Platte voll (simuliert)")
            return original(**kw)
        gate._log_audit = kaputt  # type: ignore[method-assign]

    ordner = Path(tempfile.mkdtemp(prefix="absturz-"))
    g = neues_gate(ordner)
    _, p = vorschlag(g, "c1", 125)
    absturz_bei(g, "decision.approved")
    try:
        g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "Absturz-Test"})
        abgestuerzt = False
    except OSError:
        abgestuerzt = True
    db = sqlite3.connect(ordner / "gate.sqlite")
    status = db.execute("SELECT status FROM proposals WHERE proposal_id = ?", (p["proposal_id"],)).fetchone()[0]
    vorher = [e["event"] for e in g.lese_audit_log()]
    neu = neues_gate(ordner)  # Neustart: Abgleich beim Start
    nachher = [e["event"] for e in neu.lese_audit_log()]
    try:
        rest = db.execute("SELECT COUNT(*) FROM audit_outbox").fetchone()[0]
    except sqlite3.OperationalError:
        rest = None  # ohne Fix gibt es keine Outbox
    check("F4 Absturz nach dem Speichern der Freigabe: nach dem Neustart steht decision.approved im Protokoll",
          abgestuerzt and status == "APPROVED" and "decision.approved" not in vorher and nachher.count("decision.approved") == 1 and rest == 0,
          f"Status {status}, vorher {vorher}, nachher {nachher}, Outbox {rest}")
    check("F4 die Audit-Kette ist nach dem Nachtragen gültig", neu.pruefe_audit_kette()["gueltig"], str(neu.pruefe_audit_kette().get("grund", "")))

    ordner = Path(tempfile.mkdtemp(prefix="absturz-"))
    g = neues_gate(ordner)
    _, p = vorschlag(g, "c2", 126)
    _, frei = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "Absturz beim Ausführen"})
    absturz_bei(g, "execute.succeeded")
    try:
        g.fuehre_aus(EXECUTOR, {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget",
                                "args": frei["final_args"], "ticket": frei["ticket"]})
    except OSError:
        pass
    neu = neues_gate(ordner)
    ev = [e["event"] for e in neu.lese_audit_log()]
    check("F4 Absturz nach dem Ausführen: execute.succeeded wird beim Start genau einmal nachgetragen, die Kette ist gültig",
          ev.count("execute.succeeded") == 1 and neu.pruefe_audit_kette()["gueltig"], f"{ev}")

    # Absturz nach dem Schreiben ins Log, vor dem Löschen aus der Outbox: kein doppelter Eintrag
    ordner = Path(tempfile.mkdtemp(prefix="absturz-"))
    g = neues_gate(ordner)
    _, p = vorschlag(g, "c3", 127)
    g.entscheide_proposal(REVIEWER, p["proposal_id"], {"decision": "reject", "notiz": "nein"})
    letzter = g.lese_audit_log()[-1]
    db = sqlite3.connect(ordner / "gate.sqlite")
    try:
        db.execute("INSERT INTO audit_outbox (outbox_id, eintrag_json) VALUES (?, ?)", (letzter["outbox_id"], json.dumps({
            "event": "decision.rejected", "status_code": 200, "akteur_rolle": "reviewer", "akteur_id": letzter["akteur_id"],
            "details": {"proposal_id": p["proposal_id"]}, "jetzt_ts": letzter["ts"]})))
        db.commit()
        neu = neues_gate(ordner)
        ev = [e["event"] for e in neu.lese_audit_log()]
        ok = (ev.count("decision.rejected") == 1 and db.execute("SELECT COUNT(*) FROM audit_outbox").fetchone()[0] == 0
              and neu.pruefe_audit_kette()["gueltig"])
    except (sqlite3.OperationalError, KeyError) as fehler:
        ok, ev = False, [f"ohne Outbox: {fehler}"]
    check("F4 schon geschrieben, aber noch in der Outbox: beim Start kein doppelter Eintrag", ok, f"{ev}")

    drosselung()

    bestanden = sum(1 for _, ok, _ in ergebnisse if ok)
    print(f"\nErgebnis (Protokoll): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL else 1


if __name__ == "__main__":
    sys.exit(main())
