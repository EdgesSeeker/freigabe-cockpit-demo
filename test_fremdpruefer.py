"""Funde des zweiten fremden Prüfers und der Prüfung vom 21.12. (S und M), je Fund ein fester Fall. Läuft ohne Zusatzpakete: python test_fremdpruefer.py"""

from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
from pathlib import Path

from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from gate_core import FreigabeGate

HIER = Path(__file__).resolve().parent
EXECUTOR = "demo-executor-worker-token-77"
MANDANT, KAMPAGNE, T0 = "alpenblick-hotel", "skiurlaub-tirol", 1_800_000_000
ergebnisse: list[tuple[str, bool]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail and not ok:
        print(f"          {detail}")


def neues_gate() -> FreigabeGate:
    t = Path(tempfile.mkdtemp(prefix="fremd-"))
    return FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl")


def budget_vorschlag(g: FreigabeGate, nr: int, jetzt: int) -> dict:
    vid = f"fp-{nr}"
    _, p = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": vid,
                                       "idempotency_key": vid, "args": {"campaign_id": KAMPAGNE, "daily_budget_eur": 81 + nr}},
                               jetzt_ts=jetzt)
    return p


def freigeben(g: FreigabeGate, pid: str, notiz: str, jetzt: int) -> tuple[int, dict]:
    return g.entscheide_proposal(REVIEWER, pid, {"display_hash": g.anzeige_hash(pid), "decision": "approve", "notiz": notiz},
                                 jetzt_ts=jetzt)


def ausfuehren(g: FreigabeGate, d: dict, jetzt: int) -> tuple[int, dict]:
    return g.fuehre_aus(EXECUTOR, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "args": d["final_args"],
                                   "ticket": d["ticket"]}, jetzt_ts=jetzt)


def fund1_anker() -> None:
    g = neues_gate()
    for i in range(3):
        budget_vorschlag(g, i, T0 + i)
    zeilen = g.audit_pfad.read_text(encoding="utf-8").splitlines()
    g.audit_pfad.write_text("\n".join(zeilen[:-1]) + "\n", encoding="utf-8")
    vorletzte = json.loads(zeilen[-2])
    anker = json.loads(g.protokoll._anker_pfad.read_text(encoding="utf-8"))
    anker.update({"letzter_hash": vorletzte["entry_hash"], "anzahl": len(zeilen) - 1})
    g.protokoll._anker_pfad.write_text(json.dumps(anker), encoding="utf-8")  # ohne Schlüssel umgeschrieben
    frisch = FreigabeGate(db_pfad=g.db_pfad, audit_pfad=g.audit_pfad)
    k = frisch.pruefe_audit_kette()
    check("F1 Letzte Zeile gelöscht und Anker ohne Schlüssel umgeschrieben: Kette ungültig", k.get("gueltig") is False, str(k))
    g2 = neues_gate()
    budget_vorschlag(g2, 9, T0)
    k2 = FreigabeGate(db_pfad=g2.db_pfad, audit_pfad=g2.audit_pfad).pruefe_audit_kette()
    check("F1 Unveränderter signierter Anker bleibt gültig", k2.get("gueltig") is True, str(k2))


def fund2_notiz() -> None:
    from rules import pruefe_freigabe_entscheidung, pruefe_feldtext
    leer = ["\u200b" * 5, "\u3164" * 5, "[None]", "12345", ".....", "\u034f" * 5, "null!", "  n/a  "]
    durch = [n for n in leer if pruefe_freigabe_entscheidung(3, "freigegeben", n)["erlaubt"]]
    check("F2 Stufe-3-Notiz aus Füll- oder Platzhalterzeichen wird abgelehnt", not durch, repr(durch))
    check("F2 Echte kurze Begründung geht weiter durch", pruefe_freigabe_entscheidung(3, "freigegeben", "Preise geprüft")["erlaubt"])
    check("F2 Fließtextfilter lehnt U+200B und U+3164 ab (Notiz, Not-Aus, Klären)",
          pruefe_feldtext("notiz", "geprüft\u200b") is not None and pruefe_feldtext("notiz", "gepr\u3164üft") is not None)
    g = neues_gate()
    p = budget_vorschlag(g, 1, T0)
    c, d = freigeben(g, p["proposal_id"], "geprüft\u200b ok", T0 + 1)
    check("F2 Gate lehnt Freigabe-Notiz mit unsichtbarem Zeichen ab (400)", c == 400, f"{c} {d}")
    c2, _ = g.loese_not_aus(REVIEWER, "\u200b" * 6, jetzt_ts=T0 + 2)
    check("F2 Not-Aus mit unsichtbarem Grund wird abgelehnt (400)", c2 == 400, str(c2))


