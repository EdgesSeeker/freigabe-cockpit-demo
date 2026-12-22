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

ERWARTETE_ANZAHL = 9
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

    bestanden = sum(1 for _, ok, _ in ergebnisse if ok)
    print(f"\nErgebnis (Sperre): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL else 1


if __name__ == "__main__":
    sys.exit(main())
