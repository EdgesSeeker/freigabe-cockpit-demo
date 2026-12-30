"""Prüfungen aus der Durchsicht der offenen Punkte (23.12.): was das Gate dem Agenten meldet und wann es Nein sagt.

Läuft ohne Zusatzpakete: python test_offene_punkte.py
Exit 0 nur, wenn alle Prüfungen bestanden sind und keine fehlt.
"""

from __future__ import annotations

import re
import struct
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gate_server
import handoff
import mcp_gate_proxy
import rules
from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import DEMO_EXECUTOR_TOKEN as EXECUTOR
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from gate_core import ABGLEICH_MINDESTWARTE_SEK, FreigabeGate
from gate_server import erstelle_server, lese_proposal_status, liste_offene_proposals
from mcp_gate_proxy import GateClient, propose_action
from test_live_knoepfe import ruf

ERWARTETE_ANZAHL = 50
T0 = 2_000_000_000
MANDANT = "alpenblick-hotel"
ergebnisse: list[tuple[str, bool]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail:
        print(f"          {detail}")


def neues_gate(ordner: Path | None = None, mandanten: tuple[str, ...] | None = None) -> FreigabeGate:
    t = ordner or Path(tempfile.mkdtemp(prefix="offene-punkte-"))
    extra = {"erlaubte_mandanten": mandanten} if mandanten else {}
    return FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl", **extra)


def vorschlag(g: FreigabeGate, vid: str, budget: int = 120, ts: int = T0) -> tuple[int, dict]:
    return g.erstelle_proposal(AGENT, {
        "mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": vid, "idempotency_key": vid,
        "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": budget}}, jetzt_ts=ts)


def vorschlag_fuer(g: FreigabeGate, kampagne: str, budget: int) -> dict:
    return g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": kampagne,
                                       "args": {"campaign_id": kampagne, "daily_budget_eur": budget}}, jetzt_ts=T0)[1]


def entscheide(g: FreigabeGate, pid: str, art: str = "approve", **mehr: object) -> tuple[int, dict]:
    return g.entscheide_proposal(REVIEWER, pid, {
        "decision": art, "notiz": "Budget geprüft", "display_hash": g.anzeige_hash(pid), **mehr}, jetzt_ts=T0)


def ausfuehren(g: FreigabeGate, d: dict) -> tuple[int, dict]:
    return g.fuehre_aus(EXECUTOR, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget",
                                   "args": d["final_args"], "ticket": d["ticket"]}, jetzt_ts=T0)


def antwort_verloren(g: FreigabeGate, schreiben: bool) -> None:
    """Der Schreibaufruf kommt an (oder nicht), die Antwort geht in jedem Fall verloren."""
    echt = g._schreibe_simuliertes_ziel

    def ziel(**k: object) -> None:
        if schreiben:
            echt(**k)
        raise TimeoutError("Antwort verloren")

    g.ziel_schreiben = ziel


def events(g: FreigabeGate) -> list[str]:
    return [str(e["event"]) for e in g.lese_audit_log()]