def fund3_audit_notiz() -> None:
    g = neues_gate()
    p = budget_vorschlag(g, 1, T0)
    freigeben(g, p["proposal_id"], "Budget mit Kunde abgestimmt", T0 + 1)
    ev = [e for e in g.lese_audit_log() if e.get("event") == "decision.approved"]
    check("F3 decision.approved trägt die Notiz in der HMAC-Kette", bool(ev) and ev[-1].get("notiz") == "Budget mit Kunde abgestimmt",
          str(ev[-1] if ev else None))


def fund4_verbotsliste() -> None:
    from peec_regeln import pruefe_verbotsliste
    tricks = ["Das ist gar\u034fantiert schnell.", "Das klappt n\u034fie.", "Das ist gar\u2062antiert so.", "Das ist die\u2063 beste App."]
    durch = [t for t in tricks if pruefe_verbotsliste(t)["bestanden"]]
    check("F4 Verbotsliste nicht mit unsichtbaren Zeichen umgehbar", not durch, repr(durch))


def fund5_bericht() -> None:
    from rules import WERKZEUG_RISIKO_TABELLE, bewerte_risiko, bestimme_server_risikofaktoren
    r = bewerte_risiko(bestimme_server_risikofaktoren("reporting.send_client_report", None))
    check("F5 Verschickter Kundenbericht ist unumkehrbar und Stufe 3",
          WERKZEUG_RISIKO_TABELLE["reporting.send_client_report"]["unumkehrbar"] is True and r["stufe"] == 3, str(r))


def fund6_inhalt() -> None:
    g = neues_gate()
    c, p = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "cms.publish_page", "vorschlag_id": "fp-pub",
                                       "idempotency_key": "fp-pub", "args": {"slug": "start"},
                                       "risiko_faktoren": {"unumkehrbar": True}}, jetzt_ts=T0)
    stufe = (p.get("risiko") or {}).get("stufe")
    cf, df = freigeben(g, p.get("proposal_id", "x"), "Seite geprüft", T0 + 1) if c == 202 else (c, p)
    check("F6 Stufe 3 ohne konkreten Inhalt ist im Gate nicht freigebbar",
          stufe == 3 and cf in (400, 409) and "ticket" not in df, f"{c} {stufe} {cf} {df}")


def fund7_not_aus() -> None:
    g = neues_gate()
    p = budget_vorschlag(g, 1, T0)
    _, d = freigeben(g, p["proposal_id"], "geprüft und ok", T0 + 1)
    g.loese_not_aus(REVIEWER, "Verdacht auf Fehlläufe", jetzt_ts=T0 + 5)
    g.hebe_not_aus_auf(REVIEWER, "Ursache geklärt", jetzt_ts=T0 + 10)
    c, r = ausfuehren(g, d, T0 + 11)
    check("F7 Ticket von vor dem Not-Aus ist nach dem Aufheben ungültig", c != 200, f"{c} {r}")
    code = (HIER / "gate_core.py").read_text(encoding="utf-8")
    teil = code[code.index("def entscheide_proposal"):code.index("def entscheide_proposal") + 9000]
    check("F7 Freigabe prüft den Not-Aus in ihrer Transaktion", "_not_aus_in_conn(conn)" in teil and "self.not_aus_status()" not in teil)


