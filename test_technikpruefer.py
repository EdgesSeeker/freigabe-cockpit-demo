"""Funde des Technik-Prüfers (26.12.): Was nicht feststeht, heißt nicht „nicht ausgeführt“.

B1  Dauert das Schreiben länger oder klemmt danach die Datenbank, ist der Ausgang unklar. Kein Vorgang hängt bis zum Neustart.
B2  „Nicht ausgeführt“ schließt der Lese-Abgleich erst nach einer Mindestwartezeit, auch nach einem Neustart.
B3  Ein Werkzeug ohne Zielsystem endet auf „nur protokolliert“, nicht auf „ausgeführt“.
B4  /live zeigt jeden ungeklärten Vorgang, bis er geklärt ist. Den echten Klick prüft test_browser.py.
F1 bis F9  Zweite Runde: zweiter Start, zweiter Klick, ein Nein mitten im Vorschlag, zwei Vorgänge auf einem Ziel.
Dazu der Mutationstest selbst und eine halbe letzte Zeile im Protokoll.
Die sechs eingebauten Fehler, die am öffentlichen Stand überlebten, stehen als T01 bis T06 im Mutationstest. T02 bis T06 fängt diese Reihe,
T01 (Pause von 12 Stunden beim Ändern) fängt test_offene_punkte.py.
Jede Prüfung läuft für sich: Stürzt eine ab, laufen die anderen weiter. Gibt es nur Abstürze, fehlt die Ergebniszeile,
damit der Mutationstest das nicht für einen Fund hält.
Läuft ohne Zusatzpakete: python test_technikpruefer.py
"""

from __future__ import annotations

import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

import gate_core
import gate_server
import mutationstest
from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import DEMO_EXECUTOR_TOKEN as EXECUTOR
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from gate_core import UNKNOWN_FRIST_SEK, DatenSperre, FreigabeGate

ERWARTETE_ANZAHL = 52
MANDANT, KAMPAGNE, ANDERE = "alpenblick-hotel", "skiurlaub-tirol", "winter-spa-tirol"
T0 = 1_800_000_000
WARTEZEIT = getattr(gate_core, "ABGLEICH_MINDESTWARTE_SEK", 0)
ergebnisse: list[tuple[str, bool]] = []
abstuerze: list[str] = []
_OHNE_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def pruefe(name: str, fall: Callable[[], tuple[bool, Any]]) -> None:
    try:
        ok, detail = fall()
    except Exception as err:  # noqa: BLE001
        ok, detail = False, f"Absturz im Fall: {type(err).__name__}: {err}"
        abstuerze.append(name)
    ergebnisse.append((name, bool(ok)))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if not ok:
        print(f"          {detail}")


def neues_gate(ordner: Path | None = None) -> FreigabeGate:
    t = ordner or Path(tempfile.mkdtemp(prefix="technik-"))
    return FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl")


@contextmanager
def server_zu(g: FreigabeGate) -> Iterator[int]:
    server = gate_server.erstelle_server(g, port=0)
    server.handle_error = lambda *_: None  # type: ignore[method-assign]  # der Worker legt in manchen Fällen mit Absicht vorher auf
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


def ruf(port: int, pfad: str, body: dict | None = None, token: str = REVIEWER) -> tuple[int, Any]:
    req = urllib.request.Request(f"http://127.0.0.1:{port}{pfad}", data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "X-Api-Token": token})
    try:
        with _OHNE_PROXY.open(req, timeout=30) as r:
            code, roh = r.status, r.read().decode()
    except urllib.error.HTTPError as err:
        code, roh = err.code, err.read().decode()
    return code, (roh if roh.startswith("<!") else json.loads(roh or "{}"))


def vorschlag(g: FreigabeGate, vid: str, args: dict, tool: str = "google_ads.set_budget", ts: float = T0) -> str:
    _, p = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": tool, "vorschlag_id": vid, "idempotency_key": vid, "args": args}, jetzt_ts=ts)
    return p["proposal_id"]


def budget_vorschlag(g: FreigabeGate, vid: str, budget: int = 140, kampagne: str = KAMPAGNE, ts: float = T0) -> str:
    return vorschlag(g, vid, {"campaign_id": kampagne, "daily_budget_eur": budget}, ts=ts)


def klick(g: FreigabeGate, pid: str, **mehr: Any) -> dict:
    return {"decision": "approve", "notiz": "Budget geprüft", "display_hash": g.anzeige_hash(pid)} | mehr


def freigabe(g: FreigabeGate, vid: str, ts: float = T0, **kw: Any) -> dict:
    pid = budget_vorschlag(g, vid, ts=ts, **kw)
    return {**g.entscheide_proposal(REVIEWER, pid, klick(g, pid), jetzt_ts=ts)[1], "pid": pid}


def ausfuehren(g: FreigabeGate, d: dict, ts: float = T0, tool: str = "google_ads.set_budget") -> tuple[int, dict]:
    return g.fuehre_aus(EXECUTOR, {"mandant_id": MANDANT, "tool_name": tool, "args": d["final_args"], "ticket": d["ticket"]}, jetzt_ts=ts)


def status(g: FreigabeGate, pid: str) -> str:
    with g._connect() as conn:
        return conn.execute("SELECT status FROM proposals WHERE proposal_id = ?", (pid,)).fetchone()[0]


def budget(g: FreigabeGate, kampagne: str = KAMPAGNE) -> int:
    return g.lese_ziel_zustand(MANDANT, kampagne)["daily_budget_eur"]


def ereignisse(g: FreigabeGate) -> list[str]:
    return [e["event"] for e in g.lese_audit_log()]


def antwort_verloren(g: FreigabeGate, *, schreibt: bool = False) -> None:
    echt = g._schreibe_simuliertes_ziel

    def ziel(**k: Any) -> dict:
        if schreibt:
            echt(**k)
        raise TimeoutError("Antwort verloren")
    g.ziel_schreiben = ziel  # type: ignore[method-assign]


def speichern_klemmt(g: FreigabeGate, wie_oft: int) -> None:
    """Die Datenbank nimmt das Ergebnis die ersten wie_oft Male nicht an."""
    echt, rest = g._setze_ergebnis, [wie_oft]

    def kaputt(*a: Any, **k: Any) -> None:
        if rest[0] > 0:
            rest[0] -= 1
            raise sqlite3.OperationalError("database is locked")
        echt(*a, **k)
    g._setze_ergebnis = kaputt  # type: ignore[method-assign]


# --- B1: Der Ausgang steht nicht fest -------------------------------------------------------------------------------

def b1_langsames_ziel() -> tuple[bool, Any]:
    """Der Worker wartet kürzer, als das Ziel braucht. Während das Schreiben läuft, sagt nichts „nicht ausgeführt“."""
    g, weiter = neues_gate(), threading.Event()
    echt = g._schreibe_simuliertes_ziel

    def langsam(**k: Any) -> dict:
        weiter.wait(20)
        return echt(**k)
    g.ziel_schreiben = langsam  # type: ignore[method-assign]
    vorher = gate_server.WORKER_WARTEN_SEK
    gate_server.WORKER_WARTEN_SEK = 0.5
    try:
        with server_zu(g) as port:
            pid = budget_vorschlag(g, "b1", ts=time.time())
            _, r = ruf(port, "/v1/live/decide", {"proposal_id": pid, **klick(g, pid)})
            with g._connect() as conn:  # der Aufruf läuft schon eine Weile
                conn.execute("UPDATE dispatches SET gesendet_at = gesendet_at - 60 WHERE proposal_id = ?", (pid,))
            _, u = ruf(port, "/v1/live/overview")
            c_ab, ab = ruf(port, "/v1/reconcile", {"proposal_id": pid})
            waehrend = status(g, pid)
            weiter.set()
            ende = time.time() + 10
            while status(g, pid) == "EXECUTING" and time.time() < ende:
                time.sleep(0.05)
    finally:
        gate_server.WORKER_WARTEN_SEK = vorher
        weiter.set()
    zeile = [z["status"] for z in u["unklar"] if z["proposal_id"] == pid]
    ok = (r["ausfuehrung"]["error"] == "outcome_unknown" and r["ausgefuehrt"] is False and zeile == ["EXECUTING"]
          and c_ab == 409 and "läuft noch" in ab["grund"] and waehrend == "EXECUTING" and status(g, pid) == "EXECUTED" and budget(g) == 140)
    return ok, f"{r['ausfuehrung']} | Liste {zeile} | Abgleich {c_ab} {ab} | {waehrend} -> {status(g, pid)}, Budget {budget(g)}"


def b1_noch_nicht_begonnen() -> tuple[bool, Any]:
    """Zeit um, und das Gate hat das Ticket noch nicht angefasst: Die Anfrage kann noch drankommen."""
    g = neues_gate()
    pid = freigabe(g, "wartet", ts=time.time())["pid"]
    c, r = gate_server.lies_nach_worker_fehler(g, pid, 502, {"error": "worker_failed", "grund": "Zeit um"})
    c2, r2 = gate_server.lies_nach_worker_fehler(g, pid, 502, {"error": "worker_failed", "grund": "Keine Verbindung", "nie_verbunden": True})
    return (c, r["error"], c2, r2["error"]) == (504, "outcome_unknown", 502, "worker_failed"), f"{c} {r} | {c2} {r2}"


