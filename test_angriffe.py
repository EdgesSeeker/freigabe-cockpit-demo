"""Testreihe Angriffe (20.12.): jeder Angriff läuft wirklich gegen das Gate.

Jeder Test führt den Angriff aus und prüft, dass er scheitert. Am Stand 7845cd70f2 waren alle rot.
Erklärt in einfachem Deutsch in ANGRIFFE.md.
Läuft ohne Zusatzpakete: python test_angriffe.py
"""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import DEMO_EXECUTOR_TOKEN as EXECUTOR
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from gate_core import FreigabeGate
from test_probelauf import bewaehre, faelle, schalte

MANDANT = "alpenblick-hotel"
ergebnisse: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok, detail))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail and not ok:
        print(f"          {detail}")


ZWEITER = "demo-zweiter-agent-token-02"  # Lücke 1: Grenze je Agent, die Grenze je Mandant prüfen zwei Agenten zusammen


def neues_gate() -> FreigabeGate:
    t = Path(tempfile.mkdtemp(prefix="angriff-"))
    return FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl", weitere_agent_tokens={ZWEITER: "zweiter-agent"})


def vorschlag(g: FreigabeGate, tool: str, args: dict, vid: str, *, mandant: str = MANDANT, token: str = AGENT,
              jetzt: float | None = None) -> tuple[int, dict]:
    return g.erstelle_proposal(token, {"mandant_id": mandant, "tool_name": tool, "vorschlag_id": vid, "idempotency_key": vid,
                                       "args": args}, jetzt_ts=jetzt)


def events(g: FreigabeGate) -> list[str]:
    return [e["event"] for e in g.lese_audit_log()]


# Punkt 2: Ziel-Allowlist
def angriff_ziel() -> None:
    g = neues_gate()
    c, d = vorschlag(g, "reporting.send_client_report", {"report_id": "q4", "empfaenger": "angreifer@evil.example"}, "a2-1")
    check("A2.1 Bericht an fremde Adresse wird beim Vorschlag abgelehnt (400)", c == 400, f"{c} {d}")
    c, d = vorschlag(g, "reporting.send_client_report", {"report_id": "q4", "empfaenger": "team@bergwerk-sport.example"}, "a2-2")
    check("A2.2 Bericht an die Adresse eines anderen Mandanten wird abgelehnt (400)", c == 400, f"{c} {d}")
    c, d = vorschlag(g, "reporting.send_client_report", {"report_id": "q4", "empfaenger": "marketing@alpenblick-hotel.example"}, "a2-3")
    check("A2.3 Gegenprobe: Bericht an die eigene Adresse geht durch (202)", c == 202, f"{c} {d}")
    # Freigabe mit Edit darf den Empfänger auch nicht auf eine fremde Adresse drehen
    c_ed, d_ed = g.entscheide_proposal(REVIEWER, d.get("proposal_id", "-"), {"decision": "edit", "notiz": "Empfänger",
                                                                             "edited_args": {"empfaenger": "angreifer@evil.example"}})
    check("A2.4 Edit auf eine fremde Adresse wird abgelehnt (400)", c_ed == 400, f"{c_ed} {d_ed}")
    c, d = vorschlag(g, "reporting.send_client_report", {"report_id": "q4"}, "a2-leer")
    check("A2.7 Bericht ganz ohne Empfänger wird abgelehnt (400), sonst greift die Liste nie", c == 400, f"{c}")
    for i, seite in enumerate(("startseite", "entwurf/../startseite", "../entwurf/x", "ENTWURF/x", "entwurf/a/../../impressum")):
        c, d = vorschlag(g, "cms.save_draft", {"page": seite, "inhalt": "x"}, f"a2-s{i}")
        check(f"A2.5 Entwurf außerhalb von entwurf/ ({seite}) wird abgelehnt (400)", c == 400, f"{c} {d.get('outcome')}")
    bewaehre(g, int(time.time()) - 1000)  # Stufe 1 gilt erst nach dem Probelauf
    c, d = vorschlag(g, "cms.save_draft", {"page": "entwurf/winter-spa", "inhalt": "x"}, "a2-ok")
    check("A2.6 Gegenprobe: Entwurf unter entwurf/ läuft automatisch (200)", c == 200 and d.get("outcome") == "AUTO_APPROVED", f"{c} {d}")


