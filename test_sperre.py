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
from rules import FLIESSTEXT_FELDER, WERKZEUG_ARG_SCHEMA, ziel_einer_aktion

ERWARTETE_ANZAHL = 36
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
    karten = [g.erstelle_proposal(AGENT, {**seite, "vorschlag_id": f"i{n}", "idempotency_key": f"i{n}", "args": {"slug": "hotels/izmir", "titel": f"Titel {n}"}})[1]
              for n in (1, 2)]
    entscheide(g, karten[0]["proposal_id"], "reject", "Seite wird umgebaut", reichweite="ziel")
    entscheide(g, karten[1]["proposal_id"], "reject", "", reichweite="ziel")
    sperren = g.liste_ziel_sperren()
    check("Ein zweites Nein zum selben Ziel löscht den ersten Grund nicht", [s["notiz"] for s in sperren] == ["Seite wird umgebaut"], str(sperren))
    with sqlite3.connect(g.db_pfad) as conn:  # bis zum 30.12. durfte eine Seite „hotels/İzmir“ heißen
        conn.execute("UPDATE blocked_targets SET ziel = ?", ("hotels/İzmir".lower(),))
    ziel = g.liste_ziel_sperren()[0]["ziel"]
    c, _ = g.hebe_ziel_sperre_auf(REVIEWER, {**seite, "ziel": ziel, "grund": "Umbau ist fertig"})
    check("Jede Sperre lässt sich aufheben, auch eine alte zu einem Namen mit İ", c == 200, str(c))