def b1_speichern_klemmt_einmal() -> tuple[bool, Any]:
    g = neues_gate()
    d = freigabe(g, "klemmt")
    speichern_klemmt(g, 1)
    c, r = ausfuehren(g, d)
    ok = c == 504 and r["error"] == "outcome_unknown" and status(g, d["pid"]) == "OUTCOME_UNKNOWN" and budget(g) == 140
    return ok and g.gleiche_ab(REVIEWER, d["pid"], jetzt_ts=T0 + 1)[1].get("status") == "RECONCILED_OK", f"{c} {r} {status(g, d['pid'])}"


def b1_speichern_klemmt_dauerhaft() -> tuple[bool, Any]:
    """Auch der Vermerk „unklar“ geht nicht. Über HTTP, ohne Neustart, bis zum Abgleich, mit und ohne Blick in die Liste davor."""
    ok, aus = True, []
    for mit_liste in (True, False):
        g = neues_gate()
        echt = g._setze_ergebnis
        speichern_klemmt(g, 99)
        with server_zu(g) as port:
            pid = budget_vorschlag(g, "fest", ts=time.time())
            c, r = ruf(port, "/v1/live/decide", {"proposal_id": pid, **klick(g, pid)})
            g._setze_ergebnis = echt  # type: ignore[method-assign]  # die Datenbank geht wieder
            in_liste = [z["status"] for z in ruf(port, "/v1/live/overview")[1]["unklar"] if z["proposal_id"] == pid] if mit_liste else ["OUTCOME_UNKNOWN"]
            c_ab, ab = ruf(port, "/v1/reconcile", {"proposal_id": pid})
        ok = ok and (c == 504 and r["ausfuehrung"]["error"] == "outcome_unknown" and "Nichts wurde" not in json.dumps(r, ensure_ascii=False)
                     and budget(g) == 140 and in_liste == ["OUTCOME_UNKNOWN"] and (c_ab, ab.get("status")) == (200, "RECONCILED_OK"))
        aus.append(f"{c} {r.get('ausfuehrung', r)} | Liste {in_liste} | Abgleich {c_ab} {ab}")
    return ok, aus


def b1_nur_protokoll_klemmt() -> tuple[bool, Any]:
    """Das Ergebnis ist gespeichert, nur die Übertragung ins Protokoll scheitert: Das ist kein unklarer Ausgang."""
    g = neues_gate()
    d = freigabe(g, "outbox")
    echt = g._log_audit

    def kaputt(**k: Any) -> None:
        if k["event"] == "execute.succeeded":
            raise OSError("Platte voll")
        echt(**k)
    g._log_audit = kaputt  # type: ignore[method-assign]
    c, r = ausfuehren(g, d)
    g._log_audit = echt  # type: ignore[method-assign]
    g._leere_outbox()
    return c == 200 and r["status"] == "EXECUTED" and ereignisse(g).count("execute.succeeded") == 1, f"{c} {r} {ereignisse(g)}"


def b1_protokoll_klemmt_vorher() -> tuple[bool, Any]:
    """Schon der Eintrag vor dem Schreiben geht nicht: Dann geht kein Aufruf raus, und das steht fest."""
    g = neues_gate()
    d = freigabe(g, "vorher")
    aufrufe, echt = [], g._log_audit
    g.ziel_schreiben = lambda **k: aufrufe.append(k) or {}  # type: ignore[method-assign]

    def kaputt(**k: Any) -> None:
        raise OSError("Platte voll")
    g._log_audit = kaputt  # type: ignore[method-assign]
    c, r = ausfuehren(g, d)
    g._log_audit = echt  # type: ignore[method-assign]
    g._leere_outbox()
    ok = (c, r["error"], status(g, d["pid"]), aufrufe) == (503, "protokoll_klemmt", "FAILED_DEFINITE", []) and ereignisse(g).count("execute.failed_definite") == 1
    return ok, f"{c} {r} {status(g, d['pid'])}, Aufrufe {len(aufrufe)}"


def b1_interner_fehler() -> tuple[bool, Any]:
    """Der allgemeine Fehlertext darf nichts behaupten, was er nicht weiß."""
    g = neues_gate()
    pid = budget_vorschlag(g, "intern", ts=time.time())
    echt = g.pruefe_audit_kette
    with server_zu(g) as port:
        def kaputt() -> dict:
            raise OSError("Protokoll nicht lesbar")
        g.pruefe_audit_kette = kaputt  # type: ignore[method-assign]
        c, r = ruf(port, "/v1/live/decide", {"proposal_id": pid, **klick(g, pid)})
        g.pruefe_audit_kette = echt  # type: ignore[method-assign]
    return c == 500 and budget(g) == 140 and "Nichts wurde" not in r["grund"] and "offen" in r["grund"], f"{c} {r}, Budget {budget(g)}"


def b1_wartezeit_ab_dem_ende() -> tuple[bool, Any]:
    """Das Ziel hing 130 Sekunden, und das erste Speichern scheitert: Die Wartezeit zählt ab dem Ende des Aufrufs, nicht ab dem Klick."""
    g = neues_gate()
    d = freigabe(g, "hing")
    uhr, echte_uhr = [0.0], time.monotonic

    def haengt(**k: Any) -> dict:
        uhr[0] = 130.0
        raise TimeoutError("Antwort verloren")
    g.ziel_schreiben = haengt  # type: ignore[method-assign]
    speichern_klemmt(g, 1)
    time.monotonic = lambda: echte_uhr() + uhr[0]
    try:
        ausfuehren(g, d)
    finally:
        time.monotonic = echte_uhr
    c, r = g.gleiche_ab(REVIEWER, d["pid"], jetzt_ts=T0 + 131)
    return (c, r["status"]) == (202, "OUTCOME_UNKNOWN") and r["entscheidbar_ab"] >= T0 + 130 + WARTEZEIT, f"{c} {r}"


def b1_zweiter_anlauf_zu_spaet() -> tuple[bool, Any]:
    """Der erste Anlauf wurde doch noch fertig, während der Mensch „Erneut ausführen“ klickt: Der Klick löst nichts mehr aus (409), die Antwort sagt aber, dass ausgeführt ist."""
    g = neues_gate()
    d = freigabe(g, "spaet-fertig", ts=time.time())
    with server_zu(g) as port:
        ausfuehren(g, d, ts=time.time())
        c, r = ruf(port, "/v1/live/retry", {"proposal_id": d["pid"]})
        c2, r2 = ruf(port, "/v1/live/retry", {"proposal_id": "gibt-es-nicht"})
    c3, r3 = gate_server.lies_nach_worker_fehler(g, d["pid"], 409, {"error": "replay_blocked", "grund": "Ticket verbraucht"})
    ok = (c, r.get("ausgefuehrt"), c2, r2.get("error"), c3, r3.get("status")) == (409, True, 409, "nothing_to_retry", 200, "EXECUTED")
    return ok, f"{c} {r} | {c2} {r2} | {c3} {r3}"


# --- B2: Mindestwartezeit -------------------------------------------------------------------------------------------

def b2_sofort_noch_offen() -> tuple[bool, Any]:
    """Der Schreibaufruf kommt erst nach dem ersten Abgleich an. Das Protokoll darf nicht falsch schließen."""
    g = neues_gate()
    d = freigabe(g, "spaet")
    antwort_verloren(g)
    ausfuehren(g, d)
    c1, r1 = g.gleiche_ab(REVIEWER, d["pid"], jetzt_ts=T0 + 1)
    g._schreibe_simuliertes_ziel(mandant_id=MANDANT, tool_name="google_ads.set_budget", args=d["final_args"], campaign_id=KAMPAGNE,
                                 zustand_vorher=g.lese_ziel_zustand(MANDANT, KAMPAGNE), proposal_id=d["pid"], jetzt_ts=T0 + 3)
    c2, r2 = g.gleiche_ab(REVIEWER, d["pid"], jetzt_ts=T0 + 4)
    ok = (c1, r1["status"], r1.get("entscheidbar_ab")) == (202, "OUTCOME_UNKNOWN", T0 + WARTEZEIT) and (c2, r2["status"]) == (200, "RECONCILED_OK")
    return ok and "execute.reconciled_not_executed" not in ereignisse(g), f"{c1} {r1} | {c2} {r2}"


