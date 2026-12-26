"""Testreihe Ausgang unbekannt (OUTCOME_UNKNOWN, 17.12.).

Das Ticket wird verbraucht, bevor der Schreibaufruf rausgeht. Kommt keine klare Antwort, steht der Vorgang auf
OUTCOME_UNKNOWN, ohne Neuversuch. Ein reiner Lese-Abgleich führt zu RECONCILED_OK, RECONCILED_NOT_EXECUTED oder,
nach der Frist, ESCALATED_MANUAL. Erst nach RECONCILED_NOT_EXECUTED darf derselbe Inhalt neu vorgeschlagen werden.
Die Abläufe: das Zielsystem wird für den Test ausgetauscht (Zeitüberschreitung vor oder nach
dem Schreiben, Ablehnung, Absturz zwischen Aufruf und Ergebnis).
Läuft ohne Zusatzpakete: python test_ausgang.py
"""

from __future__ import annotations

import sqlite3
import sys
import tempfile
import time
from pathlib import Path

import gate_core
from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import DEMO_EXECUTOR_TOKEN as EXECUTOR
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from gate_core import FreigabeGate

ERWARTETE_ANZAHL = 12
ergebnisse: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok, detail))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail:
        print(f"          {detail}")


class Prozessende(BaseException):
    """Simuliert, dass der Prozess zwischen Aufruf und Ergebnis stirbt (kein Exception, wird nicht abgefangen)."""


def neues_gate(ordner: Path | None = None) -> FreigabeGate:
    t = ordner or Path(tempfile.mkdtemp(prefix="ausgang-"))
    return FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl")


def freigabe(g: FreigabeGate, vid: str, budget: int) -> dict:
    _, p = g.erstelle_proposal(AGENT, {
        "mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "vorschlag_id": vid,
        "idempotency_key": vid, "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": budget}})
    _, d = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "Budget geprüft"})
    return d


def ausfuehren(g: FreigabeGate, d: dict) -> tuple[int, dict]:
    return g.fuehre_aus(EXECUTOR, {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget",
                                   "args": d["final_args"], "ticket": d["ticket"]})


def budget(g: FreigabeGate) -> int | None:
    conn = sqlite3.connect(g.db_pfad)
    conn.row_factory = sqlite3.Row
    try:
        return g._lese_ziel_zustand_in_conn(conn, "alpenblick-hotel", "skiurlaub-tirol").get("daily_budget_eur")
    finally:
        conn.close()


def zaehler(g: FreigabeGate, verhalten: str) -> dict:
    """Tauscht den Schreibaufruf aus und zählt, wie oft er gerufen wird."""
    echt = g._schreibe_simuliertes_ziel
    z = {"aufrufe": 0}

    def ziel(**kw):
        z["aufrufe"] += 1
        if verhalten == "timeout_nach_schreiben":
            echt(**kw)
            raise gate_core.ZielUnklar("Zeitüberschreitung nach 30 s")
        if verhalten == "timeout_vor_schreiben":
            raise gate_core.ZielUnklar("Verbindung abgebrochen")
        if verhalten == "abgelehnt":
            raise gate_core.ZielAbgelehnt("422 ungültiges Budget")
        if verhalten == "fremd_geaendert":
            g.simuliere_externe_aenderung("alpenblick-hotel", "skiurlaub-tirol", 99)
            raise gate_core.ZielUnklar("HTTP 503")
        if verhalten == "absturz":
            echt(**kw)
            raise Prozessende()
        return echt(**kw)
    g.ziel_schreiben = ziel
    return z


def status(g: FreigabeGate, pid: str) -> str:
    conn = sqlite3.connect(g.db_pfad)
    try:
        return conn.execute("SELECT status FROM proposals WHERE proposal_id = ?", (pid,)).fetchone()[0]
    finally:
        conn.close()


