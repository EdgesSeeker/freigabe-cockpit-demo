"""Dünner lokaler HTTP-Server rund um FreigabeGate (100 % Python-Standardbibliothek).

Start lokal ohne pip install:
    GATE_DEMO=1 python gate_server.py
    (ohne GATE_DEMO=1 nur mit eigenen Schlüsseln, siehe main)

Endpunkte:
    (Alle Routen, auch GET, verlangen einen Loopback-Host und keinen fremden Origin.)
    GET  /health
    GET  /live                                  (lokale Live-Freigabe-Ansicht, ohne Token im HTML)
    GET  /v1/live/overview                      (nur REVIEWER_TOKEN: offene Vorschläge, Zielzustand, Audit)
    POST /v1/live/decide                        (nur REVIEWER_TOKEN: Entscheidung + 1x Auto-Worker /v1/execute)
    POST /v1/live/retry                         (nur REVIEWER_TOKEN: hängende Freigabe erneut ausführen)
    POST /v1/live/discard                       (nur REVIEWER_TOKEN: hängende Freigabe verwerfen)
    GET  /fonts/<datei>.woff2                   (feste Liste lokaler Schriften für /live)
    GET  /v1/audit                              (nur REVIEWER_TOKEN)
    GET  /v1/proposals                          (nur REVIEWER_TOKEN: offene Vorschläge)
    GET  /v1/proposals/<proposal_id>/status     (AGENT_TOKEN oder REVIEWER_TOKEN, nie ein Ticket)
    POST /v1/proposals
    POST /v1/proposals/<proposal_id>/decide
    POST /v1/execute                            (nur EXECUTOR_TOKEN: wer freigibt, führt nicht selbst aus)
    POST /v1/reconcile                          (nur REVIEWER_TOKEN: Lese-Abgleich eines OUTCOME_UNKNOWN)
    POST /v1/resolve                            (nur REVIEWER_TOKEN: Mensch klärt ESCALATED_MANUAL, mit Begründung)

Alle POST-Routen verlangen Content-Type application/json, einen Loopback-Host und keinen fremden Origin.

Die Lese-Routen öffnen SQLite nur im Lesemodus (mode=ro).
"""

from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlsplit


from rules import baue_karte, berechne_display_hash, trockenlauf_anzeige
from gate_core import (
    DEMO_AGENT_TOKEN,
    DEMO_AUDIT_SECRET,
    DEMO_EXECUTOR_TOKEN,
    DEMO_HMAC_SECRET,
    DEMO_REVIEWER_TOKEN,
    MAX_OFFENE_VORSCHLAEGE,
    FreigabeGate,
)

# Nie über HTTP_PROXY: Tokens und Tickets bleiben auf Loopback (Senior-Review W1)
_OHNE_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))

DECIDE_PATTERN = re.compile(r"^/v1/proposals/([a-zA-Z0-9_-]{1,64})/decide$")
SCHRIFT_ORDNER = Path(__file__).resolve().parent / "fonts"
SCHRIFTEN = frozenset({
    "instrument-serif-latin-400-normal.woff2",
    "instrument-serif-latin-400-italic.woff2",
    "inter-tight-latin-400-normal.woff2",
    "inter-tight-latin-600-normal.woff2",
})
STATUS_PATTERN = re.compile(r"^/v1/proposals/([a-zA-Z0-9_-]{1,64})/status$")


MAX_BODY_BYTES = 65_536
MAX_OFFENE_PROPOSALS = MAX_OFFENE_VORSCHLAEGE  # eine Wahrheit: das Gate nimmt nicht mehr an, als die Liste zeigt


# ---------------------------------------------------------------------------
# Reine Lese-Hilfen (SQLite im Lesemodus, keine Pruef- oder Schreiblogik)
# ---------------------------------------------------------------------------

@contextmanager
def _lese_verbindung(gate: FreigabeGate) -> Iterator[sqlite3.Connection]:
    """Öffnet die Gate-DB strikt read-only, damit die Lese-Routen nichts verändern können."""
    uri = gate.db_pfad.resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def liste_haengende_freigaben(gate: FreigabeGate) -> list[dict[str, Any]]:
    """Freigegeben, aber nie ausgeführt (z. B. Worker-Ausfall). Ohne Ticket, nur zur Anzeige (Senior-Review W5)."""
    with _lese_verbindung(gate) as conn:
        rows = conn.execute(
            """
            SELECT p.proposal_id, p.mandant_id, p.tool_name, a.final_args_json, a.decided_at
            FROM proposals p JOIN approvals a ON a.proposal_id = p.proposal_id
            WHERE p.status = 'APPROVED' AND a.status = 'APPROVED'
            ORDER BY a.decided_at DESC
            """
        ).fetchall()
    return [
        {
            "proposal_id": r["proposal_id"],
            "mandant_id": r["mandant_id"],
            "tool_name": r["tool_name"],
            "args": json.loads(r["final_args_json"] or "{}"),
            "freigegeben_um": r["decided_at"],
        }
        for r in rows
    ]


