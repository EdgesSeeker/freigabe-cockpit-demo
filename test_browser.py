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
# 30.12.: läuft in jedem Ablauf auf /live mit. Kommt nach einem Klick die Meldung, bevor die Liste neu geladen ist, liest der Mensch neben
# „Als falsch gemeldet“ noch den alten Stand. meldung bekommt den Weg des Klicks, wenn sie zu früh kam, sonst null.
WAECHTER = """
  const meldungen = [];
  await seite.exposeFunction("meldung", (weg, text) => { meldungen.push([weg, text]); });
  await seite.addInitScript(() => {
    const echt = window.fetch; let nr = 0, offen = null;
    window.fetch = async (pfad, o) => {
      const vorher = offen;
      try { return await echt(pfad, o); } finally {
        if (o?.method === "POST") offen = { pfad, nr: ++nr }; else if (offen && vorher === offen) offen = null;
      }
    };
    document.addEventListener("DOMContentLoaded", () => {
      const b = document.getElementById("banner");
      if (b) new MutationObserver(() => window.meldung(offen && offen.pfad, b.textContent)).observe(b, { childList: true });
    });
  });
"""
meldungen: list[tuple[str | None, str]] = []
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
        + WAECHTER + "  try {\n" + schritte + "\n  } catch (e) { ergebnis.fehler = String(e); }\n"
        "  await browser.close();\n  console.log(JSON.stringify({...ergebnis, meldungen}));\n})();\n"
    )
    datei = Path(tempfile.mkdtemp(prefix="browser-js-")) / "lauf.js"
    datei.write_text(js, encoding="utf-8")
    lauf = subprocess.run(["node", str(datei)], capture_output=True, text=True, encoding="utf-8", timeout=120, cwd=Path(__file__).resolve().parent)
    try:
        r = json.loads(lauf.stdout.strip().splitlines()[-1])
        meldungen.extend(r.pop("meldungen"))
        return r
    except (IndexError, json.JSONDecodeError):
        return {"fehler": lauf.stderr[-500:]}


class StillerHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_: object) -> None:
        pass


class StillerServer(ThreadingHTTPServer):
    def handle_error(self, *_: object) -> None:  # der Test bricht Abrufe absichtlich ab
        pass


