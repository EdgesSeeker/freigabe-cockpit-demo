"""Testreihe Grenzen (20.12.): Zustandsmatrix, Grenzwerte und fester Hash.

Diese Reihe ändert kein Verhalten. Sie hält fest, was das Gate heute an den Rändern tut:
- Matrix über alle 13 Zustände mal 7 Ereignisse. 9 Zellen sind gültig, die übrigen 82 werden abgelehnt.
  Bis Punkt 7 waren es 6 Ereignisse (72 Zellen, 7 gültig). Das siebte ist "klären" (POST /v1/resolve).
- Cooldown-Grenze 12,0 Stunden, Begründung ab 5 Zeichen, Fristen auf die Sekunde.
- Freigeben und Ablehnen gleichzeitig: genau eins gewinnt.
- Known-Answer-Test für erzeuge_payload_hash mit festem sha256-Wert.
Läuft ohne Zusatzpakete: python test_grenzen.py
"""

from __future__ import annotations

import sqlite3
import sys
import tempfile
import threading
from pathlib import Path

from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import ABGLEICH_MINDESTWARTE_SEK, DEMO_HMAC_SECRET, UNKNOWN_FRIST_SEK, FreigabeGate, ZielAbgelehnt, ZielUnklar
from gate_core import DEMO_EXECUTOR_TOKEN as EXECUTOR
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from handoff import erzeuge_payload_hash, signiere_ticket
from test_probelauf import bewaehre

ZUSTAENDE = (
    "PENDING_APPROVAL", "AUTO_APPROVED", "APPROVED", "REJECTED", "EXPIRED", "EXECUTING",
    "EXECUTED", "FAILED_DEFINITE", "OUTCOME_UNKNOWN", "RECONCILED_OK", "RECONCILED_NOT_EXECUTED", "ESCALATED_MANUAL",
    "LOGGED_ONLY",
)
EREIGNISSE = ("approve", "edit", "reject", "execute", "verwerfen", "abgleich", "klaeren")
# Gültige Zellen: (Zustand, Ereignis) -> erwarteter Folgezustand
GUELTIG = {
    ("PENDING_APPROVAL", "approve"): "APPROVED",
    ("PENDING_APPROVAL", "edit"): "APPROVED",
    ("PENDING_APPROVAL", "reject"): "REJECTED",
    ("EXPIRED", "reject"): "REJECTED",
    ("AUTO_APPROVED", "reject"): "REJECTED",  # „War falsch“ im Sammelbericht
    ("APPROVED", "execute"): "EXECUTED",
    ("APPROVED", "verwerfen"): "EXPIRED",
    ("OUTCOME_UNKNOWN", "abgleich"): "RECONCILED_NOT_EXECUTED",
    ("ESCALATED_MANUAL", "klaeren"): "RECONCILED_NOT_EXECUTED",  # Punkt 7 (20.12.): Ausgang aus ESCALATED_MANUAL
}
MANDANT, KAMPAGNE, T0 = "alpenblick-hotel", "skiurlaub-tirol", 1_800_000_000
ergebnisse: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok, detail))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail and not ok:
        print(f"          {detail}")


def neues_gate() -> FreigabeGate:
    t = Path(tempfile.mkdtemp(prefix="grenzen-"))
    return FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl")


def status(g: FreigabeGate, pid: str) -> str:
    conn = sqlite3.connect(g.db_pfad)
    try:
        return conn.execute("SELECT status FROM proposals WHERE proposal_id = ?", (pid,)).fetchone()[0]
    finally:
        conn.close()


def vorschlag(g: FreigabeGate, budget: int = 120, *, tool: str = "google_ads.set_budget", args: dict | None = None,
              ttl: int = 3600, jetzt: int = T0) -> tuple[int, dict]:
    args = args if args is not None else {"campaign_id": KAMPAGNE, "daily_budget_eur": budget}
    vid = f"v-{tool}-{sorted(args.items())}".replace(" ", "")
    return g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": tool, "vorschlag_id": vid, "idempotency_key": vid,
                                       "args": args, "proposal_ttl_seconds": ttl}, jetzt_ts=jetzt)


