"""Dünner lokaler HTTP-Server rund um FreigabeGate (100 % Python-Standardbibliothek).

Start lokal ohne pip install:
    GATE_DEMO=1 python gate_server.py
    (ohne GATE_DEMO=1 nur mit eigenen Schlüsseln, siehe main)

Endpunkte:
    (Alle Routen, auch GET, verlangen einen Loopback-Host und keinen fremden Origin.)
    GET  /health
    GET  /live                                  (lokale Live-Freigabe-Ansicht, ohne Token im HTML)
    GET  /v1/live/overview                      (nur REVIEWER_TOKEN: offene Vorschläge, Zielzustand, Audit)
    POST /v1/live/decide                        (nur REVIEWER_TOKEN: Entscheidung + 1x Auto-Worker /v1/execute, „stimmt“ zu einer Stichprobe oder die Antwort im Rückblick)
    POST /v1/live/retry                         (nur REVIEWER_TOKEN: hängende Freigabe erneut ausführen)
    POST /v1/live/discard                       (nur REVIEWER_TOKEN: hängende Freigabe verwerfen)
    GET  /fonts/<datei>.woff2                   (feste Liste lokaler Schriften für /live)
    GET  /v1/audit                              (nur REVIEWER_TOKEN)
    GET  /v1/proposals                          (nur REVIEWER_TOKEN: offene Vorschläge)
    GET  /v1/proposals/<proposal_id>/status     (AGENT_TOKEN nur für eigene Vorschläge, oder REVIEWER_TOKEN, nie ein Ticket)
    POST /v1/proposals
    POST /v1/proposals/<proposal_id>/decide
    POST /v1/execute                            (nur EXECUTOR_TOKEN: wer freigibt, führt nicht selbst aus)
    POST /v1/reconcile                          (nur REVIEWER_TOKEN: Lese-Abgleich eines OUTCOME_UNKNOWN)
    POST /v1/not-aus                            (nur REVIEWER_TOKEN: Not-Aus auslösen oder aufheben, mit Grund)
    POST /v1/stufe1                             (nur REVIEWER_TOKEN: Stufe 1 für einen Bereich ein- oder ausschalten, mit Grund)
    POST /v1/ziel-sperre                        (nur REVIEWER_TOKEN: eine Ziel-Sperre aufheben, mit Grund)
    POST /v1/inhalts-sperre                     (nur REVIEWER_TOKEN: ein Nein zurücknehmen, mit Grund)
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
from urllib.parse import parse_qs, urlsplit


from fliesstext_pruefer import FENSTER_SEKUNDEN, FliesstextPruefer, claude_cli, kosten_usd
from rules import baue_karte, berechne_display_hash, lies_anfrage, stufe_heute, trockenlauf_anzeige, ziel_einer_aktion
from gate_core import (
    ABGLEICH_MINDESTWARTE_SEK,
    DEMO_AGENT_TOKEN,
    DEMO_AUDIT_SECRET,
    DEMO_EXECUTOR_TOKEN,
    DEMO_HMAC_SECRET,
    DEMO_REVIEWER_TOKEN,
    ENTSCHEID_FELDER,
    MAX_OFFENE_VORSCHLAEGE,
    PROPOSAL_ID,
    UNKNOWN_FRIST_SEK,
    DatenBelegt,
    FreigabeGate,
    anzeige_status,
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
            SELECT p.proposal_id, p.mandant_id, p.tool_name, a.final_args_json, a.decided_at, a.decided_by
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
            "von": r["decided_by"],
        }
        for r in rows
    ]


def liste_unklare_ausgaenge(gate: FreigabeGate) -> list[dict[str, Any]]:
    """Vorgänge, deren Ausgang niemand kennt oder die ein Mensch klärt (Lücke 2, 24.12.). Mit dem Zielwert vorher und jetzt.
    Dazu Aufrufe, die länger als LAEUFT_NOCH_AB_SEK laufen (Technik-Prüfer, 26.12.)."""
    with _lese_verbindung(gate) as conn:
        rows = conn.execute(
            "SELECT p.proposal_id, p.mandant_id, p.tool_name, p.status, d.final_args_json, d.zustand_vorher_json, d.gesendet_at, d.unklar_seit "
            "FROM proposals p JOIN dispatches d ON d.proposal_id = p.proposal_id "
            "WHERE p.status IN ('OUTCOME_UNKNOWN', 'ESCALATED_MANUAL') OR (p.status = 'EXECUTING' AND d.gesendet_at <= ?) "
            "ORDER BY d.gesendet_at, p.proposal_id", (int(time.time()) - LAEUFT_NOCH_AB_SEK,)
        ).fetchall()
    ziele = {z["resource_key"]: z["state"] for z in liste_ziel_zustaende(gate)}
    aus = []
    for r in rows:
        args = json.loads(r["final_args_json"])
        jetzt = ziele.get(f"{r['mandant_id']}:{args.get('campaign_id', '')}") or {}
        vorher = json.loads(r["zustand_vorher_json"])
        aus.append({
            "proposal_id": r["proposal_id"], "mandant_id": r["mandant_id"], "tool_name": r["tool_name"], "status": r["status"],
            "args": args, "karte": baue_karte(r["tool_name"], args),
            "budget_vorher": vorher.get("daily_budget_eur"), "budget_jetzt": jetzt.get("daily_budget_eur"),
            "zustand_vorher": vorher.get("campaign_status"), "zustand_jetzt": jetzt.get("campaign_status"),
            "entscheidbar_ab": int(r["unklar_seit"] or r["gesendet_at"]) + ABGLEICH_MINDESTWARTE_SEK,
            "mensch_ab": int(r["unklar_seit"] or r["gesendet_at"]) + UNKNOWN_FRIST_SEK,
        })
    return aus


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


def _letztes_nein(conn: sqlite3.Connection) -> dict[tuple[str, Any], dict[str, Any]]:
    """Je Ziel die jüngste Ablehnung. Das Gate sperrt nur denselben Inhalt. Ob 121 dasselbe ist wie 120, entscheidet der Mensch,
    aber er soll wissen, dass es schon ein Nein gab. Eine Schwelle für „zu ähnlich“ wäre geraten."""
    neins: dict[tuple[str, Any], dict[str, Any]] = {}
    for r in conn.execute("SELECT p.mandant_id, p.tool_name, p.args_json, a.notiz, a.decided_at, a.decided_by FROM proposals p "
                          "JOIN approvals a ON a.proposal_id = p.proposal_id WHERE p.status = 'REJECTED' ORDER BY a.decided_at, p.rowid"):
        args = json.loads(r["args_json"])
        ziel = ziel_einer_aktion(args)
        if ziel:
            neins[r["mandant_id"], ziel] = {"tool_name": r["tool_name"], "budget_eur": args.get("daily_budget_eur"), "notiz": r["notiz"] or "", "am": int(r["decided_at"]), "von": r["decided_by"]}
    return neins


def liste_offene_proposals(gate: FreigabeGate, *, jetzt_ts: float | None = None) -> list[dict[str, Any]]:
    """Offene, noch nicht abgelaufene Vorschläge für den Reviewer (ohne Tickets, die gibt es hier noch nicht)."""
    jetzt = int(time.time() if jetzt_ts is None else jetzt_ts)
    with _lese_verbindung(gate) as conn:
        rows = conn.execute(
            """
            SELECT proposal_id, vorschlag_id, mandant_id, agent_id, tool_name, args_json, risiko_json,
                   stufe, validate_only_json, state_witness_hash, created_at, proposal_expires_at, wartet_auf_stichprobe
            FROM (
                SELECT *, ROW_NUMBER() OVER (PARTITION BY agent_id ORDER BY created_at ASC, proposal_id ASC) AS platz_im_agenten
                FROM proposals
                WHERE status = 'PENDING_APPROVAL' AND proposal_expires_at >= ?
            )
            -- Lücke 1 (21.12.): reihum zwischen Agenten, innerhalb eines Agenten der Reihe nach
            ORDER BY platz_im_agenten ASC, created_at ASC, proposal_id ASC
            LIMIT ? * (SELECT MAX(1, COUNT(DISTINCT mandant_id)) FROM proposals WHERE status = 'PENDING_APPROVAL')
            """,
            (jetzt, MAX_OFFENE_PROPOSALS),  # Liste fasst jede volle Warteschlange, auch die eines Mandanten, der inzwischen entzogen ist
        ).fetchall()
        neins = _letztes_nein(conn) if rows else {}
        veraltet = {r["proposal_id"]: gate.warum_veraltet(conn, r) for r in rows}
        erst_klaeren = {r["proposal_id"]: gate.offen_am_ziel(conn, r["mandant_id"], json.loads(r["args_json"]), r["proposal_id"]) for r in rows}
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
            # Lücke 1 (24.12.): was das Gate nachgelesen hat und was nicht. Steckt im display_hash.
            "pruefstand": json.loads(r["validate_only_json"]).get("pruefstand") or [],
            # Ein Hinweis neben der Karte, nicht Teil des display_hash: er ändert nichts daran, was freigegeben wird
            "frueheres_nein": neins.get((r["mandant_id"], ziel_einer_aktion(json.loads(r["args_json"])))),
            "veraltet": veraltet[r["proposal_id"]],  # Grund oder None, ebenfalls nicht im display_hash
            "erst_klaeren": erst_klaeren[r["proposal_id"]],  # ein laufender oder ungeklärter Vorgang an derselben Kampagne, oder None
            "wartet_auf_stichprobe": bool(r["wartet_auf_stichprobe"]),  # nur hier, der Agent erfährt es nicht
            "ziel": (ziel_einer_aktion(json.loads(r["args_json"])) or (None, None))[1],  # None: kein Kästchen zum Sperren
            "stufe": stufe_heute(r["tool_name"], int(r["stufe"])),
            "risiko": json.loads(r["risiko_json"]),
            "validate_only": json.loads(r["validate_only_json"]),
            "created_at": int(r["created_at"]),
            "proposal_expires_at": int(r["proposal_expires_at"]),
        }
        for r in rows
    ]


def lese_proposal_status(
    gate: FreigabeGate, proposal_id: str, *, jetzt_ts: float | None = None, nur_agent: str | None = None
) -> dict[str, Any] | None:
    """Status eines Vorschlags für Agent und Reviewer.

    Gibt bewusst NIE das Ticket, die Reviewer-Notiz oder die Reviewer-ID heraus,
    nur Status, Ziel und den freigegebenen bzw. vorgeschlagenen Zielwert.
    nur_agent (Fund 10, 24.12.): fragt ein Agent, sieht ein fremder Vorschlag aus wie nicht vorhanden.
    """
    jetzt = int(time.time() if jetzt_ts is None else jetzt_ts)
    with _lese_verbindung(gate) as conn:
        prop = conn.execute(
            """
            SELECT proposal_id, mandant_id, tool_name, args_json, stufe, status, created_at, proposal_expires_at,
                   validate_only_json, state_witness_hash
            FROM proposals WHERE proposal_id = ? AND (? IS NULL OR agent_id = ?)
            """,
            (proposal_id, nur_agent, nur_agent),
        ).fetchone()
        if not prop:
            return None
        approval = conn.execute(
            "SELECT final_args_json, ticket_json FROM approvals WHERE proposal_id = ?",
            (proposal_id,),
        ).fetchone()

        veraltet = gate.warum_veraltet(conn, prop) if prop["status"] == "PENDING_APPROVAL" else None

    vorgeschlagen = json.loads(prop["args_json"])
    status = anzeige_status(str(prop["status"]), int(prop["proposal_expires_at"]), jetzt, approval["ticket_json"] if approval else None)
    final_args = json.loads(approval["final_args_json"]) if approval and status not in ("REJECTED", "EXPIRED") else None
    nur_protokolliert = gate.nur_protokolliert(proposal_id)
    zielwert_quelle = final_args if final_args is not None else vorgeschlagen
    ergebnis: dict[str, Any] = {
        "proposal_id": prop["proposal_id"],
        "status": status,
        "mandant_id": prop["mandant_id"],
        "tool_name": prop["tool_name"],
        "stufe": int(prop["stufe"]),
        "vorgeschlagene_args": vorgeschlagen,
        "freigegebene_args": final_args,
        # RECONCILED_OK: der Lese-Abgleich hat die Änderung im Ziel gefunden, also ist sie ausgeführt
        # Ohne Zielsystem ist nichts ausgeführt, auch wenn ein Eintrag von vor dem 26.12. noch EXECUTED heißt
        "ausgefuehrt": status in ("EXECUTED", "RECONCILED_OK") and not nur_protokolliert,
        "nur_protokolliert": nur_protokolliert,
        "veraltet": veraltet if status == "PENDING_APPROVAL" else None,  # Grund: der Agent soll neu vorschlagen
        "created_at": int(prop["created_at"]),
        "proposal_expires_at": int(prop["proposal_expires_at"]),
    }
    if prop["tool_name"] == "google_ads.set_budget":
        ergebnis["campaign_id"] = zielwert_quelle.get("campaign_id")
        ergebnis["zielwert_daily_budget_eur"] = zielwert_quelle.get("daily_budget_eur")
    return ergebnis


def ki_zahlen(gate: FreigabeGate, *, jetzt_ts: float | None = None) -> list[dict[str, Any]]:
    """Was die KI in den letzten 24 Stunden getan hat, je Modell eine Zeile. Kosten None, wenn Token oder Preis fehlen."""
    jetzt = int(time.time() if jetzt_ts is None else jetzt_ts)
    with gate._connect() as conn:
        zeilen = conn.execute(
            """
            SELECT modell,
                   COUNT(*)                     AS aufrufe,
                   SUM(ergebnis = 'gelesen')    AS gelesen,
                   SUM(ergebnis != 'gelesen')   AS ohne_ergebnis,
                   ROUND(AVG(dauer_ms))         AS dauer_ms,
                   SUM(eingabe_token)           AS eingabe_token,
                   SUM(ausgabe_token)           AS ausgabe_token,
                   SUM(eingabe_token IS NULL OR ausgabe_token IS NULL) AS ohne_token
            FROM ki_aufrufe
            WHERE ts > ?
            GROUP BY modell
            ORDER BY modell IS NULL, aufrufe DESC
            """,
            (jetzt - FENSTER_SEKUNDEN,),
        ).fetchall()
    # Fehlen auch nur bei einem Aufruf die Token, ist die Summe zu klein und sähe trotzdem wie der ganze Betrag aus.
    return [{**dict(z), "kosten_usd": None if z["ohne_token"] else kosten_usd(z["modell"], z["eingabe_token"], z["ausgabe_token"])}
            for z in zeilen]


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
                   p.created_at, p.proposal_expires_at, a.final_args_json, a.ticket_json, a.notiz, a.decided_at, a.entscheidung, a.decided_by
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
        status = anzeige_status(str(r["status"]), int(r["proposal_expires_at"]), jetzt, r["ticket_json"])
        args = json.loads(r["final_args_json"]) if r["final_args_json"] else json.loads(r["args_json"])
        eintraege.append(
            {
                "proposal_id": r["proposal_id"],
                "mandant_id": r["mandant_id"],
                "tool_name": r["tool_name"],
                "args": args,
                "stufe": int(r["stufe"]),
                "status": status,
                "nur_protokolliert": gate.nur_protokolliert(r["proposal_id"]),
                "war_falsch": r["entscheidung"] == "war_falsch",
                "entscheidung": r["entscheidung"],
                "von": r["decided_by"],  # None: noch niemand, etwa abgelaufen oder Stufe 1
                "notiz": r["notiz"] or "",
                "decided_at": int(r["decided_at"]) if r["decided_at"] is not None else int(r["created_at"]),
            }
        )
    return eintraege


# ---------------------------------------------------------------------------
# Fester Python-Auto-Worker (0 KI nach dem Freigabe-Klick)
# ---------------------------------------------------------------------------

# Ein Aufruf wartet an bis zu fünf Stellen auf die Datenbank, je höchstens 10 Sekunden. Der Worker wartet länger als alle zusammen.
WORKER_WARTEN_SEK = 60.0
LAEUFT_NOCH_AB_SEK = 5  # so lange darf ein Aufruf dauern, bevor er unter „Ungeklärt“ steht. Kürzer flackerte die Liste bei normalen Klicks.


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
        with _OHNE_PROXY.open(req, timeout=WORKER_WARTEN_SEK) as resp:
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
        aus = {
            "error": "worker_failed",
            "grund": f"Auto-Worker konnte /v1/execute nicht sauber erreichen ({type(err).__name__}).",
        }
        # Verbindung abgelehnt: Die Anfrage kam nie an. Bei allem anderen kann das Gate sie noch bearbeiten.
        return 502, {**aus, "nie_verbunden": True} if isinstance(getattr(err, "reason", err), ConnectionRefusedError) else aus


# Hier ging der Aufruf raus oder kann noch angekommen sein. „Nicht ausgeführt“ wäre bei diesen Ständen falsch.
SCHON_GESENDET = ("EXECUTING", "EXECUTED", "LOGGED_ONLY", "OUTCOME_UNKNOWN", "RECONCILED_OK", "ESCALATED_MANUAL")


def lies_nach_worker_fehler(gate: FreigabeGate, proposal_id: str, code: int, antwort: dict[str, Any],
                            stand: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    """Hat der Worker keine brauchbare Antwort, entscheidet der Stand im Gate, was der Mensch liest. Das Gate kann weiterarbeiten.

    „Nicht ausgeführt“ steht hier nur, wenn es feststeht (Technik-Prüfer, 26.12.)."""
    if antwort.get("error") not in ("worker_failed", "internal_error", "execute_failed", "replay_blocked"):
        return code, antwort
    nachher = stand or lese_proposal_status(gate, proposal_id) or {}  # wer schon gelesen hat, gibt den Stand mit, sonst widersprechen sich zwei Blicke
    if nachher.get("ausgefuehrt") or nachher.get("nur_protokolliert"):
        return 200, {"status": nachher["status"], "proposal_id": proposal_id, "nachgelesen": True,
                     "neuer_zustand": {"daily_budget_eur": (nachher.get("freigegebene_args") or {}).get("daily_budget_eur")}}
    if nachher.get("status") == "APPROVED":
        if antwort["error"] == "worker_failed" and not antwort.get("nie_verbunden"):
            return 504, {"error": "outcome_unknown", "status": "APPROVED", "proposal_id": proposal_id,
                         "grund": "Das Gate hat noch nicht angefangen, kann es aber noch tun. Der Stand steht gleich in der Liste. "
                                  "Ein zweiter Anlauf schadet nicht: Das Ticket gilt nur einmal."}
        return code, {**antwort, "erneut_moeglich": True,
                      "grund": antwort["grund"] if antwort["error"] == "worker_failed" else "Der Fehler kam vor dem Schreibaufruf. Nichts wurde geändert, das Ticket gilt noch."}
    if nachher.get("status") in ("EXPIRED", "FAILED_DEFINITE", "RECONCILED_NOT_EXECUTED"):
        return 409, {"error": "nicht_ausgefuehrt", "status": nachher["status"], "proposal_id": proposal_id,
                     "grund": "Nichts wurde geändert, und dieses Ticket gilt nicht mehr. Bitte neu vorschlagen lassen."}
    return 504, {"error": "outcome_unknown", "status": nachher.get("status"), "proposal_id": proposal_id,
                 "grund": "Das Gate hat angefangen, aber noch kein Ergebnis gemeldet. Bitte nicht neu vorschlagen, der Stand steht gleich in der Liste."}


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
        if status_code != 200 and (payload.get("ausgefuehrt") or payload.get("nur_protokolliert")):
            text, farbe = "Zweiter Klick  der Vorschlag war schon durch, nichts neu ausgelöst", "2"
        elif payload.get("ausgefuehrt") or payload.get("nur_protokolliert"):
            neu = ((payload.get("ausfuehrung") or {}).get("neuer_zustand") or {}).get("daily_budget_eur")
            kette = "Audit-Kette gültig" if (payload.get("kette") or {}).get("gueltig") else "Audit-Kette gebrochen"
            if payload.get("nur_protokolliert"):
                text, farbe = f"Freigegeben und protokolliert  kein Zielsystem angeschlossen  {kette}", "32"
            else:
                text, farbe = f"Freigegeben und einmal ausgeführt  {f'neues Budget {neu} EUR  ' if neu is not None else ''}{kette}", "32"
        elif (payload.get("entscheidung") or {}).get("status") == "REJECTED":
            text, farbe = "Abgelehnt  Vorschlag gesperrt", "2"
        elif (payload.get("entscheidung") or {}).get("stichprobe"):
            text, farbe = "Stichprobe nachgesehen  stimmt", "2"
        elif urteil := (payload.get("entscheidung") or {}).get("rueckblick"):
            text, farbe = f"Rückblick  der Grund stimmte{'' if urteil == 'grund_stimmte' else ' nicht'}", "2"
        else:
            grund = (payload.get("entscheidung") or {}).get("grund") or (payload.get("ausfuehrung") or {}).get("grund") or payload.get("grund", "")
            unklar = (payload.get("ausfuehrung") or {}).get("error") == "outcome_unknown" or payload.get("error") == "internal_error"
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
    input[type=password], input[type=text], textarea { width: 100%; min-height: 44px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 8px; font: inherit; background: #fff; color: var(--ink); }
    input:focus-visible, textarea:focus-visible, button:focus-visible { outline: 2px solid var(--blau); outline-offset: 2px; }
    textarea { min-height: 72px; resize: vertical; margin-top: 6px; }
    textarea.fehlt { border-color: var(--err); animation: wackel .32s ease; }
    button { min-height: 44px; border: 1px solid var(--line); border-radius: 8px; padding: 10px 16px; font: inherit; font-weight: 600; cursor: pointer; background: #fff; color: var(--ink2); transition: background .15s, border-color .15s, color .15s; }
    button:hover:not(:disabled) { border-color: var(--ink2); }
    button:disabled { opacity: .5; cursor: progress; }
    .btn-primary, .btn-approve { background: var(--blau); color: #fff; border-color: var(--blau); }
    .btn-primary:hover:not(:disabled), .btn-approve:hover:not(:disabled) { background: var(--blau-h); color: #fff; border-color: var(--blau-h); }
    .btn-reject { color: var(--err); }
    .btn-stopp { background: var(--err); color: #fff; border-color: var(--err); }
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
    summary { cursor: pointer; padding: 12px 0; color: var(--blau); font-weight: 600; }
    summary:focus-visible { outline: 2px solid var(--blau); outline-offset: 2px; }
    .card details { margin-bottom: -12px; }
    .card details[open] { margin-bottom: 0; }
    .felder dt { color: var(--mute); }
    .grund { margin: 14px 0 0; padding: 14px 16px; border-radius: 12px; background: #EFF0F4; font-size: 17px; line-height: 1.45; overflow-wrap: anywhere; }
    .grund .muted { display: block; margin-top: 4px; font-size: 14px; }
    .felder dd { margin: 0; color: var(--ink); white-space: pre-wrap; overflow-wrap: anywhere; max-height: 9.5em; overflow-y: auto; }
    .felder dt:first-of-type + dd { font-weight: 600; }
    .pruefstand { list-style: none; margin: 0 0 12px; padding: 0; display: grid; gap: 6px; font-size: 14px; color: var(--ink2); overflow-wrap: anywhere; }
    .ps-belegt strong { color: var(--ok); }
    .ps-korrektur strong { color: var(--blau); }
    .ps-hinweis strong, .ps-widerlegt strong { color: var(--err); }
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
    .alarm { border-color: var(--err); }
    #recent-list td:first-child { padding-right: 10px; }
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
    <div style="flex:1 1 280px">
      <h1>Freigabe-Gate</h1>
      <div class="muted">Lokal auf 127.0.0.1. Vorschläge prüfen, begründet freigeben, einmal ausführen.</div>
    </div>
    <div class="row">
      <button id="refresh-btn" class="btn-ghost" type="button">Aktualisieren</button>
      <button id="notaus-oeffnen" class="btn-reject alarm" type="button" aria-controls="notaus-karte" aria-expanded="false" style="display:none">Not-Aus</button>
      <span id="audit-pill" class="pill pill-idle" title="Prüfung der hash-verketteten Audit-Kette">Nicht verbunden</span>
    </div>
  </header>

  <section class="card" id="auth-card" style="margin-bottom:12px">
    <div class="row between" style="flex-wrap:nowrap">
      <span id="auth-titel" class="muted" style="overflow-wrap:anywhere;min-width:0">Reviewer-Token</span>
      <button id="logout-btn" class="btn-ghost" type="button" style="display:none">Abmelden</button>
    </div>
    <form id="token-form" class="row" style="margin-top:10px">
      <div style="flex:1 1 280px"><input id="token-input" type="password" autocomplete="off" aria-label="Reviewer-Token" placeholder="Reviewer-Token eingeben" /></div>
      <button class="btn-primary" type="submit">Verbinden</button>
    </form>
  </section>

  <div id="banner" class="banner" role="status" aria-live="polite"></div>

  <section id="live-area" style="display:none">
    <div id="notaus-karte" class="card" style="display:none">
      <div class="row between"><strong id="notaus-titel">Not-Aus</strong><span id="notaus-pill" class="pill pill-idle">Aus</span></div>
      <div class="muted" id="notaus-text" style="margin:4px 0 10px"></div>
      <form id="notaus-form" class="row">
        <div style="flex:1 1 240px"><input id="notaus-grund" type="text" autocomplete="off" maxlength="1000" aria-label="Grund für den Not-Aus" placeholder="Grund (Pflicht)" /></div>
        <button id="notaus-btn" class="btn-reject" type="submit">Not-Aus auslösen</button>
      </form>
      <div id="notaus-frage" class="row" role="group" aria-labelledby="notaus-frage-text" style="display:none;margin-top:12px">
        <span id="notaus-frage-text" style="flex:1 1 240px">Wirklich anhalten? Offene Freigaben gelten danach nicht mehr.</span>
        <button id="notaus-ja" class="btn-stopp" type="button">Ja, alles anhalten</button>
        <button id="notaus-nein" class="btn-ghost" type="button">Abbrechen</button>
      </div>
    </div>
    <h2 id="unklar-kopf" style="display:none">Ungeklärt (<span class="num" id="unklar-anzahl">0</span>)</h2>
    <div id="unklar-list"></div>
    <h2>Offene Vorschläge (<span class="num" id="open-count">0</span>)<span id="open-danach"></span></h2>
    <div id="proposals-list"></div>
    <div id="haengend-list"></div>
    <p id="ki-zeile" class="muted"></p>
    <h2 id="sperren-kopf" style="display:none">Gesperrte Ziele</h2>
    <div id="sperren-list"></div>
    <details id="neins" style="display:none;margin:0 0 14px"><summary>Abgelehnt und gesperrt (<span class="num" id="neins-anzahl">0</span>)</summary>
      <div id="neins-list" style="margin-top:10px"></div>
      <button id="neins-mehr" class="btn-ghost" type="button" style="display:none">Ältere zeigen</button>
    </details>
    <h2 id="probelauf-kopf" style="display:none">Probelauf</h2>
    <div id="probelauf-list"></div>
    <h2 id="auto-kopf" style="display:none">Sammelbericht: ohne Klick durchgelassen (<span class="num" id="auto-anzahl">0</span>)</h2>
    <p id="auto-hinweis" class="muted" style="margin:0 0 10px"></p>
    <div id="auto-list"></div>
    <button id="auto-mehr" class="btn-ghost" type="button" style="display:none">Ältere zeigen</button>

    <div class="grid">
      <div class="card"><h2>Zielsystem (simuliert)</h2>
        <table><thead><tr><th>Kampagne</th><th class="r">Budget/Tag</th></tr></thead><tbody id="targets-list"></tbody></table></div>
      <div class="card"><h2>Letzte Entscheidungen</h2>
        <table><thead><tr><th>Status</th><th>Vorschlag</th><th class="r">Budget</th></tr></thead><tbody id="recent-list"></tbody></table></div>
    </div>
  </section>
  <footer>Freigabe-Cockpit</footer>
  <p class="muted" id="auth-hinweis" style="margin-top:24px">Das Token liegt im sessionStorage dieses Tabs und übersteht ein Neuladen. Kein Cookie.</p>
</main>

<script nonce="__NONCE__">
(() => {
  const STORAGE_KEY = "freigabe_reviewer_token";
  let token = sessionStorage.getItem(STORAGE_KEY) || "";
  let timerId = null;
  const notizen = new Map();
  const beschaeftigt = new Set();
  const STATUS_TEXT = { EXECUTED: "Ausgeführt", LOGGED_ONLY: "Nur protokolliert", REJECTED: "Abgelehnt", EXPIRED: "Abgelaufen", APPROVED: "Freigegeben",
    AUTO_APPROVED: "Routine", EXECUTING: "Läuft", OUTCOME_UNKNOWN: "Ausgang unklar", FAILED_DEFINITE: "Fehlgeschlagen",
    RECONCILED_OK: "Ausgeführt, geprüft", RECONCILED_NOT_EXECUTED: "Nicht ausgeführt, geprüft", ESCALATED_MANUAL: "Mensch klärt" };
  const PRUEF_TEXT = { belegt: "Geprüft", widerlegt: "Falsch", nicht_geprueft: "Nicht geprüft", hinweis: "Achtung", zitat: "Der Agent schreibt:", gelesen: "Von KI gelesen", korrektur: "Korrektur" };
  const bekannteBudgets = new Map();
  const bekannteEntscheidungen = new Set();
  let ersterLauf = true;
  let ich = "";
  let notAus = false, notAusLaeuft = false;
  let notAusOffen = false;
  let ohneKlickZahl = 50, neinZahl = 50;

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
    const d = new Date(ts * 1000);
    const zeit = d.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
    // Ein anderer Tag steht dabei, sonst liest sich „seit 22:15“ von gestern wie heute
    return d.toDateString() === new Date().toDateString() ? zeit : `${d.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" })} ${zeit}`;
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
      <ul class="pruefstand" aria-label="Prüfstand">${(p.pruefstand || []).map((a) => `<li class="ps-${esc(a.status)}"><strong>${esc(PRUEF_TEXT[a.status] || a.status)}</strong> ${esc(a.text)}</li>`).join("")}${p.wartet_auf_stichprobe ? `<li class="ps-hinweis" data-stichprobe><strong>${esc(PRUEF_TEXT.hinweis)}</strong> Der Fall wartet auf dich, weil eine Stichprobe noch nicht angesehen war.</li>` : ""}<li class="ps-hinweis" data-nein hidden></li><li class="ps-hinweis" data-veraltet hidden></li><li class="ps-hinweis" data-klaeren hidden></li></ul>
      <div class="muted">Vorschlag <span class="mono">${esc(p.proposal_id)}</span>, Agent <span class="mono">${esc(p.agent_id)}</span>, gültig bis ${esc(formatZeit(p.proposal_expires_at))} Uhr</div>
      <label class="muted" for="notiz-${esc(p.proposal_id)}" style="display:block;margin-top:12px">${Number(p.stufe) >= 3 ? "Begründung (Pflicht bei Stufe 3)" : "Begründung (optional)"}</label>
      <textarea id="notiz-${esc(p.proposal_id)}" placeholder="Warum ist das in Ordnung?"></textarea>
      <div class="row" style="margin-top:12px">
        <button type="button" class="btn-approve" data-act="approve">Freigeben und ausführen</button>
        <button type="button" class="btn-reject" data-act="reject">Ablehnen</button>
      </div>
      ${p.ziel ? `<label class="muted" style="display:flex;gap:8px;align-items:flex-start;margin-top:10px"><input type="checkbox" data-reichweite style="width:auto;margin-top:3px" /><span style="overflow-wrap:anywhere">Beim Ablehnen auch <span class="mono">${esc(p.tool_name)}</span> für <span class="mono">${esc(p.ziel)}</span> sperren, bis ich es aufhebe</span></label>` : ""}
    `;
    const ta = card.querySelector("textarea");
    ta.value = notizen.get(p.proposal_id) || "";
    ta.addEventListener("input", () => { notizen.set(p.proposal_id, ta.value); ta.classList.remove("fehlt"); });
    card.querySelectorAll("button[data-act]").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        if (geradeVerrutscht(card, e)) return;
        entscheide(p.proposal_id, btn.dataset.act, card, btn, Number(p.stufe));
      });
    });
    return card;
  }

  // Stichprobe: der Fall lief schon allein, ein Mensch sieht nur nach
  function baueStichprobe(p) {
    const card = document.createElement("div");
    card.className = ersterLauf ? "card" : "card karte-neu";
    card.dataset.proposalId = p.proposal_id;
    card.innerHTML = `
      <div class="row between">
        <div style="overflow-wrap:anywhere;min-width:0"><strong>${esc(p.mandant_id)}</strong>${marke(p.mandant_id)} <span class="mono">${esc(p.tool_name)}</span></div>
        <span class="pill">Stichprobe</span>
      </div>
      <div style="margin-top:12px;font-size:17px;font-weight:600">Dieser Fall lief allein. Stimmt er?</div>
      <dl class="felder">${(p.karte || []).map((f) => `<dt>${esc(f.label)}</dt><dd>${esc(f.wert)}</dd>`).join("")}</dl>
      <ul class="pruefstand" aria-label="Prüfstand">${(p.pruefstand || []).map((a) => `<li class="ps-${esc(a.status)}"><strong>${esc(PRUEF_TEXT[a.status] || a.status)}</strong> ${esc(a.text)}</li>`).join("")}</ul>
      <div class="muted" style="overflow-wrap:anywhere">Vorschlag <span class="mono">${esc(p.proposal_id)}</span>, Agent <span class="mono">${esc(p.agent_id)}</span>, durchgelassen ${esc(formatZeit(p.created_at))} Uhr</div>
      <label class="muted" for="notiz-${esc(p.proposal_id)}" style="display:block;margin-top:12px">Was war falsch? (Pflicht bei „War falsch“)</label>
      <textarea id="notiz-${esc(p.proposal_id)}" maxlength="1000" placeholder="Zum Beispiel: falscher Preis im Text"></textarea>
      <div class="row" style="margin-top:12px">
        <button type="button" class="btn-approve" data-act="stimmt">Stimmt</button>
        <button type="button" class="btn-reject" data-act="reject">War falsch</button>
      </div>`;
    const ta = card.querySelector("textarea");
    ta.value = notizen.get(p.proposal_id) || "";
    ta.addEventListener("input", () => { notizen.set(p.proposal_id, ta.value); ta.classList.remove("fehlt"); });
    card.querySelectorAll("button[data-act]").forEach((btn) => btn.addEventListener("click", (e) => {
      if (!geradeVerrutscht(card, e)) siehNach(p, btn.dataset.act, card);
    }));
    return card;
  }

  // Rückblick: der Grund von damals neben dem, was heute im Ziel steht. Kein Pflichtfeld, sonst wäre es wieder eins, das keiner liest.
  function baueRueckblick(p) {
    const card = document.createElement("div");
    card.className = ersterLauf ? "card" : "card karte-neu";
    card.dataset.proposalId = p.proposal_id;
    card.dataset.rueckblick = p.display_hash;
    const tage = Math.floor((Date.now() / 1000 - p.decided_at) / 86400), du = p.von === ich;
    card.innerHTML = `
      <div class="row between">
        <div style="overflow-wrap:anywhere;min-width:0"><strong>${esc(p.mandant_id)}</strong>${marke(p.mandant_id)} <span class="mono">${esc(p.tool_name)}</span></div>
        <span class="pill">Vor ${tage} Tagen freigegeben</span>
      </div>
      <div style="margin-top:12px;font-size:20px;font-weight:600">Hat ${du ? "dein" : "der"} Grund gestimmt?</div>
      <div class="grund">„${esc(p.grund)}“<span class="muted">${du ? "Das hast du geschrieben." : `Geschrieben von ${esc(p.von)}.`}</span></div>
      <dl class="felder">${(p.felder || []).map((f) => `<dt>${esc(f.label)}</dt><dd>${esc(f.wert)}</dd>`).join("")}</dl>
      <div class="row">
        <button type="button" class="btn-approve" data-act="grund_stimmte">Ja, stimmte</button>
        <button type="button" class="btn-reject" data-act="grund_stimmte_nicht">Nein</button>
      </div>`;
    card.querySelectorAll("button[data-act]").forEach((btn) => btn.addEventListener("click", (e) => {
      if (!geradeVerrutscht(card, e)) siehNach(p, btn.dataset.act, card);
    }));
    return card;
  }

  const GESEHEN_TEXT = {
    stimmt: "Danke. Im Protokoll steht: Der Fall stimmt.",
    grund_stimmte: "Danke. Im Protokoll steht: Der Grund stimmte.",
    grund_stimmte_nicht: "Danke. Im Protokoll steht: Der Grund stimmte nicht. Am Ziel hat sich nichts geändert.",
  };

  async function siehNach(p, decision, card) {
    if (beschaeftigt.has(p.proposal_id)) return;
    const ta = card.querySelector("textarea"), notiz = ta?.value.trim();
    if (decision === "reject" && notiz.length < 5) {
      ta.classList.remove("fehlt"); void ta.offsetWidth; ta.classList.add("fehlt");
      ta.focus();
      zeigeBanner("Bitte zuerst kurz schreiben, was falsch war (mindestens 5 Zeichen).", false);
      return;
    }
    beschaeftigt.add(p.proposal_id);
    const knoepfe = card.querySelectorAll("button[data-act]");
    knoepfe.forEach((b) => { b.disabled = true; });
    try {
      const { status, daten } = await api("/v1/live/decide", { method: "POST", body: JSON.stringify({ proposal_id: p.proposal_id, decision, notiz, display_hash: p.display_hash }) });
      if (status === 200) {
        notizen.delete(p.proposal_id);
        ta?.blur();
        await ladeUndMelde(GESEHEN_TEXT[decision] || falschGemeldet(p), "info");
      } else {
        knoepfe.forEach((b) => { b.disabled = false; });
        await ladeUndMelde(status === 0 ? "Keine Antwort, der Ausgang ist offen. Klick noch einmal. War es schon gespeichert, sagt das Gate es." : `Nicht gespeichert: ${daten.entscheidung?.grund || daten.grund || "HTTP " + status}`, false);
      }
    } finally {
      beschaeftigt.delete(p.proposal_id);
    }
  }

  const falschGemeldet = (f) => `Als falsch gemeldet. ${f.tool_name} wartet bei ${f.mandant_id} wieder auf deinen Klick.`;

  // Verschwindet eine Karte, rutscht die nächste unter die Maus. Eine Karte nimmt Klicks erst an, wenn sie kurz stillstand.
  const RUHE_MS = 1000;
  // Verschwindet etwas darunter, wird die Seite kürzer und scrollt: die Karte wandert, obwohl ihr offsetTop gleich bleibt (24.12.).
  const lage = new WeakMap();
  let seitenHoehe = 0;
  function merkeLage() {
    const hoehe = document.documentElement.scrollHeight;
    const kuerzer = hoehe < seitenHoehe;
    seitenHoehe = hoehe;
    document.querySelectorAll("#proposals-list [data-proposal-id], #haengend-list .card").forEach((el) => {
      if (kuerzer || lage.get(el)?.oben !== el.offsetTop) lage.set(el, { oben: el.offsetTop, seit: Date.now() });
    });
  }
  setInterval(merkeLage, 100);
  function geradeVerrutscht(card, e) {
    merkeLage();
    // e.detail ist 0 bei der Tastatur: dort bleibt der Fokus an der Karte, nichts rutscht unter den Finger
    if (!e.detail || Date.now() - lage.get(card).seit >= RUHE_MS) return false;
    zeigeBanner("Die Karten haben sich gerade verschoben. Bitte lies noch einmal und klicke dann.", false);
    return true;
  }

  // Not-Aus und Stufe 1 haben je einen Knopf für An und Aus. Schaltet jemand anders um, während hier ein Grund getippt wird,
  // hieße derselbe Klick das Gegenteil (24.12.). Darum merkt sich das Feld, wofür der Grund gedacht war.
  const gemeint = new WeakMap();
  function merkeGemeint(feld, an) {
    if (!feld.value) gemeint.delete(feld);
    else if (!gemeint.has(feld)) gemeint.set(feld, an);
  }
  function leereGrund(feld) { feld.value = ""; gemeint.delete(feld); }
  function inzwischenUmgeschaltet(feld, an) {
    if (!gemeint.has(feld) || gemeint.get(feld) === an) return false;
    leereGrund(feld);  // ohne Grund geht auch ein zweiter schneller Klick nicht durch
    zeigeBanner("Das wurde inzwischen schon umgeschaltet. Dein Klick hat nichts geändert.", false);
    return true;
  }

  function zeigeHinweise(card, p) {
    const stand = () => Array.from(card.querySelectorAll("[data-nein], [data-veraltet], [data-klaeren]"), (el) => (el.hidden ? "" : el.textContent)).join("|");
    const vorher = stand();
    setzeNein(card.querySelector("[data-nein]"), p.frueheres_nein);
    setzeVeraltet(card, p);
    setzeErstKlaeren(card, p);
    // Der Hinweis steht über den Knöpfen und schiebt sie weiter: die Karte braucht wieder eine Sekunde Ruhe
    if (stand() !== vorher && lage.has(card)) lage.get(card).seit = Date.now();
  }

  // Das Gate weist den Klick dann mit 409 ab. Die Karte sagt es vorher, der Knopf bleibt aus.
  function setzeVeraltet(card, p) {
    const el = card.querySelector("[data-veraltet]"), pill = card.querySelector(".pill");
    card.dataset.veraltet = p.veraltet ? "ja" : "";
    el.hidden = !p.veraltet;
    pill.textContent = p.veraltet ? "Veraltet" : `Wartet auf dich, Stufe ${p.stufe}`;
    pill.className = "pill " + (p.veraltet ? "pill-err" : "pill-warn puls");
    const text = p.veraltet ? ` ${p.veraltet} Freigeben geht nicht mehr, der Agent muss neu vorschlagen. Die Karte verschwindet um ${formatZeit(p.proposal_expires_at)} Uhr. Ablehnen sperrt diesen Inhalt.` : "";
    if (text && el.textContent !== PRUEF_TEXT.hinweis + text) el.innerHTML = `<strong>${esc(PRUEF_TEXT.hinweis)}</strong>${esc(text)}`;
  }

  // Solange ein anderer Vorgang an dieser Kampagne läuft oder ungeklärt ist, weist das Gate den Klick ab. Die Karte sagt, was jetzt zu tun ist.
  function setzeErstKlaeren(card, p) {
    const el = card.querySelector("[data-klaeren]"), offen = p.veraltet ? null : p.erst_klaeren, id = offen?.proposal_id || "";
    card.dataset.erstKlaeren = id;
    el.hidden = !id;
    if (!id) return;
    const pill = card.querySelector(".pill");
    pill.textContent = offen.laeuft ? "Anderer Aufruf läuft noch" : "Erst anderen Vorgang klären";
    pill.className = "pill " + (offen.laeuft ? "pill-warn" : "pill-err");
    const fuer = `${id}:${offen.laeuft}`;
    if (el.dataset.fuer === fuer) return;
    el.dataset.fuer = fuer;
    if (offen.laeuft) {
      el.innerHTML = `<strong>${esc(PRUEF_TEXT.hinweis)}</strong> Bei dieser Kampagne läuft noch ein anderer Aufruf. Bitte warten. Klappt er, muss der Agent neu vorschlagen. Ablehnen geht schon jetzt.`;
      return;
    }
    el.innerHTML = `<strong>${esc(PRUEF_TEXT.hinweis)}</strong> Bei dieser Kampagne ist ein früherer Vorgang noch ungeklärt. Klär ihn zuerst. Wurde er nicht ausgeführt, kannst du danach hier freigeben. Wurde er ausgeführt, muss der Agent neu vorschlagen. Ablehnen geht schon jetzt.<br><button type="button" data-hin style="margin-top:8px">Zum ungeklärten Vorgang</button>`;
    el.querySelector("[data-hin]").addEventListener("click", () => {
      const ziel = document.querySelector(`[data-unklar-id="${CSS.escape(id)}"]`);
      ziel?.scrollIntoView({ block: "center" });
      ziel?.querySelector("textarea, button")?.focus({ preventScroll: true });
    });
  }

  function setzeNein(el, n) {
    el.hidden = !n;
    if (!n) return;
    const was = n.budget_eur == null ? n.tool_name : `${n.tool_name}, ${n.budget_eur} EUR am Tag`;
    const text = ` Zu diesem Ziel gab es schon ein Nein von ${n.von} (${formatZeit(n.am)} Uhr, ${was}).${n.notiz ? ` Notiz dazu: ${n.notiz}` : ""}`;
    if (el.textContent !== PRUEF_TEXT.hinweis + text) el.innerHTML = `<strong>${esc(PRUEF_TEXT.hinweis)}</strong>${esc(text)}`;
  }

  // Eine Stichprobe steht immer allein im Eingang: vor den Vorschlägen nur, wenn sie einen Schritt aufhält, sonst erst nach ihnen.
  // Der Rückblick kommt zuletzt, wenn sonst nichts wartet. Wer gerade in einer Karte schreibt, behält sie.
  function renderEingang(proposals, stichproben, rueckblick) {
    const feld = document.activeElement?.closest?.("#proposals-list textarea");
    const offen = feld?.closest("[data-proposal-id]").dataset.proposalId;
    const probe = stichproben.find((s) => s.proposal_id === offen)
      || (proposals.some((p) => p.proposal_id === offen) ? null : stichproben.find((s) => s.haelt_auf) || (proposals.length ? null : stichproben[0]));
    const sichtbar = probe ? [probe] : proposals.length ? proposals : rueckblick;
    renderOffene(sichtbar);
    $("open-count").textContent = String(sichtbar.length);  // die Zahl passt zu dem, was man sieht
    const danach = proposals.length + stichproben.length + rueckblick.length - sichtbar.length;
    $("open-danach").textContent = danach ? `, danach noch ${danach === 1 ? "einer" : danach}` : "";
  }

  function renderOffene(proposals) {
    const list = $("proposals-list");
    if (!proposals.length) {
      if (!list.querySelector(".leer")) {
        list.innerHTML = '<div class="card leer"><div class="gross">Alles erledigt.</div><div class="muted">Schlägt der Agent etwas vor, erscheint es hier ohne Neuladen.</div></div>';
      }
      return;
    }
    list.querySelector(".leer")?.remove();
    const neu = new Map(proposals.map((p) => [p.proposal_id, p.display_hash]));
    Array.from(list.children).forEach((el) => {
      const { proposalId: id, rueckblick } = el.dataset;
      // Ändert sich beim Rückblick der Stand im Ziel, wird die Karte neu gezeichnet. Sonst wiese das Gate jeden Klick darauf ab.
      if (!id || !neu.has(id) || (rueckblick && rueckblick !== neu.get(id))) el.remove();
    });
    const vorhanden = new Map(Array.from(list.children).map((el) => [el.dataset.proposalId, el]));
    proposals.forEach((p) => {
      if (!vorhanden.has(p.proposal_id)) vorhanden.set(p.proposal_id, list.appendChild(p.stichprobe ? baueStichprobe(p) : p.rueckblick ? baueRueckblick(p) : baueKarte(p)));
      if (!p.stichprobe && !p.rueckblick) zeigeHinweise(vorhanden.get(p.proposal_id), p);  // auch bei Karten, die schon standen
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

  const WER_TEXT = { freigegeben: "Ja von", freigegeben_editiert: "Geändert von", abgelehnt: "Nein von", war_falsch: "Gemeldet von" };
  function renderLetzte(items) {
    $("recent-list").innerHTML = items.map((r) => {
      const cls = r.status === "EXECUTED" || r.status === "RECONCILED_OK" ? "pill-ok" : (r.status === "REJECTED" || r.status === "EXPIRED" ? "pill-err" : "pill-warn");
      const val = r.args?.daily_budget_eur !== undefined ? `${esc(r.args.daily_budget_eur)} EUR` : "";
      const k = r.proposal_id + ":" + r.status;
      const frisch = !ersterLauf && !bekannteEntscheidungen.has(k);
      bekannteEntscheidungen.add(k);
      return `<tr class="${frisch ? "frisch" : ""}"><td><span class="pill ${cls}" title="${esc(r.status)}">${esc(r.war_falsch ? "War falsch" : r.nur_protokolliert ? "Nur protokolliert" : STATUS_TEXT[r.status] || r.status)}</span></td><td><span class="mono">${esc(r.proposal_id)}</span><div class="muted ziel" style="overflow-wrap:anywhere">${esc(r.args?.campaign_id ?? r.args?.page ?? r.args?.slug ?? r.args?.report_id)}</div>${r.von ? `<div class="muted" data-von style="overflow-wrap:anywhere">${WER_TEXT[r.entscheidung] || "Von"} ${esc(r.von)}</div>` : ""}</td><td class="r wert num">${val}</td></tr>`;
    }).join("") || '<tr><td colspan="3" class="muted">Noch keine Entscheidungen.</td></tr>';
  }

  function renderHaengend(items) {
    // Karten bleiben stehen wie bei den offenen Vorschlägen, sonst gäbe es keine Lage, an der sich Verrutschen erkennen lässt
    const list = $("haengend-list");
    const soll = new Set(items.map((h) => h.proposal_id));
    Array.from(list.children).forEach((el) => { if (!soll.has(el.dataset.haengendId)) el.remove(); });
    const vorhanden = new Set(Array.from(list.children).map((el) => el.dataset.haengendId));
    items.filter((h) => !vorhanden.has(h.proposal_id)).forEach((h) => {
      const card = document.createElement("div");
      card.className = "card";
      card.dataset.haengendId = h.proposal_id;
      card.style.borderColor = "var(--err)";
      card.innerHTML = `<div class="row between"><div><strong>${esc(h.mandant_id)}</strong>${marke(h.mandant_id)} <span class="muted">freigegeben, aber nicht ausgeführt</span></div><span class="pill pill-err">Hängt</span></div>
        <div class="muted" style="margin:8px 0 12px">Vorschlag ${esc(h.proposal_id)}, Ja von ${esc(h.von)}. Im Zielsystem ist noch nichts passiert.</div>
        <div class="row"><button type="button" class="btn-approve" data-h="retry">Erneut ausführen</button><button type="button" class="btn-reject" data-h="discard">Verwerfen</button></div>`;
      const b = card.querySelector('[data-h="retry"]');
      const v = card.querySelector('[data-h="discard"]');
      let laeuft = false;
      v.addEventListener("click", async (e) => {
        if (laeuft || geradeVerrutscht(card, e)) return;
        laeuft = true; v.disabled = true; b.disabled = true;
        const { status, daten } = await api("/v1/live/discard", { method: "POST", body: JSON.stringify({ proposal_id: h.proposal_id }) });
        laeuft = false; v.disabled = false; b.disabled = notAus;
        await ladeUndMelde(status === 200 ? "Verworfen. Der Agent muss neu vorschlagen." : `Nicht verworfen: ${daten.grund || "HTTP " + status}`, status === 200 ? "info" : false);
      });
      b.addEventListener("click", async (e) => {
        if (laeuft || geradeVerrutscht(card, e)) return;
        laeuft = true; v.disabled = true; b.disabled = true; b.textContent = "Wird ausgeführt …";
        const { status, daten } = await api("/v1/live/retry", { method: "POST", body: JSON.stringify({ proposal_id: h.proposal_id }) });
        laeuft = false; v.disabled = false; b.disabled = notAus; b.textContent = "Erneut ausführen";
        if (status === 200 && (daten.ausgefuehrt || daten.nur_protokolliert)) await ladeUndMelde(daten.nur_protokolliert ? "Im zweiten Anlauf nur protokolliert. Für dieses Werkzeug ist kein Zielsystem angeschlossen." : "Ausgeführt im zweiten Anlauf.", daten.nur_protokolliert ? "info" : true);
        else await ladeUndMelde(`${ausgang(status, daten)}: ${daten.ausfuehrung?.grund || daten.grund || "HTTP " + status}`, false);
      });
      list.appendChild(card);
    });
  }

  // Rückfrage in einer eigenen Zeile unter dem Knopf: Ein Doppelklick trifft sie nicht.
  function frageNotAus(offen) {
    $("notaus-frage").style.display = offen ? "" : "none";
    $("notaus-btn").disabled = offen;
  }

  // Die Karte ist zu, bis jemand oben auf „Not-Aus“ tippt. Gilt der Not-Aus, ist sie immer offen.
  function oeffneNotAus(auf) {
    notAusOffen = auf;
    const zeigen = notAus || auf;
    $("notaus-karte").style.display = zeigen ? "" : "none";
    $("notaus-oeffnen").setAttribute("aria-expanded", String(zeigen));
    $("notaus-oeffnen").style.display = token && !notAus ? "" : "none";  // gilt er, sagt es die rote Karte
    if (!zeigen) frageNotAus(false);
  }

  function zeigeNotAus(n) {
    if (notAus && !n.aktiv) notAusOffen = false;
    notAus = Boolean(n.aktiv);
    oeffneNotAus(notAusOffen);
    $("notaus-karte").classList.toggle("alarm", notAus);
    $("notaus-titel").textContent = notAus ? "Not-Aus gilt" : "Not-Aus";
    $("notaus-pill").textContent = notAus ? "An" : "Aus";
    $("notaus-pill").className = "pill " + (notAus ? "pill-err" : "pill-idle");
    $("notaus-text").textContent = notAus
      ? `Seit ${formatZeit(n.seit)} Uhr, ausgelöst von ${n.von}. Grund: ${n.grund}. Freigeben und Ausführen sind gestoppt, Ablehnen geht weiter.`
      : "Hält alle Freigaben und Ausführungen an, bis du ihn aufhebst.";
    if (!notAusLaeuft) $("notaus-btn").textContent = notAus ? "Not-Aus aufheben" : "Not-Aus auslösen";
    $("notaus-btn").className = notAus ? "btn-ghost" : "btn-stopp";
    if (notAus) frageNotAus(false);
    // Das Gate lehnt bei Not-Aus selbst ab (423). Die Knöpfe zeigen es nur vorher.
    document.querySelectorAll(".btn-approve").forEach((b) => {
      const karte = b.closest("[data-proposal-id]");
      if (!beschaeftigt.has(karte?.dataset.proposalId)) b.disabled = notAus || karte?.dataset.veraltet === "ja" || Boolean(karte?.dataset.erstKlaeren);
    });
  }

  // Vorgänge mit unklarem Ausgang: erst im Ziel nachlesen, nach der Frist klärt ein Mensch mit Begründung.
  // Das Gate stellt erst beim Nachlesen auf „Mensch klärt“ um. Die Uhrzeit dafür ist auf die volle Minute aufgerundet.
  function renderUnklar(items) {
    const list = $("unklar-list");
    $("unklar-anzahl").textContent = String(items.length);
    $("unklar-kopf").style.display = items.length ? "" : "none";
    const schluessel = (u) => `${u.proposal_id}:${u.status}`;
    const soll = new Set(items.map(schluessel));
    Array.from(list.children).forEach((el) => { if (!soll.has(el.dataset.key)) el.remove(); });
    items.forEach((u) => {
      let card = Array.from(list.children).find((el) => el.dataset.key === schluessel(u));
      if (!card) {
        const mensch = u.status === "ESCALATED_MANUAL", laeuftNoch = u.status === "EXECUTING";
        card = document.createElement("div");
        card.className = laeuftNoch ? "card" : "card alarm";
        card.dataset.key = schluessel(u);
        card.dataset.unklarId = u.proposal_id;
        const felder = (u.karte || []).map((f) => `<dt>${esc(f.label)}</dt><dd>${esc(f.wert)}</dd>`).join("");
        card.innerHTML = `<div class="row between"><div><strong>${esc(u.mandant_id)}</strong>${marke(u.mandant_id)} ${laeuftNoch ? "" : '<span class="muted">Ausgang unklar bei</span> '}<span class="mono">${esc(u.tool_name)}</span></div><span class="pill ${laeuftNoch ? "pill-warn puls" : "pill-err"}">${mensch ? "Mensch klärt" : laeuftNoch ? "Läuft noch" : "Ausgang unklar"}</span></div>
          <dl class="felder">${felder}</dl>
          <div class="muted ziel"></div>
          ${mensch ? `<label class="muted" for="klaeren-${esc(u.proposal_id)}" style="display:block;margin-top:12px">Begründung (Pflicht)</label>
          <textarea id="klaeren-${esc(u.proposal_id)}" placeholder="Wo hast du nachgesehen?"></textarea>` : ""}
          ${laeuftNoch ? "" : `<div class="row" style="margin-top:12px">${mensch
            ? '<button type="button" data-u="angekommen">Ist angekommen</button><button type="button" data-u="nicht_ausgefuehrt">Ist nicht angekommen</button>'
            : '<button type="button" class="btn-primary" data-u="abgleich">Im Ziel nachlesen</button>'}</div>`}`;
        card.querySelectorAll("[data-u]").forEach((b) => b.addEventListener("click", () => klaere(u.proposal_id, b.dataset.u, card)));
        list.appendChild(card);
      }
      const wert = (budget, zustand) => (budget === null || budget === undefined ? "unbekannt" : `${budget} EUR${zustand === "PAUSED" ? ", pausiert" : ""}`);
      card.querySelector(".ziel").textContent = `Im Ziel vorher: ${wert(u.budget_vorher, u.zustand_vorher)}. Jetzt: ${wert(u.budget_jetzt, u.zustand_jetzt)}. `
        + (u.status === "ESCALATED_MANUAL" ? "Das Nachlesen blieb unklar. Sieh im Ziel nach und trag ein, was gilt."
          : u.status === "EXECUTING" ? "Der Aufruf ist unterwegs, das Ziel hat noch nicht geantwortet. Bitte nicht neu vorschlagen."
          : (Date.now() < u.entscheidbar_ab * 1000 ? `Der Aufruf kann noch ankommen, deshalb gibt es bis ${formatZeit(u.entscheidbar_ab)} Uhr kein „nicht ausgeführt“. ` : "")
          + `Das Gate schickt nichts noch einmal. Ist das Nachlesen auch um ${formatZeit(Math.ceil((u.mensch_ab + 1) / 60) * 60)} Uhr noch unklar, klärst du es von Hand.`);
    });
  }

  async function klaere(id, was, card) {
    const abgleich = was === "abgleich";
    const knoepfe = card.querySelectorAll("button");
    knoepfe.forEach((b) => { b.disabled = true; });
    const { status, daten } = await api(abgleich ? "/v1/reconcile" : "/v1/resolve", { method: "POST",
      body: JSON.stringify(abgleich ? { proposal_id: id } : { proposal_id: id, ergebnis: was, notiz: card.querySelector("textarea").value }) });
    knoepfe.forEach((b) => { b.disabled = false; });
    if (status === 200) await ladeUndMelde(`${STATUS_TEXT[daten.status] || daten.status}. ${daten.grund}`, daten.status === "ESCALATED_MANUAL" ? false : "info");
    else await ladeUndMelde(`Noch nicht geklärt: ${daten.grund || "HTTP " + status}`, false);
  }

  // Eine Zeile statt eines Diagramms: was die KI getan hat und was es höchstens gekostet hat
  function renderKi(modelle) {
    const zahl = (n, stellen) => n.toLocaleString("de-DE", { minimumFractionDigits: stellen, maximumFractionDigits: stellen });
    const saetze = modelle.map((m) => {
      if (!m.modell && !m.gelesen) return `${m.aufrufe} ${m.aufrufe === 1 ? "Aufruf" : "Aufrufe"} ohne brauchbare Antwort, Kosten nicht bekannt`;
      const kosten = m.kosten_usd === null ? "Kosten nicht bekannt" : `rund ${zahl(m.kosten_usd * 100, 2)} US-Cent nach Listenpreis`;
      return `${m.modell || "Modell nicht bekannt"}: ${m.aufrufe} ${m.aufrufe === 1 ? "Antwort" : "Antworten"}, davon ${m.ohne_ergebnis} unbrauchbar, im Mittel ${zahl(m.dauer_ms / 1000, 1)} Sekunden, ${kosten}`;
    });
    $("ki-zeile").textContent = `KI in den letzten 24 Stunden. ${saetze.length ? saetze.join(". ") : "Kein Aufruf"}.`;
  }

  // Probelauf: zählt interne Schritte. Einschalten geht erst nach genug fehlerfreien Fällen, das prüft das Gate.
  function renderProbelauf(items) {
    $("probelauf-kopf").style.display = items.length ? "" : "none";
    const list = $("probelauf-list");
    const schluessel = (p) => `${p.mandant_id}|${p.agent_id}|${p.tool_name}`;
    const soll = new Set(items.map(schluessel));
    Array.from(list.children).forEach((el) => { if (!soll.has(el.dataset.key)) el.remove(); });
    items.forEach((p) => {
      let card = Array.from(list.children).find((el) => el.dataset.key === schluessel(p));
      if (!card) {
        card = document.createElement("div");
        card.className = "card";
        card.dataset.key = schluessel(p);
        card.innerHTML = `<div class="row between"><div><strong>${esc(p.mandant_id)}</strong>${marke(p.mandant_id)} <span class="mono">${esc(p.tool_name)}</span></div><span class="pill"></span></div>
          <div class="muted stand" style="margin:4px 0 10px"></div>
          <form class="row"><div style="flex:1 1 240px"><input type="text" autocomplete="off" maxlength="1000" aria-label="Grund für ${esc(p.tool_name)} bei ${esc(p.mandant_id)}" placeholder="Grund (Pflicht)" /></div><button type="submit"></button></form>`;
        card.querySelector("form").addEventListener("submit", (e) => { e.preventDefault(); stelleStufe(card); });
        card.querySelector("input").addEventListener("input", (e) => merkeGemeint(e.target, card.stand.aktiv));
        list.appendChild(card);
      }
      card.stand = p;
      const pill = card.querySelector(".pill");
      pill.textContent = p.aktiv ? "Stufe 1" : `${p.treffer} von ${p.schwelle}`;
      pill.className = "pill num " + (p.aktiv ? "pill-ok" : "pill-idle");
      const abweichungen = p.gesamt - p.treffer;
      card.querySelector(".stand").textContent = p.aktiv && !p.frei
        ? "Auf Stufe 1 gestellt. Solange der Not-Aus gilt, läuft auch dieser Schritt nicht allein."
        : p.aktiv && p.stichprobe_wartet ? "Auf Stufe 1 gestellt. Bis die Stichprobe angesehen ist, wartet der nächste Fall auf deinen Klick."
        : p.aktiv ? `Läuft ohne Klick seit ${formatZeit(p.seit)} Uhr, eingeschaltet von ${p.von}. Eine Ablehnung, eine Änderung oder ein als falsch gemeldeter Fall stellt es zurück auf Stufe 2.`
        : (p.reif ? `${p.treffer} Fälle ohne Abweichung. Du kannst diesen Schritt auf Stufe 1 stellen.`
          : (abweichungen ? `${abweichungen} ${abweichungen === 1 ? "Abweichung" : "Abweichungen"} in den letzten ${p.gesamt} Fällen. Bleibt auf Stufe 2.`
            : `Wartet auf deinen Klick. Ab ${p.schwelle} Fällen ohne Abweichung kannst du diesen Schritt auf Stufe 1 stellen.`));
      card.querySelector("form").style.display = p.aktiv || p.reif ? "" : "none";
      card.querySelector("button").textContent = p.aktiv ? "Zurück auf Stufe 2" : "Auf Stufe 1 stellen";
    });
  }

  async function stelleStufe(card) {
    const p = card.stand, knopf = card.querySelector("button"), feld = card.querySelector("input");
    if (knopf.disabled || inzwischenUmgeschaltet(feld, p.aktiv)) return;
    knopf.disabled = true;
    const { status, daten } = await api("/v1/stufe1", { method: "POST", body: JSON.stringify({
      aktion: p.aktiv ? "ausschalten" : "einschalten", mandant_id: p.mandant_id, agent_id: p.agent_id, tool_name: p.tool_name, grund: feld.value }) });
    knopf.disabled = false;
    if (status === 200) {
      leereGrund(feld);
      await ladeUndMelde(daten.aktiv ? `${p.tool_name} läuft jetzt auf Stufe 1, ohne Klick.` : `${p.tool_name} wartet wieder auf deinen Klick.`, "info");
    } else await ladeUndMelde(`Stufe nicht geändert: ${daten.grund || "HTTP " + status}`, false);
  }

  // Sammelbericht: was auf Stufe 1 ohne Klick durchging. "War falsch" ist ein Nein im Nachhinein, der Bereich geht zurück auf Klick.
  function renderOhneKlick({ gesamt, faelle }) {
    $("auto-kopf").style.display = $("auto-hinweis").style.display = gesamt ? "" : "none";
    $("auto-anzahl").textContent = gesamt;
    $("auto-hinweis").textContent = (gesamt > faelle.length ? `Hier stehen die ${faelle.length} neuesten von ${gesamt}. ` : "") + "Meldest du einen als falsch, wartet der nächste Schritt dieser Art wieder auf deinen Klick.";
    $("auto-mehr").style.display = gesamt > faelle.length ? "" : "none";
    const list = $("auto-list");
    const soll = new Set(faelle.map((f) => f.proposal_id));
    Array.from(list.children).forEach((el) => { if (!soll.has(el.dataset.autoId) && !el.querySelector("input").value) el.remove(); });  // wer gerade schreibt, behält seine Karte
    faelle.forEach((f, i) => {
      if (Array.from(list.children).some((el) => el.dataset.autoId === f.proposal_id)) return;  // ein halb getippter Grund bleibt stehen
      const card = document.createElement("div");
      card.className = "card";
      card.dataset.autoId = f.proposal_id;
      card.innerHTML = `<div style="overflow-wrap:anywhere"><strong>${esc(f.mandant_id)}</strong>${marke(f.mandant_id)} <span class="mono">${esc(f.tool_name)}</span> für <span class="mono">${esc(f.karte[0]?.wert)}</span></div>
        <div class="muted" style="margin:4px 0 0">Durchgelassen ${esc(formatZeit(f.created_at))} Uhr, Agent ${esc(f.agent_id)}</div>
        <details><summary>Ansehen oder als falsch melden</summary>
          <dl class="felder">${f.karte.map((k) => `<dt>${esc(k.label)}</dt><dd>${esc(k.wert)}</dd>`).join("")}</dl>
          <form class="row"><div style="flex:1 1 240px"><input type="text" autocomplete="off" maxlength="1000" aria-label="Was war falsch an ${esc(f.karte[0]?.wert)}" placeholder="Was war falsch? (Pflicht)" /></div><button type="submit" class="btn-reject">War falsch</button></form>
        </details>`;
      card.querySelector("form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const knopf = card.querySelector("button");
        if (knopf.disabled) return;
        knopf.disabled = true;
        const { status, daten } = await api("/v1/live/decide", { method: "POST", body: JSON.stringify({ proposal_id: f.proposal_id, decision: "reject", notiz: card.querySelector("input").value }) });
        knopf.disabled = false;
        if (status === 200 || status === 409) card.remove();
        await ladeUndMelde(status === 0 ? "Keine Antwort, der Ausgang ist offen. Melde den Fall noch einmal. War er schon gemeldet, sagt das Gate es." : status === 200 ? falschGemeldet(f) : `Nicht gemeldet: ${daten.entscheidung?.grund || daten.grund || "HTTP " + status}`, status === 200 ? "info" : false);
      });
      list.insertBefore(card, list.children[i] || null);
    });
  }

  function renderSperren(sperren) {
    $("sperren-kopf").style.display = sperren.length ? "" : "none";
    const list = $("sperren-list");
    const schluessel = (s) => `${s.mandant_id}|${s.tool_name}|${s.ziel}|${s.seit}`;
    const soll = new Set(sperren.map(schluessel));
    Array.from(list.children).forEach((el) => { if (!soll.has(el.dataset.key)) el.remove(); });
    sperren.forEach((s) => {
      if (Array.from(list.children).some((el) => el.dataset.key === schluessel(s))) return;  // ein halb getippter Grund bleibt stehen
      const card = document.createElement("div");
      card.className = "card";
      card.dataset.key = schluessel(s);
      card.innerHTML = `<div style="overflow-wrap:anywhere"><strong>${esc(s.mandant_id)}</strong>${marke(s.mandant_id)} <span class="mono">${esc(s.tool_name)}</span> für <span class="mono">${esc(s.ziel)}</span></div>
        <div class="muted" style="margin:4px 0 10px;overflow-wrap:anywhere">Gesperrt seit ${esc(formatZeit(s.seit))} Uhr von ${esc(s.von)}${s.notiz ? `. Notiz: ${esc(s.notiz)}` : ""}</div>
        <form class="row"><div style="flex:1 1 240px"><input type="text" autocomplete="off" maxlength="1000" aria-label="Grund zum Aufheben für ${esc(s.ziel)}" placeholder="Grund (Pflicht)" /></div><button type="submit">Sperre aufheben</button></form>`;
      card.querySelector("form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const knopf = card.querySelector("button");
        if (knopf.disabled) return;
        knopf.disabled = true;
        const { status, daten } = await api("/v1/ziel-sperre", { method: "POST", body: JSON.stringify({ mandant_id: s.mandant_id, tool_name: s.tool_name, ziel: s.ziel, grund: card.querySelector("input").value }) });
        knopf.disabled = false;
        await ladeUndMelde(status === 200 ? "Sperre aufgehoben. Der abgelehnte Inhalt selbst bleibt gesperrt." : `Nicht aufgehoben: ${daten.grund || "HTTP " + status}`, status === 200 ? "info" : false);
      });
      list.appendChild(card);
    });
  }

  // Ein Nein zurücknehmen: das gibt nichts frei, der Agent darf nur wieder fragen
  function renderNeins({ gesamt, faelle }) {
    $("neins").style.display = gesamt ? "" : "none";
    $("neins-anzahl").textContent = gesamt;
    $("neins-mehr").style.display = gesamt > faelle.length ? "" : "none";
    const list = $("neins-list");
    const soll = new Set(faelle.map((f) => f.proposal_id));
    Array.from(list.children).forEach((el) => { if (!soll.has(el.dataset.neinId)) el.remove(); });
    faelle.forEach((f, i) => {
      if (Array.from(list.children).some((el) => el.dataset.neinId === f.proposal_id)) return;  // ein halb getippter Grund bleibt stehen
      const card = document.createElement("div");
      card.className = "card";
      card.dataset.neinId = f.proposal_id;
      card.innerHTML = `<div style="overflow-wrap:anywhere"><strong>${esc(f.mandant_id)}</strong>${marke(f.mandant_id)} <span class="mono">${esc(f.tool_name)}</span></div>
        <dl class="felder">${f.karte.map((k) => `<dt>${esc(k.label)}</dt><dd>${esc(k.wert)}</dd>`).join("")}</dl>
        <div class="muted" style="margin:4px 0 10px;overflow-wrap:anywhere">Nein von ${esc(f.von)}, ${esc(formatZeit(f.seit))} Uhr${f.notiz ? `. Notiz: ${esc(f.notiz)}` : ""}</div>
        <form class="row"><div style="flex:1 1 240px"><input type="text" autocomplete="off" maxlength="1000" aria-label="Grund, das Nein zu ${esc(f.karte[0]?.wert)} zurückzunehmen" placeholder="Grund (Pflicht)" /></div><button type="submit">Nein zurücknehmen</button></form>`;
      card.querySelector("form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const knopf = card.querySelector("button");
        if (knopf.disabled) return;
        knopf.disabled = true;
        const { status, daten } = await api("/v1/inhalts-sperre", { method: "POST", body: JSON.stringify({ proposal_id: f.proposal_id, grund: card.querySelector("input").value }) });
        knopf.disabled = false;
        await ladeUndMelde(status === 200 ? `Nein zurückgenommen. ${daten.ziel_gesperrt ? "Das Ziel selbst ist noch gesperrt." : "Schlägt der Agent es neu vor, entscheidest du neu."}` : `Nicht zurückgenommen: ${daten.grund || "HTTP " + status}`, status === 200 ? "info" : false);
      });
      list.insertBefore(card, list.children[i] || null);
    });
  }

  // Erst die neue Liste, dann die Meldung (30.12.): Sonst steht „Als falsch gemeldet“ kurz neben dem alten Stand.
  // Scheitert das Laden oder dauert es, kommt die Meldung trotzdem und sagt es dazu.
  async function ladeUndMelde(text, art) {
    const wer = token;
    const geladen = await Promise.race([ladeAlles().catch(() => false), new Promise((fertig) => setTimeout(fertig, 4000))]);
    if (geladen === null || (geladen === undefined && token !== wer)) return;  // inzwischen abgemeldet
    zeigeBanner(geladen ? text : `${text}${/[.!?]$/.test(text) ? "" : "."} Die Ansicht darunter ist noch nicht neu geladen.`, art);
  }

  // true: die Ansicht ist neu. false: Laden gescheitert. null: inzwischen abgemeldet.
  async function ladeAlles() {
    if (!token) return null;
    const gefragt = token;
    const { status, daten } = await api(`/v1/live/overview?ohne_klick=${ohneKlickZahl}&neins=${neinZahl}`);
    if (token !== gefragt) return null;
    if (status === 401 || status === 403) {
      sessionStorage.removeItem(STORAGE_KEY);
      token = "";
      aktualisiereAuthUI();
      zeigeBanner(daten.grund || "Token abgelehnt.", false);
      return false;
    }
    if (status !== 200) {
      zeigeBanner(daten.grund || "Live-Ansicht konnte nicht laden.", false);
      return false;
    }
    const kette = daten.kette || {};
    const pill = $("audit-pill");
    const luecken = kette.luecken ? `, ${kette.luecken} ${kette.luecken === 1 ? "Lücke" : "Lücken"}` : "";
    pill.textContent = kette.gueltig ? `Audit-Kette gültig (${kette.eintraege || 0})${luecken}` : "Audit-Kette gebrochen";
    pill.className = "pill " + (!kette.gueltig ? "pill-err" : luecken ? "pill-warn" : "pill-ok");
    pill.title = kette.fehler || (luecken ? "Das Schreiben brach mitten in einer Zeile ab. Der nächste Eintrag nennt die Stelle." : "Prüfung der hash-verketteten Audit-Kette");

    ich = daten.ich;  // vor den Karten: der Rückblick sagt „dein Grund“ nur zu dem, der ihn schrieb
    renderEingang(daten.proposals || [], daten.stichproben || [], daten.rueckblick || []);
    renderZiele(daten.ziel_zustaende || []);
    renderLetzte(daten.letzte || []);
    renderHaengend(daten.haengend || []);
    renderUnklar(daten.unklar || []);
    renderProbelauf(daten.probelauf || []);
    renderOhneKlick(daten.ohne_klick || { gesamt: 0, faelle: [] });
    renderKi(daten.ki || []);
    renderSperren(daten.ziel_sperren || []);
    renderNeins(daten.inhalts_sperren || { gesamt: 0, faelle: [] });
    zeigeNotAus(daten.not_aus || {});
    $("auth-titel").textContent = `Verbunden als ${ich}`;
    ersterLauf = false;
    return true;
  }

  // „Nicht ausgeführt“ nur, wenn es feststeht. Status 0: die Antwort fehlt. Das Gate kann trotzdem ausgeführt haben (24.12.)
  function ausgang(status, daten) {
    if (daten.ausfuehrung?.error === "outcome_unknown" || daten.error === "internal_error") return "Ausgang unklar";
    if (daten.ausgefuehrt || daten.nur_protokolliert) return daten.ausgefuehrt ? "Ausgeführt" : "Nur protokolliert";
    return status === 0 ? "Keine Antwort, der Ausgang ist offen" : "Nicht ausgeführt";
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
        body: JSON.stringify({ proposal_id: proposalId, decision, notiz, display_hash: card.dataset.displayHash,
          ...(decision === "reject" && card.querySelector("[data-reichweite]")?.checked ? { reichweite: "ziel" } : {}) }),
      });
      if (status === 200 && (daten.ausgefuehrt || daten.nur_protokolliert)) {
        const neu = daten.ausfuehrung?.neuer_zustand?.daily_budget_eur;
        const ketteOk = daten.kette?.gueltig ? "Audit-Kette gültig" : "Audit-Kette gebrochen";
        notizen.delete(proposalId);
        card.classList.add("karte-weg");
        if (daten.nur_protokolliert) await ladeUndMelde(`Freigegeben und nur protokolliert. Für dieses Werkzeug ist kein Zielsystem angeschlossen. ${ketteOk}.`, "info");
        else await ladeUndMelde(`Ausgeführt${neu !== undefined ? `: neues Budget ${neu} EUR` : ""}. ${ketteOk}.`, true);
      } else if (status === 200 && daten.entscheidung?.status === "REJECTED") {
        notizen.delete(proposalId);
        card.classList.add("karte-weg");
        await ladeUndMelde(daten.entscheidung.reichweite === "ziel" ? "Abgelehnt. Für dieses Ziel kommt mit diesem Werkzeug nichts mehr, bis du es aufhebst."
          : "Abgelehnt. Derselbe Vorschlag ist gesperrt, bis du das Nein zurücknimmst.", "info");
      } else {
        const grund = daten.grund || daten.entscheidung?.grund || daten.ausfuehrung?.grund || `HTTP ${status}`;
        // Senior-Review W6: Karte bleibt bedienbar, solange der Vorschlag noch offen gelistet ist
        buttons.forEach((b) => { b.disabled = false; });
        btn.textContent = alterText;
        await ladeUndMelde(`${ausgang(status, daten)}: ${grund}`, false);
      }
    } finally {
      beschaeftigt.delete(proposalId);
    }
  }

  function aktualisiereAuthUI() {
    const aktiv = Boolean(token);
    $("live-area").style.display = aktiv ? "block" : "none";
    $("token-form").style.display = aktiv ? "none" : "flex";
    $("auth-card").className = aktiv ? "" : "card";
    if (!aktiv) notAus = notAusOffen = false;
    oeffneNotAus(notAusOffen);
    $("logout-btn").style.display = aktiv ? "inline-block" : "none";
    $("auth-titel").textContent = aktiv ? "Verbunden als Reviewer" : "Reviewer-Token";
    if (!aktiv) {
      $("proposals-list").replaceChildren();  // Halb getippte Gründe und „Das hast du geschrieben“ gehören der Person, die gerade geht
      $("audit-pill").textContent = "Nicht verbunden";
      $("audit-pill").className = "pill pill-idle";
      if (timerId) { clearInterval(timerId); timerId = null; }
    } else if (!timerId) {
      timerId = setInterval(ladeAlles, 2000);
    }
  }

  $("neins-mehr").addEventListener("click", () => { neinZahl += 50; ladeAlles(); });
  $("auto-mehr").addEventListener("click", () => { ohneKlickZahl += 50; ladeAlles(); });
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

  $("notaus-grund").addEventListener("input", (e) => merkeGemeint(e.target, notAus));
  $("notaus-form").addEventListener("submit", (e) => {
    e.preventDefault();
    if (notAusLaeuft || inzwischenUmgeschaltet($("notaus-grund"), notAus)) return;
    if ($("notaus-grund").value.trim().length < 5) {
      zeigeBanner("Not-Aus nicht geändert: Bitte zuerst einen Grund eintragen (mindestens 5 Zeichen).", false);
      $("notaus-grund").focus();
      return;
    }
    if (notAus) { schalteNotAus(false); return; }
    frageNotAus(true);
    $("notaus-ja").focus();
  });
  $("notaus-nein").addEventListener("click", () => { oeffneNotAus(false); $("notaus-oeffnen").focus(); });
  $("notaus-oeffnen").addEventListener("click", () => {
    oeffneNotAus(!notAusOffen);
    if (notAusOffen) $("notaus-grund").focus();
  });
  $("notaus-ja").addEventListener("click", () => {
    if (!notAusLaeuft && !inzwischenUmgeschaltet($("notaus-grund"), notAus)) schalteNotAus(true);
  });

  async function schalteNotAus(ausloesen) {
    notAusLaeuft = true;
    const { status, daten } = await api("/v1/not-aus", { method: "POST",
      body: JSON.stringify({ aktion: ausloesen ? "ausloesen" : "aufheben", grund: $("notaus-grund").value }) });
    notAusLaeuft = false;
    frageNotAus(false);
    if (status === 200) {
      leereGrund($("notaus-grund"));
      await ladeUndMelde(ausloesen ? "Not-Aus gilt. Nichts wird freigegeben oder ausgeführt." : "Not-Aus aufgehoben. Tickets von vorher gelten nicht mehr.", ausloesen ? false : "info");
    } else {
      await ladeUndMelde(`Not-Aus nicht geändert: ${daten.grund || "HTTP " + status}`, false);
    }
  }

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


# Diese Wege packt der Server selbst aus, die übrigen das Gate. Je Weg: Name im Protokoll, wofür das Token nötig ist, erlaubte Felder.
NUR_REVIEWER: dict[str, tuple[str, str, frozenset[str]]] = {
    "/v1/live/discard": ("live.discard", "Verwerfen", frozenset({"proposal_id"})),
    "/v1/live/retry": ("live.retry", "Erneutes Ausführen", frozenset({"proposal_id"})),
    "/v1/live/decide": ("live.decide", "Live-Freigabe", ENTSCHEID_FELDER | {"proposal_id"}),
    "/v1/reconcile": ("execute.reconcile", "Abgleich", frozenset({"proposal_id"})),
    "/v1/resolve": ("execute.resolve", "Klären", frozenset({"proposal_id", "ergebnis", "notiz"})),
    "/v1/not-aus": ("not_aus", "Not-Aus", frozenset({"aktion", "grund"})),
}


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
            if self.command == "POST" and 400 <= status_code < 500 and gate.eintraege_dieses_threads() == self._vor_der_anfrage:
                # Jede abgewiesene Anfrage steht im Protokoll (30.12.). Hat sie bis hier niemand eingetragen, geschieht es an dieser einen Stelle.
                akteur = gate.identifiziere_akteur(self.headers.get("X-Api-Token")) or ("unbekannt", "unbekannt")
                gate._log_audit(event="http.abgewiesen", status_code=status_code, akteur_rolle=akteur[0], akteur_id=akteur[1],
                                details={"pfad": urlsplit(self.path).path, "fehler": payload.get("error"), "grund": payload.get("grund")})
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
                akteur = self._rolle_oder_abweisen(
                    event_prefix="live.overview",
                    pfad=pfad,
                    erlaubte_rollen=("reviewer",),
                    grund="Live-Übersicht erfordert ein gültiges Reviewer-Token.",
                )
                if not akteur:
                    return
                frage = parse_qs(urlsplit(self.path).query)
                wunsch, neins = ((frage.get(f) or ["50"])[0] for f in ("ohne_klick", "neins"))
                if not all(re.fullmatch(r"[1-9][0-9]{0,5}", w) for w in (wunsch, neins)):
                    self._sende_json(400, {"error": "bad_request", "grund": "ohne_klick und neins sind ganze Zahlen von 1 bis 999999."})
                    return
                gate.verwerfe_abgelaufene_freigaben()
                gate.hole_verwaiste()  # sonst fehlt ein abgebrochener Aufruf bis zum Neustart in der Liste
                self._sende_json(
                    200,
                    {
                        "ich": akteur[1],
                        "proposals": liste_offene_proposals(gate),
                        "stichproben": gate.liste_stichproben(),
                        "rueckblick": gate.liste_rueckblick(),
                        "ziel_zustaende": liste_ziel_zustaende(gate),
                        "letzte": liste_letzte_entscheidungen(gate),
                        "haengend": liste_haengende_freigaben(gate),
                        "unklar": liste_unklare_ausgaenge(gate),
                        "not_aus": gate.not_aus_status(),
                        "probelauf": gate.liste_probelauf(),
                        "ohne_klick": gate.liste_ohne_klick(int(wunsch)),
                        "ki": ki_zahlen(gate),
                        "ziel_sperren": gate.liste_ziel_sperren(),
                        "inhalts_sperren": gate.liste_inhalts_sperren(int(neins)),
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
                akteur = self._rolle_oder_abweisen(
                    event_prefix="proposals.status",
                    pfad=pfad,
                    erlaubte_rollen=("agent", "reviewer"),
                    grund="Status-Abfrage erfordert ein gültiges Agent- oder Reviewer-Token.",
                )
                if not akteur:
                    return
                proposal_id = status_match.group(1)
                status = lese_proposal_status(gate, proposal_id, nur_agent=akteur[1] if akteur[0] == "agent" else None)
                if status is None:
                    self._sende_json(404, {"error": "not_found", "grund": f"Proposal '{proposal_id}' nicht gefunden."})
                    return
                self._sende_json(200, status)
                return
            if pfad == "/v1/not-aus":
                akteur = self._rolle_oder_abweisen(event_prefix="not_aus.status", pfad=pfad, erlaubte_rollen=("reviewer", "executor", "agent"),
                                                   grund="Not-Aus-Status nur mit gültigem Token.")
                if akteur:  # wer ihn ausgelöst hat, sieht nur ein Reviewer
                    self._sende_json(200, {k: v for k, v in gate.not_aus_status().items() if k != "von" or akteur[0] == "reviewer"})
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
            self._vor_der_anfrage = gate.eintraege_dieses_threads()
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
                    self._sende_json(500, {"error": "internal_error", "grund": "Interner Fehler. Ob etwas ausgeführt wurde, ist offen. Bitte erst in der Liste nachsehen, dann wiederholen."})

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

            if pfad in NUR_REVIEWER:  # erst das Token, dann die Form (30.12.): Wer hier nichts darf, erfährt auch nicht, was an der Anfrage fehlt
                name, wofuer, felder = NUR_REVIEWER[pfad]
                live_akteur = self._rolle_oder_abweisen(event_prefix=name, pfad=pfad, erlaubte_rollen=("reviewer",),
                                                        grund=f"{wofuer} erfordert ein gültiges Reviewer-Token.")
                if not live_akteur:
                    return
                daten, fehler = lies_anfrage(daten, felder)
                proposal_id = daten.get("proposal_id", "").strip()
                if not fehler and "proposal_id" in felder and not PROPOSAL_ID.fullmatch(proposal_id):
                    fehler = "Ungültige proposal_id."
                if fehler:
                    self._sende_json(400, {"error": "bad_request", "grund": fehler})
                    return
            if pfad == "/v1/live/discard":
                # Hängende Freigabe vom Reviewer verwerfen (Senior-Review R3)
                weg = gate.verwerfe_abgelaufene_freigaben(nur_id=proposal_id, sofort=True, akteur=live_akteur)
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
                gefunden = lese_freigabe_ticket(gate, proposal_id)
                gate.verwerfe_abgelaufene_freigaben()
                gefunden = lese_freigabe_ticket(gate, proposal_id) if gefunden else None
                stand = None if gefunden else lese_proposal_status(gate, proposal_id)
                if stand and stand["status"] in SCHON_GESENDET:
                    # Der erste Anlauf kam doch noch dran: sagen, was daraus wurde, statt „nicht ausgeführt“ (26.12.)
                    exec_code, exec_res = lies_nach_worker_fehler(gate, proposal_id, 409, {"error": "replay_blocked"}, stand)
                    self._sende_json(409 if exec_code == 200 else exec_code, {"grund": "Der erste Anlauf ist schon durch, dieser Klick hat nichts mehr ausgelöst.", "ausfuehrung": exec_res, "ausgefuehrt": stand["ausgefuehrt"], "nur_protokolliert": stand["nur_protokolliert"], "kette": gate.pruefe_audit_kette()})
                    return
                if not gefunden:
                    self._sende_json(409, {"error": "nothing_to_retry", "grund": "Keine hängende Freigabe mit dieser ID."})
                    return
                ticket, final_args = gefunden
                exec_code, exec_res = worker_fuehre_ticket_aus(
                    server_port=int(self.server.server_address[1]), token=gate.executor_token, ticket=ticket, final_args=final_args
                )
                exec_code, exec_res = lies_nach_worker_fehler(gate, proposal_id, exec_code, exec_res)
                gate._log_audit(
                    event="live.retry",
                    status_code=exec_code,
                    akteur_rolle=live_akteur[0],
                    akteur_id=live_akteur[1],
                    details={"proposal_id": proposal_id, "pfad": pfad},
                )
                nur_protokolliert = exec_code == 200 and gate.nur_protokolliert(proposal_id)
                self._sende_json(exec_code, {"ausfuehrung": exec_res, "ausgefuehrt": exec_code == 200 and not nur_protokolliert, "nur_protokolliert": nur_protokolliert, "kette": gate.pruefe_audit_kette()})
                return

            if pfad == "/v1/live/decide":
                daten.pop("proposal_id")  # gehört zur Route, das Gate kennt nur die Felder der Entscheidung
                code, decide_res = gate.entscheide_proposal(token, proposal_id, daten)
                if code != 200 or decide_res.get("status") != "APPROVED" or not decide_res.get("ticket"):
                    antwort = {"entscheidung": decide_res, "ausgefuehrt": False, "nur_protokolliert": False, "kette": gate.pruefe_audit_kette()}
                    stand = lese_proposal_status(gate, proposal_id) if code != 200 else None
                    if stand and stand["status"] in (*SCHON_GESENDET, "APPROVED"):
                        # Zweiter Klick oder zweiter Tab: Sagen, was aus dem ersten wurde, statt „nicht ausgeführt“ (26.12.)
                        exec_code, antwort["ausfuehrung"] = lies_nach_worker_fehler(gate, proposal_id, 409, {"error": "replay_blocked"}, stand)
                        if stand["status"] == "APPROVED":
                            exec_code = 504
                            antwort["ausfuehrung"] = {"error": "outcome_unknown", "status": "APPROVED", "proposal_id": proposal_id,
                                                      "grund": "Schon freigegeben, die Ausführung steht noch aus."}
                        code = code if exec_code == 200 else exec_code
                        antwort |= {"grund": "Dieser Vorschlag ist schon entschieden, dieser Klick hat nichts mehr ausgelöst."
                                             + (" Der Stand steht in der Liste." if exec_code != 200 else ""),
                                    "ausgefuehrt": stand["ausgefuehrt"], "nur_protokolliert": stand["nur_protokolliert"]}
                    self._sende_json(code, antwort)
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
                exec_code, exec_res = lies_nach_worker_fehler(gate, proposal_id, exec_code, exec_res)
                nur_protokolliert = exec_code == 200 and gate.nur_protokolliert(proposal_id)
                self._sende_json(
                    exec_code,
                    {
                        "entscheidung": {
                            "status": decide_res["status"],
                            "editiert": decide_res.get("editiert", False),
                            "final_args": decide_res.get("final_args"),
                        },
                        "ausfuehrung": exec_res,
                        "ausgefuehrt": exec_code == 200 and not nur_protokolliert,
                        "nur_protokolliert": nur_protokolliert,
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
                code, res = gate.gleiche_ab(token, proposal_id)
                self._sende_json(code, res)
                return

            # Not-Aus (21.12.): nur Reviewer, mit Grund. Der MCP-Proxy hält nur das Agent-Token und bietet ihn nicht an.
            if pfad == "/v1/not-aus":
                aktion = daten.get("aktion", "").strip().lower()
                if aktion not in ("ausloesen", "aufheben"):
                    self._sende_json(400, {"error": "bad_request", "grund": "aktion muss 'ausloesen' oder 'aufheben' sein."})
                    return
                setze = gate.loese_not_aus if aktion == "ausloesen" else gate.hebe_not_aus_auf
                code, res = setze(token, daten.get("grund", ""))
                self._sende_json(code, res)
                return

            if pfad == "/v1/stufe1":  # Lücke 3 (24.12.): Rolle, Reife und Begründung prüft das Gate selbst
                code, res = gate.stelle_automatik(token, daten)
                self._sende_json(code, res)
                return

            if pfad == "/v1/inhalts-sperre":
                code, res = gate.hebe_inhalts_sperre_auf(token, daten)
                self._sende_json(code, res)
                return

            if pfad == "/v1/ziel-sperre":
                code, res = gate.hebe_ziel_sperre_auf(token, daten)
                self._sende_json(code, res)
                return

            if pfad == "/v1/resolve":
                code, res = gate.klaere_manuell(token, proposal_id, daten.get("ergebnis", ""), daten.get("notiz", ""))
                self._sende_json(code, res)
                return

            self._sende_json(404, {"error": "not_found"})

    class GateHTTPServer(ThreadingHTTPServer):
        ereignis_log = False  # nur main() schaltet die ruhige Ereigniszeile fürs Terminal ein
        request_queue_size = 128
        allow_reuse_address = True

    return GateHTTPServer((host, port), GateHandler)


def lies_personen(text: str) -> dict[str, str]:
    """GATE_REVIEWER_PERSONEN: „anna=token, ben=token“, je Person ein eigenes Token. Gibt Token -> Name zurück."""
    aus: dict[str, str] = {}
    for eintrag in filter(None, (e.strip() for e in text.split(","))):
        name, _, token = (t.strip() for t in eintrag.partition("="))
        if not name or not token or token in aus:
            raise ValueError("GATE_REVIEWER_PERSONEN braucht je Person „name=token“, mit Komma getrennt und kein Token doppelt.")
        aus[token] = name
    return aus


def main() -> None:
    # Fund C (21.12.): ohne eigene Tokens kein stiller Start mit den öffentlichen Demo-Tokens. Für die Demo GATE_DEMO=1 setzen.
    fehlend = [k for k in ("GATE_AGENT_TOKEN", "GATE_REVIEWER_TOKEN", "GATE_EXECUTOR_TOKEN", "GATE_HMAC_SECRET", "GATE_AUDIT_SECRET")
               if not os.environ.get(k)]
    if fehlend and os.environ.get("GATE_DEMO") != "1":
        print("Gate startet nicht: " + ", ".join(fehlend) + " fehlt. Für die lokale Demo mit öffentlichen Tokens GATE_DEMO=1 setzen.",
              file=sys.stderr)
        sys.exit(2)
    modell = os.environ.get("GATE_FLIESSTEXT_MODELL")  # haiku oder sonnet, sonst liest kein Modell mit
    basis = Path(os.environ.get("GATE_DATEN") or Path(__file__).resolve().parent / "data")
    try:
        gate = FreigabeGate(
            db_pfad=basis / "gate_demo.sqlite",
            audit_pfad=basis / "audit.jsonl",
            agent_token=os.environ.get("GATE_AGENT_TOKEN") or DEMO_AGENT_TOKEN,
            reviewer_token=os.environ.get("GATE_REVIEWER_TOKEN") or DEMO_REVIEWER_TOKEN,
            executor_token=os.environ.get("GATE_EXECUTOR_TOKEN") or DEMO_EXECUTOR_TOKEN,
            hmac_secret=os.environ.get("GATE_HMAC_SECRET") or DEMO_HMAC_SECRET,
            audit_secret=os.environ.get("GATE_AUDIT_SECRET") or DEMO_AUDIT_SECRET,
            weitere_reviewer_tokens=lies_personen(os.environ.get("GATE_REVIEWER_PERSONEN", "")),
            lies_fliesstext=FliesstextPruefer(claude_cli(modell)).lies if modell else None,
        )
    except (ValueError, DatenBelegt) as err:  # doppelte, leere oder namenlose Tokens, oder der Ordner gehört einem anderen Gate
        print(f"Gate startet nicht: {err}", file=sys.stderr)
        sys.exit(2)
    if not all(os.environ.get(k) for k in ("GATE_AGENT_TOKEN", "GATE_REVIEWER_TOKEN", "GATE_EXECUTOR_TOKEN", "GATE_HMAC_SECRET", "GATE_AUDIT_SECRET")):
        print("Hinweis: öffentliche Demo-Tokens aktiv. Für echten Betrieb alle fünf Variablen setzen: GATE_AGENT_TOKEN, GATE_REVIEWER_TOKEN, GATE_EXECUTOR_TOKEN, GATE_HMAC_SECRET, GATE_AUDIT_SECRET.", file=sys.stderr)
    port = int(os.environ.get("GATE_PORT", "8787"))
    try:
        server = erstelle_server(gate, host="127.0.0.1", port=port)
    except OSError as err:
        print(f"Gate startet nicht: Port {port} geht nicht ({err.strerror}). Mit GATE_PORT einen anderen wählen, zum Beispiel GATE_PORT=8790.", file=sys.stderr)
        sys.exit(2)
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