def pruefe_laden() -> None:
    """S5: Bei langsamer Verbindung blieb die Seite leer, nur Reiter mit 0 und Fußzeile.

    Gemessen wird, was wirklich zu sehen ist. innerText eines verborgenen Elements liefert trotzdem Text, darum checkVisibility.
    """
    server = StillerServer(("127.0.0.1", 0), partial(StillerHandler, directory=str(Path(__file__).resolve().parent)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    lies = """
          ergebnis.%s = await seite.evaluate(() => {
            const da = (e) => Boolean(e) && e.checkVisibility({visibilityProperty: true}) && e.getBoundingClientRect().height > 0;
            const zahl = document.getElementById('cnt-offen'), meldung = document.getElementById('view-container');
            return {knopf: da(document.getElementById('fall-ja')) && da(document.getElementById('fall-nein')), offen: da(zahl) ? zahl.textContent : null, meldung: da(meldung) ? meldung.innerText.trim() : ''};
          });
          for (const k of ['#fall-ja', '#schritt-weiter', '#schritt-weiter']) { await seite.click(k); await seite.waitForTimeout(450); }
          ergebnis.%s.tor = await seite.textContent('#vier-text');
          await seite.click('#schritt-weiter');
          await seite.waitForTimeout(2300);
          ergebnis.%s.faehrt = await seite.evaluate(() => new DOMMatrix(getComputedStyle(document.getElementById('tuer')).transform).m42 < -20);
          await seite.unrouteAll({behavior: "ignoreErrors"});
    """
    try:
        r = browser_lauf(server.server_address[1], """
          await seite.setViewportSize({width: 390, height: 844});
          const start = {waitUntil: "commit"};
          await seite.route("**/*.json", () => {});
          await seite.goto(basis + "/index.html", start);
          await seite.waitForTimeout(2000);
        """ + lies.replace("%s", "json_haengt") + """
          await seite.route("**/data/*.js", (r) => r.abort());
          await seite.route("**/*.json", (r) => r.abort());
          await seite.goto(basis + "/index.html", start);
          await seite.waitForTimeout(2000);
        """ + lies.replace("%s", "script_fehlt") + """
          await seite.route("**/data/*.js", () => {});
          await seite.goto(basis + "/index.html", start);
          await seite.waitForTimeout(2000);
        """ + lies.replace("%s", "script_haengt"))
    finally:
        server.shutdown()
        server.server_close()
    a, b, c = (r.get(k, {}) for k in ("json_haengt", "script_fehlt", "script_haengt"))
    fehler = r.get("fehler", "")
    spielt = [d.get("knopf") is True and d.get("tor") == "Der Agent hat fünf Vorschläge." and d.get("faehrt") is True for d in (a, b, c)]
    check("S5 JSON-Abrufe hängen: nach 2 s steht die Startseite da, die Geschichte geht und 13 steht am Reiter Offene Freigaben",
          spielt[0] and a.get("offen") == "13" and a.get("meldung") == "", f"{a} {fehler}")
    check("S5 Daten-Skripte fehlen: eine lesbare Meldung sagt, was zu tun ist, die Geschichte geht trotzdem",
          spielt[1] and b.get("offen") is None and "neu laden" in b.get("meldung", "") and "python" not in b.get("meldung", ""), f"{b} {fehler}")
    check("S5 Daten-Skripte hängen: die Geschichte geht, keine Fehlermeldung, keine falsche Zahl am Reiter",
          spielt[2] and c.get("offen") is None and c.get("meldung") == "", f"{c} {fehler}")


def pruefe_probelauf() -> None:
    """Lücke 3 (24.12.): Stufe 1 mit echten Klicks einschalten und zurückstellen."""
    import time
    from test_probelauf import entwurf, faelle, klick

    tmp = Path(tempfile.mkdtemp(prefix="browser-probelauf-"))
    gate = FreigabeGate(db_pfad=tmp / "gate.sqlite", audit_pfad=tmp / "audit.jsonl")
    faelle(gate, 20, int(time.time()) - 1000)
    faelle(gate, 3, int(time.time()) - 800, tool="qa.mark_draft_links")
    _, lang = entwurf(gate, "lang", int(time.time()) - 700, seite="entwurf/" + "x" * 180)
    klick(gate, lang["proposal_id"], int(time.time()) - 700)
    server = erstelle_server(gate, port=freier_port())
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        r = browser_lauf(port, """
          await seite.goto(basis + "/live");
          await seite.fill("#token-input", reviewer);
          await seite.press("#token-input", "Enter");
          const reif = seite.locator("#probelauf-list .card", {hasText: "cms.save_draft"});
          const offen = seite.locator("#probelauf-list .card", {hasText: "qa.mark_draft_links"});
          await reif.waitFor({timeout: 10000});
          await seite.setViewportSize({width: 390, height: 900});
          ergebnis.breite = await seite.evaluate(() => document.documentElement.scrollWidth);
          ergebnis.zaehler = await offen.locator(".pill").innerText();
          ergebnis.offenKnopf = await offen.locator("button").isVisible();
          await reif.locator("button").click();
          await seite.waitForSelector("#banner:has-text('Stufe nicht geändert')", {timeout: 10000});
          await reif.locator("input").fill("Zwanzig Entwürfe geprüft");
          await reif.locator("button").click();
          await reif.locator(".pill:text-is('Stufe 1')").waitFor({timeout: 10000});
          ergebnis.an = await reif.locator("button").innerText();
          await seite.click("#notaus-oeffnen");
          await seite.fill("#notaus-grund", "Kurz angehalten");
          await seite.click("#notaus-btn");
          await seite.click("#notaus-ja");
          await seite.waitForSelector("#notaus-titel:text-is('Not-Aus gilt')", {timeout: 10000});
          ergebnis.beiNotAus = await reif.locator(".stand").innerText();
          await seite.fill("#notaus-grund", "Geht wieder weiter");
          await seite.click("#notaus-btn");
          await seite.waitForSelector("#notaus-titel:text-is('Not-Aus')", {state: "attached", timeout: 10000});
        """)
        check("Probelauf: 3 von 20 hat keinen Knopf, 20 von 20 geht mit Begründung auf Stufe 1",
              r.get("zaehler") == "3 von 20" and r.get("offenKnopf") is False and r.get("an") == "Zurück auf Stufe 2", str(r))
        check("Ein sehr langer Seitenname sprengt /live bei 390 Pixeln nicht", r.get("breite") == 390, str(r))
        check("Bei Not-Aus steht am Probelauf, dass der Schritt nicht allein läuft", "läuft auch dieser Schritt nicht allein" in r.get("beiNotAus", ""), str(r))
        check("Nach dem Klick läuft der nächste Entwurf ohne Freigabe", entwurf(gate, "danach", int(time.time()))[0] == 200)
        r = browser_lauf(port, """
          await seite.goto(basis + "/live");
          await seite.fill("#token-input", reviewer);
          await seite.press("#token-input", "Enter");
          const fall = seite.locator("#auto-list .card", {hasText: "entwurf/seite-danach"});
          await fall.waitFor({timeout: 10000});
          await fall.locator("summary").click();
          await fall.locator("button").click();
          await seite.waitForSelector("#banner:has-text('Nicht gemeldet')", {timeout: 10000});
          await fall.locator("input").fill("Falscher Preis im Text");
          await fall.locator("button").click();
          await seite.waitForSelector("#banner:has-text('Als falsch gemeldet')", {timeout: 10000});
          ergebnis.weg = await fall.count();
          ergebnis.pille = await seite.locator("#recent-list .pill").first().innerText();
        """)
        check("„War falsch“ geht nur mit Grund, danach ist der Fall weg und der nächste Entwurf wartet wieder",
              (r.get("weg"), r.get("pille"), entwurf(gate, "nach-meldung", int(time.time()))[0]) == (0, "War falsch", 202), str(r))
        with gate._connect() as conn:  # 60 Fälle ohne Klick, der älteste heißt Seite 0
            spalten = [s[1] for s in conn.execute("PRAGMA table_info(proposals)")]
            zeile = dict(conn.execute("SELECT * FROM proposals WHERE tool_name = 'cms.save_draft' LIMIT 1").fetchone())
            for i in range(60):
                args = {**json.loads(zeile["args_json"]), "page": f"entwurf/alt-{i}"}
                neue = {**zeile, "proposal_id": f"prop-alt-{i}", "idempotency_key": f"alt-{i}", "vorschlag_id": f"alt-{i}", "status": "AUTO_APPROVED",
                        "created_at": int(time.time()) + i - 100, "args_json": json.dumps(args)}
                conn.execute(f"INSERT INTO proposals ({', '.join(spalten)}) VALUES ({', '.join('?' * len(spalten))})", [neue[s] for s in spalten])
        r = browser_lauf(port, """
          await seite.goto(basis + "/live");
          await seite.fill("#token-input", reviewer);
          await seite.press("#token-input", "Enter");
          const karten = seite.locator("#auto-list .card");
          await karten.nth(49).waitFor({timeout: 10000});
          ergebnis.erst = [await karten.count(), await seite.locator("#auto-hinweis").innerText()];
          await seite.click("#auto-mehr");
          await karten.nth(59).waitFor({timeout: 10000});
          await seite.waitForTimeout(2500);  // auch das nächste Nachladen behält die älteren
          ergebnis.dann = [await karten.count(), await karten.last().innerText(), await seite.locator("#auto-mehr").isVisible()];
        """)
        check("60 Fälle ohne Klick: /live nennt die 50 neuesten von 60, „Ältere zeigen“ bringt den Rest und bleibt so",
              r.get("erst", [0, ""])[0] == 50 and "50 neuesten von 60" in r["erst"][1] and r.get("dann", [0, "", True])[0] == 60
              and "entwurf/alt-0" in r["dann"][1] and r["dann"][2] is False, str(r))
    finally:
        server.shutdown()
        server.server_close()


def pruefe_stichprobe() -> None:
    """25.12.: die Stichprobe im Eingang. Nie neben einer anderen Karte, und zuerst nur, wenn sie einen Schritt aufhält."""
    import time
    from test_probelauf import allein, bewaehre, entwurf, ziehe_an

    tmp = Path(tempfile.mkdtemp(prefix="browser-stichprobe-"))
    gate = FreigabeGate(db_pfad=tmp / "gate.sqlite", audit_pfad=tmp / "audit.jsonl")
    jetzt = int(time.time())
    bewaehre(gate, jetzt - 1000)
    ziehe_an(gate, 3)
    allein(gate, 20, jetzt - 500)
    server = erstelle_server(gate, port=freier_port())
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        entwurf(gate, "wartet", jetzt)
        r = browser_lauf(port, """
          await seite.goto(basis + "/live");
          await seite.fill("#token-input", reviewer);
          await seite.press("#token-input", "Enter");
          const karten = seite.locator("#proposals-list [data-proposal-id]");
          const knopf = (t) => karten.first().getByRole("button", {name: t, exact: true});
          await knopf("Stimmt").waitFor({timeout: 10000});
          await seite.waitForTimeout(1300);
          ergebnis.erst = [await karten.count(), await karten.first().innerText(), await seite.locator("h2", {has: seite.locator("#open-count")}).textContent()];
          await knopf("Stimmt").click();
          await seite.waitForSelector("#banner:has-text('Der Fall stimmt')", {timeout: 10000});
          await knopf("Freigeben und ausführen").waitFor({timeout: 10000});
          ergebnis.dann = [await karten.count(), await karten.first().locator("[data-stichprobe]").innerText()];
          await seite.waitForTimeout(1300);
          await knopf("Freigeben und ausführen").click();
          await knopf("War falsch").waitFor({timeout: 10000});
          await seite.waitForTimeout(1300);
          await knopf("War falsch").click();
          ergebnis.ohneGrund = await seite.locator("#banner").innerText();
          await karten.first().locator("textarea").fill("Falscher Preis im Text");
          const vorschlag = await fetch(basis + "/v1/proposals", {method: "POST", headers: {"Content-Type": "application/json", "X-Api-Token": %s},
            body: JSON.stringify({mandant_id: "alpenblick-hotel", tool_name: "cms.publish_page", vorschlag_id: "neu", args: {slug: "neu"}})});
          ergebnis.neu = vorschlag.status;
          await seite.waitForTimeout(2600);
          ergebnis.beimSchreiben = [await karten.count(), await knopf("War falsch").count()];
          await knopf("War falsch").click();
          await seite.waitForSelector("#banner:has-text('Als falsch gemeldet')", {timeout: 10000});
          await seite.locator("#proposals-list", {hasText: "cms.publish_page"}).waitFor({timeout: 10000});
          ergebnis.ende = [await karten.count(), await knopf("War falsch").count()];
        """.replace("%s", json.dumps(DEMO_AGENT_TOKEN)))
        erst, dann = r.get("erst", [0, "", ""]), r.get("dann", [0, ""])
        check("Die überfällige Stichprobe steht allein im Eingang, die Überschrift zählt eine Karte und nennt den Rest",
              erst[0] == 1 and "Dieser Fall lief allein. Stimmt er?" in erst[1] and erst[2] == "Offene Vorschläge (1), danach noch 2", str(r))
        check("Nach „Stimmt“ kommt der wartende Fall und nennt den Grund in einem Satz",
              dann[0] == 1 and "wartet auf dich, weil eine Stichprobe noch nicht angesehen war" in dann[1], str(r))
        check("„War falsch“ geht nur mit Grund, und wer schreibt, behält die Karte, auch wenn ein Vorschlag eintrifft",
              "was falsch war" in r.get("ohneGrund", "") and r.get("neu") == 202 and r.get("beimSchreiben") == [1, 1] and r.get("ende") == [1, 0], str(r))
        check("Danach steht der Bereich auf Stufe 2", entwurf(gate, "danach", int(time.time()))[0] == 202 and not gate.liste_probelauf()[0]["aktiv"])
    finally:
        server.shutdown()
        server.server_close()


def pruefe_rueckblick() -> None:
    """27.12.: der Grund von vor einer Woche. Er kommt zuletzt, sagt „dein“ nur zu dem, der ihn schrieb, und ein Nein ändert nichts am Ziel."""
    import time
    from gate_core import RUECKBLICK_NACH_SEK
    from test_probelauf import GRUND, ja_auf_stufe_3

    tmp = Path(tempfile.mkdtemp(prefix="browser-rueckblick-"))
    gate = FreigabeGate(db_pfad=tmp / "gate.sqlite", audit_pfad=tmp / "audit.jsonl", weitere_reviewer_tokens={"kollegin-token-1234567890": "kollegin"})
    jetzt = int(time.time())
    ja_auf_stufe_3(gate, "a", jetzt - RUECKBLICK_NACH_SEK - 60)
    gate.erstelle_proposal(DEMO_AGENT_TOKEN, {"mandant_id": "alpenblick-hotel", "tool_name": "cms.publish_page", "vorschlag_id": "s", "idempotency_key": "s",
                                              "args": {"slug": "winter", "titel": "Winter", "inhalt": "Text"}})
    server = erstelle_server(gate, port=freier_port())
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        r = browser_lauf(port, """
          await seite.setViewportSize({width: 390, height: 900});
          const karten = seite.locator("#proposals-list [data-proposal-id]");
          const knopf = (t) => karten.first().getByRole("button", {name: t, exact: true});
          const herein = async (s, token) => { await s.goto(basis + "/live"); await s.fill("#token-input", token); await s.press("#token-input", "Enter"); };
          await herein(seite, reviewer);
          await knopf("Freigeben und ausführen").waitFor({timeout: 10000});
          ergebnis.erst = [await karten.count(), await seite.locator("h2", {has: seite.locator("#open-count")}).textContent()];
          await seite.waitForTimeout(1300);
          await knopf("Freigeben und ausführen").click();
          await knopf("Ja, stimmte").waitFor({timeout: 10000});
          ergebnis.karte = await karten.first().innerText();
          ergebnis.felder = await karten.first().locator("textarea, input").count();
          ergebnis.breit = await seite.evaluate(() => document.documentElement.scrollWidth - innerWidth);
          // Wechsel im selben Fenster: die Karte von eben darf nicht stehen bleiben
          await seite.click("#logout-btn");
          await seite.fill("#token-input", "kollegin-token-1234567890"); await seite.press("#token-input", "Enter");
          await seite.locator("#proposals-list .grund").waitFor({timeout: 10000});
          ergebnis.kollegin = await seite.locator("#proposals-list").innerText();
          await seite.click("#logout-btn");
          await seite.fill("#token-input", reviewer); await seite.press("#token-input", "Enter");
          await knopf("Nein").waitFor({timeout: 10000});
          await seite.waitForTimeout(1300);
          await knopf("Nein").click();
          await seite.waitForSelector("#banner:has-text('Der Grund stimmte nicht')", {timeout: 10000});
          await seite.locator("#proposals-list .leer").waitFor({timeout: 10000});
          ergebnis.ende = await seite.locator("#banner").innerText();
        """)
        karte = r.get("karte", "")
        check("Der Rückblick wartet, bis der offene Vorschlag entschieden ist", r.get("erst") == [1, "Offene Vorschläge (1), danach noch einer"], str(r))
        check("Die Karte zeigt den Grund von damals neben dem Stand von heute, ohne Feld zum Ausfüllen",
              all(t in karte for t in ("Vor 7 Tagen freigegeben", "Hat dein Grund gestimmt?", GRUND, "Das hast du geschrieben.", "Budget 80 EUR auf 140 EUR", "140 EUR, unverändert"))
              and r.get("felder") == 0 and r.get("breit") == 0, str(r))
        check("Eine Kollegin liest, wer den Grund schrieb, und nicht „dein Grund“",
              "Hat der Grund gestimmt?" in r.get("kollegin", "") and "Geschrieben von account-team@agentur.example." in r.get("kollegin", ""), str(r))
        check("Ein Nein kommt ins Protokoll, das Budget bleibt, die Karte ist weg",
              "Am Ziel hat sich nichts geändert" in r.get("ende", "") and gate.lese_ziel_zustand("alpenblick-hotel", "skiurlaub-tirol")["daily_budget_eur"] == 140
              and gate.liste_rueckblick() == [], str(r))
    finally:
        server.shutdown()
        server.server_close()


def pruefe_ehrliche_karte() -> None:
    """Scheibe 8 (24.12.): die Karte sagt, dass es zu diesem Ziel schon ein Nein gab."""
    tmp = Path(tempfile.mkdtemp(prefix="browser-ehrlich-"))
    gate = FreigabeGate(db_pfad=tmp / "gate.sqlite", audit_pfad=tmp / "audit.jsonl")
    for vid, budget in (("a", 120), ("b", 121), ("c", 130)):
        gate.erstelle_proposal(DEMO_AGENT_TOKEN, {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "vorschlag_id": vid, "idempotency_key": vid,
                                       "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": budget}})
    gate.erstelle_proposal(DEMO_AGENT_TOKEN, {"mandant_id": "alpenblick-hotel", "tool_name": "cms.publish_page", "vorschlag_id": "s", "idempotency_key": "s",
                                              "args": {"slug": "winter", "titel": "Winter", "inhalt": "Text"}})
    server = erstelle_server(gate, port=freier_port())
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        r = browser_lauf(port, """
          await seite.setViewportSize({width: 390, height: 900});
          await seite.goto(basis + "/live");
          await seite.fill("#token-input", reviewer);
          await seite.press("#token-input", "Enter");
          const karte = (b) => seite.locator("#proposals-list .card", {hasText: b + " EUR"});
          await karte(121).waitFor({timeout: 10000});
          ergebnis.vorher = await karte(121).locator("[data-nein]").isVisible();
          await seite.waitForTimeout(1200);
          // Der Hinweis erscheint auf einer Karte, die stehen bleibt: ihre Knöpfe rutschen, also zählt ein Klick erst nach einer Sekunde
          let entschieden = 0;
          await seite.route("**/v1/live/decide", (r) => { entschieden += 1; return r.abort(); });
          await seite.route("**/v1/live/overview*", async (r) => {
            const antwort = await r.fetch(); const d = await antwort.json();
            d.proposals.filter((p) => p.args.daily_budget_eur === 121).forEach((p) => { p.frueheres_nein = {tool_name: "x", budget_eur: 9, notiz: "", am: 1}; });
            await r.fulfill({response: antwort, json: d});
          });
          await karte(121).locator("textarea").fill("Budget geprüft");
          await karte(121).locator("[data-nein]").waitFor({timeout: 10000});
          await karte(121).locator("button[data-act=approve]").evaluate((k) => k.dispatchEvent(new MouseEvent("click", {bubbles: true, detail: 1})));
          ergebnis.gerutscht = [entschieden, await seite.locator("#banner").innerText()];
          await seite.unroute("**/v1/live/decide"); await seite.unroute("**/v1/live/overview*");
          await karte(121).locator("[data-nein]").waitFor({state: "hidden", timeout: 10000});
          await seite.waitForTimeout(1200);
          await karte(120).locator("textarea").fill("zu teuer <b>wirklich</b>");
          await karte(120).locator("button[data-act=reject]").click();
          await karte(121).locator("[data-nein]").waitFor({timeout: 10000});
          ergebnis.nein = await karte(121).locator("[data-nein]").innerText();
          ergebnis.breite = await seite.evaluate(() => document.documentElement.scrollWidth);
          const bericht = seite.locator("#proposals-list .card", {hasText: "cms.publish_page"});
          await seite.waitForTimeout(1200);
          await bericht.locator("textarea").fill("Text gelesen");
          await bericht.locator("button[data-act=approve]").click();
          await seite.waitForSelector("#banner:has-text('nur protokolliert')", {timeout: 10000});
          ergebnis.liste = await seite.locator("#recent-list tr", {hasText: "winter"}).first().innerText();
          // Wer 130 freigibt, ändert das Ziel. Die Karte mit 121 steht noch da und sagt jetzt, dass sie veraltet ist
          const stand = async () => [await karte(121).locator("[data-veraltet]").isVisible(), await karte(121).locator(".btn-approve").isDisabled(), await karte(121).locator(".btn-reject").isDisabled()];
          ergebnis.frisch = await stand();
          await seite.waitForTimeout(1200);
          await karte(130).locator("textarea").fill("Budget geprüft");
          await karte(130).locator(".btn-approve").click();
          await karte(121).locator("[data-veraltet]").waitFor({timeout: 10000});
          ergebnis.alt = await stand();
          ergebnis.altText = await karte(121).innerText();
          ergebnis.breiteAlt = await seite.evaluate(() => document.documentElement.scrollWidth);
        """)
        check("Erscheint der Hinweis unter der Maus, zählt der Klick auf dieser Karte noch nicht",
              r.get("gerutscht", [1, ""])[0] == 0 and "verschoben" in r["gerutscht"][1], str(r))
        check("Ändert sich das Ziel, steht „Veraltet“ auf der wartenden Karte, Freigeben ist aus und Ablehnen geht",
              r.get("frisch") == [False, False, False] and r.get("alt") == [True, True, False] and "Veraltet" in r.get("altText", "")
              and "neu vorschlagen" in r["altText"] and r.get("breiteAlt") == 390, str(r))
        check("Freigegebene Seite ohne CMS: Banner und Liste sagen „nur protokolliert“, nicht „Ausgeführt“",
              "Nur protokolliert" in r.get("liste", "") and "Ausgeführt" not in r["liste"], str(r))
        check("Nach dem Nein zu 120 zeigt die offene Karte mit 121 den Hinweis samt Notiz, als Text und nicht als HTML",
              r.get("vorher") is False and "schon ein Nein" in r.get("nein", "") and "120 EUR am Tag" in r["nein"] and "<b>wirklich</b>" in r["nein"]
              and r.get("breite") == 390, str(r))
    finally:
        server.shutdown()
        server.server_close()


def pruefe_alltag() -> None:
    """Drei Alltagsfälle vom 24.12. auf dem Handy: wer geklickt hat, zurück nach einem falschen Ja, ein Nein zurücknehmen."""
    tmp = Path(tempfile.mkdtemp(prefix="browser-alltag-"))
    gate = FreigabeGate(db_pfad=tmp / "gate.sqlite", audit_pfad=tmp / "audit.jsonl", weitere_reviewer_tokens={"token-von-anna": "anna"})

    def schlage_vor(vid: str, budget: int) -> str:
        return gate.erstelle_proposal(DEMO_AGENT_TOKEN, {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "vorschlag_id": vid,
                                                         "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": budget}})[1].get("proposal_id", "")
    schlage_vor("hoch", 240)
    server = erstelle_server(gate, port=freier_port())
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    anmelden = """
          await seite.setViewportSize({width: 390, height: 900});
          await seite.goto(basis + "/live");
          await seite.fill("#token-input", "token-von-anna");
          await seite.press("#token-input", "Enter");
          const karte = (b) => seite.locator("#proposals-list .card", {hasText: b + " EUR"});
          const breite = () => seite.evaluate(() => document.documentElement.scrollWidth);
    """
    try:
        r = browser_lauf(port, anmelden + """
          await karte(240).waitFor({timeout: 10000});
          ergebnis.ich = await seite.locator("#auth-titel").innerText();
          await seite.waitForTimeout(1200);
          await karte(240).locator("textarea").fill("Budget geprüft");
          await karte(240).locator(".btn-approve").click();
          await seite.waitForSelector("#recent-list [data-von]", {timeout: 10000});
          ergebnis.wer = await seite.locator("#recent-list [data-von]").first().innerText();
          ergebnis.breite = await breite();
          await seite.route("**/v1/live/overview*", async (r) => { await new Promise((f) => setTimeout(f, 1000)); await r.continue().catch(() => {}); });
          await seite.waitForRequest("**/v1/live/overview*");
          await seite.click("#logout-btn");  // die Antwort von eben kommt erst danach
          await seite.waitForTimeout(2500);
          ergebnis.abgemeldet = await seite.locator("#auth-titel").innerText();
        """)
        check("Nach dem Abmelden nennt eine späte Antwort keinen Namen mehr", r.get("abgemeldet") == "Reviewer-Token", str(r))
        check("Anna meldet sich mit ihrem Token an: oben und im Verlauf steht ihr Name", r.get("ich") == "Verbunden als anna" and r.get("wer") == "Ja von anna"
              and r.get("breite") == 390, str(r))
        schlage_vor("zurueck", 80)
        r = browser_lauf(port, anmelden + """
          await karte(80).waitFor({timeout: 10000});
          ergebnis.karte = await karte(80).innerText();
          ergebnis.breite = await breite();
          await seite.waitForTimeout(1200);
          await karte(80).locator("textarea").fill("Das war ein Fehlklick");
          await karte(80).locator(".btn-approve").click();
          await seite.waitForSelector("#banner:has-text('ausgeführt')", {timeout: 10000});
        """)
        check("Zurück nach einem falschen Ja: „Korrektur“ steht auf der Karte, nach dem Klick gilt wieder der alte Wert", "Korrektur" in r.get("karte", "")
              and r.get("breite") == 390 and gate.lese_ziel_zustand("alpenblick-hotel", "skiurlaub-tirol")["daily_budget_eur"] == 80, str(r))
        winter = {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "args": {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 95}}
        nein = gate.erstelle_proposal(DEMO_AGENT_TOKEN, {**winter, "vorschlag_id": "fehlklick"})[1]["proposal_id"]
        gate.entscheide_proposal("token-von-anna", nein, {"decision": "reject", "notiz": "Jetzt nicht"})
        r = browser_lauf(port, anmelden + """
          await seite.locator("#neins summary").click();
          const nein = seite.locator("#neins-list .card");
          ergebnis.nein = await nein.innerText();
          ergebnis.breite = await breite();
          await nein.locator("button").click();
          await seite.waitForSelector("#banner:has-text('Nicht zurückgenommen')", {timeout: 10000});
          await nein.locator("input").fill("War ein Fehlklick");
          await seite.waitForTimeout(2500);  // das Nachladen lässt den halb getippten Grund stehen
          await nein.locator("button").click();
          await seite.waitForSelector("#banner:has-text('Nein zurückgenommen')", {timeout: 10000});
          await seite.locator("#neins").waitFor({state: "hidden", timeout: 10000});
        """)
        nochmal = gate.erstelle_proposal(DEMO_AGENT_TOKEN, {**winter, "vorschlag_id": "nochmal"})[0]
        check("Ein Nein zurücknehmen: nur mit Grund, der Name steht dabei, danach darf der Agent neu vorschlagen", "Nein von anna" in r.get("nein", "")
              and r.get("breite") == 390 and nochmal == 202 and "fehler" not in r, f"{r} {nochmal}")
    finally:
        server.shutdown()
        server.server_close()


