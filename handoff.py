"""Kryptografische Bindung und Prüfung für Freigabe-Tickets (reine Python-Standardbibliothek).

Schließt zwei zentrale Lücken zwischen Klick im Cockpit und echter Ausführung:
1. TOCTOU (Time of Check to Time of Use): Ein kanonisches JSON + HMAC-SHA256-Siegel
   mit geheimem Server-Schlüssel verhindert jede heimliche Aenderung nach dem Klick.
2. Veraltete Welt & Ablaufzeit: State-Witness-Hash prüft den Ausgangszustand im Zielsystem,
   ticket_expires_at blockiert abgelaufene Freigaben Fail-Closed (410 GONE).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import time
from typing import Any


# Lücke 2 (21.12.): RFC 8785 (JCS) ohne neue Abhängigkeit. Auf dieser Teilmenge ergibt json.dumps mit sort_keys und
# kompakten Trennern dasselbe wie JCS: str, int im sicheren Bereich, bool, null, Listen, Objekte mit str-Schlüsseln.
# Keine floats (JCS formatiert Zahlen nach ECMAScript, Python nicht). Schlüssel nur aus der BMP: dort ist die Sortierung
# nach Codepunkten gleich der nach UTF-16-Einheiten, die JCS verlangt. Keine einzelnen Surrogate (kein gültiges UTF-8).
JCS_MAX_INT = 2**53 - 1


def _hat_einzelnes_surrogat(text: str) -> bool:
    return any(0xD800 <= ord(z) <= 0xDFFF for z in text)


def pruefe_jcs_teilmenge(wert: Any, pfad: str = "$") -> None:
    """Wirft ValueError, wenn der Wert außerhalb der Teilmenge liegt, auf der json.dumps gleich JCS ist."""
    if wert is None or isinstance(wert, bool):
        return
    if isinstance(wert, int):
        if not -JCS_MAX_INT <= wert <= JCS_MAX_INT:
            raise ValueError(f"{pfad}: Ganzzahl außerhalb von ±(2^53 - 1).")
        return
    if isinstance(wert, float):
        raise ValueError(f"{pfad}: Kommazahlen sind in kanonischen Freigabe-Daten verboten (auch NaN und Infinity).")
    if isinstance(wert, str):
        if _hat_einzelnes_surrogat(wert):
            raise ValueError(f"{pfad}: Text mit einzelnem Surrogat.")
        return
    if type(wert) is list:
        for i, el in enumerate(wert):
            pruefe_jcs_teilmenge(el, f"{pfad}[{i}]")
        return
    if type(wert) is dict:
        for k, v in wert.items():
            if not isinstance(k, str):
                raise ValueError(f"{pfad}: Schlüssel muss Text sein, nicht {type(k).__name__}.")
            if _hat_einzelnes_surrogat(k) or any(ord(z) > 0xFFFF for z in k):
                raise ValueError(f"{pfad}: Schlüssel nur aus Zeichen der BMP (Sortierung wie RFC 8785).")
            pruefe_jcs_teilmenge(v, f"{pfad}.{k}")
        return
    raise ValueError(f"{pfad}: Nicht unterstützter Datentyp für Kanonisierung: {type(wert).__name__}")


def kanonisches_json(daten: Any) -> str:
    """RFC 8785 (JCS) für die Teilmenge aus pruefe_jcs_teilmenge. Alles andere wirft ValueError."""
    pruefe_jcs_teilmenge(daten)
    return json.dumps(daten, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _typ_markierter_wert(wert: Any) -> Any:
    """Nur für das Audit-Log: markiert bool, int und float, damit 1, 1.0 und true verschieden hashen."""
    if isinstance(wert, bool):
        return {"__t__": "bool", "v": wert}
    if isinstance(wert, int):
        return {"__t__": "int", "v": wert}
    if isinstance(wert, float):
        if math.isnan(wert) or math.isinf(wert):
            raise ValueError("NaN oder Infinity sind im Audit-Log verboten.")
        return {"__t__": "float", "v": wert}
    if isinstance(wert, list):
        return [_typ_markierter_wert(el) for el in wert]
    if isinstance(wert, dict):
        return {str(k): _typ_markierter_wert(v) for k, v in wert.items()}
    if wert is None or isinstance(wert, str):
        return wert
    raise ValueError(f"Nicht unterstützter Datentyp im Audit-Log: {type(wert).__name__}")


def audit_json(daten: Any) -> str:
    """Kanonische Form für Audit-Einträge. Die dürfen Kommazahlen enthalten (etwa aenderung_pct), darum nicht JCS."""
    return json.dumps(_typ_markierter_wert(daten), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def erzeuge_sha256_hash(daten: Any) -> str:
    """Berechnet einen eindeutigen SHA-256-Fingerabdruck über das kanonische JSON."""
    text = kanonisches_json(daten).encode("utf-8")
    return "sha256:" + hashlib.sha256(text).hexdigest()


def erzeuge_payload_hash(mandant_id: str, tool_name: str, args: dict[str, Any], policy_version: str = "v3") -> str:
    """Bindet Mandant, Werkzeug, exakte Parameter und Policy-Stand in einen Hash."""
    return erzeuge_sha256_hash(
        {
            "mandant_id": mandant_id,
            "tool_name": tool_name,
            "args": args,
            "policy_version": policy_version,
        }
    )


def erzeuge_state_witness(ziel_zustand: dict[str, Any]) -> str:
    """Berechnet den Fingerabdruck des Ausgangszustands im Zielsystem (gegen externe Aenderungen)."""
    return erzeuge_sha256_hash(ziel_zustand)


def _berechne_hmac(daten_ohne_signatur: dict[str, Any], secret: str) -> str:
    """Drückt das geheime Server-Wachssiegel (HMAC-SHA256) auf die Ticket-Daten."""
    if not secret or len(secret) < 16:
        raise ValueError("Server-Secret für HMAC muss mindestens 16 Zeichen lang sein.")
    botschaft = kanonisches_json(daten_ohne_signatur).encode("utf-8")
    return hmac.new(secret.encode("utf-8"), botschaft, hashlib.sha256).hexdigest()


def signiere_ticket(
    *,
    proposal_id: str,
    mandant_id: str,
    tool_name: str,
    args: dict[str, Any],
    ziel_zustand_vorher: dict[str, Any],
    freigegeben_von: str,
    idempotency_key: str,
    display_hash: str,
    secret: str,
    gueltig_sekunden: int = 300,
    jetzt_ts: float | None = None,
    policy_version: str = "v3",
) -> dict[str, Any]:
    """Erstellt ein serverseitig versiegeltes Freigabe-Ticket mit Ablaufzeit und Ausgangszustand."""
    start_ts = int(time.time() if jetzt_ts is None else jetzt_ts)
    ticket_kern = {
        "proposal_id": proposal_id,
        "mandant_id": mandant_id,
        "tool_name": tool_name,
        "payload_hash": erzeuge_payload_hash(mandant_id, tool_name, args, policy_version=policy_version),
        "state_witness_hash": erzeuge_state_witness(ziel_zustand_vorher),
        "freigegeben_von": freigegeben_von,
        "idempotency_key": idempotency_key,
        "display_hash": display_hash,  # Lücke 4: welche Karte der Reviewer freigegeben hat, unter dem Siegel
        "policy_version": policy_version,
        "approved_at": start_ts,
        "ticket_expires_at": start_ts + int(gueltig_sekunden),
    }
    signatur = _berechne_hmac(ticket_kern, secret)
    return {
        **ticket_kern,
        "signatur_modus": "hmac-sha256",
        "hmac_signature": signatur,
    }


def pruefe_ticket(
    *,
    ticket: Any,
    laufzeit_mandant_id: str,
    laufzeit_tool_name: str,
    laufzeit_args: dict[str, Any],
    aktueller_ziel_zustand: dict[str, Any],
    secret: str,
    jetzt_ts: float | None = None,
) -> dict[str, Any]:
    """Prüft ein Freigabe-Ticket streng Fail-Closed vor der echten Ausführung.

    Rückgabe:
      {"gueltig": True, "status_code": 200, "code": "ok", "grund": "..."}
      oder
      {"gueltig": False, "status_code": 403|409|410, "code": "...", "grund": "..."}
    """
    if not isinstance(ticket, dict):
        return {
            "gueltig": False,
            "status_code": 403,
            "code": "ticket_fehlt",
            "grund": "Kein gültiges Freigabe-Ticket übergeben.",
        }

    pflichtfelder = (
        "proposal_id",
        "mandant_id",
        "tool_name",
        "payload_hash",
        "state_witness_hash",
        "freigegeben_von",
        "idempotency_key",
        "display_hash",
        "policy_version",
        "approved_at",
        "ticket_expires_at",
        "hmac_signature",
    )
    for feld in pflichtfelder:
        if feld not in ticket or ticket[feld] is None:
            return {
                "gueltig": False,
                "status_code": 403,
                "code": "ticket_unvollstaendig",
                "grund": f"Pflichtfeld '{feld}' fehlt im Ticket (Fail-Closed).",
            }

    # 1. Wachssiegel pruefen (zeitkonstanter Vergleich gegen Timing-Angriffe)
    ticket_kern = {k: ticket[k] for k in pflichtfelder if k != "hmac_signature"}
    try:
        erwartete_sig = _berechne_hmac(ticket_kern, secret)
    except ValueError as err:
        return {
            "gueltig": False,
            "status_code": 403,
            "code": "signatur_fehler",
            "grund": str(err),
        }

    if not hmac.compare_digest(str(ticket["hmac_signature"]).encode("utf-8"), erwartete_sig.encode("utf-8")):
        return {
            "gueltig": False,
            "status_code": 403,
            "code": "ungueltige_signatur",
            "grund": "HMAC-Wachssiegel ungültig. Ticket wurde manipuliert oder fremd erstellt.",
        }

    # 2. Ablaufzeit pruefen (Fail-Closed -> 403 bei ungueltigem Typ, 410 GONE bei Ablauf)
    expires_at = ticket["ticket_expires_at"]
    if isinstance(expires_at, bool) or not isinstance(expires_at, int):
        return {
            "gueltig": False,
            "status_code": 403,
            "code": "ticket_unvollstaendig",
            "grund": "ticket_expires_at muss eine Ganzzahl sein (Fail-Closed).",
        }
    pruef_ts = int(time.time() if jetzt_ts is None else jetzt_ts)
    if pruef_ts > expires_at:
        return {
            "gueltig": False,
            "status_code": 410,
            "code": "ticket_abgelaufen",
            "grund": "Freigabe-Ticket ist abgelaufen (Fail-Closed, bitte neu einreichen).",
        }

    # 3. Parameter- und Mandanten-Bindung gegen TOCTOU pruefen
    try:
        laufzeit_hash = erzeuge_payload_hash(
            laufzeit_mandant_id,
            laufzeit_tool_name,
            laufzeit_args,
            policy_version=str(ticket["policy_version"]),
        )
    except ValueError as err:
        return {
            "gueltig": False,
            "status_code": 403,
            "code": "ungueltige_parameter",
            "grund": str(err),
        }

    if not hmac.compare_digest(laufzeit_hash.encode("utf-8"), str(ticket["payload_hash"]).encode("utf-8")):
        return {
            "gueltig": False,
            "status_code": 403,
            "code": "toctou_parameter_geaendert",
            "grund": "Ausführungs-Parameter oder Mandant weichen vom freigegebenen Siegel ab (TOCTOU geblockt).",
        }

    # 4. State-Witness gegen externe Aenderung im Zielsystem pruefen
    aktueller_witness = erzeuge_state_witness(aktueller_ziel_zustand)
    if not hmac.compare_digest(aktueller_witness.encode("utf-8"), str(ticket["state_witness_hash"]).encode("utf-8")):
        return {
            "gueltig": False,
            "status_code": 409,
            "code": "agent.precondition_failed",
            "grund": "Zielsystem wurde seit dem Vorschlag extern verändert. Ausführung abgebrochen, um Aenderungen nicht zu überschreiben.",
        }

    return {
        "gueltig": True,
        "status_code": 200,
        "code": "ok",
        "grund": "HMAC-Siegel, Frist, Parameter und Ausgangszustand erfolgreich geprüft.",
    }
