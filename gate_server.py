"""Duenner lokaler HTTP-Server rund um FreigabeGate (100 % Python-Standardbibliothek).

Start lokal ohne pip install:
    python gate_server.py

Endpunkte:
    GET  /health
    GET  /v1/audit
    POST /v1/proposals
    POST /v1/proposals/<proposal_id>/decide
    POST /v1/execute
"""

from __future__ import annotations

import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from gate_core import DEMO_AGENT_TOKEN, DEMO_HMAC_SECRET, DEMO_REVIEWER_TOKEN, FreigabeGate

DECIDE_PATTERN = re.compile(r"^/v1/proposals/([a-zA-Z0-9_-]+)/decide$")


MAX_BODY_BYTES = 65_536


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

        def do_GET(self) -> None:  # noqa: N802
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