def pruefe_verrutschen(weg: str) -> None:
    """Fremder Blick 24.12.: eine Karte verschwindet, die nächste rutscht unter die Maus. Derselbe Klick darf sie nicht freigeben.
    weg: 'obere' oder 'untere' Karte verschwindet. Bei der unteren wird die Seite kürzer und scrollt, die Karte selbst bleibt am Platz."""
    tmp = Path(tempfile.mkdtemp(prefix="browser-rutsch-"))
    gate = FreigabeGate(db_pfad=tmp / "gate.sqlite", audit_pfad=tmp / "audit.jsonl")
    server = erstelle_server(gate, port=freier_port())
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        pids = [post(port, "/v1/proposals", {"mandant_id": "alpenblick-hotel", "tool_name": "cms.publish_page", "vorschlag_id": s,
                                             "args": {"slug": s}}, DEMO_AGENT_TOKEN)[1]["proposal_id"] for s in ("harmlos", "heikel")]
        r = browser_lauf(port, """
          await seite.goto(basis + "/live");
          await seite.fill("#token-input", reviewer);
          await seite.press("#token-input", "Enter");
          const knopf = (id) => seite.locator(`[data-proposal-id=${id}] .btn-approve`);
          await knopf(%s).waitFor({timeout: 10000});
          // Aus derselben Sekunde ist die Reihenfolge zufällig, darum hier von der Seite ablesen
          const ids = await seite.locator("#proposals-list [data-proposal-id]").evaluateAll((e) => e.map((x) => x.dataset.proposalId));
          const [erste, zweite] = %s === "obere" ? ids : ids.reverse();
          await knopf(erste).scrollIntoViewIfNeeded();
          const k = await knopf(erste).boundingBox();
          const x = k.x + k.width / 2, y = k.y + k.height / 2;
          await seite.mouse.move(x, y);
          await seite.waitForTimeout(1500);
          await fetch(basis + "/v1/live/decide", {method: "POST", headers: {"Content-Type": "application/json", "X-Api-Token": reviewer},
            body: JSON.stringify({proposal_id: erste, decision: "reject", notiz: "von anderer Stelle abgelehnt"})});
          await seite.waitForSelector(`[data-proposal-id=${erste}]`, {state: "detached", timeout: 10000});
          await seite.mouse.click(x, y);
          await seite.waitForSelector("#banner:has-text('verschoben')", {timeout: 3000}).catch(() => {});
          ergebnis.nachRutschen = await seite.locator(`[data-proposal-id=${zweite}]`).count();
          await seite.waitForTimeout(1500);
          await knopf(zweite).click();
          await seite.waitForSelector(`[data-proposal-id=${zweite}]`, {state: "detached", timeout: 10000});
          await seite.waitForSelector("#banner:has-text('Freigegeben')", {timeout: 10000}).catch(() => {});  // die Meldung kommt nach der Liste
          ergebnis.danach = await seite.locator("#banner").innerText();
        """ % (json.dumps(pids[1]), json.dumps(weg)))
        check(f"Die {weg} Karte verschwindet, die andere rutscht unter die Maus: der Klick gibt nichts frei, eine Sekunde später geht es",
              r.get("nachRutschen") == 1 and r.get("danach", "").startswith("Freigegeben und nur protokolliert"), str(r))
    finally:
        server.shutdown()
        server.server_close()


