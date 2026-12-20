"""Zustandsmodell des Gates: Vorschlag, Ticket, Sperre, Protokoll und Ausgang (nach Bens Zustandsanalyse, Stand 483840c).

Was es prüft: Ein kleines Modell von gate_core.py (zwei Vorschläge, ein Inhalt, eine Uhr) wird in allen Reihenfolgen
bis zur Tiefe N durchgespielt (Breitensuche). In jedem Zustand gelten diese Regeln:
  I3a      ein gesperrter Inhalt wird nie freigegeben,
  I3b      nie gesendet, wenn er zum Sendezeitpunkt gesperrt ist,
  I2       ein Ticket wird höchstens einmal eingelöst,
  I10      kein Zustandswechsel bleibt ohne Protokoll-Eintrag (Outbox, Abgleich beim Start, Fund F4),
  I_SENDEN nie zwei Schreibaufrufe pro Ticket, auch nicht nach einer Zeitüberschreitung (OUTCOME_UNKNOWN),
  I_UNKLAR solange ein Inhalt unklar ist (Aufruf läuft, OUTCOME_UNKNOWN, bei einem Menschen), wird er nicht neu gesendet.
Was es nicht prüft: den Code selbst. Das Modell bildet die Guards von Hand nach, Modell und Code können auseinanderlaufen.
Deshalb zählen die festen Tests (test_sperre.py, test_protokoll.py, test_ausgang.py).
Edit, Mandanten, Cooldown und mehrere Inhalte sind nicht modelliert.

Aufruf: python modell_gate.py [tiefe]                   heutiger Code
        python modell_gate.py [tiefe] --alt             Stand vor den Fixes (verletzt I3a, I3b, I10)
        python modell_gate.py [tiefe] --ohne-verbrauch  absichtlich gebrochen: das Ticket bleibt bis zur Antwort aktiv,
                                                        eine Zeitüberschreitung erlaubt einen zweiten Aufruf (verletzt I_SENDEN)
Welche Variante welches Ergebnis haben muss, steht in modell_erwartungen.json, geprüft von pruefe_modell.py.
"""

from __future__ import annotations

import sys
from collections import deque

IDS = (0, 1)        # zwei Vorschlags-Plätze
INHALT = ("X",)     # ein Inhalt reicht, um Geschwister-Fälle zu zeigen
TTL = 2             # Ticket-Laufzeit in Ticks
ALT = "--alt" in sys.argv
OHNE_VERBRAUCH = "--ohne-verbrauch" in sys.argv
SPERRE_BEIM_FREIGEBEN = not ALT   # gate_core.entscheide_proposal: _sperrgrund_in_conn vor dem Speichern des Tickets
SPERRE_BEIM_AUSFUEHREN = not ALT  # gate_core.fuehre_aus: _sperrgrund_in_conn vor dem Einmal-Verbrauch
OUTBOX = not ALT                  # gate_core._vormerken in derselben Transaktion, _leere_outbox beim Start (F4)
UNKLAR_SPERRT = not ALT           # gate_core.erstelle_proposal: kein neuer Vorschlag, solange derselbe Inhalt unklar ist
UNKLAR = ("EXECUTING", "UNKNOWN", "ESCALATED")
REGELN = ("I3a", "I3b", "I2", "I10", "I_SENDEN", "I_UNKLAR")


def start():
    # je Platz (status, inhalt, ticket_bis, sendungen)
    return (tuple(("NONE", None, None, 0) for _ in IDS), frozenset(), 0, (), ())
    # (props, gesperrt, uhr, gesendet[(id, inhalt, gesperrt_damals, inhalt_war_unklar)], log_luecken)


def setze(props, i, wert):
    return tuple(wert if j == i else p for j, p in enumerate(props))


