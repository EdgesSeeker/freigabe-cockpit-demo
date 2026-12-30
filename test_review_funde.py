"""Regressionstests zu den Funden aus dem Senior-Review (K1, K2, W1, W2, W3).

Aufruf: python test_review_funde.py  (Exit 0 nur, wenn alle 29 Prüfungen grün (W6 braucht node und Playwright, sonst übersprungen) sind)
Jede Prüfung war gegen den Stand 419ac58 rot und ist nach dem Fix grün.
Nicht automatisch prüfbar und darum am Code geprüft: k1 (SQLite-Timeout von 10 s), k2 (Reihenfolge Commit vor Audit), k4 (Text).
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

HIER = Path(__file__).resolve().parent  # Senior-Review n6: unabhängig vom Arbeitsverzeichnis

from gate_core import DEMO_AGENT_TOKEN, DEMO_EXECUTOR_TOKEN, DEMO_REVIEWER_TOKEN, FreigabeGate
from klick_test import laufe_node

ERWARTETE_ANZAHL = 32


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
    uebersprungen: list[str] = []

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
        _, p = _vorschlag(gate, "cms.publish_page", {"slug": "hallo"})
        gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"decision": "reject", "notiz": "nicht so"})
        c, _ = _vorschlag(gate, "cms.publish_page", {"slug": "hallo "})
        check("K1b Ablehnungs-Sperre hält bei Leerzeichen", c == 403, f"HTTP {c} (vorher 202)")

        # R1: jedes Werkzeug hat ein Schema, Schlüssel werden getrimmt, unbekannte Werkzeuge abgewiesen
        c_extra, _ = _vorschlag(gate, "cms.publish_page", {"slug": "hallo", "x": 1})
        c_key, _ = _vorschlag(gate, "cms.publish_page", {"slug ": "hallo"})
        c_robots, _ = _vorschlag(gate, "cms.update_robots", {"page": "/", "regel": "noindex", "x": 1})
        c_unbek, _ = _vorschlag(gate, "neues_system.delete_all", {"target": "all"})
        check("R1 Schema für jedes Werkzeug, Schlüssel getrimmt, unbekannt abgewiesen",
              c_extra == 400 and c_key == 403 and c_robots == 400 and c_unbek == 400,
              f"Zusatzfeld={c_extra}, Schlüssel mit Leerzeichen={c_key}, robots+Zusatz={c_robots}, unbekannt={c_unbek} (vorher 202)")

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

        fertig = threading.Event()

        def lausche() -> None:
            while not fertig.is_set():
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
            code, d = gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"display_hash": gate.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "Proxy-Test ok"})
            gate_server.worker_fuehre_ticket_aus(server_port=port, token=DEMO_REVIEWER_TOKEN, ticket=d["ticket"], final_args=d["final_args"])
            import mcp_gate_proxy as _proxy

            _proxy.GateClient(f"http://127.0.0.1:{port}", DEMO_AGENT_TOKEN).anfrage("GET", "/health")
        finally:
            fertig.set()
            for k, v in alt.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            lauscher.join()
            falle.close()
            server.shutdown()
        leck = any(b"X-Api-Token" in g or b"x-api-token" in g.lower() for g in gesehen)
        check("W1 kein Token an HTTP_PROXY (Worker und MCP-Proxy)", not leck, f"Proxy sah {len(gesehen)} Anfrage(n), Token dabei={leck}")

        # W2: zwei parallele Freigaben ergeben 200 und 409, keine Ausnahme
        gate = _neu(tmp)
        _, p = _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 120})
        # Wettlauf erzwingen: beide Threads lesen PENDING, erst dann schreiben beide (Senior-Review R5)
        barriere = threading.Barrier(2)
        original_lesen = gate._lese_ziel_zustand_in_conn

        def lesen_mit_warten(*a, **kw):  # noqa: ANN002, ANN003
            ergebnis = original_lesen(*a, **kw)
            try:
                barriere.wait(timeout=3)
            except threading.BrokenBarrierError:
                pass
            return ergebnis

        gate._lese_ziel_zustand_in_conn = lesen_mit_warten  # type: ignore[method-assign]
        codes: list[object] = []

        def klick() -> None:
            try:
                codes.append(gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"display_hash": gate.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "zwei Tabs offen"})[0])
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
        _, d = gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"display_hash": gate.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "Signatur-Test"})
        ticket = dict(d["ticket"], hmac_signature="ä")
        try:
            c, _ = gate.fuehre_aus(
                DEMO_EXECUTOR_TOKEN,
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
        _, d = gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"display_hash": gate.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "Pause geprüft"})
        c_pause, r_pause = gate.fuehre_aus(DEMO_EXECUTOR_TOKEN, {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.pause_campaign", "args": d["final_args"], "ticket": d["ticket"]})
        status_neu = gate.lese_ziel_zustand("alpenblick-hotel", "winter-spa-tirol").get("campaign_status")
        _, p2 = _vorschlag(gate, "cms.publish_page", {"slug": "hallo"})
        phantom = True  # 20.12.: ohne Vorschlag, Freigabe und Ausführung gilt der Test als rot, nicht still grün
        if p2.get("proposal_id"):
            _, d2 = gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p2["proposal_id"], {"display_hash": gate.anzeige_hash(p2["proposal_id"]), "decision": "approve", "notiz": "Seite geprüft"})
            c_cms = 0
            if d2.get("ticket"):
                c_cms, _ = gate.fuehre_aus(DEMO_EXECUTOR_TOKEN, {"mandant_id": "alpenblick-hotel", "tool_name": "cms.publish_page", "args": d2["final_args"], "ticket": d2["ticket"]})
            import sqlite3
            from contextlib import closing
            with closing(sqlite3.connect(gate.db_pfad)) as conn:
                phantom = c_cms != 200 or conn.execute("SELECT COUNT(*) FROM target_state WHERE state_json LIKE '%\"campaign_status\": \"NEW\"%'").fetchone()[0] > 0
        check("W4 pause_campaign pausiert, cms legt keine Phantom-Kampagne an", c_pause == 200 and status_neu == "PAUSED" and not phantom, f"execute={c_pause}, Status={status_neu}, Phantom={phantom}")

        # Server für die HTTP-Prüfungen
        gate = _neu(tmp)
        server = gate_server.erstelle_server(gate, port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_address[1]
        try:
            # W5: hängende Freigabe erscheint in der Übersicht und lässt sich erneut ausführen
            _, p = _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 110})
            gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"display_hash": gate.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "Worker fiel aus"})
            _, ov = http(port, "GET", "/v1/live/overview", token=DEMO_REVIEWER_TOKEN)
            haengt = [h["proposal_id"] for h in ov.get("haengend", [])]
            c_retry, r_retry = http(port, "POST", "/v1/live/retry", {"proposal_id": p["proposal_id"]}, token=DEMO_REVIEWER_TOKEN)
            c_retry2, _ = http(port, "POST", "/v1/live/retry", {"proposal_id": p["proposal_id"]}, token=DEMO_REVIEWER_TOKEN)
            c_retry_ag, _ = http(port, "POST", "/v1/live/retry", {"proposal_id": p["proposal_id"]}, token=DEMO_AGENT_TOKEN)
            check("W5 hängende Freigabe sichtbar und erneut ausführbar (nur Reviewer, nur einmal)",
                  p["proposal_id"] in haengt and c_retry == 200 and r_retry.get("ausgefuehrt") and c_retry2 == 409 and c_retry_ag == 403,
                  f"hängend={len(haengt)}, retry={c_retry}, zweites retry={c_retry2}, Agent={c_retry_ag}")

            # k8: Stufe 2 ohne Pflicht-Text (Verhalten von W6 prüft der Browser-Test weiter unten)
            req = urllib.request.Request(f"http://127.0.0.1:{port}/live")
            html = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=10).read().decode()
            check("k8 Pflicht-Hinweis nur bei Stufe 3", "Begründung (optional)" in html and "Begründung (Pflicht bei Stufe 3)" in html, "HTML geprüft")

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
        stand = gate.protokoll._stand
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
        lauf = subprocess.run([sys.executable, str(HIER / "mcp_gate_proxy.py")], input=b"", capture_output=True, env=env, timeout=20, cwd=HIER)
        check("k6 Warnung bei öffentlichem Demo-Token", "Demo-Agent-Token" in lauf.stderr.decode("utf-8", "replace"), "stderr geprüft")

        # k7 Verhalten: fehlt ein Prüffall, endet eval_check mit Exit 1, obwohl alle übrigen grün sind
        kopie = tmp / "k7"
        kopie.mkdir()
        quelltext = (HIER / "eval_check.py").read_text(encoding="utf-8")
        gekuerzt = quelltext.replace("    faelle = [\n", "    faelle = [\n", 1)
        start = gekuerzt.index("    faelle = [\n") + len("    faelle = [\n")
        ende = gekuerzt.index("        ),\n", start) + len("        ),\n")
        (kopie / "eval_check.py").write_text(gekuerzt[:start] + gekuerzt[ende:], encoding="utf-8")
        env_k7 = dict(os.environ, PYTHONPATH=str(HIER))
        lauf_k7 = subprocess.run([sys.executable, str(kopie / "eval_check.py")], capture_output=True, env=env_k7, cwd=HIER, timeout=120)
        letzte = lauf_k7.stdout.decode("utf-8", "replace").strip().splitlines()[-1:]
        check("k7 fehlender Prüffall bricht den Lauf (Exit 1 trotz 48/48)", lauf_k7.returncode == 1 and "48/48" in "".join(letzte), f"Exit={lauf_k7.returncode}, {letzte}")

        # R2: Werkzeug ohne Kampagne hängt nicht am Zustand von skiurlaub-tirol
        gate = _neu(tmp)
        _, p = _vorschlag(gate, "cms.publish_page", {"slug": "winter"})
        gate.simuliere_externe_aenderung("alpenblick-hotel", "skiurlaub-tirol", 999)
        c_r2, _ = gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"display_hash": gate.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "Seite geprüft"})
        check("R2 kein Default-Ziel skiurlaub-tirol für Werkzeuge ohne Kampagne", c_r2 == 200, f"Freigabe der Seite nach Budget-Änderung: HTTP {c_r2} (vorher 409)")

        # R3: hängende Freigabe mit abgelaufenem Ticket wird verworfen, nicht ewig angezeigt
        gate = _neu(tmp)
        _, p = _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 115})
        gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"display_hash": gate.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "Worker fiel aus"})
        verworfen = gate.verwerfe_abgelaufene_freigaben(jetzt_ts=__import__("time").time() + 3600)
        haengt_noch = [h["proposal_id"] for h in gate_server.liste_haengende_freigaben(gate)]
        audit_r3 = any(e.get("event") == "approval.expired_unexecuted" for e in gate.lese_audit_log())
        check("R3 abgelaufene hängende Freigabe wird verworfen und protokolliert",
              verworfen == [p["proposal_id"]] and not haengt_noch and audit_r3, f"verworfen={verworfen}, hängt noch={haengt_noch}, Audit={audit_r3}")

        # R4: Startseite lädt keine Schrift von Google
        index = (HIER / "index.html").read_text(encoding="utf-8")
        check("R4 keine Google-Fonts auf der Startseite", "fonts.googleapis" not in index and "fonts.gstatic" not in index and "fonts/inter-tight" in index, "index.html geprüft")

        # n2: zwei Gate-Instanzen auf derselben Audit-Datei halten die Kette ganz
        ordner = tmp / "zwei"
        ordner.mkdir()
        g1 = FreigabeGate(db_pfad=ordner / "g.sqlite", audit_pfad=ordner / "audit.jsonl")
        g2 = FreigabeGate(db_pfad=ordner / "g.sqlite", audit_pfad=ordner / "audit.jsonl")
        for i in range(3):
            _vorschlag(g1, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 60 + i})
            _vorschlag(g2, "google_ads.set_budget", {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 60 + i})
        check("n2 zwei Schreiber, Kette bleibt gültig", g1.pruefe_audit_kette()["gueltig"], str(g1.pruefe_audit_kette().get("fehler", "ok")))

        # k1 per Mock: gesperrte DB beim BEGIN IMMEDIATE zeigt den echten Fehler, nicht "no transaction"
        import sqlite3 as _sql

        import gate_core

        gate = _neu(tmp)
        _, p = _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 101})
        _, d = gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"display_hash": gate.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "Sperr-Test"})
        echt_connect = gate_core.sqlite3.connect

        class GesperrteVerbindung:
            def __init__(self, inner):  # noqa: ANN001
                self._inner = inner

            def execute(self, sql, *a):  # noqa: ANN001, ANN002
                if sql.strip().upper().startswith("BEGIN IMMEDIATE"):
                    raise _sql.OperationalError("database is locked")
                return self._inner.execute(sql, *a)

            def __getattr__(self, name):  # noqa: ANN001
                return getattr(self._inner, name)

            def __setattr__(self, name, wert):  # noqa: ANN001
                if name == "_inner":
                    object.__setattr__(self, name, wert)
                else:
                    setattr(self._inner, name, wert)

        gate_core.sqlite3.connect = lambda *a, **kw: GesperrteVerbindung(echt_connect(*a, **kw))  # type: ignore[assignment]
        try:
            gate.fuehre_aus(DEMO_EXECUTOR_TOKEN, {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "args": d["final_args"], "ticket": d["ticket"]})
            fehler_k1 = "keine Ausnahme"
        except Exception as err:  # noqa: BLE001
            fehler_k1 = str(err)
        finally:
            gate_core.sqlite3.connect = echt_connect  # type: ignore[assignment]
        check("k1 echter Sperrfehler bleibt sichtbar", "locked" in fehler_k1, f"Ausnahme: {fehler_k1}")

        # k2 per Hook: beim Audit-Eintrag ist die Ablehnung schon committet
        gate = _neu(tmp)
        _, p = _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 102})
        gesehen_k2: list[str] = []
        original_log = gate._log_audit

        def log_mit_blick(*a, **kw):  # noqa: ANN002, ANN003
            if kw.get("event") == "decision.rejected":
                with _sql.connect(gate.db_pfad, timeout=1) as c2:
                    gesehen_k2.append(c2.execute("SELECT status FROM proposals WHERE proposal_id = ?", (p["proposal_id"],)).fetchone()[0])
            return original_log(*a, **kw)

        gate._log_audit = log_mit_blick  # type: ignore[method-assign]
        gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"decision": "reject", "notiz": "zu hoch"})
        check("k2 Audit erst nach dem Commit", gesehen_k2 == ["REJECTED"], f"Status beim Audit-Eintrag: {gesehen_k2}")

        # n4: /live mit CSP und nosniff
        gate = _neu(tmp)
        server = gate_server.erstelle_server(gate, port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            antwort = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{server.server_address[1]}/live", timeout=10)
            csp = antwort.headers.get("Content-Security-Policy", "")
            nosniff = antwort.headers.get("X-Content-Type-Options", "")
            html_n4 = antwort.read().decode()
        finally:
            server.shutdown()
        check("n4 /live mit CSP (Script nur per Nonce) und nosniff",
              "script-src 'nonce-" in csp and nosniff == "nosniff" and "__NONCE__" not in html_n4,
              f"CSP={csp[:60]}…, nosniff={nosniff}")

        # Ablehnungs-Sperre für JEDES registrierte Werkzeug: Zusatzfeld, Leerzeichen im Wert, Leerzeichen im Schlüssel
        from rules import WERKZEUG_ARG_SCHEMA

        def beispiel(schema: dict) -> dict:
            werte = {str: "wert-a", int: 50, bool: True}
            return {f: werte[t] for f, (t, pflicht) in schema.items() if pflicht}

        gate = _neu(tmp)
        offen: list[str] = []
        for tool, schema in sorted(WERKZEUG_ARG_SCHEMA.items()):
            args = beispiel(schema)
            if "campaign_id" in args:
                args["campaign_id"] = "skiurlaub-tirol"
            if tool in ("cms.save_draft", "qa.mark_draft_links"):  # Fund G: beide nur unter entwurf/
                args["page"] = "entwurf/wert-a"  # Ziel-Allowlist (20.12.): Entwürfe nur unter entwurf/
            if tool == "reporting.send_client_report":
                args["empfaenger"] = "marketing@alpenblick-hotel.example"  # Ziel-Allowlist (20.12.): nur hinterlegte Empfänger
            c0, p0 = _vorschlag(gate, tool, args)
            if c0 not in (200, 202) or not p0.get("proposal_id"):
                offen.append(f"{tool}: Erstvorschlag {c0}")
                continue
            if c0 == 202:
                gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p0["proposal_id"], {"decision": "reject", "notiz": "nein danke"})
            else:
                continue  # Stufe 1 wird nicht abgelehnt, nur vorgelegt
            erstes_text = next(f for f, (t, _) in schema.items() if t is str and f in args)
            varianten = [
                dict(args, extra=1),
                {k: (v + " " if k == erstes_text else v) for k, v in args.items()},
                {(k + " " if k == erstes_text else k): v for k, v in args.items()},
            ]
            for v in varianten:
                c, _ = _vorschlag(gate, tool, v)
                if c not in (400, 403):
                    offen.append(f"{tool}: {sorted(v)} -> {c}")
        check("R1 Ablehnungs-Sperre hält für jedes Werkzeug (Schleife)", not offen, "; ".join(offen) or f"{len(WERKZEUG_ARG_SCHEMA)} Werkzeuge geprüft")

        # R3: Reviewer kann hängende Freigabe verwerfen
        gate = _neu(tmp)
        server = gate_server.erstelle_server(gate, port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            port = server.server_address[1]
            _, p = _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 104})
            gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p["proposal_id"], {"display_hash": gate.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "Worker fiel aus"})
            c_ag, _ = http(port, "POST", "/v1/live/discard", {"proposal_id": p["proposal_id"]}, token=DEMO_AGENT_TOKEN)
            c_v, _ = http(port, "POST", "/v1/live/discard", {"proposal_id": p["proposal_id"]}, token=DEMO_REVIEWER_TOKEN)
            _, ov = http(port, "GET", "/v1/live/overview", token=DEMO_REVIEWER_TOKEN)
        finally:
            server.shutdown()
        check("R3 hängende Freigabe verwerfbar (nur Reviewer)", c_ag == 403 and c_v == 200 and not ov.get("haengend"), f"Agent={c_ag}, Reviewer={c_v}, hängend danach={len(ov.get('haengend', []))}")

        # W6 Verhalten im Browser: weist das Gate den Klick ab, bleiben die Knöpfe bedienbar. Bis 24.12. war das Ziel geändert,
        # diese Karte sagt es jetzt vorher und hat keinen Freigabe-Knopf mehr (test_browser.py). Darum hier eine Notiz, die das Gate nicht nimmt.
        import shutil

        if shutil.which("node") and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0:
            gate = _neu(tmp)
            server = gate_server.erstelle_server(gate, port=0)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                port = server.server_address[1]
                _vorschlag(gate, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 130})
                skript = (
                    "const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();const p=await b.newPage();"
                    f"await p.goto('http://127.0.0.1:{port}/live');await p.fill('#token-input','{DEMO_REVIEWER_TOKEN}');"
                    "await p.click('#token-form button');await p.waitForSelector('button[data-act=approve]');"
                    "await p.waitForTimeout(1200);await p.fill('textarea','Budget geprüft\\u202e, passt');await p.click('button[data-act=approve]');"
                    "await p.waitForTimeout(1500);const r=await p.evaluate(()=>({banner:document.getElementById('banner').textContent,"
                    "aus:[...document.querySelectorAll('button[data-act]')].map(x=>x.disabled)}));console.log(JSON.stringify(r));await b.close();})();"
                )
                r6 = json.loads(laufe_node(skript, zeit=60).stdout or "{}")
            finally:
                server.shutdown()
            check("W6 nach einer Abweisung bleibt die Karte bedienbar (Browser)", r6.get("aus") == [False, False] and "Nicht ausgeführt" in r6.get("banner", ""), f"{r6}")
        else:
            print("  übersprungen  W6 Browser-Test (node oder Playwright fehlt)")
            uebersprungen.append("W6")

        # Dritter Review 1: optionales Feld mit Standardwert umgeht die Sperre nicht (alle Werkzeuge in einer Schleife)
        from rules import STANDARDWERTE

        gate = _neu(tmp)
        offen_std: list[str] = []
        geprueft_std = 0
        for tool, schema in sorted(WERKZEUG_ARG_SCHEMA.items()):
            optional = {f: STANDARDWERTE[t] for f, (t, pflicht) in schema.items() if not pflicht}
            if not optional:
                continue
            args = beispiel(schema)
            if "campaign_id" in args:
                args["campaign_id"] = "skiurlaub-tirol"
            c0, p0 = _vorschlag(gate, tool, args)
            if c0 != 202:
                continue  # Stufe 1 wird nicht abgelehnt
            gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, p0["proposal_id"], {"decision": "reject", "notiz": "nein danke"})
            for feld, standard in optional.items():
                geprueft_std += 1
                c, _ = _vorschlag(gate, tool, dict(args, **{feld: standard}))
                if c != 403:
                    offen_std.append(f"{tool}.{feld}={standard!r} -> {c}")
        check("Standardwert eines optionalen Felds umgeht die Sperre nicht", not offen_std and geprueft_std > 0,
              "; ".join(offen_std) or f"{geprueft_std} optionale Felder geprüft")

        # Dritter Review 3: Schema-Vollständigkeit wird auch unter python -O erzwungen
        kopie_o = tmp / "opt"
        kopie_o.mkdir()
        regeln = (HIER / "rules.py").read_text(encoding="utf-8")
        regeln = regeln.replace("WERKZEUG_RISIKO_TABELLE: dict[str, dict[str, bool]] = {\n", "WERKZEUG_RISIKO_TABELLE: dict[str, dict[str, bool]] = {\n    \"neu.ohne_schema\": {},\n", 1)
        (kopie_o / "rules.py").write_text(regeln, encoding="utf-8")
        lauf_o = subprocess.run([sys.executable, "-O", "-c", "import rules"], capture_output=True, cwd=kopie_o, timeout=30)
        check("Schema-Prüfung greift auch unter python -O", lauf_o.returncode != 0 and b"RuntimeError" in lauf_o.stderr, f"Exit={lauf_o.returncode}")

        # 30.12.: ein neues Werkzeug mit Zielsystem, wie in docs/TECHNIK.md beschrieben. Fehlt ein Eintrag, wird „testlauf.py --zahlen“ rot
        n = "google_ads.enable_campaign"
        schritte = {
            "Risiko": ("rules.py", 'WERKZEUG_RISIKO_TABELLE: dict[str, dict[str, bool]] = {\n', f'    "{n}": {{"kostet_geld": True, "unumkehrbar": False, "oeffentlich_oder_kunde": True, "ungetestet": False}},\n'),
            "Felder": ("rules.py", 'WERKZEUG_ARG_SCHEMA: dict[str, dict[str, tuple[type, bool]]] = {\n', f'    "{n}": {{"campaign_id": (str, True)}},\n'),
            "Karte": ("rules.py", 'KARTEN_FELDER: dict[str, tuple[tuple[str, str], ...]] = {\n', f'    "{n}": (("campaign_id", "Kampagne"),),\n'),
            "Zielsystem": ("rules.py", 'WERKZEUGE_MIT_ZIEL = (', f'"{n}", '),
            "Schreiben": ("gate_core.py", '            elif tool_name == "google_ads.pause_campaign":\n                neuer_zustand["campaign_status"] = "PAUSED"\n',
                          f'            elif tool_name == "{n}":\n                neuer_zustand["campaign_status"] = "ENABLED"\n'),
            "Abgleich": ("gate_core.py", '        """Was der Lese-Abgleich im Ziel sieht: angekommen, unveraendert oder unklar."""\n',
                         f'        if tool == "{n}" and jetzt.get("campaign_status") == "ENABLED" and vorher.get("campaign_status") != "ENABLED":\n            return "angekommen"\n'),
            "Rückblick": ("gate_core.py", 'tuple[str, str]]] = {\n', f'    "{n}": lambda args, vorher, heute: ("Kampagne einschalten", "läuft" if heute["campaign_status"] == "ENABLED" else "wieder pausiert"),\n'),
            "Ausnahme": ("testlauf.py", 'OHNE_TEXT_ZUM_LESEN = {', f'"{n}", '),
        }

        def mit_werkzeug(ohne: str | None, kern: tuple[str, str] = ("", "")) -> tuple[int, str]:
            ordner = tmp / f"werkzeug-{ohne}-{len(kern[0])}"
            ordner.mkdir()
            for datei in HIER.glob("*.py"):
                text = datei.read_text(encoding="utf-8")
                for schritt, (wo, anker, neu) in schritte.items():
                    if wo == datei.name and schritt != ohne:
                        assert text.count(anker) == 1, (schritt, text.count(anker))
                        text = text.replace(anker, anker + neu)
                (ordner / datei.name).write_text(text.replace(*kern) if datei.name == "gate_core.py" and kern[0] else text, encoding="utf-8")
            lauf = subprocess.run([sys.executable, "-c", "import sys, testlauf; f = testlauf.vergessene_eintraege(); print(*f, sep='\\n'); sys.exit(bool(f))"],
                                  capture_output=True, cwd=ordner, timeout=60)
            return lauf.returncode, (lauf.stdout + lauf.stderr).decode("utf-8", "replace").strip()[-300:]
        code, text = mit_werkzeug(None)
        check("Neues Werkzeug nach der Anleitung in TECHNIK.md: mit allen Einträgen meldet der Zahlenabgleich nichts", code == 0, text)
        still = [schritt for schritt in schritte if (lauf_w := mit_werkzeug(schritt))[0] == 0 or n not in lauf_w[1] and "RuntimeError" not in lauf_w[1]]
        check("Fehlt beim neuen Werkzeug ein einziger Eintrag, wird er rot", not still, f"still blieb: {still}")
        # So stand es bis zum 30.12. im Kern: abgewiesen wurde nur das Pausieren. „Einschalten“ hätte eine Kampagne angelegt, die es nicht gibt.
        anker = 'if tool_name in WERKZEUGE_MIT_ZIEL and ziel_zustand.get("campaign_status") == "NEW":'
        code, text = mit_werkzeug(None, (anker, anker.replace("in WERKZEUGE_MIT_ZIEL", '== "google_ads.pause_campaign"')))
        check("Lässt der Trockenlauf bei einem neuen Werkzeug eine Kampagne durch, die es nicht gibt, wird er rot", code == 1 and n in text and "_trockenlauf" in text, text)

    bestanden = sum(ergebnisse)
    print(f"\nErgebnis (Review-Funde): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL - len(uebersprungen) else 1


if __name__ == "__main__":
    sys.exit(main())