def pruefe_umgeschaltet() -> None:
    """Letzter Blick 24.12.: ein Knopf für An und Aus. Schaltet jemand anders um, während der Grund getippt wird, darf der Klick nicht das Gegenteil tun."""
    import time
    from test_probelauf import AGENT_ID, MANDANT, TOOL, faelle, schalte

    tmp = Path(tempfile.mkdtemp(prefix="browser-umgeschaltet-"))
    gate = FreigabeGate(db_pfad=tmp / "gate.sqlite", audit_pfad=tmp / "audit.jsonl")
    faelle(gate, 20, int(time.time()) - 1000)
    an = schalte(gate, "einschalten", int(time.time()) - 500)[0]
    server = erstelle_server(gate, port=freier_port())
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        r = browser_lauf(port, """
          await seite.goto(basis + "/live");
          await seite.fill("#token-input", reviewer);
          await seite.press("#token-input", "Enter");
          const anderer = (pfad, daten) => fetch(basis + pfad, {method: "POST", headers: {"Content-Type": "application/json", "X-Api-Token": reviewer}, body: JSON.stringify(daten)});
          const karte = seite.locator("#probelauf-list .card");
          await karte.locator("button:text-is('Zurück auf Stufe 2')").waitFor({timeout: 10000});
          await karte.locator("input").fill("Bitte sofort wieder stoppen");
          await anderer("/v1/stufe1", {aktion: "ausschalten", mandant_id: %s, agent_id: %s, tool_name: %s, grund: "war schneller"});
          await karte.locator("button:text-is('Auf Stufe 1 stellen')").waitFor({timeout: 10000});
          await karte.locator("button").dblclick();
          await seite.waitForTimeout(700);
          ergebnis.stufe = await karte.locator(".pill").innerText();
          await seite.click("#notaus-oeffnen");
          await seite.fill("#notaus-grund", "Zahlen stimmen nicht");
          await anderer("/v1/not-aus", {aktion: "ausloesen", grund: "war schneller"});
          await seite.waitForSelector("#notaus-titel:text-is('Not-Aus gilt')", {timeout: 10000});
          await seite.dblclick("#notaus-btn");
          await seite.waitForTimeout(700);
          ergebnis.notaus = await seite.locator("#notaus-titel").innerText();
          await seite.fill("#notaus-grund", "Zahlen sind geklärt");
          await seite.click("#notaus-btn");
          await seite.waitForSelector("#notaus-titel:text-is('Not-Aus')", {state: "attached", timeout: 10000}).catch(() => {});
          ergebnis.danach = await seite.locator("#notaus-titel").textContent();
        """ % tuple(json.dumps(x) for x in (MANDANT, AGENT_ID, TOOL)))
        check("Stufe 1 wurde nebenan ausgeschaltet: der Klick zum Stoppen schaltet sie nicht wieder ein", an == 200 and r.get("stufe") == "20 von 20", str(r))
        check("Not-Aus wurde nebenan ausgelöst: der Klick zum Auslösen hebt ihn nicht auf, mit neuem Grund geht es",
              r.get("notaus") == "Not-Aus gilt" and r.get("danach") == "Not-Aus", str(r))
    finally:
        server.shutdown()
        server.server_close()


