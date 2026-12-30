"""Dünner stdio-MCP-Server vor dem Freigabe-Gate (100 % Python-Standardbibliothek).

Ein echter KI-Agent (z. B. Claude Code) spricht per MCP über stdin/stdout mit diesem Prozess.
Der Proxy reicht nur zwei Werkzeuge an gate_server.py weiter:

    propose_action          -> POST /v1/proposals                    (mit AGENT_TOKEN)
    check_proposal_status   -> GET  /v1/proposals/<id>/status        (mit AGENT_TOKEN)

Bewusst NICHT dabei: decide, execute, Liste offener Vorschläge. Der Proxy kennt nur das
AGENT_TOKEN. Jede Sicherheitsentscheidung fällt serverseitig im FreigabeGate; MCP-Hinweise
wie Tool-Annotationen gelten hier ausdrücklich nicht als Schutz.

Regeln für stdio-MCP:
- Auf stdout steht ausschließlich gültiges JSON-RPC 2.0 (eine Nachricht pro Zeile, UTF-8).
- Alle Logs und Diagnosen gehen auf stderr. sys.stdout wird beim Start auf stderr umgebogen,
  damit selbst ein versehentliches print() den JSON-RPC-Strom nicht zerstört.

Konfiguration über Umgebungsvariablen:
    GATE_URL           (Standard http://127.0.0.1:8787, nur Loopback-Adressen erlaubt)
    GATE_AGENT_TOKEN   (Standard: Demo-Agent-Token aus gate_core.py)
    MCP_PROXY_LOG      (Log-Stufe auf stderr, Standard INFO)

Start (normalerweise durch den MCP-Client):
    python mcp_gate_proxy.py
"""

from __future__ import annotations

import json
import logging
import os
import re
import socket
import sys
import urllib.error
import urllib.request
import uuid
from typing import Any, BinaryIO
from urllib.parse import urlsplit


SERVER_NAME = "freigabe-gate-proxy"
SERVER_VERSION = "0.1.0"
STANDARD_GATE_URL = "http://127.0.0.1:8787"
# Muss dem Demo-Agent-Token in gate_core.py entsprechen (test_mcp_proxy.py prueft das).
DEMO_AGENT_TOKEN = "demo-agent-readonly-token-01"
HTTP_TIMEOUT_SEKUNDEN = 15.0  # über dem Zeitlimit in fliesstext_pruefer.py, sonst bricht der Agent vor dem Gate ab

UNTERSTUETZTE_PROTOKOLLE = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
STANDARD_PROTOKOLL = "2025-06-18"

PROPOSAL_ID_PATTERN = re.compile(r"[a-zA-Z0-9_-]{1,64}")  # nur mit fullmatch: $ ließe ein \n am Ende durch
LOOPBACK_HOSTS = {"127.0.0.1", "localhost"}  # gleich wie die Host-Prüfung im Gate (Senior-Review n7)
ERLAUBTE_PROPOSAL_FELDER = (
    "mandant_id",
    "tool_name",
    "args",
    "vorschlag_id",
    "idempotency_key",
    "risiko_faktoren",
    "proposal_ttl_seconds",
    "behauptungen",
    "begruendung",
)

# JSON-RPC-Fehlercodes
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603

log = logging.getLogger(SERVER_NAME)
# Nie über HTTP_PROXY: das Agent-Token bleibt auf Loopback (Senior-Review W1)
_OHNE_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