def bringe_in_zustand(g: FreigabeGate, ziel: str) -> tuple[str, dict | None]:
    """Führt einen Vorschlag über echte Aufrufe in den Zustand. Gibt proposal_id und (falls vorhanden) Freigabe zurück."""
    if ziel == "AUTO_APPROVED":
        bewaehre(g, T0 - 1000)  # Stufe 1 gilt erst nach dem Probelauf
        _, p = vorschlag(g, tool="cms.save_draft", args={"page": "entwurf/winter"})
        return p["proposal_id"], None
    ttl = 60 if ziel == "EXPIRED" else 3600
    tool = "cms.publish_page" if ziel == "LOGGED_ONLY" else "google_ads.set_budget"
    _, p = vorschlag(g, tool=tool, args={"slug": "winter"} if ziel == "LOGGED_ONLY" else None, ttl=ttl)
    pid = p["proposal_id"]
    if ziel == "PENDING_APPROVAL":
        return pid, None
    if ziel == "EXPIRED":
        g.entscheide_proposal(REVIEWER, pid, {"display_hash": g.anzeige_hash(pid), "decision": "approve", "notiz": "zu spät"}, jetzt_ts=T0 + 61)
        return pid, None
    if ziel == "REJECTED":
        g.entscheide_proposal(REVIEWER, pid, {"decision": "reject", "notiz": "nein danke"}, jetzt_ts=T0)
        return pid, None
    _, d = g.entscheide_proposal(REVIEWER, pid, {"display_hash": g.anzeige_hash(pid), "decision": "approve", "notiz": "geprüft"}, jetzt_ts=T0)
    if ziel == "APPROVED":
        return pid, d
    original = g.ziel_schreiben

    def ok_dann_unklar(**kw):
        original(**kw)
        raise ZielUnklar("Antwort verloren")

    def ablehnen(**kw):
        raise ZielAbgelehnt("Ziel sagt nein")

    def unklar(**kw):
        raise ZielUnklar("Zeitüberschreitung")

    g.ziel_schreiben = {"EXECUTED": original, "LOGGED_ONLY": original, "FAILED_DEFINITE": ablehnen, "RECONCILED_OK": ok_dann_unklar}.get(ziel, unklar)
    g.fuehre_aus(EXECUTOR, {"mandant_id": MANDANT, "tool_name": tool, "args": d["final_args"], "ticket": d["ticket"]},
                 jetzt_ts=T0)
    g.ziel_schreiben = original
    if ziel in ("RECONCILED_OK", "RECONCILED_NOT_EXECUTED"):
        g.gleiche_ab(REVIEWER, pid, jetzt_ts=T0 + ABGLEICH_MINDESTWARTE_SEK)
    elif ziel == "ESCALATED_MANUAL":
        g.simuliere_externe_aenderung(MANDANT, KAMPAGNE, 77)  # Ziel weder alt noch neu: unklar
        g.gleiche_ab(REVIEWER, pid, jetzt_ts=T0 + UNKNOWN_FRIST_SEK + 1)
    elif ziel == "EXECUTING":
        conn = sqlite3.connect(g.db_pfad)
        conn.execute("UPDATE proposals SET status = 'EXECUTING' WHERE proposal_id = ?", (pid,))
        conn.commit()
        conn.close()
        g._laeuft.add(pid)  # der Aufruf läuft gerade, sonst gilt er als abgebrochen
    return pid, d


def fremdes_ticket(g: FreigabeGate, pid: str) -> tuple[dict, dict]:
    """Gültig signiertes Ticket für einen Vorschlag ohne Freigabe (Angreifer kennt das Secret, kennt aber keine Freigabe-Zeile)."""
    conn = sqlite3.connect(g.db_pfad)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM proposals WHERE proposal_id = ?", (pid,)).fetchone()
    conn.close()
    import json
    args = json.loads(row["args_json"])
    return signiere_ticket(proposal_id=pid, mandant_id=row["mandant_id"], tool_name=row["tool_name"], args=args,
                           ziel_zustand_vorher=g.lese_ziel_zustand(row["mandant_id"], str(args.get("campaign_id", ""))),
                           freigegeben_von="angreifer", idempotency_key=row["idempotency_key"], display_hash=g.anzeige_hash(pid) or "",
                           secret=DEMO_HMAC_SECRET,
                           gueltig_sekunden=300, jetzt_ts=T0), args