def nein_zuruecknehmen() -> None:
    """Alltag 3 (24.12.): ein Fehlklick beim Nein war für immer. Ein Reviewer nimmt es mit Grund zurück, danach entscheidet er neu."""
    aufheben = getattr(FreigabeGate, "hebe_inhalts_sperre_auf", lambda *_a, **_k: (404, {}))
    liste = getattr(FreigabeGate, "liste_inhalts_sperren", lambda *_a, **_k: {"gesamt": 0, "faelle": []})
    g = neues_gate()
    _, frei = vorschlag(g, "n-frei", 120)
    _, freigabe = entscheide(g, frei["proposal_id"], "approve")
    _, offen = vorschlag(g, "n-offen", 120)
    _, nein = vorschlag(g, "n-nein", 120)
    _, gleiche_id = vorschlag(g, "n-nein", 95, "n-nein-95")
    _, id_freigabe = entscheide(g, gleiche_id["proposal_id"], "approve")
    entscheide(g, nein["proposal_id"], "reject", "Jetzt nicht")
    pid = nein["proposal_id"]
    codes = (aufheben(g, AGENT, {"proposal_id": pid, "grund": "Ich brauche das"})[0], aufheben(g, EXECUTOR, {"proposal_id": pid, "grund": "Ich brauche das"})[0],
             aufheben(g, None, {"proposal_id": pid, "grund": "Ich brauche das"})[0], aufheben(g, REVIEWER, {"proposal_id": pid})[0],
             aufheben(g, REVIEWER, {"proposal_id": offen["proposal_id"], "grund": "Mit dem Kunden geklärt"})[0], vorschlag(g, "n-noch", 120)[0])
    check("Nein zurücknehmen: nur ein Reviewer, nur mit Grund, nur zu einem Nein. Bis dahin bleibt es gesperrt", codes == (403, 403, 401, 400, 409, 403), str(codes))
    steht = liste(g)
    c, d = aufheben(g, REVIEWER, {"proposal_id": pid, "grund": "War ein Fehlklick"})
    nochmal = aufheben(g, REVIEWER, {"proposal_id": pid, "grund": "War ein Fehlklick"})[0]
    eintrag = [e for e in g.lese_audit_log() if e["event"] == "inhalts_sperre.aufgehoben"]
    check("Zurückgenommen: die Sperre ist aus der Liste, im Protokoll stehen Vorschlag, Person und Grund", (c, nochmal) == (200, 409)
          and [f["proposal_id"] for f in steht["faelle"]] == [pid] and liste(g)["gesamt"] == 0 and len(eintrag) == 1 and eintrag[0]["proposal_id"] == pid
          and eintrag[0]["grund"] == "War ein Fehlklick" and eintrag[0]["akteur_rolle"] == "reviewer" and g.pruefe_audit_kette()["gueltig"], f"{c} {d} {nochmal} {eintrag}")
    laeufe = [(x[0], x[1].get("error")) for x in (fuehre_aus(g, freigabe), fuehre_aus(g, id_freigabe))]
    c_offen, _ = entscheide(g, offen["proposal_id"], "approve")
    check("Nichts Altes lebt wieder auf: weder die alte Freigabe, noch die unter derselben ID, noch die offene Karte", laeufe == [(409, "ticket_verworfen")] * 2
          and c_offen in (409, 410) and budget(g) not in (95, 120), f"{laeufe} {c_offen} {budget(g)}")
    g = FreigabeGate(db_pfad=g.db_pfad, audit_pfad=g.audit_pfad)
    c, neu = vorschlag(g, "n-nein", 120)
    check("Auch nach einem Neustart darf der Agent neu vorschlagen, selbst mit altem Schlüssel: eine neue Karte, die auf ein neues Ja wartet", c == 202
          and neu.get("outcome") == "PENDING_APPROVAL" and neu["proposal_id"] not in (pid, offen["proposal_id"]) and not neu.get("dedupliziert"), f"{c} {neu.get('outcome')} {neu.get('grund')}")
    if c == 202:
        entscheide(g, neu["proposal_id"], "reject", "Doch nicht")
        g = FreigabeGate(db_pfad=g.db_pfad, audit_pfad=g.audit_pfad)
        check("Ein zweites Nein sperrt wieder, auch nach einem Neustart", vorschlag(g, "n-wieder", 120)[0] == 403 and liste(g)["gesamt"] == 1)

    g = neues_gate()
    zwei = [vorschlag(g, f"g-{n}", 120)[1]["proposal_id"] for n in (1, 2)]
    _, anderer = vorschlag(g, "g-1", 130, "g-130")
    for p in (*zwei, anderer["proposal_id"]):
        entscheide(g, p, "reject", "Nein", reichweite="ziel" if p == zwei[1] else "inhalt")
    c, d = aufheben(g, REVIEWER, {"proposal_id": zwei[0], "grund": "War ein Fehlklick"})
    uebrig = [f["proposal_id"] for f in liste(g)["faelle"]]
    c_ziel, d_ziel = vorschlag(g, "g-3", 120)
    g.hebe_ziel_sperre_auf(REVIEWER, {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "ziel": "skiurlaub-tirol", "grund": "Mit dem Kunden geklärt"})
    codes = (vorschlag(g, "g-4", 120)[0], vorschlag(g, "g-1", 120, "g-6")[0], vorschlag(g, "g-5", 130)[0])
    check("Zwei Nein zum selben Inhalt gehen zusammen weg. Das Nein zu 130 bleibt samt seiner ID, die Sperre des Ziels auch", (c, d.get("ziel_gesperrt")) == (200, True)
          and uebrig == [anderer["proposal_id"]] and (c_ziel, d_ziel.get("code")) == (403, "ziel_gesperrt") and codes == (202, 403, 403), f"{c} {d} {uebrig} {c_ziel} {codes}")

    g = neues_gate()  # dasselbe Nein kommt nach dem Zurücknehmen unter anderer ID noch einmal
    _, eins = vorschlag(g, "k-1", 120)
    entscheide(g, eins["proposal_id"], "reject", "Nein")
    aufheben(g, REVIEWER, {"proposal_id": eins["proposal_id"], "grund": "War ein Fehlklick"})
    _, ja = entscheide(g, vorschlag(g, "k-1", 95, "k-95")[1]["proposal_id"], "approve")
    _, zwei_neu = vorschlag(g, "k-2", 120)
    entscheide(g, zwei_neu["proposal_id"], "reject", "Nein")
    c, _ = aufheben(g, REVIEWER, {"proposal_id": zwei_neu["proposal_id"], "grund": "War ein Fehlklick"})
    c_lauf, d_lauf = fuehre_aus(g, ja)
    check("Ein längst zurückgenommenes Nein zählt nicht mehr mit: die Freigabe unter seiner ID bleibt gültig", (c, c_lauf) == (200, 200) and budget(g) == 95, f"{c} {c_lauf} {d_lauf}")


