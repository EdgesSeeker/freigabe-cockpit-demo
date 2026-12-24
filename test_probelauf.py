"""Prüfungen zu Lücke 3 (24.12.): „erst 20 fehlerfreie Fälle, dann Automatik“ gilt im Gate, nicht nur in der Klick-Demo.

Was von der Sache her Stufe 1 wäre, wartet trotzdem auf einen Klick, bis der Probelauf bestanden ist und ein Mensch
die Automatik mit Begründung einschaltet. Gezählt wird je Mandant, Agent und Werkzeug, nur mit verschiedenen Inhalten.
Läuft ohne Zusatzpakete: python test_probelauf.py
Exit 0 nur, wenn alle Prüfungen bestanden sind und keine fehlt.
"""

from __future__ import annotations

import json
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
from gate_core import FreigabeGate, ZielAbgelehnt
from gate_server import erstelle_server

ERWARTETE_ANZAHL = 48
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

    # Datenbank aus der Zeit vor diesem Fund: ohne Liste der bekannten Abweichungen gilt jede als neu
    g = neues_gate()
    alt = vorab(g, "alt")
    mit_ziel(g, scheitert, lambda: g.fuehre_aus(EXECUTOR, alt, jetzt_ts=T0 - 5))
    bewaehre(g, T0)
    with sqlite3.connect(g.db_pfad) as conn:
        spalten = [r[1] for r in conn.execute("PRAGMA table_info(stufe1_regeln)")]
        if "bekannt_json" in spalten:
            conn.execute("ALTER TABLE stufe1_regeln DROP COLUMN bekannt_json")
    g = FreigabeGate(db_pfad=g.db_pfad, audit_pfad=g.audit_pfad)
    check("Alte Datenbank: das Gate startet und stellt im Zweifel auf Stufe 2 zurück", outcome(entwurf(g, "n", T0 + 300)) == "PENDING_APPROVAL")

    # Fund 3 (24.12.): Ausschalten wirkt in jeder Schreibweise oder sagt, dass es nicht gewirkt hat
    g = neues_gate()
    bewaehre(g, T0)
    c, d = schalte(g, "ausschalten", T0 + 300, mandant_id=" Alpenblick-Hotel ", tool_name="CMS.Save_Draft")
    check("Ausschalten in anderer Schreibweise schaltet wirklich aus", c == 200 and outcome(entwurf(g, "n", T0 + 310)) == "PENDING_APPROVAL", f"{c} {d}")
    check("Zweimal ausschalten bleibt 200", schalte(g, "ausschalten", T0 + 320)[0] == 200)
    schalte(g, "einschalten", T0 + 330)
    c, d = schalte(g, "ausschalten", T0 + 340, agent_id="ad-ops-agnet")
    check("Ausschalten für einen unbekannten Agenten meldet keinen Erfolg", c == 409 and outcome(entwurf(g, "n2", T0 + 350)) == "AUTO_APPROVED", f"{c} {d}")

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