def main() -> int:
    # 1. Nach dem Lese-Abgleich erfährt der Agent die Wahrheit, auch wenn der Mensch den Wert geändert hat
    g = neues_gate()
    _, p = vorschlag(g, "a1")
    pid = p["proposal_id"]
    _, d = entscheide(g, pid, "edit", edited_args={"daily_budget_eur": 100})
    antwort_verloren(g, schreiben=True)
    code, _ = ausfuehren(g, d)
    unklar = lese_proposal_status(g, pid, jetzt_ts=T0) or {}
    check("Ausgang unklar: der Agent liest den Status OUTCOME_UNKNOWN und nicht „ausgeführt“",
          code == 504 and unklar["status"] == "OUTCOME_UNKNOWN" and unklar["ausgefuehrt"] is False)
    check("Ausgang unklar: der Agent liest den freigegebenen Wert 100, nicht seinen eigenen Wert 120",
          unklar.get("zielwert_daily_budget_eur") == 100, str(unklar.get("zielwert_daily_budget_eur")))
    g.gleiche_ab(REVIEWER, pid, jetzt_ts=T0)
    s = lese_proposal_status(g, pid, jetzt_ts=T0) or {}
    check("Abgleich findet die Änderung: der Agent liest ausgefuehrt = true",
          s["status"] == "RECONCILED_OK" and s["ausgefuehrt"] is True, f"{s['status']}, {s['ausgefuehrt']}")
    check("Abgleich findet die Änderung: gemeldeter Zielwert ist der echte Wert im Ziel",
          s.get("zielwert_daily_budget_eur") == 100 == g.lese_ziel_zustand(MANDANT, "skiurlaub-tirol")["daily_budget_eur"],
          str(s.get("zielwert_daily_budget_eur")))
    g = neues_gate()
    _, p = vorschlag(g, "a2")
    _, d = entscheide(g, p["proposal_id"])
    antwort_verloren(g, schreiben=False)
    ausfuehren(g, d)
    g.gleiche_ab(REVIEWER, p["proposal_id"], jetzt_ts=T0 + ABGLEICH_MINDESTWARTE_SEK)
    s = lese_proposal_status(g, p["proposal_id"], jetzt_ts=T0) or {}
    check("Gegenprobe: Abgleich findet nichts, der Agent liest ausgefuehrt = false",
          s["status"] == "RECONCILED_NOT_EXECUTED" and s["ausgefuehrt"] is False)

    # 2. Dieselbe Anfrage nach Fristende: beide Antworten nennen denselben Zustand
    g = neues_gate()
    _, p = vorschlag(g, "b1")
    spaet = int(p["proposal_expires_at"]) + 1
    _, vorher = vorschlag(g, "b1", ts=spaet - 1)
    _, nochmal = vorschlag(g, "b1", ts=spaet)
    status = (lese_proposal_status(g, p["proposal_id"], jetzt_ts=spaet) or {})["status"]
    check("Wiederholte Anfrage nach Fristende meldet EXPIRED, wie die Status-Abfrage",
          nochmal["outcome"] == "EXPIRED" == status and nochmal["dedupliziert"] is True, f"{nochmal['outcome']}, {status}")
    check("Gegenprobe: in der letzten Sekunde der Frist wartet der Vorschlag noch", vorher["outcome"] == "PENDING_APPROVAL")

    # 3. Verworfen ist nicht verbraucht
    g = neues_gate()
    _, p = vorschlag(g, "c1")
    _, d = entscheide(g, p["proposal_id"])
    g.verwerfe_abgelaufene_freigaben(jetzt_ts=T0, nur_id=p["proposal_id"], sofort=True, akteur=("reviewer", "test"))
    code, r = ausfuehren(g, d)
    check("Verworfenes Ticket: 409 mit dem Grund „verworfen“, nicht „bereits verbraucht“",
          code == 409 and r["error"] == "ticket_verworfen", f"{code} {r.get('error')}")
    check("Verworfenes Ticket: auch das Protokoll nennt den richtigen Grund",
          "execute.blocked_ticket_verworfen" in events(g) and "execute.blocked_replay" not in events(g))
    g = neues_gate()
    _, p = vorschlag(g, "c2")
    _, d = entscheide(g, p["proposal_id"])
    ausfuehren(g, d)
    code, r = ausfuehren(g, d)
    check("Gegenprobe: ein verbrauchtes Ticket bleibt 409 replay_blocked", code == 409 and r["error"] == "replay_blocked")

    # 4. Ein Mandant fällt nach dem Vorschlag von der Allowlist (Neustart mit kürzerer Liste, dieselbe Datenbank)
    ordner = Path(tempfile.mkdtemp(prefix="offene-punkte-liste-"))
    g = neues_gate(ordner)
    _, frei = vorschlag(g, "d1", 100)
    _, offen = vorschlag(g, "d2", 110)
    _, d = entscheide(g, frei["proposal_id"])
    g = neues_gate(ordner, ("bergwerk-sport",))
    code, r = ausfuehren(g, d)
    check("Entzogener Mandant: ein schon ausgestelltes Ticket ergibt 403, das Ziel bleibt bei 80",
          code == 403 and r.get("code") == "mandant_nicht_erlaubt"
          and g.lese_ziel_zustand(MANDANT, "skiurlaub-tirol")["daily_budget_eur"] == 80, f"{code}")
    code, r = entscheide(g, offen["proposal_id"])
    check("Entzogener Mandant: Freigeben ergibt 403", code == 403 and r.get("code") == "mandant_nicht_erlaubt", f"{code}")
    code, _ = entscheide(g, offen["proposal_id"], "reject")
    check("Entzogener Mandant: Ablehnen geht weiter", code == 200, f"{code}")

    # 5. Fließtext: unsichtbare Zeichen, die nicht auf der Liste der erlaubten stehen
    versteckt = [0x206A, 0x206F, 0xFFF9, 0xFFFB, 0x1D173, 0x1D17A, 0x1BCA0, 0x1BCA3, 0x2028, 0x2029]
    durch = [f"U+{z:04X}" for z in versteckt if rules.pruefe_feldtext("inhalt", f"Winter{chr(z)}angebot") is None]
    check("Fließtext: weitere unsichtbare Steuerzeichen werden abgewiesen", not durch, ", ".join(durch))
    erlaubt = ["Winter\u00adangebot", "\U0001F468\u200d\U0001F469", "a\u200cb", "a\u200eb", "a\u200fb", "a\u061cb", "Zeile 1\nZeile 2"]
    check("Gegenprobe: Trennstrich, Emoji-Verbinder, Richtungsmarken und Zeilenumbruch bleiben erlaubt",
          all(rules.pruefe_feldtext("inhalt", t) is None for t in erlaubt))

    # 6. Ein Ticket läuft ab, und niemand öffnet /live: der Agent liest trotzdem „abgelaufen“
    g = neues_gate()
    _, p = vorschlag(g, "e1")
    _, d = entscheide(g, p["proposal_id"])
    bis = int(d["ticket"]["ticket_expires_at"])
    status = [(lese_proposal_status(g, p["proposal_id"], jetzt_ts=t) or {})["status"] for t in (bis, bis + 1)]
    check("Abgelaufenes Ticket: die Status-Abfrage meldet EXPIRED, in der letzten Sekunde noch APPROVED", status == ["APPROVED", "EXPIRED"], str(status))
    antworten = [vorschlag(g, "e1", ts=t)[1]["outcome"] for t in (bis, bis + 1)]
    check("Abgelaufenes Ticket: dieselbe Anfrage noch einmal meldet dasselbe", antworten == ["APPROVED", "EXPIRED"], str(antworten))

    # 7. Derselbe Vorschlag kommt über den Proxy zweimal: eine Karte. Hat sich etwas geändert, gibt es eine neue
    g = neues_gate()
    server = erstelle_server(g, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    proxy = GateClient(f"http://127.0.0.1:{server.server_address[1]}", AGENT)

    def ueber_proxy(budget: int = 120, **mehr: object) -> dict:
        return propose_action(proxy, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget",
                                      "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": budget}, **mehr})["structuredContent"]
    a, b = ueber_proxy(), ueber_proxy()
    check("Zweimal dasselbe über den Proxy: eine Karte, der Agent bekommt dieselbe Kennung und erfährt es",
          a["proposal_id"] == b["proposal_id"] and (a["dedupliziert"], b["dedupliziert"]) == (False, True) and "keine zweite Karte" in b["hinweis"]
          and len(liste_offene_proposals(g)) == 1, f"{a['proposal_id']} {b['proposal_id']}")
    andere = [ueber_proxy(121), ueber_proxy(begruendung="Mehr Buchungen im Winter"), ueber_proxy(risiko_faktoren={"unumkehrbar": True}),
              ueber_proxy(idempotency_key="mit-absicht")]
    check("Gegenprobe: anderer Betrag, anderer Text, höheres Risiko oder ein eigener Schlüssel ergeben eine eigene Karte",
          len({x["proposal_id"] for x in [a, *andere]}) == 5, str([x["proposal_id"] for x in andere]))
    felder = {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 130}
    aussage = {"aussage": "gibt_es", "quelle": "google_ads", "kennung": "skiurlaub-tirol"}
    risiko = {"unumkehrbar": True, "fehler": True}
    gedreht = [ueber_proxy(args=f, behauptungen=[b], risiko_faktoren=r) for f, b, r in (
        (felder, aussage, risiko), *[tuple(dict(reversed(d.items())) if k == n else d for k, d in enumerate((felder, aussage, risiko))) for n in range(3)])]
    check("Dieselben Felder in anderer Reihenfolge sind derselbe Vorschlag: Werte, Aussagen und Risiko",
          len({x.get("proposal_id", str(x)) for x in gedreht}) == 1 and "proposal_id" in gedreht[0], str([x.get("proposal_id", x) for x in gedreht]))

    def pause() -> str:
        return propose_action(proxy, {"mandant_id": MANDANT, "tool_name": "google_ads.pause_campaign", "args": {"campaign_id": "skiurlaub-tirol"}})["structuredContent"]["proposal_id"]
    p1, p2 = pause(), pause()
    g.simuliere_externe_aenderung(MANDANT, "skiurlaub-tirol", 90)
    p3 = pause()
    check("Gegenprobe: hat sich das Ziel geändert, ist es eine neue Karte, denn die alte lässt sich nicht mehr freigeben", p1 == p2 != p3, f"{p1} {p2} {p3}")
    with ThreadPoolExecutor(8) as pool:
        ids = {x["proposal_id"] for x in pool.map(lambda _: ueber_proxy(130), range(8))}
    check("Acht gleiche Anfragen zur selben Zeit: eine Karte", len(ids) == 1, str(ids))
    server.shutdown()
    server.server_close()

    # 8. Das Schreiben dauert länger, als der Worker wartet: dann heißt es „offen“ und nicht „nicht ausgeführt“
    g = neues_gate()
    server = erstelle_server(g, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    server.handle_error = lambda *_: None  # der Worker legt hier mit Absicht vorher auf
    echt, weiter = g._schreibe_simuliertes_ziel, threading.Event()

    def langsam(**k: object) -> dict:
        weiter.wait(10)
        return echt(**k)
    g.ziel_schreiben = langsam
    lange, gate_server.WORKER_WARTEN_SEK = getattr(gate_server, "WORKER_WARTEN_SEK", 15.0), 0.5
    _, p = vorschlag(g, "f1", 100, ts=int(time.time()))
    klick = {"proposal_id": p["proposal_id"], "decision": "approve", "notiz": "Budget geprüft", "display_hash": g.anzeige_hash(p["proposal_id"])}
    code, r = ruf(server.server_address[1], "/v1/live/decide", klick)
    check("Worker wartet nicht mehr, das Gate schreibt noch: „Ausgang offen“ und kein Angebot zum Wiederholen",
          code == 504 and r["ausfuehrung"]["error"] == "outcome_unknown" and "erneut_moeglich" not in r["ausfuehrung"], f"{code} {r['ausfuehrung']}")
    def fertig(pid: str) -> None:
        """Lässt den Server-Faden zu Ende schreiben und wartet darauf, höchstens 10 Sekunden."""
        weiter.set()
        ende = time.time() + 10
        while (lese_proposal_status(g, pid) or {})["status"] != "EXECUTED" and time.time() < ende:
            time.sleep(0.05)
    fertig(p["proposal_id"])
    weiter.clear()
    jetzt = int(time.time())
    _, p2 = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": "f2", "idempotency_key": "f2",
                                        "args": {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 90}}, jetzt_ts=jetzt)
    g.entscheide_proposal(REVIEWER, p2["proposal_id"], {"decision": "approve", "notiz": "Budget geprüft", "display_hash": g.anzeige_hash(p2["proposal_id"])}, jetzt_ts=jetzt)
    code, r = ruf(server.server_address[1], "/v1/live/retry", {"proposal_id": p2["proposal_id"]})
    check("Dasselbe beim zweiten Anlauf", code == 504 and r["ausfuehrung"]["error"] == "outcome_unknown", f"{code} {r['ausfuehrung']}")
    fertig(p2["proposal_id"])  # sonst schreibt er EXECUTED über den Stand, den die Schleife gleich von Hand setzt
    gate_server.WORKER_WARTEN_SEK = lange
    gelesen = {}
    for stand in ("EXPIRED", "FAILED_DEFINITE", "RECONCILED_NOT_EXECUTED", "RECONCILED_OK", "OUTCOME_UNKNOWN", "ESCALATED_MANUAL"):
        with g._connect() as conn:
            conn.execute("UPDATE proposals SET status = ? WHERE proposal_id = ?", (stand, p2["proposal_id"]))
        c, r = gate_server.lies_nach_worker_fehler(g, p2["proposal_id"], 502, {"error": "worker_failed", "grund": "Zeit um"})
        gelesen[stand] = (c, r.get("error"))
    check("Steht der Vorgang schon fest, heißt es auch so: abgelaufen und abgelehnt sind nicht „offen“, gefunden ist ausgeführt",
          gelesen == {"EXPIRED": (409, "nicht_ausgefuehrt"), "FAILED_DEFINITE": (409, "nicht_ausgefuehrt"), "RECONCILED_NOT_EXECUTED": (409, "nicht_ausgefuehrt"),
                      "RECONCILED_OK": (200, None), "OUTCOME_UNKNOWN": (504, "outcome_unknown"), "ESCALATED_MANUAL": (504, "outcome_unknown")}, str(gelesen))
    check("Der Worker wartet länger als alle fünf Wartezeiten der Datenbank zusammen", lange > 5 * 10.0, str(lange))
    server.shutdown()
    server.server_close()

    # 9. Eine neue Regel-Version ändert jeden Inhalts-Hash. Ein altes Nein gilt nach dem Neustart trotzdem weiter
    ordner = Path(tempfile.mkdtemp(prefix="offene-punkte-version-"))
    g = neues_gate(ordner)
    _, p = vorschlag(g, "g1", 130)
    entscheide(g, p["proposal_id"], "reject")
    inhalt = (MANDANT, "google_ads.set_budget", {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 130})
    alt, fest = rules.erzeuge_sperr_hash(*inhalt), handoff.erzeuge_payload_hash.__defaults__
    handoff.erzeuge_payload_hash.__defaults__ = ("v4",)
    try:
        g = neues_gate(ordner)
        anders = rules.erzeuge_sperr_hash(*inhalt) != alt
        code, r = vorschlag(g, "g2", 130)
        code_neu, _ = vorschlag(g, "g3", 131)
    finally:
        handoff.erzeuge_payload_hash.__defaults__ = fest
    check("Neue Regel-Version: der abgelehnte Inhalt bleibt gesperrt, ein anderer Betrag geht", anders and (code, code_neu) == (403, 202), f"{anders} {code} {code_neu} {r}")

    # 10. Das Ziel ändert sich, während die Karte wartet: Karte und Agent erfahren es, nicht erst der Klick
    g = neues_gate()
    _, p = vorschlag(g, "h1", 120)
    _, q = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "cms.publish_page", "vorschlag_id": "h2", "idempotency_key": "h2",
                                       "args": {"slug": "winter", "titel": "Winter", "inhalt": "Text"}}, jetzt_ts=T0)

    def veraltet(pid: str) -> list[object]:
        karte = next(k for k in liste_offene_proposals(g, jetzt_ts=T0) if k["proposal_id"] == pid)
        return [karte.get("veraltet", "fehlt"), (lese_proposal_status(g, pid, jetzt_ts=T0) or {}).get("veraltet", "fehlt")]
    vorher, stand = veraltet(p["proposal_id"]), g.lese_ziel_zustand(MANDANT, "skiurlaub-tirol")["daily_budget_eur"]
    g.simuliere_externe_aenderung(MANDANT, "skiurlaub-tirol", 90)
    nachher, code = veraltet(p["proposal_id"]), entscheide(g, p["proposal_id"])[0]
    check("Ziel geändert: die Karte und der Agent lesen, dass der Vorschlag veraltet ist, und der Klick ergibt 409",
          vorher == [None, None] and code == 409 and all(isinstance(v, str) and "geändert" in v for v in nachher), f"{stand} {vorher} {nachher} {code}")
    check("Gegenprobe: eine Karte ohne Kampagne bleibt gültig", veraltet(q["proposal_id"]) == [None, None], str(veraltet(q["proposal_id"])))

    # 11. Ein Feld, das das Gate beim Entscheiden nicht kennt, fällt nicht still weg
    g = neues_gate()
    _, p = vorschlag(g, "i1")
    pid = p["proposal_id"]
    schlecht = [entscheide(g, pid, **mehr)[0] for mehr in ({"auflage": "nur bis 18 Uhr"}, {"Notiz": "x"}, {"edited_args": {"daily_budget_eur": 90}})]
    schlecht.append(entscheide(g, pid, "reject", edited_args={"daily_budget_eur": 90})[0])
    offen = (lese_proposal_status(g, pid, jetzt_ts=T0) or {})["status"]
    check("Unbekanntes Feld oder ein geänderter Wert ohne „edit“: 400, nichts ist entschieden, das Protokoll nennt es",
          schlecht == [400] * 4 and offen == "PENDING_APPROVAL" and events(g).count("decision.rejected_bad_request") == 4, f"{schlecht} {offen}")
    code, _ = entscheide(g, pid, "edit", edited_args={"daily_budget_eur": 90}, ticket_ttl_seconds=600, reichweite="inhalt")
    check("Gegenprobe: alle erlaubten Felder zusammen gehen", code == 200, str(code))

    # 12. Ohne Klick liefen mehr Fälle durch, als /live zuerst zeigt: auch der älteste lässt sich ansehen und melden
    g = neues_gate()
    vorschlag(g, "j1")
    with g._connect() as conn:
        spalten = [r[1] for r in conn.execute("PRAGMA table_info(proposals)")]
        zeile = dict(conn.execute("SELECT * FROM proposals").fetchone())
        for i in range(52):
            neue = {**zeile, "proposal_id": f"prop-ohne-{i:02}", "idempotency_key": f"ohne-{i}", "vorschlag_id": f"ohne-{i}", "status": "AUTO_APPROVED", "created_at": T0 + i}
            conn.execute(f"INSERT INTO proposals ({', '.join(spalten)}) VALUES ({', '.join('?' * len(spalten))})", [neue[s] for s in spalten])
    server = erstelle_server(g, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def uebersicht(frage: str) -> tuple[int, list[str]]:
        code, r = ruf(server.server_address[1], "/v1/live/overview" + frage)
        return code, [f["proposal_id"] for f in (r.get("ohne_klick") or {"faelle": []})["faelle"]]
    erste, alle = uebersicht("")[1], uebersicht("?ohne_klick=100")[1]
    check("52 Fälle ohne Klick: zuerst die 50 neuesten, auf Wunsch auch die ältesten",
          len(erste) == 50 and len(alle) == 52 and alle[:50] == erste and alle[-1] == "prop-ohne-00", f"{len(erste)} {len(alle)}")
    codes = [uebersicht(f"?ohne_klick={w}")[0] for w in ("0", "-1", "abc", "1e9", "99999999999999999999", "%D9%A3")]
    check("Keine brauchbare Zahl: 400 statt Absturz", codes == [400] * 6, str(codes))
    server.shutdown()
    server.server_close()

    # 13. Der Proxy wartet nicht mehr, das Gate legt die Karte trotzdem an: der Agent darf nicht „nichts eingereicht“ lesen
    g = neues_gate()
    server = erstelle_server(g, port=0)
    server.handle_error = lambda *_: None  # der Proxy legt hier mit Absicht vorher auf
    threading.Thread(target=server.serve_forever, daemon=True).start()
    proxy = GateClient(f"http://127.0.0.1:{server.server_address[1]}", AGENT)
    anlegen = g.erstelle_proposal

    def spaet_antworten(*a: object, **k: object) -> tuple[int, dict]:
        antwort = anlegen(*a, **k)
        time.sleep(1.5)
        return antwort
    g.erstelle_proposal = spaet_antworten
    lange, mcp_gate_proxy.HTTP_TIMEOUT_SEKUNDEN = mcp_gate_proxy.HTTP_TIMEOUT_SEKUNDEN, 0.5
    offen = ueber_proxy()
    mcp_gate_proxy.HTTP_TIMEOUT_SEKUNDEN, g.erstelle_proposal = lange, anlegen
    check("Zeit um, aber die Karte liegt da: der Proxy sagt „offen“, und dasselbe noch einmal ergibt keine zweite Karte",
          offen["error"] == "gate_antwortet_nicht" and "nichts eingereicht" not in offen["grund"] and ueber_proxy()["dedupliziert"] is True
          and len(liste_offene_proposals(g)) == 1, str(offen))
    server.shutdown()
    server.server_close()
    weg = ueber_proxy()
    check("Gegenprobe: läuft das Gate gar nicht, heißt es weiter „nichts eingereicht“", weg["error"] == "gate_unreachable" and "nichts eingereicht" in weg["grund"], str(weg))

    # Alltag 1 (24.12.): je Person ein Token. Sonst steht im Protokoll nur „Reviewer“, und niemand weiß, wer geklickt hat.
    personen = {"token-von-anna": "anna", "token-von-ben": "ben"}
    try:
        g = FreigabeGate(db_pfad=Path(tempfile.mkdtemp(prefix="personen-")) / "gate.sqlite", audit_pfad=Path(tempfile.mkdtemp(prefix="personen-")) / "audit.jsonl",
                         weitere_reviewer_tokens=personen)
    except TypeError as err:
        g = None
        check("Je Person ein Reviewer-Token", False, str(err))
    if g:
        rollen = [g.identifiziere_akteur(t) for t in ("token-von-anna", "token-von-ben", REVIEWER, AGENT, EXECUTOR, "token-von-ann")]
        check("Je Person ein Reviewer-Token. Das alte gilt weiter, Agent und Worker werden nie Reviewer", rollen == [
            ("reviewer", "anna"), ("reviewer", "ben"), ("reviewer", "account-team@agentur.example"), ("agent", "ad-ops-agent"), ("executor", "ausfuehr-worker"), None], str(rollen))
        _, ja = vorschlag(g, "p-ja", 95, int(time.time()))
        _, nein = vorschlag(g, "p-nein", 120, int(time.time()))
        server = erstelle_server(g, port=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_address[1]
        c_ja, _ = ruf(port, "/v1/live/decide", {"proposal_id": ja["proposal_id"], "decision": "approve", "notiz": "Budget geprüft", "display_hash": g.anzeige_hash(ja["proposal_id"])},
                      "token-von-anna")
        c_nein, _ = ruf(port, "/v1/live/decide", {"proposal_id": nein["proposal_id"], "decision": "reject", "notiz": "zu hoch"}, "token-von-ben")
        _, neu = vorschlag(g, "p-neu", 130, int(time.time()) + 13 * 3600)
        _, sicht = ruf(port, "/v1/live/overview", None, "token-von-ben")
        _, agent = ruf(port, f"/v1/proposals/{ja['proposal_id']}/status", None, AGENT)
        g.loese_not_aus("token-von-anna", "Kurz angehalten")
        halt = [ruf(port, "/v1/not-aus", None, t)[1] for t in (AGENT, "token-von-ben")]
        server.shutdown()
        server.server_close()
        verlauf = {x["proposal_id"]: (x.get("von"), x.get("entscheidung")) for x in sicht["letzte"]}
        wer = {(e["event"], e["akteur_id"]) for e in g.lese_audit_log()}
        karte = next(p for p in sicht["proposals"] if p["proposal_id"] == neu["proposal_id"])
        check("Verlauf, Protokoll und die nächste Karte nennen die Person, die entschieden hat", (c_ja, c_nein) == (200, 200)
              and verlauf[ja["proposal_id"]] == ("anna", "freigegeben") and verlauf[nein["proposal_id"]] == ("ben", "abgelehnt")
              and {("decision.approved", "anna"), ("decision.rejected", "ben")} <= wer and (karte["frueheres_nein"] or {}).get("von") == "ben" and sicht.get("ich") == "ben",
              f"{verlauf} {karte['frueheres_nein']} ich {sicht.get('ich')}")
        check("Der Agent erfährt weiter nicht, wer entschieden hat", "anna" not in str(agent) + str(halt[0]) and agent["status"] == "EXECUTED"
              and halt[0]["aktiv"] and halt[1].get("von") == "anna", f"{agent.get('status')} {halt}")

    def startet(**mehr: object) -> bool:
        try:
            t = Path(tempfile.mkdtemp(prefix="doppelt-"))
            FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl", **mehr)
            return True
        except ValueError:
            return False
        except TypeError:
            return True
    doppelt = {"Agent": {"weitere_reviewer_tokens": {AGENT: "anna"}}, "Worker": {"weitere_reviewer_tokens": {EXECUTOR: "anna"}},
               "Reviewer": {"weitere_reviewer_tokens": {REVIEWER: "anna"}}, "zweiter Agent": {"weitere_agent_tokens": {"x-token": "b"}, "weitere_reviewer_tokens": {"x-token": "anna"}},
               "Agent gleich Reviewer": {"agent_token": REVIEWER}, "ohne Namen": {"weitere_reviewer_tokens": {"x-token": " "}}, "leeres Token": {"weitere_reviewer_tokens": {"": "anna"}}}
    los = [name for name, mehr in doppelt.items() if startet(**mehr)]
    check("Ein Token für zwei Rollen, ohne Namen oder leer: das Gate startet nicht. Gegenprobe: verschiedene Tokens gehen", not los and startet(weitere_reviewer_tokens=personen), f"startet trotzdem: {los}")
    # 30.12.: zwei Token, ein Name. Im Protokoll wären zwei Menschen dieselbe Person, und die Drosselung zählte sie zusammen.
    gleich = {"zwei Reviewer": {"weitere_reviewer_tokens": {"t-1": "anna", "t-2": "anna"}}, "nur anders geschrieben": {"weitere_reviewer_tokens": {"t-1": "Anna", "t-2": "anna "}},
              "Reviewer heißt wie ein Agent": {"weitere_agent_tokens": {"t-1": "anna"}, "weitere_reviewer_tokens": {"t-2": "anna"}},
              **{f"heißt wie {n}": {"weitere_reviewer_tokens": {"t-1": n}} for n in ("ad-ops-agent", "account-team@agentur.example", "ausfuehr-worker")}}
    los = [name for name, mehr in gleich.items() if startet(**mehr)]
    check("Zwei Token mit demselben Namen: das Gate startet nicht", not los, f"startet trotzdem: {los}")
    lies = getattr(gate_server, "lies_personen", lambda _text: None)
    gelesen = []
    for text in ("", "anna=eins, ben=zwei=drei", "anna", "=eins", "anna=", "anna=eins,ben=eins"):
        try:
            gelesen.append(lies(text))
        except ValueError:
            gelesen.append("nein")
    check("GATE_REVIEWER_PERSONEN: „anna=token, ben=token“, alles Halbe hält den Start an", gelesen == [{}, {"eins": "anna", "zwei=drei": "ben"}, "nein", "nein", "nein", "nein"], str(gelesen))

    # Alltag 2 (24.12.): nach einem falschen Ja lief der falsche Wert bis zu 12 Stunden. Genau zurück geht jetzt sofort, einmal, mit Klick.
    H = 3600

    def falsches_ja(auf: int = 240) -> FreigabeGate:
        """Budget 80, freigegeben und ausgeführt auf `auf`, um T0."""
        g = neues_gate()
        g.simuliere_externe_aenderung(MANDANT, "skiurlaub-tirol", 80)
        _, p = vorschlag(g, "falsch", auf)
        ausfuehren(g, entscheide(g, p["proposal_id"])[1])
        return g

    def ja_und_los(g: FreigabeGate, p: dict, ts: int) -> int:
        _, d = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"decision": "approve", "notiz": "Das war ein Fehlklick", "display_hash": g.anzeige_hash(p["proposal_id"])}, jetzt_ts=ts)
        return g.fuehre_aus(EXECUTOR, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "args": d.get("final_args"), "ticket": d.get("ticket")}, jetzt_ts=ts)[0]

    def budget(g: FreigabeGate) -> int:
        return g.lese_ziel_zustand(MANDANT, "skiurlaub-tirol")["daily_budget_eur"]
    g = falsches_ja()
    andere = [vorschlag(g, f"anders-{b}", b, T0 + H) for b in (79, 81, 120, 241)]
    zurueck = [vorschlag(falsches_ja(), "zurueck", 80, T0 + ts)[0] for ts in (0, 60, 6 * H, 12 * H - 1)]
    check("Zurück auf den Wert vor der letzten Änderung geht in den 12 Stunden, jeder andere Wert nicht. Die Absage nennt den Weg zurück",
          zurueck == [202] * 4 and all(c == 409 and d["code"] == "ads_budget_cooldown" and "80 EUR" in d["grund"] for c, d in andere), f"{zurueck} {[c for c, _ in andere]} {andere[0][1].get('grund')}")
    _, k = vorschlag(g, "zurueck", 80, T0 + H)
    zeilen = [z for z in (k.get("validate_only") or {}).get("pruefstand", []) if z["status"] == "korrektur"]
    check("Die Korrektur wartet auf Stufe 3 auf einen Menschen und heißt auf der Karte so", k.get("outcome") == "PENDING_APPROVAL" and k["risiko"]["stufe"] == 3
          and len(zeilen) == 1 and "80 EUR" in zeilen[0]["text"], str(zeilen or k))
    if zeilen:
        code = ja_und_los(g, k, T0 + H + 60)
        hin_und_her = [vorschlag(g, f"noch-{b}", b, T0 + 2 * H) for b in (240, 80, 90)]
        check("Einmal je Änderung: nach der Korrektur steht 80, und 240 geht nicht wieder ohne die 12 Stunden", code == 200 and budget(g) == 80
              and [c for c, _ in hin_und_her] == [409] * 3 and "sofort" not in hin_und_her[0][1]["grund"], f"{code} {budget(g)} {hin_und_her[0]}")
        c, spaeter = vorschlag(g, "spaeter", 240, T0 + 14 * H)
        ja_und_los(g, spaeter, T0 + 14 * H)
        check("Nach einer neuen, gewöhnlichen Änderung gibt es wieder genau eine Korrektur", c == 202 and budget(g) == 240 and vorschlag(g, "wieder", 80, T0 + 15 * H)[0] == 202, f"{c} {budget(g)}")

        g = falsches_ja()  # in derselben Sekunde geht eine zweite Kampagne von 70 auf denselben Betrag
        g.simuliere_externe_aenderung(MANDANT, "winter-spa-tirol", 70)
        ausfuehren(g, entscheide(g, vorschlag_fuer(g, "winter-spa-tirol", 240)["proposal_id"])[1])
        zwei = [vorschlag(g, f"zwei-{b}", b, T0 + H)[0] for b in (70, 80)]
        check("„Der Wert davor“ ist der dieser Kampagne, nicht der einer anderen aus derselben Sekunde",
              g.lese_ziel_zustand(MANDANT, "winter-spa-tirol")["daily_budget_eur"] == 240 and zwei == [409, 202], str(zwei))

        # Alle anderen Prüfungen bleiben
        g = falsches_ja()
        _, k = vorschlag(g, "zurueck", 80, T0 + H)
        aendern = {b: g.entscheide_proposal(REVIEWER, k["proposal_id"], {"decision": "edit", "notiz": "Lieber anders", "display_hash": g.anzeige_hash(k["proposal_id"]),
                                                                       "edited_args": {"daily_budget_eur": b}}, jetzt_ts=T0 + H) for b in (90, 240)}
        fremd = g.entscheide_proposal(REVIEWER, vorschlag_fuer(g, "winter-spa-tirol", 80)["proposal_id"], {"decision": "edit", "notiz": "Lieber hier", "display_hash": "x",
                                                                                                          "edited_args": {"campaign_id": "skiurlaub-tirol"}}, jetzt_ts=T0 + H)
        check("Beim Ändern auf der Karte gilt die Ausnahme nicht: weder ein anderer Betrag noch eine Karte für eine andere Kampagne",
              [d.get("error") for _, d in aendern.values()] == ["ads_budget_cooldown"] * 2 and fremd[1].get("error") == "ads_budget_cooldown", f"{aendern} {fremd}")
        gleich = g.entscheide_proposal(REVIEWER, k["proposal_id"], {"decision": "edit", "notiz": "So lassen", "display_hash": g.anzeige_hash(k["proposal_id"]),
                                                                    "edited_args": {"daily_budget_eur": 80}}, jetzt_ts=T0 + H)
        check("Gegenprobe: „ändern“ auf denselben Wert bleibt die Korrektur", gleich[0] == 200, str(gleich)[:200])
        g = falsches_ja()
        _, k = vorschlag(g, "zurueck", 80, T0 + H)
        g.loese_not_aus(REVIEWER, "Zahlen stimmen nicht", jetzt_ts=T0 + H)
        halt = entscheide(g, k["proposal_id"])[0]
        g = falsches_ja()
        g.simuliere_externe_aenderung(MANDANT, "skiurlaub-tirol", 200)
        extern = vorschlag(g, "zurueck", 80, T0 + H)
        g = neues_gate()
        g.simuliere_externe_aenderung(MANDANT, "skiurlaub-tirol", 80)
        entscheide(g, vorschlag(g, "nein", 80)[1]["proposal_id"], "reject")
        ausfuehren(g, entscheide(g, vorschlag(g, "falsch", 240)[1]["proposal_id"])[1])
        gesperrt = vorschlag(g, "zurueck", 80, T0 + H)
        check("Not-Aus, eine Änderung von außen und ein früheres Nein halten auch die Korrektur auf", (halt, extern[0], gesperrt[0]) == (423, 409, 403),
              f"Not-Aus {halt}, von außen {extern[0]}, Nein {gesperrt[0]}")

    # Alltag 5 (24.12.): ein geteilter Link zeigt Titel, Satz und Bild. Ohne absolute Adresse findet ihn das andere Netz nicht.
    kopf = (Path(__file__).resolve().parent / "index.html").read_text(encoding="utf-8").split("</head>")[0]
    og = dict(re.findall(r'<meta property="og:([a-z:]+)" content="([^"]+)"', kopf))
    seite = "https://edgesseeker.github.io/freigabe-cockpit-demo/"
    bild = Path(__file__).resolve().parent / og.get("image", "").removeprefix(seite)
    masse = struct.unpack(">II", bild.read_bytes()[16:24]) if bild.is_file() else None
    check("Link-Vorschau: Titel, Satz und Adresse stehen im Kopf, das Bild liegt daneben und ist so groß wie angegeben", og.get("url") == seite
          and og.get("title") == re.search("<title>(.+?)</title>", kopf)[1] and bool(og.get("description")) and og.get("image", "").startswith(seite)
          and masse == (1200, 627) == (int(og.get("image:width", 0)), int(og.get("image:height", 0))), f"{og} {masse}")

    bestanden = sum(1 for _, ok in ergebnisse if ok)
    print(f"\nErgebnis (Offene Punkte): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL else 1


if __name__ == "__main__":
    sys.exit(main())
