"""Testreihe Sperre (17.12.): eine Ablehnung gilt immer, beim Anlegen, Freigeben und Ausführen.

Die Abläufe stammen aus einer Zustandsanalyse des Gates. Ohne den Fix in gate_core.py sind I3a, I3a mit gleicher ID, I3b und F5 rot.
Dazu Gegenproben, dass der Fix nichts anderes sperrt: fremder Inhalt geht weiter durch, die Audit-Kette bleibt gültig.
Läuft ohne Zusatzpakete: python test_sperre.py
"""

from __future__ import annotations

import sqlite3
import sys
import tempfile
from pathlib import Path

from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import DEMO_EXECUTOR_TOKEN as EXECUTOR
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from gate_core import FreigabeGate

ERWARTETE_ANZAHL = 18
ergebnisse: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok, detail))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail:
        print(f"          {detail}")


def neues_gate() -> FreigabeGate:
    t = Path(tempfile.mkdtemp(prefix="sperre-"))
    return FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl")


def vorschlag(g: FreigabeGate, vid: str, budget: int, schluessel: str | None = None) -> tuple[int, dict]:
    return g.erstelle_proposal(AGENT, {
        "mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "vorschlag_id": vid,
        "idempotency_key": schluessel or vid, "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": budget},
    })


def entscheide(g: FreigabeGate, pid: str, art: str, notiz: str = "geprüft", **extra) -> tuple[int, dict]:
    return g.entscheide_proposal(REVIEWER, pid, {"decision": art, "notiz": notiz, "display_hash": g.anzeige_hash(pid), **extra})


def fuehre_aus(g: FreigabeGate, freigabe: dict) -> tuple[int, dict]:
    return g.fuehre_aus(EXECUTOR, {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget",
                                   "args": freigabe["final_args"], "ticket": freigabe["ticket"]})


def budget(g: FreigabeGate) -> int | None:
    conn = sqlite3.connect(g.db_pfad)
    conn.row_factory = sqlite3.Row
    try:
        return g._lese_ziel_zustand_in_conn(conn, "alpenblick-hotel", "skiurlaub-tirol").get("daily_budget_eur")
    finally:
        conn.close()


def events(g: FreigabeGate) -> list[str]:
    return [e["event"] for e in g.lese_audit_log()]