def b2_grenze() -> tuple[bool, Any]:
    g = neues_gate()
    d = freigabe(g, "grenze")
    antwort_verloren(g)
    ausfuehren(g, d)
    kurz_davor = g.gleiche_ab(REVIEWER, d["pid"], jetzt_ts=T0 + WARTEZEIT - 1)[0]
    c, r = g.gleiche_ab(REVIEWER, d["pid"], jetzt_ts=T0 + WARTEZEIT)
    return (kurz_davor, c, r["status"]) == (202, 200, "RECONCILED_NOT_EXECUTED"), f"davor {kurz_davor}, dann {c} {r}"


def b2_neustart() -> tuple[bool, Any]:
    """Ein Neustart ist kein Beweis, dass nichts ankam."""
    ordner = Path(tempfile.mkdtemp(prefix="technik-neustart-"))
    g = neues_gate(ordner)
    d = freigabe(g, "neustart", ts=time.time())
    antwort_verloren(g)
    ausfuehren(g, d, ts=time.time())
    with g._connect() as conn:
        conn.execute("UPDATE proposals SET status = 'EXECUTING' WHERE proposal_id = ?", (d["pid"],))
        conn.execute("UPDATE dispatches SET unklar_seit = NULL WHERE proposal_id = ?", (d["pid"],))
    gleich_danach = status(neues_gate(ordner), d["pid"])
    with g._connect() as conn:
        conn.execute("UPDATE dispatches SET gesendet_at = gesendet_at - ?, unklar_seit = unklar_seit - ? WHERE proposal_id = ?", (WARTEZEIT, WARTEZEIT, d["pid"]))
    spaeter = status(neues_gate(ordner), d["pid"])
    return (gleich_danach, spaeter) == ("OUTCOME_UNKNOWN", "RECONCILED_NOT_EXECUTED"), f"gleich danach {gleich_danach}, später {spaeter}"


def b2_konstante() -> tuple[bool, Any]:
    return gate_server.WORKER_WARTEN_SEK < WARTEZEIT < UNKNOWN_FRIST_SEK, f"{gate_server.WORKER_WARTEN_SEK} < {WARTEZEIT} < {UNKNOWN_FRIST_SEK}"


# --- B3: Werkzeuge ohne Ziel ----------------------------------------------------------------------------------------

OHNE_ZIEL = (("cms.publish_page", {"slug": "winter", "titel": "Winter", "inhalt": "Text"}),
             ("reporting.send_client_report", {"report_id": "q4", "empfaenger": "gf@alpenblick-hotel.example"}))


def b3_eigener_ausgang() -> tuple[bool, Any]:
    g, aus = neues_gate(), []
    with server_zu(g) as port:
        for tool, args in OHNE_ZIEL:
            pid = vorschlag(g, tool, args, tool, time.time())
            c, r = ruf(port, "/v1/live/decide", {"proposal_id": pid, **klick(g, pid)})
            agent = ruf(port, f"/v1/proposals/{pid}/status", token=AGENT)[1]
            aus.append((c, r.get("ausgefuehrt"), r.get("nur_protokolliert"), r["ausfuehrung"].get("status"), status(g, pid), agent["ausgefuehrt"], agent["nur_protokolliert"]))
    ev = ereignisse(g)
    ok = aus == [(200, False, True, "LOGGED_ONLY", "LOGGED_ONLY", False, True)] * 2 and ev.count("execute.logged_only") == 2 and "execute.succeeded" not in ev
    return ok, f"{aus} {ev}"


def b3_zaehlt_im_probelauf() -> tuple[bool, Any]:
    """Ein Entwurf, der nur protokolliert ist, bleibt ein fehlerfreier Fall. Sonst erreicht niemand mehr Stufe 1."""
    g = neues_gate()
    pid = vorschlag(g, "entwurf", {"page": "entwurf/winter"}, "cms.save_draft")
    d = g.entscheide_proposal(REVIEWER, pid, klick(g, pid), jetzt_ts=T0)[1]
    ausfuehren(g, d, tool="cms.save_draft")
    stand = g.liste_probelauf()[0]
    return status(g, pid) == "LOGGED_ONLY" and (stand["treffer"], stand["gesamt"]) == (1, 1), f"{status(g, pid)} {stand}"


def b3_speichern_klemmt() -> tuple[bool, Any]:
    """Auch wenn das Speichern klemmt: Ohne Zielsystem gibt es nichts nachzulesen und nichts, was angekommen sein könnte."""
    aus = []
    for wie_oft in (1, 99):
        g = neues_gate()
        echt = g._setze_ergebnis
        pid = vorschlag(g, "klemmt", {"slug": "klemmt"}, "cms.publish_page")
        d = g.entscheide_proposal(REVIEWER, pid, klick(g, pid), jetzt_ts=T0)[1]
        speichern_klemmt(g, wie_oft)
        ausfuehren(g, d, tool="cms.publish_page")
        g._setze_ergebnis = echt  # type: ignore[method-assign]
        g.hole_verwaiste(jetzt_ts=T0 + 1)
        aus.append((status(g, pid), g.nur_protokolliert(pid), ereignisse(g).count("execute.logged_only")))
    return aus == [("LOGGED_ONLY", True, 1)] * 2, aus


def b3_alte_datenbank() -> tuple[bool, Any]:
    """Ein Eintrag von vor dem 26.12. steht als EXECUTED mit ohne_ziel in der Datenbank. Auch er heißt nicht „ausgeführt“."""
    g = neues_gate()
    pid = vorschlag(g, "alt", {"slug": "alt"}, "cms.publish_page")
    d = g.entscheide_proposal(REVIEWER, pid, klick(g, pid), jetzt_ts=T0)[1]
    ausfuehren(g, d, tool="cms.publish_page")
    with g._connect() as conn:
        conn.execute("UPDATE proposals SET status = 'EXECUTED' WHERE proposal_id = ?", (pid,))
    s = gate_server.lese_proposal_status(g, pid) or {}
    return s["ausgefuehrt"] is False and s["nur_protokolliert"] is True, s


# --- B4: Ungeklärt bleibt sichtbar ----------------------------------------------------------------------------------

def b4_bleibt_stehen() -> tuple[bool, Any]:
    g = neues_gate()
    jetzt = time.time()
    d = freigabe(g, "bleibt", ts=jetzt)
    antwort_verloren(g)
    ausfuehren(g, d, ts=jetzt)
    for i in range(9):
        pid = vorschlag(g, f"danach{i}", {"slug": f"seite{i}"}, "cms.publish_page", jetzt + 1 + i)
        g.entscheide_proposal(REVIEWER, pid, {"decision": "reject"}, jetzt_ts=jetzt + 1 + i)
    with server_zu(g) as port:
        _, u = ruf(port, "/v1/live/overview")
    zeile = next(iter(u["unklar"]), {})
    ok = (d["pid"] not in [z["proposal_id"] for z in u["letzte"]] and zeile.get("proposal_id") == d["pid"]
          and zeile.get("entscheidbar_ab") == int(jetzt) + WARTEZEIT)
    return ok, zeile


def b4_seite() -> tuple[bool, Any]:
    seite = gate_server._baue_live_html()
    fehlt = [w for w in ("Ungeklärt (", 'id="notaus-oeffnen"', "Im Ziel nachlesen", "Ist angekommen", "Ja, alles anhalten", "Not-Aus aufheben", "Läuft noch") if w not in seite]
    return not fehlt, f"fehlt: {fehlt}"


# --- Der Mutationstest selbst ---------------------------------------------------------------------------------------

def m_absturz_ist_kein_fund() -> tuple[bool, Any]:
    rot, sturz = {"reihe": "a.py", "exit_code": 1, "zeile": "Ergebnis (A): 3/4 Prüfungen bestanden."}, {"reihe": "b.py", "exit_code": 1, "zeile": "Absturz: OperationalError"}
    gruen = {"reihe": "c.py", "exit_code": 0, "zeile": "Ergebnis (C): 4/4 Prüfungen bestanden."}
    art = mutationstest.erkannt_durch
    aus = [art([rot, gruen]), art([sturz, gruen]), art([rot, sturz]), art([gruen])]
    return aus == ["pruefung", "absturz", "pruefung", None], aus


def m_altes_behaelt_sein_datum() -> tuple[bool, Any]:
    alt = {"zeit": "2026-12-01T00:00Z", "mutationen": [{"id": "A", "status": "erkannt"}, {"id": "B", "status": "ueberlebt"}, {"id": "WEG", "status": "erkannt"}]}
    aus = mutationstest.fuehre_zusammen(alt, [{"id": "B", "status": "erkannt"}, {"id": "C", "status": "erkannt"}], "2026-12-26T00:00Z", {"A", "B", "C"})
    je_id = {e["id"]: (e["status"], e["zeit"]) for e in aus}
    zeit = mutationstest.aelteste_zeit(aus)
    soll = {"A": ("erkannt", "2026-12-01T00:00Z"), "B": ("erkannt", "2026-12-26T00:00Z"), "C": ("erkannt", "2026-12-26T00:00Z")}
    return je_id == soll and zeit == "2026-12-01T00:00Z", f"{je_id} {zeit}"


