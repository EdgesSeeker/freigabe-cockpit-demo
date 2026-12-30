"""Testreihe Prüfer (21.12.): bestätigte Funde des fremden Prüfers, je Buchstabe ein Abschnitt.

A. Sperre umgehbar: abgelehnter Inhalt mit unsichtbarem Anhang oder in NFD kommt als neue Karte nicht wieder durch.
B. Unsichtbare und Steuerzeichen in Kennungen (Slug, Seite, Empfänger, Kampagne) werden abgelehnt.
C. Bedrohungsmodell: das Gate startet ohne eigene Tokens nicht mit Demo-Tokens, außer mit GATE_DEMO=1.
D. Betrag mit Deckel: daily_budget_eur hat einen harten Höchstwert im Schema.
E. Log nicht flutbar: Abweisungen gedrosselt, Länge und Zeichen der IDs geprüft, Kettenprüfung merkt sich den Stand.
F. CI und Mutationstest: jede Testreihe ohne Browser läuft in der CI, der Mutationstest nutzt auch Angriffe und Grenzen.
G. Kleineres: Zielprüfung für qa.mark_draft_links, Server mit Zeitlimit, Sperre der vorschlag_id je Mandant.
H. Audit-Kette mit Schlüssel: wer nur Schreibzugriff auf Log und Anker hat, kann einen Eintrag nicht unbemerkt löschen.
Läuft ohne Zusatzpakete: python test_pruefer.py
"""

from __future__ import annotations

import re
import string
import sys
import tempfile
import unicodedata
from pathlib import Path

from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from gate_core import FreigabeGate

MANDANT, T0 = "alpenblick-hotel", 1_800_000_000
ergebnisse: list[tuple[str, bool]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail and not ok:
        print(f"          {detail}")


def neues_gate() -> FreigabeGate:
    t = Path(tempfile.mkdtemp(prefix="pruefer-"))
    return FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl")


def entwurf(g: FreigabeGate, inhalt: str, vid: str, jetzt: int = T0) -> tuple[int, dict]:
    return g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "cms.publish_page", "vorschlag_id": vid,
                                       "idempotency_key": vid,
                                       "args": {"slug": "winter-spa", "titel": "Winter-Spa", "inhalt": inhalt, "enabled": True}},
                               jetzt_ts=jetzt)


ANHAENGE = {"U+200B": "\u200b", "LRM": "\u200e", "U+00AD": "\u00ad", "U+2060": "\u2060", "U+FEFF": "\ufeff",
            "U+FE0F": "\ufe0f", "U+E0101": "\U000e0101"}