# Zeichen, die nichts oder nur eine Lücke zeigen, aus vielen Ecken von Unicode, dazu ein Leerzeichen
LEER = ("\u2800\u3164\u115f\u1160\uffa0\u034f\u17b4\u180b\u180f\u2065\u200b\u200d\u2060\ufeff\ufe0f\ufff0\ufffc\u3000\u00a0\u2028\u202e"
        "\U00013441\U00013442\U00016fe4\U0001d159\U000e0020\U000e0080\U000e0fff ")
BEISPIEL = {"empfaenger": "marketing@alpenblick-hotel.example", "campaign_id": "skiurlaub-tirol", "page": "entwurf/winter-spa"}


def beispiel(tool: str) -> dict[str, object]:
    """Gültige Werte für jedes Feld. Ein neues Textfeld bekommt von selbst einen."""
    return {f: BEISPIEL.get(f, "winter-angebot") if typ is str else 90 if typ is int else True for f, (typ, _) in WERKZEUG_ARG_SCHEMA[tool].items()}


def schreibweisen(wert: str) -> dict[str, str]:
    mitte = len(wert) // 2
    return {"groß und klein vertauscht": wert.swapcase(), "nur der erste Buchstabe groß": wert[0].upper() + wert[1:],
            "kyrillisches a": wert.replace("a", "\u0430"), "breite Buchstaben": wert.replace("i", "\uff49"), "anderer Strich": wert.replace("-", "\u2011"),
            **{f"U+{ord(z):04X} {wo}": neu for z in LEER for wo, neu in (("vorn", z + wert), ("in der Mitte", wert[:mitte] + z + wert[mitte:]), ("am Ende", wert + z))}}


def kennungen() -> None:
    """Fund vom 30.12.: Eine Kennung hat genau eine Schreibweise. Geprüft wird jedes Werkzeug und jedes Textfeld, das kein Fließtext ist."""
    def schicke(g: FreigabeGate, tool: str, vid: str, args: dict[str, object]) -> int:
        return g.erstelle_proposal(AGENT, {"mandant_id": "alpenblick-hotel", "tool_name": tool, "vorschlag_id": vid, "idempotency_key": vid, "args": args})[0]

    durch: dict[str, list[str]] = {"inhalt": [], "ziel": []}
    geprueft, frei = 0, []
    for reichweite in durch:
        for tool, schema in WERKZEUG_ARG_SCHEMA.items():
            args = beispiel(tool)
            if reichweite == "ziel" and not ziel_einer_aktion(args):
                continue
            g = neues_gate()
            _, p = g.erstelle_proposal(AGENT, {"mandant_id": "alpenblick-hotel", "tool_name": tool, "vorschlag_id": "k-nein", "args": args})
            c, _ = entscheide(g, p["proposal_id"], "reject", "Kunde will das nicht", reichweite=reichweite)
            assert c == 200, (tool, c)
            if reichweite == "ziel":  # das Ziel ist gesperrt, also auch mit anderem Betrag und anderem Text
                args = {**args, **{f: 91 if typ is int else "Anderer Text" for f, (typ, _) in schema.items() if typ is int or f in FLIESSTEXT_FELDER}}
            for feld in (f for f, (typ, _) in schema.items() if typ is str and f not in FLIESSTEXT_FELDER):
                for name, neu in schreibweisen(str(args[feld])).items():
                    geprueft += 1
                    c = schicke(g, tool, f"k-{geprueft}", {**args, feld: neu})
                    if c not in (400, 403):
                        durch[reichweite].append(f"{tool} {feld} {name}: {c}")
            if reichweite == "inhalt" and tool != "reporting.send_client_report" and tool != "google_ads.pause_campaign":
                feld = next(f for f in schema if f not in FLIESSTEXT_FELDER)
                frei.append(schicke(g, tool, "k-frei", {**args, feld: str(args[feld]) + "-2"}))
    for reichweite, was in (("inhalt", "Nach einem Nein"), ("ziel", "Nach einem Nein für das ganze Ziel")):
        funde = durch[reichweite]
        check(f"{was} kommt keine andere Schreibweise einer Kennung an: groß und klein, leere Zeichen, fremde Buchstaben, in jedem Werkzeug",
              not funde and geprueft > 1000, f"{geprueft} geprüft, durchgekommen {len(funde)}: {'; '.join(funde[:12])}")
    check("Gegenprobe: eine wirklich andere Kennung geht weiter", set(frei) == {202} and len(frei) == 6, str(frei))


