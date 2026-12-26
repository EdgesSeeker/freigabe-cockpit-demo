"""Prüfungen zu Lücke 2 (24.12.): in /live gibt es Knöpfe für Abgleichen, Klären und Not-Aus.

Prüft den Weg über HTTP: was die Übersicht liefert, was die Seite enthält und dass die Knöpfe dieselben Adressen rufen,
die das Gate schon prüft. Den echten Klick prüft test_browser.py in Chromium.
Läuft ohne Zusatzpakete: python test_live_knoepfe.py
Exit 0 nur, wenn alle Prüfungen bestanden sind und keine fehlt.
"""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import gate_core
from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from gate_core import UNKNOWN_FRIST_SEK, FreigabeGate
from gate_server import erstelle_server

ERWARTETE_ANZAHL = 24
MANDANT = "alpenblick-hotel"
ergebnisse: list[tuple[str, bool]] = []
_OHNE_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail and not ok:
        print(f"          {detail}")


def ruf(port: int, pfad: str, body: dict | None = None, token: str = REVIEWER) -> tuple[int, dict | str]:
    req = urllib.request.Request(f"http://127.0.0.1:{port}{pfad}", data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "X-Api-Token": token})
    try:
        with _OHNE_PROXY.open(req, timeout=10) as r:
            code, roh = r.status, r.read().decode()
    except urllib.error.HTTPError as err:
        code, roh = err.code, err.read().decode()
    return code, (roh if roh.startswith("<!") else json.loads(roh or "{}"))


def unklarer_vorgang(g: FreigabeGate, port: int, vid: str, kampagne: str, budget: int, art: str) -> str:
    """Freigeben, während die Antwort des Ziels verloren geht. art: 'angekommen', 'nichts' oder 'anders' (jemand ändert dazwischen)."""
    echt = g._schreibe_simuliertes_ziel

    def ziel(**k: object) -> None:
        if art == "angekommen":
            echt(**k)
        if art == "anders":
            g.simuliere_externe_aenderung(MANDANT, kampagne, 77)
        raise TimeoutError("Antwort verloren")

    g.ziel_schreiben = ziel
    _, p = ruf(port, "/v1/proposals", {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": vid,
                                       "idempotency_key": vid, "args": {"campaign_id": kampagne, "daily_budget_eur": budget}}, AGENT)
    ruf(port, "/v1/live/decide", {"proposal_id": p["proposal_id"], "decision": "approve", "notiz": "Budget geprüft",
                                  "display_hash": g.anzeige_hash(p["proposal_id"])})
    g.ziel_schreiben = echt
    return p["proposal_id"]


