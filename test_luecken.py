"""Testreihe Lücken (21.12.): vier bekannte Lücken, je eine Scheibe.

1. Faire Warteschlange: Grenze je Agent zusätzlich zur Grenze je Mandant, Reihenfolge wechselt zwischen Agenten.
2. Kanonisierung: Payload nur aus einer Teilmenge, auf der json.dumps(sort_keys, kompakt) gleich RFC 8785 (JCS) ist.
3. Eigene Rolle zum Ausführen: nur "executor" löst Tickets ein. Wer freigibt, führt nicht aus.
4. display_hash: die Freigabe gilt nur für die Karte, die der Reviewer gesehen hat.
Läuft ohne Zusatzpakete: python test_luecken.py
"""

from __future__ import annotations

import hmac
import sys
import tempfile
from pathlib import Path

from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import FreigabeGate

MANDANT, KAMPAGNE, T0 = "alpenblick-hotel", "skiurlaub-tirol", 1_800_000_000
ZWEITER_TOKEN = "demo-zweiter-agent-token-02"
ergebnisse: list[tuple[str, bool]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail and not ok:
        print(f"          {detail}")


class ZweiAgentenGate(FreigabeGate):
    """Ein zweiter Agent mit eigener Kennung. So läuft der Test auch gegen den Code vor der Scheibe."""

    def identifiziere_akteur(self, token):  # type: ignore[override]
        if token and hmac.compare_digest(token.encode("utf-8"), ZWEITER_TOKEN.encode("utf-8")):
            return ("agent", "zweiter-agent")
        return super().identifiziere_akteur(token)


def neues_gate(klasse=ZweiAgentenGate, **kw) -> FreigabeGate:
    t = Path(tempfile.mkdtemp(prefix="luecken-"))
    return klasse(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl", **kw)


def vorschlag(g: FreigabeGate, token: str, nr: int, jetzt: int) -> tuple[int, dict]:
    vid = f"v-{token[-2:]}-{nr}"
    args = {"campaign_id": KAMPAGNE, "daily_budget_eur": 81 + nr}
    return g.erstelle_proposal(token, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": vid,
                                       "idempotency_key": vid, "args": args}, jetzt_ts=jetzt)


def teste_faire_warteschlange() -> None:
    from gate_server import liste_offene_proposals

    g = neues_gate()
    # Agent A schickt 60 Vorschläge, verteilt über 3 Minuten (unter dem Rate-Limit), mehr als jede Grenze
    codes_a = [vorschlag(g, AGENT, i, T0 + i * 3)[0] for i in range(60)]
    angenommen_a = sum(1 for c in codes_a if c == 202)
    import gate_core
    grenze = getattr(gate_core, "MAX_OFFENE_JE_AGENT", gate_core.MAX_OFFENE_VORSCHLAEGE)
    check(f"Agent A kommt nur bis zu seiner Grenze ({angenommen_a} angenommen)",
          angenommen_a < gate_core.MAX_OFFENE_VORSCHLAEGE and angenommen_a == grenze, f"codes={sorted(set(codes_a))}")
    check("Agent A bekommt danach 429", codes_a[-1] == 429, f"letzter Code {codes_a[-1]}")
    code_b, antwort_b = vorschlag(g, ZWEITER_TOKEN, 100, T0 + 200)
    check("Agent B kommt trotzdem durch", code_b == 202, f"{code_b} {antwort_b}")
    liste = liste_offene_proposals(g, jetzt_ts=T0 + 201)
    platz_b = next((i for i, p in enumerate(liste) if p["agent_id"] == "zweiter-agent"), None)
    check("Agent B steht weit vorn (Platz 1 oder 2)", platz_b is not None and platz_b <= 1, f"Platz {platz_b} von {len(liste)}")
    folge = [p["agent_id"] for p in liste[:4]]
    check("Reihenfolge wechselt zwischen Agenten", folge[:2] in (["ad-ops-agent", "zweiter-agent"], ["zweiter-agent", "ad-ops-agent"]),
          f"{folge}")
    # Weitere Agenten-Tokens lassen sich ohne Unterklasse eintragen
    try:
        g2 = neues_gate(FreigabeGate, weitere_agent_tokens={ZWEITER_TOKEN: "zweiter-agent"})
        check("weitere_agent_tokens ergibt eigene Kennung", g2.identifiziere_akteur(ZWEITER_TOKEN) == ("agent", "zweiter-agent"))
    except TypeError as e:
        check("weitere_agent_tokens ergibt eigene Kennung", False, str(e))


# Beispiele mit bekannter JCS-Form. Die Schlüssel des dritten stammen aus RFC 8785, Abschnitt 3.2.3, ohne den Schlüssel
# außerhalb der BMP (dort weicht die Sortierung nach UTF-16 von der nach Codepunkten ab, darum lehnt das Gate ihn ab).
JCS_BEISPIELE = [
    ({"b": 2, "a": 1}, '{"a":1,"b":2}'),
    ({"z": [True, False, None], "a": {"y": "x", "b": []}}, '{"a":{"b":[],"y":"x"},"z":[true,false,null]}'),
    ({"\u20ac": "Euro Sign", "\r": "Carriage Return", "\ufb33": "Hebrew Letter Dalet With Dagesh", "1": "One",
      "\u0080": "Control", "\u00f6": "Latin Small Letter O With Diaeresis"},
     '{"\\r":"Carriage Return","1":"One","\u0080":"Control","\u00f6":"Latin Small Letter O With Diaeresis",'
     '"\u20ac":"Euro Sign","\ufb33":"Hebrew Letter Dalet With Dagesh"}'),
    ({"s": "\u0000\b\t\n\f\r\u001f\"\\/\u007f\u2028"},
     '{"s":"\\u0000\\b\\t\\n\\f\\r\\u001f\\"\\\\/\u007f\u2028"}'),
    ({"n": [0, -1, 9007199254740991, -9007199254740991]}, '{"n":[0,-1,9007199254740991,-9007199254740991]}'),
]
ABZULEHNEN = [
    ("float", {"x": 1.0}),
    ("float 0.5", {"x": 0.5}),
    ("NaN", {"x": float("nan")}),
    ("int 2^53", {"x": 2 ** 53}),
    ("int -2^53", {"x": -(2 ** 53)}),
    ("Schlüssel kein str", {1: "a"}),
    ("Schlüssel außerhalb der BMP", {"\U0001f600": "a"}),
    ("einzelnes Surrogat", {"x": "\ud800"}),
    ("Tupel", {"x": (1, 2)}),
]


def teste_kanonisierung() -> None:
    from handoff import kanonisches_json

    for i, (daten, erwartet) in enumerate(JCS_BEISPIELE, 1):
        try:
            ist = kanonisches_json(daten)
        except Exception as e:  # noqa: BLE001
            ist = f"Fehler {e}"
        check(f"JCS-Beispiel {i} ergibt die bekannte Form", ist == erwartet, f"ist {ist!r}, erwartet {erwartet!r}")
    for name, daten in ABZULEHNEN:
        try:
            kanonisches_json(daten)
            abgelehnt = False
        except ValueError:
            abgelehnt = True
        check(f"Kanonisierung lehnt ab: {name}", abgelehnt)
    # Am Gate: ein zu großer int im Payload ergibt 400 und keinen gespeicherten Vorschlag
    g = neues_gate()
    for name, wert in (("int 2^53", 2 ** 53), ("float", 120.5)):
        code, antwort = g.erstelle_proposal(AGENT, {
            "mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": f"v-jcs-{name.replace(' ', '-')}",
            "idempotency_key": f"v-jcs-{name.replace(' ', '-')}", "args": {"campaign_id": KAMPAGNE, "daily_budget_eur": wert}}, jetzt_ts=T0)
        check(f"Gate lehnt Payload mit {name} ab (400)", code == 400, f"{code} {antwort}")

EXECUTOR = "demo-executor-worker-token-77"  # öffentliches Demo-Token wie die anderen beiden


def freigegeben(g: FreigabeGate, nr: int) -> tuple[str, dict, dict]:
    from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER

    code, p = vorschlag(g, AGENT, nr, T0)
    assert code == 202, (code, p)
    code, d = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"display_hash": g.anzeige_hash(p["proposal_id"]), "decision": "approve", "notiz": "geprüft"}, jetzt_ts=T0 + 1)
    assert code == 200, (code, d)
    return p["proposal_id"], d["ticket"], d["final_args"]