def pruefe_meldung() -> None:
    """30.12.: Die Meldung nach einem Klick wartet auf die neue Liste. Kommt die nicht, geht die Meldung trotzdem nicht verloren."""
    for was, laden in (("scheitert", "(r) => r.abort()"), ("hängt", "() => {}")):
        tmp = Path(tempfile.mkdtemp(prefix="browser-meldung-"))
        gate = FreigabeGate(db_pfad=tmp / "gate.sqlite", audit_pfad=tmp / "audit.jsonl")
        server = erstelle_server(gate, port=freier_port())
        port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            post(port, "/v1/proposals", {"mandant_id": "alpenblick-hotel", "tool_name": "cms.publish_page", "vorschlag_id": "m", "args": {"slug": "m"}}, DEMO_AGENT_TOKEN)
            r = browser_lauf(port, """
              await seite.goto(basis + "/live");
              await seite.fill("#token-input", reviewer);
              await seite.press("#token-input", "Enter");
              await seite.locator("[data-proposal-id] .btn-reject").waitFor({timeout: 10000});
              await seite.waitForTimeout(1300);
              await seite.route("**/v1/live/overview*", %s);
              await seite.locator("[data-proposal-id] .btn-reject").click();
              await seite.waitForTimeout(6500);
            """ % laden)
            texte = [t for _, t in meldungen if t.startswith("Abgelehnt.")]
            check(f"Das Laden nach dem Klick {was}: die Meldung kommt trotzdem und sagt, dass die Liste noch nicht neu ist",
                  len(texte) == 1 and "gesperrt, bis du das Nein zurücknimmst" in texte[0] and texte[0].endswith("noch nicht neu geladen."), f"{texte} {r}")
        finally:
            meldungen.clear()
            server.shutdown()
            server.server_close()


