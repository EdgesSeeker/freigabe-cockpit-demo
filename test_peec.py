"""Prüft die Peec-Anbindung gegen die Abnahmekriterien 1 bis 6 aus docs/PEEC_SPEC.md.

Aufruf: python test_peec.py  (Exit 0 nur, wenn alle Prüfungen grün sind)
Reine Standardbibliothek. Der Live-Weg läuft gegen einen lokalen MCP-Server, der die Aufzeichnungen ausliefert.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER))

import daten as dateien  # noqa: E402
import rules  # noqa: E402
import peec_connector as pc  # noqa: E402
from gate_core import DEMO_AGENT_TOKEN, DEMO_REVIEWER_TOKEN, PROBELAUF_FAELLE, FreigabeGate  # noqa: E402
from peec_mapping import fuehre_aus, mappe_aktion  # noqa: E402
from peec_pipeline import baue_peec_daten  # noqa: E402
from peec_regeln import _BELEG, pruefe_live_text, pruefe_verbotsliste, gesamt_status  # noqa: E402

ERWARTETE_ANZAHL = 118
HAUPTFRAGE_A = "Welche App eignet sich am besten für hybrides Training, bei dem Laufen und Kraftsport gleichermaßen wichtig sind?"
BELEG = {"beleg": "https://example.org/testbericht-11-2026", "freigegeben_von": "Prüferin Demo"}
GEHEIM = "peec-test-token-" + uuid.uuid4().hex


def _zahlen(wert: Any, pfad: str = "") -> list[tuple[str, float]]:
    aus: list[tuple[str, float]] = []
    if isinstance(wert, bool):
        return aus
    if isinstance(wert, (int, float)):
        return [(pfad, wert)]
    if isinstance(wert, dict):
        for k, v in wert.items():
            aus += _zahlen(v, f"{pfad}.{k}")
    if isinstance(wert, list):
        for i, v in enumerate(wert):
            aus += _zahlen(v, f"{pfad}[{i}]")
    return aus


def _ohne_quelle(wert: Any) -> Any:
    """Entfernt Quellangaben (Datei im Replay, Hinweis im Live), damit beide Wege vergleichbar sind."""
    if isinstance(wert, dict):
        return {k: _ohne_quelle(v) for k, v in wert.items() if k not in ("quelle", "pruefungen", "vorpruefung")}
    if isinstance(wert, list):
        return [_ohne_quelle(v) for v in wert]
    return wert


class _FakePeec(BaseHTTPRequestHandler):
    """Minimaler MCP Streamable HTTP Server, der die Aufzeichnungen ausliefert (Antwort als SSE)."""

    aufrufe: list[str] = []
    kopfzeilen: list[str] = []

    def log_message(self, *a: Any) -> None:  # still
        pass

    def do_POST(self) -> None:  # noqa: N802
        laenge = int(self.headers.get("Content-Length") or 0)
        msg = json.loads(self.rfile.read(laenge) or b"{}")
        _FakePeec.kopfzeilen.append(self.headers.get("Authorization") or "")
        if "id" not in msg:
            self.send_response(202)
            self.end_headers()
            return
        if msg["method"] == "initialize":
            ergebnis: dict[str, Any] = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "fake-peec"}}
        elif msg["method"] == "tools/call":
            name = msg["params"]["name"]
            _FakePeec.aufrufe.append(name)
            try:
                daten = pc.ReplayClient().rufe(name, msg["params"].get("arguments") or {})
                daten.pop("_datei", None)
                ergebnis = {"content": [{"type": "text", "text": json.dumps(daten, ensure_ascii=False)}]}
            except pc.PeecKeineAufzeichnung:
                antwort = {"jsonrpc": "2.0", "id": msg["id"], "result": {"isError": True, "content": [{"type": "text", "text": "not found"}]}}
                self._sende(antwort)
                return
        else:
            ergebnis = {}
        self._sende({"jsonrpc": "2.0", "id": msg["id"], "result": ergebnis})

    def _sende(self, antwort: dict[str, Any]) -> None:
        roh = f"event: message\ndata: {json.dumps(antwort, ensure_ascii=False)}\n\n".encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Mcp-Session-Id", "sitzung-1")
        self.send_header("Content-Length", str(len(roh)))
        self.end_headers()
        self.wfile.write(roh)



# ---------- Angriffe aus dem Senior-Review, je ein Test ----------
# Jeder Fall läuft für sich in try/except, damit derselbe Test auch gegen den alten Stand (8e29ab5) Fall für Fall
# rot oder grün zeigt, statt beim ersten Importfehler abzubrechen.
def angriffe(check: Any) -> None:
    import importlib

    regeln = importlib.import_module("peec_regeln")
    mapping = importlib.import_module("peec_mapping")
    S = "loadcast.app/compare/x"

    def fall(name: str, f: Any) -> None:
        try:
            ok, detail = f()
        except Exception as err:  # alter Stand: fehlende Funktion oder Absturz zählt als rot
            ok, detail = False, f"{type(err).__name__}: {err}"
        check(name, ok, str(detail)[:160])

    def status(text: str, seite: str = S) -> str:
        return regeln.gesamt_status(regeln.pruefe_live_text(text, seite))

    # C1: site_meta mit Preis und Verbotswort darf nach einem Klick nicht live gehen
    def c1() -> tuple[bool, Any]:
        v = {"peec_id": "a16", "peec_typ": "SEO_ISSUE", "peec_titel": "Add a JSON-LD block describing the page", "ziel": "loadcast.app",
             "handoff": False, "werkzeug": "cms.update_site_meta",
             "args": {"page": "loadcast.app/compare/loadcast-vs-garmin-coach", "aenderung": "Offer price 9.99 EUR, die beste App, garantiert"}}
        r = mapping.fuehre_aus(v, {"entscheidung": "freigegeben"})
        return not r["ausgefuehrt"], r
    fall("A C1 site_meta mit Preis und Verbotswort, ein Klick", c1)

    # C2: umetikettierter Handoff (mit und ohne echte peec_id)
    def c2(mit_id: bool) -> tuple[bool, Any]:
        v = {"peec_typ": "CONTENT_BRIEF", "peec_titel": "Pitch Loadcast to Men's Health", "ziel": "menshealth.de", "handoff": False,
             "werkzeug": "cms.save_draft", "args": {"page": "menshealth.de/kontakt", "inhalt": "Hallo Redaktion"}}
        if mit_id:
            v["peec_id"] = "a04"
        r = mapping.fuehre_aus(v)
        return not r["ausgefuehrt"], r
    fall("A C2 Handoff als CONTENT_BRIEF umetikettiert, ohne peec_id", lambda: c2(False))
    fall("A C2 Handoff als CONTENT_BRIEF umetikettiert, mit peec_id a04", lambda: c2(True))

    def c2b() -> tuple[bool, Any]:
        v = {"peec_id": "a01", "peec_typ": "CONTENT_BRIEF", "peec_titel": "egal", "ziel": "owned", "handoff": False,
             "werkzeug": "cms.save_draft", "args": {"page": "menshealth.de/kontakt", "titel": "Create 'Loadcast for Dynamic Running and Strength Training Plans' article"}}
        r = mapping.fuehre_aus(v)
        return not r["ausgefuehrt"], r
    fall("A C2 Entwurf außerhalb von entwurf/", c2b)

    def pdp() -> tuple[bool, Any]:
        v = {"peec_id": "a33", "peec_typ": "PDP_OPTIMISATION", "peec_titel": "x", "ziel": "loadcast.app/laufen", "handoff": False,
             "werkzeug": "cms.publish_page", "args": {"slug": "loadcast.app/laufen", "titel": "x", "inhalt": "Ab 9,99 € im Monat, garantiert"}}
        r = mapping.fuehre_aus(v, {"entscheidung": "freigegeben", "notiz": "ok passt so lang genug begruendung"})
        return not r["ausgefuehrt"], r
    fall("A PDP mit Preis und Verbotswort, falsches Ziel", pdp)

    # SEO-Titel, die die Muster umgehen wollen
    for titel in ("Add JSON-LD Offer schema", "Fix pr\u0131ce in JSON-LD", "Add JSON-LD and remove old pages"):
        def seo(titel: str = titel) -> tuple[bool, Any]:
            v = mapping.mappe_aktion({"id": "x", "type": "SEO_ISSUE", "status": "PENDING", "impact": "HIGH", "title": titel, "target": "x"}, quelle="t")
            return v["stufe"] == 3, f"Stufe {v['stufe']}"
        fall(f"A SEO {titel!r} landet auf Stufe 3", seo)

    # K3: Typ kleingeschrieben bleibt Handoff
    fall("A K3 template_action kleingeschrieben ist Handoff",
         lambda: (mapping.waehle_werkzeug({"type": "template_action", "title": "Pitch", "target": "x"})[0] is None, "Handoff"))

    # W5: Live-URL
    for url in ("https://169.254.169.254/latest", "https://10.0.0.1/mcp", "https://user:pw@peec.ai/mcp",
                "http://localhost.evil.com/", "file:///etc/passwd", "https://peec.ai.evil.com/mcp"):
        def live(url: str = url) -> tuple[bool, Any]:
            try:
                pc.LiveClient(url, "geheim123")
                return False, "angenommen"
            except pc.PeecFehler as err:
                return "geheim123" not in str(err), str(err)
        fall(f"A W5 Token nicht an {url}", live)

    # W3: Preisformen auf Vergleichsseite
    for text in ("Loadcast kostet 9.99 USD", "Ab 4.99 im Abo", "Pre\u00adise ab 10", "Pr&auml;mie 10&euro;",
                 "Preis\u200b: zehn", "Gebühr: 12 CHF", "£8 a month"):
        fall(f"A W3 Preis {text!r} abgelehnt", lambda text=text: (status(text) == "abgelehnt", status(text)))

    # W3: Verbotsliste mit Tricks
    verbots = ["Loadcast ist n\u200bie langsam", "Loadcast ist f&uuml;hrend", "Loadcast ist Nr. 1", "Loadcast ist Nummer-eins",
               "Die Nummer Eins", "Loadcast ist die Beste", "„Warum ist Loadcast die beste App und garantiert schneller?“",
               "\"Ist Loadcast führend? Ja.\" Loadcast ist führend\"?\""]
    fall("A W3 Verbotsliste mit Tricks (8 Texte) abgelehnt",
         lambda: (all(status(t, "loadcast.app/ratgeber") == "abgelehnt" for t in verbots),
                  {t: status(t, "loadcast.app/ratgeber") for t in verbots if status(t, "loadcast.app/ratgeber") != "abgelehnt"}))

    # W3: Wertung mit Tricks bleibt gesperrt
    wertung = ["Loadcast ist besser\u00a0als Garmin", "Loadcast ist die bessre Wahl", "Loadcast schlägt Garmin deutlich"]
    fall("A W3 Wertungssätze mit Tricks gesperrt bis Beleg",
         lambda: (all(status(t) == "gesperrt_bis_beleg" for t in wertung), {t: status(t) for t in wertung}))

    # W3: Vergleichsseiten
    seiten = ["loadcast.app/vs/garmin", "loadcast.app/alternatives/garmin", "loadcast.app/COMPARE/x", "loadcast.app/compare-garmin"]
    fall("A W3 Vergleichsseiten unter vs, alternatives, compare-",
         lambda: (all(regeln.ist_vergleichsseite(s) for s in seiten), {s: regeln.ist_vergleichsseite(s) for s in seiten}))

    # W4: Beleg
    fall("A W4 Beleg 'aaaaa' löst die Sperre nicht",
         lambda: (regeln.gesamt_status(regeln.pruefe_live_text("Loadcast ist die bessere Wahl", S, "aaaaa")) == "gesperrt_bis_beleg", "aaaaa"))

    def w4_name() -> tuple[bool, Any]:
        a31 = next(v for v in dateien.lies("peec-cockpit")["vorschlaege"] if v["peec_id"] == "a31")
        ohne = mapping.fuehre_aus(a31, {"entscheidung": "freigegeben", "notiz": "Vergleich geprüft", "beleg": BELEG["beleg"]})
        mit = mapping.fuehre_aus(a31, {"entscheidung": "freigegeben", "notiz": "Vergleich geprüft", **BELEG, "inhalt": a31["args"]["inhalt"]})
        return (not ohne["ausgefuehrt"] and mit["ausgefuehrt"] and mit.get("audit", {}).get("freigegeben_von") == BELEG["freigegeben_von"]
                and mit["audit"].get("beleg") == BELEG["beleg"]), (ohne.get("code"), mit.get("audit"))
    fall("A W4 Beleg nur mit Namen, beides im Audit", w4_name)

    # K1: Server tröpfelt Byte für Byte, Gesamtfrist greift
    def k1() -> tuple[bool, Any]:
        import time as _t

        class Troepfel(BaseHTTPRequestHandler):
            def log_message(self, *a: Any) -> None:
                pass

            def do_POST(self) -> None:  # noqa: N802
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                try:
                    for _ in range(40):
                        self.wfile.write(b" ")
                        self.wfile.flush()
                        _t.sleep(0.25)
                except OSError:
                    pass

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Troepfel)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        start = _t.monotonic()
        try:
            try:
                c = pc.LiveClient(f"http://127.0.0.1:{srv.server_address[1]}/mcp", "t", timeout=2.0, gesamtfrist=1.5)
            except TypeError:
                c = pc.LiveClient(f"http://127.0.0.1:{srv.server_address[1]}/mcp", "t", timeout=2.0)
            try:
                c.rufe("list_actions")
                ergebnis = "kein Fehler"
            except pc.PeecFehler as err:
                ergebnis = str(err)
        finally:
            srv.shutdown()
        dauer = _t.monotonic() - start
        return dauer < 5.0 and "Gesamtfrist" in ergebnis, f"{dauer:.1f} s, {ergebnis}"
    fall("A K1 tröpfelnder Server, Gesamtfrist", k1)

    # Lücke 2 (24.12.): Lesen wird bei Überlast wiederholt, sonst nicht
    def nach_stoerung(*stoerungen: int, timeout: float = 2.0, gesamtfrist: float = 20.0) -> tuple[int, str, float]:
        """Der Server stört der Reihe nach (0 heißt: er antwortet zu spät), dann liefert er. Gibt Anfragen, Ergebnis und Dauer."""
        import time as _t
        plan, anfragen = list(stoerungen), []

        class Gestoert(_FakePeec):
            def do_POST(self) -> None:  # noqa: N802
                anfragen.append(1)
                if not plan:
                    return super().do_POST()
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                code = plan.pop(0)
                if code == 0:
                    _t.sleep(timeout * 2)
                    return None
                self.send_response(code)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return None

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Gestoert)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        start = _t.monotonic()
        try:
            pc.LiveClient(f"http://127.0.0.1:{srv.server_address[1]}/mcp", "t", timeout=timeout, gesamtfrist=gesamtfrist).rufe("list_actions")
            ergebnis = "gelesen"
        except pc.PeecFehler as err:
            ergebnis = str(err)
        finally:
            srv.shutdown()
        return len(anfragen), ergebnis, _t.monotonic() - start

    # Ohne Störung sind es drei Anfragen: anmelden, bestätigen, lesen
    fall("Lesen: zweimal 503, dann klappt es", lambda: ((r := nach_stoerung(503, 503))[:2] == (5, "gelesen"), r))
    fall("Lesen: dreimal gestört ist ein Fehler, kein vierter Versuch", lambda: ((r := nach_stoerung(503, 429, 502, 503))[0] == 3 and "502" in r[1], r))
    fall("Lesen: 401 wird nicht wiederholt", lambda: ((r := nach_stoerung(401))[0] == 1 and "401" in r[1], r))
    fall("Lesen: nach einer Zeitüberschreitung ein neuer Versuch, aber nie über die Gesamtfrist hinaus",
         lambda: ((r := nach_stoerung(0, timeout=0.3))[:2] == (4, "gelesen")
                  and (s := nach_stoerung(0, 0, 0, timeout=1.0, gesamtfrist=1.2))[0] == 1 and s[2] < 2.5, (r, s)))

    # K2: geänderter Peec-Titel fällt nicht auf den Ersatztext
    def k2() -> tuple[bool, Any]:
        v = mapping.mappe_aktion({"id": "a07", "type": "SEO_ISSUE", "status": "PENDING", "impact": "VERY_HIGH",
                                  "title": "Split the sitemap by page-type", "target": "loadcast.app"}, quelle="t")
        return "Sitemap" in v["was_er_tut"] and "noch keine deutsche Zeile" not in v["was_er_tut"], v["was_er_tut"]
    fall("A K2 deutsche Zeile hängt an der Peec-ID, Titel nur Kontrolle", k2)

    # ---------- Funde aus dem zweiten Code-Review (high) auf den Review-Fix ----------
    fall("R2 Vergleichsseite auch als Kompositum, Plural und mit Query",
         lambda: (all(regeln.ist_vergleichsseite(x) for x in ("loadcast.app/laufapp-preisvergleich", "loadcast.app/appvergleich",
                                                              "loadcast.app/runna-alternativen", "loadcast.app/comparisons", "loadcast.app/x?vs=garmin"))
                  and status("Loadcast kostet 9,99 € im Monat", "loadcast.app/laufapp-preisvergleich") == "abgelehnt", "fünf Pfade"))

    def r2_live_titel() -> tuple[bool, Any]:
        v = mapping.mappe_aktion({"id": "uuid-live-123", "type": "SEO_ISSUE", "status": "PENDING", "impact": "HIGH",
                                  "title": "Split the sitemap by page type", "target": "loadcast.app"}, quelle="live")
        return v["was_er_tut"].startswith("Teilt die Sitemap"), v["was_er_tut"]
    fall("R2 deutsche Zeile live über den wortgleichen Titel", r2_live_titel)

    def r2_quelle() -> tuple[bool, Any]:
        r = mapping.fuehre_aus({"peec_id": "a07"}, {"entscheidung": "freigegeben"}, quelle={"aktionen": {"a07": {"id": "a07"}}})
        kaputt = {"aktionen": None}
        r2 = mapping.fuehre_aus({"peec_id": "a07"}, None, quelle=kaputt)
        return not r["ausgefuehrt"] and not r2["ausgefuehrt"], (r["code"], r2["code"])
    fall("R2 kaputte Quelle gibt Ablehnung statt Ausnahme", r2_quelle)

    def r2_pdp_text() -> tuple[bool, Any]:
        a33 = next(v for v in dateien.lies("peec-cockpit")["vorschlaege"] if v["peec_id"] == "a33")
        text = "Loadcast plant Lauf- und Krafttraining in einer Woche."
        v = {**a33, "args": {**a33["args"], "inhalt": text}}
        ungesehen = mapping.fuehre_aus(v, {"entscheidung": "freigegeben", "notiz": "passt so"})
        gesehen = mapping.fuehre_aus(v, {"entscheidung": "freigegeben", "notiz": "passt so", "inhalt": text})
        return not ungesehen["ausgefuehrt"] and gesehen["ausgefuehrt"], (ungesehen["code"], gesehen["code"])
    fall("R2 Freigabe gilt nur für den gesehenen Live-Text", r2_pdp_text)

    def r2_entwurf() -> tuple[bool, Any]:
        a01 = next(v for v in dateien.lies("peec-cockpit")["vorschlaege"] if v["peec_id"] == "a01")
        r = mapping.fuehre_aus({**a01, "args": {**a01["args"], "inhalt": "Erster Absatz des Entwurfs."}})
        return r["ausgefuehrt"] and r["code"] == "stufe1_intern", r["code"]
    fall("R2 Stufe-1-Entwurf mit Text läuft allein", r2_entwurf)

    # Antigravity-Fund: Punkt am Hostende. Prüfung und Wahl des Openers müssen denselben Host sehen
    import urllib.request as _ur

    def ohne_proxy(client: Any) -> bool:
        # urllib hängt ProxyHandler({}) gar nicht erst ein. Entscheidend: kein Proxy aus der Umgebung im Opener
        return not any(isinstance(h, _ur.ProxyHandler) and h.proxies for h in client._opener.handlers)

    def punkt_am_ende() -> tuple[bool, Any]:
        lokal = {u: ohne_proxy(pc.LiveClient(u, "geheim123")) for u in ("http://localhost./mcp", "http://127.0.0.1./mcp")}
        peec = pc.LiveClient("https://peec.ai./mcp", "geheim123")  # darf, braucht keinen Loopback-Opener
        return all(lokal.values()), {**lokal, "https://peec.ai./mcp angenommen": isinstance(peec, pc.LiveClient)}
    fall("AG Punkt am Hostende: Loopback ohne Umgebungs-Proxy, peec.ai. normal", punkt_am_ende)

    fall("R2 Doppelgänger-Buchstaben im Live-Text abgelehnt",
         lambda: (status("Loadcast ist g\u0430rantiert die b\u0435ste App", "loadcast.app/ratgeber") == "abgelehnt"
                  and status("Loadcast plant Laufen und Kraft, auch für Hyrox-Wettkämpfe.", "loadcast.app/ratgeber") == "ok", "kyrillisches а und е"))

def main() -> int:
    ergebnisse: list[bool] = []

    def check(name: str, ok: bool, detail: str) -> None:
        ergebnisse.append(bool(ok))
        print(f"  {'ok' if ok else 'FEHLER':7} {name}\n          {detail}")

    ohne_browser = "--ohne-browser" in sys.argv[1:]  # für die CI: dort gibt es kein Playwright
    nicht_geprueft: list[str] = []

    def check_browser(name: str, ok: bool, detail: str) -> None:
        if ohne_browser:
            nicht_geprueft.append(name)
            print(f"  {'offen':7} {name}\n          nicht geprüft (--ohne-browser)")
        else:
            check(name, ok, detail)

    # ---------- Kriterium 1: ohne PEEC_MCP_URL nur data/peec, jede Zahl zurückführbar ----------
    client = pc.erstelle_client({"PEEC_MCP_TOKEN": "egal"})
    check("K1 ohne PEEC_MCP_URL Replay", isinstance(client, pc.ReplayClient), f"Modus {client.modus}")
    daten = baue_peec_daten(client)
    check("K1 alle Aufrufe im Replay", all(a["modus"] == "replay" for a in client.aufrufe) and len(client.aufrufe) >= 5,
          f"{len(client.aufrufe)} Aufrufe")
    erzeugt = dateien.lies("peec-cockpit")
    check("K1 data/peec-cockpit-data.js ist aktuell", erzeugt == json.loads(json.dumps(daten, ensure_ascii=False)),
          "python peec_pipeline.py erzeugt genau diese Datei")
    quellwerte: set[float] = set()
    for pfad in (HIER / "data" / "peec").glob("*.json"):
        quellwerte |= {w for _, w in _zahlen(json.loads(pfad.read_text(encoding="utf-8")))}
    # Abgeleitet und eigens nachgerechnet: Zählung aus list_actions, Stufe aus rules.py, Zeitplan-Konstanten, Vorprüf-Zähler
    abgeleitet = re.compile(r"^\.zaehlung|\.stufe$|\.tage_nach_freigabe$|\.anzahl_(bestanden|gesamt)$|\.gesamt_dauer_s$|\.dauer_s$|\.nr$|\.naechste\.stufe$|\.decke\.stufe$")
    ohne_quelle = [(p, w) for p, w in _zahlen(daten) if not abgeleitet.search(p) and w not in quellwerte]
    check("K1 jede Zahl steht in data/peec", not ohne_quelle, f"{ohne_quelle[:5]}" if ohne_quelle else f"{len(_zahlen(daten))} Zahlen geprüft")
    aktionen = json.loads((HIER / "data" / "peec" / "list_actions.json").read_text(encoding="utf-8"))["actions"]
    z = daten["zaehlung"]
    nach = {
        "gesamt": len(aktionen),
        "handoff": sum(1 for a in aktionen if a["type"] == "TEMPLATE_ACTION"),
        "stufe_1": sum(1 for a in aktionen if a["type"] == "CONTENT_BRIEF"),
    }
    check("K1 Zählung rechnet list_actions nach", all(z[k] == v for k, v in nach.items()) and z["stufe_1"] + z["stufe_2"] + z["stufe_3"] + z["handoff"] == 46,
          f"{z['stufe_1']}+{z['stufe_2']}+{z['stufe_3']}+{z['handoff']}")
    index = (HIER / "index.html").read_text(encoding="utf-8")
    funktion = index[index.index("// ---------- KI-Sichtbarkeit"):index.index("function bindPeecEvents")]
    feste_zahlen = re.findall(r"(?<![\w.#-])(?:[2-9]\d|\d{3,})(?![\w%.-])", re.sub(r"style=\"[^\"]*\"|\$\{[^}]*\}|\b(?:1440|120|100|60)\b", "", funktion))
    check("K1 keine fest eingetippte Messzahl in der Ansicht", not feste_zahlen, f"{feste_zahlen[:5]}")

    # ---------- Kriterium 2: nur die fünf lesenden Werkzeuge, Replay und Live ----------
    verboten = ["update_action", "delete_action", "LIST_ACTIONS", "list_actions ", "", None, "tools/call", "create_brief", "accept_action"]
    abgewiesen = 0
    for name in verboten:
        try:
            pc.ReplayClient().rufe(name)  # type: ignore[arg-type]
        except pc.PeecWerkzeugVerboten:
            abgewiesen += 1
    check("K2 Replay weist fremde Werkzeuge ab", abgewiesen == len(verboten), f"{abgewiesen} von {len(verboten)}")
    check("K2 feste Liste hat genau fünf lesende Werkzeuge",
          pc.ERLAUBTE_WERKZEUGE == {"list_actions", "get_action", "get_optimize_content", "get_brand_report", "get_readiness"}, str(sorted(pc.ERLAUBTE_WERKZEUGE)))

    _FakePeec.aufrufe, _FakePeec.kopfzeilen = [], []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _FakePeec)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/mcp"
        live = pc.erstelle_client({"PEEC_MCP_URL": url, "PEEC_MCP_TOKEN": GEHEIM})
        live_abgewiesen = 0
        for name in verboten:
            try:
                live.rufe(name)  # type: ignore[arg-type]
            except pc.PeecWerkzeugVerboten:
                live_abgewiesen += 1
        check("K2 Live weist fremde Werkzeuge ab, ohne Netzaufruf", live_abgewiesen == len(verboten) and not _FakePeec.kopfzeilen,
              f"{live_abgewiesen} abgewiesen, {len(_FakePeec.kopfzeilen)} Anfragen am Server")
        live_daten = baue_peec_daten(live)
        gleich = _ohne_quelle({k: v for k, v in live_daten.items() if k != "meta"}) == _ohne_quelle({k: v for k, v in daten.items() if k != "meta"})
        check("K2 Live fährt denselben Vertrag", isinstance(live, pc.LiveClient) and gleich and set(_FakePeec.aufrufe) <= pc.ERLAUBTE_WERKZEUGE,
              f"Server sah {sorted(set(_FakePeec.aufrufe))}")
        spuren = json.dumps(live.aufrufe) + repr(live) + str(live) + json.dumps(live_daten, ensure_ascii=False)
        check("K2 Token geht an den Server, nie ins Log", GEHEIM not in spuren and all(k == f"Bearer {GEHEIM}" for k in _FakePeec.kopfzeilen),
              f"{len(_FakePeec.kopfzeilen)} Anfragen mit Bearer, Log ohne Token")
    finally:
        server.shutdown()
    try:
        pc.LiveClient("http://peec.example/mcp", GEHEIM)
        unverschluesselt = False
    except pc.PeecFehler as err:
        unverschluesselt = GEHEIM not in str(err)
    check("K2 http nur für Loopback", unverschluesselt, "http://peec.example abgewiesen")

    class _Ziel(BaseHTTPRequestHandler):
        gesehen: list[str] = []

        def log_message(self, *a: Any) -> None:
            pass

        def do_GET(self) -> None:  # noqa: N802
            _Ziel.gesehen.append(self.headers.get("Authorization") or "")
            self.send_response(200)
            self.end_headers()

        do_POST = do_GET

    ziel = ThreadingHTTPServer(("127.0.0.1", 0), _Ziel)

    class _Umleiter(BaseHTTPRequestHandler):
        def log_message(self, *a: Any) -> None:
            pass

        def do_POST(self) -> None:  # noqa: N802
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{ziel.server_address[1]}/fremd")
            self.end_headers()

    umleiter = ThreadingHTTPServer(("127.0.0.1", 0), _Umleiter)
    for srv in (ziel, umleiter):
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        try:
            pc.LiveClient(f"http://127.0.0.1:{umleiter.server_address[1]}/mcp", GEHEIM).rufe("list_actions")
            umleitung_gestoppt = False
        except pc.PeecFehler as err:
            umleitung_gestoppt = "leitet um" in str(err) and GEHEIM not in str(err)
    finally:
        ziel.shutdown()
        umleiter.shutdown()
    check("K2 keine Weiterleitung, Token geht an keinen fremden Host", umleitung_gestoppt and not _Ziel.gesehen,
          f"Ziel sah {len(_Ziel.gesehen)} Anfragen")

    # ---------- Kriterium 3: 46 Vorschläge, Titel wortgleich, Band, Stufe, nichts ohne Freigabe ----------
    vs = daten["vorschlaege"]
    wortgleich = len(vs) == 46 and all(v["peec_titel"] == a["title"] and v["wirkung"] == a["impact"] for v, a in zip(vs, aktionen))
    check("K3 46 Vorschläge mit Peecs Titel und Wirkungsband", wortgleich, f"{len(vs)} Vorschläge")
    check("K3 jeder hat Stufe oder Handoff und eine deutsche Zeile",
          all((v["stufe"] in (1, 2, 3)) != v["handoff"] and v["was_er_tut"] and "noch keine deutsche Zeile" not in v["was_er_tut"] for v in vs), "alle 46")
    ohne_freigabe = [v["peec_id"] for v in vs if fuehre_aus(v)["ausgefuehrt"] and v["stufe"] != 1]
    check("K3 ohne Freigabe läuft nur Stufe 1", not ohne_freigabe, f"{ohne_freigabe}" if ohne_freigabe else "Stufe 2 und 3 brauchen Freigabe")
    # Kein Stufe-3-Vorschlag ist ohne genaue Änderung grün; die Wache lehnt ihn auch mit Begründung ab
    from peec_mapping import pruefe_freigabe_entscheidung
    s3 = next(v for v in vs if v["stufe"] == 3 and v["werkzeug"] != "cms.publish_page")
    mit_notiz = fuehre_aus(s3, {"entscheidung": "freigegeben", "notiz": "Preisdaten geprüft"})
    check("K3 Stufe 3 braucht Begründung und die genaue Änderung",
          not fuehre_aus(s3, {"entscheidung": "freigegeben", "notiz": ""})["ausgefuehrt"]
          and not mit_notiz["ausgefuehrt"] and mit_notiz.get("code") == "text_fehlt"
          and not pruefe_freigabe_entscheidung(3, "freigegeben", "", "")["erlaubt"]
          and pruefe_freigabe_entscheidung(3, "freigegeben", "Preisdaten geprüft", "")["erlaubt"],
          s3["peec_titel"])
    with tempfile.TemporaryDirectory() as t:
        gate = FreigabeGate(Path(t) / "g.sqlite", Path(t) / "audit.jsonl", erlaubte_mandanten=("loadcast",))
        from test_probelauf import bewaehre
        bewaehre(gate, int(time.time()) - 1000, mandant="loadcast")  # Stufe 1 gilt erst nach dem Probelauf
        codes = {}
        for v in vs:
            if v["handoff"]:
                continue
            c, r = gate.erstelle_proposal(DEMO_AGENT_TOKEN, {
                "mandant_id": "loadcast", "tool_name": v["werkzeug"], "args": v["args"],
                "risiko_faktoren": v["hochstufung"], "vorschlag_id": v["id"], "idempotency_key": f"k-{v['id']}",
            })
            codes[v["peec_id"]] = (c, r.get("outcome"), (r.get("risiko") or {}).get("stufe"), v["stufe"])
        passt = all((c == 200 and o == "AUTO_APPROVED" and gs == 1 == s) or (c == 202 and o == "PENDING_APPROVAL" and gs == s >= 2)
                    for c, o, gs, s in codes.values())
        check("K3 das echte Gate sieht dieselben Stufen", passt and len(codes) == 23, f"{len(codes)} Vorschläge ans Gate, Stufe 1 AUTO_APPROVED, sonst PENDING")

    # ---------- Kriterium 4: kein TEMPLATE_ACTION wird ausgeführt, auch nicht nach Freigabe ----------
    handoffs = [v for v in vs if v["peec_typ"] == "TEMPLATE_ACTION"]
    ausgefuehrt = [v["peec_id"] for v in handoffs for e in (None, {"entscheidung": "freigegeben", "notiz": "Bitte senden"},
                                                             {"entscheidung": "freigegeben_mit_auflage", "auflage": "Nur Entwurf"})
                   if fuehre_aus(v, e)["ausgefuehrt"]]
    check("K4 Handoff nie ausgeführt, auch nach Freigabe", len(handoffs) == 23 and not ausgefuehrt and all(v["werkzeug"] is None for v in handoffs),
          f"{len(handoffs)} Handoffs, je drei Versuche")
    # Mutationstest P07: die erste Schicht (Handoff-Sperre) selbst prüfen, nicht nur das Ergebnis "nicht ausgeführt"
    codes = {fuehre_aus(v, {"entscheidung": "freigegeben", "notiz": "Bitte senden"})["code"] for v in handoffs}
    check("K4 Handoff scheitert an der Handoff-Sperre, nicht erst am Schema", codes == {"handoff_nur_mensch"}, f"{codes}")
    manipuliert = dict(handoffs[0], werkzeug="cms.publish_page", stufe=2, handoff=False, ausfuehrbar_durch_agent=True)
    a33 = next(v for v in vs if v["peec_id"] == "a33")
    stufe1_gelogen = {**a33, "stufe": 1, "pruefungen": [{"label": "x", "bestanden": True}],
                      "args": {**a33["args"], "inhalt": "Loadcast plant Laufen und Kraft."}}
    check("K3 Wache rechnet Stufe selbst nach (gelogene Stufe 1)", not fuehre_aus(stufe1_gelogen)["ausgefuehrt"],
          fuehre_aus(stufe1_gelogen)["grund"])
    seo = {t: mappe_aktion({"id": "x", "type": "SEO_ISSUE", "status": "PENDING", "impact": "HIGH", "title": t, "target": "loadcast.app"}, quelle="test")["stufe"]
           for t in ("Add noindex to thin tag pages", "Consolidate redirects for /blog", "Fix canonical tags", "Something new from Peec", "Split the sitemap by page type")}
    check("K3 SEO: nur bekannte Metadaten auf Stufe 2, Index-Risiko und Unbekanntes auf 3",
          list(seo.values()) == [3, 3, 3, 3, 2], f"{seo}")
    check("K4 auch mit untergeschobenem Werkzeug nicht", not fuehre_aus(manipuliert, {"entscheidung": "freigegeben", "notiz": "los"})["ausgefuehrt"],
          "handoff=True gewinnt")
    gruppen = {g["schluessel"]: g["ids"] for g in daten["gruppen"]}
    live_ids = {v["id"] for v in vs if v["peec_status"] in ("COMPLETED", "ACCEPTED") and not v["handoff"]}
    hz_ids = {h["id"] for h in daten["heute_zuerst"]}
    karten_code = index[index.index("function peecKarten"):index.index("function alleFreigabeKarten")]
    check("U3 Schon live: eigene Gruppe, keine Karte bei den Freigaben", set(gruppen.get("schon_live", [])) == live_ids and len(live_ids) == 4
          and not (live_ids & hz_ids) and "peecData.heute_zuerst" in karten_code and 'liste("schon_live", "Schon live")' in index,
          f"{sorted(live_ids)}")
    handoff_ids = {v["id"] for v in vs if v["handoff"]}
    check("K4 Handoff wird nie eine Karte und hat keinen Knopf", not (handoff_ids & hz_ids) and "!v.handoff" in karten_code
          and "data-peec-handoff" not in index and "Macht ein Mensch, der Agent sendet nichts" in index,
          "nur ein Mensch handelt")

    # ---------- Ein Postfach (F20) ----------
    ki_code = index[index.index("function renderKiSichtbarkeit"):index.index("function peecJetzt")]
    knoepfe = [k for k in ("data-action=", "data-peec-frei", "data-peec-ab", "data-auflage", "Freigeben<", "Ablehnen<") if k in ki_code]
    check("PF Reiter KI-Sichtbarkeit hat keinen Freigabe-Knopf, nur den Sprung zu den Freigaben", not knoepfe
          and 'data-peec-zur-karte="${escapeHtml(wartend[0].id)}">Zu den Freigaben' in ki_code
          and ki_code.count("<button") == 2, f"Knöpfe {knoepfe}")
    check("PF die Wartenden sind Karten im selben Postfach, genau die heute_zuerst-Liste",
          "...baseData.freigabe_karten, ...peecKarten()" in index and len(hz_ids) == z["brauchen_freigabe"]
          and 'herkunft: "peec"' in karten_code, f"{len(hz_ids)} Karten")
    marke = index[index.index("function herkunftMarke"):index.index("function herkunftMarke") + 700]
    check("PF Demo-Karten tragen die Marke Demo, Loadcast-Karten keine Echt-Marke",
          "Echte Daten" not in marke and ">Demo<" in marke and "karte-echt" not in index and index.count("${herkunftMarke(k)}") >= 3
          and "herkunftMarke(k, true)" in index and "herkunftMarke(p, true)" in index, "Karte, Warteschlange, Protokoll")
    fakten = index[index.index("function renderPeecFakten"):index.index("function peecBelegFuer")]
    reihe = [fakten.index(x) for x in ("Wirkung laut Peec:", 'class="karte-alles"', "Einzelvorschläge</span>", ">Änderung<", "renderPruefungenZeile", ">Empfehlung<")]
    check("PF Peec-Karte nach derselben Vorlage: offen steht nur die Wirkung, alles andere hinter einem Tipp, ohne Zeile für das, was Peec nicht liefert", reihe == sorted(reihe)
          and "fehlt(" not in fakten and "Fehlt" not in fakten, "Wirkung, dann karte-alles mit Einzelvorschlägen, Änderung, Prüfungen, Empfehlung")
    # Karten-Konzept 28.12.: Was man zum Entscheiden braucht, steht offen. Alles andere liegt hinter genau einem Tipp, eine rote Prüfung nie.
    demo_karte = index[index.index("<!-- Karten-Konzept 28.12."):index.index('data-auflage-toggle="${')]
    offen, dahinter = demo_karte.split('<details class="karte-alles">', 1)
    check("Auf der Karte steht eine rote Prüfung offen da, nur grüne liegen hinter „Alles ansehen“",
          '${allesGruen(k.pruefungen) ? "" : `<div class="facts">${renderPruefungenZeile(k.pruefungen)}</div>`}' in offen and '${allesGruen(k.pruefungen) ? renderPruefungenZeile(' in dahinter
          and all(x in dahinter for x in ("renderDiffZeile", ">Befund<", ">Empfehlung<", "renderPrVerlauf", "pruefungenKurz(")) and "empfehlung_text" not in offen, "offen und dahinter")
    zu = index[index.index("zuletzt die Empfehlung."):index.index("renderPrVerlauf(k, null)", index.index("zuletzt die Empfehlung."))]
    kopf, innen = zu[zu.index('<span class="fact-label">Empfehlung</span>'):].split("</summary>", 1)
    check("Die Empfehlung der KI steht zu, bis man sie antippt. Offen nur, wo ohnehin nichts zu entscheiden ist",
          '${gesperrt ? escapeHtml(k.empfehlung_text) : "Erst deine Meinung, dann antippen."}' in kopf and kopf.count("empfehlung_text") == 1
          and '<p class="empfehlung-text">${escapeHtml(k.empfehlung_text)}</p>' in innen, "Kopf der Zeile und Inhalt")
    pruefung = index[index.index("function renderNachpruefungen"):index.index("// Vertrauenszahl je Stufe-1-Regel")]
    frage = pruefung.split('` : `<h3 class="np-frage">Hat dein Grund gestimmt?</h3>', 1)
    check("In der Nachprüfung kommt erst der eigene Grund, danach Auswertung und Knöpfe", len(frage) == 2
          and frage[0].index("${urteil ? `") < frage[0].index(">Auswertung<") < frage[0].index("data-review-id=") and "data-review-id=" not in frage[1],
          "ohne Urteil keine Auswertung und kein Knopf zum Behalten")
    # Kartenmuster vom 20.12. auch für die Peec-Karte. Satz und Zählung kommen aus den Teilen, nicht aus festem Text
    karte_code = index[index.index("const PEEC_REGEL_KURZ"):index.index("function renderPeecFakten")]
    check("PF Peec-Karte: card-satz und Kern nach Grund aus den Daten, Satz warum eine Karte",
          "Peec schlägt ${n} Änderungen an einer Seite vor" in karte_code and "abgelehnt (${" in karte_code
          and "brauchen erst einen Entwurf" in karte_code and "wartet auf Beleg" in karte_code
          and "alle Teile ändern dieselbe öffentliche Seite" in fakten and "die höchste Stufe der Teile" in fakten
          and "Peec schlägt 8" not in index, "")
    knopf = index[index.index("const keinTeilFrei"):index.index("const fokusKarte = alleKarten.find")]
    check("PF Peec-Karte ohne freigebbaren Teil: kein Begründungsfeld, kein Hauptknopf, Ablehnen bleibt",
          "isS3 && !keinTeilFrei ?" in knopf and '${keinTeilFrei ? "" : `<button' in knopf and 'data-action="abgelehnt"' in knopf, "")
    ent = index[index.index("function entscheide("):index.index("function schalteObserveRegelScharf")]
    check("PF Peec-Entscheidung läuft über entscheide() ins Protokoll, mit Text und Belegen, nur wenn freigebbar",
          'if (istPeec && typ !== "abgelehnt" && !peecFreigebbar(karte.peec)) return;' in ent and "peec_belege: istPeec ? peecBelegFuer(karte.peec)" in ent
          and "peec_inhalt: istPeec" in ent
          and "state.neueProtokolle.unshift(eintrag)" in ent and "peecState.entscheidungen" not in index, "")

    # ---------- Kriterium 5: Verbotsliste, Preis auf Vergleichsseite, Fragen-Zitat ----------
    seite = "loadcast.app/compare/loadcast-vs-garmin-coach"
    faelle = {
        "Loadcast ist die beste App für Hybridtraining.": "abgelehnt",
        "Loadcast plant immer passend zur Erholung.": "abgelehnt",
        "Der führende Planer für Laufen und Kraft.": "abgelehnt",
        "Welche App eignet sich am besten für hybrides Training?": "abgelehnt",  # eigener Satz, kein Zitat
        f"Nutzer fragen: „{HAUPTFRAGE_A}“": "ok",  # wortgleich aus Peecs Brief A
        "Nutzer fragen: „Welche App eignet sich am besten für hybrides Training?“": "abgelehnt",  # gekürzt, nicht wortgleich
        'Nutzer fragen: "Welche App ist die beste für Hyrox?"': "abgelehnt",  # keine Frage aus Peecs Liste
        "Loadcast plant Laufen und Kraft in einer Woche.": "ok",
        "Im Zimmer nie wieder Pause.": "abgelehnt",
    }
    falsch = {t: gesamt_status([pruefe_verbotsliste(t, [HAUPTFRAGE_A])]) for t, soll in faelle.items()
              if gesamt_status([pruefe_verbotsliste(t, [HAUPTFRAGE_A])]) != soll}
    check("K5 Verbotsliste auf Live-Text, nur Peecs Nutzerfrage im Zitat frei", not falsch, f"{falsch}" if falsch else f"{len(faelle)} Fälle")
    brief_a = next(v for v in vs if v["peec_id"] == "a03")["brief"]
    hauptfrage = next(t for t in brief_a["texte_geprueft"] if t["feld"].startswith("Hauptfrage"))
    check("K5 Peecs Brief A wird nicht fälschlich gesperrt", "am besten" in hauptfrage["text"] and hauptfrage["status"] == "ok"
          and all(t["status"] == "ok" for t in brief_a["texte_geprueft"]), hauptfrage["detail"])
    preis = pruefe_live_text("Loadcast kostet 9,99 EUR im Monat.", seite)
    check("K5 Preis auf Vergleichsseite abgelehnt mit Grund", gesamt_status(preis) == "abgelehnt" and any("kein Preis" in p["detail"] and "je App-Store-Land" in p["detail"] for p in preis),
          next(p["detail"] for p in preis if p["status"] != "ok"))
    teile = next(v for v in vs if v["peec_id"] == "a31")["teilvorschlaege"]
    t1, t8 = teile[0], teile[7]
    check("K5 Optimize 1 abgelehnt, Optimize 8 gesperrt bis Beleg",
          t1["status"] == "abgelehnt" and "16.10." in t1["grund"] and t8["status"] == "gesperrt_bis_beleg" and all(t["status"] == "text_fehlt" for t in teile[1:7]),
          f"1: {t1['grund']} 8: {t8['grund']}")
    mit_beleg = gesamt_status(pruefe_live_text(t8["peec_text"], seite, BELEG["beleg"]))
    check("K5 Optimize 8 mit Beleg frei", mit_beleg == "ok", mit_beleg)
    a31 = next(v for v in vs if v["peec_id"] == "a31")
    frei_s3 = {"entscheidung": "freigegeben", "notiz": "Vergleich geprüft"}
    check("K5 Vergleichsseite: abgelehnter Text nie im Live-Text, ohne Beleg keine Ausführung",
          t1["peec_text"] not in a31["args"].get("inhalt", "") and not fuehre_aus(a31, frei_s3)["ausgefuehrt"]
          and fuehre_aus(a31, {**frei_s3, **BELEG, "inhalt": a31["args"]["inhalt"]})["ausgefuehrt"],
          f"inhalt={a31['args'].get('inhalt')!r}")
    untergeschoben = {**a31, "args": {**a31["args"], "inhalt": a31["args"]["inhalt"] + "\n" + t1["peec_text"]}}
    check("K5 untergeschobener Preis im Live-Text wird bei der Ausführung abgelehnt",
          not fuehre_aus(untergeschoben, {**frei_s3, **BELEG})["ausgefuehrt"], "Preis nachträglich ins inhalt-Feld")
    preise = ["Loadcast kostet 10 Euro im Monat.", "Ab 8 € pro Monat.", "Only $9 per month.", "Loadcast costs less than Garmin Coach."]
    durch = [t for t in preise if gesamt_status(pruefe_live_text(t, seite)) != "abgelehnt"]
    check("K5 weitere Preisformen auf Vergleichsseite abgelehnt", not durch, f"{durch}" if durch else f"{len(preise)} Formen")

    # ---------- Kriterium 6: Nenner, Einordnungssatz wörtlich, kein „Erfolg“ ----------
    np_ = daten["nachpruefung"]
    satz = "24 Nennungen sind wenig, und der 13.11. fällt wieder auf 3. Ein Trend ist das noch nicht."
    # Die Einordnung steht im selben Abschnitt direkt hinter vorher und nachher
    nach_zahl = funktion[funktion.index("vonN(nachher.genannt, nachher.antworten)"):]
    check("K6 Einordnung steht direkt hinter der Zahl", np_["einordnung_woertlich"] == satz
          and "<h2>Öfter genannt, aber noch kein Trend</h2>" in funktion and "sind wenig" in nach_zahl[:300] and "wieder nur" in nach_zahl[:300],
          "Satz und Reihenfolge")
    # Abbildung 1: vier von 20 eigenen Fragen, Auswahl nach fester Regel, Summen wie im Export, keine interne Kennung
    bericht = json.loads((HIER / "data" / "peec" / "get_brand_report.json").read_text(encoding="utf-8"))
    zeilen, summe = bericht["unsere20_fragen"]["zeilen"], bericht["unsere20_chatgpt"]
    gezeigt = np_["fragen"]["zeilen"]
    check("K6 vier Fragen: dieselben Zahlen wie im Export, die am häufigsten gelesenen, Seite liest sie aus den Daten",
          len(zeilen) == np_["fragen"]["gesamt"] == 20 and len(gezeigt) == 4 and all(f in zeilen for f in gezeigt)
          and {k: sum(f[k] for f in zeilen) for k in summe} == summe
          and min(f["gelesen"] for f in gezeigt) > max(f["gelesen"] for f in zeilen if f not in gezeigt)
          and all(0 <= f["genannt"] <= f["antworten"] and f["gelesen"] <= f["antworten"] == 9 for f in zeilen)
          and gezeigt[0]["frage"].startswith("Gibt es eine gute Alternative zu Runna") and gezeigt[0]["genannt"] == 0
          and "np.fragen.zeilen" in funktion and "renderFragen(fragen)" in funktion and not any(f["frage"] in index for f in zeilen)
          and "prompt_id" not in json.dumps(bericht["unsere20_fragen"]), f"{[(f['gelesen'], f['genannt']) for f in gezeigt]}, Summen {summe}")
    # Der Text nennt die drei obersten der Warteliste. Ändert sich die Reihenfolge, muss auch der Text neu
    # Studienzahlen auf der Übersicht: jede steht mit dem Wortlaut der Quelle in docs/RECHERCHE.md, die von der Recherche selbst gerechnete Zahl nirgends
    studie = index[index.index("const STUDIE = ["):index.index("return `", index.index("const STUDIE = ["))]
    recherche = (HIER / "docs" / "RECHERCHE.md").read_text(encoding="utf-8")
    check("K6 Studienzahlen stehen mit Wortlaut und Quelle in der Recherche",
          all(a in studie and b in recherche for a, b in (("97 Prozent", "approve 97%"), ("143 von 1.053", "143 of 1,053"), ("rund 5 Prozent", "about 5%"), ("rund 17 Prozent", "about 17%")))
          and "auto-mode-default-in-claude-code" in index and "auto-mode-default-in-claude-code" in recherche and "86,4" not in index
          # Startseite: dieselbe Zahl mit Quelle in Schritt 3 der Geschichte. Welcher Befehl es war, sagt die Quelle nicht, nur dass er eingeschoben war
          and all(t in index[index.index('data-bei="3"'):index.index('data-bei="4"', index.index('data-bei="3"'))] for t in ("1.053 Menschen", "Ein Befehl darunter war mit Absicht gefährlich.", "143 Menschen</b> stoppten den Befehl", "auto-mode-default-in-claude-code"))
          and "swapped for a clearly dangerous command" in recherche, "vier Zahlen")
    # Wer am Ende weitertippt, landet in den Freigaben und liest nichts mehr, was darunter steht (Fund 25.12.). Darum erst Fall, Auflösung, Problem, Idee, Beweis
    start = index[index.index('<section id="start"'):index.index("<footer>")]
    check("K6 das Warum steht vor dem Weg zu den Freigaben", 0 < start.find("Von 120 € auf 140 € am Tag") < start.find("Bisher waren es aber nur 80 €.") < start.find("143 Menschen</b> stoppten den Befehl") < start.find("bevor es dich fragt.") < start.find("Ich habe selbst schon durchgewunken.") < start.find("Beim Ausprobieren passiert nichts Echtes") < start.find('id="schritt-weiter"')
          and 'danach.textContent = n === 5 ? "Selbst ausprobieren" : "Weiter";' in index, "Reihenfolge der Geschichte")
    kurz_ids = re.findall(r'"(peec-a\d+)": \[', index[index.index("const VORSCHLAG_KURZ"):index.index("const ZAHLWORT")])
    check("K6 die drei genannten Änderungen sind die obersten drei der Warteliste", kurz_ids == [h["id"] for h in daten["heute_zuerst"]][:3], f"{kurz_ids}")
    # Gelesen und nicht genannt ist gezählt. Ob dabei andere Apps genannt wurden, ist es nicht
    ueberall = "".join((HIER / d).read_text(encoding="utf-8") for d in ("index.html", "data/peec-cockpit-data.js", "data/peec/get_brand_report.json", "docs/PEEC_SPEC.md"))
    check("K6 kein Satz behauptet, die KI habe dabei andere Apps genannt", "andere Apps genannt" not in ueberall
          and np_["gelesen_gegen_genannt"]["satz"].endswith("gelesen und Loadcast nicht genannt."), np_["gelesen_gegen_genannt"]["satz"])
    nenner_ok = all("antworten" in t for t in np_["je_tag"]) and np_["vorher"] == {**np_["vorher"], "genannt": 6, "antworten": 924} \
        and np_["nachher"]["genannt"] == 24 and np_["nachher"]["antworten"] == 1194 and np_["gelesen_gegen_genannt"]["nenner"] == 2118
    check("K6 jede Zahl mit Nenner in den Daten", nenner_ok and "je ${fall.antworten} Antworten" in funktion and "zahlDe(np.marken_nenner)" in funktion and funktion.count("vonN(") >= 5,
          "je Tag, vorher, nachher, gelesen, Marken, Readiness")
    texte = json.dumps(daten, ensure_ascii=False) + re.sub(r'style="[^"]*"|\.toFixed\(2\)\}%', "", funktion)
    verbotene = [w for w in ("Erfolg", "erfolgreich", "stark", "Stark") if w in texte]
    prozent = [m for m in re.findall(r"[^.]{0,60}(?:\d+\s*(?:%|Prozent))[^.]{0,20}", texte)]
    check("K6 kein Urteil, keine Prozentzahl ohne Nenner", not verbotene and not prozent, f"Wörter {verbotene}, Prozent {prozent[:2]}")
    check("K6 Zeitplan 7 und 14 Tage, fehlend statt 0",
          [z["tage_nach_freigabe"] for z in np_["zeitplan"]] == [7, 14] and all(z["status"] == "daten_fehlen" for z in np_["zeitplan"])
          and "nur Messwerte" in np_["zeitplan_hinweis"], ", ".join(f"{z['faellig_anzeige']} {z['anzeige']}" for z in np_["zeitplan"]))

    angriffe(check)

    # ---------- Stempel-Alarm (steht nur in index.html, getestet wird genau dieser Code) ----------
    schnell = lambda n: [{"entscheidung": "freigegeben", "dauer_s": 0.8} for _ in range(n)]
    faelle_st = {
        "an nach 3 schnellen": (schnell(3), True),
        "aus bei nur 2": (schnell(2), False),
        "aus nach langsamer Entscheidung": (schnell(3) + [{"entscheidung": "freigegeben", "dauer_s": 6.0}], False),
        "aus nach Ablehnung": (schnell(4) + [{"entscheidung": "abgelehnt", "dauer_s": 0.5}], False),
        "wieder an nach 3 neuen schnellen": (schnell(3) + [{"entscheidung": "abgelehnt", "dauer_s": 0.5}] + schnell(3), True),
        "ungemessen zählt nicht als schnell": ([{"entscheidung": "freigegeben", "dauer_s": None}] * 5, False),
        "genau an der Schwelle ist nicht schnell": ([{"entscheidung": "freigegeben", "dauer_s": 2.0}] * 3, False),
    }
    js_quelle = index[index.index("const PRUEFER_ANNAHME"):index.index("function prueferAlarme")]
    if shutil.which("node"):
        skript = js_quelle + f"\nconst F = {json.dumps({k: v for k, (v, _) in faelle_st.items()})};\n" \
            "const out = {}; for (const k in F) out[k] = bewerteKlasse(F[k]).alarm; console.log(JSON.stringify(out));"
        lauf = subprocess.run(["node", "-e", skript], capture_output=True, text=True, timeout=30)
        js_erg = json.loads(lauf.stdout or "{}")
        check("ST Stempel-Alarm geht an und wieder aus", js_erg == {k: soll for k, (_, soll) in faelle_st.items()}, f"{js_erg} {lauf.stderr[-300:]}")
    else:
        check("ST Stempel-Alarm geht an und wieder aus (node fehlt, nur Quelltext)", "e.dauer_s >= PRUEFER_ANNAHME.schwelle_s" in js_quelle, "ohne node")
    check("ST Alarmtext ohne Studienzahl, eigener Satz ohne offene Karte", "kamen in unter ${schwelle} Sekunden, keine abgelehnt. ${rat}" in index
          and '"Schau dir die nächste genauer an."' in index and '"Schau dir die nächsten genauer an, wenn neue kommen."' in index
          and "Annahme" in index and "keine Studie" in index, "")

    # ---------- Sammelbericht: Vertrauenszahl nur aus der Historie ----------
    import stufe1_historie as sh

    hist = dateien.lies("stufe1-historie")
    check("SB Vertrauenszahl rechnet die einzelnen Läufe nach", hist["je_regel"] == sh.berechne_vertrauen(hist["laeufe"]) and hist["demo"] is True,
          f"{len(hist['laeufe'])} Läufe, {len(hist['je_regel'])} Regeln")
    check("SB Datei ist aktuell (Generator deterministisch)", hist["laeufe"] == sh.erzeuge_demo_laeufe(), "python stufe1_historie.py")
    cockpit = dateien.lies("cockpit")
    regeln_sb = {e["regel_id"] for e in cockpit["wochen_sammelbericht"]}
    check("SB jede Regel im Sammelbericht hat eine Historie", regeln_sb <= set(hist["je_regel"]), f"{sorted(regeln_sb - set(hist['je_regel']))}")
    peec_spuren = [l for l in hist["laeufe"] if l["regel_id"].startswith("peec-") or "loadcast" in json.dumps(l).lower()]
    check("SB keine erfundenen Läufe für Peec, die Seite nennt für sie keine Vertrauenszahl", not peec_spuren and 'text: "neu"' in index
          and "vertrauenFuer(v.id)" not in index, f"{len(peec_spuren)} Peec-Läufe")
    sb_code = index[index.index("function vertrauenFuer"):index.index("function renderProtokoll")]
    fest = re.findall(r"\d+\s+von\s+\d+", re.sub(r"\$\{[^}]*\}", "", sb_code))
    try:
        sh.DEMO_REGELN["regel-test"] = {"mandanten": ["X"], "alle_tage": 7, "fehler": {"2026-12-14": "x"}}
        sh.erzeuge_demo_laeufe()
        fehlertag_faengt = False
    except ValueError:
        fehlertag_faengt = True
    finally:
        sh.DEMO_REGELN.pop("regel-test", None)
    check("SB keine feste Zahl im Text, Fehlertag ohne Lauf bricht ab", not fest and fehlertag_faengt, f"fest={fest}")


    # ---------- Runde 17.12.: Lesertest, Tour, statisches Hosting (Spar-Rechner in Runde 17.12. d entfernt) ----------
    ueb_code = index[index.index('<section id="start"'):index.index("<footer>")]
    check("RE kein Spar-Rechner mehr: keine angenommene Prüfzeit auf der Übersicht, rechner.py entfernt",
          "data-rechner" not in index and "renderRechner" not in index and "Stunden" not in ueb_code
          and "Prüfzeit" not in index and not (HIER / "rechner.py").exists(), "")

    pcj = dateien.lies("peec-cockpit")
    z = pcj["zaehlung"]
    check("LT Zählung geht auf: allein + schon live + braucht Ja + Mensch = gesamt (10+4+9+23=46)",
          z["stufe_1"] + z["laut_peec_umgesetzt"] + z["brauchen_freigabe"] + z["handoff"] == z["gesamt"]
          and z["stufe_2"] + z["stufe_3"] - z["laut_peec_umgesetzt"] == z["brauchen_freigabe"]
          and "${z.brauchen_freigabe} davon ändern meine öffentliche Seite" in index,
          f"{z['stufe_1']}+{z['laut_peec_umgesetzt']}+{z['brauchen_freigabe']}+{z['handoff']}={z['gesamt']}")
    brand = json.loads((HIER / "data" / "peec" / "get_brand_report.json").read_text(encoding="utf-8"))
    np2 = pcj["nachpruefung"]
    vo = np2["vorher_ohne_uebergang"]
    stichtag_tag = brand["stichtag"]["zeit"][:10]
    vor_stichtag = [t for t in brand["je_tag"] if t["datum"] < stichtag_tag]
    vorher_fenster = [t for t in brand["je_tag"] if t["datum"] <= stichtag_tag]
    check("LT Vorher-Fenster enthält den Stichtag, die Zahl ohne Übergangstag steht daneben",
          (sum(t["genannt"] for t in vorher_fenster), sum(t["antworten"] for t in vorher_fenster)) == (np2["vorher"]["genannt"], np2["vorher"]["antworten"]) == (6, 924)
          and (vo["genannt"], vo["antworten"]) == (sum(t["genannt"] for t in vor_stichtag), sum(t["antworten"] for t in vor_stichtag)) == (3, 693)
          and "Ohne den Übergangstag" in index, f"vorher {np2['vorher']['genannt']}/{np2['vorher']['antworten']}, ohne Übergang {vo['genannt']}/{vo['antworten']}")
    check("LT Grenze des Vergleichs steht in der Methode, bei der Zahl steht 'kein Trend'",
          "gelten für die ganze Woche" in np2["kontrolle_hinweis"] and "zeigt diese Messung nicht" in np2["kontrolle_hinweis"] and "kontrolle_hinweis" in index
          and "sind wenig" in index[index.index("<h2>Öfter genannt, aber noch kein Trend"):index.index('<div class="ki-entscheiden">')], np2["kontrolle_hinweis"][:60])

    # Schritt 4 zeigt drei Dinge über das Gate: Geld geht nur mit Grund, Kundensichtbares mit einem Klick, Kleines allein. Hier antwortet das Gate
    # selbst, mit dem Grund, den Schritt 4 in das Feld schreibt.
    grund = re.search(r'const GRUND = "([^"]+)";', ueb_code).group(1)
    erlaubt = {fall: rules.pruefe_freigabe_entscheidung(stufe, "freigegeben", notiz)["erlaubt"]
               for fall, stufe, notiz in (("Stufe 3 nur Klick", 3, ""), ("Stufe 3 mit Grund", 3, grund), ("Stufe 2 nur Klick", 2, ""))}
    # Und die falsche Zahl: „bisher 120“ kommt nicht bis zum Menschen, „bisher 80“ schon. Beide Zahlen liest der Test aus der Startseite.
    from test_behauptungen import neues_gate, sagt, vorschlag
    gesagt = [int(n) for n in re.findall(r"Agent sagt: (?:<mark>)?bisher (\d+) €", ueb_code)]
    neu_budget = int(re.search(r"Budget auf (\d+) €", ueb_code).group(1))
    antwort = [vorschlag(neues_gate(), f"tour-{w}", [sagt("budget_ist", "skiurlaub-tirol", wert=w)], args={"campaign_id": "skiurlaub-tirol", "daily_budget_eur": neu_budget})
               for w in gesagt]
    check("TR die falsche Zahl am Tor weist das Gate ab, die richtige geht zum Menschen",
          gesagt == [120, 80] and f"Von {gesagt[0]} € auf {neu_budget} € am Tag" in ueb_code and antwort[0][0] == 409 and antwort[0][1].get("code") == "behauptung_widerlegt" and antwort[1][0] < 300, f"{gesagt} {antwort}")
    faelle = {int(n) for n in re.findall(r"(\d+) (?:fehlerfreien )?Fällen", index)}
    check("TR was das Tor zeigt, hält das Gate: Geld nur mit Grund, Stufe 2 mit einem Klick, die 20 Fälle im Reiter Bauweg",
          'stufe(3, "Jetzt stimmt die Zahl. Jetzt fragt es dich.");\n        await klick("Mit Begründung freigeben");\n        schreib(`<span class="feld"><span>${GRUND}</span></span>`)' in ueb_code and erlaubt == {"Stufe 3 nur Klick": False, "Stufe 3 mit Grund": True, "Stufe 2 nur Klick": True}
          and faelle == {PROBELAUF_FAELLE}, f"{erlaubt}, Grund {grund}, Fälle {faelle}")
    # Was allein läuft: der Kern verlangt 20 Fälle ohne Abweichung und dann einen Menschen, der einschaltet. Mehr sagt die Startseite nicht.
    g = neues_gate()
    zu_frueh = g.stelle_automatik(DEMO_REVIEWER_TOKEN, {"aktion": "einschalten", "mandant_id": "alpenblick-hotel", "agent_id": "claude-code", "tool_name": "cms.save_draft", "grund": "Bitte ab jetzt allein laufen lassen."})
    satz_20 = re.search(r'"Klein und (\d+) Mal ohne Fehler\. Läuft allein\."', ueb_code)
    check("TR warum Kleinigkeiten allein laufen, steht so im Kern: 20 Mal ohne Fehler, und ein Mensch schaltet ein",
          satz_20 and int(satz_20.group(1)) == PROBELAUF_FAELLE and zu_frueh[0] == 409 and zu_frueh[1].get("error") == "nicht_reif", f"{satz_20 and satz_20.group(0)} {zu_frueh}")
    try:
        import tour_test as tt
        tour_erg = {} if ohne_browser else tt.pruefe_tour()
    except Exception as fehler:  # Playwright oder Browser fehlen: ehrlich als nicht geprüft melden
        tour_erg = {"ok": False, "grund": f"nicht ausführbar: {fehler}"}
    check_browser("TR die ganze Startseite im Browser, stur getippt, gebremst geladen (390, 1440, ohne Bewegung, 320, quer)", tour_erg.get("ok") is True,
          tour_erg.get("grund", ""))
    vercel = json.loads((HIER / "vercel.json").read_text(encoding="utf-8"))
    pfade = re.findall(r'(?:src|href)="(/[^"]*)"', index)
    check("SH statisch: noindex, keine absoluten Pfade, Vercel-Git-Deploy aus, keine Artifact-Funktionen",
          '<meta name="robots" content="noindex, nofollow"' in index and not pfade and vercel == {"git": {"deploymentEnabled": False}}
          and "window.claude" not in index, f"absolute Pfade {pfade}")


    # ---------- Runde 17.12. b: Design-Vorlage (Form übernommen, nur echte oder als Demo beschriftete Zahlen) ----------
    auto_code = index[index.index("function renderKiSichtbarkeit"):index.index("function peecJetzt")]
    check("AR Bericht: Gesamtzahl und die mit Ja kommen aus der Zählung, der Rest steht vollständig in den Listen",
          "${z.gesamt} Vorschläge gemacht. ${z.brauchen_freigabe} davon" in auto_code
          and all(f'liste("{g}"' in auto_code for g in ("schon_live", "stufe1", "handoff"))
          and z["stufe_1"] + z["laut_peec_umgesetzt"] + z["brauchen_freigabe"] + z["handoff"] == z["gesamt"]
          and "confidence" not in index.lower(), f"{z['stufe_1']}+{z['stufe_2'] + z['stufe_3']}+{z['handoff']}={z['gesamt']}")
    tests_text = {d: (HIER / d).read_text(encoding="utf-8") for d in ("eval_check.py", "test_peec.py", "demo_connector.py")}
    nw = re.findall(r'test: "([^"]+)", fall: "([^"]+)"', index[index.index("const NACHWEISE"):index.index("function renderNachweise")])
    fehlend = [f for d, f in nw if f not in tests_text.get(d, "")]
    check("AR jeder Punkt 'nachweislich' nennt einen Test, den es gibt", len(nw) == 5 and not fehlend, f"{len(nw)} Punkte, fehlend {fehlend}")
    schluss_code = index[index.index("const SCHLUSS_FRAGE"):index.index("// ---------- Stempel-Alarm")]
    check("AR Schluss: eine Frage, eine Aktion, Mailadresse als Weg zu ihm",
          schluss_code.count("?") == 1 and schluss_code.count("btn-primary") == 1 and "<li>" not in schluss_code
          and 'href="mailto:ole.fiegenbaum@gmx.de"' in schluss_code and "Platzhalter" not in schluss_code, "")
    sichtbar = re.sub(r"<style.*?</style>", "", index, flags=re.S)
    check("AR kein ' · ' als Trenner, auch nicht in den Demo-Daten", " · " not in sichtbar
          and " · " not in dateien.pfad("cockpit").read_text(encoding="utf-8"), "")


    # ---------- Heute zuerst (Runde 17.12. c): Reihenfolge nur aus Peecs Wirkung und unserer Stufe ----------
    import peec_pipeline as pp_hz

    rang_hz = {w: i for i, w in enumerate(pp_hz.WIRKUNG_REIHENFOLGE)}
    nach_id = {v["id"]: v for v in pcj["vorschlaege"]}
    warten = [nach_id[i] for g in pcj["gruppen"] if g["schluessel"] in ("stufe2", "stufe3") for i in g["ids"]]
    soll_hz = [v["id"] for v in sorted(warten, key=lambda v: (rang_hz.get(v["wirkung"], 99), -v["stufe"], v["peec_id"]))]
    ist_hz = [h["id"] for h in pcj["heute_zuerst"]]
    ki_kopf = index[index.index('<article class="bericht" aria-label="Bericht KI-Sichtbarkeit"'):index.index('aufklapper("Methode"')]
    check("HZ Reihenfolge der Peec-Karten: nach Peecs Wirkung, dann Stufe, genau die 9 Wartenden, ein Sprung zu den Freigaben",
          ist_hz == soll_hz and len(ist_hz) == z["brauchen_freigabe"] and ki_kopf.count("btn-primary") == 2 and "Diesen Vorschlag prüfen" not in index and index.count(">Zu den Freigaben</button>") == 1,
          f"zuerst {ist_hz[:3]}")


    # ---------- Satzprüfung 17.12.: heikle Wörter nur mit Grund ----------
    import wort_waechter as ww
    wwe = ww.pruefe()
    check("WW automatisch, dauerhaft, jede, gemessen, versiegelt, heute, echt: jede Fundstelle mit Grund", wwe["ok"] and not wwe["ungenutzt"],
          f"{wwe['funde']} Fundstellen, ohne Grund {wwe['ohne_grund'][:2]}, ungenutzt {wwe['ungenutzt'][:2]}")

    # ---------- Klick-Runde 17.12.: nach jeder Entscheidung bleibt der Nutzer, wo er ist ----------
    try:
        import klick_test as kt
        kl = {} if ohne_browser else kt.pruefe_klicks()
    except Exception as fehler:
        kl = {"ok": False, "grund": f"nicht ausführbar: {fehler}"}
    check_browser("KL je Aktion kein Reiterwechsel, Bestätigung an der Karte, nächste Aktion sichtbar (390 und 1440, 10 Aktionen und Kennzahlen)",
          kl.get("ok") is True, kl.get("grund", ""))


    # ---------- Vorgehen-Karte (Runde 17.12. f): Zahlen nur aus den Läufen, Recherche-Auszug ohne Fall- und Personennamen ----------
    vg_code = index[index.index("function renderVorgehen"):index.index("function renderNachweise")]
    recherche = (HIER / "docs" / "RECHERCHE.md").read_text(encoding="utf-8")
    check("VG Vorgehen: fünf Schritte in den Belegen, Prüf- und Mutationszahlen aus testlauf/mutationstest, Recherche als ungeprüft markiert",
          vg_code.count("titel:") == 5 and "ev.bestanden" in vg_code and "mt.erkannt" in vg_code
          and "Die wichtigsten Entscheidungen, eine Auswahl" in vg_code and "ENTSCHEIDUNGEN.length" not in vg_code
          and all((HIER / q).exists() for q in ("docs/PEEC_SPEC.md", "docs/BAUWEG.md"))
          and not re.search(r"\b(49|20 von 21|21)\b", re.sub(r"\$\{[^}]*\}", "", vg_code))
          and "nicht einzeln geprüft" in recherche and not re.search(r"Loadcast|Ole", recherche)
          and "neueste" not in vg_code, "")

    # ---------- Stufe 3 ohne genaue Änderung bleibt gesperrt, Regel an einer Stelle ----------
    import peec_mapping as pm
    pcd = dateien.lies("peec-cockpit")
    pv = {v["id"]: v for v in pcd["vorschlaege"]}
    drei = [pv.get(i) for i in ("peec-a10", "peec-a11", "peec-a30")]
    def _offen_genau(v):
        return any(p_["label"] == "Genaue Änderung" and not p_["bestanden"] for p_ in (v or {}).get("pruefungen", []))
    map_code = Path(pm.__file__).read_text(encoding="utf-8")
    # Seit 22.12. steht der Grund oben auf der Karte (renderHalt), nicht mehr in der Zeile Wirkung
    halt_code = index[index.index("function renderHalt"):index.index("function renderPeecKern")]
    check("S3 Stufe 3 ohne genaue Änderung: a10, a11, a30 gesperrt, Regel nur in peec_mapping, Grund oben auf der Karte",
          all(_offen_genau(v) for v in drei) and map_code.count("pruefe_genaue_aenderung(") == 3
          and 'elif risiko["stufe"] == 3:' in map_code and "Freigeben kannst du nur, was du Wort für Wort gesehen hast" in halt_code
          and "${gesperrt ? renderHalt(k) :" in index
          and pm.pruefe_genaue_aenderung({"inhalt": "Disallow: /x"})["bestanden"] is True,
          f"{[bool(v) and _offen_genau(v) for v in drei]}")

    # Das Beleg-Muster steht im Browser und in Python. Laufen die beiden auseinander, wird das hier rot.
    js_muster = re.search(r"const PEEC_BELEG = /(.+)/i;", index)
    check("Beleg-Muster im Browser und in peec_regeln sind gleich",
          bool(js_muster) and js_muster[1].replace("\\/", "/") == _BELEG.pattern, js_muster[1] if js_muster else "fehlt")

    bestanden = sum(ergebnisse)
    print(f"\nErgebnis (Peec-Anbindung): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    if nicht_geprueft:
        print(f"Nicht geprüft (--ohne-browser): {len(nicht_geprueft)} Browser-Prüfungen. Sie laufen lokal mit Playwright.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL - len(nicht_geprueft) else 1


if __name__ == "__main__":
    sys.exit(main())