def teste_ausfuehrende_rolle() -> None:
    import sqlite3

    from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER

    g = neues_gate(FreigabeGate)
    pid, ticket, args = freigegeben(g, 7)
    body = {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "args": args, "ticket": ticket}
    c_rev, d_rev = g.fuehre_aus(REVIEWER, body, jetzt_ts=T0 + 2)
    check("Reviewer bekommt beim Ausführen 403", c_rev == 403, f"{c_rev} {d_rev}")
    c_ag, d_ag = g.fuehre_aus(AGENT, body, jetzt_ts=T0 + 2)
    check("Agent bekommt beim Ausführen 403", c_ag == 403, f"{c_ag} {d_ag}")
    conn = sqlite3.connect(g.db_pfad)
    verbraucht = conn.execute("SELECT consumed_at FROM approvals WHERE proposal_id = ?", (pid,)).fetchone()[0]
    conn.close()
    check("Ticket bleibt nach den Abweisungen unverbraucht", verbraucht is None, str(verbraucht))
    c_ex, d_ex = g.fuehre_aus(EXECUTOR, body, jetzt_ts=T0 + 3)
    check("Executor löst das Ticket ein (200)", c_ex == 200, f"{c_ex} {d_ex}")
    rollen = {e["akteur_rolle"] for e in g.lese_audit_log() if e["event"] == "execute.succeeded"}
    check("Protokoll nennt executor als Ausführenden", rollen == {"executor"}, str(rollen))
    # Executor darf weder vorschlagen noch freigeben
    c_vor, _ = vorschlag(g, EXECUTOR, 8, T0 + 4)
    check("Executor darf nicht vorschlagen (403)", c_vor == 403, str(c_vor))
    code, p = vorschlag(g, AGENT, 9, T0 + 5)
    c_fr, _ = g.entscheide_proposal(EXECUTOR, p.get("proposal_id", "x"), {"decision": "approve", "notiz": "geprüft"}, jetzt_ts=T0 + 6)
    check("Executor darf nicht freigeben (403)", c_fr == 403, str(c_fr))


