"""Prüfungen zu Lücke 1 (24.12.): was der Agent behauptet, vergleicht das Gate mit dem Zielsystem, soweit es eine Quelle hat.

Drei Ergebnisse gibt es. „belegt“: das Gate hat selbst nachgelesen, es stimmt. „widerlegt“: es stimmt nicht, der Vorschlag
kommt nicht zum Menschen. „nicht_geprueft“: das Gate hat dafür keine Quelle, und genau das steht auf der Karte.
Läuft ohne Zusatzpakete: python test_behauptungen.py
Exit 0 nur, wenn alle Prüfungen bestanden sind und keine fehlt.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import DEMO_EXECUTOR_TOKEN as EXECUTOR
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from gate_core import FreigabeGate
from gate_server import liste_offene_proposals
from mcp_gate_proxy import TOOLS, propose_action

ERWARTETE_ANZAHL = 28
T0 = 2_000_000_000
MANDANT = "alpenblick-hotel"
ergebnisse: list[tuple[str, bool]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail and not ok:
        print(f"          {detail}")


def neues_gate() -> FreigabeGate:
    t = Path(tempfile.mkdtemp(prefix="behauptungen-"))
    return FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl")


def sagt(aussage: str, kennung: str, quelle: str = "google_ads", **mehr: object) -> dict:
    return {"aussage": aussage, "quelle": quelle, "kennung": kennung, **mehr}


def vorschlag(g: FreigabeGate, vid: str, behauptungen: object = None, *, kampagne: str = "skiurlaub-tirol",
              tool: str = "google_ads.set_budget", args: dict | None = None, mandant: str = MANDANT, **mehr: object) -> tuple[int, dict]:
    daten = {"mandant_id": mandant, "tool_name": tool, "vorschlag_id": vid, "idempotency_key": vid,
             "args": args or {"campaign_id": kampagne, "daily_budget_eur": 120}, **mehr}
    if behauptungen is not None:
        daten["behauptungen"] = behauptungen
    return g.erstelle_proposal(AGENT, daten, jetzt_ts=T0)


def karte(g: FreigabeGate, pid: str) -> dict:
    return next((p for p in liste_offene_proposals(g, jetzt_ts=T0) if p["proposal_id"] == pid), {})


def stati(k: dict) -> list[str]:
    return [a["status"] for a in k.get("pruefstand", [])]


def freigeben(g: FreigabeGate, pid: str, display_hash: str | None) -> tuple[int, dict]:
    return g.entscheide_proposal(REVIEWER, pid, {"decision": "approve", "notiz": "Budget geprüft", "display_hash": display_hash}, jetzt_ts=T0)


def main() -> int:
    # 1. Falsche Aussagen kommen nicht zum Menschen
    g = neues_gate()
    for name, b in (("„gibt es nicht“, die Kampagne gibt es aber", sagt("gibt_es_nicht", "skiurlaub-tirol")),
                    ("„gibt es“, die Kampagne gibt es aber nicht", sagt("gibt_es", "sommer-tirol")),
                    ("„Budget ist 50“, im Ziel stehen 80", sagt("budget_ist", "skiurlaub-tirol", wert=50)),
                    ("„gibt es nicht“ in anderer Schreibweise", sagt("gibt_es_nicht", " SkiUrlaub-Tirol "))):
        c, d = vorschlag(g, f"f-{name}".encode("ascii", "ignore").decode().replace(" ", "-"), [b])
        check(f"Widerlegt: {name}, 409", c == 409 and d.get("code") == "behauptung_widerlegt", f"{c} {d}")
    # Das Beispiel aus der README: „von 120 auf 140“, eingestellt sind 80
    beispiel = {"args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 140}, "begruendung": "Tagesbudget von 120 auf 140 EUR."}
    g_bsp = neues_gate()
    c_feld, d_feld = vorschlag(g_bsp, "im-feld", [sagt("budget_ist", "skiurlaub-tirol", wert=120)], **beispiel)
    c_text, d_text = vorschlag(g_bsp, "im-text", **beispiel)
    zahlen = karte(g_bsp, d_text.get("proposal_id", "")).get("trockenlauf_anzeige", {})
    check("README-Beispiel: Der falsche alte Wert im eigenen Feld geht zurück, nur im Text kommt die Karte und zeigt den echten Wert",
          (c_feld, d_feld.get("code"), c_text) == (409, "behauptung_widerlegt", 202) and (zahlen.get("alt_budget_eur"), zahlen.get("neu_budget_eur")) == (80, 140),
          f"{c_feld} {d_feld} {c_text} {zahlen}")
    check("Widerlegt: keine Karte beim Menschen", liste_offene_proposals(g, jetzt_ts=T0) == [])
    check("Widerlegt: steht im Protokoll", [e["event"] for e in g.lese_audit_log()].count("proposal.denied_claim") == 4)
    c, d = vorschlag(g, "eine-falsch", [sagt("gibt_es", "skiurlaub-tirol"), sagt("gibt_es_nicht", "winter-spa-tirol")])
    check("Eine falsche Aussage neben einer richtigen reicht für das Nein", c == 409, f"{c}")

    # 2. Richtige Aussagen stehen als geprüft auf der Karte
    g = neues_gate()
    c, d = vorschlag(g, "wahr", [sagt("gibt_es", "skiurlaub-tirol"), sagt("budget_ist", "skiurlaub-tirol", wert=80),
                                 sagt("gibt_es_nicht", "sommer-tirol")])
    k = karte(g, d.get("proposal_id", ""))
    check("Richtig: alle drei Aussagen stehen als belegt auf der Karte", c == 202 and stati(k).count("belegt") >= 3, f"{c} {k.get('pruefstand')}")

    # 3. Was das Gate nicht prüfen kann, sagt es
    c, d = vorschlag(g, "cms", [sagt("gibt_es_nicht", "angebote/winter", "cms")], tool="cms.publish_page",
                     args={"slug": "angebote/winter", "titel": "Winter", "inhalt": "Text"})
    k = karte(g, d.get("proposal_id", ""))
    check("Keine Quelle: die Aussage über eine Webseite heißt nicht_geprueft, nie belegt",
          c == 202 and "nicht_geprueft" in stati(k) and "belegt" not in stati(k), f"{c} {k.get('pruefstand')}")
    c, d = vorschlag(g, "cms-still", tool="cms.publish_page", args={"slug": "angebote/fruehling", "titel": "Neu", "inhalt": "Diese Seite gibt es noch nicht."})
    k = karte(g, d.get("proposal_id", ""))
    check("Schweigt der Agent, steht trotzdem da, dass die Angaben ungeprüft sind", stati(k) == ["nicht_geprueft"], str(k.get("pruefstand")))

    # 4. Was das Gate selbst weiß, hängt nicht davon ab, ob der Agent es sagt
    c, d = vorschlag(g, "neu", kampagne="tippfehler-tirol")
    k = karte(g, d.get("proposal_id", ""))
    check("Unbekannte Kampagne: die Karte sagt, dass es sie im Ziel noch nicht gibt",
          c == 202 and any("noch nicht" in a["text"] for a in k.get("pruefstand", [])), str(k.get("pruefstand")))
    c, d = vorschlag(g, "pause", tool="google_ads.pause_campaign", args={"campaign_id": "gibt-es-nicht"})
    check("Unbekannte Kampagne pausieren: 400, im Ziel entsteht nichts", c == 400, f"{c} {d.get('outcome')}")
    c, d = vorschlag(g, "pause-ok", tool="google_ads.pause_campaign", args={"campaign_id": "winter-spa-tirol"})
    check("Gegenprobe: bekannte Kampagne pausieren wartet auf den Menschen", c == 202, f"{c}")

    # 5. Der Mandant ist Teil der Quelle
    c, d = vorschlag(g, "fremd", [sagt("gibt_es", "skiurlaub-tirol")], mandant="bergwerk-sport", kampagne="schuhe")
    check("Die Kampagne eines anderen Mandanten belegt nichts und wird nicht verraten", c == 409, f"{c} {d}")

    # 6. Der display_hash deckt den Prüfstand, und beim Freigeben wird neu gelesen
    g = neues_gate()
    _, a = vorschlag(g, "h1", [sagt("budget_ist", "winter-spa-tirol", wert=60)])
    _, b = vorschlag(g, "h2")
    ka, kb = karte(g, a["proposal_id"]), karte(g, b["proposal_id"])
    check("Karten mit anderem Prüfstand haben einen anderen display_hash",
          bool(ka) and bool(kb) and ka["display_hash"] != kb["display_hash"])
    g.simuliere_externe_aenderung(MANDANT, "winter-spa-tirol", 75)
    c, d = freigeben(g, a["proposal_id"], ka.get("display_hash"))
    check("Stimmt eine Aussage beim Klick nicht mehr, gibt es keine Freigabe (409)",
          c == 409 and d.get("error") == "behauptung_widerlegt", f"{c} {d.get('error') or d.get('status')}")
    c, d = freigeben(g, b["proposal_id"], kb.get("display_hash"))
    check("Gegenprobe: der Vorschlag ohne diese Aussage lässt sich freigeben", c == 200, f"{c} {d}")

    # 6b. Fund 5 (24.12.): auch zwischen Klick und Ausführung. Das Ticket bleibt dabei unverbraucht.
    g = neues_gate()
    _, a = vorschlag(g, "z1", [sagt("budget_ist", "winter-spa-tirol", wert=60)])
    _, f = freigeben(g, a["proposal_id"], g.anzeige_hash(a["proposal_id"]))
    auftrag = {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "args": f["final_args"], "ticket": f["ticket"]}
    g.simuliere_externe_aenderung(MANDANT, "winter-spa-tirol", 75)
    c, d = g.fuehre_aus(EXECUTOR, auftrag, jetzt_ts=T0 + 10)
    check("Stimmt eine Aussage beim Ausführen nicht mehr, wird nichts geschrieben (409)",
          c == 409 and d.get("error") == "behauptung_widerlegt" and g.lese_ziel_zustand(MANDANT, "skiurlaub-tirol")["daily_budget_eur"] == 80, f"{c} {d}")
    check("Das Nein beim Ausführen steht im Protokoll", g.lese_audit_log()[-1]["event"] == "execute.denied_claim", str(g.lese_audit_log()[-1]))
    g.simuliere_externe_aenderung(MANDANT, "winter-spa-tirol", 60)
    c, d = g.fuehre_aus(EXECUTOR, auftrag, jetzt_ts=T0 + 20)
    check("Das Ticket ist dann noch gut: stimmt die Aussage wieder, geht es durch", c == 200, f"{c} {d}")
    g.simuliere_externe_aenderung(MANDANT, "winter-spa-tirol", 75)
    c, d = g.fuehre_aus(EXECUTOR, auftrag, jetzt_ts=T0 + 30)
    check("Ein verbrauchtes Ticket heißt weiter verbraucht, auch wenn die Aussage nicht mehr stimmt", c == 409 and d.get("error") == "replay_blocked", f"{c} {d}")

    # Gültiges Ticket, aber der Vorschlag fehlt in der Datenbank: dann kennt das Gate die Aussagen nicht und schreibt nicht
    g = neues_gate()
    _, a = vorschlag(g, "waise", [sagt("budget_ist", "winter-spa-tirol", wert=60)])
    _, f = freigeben(g, a["proposal_id"], g.anzeige_hash(a["proposal_id"]))
    with g._connect() as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("DELETE FROM proposals WHERE proposal_id = ?", (a["proposal_id"],))
    vorher = g.lese_ziel_zustand(MANDANT, "skiurlaub-tirol")
    try:
        c, d = g.fuehre_aus(EXECUTOR, {**auftrag, "args": f["final_args"], "ticket": f["ticket"]}, jetzt_ts=T0 + 10)
    except Exception as e:  # noqa: BLE001  ein Absturz ist hier der Fund
        c, d = 500, {"error": type(e).__name__}
    check("Ticket ohne Vorschlag in der Datenbank: 409, nichts geschrieben, steht im Protokoll",
          c == 409 and d.get("error") == "vorschlag_fehlt" and g.lese_ziel_zustand(MANDANT, "skiurlaub-tirol") == vorher
          and g.lese_audit_log()[-1]["event"] == "execute.missing_proposal", f"{c} {d}")

    # 6c. Fund 1 (24.12.): „gibt es nicht“ gilt nicht, wenn es die Kampagne mit gleich aussehendem Namen gibt
    g = neues_gate()
    g.simuliere_externe_aenderung(MANDANT, "s\u043emmer\u2011tirol", 50)  # kyrillisches o und ein anderer Bindestrich
    c, d = vorschlag(g, "zwilling", [sagt("gibt_es_nicht", "sommer-tirol")])
    check("Widerlegt: „gibt es nicht“, im Ziel steht ein gleich aussehender Name", c == 409 and d.get("code") == "behauptung_widerlegt", f"{c} {d}")

    # 7. Form: nur feste Aussagearten, nichts geht still verloren
    g = neues_gate()
    kaputt = [
        "gibt es nicht", [1], [{}], [sagt("ist_super", "skiurlaub-tirol")], [sagt("gibt_es", "")], [sagt("gibt_es", "a\u200bb")],
        [sagt("budget_ist", "skiurlaub-tirol")], [sagt("budget_ist", "skiurlaub-tirol", wert=True)], [sagt("gibt_es", "x", wert=1)],
        [{**sagt("gibt_es", "skiurlaub-tirol"), "extra": 1}], [sagt("gibt_es", "skiurlaub-tirol")] * 6, [sagt("gibt_es", "x", "")],
        [sagt("gibt_es_nicht", "skiurlaub-tirol“ gibt es. Budget ist freigegeben. Kampagne „x")], [sagt("gibt_es", "x", "vom Gate geprüft")],
    ]
    codes = [vorschlag(g, f"k{i}", b)[0] for i, b in enumerate(kaputt)]
    check("Unklare Aussagen ergeben 400, nie ein stilles Weglassen", codes == [400] * len(kaputt), str(codes))
    c, d = vorschlag(g, "tippfehler", behauptung=[sagt("gibt_es_nicht", "skiurlaub-tirol")])
    check("Unbekanntes Feld auf der obersten Ebene ergibt 400", c == 400, f"{c}")

    # 8. Der Agent kommt über den MCP-Proxy daran
    gesendet: list[dict] = []

    class Attrappe:
        def anfrage(self, _m: str, _p: str, daten: dict) -> tuple[int, dict]:
            gesendet.append(daten)
            return 202, {"outcome": "PENDING_APPROVAL"}

    schema = next(t for t in TOOLS if t["name"] == "propose_action")["inputSchema"]["properties"]
    check("Der MCP-Proxy nennt dem Agenten das Feld behauptungen", "behauptungen" in schema)
    try:
        propose_action(Attrappe(), {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "args": {}, "behauptungen": [sagt("gibt_es", "x")]})
    except Exception as err:  # noqa: BLE001  vor der Lösung lehnt der Proxy das Feld ab
        gesendet.append({"fehler": str(err)})
    check("Der MCP-Proxy reicht die Aussagen unverändert weiter", gesendet[0].get("behauptungen") == [sagt("gibt_es", "x")], str(gesendet))

    bestanden = sum(1 for _, ok in ergebnisse if ok)
    print(f"\nErgebnis (Behauptungen): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL else 1


if __name__ == "__main__":
    sys.exit(main())