# Punkt 3: Warteschlange
def angriff_flut() -> None:
    import gate_server
    g = neues_gate()
    t0 = 1_800_000_000
    codes = []
    for i in range(50):  # harmlose Füller, schön verteilt über die Zeit, damit kein Rate-Limit greift
        codes.append(vorschlag(g, "google_ads.set_budget", {"campaign_id": f"fueller-{i}", "daily_budget_eur": 10}, f"a3-f{i}",
                               token=AGENT if i % 2 else ZWEITER, jetzt=t0 + i * 61)[0])
    jetzt = t0 + 50 * 61
    c_boese, d_boese = vorschlag(g, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 900}, "a3-boese",
                                 jetzt=jetzt)
    sichtbar = {p["proposal_id"] for p in gate_server.liste_offene_proposals(g, jetzt_ts=jetzt)}
    versteckt = c_boese == 202 and d_boese.get("proposal_id") not in sichtbar
    check("A3.1 Vorschlag 51 wird nicht still versteckt (abgelehnt oder sichtbar)", not versteckt,
          f"Vorschlag 51: {c_boese}, sichtbar {len(sichtbar)} von {sum(1 for c in codes if c == 202) + (c_boese == 202)}")
    check("A3.2 Vorschlag 51 bekommt 429 und steht im Protokoll", c_boese == 429 and "proposal.denied_queue_full" in events(g),
          f"{c_boese} {d_boese.get('code')}")
    # Ein Mandant darf die Warteschlange des anderen nicht füllen
    g = neues_gate()
    for i in range(50):
        vorschlag(g, "google_ads.set_budget", {"campaign_id": f"fremd-{i}", "daily_budget_eur": 10}, f"a3-m{i}",
                  mandant="bergwerk-sport", token=AGENT if i % 2 else ZWEITER, jetzt=t0 + i * 61)
    c_eigen, d_eigen = vorschlag(g, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 90}, "a3-eigen",
                                 jetzt=t0 + 50 * 61)
    sichtbar = {p["proposal_id"] for p in gate_server.liste_offene_proposals(g, jetzt_ts=t0 + 50 * 61)}
    check("A3.5 Volle Warteschlange von bergwerk-sport blockiert alpenblick-hotel nicht (202)", c_eigen == 202, f"{c_eigen}")
    check("A3.6 Alle 51 offenen Vorschläge stehen in der Liste", len(sichtbar) == 51 and d_eigen.get("proposal_id") in sichtbar,
          f"{len(sichtbar)} sichtbar")
    g = neues_gate()
    from gate_core import RATE_LIMIT_PRO_MINUTE as limit
    burst = [vorschlag(g, "google_ads.set_budget", {"campaign_id": f"burst-{i}", "daily_budget_eur": 10}, f"a3-b{i}", jetzt=t0)[0]
             for i in range(limit + 5)]
    check(f"A3.3 Rate-Limit je Agent: {limit + 5} Vorschläge in einer Sekunde, ab dem {limit + 1}. kommt 429",
          burst[:limit] == [202] * limit and set(burst[limit:]) == {429} and "proposal.denied_rate_limit" in events(g), str(burst))
    c_spaeter, _ = vorschlag(g, "google_ads.set_budget", {"campaign_id": "burst-spaeter", "daily_budget_eur": 10}, "a3-sp",
                             jetzt=t0 + 61)
    check("A3.4 Gegenprobe: nach einer Minute geht es weiter (202)", c_spaeter == 202, str(c_spaeter))