def main() -> int:
    print("Testreihe Ausgang unbekannt: Ticket vor dem Aufruf verbraucht, kein Neuversuch, Lese-Abgleich")
    if not hasattr(FreigabeGate, "gleiche_ab"):
        print("  Gate kennt OUTCOME_UNKNOWN nicht (Stand vor dem Bau).")
        print(f"\nErgebnis (Ausgang): 0/{ERWARTETE_ANZAHL} Prüfungen bestanden.")
        return 1

    # 1. Zeitüberschreitung nach dem Schreiben: angekommen, aber keine Antwort
    g = neues_gate()
    d = freigabe(g, "t1", 120)
    z = zaehler(g, "timeout_nach_schreiben")
    c, e = ausfuehren(g, d)
    pid = d["ticket"]["proposal_id"]
    check("Zeitüberschreitung: 504 outcome_unknown, Status OUTCOME_UNKNOWN, genau ein Schreibaufruf",
          c == 504 and e.get("error") == "outcome_unknown" and status(g, pid) == "OUTCOME_UNKNOWN" and z["aufrufe"] == 1,
          f"{c} {e.get('error')}, Status {status(g, pid)}, Aufrufe {z['aufrufe']}")
    c2, e2 = ausfuehren(g, d)
    check("Nie zwei Schreibaufrufe pro Ticket: dasselbe Ticket noch einmal ergibt 409, der Zähler bleibt 1",
          c2 == 409 and z["aufrufe"] == 1, f"{c2} {e2.get('error')}, Aufrufe {z['aufrufe']}")
    c_neu, e_neu = g.erstelle_proposal(AGENT, {
        "mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "vorschlag_id": "t1b",
        "idempotency_key": "t1b", "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 120}})
    check("Solange der Ausgang offen ist, kommt kein neuer Vorschlag gleichen Inhalts (409 ausfuehrung_unklar)",
          c_neu == 409 and e_neu.get("code") == "ausfuehrung_unklar", f"{c_neu} {e_neu.get('code')}")
    c_r, r = g.gleiche_ab(REVIEWER, pid)
    check("Lese-Abgleich findet die Änderung: RECONCILED_OK, das Budget steht auf 120",
          c_r == 200 and r.get("status") == "RECONCILED_OK" and budget(g) == 120, f"{c_r} {r.get('status')}, Budget {budget(g)}")

    # 1b. Zwei Geschwister schon freigegeben: der erste wird unklar, der zweite darf nicht senden (gefunden von modell_gate.py)
    g = neues_gate()
    d1 = freigabe(g, "g1", 125)
    d2 = freigabe(g, "g2", 125)
    # nie angekommen: der Zielzustand bleibt gleich, die Witness-Prüfung allein würde den zweiten Aufruf durchlassen
    z = zaehler(g, "timeout_vor_schreiben")
    ausfuehren(g, d1)
    c, e = ausfuehren(g, d2)
    check("Geschwister mit eigenem Ticket sendet nicht, solange derselbe Inhalt unklar ist (409 ausfuehrung_unklar)",
          c == 409 and e.get("error") == "ausfuehrung_unklar" and z["aufrufe"] == 1, f"{c} {e.get('error')}, Aufrufe {z['aufrufe']}")

    # 2. Zeitüberschreitung vor dem Schreiben: nie angekommen
    g = neues_gate()
    d = freigabe(g, "t2", 130)
    zaehler(g, "timeout_vor_schreiben")
    ausfuehren(g, d)
    pid = d["ticket"]["proposal_id"]
    c_r, r = g.gleiche_ab(REVIEWER, pid, jetzt_ts=time.time() + gate_core.ABGLEICH_MINDESTWARTE_SEK)
    g.ziel_schreiben = g._schreibe_simuliertes_ziel
    d_neu = freigabe(g, "t2b", 130)
    c_neu, _ = ausfuehren(g, d_neu) if d_neu.get("ticket") else (0, {})
    check("Nicht angekommen: RECONCILED_NOT_EXECUTED, erst dann geht ein neuer Vorschlag mit neuem Ticket durch",
          c_r == 200 and r.get("status") == "RECONCILED_NOT_EXECUTED" and c_neu == 200 and budget(g) == 130,
          f"Abgleich {r.get('status')}, neu ausgeführt {c_neu}, Budget {budget(g)}")

    # 3. Eindeutige Ablehnung durch das Ziel
    g = neues_gate()
    vorher = budget(g)
    d = freigabe(g, "t3", 140)
    zaehler(g, "abgelehnt")
    c, e = ausfuehren(g, d)
    check("Das Ziel lehnt eindeutig ab: 409 FAILED_DEFINITE, nichts geändert",
          c == 409 and e.get("status") == "FAILED_DEFINITE" and budget(g) == vorher, f"{c} {e.get('status')}, Budget {budget(g)}")

    # 4. Unklar bleibt unklar: erst nach der Frist an einen Menschen
    g = neues_gate()
    d = freigabe(g, "t4", 150)
    zaehler(g, "fremd_geaendert")
    ausfuehren(g, d)
    pid = d["ticket"]["proposal_id"]
    c_frueh, r_frueh = g.gleiche_ab(REVIEWER, pid)
    c_spaet, r_spaet = g.gleiche_ab(REVIEWER, pid, jetzt_ts=time.time() + gate_core.UNKNOWN_FRIST_SEK + 60)
    check("Unklarer Abgleich bleibt OUTCOME_UNKNOWN, nach der Frist ESCALATED_MANUAL",
          c_frueh == 202 and r_frueh.get("status") == "OUTCOME_UNKNOWN" and c_spaet == 200 and r_spaet.get("status") == "ESCALATED_MANUAL",
          f"früh {c_frueh} {r_frueh.get('status')}, spät {c_spaet} {r_spaet.get('status')}")

    # 5. Absturz zwischen Aufruf und Ergebnis, dann Neustart
    ordner = Path(tempfile.mkdtemp(prefix="ausgang-absturz-"))
    g = neues_gate(ordner)
    d = freigabe(g, "t5", 160)
    zaehler(g, "absturz")
    try:
        ausfuehren(g, d)
        gestorben = False
    except Prozessende:
        gestorben = True
    pid = d["ticket"]["proposal_id"]
    zwischen = status(g, pid)
    neu = neues_gate(ordner)  # Neustart: EXECUTING wird OUTCOME_UNKNOWN, dann Lese-Abgleich
    ev = [x["event"] for x in neu.lese_audit_log()]
    check("Absturz zwischen Aufruf und Ergebnis: nach dem Neustart OUTCOME_UNKNOWN und Abgleich RECONCILED_OK",
          gestorben and zwischen == "EXECUTING" and status(neu, pid) == "RECONCILED_OK"
          and "execute.outcome_unknown" in ev and "execute.reconciled_ok" in ev,
          f"zwischen {zwischen}, danach {status(neu, pid)}")
    check("Die Audit-Kette ist nach Absturz und Abgleich gültig", neu.pruefe_audit_kette()["gueltig"], "")

    # 6. Nur ein Reviewer darf abgleichen
    c_agent, _ = neu.gleiche_ab(AGENT, pid)
    check("Abgleich mit Agent-Token ergibt 403", c_agent == 403, f"{c_agent}")

    # 7. Neues Werkzeug mit Ziel eingetragen, der Schreibweg aber vergessen: ablehnen, nicht das Falsche tun
    vorher = gate_core.WERKZEUGE_MIT_ZIEL
    gate_core.WERKZEUGE_MIT_ZIEL = (*vorher, "google_ads.neu")
    try:
        g = neues_gate()
        g.ziel_schreiben(mandant_id="alpenblick-hotel", tool_name="google_ads.neu", args={"campaign_id": "skiurlaub-tirol"}, campaign_id="skiurlaub-tirol",
                         zustand_vorher=g.lese_ziel_zustand("alpenblick-hotel", "skiurlaub-tirol"), proposal_id="neu", jetzt_ts=1)
        grund = "kein Fehler"
    except gate_core.ZielAbgelehnt as err:
        grund = str(err)
    finally:
        gate_core.WERKZEUGE_MIT_ZIEL = vorher
    danach = g.lese_ziel_zustand("alpenblick-hotel", "skiurlaub-tirol")["campaign_status"]
    check("Werkzeug ohne Schreibweg wird abgelehnt und pausiert nicht die Kampagne", "Schreibweg" in grund and danach != "PAUSED", f"{grund}, {danach}")

    bestanden = sum(1 for _, ok, _ in ergebnisse if ok)
    print(f"\nErgebnis (Ausgang): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL else 1


if __name__ == "__main__":
    sys.exit(main())
