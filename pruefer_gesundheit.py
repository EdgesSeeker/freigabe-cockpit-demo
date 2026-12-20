"""Stempel-Alarm: Selbstüberwachung des Prüfers (reine Logik, keine Dateien, kein Netz).

Idee aus einer Recherche (hybridos, jobs/recherche/2026-12-15-gemini-spec-leitstand-KONZEPTE.md, Punkt 6):
Werden die Freigaben einer Klasse in Folge sehr schnell erteilt und keine abgelehnt, ist das eher Stempeln als Prüfen.

Was gemessen wird: die Zeit bis zum Klick, ab dem späteren von "Karte wurde sichtbar" und "vorige Entscheidung"
(Cockpit-Oberfläche). Sonst liefe die Uhr einer Karte schon, während der Mensch noch die Karte darüber entscheidet.
Das ist keine Lesezeit und keine Zeit seit dem Vorschlag. Das Gate kennt keinen Zeitpunkt "geöffnet".

Die Schwellen sind eine ANNAHME aus einer ungeprüften Recherche, keine Studie. Sie sind hier einstellbar.
index.html nutzt dieselben Werte (test_peec.py prüft das).
"""

from __future__ import annotations

from typing import Any

SCHWELLE_SEKUNDEN = 2.0  # Annahme, ungeprüft
MINDEST_ANZAHL = 3  # so viele Entscheidungen einer Klasse in Folge, bevor der Alarm überhaupt angehen kann
FENSTER = 10  # nur die letzten N Entscheidungen einer Klasse zählen


def bewerte_klasse(entscheidungen: list[dict[str, Any]], *, schwelle_s: float = SCHWELLE_SEKUNDEN,
                   mindest: int = MINDEST_ANZAHL, fenster: int = FENSTER) -> dict[str, Any]:
    """Entscheidungen einer Klasse in zeitlicher Reihenfolge: {"entscheidung": "freigegeben"|"abgelehnt"|..., "dauer_s": float|None}.

    Alarm, wenn die letzten n (mindest <= n <= fenster) Entscheidungen alle gemessen, alle schneller als die Schwelle
    und keine davon abgelehnt sind. Ungemessene Klicks (dauer_s None) zählen nicht als schnell.
    """
    letzte = entscheidungen[-fenster:]
    gemessen = [e for e in letzte if isinstance(e.get("dauer_s"), (int, float)) and not isinstance(e.get("dauer_s"), bool)]
    abgelehnt = sum(1 for e in letzte if e.get("entscheidung") == "abgelehnt")
    # Die zusammenhängende Folge schneller, nicht abgelehnter Entscheidungen am Ende
    folge = 0
    for e in reversed(letzte):
        d = e.get("dauer_s")
        if e.get("entscheidung") == "abgelehnt" or not isinstance(d, (int, float)) or isinstance(d, bool) or d >= schwelle_s:
            break
        folge += 1
    alarm = folge >= mindest
    return {
        "alarm": alarm,
        "folge_schnell": folge,
        "anzahl": len(letzte),
        "gemessen": len(gemessen),
        "abgelehnt": abgelehnt,
    }


RAT_OFFEN = "Schau dir die nächste genauer an."
RAT_LEER = "Schau dir die nächsten genauer an, wenn neue kommen."


def alarm_text(klasse: str, bewertung: dict[str, Any], schwelle_s: float = SCHWELLE_SEKUNDEN, offen: bool = True) -> str:
    """offen: steht noch eine Karte offen? Sonst passt "die nächste" nicht, dann der Satz für neue Karten."""
    if not bewertung["alarm"]:
        return ""
    n = bewertung["folge_schnell"]
    s = f"{schwelle_s:g}".replace(".", ",")
    return (f"Die letzten {n} Freigaben auf {klasse} kamen in unter {s} Sekunden, keine abgelehnt. "
            + (RAT_OFFEN if offen else RAT_LEER))