def m_beschreibung_klingt_nicht_nach_luecke() -> tuple[bool, Any]:
    """26.12.: „… fehlt in der Liste Ungeklärt“ stand auf der Seite, und der Lücken-Wächter in klick_test.py wurde erst nach dem Veröffentlichen rot."""
    alt = ("T11", "Ein abgebrochener Aufruf fehlt in der Liste Ungeklärt", "gate_server.py", "a", "b")
    heute = mutationstest.klingt_nach_luecke(mutationstest.MUTATIONEN)
    return mutationstest.klingt_nach_luecke([alt]) == ["T11"] and heute == [], heute


# --- Eingebaute Fehler, die am 26.12. noch niemand bemerkte (T02 bis T05) -------------------------------------------

def t_aendern_nach_bewegung() -> tuple[bool, Any]:
    """Das Ziel wurde nach dem Vorschlag von außen geändert. Auch wer den Betrag ändert, entscheidet dann über alte Zahlen."""
    g = neues_gate()
    pid = budget_vorschlag(g, "bewegt")
    sicht = klick(g, pid, decision="edit", edited_args={"campaign_id": KAMPAGNE, "daily_budget_eur": 90})
    g.simuliere_externe_aenderung(MANDANT, KAMPAGNE, 100)
    c, r = g.entscheide_proposal(REVIEWER, pid, sicht, jetzt_ts=T0 + 1)
    return (c, r.get("error"), budget(g)) == (409, "agent.precondition_failed", 100), f"{c} {r}"


def t_bewegt_vor_dem_schreiben() -> tuple[bool, Any]:
    """Das Ziel ändert sich zwischen Ticket-Prüfung und Schreiben: Es lehnt ab, die fremde Änderung bleibt stehen."""
    g = neues_gate()
    d, echt = freigabe(g, "dazwischen"), g._schreibe_simuliertes_ziel

    def dazwischen(**k: Any) -> dict:
        g.simuliere_externe_aenderung(MANDANT, KAMPAGNE, 100)
        return echt(**k)
    g.ziel_schreiben = dazwischen  # type: ignore[method-assign]
    c, r = ausfuehren(g, d)
    return (c, status(g, d["pid"]), budget(g)) == (409, "FAILED_DEFINITE", 100), f"{c} {r} {budget(g)}"


def t_zu_grosse_anfrage() -> tuple[bool, Any]:
    with server_zu(neues_gate()) as port:
        c, r = ruf(port, "/v1/proposals", {"mandant_id": MANDANT, "unsinn": "a" * gate_server.MAX_BODY_BYTES}, AGENT)
    return c >= 400 and "zulässige Größe" in json.dumps(r, ensure_ascii=False), f"{c} {r}"


def t_neue_kampagne_pausiert() -> tuple[bool, Any]:
    """Ein Budget für eine Kampagne, die es noch nicht gibt, darf sie nicht gleich einschalten."""
    g = neues_gate()
    c, _ = ausfuehren(g, freigabe(g, "neu", budget=50, kampagne="fruehling-neu"))
    z = g.lese_ziel_zustand(MANDANT, "fruehling-neu")
    return (c, z["daily_budget_eur"], z["campaign_status"]) == (200, 50, "PAUSED"), f"{c} {z}"


# --- Eine halbe letzte Protokollzeile -------------------------------------------------------------------------------

HALB = '{"ts": 1766400000, "event": "proposal.cre'


def p_halbe_zeile() -> tuple[bool, Any]:
    """Stromausfall beim Schreiben: Das Protokoll bleibt lesbar, die Kette läuft weiter, und die Lücke steht da."""
    ordner = Path(tempfile.mkdtemp(prefix="technik-halb-"))
    g = neues_gate(ordner)
    budget_vorschlag(g, "vor", ts=time.time())
    with g.audit_pfad.open("a", encoding="utf-8") as f:
        f.write(HALB)
    offen = g.pruefe_audit_kette()
    neu = neues_gate(ordner)
    budget_vorschlag(neu, "nach", 70, ANDERE, time.time())
    with server_zu(neu) as port:
        c, r = ruf(port, "/v1/audit")
    ev = [e["event"] for e in r.get("eintraege", [])]
    kette = r.get("kette", {})
    ok = (c == 200 and ev.count("proposal.created") == 2 and "protokoll.luecke" in ev and kette["gueltig"] is True and kette["luecken"] == 1
          and offen["gueltig"] is False and HALB in g.audit_pfad.read_text(encoding="utf-8").splitlines())
    return ok, f"{c} {ev} {kette} | vor dem nächsten Eintrag: {offen}"


def p_halbes_zeichen() -> tuple[bool, Any]:
    """Der Abbruch trifft mitten in einen Umlaut. Auch das darf das Lesen nicht zum Absturz bringen, auch nicht zweimal."""
    ordner = Path(tempfile.mkdtemp(prefix="technik-halb-"))
    budget_vorschlag(neues_gate(ordner), "vor", ts=time.time())
    for i, kampagne in enumerate((KAMPAGNE, ANDERE)):
        with (ordner / "audit.jsonl").open("ab") as f:
            f.write('{"grund": "für'.encode()[:-2])
        budget_vorschlag(neues_gate(ordner), f"nach{i}", 71 + i, kampagne, time.time())
    k = neues_gate(ordner).pruefe_audit_kette()
    return k["gueltig"] is True and k["luecken"] == 2, k


def p_unlesbar_ohne_vermerk() -> tuple[bool, Any]:
    """Eine unlesbare Zeile mitten im Protokoll, die kein Eintrag als Lücke nennt, macht die Kette ungültig."""
    g = neues_gate()
    for i, kampagne in enumerate((KAMPAGNE, ANDERE)):
        budget_vorschlag(g, f"e{i}", 70 + i, kampagne)
    heil = g.pruefe_audit_kette()["gueltig"]
    zeilen = g.audit_pfad.read_text(encoding="utf-8").splitlines()
    g.audit_pfad.write_text("\n".join([zeilen[0], HALB, *zeilen[1:]]) + "\n", encoding="utf-8")
    k = g.pruefe_audit_kette()
    return heil is True and k["gueltig"] is False and "nennt sie nicht als Lücke" in k["fehler"], k


def p_nur_umbruch_fehlt() -> tuple[bool, Any]:
    """Die Zeile ist ganz, nur der Umbruch fehlt: Das ist keine Lücke."""
    ordner = Path(tempfile.mkdtemp(prefix="technik-halb-"))
    g = neues_gate(ordner)
    budget_vorschlag(g, "vor", ts=time.time())
    roh = g.audit_pfad.read_bytes()
    g.audit_pfad.write_bytes(roh.rstrip(b"\n"))
    neu = neues_gate(ordner)
    budget_vorschlag(neu, "nach", 70, ANDERE, time.time())
    k = neu.pruefe_audit_kette()
    return k["gueltig"] is True and k["luecken"] == 0 and ereignisse(neu).count("proposal.created") == 2, f"{k} {ereignisse(neu)}"


def p_kein_versteck() -> tuple[bool, Any]:
    """Wer den letzten Eintrag durch Müll ersetzt oder Müll mitten hineinschreibt, bekommt keinen Lücken-Vermerk als Alibi."""
    aus = []
    for wo in ("ende", "mitte"):
        ordner = Path(tempfile.mkdtemp(prefix="technik-halb-"))
        g = neues_gate(ordner)
        for i in range(3):
            budget_vorschlag(g, f"v{i}", 70 + i, ts=time.time())
        zeilen = g.audit_pfad.read_text(encoding="utf-8").splitlines()
        zeilen[-1 if wo == "ende" else 1] = HALB
        g.audit_pfad.write_text("\n".join(zeilen) + ("" if wo == "ende" else "\n"), encoding="utf-8")
        neu = neues_gate(ordner)
        budget_vorschlag(neu, "danach", 90, ANDERE, time.time())
        aus.append((neu.pruefe_audit_kette()["gueltig"], len(neu.lese_audit_log()) >= 3))
    return aus == [(False, True)] * 2, aus


# --- Zweite Runde (26.12.): zweiter Start, zweiter Klick, ein Nein mitten im Vorschlag ----------------------------------

HIER = Path(__file__).resolve().parent


def haengendes_ziel(g: FreigabeGate) -> tuple[threading.Event, threading.Event]:
    """Der Schreibaufruf bleibt stehen, bis weiter gesetzt ist. Danach schreibt er wirklich."""
    echt, drin, weiter = g.ziel_schreiben, threading.Event(), threading.Event()

    def lahm(**k: Any) -> dict:
        drin.set()
        weiter.wait(20)
        return echt(**k)
    g.ziel_schreiben = lahm
    return drin, weiter