def teste_display_hash() -> None:
    import hashlib
    import sqlite3

    import rules
    from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
    from gate_server import liste_offene_proposals
    from handoff import kanonisches_json

    g = neues_gate(FreigabeGate)
    _, p1 = vorschlag(g, AGENT, 20, T0)
    _, p2 = vorschlag(g, AGENT, 21, T0)
    _, p3 = vorschlag(g, AGENT, 22, T0)
    liste = {p["proposal_id"]: p for p in liste_offene_proposals(g, jetzt_ts=T0 + 1)}
    gezeigt = liste[p1["proposal_id"]].get("display_hash")
    check("Liste liefert display_hash je Karte", isinstance(gezeigt, str) and gezeigt.startswith("sha256:"), str(gezeigt))
    karte = liste[p1["proposal_id"]]["karte"]
    version = getattr(rules, "KARTEN_VORLAGE_VERSION", None)
    nachgerechnet = "sha256:" + hashlib.sha256(kanonisches_json(
        {"vorlage_version": version, "mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "karte": karte,
         "trockenlauf": liste[p1["proposal_id"]].get("trockenlauf_anzeige"),
         "pruefstand": liste[p1["proposal_id"]].get("pruefstand")}).encode()).hexdigest()
    check("display_hash = SHA-256 über kanonische Form von Vorlagen-Version und Kartenfakten", gezeigt == nachgerechnet,
          f"{gezeigt} != {nachgerechnet}")

    # Freigabe mit dem gezeigten Hash: 200, der Hash steht im signierten Ticket
    c_ok, d_ok = g.entscheide_proposal(REVIEWER, p1["proposal_id"],
                                       {"decision": "approve", "notiz": "geprüft", "display_hash": gezeigt}, jetzt_ts=T0 + 2)
    check("Freigabe mit passendem display_hash (200)", c_ok == 200, f"{c_ok} {d_ok}")
    check("display_hash steht im signierten Ticket", bool(gezeigt) and (d_ok.get("ticket") or {}).get("display_hash") == gezeigt, str(d_ok.get("ticket")))
    from handoff import pruefe_ticket
    if d_ok.get("ticket"):
        gefaelscht = dict(d_ok["ticket"], display_hash="sha256:" + "0" * 64)
        r = pruefe_ticket(ticket=gefaelscht, laufzeit_mandant_id=MANDANT, laufzeit_tool_name="google_ads.set_budget",
                          laufzeit_args=d_ok["final_args"], aktueller_ziel_zustand=g.lese_ziel_zustand(MANDANT, KAMPAGNE),
                          secret=g.hmac_secret, jetzt_ts=T0 + 3)
        check("Geänderter display_hash im Ticket bricht das Siegel", r.get("code") == "ungueltige_signatur", str(r))

    # Karte nach dem Anzeigen geändert: der Inhalt in der Datenbank weicht ab
    gezeigt2 = liste[p2["proposal_id"]]["display_hash"] if "display_hash" in liste[p2["proposal_id"]] else None
    conn = sqlite3.connect(g.db_pfad)
    conn.execute("UPDATE proposals SET args_json = ? WHERE proposal_id = ?",
                 ('{"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 199}', p2["proposal_id"]))
    conn.commit()
    conn.close()
    c_ab, d_ab = g.entscheide_proposal(REVIEWER, p2["proposal_id"],
                                       {"decision": "approve", "notiz": "geprüft", "display_hash": gezeigt2}, jetzt_ts=T0 + 4)
    check("Karte nach dem Anzeigen geändert: Freigabe scheitert (409)", c_ab == 409 and not d_ab.get("ticket"), f"{c_ab} {d_ab}")
    check("Abweichung steht im Protokoll", "decision.display_mismatch" in [e["event"] for e in g.lese_audit_log()])

    # Neue Kartenvorlage nach dem Anzeigen: auch das ist eine andere Karte
    gezeigt3 = liste[p3["proposal_id"]].get("display_hash")
    alt = getattr(rules, "KARTEN_VORLAGE_VERSION", None)
    rules.KARTEN_VORLAGE_VERSION = "karte-test-neu"
    try:
        c_v, _ = g.entscheide_proposal(REVIEWER, p3["proposal_id"],
                                       {"decision": "approve", "notiz": "geprüft", "display_hash": gezeigt3}, jetzt_ts=T0 + 5)
    finally:
        rules.KARTEN_VORLAGE_VERSION = alt
    check("Neue Kartenvorlage nach dem Anzeigen: Freigabe scheitert (409)", c_v == 409, str(c_v))
    c_ohne, _ = g.entscheide_proposal(REVIEWER, p3["proposal_id"], {"decision": "approve", "notiz": "geprüft"}, jetzt_ts=T0 + 6)
    check("Freigabe ohne display_hash scheitert (400)", c_ohne == 400, str(c_ohne))
    c_rej, _ = g.entscheide_proposal(REVIEWER, p3["proposal_id"], {"decision": "reject", "notiz": "passt nicht"}, jetzt_ts=T0 + 7)
    check("Ablehnen geht ohne display_hash (200)", c_rej == 200, str(c_rej))