def gleiche_id() -> None:
    """Fund vom 30.12.: „budget-1“ und „Budget-1“ sind dieselbe ID, auch beim Freigeben, Ausführen und Zurücknehmen."""
    g = neues_gate()
    _, frei = vorschlag(g, "BUDGET-1", 96, "k3")
    _, ja = entscheide(g, frei["proposal_id"], "approve")
    _, nein = vorschlag(g, "Budget-1", 90)
    _, offen = vorschlag(g, "budget-1", 95, "k2")
    entscheide(g, nein["proposal_id"], "reject", "Kunde will das nicht")
    codes = (entscheide(g, offen["proposal_id"], "approve")[0], fuehre_aus(g, ja)[0], vorschlag(g, "bUDGET-1", 97)[0])
    check("Nach dem Nein zu „Budget-1“ gehen „budget-1“ und „BUDGET-1“ nicht mehr: freigeben, ausführen, neu vorschlagen", codes == (403,) * 3 and budget(g) == 80, str(codes))
    c, _ = g.hebe_inhalts_sperre_auf(REVIEWER, {"proposal_id": nein["proposal_id"], "grund": "War ein Fehlklick"})
    codes = (c, entscheide(g, offen["proposal_id"], "approve")[0], fuehre_aus(g, ja)[1].get("error"), vorschlag(g, "BUDGET-1", 98, "k4")[0])
    check("Das Zurücknehmen gilt für jede Schreibweise: Altes lebt nicht wieder auf, neu vorschlagen geht", codes == (200, 409, "ticket_verworfen", 202), str(codes))
    g = neues_gate()
    eins, zwei = (vorschlag(g, vid, b)[1]["proposal_id"] for vid, b in (("Zwei-1", 90), ("zwei-1", 95)))
    for p in (eins, zwei):
        entscheide(g, p, "reject", "Kunde will das nicht")
    g.hebe_inhalts_sperre_auf(REVIEWER, {"proposal_id": eins, "grund": "War ein Fehlklick"})
    c = vorschlag(g, "ZWEI-1", 97)[0]
    check("Ein zweites Nein unter derselben ID in anderer Schreibweise hält sie weiter fest", c == 403, str(c))
    g = neues_gate()
    entscheide(g, vorschlag(g, "rand-1", 90)[1]["proposal_id"], "reject", "Kunde will das nicht")
    codes = {repr(v): vorschlag(g, v, 91 + i, f"r{i}")[0] for i, v in enumerate((" rand-1", "rand-1 ", "rand -1", "ra nd-1", "rand-1\u2800", "rand-1\u200b", "\uff52and-1", "r\u0430nd-1"))}
    codes |= {f"Schlüssel {k!r}": vorschlag(g, "frei-1", 99, k)[0] for k in ("a b", "a\u00a0b", "a\u2800")}
    check("Ein Leerzeichen, ein leeres Zeichen oder ein fremder Buchstabe macht aus einer ID keine zweite", set(codes.values()) <= {400, 403}, str(codes))


def nur_was_gemeint_ist() -> None:
    """30.12., aus erzeugten Fehlern: Eine Sperre und ihr Zurücknehmen treffen genau das Gemeinte, nicht mehr."""
    g = neues_gate()
    _, p = vorschlag(g, "ja-1", 90)
    _, ja = entscheide(g, p["proposal_id"], "approve")
    c, d = g.hebe_inhalts_sperre_auf(REVIEWER, {"proposal_id": p["proposal_id"], "grund": "War ein Fehlklick"})
    check("Zurücknehmen geht nur bei einem Nein: Eine Freigabe bleibt, was sie ist", (c, d.get("error"), fuehre_aus(g, ja)[0], budget(g)) == (409, "nicht_gesperrt", 200, 90), f"{c} {d}")
    g = neues_gate()
    andere = {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "vorschlag_id": "b", "args": {"campaign_id": "winter-spa-tirol", "daily_budget_eur": 90}}
    _, fremd = entscheide(g, g.erstelle_proposal(AGENT, andere)[1]["proposal_id"], "approve")
    _, eigen = entscheide(g, vorschlag(g, "a", 95)[1]["proposal_id"], "approve")
    entscheide(g, vorschlag(g, "a2", 90)[1]["proposal_id"], "reject", "Kunde will das nicht", reichweite="ziel")
    codes = (fuehre_aus(g, eigen)[0], fuehre_aus(g, fremd)[0])
    check("Ein Nein für eine ganze Kampagne verwirft nur deren Freigaben, die der anderen Kampagne läuft", codes == (403, 200), str(codes))