def pruefe_haengend(knopf: str) -> None:
    """Letzter Blick 24.12.: zwei hängende Vorgänge. Ein Doppelklick auf den ersten darf den zweiten nicht mit ausführen oder verwerfen."""
    tmp = Path(tempfile.mkdtemp(prefix="browser-haengend-"))
    gate = FreigabeGate(db_pfad=tmp / "gate.sqlite", audit_pfad=tmp / "audit.jsonl")
    server = erstelle_server(gate, port=freier_port())
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for kampagne in ("skiurlaub-tirol", "winter-spa-tirol"):  # freigegeben, aber kein Worker holt das Ticket ab
            pid = post(port, "/v1/proposals", {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "vorschlag_id": kampagne,
                                               "args": {"campaign_id": kampagne, "daily_budget_eur": 90}}, DEMO_AGENT_TOKEN)[1]["proposal_id"]
            post(port, f"/v1/proposals/{pid}/decide", {"decision": "approve", "notiz": "Budget geprüft", "display_hash": gate.anzeige_hash(pid)}, DEMO_REVIEWER_TOKEN)
        post(port, "/v1/proposals", {"mandant_id": "alpenblick-hotel", "tool_name": "cms.publish_page", "vorschlag_id": "still", "args": {"slug": "still"}}, DEMO_AGENT_TOKEN)
        r = browser_lauf(port, """
          await seite.setViewportSize({width: 390, height: 900});
          await seite.goto(basis + "/live");
          await seite.fill("#token-input", reviewer);
          await seite.press("#token-input", "Enter");
          const knoepfe = seite.locator("#haengend-list [data-h=%s]");
          await knoepfe.first().waitFor({timeout: 10000});
          ergebnis.vorher = await knoepfe.count();
          await seite.waitForTimeout(1500);
          await knoepfe.first().scrollIntoViewIfNeeded();
          const k = await knoepfe.first().boundingBox();
          await seite.mouse.dblclick(k.x + k.width / 2, k.y + k.height / 2, {delay: 40});
          await seite.waitForTimeout(1500);
          ergebnis.nachDoppelklick = await knoepfe.count();
          await knoepfe.first().click({timeout: 5000}).catch(() => {});
          await seite.waitForTimeout(1000);
          ergebnis.danach = await knoepfe.count();
          // Die Antwort auf einen Klick geht verloren, das Gate hat aber gearbeitet
          await seite.waitForTimeout(1500);  // die offene Karte ist eben verrutscht und nimmt erst danach Klicks an
          await seite.route("**/v1/live/decide", async (r) => { await r.fetch(); await r.abort(); });
          await seite.locator("[data-proposal-id] .btn-approve").click({timeout: 10000});
          await seite.waitForSelector("#banner:has-text('Gate nicht erreichbar')", {timeout: 5000});
          ergebnis.verloren = await seite.locator("#banner").innerText();
        """ % knopf)
        check(f"Doppelklick auf „{'Erneut ausführen' if knopf == 'retry' else 'Verwerfen'}“ trifft nur den ersten hängenden Vorgang, der zweite geht danach",
              (r.get("vorher"), r.get("nachDoppelklick"), r.get("danach")) == (2, 1, 0), str(r))
        check("Antwort geht nach dem Klick verloren: /live behauptet nicht, es sei nichts ausgeführt",
              "Ausgang ist offen" in r.get("verloren", "") and "Nicht ausgeführt" not in r.get("verloren", ""), str(r))
    finally:
        server.shutdown()
        server.server_close()