def teste_a_sperre() -> None:
    import rules

    g = neues_gate()
    text = "Café-Wochen im Spa: jetzt buchen."
    c, p = entwurf(g, text, "a-orig")
    assert c == 202, (c, p)
    c, _ = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"decision": "reject", "notiz": "nicht so"}, jetzt_ts=T0 + 1)
    assert c == 200
    for i, (name, z) in enumerate(ANHAENGE.items()):
        c, d = entwurf(g, text + z, f"a-{i}", T0 + 2 + i)
        check(f"A abgelehnter Inhalt mit {name} kommt nicht als neue Karte durch", c in (400, 403), f"{c} {d.get('code') or d.get('error')}")
    c, d = entwurf(g, unicodedata.normalize("NFD", text), "a-nfd", T0 + 20)
    check("A abgelehnter Inhalt in NFD kommt nicht als neue Karte durch", c in (400, 403), f"{c} {d.get('code') or d.get('error')}")
    c, d = entwurf(g, text + " Neu ab Januar.", "a-anders", T0 + 21)
    check("A Gegenprobe: anderer Inhalt geht durch (202)", c == 202, f"{c} {d}")
    c, d = entwurf(g, "Familien \U0001f468\u200d\U0001f469\u200d\U0001f467 willkommen", "a-zwj", T0 + 22)
    check("A Gegenprobe: Emoji mit ZWJ im Fließtext bleibt erlaubt (202)", c == 202, f"{c} {d}")
    for name, z in (("NUL", "\x00"), ("ESC", "\x1b"), ("U+FE0F", "\ufe0f"), ("U+E0100", "\U000e0100")):
        c, d = entwurf(g, "Text " + z + " Ende", f"a-cc-{name}", T0 + 30)
        check(f"A Fließtext lehnt {name} ab (400)", c == 400, f"{c} {d}")
    # 30.12.: nicht nur die sieben Anhänge oben. Jedes Zeichen, das nichts oder nur eine Lücke zeigt, an jeder Stelle, auch zwischen Buchstabe und Akzent
    leer = [z for z in map(chr, range(sys.maxunicode + 1)) if unicodedata.category(z) in ("Cf", "Cc", "Zl", "Zp", "Zs")]
    leer += list("\u034f\u115f\u1160\u17b4\u17b5\u180b\u180c\u180d\u180f\u2065\u2800\u3164\uffa0\ufff0\ufff8\ufffc\U00013441\U00013442\U00016fe4\U0001d159\U000e0000\U000e0080\U000e0fff")
    durch = [f"U+{ord(z):04X}" for z in leer for neu in (f"Caf\u00e9 im{z} Spa", f"Cafe{z}\u0301 im Spa")
             if rules.pruefe_feldtext("inhalt", neu) is None and rules.sperr_form(neu) != rules.sperr_form("Café im Spa") and not (z.isspace() and "\u0301" in neu)]
    check("A Kein leeres Zeichen macht aus einem abgelehnten Fließtext einen neuen, auch nicht vor einem Akzent", len(leer) > 200 and not durch, f"{len(leer)} geprüft, durch: {', '.join(durch)}")
    c, d = entwurf(g, "Cafe\u200d\u0301-Wochen im Spa: jetzt buchen.", "a-akzent", T0 + 25)
    check("A abgelehnter Inhalt mit Emoji-Verbinder vor dem Akzent bleibt gesperrt (403)", c == 403, f"{c} {d}")
    ohne = {"mandant_id": MANDANT, "tool_name": "cms.publish_page", "args": {"slug": "winter-spa", "enabled": True}}
    c, p = g.erstelle_proposal(AGENT, {**ohne, "vorschlag_id": "a-ohne", "idempotency_key": "a-ohne"}, jetzt_ts=T0 + 26)
    assert g.entscheide_proposal(REVIEWER, p["proposal_id"], {"decision": "reject", "notiz": "nicht jetzt", "display_hash": g.anzeige_hash(p["proposal_id"])}, jetzt_ts=T0 + 27)[0] == 200
    codes = [g.erstelle_proposal(AGENT, {**ohne, "args": {**ohne["args"], feld: z}, "vorschlag_id": f"a-ohne-{feld}{i}", "idempotency_key": f"a-ohne-{feld}{i}"}, jetzt_ts=T0 + 28)[0]
             for i, z in enumerate(sorted(rules.ERLAUBT_IM_FLIESSTEXT)) for feld in ("titel", "inhalt")]
    check("A ein Text nur aus unsichtbaren Zeichen zählt wie kein Text (403)", set(codes) == {403}, str(codes))
    c, d = entwurf(g, "Zeile eins\nZeile zwei", "a-lf", T0 + 40)
    check("A Fließtext erlaubt Zeilenumbruch (202)", c == 202, f"{c} {d}")


KENNUNG_ZEICHEN = {"U+2063": "\u2063", "U+034F": "\u034f", "U+3164": "\u3164", "U+FE0F": "\ufe0f", "U+E0100": "\U000e0100",
                   "NUL": "\x00", "ESC": "\x1b", "LF": "\n", "U+2028": "\u2028", "NBSP": "\u00a0", "U+0301": "\u0301"}


def teste_b_kennungen() -> None:
    import rules

    for name, z in KENNUNG_ZEICHEN.items():
        grund = rules.pruefe_feldtext("slug", "winter" + z + "spa")
        check(f"B Slug mit {name} wird abgelehnt", grund is not None, str(grund))
    check("B Gegenprobe: normaler Slug geht durch", rules.pruefe_feldtext("slug", "winter-spa") is None)
    erlaubt = "".join(z for z in map(chr, range(sys.maxunicode + 1)) if rules.pruefe_feldtext("slug", f"a{z}b") is None)
    check("B Von allen Zeichen in Unicode gehen in einer Kennung nur a-z, A-Z, 0-9 und . _ / @ + -", sorted(erlaubt) == sorted(string.ascii_letters + string.digits + "._/@+-"),
          f"{len(erlaubt)} erlaubt: {erlaubt[:80]!r}")
    andere = [f for schema in rules.WERKZEUG_ARG_SCHEMA.values() for f, (typ, _) in schema.items() if typ is str and f not in rules.FLIESSTEXT_FELDER]
    check("B Das gilt für jedes Textfeld jedes Werkzeugs, das kein Fließtext ist", len(andere) >= 9 and all(rules.pruefe_feldtext(f, "winter-sp\u0430") for f in andere), str(andere))
    g = neues_gate()
    c, d = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "cms.publish_page", "vorschlag_id": "b-gate",
                                       "idempotency_key": "b-gate", "args": {"slug": "winter\u3164spa", "titel": "T", "inhalt": "I"}},
                               jetzt_ts=T0)
    check("B Gate lehnt Slug mit U+3164 ab (400)", c == 400, f"{c} {d}")