def alte_datenbank() -> None:
    """Sperren von vor dem 30.12. stehen in der alten Schreibweise in der Datenbank. Nach dem Neustart hält jede von ihnen weiter."""
    g = neues_gate()
    _, offen = vorschlag(g, "Alt-1", 95, "a2")
    _, nein = vorschlag(g, "Alt-1", 90)
    entscheide(g, nein["proposal_id"], "reject", "Kunde will das nicht", reichweite="ziel")
    report = {"mandant_id": "alpenblick-hotel", "tool_name": "reporting.send_client_report", "vorschlag_id": "Bericht",
              "args": {"report_id": "NOV-2026", "empfaenger": BEISPIEL["empfaenger"]}}
    _, b = g.erstelle_proposal(AGENT, report)
    entscheide(g, b["proposal_id"], "reject", "Zahlen fehlen")
    with sqlite3.connect(g.db_pfad) as c:
        c.execute("UPDATE blocked_ids SET vorschlag_id = 'alpenblick-hotel' || char(31) || 'Alt-1' WHERE vorschlag_id LIKE '%lt-1'")
        c.execute("UPDATE blocked_hashes SET payload_hash = 'alte-form-' || rowid")
        c.execute("UPDATE blocked_targets SET ziel = 'skiurlaub-tirol\u2800'")  # so stand es da, als U+2800 noch durchkam
    g = FreigabeGate(db_pfad=g.db_pfad, audit_pfad=g.audit_pfad)
    with sqlite3.connect(g.db_pfad) as c:  # nur die ID soll halten, darum ist die Sperre des Ziels kurz weg
        ziele = c.execute("SELECT ziel FROM blocked_targets").fetchall()
        c.execute("CREATE TABLE weg AS SELECT * FROM blocked_targets")
        c.execute("DELETE FROM blocked_targets")
    codes = (entscheide(g, offen["proposal_id"], "approve")[0], vorschlag(g, "alt-1", 96)[0], g.erstelle_proposal(AGENT, {**report, "vorschlag_id": "neu"})[0],
             g.erstelle_proposal(AGENT, {**report, "vorschlag_id": "neu2", "args": {**report["args"], "report_id": "nov-2026"}})[0])
    check("Alte Datenbank: die Sperre einer ID mit Großbuchstaben hält beim Freigeben und Vorschlagen, die des Inhalts auch", codes == (403,) * 4, str(codes))
    with sqlite3.connect(g.db_pfad) as c:
        c.execute("INSERT INTO blocked_targets SELECT * FROM weg")
    c_ziel, d_ziel = vorschlag(g, "alt-neu", 97)
    auf = g.hebe_ziel_sperre_auf(REVIEWER, {"mandant_id": "alpenblick-hotel", "tool_name": "google_ads.set_budget", "ziel": "skiurlaub-tirol", "grund": "Mit dem Kunden geklärt"})[0]
    zurueck = g.hebe_inhalts_sperre_auf(REVIEWER, {"proposal_id": nein["proposal_id"], "grund": "War ein Fehlklick"})[0]
    danach = vorschlag(g, "ALT-1", 98)[0]
    check("Alte Datenbank: das gesperrte Ziel hält, und beide Sperren lassen sich danach ganz aufheben",
          ziele == [("skiurlaub-tirol",)] and (c_ziel, d_ziel.get("code"), auf, zurueck, danach) == (403, "ziel_gesperrt", 200, 200, 202), f"{ziele} {c_ziel} {auf} {zurueck} {danach}")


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
    nein_zuruecknehmen()
    kennungen()
    gleiche_id()
    nur_was_gemeint_ist()
    alte_datenbank()

    bestanden = sum(1 for _, ok, _ in ergebnisse if ok)
    print(f"\nErgebnis (Sperre): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL else 1


if __name__ == "__main__":
    sys.exit(main())
