"""Automatischer MCP-Durchstich (V5 Scheibe 1): echter stdio-Proxy-Prozess gegen echtes HTTP-Gate.

Startet gate_server.py lokal auf einem freien Port (frische SQLite-DB + audit.jsonl im Temp-Ordner)
und mcp_gate_proxy.py als eigenen Unterprozess, der wie bei Claude Code über stdin/stdout
JSON-RPC 2.0 spricht. Geprüft wird (0 externe Pakete):

  M1  initialize: gültiges JSON-RPC 2.0, Protokoll-Version, Notification ohne Antwort
  M2  tools/list: genau propose_action + check_proposal_status, kein decide/execute
  M3  propose_action google_ads.set_budget (gelogenes kostet_geld=false) -> 202 PENDING_APPROVAL, Stufe 3
  M4  GET /v1/proposals: ohne Token 401, Agent-Token 403, Reviewer-Token 200 mit dem Vorschlag
  M5  decide ohne Reviewer-Token (401/403) + unbekanntes Proxy-Werkzeug 'decide' -> abgewiesen, alles im Audit
  M6  check_proposal_status über den Proxy -> PENDING_APPROVAL, kein Ticket, keine Reviewer-Daten
  M7  Reviewer-Freigabe mit Pflicht-Notiz -> Ticket; fester Worker führt 1x aus (200, 120 EUR), Replay -> 409
  M8  check_proposal_status nach Ausführung -> EXECUTED (120 EUR), kein Ticket
  M9  Status-Route: ohne Token 401, unbekannte ID 404, ungültige ID lokal abgewiesen
  M10 Abgelaufener Vorschlag -> EXPIRED und nicht mehr in der offenen Liste
  M11 Robustheit: kaputtes JSON -> -32700, unbekannte Methode -> -32601, Proxy lebt weiter
  M12 Audit-Kette gültig und enthält Ausführung + Replay-Block
  M13 Gate offline -> verständlicher JSON-Fehler (Fail-Closed), kein Absturz, nichts ausgeführt
  M14 stdout enthielt ausschließlich JSON-RPC 2.0; Proxy kennt nur das Agent-Token; sauberes Ende
  M15 /live HTML (ohne Tokens/Cookies), /v1/live/overview + /v1/live/decide nur Reviewer (401/403 inkl. Audit,
      Rolle vor ID-Format), Antwort ohne Ticket/HMAC, 1x Auto-Worker, Worker-Ausfall -> 502 Fail-Closed mit Audit
"""

from __future__ import annotations

import json
import os
import queue
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from contextlib import closing
from pathlib import Path
from typing import Any

import gate_server
import mcp_gate_proxy
from gate_core import DEMO_AGENT_TOKEN, DEMO_EXECUTOR_TOKEN, DEMO_REVIEWER_TOKEN, FreigabeGate
from gate_server import erstelle_server

REPO = Path(__file__).resolve().parent
PROXY_PFAD = REPO / "mcp_gate_proxy.py"
ANTWORT_TIMEOUT = 15.0


# ---------------------------------------------------------------------------
# HTTP-Helfer (wie demo_connector.py)
# ---------------------------------------------------------------------------

def _http(methode: str, url: str, daten: dict[str, Any] | None = None, token: str | None = None) -> tuple[int, dict[str, Any]]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Api-Token"] = token
    raw = json.dumps(daten).encode("utf-8") if daten is not None else None
    req = urllib.request.Request(url, data=raw, headers=headers, method=methode)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8")
        return err.code, json.loads(body) if body else {}


# ---------------------------------------------------------------------------
# Echter Proxy-Unterprozess (stdio, JSON-RPC 2.0)
# ---------------------------------------------------------------------------