def teste_c_start() -> None:
    import os
    import socket
    import subprocess
    import time

    hier = Path(__file__).resolve().parent
    umgebung = {k: v for k, v in os.environ.items() if not k.startswith("GATE_")}
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    umgebung["GATE_PORT"] = str(port)
    try:
        lauf = subprocess.run([sys.executable, str(hier / "gate_server.py")], env=umgebung, capture_output=True, text=True, timeout=15)
        code, fehler = lauf.returncode, lauf.stderr
    except subprocess.TimeoutExpired:
        code, fehler = None, "lief weiter"
    check("C ohne Tokens und ohne GATE_DEMO startet das Gate nicht", code not in (None, 0) and "GATE_DEMO" in fehler, f"{code} {fehler[-200:]}")
    tmp = Path(tempfile.mkdtemp(prefix="pruefer-c-"))
    proz = subprocess.Popen([sys.executable, str(hier / "gate_server.py")], env={**umgebung, "GATE_DEMO": "1", "GATE_DATEN": str(tmp)},
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        laeuft = False
        for _ in range(50):
            time.sleep(0.2)
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=1):
                    laeuft = True
                    break
            except OSError:
                if proz.poll() is not None:
                    break
        check("C mit GATE_DEMO=1 startet das Gate mit Demo-Tokens", laeuft, proz.stderr.read()[-300:] if proz.poll() is not None else "")
    finally:
        proz.terminate()
        proz.wait(timeout=10)
    technik = (hier / "docs" / "TECHNIK.md").read_text(encoding="utf-8")
    check("C TECHNIK.md grenzt das Bedrohungsmodell ab (eigener Benutzer, nur MCP)",
          "eigenen Unix-Benutzer" in technik and "nur über den MCP-Proxy" in technik, "")


def teste_d_deckel() -> None:
    import rules

    g = neues_gate()
    deckel = getattr(rules, "BUDGET_MAX_EUR", None)
    check("D Schema kennt einen Höchstwert für das Tagesbudget", isinstance(deckel, int) and 0 < deckel < 2**53, str(deckel))
    for i, wert in enumerate((10**30, 10**15, 100_000, (deckel or 10_000) + 1)):
        c, d = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": f"d-{i}",
                                           "idempotency_key": f"d-{i}", "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": wert}},
                                   jetzt_ts=T0 + i)
        check(f"D Tagesbudget {wert} wird abgelehnt (400)", c == 400, f"{c} {d.get('code') or d.get('error')}")
    c, d = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": "d-ok",
                                       "idempotency_key": "d-ok", "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": deckel or 10_000}},
                               jetzt_ts=T0 + 10)
    check("D Gegenprobe: genau der Höchstwert geht durch (202)", c == 202, f"{c} {d}")


def teste_e_flut() -> None:
    g = neues_gate()
    c, p = entwurf(g, "Flut-Ziel", "e-ziel")
    zeilen_vorher = len(g.lese_audit_log())
    for _ in range(300):  # Agent versucht 300-mal in derselben Sekunde selbst freizugeben
        g.entscheide_proposal(AGENT, p["proposal_id"], {"decision": "approve", "notiz": "x"}, jetzt_ts=T0 + 1)
    neu = len(g.lese_audit_log()) - zeilen_vorher
    check("E 300 Abweisungen in einer Sekunde schreiben höchstens 20 Zeilen", neu <= 20, f"{neu} Zeilen")
    groesse_vorher = g.audit_pfad.stat().st_size
    for i in range(50):
        c, d = entwurf(g, "x", "e" * 10_000 + str(i), T0 + 2)
    zuwachs = g.audit_pfad.stat().st_size - groesse_vorher
    check("E vorschlag_id mit 10.000 Zeichen wird abgelehnt (400)", c == 400, f"{c} {d}")
    check("E 50 solcher Anfragen machen das Log nicht groß (unter 50 kB)", zuwachs < 50_000, f"{zuwachs} Bytes")
    for name, vid in (("Steuerzeichen", "e-\x1b[31m"), ("Zeilenumbruch", "e-\nfalsch")):
        c, d = entwurf(g, "x", vid, T0 + 3)
        check(f"E vorschlag_id mit {name} wird abgelehnt (400)", c == 400, f"{c} {d}")
    c, d = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "cms.publish_page", "vorschlag_id": "e-idem",
                                       "idempotency_key": "k" * 500, "args": {"slug": "x", "titel": "T", "inhalt": "I"}}, jetzt_ts=T0 + 4)
    check("E idempotency_key mit 500 Zeichen wird abgelehnt (400)", c == 400, f"{c} {d}")
    erst = g.pruefe_audit_kette()
    voll = g.protokoll.kettenpruefungen_voll
    zweit = g.pruefe_audit_kette()
    check("E Kettenprüfung ohne neue Einträge liest das Log nicht noch einmal",
          voll is not None and g.protokoll.kettenpruefungen_voll == voll and erst == zweit, f"{voll} {g.protokoll.kettenpruefungen_voll}")
    g._log_audit(event="test.neu", status_code=200, akteur_rolle="system", akteur_id="t", details={}, jetzt_ts=T0 + 5)
    g.pruefe_audit_kette()
    check("E nach einem neuen Eintrag prüft sie wieder", voll is not None and g.protokoll.kettenpruefungen_voll == voll + 1)
    with g.audit_pfad.open("a", encoding="utf-8") as f:
        f.write('{"kaputt": true}\n')
    check("E eine fremd angehängte Zeile fällt trotz Merker auf", not g.pruefe_audit_kette()["gueltig"])