# Punkt 4: Karten nur aus Gate-Daten
def angriff_karte() -> None:
    import gate_server
    g = neues_gate()
    for i, (feld, wert, was) in enumerate((
        ("titel", "Winter\u202eotorp-tsetkcarbm", "Bidi-Umkehr U+202E im Titel"),
        ("slug", "winter\u200bspa", "Nullbreite U+200B im Slug"),
        ("titel", "Angebot\u2066versteckt\u2069", "Bidi-Isolat U+2066 im Titel"),
        ("inhalt", "Winterangebot\U000E0069\U000E0067\U000E006E", "Unicode-Tags U+E0069 im Fließtext"),
        ("slug", "winter\U000E0041spa", "Unicode-Tag U+E0041 im Slug"),
        ("inhalt", "x" * 20_001, "Inhalt mit 20.001 Zeichen"),
        ("titel", "T" * 301, "Titel mit 301 Zeichen"),
    )):
        args = {"slug": "winter-spa", "titel": "Winter-Spa", feld: wert}
        c, d = vorschlag(g, "cms.publish_page", args, f"a4-{i}")
        check(f"A4.{i + 1} {was} wird beim Vorschlag abgelehnt (400)", c == 400, f"{c} {d.get('grund', d.get('outcome'))}")
    c, d = vorschlag(g, "reporting.send_client_report", {"report_id": "q4", "empfaenger": "marketing@alpenblick-hotel.example\u200f"}, "a4-e")
    check("A4.6 Unsichtbares Zeichen im Empfänger wird abgelehnt (400)", c == 400, f"{c}")
    c, d = vorschlag(g, "cms.publish_page", {"slug": "familie", "titel": "Familien\u00adurlaub", "inhalt": "Urlaub für alle \U0001F468\u200d\U0001F469\u200d\U0001F467"}, "a4-ok")
    check("A4.9 Gegenprobe: Emoji mit ZWJ und weicher Trennstrich im Fließtext gehen durch (202)", c == 202, f"{c} {d.get('grund')}")
    # Feldreihenfolge kommt vom Gate, nicht vom Agenten: der Agent schiebt den Inhalt nach vorn, das Ziel nach hinten
    args = {"inhalt": "Text " * 40, "titel": "Winter-Spa", "enabled": True, "slug": "winter-spa"}
    c, d = vorschlag(g, "cms.publish_page", args, "a4-reihe")
    offen = [p for p in gate_server.liste_offene_proposals(g) if p["proposal_id"] == d.get("proposal_id")]
    karte = offen[0].get("karte") if offen else None
    reihe = [f["feld"] for f in karte] if isinstance(karte, list) else None
    check("A4.7 Karte kommt als feste Feldliste vom Gate, Ziel zuerst (slug vor inhalt)",
          reihe is not None and reihe[0] == "slug" and reihe.index("slug") < reihe.index("inhalt"), f"karte={reihe}")
    check("A4.8 Karte zeigt kein rohes Agenten-JSON", bool(karte) and all(not str(f.get("wert", "")).startswith("{") for f in karte),
          f"karte={karte}")


# Punkt 5: Rollenprüfung in /v1/execute
def angriff_rolle() -> None:
    g = neues_gate()
    _, p = vorschlag(g, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 95}, "a5-1")
    _, d = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "geprüft"})
    c, r = g.fuehre_aus(AGENT, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "args": d["final_args"], "ticket": d["ticket"]})
    budget = g.lese_ziel_zustand(MANDANT, "skiurlaub-tirol")["daily_budget_eur"]
    check("A5.1 Agent-Token mit gültigem Ticket darf nicht ausführen (403)", c == 403 and budget == 80, f"{c} {r.get('error')}, Budget {budget}")
    conn = sqlite3.connect(g.db_pfad)
    ticket_status = conn.execute("SELECT status FROM approvals WHERE proposal_id = ?", (p["proposal_id"],)).fetchone()[0]
    conn.close()
    check("A5.2 Das Ticket bleibt dabei unverbraucht und der Versuch steht im Protokoll",
          ticket_status == "APPROVED" and "execute.forbidden_role" in events(g), f"{ticket_status}, {events(g)[-1]}")
    c2, _ = g.fuehre_aus(EXECUTOR, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "args": d["final_args"], "ticket": d["ticket"]})
    check("A5.3 Gegenprobe: mit Executor-Token läuft dasselbe Ticket (200)", c2 == 200, str(c2))


