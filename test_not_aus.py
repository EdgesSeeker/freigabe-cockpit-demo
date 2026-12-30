"""Testreihe Not-Aus (21.12.): ein Reviewer hält alle Freigaben und Ausführungen auf einmal an.

Auslösen und Aufheben nur mit Reviewer-Token und Grund, beide im Audit-Log. Der Zustand liegt in SQLite und
übersteht einen Neustart. Solange er gilt, weist das Gate Freigaben und Ausführungen ab (423 not_aus_aktiv).
Neue Vorschläge kommen weiter an und warten. Vorgänge mit unklarem Ausgang bleiben, wie sie sind.
Läuft ohne Zusatzpakete: python test_not_aus.py
"""

from __future__ import annotations

import http.client
import json
import sqlite3
import sys
import tempfile
import threading
from pathlib import Path

from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from gate_core import FreigabeGate

EXECUTOR = "demo-executor-worker-token-77"
MANDANT, KAMPAGNE, T0 = "alpenblick-hotel", "skiurlaub-tirol", 1_800_000_000
ergebnisse: list[tuple[str, bool]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail and not ok:
        print(f"          {detail}")


def neues_gate(ordner: Path | None = None) -> FreigabeGate:
    t = ordner or Path(tempfile.mkdtemp(prefix="not-aus-"))
    return FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl")


def vorschlag(g: FreigabeGate, nr: int, jetzt: int, kampagne: str = KAMPAGNE) -> tuple[int, dict]:
    vid = f"na-{nr}"
    return g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": vid,
                                       "idempotency_key": vid, "args": {"campaign_id": kampagne, "daily_budget_eur": 61 + nr if kampagne != KAMPAGNE else 81 + nr}},
                               jetzt_ts=jetzt)


def freigeben(g: FreigabeGate, pid: str, jetzt: int) -> tuple[int, dict]:
    return g.entscheide_proposal(REVIEWER, pid, {"display_hash": g.anzeige_hash(pid), "decision": "approve", "notiz": "geprüft"},
                                 jetzt_ts=jetzt)


def ausfuehren(g: FreigabeGate, d: dict, jetzt: int) -> tuple[int, dict]:
    body = {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "args": d["final_args"], "ticket": d["ticket"]}
    return g.fuehre_aus(EXECUTOR, body, jetzt_ts=jetzt)