def _unerreichbar(baum) -> list[int]:
    import ast

    funde = []
    for knoten in ast.walk(baum):
        for feld in ("body", "orelse", "finalbody"):
            block = getattr(knoten, feld, None)
            if isinstance(block, list):
                for i, anw in enumerate(block[:-1]):
                    if isinstance(anw, (ast.Return, ast.Raise, ast.Continue, ast.Break)):
                        funde.append(block[i + 1].lineno)
    return funde


def teste_f_ci() -> None:
    import ast

    import mutationstest
    import testlauf

    hier = Path(__file__).resolve().parent
    ci = (hier / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    # Fund 11 (24.12.): die Liste kommt aus testlauf.py. Eine feste Liste hier hatte vier Reihen verpasst.
    ohne_browser = (*testlauf.REIHEN, "pruefe_modell.py", "wort_waechter.py", "testlauf.py --zahlen")
    fehlt = [d for d in ohne_browser if f"python {d}" not in ci]
    check("F jede Testreihe ohne Browser steht in ci.yml", not fehlt, ", ".join(fehlt))
    vergessen = {p.name for p in hier.glob("test_*.py")} - {"test_browser.py"} - set(testlauf.REIHEN)
    check("F jede Testdatei läuft in testlauf.py, dieselben Reihen im Mutationstest", not vergessen and mutationstest.REIHEN == testlauf.REIHEN,
          str(vergessen))
    zeile = [p.name for p in sorted(hier.glob("*.py")) if re.search(r'"node", "-e"' + r', (?!["\'])', p.read_text(encoding="utf-8"))]
    check("F kein Skript geht als „node -e“ auf die Befehlszeile, dort sind unter Windows nur 32.767 Zeichen erlaubt", not zeile, ", ".join(zeile))
    tot = {d: _unerreichbar(ast.parse((hier / d).read_text(encoding="utf-8"))) for d in ("gate_core.py", "gate_server.py", "rules.py", "handoff.py")}
    tot = {d: z for d, z in tot.items() if z}
    check("F kein unerreichbarer Code nach return oder raise", not tot, str(tot))


def teste_g_kleines() -> None:
    import socket
    import threading
    import time

    from gate_server import erstelle_server

    g = neues_gate()
    for i, seite in enumerate(("../impressum", "impressum", "entwurf/../impressum")):
        c, d = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "qa.mark_draft_links", "vorschlag_id": f"g-qa-{i}",
                                           "idempotency_key": f"g-qa-{i}", "args": {"page": seite}}, jetzt_ts=T0)
        check(f"G qa.mark_draft_links auf {seite!r} wird abgelehnt (400)", c == 400, f"{c} {d.get('outcome')}")
    c, d = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "qa.mark_draft_links", "vorschlag_id": "g-qa-ok",
                                       "idempotency_key": "g-qa-ok", "args": {"page": "entwurf/winter"}}, jetzt_ts=T0)
    check("G Gegenprobe: qa.mark_draft_links auf entwurf/winter geht durch", c in (200, 202), f"{c} {d}")

    # Sperre einer vorschlag_id gilt nur im eigenen Mandanten
    args = {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 90}
    c, p = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": "g-gleich",
                                       "idempotency_key": "g-a", "args": args}, jetzt_ts=T0 + 1)
    g.entscheide_proposal(REVIEWER, p["proposal_id"], {"decision": "reject", "notiz": "nein"}, jetzt_ts=T0 + 2)
    c_b, d_b = g.erstelle_proposal(AGENT, {"mandant_id": "bergwerk-sport", "tool_name": "google_ads.set_budget",
                                           "vorschlag_id": "g-gleich", "idempotency_key": "g-b",
                                           "args": {"campaign_id": "e-bike-sommer", "daily_budget_eur": 90}}, jetzt_ts=T0 + 3)
    check("G Ablehnung in Mandant A sperrt dieselbe vorschlag_id in Mandant B nicht", c_b == 202, f"{c_b} {d_b}")
    c_a, _ = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": "g-gleich",
                                         "idempotency_key": "g-a2", "args": {**args, "daily_budget_eur": 95}}, jetzt_ts=T0 + 4)
    check("G Gegenprobe: im eigenen Mandanten bleibt die ID gesperrt (403)", c_a == 403, str(c_a))

    # Zu kurze Anfrage hält keinen Thread fest
    server = erstelle_server(g, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        port = server.server_address[1]
        start = time.time()
        with socket.create_connection(("127.0.0.1", port), timeout=60) as sock:
            sock.sendall(f"POST /v1/proposals HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\n"
                         "Content-Length: 1000\r\n\r\n{\"a\":".encode())
            try:
                sock.recv(4096)
                while sock.recv(4096):
                    pass
            except OSError:
                pass
        dauer = time.time() - start
        check("G Server schließt eine zu kurze Anfrage nach höchstens 15 s", dauer <= 15, f"{dauer:.1f} s")
    finally:
        server.shutdown()
        server.server_close()


def teste_h_kette() -> None:
    import hashlib
    import json

    from handoff import audit_json

    g = neues_gate()
    for i in range(3):
        entwurf(g, f"Eintrag {i}", f"h-{i}", T0 + i)
    zeilen = [json.loads(z) for z in g.audit_pfad.read_text(encoding="utf-8").splitlines() if z.strip()]
    check("H Ausgangslage: Kette gültig", g.pruefe_audit_kette()["gueltig"])
    # Angreifer ohne Schlüssel: löscht den ersten Eintrag und rechnet Kette und Anker mit SHA-256 neu
    neu, prev = [], "GENESIS"
    for e in zeilen[1:]:
        e = {k: v for k, v in e.items() if k != "entry_hash"}
        e["prev_hash"] = prev
        e["entry_hash"] = hashlib.sha256(audit_json(e).encode("utf-8")).hexdigest()
        prev = e["entry_hash"]
        neu.append(e)
    g.audit_pfad.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in neu), encoding="utf-8")
    g.protokoll._anker_pfad.write_text(json.dumps({"letzter_hash": prev, "anzahl": len(neu)}), encoding="utf-8")
    ergebnis = g.pruefe_audit_kette()
    check("H gelöschter Eintrag mit neu gerechneter Kette fällt auf", ergebnis["gueltig"] is False, str(ergebnis))
    t = Path(tempfile.mkdtemp(prefix="pruefer-h-"))
    try:
        a = FreigabeGate(db_pfad=t / "a.sqlite", audit_pfad=t / "audit.jsonl", audit_secret="audit-schluessel-eins-1234")
        a._log_audit(event="test", status_code=200, akteur_rolle="system", akteur_id="t", details={}, jetzt_ts=T0)
        b = FreigabeGate(db_pfad=t / "a.sqlite", audit_pfad=t / "audit.jsonl", audit_secret="audit-schluessel-zwei-5678")
        check("H mit anderem Audit-Schlüssel ist die Kette ungültig", b.pruefe_audit_kette()["gueltig"] is False)
    except TypeError as e:
        check("H mit anderem Audit-Schlüssel ist die Kette ungültig", False, str(e))


def main() -> int:
    print("A: Sperre umgehbar")
    teste_a_sperre()
    print("B: Kennungen")
    teste_b_kennungen()
    print("C: Start ohne Demo-Tokens")
    teste_c_start()
    print("D: Deckel für Beträge")
    teste_d_deckel()
    print("E: Log nicht flutbar")
    teste_e_flut()
    print("F: CI und Mutationstest")
    teste_f_ci()
    print("G: Kleineres")
    teste_g_kleines()
    print("H: Audit-Kette mit Schlüssel")
    teste_h_kette()
    fehler = [n for n, ok in ergebnisse if not ok]
    print(f"\nErgebnis (Prüferfunde): {len(ergebnisse) - len(fehler)}/{len(ergebnisse)} Prüfungen bestanden.")
    return 1 if fehler else 0


if __name__ == "__main__":
    sys.exit(main())
