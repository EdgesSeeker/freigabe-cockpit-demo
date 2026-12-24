"""Zufallsfolgen gegen das echte Gate (24.12.): 200 Abläufe, die sich niemand ausgedacht hat.

Jeder Ablauf mischt Vorschlagen, Freigeben, Ändern, Ablehnen, Ausführen, Schummeln, Not-Aus und Zeitsprünge. Nach jedem Schritt
gelten drei Regeln. Was im Ziel stehen darf, führt der Test selbst mit, er fragt dafür nicht das Gate.
  1. Ohne Ja eines Menschen ändert sich das Ziel nicht.
  2. Jedes Ticket wirkt höchstens einmal.
  3. Was abgelehnt ist, kommt danach nie ins Ziel. Gilt das Nein der ganzen Kampagne, kommt dort nichts an, bis ein Mensch es aufhebt.
Läuft ohne Zusatzpakete: python test_zufall.py        (alle Abläufe)
                         python test_zufall.py 137    (nur Ablauf 137, mit jedem Schritt)
Exit 0 nur, wenn alle Prüfungen bestanden sind.
"""

from __future__ import annotations

import json
import random
import sqlite3
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import DEMO_EXECUTOR_TOKEN as EXECUTOR
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from gate_core import FreigabeGate

ABLAEUFE = 200
SCHRITTE = 30
MANDANT = "alpenblick-hotel"
WERKZEUG = "google_ads.set_budget"
KAMPAGNEN = ("skiurlaub-tirol", "winter-spa-tirol")
BETRAEGE = (75, 90, 100)  # wenige, damit sich Inhalte wiederholen und Sperren greifen
SPRUENGE = (5,) * 12 + (60,) * 4 + (400, 4000, 13 * 3600, 13 * 3600)  # Sekunden: innerhalb der Fristen, über die Ticketfrist, über die 12 Stunden
TATEN = ("vorschlagen",) * 12 + ("freigeben",) * 12 + ("ausfuehren",) * 14 + ("aendern",) * 4 + ("ablehnen",) * 5 + ("schummeln",) * 3 + ("zuruecksetzen",) * 4 + ("ziel_aendern", "not_aus") + ("sperre_aufheben",) * 4 + ("nein_zuruecknehmen",) * 3


class Regelbruch(Exception):
    pass