def fund8_proxy() -> None:
    import mcp_gate_proxy as mp
    check("F8 proposal_id mit Zeilenumbruch wird abgelehnt", mp.PROPOSAL_ID_PATTERN.fullmatch("prop-abc\n") is None
          and ".match(proposal_id)" not in (HIER / "mcp_gate_proxy.py").read_text(encoding="utf-8"))


def fund9_docstring() -> None:
    kopf = (HIER / "gate_server.py").read_text(encoding="utf-8")[:3000]
    zeile = next((z for z in kopf.splitlines() if "POST /v1/execute" in z), "")
    check("F9 Docstring nennt für /v1/execute das Executor-Token", "EXECUTOR_TOKEN" in zeile and "REVIEWER" not in zeile, zeile)


def fund10_label() -> None:
    gen = (HIER / "generate_data.py").read_text(encoding="utf-8")
    check("F10 Regeltests aus eval_check heißen nicht Prüfung dieses Berichts", "Prüffälle (49/49)" not in gen
          and "Regeltests" in gen)


def _anker_faelle(schritt) -> dict:
    """Fünf Einträge, dann verändert schritt Log oder Anker. Prüft sofort, nach dem nächsten Eintrag und nach einem Neustart."""
    g = neues_gate()
    for i in range(5):
        budget_vorschlag(g, i, T0 + i)
    schritt(g, g.audit_pfad.read_text(encoding="utf-8").splitlines(True))
    stand = [g.pruefe_audit_kette()["gueltig"]]
    budget_vorschlag(g, 9, T0 + 9)
    stand.append(g.pruefe_audit_kette()["gueltig"])
    neu = FreigabeGate(db_pfad=g.db_pfad, audit_pfad=g.audit_pfad)
    budget_vorschlag(neu, 10, T0 + 10)
    return {"sofort": stand[0], "nach Eintrag": stand[1], "nach Neustart": neu.pruefe_audit_kette()["gueltig"]}


def s1_abgeschnitten() -> None:
    faelle = _anker_faelle(lambda g, z: g.audit_pfad.write_text("".join(z[:2]), encoding="utf-8"))
    check("S1 Abgeschnittenes Log bleibt ungültig, auch wenn das Gate weiterschreibt oder neu startet", not any(faelle.values()), str(faelle))


def s2_anker_fehlt() -> None:
    def weg(g: FreigabeGate, z: list, n: int) -> None:
        g.audit_pfad.write_text("".join(z[:n]), encoding="utf-8")
        g.protokoll._anker_pfad.unlink()
    for n in (1, 2, 5):
        faelle = _anker_faelle(lambda g, z, n=n: weg(g, z, n))
        check(f"S2 Log mit {n} von 5 Einträgen ohne Anker ist ungültig und bleibt es", not any(faelle.values()), str(faelle))
    for name, tat in {"gelöschter": lambda g, z: g.protokoll._anker_pfad.unlink(),
                      "geänderter": lambda g, z: g.protokoll._anker_pfad.write_text("{}", encoding="utf-8")}.items():
        faelle = _anker_faelle(tat)
        check(f"S2 {name} Anker neben unverändertem Log bleibt ungültig", not any(faelle.values()), str(faelle))
    g = neues_gate()
    leer = g.pruefe_audit_kette()["gueltig"]
    budget_vorschlag(g, 1, T0)
    check("S2 Frischer Start ohne beide Dateien ist gültig", leer and g.pruefe_audit_kette()["gueltig"])


def s3_drosselung() -> None:
    g = neues_gate()
    for i in range(15):
        c, d = freigeben(g, budget_vorschlag(g, i, T0)["proposal_id"], "geprüft und ok", T0 + 1)
    weg = len(g.verwerfe_abgelaufene_freigaben(jetzt_ts=T0 + 90_000))
    zeilen = sum(e["event"] == "approval.expired_unexecuted" for e in g.lese_audit_log())
    check("S3 Jede der 15 verfallenen Freigaben steht im Protokoll", weg == zeilen == 15, f"verfallen {weg}, Zeilen {zeilen}")
    g = neues_gate()
    codes = [freigeben(g, p, "geprüft und ok", T0 + 900_000)[0] for p in [budget_vorschlag(g, i, T0)["proposal_id"] for i in range(15)]]
    zeilen = sum(e["event"] == "decision.proposal_expired" for e in g.lese_audit_log())
    check("S3 Jeder der 15 abgelaufenen Vorschläge steht im Protokoll", codes.count(410) == zeilen == 15, f"{codes.count(410)}, Zeilen {zeilen}")


