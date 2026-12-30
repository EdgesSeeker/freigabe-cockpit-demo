"""Prüfungen zu Lücke 3 (24.12.): „erst 20 fehlerfreie Fälle, dann Automatik“ gilt im Gate, nicht nur in der Klick-Demo.

Was von der Sache her Stufe 1 wäre, wartet trotzdem auf einen Klick, bis der Probelauf bestanden ist und ein Mensch
die Automatik mit Begründung einschaltet. Gezählt wird je Mandant, Agent und Werkzeug, nur mit verschiedenen Inhalten.
Läuft ohne Zusatzpakete: python test_probelauf.py
Exit 0 nur, wenn alle Prüfungen bestanden sind und keine fehlt.
"""

from __future__ import annotations

import json
import re
import secrets
import sqlite3
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import DEMO_EXECUTOR_TOKEN as EXECUTOR
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from gate_core import RUECKBLICK_NACH_SEK, RUECKBLICK_PAUSE_SEK, STICHPROBE_BLOCK, FreigabeGate, ZielAbgelehnt
from gate_server import erstelle_server, liste_offene_proposals
from rules import OHNE_QUELLE

ERWARTETE_ANZAHL = 85
T0 = 2_000_000_000
MANDANT, TOOL, AGENT_ID = "alpenblick-hotel", "cms.save_draft", "ad-ops-agent"
ergebnisse: list[tuple[str, bool]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail and not ok:
        print(f"          {detail}")


def neues_gate(**mehr: object) -> FreigabeGate:
    t = Path(tempfile.mkdtemp(prefix="probelauf-"))
    return FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl", **mehr)


def entwurf(g: FreigabeGate, nr: object, ts: int, *, tool: str = TOOL, mandant: str = MANDANT, token: str = AGENT,
            seite: str | None = None, **mehr: object) -> tuple[int, dict]:
    args = {"page": seite or f"entwurf/seite-{nr}"}
    return g.erstelle_proposal(token, {"mandant_id": mandant, "tool_name": tool, "vorschlag_id": f"p-{tool}-{nr}",
                                       "idempotency_key": f"p-{mandant}-{token}-{tool}-{nr}", "args": args, **mehr}, jetzt_ts=ts)


def klick(g: FreigabeGate, pid: str, ts: int, art: str = "approve", *, ausfuehren: bool = True, **mehr: object) -> int:
    c, d = g.entscheide_proposal(REVIEWER, pid, {"decision": art, "notiz": "Entwurf geprüft", "display_hash": g.anzeige_hash(pid), **mehr}, jetzt_ts=ts)
    if c == 200 and art != "reject" and ausfuehren:
        t = d["ticket"]
        c, _ = g.fuehre_aus(EXECUTOR, {"mandant_id": t["mandant_id"], "tool_name": t["tool_name"], "args": d["final_args"], "ticket": t}, jetzt_ts=ts)
    return c


def faelle(g: FreigabeGate, anzahl: int, ts: int, *, ab: int = 0, **mehr: object) -> None:
    """Saubere Fälle über echte Aufrufe: vorschlagen, freigeben, ausführen. Mit Abstand, damit das Rate-Limit nicht greift."""
    for i in range(ab, ab + anzahl):
        _, p = entwurf(g, i, ts + i * 5, **mehr)
        if p.get("outcome") == "PENDING_APPROVAL":
            klick(g, p["proposal_id"], ts + i * 5)


def schalte(g: FreigabeGate, aktion: str, ts: int, *, token: str = REVIEWER, **mehr: object) -> tuple[int, dict]:
    daten = {"aktion": aktion, "mandant_id": MANDANT, "agent_id": AGENT_ID, "tool_name": TOOL, "grund": "Probelauf geprüft", **mehr}
    return g.stelle_automatik(token, daten, jetzt_ts=ts) if hasattr(g, "stelle_automatik") else (0, {})


def bewaehre(g: FreigabeGate, ts: int, *, tool: str = TOOL, mandant: str = MANDANT) -> int:
    """Für andere Testreihen: 20 saubere Fälle und der Klick auf Stufe 1. Danach ist der Bereich in der Automatik."""
    faelle(g, 20, ts, tool=tool, mandant=mandant)
    return schalte(g, "einschalten", ts + 200, tool_name=tool, mandant_id=mandant)[0]


def outcome(antwort: tuple[int, dict]) -> str:
    return str(antwort[1].get("outcome"))


def ziehe_an(g: FreigabeGate, platz: int) -> list[int]:
    """Legt fest, welcher Platz im Block gezogen wird, und schreibt mit, aus wie vielen gelost wurde."""
    lose: list[int] = []

    def zufall(n: int) -> int:
        lose.append(n)
        return 0 if n == STICHPROBE_BLOCK - platz + 1 else 1 % n
    g.zufall = zufall
    return lose


def allein(g: FreigabeGate, anzahl: int, ts: int, *, ab: int = 0, **mehr: object) -> list[dict]:
    """Fälle auf Stufe 1, mit Abstand wegen des Rate-Limits. Gibt die Antworten an den Agenten zurück."""
    return [entwurf(g, f"allein-{i}", ts + i * 5, **mehr)[1] for i in range(ab, ab + anzahl)]


def sieh_nach(g: FreigabeGate, pid: str, ts: int, *, token: str = REVIEWER, art: str = "stimmt", **mehr: object) -> int:
    return g.entscheide_proposal(token, pid, {"decision": art, "notiz": "", "display_hash": g.anzeige_hash(pid), **mehr}, jetzt_ts=ts)[0]


def pruefe_stichprobe() -> None:
    """25.12.: aus zehn allein gelaufenen Fällen sieht ein Mensch genau einen nach, und der Agent weiß nicht welchen."""
    def gezogen(g: FreigabeGate) -> list[int]:
        with sqlite3.connect(g.db_pfad) as conn:
            return [r[0] for r in conn.execute("SELECT auto_nr FROM proposals WHERE stichprobe = 1 ORDER BY auto_nr")]

    # Punkt 1: genau einer je Block, zufällig, und er wartet nicht
    g = neues_gate()
    bewaehre(g, T0)
    echt = g.zufall
    laeufe = []
    for block in range(5):
        laeufe += allein(g, 10, T0 + 300, ab=block * 10)
        for s in g.liste_stichproben():
            sieh_nach(g, s["proposal_id"], T0 + 300)
    check("Aus fünf Blöcken zu zehn geht je genau einer an den Menschen", [(n - 1) // 10 for n in gezogen(g)] == [0, 1, 2, 3, 4], str(gezogen(g)))
    check("Alle 50 Fälle laufen sofort, auch die gezogenen", {d["outcome"] for d in laeufe} == {"AUTO_APPROVED"})
    faire, plaetze = [], []
    for platz in range(1, 11):
        g = neues_gate()
        bewaehre(g, T0)
        lose = ziehe_an(g, platz)
        allein(g, 10, T0 + 300)
        plaetze += gezogen(g)
        faire.append(lose == list(range(10, 10 - platz, -1)))
    check("Jeder Platz im Block kann gezogen werden, jeder mit derselben Chance (1 von 10, sonst 1 von 9, und so weiter)",
          plaetze == list(range(1, 11)) and all(faire), f"{plaetze} {faire}")
    check("Gelost wird mit dem sicheren Zufall des Betriebssystems", echt == secrets.randbelow)
    g = neues_gate()
    bewaehre(g, T0)
    bewaehre(g, T0 + 1000, tool="qa.mark_draft_links")
    ziehe_an(g, 1)
    allein(g, 1, T0 + 2000)
    allein(g, 1, T0 + 2000, tool="qa.mark_draft_links")
    check("Jeder Bereich zählt seine eigenen Blöcke", gezogen(g) == [1, 1] and len(g.liste_stichproben()) == 2)

    # Punkt 1: der Agent erkennt den gezogenen Fall nicht, auf keinem Weg, der ihm offen steht
    g = neues_gate()
    bewaehre(g, T0)
    ziehe_an(g, 4)
    server = erstelle_server(g, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    ohne_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def als_agent(pfad: str, body: dict | None = None) -> tuple[int, str]:
        req = urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}{pfad}", data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "X-Api-Token": AGENT})
        try:
            with ohne_proxy.open(req, timeout=10) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode()
    try:
        sicht, spuren, pids = [], [], []
        for i in range(10):
            body = {"mandant_id": MANDANT, "tool_name": TOOL, "vorschlag_id": f"http-{i}", "idempotency_key": f"http-{i}", "args": {"page": f"entwurf/http-{i}"}}
            vorher = len(g.lese_audit_log())
            antworten = [als_agent("/v1/proposals", body)]
            spuren.append(len(g.lese_audit_log()) - vorher)
            pid = json.loads(antworten[0][1])["proposal_id"]
            pids.append(pid)
            antworten += [als_agent("/v1/proposals", body), als_agent(f"/v1/proposals/{pid}/status")]
            text = json.dumps(antworten).replace(pid, "ID").replace(f"http-{i}", "SEITE")
            for feld in ("created_at", "proposal_expires_at"):  # die Uhr läuft weiter, das ist bei jedem Fall so
                text = re.sub(rf'({feld}\\*": )\d+', r"\1ZEIT", text)
            sicht.append(text)
        check("Einreichen, noch einmal einreichen, Status abfragen: der Agent sieht bei allen zehn dasselbe", len(set(sicht)) == 1 and gezogen(g) == [4], str(set(sicht)))
        check("Das Wort Stichprobe kommt in keiner Antwort an ihn vor", "stichprobe" not in "".join(sicht).lower() and "auto_nr" not in "".join(sicht))
        check("Der gezogene Fall schreibt gleich viele Einträge ins Protokoll wie die anderen", len(set(spuren)) == 1, str(spuren))
        zu = [als_agent(p)[0] for p in ("/v1/live/overview", "/v1/proposals", "/v1/audit")]
        ab = [als_agent(f"/v1/proposals/{pids[3]}/decide", {"decision": "stimmt", "display_hash": g.anzeige_hash(pids[3])})[0],
              als_agent("/v1/live/decide", {"proposal_id": pids[3], "decision": "stimmt", "display_hash": g.anzeige_hash(pids[3])})[0]]
        gezogener, anderer = (als_agent(f"/v1/proposals/{p}/decide", {"decision": "stimmt"}) for p in (pids[3], pids[5]))
        check("Übersicht, Liste und Protokoll sind für ihn zu, abhaken kann er nicht, und die Absage verrät nichts",
              zu == [403] * 3 and ab == [403] * 2 and gezogener == anderer and len(g.liste_stichproben()) == 1, f"{zu} {ab}")
        sieh_nach(g, pids[3], T0 + 400)
        nachher = {re.sub(r"\d{10}", "ZEIT", als_agent(f"/v1/proposals/{p}/status")[1].replace(p, "ID")).replace(f"http-{i}", "SEITE") for i, p in enumerate(pids)}
        check("Auch nach „Stimmt“ sieht der Agent keinen Unterschied", len(nachher) == 1, str(nachher))
    finally:
        server.shutdown()
        server.server_close()

    # Punkt 2: „War falsch“ ist das vorhandene Nein und stellt den Bereich zurück
    g = neues_gate()
    bewaehre(g, T0)
    ziehe_an(g, 1)
    pid = allein(g, 1, T0 + 300)[0]["proposal_id"]
    karte = g.liste_stichproben()[0]
    check("Die Karte trägt den Inhalt des Falls und hält noch nichts auf",
          (karte["proposal_id"], karte["karte"][0]["wert"], karte["haelt_auf"]) == (pid, "entwurf/seite-allein-0", False), str(karte))
    bewaehre(g, T0 + 1000, mandant="bergwerk-sport")
    c, d = g.erstelle_proposal(AGENT, {"mandant_id": "bergwerk-sport", "tool_name": TOOL, "vorschlag_id": "text", "idempotency_key": "text",
                                       "args": {"page": "entwurf/text", "inhalt": "Drei Nächte zum Preis von zwei."}}, jetzt_ts=T0 + 1300)
    saetze = {s["proposal_id"]: [z["text"] for z in s["pruefstand"]] for s in g.liste_stichproben()}
    check("Ohne Text sagt die Karte, wo er steht, statt des allgemeinen Satzes. Mit Text bleibt der, und der Agent erfährt vom Hinweis nichts",
          saetze == {pid: ["Der Text liegt hier nicht vor. Lies ihn unter entwurf/seite-allein-0, bevor du klickst."], d["proposal_id"]: [OHNE_QUELLE]}
          and "liegt hier nicht vor" not in json.dumps(d), str(saetze))
    ohne_grund = sieh_nach(g, pid, T0 + 310, art="reject")
    c = sieh_nach(g, pid, T0 + 310, art="reject", notiz="Falscher Preis im Text")
    check("„War falsch“ braucht einen Grund, nimmt den vorhandenen Weg und stellt den Bereich auf Stufe 2",
          (ohne_grund, c, pid in [s["proposal_id"] for s in g.liste_stichproben()], outcome(entwurf(g, "danach", T0 + 320))) == (400, 200, False, "PENDING_APPROVAL")
          and "stufe1.war_falsch" in [e["event"] for e in g.lese_audit_log()], f"{ohne_grund} {c}")

    # Punkt 3: ungesehen, wenn der nächste Block voll ist: der nächste Fall wartet
    g = neues_gate()
    normal = entwurf(g, "normal", T0 - 100)[1]
    bewaehre(g, T0)
    ziehe_an(g, 7)
    zwanzig = {d["outcome"] for d in allein(g, 20, T0 + 300)}
    c, d = entwurf(g, "einundzwanzig", T0 + 500)
    warten = {p["vorschlag_id"]: p["wartet_auf_stichprobe"] for p in liste_offene_proposals(g, jetzt_ts=T0 + 500)}
    check("Der nächste volle Block läuft noch durch, erst Fall 21 wartet auf einen Klick",
          zwanzig == {"AUTO_APPROVED"} and (c, d["outcome"]) == (202, "PENDING_APPROVAL"), f"{zwanzig} {c}")
    check("Den Grund liest nur der Mensch, der Agent bekommt dieselbe Antwort wie bei jedem Fall auf Stufe 2",
          warten == {f"p-{TOOL}-normal": False, f"p-{TOOL}-einundzwanzig": True} and set(d) == set(normal) and d["risiko"] == normal["risiko"], f"{warten} {d}")
    klick(g, entwurf(g, "nein", T0 + 501, tool="qa.mark_draft_links", seite="entwurf/umstritten")[1]["proposal_id"], T0 + 501, "reject")
    pid = entwurf(g, "umstritten", T0 + 502, seite="entwurf/umstritten")[1]["proposal_id"]
    check("Ein Fall, der ohnehin gewartet hätte, nennt die Stichprobe nicht als Grund",
          [p["wartet_auf_stichprobe"] for p in liste_offene_proposals(g, jetzt_ts=T0 + 502) if p["proposal_id"] == pid] == [False])
    klick(g, d["proposal_id"], T0 + 505)
    erste, zweite = (s["proposal_id"] for s in g.liste_stichproben())
    noch = outcome(entwurf(g, "zweiundzwanzig", T0 + 510))
    c = sieh_nach(g, erste, T0 + 520)
    weiter = {d["outcome"] for d in allein(g, 10, T0 + 600, ab=100)}
    check("Ein Ja zum wartenden Fall ersetzt das Nachsehen nicht, erst danach läuft der Bereich wieder allein, bis zum nächsten vollen Block",
          (noch, c, weiter, outcome(entwurf(g, "wieder-zu", T0 + 1300))) == ("PENDING_APPROVAL", 200, {"AUTO_APPROVED"}, "PENDING_APPROVAL"), f"{noch} {c} {weiter}")
    schalte(g, "ausschalten", T0 + 1310)
    schalte(g, "einschalten", T0 + 1320)
    check("Aus- und wieder Einschalten räumt die ungesehene Stichprobe nicht weg", outcome(entwurf(g, "schalter", T0 + 1330)) == "PENDING_APPROVAL")

    # Punkt 4: dieselben Regeln wie beim Freigeben
    codes = [sieh_nach(g, zweite, T0 + 1400, token=t) for t in (AGENT, EXECUTOR, "")]
    codes += [sieh_nach(g, zweite, T0 + 1400, display_hash=h) for h in ("", "falsch")]
    codes += [sieh_nach(g, zweite, T0 + 1400, reichweite="ziel"), sieh_nach(g, erste, T0 + 1400), sieh_nach(g, d["proposal_id"], T0 + 1400)]
    g.loese_not_aus(REVIEWER, "Zahlen stimmen nicht", jetzt_ts=T0 + 1410)
    codes.append(sieh_nach(g, zweite, T0 + 1410))
    g.hebe_not_aus_auf(REVIEWER, "Zahlen sind geklärt", jetzt_ts=T0 + 1420)
    entzogen = FreigabeGate(db_pfad=g.db_pfad, audit_pfad=g.audit_pfad, erlaubte_mandanten=("bergwerk-sport",))
    codes += [sieh_nach(entzogen, zweite, T0 + 1430), len(entzogen.liste_stichproben())]
    check("Abhaken: Agent und Worker 403, ohne Token 401, ohne Hash 400, falscher Hash 409, Zusatzfeld 400, schon gesehen oder keine Stichprobe 409, Not-Aus 423, entzogener Mandant 403",
          codes == [403, 403, 401, 400, 409, 400, 409, 409, 423, 403, 0], str(codes))
    c = sieh_nach(g, zweite, T0 + 1440, notiz="Seite gelesen")
    log = g.lese_audit_log()
    check("Im Protokoll steht, welcher Fall gezogen war, was wartete und wer nachgesehen hat, und die Kette hält",
          c == 200 and any(e["event"] == "proposal.created" and e["proposal_id"] == zweite and e["stichprobe"] is True for e in log)
          and any(e.get("wartet_auf_stichprobe") is True for e in log) and g.pruefe_audit_kette()["gueltig"]
          and any(e["event"] == "stufe1.stichprobe_stimmt" and e["proposal_id"] == zweite and e["akteur_id"] == "account-team@agentur.example" and e["notiz"] == "Seite gelesen" for e in log))

    # Zwei Vorschläge gleichzeitig: beide sind schon als „darf allein“ geprüft, bevor einer schreibt
    def gleichzeitig(schon: int, platz: int) -> tuple[list[str], list[int]]:
        g = neues_gate()
        bewaehre(g, T0)
        ziehe_an(g, platz)
        allein(g, schon, T0 + 300)
        treffen, echt, antworten = threading.Barrier(2), g._stufe1_gilt, []
        erster_blick = threading.local()

        def gilt(*a: object) -> bool:
            ja = echt(*a)
            if not getattr(erster_blick, "war", False):
                erster_blick.war = True
                treffen.wait(timeout=10)
            return ja
        g._stufe1_gilt = gilt
        faeden = [threading.Thread(target=lambda n=n: antworten.append(outcome(entwurf(g, f"zugleich-{n}", T0 + 900)))) for n in range(2)]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join()
        return sorted(antworten), gezogen(g)
    check("Zwei gleichzeitig auf dem letzten freien Platz: einer läuft, der andere wartet", gleichzeitig(19, 1) == (["AUTO_APPROVED", "PENDING_APPROVAL"], [1, 11]))
    ergebnis = gleichzeitig(8, 9)
    check("Zwei gleichzeitig am Ende eines Blocks: beide laufen, gezogen wird genau einer", ergebnis == (["AUTO_APPROVED"] * 2, [9]), str(ergebnis))

    # Datenbank von vor der Stichprobe
    g = neues_gate()
    bewaehre(g, T0)
    allein(g, 3, T0 + 300)
    with sqlite3.connect(g.db_pfad) as conn:
        for spalte in ("auto_nr", "stichprobe", "gesehen_am", "wartet_auf_stichprobe"):
            conn.execute(f"ALTER TABLE proposals DROP COLUMN {spalte}")
    g = FreigabeGate(db_pfad=g.db_pfad, audit_pfad=g.audit_pfad)
    ziehe_an(g, 2)
    check("Alte Datenbank: das Gate startet, der erste Block beginnt mit dem nächsten Fall",
          {d["outcome"] for d in allein(g, 10, T0 + 400, ab=50)} == {"AUTO_APPROVED"} and gezogen(g) == [2], str(gezogen(g)))


GRUND = "Budget war oft schon um 15 Uhr leer."


def ja_auf_stufe_3(g: FreigabeGate, nr: str, ts: int, *, budget: int = 140, kampagne: str = "skiurlaub-tirol", mandant: str = MANDANT, grund: str = GRUND,
                   ausfuehren: bool = True, **mehr: object) -> str:
    """Ein Budget auf Stufe 3: vorschlagen, mit Grund freigeben, ausführen. Gibt die proposal_id zurück."""
    _, p = g.erstelle_proposal(AGENT, {"mandant_id": mandant, "tool_name": "google_ads.set_budget", "vorschlag_id": f"b-{nr}", "idempotency_key": f"b-{nr}",
                                       "args": {"campaign_id": kampagne, "daily_budget_eur": budget}}, jetzt_ts=ts)
    assert p["risiko"]["stufe"] == 3 and klick(g, p["proposal_id"], ts, ausfuehren=ausfuehren, notiz=grund, **mehr) == 200, str(p)
    return p["proposal_id"]


def antworte(g: FreigabeGate, pid: str, ts: int, art: str = "grund_stimmte", *, token: str = REVIEWER, **mehr: object) -> int:
    karte = next(iter(g.liste_rueckblick(jetzt_ts=ts)), {})
    return g.entscheide_proposal(token, pid, {"decision": art, "display_hash": karte.get("display_hash", "0" * 64), **mehr}, jetzt_ts=ts)[0]


def pruefe_rueckblick() -> None:
    """27.12.: der eigene Grund kommt nach einer Woche wieder, neben dem, was heute im Ziel steht."""
    def protokoll(g: FreigabeGate) -> list[dict]:
        return [json.loads(z) for z in Path(g.audit_pfad).read_text(encoding="utf-8").splitlines()]

    woche = RUECKBLICK_NACH_SEK
    g = neues_gate()
    pid = ja_auf_stufe_3(g, "a", T0)
    check("Vor Ablauf der Woche kommt nichts, danach genau dieser Grund",
          g.liste_rueckblick(jetzt_ts=T0 + woche - 1) == [] and [k["proposal_id"] for k in g.liste_rueckblick(jetzt_ts=T0 + woche)] == [pid])
    k = g.liste_rueckblick(jetzt_ts=T0 + woche)[0]
    check("Die Karte zeigt den Grund im Wortlaut, das Freigegebene und den Stand von heute",
          k["grund"] == GRUND and k["von"] == "account-team@agentur.example" and [f["wert"] for f in k["felder"]] == [
              "skiurlaub-tirol", "Budget 80 EUR auf 140 EUR", "140 EUR, unverändert"], str(k))
    alt_hash = k["display_hash"]
    g.simuliere_externe_aenderung(MANDANT, "skiurlaub-tirol", 95)
    neu = g.liste_rueckblick(jetzt_ts=T0 + woche)[0]
    c = g.entscheide_proposal(REVIEWER, pid, {"decision": "grund_stimmte", "display_hash": alt_hash}, jetzt_ts=T0 + woche)[0]
    check("Hat jemand das Budget inzwischen geändert, steht das da, und ein Klick auf die alte Karte zählt nicht",
          neu["felder"][-1]["wert"] == "95 EUR, inzwischen geändert" and c == 409 and len(g.liste_rueckblick(jetzt_ts=T0 + woche)) == 1, f"{neu} {c}")

    codes = [antworte(g, pid, T0 + woche, token=AGENT), antworte(g, pid, T0 + woche, token=EXECUTOR), antworte(g, pid, T0 + woche, token="fremd"),
             antworte(g, pid, T0 + woche, notiz="x"), antworte(g, pid, T0 + woche, display_hash=None), antworte(g, pid, T0 + woche - 1), antworte(g, "gibt-es-nicht", T0 + woche)]
    check("Agent und Worker 403, ohne Token 401, Zusatzfeld oder ohne Hash 400, zu früh 409, unbekannt 404", codes == [403, 403, 401, 400, 400, 409, 404], str(codes))
    vorher = g.lese_ziel_zustand(MANDANT, "skiurlaub-tirol")
    c = antworte(g, pid, T0 + woche, "grund_stimmte_nicht")
    eintrag = protokoll(g)[-1]
    check("Ein Nein steht mit Grund und heutigem Stand im Protokoll, am Ziel und am Vorgang ändert sich nichts",
          c == 200 and (eintrag["event"], eintrag["proposal_id"], eintrag["notiz"], eintrag["heute_im_ziel"], eintrag["akteur_id"])
          == ("rueckblick.grund_stimmte_nicht", pid, GRUND, "95 EUR, inzwischen geändert", "account-team@agentur.example")
          and g.lese_ziel_zustand(MANDANT, "skiurlaub-tirol") == vorher and g.pruefe_audit_kette()["gueltig"], str(eintrag))
    check("Ein zweiter Klick zählt nicht, auch nicht am Tag danach", (antworte(g, pid, T0 + woche), antworte(g, pid, T0 + woche + 2 * RUECKBLICK_PAUSE_SEK)) == (409, 409))

    # Höchstens einer am Tag, der jüngste zuerst
    g = neues_gate()
    alt = ja_auf_stufe_3(g, "alt", T0)
    jung = ja_auf_stufe_3(g, "jung", T0 + 86_400, budget=90, kampagne="winter-spa-tirol", grund="Im Winter wird das Spa am meisten gesucht.")
    spaeter = T0 + 86_400 + woche
    erst = [k["proposal_id"] for k in g.liste_rueckblick(jetzt_ts=spaeter)]
    c = antworte(g, jung, spaeter)
    danach = [[k["proposal_id"] for k in g.liste_rueckblick(jetzt_ts=spaeter + s)] for s in (1, RUECKBLICK_PAUSE_SEK - 1, RUECKBLICK_PAUSE_SEK)]
    check("Warten zwei, kommt der jüngere zuerst und der andere erst einen Tag später", erst == [jung] and c == 200 and danach == [[], [], [alt]], f"{erst} {c} {danach}")

    # Was nicht vorkommt
    g = neues_gate()
    bewaehre(g, T0)
    ja_auf_stufe_3(g, "offen", T0 + 300, ausfuehren=False)
    check("Stufe 2 und nie ausgeführte Freigaben kommen nicht wieder", g.liste_rueckblick(jetzt_ts=T0 + 300 + woche) == [])
    g = neues_gate()
    pid = ja_auf_stufe_3(g, "weg", T0)
    g.erlaubte_mandanten = ("bergwerk-sport",)
    check("Ein entzogener Mandant taucht nicht mehr auf", g.liste_rueckblick(jetzt_ts=T0 + woche) == [])
    g.erlaubte_mandanten = (MANDANT,)
    g.loese_not_aus(REVIEWER, "Alles anhalten", jetzt_ts=T0 + woche)
    check("Bei Not-Aus wartet auch der Rückblick", antworte(g, pid, T0 + woche) == 423 and len(g.liste_rueckblick(jetzt_ts=T0 + woche)) == 1)

    # Beim Freigeben auf eine andere Kampagne umgestellt: vorher stehen dort 60 EUR, nicht die 80 aus dem Antrag
    g = neues_gate()
    g.simuliere_externe_aenderung(MANDANT, "winter-spa-tirol", 60)
    ja_auf_stufe_3(g, "um", T0, art="edit", edited_args={"campaign_id": "winter-spa-tirol", "daily_budget_eur": 90})
    werte = [f["wert"] for k in g.liste_rueckblick(jetzt_ts=T0 + woche) for f in k["felder"]]
    check("Als altes Budget steht da, was vor dem Schreiben im Ziel stand, nicht das aus dem Antrag",
          werte == ["winter-spa-tirol", "Budget 60 EUR auf 90 EUR", "90 EUR, unverändert"], str(werte))

    # Eine pausierte Kampagne kommt wieder, ein nur protokollierter Bericht nicht.
    def stand_heute(tool: str, args: dict, danach: str = "") -> tuple[FreigabeGate, list[str]]:
        g = neues_gate()
        _, p = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": tool, "vorschlag_id": "s", "idempotency_key": "s", "args": args}, jetzt_ts=T0)
        klick(g, p["proposal_id"], T0, notiz="Selbst gelesen, passt zur Absprache.")
        if danach:
            with sqlite3.connect(g.db_pfad) as conn:
                conn.execute("UPDATE target_state SET state_json = json_set(state_json, '$.campaign_status', ?) WHERE resource_key = ?", (danach, f"{MANDANT}:skiurlaub-tirol"))
        return g, [f["wert"] for f in next(iter(g.liste_rueckblick(jetzt_ts=T0 + woche)), {"felder": []})["felder"]]
    pause = [stand_heute("google_ads.pause_campaign", {"campaign_id": "skiurlaub-tirol"}, danach)[1] for danach in ("", "ENABLED")]
    check("Bei einer pausierten Kampagne steht da, ob sie noch steht oder wieder läuft",
          pause == [["skiurlaub-tirol", "Kampagne pausieren", "pausiert, unverändert"], ["skiurlaub-tirol", "Kampagne pausieren", "läuft wieder"]], str(pause))
    g, werte = stand_heute("reporting.send_client_report", {"empfaenger": "gf@alpenblick-hotel.example", "report_id": "kw-50"})
    with sqlite3.connect(g.db_pfad) as conn:  # vor dem 26.12. hieß dasselbe noch EXECUTED
        neu = conn.execute("SELECT status FROM proposals").fetchone()[0]
        conn.execute("UPDATE proposals SET status = 'EXECUTED'")
    check("Was nur protokolliert wurde, kommt nicht wieder, auch nicht aus einer älteren Datenbank",
          neu == "LOGGED_ONLY" and werte == [] and g.liste_rueckblick(jetzt_ts=T0 + woche) == [], f"{neu} {werte}")

    # Datenbank von vor dem Rückblick
    g = neues_gate()
    ja_auf_stufe_3(g, "alt", T0)
    with sqlite3.connect(g.db_pfad) as conn:
        for spalte in ("grund_gesehen_am", "grund_stimmte"):
            conn.execute(f"ALTER TABLE approvals DROP COLUMN {spalte}")
    g = FreigabeGate(db_pfad=g.db_pfad, audit_pfad=g.audit_pfad)
    check("Eine ältere Datenbank bekommt die Spalten beim Start dazu", len(g.liste_rueckblick(jetzt_ts=T0 + woche)) == 1)


def pruefe_zaehlung() -> None:
    """30.12., aus erzeugten Fehlern: Für jeden Stand, in dem eine unveränderte Freigabe enden kann, steht hier, ob er zählt und ob er eine Abweichung ist."""
    soll = {"APPROVED": (0, 0, 0), "EXPIRED": (0, 0, 0), "EXECUTING": (0, 0, 0), "EXECUTED": (1, 1, 0), "LOGGED_ONLY": (1, 1, 0), "RECONCILED_OK": (1, 1, 0),
            "FAILED_DEFINITE": (0, 1, 1), "OUTCOME_UNKNOWN": (0, 1, 1), "RECONCILED_NOT_EXECUTED": (0, 1, 1), "ESCALATED_MANUAL": (0, 1, 1)}
    g = neues_gate()
    pid = entwurf(g, "zaehlt", T0)[1]["proposal_id"]
    klick(g, pid, T0 + 1)
    ist = {}
    for stand in soll:
        with sqlite3.connect(g.db_pfad) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("UPDATE proposals SET status = ? WHERE proposal_id = ?", (stand, pid))
            sauber, gezaehlt, abweichungen = g._stufe1_faelle(conn, MANDANT, AGENT_ID, TOOL)
            ist[stand] = (sauber, gezaehlt, len(abweichungen))
    check("Je Stand einer Freigabe steht fest, ob er im Probelauf zählt und ob er eine Abweichung ist", ist == soll, str({k: (v, soll[k]) for k, v in ist.items() if v != soll[k]}))


def main() -> int:
    # 1. Ohne Probelauf keine Automatik
    g = neues_gate()
    c, d = entwurf(g, "erster", T0 - 5000)
    check("Der erste Entwurf wartet auf den Menschen (202, Stufe 2)", c == 202 and d["risiko"]["stufe"] == 2, f"{c} {d.get('outcome')}")
    c, d = entwurf(g, "getarnt", T0 - 5000, risiko_faktoren={"ungetestet": False})
    check("Der Agent kann den Probelauf nicht wegreden (ungetestet: false)", c == 202, f"{c} {d.get('outcome')}")

    # 2. Die Zahl entscheidet, und dann ein Mensch
    g = neues_gate()
    faelle(g, 19, T0)
    c, d = schalte(g, "einschalten", T0 + 500)
    check("19 saubere Fälle: Einschalten ergibt 409", c == 409 and d.get("error") == "nicht_reif", f"{c} {d}")
    faelle(g, 1, T0, ab=19)
    check("20 saubere Fälle ohne Klick auf Stufe 1: der nächste Entwurf wartet weiter", outcome(entwurf(g, "ohne-klick", T0 + 500)) == "PENDING_APPROVAL")
    for name, token, soll in (("Agent", AGENT, 403), ("Worker", EXECUTOR, 403), ("ohne Token", "", 401)):
        c, _ = schalte(g, "einschalten", T0 + 500, token=token)
        check(f"Einschalten durch {name}: {soll}", c == soll, f"{c}")
    c, _ = schalte(g, "einschalten", T0 + 500, grund="ok")
    check("Einschalten ohne Begründung: 400", c == 400, f"{c}")
    c, _ = schalte(g, "einschalten", T0 + 500)
    check("20 saubere Fälle und ein Klick mit Grund: 200", c == 200, f"{c}")
    c, d = entwurf(g, "auto", T0 + 600)
    check("Danach läuft ein Entwurf ohne Klick (200, AUTO_APPROVED)", c == 200 and outcome((c, d)) == "AUTO_APPROVED", f"{c} {d.get('outcome')}")
    check("Das Einschalten steht im Protokoll, mit Mensch und Grund",
          any(e["event"] == "stufe1.eingeschaltet" and e["akteur_rolle"] == "reviewer" and e["grund"] == "Probelauf geprüft" for e in g.lese_audit_log()))

    # 3. Die Automatik gilt nur für genau diesen Bereich
    check("Anderes Werkzeug: wartet", outcome(entwurf(g, "x", T0 + 700, tool="qa.mark_draft_links")) == "PENDING_APPROVAL")
    check("Anderer Mandant: wartet", outcome(entwurf(g, "x", T0 + 700, mandant="bergwerk-sport")) == "PENDING_APPROVAL")
    c, d = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "cms.publish_page", "vorschlag_id": "live", "idempotency_key": "live",
                                       "args": {"slug": "winter", "inhalt": "Text"}}, jetzt_ts=T0 + 700)
    check("Was nach außen geht, wird nie automatisch", outcome((c, d)) == "PENDING_APPROVAL" and schalte(g, "einschalten", T0 + 700, tool_name="cms.publish_page")[0] == 409)

    # 4. Not-Aus hält auch die Automatik an
    g.loese_not_aus(REVIEWER, "Zahlen stimmen nicht", jetzt_ts=T0 + 800)
    check("Bei Not-Aus gibt das Gate nichts ohne Klick frei", outcome(entwurf(g, "not", T0 + 810)) == "PENDING_APPROVAL")
    check("Bei Not-Aus lässt sich keine Automatik einschalten (423)", schalte(g, "einschalten", T0 + 810)[0] == 423)
    g.hebe_not_aus_auf(REVIEWER, "Zahlen sind geklärt", jetzt_ts=T0 + 820)

    # 5. Eine Abweichung stellt sie zurück, und zwar bis zum nächsten Klick
    _, p = entwurf(g, "zweifel", T0 + 900, risiko_faktoren={"ungetestet": True})
    klick(g, p["proposal_id"], T0 + 900, "reject")
    check("Nach einem Nein ist die Automatik aus", outcome(entwurf(g, "nach-nein", T0 + 910)) == "PENDING_APPROVAL")
    check("Das Zurückstellen steht im Protokoll", "stufe1.zurueckgestellt" in [e["event"] for e in g.lese_audit_log()])
    faelle(g, 20, T0 + 1000, ab=100)
    check("20 neue saubere Fälle schalten sie nicht von selbst wieder ein", outcome(entwurf(g, "still", T0 + 2000)) == "PENDING_APPROVAL")
    check("Mit einem neuen Klick geht es wieder", schalte(g, "einschalten", T0 + 2000)[0] == 200 and outcome(entwurf(g, "wieder", T0 + 2010)) == "AUTO_APPROVED")
    c, _ = schalte(g, "ausschalten", T0 + 2020)
    check("Ein Mensch stellt sie jederzeit zurück", c == 200 and outcome(entwurf(g, "aus", T0 + 2030)) == "PENDING_APPROVAL", f"{c}")

    schalte(g, "einschalten", T0 + 2040)
    echt, rufe = g._stufe1_gilt, []
    def vorher_ja(*a: object) -> bool:  # das Nein fällt genau zwischen Prüfung und Schreiben
        rufe.append(1)
        if len(rufe) == 1:
            schalte(g, "ausschalten", T0 + 2050)
            return True
        return echt(*a)
    g._stufe1_gilt = vorher_ja
    check("Ausgeschaltet zwischen Prüfung und Schreiben: wartet trotzdem", outcome(entwurf(g, "rennen", T0 + 2050)) == "PENDING_APPROVAL" and len(rufe) == 2)
    g._stufe1_gilt = echt

    # 5b. „War falsch“: ein automatisch durchgelassener Entwurf wird im Nachhinein gemeldet
    g = neues_gate()
    bewaehre(g, T0)
    pid = entwurf(g, "daneben", T0 + 300)[1]["proposal_id"]
    entwurf(g, "gut", T0 + 310)

    def melde(ts: int, token: str = REVIEWER, grund: str = "Falscher Preis im Text", art: str = "reject") -> int:
        return g.entscheide_proposal(token, pid, {"decision": art, "notiz": grund, "display_hash": g.anzeige_hash(pid)}, jetzt_ts=ts)[0]
    check("Der Sammelbericht zeigt beide Fälle, das Neueste zuerst",
          [f["karte"][0]["wert"] for f in g.liste_ohne_klick()["faelle"]] == ["entwurf/seite-gut", "entwurf/seite-daneben"], str(g.liste_ohne_klick()))
    check("„War falsch“ durch Agent oder Worker: 403, ohne Grund: 400, freigeben: 409",
          (melde(T0 + 320, AGENT), melde(T0 + 320, EXECUTOR), melde(T0 + 320, grund=""), melde(T0 + 320, art="approve")) == (403, 403, 400, 409))
    check("Nach den abgewiesenen Versuchen läuft Stufe 1 weiter", outcome(entwurf(g, "weiter", T0 + 330)) == "AUTO_APPROVED")
    spaet = T0 + 3 * 86400  # auch lange nach der Frist des Vorschlags
    c = melde(spaet)
    check("Ein Reviewer meldet mit Grund: 200, im Protokoll mit Mensch und Grund", c == 200 and any(
        e["event"] == "stufe1.war_falsch" and e["akteur_rolle"] == "reviewer" and e["notiz"] == "Falscher Preis im Text" for e in g.lese_audit_log()), f"{c}")
    check("Dieselbe Meldung noch einmal: 409", melde(spaet + 1) == 409)
    g = FreigabeGate(db_pfad=g.db_pfad, audit_pfad=g.audit_pfad)
    check("Nach einem Neustart ist die Meldung noch da und lässt sich nicht wiederholen",
          pid not in [f["proposal_id"] for f in g.liste_ohne_klick()["faelle"]] and g.liste_ohne_klick()["gesamt"] == 2 and melde(spaet + 2) == 409)
    check("Der Bereich ist zurück auf Klick, der nächste Entwurf wartet", outcome(entwurf(g, "danach", spaet + 3)) == "PENDING_APPROVAL")
    faelle(g, 20, spaet + 100, ab=300)
    check("Erst 20 neue saubere Fälle und ein neuer Klick bringen Stufe 1 zurück", schalte(g, "einschalten", spaet + 400)[0] == 200
          and outcome(entwurf(g, "neu", spaet + 410)) == "AUTO_APPROVED")

    # 6. Was nicht als sauberer Fall zählt
    g = neues_gate()
    for i in range(20):  # immer derselbe Inhalt
        _, p = entwurf(g, i, T0 + i * 5, seite="entwurf/immer-gleich")
        klick(g, p["proposal_id"], T0 + i * 5)
    check("20-mal derselbe Inhalt ist ein Fall, nicht 20", schalte(g, "einschalten", T0 + 500)[0] == 409)
    g = neues_gate()
    faelle(g, 19, T0)
    _, p = entwurf(g, "edit", T0 + 200)
    klick(g, p["proposal_id"], T0 + 200, "edit", edited_args={"titel": "Anderer Titel"})
    check("Vom Menschen geändert zählt als Abweichung", schalte(g, "einschalten", T0 + 500)[0] == 409)
    g = neues_gate()
    faelle(g, 19, T0)
    _, p = entwurf(g, "offen", T0 + 200)
    klick(g, p["proposal_id"], T0 + 200, ausfuehren=False)
    check("Freigegeben, aber nicht ausgeführt zählt nicht als fehlerfrei", schalte(g, "einschalten", T0 + 300)[0] == 409)

    # 6b. Fund 2 und 8 (24.12.): eine Abweichung zählt, wann immer sie ans Licht kommt, nicht nur bei den 20 jüngsten Klicks
    def scheitert(**_k: object) -> dict:
        raise ZielAbgelehnt("Seite gesperrt")

    def antwort_weg(**_k: object) -> dict:
        raise TimeoutError("Antwort verloren")

    def mit_ziel(g: FreigabeGate, ziel: object, tat: object) -> None:
        echt, g.ziel_schreiben = g.ziel_schreiben, ziel
        tat()
        g.ziel_schreiben = echt

    def vorab(g: FreigabeGate, nr: str, art: str = "approve", **mehr: object) -> dict:
        """Vor dem Probelauf freigegeben, aber noch nicht ausgeführt."""
        _, p = entwurf(g, nr, T0 - 10)
        _, d = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"decision": art, "notiz": "Entwurf geprüft", "ticket_ttl_seconds": 7200,
                                                                "display_hash": g.anzeige_hash(p["proposal_id"]), **mehr}, jetzt_ts=T0 - 10)
        return {"mandant_id": MANDANT, "tool_name": TOOL, "args": d["final_args"], "ticket": d["ticket"]}

    g = neues_gate()
    alt = vorab(g, "alt")
    c = bewaehre(g, T0)
    vorher = outcome(entwurf(g, "v", T0 + 300))
    mit_ziel(g, scheitert, lambda: g.fuehre_aus(EXECUTOR, alt, jetzt_ts=T0 + 310))
    check("Eine alte Freigabe scheitert erst nach dem Einschalten: zurück auf Stufe 2",
          (c, vorher, outcome(entwurf(g, "n", T0 + 320))) == (200, "AUTO_APPROVED", "PENDING_APPROVAL"), f"{c} {vorher}")

    for name, ziel, soll in (("scheitert erst nach dem Einschalten: zurück auf Stufe 2", scheitert, "PENDING_APPROVAL"),
                             ("kommt nach dem Einschalten gut an: Stufe 1 bleibt", None, "AUTO_APPROVED")):
        g = neues_gate()
        alt = vorab(g, "alt", "edit", edited_args={"titel": "Anderer Titel"})
        c = bewaehre(g, T0)
        mit_ziel(g, ziel or g.ziel_schreiben, lambda: g.fuehre_aus(EXECUTOR, alt, jetzt_ts=T0 + 310))
        check(f"Eine vorher geänderte Freigabe {name}", c == 200 and outcome(entwurf(g, "n", T0 + 320)) == soll, f"{c}")

    g = neues_gate()
    alt = vorab(g, "alt")
    mit_ziel(g, antwort_weg, lambda: g.fuehre_aus(EXECUTOR, alt, jetzt_ts=T0 - 5))
    c = bewaehre(g, T0)
    vorher = outcome(entwurf(g, "v", T0 + 300))
    g.gleiche_ab(REVIEWER, alt["ticket"]["proposal_id"], jetzt_ts=T0 + 2000)
    check("Ein unklarer Vorgang von vorher geht nach dem Einschalten an einen Menschen: zurück auf Stufe 2",
          (c, vorher, outcome(entwurf(g, "n", T0 + 2010))) == (200, "AUTO_APPROVED", "PENDING_APPROVAL"), f"{c} {vorher}")

    g = neues_gate()
    alt = vorab(g, "alt")
    mit_ziel(g, antwort_weg, lambda: g.fuehre_aus(EXECUTOR, alt, jetzt_ts=T0 - 5))
    g.gleiche_ab(REVIEWER, alt["ticket"]["proposal_id"], jetzt_ts=T0 + 1000)
    c = bewaehre(g, T0 + 1100)
    g.klaere_manuell(REVIEWER, alt["ticket"]["proposal_id"], "angekommen", "Im Ziel nachgesehen", jetzt_ts=T0 + 1400)
    check("Löst sich eine alte Abweichung gut auf, bleibt Stufe 1 an", c == 200 and outcome(entwurf(g, "n", T0 + 1410)) == "AUTO_APPROVED", f"{c}")

    g = neues_gate()
    alt = vorab(g, "alt")
    mit_ziel(g, scheitert, lambda: g.fuehre_aus(EXECUTOR, alt, jetzt_ts=T0 - 5))
    c = bewaehre(g, T0)
    check("Eine Abweichung, die der Mensch beim Einschalten kannte, stellt nicht gleich wieder zurück",
          c == 200 and outcome(entwurf(g, "n", T0 + 300)) == "AUTO_APPROVED", f"{c}")
    _, p = entwurf(g, "edit", T0 + 310, risiko_faktoren={"ungetestet": True})
    klick(g, p["proposal_id"], T0 + 310, "edit", ausfuehren=False, edited_args={"titel": "Anderer Titel"})
    check("Eine Änderung durch den Menschen stellt schon beim Klick zurück, nicht erst nach dem Ausführen", outcome(entwurf(g, "n2", T0 + 320)) == "PENDING_APPROVAL")

    g = neues_gate()
    c = bewaehre(g, T0)
    _, p = entwurf(g, "nein", T0 + 300, risiko_faktoren={"ungetestet": True})
    klick(g, p["proposal_id"], T0 + 300, "reject")
    faelle(g, 20, T0 + 400, ab=200, risiko_faktoren={"ungetestet": True})
    g = neues_gate()
    bewaehre(g, T0, tool="qa.mark_draft_links")
    _, p = entwurf(g, "heikel", T0 + 900, seite="entwurf/heikel")
    klick(g, p["proposal_id"], T0 + 901, "reject")
    andere, heikel = (outcome(entwurf(g, nr, T0 + 902, tool="qa.mark_draft_links", seite=f"entwurf/{nr}")) for nr in ("andere", "heikel"))
    check("Ein Nein zu einer Seite gilt auch für ein anderes Werkzeug auf Stufe 1", (andere, heikel) == ("AUTO_APPROVED", "PENDING_APPROVAL"), f"{andere} {heikel}")
    check("20 saubere Fälle nach einem Nein verdecken das Nein nicht", c == 200 and outcome(entwurf(g, "n", T0 + 2000)) == "PENDING_APPROVAL", f"{c}")

    # Fund 3 (24.12.): Ausschalten wirkt in jeder Schreibweise oder sagt, dass es nicht gewirkt hat
    g = neues_gate()
    bewaehre(g, T0)
    c, d = schalte(g, "ausschalten", T0 + 300, mandant_id=" Alpenblick-Hotel ", tool_name="CMS.Save_Draft")
    check("Ausschalten in anderer Schreibweise schaltet wirklich aus", c == 200 and outcome(entwurf(g, "n", T0 + 310)) == "PENDING_APPROVAL", f"{c} {d}")
    check("Zweimal ausschalten bleibt 200", schalte(g, "ausschalten", T0 + 320)[0] == 200)
    schalte(g, "einschalten", T0 + 330)
    c, d = schalte(g, "ausschalten", T0 + 340, agent_id="ad-ops-agnet")
    check("Ausschalten für einen unbekannten Agenten meldet keinen Erfolg", c == 409 and outcome(entwurf(g, "n2", T0 + 350)) == "AUTO_APPROVED", f"{c} {d}")

    pruefe_stichprobe()
    pruefe_rueckblick()
    pruefe_zaehlung()

    # 7. Über HTTP und in /live
    g = neues_gate()
    faelle(g, 20, T0)
    server = erstelle_server(g, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    basis = f"http://127.0.0.1:{server.server_address[1]}"
    ohne_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def ruf(pfad: str, body: dict | None = None) -> tuple[int, str]:
        req = urllib.request.Request(basis + pfad, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "X-Api-Token": REVIEWER})
        try:
            with ohne_proxy.open(req, timeout=10) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode()

    try:
        zeilen = json.loads(ruf("/v1/live/overview")[1]).get("probelauf") or [{}]
        z = zeilen[0]
        check("Übersicht: der Probelauf steht mit 20 von 20 da und ist reif",
              len(zeilen) == 1 and (z.get("treffer"), z.get("gesamt"), z.get("reif"), z.get("aktiv")) == (20, 20, True, False), str(zeilen))
        c, _ = ruf("/v1/stufe1", {"aktion": "einschalten", "mandant_id": MANDANT, "agent_id": AGENT_ID, "tool_name": TOOL, "grund": "Probelauf geprüft"})
        z = (json.loads(ruf("/v1/live/overview")[1]).get("probelauf") or [{}])[0]
        check("Einschalten über HTTP, die Übersicht zeigt es, die Seite hat den Knopf",
              c == 200 and z.get("aktiv") is True and "Auf Stufe 1 stellen" in ruf("/live")[1], f"{c} {z}")
    finally:
        server.shutdown()
        server.server_close()

    bestanden = sum(1 for _, ok in ergebnisse if ok)
    print(f"\nErgebnis (Probelauf): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL else 1


if __name__ == "__main__":
    sys.exit(main())