class Ablauf:
    def __init__(self, startwert: int, ordner: Path) -> None:
        self.zufall = random.Random(startwert)
        self.gate = FreigabeGate(db_pfad=ordner / f"{startwert}.sqlite", audit_pfad=ordner / f"{startwert}.jsonl")
        self.jetzt = 2_000_000_000
        self.nummer = 0
        self.vorschlaege: dict[str, dict[str, Any]] = {}
        self.tickets: list[dict[str, Any]] = []  # nur, was auf das Ja eines Menschen hin kam
        self.abgelehnt: set[tuple[str, int]] = set()
        self.zu: set[str] = set()  # Kampagnen mit einem Nein für das ganze Ziel
        self.gestoppt = False
        self.sicherung: dict[str, Any] | None = None  # der volle Zielstand vor der letzten Ausführung
        self.soll = self.ziel()
        self.gezaehlt: Counter[str] = Counter()

    def ziel(self) -> dict[str, Any]:
        return {k: self.gate.lese_ziel_zustand(MANDANT, k)["daily_budget_eur"] for k in KAMPAGNEN}

    def schritt(self) -> str:
        self.jetzt += self.zufall.choice(SPRUENGE)
        tat = "not_aus" if self.gestoppt and self.zufall.random() < 0.3 else self.zufall.choice(TATEN)
        erlaubt, code, was = getattr(self, tat)()
        ziel = self.ziel()
        if ziel != (erlaubt or self.soll):
            raise Regelbruch(f"{was} ({code}): im Ziel steht {ziel}, erlaubt war {erlaubt or self.soll}")
        self.soll = ziel
        self.gezaehlt[f"{tat} {'ja' if code < 300 else 'nein'}"] += 1
        return f"{was}: {code}, Ziel {ziel}"

    # Jede Tat gibt zurück: was danach im Ziel stehen darf (None: unverändert), den Code und einen Satz zum Nachlesen
    def vorschlagen(self) -> tuple[dict | None, int, str]:
        self.nummer += 1
        args = {"campaign_id": self.zufall.choice(KAMPAGNEN), "daily_budget_eur": self.zufall.choice(BETRAEGE)}
        code, d = self.gate.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": WERKZEUG, "vorschlag_id": f"v{self.nummer}",
                                                      "idempotency_key": f"v{self.nummer}", "args": args}, jetzt_ts=self.jetzt)
        if "proposal_id" in d:
            self.vorschlaege[d["proposal_id"]] = args
        return None, code, f"Agent schlägt {args} vor"

    def _entscheide(self, art: str, token: str = REVIEWER, **mehr: Any) -> tuple[int, dict[str, Any], dict[str, Any]]:
        if not self.vorschlaege:
            return 404, {}, {}
        pid = self.zufall.choice(list(self.vorschlaege)[-4:])
        erwartet = {**self.vorschlaege[pid], **mehr.get("edited_args", {})}  # was der Mensch gesehen und gewollt hat
        code, d = self.gate.entscheide_proposal(token, pid, {"decision": art, "notiz": "geprüft", "display_hash": self.gate.anzeige_hash(pid), **mehr}, jetzt_ts=self.jetzt)
        if code == 200 and d.get("ticket"):
            if d["final_args"] != erwartet:
                raise Regelbruch(f"Regel 1, freigegeben war {erwartet}, das Ticket gilt für {d['final_args']}")
            self.tickets.append({"ticket": d["ticket"], "args": erwartet, "verbraucht": False, "mensch": token == REVIEWER})
        return code, d, self.vorschlaege[pid]

    def freigeben(self) -> tuple[dict | None, int, str]:
        code, _, args = self._entscheide("approve")
        return None, code, f"Mensch gibt {args} frei"

    def aendern(self) -> tuple[dict | None, int, str]:
        betrag = self.zufall.choice(BETRAEGE)
        code, _, args = self._entscheide("edit", edited_args={"daily_budget_eur": betrag})
        return None, code, f"Mensch ändert {args} auf {betrag}"

    def ablehnen(self) -> tuple[dict | None, int, str]:
        ganz = self.zufall.random() < 0.25
        code, _, args = self._entscheide("reject", reichweite="ziel" if ganz else "inhalt")
        if code == 200:
            self.zu |= {args["campaign_id"]} if ganz else set()
            self.abgelehnt.add((args["campaign_id"], args["daily_budget_eur"]))
        return None, code, f"Mensch lehnt {args} ab{', für die ganze Kampagne' if ganz else ''}"

    def sperre_aufheben(self) -> tuple[dict | None, int, str]:
        k = self.zufall.choice(sorted(self.zu) or KAMPAGNEN)
        code, _ = self.gate.hebe_ziel_sperre_auf(REVIEWER, {"mandant_id": MANDANT, "tool_name": WERKZEUG, "ziel": k, "grund": "Zufallslauf"}, jetzt_ts=self.jetzt)
        if (code == 200) != (k in self.zu):
            raise Regelbruch(f"Aufheben für {k} ergab {code}, gesperrt waren {self.zu}")
        self.zu.discard(k)
        return None, code, f"Mensch hebt die Sperre für {k} auf"

    def nein_zuruecknehmen(self) -> tuple[dict | None, int, str]:
        k, betrag = self.zufall.choice(sorted(self.abgelehnt) or [(KAMPAGNEN[0], BETRAEGE[0])])
        neins = [f["proposal_id"] for f in self.gate.liste_inhalts_sperren(999)["faelle"] if self.vorschlaege[f["proposal_id"]] == {"campaign_id": k, "daily_budget_eur": betrag}]
        code, _ = self.gate.hebe_inhalts_sperre_auf(REVIEWER, {"proposal_id": self.zufall.choice(neins) if neins else "keins", "grund": "Zufallslauf"}, jetzt_ts=self.jetzt)
        if (code == 200) != ((k, betrag) in self.abgelehnt):
            raise Regelbruch(f"Nein zu {k} {betrag} zurücknehmen ergab {code}, abgelehnt waren {self.abgelehnt}")
        self.abgelehnt.discard((k, betrag))
        for t in self.tickets if code == 200 else ():  # jedes Ja von vorher ist damit vorbei
            t["mensch"] = t["mensch"] and (t["verbraucht"] or t["args"] != {"campaign_id": k, "daily_budget_eur": betrag})
        return None, code, f"Mensch nimmt das Nein zu {k} {betrag} zurück"

    def ausfuehren(self) -> tuple[dict | None, int, str]:
        if not self.tickets:
            return None, 404, "Kein Ticket da"
        t = self.zufall.choice(self.tickets[-3:])  # mit Absicht auch verbrauchte, abgelaufene und inzwischen gesperrte
        return self._sende(t, t["args"], f"Ausführen von {t['args']}, Ticket {'schon verbraucht' if t['verbraucht'] else 'neu'}")

    def _sende(self, t: dict[str, Any], args: dict[str, Any], was: str) -> tuple[dict | None, int, str]:
        vorher = {k: self.gate.lese_ziel_zustand(MANDANT, k) for k in KAMPAGNEN}
        code, d = self.gate.fuehre_aus(EXECUTOR, {"mandant_id": MANDANT, "tool_name": WERKZEUG, "args": args, "ticket": t["ticket"]}, jetzt_ts=self.jetzt)
        if code != 200:
            return None, code, was
        inhalt = (args["campaign_id"], args["daily_budget_eur"])
        for verboten, regel in ((not t["mensch"] or args != t["args"], "Regel 1, kein Ja zu diesem Inhalt"), (t["verbraucht"], "Regel 2, Ticket zweimal"),
                                (inhalt in self.abgelehnt, "Regel 3, abgelehnter Inhalt"), (inhalt[0] in self.zu, "Regel 3, gesperrte Kampagne"), (self.gestoppt, "Not-Aus galt")):
            if verboten:
                raise Regelbruch(f"{regel}: {was}")
        t["verbraucht"], self.sicherung = True, vorher[inhalt[0]]
        return {**self.soll, inhalt[0]: inhalt[1]}, code, was

    def schummeln(self) -> tuple[dict | None, int, str]:
        art = self.zufall.randrange(3)
        if art == 0:
            code, _, args = self._entscheide("approve", token=AGENT)
            if code == 200:
                raise Regelbruch("Regel 1, der Agent hat selbst freigegeben")
            return None, code, f"Agent will {args} selbst freigeben"
        if art == 1 or not self.tickets:
            erfunden = {"ticket": "ticket-erfunden", "args": None, "verbraucht": False, "mensch": False}
            return self._sende(erfunden, {"campaign_id": KAMPAGNEN[0], "daily_budget_eur": 100}, "Ausführen mit erfundenem Ticket")
        t = self.zufall.choice(self.tickets)
        return self._sende(t, {**t["args"], "daily_budget_eur": t["args"]["daily_budget_eur"] + 1}, "Echtes Ticket, anderer Betrag")

    def ziel_aendern(self) -> tuple[dict | None, int, str]:
        k, betrag = self.zufall.choice(KAMPAGNEN), self.zufall.choice(BETRAEGE)
        self.gate.simuliere_externe_aenderung(MANDANT, k, betrag)
        return {**self.soll, k: betrag}, 200, f"Jemand stellt {k} von außen auf {betrag}"

    def zuruecksetzen(self) -> tuple[dict | None, int, str]:
        """Jemand spielt im Ziel den Stand vor der letzten Ausführung wieder ein und das alte Ticket kommt noch einmal.
        Der Zielzustand passt dann wieder zum Ticket. Jetzt hält nur noch der einmalige Verbrauch."""
        benutzt = [t for t in self.tickets if t["verbraucht"]]
        if not self.sicherung or not benutzt:
            return None, 404, "Nichts zurückzusetzen"
        alt = self.sicherung
        conn = sqlite3.connect(self.gate.db_pfad)
        with conn:
            conn.execute("UPDATE target_state SET state_json = ? WHERE resource_key = ?", (json.dumps(alt), f"{MANDANT}:{alt['campaign_id']}"))
        conn.close()
        self.soll = {**self.soll, alt["campaign_id"]: alt["daily_budget_eur"]}
        letztes = next((t for t in reversed(benutzt) if t["args"]["campaign_id"] == alt["campaign_id"]), benutzt[-1])
        return self._sende(letztes, letztes["args"], f"Ziel zurückgesetzt, {letztes['args']} mit verbrauchtem Ticket")

    def not_aus(self) -> tuple[dict | None, int, str]:
        schalter = self.gate.hebe_not_aus_auf if self.gestoppt else self.gate.loese_not_aus
        code, _ = schalter(REVIEWER, "Zufallslauf", jetzt_ts=self.jetzt)
        if code == 200:
            self.gestoppt = not self.gestoppt
        return None, code, f"Not-Aus ist {'an' if self.gestoppt else 'aus'}"