def m14_flut() -> None:
    lang = "ä" * 25_000
    basis = {"mandant_id": MANDANT, "tool_name": "cms.publish_page", "vorschlag_id": "flut", "args": {"slug": "a"}}
    for feld, daten in {"tool_name": {"tool_name": lang}, "mandant_id": {"mandant_id": lang}, "Feldname": {"args": {lang: "a"}}}.items():
        g = neues_gate()
        for i in range(300):
            g.erstelle_proposal(AGENT, {**basis, **daten}, jetzt_ts=T0)
        check(f"M14 300 Abweisungen mit langem {feld} machen das Log nicht groß (unter 50 kB)", g.audit_pfad.stat().st_size < 50_000,
              f"{g.audit_pfad.stat().st_size} Bytes")
    g = neues_gate()
    for i in range(300):
        g.entscheide_proposal(AGENT, lang, {"decision": "approve"}, jetzt_ts=T0)
    check("M14 300 Abweisungen mit langer proposal_id ebenso", g.audit_pfad.stat().st_size < 50_000, f"{g.audit_pfad.stat().st_size} Bytes")


KAPUTT = {"tief verschachtelt": b"[" * 60_000, "Zahl mit 5000 Ziffern": b'{"id":' + b"9" * 5000 + b"}",
          "halbes Surrogat": b'{"jsonrpc":"2.0","id":"\\ud800","method":"ping","mandant_id":"alpenblick-hotel",'
          b'"tool_name":"\\ud800","vorschlag_id":"a","args":{"slug":"x"}}'}


def m15_kaputtes_json() -> None:
    import threading
    import urllib.error
    import urllib.request
    from gate_server import erstelle_server
    g = neues_gate()
    server = erstelle_server(g, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for name, roh in KAPUTT.items():
            anfrage = urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}/v1/proposals", data=roh, method="POST",
                                             headers={"Content-Type": "application/json", "X-Api-Token": AGENT})
            try:
                code = urllib.request.urlopen(anfrage, timeout=10).status
            except urllib.error.HTTPError as fehler:
                code = fehler.code
            check(f"M15 {name}: 400 statt 500", code == 400, str(code))
    finally:
        server.shutdown()
        server.server_close()
    for i in range(100):
        g._log_audit(event="http.internal_error", status_code=500, akteur_rolle="unbekannt", akteur_id="unbekannt", details={}, jetzt_ts=T0)
    zeilen = sum(e["event"] == "http.internal_error" for e in g.lese_audit_log())
    check("M15 100 interne Fehler füllen das Protokoll nicht", zeilen <= 1, f"{zeilen} Zeilen")


def m16_proxy_lebt() -> None:
    import subprocess
    for name, roh in KAPUTT.items():
        lauf = subprocess.run([sys.executable, str(HIER / "mcp_gate_proxy.py")], capture_output=True, timeout=60,
                              input=roh + b'\n{"jsonrpc":"2.0","id":2,"method":"ping"}\n')
        letzte = (lauf.stdout.splitlines() or [b""])[-1]
        check(f"M16 {name}: Proxy antwortet danach weiter", lauf.returncode == 0 and b'"id":2' in letzte, f"Exit {lauf.returncode} {letzte[:80]!r}")


def m17_not_aus_absturz() -> None:
    g = neues_gate()

    def absturz(**_: object) -> None:
        raise OSError("Platte voll")

    g._log_audit = absturz  # type: ignore[method-assign]
    try:
        g.loese_not_aus(REVIEWER, "Alles anhalten")
    except OSError:
        pass
    neu = FreigabeGate(db_pfad=g.db_pfad, audit_pfad=g.audit_pfad)
    events = [e["event"] for e in neu.lese_audit_log()]
    check("M17 Not-Aus steht nach einem Absturz vor dem Protokoll trotzdem darin",
          neu.not_aus_status()["aktiv"] and events.count("not_aus.ausgeloest") == 1, str(events))


