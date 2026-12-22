"""Testreihe Browser: Angriffe und Ladefehler, die nur ein echter Browser zeigt.

Startet gate_server.py auf einem freien Port, legt Vorschläge mit Schadcode an und öffnet /live in Chromium.
Danach lädt sie index.html mit hängenden oder fehlenden Daten: Die Seite darf nie leer bleiben.
Braucht Playwright mit Chromium. Fehlt es, endet die Reihe mit Exit 2 und zählt nicht als grün.
In der CI läuft sie deshalb nicht. Lokal: python test_browser.py
"""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from gate_core import DEMO_AGENT_TOKEN, DEMO_REVIEWER_TOKEN, FreigabeGate
from gate_server import erstelle_server

ergebnisse: list[tuple[str, bool, str]] = []
XSS = '<img src=x onerror="window.__xss=(window.__xss||0)+1"><script>window.__xss=(window.__xss||0)+1</script>'


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok, detail))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail and not ok:
        print(f"          {detail}")


def freier_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def post(port: int, pfad: str, body: dict, token: str) -> tuple[int, dict]:
    oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(f"http://127.0.0.1:{port}{pfad}", data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "X-Api-Token": token})
    try:
        with oeffner.open(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read() or b"{}")


def browser_lauf(port: int, schritte: str, *, bild: str | None = None) -> dict:
    """Führt Playwright-Schritte in Node aus. Variablen im Skript: seite, basis, reviewer, ergebnis."""
    js = (
        "const { chromium } = require('playwright');\n(async () => {\n"
        "  const browser = await chromium.launch();\n"
        "  const seite = await browser.newPage({viewport: {width: 1100, height: 900}, deviceScaleFactor: 2});\n"
        f"  const basis = 'http://127.0.0.1:{port}'; const reviewer = {json.dumps(DEMO_REVIEWER_TOKEN)}; const ergebnis = {{}};\n"
        "  try {\n" + schritte + "\n  } catch (e) { ergebnis.fehler = String(e); }\n"
        "  await browser.close();\n  console.log(JSON.stringify(ergebnis));\n})();\n"
    )
    datei = Path(tempfile.mkdtemp(prefix="browser-js-")) / "lauf.js"
    datei.write_text(js, encoding="utf-8")
    lauf = subprocess.run(["node", str(datei)], capture_output=True, text=True, timeout=120, cwd=Path(__file__).resolve().parent)
    try:
        return json.loads(lauf.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        return {"fehler": lauf.stderr[-500:]}


class StillerHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_: object) -> None:
        pass


class StillerServer(ThreadingHTTPServer):
    def handle_error(self, *_: object) -> None:  # der Test bricht Abrufe absichtlich ab
        pass