def teste_display_hash_trockenlauf() -> None:
    import sqlite3

    from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
    from gate_server import liste_offene_proposals

    g = neues_gate(FreigabeGate)
    _, p = vorschlag(g, AGENT, 30, T0)
    karte = {x["proposal_id"]: x for x in liste_offene_proposals(g, jetzt_ts=T0 + 1)}[p["proposal_id"]]
    anzeige = karte.get("trockenlauf_anzeige") or {}
    check("Budget-Karte liefert alt, neu und Änderung als Text", anzeige.get("alt_budget_eur") == 80 and anzeige.get("neu_budget_eur") == 111
          and anzeige.get("aenderung_text") == "+38,8 %", str(anzeige))
    conn = sqlite3.connect(g.db_pfad)
    vo = conn.execute("SELECT validate_only_json FROM proposals WHERE proposal_id = ?", (p["proposal_id"],)).fetchone()[0]
    conn.execute("UPDATE proposals SET validate_only_json = ? WHERE proposal_id = ?",
                 (vo.replace('"alt_budget_eur": 80', '"alt_budget_eur": 110'), p["proposal_id"]))
    conn.commit()
    conn.close()
    c, d = g.entscheide_proposal(REVIEWER, p["proposal_id"], {"decision": "approve", "notiz": "geprüft",
                                                               "display_hash": karte.get("display_hash")}, jetzt_ts=T0 + 2)
    check("Trockenlauf-Werte nach dem Anzeigen geändert: Freigabe scheitert (409)", c == 409, f"{c} {d}")


def main() -> int:
    print("Lücke 1: faire Warteschlange")
    teste_faire_warteschlange()
    print("Lücke 2: Kanonisierung nach RFC 8785 auf einer Teilmenge")
    teste_kanonisierung()
    print("Lücke 3: eigene Rolle zum Ausführen")
    teste_ausfuehrende_rolle()
    print("Lücke 4: display_hash")
    teste_display_hash()
    teste_display_hash_trockenlauf()
    fehler = [n for n, ok in ergebnisse if not ok]
    print(f"\nErgebnis (Lücken): {len(ergebnisse) - len(fehler)}/{len(ergebnisse)} Prüfungen bestanden.")
    return 1 if fehler else 0


if __name__ == "__main__":
    sys.exit(main())