def f1_zweiter_start() -> tuple[bool, Any]:
    """gate_server.py ein zweites Mal gestartet, während ein Aufruf läuft: Der laufende Vorgang bleibt unberührt."""
    ordner = Path(tempfile.mkdtemp(prefix="technik-zwei-"))
    g = FreigabeGate(db_pfad=ordner / "gate_demo.sqlite", audit_pfad=ordner / "audit.jsonl")
    drin, weiter = haengendes_ziel(g)
    d, aus = freigabe(g, "zwei", time.time()), {}
    faden = threading.Thread(target=lambda: aus.update(r=ausfuehren(g, d, time.time())))
    faden.start()
    drin.wait(10)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()  # der Port ist belegt, wie beim ersten Start
        umgebung = {**os.environ, "GATE_DEMO": "1", "GATE_PORT": str(s.getsockname()[1]), "GATE_DATEN": str(ordner)}
        lauf = subprocess.run([sys.executable, str(HIER / "gate_server.py")], env=umgebung, capture_output=True, text=True, encoding="utf-8", timeout=30)
    mitten = status(g, d["pid"])
    weiter.set()
    faden.join(20)
    ok = (lauf.returncode, mitten, status(g, d["pid"]), aus["r"][0]) == (2, "EXECUTING", "EXECUTED", 200)
    return ok and "läuft schon ein Gate" in lauf.stderr and "execute.outcome_unknown" not in ereignisse(g), f"{lauf.returncode} {lauf.stderr[-200:]} {mitten} {status(g, d['pid'])}"


def f1_sperre_nach_absturz() -> tuple[bool, Any]:
    """Stirbt ein Gate ohne aufzuräumen, bleibt die Sperrdatei liegen. Der nächste Start geht trotzdem."""
    ordner = Path(tempfile.mkdtemp(prefix="technik-tot-"))
    code = ("import os, sys; sys.path.insert(0, sys.argv[1]); from gate_core import FreigabeGate\n"
            "g = FreigabeGate(sys.argv[2] + '/gate.sqlite', sys.argv[2] + '/audit.jsonl')\nos._exit(9)")
    tot = subprocess.run([sys.executable, "-c", code, str(HIER), str(ordner)], capture_output=True, text=True, timeout=30)
    liegt = DatenSperre.pfad(ordner).exists()  # unter Windows liegt sie nicht im Ordner, das weiß nur der Code
    g = neues_gate(ordner)
    return tot.returncode == 9 and liegt and budget_vorschlag(g, "danach").startswith("prop-"), f"{tot} {liegt}"


def f1_zwei_prozesse() -> tuple[bool, Any]:
    """Zwei Gates in zwei Prozessen auf denselben Daten zerbrachen die Audit-Kette. Das zweite kommt nicht mehr hinein."""
    ordner = Path(tempfile.mkdtemp(prefix="technik-kette-"))
    g = neues_gate(ordner)
    code = ("import sys; sys.path.insert(0, sys.argv[1]); from gate_core import FreigabeGate, DEMO_REVIEWER_TOKEN as R\n"
            "try:\n    g = FreigabeGate(sys.argv[2] + '/gate.sqlite', sys.argv[2] + '/audit.jsonl')\n"
            "except Exception as e:\n    print(type(e).__name__); sys.exit(3)\n"
            "for _ in range(40):\n    g.loese_not_aus(R, 'Probe Probe'); g.hebe_not_aus_auf(R, 'Probe Probe')")
    proz = subprocess.Popen([sys.executable, "-c", code, str(HIER), str(ordner)], stdout=subprocess.PIPE, text=True)
    for _ in range(40):
        g.loese_not_aus(REVIEWER, "Probe Probe")
        g.hebe_not_aus_auf(REVIEWER, "Probe Probe")
    aus = proz.communicate(timeout=60)[0].strip()
    k = g.pruefe_audit_kette()
    return (proz.returncode, aus, k["gueltig"]) == (3, "DatenBelegt", True), f"{proz.returncode} {aus} {k}"


def f1_spaetes_ergebnis() -> tuple[bool, Any]:
    """Der Vorgang ist schon entschieden, wenn das Ergebnis kommt: Der Status bleibt, das Ergebnis steht im Protokoll."""
    g = neues_gate()
    drin, weiter = haengendes_ziel(g)
    d, aus = freigabe(g, "spaet"), {}
    faden = threading.Thread(target=lambda: aus.update(r=ausfuehren(g, d)))
    faden.start()
    drin.wait(10)
    with g._connect() as conn:
        conn.execute("UPDATE proposals SET status = 'RECONCILED_NOT_EXECUTED' WHERE proposal_id = ?", (d["pid"],))
    weiter.set()
    faden.join(20)
    code, r = aus["r"]
    ev = [e for e in g.lese_audit_log() if e["event"] == "execute.late_result"]
    return (code, r.get("error"), status(g, d["pid"]), len(ev)) == (504, "outcome_unknown", "RECONCILED_NOT_EXECUTED", 1) and ev[0]["ergebnis"] == "EXECUTED", f"{aus} {status(g, d['pid'])} {ev}"


def f2_zweiter_klick() -> tuple[bool, Any]:
    """Zweiter Tab: Was der erste Klick ausgelöst hat, steht in der Antwort. Auch solange er noch läuft."""
    aus = []
    for tool, args in (("google_ads.set_budget", {"campaign_id": KAMPAGNE, "daily_budget_eur": 140}), OHNE_ZIEL[0]):
        g = neues_gate()
        with server_zu(g) as port:
            pid = vorschlag(g, "doppelt", args, tool, time.time())
            body = {"proposal_id": pid, **klick(g, pid)}
            ruf(port, "/v1/live/decide", body)
            c, r = ruf(port, "/v1/live/decide", body)
            c2, r2 = ruf(port, "/v1/live/decide", {**body, "decision": "reject"})
            aus += [(c, r["ausgefuehrt"], r.get("nur_protokolliert")), (c2, r2["ausgefuehrt"], r2.get("nur_protokolliert"))]
    g = neues_gate()
    drin, weiter = haengendes_ziel(g)
    with server_zu(g) as port:
        pid = budget_vorschlag(g, "laeuft", ts=time.time())
        body = {"proposal_id": pid, **klick(g, pid)}
        faden = threading.Thread(target=lambda: ruf(port, "/v1/live/decide", body))
        faden.start()
        drin.wait(10)
        c, r = ruf(port, "/v1/live/decide", body)
        weiter.set()
        faden.join(20)
        aus.append((c, r["ausgefuehrt"], (r.get("ausfuehrung") or {}).get("error")))
    g = neues_gate()
    with server_zu(g) as port:  # freigegeben, der Worker ist noch nicht dran
        d = freigabe(g, "wartet", time.time())
        c, r = ruf(port, "/v1/live/decide", {"proposal_id": d["pid"], **klick(g, d["pid"])})
        aus.append((c, r["ausgefuehrt"], (r.get("ausfuehrung") or {}).get("error")))
    g = neues_gate()
    with server_zu(g) as port:  # Gegenprobe: abgelehnt ist wirklich nicht ausgeführt
        pid = budget_vorschlag(g, "nein", ts=time.time())
        g.entscheide_proposal(REVIEWER, pid, {"decision": "reject", "notiz": "nein danke"})
        c, r = ruf(port, "/v1/live/decide", {"proposal_id": pid, **klick(g, pid)})
        aus.append((c, r["ausgefuehrt"], (r.get("ausfuehrung") or {}).get("error")))
    soll = [(409, True, False)] * 2 + [(409, False, True)] * 2 + [(504, False, "outcome_unknown")] * 2 + [(409, False, None)]
    return aus == soll, aus


def f2_fertig_zwischen_zwei_blicken() -> tuple[bool, Any]:
    """Der erste Aufruf wird fertig, während der zweite Klick beantwortet wird. Die Antwort darf sich nicht selbst widersprechen."""
    g = neues_gate()
    drin, weiter = haengendes_ziel(g)
    echt = gate_server.lese_proposal_status
    with server_zu(g) as port:
        pid = budget_vorschlag(g, "blick", ts=time.time())
        body = {"proposal_id": pid, **klick(g, pid)}
        faden = threading.Thread(target=lambda: ruf(port, "/v1/live/decide", body))
        faden.start()
        drin.wait(10)

        def liest(*a: Any, **k: Any) -> Any:
            stand = echt(*a, **k)
            weiter.set()
            faden.join(20)
            return stand
        gate_server.lese_proposal_status = liest
        try:
            c, r = ruf(port, "/v1/live/decide", body)
        finally:
            gate_server.lese_proposal_status = echt
    passt = r["ausgefuehrt"] is True or r["ausfuehrung"].get("error") == "outcome_unknown"
    return status(g, pid) == "EXECUTED" and passt, f"{c} {r}"


def nein_dazwischen(g: FreigabeGate, pid: str, reichweite: str) -> None:
    """Das Nein fällt, nachdem die Sperren geprüft sind und bevor der neue Vorschlag gespeichert ist."""
    echt = g._trockenlauf

    def dazwischen(*a: Any) -> dict:
        g._trockenlauf = echt  # type: ignore[method-assign]
        assert g.entscheide_proposal(REVIEWER, pid, {"decision": "reject", "notiz": "auf keinen Fall", "reichweite": reichweite}, jetzt_ts=T0 + 900)[0] == 200
        return echt(*a)
    g._trockenlauf = dazwischen  # type: ignore[method-assign]