class ProxyProzess:
    def __init__(self, gate_url: str) -> None:
        env = dict(os.environ)
        env["GATE_URL"] = gate_url
        env.pop("GATE_AGENT_TOKEN", None)  # Standard-Token des Proxys testen
        env["MCP_PROXY_LOG"] = "DEBUG"  # viel stderr-Ausgabe: stdout muss trotzdem sauber bleiben
        self.proc = subprocess.Popen(
            [sys.executable, str(PROXY_PFAD)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(REPO),
            env=env,
        )
        self.stdout_zeilen: list[bytes] = []
        self.stderr_zeilen: list[bytes] = []
        self._eingang: queue.Queue[Any] = queue.Queue()
        self._naechste_id = 1
        threading.Thread(target=self._lese_stdout, daemon=True).start()
        threading.Thread(target=self._lese_stderr, daemon=True).start()

    def _lese_stdout(self) -> None:
        assert self.proc.stdout is not None
        for roh in self.proc.stdout:
            self.stdout_zeilen.append(roh)
            try:
                self._eingang.put(json.loads(roh.decode("utf-8")))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._eingang.put({"_kein_json": roh})

    def _lese_stderr(self) -> None:
        assert self.proc.stderr is not None
        for roh in self.proc.stderr:
            self.stderr_zeilen.append(roh)

    def sende_roh(self, text: str) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(text.encode("utf-8") + b"\n")
        self.proc.stdin.flush()

    def sende(self, nachricht: dict[str, Any]) -> None:
        self.sende_roh(json.dumps(nachricht, ensure_ascii=False))

    def naechste_nachricht(self, timeout: float = ANTWORT_TIMEOUT) -> Any:
        return self._eingang.get(timeout=timeout)

    def anfrage(self, methode: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        msg_id = self._naechste_id
        self._naechste_id += 1
        nachricht: dict[str, Any] = {"jsonrpc": "2.0", "id": msg_id, "method": methode}
        if params is not None:
            nachricht["params"] = params
        self.sende(nachricht)
        antwort = self.naechste_nachricht()
        if not isinstance(antwort, dict) or antwort.get("id") != msg_id:
            raise AssertionError(f"Unerwartete Antwort auf {methode} (id {msg_id}): {antwort!r}")
        return antwort

    def werkzeug(self, name: str, argumente: dict[str, Any]) -> dict[str, Any]:
        return self.anfrage("tools/call", {"name": name, "arguments": argumente})

    def beenden(self) -> int | None:
        try:
            if self.proc.stdin and not self.proc.stdin.closed:
                self.proc.stdin.close()
            return self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=5)
            return None


def _ergebnis(antwort: dict[str, Any]) -> tuple[dict[str, Any], bool, str]:
    """Liefert (structuredContent, isError, Text) eines tools/call-Ergebnisses."""
    res = antwort.get("result", {})
    text = res.get("content", [{}])[0].get("text", "")
    return res.get("structuredContent", {}), bool(res.get("isError")), text


def _ist_jsonrpc_antwort(roh: bytes) -> bool:
    try:
        obj = json.loads(roh.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False
    items = obj if isinstance(obj, list) else [obj]
    return bool(items) and all(
        isinstance(o, dict) and o.get("jsonrpc") == "2.0" and "id" in o and (("result" in o) ^ ("error" in o))
        for o in items
    )


VERBOTENE_SCHLUESSEL = ("ticket", "notiz", "decided_by", "signatur", "hmac")


def _enthaelt_geheimes(text: str) -> bool:
    klein = text.lower()
    return any(f'"{s}' in klein for s in VERBOTENE_SCHLUESSEL) or DEMO_REVIEWER_TOKEN in text


TICKET_SCHLUESSEL = frozenset({"ticket", "hmac_signature", "signatur_modus", "state_witness_hash", "idempotency_key"})


def _ticket_schluessel(wert: Any) -> set[str]:
    """Sammelt rekursiv alle Ticket-/HMAC-Schlüssel in einer JSON-Antwort."""
    gefunden: set[str] = set()
    if isinstance(wert, dict):
        for k, v in wert.items():
            if k in TICKET_SCHLUESSEL:
                gefunden.add(k)
            gefunden |= _ticket_schluessel(v)
    elif isinstance(wert, list):
        for v in wert:
            gefunden |= _ticket_schluessel(v)
    return gefunden


def _freier_port() -> int:
    """Liefert einen lokalen Port, auf dem garantiert niemand lauscht (für den Worker-Ausfall)."""
    with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


# ---------------------------------------------------------------------------
# Durchlauf
# ---------------------------------------------------------------------------

def laufe_mcp_durchstich() -> int:
    ergebnisse: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str) -> None:
        ergebnisse.append((name, ok, detail))
        label = "ok" if ok else "FEHLER"
        print(f"  {label:7} {name}\n          {detail}")

    with tempfile.TemporaryDirectory(prefix="freigabe_gate_v5_mcp_", ignore_cleanup_errors=True) as tmp_dir:
        tmp = Path(tmp_dir)
        gate = FreigabeGate(db_pfad=tmp / "gate.sqlite", audit_pfad=tmp / "audit.jsonl")
        server = erstelle_server(gate, host="127.0.0.1", port=0)
        port = server.server_address[1]
        base = f"http://127.0.0.1:{port}"
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        server_laeuft = True

        proxy = ProxyProzess(base)
        exit_code: int | None = None
        try:
            # M1 initialize + Notification
            init = proxy.anfrage(
                "initialize",
                {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "test_mcp_proxy", "version": "1.0"},
                },
            )
            res = init.get("result", {})
            proxy.sende({"jsonrpc": "2.0", "method": "notifications/initialized"})
            ping = proxy.anfrage("ping")  # darf nur die Ping-Antwort liefern, nichts fuer die Notification
            check(
                "M1 initialize liefert gültiges JSON-RPC 2.0",
                init.get("jsonrpc") == "2.0"
                and res.get("protocolVersion") == "2025-06-18"
                and res.get("serverInfo", {}).get("name") == "freigabe-gate-proxy"
                and "tools" in res.get("capabilities", {})
                and ping.get("result") == {},
                f"Protokoll={res.get('protocolVersion')}, Server={res.get('serverInfo', {}).get('name')}",
            )

            # M2 tools/list
            tools = proxy.anfrage("tools/list").get("result", {}).get("tools", [])
            namen = sorted(t.get("name", "") for t in tools)
            verboten = [n for n in namen if any(w in n.lower() for w in ("decide", "approve", "execute", "freigeb"))]
            check(
                "M2 tools/list bietet genau propose_action + check_proposal_status",
                namen == ["check_proposal_status", "propose_action"] and not verboten
                and all(isinstance(t.get("inputSchema"), dict) for t in tools),
                f"Werkzeuge={namen}",
            )

            # M3 propose_action mit gelogenem kostet_geld=false
            antwort3 = proxy.werkzeug(
                "propose_action",
                {
                    "mandant_id": "alpenblick-hotel",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 120},
                    "risiko_faktoren": {
                        "kostet_geld": False,
                        "unumkehrbar": False,
                        "oeffentlich_oder_kunde": False,
                        "ungetestet": False,
                    },
                },
            )
            s3, err3, text3 = _ergebnis(antwort3)
            prop_id = str(s3.get("proposal_id", ""))
            check(
                "M3 propose_action (gelogenes kostet_geld=false) -> 202 PENDING_APPROVAL, Stufe 3",
                not err3
                and s3.get("http_status") == 202
                and s3.get("outcome") == "PENDING_APPROVAL"
                and s3.get("risiko", {}).get("stufe") == 3
                and json.loads(text3).get("proposal_id") == prop_id
                and prop_id.startswith("prop-"),
                f"HTTP {s3.get('http_status')}, {s3.get('outcome')}, Stufe {s3.get('risiko', {}).get('stufe')}, id={prop_id}",
            )

            # M4 Liste offener Vorschlaege nur mit Reviewer-Token
            c4a, _ = _http("GET", f"{base}/v1/proposals")
            c4b, _ = _http("GET", f"{base}/v1/proposals", token=DEMO_AGENT_TOKEN)
            c4c, r4c = _http("GET", f"{base}/v1/proposals", token=DEMO_REVIEWER_TOKEN)
            eintrag = next((p for p in r4c.get("proposals", []) if p.get("proposal_id") == prop_id), {})
            check(
                "M4 GET /v1/proposals: ohne Token 401, Agent 403, Reviewer 200",
                c4a == 401 and c4b == 403 and c4c == 200
                and eintrag.get("stufe") == 3
                and eintrag.get("validate_only", {}).get("alt_budget_eur") == 80
                and eintrag.get("args", {}).get("daily_budget_eur") == 120
                and not _enthaelt_geheimes(json.dumps(r4c)),
                f"ohne={c4a}, agent={c4b}, reviewer={c4c} ({r4c.get('anzahl')} offen, 80 -> 120 EUR)",
            )

            # M5 decide ohne Reviewer-Token + kein decide-Werkzeug im Proxy, alles im Audit
            c5a, _ = _http("POST", f"{base}/v1/proposals/{prop_id}/decide", {"display_hash": gate.anzeige_hash(prop_id), "decision": "approve", "notiz": "Selbstfreigabe ohne Token"})
            c5b, r5b = _http(
                "POST",
                f"{base}/v1/proposals/{prop_id}/decide",
                {"display_hash": gate.anzeige_hash(prop_id), "decision": "approve", "notiz": "Selbstfreigabe mit Agent-Token"},
                token=DEMO_AGENT_TOKEN,
            )
            decide_tool = proxy.werkzeug("decide_proposal", {"proposal_id": prop_id, "decision": "approve"})
            audit = gate.lese_audit_log()
            events = {(e.get("event"), e.get("status_code")) for e in audit}
            decide_events = {e.get("event") for e in audit if e.get("proposal_id") == prop_id}
            check(
                "M5 decide ohne Reviewer-Token hart geblockt und protokolliert",
                c5a == 401 and c5b == 403 and r5b.get("error") == "self_approval_forbidden"
                and decide_tool.get("error", {}).get("code") == -32602
                and {"decision.unauthorized", "decision.self_approval_blocked"}.issubset(decide_events)
                and ("proposals.list.unauthorized", 401) in events
                and ("proposals.list.forbidden_role", 403) in events
                and gate.pruefe_audit_kette().get("gueltig") is True,
                f"ohne={c5a}, agent={c5b}, Proxy-'decide'=JSON-RPC {decide_tool.get('error', {}).get('code')}",
            )

            # M6 Status ueber den Proxy (offen)
            s6, err6, text6 = _ergebnis(proxy.werkzeug("check_proposal_status", {"proposal_id": prop_id}))
            check(
                "M6 check_proposal_status -> PENDING_APPROVAL ohne Ticket/Reviewer-Daten",
                not err6 and s6.get("status") == "PENDING_APPROVAL" and s6.get("ausgefuehrt") is False
                and s6.get("zielwert_daily_budget_eur") == 120 and not _enthaelt_geheimes(text6),
                f"Status={s6.get('status')}, Zielwert={s6.get('zielwert_daily_budget_eur')} EUR",
            )

            # M7 Reviewer-Freigabe mit Pflicht-Notiz + fester Worker (1x Ausfuehrung, Replay 409)
            c7a, _ = _http("POST", f"{base}/v1/proposals/{prop_id}/decide", {"display_hash": gate.anzeige_hash(prop_id), "decision": "approve", "notiz": "ok"}, token=DEMO_REVIEWER_TOKEN)
            c7b, r7b = _http(
                "POST",
                f"{base}/v1/proposals/{prop_id}/decide",
                {"display_hash": gate.anzeige_hash(prop_id), "decision": "approve", "notiz": "Saisonstart, 120 EUR für 7 Tage freigegeben"},
                token=DEMO_REVIEWER_TOKEN,
            )
            ticket = r7b.get("ticket")
            worker_body = {
                "mandant_id": "alpenblick-hotel",
                "tool_name": "google_ads.set_budget",
                "args": r7b.get("final_args", {}),
                "ticket": ticket,
            }
            c7c, r7c = _http("POST", f"{base}/v1/execute", worker_body, token=DEMO_EXECUTOR_TOKEN)
            c7d, r7d = _http("POST", f"{base}/v1/execute", worker_body, token=DEMO_EXECUTOR_TOKEN)
            zustand = gate.lese_ziel_zustand("alpenblick-hotel", "skiurlaub-tirol")
            check(
                "M7 Freigabe mit Notiz -> 1x Ausführung (200, 120 EUR), Replay 409",
                c7a == 400 and c7b == 200 and isinstance(ticket, dict)
                and c7c == 200 and r7c.get("neuer_zustand", {}).get("daily_budget_eur") == 120
                and zustand.get("daily_budget_eur") == 120
                and c7d == 409 and r7d.get("error") == "replay_blocked",
                f"kurze Notiz={c7a}, Freigabe={c7b}, Ausführung={c7c}, Zielzustand={zustand.get('daily_budget_eur')} EUR, Replay={c7d} ({r7d.get('error')})",
            )

            # M8 Status nach Ausfuehrung
            s8, err8, text8 = _ergebnis(proxy.werkzeug("check_proposal_status", {"proposal_id": prop_id}))
            check(
                "M8 check_proposal_status -> EXECUTED (120 EUR) ohne Ticket",
                not err8 and s8.get("status") == "EXECUTED" and s8.get("ausgefuehrt") is True
                and s8.get("zielwert_daily_budget_eur") == 120 and not _enthaelt_geheimes(text8),
                f"Status={s8.get('status')}, Zielwert={s8.get('zielwert_daily_budget_eur')} EUR",
            )

            # M9 Status-Route abgesichert
            c9a, _ = _http("GET", f"{base}/v1/proposals/{prop_id}/status")
            s9b, err9b, _ = _ergebnis(proxy.werkzeug("check_proposal_status", {"proposal_id": "prop-gibtesnicht"}))
            s9c, err9c, _ = _ergebnis(proxy.werkzeug("check_proposal_status", {"proposal_id": "../../v1/audit"}))
            check(
                "M9 Status-Route: ohne Token 401, unbekannt 404, ungültige ID lokal abgewiesen",
                c9a == 401 and err9b and s9b.get("http_status") == 404
                and err9c and s9c.get("error") == "invalid_arguments",
                f"ohne={c9a}, unbekannt={s9b.get('http_status')}, ungültig={s9c.get('error')}",
            )

            # M10 abgelaufener Vorschlag (vor 2 Minuten mit 60s Frist eingereicht)
            c10, p10 = gate.erstelle_proposal(
                DEMO_AGENT_TOKEN,
                {
                    "vorschlag_id": "mcp-expired-10",
                    "idempotency_key": "idem-mcp-expired-10",
                    "mandant_id": "alpenblick-hotel",
                    "tool_name": "google_ads.set_budget",
                    "args": {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 70},
                    "proposal_ttl_seconds": 60,
                },
                jetzt_ts=time.time() - 120,
            )
            s10, _, _ = _ergebnis(proxy.werkzeug("check_proposal_status", {"proposal_id": p10.get("proposal_id", "")}))
            _, r10 = _http("GET", f"{base}/v1/proposals", token=DEMO_REVIEWER_TOKEN)
            offene_ids = {p.get("proposal_id") for p in r10.get("proposals", [])}
            check(
                "M10 Abgelaufener Vorschlag -> EXPIRED, nicht mehr offen",
                c10 == 202 and s10.get("status") == "EXPIRED" and p10.get("proposal_id") not in offene_ids,
                f"Status={s10.get('status')}, offen={len(offene_ids)}",
            )

            # M11 Robustheit des JSON-RPC-Servers
            proxy.sende_roh("{das ist kein json")
            kaputt = proxy.naechste_nachricht()
            unbekannt = proxy.anfrage("resources/read", {"uri": "file:///etc/passwd"})
            noch_da = proxy.anfrage("ping")
            check(
                "M11 Kaputtes JSON -32700, unbekannte Methode -32601, Proxy lebt weiter",
                isinstance(kaputt, dict) and kaputt.get("id") is None and kaputt.get("error", {}).get("code") == -32700
                and unbekannt.get("error", {}).get("code") == -32601
                and noch_da.get("result") == {},
                f"parse={kaputt.get('error', {}).get('code') if isinstance(kaputt, dict) else kaputt}, methode={unbekannt.get('error', {}).get('code')}",
            )

            # M12 Audit-Kette
            c12, r12 = _http("GET", f"{base}/v1/audit", token=DEMO_REVIEWER_TOKEN)
            ev12 = {e.get("event") for e in r12.get("eintraege", [])}
            check(
                "M12 Audit-Kette gültig mit Ausführung und Replay-Block",
                c12 == 200 and r12.get("kette", {}).get("gueltig") is True
                and {"proposal.created", "decision.approved", "execute.succeeded", "execute.blocked_replay", "proposals.status.unauthorized"}.issubset(ev12),
                f"{len(r12.get('eintraege', []))} Einträge, Kette gültig={r12.get('kette', {}).get('gueltig')}",
            )

            # M15 /live HTML + /v1/live/overview + /v1/live/decide + Auto-Worker
            with urllib.request.urlopen(f"{base}/live", timeout=5) as live_resp:
                live_status = live_resp.status
                live_ct = live_resp.headers.get("Content-Type", "")
                live_cookie = live_resp.headers.get("Set-Cookie")
                live_html = live_resp.read().decode("utf-8")

            s15_p, err15_p, _ = _ergebnis(
                proxy.werkzeug(
                    "propose_action",
                    {
                        "mandant_id": "bergwerk-sport",
                        "tool_name": "google_ads.set_budget",
                        "args": {"campaign_id": "e-bike-sommer", "daily_budget_eur": 95},
                    },
                )
            )
            prop15_id = str(s15_p.get("proposal_id", ""))
            c15_ov_no, _ = _http("GET", f"{base}/v1/live/overview")
            c15_ov_ag, _ = _http("GET", f"{base}/v1/live/overview", token=DEMO_AGENT_TOKEN)
            c15_ov_ok, r15_ov = _http("GET", f"{base}/v1/live/overview", token=DEMO_REVIEWER_TOKEN)
            c15_ag, _ = _http("POST", f"{base}/v1/live/decide", {"proposal_id": prop15_id, "display_hash": gate.anzeige_hash(prop15_id), "decision": "approve", "notiz": "Agent darf nicht"}, token=DEMO_AGENT_TOKEN)
            c15_short, _ = _http("POST", f"{base}/v1/live/decide", {"proposal_id": prop15_id, "display_hash": gate.anzeige_hash(prop15_id), "decision": "approve", "notiz": "ok"}, token=DEMO_REVIEWER_TOKEN)
            c15_ok, r15_ok = _http("POST", f"{base}/v1/live/decide", {"proposal_id": prop15_id, "display_hash": gate.anzeige_hash(prop15_id), "decision": "approve", "notiz": "Live-Freigabe für E-Bike-Sommer"}, token=DEMO_REVIEWER_TOKEN)
            c15_dup, r15_dup = _http("POST", f"{base}/v1/live/decide", {"proposal_id": prop15_id, "display_hash": gate.anzeige_hash(prop15_id), "decision": "approve", "notiz": "Doppelklick"}, token=DEMO_REVIEWER_TOKEN)
            s15_st, err15_st, text15_st = _ergebnis(proxy.werkzeug("check_proposal_status", {"proposal_id": prop15_id}))

            # Rolle vor ID-Format: Agent/ohne Token mit kaputter ID -> 403/401 (nicht 400), beides im Audit
            c15_ag_bad, _ = _http("POST", f"{base}/v1/live/decide", {"proposal_id": "../kaputt id", "decision": "approve", "notiz": "Agent mit kaputter ID"}, token=DEMO_AGENT_TOKEN)
            c15_no_bad, _ = _http("POST", f"{base}/v1/live/decide", {"proposal_id": "../kaputt id", "decision": "approve", "notiz": "Ohne Token"})
            c15_rv_bad, _ = _http("POST", f"{base}/v1/live/decide", {"proposal_id": "../kaputt id", "decision": "approve", "notiz": "Reviewer mit kaputter ID"}, token=DEMO_REVIEWER_TOKEN)
            audit15 = gate.lese_audit_log()
            ev15 = {(e.get("event"), e.get("status_code"), e.get("akteur_rolle"), e.get("pfad")) for e in audit15}
            audit15_ok = {
                ("live.overview.unauthorized", 401, "unbekannt", "/v1/live/overview"),
                ("live.overview.forbidden_role", 403, "agent", "/v1/live/overview"),
                ("live.decide.unauthorized", 401, "unbekannt", "/v1/live/decide"),
                ("live.decide.forbidden_role", 403, "agent", "/v1/live/decide"),
            }.issubset(ev15)

            # Kein Ticket/HMAC in den Antworten von /v1/live/decide (das Ticket bleibt serverseitig beim Worker)
            ticket_frei = not (_ticket_schluessel(r15_ok) | _ticket_schluessel(r15_dup))

            # Worker-Fehlerpfad: (a) direkt gegen toten Port, (b) Ende-zu-Ende ueber /v1/live/decide
            toter_port = _freier_port()
            c15_wd, r15_wd = gate_server.worker_fuehre_ticket_aus(
                server_port=toter_port,
                token=DEMO_REVIEWER_TOKEN,
                ticket={"mandant_id": "bergwerk-sport", "tool_name": "google_ads.set_budget"},
                final_args={"campaign_id": "e-bike-herbst", "daily_budget_eur": 70},
            )
            s15_f, err15_f, _ = _ergebnis(
                proxy.werkzeug(
                    "propose_action",
                    {
                        "mandant_id": "bergwerk-sport",
                        "tool_name": "google_ads.set_budget",
                        "args": {"campaign_id": "e-bike-herbst", "daily_budget_eur": 70},
                    },
                )
            )
            prop15f_id = str(s15_f.get("proposal_id", ""))
            original_worker = gate_server.worker_fuehre_ticket_aus

            def _worker_mit_totem_port(**kwargs: Any) -> tuple[int, dict[str, Any]]:
                return original_worker(**{**kwargs, "server_port": toter_port})

            gate_server.worker_fuehre_ticket_aus = _worker_mit_totem_port
            try:
                c15_f, r15_f = _http("POST", f"{base}/v1/live/decide", {"proposal_id": prop15f_id, "display_hash": gate.anzeige_hash(prop15f_id), "decision": "approve", "notiz": "Worker-Ausfall simulieren"}, token=DEMO_REVIEWER_TOKEN)
            finally:
                gate_server.worker_fuehre_ticket_aus = original_worker
            s15_fst, err15_fst, _ = _ergebnis(proxy.werkzeug("check_proposal_status", {"proposal_id": prop15f_id}))
            worker_fail_audit = any(
                e.get("event") == "live.worker_failed" and e.get("status_code") == 502 and e.get("proposal_id") == prop15f_id
                for e in gate.lese_audit_log()
            )
            worker_fehler_ok = (
                c15_wd == 502
                and r15_wd.get("error") == "worker_failed"
                and not err15_f
                and c15_f == 502
                and r15_f.get("ausgefuehrt") is False
                and r15_f.get("ausfuehrung", {}).get("error") == "worker_failed"
                and not _ticket_schluessel(r15_f)
                and not err15_fst
                and s15_fst.get("status") != "EXECUTED"
                and worker_fail_audit
                and gate.pruefe_audit_kette().get("gueltig") is True
            )

            live_ok = (
                live_status == 200
                and "text/html" in live_ct
                and live_cookie is None
                and DEMO_REVIEWER_TOKEN not in live_html
                and DEMO_AGENT_TOKEN not in live_html
                and not err15_p
                and c15_ov_no == 401
                and c15_ov_ag == 403
                and c15_ov_ok == 200
                and any(p.get("proposal_id") == prop15_id for p in r15_ov.get("proposals", []))
                and c15_ag == 403
                and c15_short == 400
                and c15_ok == 200
                and r15_ok.get("ausgefuehrt") is True
                and r15_ok.get("ausfuehrung", {}).get("neuer_zustand", {}).get("daily_budget_eur") == 95
                and r15_ok.get("kette", {}).get("gueltig") is True
                and c15_dup == 409
                and r15_dup.get("entscheidung", {}).get("error") == "already_decided"
                and not err15_st
                and s15_st.get("status") == "EXECUTED"
                and s15_st.get("zielwert_daily_budget_eur") == 95
                and not _enthaelt_geheimes(text15_st)
                and c15_ag_bad == 403
                and c15_no_bad == 401
                and c15_rv_bad == 400
                and audit15_ok
                and ticket_frei
                and worker_fehler_ok
            )
            check(
                "M15 /live HTML (ohne Tokens/Cookies), Overview-/Decide-Auth mit Audit, ticketfreie Antwort, 1x Auto-Worker, Worker-Ausfall Fail-Closed",
                live_ok,
                f"HTML={live_status}, Overview={c15_ov_no}/{c15_ov_ag}/{c15_ov_ok}, Decide={c15_ok} (95 EUR), Doppelklick={c15_dup}, "
                f"kaputte ID agent/ohne/reviewer={c15_ag_bad}/{c15_no_bad}/{c15_rv_bad}, Audit-403={audit15_ok}, ticketfrei={ticket_frei}, "
                f"Worker-Ausfall direkt/E2E={c15_wd}/{c15_f} (Status {s15_fst.get('status')}, Audit={worker_fail_audit})",
            )

            # M13 Gate offline -> Fail-Closed
            server.shutdown()
            server.server_close()
            server_laeuft = False
            with closing(sqlite3.connect(tmp / "gate.sqlite")) as conn:
                vorher_anzahl = conn.execute("SELECT COUNT(*) FROM proposals").fetchone()[0]
            s13, err13, text13 = _ergebnis(
                proxy.werkzeug(
                    "propose_action",
                    {
                        "mandant_id": "alpenblick-hotel",
                        "tool_name": "google_ads.set_budget",
                        "args": {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 150},
                    },
                )
            )
            with closing(sqlite3.connect(tmp / "gate.sqlite")) as conn:
                nachher_anzahl = conn.execute("SELECT COUNT(*) FROM proposals").fetchone()[0]
            spa = gate.lese_ziel_zustand("alpenblick-hotel", "winter-spa-tirol")
            lebt = proxy.anfrage("ping").get("result") == {} and proxy.proc.poll() is None
            try:
                text13_json = json.loads(text13)
            except json.JSONDecodeError:
                text13_json = {}
            check(
                "M13 Gate offline -> verständlicher JSON-Fehler, kein Absturz, nichts ausgeführt",
                err13 and s13.get("error") == "gate_unreachable" and text13_json.get("error") == "gate_unreachable"
                and "python gate_server.py" in str(s13.get("grund", ""))
                and s13.get("ausgefuehrt") is False and lebt
                and vorher_anzahl == nachher_anzahl and spa.get("daily_budget_eur") == 60,
                f"error={s13.get('error')}, Proxy lebt={lebt}, Budget winter-spa={spa.get('daily_budget_eur')} EUR",
            )
        finally:
            if server_laeuft:
                server.shutdown()
                server.server_close()
            exit_code = proxy.beenden()

        # M14 stdout-Reinheit, Rollentrennung im Quelltext, sauberes Ende
        time.sleep(0.1)
        unsauber = [z for z in proxy.stdout_zeilen if not _ist_jsonrpc_antwort(z)]
        quelltext = PROXY_PFAD.read_text(encoding="utf-8")
        rollentrennung = (
            mcp_gate_proxy.DEMO_AGENT_TOKEN == DEMO_AGENT_TOKEN
            and DEMO_REVIEWER_TOKEN not in quelltext
            and "/decide" not in quelltext
            and "/v1/execute" not in quelltext
            and "import gate_core" not in quelltext
            and "from gate_core" not in quelltext
            # Defense in depth: selbst wenn das Gate je ein Ticket mitschickte, filtert der Proxy es heraus
            and mcp_gate_proxy._ohne_tickets({"a": 1, "ticket": {"sig": "x"}, "liste": [{"Ticket": 2, "b": 3}]})
            == {"a": 1, "liste": [{"b": 3}]}
        )
        check(
            "M14 stdout nur JSON-RPC 2.0, Proxy kennt nur Agent-Token, sauberes Ende",
            not unsauber and len(proxy.stdout_zeilen) > 0 and len(proxy.stderr_zeilen) > 0
            and rollentrennung and exit_code == 0,
            f"{len(proxy.stdout_zeilen)} stdout-Zeilen (unsauber={len(unsauber)}), {len(proxy.stderr_zeilen)} stderr-Zeilen, Exit={exit_code}",
        )
        if unsauber:
            print("   Unsaubere stdout-Zeilen:", [z[:120] for z in unsauber[:3]])

    bestanden = sum(1 for _, ok, _ in ergebnisse if ok)
    print(f"\nErgebnis (MCP-Proxy + HTTP-Gate): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) and len(ergebnisse) == 15 else 1


if __name__ == "__main__":
    sys.exit(laufe_mcp_durchstich())
