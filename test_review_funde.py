"""Regressionstests zu den Funden aus dem Senior-Review (K1, K2, W1, W2, W3).

Aufruf: python test_review_funde.py  (Exit 0 nur, wenn alle 16 Prüfungen grün sind)
Jede Prüfung war gegen den Stand 419ac58 rot und ist nach dem Fix grün.
Nicht automatisch prüfbar und darum nur in docs/POLITUR.md begründet: k1 (SQLite-Timeout von 10 s), k2 (Reihenfolge Commit vor Audit), k4 (Text).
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

ERWARTETE_ANZAHL = 16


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

        # ------------------------------------------------------------------
        # Zweite Runde: W4 bis W8, k3, k6, k7, k8, k9, k10
        import subprocess
        import urllib.error
        import urllib.request
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        def http(port: int, methode: str, pfad: str, body: dict | None = None, token: str | None = None, kopf: dict | None = None) -> tuple[int, dict]:
            raw = json.dumps(body).encode() if body is not None else None
            h = {"Content-Type": "application/json"}
            if token:
                h["X-Api-Token"] = token
            h.update(kopf or {})
            req = urllib.request.Request(f"http://127.0.0.1:{port}{pfad}", data=raw, headers=h, method=methode)
            oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            try:
                with oeffner.open(req, timeout=20) as r:
                    return r.status, json.loads(r.read() or b"{}")
            except urllib.error.HTTPError as err:
                return err.code, json.loads(err.read() or b"{}")

        # W4: pause_campaign pausiert wirklich, Werkzeug ohne Ziel legt keine Phantom-Zeile an
        gate = _neu(tmp)
        _, p = _vorschlag(gate, "google_ads.pause_campaign", {"campaign_id": "winter-spa-tirol"})
        _, d = gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"decision": "approve", "notiz": "Pause geprüft"})
        c_pause, r_pause = gate.fuehre_aus(DEMO_REVIEWER_TOKEN, {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.pause_campaign", "args": d["final_args"], "ticket": d["ticket"]})
        status_neu = gate.lese_ziel_zustand("alpenblick-hotel", "winter-spa-tirol").get("campaign_status")
        _, p2 = _vorschlag(gate, "cms.publish_page", {"titel": "Hallo"})
        phantom = False
        if p2.get("proposal_id"):
            _, d2 = gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p2["proposal_id"], {"decision": "approve", "notiz": "Seite geprüft"})
            if d2.get("ticket"):
                gate.fuehre_aus(DEMO_REVIEWER_TOKEN, {"mandant_id": "alpenblick-hotel", "tool_name": "cms.publish_page", "args": d2["final_args"], "ticket": d2["ticket"]})
            import sqlite3
            with sqlite3.connect(gate.db_pfad) as conn:
                phantom = conn.execute("SELECT COUNT(*) FROM target_state WHERE state_json LIKE '%\"campaign_status\": \"NEW\"%'").fetchone()[0] > 0
        check("W4 pause_campaign pausiert, cms legt keine Phantom-Kampagne an", c_pause == 200 and status_neu == "PAUSED" and not phantom, f"execute={c_pause}, Status={status_neu}, Phantom={phantom}")

        # Server für die HTTP-Prüfungen
        gate = _neu(tmp)
        server = gate_server.erstelle_server(gate, port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_address[1]
        try:
            # W5: hängende Freigabe erscheint in der Übersicht und lässt sich erneut ausführen
            _, p = _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 110})
            gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"decision": "approve", "notiz": "Worker fiel aus"})
            _, ov = http(port, "GET", "/v1/live/overview", token=DEMO_REVIEWER_TOKEN)
            haengt = [h["proposal_id"] for h in ov.get("haengend", [])]
            c_retry, r_retry = http(port, "POST", "/v1/live/retry", {"proposal_id": p["proposal_id"]}, token=DEMO_REVIEWER_TOKEN)
            c_retry2, _ = http(port, "POST", "/v1/live/retry", {"proposal_id": p["proposal_id"]}, token=DEMO_REVIEWER_TOKEN)
            c_retry_ag, _ = http(port, "POST", "/v1/live/retry", {"proposal_id": p["proposal_id"]}, token=DEMO_AGENT_TOKEN)
            check("W5 hängende Freigabe sichtbar und erneut ausführbar (nur Reviewer, nur einmal)",
                  p["proposal_id"] in haengt and c_retry == 200 and r_retry.get("ausgefuehrt") and c_retry2 == 409 and c_retry_ag == 403,
                  f"hängend={len(haengt)}, retry={c_retry}, zweites retry={c_retry2}, Agent={c_retry_ag}")

            # W6 und k8: /live sperrt Karten nach 409 nicht dauerhaft, Stufe 2 ohne Pflicht-Text
            req = urllib.request.Request(f"http://127.0.0.1:{port}/live")
            html = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=10).read().decode()
            check("W6/k8 Karte bleibt nach 409 bedienbar, Pflicht nur bei Stufe 3",
                  "status < 409" not in html and "Begründung (optional)" in html, "HTML geprüft")

            # W8: falscher Content-Type, fremder Origin, fremder Host, Flut von Fehlversuchen
            c_ct, _ = http(port, "POST", "/v1/proposals", {"x": 1}, kopf={"Content-Type": "text/plain"})
            c_or, _ = http(port, "POST", "/v1/proposals", {"x": 1}, kopf={"Origin": "http://evil.example"})
            c_ho, _ = http(port, "POST", "/v1/proposals", {"x": 1}, kopf={"Host": "evil.example"})
            vorher = len(gate.lese_audit_log())
            for _ in range(20):
                http(port, "POST", "/v1/proposals", {"mandant_id": "a", "tool_name": "b", "args": {}}, token="falsch")
            zuwachs = len(gate.lese_audit_log()) - vorher
            check("W8 nur JSON, nur Loopback, kein fremder Origin, Fehlversuche gebündelt",
                  c_ct == 415 and c_or == 403 and c_ho == 403 and zuwachs <= 2,
                  f"text/plain={c_ct}, Origin={c_or}, Host={c_ho}, Audit-Zuwachs bei 20 Fehlversuchen={zuwachs}")

            # k3: Agent bekommt 403 auf /v1/audit, Query-Strings brechen keine Route
            c_au, _ = http(port, "GET", "/v1/audit", token=DEMO_AGENT_TOKEN)
            c_aq, _ = http(port, "GET", "/v1/audit?x=1", token=DEMO_REVIEWER_TOKEN)
            c_hq, _ = http(port, "GET", "/health?x=1")
            check("k3 /v1/audit: Agent 403, Query-String ok", c_au == 403 and c_aq == 200 and c_hq == 200, f"Agent={c_au}, audit?x={c_aq}, health?x={c_hq}")
        finally:
            server.shutdown()

        # W7: kaputter Anker stürzt nicht ab, nachhinkender Anker gilt als Hinweis
        gate = _neu(tmp)
        _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 90})
        anker = gate.audit_pfad.with_name(gate.audit_pfad.name + ".anker.json")
        gut = anker.read_text(encoding="utf-8")
        _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 70})
        anker.write_text(gut, encoding="utf-8")  # Anker auf Stand vor dem letzten Eintrag
        hinkt = gate.pruefe_audit_kette()
        anker.write_text("{kaputt", encoding="utf-8")
        try:
            kaputt = gate.pruefe_audit_kette()
        except Exception as err:  # noqa: BLE001
            kaputt = {"absturz": type(err).__name__}
        check("W7 kaputter Anker meldet Fehler statt Absturz, nachhinkender Anker als Hinweis",
              kaputt.get("gueltig") is False and hinkt.get("gueltig") is True and "hinweis" in hinkt,
              f"kaputt={kaputt}, hinkt={hinkt.get('hinweis', hinkt.get('fehler'))}")

        # k10: letzter Hash und Anzahl liegen im Speicher und stimmen mit der Datei
        gate = _neu(tmp)
        for i in range(5):
            _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 50 + i})
        log = gate.lese_audit_log()
        stand = getattr(gate, "_audit_stand", None)
        check("k10 Audit-Stand im Speicher statt Log je Eintrag neu lesen",
              stand is not None and stand == (log[-1]["entry_hash"], len(log)) and gate.pruefe_audit_kette()["gueltig"],
              f"Stand={stand and stand[1]}, Log={len(log)}")

        # k9: leerer 5xx-Body wird zum klaren Fehlerobjekt
        import mcp_gate_proxy

        class Leer(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                self.send_response(500)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a) -> None:  # noqa: ANN002
                pass

        leer = ThreadingHTTPServer(("127.0.0.1", 0), Leer)
        threading.Thread(target=leer.serve_forever, daemon=True).start()
        try:
            c9, r9 = mcp_gate_proxy.GateClient(f"http://127.0.0.1:{leer.server_address[1]}", "x").anfrage("GET", "/irgendwas")
        finally:
            leer.shutdown()
        check("k9 leerer 5xx-Body ergibt Fehlerobjekt", c9 == 500 and bool(r9.get("error")), f"HTTP {c9}, Antwort={r9}")

        # k6: ohne Umgebungsvariablen warnt der Proxy auf stderr
        env = {k: v for k, v in os.environ.items() if not k.startswith("GATE_")}
        lauf = subprocess.run([sys.executable, "mcp_gate_proxy.py"], input=b"", capture_output=True, env=env, timeout=20)
        check("k6 Warnung bei öffentlichem Demo-Token", "Demo-Agent-Token" in lauf.stderr.decode("utf-8", "replace"), "stderr geprüft")

        # k7: Fallzahlen sind in den Testläufen gepinnt
        quelle = Path("eval_check.py").read_text(encoding="utf-8") + Path("demo_connector.py").read_text(encoding="utf-8")
        check("k7 Fallzahlen 49 und 14 gepinnt", "== 49 else 1" in quelle and "== 14 else 1" in quelle, "Quelltext geprüft")

    bestanden = sum(ergebnisse)
    print(f"\nErgebnis (Review-Funde): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL else 1


if __name__ == "__main__":
    sys.exit(main())