def loese_aus(g: FreigabeGate, pid: str, ereignis: str, freigabe: dict | None) -> int:
    jetzt = T0 + 2
    if ereignis in ("approve", "edit", "reject"):
        daten = {"decision": ereignis, "notiz": "Grenzfall geprüft", "display_hash": g.anzeige_hash(pid)}
        if ereignis == "edit":
            daten["edited_args"] = {"daily_budget_eur": 95}
        return g.entscheide_proposal(REVIEWER, pid, daten, jetzt_ts=jetzt)[0]
    if ereignis == "execute":
        if freigabe:
            ticket, args = freigabe["ticket"], freigabe["final_args"]
        else:
            ticket, args = fremdes_ticket(g, pid)
        conn = sqlite3.connect(g.db_pfad)
        tool = conn.execute("SELECT tool_name FROM proposals WHERE proposal_id = ?", (pid,)).fetchone()[0]
        conn.close()
        return g.fuehre_aus(EXECUTOR, {"mandant_id": MANDANT, "tool_name": tool, "args": args, "ticket": ticket}, jetzt_ts=jetzt)[0]
    if ereignis == "verwerfen":
        return 200 if g.verwerfe_abgelaufene_freigaben(jetzt_ts=jetzt, nur_id=pid, sofort=True, akteur=("reviewer", "r")) else 409
    if ereignis == "klaeren":
        return g.klaere_manuell(REVIEWER, pid, "nicht_ausgefuehrt", "Im Konto geprüft", jetzt_ts=jetzt)[0]
    return g.gleiche_ab(REVIEWER, pid, jetzt_ts=T0 + ABGLEICH_MINDESTWARTE_SEK)[0]  # früher ist „nicht angekommen“ nicht entscheidbar


def teste_matrix() -> None:
    abgelehnt_ok = gueltig_ok = 0
    fehler: list[str] = []
    for zustand in ZUSTAENDE:
        for ereignis in EREIGNISSE:
            g = neues_gate()
            pid, freigabe = bringe_in_zustand(g, zustand)
            vorher = status(g, pid)
            if vorher != zustand:
                fehler.append(f"{zustand}: Aufbau landete in {vorher}")
                continue
            code = loese_aus(g, pid, ereignis, freigabe)
            nachher = status(g, pid)
            erwartet = GUELTIG.get((zustand, ereignis))
            if erwartet:
                if code == 200 and nachher == erwartet:
                    gueltig_ok += 1
                else:
                    fehler.append(f"{zustand}+{ereignis}: {code} {nachher}, erwartet {erwartet}")
            elif code >= 400 and nachher == zustand:
                abgelehnt_ok += 1
            else:
                fehler.append(f"{zustand}+{ereignis}: {code} {nachher}, erwartet Ablehnung")
    check(f"Matrix: {len(GUELTIG)} gültige Zellen wechseln wie in ZUSTAENDE.md", gueltig_ok == len(GUELTIG), "; ".join(fehler))
    gesamt_ab = len(ZUSTAENDE) * len(EREIGNISSE) - len(GUELTIG)
    check(f"Matrix: alle {gesamt_ab} übrigen Zellen werden abgelehnt, Zustand bleibt", abgelehnt_ok == gesamt_ab, "; ".join(fehler))


def teste_cooldown() -> None:
    for stunden, erlaubt in ((11.99, False), (12.0, True), (-1, False)):
        g = neues_gate()
        letzte = T0 - round(stunden * 3600)
        g.simuliere_externe_aenderung(MANDANT, KAMPAGNE, 80)
        conn = sqlite3.connect(g.db_pfad)
        import json
        row = json.loads(conn.execute("SELECT state_json FROM target_state WHERE resource_key = ?", (f"{MANDANT}:{KAMPAGNE}",)).fetchone()[0])
        row["last_budget_change_at"] = letzte
        conn.execute("UPDATE target_state SET state_json = ? WHERE resource_key = ?", (json.dumps(row), f"{MANDANT}:{KAMPAGNE}"))
        conn.commit()
        conn.close()
        code, d = vorschlag(g)
        ok = (code == 202) if erlaubt else (code == 409 and d.get("code") == "ads_budget_cooldown")
        check(f"Cooldown {stunden} h: {'erlaubt' if erlaubt else '409 ads_budget_cooldown'}", ok, f"{code} {d.get('code')}")


def teste_begruendung() -> None:
    for notiz, erlaubt in (("abcd", False), ("abcde", True), ("         ", False)):
        g = neues_gate()
        _, p = vorschlag(g)
        code, d = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": notiz}, jetzt_ts=T0)
        ok = (code == 200) if erlaubt else (code == 400 and d.get("error") == "note_required")
        check(f"Begründung Stufe 3 {notiz!r}: {'frei' if erlaubt else '400 note_required'}", ok, f"{code} {d.get('error')}")


