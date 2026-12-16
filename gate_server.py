"""Duenner lokaler HTTP-Server rund um FreigabeGate (100 % Python-Standardbibliothek).

Start lokal ohne pip install:
    python gate_server.py

Endpunkte:
    GET  /health
    GET  /v1/audit                              (nur REVIEWER_TOKEN)
    GET  /v1/proposals                          (nur REVIEWER_TOKEN: offene Vorschlaege, V5)
    GET  /v1/proposals/<proposal_id>/status     (AGENT_TOKEN oder REVIEWER_TOKEN, nie ein Ticket, V5)
    POST /v1/proposals
    POST /v1/proposals/<proposal_id>/decide
    POST /v1/execute

Die V5-Lese-Routen oeffnen SQLite nur im Lesemodus (mode=ro) und aendern weder
Pruef- noch Schreiblogik des FreigabeGate (gate_core.py bleibt unveraendert).
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlsplit

from gate_core import DEMO_AGENT_TOKEN, DEMO_HMAC_SECRET, DEMO_REVIEWER_TOKEN, FreigabeGate

DECIDE_PATTERN = re.compile(r"^/v1/proposals/([a-zA-Z0-9_-]+)/decide$")
STATUS_PATTERN = re.compile(r"^/v1/proposals/([a-zA-Z0-9_-]{1,64})/status$")


MAX_BODY_BYTES = 65_536
MAX_OFFENE_PROPOSALS = 50


# ---------------------------------------------------------------------------
# V5: reine Lese-Hilfen (SQLite im Lesemodus, keine Pruef- oder Schreiblogik)
# ---------------------------------------------------------------------------

@contextmanager
def _lese_verbindung(gate: FreigabeGate) -> Iterator[sqlite3.Connection]:
    """Oeffnet die Gate-DB strikt read-only, damit die Lese-Routen nichts veraendern koennen."""
    uri = gate.db_pfad.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def _anzeige_status(gespeichert: str, proposal_expires_at: int, jetzt: int) -> str:
    """Offene Vorschlaege nach Fristablauf werden als EXPIRED gemeldet (nur Anzeige, kein Schreiben)."""
    if gespeichert == "PENDING_APPROVAL" and jetzt > int(proposal_expires_at):
        return "EXPIRED"
    return gespeichert


def liste_offene_proposals(gate: FreigabeGate, *, jetzt_ts: float | None = None) -> list[dict[str, Any]]:
    """Offene, noch nicht abgelaufene Vorschlaege fuer den Reviewer (ohne Tickets, die gibt es hier noch nicht)."""
    jetzt = int(time.time() if jetzt_ts is None else jetzt_ts)
    with _lese_verbindung(gate) as conn:
        rows = conn.execute(
            """
            SELECT proposal_id, vorschlag_id, mandant_id, agent_id, tool_name, args_json, risiko_json,
                   stufe, validate_only_json, created_at, proposal_expires_at
            FROM proposals
            WHERE status = 'PENDING_APPROVAL' AND proposal_expires_at >= ?
            ORDER BY created_at ASC, proposal_id ASC
            LIMIT ?
            """,
            (jetzt, MAX_OFFENE_PROPOSALS),
        ).fetchall()
    return [
        {
            "proposal_id": r["proposal_id"],
            "vorschlag_id": r["vorschlag_id"],
            "status": "PENDING_APPROVAL",
            "mandant_id": r["mandant_id"],
            "agent_id": r["agent_id"],
            "tool_name": r["tool_name"],
            "args": json.loads(r["args_json"]),
            "stufe": int(r["stufe"]),
            "risiko": json.loads(r["risiko_json"]),
            "validate_only": json.loads(r["validate_only_json"]),
            "created_at": int(r["created_at"]),
            "proposal_expires_at": int(r["proposal_expires_at"]),
        }
        for r in rows
    ]


def lese_proposal_status(
    gate: FreigabeGate, proposal_id: str, *, jetzt_ts: float | None = None
) -> dict[str, Any] | None:
    """Status eines Vorschlags fuer Agent und Reviewer.

    Gibt bewusst NIE das Ticket, die Reviewer-Notiz oder die Reviewer-ID heraus,
    nur Status, Ziel und den freigegebenen bzw. vorgeschlagenen Zielwert.
    """
    jetzt = int(time.time() if jetzt_ts is None else jetzt_ts)
    with _lese_verbindung(gate) as conn:
        prop = conn.execute(
            """
            SELECT proposal_id, mandant_id, tool_name, args_json, stufe, status, created_at, proposal_expires_at
            FROM proposals WHERE proposal_id = ?
            """,
            (proposal_id,),
        ).fetchone()
        if not prop:
            return None
        approval = conn.execute(
            "SELECT final_args_json FROM approvals WHERE proposal_id = ?",
            (proposal_id,),
        ).fetchone()

    vorgeschlagen = json.loads(prop["args_json"])
    status = _anzeige_status(str(prop["status"]), int(prop["proposal_expires_at"]), jetzt)
    final_args = json.loads(approval["final_args_json"]) if approval and status in ("APPROVED", "EXECUTED") else None
    zielwert_quelle = final_args if final_args is not None else vorgeschlagen
    ergebnis: dict[str, Any] = {
        "proposal_id": prop["proposal_id"],
        "status": status,
        "mandant_id": prop["mandant_id"],
        "tool_name": prop["tool_name"],
        "stufe": int(prop["stufe"]),
        "vorgeschlagene_args": vorgeschlagen,
        "freigegebene_args": final_args,
        "ausgefuehrt": status == "EXECUTED",
        "created_at": int(prop["created_at"]),
        "proposal_expires_at": int(prop["proposal_expires_at"]),
    }
    if prop["tool_name"] == "google_ads.set_budget":
        ergebnis["campaign_id"] = zielwert_quelle.get("campaign_id")
        ergebnis["zielwert_daily_budget_eur"] = zielwert_quelle.get("daily_budget_eur")
    return ergebnis


def erstelle_server(gate: FreigabeGate, host: str = "127.0.0.1", port: int = 8787) -> ThreadingHTTPServer:
    """Erstellt einen ThreadingHTTPServer, der direkt mit dem uebergebenen FreigabeGate spricht."""

    class GateHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Ruhige Ausgabe bei automatisierten Durchlaeufen
            if os.environ.get("GATE_VERBOSE") == "1":
                super().log_message(format, *args)

        def _sende_json(self, status_code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _lese_json_body(self) -> tuple[dict[str, Any] | None, str | None]:
            try:
                laenge = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return None, "Ungueltiger Content-Length-Header."
            if laenge < 0 or laenge > MAX_BODY_BYTES:
                return None, "Request-Body ueberschreitet die zulaessige Groesse."
            if laenge == 0:
                return {}, None
            raw = self.rfile.read(laenge)
            try:
                daten = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return None, "Ungueltiges JSON im Request-Body."
            if not isinstance(daten, dict):
                return None, "Request-Body muss ein JSON-Objekt sein."
            return daten, None

        def _rolle_oder_abweisen(self, *, event_prefix: str, pfad: str, erlaubte_rollen: tuple[str, ...], grund: str) -> tuple[str, str] | None:
            """V5: 401 ohne/mit ungueltigem Token, 403 bei falscher Rolle; beides landet im Audit-Log."""
            akteur = gate.identifiziere_akteur(self.headers.get("X-Api-Token"))
            if akteur and akteur[0] in erlaubte_rollen:
                return akteur
            code = 403 if akteur else 401
            gate._log_audit(
                event=f"{event_prefix}.{'forbidden_role' if akteur else 'unauthorized'}",
                status_code=code,
                akteur_rolle=akteur[0] if akteur else "unbekannt",
                akteur_id=akteur[1] if akteur else "unbekannt",
                details={"pfad": pfad, "grund": grund},
            )
            self._sende_json(code, {"error": "forbidden" if akteur else "unauthorized", "grund": grund})
            return None

        def do_GET(self) -> None:  # noqa: N802
            pfad = urlsplit(self.path).path
            if pfad == "/v1/proposals":
                if not self._rolle_oder_abweisen(
                    event_prefix="proposals.list",
                    pfad=pfad,
                    erlaubte_rollen=("reviewer",),
                    grund="Liste offener Vorschlaege erfordert ein gueltiges Reviewer-Token.",
                ):
                    return
                offene = liste_offene_proposals(gate)
                self._sende_json(200, {"proposals": offene, "anzahl": len(offene)})
                return
            status_match = STATUS_PATTERN.match(pfad)
            if status_match:
                if not self._rolle_oder_abweisen(
                    event_prefix="proposals.status",
                    pfad=pfad,
                    erlaubte_rollen=("agent", "reviewer"),
                    grund="Status-Abfrage erfordert ein gueltiges Agent- oder Reviewer-Token.",
                ):
                    return
                proposal_id = status_match.group(1)
                status = lese_proposal_status(gate, proposal_id)
                if status is None:
                    self._sende_json(404, {"error": "not_found", "grund": f"Proposal '{proposal_id}' nicht gefunden."})
                    return
                self._sende_json(200, status)
                return
            if self.path == "/health":
                self._sende_json(200, {"status": "ok", "service": "freigabe-cockpit-gate-v3"})
                return
            if self.path == "/v1/audit":
                token = self.headers.get("X-Api-Token")
                akteur = gate.identifiziere_akteur(token)
                if not akteur or akteur[0] != "reviewer":
                    gate._log_audit(
                        event="audit.unauthorized",
                        status_code=401,
                        akteur_rolle=akteur[0] if akteur else "unbekannt",
                        akteur_id=akteur[1] if akteur else "unbekannt",
                        details={"pfad": "/v1/audit", "grund": "Audit-Log erfordert ein gueltiges Reviewer-Token."},
                    )
                    self._sende_json(401, {"error": "unauthorized", "grund": "Audit-Log erfordert ein gueltiges Reviewer-Token."})
                    return
                self._sende_json(200, {"eintraege": gate.lese_audit_log(), "kette": gate.pruefe_audit_kette()})
                return
            self._sende_json(404, {"error": "not_found"})

        def do_POST(self) -> None:  # noqa: N802
            token = self.headers.get("X-Api-Token")
            daten, fehler = self._lese_json_body()
            if fehler or daten is None:
                akteur = gate.identifiziere_akteur(token)
                gate._log_audit(
                    event="http.invalid_json",
                    status_code=400,
                    akteur_rolle=akteur[0] if akteur else "unbekannt",
                    akteur_id=akteur[1] if akteur else "unbekannt",
                    details={"pfad": self.path, "grund": fehler or "Ungueltiger Request-Body."},
                )
                self._sende_json(400, {"error": "invalid_json", "grund": fehler})
                return

            if self.path == "/v1/proposals":
                code, res = gate.erstelle_proposal(token, daten)
                self._sende_json(code, res)
                return

            match = DECIDE_PATTERN.match(self.path)
            if match:
                proposal_id = match.group(1)
                code, res = gate.entscheide_proposal(token, proposal_id, daten)
                self._sende_json(code, res)
                return

            if self.path == "/v1/execute":
                code, res = gate.fuehre_aus(token, daten)
                self._sende_json(code, res)
                return

            self._sende_json(404, {"error": "not_found"})

    class GateHTTPServer(ThreadingHTTPServer):
        request_queue_size = 128
        allow_reuse_address = True

    return GateHTTPServer((host, port), GateHandler)


def main() -> None:
    basis = Path(__file__).resolve().parent / "data"
    gate = FreigabeGate(
        db_pfad=basis / "gate_demo.sqlite",
        audit_pfad=basis / "audit.jsonl",
        agent_token=os.environ.get("GATE_AGENT_TOKEN", DEMO_AGENT_TOKEN),
        reviewer_token=os.environ.get("GATE_REVIEWER_TOKEN", DEMO_REVIEWER_TOKEN),
        hmac_secret=os.environ.get("GATE_HMAC_SECRET", DEMO_HMAC_SECRET),
    )
    port = int(os.environ.get("GATE_PORT", "8787"))
    server = erstelle_server(gate, host="127.0.0.1", port=port)
    print(f"Freigabe-Gate V4 laeuft lokal auf http://127.0.0.1:{port} (Beenden mit Strg+C)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nGate sauber beendet.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