def teste_gate() -> None:
    if not hasattr(FreigabeGate, "loese_not_aus"):
        check("Gate kennt einen Not-Aus (loese_not_aus, hebe_not_aus_auf, not_aus_status)", False, "Methoden fehlen")
        return
    ordner = Path(tempfile.mkdtemp(prefix="not-aus-"))
    g = neues_gate(ordner)
    _, p1 = vorschlag(g, 1, T0)
    c_frei, d_frei = freigeben(g, p1["proposal_id"], T0 + 1)  # vor dem Not-Aus freigegeben, Ticket noch nicht eingelöst
    _, p2 = vorschlag(g, 2, T0 + 2)
    _, p3 = vorschlag(g, 3, T0 + 3)
    with sqlite3.connect(g.db_pfad) as conn:
        conn.execute("UPDATE proposals SET status = 'OUTCOME_UNKNOWN' WHERE proposal_id = ?", (p3["proposal_id"],))

    c_ag, d_ag = g.loese_not_aus(AGENT, "Agent will anhalten", jetzt_ts=T0 + 4)
    c_ex, _ = g.loese_not_aus(EXECUTOR, "Worker will anhalten", jetzt_ts=T0 + 4)
    check("N1 Agent und Worker lösen den Not-Aus nicht aus (403)", c_ag == 403 and c_ex == 403, f"{c_ag} {c_ex} {d_ag}")
    c_ohne, _ = g.loese_not_aus(REVIEWER, "", jetzt_ts=T0 + 4)
    check("N2 Ohne Grund kein Not-Aus (400)", c_ohne == 400, str(c_ohne))
    check("N3 Vor dem Auslösen gilt kein Not-Aus", g.not_aus_status()["aktiv"] is False, str(g.not_aus_status()))

    c_an, d_an = g.loese_not_aus(REVIEWER, "Verdacht auf fehlerhafte Agentenläufe", jetzt_ts=T0 + 5)
    st = g.not_aus_status()
    check("N4 Reviewer löst mit Grund aus (200), Status nennt Grund und Zeit",
          c_an == 200 and st["aktiv"] is True and st["grund"] == "Verdacht auf fehlerhafte Agentenläufe" and st["seit"] == T0 + 5,
          f"{c_an} {d_an} {st}")

    c_aus, d_aus = ausfuehren(g, d_frei, T0 + 6)
    check("N5 Ausführung eines vorher freigegebenen Tickets wird abgewiesen (423 not_aus_aktiv)",
          c_frei == 200 and c_aus == 423 and d_aus.get("error") == "not_aus_aktiv", f"{c_frei} {c_aus} {d_aus}")
    c_f2, d_f2 = freigeben(g, p2["proposal_id"], T0 + 7)
    check("N6 Freigabe wird abgewiesen (423 not_aus_aktiv), kein Ticket",
          c_f2 == 423 and d_f2.get("error") == "not_aus_aktiv" and "ticket" not in d_f2, f"{c_f2} {d_f2}")
    c_neu, d_neu = vorschlag(g, 4, T0 + 8)
    check("N7 Neuer Vorschlag kommt weiter an und wartet (202)", c_neu == 202, f"{c_neu} {d_neu}")
    with sqlite3.connect(g.db_pfad) as conn:
        s3 = conn.execute("SELECT status FROM proposals WHERE proposal_id = ?", (p3["proposal_id"],)).fetchone()[0]
        s2 = conn.execute("SELECT status FROM proposals WHERE proposal_id = ?", (p2["proposal_id"],)).fetchone()[0]
    check("N8 Unklarer Ausgang bleibt unberührt, abgewiesene Freigabe bleibt offen", s3 == "OUTCOME_UNKNOWN" and s2 == "PENDING_APPROVAL",
          f"{s3} {s2}")

    g2 = neues_gate(ordner)
    check("N9 Not-Aus übersteht einen Neustart (neues Gate auf derselben Datenbank)", g2.not_aus_status()["aktiv"] is True,
          str(g2.not_aus_status()))
    c_ag2, _ = g2.hebe_not_aus_auf(AGENT, "Agent will weiter", jetzt_ts=T0 + 9)
    c_ex2, _ = g2.hebe_not_aus_auf(EXECUTOR, "Worker will weiter", jetzt_ts=T0 + 9)
    check("N10 Agent und Worker heben den Not-Aus nicht auf (403), er gilt weiter",
          c_ag2 == 403 and c_ex2 == 403 and g2.not_aus_status()["aktiv"] is True, f"{c_ag2} {c_ex2}")
    c_auf0, _ = g2.hebe_not_aus_auf(REVIEWER, "", jetzt_ts=T0 + 9)
    check("N11 Aufheben ohne Grund wird abgewiesen (400)", c_auf0 == 400, str(c_auf0))
    c_auf, _ = g2.hebe_not_aus_auf(REVIEWER, "Ursache geklärt, Läufe geprüft", jetzt_ts=T0 + 10)
    check("N12 Reviewer hebt mit Grund auf (200)", c_auf == 200 and g2.not_aus_status()["aktiv"] is False, str(c_auf))

    # Fremdprüfer 21.12.: ein Ticket von vor dem Not-Aus gilt auch nach dem Aufheben nicht mehr, eine neue Freigabe schon
    c_aus2, d_aus2 = ausfuehren(g2, d_frei, T0 + 11)
    c_neu2, d_neu2 = freigeben(g2, p2["proposal_id"], T0 + 12)
    c_aus3, d_aus3 = ausfuehren(g2, d_neu2, T0 + 13) if c_neu2 == 200 else (c_neu2, d_neu2)
    # Der Weg aus der Antwort: dieselbe Karte lässt sich nicht noch einmal freigeben, ein neuer Vorschlag mit neuem Schlüssel läuft
    c_alt, _ = freigeben(g2, d_frei["ticket"]["proposal_id"], T0 + 14)
    _, p_neu = vorschlag(g2, 5, T0 + 14, "winter-spa-tirol")  # die erste Kampagne hat gerade ihre 12-Stunden-Pause
    c_weg, _ = ausfuehren(g2, freigeben(g2, p_neu["proposal_id"], T0 + 15)[1], T0 + 16)
    check("N13 Altes Ticket abgewiesen (409 ticket_vor_not_aus), neue Freigabe läuft (200), die Antwort nennt den Weg, der geht",
          c_aus2 == 409 and d_aus2.get("error") == "ticket_vor_not_aus" and c_aus3 == 200 and (c_alt, c_weg) == (409, 200)
          and "neu vorschlagen, mit neuem idempotency_key" in d_aus2["grund"], f"{c_aus2} {d_aus2} {c_aus3} {d_aus3} {c_alt} {c_weg}")

    ereignisse = [e.get("event") for e in g2.lese_audit_log()]
    check("N14 Auslösen, Aufheben und Abweisungen stehen im Audit-Log",
          {"not_aus.ausgeloest", "not_aus.aufgehoben", "execute.not_aus_aktiv", "decision.not_aus_aktiv",
           "not_aus.forbidden_role"} <= set(ereignisse), str(sorted(set(ereignisse))))
    kette = g2.pruefe_audit_kette()
    check("N15 HMAC-Kette bleibt gültig", kette.get("gueltig") is True, str(kette))