def main() -> int:
    t = Path(tempfile.mkdtemp(prefix="live-knoepfe-"))
    g = FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl")
    server = erstelle_server(g, port=0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        _, seite = ruf(port, "/live")
        for pfad, wort in (("/v1/reconcile", "Im Ziel nachlesen"), ("/v1/resolve", "Ist angekommen"), ("/v1/not-aus", "Not-Aus auslösen")):
            check(f"Die Seite ruft {pfad} und hat den Knopf „{wort}“", pfad in seite and wort in seite)

        _, u = ruf(port, "/v1/live/overview")
        check("Übersicht: ohne Vorfall ist die Liste unklar leer und der Not-Aus aus",
              u.get("unklar") == [] and u.get("not_aus") == {"aktiv": False}, f"{u.get('unklar')} {u.get('not_aus')}")

        # Abgleichen
        pid = unklarer_vorgang(g, port, "u1", "skiurlaub-tirol", 100, "angekommen")
        _, u = ruf(port, "/v1/live/overview")
        zeile = next(iter(u.get("unklar") or []), {})
        check("Übersicht: der Vorgang mit unklarem Ausgang steht da, mit Werkzeug, Werten und Frist",
              zeile.get("proposal_id") == pid and zeile.get("status") == "OUTCOME_UNKNOWN" and zeile.get("args", {}).get("daily_budget_eur") == 100
              and zeile.get("mensch_ab", 0) > time.time(), str(zeile))
        check("Übersicht: vorher und jetzt aus dem Ziel, damit der Mensch vergleichen kann",
              (zeile.get("budget_vorher"), zeile.get("budget_jetzt")) == (80, 100), str(zeile))
        check("Übersicht: kein Ticket in der Zeile", "ticket" not in json.dumps(zeile))
        c, r = ruf(port, "/v1/reconcile", {"proposal_id": pid})
        _, u = ruf(port, "/v1/live/overview")
        check("Nach dem Abgleich ist der Vorgang aus der Liste, das Ergebnis steht bei den Entscheidungen",
              c == 200 and r["status"] == "RECONCILED_OK" and u.get("unklar") == [] and u["letzte"][0]["status"] == "RECONCILED_OK", f"{c} {u.get('unklar')}")

        # Klären: erst eskaliert, dann von Hand
        pid = unklarer_vorgang(g, port, "u2", "winter-spa-tirol", 70, "anders")
        c1, r1 = ruf(port, "/v1/reconcile", {"proposal_id": pid})
        check("Unklarer Abgleich in der Frist: 202, der Vorgang bleibt in der Liste", c1 == 202 and r1["status"] == "OUTCOME_UNKNOWN", f"{c1}")
        with g._connect() as conn:
            conn.execute("UPDATE dispatches SET unklar_seit = ? WHERE proposal_id = ?", (int(time.time()) - UNKNOWN_FRIST_SEK - 5, pid))
        ruf(port, "/v1/reconcile", {"proposal_id": pid})
        _, u = ruf(port, "/v1/live/overview")
        zeile = next(iter(u.get("unklar") or []), {})
        check("Nach der Frist steht der Vorgang als „Mensch klärt“ in der Liste", zeile.get("status") == "ESCALATED_MANUAL", str(zeile))
        c, _ = ruf(port, "/v1/resolve", {"proposal_id": pid, "ergebnis": "nicht_ausgefuehrt", "notiz": "im Konto nachgesehen"})
        _, u = ruf(port, "/v1/live/overview")
        check("Nach dem Klären ist die Liste leer", c == 200 and u.get("unklar") == [], f"{c} {u.get('unklar')}")

        # Not-Aus
        c, _ = ruf(port, "/v1/not-aus", {"aktion": "ausloesen", "grund": "Zahlen stimmen nicht"})
        _, u = ruf(port, "/v1/live/overview")
        n = u.get("not_aus") or {}
        check("Übersicht: Not-Aus aktiv, mit Grund, Zeit und Person", c == 200 and n.get("aktiv") is True and n.get("grund") == "Zahlen stimmen nicht"
              and bool(n.get("seit")) and bool(n.get("von")), str(n))
        _, p = ruf(port, "/v1/proposals", {"mandant_id": MANDANT, "tool_name": "google_ads.pause_campaign", "vorschlag_id": "u3",
                                           "idempotency_key": "u3", "args": {"campaign_id": "winter-spa-tirol"}}, AGENT)
        c, r = ruf(port, "/v1/live/decide", {"proposal_id": p["proposal_id"], "decision": "approve", "notiz": "Kampagne geprüft",
                                             "display_hash": g.anzeige_hash(p["proposal_id"])})
        grund = r["entscheidung"]["grund"]
        check("Freigeben bei Not-Aus: 423, und die Meldung nennt den Grund", c == 423 and "Zahlen stimmen nicht" in grund, f"{c} {grund}")
        check("Die Meldung enthält keine rohe Unix-Zeit", not any(w.strip(":.,").isdigit() and len(w.strip(":.,")) >= 9 for w in grund.split()), grund)
        c, _ = ruf(port, "/v1/not-aus", {"aktion": "aufheben", "grund": "Zahlen sind geklärt"})
        _, u = ruf(port, "/v1/live/overview")
        check("Übersicht: nach dem Aufheben ist der Not-Aus aus", c == 200 and u.get("not_aus") == {"aktiv": False})
        c, _ = ruf(port, "/v1/live/overview", token=AGENT)
        check("Der Agent bekommt die Übersicht weiter nicht (403)", c == 403)

        # Früheres Nein: 121 nach abgelehnten 120 ist ein neuer Inhalt, aber der Mensch soll das Nein sehen
        def neu(vid: str, budget: int, kampagne: str = "skiurlaub-tirol", mandant: str = MANDANT) -> dict:
            return ruf(port, "/v1/proposals", {"mandant_id": mandant, "tool_name": "google_ads.set_budget", "vorschlag_id": vid, "idempotency_key": vid,
                                               "args": {"campaign_id": kampagne, "daily_budget_eur": budget}}, AGENT)[1]

        def nein(vid: str) -> dict | None:
            offene = {o["vorschlag_id"]: o for o in ruf(port, "/v1/live/overview")[1]["proposals"]}
            return offene[vid]["frueheres_nein"]
        with g._connect() as conn:  # der Abgleich oben hat die Kampagne schon geändert, die 12 Stunden Pause stören hier
            conn.execute("UPDATE target_state SET state_json = json_set(state_json, '$.last_budget_change_at', NULL)")
        p120 = neu("n120", 120)
        neu("n119", 119)
        vorher = nein("n119")
        ruf(port, "/v1/live/decide", {"proposal_id": p120["proposal_id"], "decision": "reject", "notiz": "zu teuer", "display_hash": g.anzeige_hash(p120["proposal_id"])})
        neu("n121", 121)
        n = nein("n121") or {}
        check("121 nach abgelehnten 120: die Karte nennt das frühere Nein mit Betrag und Notiz", (n.get("budget_eur"), n.get("notiz")) == (120, "zu teuer"), str(n))
        check("Auch eine Karte, die schon offen war, bekommt den Hinweis", vorher is None and (nein("n119") or {}).get("budget_eur") == 120, f"{vorher} {nein('n119')}")
        neu("n-andere", 70, "winter-spa-tirol")
        check("Ein anderes Ziel bekommt keinen Hinweis", nein("n-andere") is None)

        # Ein Werkzeug ohne Zielsystem darf nicht „ausgeführt“ heißen
        def freigeben(p: dict) -> tuple[dict, dict, dict]:
            _, d = ruf(port, "/v1/live/decide", {"proposal_id": p["proposal_id"], "decision": "approve", "notiz": "Inhalt geprüft", "display_hash": g.anzeige_hash(p["proposal_id"])})
            letzte = {e["proposal_id"]: e for e in ruf(port, "/v1/live/overview")[1]["letzte"]}
            return d, letzte.get(p["proposal_id"], {}), ruf(port, f"/v1/proposals/{p['proposal_id']}/status", token=AGENT)[1]
        time.sleep(1.1)  # ein Ticket aus derselben Sekunde wie der Not-Aus oben gilt nicht
        _, seite2 = ruf(port, "/v1/proposals", {"mandant_id": MANDANT, "tool_name": "cms.publish_page", "vorschlag_id": "seite", "idempotency_key": "seite",
                                                "args": {"slug": "winter", "titel": "Winter", "inhalt": "Text"}}, AGENT)
        alle = freigeben(seite2)
        check("Eine Seite ohne angeschlossenes CMS ist „nur protokolliert“: beim Klick, in der Liste und für den Agenten",
              [alle[0].get("ausgefuehrt"), alle[2].get("ausgefuehrt")] == [False] * 2 and [x.get("nur_protokolliert") for x in alle] == [True] * 3, str(alle))
        vorher = gate_core.WERKZEUGE_MIT_ZIEL
        gate_core.WERKZEUGE_MIT_ZIEL = (*vorher, "cms.publish_page")
        spaeter = ruf(port, f"/v1/proposals/{seite2['proposal_id']}/status", token=AGENT)[1].get("nur_protokolliert")
        gate_core.WERKZEUGE_MIT_ZIEL = vorher
        check("Wird später ein CMS angeschlossen, bleibt der alte Eintrag „nur protokolliert“", spaeter is True, str(spaeter))
        gleich = {"mandant_id": MANDANT, "tool_name": "cms.publish_page", "vorschlag_id": "gleich", "idempotency_key": "gleich", "args": {"slug": "n-gleich"}}
        ruf(port, "/v1/live/decide", {"proposal_id": ruf(port, "/v1/proposals", gleich, AGENT)[1]["proposal_id"], "decision": "reject", "notiz": "nein"})
        neu("n-gleich-k", 70, "n-gleich")
        haengt = ruf(port, "/v1/proposals", {**gleich, "vorschlag_id": "haengt", "idempotency_key": "haengt", "args": {"slug": "haengt"}}, AGENT)[1]["proposal_id"]
        ruf(port, f"/v1/proposals/{haengt}/decide", {"decision": "approve", "notiz": "Inhalt geprüft", "display_hash": g.anzeige_hash(haengt)})
        c_neu, d_neu = ruf(port, "/v1/live/retry", {"proposal_id": haengt})
        check("Auch im zweiten Anlauf heißt es „nur protokolliert“", (c_neu, d_neu.get("nur_protokolliert")) == (200, True), str(d_neu))
        check("Ein Nein zur Seite steht nicht bei der Kampagne mit demselben Namen", nein("n-gleich-k") is None)
        alle = freigeben(neu("mit-ziel", 75, "winter-spa-tirol"))
        check("Ein Budget steht wirklich im simulierten Ziel, dort steht das nicht", [x.get("nur_protokolliert") for x in alle] == [False] * 3, str(alle))
    finally:
        server.shutdown()
        server.server_close()
    bestanden = sum(1 for _, ok in ergebnisse if ok)
    print(f"\nErgebnis (Live-Knöpfe): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL else 1


if __name__ == "__main__":
    sys.exit(main())