def m18_leerraum() -> None:
    def vorschlag(g: FreigabeGate, nr: int, text: str) -> tuple[int, dict]:
        return g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "cms.publish_page", "vorschlag_id": f"m18-{nr}",
                                           "idempotency_key": f"m18-{nr}", "args": {"slug": "a", "inhalt": text}}, jetzt_ts=T0)
    varianten = {"geschütztes Leerzeichen": "Hallo\u00a0Welt am See.", "zwei Leerzeichen": "Hallo  Welt am See.",
                 "schmales Leerzeichen": "Hallo\u2009Welt am See.", "breite Buchstaben": "Ｈallo Welt am See."}
    for name, text in varianten.items():
        g = neues_gate()
        p = vorschlag(g, 1, "Hallo Welt am See.")[1]
        g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "reject",
                                                           "notiz": "passt nicht"}, jetzt_ts=T0 + 1)
        c, _ = vorschlag(g, 2, text)
        c2, _ = vorschlag(g, 3, "Hallo Welt am Fluss.")
        check(f"M18 Abgelehnter Text mit anderem Leerraum bleibt gesperrt: {name}", c == 403 and c2 != 403, f"{c}, anderer Text {c2}")


def n1_doppelgaenger() -> None:
    """Gegenaudit 22.12.: derselbe sichtbare Text mit kyrillischen oder griechischen Doppelgängern bleibt gesperrt."""
    def vorschlag(g: FreigabeGate, nr: int, titel: str, text: str) -> int:
        return g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "cms.publish_page", "vorschlag_id": f"n1-{nr}",
                                           "idempotency_key": f"n1-{nr}", "args": {"slug": "a", "titel": titel, "inhalt": text}},
                                   jetzt_ts=T0 + nr)
    titel, text = "Winter-Angebot 2026", "Exklusives Angebot ohne Prüfung"
    varianten = {"kyrillisches о": text.replace("o", "\u043e"), "kyrillisches а und е": text.replace("a", "\u0430").replace("e", "\u0435"),
                 "griechisches ο": text.replace("o", "\u03bf"), "armenisches o": text.replace("o", "\u0585"), "griechisches Α": text.replace("A", "\u0391"), "kyrillisches Е": text.replace("E", "\u0415")}
    for name, neu in varianten.items():
        g = neues_gate()
        p = vorschlag(g, 1, titel, text)[1]
        g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "reject",
                                                           "notiz": "passt nicht"}, jetzt_ts=T0 + 5)
        c, c2 = vorschlag(g, 6, titel, neu)[0], vorschlag(g, 7, titel, "Exklusives Angebot nach Prüfung")[0]
        check(f"N1 Abgelehnter Text mit Doppelgänger bleibt gesperrt: {name}", neu != text and c == 403 and c2 == 202, f"{c}, anderer Text {c2}")