def f4_nein_mitten_im_vorschlag() -> tuple[bool, Any]:
    aus = []
    for reichweite, budget in (("inhalt", 140), ("ziel", 150)):
        g = neues_gate()
        nein_dazwischen(g, budget_vorschlag(g, "erster"), reichweite)
        c, r = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": "zweiter", "idempotency_key": "zweiter",
                                           "args": {"campaign_id": KAMPAGNE, "daily_budget_eur": budget}}, jetzt_ts=T0 + 900)
        aus.append((c, r.get("code")))
    return aus == [(403, "dauerhaft_gesperrt"), (403, "ziel_gesperrt")], aus


def f4_nein_auf_stufe_1() -> tuple[bool, Any]:
    """Der Agent darf Entwürfe allein. Während sein nächster Entwurf geprüft wird, sagt ein Mensch Nein zur Seite eines anderen Agenten."""
    import test_probelauf as probe
    aus = []
    for text, reichweite in (("Text X", "inhalt"), ("anderer Text", "inhalt"), ("anderer Text", "ziel")):
        g = probe.neues_gate(weitere_agent_tokens={"agent-zwei-token-1234567890": "agent-zwei"})
        probe.bewaehre(g, T0)
        fremd = g.erstelle_proposal("agent-zwei-token-1234567890", {"mandant_id": MANDANT, "tool_name": "cms.save_draft", "vorschlag_id": "fremd",
                                    "args": {"page": "entwurf/boese", "inhalt": "Text X"}}, jetzt_ts=T0 + 890)[1]["proposal_id"]
        nein_dazwischen(g, fremd, reichweite)
        c, r = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "cms.save_draft", "vorschlag_id": "eigen",
                                           "args": {"page": "entwurf/boese", "inhalt": text}}, jetzt_ts=T0 + 900)
        aus.append((c, r.get("code") or r.get("outcome")))
    return aus == [(403, "dauerhaft_gesperrt"), (202, "PENDING_APPROVAL"), (403, "ziel_gesperrt")], aus


def f6_ziel_noch_unklar() -> tuple[bool, Any]:
    """Budget 100 ist unklar. Budget 110 für dieselbe Kampagne geht erst nach dem Abgleich, eine andere Kampagne sofort."""
    g = neues_gate()
    vorher = freigabe(g, "b-vorher", budget=110)  # freigegeben, bevor A unklar wird
    b = budget_vorschlag(g, "b-karte", 120)
    a = freigabe(g, "a", budget=100)
    echt = g.ziel_schreiben

    def haengt(**_: Any) -> dict:
        raise TimeoutError
    g.ziel_schreiben = haengt
    ausfuehren(g, a)
    g.ziel_schreiben = echt
    c1, r1 = ausfuehren(g, vorher)
    c2, r2 = g.entscheide_proposal(REVIEWER, b, klick(g, b), jetzt_ts=T0)
    andere = ausfuehren(g, freigabe(g, "andere", budget=70, kampagne=ANDERE))[0]
    spaeter = T0 + WARTEZEIT + 5
    klar = g.gleiche_ab(REVIEWER, a["pid"], jetzt_ts=spaeter)[1]["status"]
    c3, r3 = g.entscheide_proposal(REVIEWER, b, klick(g, b), jetzt_ts=spaeter)
    aus = [(c1, r1.get("error")), (c2, r2.get("error")), andere, klar, c3]
    ok = aus == [(409, "ziel_unklar"), (409, "ziel_unklar"), 200, "RECONCILED_NOT_EXECUTED", 200]
    return ok and "noch ein Vorgang ungeklärt" in r2["grund"], f"{aus} {r1} {r2} {r3.get('grund')}"


def f6_laeuft_noch() -> tuple[bool, Any]:
    """Läuft der andere Aufruf nur gerade, gibt es nichts zu klären. Dann heißt es warten, auf der Karte und beim Klick."""
    g = neues_gate()
    b = budget_vorschlag(g, "b", 120, ts=time.time())
    drin, weiter = haengendes_ziel(g)
    a = freigabe(g, "a", time.time(), budget=100)
    faden = threading.Thread(target=lambda: ausfuehren(g, a, time.time()))
    faden.start()
    drin.wait(10)
    karte = next(k for k in gate_server.liste_offene_proposals(g) if k["proposal_id"] == b)["erst_klaeren"]
    c, r = g.entscheide_proposal(REVIEWER, b, klick(g, b))
    weiter.set()
    faden.join(20)
    ok = karte == {"proposal_id": a["pid"], "laeuft": True} and (c, r["error"]) == (409, "ziel_unklar")
    # Gegenprobe: Der Aufruf ist vorbei, nur das Ergebnis ließ sich nicht speichern. Warten hilft dann nicht, klären schon
    g = neues_gate()
    b = budget_vorschlag(g, "b", 120)
    antwort_verloren(g)
    speichern_klemmt(g, 99)
    ausfuehren(g, freigabe(g, "a", budget=100))
    c2, r2 = g.entscheide_proposal(REVIEWER, b, klick(g, b), jetzt_ts=T0)
    ok = ok and (c2, r2["error"]) == (409, "ziel_unklar") and "Klär ihn zuerst" in r2["grund"]
    return ok and "läuft noch" in r["grund"] and "Klär" not in r["grund"], f"{karte} {c} {r} {c2} {r2}"


# --- F8: Der Not-Aus entwertet Tickets ohne Uhr ----------------------------------------------------------------------

def an_und_aus(g: FreigabeGate, ts: float = T0) -> None:
    assert g.loese_not_aus(REVIEWER, "Verdacht auf Fehlläufe", jetzt_ts=ts)[0] == 200
    assert g.hebe_not_aus_auf(REVIEWER, "Ursache geklärt", jetzt_ts=ts)[0] == 200


def f8_uhr_zurueck() -> tuple[bool, Any]:
    """Die Uhr springt vor dem Auslösen 200 Sekunden zurück. Das ältere Ticket gilt trotzdem nicht mehr, ein neues in derselben Sekunde schon."""
    g = neues_gate()
    alt = freigabe(g, "alt", T0)
    an_und_aus(g, T0 - 200)
    c1, r1 = ausfuehren(g, alt, T0 - 199)
    neu = freigabe(g, "neu", T0 - 200, budget=70, kampagne=ANDERE)
    c2, _ = ausfuehren(g, neu, T0 - 200)
    return (c1, r1.get("error"), c2, budget(g)) == (409, "ticket_vor_not_aus", 200, 80), f"{c1} {r1} {c2}"


def f8_zweimal() -> tuple[bool, Any]:
    """Zwei Not-Aus hintereinander, auch doppelt ausgelöst: Beide Tickets bleiben ungültig, das dritte gilt."""
    g = neues_gate()
    eins = freigabe(g, "eins", budget=100)
    an_und_aus(g)
    zwei = freigabe(g, "zwei", budget=70, kampagne=ANDERE)
    g.loese_not_aus(REVIEWER, "Verdacht auf Fehlläufe", jetzt_ts=T0)
    an_und_aus(g)
    drei = freigabe(g, "drei", budget=110)
    aus = [ausfuehren(g, d)[0] for d in (eins, zwei, drei)]
    return aus == [409, 409, 200], aus


def f8_freigabe_mittendrin() -> tuple[bool, Any]:
    """Der Not-Aus kommt, während eine Freigabe gerade gespeichert wird. Er wartet auf sie und entwertet ihr Ticket."""
    g = neues_gate()
    echt, faeden = gate_core.signiere_ticket, []

    def dabei(**k: Any) -> dict:
        faeden.append(threading.Thread(target=lambda: g.loese_not_aus(REVIEWER, "Verdacht auf Fehlläufe", jetzt_ts=T0 - 5)))
        faeden[0].start()
        time.sleep(0.3)
        return echt(**k)
    gate_core.signiere_ticket = dabei
    try:
        d = freigabe(g, "mitten")
    finally:
        gate_core.signiere_ticket = echt
    faeden[0].join(20)
    aktiv = g.not_aus_status()["aktiv"]
    g.hebe_not_aus_auf(REVIEWER, "Ursache geklärt", jetzt_ts=T0)
    c, r = ausfuehren(g, d)
    return aktiv and (c, r.get("error")) == (409, "ticket_vor_not_aus"), f"{aktiv} {c} {r}"