def lese_freigabe_ticket(gate: FreigabeGate, proposal_id: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """Liest Ticket und finale Argumente einer hängenden Freigabe (nur serverintern, nie an den Browser)."""
    with _lese_verbindung(gate) as conn:
        row = conn.execute(
            "SELECT ticket_json, final_args_json FROM approvals WHERE proposal_id = ? AND status = 'APPROVED'",
            (proposal_id,),
        ).fetchone()
    if not row or not row["ticket_json"]:
        return None
    return json.loads(row["ticket_json"]), json.loads(row["final_args_json"] or "{}")


def _anzeige_status(gespeichert: str, proposal_expires_at: int, jetzt: int) -> str:
    """Offene Vorschläge nach Fristablauf werden als EXPIRED gemeldet (nur Anzeige, kein Schreiben)."""
    if gespeichert == "PENDING_APPROVAL" and jetzt > int(proposal_expires_at):
        return "EXPIRED"
    return gespeichert


def liste_offene_proposals(gate: FreigabeGate, *, jetzt_ts: float | None = None) -> list[dict[str, Any]]:
    """Offene, noch nicht abgelaufene Vorschläge für den Reviewer (ohne Tickets, die gibt es hier noch nicht)."""
    jetzt = int(time.time() if jetzt_ts is None else jetzt_ts)
    with _lese_verbindung(gate) as conn:
        rows = conn.execute(
            """
            SELECT proposal_id, vorschlag_id, mandant_id, agent_id, tool_name, args_json, risiko_json,
                   stufe, validate_only_json, created_at, proposal_expires_at
            FROM (
                SELECT *, ROW_NUMBER() OVER (PARTITION BY agent_id ORDER BY created_at ASC, proposal_id ASC) AS platz_im_agenten
                FROM proposals
                WHERE status = 'PENDING_APPROVAL' AND proposal_expires_at >= ?
            )
            -- Lücke 1 (21.12.): reihum zwischen Agenten, innerhalb eines Agenten der Reihe nach
            ORDER BY platz_im_agenten ASC, created_at ASC, proposal_id ASC
            LIMIT ?
            """,
            (jetzt, MAX_OFFENE_PROPOSALS * max(1, len(gate.erlaubte_mandanten))),  # Liste fasst jede volle Warteschlange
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
            # Karte nur aus Gate-Daten (20.12.): feste Reihenfolge aus dem Werkzeug-Schema, Ziel und Wirkung zuerst
            "karte": baue_karte(r["tool_name"], json.loads(r["args_json"])),
            # Lücke 4 (21.12.): die Oberfläche schickt ihn beim Freigeben mit, das Gate vergleicht
            "display_hash": berechne_display_hash(r["mandant_id"], r["tool_name"], json.loads(r["args_json"]),
                                                  json.loads(r["validate_only_json"])),
            "trockenlauf_anzeige": trockenlauf_anzeige(json.loads(r["validate_only_json"])),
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
    """Status eines Vorschlags für Agent und Reviewer.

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


def liste_ziel_zustaende(gate: FreigabeGate) -> list[dict[str, Any]]:
    """Liest die aktuellen simulierten Zielzustände aus SQLite (strictly read-only)."""
    with _lese_verbindung(gate) as conn:
        rows = conn.execute(
            "SELECT resource_key, mandant_id, state_json, updated_at FROM target_state ORDER BY resource_key ASC"
        ).fetchall()
    return [
        {
            "resource_key": r["resource_key"],
            "mandant_id": r["mandant_id"],
            "state": json.loads(r["state_json"]),
            "updated_at": int(r["updated_at"]),
        }
        for r in rows
    ]


def liste_letzte_entscheidungen(gate: FreigabeGate, *, limit: int = 8, jetzt_ts: float | None = None) -> list[dict[str, Any]]:
    """Liest die jüngsten abgeschlossenen/abgelaufenen Vorschläge (ohne Tickets)."""
    jetzt = int(time.time() if jetzt_ts is None else jetzt_ts)
    with _lese_verbindung(gate) as conn:
        rows = conn.execute(
            """
            SELECT p.proposal_id, p.mandant_id, p.tool_name, p.args_json, p.stufe, p.status,
                   p.created_at, p.proposal_expires_at, a.final_args_json, a.notiz, a.decided_at
            FROM proposals p
            LEFT JOIN approvals a ON a.proposal_id = p.proposal_id
            WHERE p.status != 'PENDING_APPROVAL' OR p.proposal_expires_at < ?
            ORDER BY COALESCE(a.decided_at, p.created_at) DESC, p.proposal_id DESC
            LIMIT ?
            """,
            (jetzt, limit),
        ).fetchall()
    eintraege: list[dict[str, Any]] = []
    for r in rows:
        status = _anzeige_status(str(r["status"]), int(r["proposal_expires_at"]), jetzt)
        args = json.loads(r["final_args_json"]) if r["final_args_json"] else json.loads(r["args_json"])
        eintraege.append(
            {
                "proposal_id": r["proposal_id"],
                "mandant_id": r["mandant_id"],
                "tool_name": r["tool_name"],
                "args": args,
                "stufe": int(r["stufe"]),
                "status": status,
                "notiz": r["notiz"] or "",
                "decided_at": int(r["decided_at"]) if r["decided_at"] is not None else int(r["created_at"]),
            }
        )
    return eintraege


# ---------------------------------------------------------------------------
# Fester Python-Auto-Worker (0 KI nach dem Freigabe-Klick)
# ---------------------------------------------------------------------------

def worker_fuehre_ticket_aus(
    *,
    server_port: int,
    token: str,
    ticket: dict[str, Any],
    final_args: dict[str, Any],
) -> tuple[int, dict[str, Any]]:
    """Uebergibt das frisch erzeugte HMAC-Ticket einmalig an POST /v1/execute."""
    payload = json.dumps(
        {
            "mandant_id": ticket["mandant_id"],
            "tool_name": ticket["tool_name"],
            "args": final_args,
            "ticket": ticket,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        f"http://127.0.0.1:{server_port}/v1/execute",
        data=payload,
        headers={"Content-Type": "application/json; charset=utf-8", "X-Api-Token": token},
        method="POST",
    )
    try:
        with _OHNE_PROXY.open(req, timeout=15.0) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        # Fachliche Abweisung von /v1/execute (z. B. 409 replay_blocked): Code und Grund durchreichen
        try:
            raw = err.read().decode("utf-8")
            return err.code, json.loads(raw) if raw else {"error": "execute_failed"}
        except ValueError:
            return err.code, {"error": "execute_failed", "grund": "Antwort von /v1/execute war kein gültiges JSON."}
    except (urllib.error.URLError, OSError, ValueError) as err:
        # Verbindungsfehler, Timeout oder kaputte Antwort: Fail-Closed mit verstaendlichem JSON statt Absturz
        return 502, {
            "error": "worker_failed",
            "grund": f"Auto-Worker konnte /v1/execute nicht sauber erreichen ({type(err).__name__}).",
        }


def _ereignis_zeile(pfad: str, status_code: int, payload: dict[str, Any]) -> None:
    """Eine ruhige, deutsche Zeile je Ereignis im Terminal (nur Ausgabe, keine Logik, keine Geheimnisse)."""
    if sys.stdout is None:
        return
    farbig = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    def ton(text: str, code: str) -> str:
        return f"\033[{code}m{text}\033[0m" if farbig else text
    zeit = time.strftime("%H:%M:%S")
    if pfad == "/v1/proposals":
        vo = payload.get("validate_only") or {}
        stufe = (payload.get("risiko") or {}).get("stufe", "?")
        ziel = f"{vo.get('alt_budget_eur')} -> {vo.get('neu_budget_eur')} EUR" if "neu_budget_eur" in vo else ""
        if status_code == 202:
            text = f"Vorschlag eingegangen  {payload.get('proposal_id', '')}  {ziel}  Stufe {stufe}, wartet auf Freigabe"
            farbe = "33"
        elif status_code == 200:
            text, farbe = "Vorschlag als Routine freigegeben (Stufe 1)", "32"
        else:
            text, farbe = f"Vorschlag abgewiesen: {payload.get('grund') or payload.get('error', '')}", "31"
    elif pfad == "/v1/live/decide":
        if payload.get("ausgefuehrt"):
            neu = ((payload.get("ausfuehrung") or {}).get("neuer_zustand") or {}).get("daily_budget_eur")
            kette = "Audit-Kette gültig" if (payload.get("kette") or {}).get("gueltig") else "Audit-Kette gebrochen"
            text, farbe = f"Freigegeben und einmal ausgeführt  neues Budget {neu} EUR  {kette}", "32"
        elif (payload.get("entscheidung") or {}).get("status") == "REJECTED":
            text, farbe = "Abgelehnt  Vorschlag dauerhaft gesperrt", "2"
        else:
            grund = (payload.get("entscheidung") or {}).get("grund") or (payload.get("ausfuehrung") or {}).get("grund") or payload.get("grund", "")
            unklar = (payload.get("ausfuehrung") or {}).get("error") == "outcome_unknown"
            text, farbe = f"{'Ausgang unklar' if unklar else 'Nicht ausgeführt'}  {grund}", "31"
    elif pfad == "/v1/execute":
        return  # der Worker-Aufruf steckt schon in der Zeile von /v1/live/decide
    else:
        text, farbe = f"{pfad}  {payload.get('grund') or payload.get('status') or ''}", "2"
    # Werte kommen teils vom Agenten: Steuerzeichen raus, damit niemand das Terminal fernsteuert
    text = re.sub(r"[\x00-\x1f\x7f-\x9f]", "?", str(text))[:200]
    print(f"{ton(zeit, '2')}  {ton(str(status_code), farbe)}  {text}", flush=True)


def _baue_live_html(nonce: str = "") -> str:
    """Schlanke lokale Live-Freigabe-Seite (ohne eingebettete Tokens, ohne Cookies)."""
    return """<!doctype html>
<html lang="de">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Freigabe-Gate, live</title>
  <style nonce="__NONCE__">
    @font-face { font-family: "Inter Tight"; font-style: normal; font-weight: 400; font-display: swap; src: url(/fonts/inter-tight-latin-400-normal.woff2) format("woff2"); }
    @font-face { font-family: "Inter Tight"; font-style: normal; font-weight: 600 700; font-display: swap; src: url(/fonts/inter-tight-latin-600-normal.woff2) format("woff2"); }
    /* Eine Schrift, ein Blau, viel Luft */
    :root { color-scheme: light; --bg:#F7F8FA; --card:#FFFFFF; --line:#E3E7ED; --ink:#141A24; --ink2:#4A5463; --mute:#5F6A79;
      --blau:#173456; --blau-h:#0F2742; --tint:#EDF1F6;
      --ok:#2F6B47; --err:#9E2B25; --err-bg:#FBEFED;
      --sans:"Inter Tight", Inter, system-ui, -apple-system, "Segoe UI", sans-serif; }
    * { box-sizing: border-box; }
    body { margin: 0; font-family: var(--sans); font-size: 15px; line-height: 1.5; background: var(--bg); color: var(--ink); -webkit-font-smoothing: antialiased; }
    main { max-width: 880px; margin: 0 auto; padding: 32px 16px 56px; }
    header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 24px; }
    h1 { font-size: 22px; font-weight: 700; letter-spacing: -0.01em; margin: 0; color: var(--ink); }
    h2 { font-size: 13px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: var(--mute); margin: 32px 0 10px; }
    .card { background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 20px; margin-bottom: 12px; box-shadow: 0 1px 2px rgba(20,26,36,.04); }
    .card h2 { margin-top: 0; }
    .row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
    .between { justify-content: space-between; }
    input[type=password], textarea { width: 100%; min-height: 44px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 8px; font: inherit; background: #fff; color: var(--ink); }
    input:focus-visible, textarea:focus-visible, button:focus-visible { outline: 2px solid var(--blau); outline-offset: 2px; }
    textarea { min-height: 72px; resize: vertical; margin-top: 6px; }
    textarea.fehlt { border-color: var(--err); animation: wackel .32s ease; }
    button { min-height: 44px; border: 1px solid var(--line); border-radius: 8px; padding: 10px 16px; font: inherit; font-weight: 600; cursor: pointer; background: #fff; color: var(--ink2); transition: background .15s, border-color .15s, color .15s; }
    button:hover:not(:disabled) { border-color: var(--ink2); }
    button:disabled { opacity: .5; cursor: progress; }
    .btn-primary, .btn-approve { background: var(--blau); color: #fff; border-color: var(--blau); }
    .btn-primary:hover:not(:disabled), .btn-approve:hover:not(:disabled) { background: var(--blau-h); color: #fff; border-color: var(--blau-h); }
    .btn-reject { color: var(--err); }
    .btn-ghost { }
    .pill { display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px; font-size: 13px; font-weight: 600; white-space: nowrap; background: var(--tint); color: var(--blau); }
    .pill::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
    .pill-ok { color: var(--ok); background: #EEF5F0; }
    .pill-err { color: var(--err); background: var(--err-bg); }
    .pill-warn { }
    .pill-idle { color: var(--mute); background: #F1F3F6; }
    .pill-warn.puls::before { animation: puls 1.4s ease-in-out infinite; }
    .muted { color: var(--mute); font-size: 14px; }
    .mono { font-variant-numeric: tabular-nums; color: var(--ink2); }
    .num { font-variant-numeric: tabular-nums; }
    .diff { display: flex; flex-wrap: wrap; align-items: baseline; gap: 12px; padding: 16px 0; margin: 12px 0; border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); }
    .felder { display: grid; grid-template-columns: max-content 1fr; gap: 8px 16px; padding: 16px 0; margin: 12px 0; border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); }
    .felder dt { color: var(--mute); }
    .felder dd { margin: 0; color: var(--ink); white-space: pre-wrap; overflow-wrap: anywhere; max-height: 9.5em; overflow-y: auto; }
    .felder dt:first-of-type + dd { font-weight: 600; }
    .diff .alt { color: var(--mute); text-decoration: line-through; font-variant-numeric: tabular-nums; }
    .diff .neu { font-size: 28px; font-weight: 700; line-height: 1; color: var(--ink); font-variant-numeric: tabular-nums; }
    /* Klebt oben, damit die Rückmeldung auch bei einer Karte weiter unten zu sehen ist */
    .banner { position: sticky; top: 12px; z-index: 5; padding: 12px 16px; border-radius: 10px; margin-bottom: 14px; font-weight: 600; display: none; border: 1px solid var(--line); background: var(--card); }
    .banner.ok { display: block; color: var(--ok); border-color: currentColor; background: #EEF5F0; animation: blitz .9s ease; }
    .banner.err { display: block; color: var(--err); border-color: currentColor; background: var(--err-bg); animation: blitz .9s ease; }
    .banner.info { display: block; color: var(--ink2); }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px; }
    table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
    th { text-align: left; font-size: 12px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: var(--mute); padding: 0 0 8px; border-bottom: 1px solid var(--line); }
    td { padding: 12px 0; border-bottom: 1px solid var(--line); vertical-align: middle; }
    tr:last-child td { border-bottom: 0; }
    td.r, th.r { text-align: right; }
    td.wert { font-weight: 600; font-size: 15px !important; }
    td .tag { font-weight: 600; }
    .demo-marke { display: inline-block; padding: 0 7px; border: 1px dashed currentColor; border-radius: 6px; font-size: 14px; font-weight: 400; color: #475569; white-space: nowrap; }
    footer { margin-top: 40px; font-size: 13px; color: var(--mute); }
    tr.frisch td { animation: frisch 2.4s ease; }
    .karte-neu { animation: rein .45s ease, frischkarte 2.4s ease; }
    .karte-weg { animation: raus .35s ease forwards; }
    .leer { text-align: center; padding: 28px 18px; }
    .leer .gross { font-size: 17px; font-weight: 600; color: var(--ink); }
    @keyframes puls { 50% { opacity: .25; } }
    @keyframes blitz { 0% { transform: scale(.985); } 100% { transform: none; } }
    @keyframes frisch { 0%,30% { background: var(--tint); } 100% { background: transparent; } }
    @keyframes frischkarte { 0%,30% { box-shadow: 0 0 0 3px #C9D4E2; } 100% { box-shadow: none; } }
    @keyframes rein { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
    @keyframes raus { to { opacity: 0; transform: translateY(-6px); } }
    @keyframes wackel { 25% { transform: translateX(-4px); } 75% { transform: translateX(4px); } }
    @media (prefers-reduced-motion: reduce) { *, *::before { animation: none !important; transition: none !important; } }
  </style>
</head>
<body>
<main>
  <header>
    <div>
      <h1>Freigabe-Gate</h1>
      <div class="muted">Lokal auf 127.0.0.1. Vorschläge prüfen, begründet freigeben, einmal ausführen.</div>
    </div>
    <div class="row">
      <span id="audit-pill" class="pill pill-idle" title="Prüfung der hash-verketteten Audit-Kette">Nicht verbunden</span>
      <button id="refresh-btn" class="btn-ghost" type="button">Aktualisieren</button>
    </div>
  </header>

  <section class="card" id="auth-card">
    <div class="row between">
      <strong id="auth-titel">Reviewer-Token</strong>
      <button id="logout-btn" class="btn-ghost" type="button" style="display:none">Abmelden</button>
    </div>
    <div class="muted" id="auth-hinweis" style="margin-top:4px">Liegt im sessionStorage dieses Tabs und übersteht ein Neuladen. Kein Cookie.</div>
    <form id="token-form" class="row" style="margin-top:10px">
      <div style="flex:1 1 280px"><input id="token-input" type="password" autocomplete="off" aria-label="Reviewer-Token" placeholder="Reviewer-Token eingeben" /></div>
      <button class="btn-primary" type="submit">Verbinden</button>
    </form>
  </section>

  <div id="banner" class="banner" role="status" aria-live="polite"></div>

  <section id="live-area" style="display:none">
    <h2>Offene Vorschläge (<span class="num" id="open-count">0</span>)</h2>
    <div id="proposals-list"></div>
    <div id="haengend-list"></div>

    <div class="grid">
      <div class="card"><h2>Zielsystem (simuliert)</h2>
        <table><thead><tr><th>Kampagne</th><th class="r">Budget/Tag</th></tr></thead><tbody id="targets-list"></tbody></table></div>
      <div class="card"><h2>Letzte Entscheidungen</h2>
        <table><thead><tr><th>Status</th><th>Vorschlag</th><th class="r">Budget</th></tr></thead><tbody id="recent-list"></tbody></table></div>
    </div>
  </section>
  <footer>Freigabe-Cockpit</footer>
</main>

<script nonce="__NONCE__">
(() => {
  const STORAGE_KEY = "freigabe_reviewer_token";
  let token = sessionStorage.getItem(STORAGE_KEY) || "";
  let timerId = null;
  const notizen = new Map();
  const beschaeftigt = new Set();
  const STATUS_TEXT = { EXECUTED: "Ausgeführt", REJECTED: "Abgelehnt", EXPIRED: "Abgelaufen", APPROVED: "Freigegeben",
    AUTO_APPROVED: "Routine", EXECUTING: "Läuft", OUTCOME_UNKNOWN: "Ausgang unklar", FAILED_DEFINITE: "Fehlgeschlagen",
    RECONCILED_OK: "Ausgeführt, geprüft", RECONCILED_NOT_EXECUTED: "Nicht ausgeführt, geprüft", ESCALATED_MANUAL: "Mensch klärt" };
  const bekannteBudgets = new Map();
  const bekannteEntscheidungen = new Set();
  let ersterLauf = true;

  const $ = (id) => document.getElementById(id);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }[c]));

  // Die Mandanten der Demo sind erfunden, das steht an jeder Stelle, an der ihr Name steht
  const ERFUNDEN = new Set(["alpenblick-hotel", "bergwerk-sport"]);
  const marke = (m) => (ERFUNDEN.has(m) ? ' <span class="demo-marke" title="Erfundener Demo-Mandant, erfundene Zahlen">Demo</span>' : "");

  function zeigeBanner(text, art) {
    const el = $("banner");
    el.className = "banner";
    void el.offsetWidth; // Animation bei gleichem Zustand neu starten
    el.textContent = text;
    el.className = "banner " + (art === true ? "ok" : art === false ? "err" : art);
  }

  function formatZeit(ts) {
    if (!ts) return "-";
    return new Date(ts * 1000).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
  }

  async function api(pfad, optionen = {}) {
    try {
      const res = await fetch(pfad, {
        ...optionen,
        headers: { "Content-Type": "application/json", "X-Api-Token": token, ...(optionen.headers || {}) },
      });
      const daten = await res.json().catch(() => ({}));
      return { status: res.status, daten };
    } catch (err) {
      return { status: 0, daten: { grund: "Gate nicht erreichbar. Läuft gate_server.py noch?" } };
    }
  }

  function baueKarte(p) {
    const card = document.createElement("div");
    card.className = ersterLauf ? "card" : "card karte-neu";
    card.dataset.proposalId = p.proposal_id;
    card.dataset.displayHash = p.display_hash || "";  // Hash genau dieser gezeichneten Karte
    // Nur was im display_hash steckt: alt, neu und die Änderung als fertiger Text vom Gate
    const vo = p.trockenlauf_anzeige;
    const diffHtml = vo
      ? `<span class="mono">${esc(p.args?.campaign_id || "")}</span><span class="alt">${esc(vo.alt_budget_eur)} EUR</span><span aria-hidden="true">&rarr;</span><span class="neu">${esc(vo.neu_budget_eur)} EUR</span><span class="muted num">${esc(vo.aenderung_text)}</span>`
      : null;
    const felderHtml = (p.karte || []).map((f) => `<dt>${esc(f.label)}</dt><dd>${esc(f.wert)}</dd>`).join("");

    card.innerHTML = `
      <div class="row between">
        <div><strong>${esc(p.mandant_id)}</strong>${marke(p.mandant_id)} <span class="muted">schlägt vor:</span> <span class="mono">${esc(p.tool_name)}</span></div>
        <span class="pill pill-warn puls">Wartet auf dich, Stufe ${esc(p.stufe)}</span>
      </div>
      ${diffHtml ? `<div class="diff">${diffHtml}</div>` : `<dl class="felder">${felderHtml}</dl>`}
      <div class="muted">Vorschlag <span class="mono">${esc(p.proposal_id)}</span>, Agent <span class="mono">${esc(p.agent_id)}</span>, gültig bis ${esc(formatZeit(p.proposal_expires_at))} Uhr</div>
      <label class="muted" for="notiz-${esc(p.proposal_id)}" style="display:block;margin-top:12px">${Number(p.stufe) >= 3 ? "Begründung (Pflicht bei Stufe 3)" : "Begründung (optional)"}</label>
      <textarea id="notiz-${esc(p.proposal_id)}" placeholder="Warum ist das in Ordnung?"></textarea>
      <div class="row" style="margin-top:12px">
        <button type="button" class="btn-approve" data-act="approve">Freigeben und ausführen</button>
        <button type="button" class="btn-reject" data-act="reject">Ablehnen</button>
      </div>
    `;
    const ta = card.querySelector("textarea");
    ta.value = notizen.get(p.proposal_id) || "";
    ta.addEventListener("input", () => { notizen.set(p.proposal_id, ta.value); ta.classList.remove("fehlt"); });
    card.querySelectorAll("button[data-act]").forEach((btn) => {
      btn.addEventListener("click", () => entscheide(p.proposal_id, btn.dataset.act, card, btn, Number(p.stufe)));
    });
    return card;
  }

  function renderOffene(proposals) {
    $("open-count").textContent = String(proposals.length);
    const list = $("proposals-list");
    if (!proposals.length) {
      if (!list.querySelector(".leer")) {
        list.innerHTML = '<div class="card leer"><div class="gross">Alles erledigt.</div><div class="muted">Schlägt der Agent etwas vor, erscheint es hier ohne Neuladen.</div></div>';
      }
      return;
    }
    list.querySelector(".leer")?.remove();
    const neueIds = new Set(proposals.map((p) => p.proposal_id));
    Array.from(list.children).forEach((el) => {
      if (!el.dataset?.proposalId || !neueIds.has(el.dataset.proposalId)) el.remove();
    });
    const vorhanden = new Map(Array.from(list.children).map((el) => [el.dataset.proposalId, el]));
    proposals.forEach((p) => {
      if (!vorhanden.has(p.proposal_id)) list.appendChild(baueKarte(p));
    });
  }

  function renderZiele(targets) {
    $("targets-list").innerHTML = targets.map((t) => {
      const s = t.state || {};
      const key = `${t.mandant_id}/${s.campaign_id || t.resource_key}`;
      const wert = `${s.daily_budget_eur} ${s.currency || "EUR"}`;
      const frisch = !ersterLauf && bekannteBudgets.has(key) && bekannteBudgets.get(key) !== wert;
      bekannteBudgets.set(key, wert);
      return `<tr class="${frisch ? "frisch" : ""}"><td><span class="tag">${esc(t.mandant_id)}</span>${marke(t.mandant_id)}<br><span class="mono muted">${esc(s.campaign_id || t.resource_key)}</span></td><td class="r wert num">${esc(wert)}</td></tr>`;
    }).join("") || '<tr><td colspan="2" class="muted">Keine Einträge.</td></tr>';
  }

  function renderLetzte(items) {
    $("recent-list").innerHTML = items.map((r) => {
      const cls = r.status === "EXECUTED" ? "pill-ok" : (r.status === "REJECTED" || r.status === "EXPIRED" ? "pill-err" : "pill-warn");
      const val = r.args?.daily_budget_eur !== undefined ? `${esc(r.args.daily_budget_eur)} EUR` : "";
      const k = r.proposal_id + ":" + r.status;
      const frisch = !ersterLauf && !bekannteEntscheidungen.has(k);
      bekannteEntscheidungen.add(k);
      return `<tr class="${frisch ? "frisch" : ""}"><td><span class="pill ${cls}" title="${esc(r.status)}">${esc(STATUS_TEXT[r.status] || r.status)}</span></td><td class="mono">${esc(r.proposal_id)}</td><td class="r wert num">${val}</td></tr>`;
    }).join("") || '<tr><td colspan="3" class="muted">Noch keine Entscheidungen.</td></tr>';
  }

  function renderHaengend(items) {
    const list = $("haengend-list");
    list.innerHTML = "";
    items.forEach((h) => {
      const card = document.createElement("div");
      card.className = "card";
      card.style.borderColor = "var(--err)";
      card.innerHTML = `<div class="row between"><div><strong>${esc(h.mandant_id)}</strong>${marke(h.mandant_id)} <span class="muted">freigegeben, aber nicht ausgeführt</span></div><span class="pill pill-err">Hängt</span></div>
        <div class="muted" style="margin:8px 0 12px">Vorschlag ${esc(h.proposal_id)}. Der Worker hat das Ziel nicht erreicht.</div>
        <div class="row"><button type="button" class="btn-approve" data-h="retry">Erneut ausführen</button><button type="button" class="btn-reject" data-h="discard">Verwerfen</button></div>`;
      const b = card.querySelector('[data-h="retry"]');
      const v = card.querySelector('[data-h="discard"]');
      v.addEventListener("click", async () => {
        v.disabled = true; b.disabled = true;
        const { status, daten } = await api("/v1/live/discard", { method: "POST", body: JSON.stringify({ proposal_id: h.proposal_id }) });
        zeigeBanner(status === 200 ? "Verworfen. Der Agent muss neu vorschlagen." : `Nicht verworfen: ${daten.grund || "HTTP " + status}`, status === 200 ? "info" : false);
        await ladeAlles();
      });
      b.addEventListener("click", async () => {
        b.disabled = true; b.textContent = "Wird ausgeführt …";
        const { status, daten } = await api("/v1/live/retry", { method: "POST", body: JSON.stringify({ proposal_id: h.proposal_id }) });
        if (status === 200 && daten.ausgefuehrt) zeigeBanner("Ausgeführt im zweiten Anlauf.", true);
        else { zeigeBanner(`Nicht ausgeführt: ${daten.ausfuehrung?.grund || daten.grund || "HTTP " + status}`, false); b.disabled = false; b.textContent = "Erneut ausführen"; }
        await ladeAlles();
      });
      list.appendChild(card);
    });
  }

  async function ladeAlles() {
    if (!token) return;
    const { status, daten } = await api("/v1/live/overview");
    if (status === 401 || status === 403) {
      sessionStorage.removeItem(STORAGE_KEY);
      token = "";
      aktualisiereAuthUI();
      zeigeBanner(daten.grund || "Token abgelehnt.", false);
      return;
    }
    if (status !== 200) {
      zeigeBanner(daten.grund || "Live-Ansicht konnte nicht laden.", false);
      return;
    }
    const kette = daten.kette || {};
    const pill = $("audit-pill");
    pill.textContent = kette.gueltig ? `Audit-Kette gültig (${kette.eintraege || 0})` : "Audit-Kette gebrochen";
    pill.className = "pill " + (kette.gueltig ? "pill-ok" : "pill-err");

    renderOffene(daten.proposals || []);
    renderZiele(daten.ziel_zustaende || []);
    renderLetzte(daten.letzte || []);
    renderHaengend(daten.haengend || []);
    ersterLauf = false;
  }

  async function entscheide(proposalId, decision, card, btn, stufe) {
    if (beschaeftigt.has(proposalId)) return;
    const notiz = (notizen.get(proposalId) || "").trim();
    const ta = card.querySelector("textarea");
    if (decision === "approve" && stufe >= 3 && notiz.length < 5) {
      // Sofortige Rückmeldung ohne Server-Rundweg; das Gate prüft trotzdem selbst
      ta.classList.remove("fehlt"); void ta.offsetWidth; ta.classList.add("fehlt");
      ta.focus();
      zeigeBanner("Bitte zuerst eine kurze Begründung eintragen (mindestens 5 Zeichen).", false);
      return;
    }
    beschaeftigt.add(proposalId);
    const buttons = card.querySelectorAll("button[data-act]");
    buttons.forEach((b) => { b.disabled = true; });
    const alterText = btn.textContent;
    btn.textContent = decision === "approve" ? "Wird ausgeführt …" : "Wird abgelehnt …";
    try {
      const { status, daten } = await api("/v1/live/decide", {
        method: "POST",
        body: JSON.stringify({ proposal_id: proposalId, decision, notiz, display_hash: card.dataset.displayHash }),
      });
      if (status === 200 && daten.ausgefuehrt) {
        const neu = daten.ausfuehrung?.neuer_zustand?.daily_budget_eur;
        const ketteOk = daten.kette?.gueltig ? "Audit-Kette gültig" : "Audit-Kette gebrochen";
        notizen.delete(proposalId);
        card.classList.add("karte-weg");
        zeigeBanner(`Ausgeführt${neu !== undefined ? `: neues Budget ${neu} EUR` : ""}. ${ketteOk}.`, true);
      } else if (status === 200 && daten.entscheidung?.status === "REJECTED") {
        notizen.delete(proposalId);
        card.classList.add("karte-weg");
        zeigeBanner(`Abgelehnt. Derselbe Vorschlag ist ab jetzt gesperrt.`, "info");
      } else {
        const grund = daten.entscheidung?.grund || daten.ausfuehrung?.grund || daten.grund || `HTTP ${status}`;
        const unklar = daten.ausfuehrung?.error === "outcome_unknown";
        zeigeBanner(`${unklar ? "Ausgang unklar" : "Nicht ausgeführt"}: ${grund}`, false);
        // Senior-Review W6: Karte bleibt bedienbar, solange der Vorschlag noch offen gelistet ist
        buttons.forEach((b) => { b.disabled = false; });
        btn.textContent = alterText;
      }
      await ladeAlles();
    } finally {
      beschaeftigt.delete(proposalId);
    }
  }

  function aktualisiereAuthUI() {
    const aktiv = Boolean(token);
    $("live-area").style.display = aktiv ? "block" : "none";
    $("token-form").style.display = aktiv ? "none" : "flex";
    $("logout-btn").style.display = aktiv ? "inline-block" : "none";
    $("auth-titel").textContent = aktiv ? "Verbunden als Reviewer" : "Reviewer-Token";
    if (!aktiv) {
      $("audit-pill").textContent = "Nicht verbunden";
      $("audit-pill").className = "pill pill-idle";
      if (timerId) { clearInterval(timerId); timerId = null; }
    } else if (!timerId) {
      timerId = setInterval(ladeAlles, 2000);
    }
  }

  $("token-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const val = $("token-input").value.trim();
    if (!val) { $("token-input").focus(); return; }
    token = val;
    sessionStorage.setItem(STORAGE_KEY, token);
    $("token-input").value = "";
    $("banner").className = "banner";
    ersterLauf = true;
    aktualisiereAuthUI();
    await ladeAlles();
  });

  $("logout-btn").addEventListener("click", () => {
    sessionStorage.removeItem(STORAGE_KEY);
    token = "";
    $("banner").className = "banner";
    aktualisiereAuthUI();
  });

  $("refresh-btn").addEventListener("click", async () => {
    const b = $("refresh-btn");
    b.disabled = true;
    await ladeAlles();
    setTimeout(() => { b.disabled = false; }, 300);
  });
  aktualisiereAuthUI();
  if (token) ladeAlles();
})();
</script>
</body>
</html>
"""


def erstelle_server(gate: FreigabeGate, host: str = "127.0.0.1", port: int = 8787) -> ThreadingHTTPServer:
    """Erstellt einen ThreadingHTTPServer, der direkt mit dem übergebenen FreigabeGate spricht."""

    class GateHandler(BaseHTTPRequestHandler):
        # Fund G (21.12.): Zeitlimit je Verbindung. Eine Anfrage, die weniger Bytes schickt als angekündigt, hält keinen Thread fest.
        timeout = 10
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Ruhige Ausgabe bei automatisierten Durchlaeufen
            if os.environ.get("GATE_VERBOSE") == "1":
                super().log_message(format, *args)

        def _sende_html(self, status_code: int, html: str, csp: str | None = None) -> None:
            raw = html.encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            if csp:
                self.send_header("Content-Security-Policy", csp)  # Senior-Review n4: zweite Linie hinter esc()
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _sende_json(self, status_code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            if getattr(self.server, "ereignis_log", False) and self.command == "POST":
                try:
                    _ereignis_zeile(self.path, status_code, payload)
                except Exception:  # noqa: BLE001  Anzeige darf die Antwort nie stören
                    pass

        def _lese_json_body(self) -> tuple[dict[str, Any] | None, str | None]:
            try:
                laenge = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return None, "Ungültiger Content-Length-Header."
            if laenge < 0 or laenge > MAX_BODY_BYTES:
                return None, "Request-Body überschreitet die zulässige Größe."
            if laenge == 0:
                return {}, None
            try:
                raw = self.rfile.read(laenge)
            except (TimeoutError, OSError):
                self.close_connection = True
                return None, "Request-Body kam nicht vollständig (Zeitlimit)."
            if len(raw) != laenge:
                return None, "Request-Body kürzer als Content-Length."
            try:
                daten = json.loads(raw.decode("utf-8"))
                json.dumps(daten, ensure_ascii=False).encode("utf-8")  # halbe Surrogate lassen sich nicht speichern
            except (ValueError, RecursionError):
                return None, "Ungültiges JSON im Request-Body."
            if not isinstance(daten, dict):
                return None, "Request-Body muss ein JSON-Objekt sein."
            return daten, None

        def _rolle_oder_abweisen(self, *, event_prefix: str, pfad: str, erlaubte_rollen: tuple[str, ...], grund: str) -> tuple[str, str] | None:
            """401 ohne/mit ungültigem Token, 403 bei falscher Rolle; beides landet im Audit-Log."""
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
            try:
                self._do_get()
            except Exception as err:  # noqa: BLE001  Senior-Review n3: auch GET antwortet immer
                try:
                    gate._log_audit(
                        event="http.internal_error",
                        status_code=500,
                        akteur_rolle="unbekannt",
                        akteur_id="unbekannt",
                        details={"pfad": urlsplit(self.path).path, "grund": type(err).__name__},
                    )
                finally:
                    self._sende_json(500, {"error": "internal_error", "grund": "Interner Fehler."})

        def _do_get(self) -> None:
            pfad = urlsplit(self.path).path
            if not self._herkunft_ok(json_pflicht=False):
                return
            if pfad == "/live":
                nonce = secrets.token_urlsafe(16)
                self._sende_html(
                    200,
                    _baue_live_html().replace("__NONCE__", nonce),
                    csp=(
                        f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; "
                        "font-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
                    ),
                )
                return
            if pfad.startswith("/fonts/") and pfad[len("/fonts/"):] in SCHRIFTEN:
                # Feste Liste, kein Pfad aus der Anfrage erreicht das Dateisystem
                raw = (SCHRIFT_ORDNER / pfad[len("/fonts/"):]).read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "font/woff2")
                self.send_header("Cache-Control", "max-age=86400")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if pfad == "/v1/live/overview":
                if not self._rolle_oder_abweisen(
                    event_prefix="live.overview",
                    pfad=pfad,
                    erlaubte_rollen=("reviewer",),
                    grund="Live-Übersicht erfordert ein gültiges Reviewer-Token.",
                ):
                    return
                gate.verwerfe_abgelaufene_freigaben()
                self._sende_json(
                    200,
                    {
                        "proposals": liste_offene_proposals(gate),
                        "ziel_zustaende": liste_ziel_zustaende(gate),
                        "letzte": liste_letzte_entscheidungen(gate),
                        "haengend": liste_haengende_freigaben(gate),
                        "kette": gate.pruefe_audit_kette(),
                    },
                )
                return
            if pfad == "/v1/proposals":
                if not self._rolle_oder_abweisen(
                    event_prefix="proposals.list",
                    pfad=pfad,
                    erlaubte_rollen=("reviewer",),
                    grund="Liste offener Vorschläge erfordert ein gültiges Reviewer-Token.",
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
                    grund="Status-Abfrage erfordert ein gültiges Agent- oder Reviewer-Token.",
                ):
                    return
                proposal_id = status_match.group(1)
                status = lese_proposal_status(gate, proposal_id)
                if status is None:
                    self._sende_json(404, {"error": "not_found", "grund": f"Proposal '{proposal_id}' nicht gefunden."})
                    return
                self._sende_json(200, status)
                return
            if pfad == "/v1/not-aus":
                if self._rolle_oder_abweisen(event_prefix="not_aus.status", pfad=pfad, erlaubte_rollen=("reviewer", "executor", "agent"),
                                             grund="Not-Aus-Status nur mit gültigem Token."):
                    self._sende_json(200, gate.not_aus_status())
                return
            if pfad == "/health":
                self._sende_json(200, {"status": "ok", "service": "freigabe-gate"})
                return
            if pfad == "/v1/audit":
                # Senior-Review k3: gleiche Rollenprüfung wie überall (Agent bekommt 403, nicht 401)
                if not self._rolle_oder_abweisen(
                    event_prefix="audit",
                    pfad=pfad,
                    erlaubte_rollen=("reviewer",),
                    grund="Audit-Log erfordert ein gültiges Reviewer-Token.",
                ):
                    return
                self._sende_json(200, {"eintraege": gate.lese_audit_log(), "kette": gate.pruefe_audit_kette()})
                return
            self._sende_json(404, {"error": "not_found"})

        def _herkunft_ok(self, *, json_pflicht: bool = True) -> bool:
            """Senior-Review W8: nur JSON, nur Loopback-Host, kein fremder Browser-Origin (CSRF, DNS-Rebinding).
            Punkt 6 (20.12.): Host und Origin gelten auch für GET. Nur die JSON-Pflicht bleibt bei POST."""
            port = self.server.server_address[1]
            erlaubt = {f"127.0.0.1:{port}", f"localhost:{port}"}
            if (self.headers.get("Host") or "").lower() not in erlaubt:
                self._sende_json(403, {"error": "host_not_allowed", "grund": "Nur lokale Aufrufe über 127.0.0.1 oder localhost."})
                return False
            origin = self.headers.get("Origin")
            if origin and origin.lower() not in {f"http://{h}" for h in erlaubt}:
                self._sende_json(403, {"error": "origin_not_allowed", "grund": "Fremde Webseiten dürfen das Gate nicht aufrufen."})
                return False
            if json_pflicht and (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
                self._sende_json(415, {"error": "unsupported_media_type", "grund": "Nur Content-Type application/json."})
                return False
            return True

        def do_POST(self) -> None:  # noqa: N802
            try:
                self._do_post()
            except Exception as err:  # noqa: BLE001  Senior-Review k1: immer eine Antwort, immer ein Audit-Eintrag
                try:
                    gate._log_audit(
                        event="http.internal_error",
                        status_code=500,
                        akteur_rolle="unbekannt",
                        akteur_id="unbekannt",
                        details={"pfad": urlsplit(self.path).path, "grund": type(err).__name__},
                    )
                finally:
                    self._sende_json(500, {"error": "internal_error", "grund": "Interner Fehler. Nichts wurde ausgeführt."})

        def _do_post(self) -> None:
            pfad = urlsplit(self.path).path
            if not self._herkunft_ok():
                return
            token = self.headers.get("X-Api-Token")
            daten, fehler = self._lese_json_body()
            if fehler or daten is None:
                akteur = gate.identifiziere_akteur(token)
                gate._log_audit(
                    event="http.invalid_json",
                    status_code=400,
                    akteur_rolle=akteur[0] if akteur else "unbekannt",
                    akteur_id=akteur[1] if akteur else "unbekannt",
                    details={"pfad": pfad, "grund": fehler or "Ungültiger Request-Body."},
                )
                self._sende_json(400, {"error": "invalid_json", "grund": fehler})
                return

            if pfad == "/v1/live/discard":
                # Hängende Freigabe vom Reviewer verwerfen (Senior-Review R3)
                live_akteur = self._rolle_oder_abweisen(
                    event_prefix="live.discard",
                    pfad=pfad,
                    erlaubte_rollen=("reviewer",),
                    grund="Verwerfen erfordert ein gültiges Reviewer-Token.",
                )
                if not live_akteur:
                    return
                proposal_id = str(daten.get("proposal_id", "")).strip()
                weg = (
                    gate.verwerfe_abgelaufene_freigaben(nur_id=proposal_id, sofort=True, akteur=live_akteur)
                    if re.match(r"^[a-zA-Z0-9_-]{1,64}$", proposal_id) else []
                )
                if not weg:
                    self._sende_json(409, {"error": "nothing_to_discard", "grund": "Keine hängende Freigabe mit dieser ID."})
                    return
                # Fund F2: eigener Eintrag wie bei live.retry, mit dem Menschen, der verworfen hat
                gate._log_audit(
                    event="live.discard",
                    status_code=200,
                    akteur_rolle=live_akteur[0],
                    akteur_id=live_akteur[1],
                    details={"proposal_id": proposal_id, "pfad": pfad, "grund": "verworfen"},
                )
                self._sende_json(200, {"verworfen": weg})
                return

            if pfad == "/v1/live/retry":
                # Senior-Review W5: hängende Freigabe erneut ausführen (Ticket bleibt serverseitig)
                live_akteur = self._rolle_oder_abweisen(
                    event_prefix="live.retry",
                    pfad=pfad,
                    erlaubte_rollen=("reviewer",),
                    grund="Erneutes Ausführen erfordert ein gültiges Reviewer-Token.",
                )
                if not live_akteur:
                    return
                proposal_id = str(daten.get("proposal_id", "")).strip()
                gefunden = lese_freigabe_ticket(gate, proposal_id) if re.match(r"^[a-zA-Z0-9_-]{1,64}$", proposal_id) else None
                gate.verwerfe_abgelaufene_freigaben()
                gefunden = lese_freigabe_ticket(gate, proposal_id) if gefunden else None
                if not gefunden:
                    self._sende_json(409, {"error": "nothing_to_retry", "grund": "Keine hängende Freigabe mit dieser ID."})
                    return
                ticket, final_args = gefunden
                exec_code, exec_res = worker_fuehre_ticket_aus(
                    server_port=int(self.server.server_address[1]), token=gate.executor_token, ticket=ticket, final_args=final_args
                )
                gate._log_audit(
                    event="live.retry",
                    status_code=exec_code,
                    akteur_rolle=live_akteur[0],
                    akteur_id=live_akteur[1],
                    details={"proposal_id": proposal_id, "pfad": pfad},
                )
                self._sende_json(exec_code, {"ausfuehrung": exec_res, "ausgefuehrt": exec_code == 200, "kette": gate.pruefe_audit_kette()})
                return

            if pfad == "/v1/live/decide":
                # Erst Rolle pruefen (401/403 inkl. Audit), dann erst das Format der ID
                live_akteur = self._rolle_oder_abweisen(
                    event_prefix="live.decide",
                    pfad=pfad,
                    erlaubte_rollen=("reviewer",),
                    grund="Live-Freigabe erfordert ein gültiges Reviewer-Token.",
                )
                if not live_akteur:
                    return
                proposal_id = str(daten.get("proposal_id", "")).strip()
                if not re.match(r"^[a-zA-Z0-9_-]{1,64}$", proposal_id):
                    self._sende_json(400, {"error": "bad_request", "grund": "Ungültige proposal_id."})
                    return
                code, decide_res = gate.entscheide_proposal(token, proposal_id, daten)
                if code != 200 or decide_res.get("status") != "APPROVED" or not decide_res.get("ticket"):
                    self._sende_json(
                        code,
                        {
                            "entscheidung": decide_res,
                            "ausgefuehrt": False,
                            "kette": gate.pruefe_audit_kette(),
                        },
                    )
                    return
                # Fester, deterministischer Python-Worker fuehrt das versiegelte Ticket 1x ueber POST /v1/execute aus
                server_port = int(self.server.server_address[1])
                exec_code, exec_res = worker_fuehre_ticket_aus(
                    server_port=server_port,
                    token=gate.executor_token,  # Lücke 3: der Worker hat ein eigenes Token, nicht das des Reviewers
                    ticket=decide_res["ticket"],
                    final_args=decide_res["final_args"],
                )
                if exec_res.get("error") == "worker_failed":
                    gate._log_audit(
                        event="live.worker_failed",
                        status_code=exec_code,
                        akteur_rolle=live_akteur[0],
                        akteur_id=live_akteur[1],
                        details={"proposal_id": proposal_id, "pfad": pfad, "grund": exec_res.get("grund", "")},
                    )
                    # Status neu lesen: vielleicht hat execute trotz Timeout committet (Senior-Review W5)
                    nachher = lese_proposal_status(gate, proposal_id) or {}
                    if nachher.get("status") == "EXECUTED":
                        exec_code, exec_res = 200, {"status": "EXECUTED", "proposal_id": proposal_id, "neuer_zustand": {"daily_budget_eur": (nachher.get("freigegebene_args") or {}).get("daily_budget_eur")}, "nachgelesen": True}
                    else:
                        exec_res["erneut_moeglich"] = True
                self._sende_json(
                    exec_code,
                    {
                        "entscheidung": {
                            "status": decide_res["status"],
                            "editiert": decide_res.get("editiert", False),
                            "final_args": decide_res.get("final_args"),
                        },
                        "ausfuehrung": exec_res,
                        "ausgefuehrt": exec_code == 200,
                        "kette": gate.pruefe_audit_kette(),
                    },
                )
                return

            if pfad == "/v1/proposals":
                code, res = gate.erstelle_proposal(token, daten)
                self._sende_json(code, res)
                return

            match = DECIDE_PATTERN.match(pfad)
            if match:
                proposal_id = match.group(1)
                code, res = gate.entscheide_proposal(token, proposal_id, daten)
                self._sende_json(code, res)
                return

            if pfad == "/v1/execute":
                code, res = gate.fuehre_aus(token, daten)
                self._sende_json(code, res)
                return

            # Punkt 7 (20.12.): Lese-Abgleich und Klärung eines eskalierten Vorgangs über HTTP, nur Reviewer
            if pfad == "/v1/reconcile":
                code, res = gate.gleiche_ab(token, str(daten.get("proposal_id", "")))
                self._sende_json(code, res)
                return

            # Not-Aus (21.12.): nur Reviewer, mit Grund. Der MCP-Proxy hält nur das Agent-Token und bietet ihn nicht an.
            if pfad == "/v1/not-aus":
                aktion = str(daten.get("aktion", "")).strip().lower()
                if aktion not in ("ausloesen", "aufheben"):
                    # Erst Rolle prüfen (401/403 inkl. Audit), dann erst die Aktion (Gegenaudit 22.12.)
                    if self._rolle_oder_abweisen(event_prefix="not_aus", pfad=pfad, erlaubte_rollen=("reviewer",),
                                                 grund="Not-Aus nur mit Reviewer-Token."):
                        self._sende_json(400, {"error": "bad_request", "grund": "aktion muss 'ausloesen' oder 'aufheben' sein."})
                    return
                setze = gate.loese_not_aus if aktion == "ausloesen" else gate.hebe_not_aus_auf
                code, res = setze(token, str(daten.get("grund", "")))
                self._sende_json(code, res)
                return

            if pfad == "/v1/resolve":
                code, res = gate.klaere_manuell(token, str(daten.get("proposal_id", "")), str(daten.get("ergebnis", "")),
                                                str(daten.get("notiz", "")))
                self._sende_json(code, res)
                return

            self._sende_json(404, {"error": "not_found"})

    class GateHTTPServer(ThreadingHTTPServer):
        ereignis_log = False  # nur main() schaltet die ruhige Ereigniszeile fürs Terminal ein
        request_queue_size = 128
        allow_reuse_address = True

    return GateHTTPServer((host, port), GateHandler)


def main() -> None:
    # Fund C (21.12.): ohne eigene Tokens kein stiller Start mit den öffentlichen Demo-Tokens. Für die Demo GATE_DEMO=1 setzen.
    fehlend = [k for k in ("GATE_AGENT_TOKEN", "GATE_REVIEWER_TOKEN", "GATE_EXECUTOR_TOKEN", "GATE_HMAC_SECRET", "GATE_AUDIT_SECRET")
               if not os.environ.get(k)]
    if fehlend and os.environ.get("GATE_DEMO") != "1":
        print("Gate startet nicht: " + ", ".join(fehlend) + " fehlt. Für die lokale Demo mit öffentlichen Tokens GATE_DEMO=1 setzen.",
              file=sys.stderr)
        sys.exit(2)
    basis = Path(os.environ.get("GATE_DATEN") or Path(__file__).resolve().parent / "data")
    gate = FreigabeGate(
        db_pfad=basis / "gate_demo.sqlite",
        audit_pfad=basis / "audit.jsonl",
        agent_token=os.environ.get("GATE_AGENT_TOKEN") or DEMO_AGENT_TOKEN,
        reviewer_token=os.environ.get("GATE_REVIEWER_TOKEN") or DEMO_REVIEWER_TOKEN,
        executor_token=os.environ.get("GATE_EXECUTOR_TOKEN") or DEMO_EXECUTOR_TOKEN,
        hmac_secret=os.environ.get("GATE_HMAC_SECRET") or DEMO_HMAC_SECRET,
        audit_secret=os.environ.get("GATE_AUDIT_SECRET") or DEMO_AUDIT_SECRET,
    )
    if not all(os.environ.get(k) for k in ("GATE_AGENT_TOKEN", "GATE_REVIEWER_TOKEN", "GATE_EXECUTOR_TOKEN", "GATE_HMAC_SECRET", "GATE_AUDIT_SECRET")):
        print("Hinweis: öffentliche Demo-Tokens aktiv. Für echten Betrieb alle fünf Variablen setzen: GATE_AGENT_TOKEN, GATE_REVIEWER_TOKEN, GATE_EXECUTOR_TOKEN, GATE_HMAC_SECRET, GATE_AUDIT_SECRET.", file=sys.stderr)
    port = int(os.environ.get("GATE_PORT", "8787"))
    server = erstelle_server(gate, host="127.0.0.1", port=port)
    server.ereignis_log = True
    print(f"Freigabe-Gate läuft auf http://127.0.0.1:{port}  (Live-Ansicht /live, Beenden mit Strg+C)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nGate sauber beendet.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
