"""Regressionstests zu den Funden aus dem Senior-Review (K1, K2, W1, W2, W3).

Aufruf: python test_review_funde.py  (Exit 0 nur, wenn alle 6 Prüfungen grün sind)
Jede Prüfung war gegen den Stand 419ac58 rot und ist nach dem Fix grün.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
import uuid
from pathlib import Path

from gate_core import DEMO_AGENT_TOKEN, DEMO_REVIEWER_TOKEN, FreigabeGate

ERWARTETE_ANZAHL = 6


def _neu(tmp: Path) -> FreigabeGate:
    ordner = tmp / uuid.uuid4().hex[:8]
    ordner.mkdir()
    return FreigabeGate(db_pfad=ordner / "g.sqlite", audit_pfad=ordner / "audit.jsonl")


def _vorschlag(gate: FreigabeGate, tool: str, args: dict, mandant: str = "alpenblick-hotel") -> tuple[int, dict]:
    return gate.erstelle_proposal(
        DEMO_AGENT_TOKEN,
        {
            "mandant_id": mandant,
            "tool_name": tool,
            "args": args,
            "vorschlag_id": f"r-{uuid.uuid4().hex[:10]}",
            "idempotency_key": f"i-{uuid.uuid4().hex[:12]}",
        },
    )


def main() -> int:
    ergebnisse: list[bool] = []

    def check(name: str, ok: bool, detail: str) -> None:
        ergebnisse.append(ok)
        print(f"  {'ok' if ok else 'FEHLER':7} {name}\n          {detail}")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        tmp = Path(t)

        # K1a: abgelehnter Inhalt kommt mit Zusatzfeld nicht wieder durch
        gate = _neu(tmp)
        _, p = _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 500})
        gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"decision": "reject", "notiz": "zu hoch"})
        c, _ = _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 500, "note": "x"})
        check("K1a Ablehnungs-Sperre hält bei Zusatzfeld", c in (400, 403), f"HTTP {c} (vorher 202)")

        # K1b: abgelehnter Inhalt kommt mit Leerzeichen nicht wieder durch
        gate = _neu(tmp)
        _, p = _vorschlag(gate, "cms.publish_page", {"titel": "Hallo"})
        if p.get("proposal_id"):
            gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"decision": "reject", "notiz": "nicht so"})
        c, _ = _vorschlag(gate, "cms.publish_page", {"titel": "Hallo "})
        check("K1b Ablehnungs-Sperre hält bei Leerzeichen", c == 403, f"HTTP {c} (vorher 202)")

        # K2: ohne campaign_id kein stiller Rückfall auf skiurlaub-tirol
        gate = _neu(tmp)
        c, _ = _vorschlag(gate, "google_ads.set_budget", {"daily_budget_eur": 500})
        check("K2 campaign_id ist Pflicht", c == 400, f"HTTP {c} (vorher 202)")

        # W1: Worker schickt Token und Ticket nie an HTTP_PROXY
        import gate_server

        gate = _neu(tmp)
        server = gate_server.erstelle_server(gate, port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_address[1]
        falle = socket.socket()
        falle.bind(("127.0.0.1", 0))
        falle.listen(5)
        falle.settimeout(0.2)
        gesehen: list[bytes] = []

        def lausche() -> None:
            for _ in range(40):
                try:
                    conn, _ = falle.accept()
                    gesehen.append(conn.recv(4096))
                    conn.close()
                except OSError:
                    pass

        lauscher = threading.Thread(target=lausche, daemon=True)
        lauscher.start()
        alt = {k: os.environ.get(k) for k in ("HTTP_PROXY", "http_proxy", "NO_PROXY", "no_proxy")}
        os.environ["HTTP_PROXY"] = os.environ["http_proxy"] = f"http://127.0.0.1:{falle.getsockname()[1]}"
        os.environ.pop("NO_PROXY", None)
        os.environ.pop("no_proxy", None)
        try:
            _, p = _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 120})
            code, d = gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"decision": "approve", "notiz": "Proxy-Test ok"})
            gate_server.worker_fuehre_ticket_aus(server_port=port, token=DEMO_REVIEWER_TOKEN, ticket=d["ticket"], final_args=d["final_args"])
        finally:
            for k, v in alt.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            lauscher.join()
            falle.close()
            server.shutdown()
        leck = any(b"X-Api-Token" in g or b"x-api-token" in g.lower() for g in gesehen)
        check("W1 kein Token an HTTP_PROXY", not leck, f"Proxy sah {len(gesehen)} Anfrage(n), Token dabei={leck}")

        # W2: zwei parallele Freigaben ergeben 200 und 409, keine Ausnahme
        gate = _neu(tmp)
        _, p = _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 120})
        barriere = threading.Barrier(2)
        codes: list[object] = []

        def klick() -> None:
            barriere.wait()
            try:
                codes.append(gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"decision": "approve", "notiz": "zwei Tabs offen"})[0])
            except Exception as err:  # noqa: BLE001
                codes.append(type(err).__name__)

        threads = [threading.Thread(target=klick) for _ in range(2)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        check("W2 paralleles decide gibt 200 und 409", sorted(map(str, codes)) == ["200", "409"], f"Ergebnis {codes}")

        # W3: Signatur mit Umlaut wird abgewiesen statt abzustürzen
        gate = _neu(tmp)
        _, p = _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 120})
        _, d = gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"decision": "approve", "notiz": "Signatur-Test"})
        ticket = dict(d["ticket"], hmac_signature="ä")
        try:
            c, _ = gate.fuehre_aus(
                DEMO_REVIEWER_TOKEN,
                {"mandant_id": ticket["mandant_id"], "tool_name": ticket["tool_name"], "args": d["final_args"], "ticket": ticket},
            )
            detail = f"HTTP {c}"
        except Exception as err:  # noqa: BLE001
            c, detail = 0, f"Ausnahme {type(err).__name__}"
        check("W3 Nicht-ASCII-Signatur wird sauber abgewiesen", c == 403, detail)

    bestanden = sum(ergebnisse)
    print(f"\nErgebnis (Review-Funde): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL else 1


if __name__ == "__main__":
    sys.exit(main())