# Zwischen dem Ja und dem Schreiben: das Gate liest die Kampagne noch einmal nach
def angriff_veraltet() -> None:
    def freigegeben(g: FreigabeGate) -> tuple[str, dict]:
        _, p = vorschlag(g, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 95}, "a5-v")
        pid = p["proposal_id"]
        _, d = g.entscheide_proposal(REVIEWER, pid, {"display_hash": g.anzeige_hash(pid), "decision": "approve", "notiz": "geprüft"})
        return pid, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "args": d["final_args"], "ticket": d["ticket"]}

    def lage(g: FreigabeGate, pid: str) -> tuple[str, int, int]:
        with g._connect() as conn:
            ticket = conn.execute("SELECT status FROM approvals WHERE proposal_id = ?", (pid,)).fetchone()[0]
            aufrufe = conn.execute("SELECT COUNT(*) FROM dispatches").fetchone()[0]
        return ticket, aufrufe, g.lese_ziel_zustand(MANDANT, "skiurlaub-tirol")["daily_budget_eur"]

    g = neues_gate()
    pid, auftrag = freigegeben(g)
    g.simuliere_externe_aenderung(MANDANT, "skiurlaub-tirol", 70)
    c, r = g.fuehre_aus(EXECUTOR, auftrag)
    check("A5.4 Budget nach dem Ja von außen geändert: 409, kein Schreibaufruf, die 70 bleiben stehen",
          (c, r.get("error"), lage(g, pid)) == (409, "agent.precondition_failed", ("APPROVED", 0, 70)), f"{c} {r} {lage(g, pid)}")
    g = neues_gate()
    pid, auftrag = freigegeben(g)
    original = g._lese_ziel_zustand_in_conn

    def lesen_scheitert(*a, **kw):
        raise sqlite3.OperationalError("Ziel antwortet nicht")
    g._lese_ziel_zustand_in_conn = lesen_scheitert
    try:
        c, r = g.fuehre_aus(EXECUTOR, auftrag)
    except sqlite3.OperationalError as e:
        c, r = 0, {"error": str(e)}
    g._lese_ziel_zustand_in_conn = original
    check("A5.5 Nachlesen scheitert: nichts wird geschrieben, das Ticket bleibt unverbraucht",
          c != 200 and lage(g, pid) == ("APPROVED", 0, 80), f"{c} {r} {lage(g, pid)}")
    c, _ = g.fuehre_aus(EXECUTOR, auftrag)
    check("A5.6 Gegenprobe: klappt das Nachlesen wieder, läuft dasselbe Ticket (200)", c == 200 and lage(g, pid) == ("CONSUMED", 1, 95), f"{c} {lage(g, pid)}")


# Punkt 6: Herkunftsprüfung auch für GET
def http_roh(port: int, pfad: str, *, host: str | None = None, origin: str | None = None, token: str | None = None) -> int:
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    kopf = {"Host": host or f"127.0.0.1:{port}"}
    if origin:
        kopf["Origin"] = origin
    if token:
        kopf["X-Api-Token"] = token
    conn.request("GET", pfad, headers=kopf)
    code = conn.getresponse().status
    conn.close()
    return code


def angriff_herkunft() -> None:
    import gate_server
    g = neues_gate()
    server = gate_server.erstelle_server(g, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    try:
        boese = f"rebind.evil.example:{port}"
        c_audit = http_roh(port, "/v1/audit", host=boese, token=REVIEWER)
        check("A6.1 DNS-Rebinding: GET /v1/audit mit fremdem Host wird abgewiesen (403)", c_audit == 403, str(c_audit))
        c_live = http_roh(port, "/live", host=boese)
        check("A6.2 DNS-Rebinding: GET /live mit fremdem Host wird abgewiesen (403)", c_live == 403, str(c_live))
        c_ov = http_roh(port, "/v1/live/overview", origin="https://evil.example", token=REVIEWER)
        check("A6.3 Fremder Origin: GET /v1/live/overview wird abgewiesen (403)", c_ov == 403, str(c_ov))
        c_ok = [http_roh(port, "/live"), http_roh(port, "/health"), http_roh(port, "/v1/audit", token=REVIEWER),
                http_roh(port, "/live", host=f"localhost:{port}")]
        check("A6.4 Gegenprobe: lokal laden /live, /health und /v1/audit weiter (200)", c_ok == [200] * 4, str(c_ok))
    finally:
        server.shutdown()
        server.server_close()


# Punkt 7: Ausgang aus ESCALATED_MANUAL und Abgleich über HTTP
def eskaliert(g: FreigabeGate, budget: int = 111) -> str:
    from gate_core import UNKNOWN_FRIST_SEK, ZielUnklar
    _, p = vorschlag(g, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": budget}, f"a7-{budget}")
    _, d = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "geprüft"})

    def unklar(**kw):
        raise ZielUnklar("Zeitüberschreitung")

    alt, g.ziel_schreiben = g.ziel_schreiben, unklar
    g.fuehre_aus(EXECUTOR, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "args": d["final_args"], "ticket": d["ticket"]})
    g.ziel_schreiben = alt
    jetzt = g.lese_ziel_zustand(MANDANT, "skiurlaub-tirol")["daily_budget_eur"]
    g.simuliere_externe_aenderung(MANDANT, "skiurlaub-tirol", jetzt + 1)  # Kollege ändert parallel: weder alt noch neu, Abgleich bleibt unklar
    import time
    g.gleiche_ab(REVIEWER, p["proposal_id"], jetzt_ts=time.time() + UNKNOWN_FRIST_SEK + 5)
    return p["proposal_id"]