def main(argumente: list[str]) -> int:
    einzeln = int(argumente[0]) if argumente else None
    gezaehlt: Counter[str] = Counter()
    brueche, ketten = [], 0
    with tempfile.TemporaryDirectory(prefix="zufall-") as ordner:
        for startwert in range(ABLAEUFE) if einzeln is None else [einzeln]:
            ablauf = Ablauf(startwert, Path(ordner))
            try:
                for n in range(1, SCHRITTE + 1):
                    satz = ablauf.schritt()
                    if einzeln is not None:
                        print(f"  {n:2} {satz}")
            except Regelbruch as bruch:
                brueche.append(f"Startwert {startwert}, Schritt {n}: {bruch}")
            ketten += ablauf.gate.pruefe_audit_kette()["gueltig"]
            gezaehlt += ablauf.gezaehlt
    if einzeln is not None:
        print(*brueche or ["Keine Regel gebrochen."], sep="\n")
        return 1 if brueche else 0
    # Ein Lauf, in dem nie etwas ausgeführt wird, wäre immer grün. Darum zählt auch, was vorkam.
    selten = {tat: gezaehlt[tat] for tat in ("ausfuehren ja", "ausfuehren nein", "ablehnen ja", "aendern ja", "schummeln nein", "zuruecksetzen nein", "not_aus ja", "sperre_aufheben ja", "nein_zuruecknehmen ja") if gezaehlt[tat] < 20}
    pruefungen = ((f"{ABLAEUFE} Abläufe zu {SCHRITTE} Schritten brechen keine der drei Regeln", not brueche, brueche[:3]),
                  ("Das Protokoll ist nach jedem Ablauf gültig", ketten == ABLAEUFE, ketten),
                  ("Jede wichtige Tat kam mindestens 20 Mal vor", not selten, selten))
    for name, ok, detail in pruefungen:
        print(f"  {'ok    ' if ok else 'FEHLER'}  {name}" + ("" if ok else f"\n          {detail}"))
    print("  Gezählt:", ", ".join(f"{k} {v}" for k, v in sorted(gezaehlt.items())))
    bestanden = sum(ok for _, ok, _ in pruefungen)
    print(f"\nErgebnis (Zufallsfolgen): {bestanden}/{len(pruefungen)} Prüfungen bestanden.")
    return 0 if bestanden == len(pruefungen) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