def pruefe_laden() -> None:
    """S5: Bei langsamer Verbindung blieb die Seite leer, nur Reiter mit 0 und Fußzeile."""
    server = StillerServer(("127.0.0.1", 0), partial(StillerHandler, directory=str(Path(__file__).resolve().parent)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    lies = """
          ergebnis.%s = await seite.evaluate("({zeichen: document.getElementById('view-container').innerText.trim().length, text: document.getElementById('view-container').innerText.slice(0, 200), offen: document.getElementById('cnt-offen').textContent})");
          await seite.unrouteAll({behavior: "ignoreErrors"});
    """
    try:
        r = browser_lauf(server.server_address[1], """
          await seite.setViewportSize({width: 390, height: 844});
          const start = {waitUntil: "commit"};
          await seite.route("**/*.json", () => {});
          await seite.goto(basis + "/index.html", start);
          await seite.waitForTimeout(2000);
        """ + lies % "json_haengt" + """
          await seite.route("**/data/*.js", (r) => r.abort());
          await seite.route("**/*.json", (r) => r.abort());
          await seite.goto(basis + "/index.html", start);
          await seite.waitForTimeout(2000);
        """ + lies % "script_fehlt" + """
          await seite.route("**/data/*.js", () => {});
          await seite.goto(basis + "/index.html", start);
          await seite.waitForTimeout(2000);
        """ + lies % "script_haengt")
    finally:
        server.shutdown()
        server.server_close()
    leer = {"zeichen": 0, "text": "", "offen": ""}
    a, b, c = (r.get(k, leer) for k in ("json_haengt", "script_fehlt", "script_haengt"))
    check("S5 JSON-Abrufe hängen: nach 2 s steht Inhalt da und 13 am Reiter Offene Freigaben",
          a["zeichen"] > 200 and a["offen"] == "13", f"{a} {r.get('fehler', '')}")
    for name, d in (("fehlen", b), ("hängen", c)):
        check(f"S5 Daten-Skripte {name}: eine lesbare Meldung sagt, was zu tun ist",
              "neu laden" in d["text"] and "python" not in d["text"], str(d))


def main() -> int:
    if not shutil.which("node") or subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode != 0:
        print("Node mit Playwright fehlt. Diese Reihe braucht Chromium.")
        return 2
    print("Testreihe Browser: /live gegen Schadcode in Vorschlägen")
    tmp = Path(tempfile.mkdtemp(prefix="browser-"))
    gate = FreigabeGate(db_pfad=tmp / "gate.sqlite", audit_pfad=tmp / "audit.jsonl")
    port = freier_port()
    server = erstelle_server(gate, port=port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        angelegt = []
        for i, (tool, args) in enumerate((
            ("cms.publish_page", {"slug": "xss-titel", "titel": XSS, "inhalt": XSS}),
            ("reporting.send_client_report", {"report_id": "r-xss", "empfaenger": "marketing@alpenblick-hotel.example"}),
        )):
            c, d = post(port, "/v1/proposals", {"mandant_id": "alpenblick-hotel", "tool_name": tool, "vorschlag_id": f"xss-{i}",
                                                "idempotency_key": f"xss-{i}", "args": args}, DEMO_AGENT_TOKEN)
            angelegt.append(c)
        r = browser_lauf(port, """
          const kaputt = [];
          seite.on("response", (r) => { if (r.status() >= 400) kaputt.push(r.status() + " " + r.url()); });
          await seite.goto(basis + "/live");
          await seite.fill("#token-input", reviewer);
          await seite.press("#token-input", "Enter");
          await seite.waitForSelector(".card[data-proposal-id]", {timeout: 10000});
          await seite.waitForTimeout(500);
          ergebnis.karten = await seite.locator(".card[data-proposal-id]").count();
          ergebnis.xss = await seite.evaluate("window.__xss || 0");
          ergebnis.bilder = await seite.locator(".card img").count();
          ergebnis.text = await seite.locator("#proposals-list").innerText();
          await seite.evaluate("document.fonts.ready");
          ergebnis.schriften = await seite.evaluate("[...document.fonts].filter(f => f.status === 'loaded').length");
          ergebnis.kaputt = kaputt;
        """)
        karten, xss, bilder, text = r.get("karten", 0), r.get("xss", -1), r.get("bilder", -1), r.get("text", "")
        check("Vorschläge mit Schadcode angelegt (202)", all(c == 202 for c in angelegt), str(angelegt))
        check("/live lädt im Browser und zeigt die Karten", karten >= 1, f"{karten} Karten")
        check("XSS-Payload auf /live läuft nicht (kein onerror, kein script)", xss == 0 and bilder == 0, f"__xss={xss}, img={bilder}")
        check("/live lädt ohne abgewiesene Nachladung (Schriften, API), Herkunftsprüfung lässt den eigenen Browser durch",
              r.get("kaputt") == [] and r.get("schriften", 0) >= 1, f"kaputt={r.get('kaputt')}, Schriften={r.get('schriften')}")
        check("Payload steht als Text auf der Karte", "onerror" in text, text[:200])
    finally:
        server.shutdown()
        server.server_close()
    print("Laden: index.html bei hängenden und fehlenden Daten")
    pruefe_laden()
    bestanden = sum(1 for _, ok, _ in ergebnisse if ok)
    print(f"\nErgebnis (Browser): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) else 1


if __name__ == "__main__":
    sys.exit(main())