def teste_jede_entscheidung() -> None:
    """30.12.: Der Not-Aus hält jede Entscheidung an, nur Ablehnen nicht. Eine Art, die das Gate noch nicht kennt, steht mit in der Liste:
    So ist auch eine künftige angehalten, bis jemand sie ausdrücklich ausnimmt."""
    from gate_core import GRUND_URTEILE, RUECKBLICK_NACH_SEK
    from test_probelauf import allein, bewaehre, ja_auf_stufe_3, ziehe_an

    def offene_karte(g: FreigabeGate) -> tuple[str, str, int]:
        pid = vorschlag(g, 1, T0)[1]["proposal_id"]
        return pid, g.anzeige_hash(pid), T0 + 10

    def stichprobe(g: FreigabeGate) -> tuple[str, str, int]:
        bewaehre(g, T0)
        ziehe_an(g, 1)
        allein(g, 1, T0 + 300)
        s = g.liste_stichproben()[0]
        return s["proposal_id"], s["display_hash"], T0 + 310

    def alter_grund(g: FreigabeGate) -> tuple[str, str, int]:
        ja_auf_stufe_3(g, "a", T0)
        r = g.liste_rueckblick(jetzt_ts=T0 + RUECKBLICK_NACH_SEK)[0]
        return r["proposal_id"], r["display_hash"], T0 + RUECKBLICK_NACH_SEK

    def stand(g: FreigabeGate) -> list[tuple]:
        with sqlite3.connect(g.db_pfad) as conn:
            return [tuple(z) for t in ("proposals", "approvals", "dispatches", "target_state") for z in conn.execute(f"SELECT * FROM {t}")]

    faelle = [("approve", offene_karte, {"notiz": "geprüft"}), ("edit", offene_karte, {"notiz": "weniger reicht", "edited_args": {"daily_budget_eur": 81}}),
              ("stimmt", stichprobe, {}), *((art, alter_grund, {}) for art in GRUND_URTEILE), ("neue_art", offene_karte, {}), ("", offene_karte, {})]
    im_not_aus, danach, veraendert = {}, {}, []
    for art, aufbau, mehr in faelle:
        g = neues_gate()
        pid, gezeigt, jetzt = aufbau(g)
        daten = {"decision": art, "display_hash": gezeigt, **mehr}
        g.loese_not_aus(REVIEWER, "Verdacht auf fehlerhafte Läufe", jetzt_ts=jetzt)
        vorher = stand(g)
        c, d = g.entscheide_proposal(REVIEWER, pid, daten, jetzt_ts=jetzt)
        im_not_aus[art] = (c, d.get("error"))
        if stand(g) != vorher or "ticket" in d:
            veraendert.append(art)
        g.hebe_not_aus_auf(REVIEWER, "Ursache geklärt, Läufe geprüft", jetzt_ts=jetzt)
        danach[art] = g.entscheide_proposal(REVIEWER, pid, daten, jetzt_ts=jetzt)[0]
    check("N16 Im Not-Aus wird jede Entscheidungsart abgewiesen (423), auch eine unbekannte, und nichts ändert sich",
          set(im_not_aus.values()) == {(423, "not_aus_aktiv")} and not veraendert, f"{im_not_aus} verändert: {veraendert}")
    check("N17 Gegenprobe: nach dem Aufheben geht jede bekannte Art mit derselben Anfrage durch",
          danach == {**{art: 200 for art, _, _ in faelle}, "neue_art": 400, "": 400}, str(danach))
    g = neues_gate()
    pid, _, jetzt = offene_karte(g)
    g.loese_not_aus(REVIEWER, "Verdacht auf fehlerhafte Läufe", jetzt_ts=jetzt)
    c, _ = g.entscheide_proposal(REVIEWER, pid, {"decision": "reject", "notiz": "Kunde will das nicht"}, jetzt_ts=jetzt)
    check("N18 Ablehnen geht auch im Not-Aus (200)", c == 200, str(c))