def f8_alte_datenbank() -> tuple[bool, Any]:
    """Eine Datenbank vom 21.12. hat den Stempel und sechs weitere Spalten nicht. Gab es dort je einen Not-Aus, gilt kein offenes Ticket mehr, sonst alle."""
    aus = []
    for mit_not_aus in (True, False):
        ordner = Path(tempfile.mkdtemp(prefix="technik-alt-"))
        g = neues_gate(ordner)
        d = freigabe(g, "alt")
        if mit_not_aus:
            an_und_aus(g, T0 - 200)
        with g._connect() as conn:
            if "vor_not_aus" in {r[1] for r in conn.execute("PRAGMA table_info(approvals)")}:
                for spalte in ("approvals DROP COLUMN vor_not_aus", "approvals DROP COLUMN aufgehoben_am", "dispatches DROP COLUMN ohne_ziel",
                               *(f"proposals DROP COLUMN {s}" for s in ("auto_nr", "stichprobe", "gesehen_am", "wartet_auf_stichprobe"))):
                    conn.execute(f"ALTER TABLE {spalte}")
                conn.execute("DROP TABLE stufe1_regeln")
        g = neues_gate(ordner)
        aus.append((ausfuehren(g, d)[0], g.nur_protokolliert(d["pid"])))
    return aus == [(409, False), (200, False)], aus


def f9_vor_dem_aufruf_klemmt_alles() -> tuple[bool, Any]:
    """Protokoll und Speichern klemmen, bevor der Aufruf rausgeht. Dann darf nirgends stehen, er sei rausgegangen."""
    aus = []
    for wie_oft in (0, 1, 99):  # nur das Protokoll klemmt, das Speichern klemmt einmal, das Speichern klemmt ganz
        g = neues_gate()
        d, echt, leere = freigabe(g, "voll"), g._setze_ergebnis, g._leere_outbox

        def klemmt(*_: Any, **__: Any) -> None:
            raise OSError("voll")
        g._leere_outbox = klemmt  # type: ignore[method-assign]
        speichern_klemmt(g, wie_oft)
        c, r = ausfuehren(g, d)
        steht = status(g, d["pid"])
        g._leere_outbox, g._setze_ergebnis = leere, echt  # type: ignore[method-assign]
        g.hole_verwaiste()  # der nächste Blick auf /live
        aus.append((c, r["error"], r["status"], steht, status(g, d["pid"]), "ging raus" in r["grund"], "noch nicht speichern" in r["grund"],
                    g.lese_ziel_zustand(MANDANT, KAMPAGNE)["daily_budget_eur"]))
    gut = (503, "protokoll_klemmt", "FAILED_DEFINITE", "FAILED_DEFINITE", "FAILED_DEFINITE", False, False, 80)
    return aus == [gut, gut, (503, "protokoll_klemmt", "EXECUTING", "EXECUTING", "FAILED_DEFINITE", False, True, 80)], aus


# --- 30.12.: was ein erzeugter Fehler überlebt hatte. Parallele Klicks, jeder genau im engen Moment ---------------------

def p_unklar_mitten_im_vorschlag() -> tuple[bool, Any]:
    """Während der Agent denselben Inhalt noch einmal vorschlägt, wird der erste Aufruf unklar. Dann kommt keine zweite Karte."""
    g = neues_gate()
    d = freigabe(g, "erste")
    echt = g._trockenlauf

    def dazwischen(*a: Any) -> dict:
        g._trockenlauf = echt  # type: ignore[method-assign]
        antwort_verloren(g)
        ausfuehren(g, d)
        return echt(*a)
    g._trockenlauf = dazwischen  # type: ignore[method-assign]
    c, r = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": "zweite", "idempotency_key": "zweite", "args": d["final_args"]}, jetzt_ts=T0)
    return (c, r.get("code"), status(g, d["pid"])) == (409, "ausfuehrung_unklar", "OUTCOME_UNKNOWN"), f"{c} {r}"


def p_ergebnis_nach_unklar() -> tuple[bool, Any]:
    """Das Gate hielt den Aufruf für abgebrochen, dann kommt sein Ergebnis doch: Es zählt."""
    g = neues_gate()
    d = freigabe(g, "doch-noch")
    echt = g.ziel_schreiben

    def langsam(**k: Any) -> dict:
        g._laeuft.clear()
        g.hole_verwaiste(jetzt_ts=T0)
        assert status(g, d["pid"]) == "OUTCOME_UNKNOWN"
        return echt(**k)
    g.ziel_schreiben = langsam  # type: ignore[method-assign]
    c, r = ausfuehren(g, d)
    return (c, status(g, d["pid"]), budget(g)) == (200, "EXECUTED", 140), f"{c} {r} {status(g, d['pid'])}"


def p_abgleich_zweimal() -> tuple[bool, Any]:
    """Zwei gleichen denselben Vorgang ab. Wer zu spät kommt, ändert nichts mehr."""
    g = neues_gate()
    d = freigabe(g, "abgleich")
    antwort_verloren(g)
    ausfuehren(g, d)
    echt = g._lies_abgleich

    def dazwischen(*a: Any) -> str:
        with sqlite3.connect(g.db_pfad) as conn:  # der andere war schneller und hat einem Menschen übergeben
            conn.execute("UPDATE proposals SET status = 'ESCALATED_MANUAL' WHERE proposal_id = ?", (d["pid"],))
        return echt(*a)
    g._lies_abgleich = dazwischen  # type: ignore[method-assign]
    c, r = g.gleiche_ab(REVIEWER, d["pid"], jetzt_ts=T0 + 5000)
    return (c, r.get("error"), status(g, d["pid"])) == (409, "not_unknown", "ESCALATED_MANUAL"), f"{c} {r} {status(g, d['pid'])}"


def p_fertig_beim_aufraeumen() -> tuple[bool, Any]:
    """Der Aufruf wird genau dann fertig, wenn ein anderer Blick auf die Seite nach abgebrochenen sucht: ausgeführt bleibt ausgeführt."""
    g = neues_gate()
    d = freigabe(g, "fertig")
    with sqlite3.connect(g.db_pfad) as conn:
        conn.execute("UPDATE proposals SET status = 'EXECUTING' WHERE proposal_id = ?", (d["pid"],))

    class Gerade(set):
        def __contains__(self, pid: object) -> bool:
            with sqlite3.connect(g.db_pfad) as conn:
                conn.execute("UPDATE proposals SET status = 'EXECUTED' WHERE proposal_id = ?", (pid,))
            return False
    g._laeuft = Gerade()  # type: ignore[assignment]
    g.hole_verwaiste(jetzt_ts=T0)
    return status(g, d["pid"]) == "EXECUTED", status(g, d["pid"])


def p_jeder_stand_beim_zweiten_klick() -> tuple[bool, Any]:
    """„Erneut ausführen“ zu einem Vorgang, der schon weiter ist: Bei jedem Stand, in dem der Aufruf rausging, sagt die Antwort, was daraus wurde."""
    raus = {"EXECUTING": 504, "EXECUTED": 409, "LOGGED_ONLY": 409, "OUTCOME_UNKNOWN": 504, "RECONCILED_OK": 409, "ESCALATED_MANUAL": 504}
    nie = {"REJECTED": 409, "EXPIRED": 409, "FAILED_DEFINITE": 409, "RECONCILED_NOT_EXECUTED": 409}
    g = neues_gate()
    d = freigabe(g, "stand", ts=time.time())
    falsch = {}
    with server_zu(g) as port:
        ausfuehren(g, d, ts=time.time())
        for stand, soll in {**raus, **nie}.items():
            with sqlite3.connect(g.db_pfad) as conn:
                conn.execute("UPDATE proposals SET status = ? WHERE proposal_id = ?", (stand, d["pid"]))
                conn.execute("UPDATE dispatches SET ohne_ziel = ?", (stand == "LOGGED_ONLY",))
            g._laeuft.add(d["pid"])  # sonst räumt der Blick auf die Seite EXECUTING weg
            for pfad, mehr in (("/v1/live/retry", {}), ("/v1/live/decide", klick(g, d["pid"]))):
                c, r = ruf(port, pfad, {"proposal_id": d["pid"], **mehr})
                sagt = "ausfuehrung" in r and ("schon durch" in r.get("grund", "") or "schon entschieden" in r.get("grund", ""))
                if c != soll or sagt != (stand in raus):
                    falsch[f"{stand} {pfad}"] = (c, r)
    return not falsch, falsch


def p_warten_auf_die_datenbank() -> tuple[bool, Any]:
    """Der Klick wartet auf die Datenbank, und solange läuft die Frist ab. Gemessen wird die Zeit, wenn er dran ist, nicht die beim Klicken."""
    aus = []
    echte_uhr = time.time
    for schritt in ("freigeben", "ausführen"):
        g = neues_gate()
        jetzt = [float(T0)]
        d = freigabe(g, "wartet") if schritt == "ausführen" else {"pid": budget_vorschlag(g, "wartet")}
        body = klick(g, d["pid"])
        antwort: list[tuple[int, dict]] = []
        halt = sqlite3.connect(g.db_pfad, isolation_level=None, check_same_thread=False)
        halt.execute("BEGIN IMMEDIATE")
        time.time = lambda jetzt=jetzt: jetzt[0]
        try:
            t = threading.Thread(target=lambda: antwort.append(
                g.entscheide_proposal(REVIEWER, d["pid"], body) if schritt == "freigeben" else
                g.fuehre_aus(EXECUTOR, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "args": d["final_args"], "ticket": d["ticket"]})))
            t.start()
            threading.Event().wait(0.4)
            jetzt[0] += 3601  # der Vorschlag gilt eine Stunde, das Ticket fünf Minuten
            halt.execute("ROLLBACK")
            t.join(20)
        finally:
            time.time = echte_uhr
            halt.close()
        aus.append((antwort[0][0], antwort[0][1].get("error"), budget(g)))
    return [a[0] for a in aus] == [410, 410] and all(a[2] == 80 for a in aus), aus


