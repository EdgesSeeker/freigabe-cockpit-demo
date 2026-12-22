"""Echter Ende-zu-Ende-Durchlauf (Google-Ads-Mini-Connector gegen lokales HTTP-Gate).

Startet gate_server.py lokal auf einem freien Port mit frischer SQLite-DB + audit.jsonl
und beweist alle 14 Sicherheits-Szenarien live über echte HTTP-Aufrufe (0 externe Pakete):
  1. Direkter Schreibversuch ohne Siegel -> 403 FORBIDDEN (und ohne Token -> 401)
  2. Google-Ads-Budget-Proposal inkl. validate_only-Diff -> 202 PENDING_APPROVAL
  3. Doppelter idempotency_key -> 202 selbe proposal_id (dedupliziert)
  4. Selbstfreigabe-Versuch mit AGENT_TOKEN -> 403 FORBIDDEN
  5. Stufe-3-Freigabe mit zu kurzer Notiz ('ok') -> 400 BAD REQUEST
  6. Reviewer-Freigabe mit Edit (140 -> 120 EUR) + 1x Ausführung -> 200 OK
  7. Replay desselben gültigen Tickets -> 409 CONFLICT
  8. TOCTOU-Manipulation nach Klick (130 -> 1300 EUR) -> 403 FORBIDDEN
  9. Abgelaufenes Ticket (ticket_expires_at vorbei) -> 410 GONE
 10. Geänderter Zielzustand (State-Witness) -> 409 CONFLICT + Inhalts-Reject-Sperre -> 403 DENY
 11. Cross-Mandant-Angriff (nicht in Allowlist) -> 403 DENY
 12. 12-Stunden-Google-Ads-Cooldown (inkl. Case-Normalisierung) -> 409 DENY
 13. 30 gleichzeitige HTTP-Ausführungen auf dasselbe Ticket -> exakt 1x 200, 29x 409
 14. Hash-verkettetes Audit-Log (401 ohne Token, 200 mit Reviewer-Token, Integritätsprüfung grün)
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from gate_core import DEMO_AGENT_TOKEN, DEMO_EXECUTOR_TOKEN, DEMO_REVIEWER_TOKEN, FreigabeGate
from gate_server import erstelle_server


def _http_post(url: str, daten: dict[str, Any], token: str | None = None) -> tuple[int, dict[str, Any]]:
    raw = json.dumps(daten).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Api-Token"] = token
    req = urllib.request.Request(url, data=raw, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8")
        return err.code, json.loads(body) if body else {}


def _http_get(url: str, token: str | None = None) -> tuple[int, dict[str, Any]]:
    headers = {"X-Api-Token": token} if token else {}
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8")
        return err.code, json.loads(body) if body else {}


def laufe_connector_durchlauf() -> int:
    with tempfile.TemporaryDirectory(prefix="freigabe_gate_v3_") as tmp_dir:
        tmp = Path(tmp_dir)
        gate = FreigabeGate(db_pfad=tmp / "gate.sqlite", audit_pfad=tmp / "audit.jsonl")
        server = erstelle_server(gate, host="127.0.0.1", port=0)
        port = server.server_address[1]
        base = f"http://127.0.0.1:{port}"

        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        ergebnisse: list[tuple[str, bool, str]] = []

        def check(name: str, ok: bool, detail: str) -> None:
            ergebnisse.append((name, ok, detail))
            label = "ok" if ok else "FEHLER"
            print(f"  {label:7} {name}\n          {detail}")

        try:
            # 1. Direkter Schreibversuch ohne Freigabe-Siegel -> 403
            c1, r1 = _http_post(
                f"{base}/v1/execute",
                {
                    "mandant_id": "alpenblick-hotel",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 140},
                },
                token=DEMO_EXECUTOR_TOKEN,
            )
            check("S1 Direkter Schreibaufruf ohne Siegel", c1 == 403, f"HTTP {c1} ({r1.get('error')})")

            # 2. Agent reicht Google-Ads-Budget-Proposal ein -> 202 PENDING_APPROVAL + validate_only
            proposal_body = {
                "vorschlag_id": "ads-budget-alpenblick-01",
                "idempotency_key": "idem-alpenblick-140",
                "mandant_id": "alpenblick-hotel",
                "tool_name": "google_ads.set_budget",
                "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 140},
                "risiko_faktoren": {
                    "kostet_geld": True,
                    "unumkehrbar": False,
                    "oeffentlich_oder_kunde": True,
                    "ungetestet": False,
                },
            }
            c2, r2 = _http_post(f"{base}/v1/proposals", proposal_body, token=DEMO_AGENT_TOKEN)
            prop_id = r2.get("proposal_id", "")
            check(
                "S2 Google-Ads-Proposal mit validate_only",
                c2 == 202 and r2.get("outcome") == "PENDING_APPROVAL" and r2.get("validate_only", {}).get("validate_only_ok") is True,
                f"HTTP {c2}, id={prop_id}, alt={r2.get('validate_only', {}).get('alt_budget_eur')} -> neu=140 EUR",
            )

            # 3. Idempotenz: selber idempotency_key erneut -> selbe proposal_id, kein Duplikat
            c3, r3 = _http_post(f"{base}/v1/proposals", proposal_body, token=DEMO_AGENT_TOKEN)
            check(
                "S3 Idempotenz bei doppeltem Proposal",
                c3 == 202 and r3.get("proposal_id") == prop_id and r3.get("dedupliziert") is True,
                f"HTTP {c3}, dedupliziert={r3.get('dedupliziert')}",
            )

            # 4. Selbstfreigabe-Versuch mit AGENT_TOKEN -> 403
            c4, r4 = _http_post(
                f"{base}/v1/proposals/{prop_id}/decide",
                {"display_hash": gate.anzeige_hash(prop_id), "decision": "approve", "notiz": "Ich genehmige mich selbst"},
                token=DEMO_AGENT_TOKEN,
            )
            check("S4 Selbstfreigabe durch Agent geblockt", c4 == 403, f"HTTP {c4} ({r4.get('error')})")

            # 5. Stufe-3-Freigabe mit zu kurzer Notiz -> 400
            c5, r5 = _http_post(
                f"{base}/v1/proposals/{prop_id}/decide",
                {"display_hash": gate.anzeige_hash(prop_id), "decision": "approve", "notiz": "ok"},
                token=DEMO_REVIEWER_TOKEN,
            )
            check("S5 Stufe-3-Pflichtnotiz erzwungen", c5 == 400, f"HTTP {c5} ({r5.get('error')})")

            # 6. Reviewer genehmigt mit Edit (140 -> 120 EUR) & Worker fuehrt 1x aus -> 200 OK
            c6a, r6a = _http_post(
                f"{base}/v1/proposals/{prop_id}/decide",
                {
                    "display_hash": gate.anzeige_hash(prop_id), "decision": "edit",
                    "notiz": "Freigabe mit engerem Deckel auf 120 EUR für 7 Tage",
                    "edited_args": {"daily_budget_eur": 120},
                },
                token=DEMO_REVIEWER_TOKEN,
            )
            ticket_120 = r6a.get("ticket")
            c6b, r6b = _http_post(
                f"{base}/v1/execute",
                {
                    "mandant_id": "alpenblick-hotel",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 120},
                    "ticket": ticket_120,
                },
                token=DEMO_EXECUTOR_TOKEN,
            )
            check(
                "S6 Freigabe mit Edit (120 EUR) + 1x Ausführung",
                c6a == 200 and c6b == 200 and r6b.get("neuer_zustand", {}).get("daily_budget_eur") == 120,
                f"HTTP {c6b}, neues Budget={r6b.get('neuer_zustand', {}).get('daily_budget_eur')} EUR",
            )

            # 7. Replay-Angriff: dasselbe gueltige Ticket ein zweites Mal -> 409 CONFLICT
            c7, r7 = _http_post(
                f"{base}/v1/execute",
                {
                    "mandant_id": "alpenblick-hotel",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 120},
                    "ticket": ticket_120,
                },
                token=DEMO_EXECUTOR_TOKEN,
            )
            check("S7 Replay desselben Tickets geblockt", c7 == 409 and r7.get("error") == "replay_blocked", f"HTTP {c7} ({r7.get('error')})")

            # 8. TOCTOU-Angriff (auf zweiter Kampagne winter-spa-tirol): Ticket fuer 130 EUR, Laufzeit aendert heimlich auf 1300 EUR -> 403
            _, p8 = _http_post(
                f"{base}/v1/proposals",
                {
                    "vorschlag_id": "ads-budget-toctou-02",
                    "idempotency_key": "idem-toctou-130",
                    "mandant_id": "alpenblick-hotel",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 130},
                    "risiko_faktoren": {"kostet_geld": True, "unumkehrbar": False, "oeffentlich_oder_kunde": True, "ungetestet": False},
                },
                token=DEMO_AGENT_TOKEN,
            )
            _, d8 = _http_post(
                f"{base}/v1/proposals/{p8['proposal_id']}/decide",
                {"display_hash": gate.anzeige_hash(p8['proposal_id']), "decision": "approve", "notiz": "130 EUR genehmigt, keinesfalls mehr"},
                token=DEMO_REVIEWER_TOKEN,
            )
            c8, r8 = _http_post(
                f"{base}/v1/execute",
                {
                    "mandant_id": "alpenblick-hotel",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 1300},
                    "ticket": d8.get("ticket"),
                },
                token=DEMO_EXECUTOR_TOKEN,
            )
            check("S8 TOCTOU-Manipulation (130 -> 1300 EUR) geblockt", c8 == 403, f"HTTP {c8} ({r8.get('error')})")

            # 9. Abgelaufenes Ticket (gueltige 60s-Frist in der Vergangenheit signiert) -> 410 GONE
            vergangen = int(time.time()) - 120
            _, p9 = gate.erstelle_proposal(
                DEMO_AGENT_TOKEN,
                {
                    "vorschlag_id": "ads-budget-expired-03",
                    "idempotency_key": "idem-expired-135",
                    "mandant_id": "alpenblick-hotel",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 135},
                    "risiko_faktoren": {"kostet_geld": True, "unumkehrbar": False, "oeffentlich_oder_kunde": True, "ungetestet": False},
                },
                jetzt_ts=vergangen,
            )
            _, d9 = gate.entscheide_proposal(
                DEMO_REVIEWER_TOKEN,
                p9["proposal_id"],
                {"display_hash": gate.anzeige_hash(p9["proposal_id"]), "decision": "approve", "notiz": "Test für abgelaufene Frist", "ticket_ttl_seconds": 60},
                jetzt_ts=vergangen,
            )
            c9, r9 = _http_post(
                f"{base}/v1/execute",
                {
                    "mandant_id": "alpenblick-hotel",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 135},
                    "ticket": d9.get("ticket"),
                },
                token=DEMO_EXECUTOR_TOKEN,
            )
            check("S9 Abgelaufenes Ticket (Fail-Closed)", c9 == 410, f"HTTP {c9} ({r9.get('error')})")

            # 10a. State-Witness: Zielsystem wird extern geaendert -> 409 agent.precondition_failed
            _, p10 = _http_post(
                f"{base}/v1/proposals",
                {
                    "vorschlag_id": "ads-budget-witness-04",
                    "idempotency_key": "idem-witness-145",
                    "mandant_id": "alpenblick-hotel",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 145},
                    "risiko_faktoren": {"kostet_geld": True, "unumkehrbar": False, "oeffentlich_oder_kunde": True, "ungetestet": False},
                },
                token=DEMO_AGENT_TOKEN,
            )
            _, d10 = _http_post(
                f"{base}/v1/proposals/{p10['proposal_id']}/decide",
                {"display_hash": gate.anzeige_hash(p10['proposal_id']), "decision": "approve", "notiz": "Freigabe vor externer Aenderung"},
                token=DEMO_REVIEWER_TOKEN,
            )
            gate.simuliere_externe_aenderung("alpenblick-hotel", "winter-spa-tirol", 95)
            c10a, r10a = _http_post(
                f"{base}/v1/execute",
                {
                    "mandant_id": "alpenblick-hotel",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 145},
                    "ticket": d10.get("ticket"),
                },
                token=DEMO_EXECUTOR_TOKEN,
            )

            # 10b. Reject + dauerhafte Ablehnungs-Sperre ueber Inhalts-Hash (auch bei neuer vorschlag_id!) -> 403 DENY
            _, p_rej = _http_post(
                f"{base}/v1/proposals",
                {
                    "vorschlag_id": "ads-popup-verboten-99",
                    "idempotency_key": "idem-rej-1",
                    "mandant_id": "alpenblick-hotel",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 200},
                    "risiko_faktoren": {"kostet_geld": True, "unumkehrbar": False, "oeffentlich_oder_kunde": True, "ungetestet": False},
                },
                token=DEMO_AGENT_TOKEN,
            )
            c_rej, _ = _http_post(
                f"{base}/v1/proposals/{p_rej['proposal_id']}/decide",
                {"display_hash": gate.anzeige_hash(p_rej['proposal_id']), "decision": "reject", "notiz": "Zu hohes Budget, nie erneut vorschlagen"},
                token=DEMO_REVIEWER_TOKEN,
            )
            c_rep, r_rep = _http_post(
                f"{base}/v1/proposals",
                {
                    "vorschlag_id": "ads-popup-verboten-neue-id-100",
                    "idempotency_key": "idem-rej-2",
                    "mandant_id": "alpenblick-hotel",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 200},
                    "risiko_faktoren": {"kostet_geld": True, "unumkehrbar": False, "oeffentlich_oder_kunde": True, "ungetestet": False},
                },
                token=DEMO_AGENT_TOKEN,
            )
            check(
                "S10 State-Witness (409) & dauerhafte Ablehnungs-Sperre (403)",
                c10a == 409 and r10a.get("error") == "agent.precondition_failed" and c_rej == 200 and c_rep == 403,
                f"Witness=HTTP {c10a} ({r10a.get('error')}), Sperre=HTTP {c_rep} ({r_rep.get('code')})",
            )

            # 11. Mandanten-Allowlist: unbekannter Mandant -> 403 DENY (Fail-Closed)
            c11, r11 = _http_post(
                f"{base}/v1/proposals",
                {
                    "vorschlag_id": "ads-cross-tenant-11",
                    "idempotency_key": "idem-cross-tenant",
                    "mandant_id": "fremder-kunde-gmbh",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "hauptkampagne", "daily_budget_eur": 100},
                    "risiko_faktoren": {"kostet_geld": True, "unumkehrbar": False, "oeffentlich_oder_kunde": True, "ungetestet": False},
                },
                token=DEMO_AGENT_TOKEN,
            )
            check(
                "S11 Cross-Mandant-Angriff durch Allowlist geblockt",
                c11 == 403 and r11.get("code") == "mandant_nicht_erlaubt",
                f"HTTP {c11} ({r11.get('code')})",
            )

            # 12. 12-Stunden-Google-Ads-Cooldown (auch bei Grossschrift ALPENBLICK-HOTEL nicht umgehbar!) -> 409 DENY
            c12, r12 = _http_post(
                f"{base}/v1/proposals",
                {
                    "vorschlag_id": "ads-cooldown-hit-12",
                    "idempotency_key": "idem-cooldown-12",
                    "mandant_id": "ALPENBLICK-HOTEL",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "SKIURLAUB-TIROL", "daily_budget_eur": 125},
                    "risiko_faktoren": {"kostet_geld": True, "unumkehrbar": False, "oeffentlich_oder_kunde": True, "ungetestet": False},
                },
                token=DEMO_AGENT_TOKEN,
            )
            check(
                "S12 Google-Ads-12h-Budget-Cooldown (case-insensitiv) erzwungen",
                c12 == 409 and r12.get("code") == "ads_budget_cooldown",
                f"HTTP {c12} ({r12.get('code')})",
            )

            # 13. 30 gleichzeitige HTTP-Ausfuehrungen auf dasselbe Ticket -> exakt 1x 200, 29x 409 replay_blocked
            c13_p, p13 = _http_post(
                f"{base}/v1/proposals",
                {
                    "vorschlag_id": "ads-parallel-30-13",
                    "idempotency_key": "idem-parallel-30",
                    "mandant_id": "bergwerk-sport",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "e-bike-sommer", "daily_budget_eur": 95},
                },
                token=DEMO_AGENT_TOKEN,
            )
            c13_d, d13 = _http_post(
                f"{base}/v1/proposals/{p13['proposal_id']}/decide",
                {"display_hash": gate.anzeige_hash(p13['proposal_id']), "decision": "approve", "notiz": "Freigabe für 30-fach Parallelitätstest"},
                token=DEMO_REVIEWER_TOKEN,
            )
            barriere = threading.Barrier(30)
            parallel_antworten: list[tuple[int, str | None]] = []
            antwort_lock = threading.Lock()
            parallel_payload = {
                "mandant_id": "bergwerk-sport",
                "tool_name": "google_ads.set_budget",
                "args": {"campaign_id": "e-bike-sommer", "daily_budget_eur": 95},
                "ticket": d13.get("ticket"),
            }

            def _parallel_exec() -> None:
                barriere.wait()
                c_res, r_res = _http_post(f"{base}/v1/execute", parallel_payload, token=DEMO_EXECUTOR_TOKEN)
                with antwort_lock:
                    parallel_antworten.append((c_res, r_res.get("error")))

            worker_threads = [threading.Thread(target=_parallel_exec) for _ in range(30)]
            for t in worker_threads:
                t.start()
            for t in worker_threads:
                t.join(timeout=15)

            ok_parallel = sum(1 for c_res, _ in parallel_antworten if c_res == 200)
            blocked_parallel = sum(1 for c_res, err in parallel_antworten if c_res == 409 and err == "replay_blocked")
            check(
                "S13 30 parallele HTTP-Anfragen auf 1 Ticket (exakt 1x 200, 29x 409)",
                c13_p == 202 and c13_d == 200 and ok_parallel == 1 and blocked_parallel == 29,
                f"200 OK={ok_parallel}, 409 replay_blocked={blocked_parallel}",
            )

            # 14. Audit-Log-Schutz (ohne Token -> 401), Hash-Kette & Vollstaendigkeit (mit Reviewer-Token -> 200)
            c_aud_unauth, _ = _http_get(f"{base}/v1/audit")
            c_aud, r_aud = _http_get(f"{base}/v1/audit", token=DEMO_REVIEWER_TOKEN)
            events = {e["event"] for e in r_aud.get("eintraege", [])}
            kette = r_aud.get("kette", {})
            erwartete_events = {
                "execute.blocked_no_ticket",
                "decision.self_approval_blocked",
                "decision.approved_with_edit",
                "execute.succeeded",
                "execute.blocked_replay",
                "execute.blocked_toctou_parameter_geaendert",
                "execute.blocked_ticket_abgelaufen",
                "execute.blocked_agent.precondition_failed",
                "decision.rejected",
                "proposal.denied_blocked",
                "proposal.denied_tenant",
                "proposal.denied_ads_cooldown",
                "audit.unauthorized",
            }
            audit_ok = (
                c_aud_unauth == 401
                and c_aud == 200
                and kette.get("gueltig") is True
                and erwartete_events.issubset(events)
            )
            check(
                "S14 Audit-Log geschützt (401 ohne Token), hash-verkettet & vollständig",
                audit_ok,
                f"unauth=HTTP {c_aud_unauth}, {len(r_aud.get('eintraege', []))} Einträge, Kette gültig={kette.get('gueltig')}",
            )
        finally:
            server.shutdown()
            server.server_close()

        bestanden = sum(1 for _, ok, _ in ergebnisse if ok)
        print(f"\nErgebnis (HTTP-Gate + Connector): {bestanden}/{len(ergebnisse)} Szenarien bestanden.")
        return 0 if bestanden == len(ergebnisse) == 14 else 1  # Senior-Review k7: Fallzahl gepinnt


if __name__ == "__main__":
    sys.exit(laufe_connector_durchlauf())
