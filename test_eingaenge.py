"""Prüfungen aus dem dritten Fremdbericht (24.12.): jeder Eingang des Gates hält sich an dieselben Regeln, auch ein neuer.

Drei Klassen statt einzelner Stellen. a) Wer mandant_id, tool_name oder agent_id annimmt, normalisiert und prüft die Allowlist.
b) Kein Feld lässt unsichtbare Zeichen oder Riesentexte in Datenbank oder Protokoll. c) Was vorgemerkt ist, steht danach im Protokoll.
Die Routen liest der Test aus gate_server.py. Eine neue Route oder ein neues Feld ohne Eintrag in FAELLE macht ihn rot.
Läuft ohne Zusatzpakete: python test_eingaenge.py
Exit 0 nur, wenn alle Prüfungen bestanden sind und keine fehlt.
"""

from __future__ import annotations

import ast
import json
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

import gate_core
import gate_server
from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import DEMO_EXECUTOR_TOKEN as EXECUTOR
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from gate_core import FreigabeGate
from gate_server import erstelle_server

ERWARTETE_ANZAHL = 44
HIER = Path(__file__).resolve().parent
MANDANT, TOOL, AGENT_ID = "alpenblick-hotel", "cms.save_draft", "ad-ops-agent"
AGENT_B = "zweiter-agent-nur-im-test"
GEHEIM = "nur-fuer-agent-a"
OHNE_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))
ergebnisse: list[tuple[str, bool]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail and not ok:
        print(f"          {detail[:900]}")


def neues_gate() -> FreigabeGate:
    t = Path(tempfile.mkdtemp(prefix="eingaenge-"))
    return FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl", weitere_agent_tokens={AGENT_B: "agent-b"})


def entwurf(g: FreigabeGate, nr: object, ts: float | None = None, *, token: str = AGENT, **mehr: object) -> tuple[int, dict]:
    return g.erstelle_proposal(token, {"mandant_id": MANDANT, "tool_name": TOOL, "vorschlag_id": f"e-{nr}", "idempotency_key": f"e-{nr}",
                                       "args": {"page": f"entwurf/seite-{nr}"}, **mehr}, jetzt_ts=ts)


def freigeben(g: FreigabeGate, pid: str, ts: float | None = None) -> dict:
    return g.entscheide_proposal(REVIEWER, pid, {"decision": "approve", "notiz": "Entwurf geprüft", "display_hash": g.anzeige_hash(pid)}, jetzt_ts=ts)[1]


def ausfuehren(g: FreigabeGate, d: dict, ts: float | None = None) -> tuple[int, dict]:
    return g.fuehre_aus(EXECUTOR, {"mandant_id": MANDANT, "tool_name": TOOL, "args": d["final_args"], "ticket": d["ticket"]}, jetzt_ts=ts)


def unklar(g: FreigabeGate) -> str:
    """Ein Entwurf, dessen Ausgang seit 2000 Sekunden niemand kennt. Der nächste Abgleich gibt ihn an einen Menschen."""
    alt = time.time() - 2000
    pid = entwurf(g, "unklar", alt)[1]["proposal_id"]
    echt = g.ziel_schreiben

    def weg(**_k: object) -> dict:
        raise TimeoutError("Antwort verloren")
    g.ziel_schreiben = weg
    ausfuehren(g, freigeben(g, pid, alt), alt)
    g.ziel_schreiben = echt
    return pid


def bereich_reif(g: FreigabeGate, ein: bool) -> dict:
    alt = time.time() - 5000
    for i in range(20):
        ausfuehren(g, freigeben(g, entwurf(g, f"reif-{i}", alt + i * 5)[1]["proposal_id"], alt + i * 5), alt + i * 5)
    daten = {"mandant_id": MANDANT, "agent_id": AGENT_ID, "tool_name": TOOL, "grund": "Probelauf geprüft"}
    if ein:
        g.stelle_automatik(REVIEWER, {"aktion": "einschalten", **daten})
    return daten


# --- Je Route mindestens ein Fall, der ohne Gift 2xx ergibt: Aufbau -> (Pfad, Body) ---------------------------------------

def f_vorschlag(g: FreigabeGate) -> tuple[str, dict]:
    return "/v1/proposals", {
        "mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": "v", "idempotency_key": "i",
        "args": {"campaign_id": "skiurlaub-tirol", "daily_budget_eur": 90}, "risiko_faktoren": {"ungetestet": True}, "proposal_ttl_seconds": 600,
        "begruendung": "Die Klicks steigen.",
        "behauptungen": [{"aussage": "gibt_es", "quelle": "google_ads", "kennung": "skiurlaub-tirol"}]}


def entscheidung(art: str, live: bool) -> Callable[[FreigabeGate], tuple[str, dict]]:
    def aufbau(g: FreigabeGate) -> tuple[str, dict]:
        pid = entwurf(g, art)[1]["proposal_id"]
        daten: dict[str, Any] = {"decision": art, "notiz": "Entwurf geprüft"}
        if art == "reject":
            daten["reichweite"] = "ziel"
        else:
            daten |= {"display_hash": g.anzeige_hash(pid), "ticket_ttl_seconds": 300}
        if art == "edit":
            daten["edited_args"] = {"titel": "Besserer Titel"}
        return ("/v1/live/decide", {"proposal_id": pid, **daten}) if live else (f"/v1/proposals/{pid}/decide", daten)
    return aufbau


def f_ausfuehren(g: FreigabeGate) -> tuple[str, dict]:
    d = freigeben(g, entwurf(g, "x")[1]["proposal_id"])
    return "/v1/execute", {"mandant_id": MANDANT, "tool_name": TOOL, "args": d["final_args"], "ticket": d["ticket"]}


def haengend(pfad: str) -> Callable[[FreigabeGate], tuple[str, dict]]:
    def aufbau(g: FreigabeGate) -> tuple[str, dict]:
        pid = entwurf(g, "h")[1]["proposal_id"]
        freigeben(g, pid)
        return pfad, {"proposal_id": pid}
    return aufbau


def f_ziel_sperre(g: FreigabeGate) -> tuple[str, dict]:
    pid = entwurf(g, "z")[1]["proposal_id"]
    g.entscheide_proposal(REVIEWER, pid, {"decision": "reject", "reichweite": "ziel"})
    return "/v1/ziel-sperre", {**{k: v for k, v in g.liste_ziel_sperren()[0].items() if k in ("mandant_id", "tool_name", "ziel")}, "grund": "Mit dem Kunden geklärt"}


def f_nein(g: FreigabeGate) -> tuple[str, dict]:
    pid = entwurf(g, "n")[1]["proposal_id"]
    g.entscheide_proposal(REVIEWER, pid, {"decision": "reject"})
    return "/v1/inhalts-sperre", {"proposal_id": pid, "grund": "War ein Fehlklick"}


def f_klaeren(g: FreigabeGate) -> tuple[str, dict]:
    pid = unklar(g)
    g.gleiche_ab(REVIEWER, pid)
    return "/v1/resolve", {"proposal_id": pid, "ergebnis": "angekommen", "notiz": "Im Ziel nachgesehen"}


FAELLE: list[tuple[str, str, str, Callable[[FreigabeGate], tuple[str, dict]]]] = [
    ("/v1/proposals", "vorschlagen", AGENT, f_vorschlag),
    ("DECIDE_PATTERN", "freigeben", REVIEWER, entscheidung("approve", False)),
    ("DECIDE_PATTERN", "ändern", REVIEWER, entscheidung("edit", False)),
    ("DECIDE_PATTERN", "ablehnen", REVIEWER, entscheidung("reject", False)),
    ("/v1/live/decide", "freigeben", REVIEWER, entscheidung("approve", True)),
    ("/v1/live/decide", "ändern", REVIEWER, entscheidung("edit", True)),
    ("/v1/live/decide", "ablehnen", REVIEWER, entscheidung("reject", True)),
    ("/v1/live/retry", "erneut ausführen", REVIEWER, haengend("/v1/live/retry")),
    ("/v1/live/discard", "verwerfen", REVIEWER, haengend("/v1/live/discard")),
    ("/v1/execute", "ausführen", EXECUTOR, f_ausfuehren),
    ("/v1/reconcile", "abgleichen", REVIEWER, lambda g: ("/v1/reconcile", {"proposal_id": unklar(g)})),
    ("/v1/resolve", "klären", REVIEWER, f_klaeren),
    ("/v1/not-aus", "auslösen", REVIEWER, lambda g: ("/v1/not-aus", {"aktion": "ausloesen", "grund": "Zahlen stimmen nicht"})),
    ("/v1/not-aus", "aufheben", REVIEWER, lambda g: ("/v1/not-aus", {"aktion": "aufheben", "grund": "Zahlen sind geklärt"})),
    ("/v1/ziel-sperre", "aufheben", REVIEWER, f_ziel_sperre),
    ("/v1/inhalts-sperre", "zurücknehmen", REVIEWER, f_nein),
    ("/v1/stufe1", "einschalten", REVIEWER, lambda g: ("/v1/stufe1", {"aktion": "einschalten", **bereich_reif(g, False)})),
    ("/v1/stufe1", "ausschalten", REVIEWER, lambda g: ("/v1/stufe1", {"aktion": "ausschalten", **bereich_reif(g, True)})),
]
# Felder, die kein einfacher Text sind: wohin das Gift kommt
GIFT_ORT: dict[str, Callable[[str, Any], Any]] = {
    "args": lambda gift, echt: {**echt, next(iter(echt)): gift},
    "edited_args": lambda gift, _echt: {"titel": gift},
    "ticket": lambda gift, echt: {**echt, "proposal_id": gift},
    "behauptungen": lambda gift, echt: [{**echt[0], "kennung": gift}],
    "risiko_faktoren": lambda gift, _echt: {gift: True},
}
GIFTE = {"Bidi": "ab\u202ecd", "Tags": "ab\U000e0041\U000e0042", "40 KB": "Lang" * 10_000}


class Spion(dict):
    """Merkt sich, welche Felder ein Weg aus dem rohen Body liest, an lies_anfrage vorbei."""
    felder: set[str]

    def get(self, k: Any, d: Any = None) -> Any:
        self.felder.add(k)
        return super().get(k, d)

    def __getitem__(self, k: Any) -> Any:
        self.felder.add(k)
        return super().__getitem__(k)

    def __contains__(self, k: Any) -> bool:
        self.felder.add(k)
        return super().__contains__(k)


_weg = threading.local()  # je Anfrage läuft ein Thread. Hier steht, welche Felder ihr Weg annimmt


def _mit_notiz(echt: Callable[..., Any]) -> Callable[..., Any]:
    def lies(daten: dict[str, Any], erlaubt: Any) -> Any:
        getattr(_weg, "felder", set()).update(erlaubt)
        return echt(daten, erlaubt)
    return lies


for modul in (gate_core, gate_server):
    modul.lies_anfrage = _mit_notiz(modul.lies_anfrage)


class Dienst:
    """Ein Gate mit echtem HTTP-Server."""

    def __init__(self, g: FreigabeGate) -> None:
        self.g, self.gelesen, self.vorbei = g, {}, {}
        self.server = erstelle_server(g, port=0)
        echt = self.server.RequestHandlerClass._lese_json_body

        def mit_spion(h: Any) -> tuple[dict | None, str | None]:
            daten, fehler = echt(h)
            if isinstance(daten, dict):
                daten = Spion(daten)
                daten.felder = self.vorbei.setdefault(h.path, set())
                _weg.felder = self.gelesen.setdefault(h.path, set())
            return daten, fehler
        self.server.RequestHandlerClass._lese_json_body = mit_spion
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def ruf(self, pfad: str, token: str, body: dict | None = None) -> tuple[int, str]:
        req = urllib.request.Request(f"http://127.0.0.1:{self.server.server_address[1]}{pfad}", headers={"Content-Type": "application/json", "X-Api-Token": token},
                                     data=None if body is None else json.dumps(body).encode())
        try:
            with OHNE_PROXY.open(req, timeout=20) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode()

    def zu(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def outbox(g: FreigabeGate) -> int:
    with sqlite3.connect(g.db_pfad) as c:
        return c.execute("SELECT COUNT(*) FROM audit_outbox").fetchone()[0]


def spuren(g: FreigabeGate, gift: str) -> list[str]:
    """Wo das Gift noch steht: roh oder als JSON-Escape in der Datenbank, roh oder als Riesenzeile im Protokoll."""
    with sqlite3.connect(g.db_pfad) as c:
        db = "\n".join(c.iterdump())
    log = g.audit_pfad.read_text(encoding="utf-8") if g.audit_pfad.exists() else ""
    unsichtbar = [z for z in gift if ord(z) > 127]
    aus = ["Datenbank"] if (any(z in db or json.dumps(z)[1:-1] in db for z in unsichtbar) or (not unsichtbar and gift[:600] in db)) else []
    if any(z in log for z in unsichtbar) or (not unsichtbar and gift[:600] in log):
        aus.append("Protokoll")
    return aus


def routen(funktion: str) -> set[str]:
    """Alle Pfade und Muster, die eine Routen-Funktion in gate_server.py kennt."""
    baum = ast.parse((HIER / "gate_server.py").read_text(encoding="utf-8"))
    f = next(n for n in ast.walk(baum) if isinstance(n, ast.FunctionDef) and n.name == funktion)
    pfade = {n.value for n in ast.walk(f) if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value.startswith("/")}
    return pfade | {n.id for n in ast.walk(f) if isinstance(n, ast.Name) and n.id.endswith("_PATTERN")}


def klasse_b() -> None:
    """Gift in jedem Feld jeder POST-Route: abgewiesen, und nichts davon bleibt liegen."""
    check("Jede POST-Route in gate_server.py hat einen Fall in diesem Test", routen("_do_post") == {r for r, *_ in FAELLE},
          str(routen("_do_post") ^ {r for r, *_ in FAELLE}))
    gelesen: dict[str, set[str]] = {}
    vorbei: dict[str, set[str]] = {}
    bekannt: dict[str, set[str]] = {}
    for route, name, token, aufbau in FAELLE:
        g = neues_gate()
        pfad, body = aufbau(g)
        d = Dienst(g)
        fehler = []
        try:
            for feld, wert in body.items():
                for art, gift in GIFTE.items():
                    g.protokoll._abweisungen.clear()  # sonst drosselt das Protokoll, und der Test sieht den Eintrag nicht
                    code, _ = d.ruf(pfad, token, {**body, feld: GIFT_ORT.get(feld, lambda x, _e: x)(gift, wert)})
                    reste = spuren(g, gift)
                    if not 400 <= code < 500 or reste or outbox(g):
                        fehler.append(f"{feld} {art}: {code}, Reste {reste}, Outbox {outbox(g)}")
            code, antwort = d.ruf(pfad, token, body)
            if not 200 <= code < 300 or outbox(g) or not g.pruefe_audit_kette()["gueltig"]:
                fehler.append(f"Gegenprobe ohne Gift: {code} {antwort[:200]}")
        finally:
            d.zu()
        gelesen.setdefault(route, set()).update(d.gelesen.get(pfad, set()))
        vorbei.setdefault(route, set()).update(d.vorbei.get(pfad, set()))
        bekannt.setdefault(route, set()).update(body)
        check(f"Gift in jedem Feld abgewiesen, nichts bleibt liegen: {route} {name}", not fehler, "; ".join(fehler))
    neu = {r: gelesen[r] ^ bekannt[r] for r in bekannt if gelesen[r] != bekannt[r]}
    check("Jedes Feld, das eine Route annimmt, ist hier mit Gift geprüft, und keine liest eins an lies_anfrage vorbei", not neu and not any(vorbei.values()), f"{neu} {vorbei}")

    # R19 (24.12.): ohne die Textprüfung wiesen auch Allowlist und Schalter ab. Erst hier fällt auf, wenn sie fehlt:
    # 400 schon an der Form, und kein Stück der Kennung im Protokoll, auch nicht gekürzt oder als Code.
    g = neues_gate()
    gut = {"mandant_id": MANDANT, "agent_id": AGENT_ID, "tool_name": TOOL}
    schlecht = []
    for aktion in ("einschalten", "ausschalten"):
        for feld in gut:
            for art, gift in GIFTE.items():
                g.protokoll._abweisungen.clear()
                c, _d = g.stelle_automatik(REVIEWER, {"aktion": aktion, "grund": "Probelauf geprüft", **gut, feld: gift})
                eintrag = g.lese_audit_log()[-1]
                if c != 400 or eintrag["event"] != "stufe1.bad_request" or set(gut) & set(eintrag):
                    schlecht.append(f"{aktion} {feld} {art}: {c} {eintrag['event']} {sorted(set(gut) & set(eintrag))}")
    check("Stufe 1: eine Kennung mit Gift ergibt 400, der Wert steht nicht im Protokoll", not schlecht, "; ".join(schlecht)[:600])


def klasse_a() -> None:
    """mandant_id, tool_name, agent_id: überall dieselbe Schreibweise und dieselbe Allowlist."""
    for route, name, token, aufbau in FAELLE:
        g = neues_gate()
        pfad, body = aufbau(g)
        if not {"mandant_id", "tool_name", "agent_id"} & set(body):
            continue
        d = Dienst(g)
        try:
            c1, a1 = d.ruf(pfad, token, {**body, "mandant_id": "fremde-firma"})
            check(f"Fremder Mandant wird abgewiesen: {route} {name}", 400 <= c1 < 500, f"{c1} {a1}")
            c2, a2 = d.ruf(pfad, token, {**body, "mandant_id": " Alpenblick-HOTEL ", "tool_name": f" {body['tool_name'].upper()} "})
            aktiv = [p["aktiv"] for p in g.liste_probelauf()]
            ok = 200 <= c2 < 300 and (route != "/v1/stufe1" or aktiv == [name == "einschalten"])
            check(f"Groß und Klein meint denselben Bereich: {route} {name}", ok, f"{c2} {a2} {aktiv}")
        finally:
            d.zu()
    g = neues_gate()
    daten = bereich_reif(g, True)
    for name, falsch in (("Agent", {"agent_id": "ad-ops-agnet"}), ("Werkzeug", {"tool_name": "qa.mark_draft_links"})):
        c, a = g.stelle_automatik(REVIEWER, {"aktion": "ausschalten", **daten, **falsch})
        check(f"Ausschalten mit falschem Bereich ({name}) meldet keinen Erfolg", c == 409 and a.get("error") == "nicht_eingeschaltet", f"{c} {a}")
    g.erlaubte_mandanten = ("bergwerk-sport",)
    c, _ = g.stelle_automatik(REVIEWER, {"aktion": "einschalten", **daten})
    c2, _ = g.stelle_automatik(REVIEWER, {"aktion": "ausschalten", **daten})
    check("Entzogener Mandant: Einschalten 403, Ausschalten geht weiter", (c, c2) == (403, 200), f"{c} {c2}")


def klasse_c() -> None:
    """Wer vormerkt, leert die Outbox auch selbst. Sonst fehlt der Eintrag, wenn der Aufruf danach abgewiesen wird."""
    def rufe(f: ast.AST, name: str) -> list[int]:
        return [n.lineno for n in ast.walk(f) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == name]
    fs = [n for n in ast.walk(ast.parse((HIER / "gate_core.py").read_text(encoding="utf-8"))) if isinstance(n, ast.FunctionDef)]
    helfer = ("_speichere_proposal", "_verwirf_freigaben_zum_ziel", "_nimm_nein_zurueck")  # merken nur vor, ihre Aufrufer leeren danach
    paare = [(f, "_vormerken") for f in fs if f.name not in helfer] + [(f, h) for f in fs for h in helfer]
    offen = [f.name for f, quelle in paare if rufe(f, quelle) and max(rufe(f, "_leere_outbox"), default=0) < max(rufe(f, quelle))]
    check("Jede Funktion, die etwas vormerkt, leert danach die Outbox", not offen, str(offen))

    g = neues_gate()
    bereich_reif(g, True)
    pid = entwurf(g, "zweifel", risiko_faktoren={"ungetestet": True})[1]["proposal_id"]
    g.entscheide_proposal(REVIEWER, pid, {"decision": "reject", "notiz": "passt nicht"})
    g._trockenlauf = lambda *_a: {"validate_only_ok": False, "grund": "Zielsystem lehnt ab"}
    c, _ = entwurf(g, "danach")
    namen = [e["event"] for e in g.lese_audit_log()]
    check("Zurückstellen steht im Protokoll, auch wenn der Vorschlag danach abgewiesen wird",
          c == 400 and "stufe1.zurueckgestellt" in namen and outbox(g) == 0, f"{c}, Outbox {outbox(g)}, {namen[-3:]}")

    g = neues_gate()
    pfad, body = f_klaeren(g)
    echt_lesen, rennen = g._lies_abgleich, []

    def dazwischen(*a: Any) -> str:  # ein zweiter Mensch klärt genau zwischen Lesen und Schreiben
        if not rennen:
            rennen.append(1)
            g.klaere_manuell(REVIEWER, body["proposal_id"], "angekommen", "Im Ziel nachgesehen")
        return echt_lesen(*a)
    g._lies_abgleich = dazwischen
    c, _ = g.klaere_manuell(REVIEWER, body["proposal_id"], "nicht_ausgefuehrt", "Doch nicht angekommen")
    letzter = g.lese_audit_log()[-1]
    check("Parallel geklärt: das 409 steht im Protokoll", c == 409 and letzter["status_code"] == 409 and letzter["proposal_id"] == body["proposal_id"], f"{c} {letzter}")


def fremde_agenten() -> None:
    """Fund 10: was Agent A vorschlägt, sieht für Agent B aus wie nicht vorhanden."""
    g = neues_gate()
    pid = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": TOOL, "vorschlag_id": "a", "idempotency_key": "gemeinsam",
                                      "args": {"page": f"entwurf/{GEHEIM}"}})[1]["proposal_id"]
    d = Dienst(g)
    try:
        get = {"/live", "/fonts/", "/v1/live/overview", "/v1/proposals", "STATUS_PATTERN", "/v1/not-aus", "/health", "/v1/audit"}
        check("Jede GET-Route in gate_server.py ist hier bekannt", routen("_do_get") == get, str(routen("_do_get") ^ get))
        verraten = [r for r in get for antwort in [d.ruf(f"/v1/proposals/{pid}/status" if r == "STATUS_PATTERN" else r, AGENT_B)[1]] if GEHEIM in antwort]
        check("Keine GET-Route zeigt Agent B den Inhalt von Agent A", not verraten, str(verraten))
        fremd, keiner = d.ruf(f"/v1/proposals/{pid}/status", AGENT_B), d.ruf("/v1/proposals/prop-0000000000/status", AGENT_B)
        check("Status: fremder Vorschlag sieht aus wie nicht vorhanden", fremd[0] == 404 and fremd[1].replace(pid, "ID") == keiner[1].replace("prop-0000000000", "ID"),
              f"{fremd} {keiner}")
        eigen, mensch = d.ruf(f"/v1/proposals/{pid}/status", AGENT), d.ruf(f"/v1/proposals/{pid}/status", REVIEWER)
        check("Status: der eigene Agent und der Mensch sehen ihn", GEHEIM in eigen[1] and GEHEIM in mensch[1], f"{eigen[0]} {mensch[0]}")
        gleich = {"mandant_id": MANDANT, "tool_name": TOOL, "vorschlag_id": "b", "idempotency_key": "gemeinsam", "args": {"page": f"entwurf/{GEHEIM}"}}
        c, a = d.ruf("/v1/proposals", AGENT_B, gleich)
        check("Gleicher idempotency_key: Agent B bekommt einen eigenen Vorschlag, nicht den von A", c == 202 and pid not in a and '"dedupliziert": false' in a, f"{c} {a[:200]}")
        c, a = d.ruf("/v1/proposals", AGENT_B, gleich)
        check("Gegenprobe: derselbe Agent bekommt bei Wiederholung denselben Vorschlag", c == 202 and '"dedupliziert": true' in a, f"{c} {a[:200]}")
    finally:
        d.zu()
    g = neues_gate()
    pid = unklar(g)
    args = {"page": "entwurf/seite-unklar"}
    c, a = g.erstelle_proposal(AGENT_B, {"mandant_id": MANDANT, "tool_name": TOOL, "vorschlag_id": "b", "idempotency_key": "b", "args": args})
    check("Unklarer Ausgang bei A: Agent B wartet, erfährt aber die Kennung nicht", c == 409 and a.get("code") == "ausfuehrung_unklar" and pid not in str(a), f"{c} {a}")


def main() -> int:
    klasse_a()
    klasse_b()
    klasse_c()
    fremde_agenten()
    bestanden = sum(1 for _, ok in ergebnisse if ok)
    print(f"\nErgebnis (Eingänge): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL else 1


if __name__ == "__main__":
    sys.exit(main())