def pruefe_knoepfe() -> None:
    """Lücke 2 (24.12.): Abgleichen, Klären und Not-Aus mit echten Klicks in /live."""
    import time
    from gate_core import UNKNOWN_FRIST_SEK

    tmp = Path(tempfile.mkdtemp(prefix="browser-knoepfe-"))
    gate = FreigabeGate(db_pfad=tmp / "gate.sqlite", audit_pfad=tmp / "audit.jsonl")
    server = erstelle_server(gate, port=freier_port())
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    echt = gate._schreibe_simuliertes_ziel

    def verloren(**k: object) -> None:
        if k["campaign_id"] == "skiurlaub-tirol":
            echt(**k)
        else:
            gate.simuliere_externe_aenderung("alpenblick-hotel", str(k["campaign_id"]), 77)
        raise TimeoutError("Antwort verloren")

    try:
        gate.ziel_schreiben = verloren
        for kampagne in ("skiurlaub-tirol", "winter-spa-tirol"):
            _, p = post(port, "/v1/proposals", {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "vorschlag_id": kampagne,
                                                "args": {"campaign_id": kampagne, "daily_budget_eur": 100}}, DEMO_AGENT_TOKEN)
            pid = p["proposal_id"]
            post(port, "/v1/live/decide", {"proposal_id": pid, "decision": "approve", "notiz": "Budget geprüft",
                                           "display_hash": gate.anzeige_hash(pid)}, DEMO_REVIEWER_TOKEN)
        gate.ziel_schreiben = echt
        with gate._connect() as conn:  # der zweite Vorgang ist über der Frist und landet beim Menschen
            conn.execute("UPDATE dispatches SET unklar_seit = ? WHERE proposal_id = ?", (int(time.time()) - UNKNOWN_FRIST_SEK - 5, pid))
        gate.gleiche_ab(DEMO_REVIEWER_TOKEN, pid)
        post(port, "/v1/proposals", {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.pause_campaign", "vorschlag_id": "pause",
                                     "args": {"campaign_id": "winter-spa-tirol"}}, DEMO_AGENT_TOKEN)
        r = browser_lauf(port, """
          await seite.goto(basis + "/live");
          await seite.fill("#token-input", reviewer);
          await seite.press("#token-input", "Enter");
          // Nur Selektoren, kein eval: die CSP von /live verbietet es
          const banner = () => seite.locator("#banner").innerText();
          await seite.waitForSelector("[data-u=abgleich]", {timeout: 10000});
          ergebnis.karten = await seite.locator("[data-unklar-id]").count();
          const oben = async (s) => (await seite.locator(s).first().boundingBox()).y;
          const groesse = seite.viewportSize();
          await seite.setViewportSize({width: 390, height: 844});
          ergebnis.hoehen = [await oben("#unklar-kopf"), await oben("[data-proposal-id]")];
          if (groesse) await seite.setViewportSize(groesse);
          await seite.click("[data-u=abgleich]");
          await seite.waitForSelector("[data-u=abgleich]", {state: "detached", timeout: 10000});
          await seite.waitForSelector("#banner:has-text('im Ziel')", {timeout: 10000});  // die Meldung kommt nach der Liste
          ergebnis.abgleich = await banner();
          await seite.click("[data-u=nicht_ausgefuehrt]");
          await seite.waitForSelector("#banner:has-text('Noch nicht geklärt')", {timeout: 10000});
          ergebnis.ohneGrund = await seite.locator("[data-unklar-id]").count();
          await seite.fill("[data-unklar-id] textarea", "im Konto nachgesehen");
          await seite.waitForTimeout(2500);
          ergebnis.textBleibt = await seite.inputValue("[data-unklar-id] textarea");
          await seite.click("[data-u=nicht_ausgefuehrt]");
          await seite.waitForSelector("[data-unklar-id]", {state: "detached", timeout: 10000});
          ergebnis.zu = [await seite.locator("#notaus-karte").isVisible(), await seite.locator("#notaus-oeffnen").isVisible()];
          await seite.click("#notaus-oeffnen");
          await seite.click("#notaus-btn");
          await seite.waitForSelector("#banner:has-text('Not-Aus nicht geändert')", {timeout: 10000});
          ergebnis.leer = await seite.locator("#unklar-kopf").isVisible();
          await seite.fill("#notaus-grund", "Zahlen stimmen nicht");
          await seite.dblclick("#notaus-btn");
          await seite.waitForSelector("#notaus-ja", {timeout: 10000});
          await seite.waitForTimeout(500);
          ergebnis.gefragt = await seite.locator("#notaus-titel").innerText();
          await seite.click("#notaus-nein");
          ergebnis.abgebrochen = [await seite.locator("#notaus-titel").innerText(), await seite.locator("#notaus-karte").isVisible()];
          await seite.click("#notaus-oeffnen");
          await seite.click("#notaus-btn");
          await seite.click("#notaus-ja");
          await seite.waitForSelector("#notaus-titel:text-is('Not-Aus gilt')", {timeout: 10000});
          ergebnis.gesperrt = await seite.locator(".btn-approve").first().isDisabled();
          ergebnis.knopfBeiNotAus = await seite.locator("#notaus-oeffnen").isVisible();
          ergebnis.notausText = await seite.locator("#notaus-text").innerText();
          await seite.fill("#notaus-grund", "Zahlen sind geklärt");
          await seite.click("#notaus-btn");
          await seite.waitForSelector("#notaus-titel:text-is('Not-Aus')", {state: "attached", timeout: 10000});
          ergebnis.frei = !(await seite.locator(".btn-approve").first().isDisabled());
        """)
        check("Unklarer Ausgang: beide Vorgänge stehen in /live", r.get("karten") == 2, str(r))
        check("Klick auf „Im Ziel nachlesen“ klärt den ersten Vorgang", "die Änderung ist im Ziel" in r.get("abgleich", ""), str(r))
        check("Klären ohne Begründung geht nicht, der getippte Text übersteht das Nachladen",
              r.get("ohneGrund") == 1 and r.get("textBleibt") == "im Konto nachgesehen", str(r))
        check("Klären mit Begründung landet im Protokoll", "execute.resolved_manual" in [e["event"] for e in gate.lese_audit_log()])
        check("Am Handy steht „Ungeklärt“ im ersten Bild und vor den offenen Vorschlägen",
              len(r.get("hoehen") or []) == 2 and r["hoehen"][0] < 420 and r["hoehen"][0] < r["hoehen"][1], str(r))
        check("Ist alles geklärt, verschwindet „Ungeklärt“ ganz", r.get("leer") is False, str(r))
        check("Not-Aus ist oben ein Knopf, die Karte geht erst beim Tippen auf. Gilt er, steht nur die Karte da", r.get("zu") == [False, True] and r.get("knopfBeiNotAus") is False, str(r))
        check("Not-Aus fragt erst nach: Ein Doppelklick löst ihn nicht aus, Abbrechen auch nicht",
              r.get("gefragt") == "Not-Aus" and r.get("abgebrochen") == ["Not-Aus", False], str(r))
        check("Not-Aus mit Klick: Freigeben gesperrt, der Grund steht da, nach dem Aufheben geht es weiter",
              r.get("gesperrt") is True and "Zahlen stimmen nicht" in r.get("notausText", "") and r.get("frei") is True, str(r))
    finally:
        server.shutdown()
        server.server_close()