def ziel_nein() -> None:
    """Ein Nein mit Reichweite „ziel“: gilt je Mandant, Werkzeug und Ziel für jeden Betrag, bis ein Mensch es aufhebt."""
    g = neues_gate()
    _, frei = vorschlag(g, "z-frei", 90)
    _, freigabe = entscheide(g, frei["proposal_id"], "approve")
    _, offen = vorschlag(g, "z-offen", 95)
    _, nein = vorschlag(g, "z-nein", 120)
    c_wort, _ = entscheide(g, nein["proposal_id"], "reject", reichweite="alles")
    c_ja, _ = entscheide(g, offen["proposal_id"], "approve", reichweite="ziel")
    c, d = entscheide(g, nein["proposal_id"], "reject", "Kunde Muster will das intern klären", reichweite="ziel")
    check("Ziel-Nein: nur 'inhalt' oder 'ziel', und 'ziel' nur beim Ablehnen", (c_wort, c_ja, c, d.get("reichweite")) == (400, 400, 200, "ziel"),
          f"alles {c_wort}, Freigabe {c_ja}, Ablehnung {c}")
    c, d = vorschlag(g, "z-121", 121)
    check("Ziel-Nein: auch ein anderer Betrag wird abgewiesen, die Notiz geht nicht an den Agenten",
          c == 403 and d.get("code") == "ziel_gesperrt" and "Muster" not in str(d), f"{c} {d}")
    c_offen, _ = entscheide(g, offen["proposal_id"], "approve")
    c_lauf, _ = fuehre_aus(g, freigabe)
    check("Ziel-Nein: eine offene Karte und eine alte Freigabe zum selben Ziel wirken nicht mehr", (c_offen, c_lauf) == (403, 403) and budget(g) not in (90, 95),
          f"freigeben {c_offen}, ausführen {c_lauf}, Budget {budget(g)}")

    def anders(vid: str, **neu: object) -> int:
        return g.erstelle_proposal(AGENT, {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "vorschlag_id": vid, "idempotency_key": vid,
                                           "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 121}, **neu})[0]
    codes = (anders("z-pause", tool_name="google_ads.pause_campaign", args={"campaign_id": "skiurlaub-tirol"}),
             anders("z-spa", args={"campaign_id": "winter-spa-tirol", "daily_budget_eur": 121}))
    check("Gegenprobe: Pausieren und die andere Kampagne gehen weiter", codes == (202, 202), str(codes))

    bereich = {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "ziel": "skiurlaub-tirol"}
    codes = (g.hebe_ziel_sperre_auf(AGENT, {**bereich, "grund": "Ich brauche das"})[0], g.hebe_ziel_sperre_auf(REVIEWER, bereich)[0],
             g.hebe_ziel_sperre_auf(REVIEWER, {**bereich, "ziel": "skiurlaub-tirl", "grund": "Mit dem Kunden geklärt"})[0], anders("z-noch"))
    check("Aufheben: nicht durch den Agenten, nicht ohne Grund, nicht mit falschem Ziel", codes == (403, 400, 409, 403), str(codes))
    c, _ = g.hebe_ziel_sperre_auf(REVIEWER, {**bereich, "grund": "Mit dem Kunden geklärt"})
    c_lauf, d = fuehre_aus(g, freigabe)
    check("Nach dem Aufheben lebt die alte Freigabe nicht wieder auf", (c_lauf, d.get("error")) == (409, "ticket_verworfen") and budget(g) != 90, f"{c_lauf} {d}")
    c_neu, _ = vorschlag(g, "z-neu", 121)
    c_alt, _ = vorschlag(g, "z-alt", 120)
    check("Nach dem Aufheben geht 121 wieder, die abgelehnten 120 bleiben gesperrt, beides steht im Protokoll",
          (c, c_neu, c_alt) == (200, 202, 403) and not g.liste_ziel_sperren() and "ziel_sperre.aufgehoben" in events(g)
          and any(e.get("reichweite") == "ziel" for e in g.lese_audit_log()) and g.pruefe_audit_kette()["gueltig"], f"{c}, 121 {c_neu}, 120 {c_alt}")

    g = neues_gate()
    seite = {"mandant_id": "alpenblick-hotel", "tool_name": "cms.publish_page"}
    karten = [g.erstelle_proposal(AGENT, {**seite, "vorschlag_id": f"i{n}", "idempotency_key": f"i{n}", "args": {"slug": "hotels/İzmir", "titel": f"Titel {n}"}})[1]
              for n in (1, 2)]
    entscheide(g, karten[0]["proposal_id"], "reject", "Seite wird umgebaut", reichweite="ziel")
    entscheide(g, karten[1]["proposal_id"], "reject", "", reichweite="ziel")
    sperren = g.liste_ziel_sperren()
    check("Ein zweites Nein zum selben Ziel löscht den ersten Grund nicht", [s["notiz"] for s in sperren] == ["Seite wird umgebaut"], str(sperren))
    c, _ = g.hebe_ziel_sperre_auf(REVIEWER, {**seite, "ziel": sperren[0]["ziel"], "grund": "Umbau ist fertig"}) if sperren else (0, {})
    check("Jede Sperre lässt sich aufheben, auch bei einem Namen mit İ", c == 200, str(c))


def main() -> int:
    print("Testreihe Sperre: eine Ablehnung gilt beim Anlegen, Freigeben und Ausführen")

    # I3a: zwei Vorschläge mit gleichem Inhalt, einer wird abgelehnt, der andere darf nicht mehr freigegeben werden
    g = neues_gate()
    _, p1 = vorschlag(g, "v1", 120)
    _, p2 = vorschlag(g, "v2", 120)
    r1, _ = entscheide(g, p1["proposal_id"], "reject", "zu hoch")
    c3, _ = vorschlag(g, "v3", 120)
    c, d = entscheide(g, p2["proposal_id"], "approve")
    check("I3a Geschwister mit gleichem Inhalt: Freigeben nach der Ablehnung ergibt 403 content_blocked",
          r1 == 200 and c3 == 403 and c == 403 and d.get("error") == "content_blocked" and "decision.denied_blocked" in events(g),
          f"reject {r1}, neu {c3}, approve {c} {d.get('error')}")
    c_nochmal, _ = entscheide(g, p2["proposal_id"], "reject", "mitgesperrt")
    check("I3a der gesperrte Geschwister bleibt offen und lässt sich ablehnen",
          c_nochmal == 200, f"reject Geschwister {c_nochmal}")

    # I3a mit gleicher vorschlag_id und anderem Inhalt
    g = neues_gate()
    _, q1 = vorschlag(g, "gleich", 120, "a1")
    _, q2 = vorschlag(g, "gleich", 130, "a2")
    entscheide(g, q1["proposal_id"], "reject", "nein")
    c, d = entscheide(g, q2["proposal_id"], "approve")
    check("I3a gleiche vorschlag_id, anderer Inhalt: Freigeben ergibt 403", c == 403 and d.get("error") == "content_blocked",
          f"approve {c} {d.get('error')}")

    # I3b: Ticket schon ausgestellt, danach wird derselbe Inhalt abgelehnt, Ausführen schreibt nichts
    g = neues_gate()
    vorher = budget(g)
    _, b0 = vorschlag(g, "b0", 120)
    _, frei = entscheide(g, b0["proposal_id"], "approve", "erst ja")
    _, b1 = vorschlag(g, "b1", 120)
    entscheide(g, b1["proposal_id"], "reject", "doch nein")
    c, e = fuehre_aus(g, frei)
    check("I3b Ticket vor der Ablehnung ausgestellt: Ausführen ergibt 403, das Budget bleibt",
          c == 403 and e.get("error") == "content_blocked" and budget(g) == vorher and "execute.blocked_content" in events(g),
          f"execute {c} {e.get('error')}, Budget {vorher} -> {budget(g)}")
    c2, _ = fuehre_aus(g, frei)
    check("I3b auch ein zweiter Versuch mit demselben Ticket schreibt nichts", c2 == 403 and budget(g) == vorher, f"zweiter Versuch {c2}")

    # F5: Edit auf einen abgelehnten Inhalt
    g = neues_gate()
    _, x1 = vorschlag(g, "x1", 150)
    entscheide(g, x1["proposal_id"], "reject", "150 nein")
    _, x2 = vorschlag(g, "x2", 90)
    c, d = entscheide(g, x2["proposal_id"], "edit", "lieber 150", edited_args={"daily_budget_eur": 150})
    c_ok, d_ok = entscheide(g, x2["proposal_id"], "edit", "dann 95", edited_args={"daily_budget_eur": 95})
    check("F5 Edit auf den gesperrten Inhalt ergibt 403, ein Edit auf freien Inhalt geht danach",
          c == 403 and d.get("error") == "content_blocked" and c_ok == 200 and d_ok.get("final_args", {}).get("daily_budget_eur") == 95,
          f"edit 150 {c}, edit 95 {c_ok}")

    # Gegenproben: der Fix sperrt nur, was abgelehnt ist
    g = neues_gate()
    _, a = vorschlag(g, "frei-a", 120)
    _, b = vorschlag(g, "frei-b", 110)
    entscheide(g, a["proposal_id"], "reject", "nein")
    c, d = entscheide(g, b["proposal_id"], "approve")
    ce, e = fuehre_aus(g, d) if c == 200 else (0, {})
    check("Gegenprobe: anderer Inhalt wird weiter freigegeben und ausgeführt", c == 200 and ce == 200 and budget(g) == 110,
          f"approve {c}, execute {ce}, Budget {budget(g)}")
    check("Gegenprobe: die Audit-Kette bleibt gültig, mit allen neuen Einträgen", g.pruefe_audit_kette()["gueltig"], "")
    g2 = neues_gate()
    _, s1 = vorschlag(g2, "s1", 120)
    _, f1 = entscheide(g2, s1["proposal_id"], "approve")
    c, _ = fuehre_aus(g2, f1)
    c_rep, e_rep = fuehre_aus(g2, f1)
    check("Gegenprobe: ohne Ablehnung läuft ein Ticket einmal, danach greift weiter Replay 409",
          c == 200 and c_rep == 409 and e_rep.get("error") == "replay_blocked", f"{c}, dann {c_rep} {e_rep.get('error')}")

    ziel_nein()

    bestanden = sum(1 for _, ok, _ in ergebnisse if ok)
    print(f"\nErgebnis (Sperre): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL else 1


if __name__ == "__main__":
    sys.exit(main())