def teste_fristen() -> None:
    # Vorschlag: gültig bis einschließlich proposal_expires_at, eine Sekunde danach 410
    for plus, erwartet in ((3600, 200), (3601, 410)):
        g = neues_gate()
        _, p = vorschlag(g)
        code, _ = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "geprüft"}, jetzt_ts=T0 + plus)
        check(f"Vorschlagsfrist +{plus} s ergibt {erwartet}", code == erwartet, f"{code}")
    # Ticket: 300 s gültig, bei 300 noch einlösbar, bei 301 410
    for plus, erwartet in ((300, 200), (301, 410)):
        g = neues_gate()
        _, p = vorschlag(g)
        _, d = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "geprüft"}, jetzt_ts=T0)
        code, _ = g.fuehre_aus(EXECUTOR, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "args": d["final_args"],
                                          "ticket": d["ticket"]}, jetzt_ts=T0 + plus)
        check(f"Ticketfrist +{plus} s ergibt {erwartet}", code == erwartet, f"{code}")
    # Eskalation: 900 s unklar bleibt OUTCOME_UNKNOWN (202), 901 s wird ESCALATED_MANUAL
    for plus, erwartet in ((UNKNOWN_FRIST_SEK, "OUTCOME_UNKNOWN"), (UNKNOWN_FRIST_SEK + 1, "ESCALATED_MANUAL")):
        g = neues_gate()
        pid, _ = bringe_in_zustand(g, "OUTCOME_UNKNOWN")
        g.simuliere_externe_aenderung(MANDANT, KAMPAGNE, 77)
        g.gleiche_ab(REVIEWER, pid, jetzt_ts=T0 + plus)
        check(f"Eskalation nach {plus} s: {erwartet}", status(g, pid) == erwartet, status(g, pid))


def teste_gleichzeitig() -> None:
    gewinner_ok = 0
    for _ in range(10):
        g = neues_gate()
        _, p = vorschlag(g)
        codes: dict[str, int] = {}
        start = threading.Barrier(2)
        hash_vorab = g.anzeige_hash(p["proposal_id"])

        def los(art: str) -> None:
            start.wait()
            codes[art] = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"decision": art, "notiz": "gleichzeitig",
                                                                         "display_hash": hash_vorab}, jetzt_ts=T0)[0]

        th = [threading.Thread(target=los, args=(a,)) for a in ("approve", "reject")]
        for t in th:
            t.start()
        for t in th:
            t.join()
        s = status(g, p["proposal_id"])
        sieger = [a for a, c in codes.items() if c == 200]
        if len(sieger) == 1 and sorted(codes.values()) == [200, 409] and s == {"approve": "APPROVED", "reject": "REJECTED"}[sieger[0]]:
            gewinner_ok += 1
    check("approve und reject gleichzeitig (10 Runden): genau einer gewinnt, der andere 409", gewinner_ok == 10, f"{gewinner_ok}/10")


def teste_kat() -> None:
    wert = erzeuge_payload_hash(MANDANT, "google_ads.set_budget", {"campaign_id": KAMPAGNE, "daily_budget_eur": 120})
    erwartet = "sha256:" + KAT_HASH
    check("Known-Answer-Test erzeuge_payload_hash", wert == erwartet, wert)


# Von Hand nachgerechnet: sha256 über
# {"args":{"campaign_id":"skiurlaub-tirol","daily_budget_eur":120},"mandant_id":"alpenblick-hotel","policy_version":"v3","tool_name":"google_ads.set_budget"}
# Seit Lücke 2 (21.12.) ist das die JCS-Form nach RFC 8785. Vorher stand 120 typ-markiert als {"__t__":"int","v":120}.
KAT_HASH = "9f3a954196c75dcf50bd10f1deb459a227b1968025c2f7bc99cbb97dd6e8187e"


def main() -> int:
    print("Testreihe Grenzen: Zustandsmatrix, Grenzwerte, fester Hash")
    teste_matrix()
    teste_cooldown()
    teste_begruendung()
    teste_fristen()
    teste_gleichzeitig()
    teste_kat()
    bestanden = sum(1 for _, ok, _ in ergebnisse if ok)
    print(f"\nErgebnis (Grenzen): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) else 1


if __name__ == "__main__":
    sys.exit(main())