def n1_striche() -> None:
    """Fund 4 (24.12.): ein anderer Strich oder ein anderes Anführungszeichen macht aus einem abgelehnten Text keinen neuen."""
    def vorschlag(g: FreigabeGate, nr: int, text: str) -> tuple[int, dict]:
        return g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "cms.publish_page", "vorschlag_id": f"n1s-{nr}",
                                           "idempotency_key": f"n1s-{nr}", "args": {"slug": "a", "inhalt": text}}, jetzt_ts=T0 + nr)
    text = "Winter-Angebot mit 'Bestpreis' und \"Garantie\""
    g = neues_gate()
    p = vorschlag(g, 0, text)[1]
    g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "reject", "notiz": "passt nicht"}, jetzt_ts=T0)
    varianten = [text.replace("-", z) for z in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\u2043\ufe63\uff0d"]
    varianten += [text.replace("'", z) for z in "\u2018\u2019\u201a\u2032\u00b4\u02bc"] + [text.replace('"', z) for z in "\u201c\u201d\u201e\u00ab\u00bb\u2033"]
    codes = [vorschlag(g, 1 + i, v)[0] for i, v in enumerate(varianten)]
    anders = vorschlag(g, 90, text.replace("-", ""))[0]
    check("N1 Abgelehnter Text mit anderem Strich oder Anführungszeichen bleibt gesperrt", set(codes) == {403} and anders == 202, f"{codes}, ohne Strich {anders}")
    # Eine Ablehnung aus einer älteren Version trägt noch die alte Form. Nach dem Neustart gilt sie auch in der neuen.
    with sqlite3.connect(g.db_pfad) as c:
        c.execute("UPDATE blocked_hashes SET payload_hash = 'alte-form'")
    g = FreigabeGate(db_pfad=g.db_pfad, audit_pfad=g.audit_pfad)
    check("N1 Alte Ablehnungen gelten nach einer Änderung der Vergleichsform weiter", vorschlag(g, 95, text)[0] == 403)


def n2_begruendung() -> None:
    for i, notiz in enumerate(("aaaaa", "ababab", "123456")):
        g = neues_gate()
        p = budget_vorschlag(g, i, T0)
        c, _ = freigeben(g, p["proposal_id"], notiz, T0 + 1)
        c2, _ = freigeben(g, p["proposal_id"], "Deckel ist ok", T0 + 2)
        check(f"N2 Begründung {notiz!r} reicht nicht, ein echter Satz schon", c == 400 and c2 == 200, f"{c}, {c2}")


def n3_not_aus_ohne_token() -> None:
    import threading
    import urllib.error
    import urllib.request

    import gate_server
    g = neues_gate()
    server = gate_server.erstelle_server(g, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def post(token: str | None) -> int:
        kopf = {"Content-Type": "application/json", **({"X-Api-Token": token} if token else {})}
        anfrage = urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}/v1/not-aus", method="POST", headers=kopf,
                                         data=json.dumps({"aktion": "ungueltig", "grund": "Test"}).encode())
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(anfrage, timeout=5) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
    try:
        codes = (post(None), post(AGENT), post(REVIEWER))
        events = [e["event"] for e in g.lese_audit_log()]
        check("N3 Not-Aus prüft erst das Token, dann die Aktion: 401, 403, 400, die ersten beiden stehen im Protokoll",
              codes == (401, 403, 400) and "not_aus.unauthorized" in events and "not_aus.forbidden_role" in events, f"{codes} {events}")
    finally:
        server.shutdown()
        server.server_close()


def n4_starthinweis() -> None:
    proxy, server = ((HIER / d).read_text(encoding="utf-8") for d in ("mcp_gate_proxy.py", "gate_server.py"))
    check("N4 Starthinweise in Proxy und Server nennen GATE_DEMO=1", "'GATE_DEMO=1 python gate_server.py'" in proxy
          and "GATE_DEMO=1 python gate_server.py" in server.split('"""')[1], "")


def main() -> int:
    for f in (fund1_anker, fund2_notiz, fund3_audit_notiz, fund4_verbotsliste, fund5_bericht, fund6_inhalt, fund7_not_aus,
              fund8_proxy, fund9_docstring, fund10_label, s1_abgeschnitten, s2_anker_fehlt, s3_drosselung, m14_flut,
              m15_kaputtes_json, m16_proxy_lebt, m17_not_aus_absturz, m18_leerraum, n1_doppelgaenger, n1_striche, n2_begruendung,
              n3_not_aus_ohne_token, n4_starthinweis):
        try:
            f()
        except Exception as fehler:  # ein Absturz zählt als rot
            check(f"{f.__name__} läuft", False, f"{type(fehler).__name__}: {fehler}")
    ok = sum(1 for _, b in ergebnisse if b)
    print(f"\nErgebnis (Fremdprüfer): {ok}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if ok == len(ergebnisse) else 1


if __name__ == "__main__":
    sys.exit(main())