TOOLS: list[dict[str, Any]] = [
    {
        "name": "propose_action",
        "title": "Aktion zur menschlichen Freigabe vorschlagen",
        "description": (
            "Reicht eine Schreib-Aktion als Vorschlag beim lokalen Freigabe-Gate ein. "
            "Es wird dabei NICHTS ausgeführt. Das Gate stuft das Risiko serverseitig ein; "
            "Budget-Aenderungen warten immer auf die Freigabe eines Menschen (PENDING_APPROVAL). "
            "Melde dem Nutzer danach die proposal_id und reiche denselben Vorschlag nicht erneut ein. "
            "Beispiel: mandant_id='alpenblick-hotel', tool_name='google_ads.set_budget', "
            "args={'campaign_id': 'skiurlaub-tirol', 'daily_budget_eur': 120}."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "mandant_id": {
                    "type": "string",
                    "description": "Mandant, z. B. 'alpenblick-hotel' oder 'bergwerk-sport'.",
                },
                "tool_name": {
                    "type": "string",
                    "description": "Werkzeug im Zielsystem, z. B. 'google_ads.set_budget'.",
                },
                "args": {
                    "type": "object",
                    "description": "Argumente für das Werkzeug, bei google_ads.set_budget: campaign_id (Text) und daily_budget_eur (ganze Zahl). "
                                   "Namen von Kampagnen, Seiten, Berichten und Empfängern nur aus a-z, A-Z, 0-9 und . _ / @ + -.",
                },
                "vorschlag_id": {
                    "type": "string",
                    "description": "Optional. Eigene fachliche Vorschlags-ID ohne Leerzeichen, groß und klein zählt gleich; sonst vergibt der Proxy eine.",
                },
                "idempotency_key": {
                    "type": "string",
                    "description": "Optional, ohne Leerzeichen. Gleicher Schlüssel = gleicher Vorschlag. Ohne Schlüssel erkennt das Gate selbst, wenn genau dieselbe Karte schon wartet.",
                },
                "risiko_faktoren": {
                    "type": "object",
                    "description": "Optional. Eigene Risiko-Einschätzung; das Gate stuft nur hoch, nie herunter.",
                },
                "proposal_ttl_seconds": {
                    "type": "integer",
                    "minimum": 60,
                    "maximum": 86400,
                    "description": "Optional. Wie lange der Vorschlag auf Freigabe wartet (Standard 3600 Sekunden).",
                },
                "begruendung": {
                    "type": "string",
                    "maxLength": 2000,
                    "description": "Optional. Warum, in eigenen Worten. Steht als Zitat auf der Karte. Widerspricht eine Aussage darin dem Zielsystem, wird der Vorschlag abgewiesen.",
                },
                "behauptungen": {
                    "type": "array",
                    "maxItems": 5,
                    "description": (
                        "Optional. Worauf sich der Vorschlag stützt. Das Gate liest Aussagen mit quelle 'google_ads' selbst nach. "
                        "Stimmt eine nicht, wird der Vorschlag abgewiesen. Andere Quellen stehen als nicht geprüft auf der Karte."
                    ),
                    "items": {
                        "type": "object",
                        "properties": {
                            "aussage": {"type": "string", "enum": ["gibt_es", "gibt_es_nicht", "budget_ist"]},
                            "quelle": {"type": "string", "description": "Wo es steht, z. B. 'google_ads' oder 'cms'."},
                            "kennung": {"type": "string", "description": "Worum es geht, bei google_ads die campaign_id."},
                            "wert": {"type": "integer", "description": "Nur bei budget_ist: das Tagesbudget in EUR."},
                        },
                        "required": ["aussage", "quelle", "kennung"],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["mandant_id", "tool_name", "args"],
            "additionalProperties": False,
        },
    },
    {
        "name": "check_proposal_status",
        "title": "Status eines Vorschlags abfragen",
        "description": (
            "Liest den aktuellen Status eines eingereichten Vorschlags beim Freigabe-Gate "
            "(PENDING_APPROVAL, APPROVED, EXECUTING, EXECUTED, REJECTED oder EXPIRED) samt Zielwert. "
            "AUTO_APPROVED und LOGGED_ONLY heißen: nur vermerkt, nirgends ausgeführt. "
            "OUTCOME_UNKNOWN und ESCALATED_MANUAL heißen: Ausgang offen, nicht noch einmal vorschlagen. "
            "RECONCILED_OK heißt: nachträglich geklärt, ist ausgeführt. "
            "RECONCILED_NOT_EXECUTED und FAILED_DEFINITE heißen: nichts geändert, neu vorschlagen geht. "
            "Liefert nie Freigabe-Tickets oder Reviewer-Daten."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "proposal_id": {
                    "type": "string",
                    "description": "Die proposal_id aus der Antwort von propose_action, z. B. 'prop-1a2b3c4d5e'.",
                },
            },
            "required": ["proposal_id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
]


# ---------------------------------------------------------------------------
# HTTP-Anbindung an gate_server.py (nur AGENT_TOKEN, Fail-Closed)
# ---------------------------------------------------------------------------

class GateClient:
    def __init__(self, basis_url: str, agent_token: str) -> None:
        self.basis_url = basis_url.rstrip("/")
        self.agent_token = agent_token
        teile = urlsplit(self.basis_url)
        self.konfig_fehler: str | None = None
        if teile.scheme != "http" or (teile.hostname or "") not in LOOPBACK_HOSTS:
            self.konfig_fehler = (
                f"GATE_URL '{basis_url}' ist nicht erlaubt: Das Freigabe-Gate läuft nur lokal "
                "(http://127.0.0.1:<port>)."
            )
        self.anzeige = f"{teile.hostname or '?'}:{teile.port or 80}"

    def anfrage(self, methode: str, pfad: str, daten: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
        """Liefert (HTTP-Status, JSON). Bei Nichterreichbarkeit (0, Fehlerobjekt) statt einer Exception."""
        if self.konfig_fehler:
            return 0, {"error": "gate_config_invalid", "grund": self.konfig_fehler, "ausgefuehrt": False}
        headers = {"X-Api-Token": self.agent_token, "Accept": "application/json"}
        raw = None
        if daten is not None:
            raw = json.dumps(daten, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        req = urllib.request.Request(self.basis_url + pfad, data=raw, headers=headers, method=methode)
        try:
            with _OHNE_PROXY.open(req, timeout=HTTP_TIMEOUT_SEKUNDEN) as resp:
                status, body = resp.status, resp.read()
        except urllib.error.HTTPError as err:
            status, body = err.code, err.read()
        except (urllib.error.URLError, ConnectionError, socket.timeout, TimeoutError, OSError) as err:
            log.warning("Gate nicht erreichbar (%s %s): %s", methode, pfad, err)
            if not isinstance(getattr(err, "reason", err), (ConnectionRefusedError, socket.gaierror)):
                # Die Anfrage kann angekommen sein. „Nichts eingereicht“ wäre geraten.
                return 0, {
                    "error": "gate_antwortet_nicht",
                    "grund": (
                        f"Freigabe-Gate auf {self.anzeige} hat nicht rechtzeitig geantwortet. Ob die Anfrage angekommen ist, ist offen. "
                        "Wiederhole sie unverändert: Ein wartender Vorschlag bekommt keine zweite Karte."
                    ),
                    "ausgefuehrt": False,
                }
            return 0, {
                "error": "gate_unreachable",
                "grund": (
                    f"Freigabe-Gate auf {self.anzeige} nicht erreichbar. Bitte zuerst "
                    "'GATE_DEMO=1 python gate_server.py' starten. Es wurde nichts eingereicht und nichts ausgeführt."
                ),
                "ausgefuehrt": False,
            }
        try:
            if not body and status >= 400:
                # Senior-Review k9: leerer Fehler-Body wird zu einem klaren Fehlerobjekt statt {}
                return status, {"error": "gate_error", "grund": f"Freigabe-Gate antwortete mit HTTP {status} ohne Inhalt.", "ausgefuehrt": False}
            antwort = json.loads(body.decode("utf-8")) if body else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            log.warning("Gate lieferte kein JSON (HTTP %s).", status)
            return 0, {
                "error": "gate_invalid_response",
                "grund": f"Freigabe-Gate antwortete mit HTTP {status}, aber ohne gültiges JSON.",
                "ausgefuehrt": False,
            }
        if not isinstance(antwort, dict):
            antwort = {"antwort": antwort}
        return status, antwort


def _ohne_tickets(wert: Any) -> Any:
    """Defense in depth: Ein Agent bekommt nie ein Freigabe-Ticket zu sehen, egal was das Gate liefert."""
    if isinstance(wert, dict):
        return {k: _ohne_tickets(v) for k, v in wert.items() if k.lower() != "ticket"}
    if isinstance(wert, list):
        return [_ohne_tickets(v) for v in wert]
    return wert


# ---------------------------------------------------------------------------
# Werkzeuge
# ---------------------------------------------------------------------------

class ToolFehler(Exception):
    """Ungültige Werkzeug-Argumente; wird dem Agenten als Werkzeug-Fehler (isError) gemeldet."""


def _werkzeug_ergebnis(daten: dict[str, Any], *, ist_fehler: bool) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(daten, ensure_ascii=False, indent=2)}],
        "structuredContent": daten,
        "isError": ist_fehler,
    }


def propose_action(gate: GateClient, argumente: dict[str, Any]) -> dict[str, Any]:
    unbekannt = sorted(set(argumente) - set(ERLAUBTE_PROPOSAL_FELDER))
    if unbekannt:
        raise ToolFehler(f"Unbekannte Felder: {', '.join(unbekannt)}.")
    for feld in ("mandant_id", "tool_name"):
        if not isinstance(argumente.get(feld), str) or not argumente[feld].strip():
            raise ToolFehler(f"'{feld}' muss ein nicht-leerer Text sein.")
    if not isinstance(argumente.get("args"), dict):
        raise ToolFehler("'args' muss ein JSON-Objekt sein.")

    body = {k: argumente[k] for k in ERLAUBTE_PROPOSAL_FELDER if k in argumente}
    body.setdefault("vorschlag_id", f"mcp-{uuid.uuid4().hex[:12]}")

    status, antwort = gate.anfrage("POST", "/v1/proposals", body)
    ergebnis = {"http_status": status, **_ohne_tickets(antwort)}
    outcome = antwort.get("outcome")
    if status == 202 and outcome == "PENDING_APPROVAL":
        ergebnis["hinweis"] = (
            "Vorschlag liegt beim Menschen zur Freigabe. Nichts wurde ausgeführt. "
            "Nenne dem Nutzer die proposal_id und frage den Stand später mit check_proposal_status ab."
        )
        if antwort.get("dedupliziert"):
            ergebnis["hinweis"] = "Genau dieser Vorschlag liegt schon beim Menschen, es gibt keine zweite Karte. " + ergebnis["hinweis"]
    elif status == 200 and outcome == "AUTO_APPROVED":
        ergebnis["hinweis"] = "Routine-Aktion (Stufe 1) ohne Klick vermerkt. Ausgeführt wird dabei nichts. Ein Mensch kann sie später noch ablehnen, dann steht der Status auf REJECTED."
    elif status == 0:
        pass  # Fehlerobjekt des Clients ist bereits selbsterklaerend
    elif status >= 400:
        ergebnis["hinweis"] = "Das Freigabe-Gate hat den Vorschlag abgewiesen. Nichts wurde ausgeführt."
    return _werkzeug_ergebnis(ergebnis, ist_fehler=status == 0 or status >= 400)


def check_proposal_status(gate: GateClient, argumente: dict[str, Any]) -> dict[str, Any]:
    unbekannt = sorted(set(argumente) - {"proposal_id"})
    if unbekannt:
        raise ToolFehler(f"Unbekannte Felder: {', '.join(unbekannt)}.")
    proposal_id = argumente.get("proposal_id")
    if not isinstance(proposal_id, str) or not PROPOSAL_ID_PATTERN.fullmatch(proposal_id):
        raise ToolFehler("'proposal_id' muss aus 1-64 Zeichen a-z, A-Z, 0-9, '_' oder '-' bestehen.")

    status, antwort = gate.anfrage("GET", f"/v1/proposals/{proposal_id}/status")
    ergebnis = {"http_status": status, **_ohne_tickets(antwort)}
    return _werkzeug_ergebnis(ergebnis, ist_fehler=status == 0 or status >= 400)


WERKZEUGE = {
    "propose_action": propose_action,
    "check_proposal_status": check_proposal_status,
}


# ---------------------------------------------------------------------------
# JSON-RPC 2.0 / MCP
# ---------------------------------------------------------------------------

class RpcFehler(Exception):
    def __init__(self, code: int, nachricht: str) -> None:
        super().__init__(nachricht)
        self.code = code
        self.nachricht = nachricht


def _antwort(msg_id: Any, ergebnis: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "result": ergebnis}


def _fehler(msg_id: Any, code: int, nachricht: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": nachricht}}


class McpServer:
    def __init__(self, gate: GateClient) -> None:
        self.gate = gate

    def _initialize(self, params: dict[str, Any]) -> dict[str, Any]:
        gewuenscht = params.get("protocolVersion")
        version = gewuenscht if gewuenscht in UNTERSTUETZTE_PROTOKOLLE else STANDARD_PROTOKOLL
        return {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": (
                "Dieser Server reicht Schreib-Aktionen nur als Vorschlag beim lokalen Freigabe-Gate ein. "
                "Ausführen kann nur das Gate nach menschlicher Freigabe. Es gibt bewusst kein Werkzeug zum "
                "Freigeben oder Ausführen."
            ),
        }

    def _tools_call(self, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        argumente = params.get("arguments") or {}
        if name not in WERKZEUGE:
            raise RpcFehler(INVALID_PARAMS, f"Unbekanntes Werkzeug: {name!r}.")
        if not isinstance(argumente, dict):
            raise RpcFehler(INVALID_PARAMS, "'arguments' muss ein JSON-Objekt sein.")
        try:
            return WERKZEUGE[name](self.gate, argumente)
        except ToolFehler as err:
            return _werkzeug_ergebnis({"error": "invalid_arguments", "grund": str(err), "ausgefuehrt": False}, ist_fehler=True)

    def verarbeite(self, nachricht: Any) -> dict[str, Any] | None:
        """Verarbeitet eine einzelne JSON-RPC-Nachricht; None bei Notifications und Antworten."""
        if not isinstance(nachricht, dict) or nachricht.get("jsonrpc") != "2.0":
            return _fehler(nachricht.get("id") if isinstance(nachricht, dict) else None, INVALID_REQUEST, "Keine gültige JSON-RPC-2.0-Nachricht.")
        methode = nachricht.get("method")
        hat_id = "id" in nachricht
        msg_id = nachricht.get("id")

        if methode is None:
            # Antwort des Clients auf eine Server-Anfrage; wir stellen keine, also ignorieren.
            return None
        if not isinstance(methode, str):
            return _fehler(msg_id, INVALID_REQUEST, "'method' muss ein Text sein.") if hat_id else None
        if not hat_id:
            log.debug("Notification %s", methode)
            return None

        params = nachricht.get("params") or {}
        if not isinstance(params, dict):
            return _fehler(msg_id, INVALID_PARAMS, "'params' muss ein JSON-Objekt sein.")
        try:
            if methode == "initialize":
                return _antwort(msg_id, self._initialize(params))
            if methode == "ping":
                return _antwort(msg_id, {})
            if methode == "tools/list":
                return _antwort(msg_id, {"tools": TOOLS})
            if methode == "tools/call":
                return _antwort(msg_id, self._tools_call(params))
            if methode in ("resources/list", "prompts/list"):
                raise RpcFehler(METHOD_NOT_FOUND, f"Methode {methode} wird nicht angeboten.")
            raise RpcFehler(METHOD_NOT_FOUND, f"Unbekannte Methode: {methode}.")
        except RpcFehler as err:
            return _fehler(msg_id, err.code, err.nachricht)
        except Exception:  # noqa: BLE001 - Proxy darf nie abstuerzen
            log.exception("Interner Fehler bei %s.", methode)
            return _fehler(msg_id, INTERNAL_ERROR, "Interner Fehler im MCP-Proxy (Details auf stderr).")

    def verarbeite_zeile(self, zeile: str) -> Any:
        try:
            nachricht = json.loads(zeile)
        except (ValueError, RecursionError):
            return _fehler(None, PARSE_ERROR, "Ungültiges JSON.")
        if isinstance(nachricht, list):
            if not nachricht:
                return _fehler(None, INVALID_REQUEST, "Leere Batch-Anfrage.")
            antworten = [a for a in (self.verarbeite(n) for n in nachricht) if a is not None]
            return antworten or None
        return self.verarbeite(nachricht)


def _schreibe(ausgabe: BinaryIO, nachricht: Any) -> None:
    ausgabe.write(json.dumps(nachricht, separators=(",", ":")).encode("ascii") + b"\n")
    ausgabe.flush()


def main() -> int:
    # Echten stdout-Strom fuer JSON-RPC sichern und print() fuer den Rest auf stderr umleiten.
    rpc_ausgabe: BinaryIO = sys.stdout.buffer
    eingabe: BinaryIO = sys.stdin.buffer
    sys.stdout = sys.stderr

    stufe = getattr(logging, os.environ.get("MCP_PROXY_LOG", "INFO").upper(), None)
    logging.basicConfig(
        stream=sys.stderr,
        level=stufe if isinstance(stufe, int) else logging.INFO,
        format="%(asctime)s  mcp-proxy  %(message)s",
        datefmt="%H:%M:%S",
    )
    gate = GateClient(
        os.environ.get("GATE_URL", STANDARD_GATE_URL),
        os.environ.get("GATE_AGENT_TOKEN", DEMO_AGENT_TOKEN),
    )
    if not os.environ.get("GATE_AGENT_TOKEN"):
        log.warning("Öffentliches Demo-Agent-Token aktiv. Für echten Betrieb GATE_AGENT_TOKEN setzen.")
    if gate.konfig_fehler:
        log.error(gate.konfig_fehler)
    log.info("Bereit. Gate unter %s, nur Agent-Rolle.", gate.basis_url)

    server = McpServer(gate)
    for roh in eingabe:
        zeile = roh.decode("utf-8", errors="replace").strip()
        if not zeile:
            continue
        antwort = server.verarbeite_zeile(zeile)
        if antwort is not None:
            _schreibe(rpc_ausgabe, antwort)
    log.info("Verbindung geschlossen, Proxy beendet.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