def pruefe_zweiter_tab() -> None:
    """26.12.: Der erste Tab hat ausgeführt, der zweite zeigt die Karte noch. Sein Klick darf nicht „Nicht ausgeführt“ heißen."""
    tmp = Path(tempfile.mkdtemp(prefix="browser-tab-"))
    gate = FreigabeGate(db_pfad=tmp / "gate.sqlite", audit_pfad=tmp / "audit.jsonl")
    server = erstelle_server(gate, port=freier_port())
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for name, tool, args in (("tab-1", "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 140}),
                                 ("tab-2", "cms.publish_page", {"slug": "winter", "titel": "Winter", "inhalt": "Text"})):
            post(port, "/v1/proposals", {"mandant_id": "alpenblick-hotel", "tool_name": tool, "vorschlag_id": name, "idempotency_key": name, "args": args}, DEMO_AGENT_TOKEN)
        r = browser_lauf(port, """
          ergebnis.banner = [];
          for (const tool of ["google_ads.set_budget", "cms.publish_page"]) {
            await seite.goto(basis + "/live");
            if (await seite.locator("#token-input").isVisible()) { await seite.fill("#token-input", reviewer); await seite.press("#token-input", "Enter"); }
            const karte = seite.locator("[data-proposal-id]", {hasText: tool});
            await karte.waitFor({timeout: 10000});
            await karte.locator("textarea").fill("Im zweiten Tab geprüft");
            await karte.evaluate(async (k, token) => {
              await fetch("/v1/live/decide", {method: "POST", headers: {"Content-Type": "application/json", "X-Api-Token": token},
                body: JSON.stringify({proposal_id: k.dataset.proposalId, decision: "approve", notiz: "Im ersten Tab geprüft", display_hash: k.dataset.displayHash})});
              k.querySelector("[data-act=approve]").click();
            }, reviewer);
            await seite.waitForSelector("#banner:has-text('schon entschieden')", {timeout: 10000});
            ergebnis.banner.push(await seite.locator("#banner").innerText());
          }
        """)
        b = r.get("banner") or ["", ""]
        check("Zweiter Tab nach der Ausführung: heißt „Ausgeführt“ oder „Nur protokolliert“, nie „Nicht ausgeführt“",
              len(b) == 2 and b[0].startswith("Ausgeführt: ") and b[1].startswith("Nur protokolliert: "), str(r))
    finally:
        server.shutdown()
        server.server_close()


def pruefe_erst_klaeren() -> None:
    """26.12.: Ein Vorgang an der Kampagne ist unklar. Die Karte zum zweiten sagt, was zu tun ist, führt hin, und danach geht das Freigeben."""
    import time

    tmp = Path(tempfile.mkdtemp(prefix="browser-klaeren-"))
    gate = FreigabeGate(db_pfad=tmp / "gate.sqlite", audit_pfad=tmp / "audit.jsonl")
    server = erstelle_server(gate, port=freier_port())
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    echt = gate.ziel_schreiben

    def antwort_weg(**_: object) -> dict:
        raise TimeoutError("Antwort verloren")

    try:
        pids = []
        for name, kampagne, budget in (("erster", "skiurlaub-tirol", 100), ("zweiter", "skiurlaub-tirol", 110), ("andere", "winter-spa-tirol", 70)):
            pids.append(post(port, "/v1/proposals", {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "vorschlag_id": name, "idempotency_key": name,
                                                     "args": {"campaign_id": kampagne, "daily_budget_eur": budget}}, DEMO_AGENT_TOKEN)[1]["proposal_id"])
        gate.ziel_schreiben = antwort_weg  # type: ignore[method-assign]
        post(port, "/v1/live/decide", {"proposal_id": pids[0], "decision": "approve", "notiz": "Budget geprüft", "display_hash": gate.anzeige_hash(pids[0])}, DEMO_REVIEWER_TOKEN)
        gate.ziel_schreiben = echt  # type: ignore[method-assign]
        with gate._connect() as conn:  # der Abbruch ist drei Minuten her, der Abgleich darf schließen
            conn.execute("UPDATE dispatches SET unklar_seit = ? WHERE proposal_id = ?", (int(time.time()) - 180, pids[0]))
        r = browser_lauf(port, f"const zweiter = '{pids[1]}', andere = '{pids[2]}', erster = '{pids[0]}';" + """
          await seite.setViewportSize({width: 390, height: 844});
          await seite.goto(basis + "/live");
          await seite.fill("#token-input", reviewer);
          await seite.press("#token-input", "Enter");
          const karte = seite.locator(`[data-proposal-id="${zweiter}"]`), hin = karte.locator("[data-hin]");
          await hin.waitFor({timeout: 10000});
          ergebnis.text = await karte.locator("[data-klaeren]").innerText();
          ergebnis.aus = [await karte.locator(".btn-approve").isDisabled(), await karte.locator(".btn-reject").isDisabled()];
          ergebnis.andere = [await seite.locator(`[data-proposal-id="${andere}"] .btn-approve`).isDisabled(), await seite.locator(`[data-proposal-id="${andere}"] [data-klaeren]`).isVisible()];
          ergebnis.breite = await seite.evaluate(() => document.documentElement.scrollWidth);
          await hin.scrollIntoViewIfNeeded();
          await hin.click();
          await seite.waitForTimeout(400);
          ergebnis.fokus = await seite.evaluate((id) => {
            const el = document.activeElement, k = el.closest("[data-unklar-id]"), r = el.getBoundingClientRect();
            return [k?.dataset.unklarId === id, el.textContent, r.top >= 0 && r.bottom <= innerHeight];
          }, erster);
          await seite.keyboard.press("Enter");
          await karte.locator("[data-klaeren]").waitFor({state: "hidden", timeout: 10000});
          await seite.waitForTimeout(1300);
          await karte.locator("textarea").fill("Budget geprüft");
          await karte.locator(".btn-approve").click();
          await seite.waitForSelector("#banner:has-text('neues Budget 110 EUR')", {timeout: 10000});
          ergebnis.fertig = true;
        """)
        check("Ungeklärter Vorgang an derselben Kampagne: Die Karte sagt „Klär ihn zuerst“, Freigeben ist aus, Ablehnen geht, andere Kampagnen bleiben frei",
              "Klär ihn zuerst" in r.get("text", "") and "muss der Agent neu vorschlagen" in r["text"] and r.get("aus") == [True, False] and r.get("andere") == [False, False] and r.get("breite") == 390, str(r))
        check("Der Knopf auf der Karte führt zum ungeklärten Vorgang. Nach dem Nachlesen geht das Freigeben",
              r.get("fokus") == [True, "Im Ziel nachlesen", True] and r.get("fertig") is True, str(r))
        # Der andere Aufruf läuft nur gerade: Da gibt es nichts zu klären, die Karte sagt warten
        vierter = post(port, "/v1/proposals", {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "vorschlag_id": "vierter", "idempotency_key": "vierter",
                                               "args": {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 65}}, DEMO_AGENT_TOKEN)[1]["proposal_id"]
        weiter = threading.Event()

        def langsam(**k: object) -> dict:
            weiter.wait(60)
            return echt(**k)
        gate.ziel_schreiben = langsam  # type: ignore[method-assign]
        body = {"proposal_id": pids[2], "decision": "approve", "notiz": "Budget geprüft", "display_hash": gate.anzeige_hash(pids[2])}
        faden = threading.Thread(target=lambda: post(port, "/v1/live/decide", body, DEMO_REVIEWER_TOKEN))
        faden.start()
        r = browser_lauf(port, f"const vierter = '{vierter}';" + """
          await seite.goto(basis + "/live");
          await seite.fill("#token-input", reviewer);
          await seite.press("#token-input", "Enter");
          const karte = seite.locator(`[data-proposal-id="${vierter}"]`);
          await karte.locator("[data-klaeren]").waitFor({timeout: 10000});
          ergebnis.text = await karte.locator("[data-klaeren]").innerText();
          ergebnis.pille = await karte.locator(".pill").first().innerText();
          ergebnis.aus = [await karte.locator(".btn-approve").isDisabled(), await karte.locator("[data-hin]").count()];
        """)
        weiter.set()
        faden.join(30)
        check("Läuft der andere Aufruf nur gerade, sagt die Karte „Bitte warten“ statt „Klär ihn“",
              "Bitte warten" in r.get("text", "") and "Klär" not in r["text"] and r.get("pille") == "Anderer Aufruf läuft noch" and r.get("aus") == [True, 0], str(r))
    finally:
        server.shutdown()
        server.server_close()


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
    print("Meldung nach dem Klick")
    pruefe_meldung()
    print("Knöpfe in /live: Abgleichen, Klären, Not-Aus")
    pruefe_knoepfe()
    print("Zweiter Tab in /live")
    pruefe_zweiter_tab()
    print("Erst klären, dann freigeben")
    pruefe_erst_klaeren()
    print("Früheres Nein auf der Karte")
    pruefe_ehrliche_karte()
    print("Alltag in /live")
    pruefe_alltag()
    print("Verrutschte Karte in /live")
    pruefe_verrutschen("obere")
    pruefe_verrutschen("untere")
    pruefe_haengend("retry")
    pruefe_haengend("discard")
    print("Knopf wechselt beim Nachladen seine Bedeutung")
    pruefe_umgeschaltet()
    print("Probelauf in /live")
    pruefe_probelauf()
    print("Stichprobe in /live")
    pruefe_stichprobe()
    print("Rückblick in /live")
    pruefe_rueckblick()
    print("Laden: index.html bei hängenden und fehlenden Daten")
    pruefe_laden()
    zu_frueh = sorted({f"{weg}: {text[:60]}" for weg, text in meldungen if weg})
    check("In allen Abläufen oben kam jede Meldung erst, als die Liste neu geladen war", not zu_frueh and len(meldungen) > 25,
          f"{len(meldungen)} Meldungen, zu früh: {zu_frueh}")
    bestanden = sum(1 for _, ok, _ in ergebnisse if ok)
    print(f"\nErgebnis (Browser): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) else 1


if __name__ == "__main__":
    sys.exit(main())