def main() -> int:
    print("Funde des Technik-Prüfers: unklar ist unklar, protokolliert ist nicht ausgeführt")
    for name, fall in (
        ("B1 Das Ziel braucht länger, als der Worker wartet: Ausgang unklar, sichtbar als laufend, kein Abgleich dazwischen", b1_langsames_ziel),
        ("B1 Zeit um, bevor das Gate angefangen hat: auch das ist offen. Nie verbunden ist dagegen klar", b1_noch_nicht_begonnen),
        ("B1 Geschrieben, dann klemmt das Speichern einmal: 504 und OUTCOME_UNKNOWN, der Abgleich findet die Änderung", b1_speichern_klemmt_einmal),
        ("B1 Geschrieben, dann klemmt das Speichern ganz: Ausgang unklar, und ohne Neustart abgleichbar", b1_speichern_klemmt_dauerhaft),
        ("B1 Ergebnis gespeichert, nur das Protokoll klemmt: ausgeführt, der Eintrag wird genau einmal nachgetragen", b1_nur_protokoll_klemmt),
        ("B1 Das Protokoll klemmt schon vor dem Schreiben: kein Aufruf geht raus, FAILED_DEFINITE", b1_protokoll_klemmt_vorher),
        ("B1 Interner Fehler nach dem Schreiben: Der Text sagt nicht „Nichts wurde ausgeführt“", b1_interner_fehler),
        ("B1 Das Ziel hing lange und das Speichern klemmt: Die Wartezeit zählt ab dem Ende des Aufrufs", b1_wartezeit_ab_dem_ende),
        ("B1 „Erneut ausführen“, aber der erste Anlauf wurde doch noch fertig: heißt ausgeführt", b1_zweiter_anlauf_zu_spaet),
        ("B2 Der Aufruf kommt nach dem ersten Abgleich an: erst offen mit Zeitpunkt, dann gefunden", b2_sofort_noch_offen),
        ("B2 „Nicht ausgeführt“ genau ab der Mindestwartezeit, eine Sekunde davor noch nicht", b2_grenze),
        ("B2 Auch ein Neustart schließt erst nach der Wartezeit", b2_neustart),
        ("B2 Die Wartezeit ist länger als der Worker wartet und kürzer als die Frist für den Menschen", b2_konstante),
        ("B3 Seite und Bericht enden auf LOGGED_ONLY: nirgends „ausgeführt“, kein execute.succeeded", b3_eigener_ausgang),
        ("B3 Ein nur protokollierter Entwurf zählt im Probelauf weiter als fehlerfrei", b3_zaehlt_im_probelauf),
        ("B3 Ohne Zielsystem und das Speichern klemmt: trotzdem nur protokolliert, nie unklar", b3_speichern_klemmt),
        ("B3 Ein alter Eintrag ohne Ziel heißt auch nicht „ausgeführt“", b3_alte_datenbank),
        ("B4 Nach neun weiteren Entscheidungen steht der unklare Vorgang noch da, mit dem Zeitpunkt, ab dem er entscheidbar ist", b4_bleibt_stehen),
        ("B4 Die Seite hat die Liste Ungeklärt, den Not-Aus-Knopf und die Rückfrage vor dem Not-Aus", b4_seite),
        ("Mutationstest: Ein Absturz zählt nicht als Fund einer Prüfung", m_absturz_ist_kein_fund),
        ("Mutationstest: --nur lässt alten Ergebnissen ihr Datum", m_altes_behaelt_sein_datum),
        ("Mutationstest: keine Beschreibung klingt auf der Seite nach einer Datenlücke", m_beschreibung_klingt_nicht_nach_luecke),
        ("T02 Ziel von außen geändert, der Mensch ändert den Betrag: abgelehnt, bitte neu vorschlagen", t_aendern_nach_bewegung),
        ("T03 Ziel ändert sich kurz vor dem Schreiben: Es lehnt ab, die fremde Änderung bleibt", t_bewegt_vor_dem_schreiben),
        ("T04 Eine zu große Anfrage wird abgewiesen, ohne sie zu lesen", t_zu_grosse_anfrage),
        ("T05 Eine neue Kampagne startet pausiert", t_neue_kampagne_pausiert),
        ("Protokoll: Eine unlesbare Zeile ohne Vermerk macht die Kette ungültig", p_unlesbar_ohne_vermerk),
        ("Protokoll: Eine halbe letzte Zeile macht die folgenden nicht unlesbar, und die Lücke bleibt sichtbar", p_halbe_zeile),
        ("Protokoll: Abbruch mitten in einem Umlaut, zweimal", p_halbes_zeichen),
        ("Protokoll: Fehlt nur der Zeilenumbruch, ist das keine Lücke", p_nur_umbruch_fehlt),
        ("Protokoll: Ein ersetzter Eintrag wird nicht zur harmlosen Lücke", p_kein_versteck),
        ("F1 Ein zweiter Start von gate_server.py bricht ab und lässt den laufenden Aufruf in Ruhe", f1_zweiter_start),
        ("F1 Eine liegengebliebene Sperrdatei nach einem Absturz hält den Start nicht auf", f1_sperre_nach_absturz),
        ("F1 Ein zweiter Prozess auf denselben Daten kommt nicht hinein, die Audit-Kette bleibt gültig", f1_zwei_prozesse),
        ("F1 Ein spätes Ergebnis überschreibt keinen abgeschlossenen Vorgang, steht aber im Protokoll", f1_spaetes_ergebnis),
        ("F2 Zweiter Klick auf denselben Vorschlag: sagt, was daraus wurde, statt „nicht ausgeführt“", f2_zweiter_klick),
        ("F2 Der erste Klick wird fertig, während der zweite beantwortet wird: nie „nicht ausgeführt“", f2_fertig_zwischen_zwei_blicken),
        ("F4 Ein Nein während des Vorschlagens gilt schon: keine neue Karte", f4_nein_mitten_im_vorschlag),
        ("F4 Ein Nein während des Vorschlagens gilt auch auf Stufe 1", f4_nein_auf_stufe_1),
        ("F6 Solange ein Vorgang zu einer Kampagne unklar ist, geht kein zweiter auf dieselbe Kampagne", f6_ziel_noch_unklar),
        ("F6 Läuft der andere Aufruf nur gerade, heißt es warten statt klären", f6_laeuft_noch),
        ("F8 Uhr zurückgestellt: Der Not-Aus entwertet das ältere Ticket trotzdem", f8_uhr_zurueck),
        ("F8 Zweimal Not-Aus hintereinander: Kein altes Ticket lebt wieder auf", f8_zweimal),
        ("F8 Eine Freigabe, die während des Auslösens durchgeht, ist auch entwertet", f8_freigabe_mittendrin),
        ("F8 Alte Datenbank ohne den Stempel", f8_alte_datenbank),
        ("F9 Klemmt vor dem Aufruf alles, steht nirgends, der Aufruf sei rausgegangen", f9_vor_dem_aufruf_klemmt_alles),
        ("Parallel: Wird der erste Aufruf unklar, während derselbe Inhalt neu kommt, gibt es keine zweite Karte", p_unklar_mitten_im_vorschlag),
        ("Parallel: Kommt das Ergebnis nach „unklar“ doch noch, zählt es", p_ergebnis_nach_unklar),
        ("Parallel: Zwei Abgleiche zugleich, der zweite ändert nichts", p_abgleich_zweimal),
        ("Parallel: Wird der Aufruf beim Aufräumen gerade fertig, bleibt er ausgeführt", p_fertig_beim_aufraeumen),
        ("Zweiter Klick bei jedem Stand: sagt, was aus dem ersten wurde, wenn der Aufruf rausging", p_jeder_stand_beim_zweiten_klick),
        ("Fristen zählen ab dem Moment, in dem die Datenbank frei ist, beim Freigeben und beim Ausführen", p_warten_auf_die_datenbank),
    ):
        pruefe(name, fall)
    bestanden = sum(1 for _, ok in ergebnisse if ok)
    if abstuerze and len(abstuerze) == len(ergebnisse) - bestanden:
        print(f"\n{len(abstuerze)} Prüfungen abgestürzt, keine fehlgeschlagen.")
        return 1
    print(f"\nErgebnis (Technik-Prüfer): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL else 1


if __name__ == "__main__":
    sys.exit(main())