def schritte(z):
    props, gesperrt, uhr, aus, luecke = z
    unklar = {p[1] for p in props if p[0] in UNKLAR}
    for i in IDS:
        st, inh, bis, n = props[i]
        if st == "NONE":
            for c in INHALT:
                if c not in gesperrt and (not UNKLAR_SPERRT or c not in unklar):  # Sperre und unklarer Ausgang beim Anlegen
                    yield f"propose({i},{c})", (setze(props, i, ("PENDING", c, None, 0)), gesperrt, uhr, aus, luecke)
        if st == "PENDING":
            yield f"reject({i})", (setze(props, i, ("REJECTED", inh, None, n)), gesperrt | {inh}, uhr, aus, luecke)
            if not SPERRE_BEIM_FREIGEBEN or inh not in gesperrt:
                frei = luecke if inh not in gesperrt else luecke + (("frei_trotz_sperre", i),)
                yield f"approve({i})", (setze(props, i, ("APPROVED", inh, uhr + TTL, n)), gesperrt, uhr, aus, frei)
                # Absturz nach Commit, vor dem Protokoll: mit Outbox liegt der Eintrag noch in der DB, ohne ist er weg
                art = "outbox" if OUTBOX else "approve"
                yield f"approve_crash({i})", (setze(props, i, ("APPROVED", inh, uhr + TTL, n)), gesperrt, uhr, aus, luecke + ((art, i),))
        if st == "APPROVED":
            andere_unklar = any(p[0] in UNKLAR and p[1] == inh for j, p in enumerate(props) if j != i)
            if (uhr <= bis and (not SPERRE_BEIM_AUSFUEHREN or inh not in gesperrt)  # handoff.pruefe_ticket: Ablauf
                    and (not UNKLAR_SPERRT or not andere_unklar)):  # gate_core.fuehre_aus: kein Senden, solange derselbe Inhalt unklar ist
                # Im Code verbraucht dieselbe Transaktion das Ticket, dann geht genau ein Aufruf raus.
                # --ohne-verbrauch: das Ticket bleibt aktiv, bis eine klare Antwort kommt (der Fehler, den der Bau verhindert)
                nach = "SENDING" if OHNE_VERBRAUCH else "EXECUTING"
                eintrag = (i, inh, inh in gesperrt, andere_unklar)
                yield f"dispatch({i})", (setze(props, i, (nach, inh, bis, n + 1)), gesperrt, uhr, aus + (eintrag,), luecke)
            if uhr > bis:
                yield f"expire({i})", (setze(props, i, ("EXPIRED", inh, bis, n)), gesperrt, uhr, aus, luecke)
            yield f"discard({i})", (setze(props, i, ("EXPIRED", inh, bis, n)), gesperrt, uhr, aus, luecke)
        if st == "SENDING":  # nur im gebrochenen Modell: Zeitüberschreitung, Ticket noch aktiv, stiller Neuversuch möglich
            yield f"timeout_retry({i})", (setze(props, i, ("APPROVED", inh, bis, n)), gesperrt, uhr, aus, luecke)
        if st == "EXECUTING":
            yield f"ok({i})", (setze(props, i, ("EXECUTED", inh, bis, n)), gesperrt, uhr, aus, luecke)
            yield f"fail({i})", (setze(props, i, ("FAILED", inh, bis, n)), gesperrt, uhr, aus, luecke)
            yield f"timeout({i})", (setze(props, i, ("UNKNOWN", inh, bis, n)), gesperrt, uhr, aus, luecke)
            yield f"crash_restart({i})", (setze(props, i, ("UNKNOWN", inh, bis, n)), gesperrt, uhr, aus, luecke)
        if st == "UNKNOWN":  # nur Lese-Abgleich, nie ein weiterer Schreibaufruf
            yield f"reconcile_ok({i})", (setze(props, i, ("RECONCILED_OK", inh, bis, n)), gesperrt, uhr, aus, luecke)
            yield f"reconcile_not({i})", (setze(props, i, ("NOT_EXECUTED", inh, bis, n)), gesperrt, uhr, aus, luecke)
            yield f"escalate({i})", (setze(props, i, ("ESCALATED", inh, bis, n)), gesperrt, uhr, aus, luecke)
        if st == "ESCALATED":  # Punkt 7 (20.12.): ein Mensch klärt, nie ein weiterer Schreibaufruf
            yield f"resolve_ok({i})", (setze(props, i, ("RECONCILED_OK", inh, bis, n)), gesperrt, uhr, aus, luecke)
            yield f"resolve_not({i})", (setze(props, i, ("NOT_EXECUTED", inh, bis, n)), gesperrt, uhr, aus, luecke)
    if any(art == "outbox" for art, _ in luecke):
        # Neustart: _leere_outbox trägt alles Vorgemerkte nach
        yield "restart", (props, gesperrt, uhr, aus, tuple(x for x in luecke if x[0] != "outbox"))
    if uhr < 4:
        yield "tick", (props, gesperrt, uhr + 1, aus, luecke)


def invarianten(z):
    props, gesperrt, uhr, aus, luecke = z
    fehler = []
    if any(art == "frei_trotz_sperre" for art, _ in luecke):
        fehler.append("I3a gesperrter Inhalt freigegeben")
    if any(damals for _, _, damals, _ in aus):
        fehler.append("I3b Inhalt gesendet, der zum Sendezeitpunkt gesperrt ist")
    if any(art == "approve" for art, _ in luecke):
        fehler.append("I10 Zustandswechsel ohne Log-Eintrag")
    if any(n > 1 for _, _, _, n in props):
        fehler.append("I_SENDEN zwei Schreibaufrufe mit demselben Ticket")
    if any(unklar for _, _, _, unklar in aus):
        fehler.append("I_UNKLAR Inhalt neu gesendet, während derselbe Inhalt unklar ist")
    return fehler


def suche(tiefe):
    gesehen = {start(): []}
    q = deque([start()])
    funde = {}
    while q:
        z = q.popleft()
        pfad = gesehen[z]
        for f in invarianten(z):
            funde.setdefault(f, pfad)
        if len(pfad) >= tiefe:
            continue
        for name, n in schritte(z):
            if n not in gesehen:
                gesehen[n] = pfad + [name]
                q.append(n)
    return len(gesehen), funde


def main() -> int:
    tiefe = int(next((a for a in sys.argv[1:] if a.isdigit()), "8"))
    anzahl, funde = suche(tiefe)
    variante = ("Stand vor den Fixes" if ALT else "absichtlich gebrochen (Ticket erst nach der Antwort verbraucht)"
                if OHNE_VERBRAUCH else "heutiger Code")
    print(f"Tiefe {tiefe}, {anzahl} Zustände, {variante}")
    for f, pfad in sorted(funde.items()):
        print(f"  VERLETZT {f}: kürzeste Folge {' -> '.join(pfad)}")
    print(f"Ergebnis (Modell): {len(REGELN) - len(funde)}/{len(REGELN)} Regeln halten in allen Folgen.")
    return 1 if funde else 0


if __name__ == "__main__":
    sys.exit(main())