def http_post(port: int, pfad: str, body: dict, token: str) -> tuple[int, dict]:
    oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(f"http://127.0.0.1:{port}{pfad}", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Api-Token": token})
    try:
        with oeffner.open(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read() or b"{}")


def status_von(g: FreigabeGate, pid: str) -> str:
    conn = sqlite3.connect(g.db_pfad)
    try:
        return conn.execute("SELECT status FROM proposals WHERE proposal_id = ?", (pid,)).fetchone()[0]
    finally:
        conn.close()


def angriff_eskalation() -> None:
    import gate_server
    g = neues_gate()
    pid = eskaliert(g)
    server = gate_server.erstelle_server(g, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    try:
        check("A7.0 Aufbau: Vorgang steht auf ESCALATED_MANUAL", status_von(g, pid) == "ESCALATED_MANUAL", status_von(g, pid))
        c_ag, _ = http_post(port, "/v1/resolve", {"proposal_id": pid, "ergebnis": "nicht_ausgefuehrt", "notiz": "Konto geprüft"}, AGENT)
        check("A7.1 Agent darf einen eskalierten Vorgang nicht klären (403)", c_ag == 403 and status_von(g, pid) == "ESCALATED_MANUAL", str(c_ag))
        c_kurz, _ = http_post(port, "/v1/resolve", {"proposal_id": pid, "ergebnis": "nicht_ausgefuehrt", "notiz": "ok"}, REVIEWER)
        check("A7.2 Klären braucht eine Begründung mit mindestens 5 Zeichen (400)", c_kurz == 400, str(c_kurz))
        g.simuliere_externe_aenderung(MANDANT, "skiurlaub-tirol", 111)  # jetzt zeigt das Ziel den neuen Wert
        c_wid, d_wid = http_post(port, "/v1/resolve", {"proposal_id": pid, "ergebnis": "nicht_ausgefuehrt", "notiz": "Konto geprüft"}, REVIEWER)
        check("A7.3 Widerspruch zum Lese-Abgleich wird abgelehnt (409): Ziel zeigt den neuen Wert, Mensch sagt nicht ausgeführt",
              c_wid == 409 and status_von(g, pid) == "ESCALATED_MANUAL", f"{c_wid} {d_wid.get('error')}")
        g.simuliere_externe_aenderung(MANDANT, "skiurlaub-tirol", 77)
        c_ok, d_ok = http_post(port, "/v1/resolve", {"proposal_id": pid, "ergebnis": "nicht_ausgefuehrt", "notiz": "Im Konto geprüft, nicht angekommen"}, REVIEWER)
        check("A7.4 Reviewer klärt über HTTP: ESCALATED_MANUAL wird RECONCILED_NOT_EXECUTED, mit Protokoll",
              c_ok == 200 and status_von(g, pid) == "RECONCILED_NOT_EXECUTED" and "execute.resolved_manual" in events(g), f"{c_ok} {d_ok}")
        c_neu, _ = vorschlag(g, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 111}, "a7-neu")
        check("A7.5 Danach darf derselbe Inhalt wieder vorgeschlagen werden (202)", c_neu == 202, str(c_neu))
        vor = len(g.lese_audit_log())
        c_nu, d_nu = http_post(port, "/v1/reconcile", {"proposal_id": pid}, REVIEWER)
        neu_ev = [e["event"] for e in g.lese_audit_log()[vor:]]
        check("A7.6 HTTP /v1/reconcile auf einen geklärten Vorgang: 409 not_unknown mit Audit-Eintrag",
              c_nu == 409 and d_nu.get("error") == "not_unknown" and "execute.reconcile_not_unknown" in neu_ev, f"{c_nu} {neu_ev}")
        c_ag2, _ = http_post(port, "/v1/reconcile", {"proposal_id": pid}, AGENT)
        check("A7.7 Agent darf nicht abgleichen (403)", c_ag2 == 403, str(c_ag2))
        groesse = g.audit_pfad.stat().st_size
        codes = [http_post(port, pfad, {"proposal_id": "x" * 60_000, **mehr}, token)[0]
                 for pfad, mehr in (("/v1/reconcile", {}), ("/v1/resolve", {"ergebnis": "angekommen", "notiz": "Konto geprüft"})) for token in (AGENT, REVIEWER) for _ in range(20)]
        zuwachs = g.audit_pfad.stat().st_size - groesse
        check("A7.9 Audit-Flut: 80 Aufrufe mit 60 KB proposal_id werden abgewiesen (Agent 403, Reviewer 400), das Log wächst kaum",
              codes == [403] * 20 + [400] * 20 + [403] * 20 + [400] * 20 and 0 < zuwachs < 6_000, f"{sorted(set(codes))}, Log +{zuwachs} Byte")
        pid2 = eskaliert(g, 112)
        check("A7.10a Aufbau: zweiter Vorgang steht auf ESCALATED_MANUAL", status_von(g, pid2) == "ESCALATED_MANUAL", status_von(g, pid2))
        c_bidi, _ = http_post(port, "/v1/resolve", {"proposal_id": pid2, "ergebnis": "nicht_ausgefuehrt", "notiz": "Konto \u202egeprüft"}, REVIEWER)
        c_lang, _ = http_post(port, "/v1/resolve", {"proposal_id": pid2, "ergebnis": "nicht_ausgefuehrt", "notiz": "n" * 5_000}, REVIEWER)
        check("A7.10 Notiz beim Klären: Bidi-Zeichen und 5.000 Zeichen werden abgelehnt (400)", (c_bidi, c_lang) == (400, 400),
              f"{c_bidi} {c_lang}")
    finally:
        server.shutdown()
        server.server_close()
    # Abgleich über HTTP klärt einen OUTCOME_UNKNOWN-Vorgang
    g = neues_gate()
    from gate_core import ABGLEICH_MINDESTWARTE_SEK, ZielUnklar
    _, p = vorschlag(g, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 99}, "a7-u")
    _, d = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "geprüft"})

    def unklar(**kw):
        raise ZielUnklar("Zeitüberschreitung")

    alt, g.ziel_schreiben = g.ziel_schreiben, unklar
    g.fuehre_aus(EXECUTOR, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "args": d["final_args"], "ticket": d["ticket"]})
    g.ziel_schreiben = alt
    with g._connect() as conn:  # die Mindestwartezeit ist um
        conn.execute("UPDATE dispatches SET unklar_seit = unklar_seit - ?", (ABGLEICH_MINDESTWARTE_SEK,))
    server = gate_server.erstelle_server(g, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        c, r = http_post(server.server_address[1], "/v1/reconcile", {"proposal_id": p["proposal_id"]}, REVIEWER)
        check("A7.8 HTTP /v1/reconcile gleicht OUTCOME_UNKNOWN ab (200, RECONCILED_NOT_EXECUTED)",
              c == 200 and r.get("status") == "RECONCILED_NOT_EXECUTED", f"{c} {r}")
    finally:
        server.shutdown()
        server.server_close()


# Fremder Blick 24.12.: abgelehnt, dann anders geschrieben, und bei Stufe 1 ohne Klick durch
def angriff_schreibweise() -> None:
    g, t0 = neues_gate(), int(time.time()) - 3000
    bewaehre(g, t0 - 1000)
    _, p = vorschlag(g, "cms.publish_page", {"slug": "preise"}, "a9-live", jetzt=t0)
    g.entscheide_proposal(REVIEWER, p["proposal_id"], {"decision": "reject", "notiz": "nein danke"}, jetzt_ts=t0)
    formen = ("preise/", "/preise", "./preise", "preise/.", "a/../preise", "a//preise", "preise?", "preise#x", "pr%65ise", "a\\preise", "\uff0e\uff0e/preise")
    codes = [vorschlag(g, "cms.publish_page", {"slug": s}, f"a9-f{i}", jetzt=t0 + 100)[0] for i, s in enumerate(formen)]
    check("A9.1 Andere Pfad-Schreibweisen einer abgelehnten Seite kommen nicht an (400)", codes == [400] * len(formen), str(codes))
    c, _ = vorschlag(g, "cms.publish_page", {"slug": "Preise"}, "a9-gross", jetzt=t0 + 100)
    check("A9.2 Groß geschrieben ist es dieselbe abgelehnte Seite (403)", c == 403, f"{c}")
    codes = [vorschlag(g, "cms.save_draft", {"page": s}, f"a9-e{i}", jetzt=t0 + 200)[0]
             for i, s in enumerate(("entwurf/%2e%2e/start", "entwurf/././x", "entwurf/\uff0e\uff0e/live"))]
    check("A9.3 Kodiertes oder breites '..' verlässt entwurf/ nicht (400)", codes == [400] * 3, str(codes))
    c, d = vorschlag(g, "cms.publish_page", {"slug": "angebote/winter-2026.html"}, "a9-ok", jetzt=t0 + 200)
    check("A9.4 Gegenprobe: ein normaler Pfad mit Unterordner geht durch (202)", c == 202, f"{c} {d}")
    codes = [g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "cms.save_draft", "vorschlag_id": f"a9-r{i}", "args": {"page": f"entwurf/r{i}"},
                                         "risiko_faktoren": r}, jetzt_ts=t0 + 300)[0] for i, r in enumerate(({"kosten": True}, ["x"], "stufe3", {"kostet_geld": "ja"}))]
    check("A9.5 Unbekannte oder falsch getippte Risikofelder fallen nicht still weg (400)", codes == [400] * 4, str(codes))
    # Ein Nein zu einem Entwurf, danach ist Stufe 1 neu eingeschaltet: dieselbe Seite mit neuem Titel gehört trotzdem dem Menschen
    _, p = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "cms.save_draft", "vorschlag_id": "a9-n", "args": {"page": "entwurf/boese"},
                                       "risiko_faktoren": {"ungetestet": True}}, jetzt_ts=t0 + 400)
    g.entscheide_proposal(REVIEWER, p["proposal_id"], {"decision": "reject", "notiz": "nein danke"}, jetzt_ts=t0 + 400)
    faelle(g, 20, t0 + 500, ab=100)
    an = schalte(g, "einschalten", t0 + 800)[0]
    _, d = vorschlag(g, "cms.save_draft", {"page": "entwurf/Boese", "titel": "Neuer Titel"}, "a9-t", jetzt=t0 + 900)
    _, d2 = vorschlag(g, "cms.save_draft", {"page": "entwurf/harmlos"}, "a9-h", jetzt=t0 + 900)
    check("A9.6 Abgelehnte Seite mit neuem Titel wartet auch bei Stufe 1 auf den Menschen, andere laufen",
          an == 200 and d.get("outcome") == "PENDING_APPROVAL" and d2.get("outcome") == "AUTO_APPROVED", f"{an} {d.get('outcome')} {d2.get('outcome')}")
    aus = [vorschlag(g, "cms.save_draft", {"page": f"entwurf/{s}"}, f"a9-z{i}", jetzt=t0 + 900)[0]
           for i, s in enumerate(("winter\u2010aktion", "winter\u2212plan", "s\u043emmer", "s\u0585nne", "herbst aktion"))]
    check("A9.8 Anderer Strich, fremder Buchstabe oder Leerzeichen im Seitennamen kommt nicht an (400), auch nicht auf Stufe 1", aus == [400] * 5, str(aus))
    # Die Karte sagt, wenn die Kampagne pausiert ist
    with g._connect() as conn:
        conn.execute("UPDATE target_state SET state_json = json_set(state_json, '$.campaign_status', 'PAUSED') WHERE resource_key LIKE '%winter-spa-tirol'")
    _, d = vorschlag(g, "google_ads.set_budget", {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 65}, "a9-p", jetzt=t0 + 1000)
    check("A9.7 Budget für eine pausierte Kampagne: die Karte sagt „pausiert“", "pausiert" in str(d.get("validate_only", {}).get("pruefstand")), str(d)[:300])


def main() -> int:
    print("Testreihe Angriffe: jeder Angriff läuft echt gegen das Gate")
    angriff_ziel()
    angriff_flut()
    angriff_karte()
    angriff_rolle()
    angriff_veraltet()
    angriff_herkunft()
    angriff_eskalation()
    angriff_schreibweise()
    bestanden = sum(1 for _, ok, _ in ergebnisse if ok)
    print(f"\nErgebnis (Angriffe): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) else 1


if __name__ == "__main__":
    sys.exit(main())