def http_json(port: int, methode: str, pfad: str, token: str | None, body: dict | None = None) -> tuple[int, dict]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    kopf = {"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"}
    if token:
        kopf["X-Api-Token"] = token
    roh = json.dumps(body).encode("utf-8") if body is not None else None
    conn.request(methode, pfad, body=roh, headers=kopf)
    antwort = conn.getresponse()
    code, text = antwort.status, antwort.read().decode("utf-8")
    conn.close()
    try:
        return code, json.loads(text)
    except ValueError:
        return code, {}


def teste_http() -> None:
    import gate_server

    g = neues_gate()
    server = gate_server.erstelle_server(g, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    try:
        c_ag, _ = http_json(port, "POST", "/v1/not-aus", AGENT, {"aktion": "ausloesen", "grund": "Agent will anhalten"})
        c_an, d_an = http_json(port, "POST", "/v1/not-aus", REVIEWER, {"aktion": "ausloesen", "grund": "Test über HTTP"})
        c_st, d_st = http_json(port, "GET", "/v1/not-aus", REVIEWER)
        c_auf_ag, _ = http_json(port, "POST", "/v1/not-aus", AGENT, {"aktion": "aufheben", "grund": "Agent will weiter"})
        c_auf, _ = http_json(port, "POST", "/v1/not-aus", REVIEWER, {"aktion": "aufheben", "grund": "Test beendet"})
        check("H1 HTTP: Agent 403, Reviewer löst aus (200), Status aktiv, Agent hebt nicht auf (403), Reviewer hebt auf (200)",
              (c_ag, c_an, c_st, d_st.get("aktiv"), c_auf_ag, c_auf) == (403, 200, 200, True, 403, 200),
              f"{c_ag} {c_an} {d_an} {c_st} {d_st} {c_auf_ag} {c_auf}")
    finally:
        server.shutdown()
        server.server_close()


def main() -> int:
    print("Not-Aus")
    teste_gate()
    if hasattr(FreigabeGate, "loese_not_aus"):
        teste_jede_entscheidung()
        teste_http()
    bestanden = sum(1 for _, ok in ergebnisse if ok)
    print(f"\nErgebnis (Not-Aus): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) else 1


if __name__ == "__main__":
    sys.exit(main())
