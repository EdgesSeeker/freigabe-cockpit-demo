"""Mandanten-Regeln, die Peec-Vorschläge vor der Freigabe prüfen (reine Logik, kein Netz, keine Dateien).

Jede Regel liefert einen Vorprüfungs-Eintrag im Format von rules.pruefe_karte_vorpruefungen:
{"label", "bestanden", "dauer_s", "detail", "status", "regel"}.
Status: "ok", "abgelehnt" (bleibt abgelehnt) oder "gesperrt_bis_beleg" (rückt mit gültigem Beleg vor).

Vor jeder Prüfung wird der Text normalisiert (Senior-Review W3): HTML-Entities aufgelöst, NFKC,
unsichtbare Zeichen und weiche Trennzeichen entfernt, Bindestriche zu Leerzeichen.
"""

from __future__ import annotations

import html
import re
import unicodedata
from typing import Any, Iterable

# Peecs eigene Verbotsliste aus Brief A (wortgleich), Umlaute und Umschrift beide erkannt
VERBOTSLISTE: tuple[str, ...] = ("die beste", "am besten", "führend", "Nummer eins", "garantiert", "immer", "nie", "vollständig")
_VERBOTS_MUSTER: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("die beste", re.compile(r"\bdie\s+beste\w*", re.IGNORECASE)),
    ("am besten", re.compile(r"\bam\s+besten\b", re.IGNORECASE)),
    ("führend", re.compile(r"\bf(?:ü|ue)hrend\w*", re.IGNORECASE)),
    ("Nummer eins", re.compile(r"\b(?:nummer|nr)\s*\.?\s*(?:eins|1)\b", re.IGNORECASE)),
    ("garantiert", re.compile(r"\bgarantiert\w*", re.IGNORECASE)),
    ("immer", re.compile(r"\bimmer\b", re.IGNORECASE)),
    ("nie", re.compile(r"\bnie\b", re.IGNORECASE)),
    ("vollständig", re.compile(r"\bvollst(?:ä|ae)ndig\w*", re.IGNORECASE)),
)

# Ein Zitat in Anführungszeichen, das mit „?“ endet
_FRAGEN_ZITAT = re.compile(
    r"„([^“”\"]*\?)\s*[“”]"  # deutsch „…?“
    r"|“([^“”]*\?)\s*”"  # englisch “…?”
    r"|\"([^\"]*\?)\s*\""  # gerade "…?"
    r"|«([^»]*\?)\s*»"  # Guillemets
)

_PREIS = re.compile(
    r"\bpric(?:e|es|ing)\b|\bpreis\w*|€|£|\$|¥|\b(?:EUR|USD|CHF|GBP)\b|\beuro\b|\bfranken\b"
    r"|\d+[.,]\d{2}\b|\bkoste[tn]?\b|\bgeb(?:ü|ue)hr\w*|\babo\b|\babonnement\w*|\bsubscription\b"
    r"|\b(?:pro|je|im)\s+monat\b|/\s*monat\b|\bmonatlich\b|\b(?:per|a)\s+month\b|/\s*mo\b|\bcosts?\b",
    re.IGNORECASE,
)
_WERTUNG = re.compile(
    r"\bbess(?:e)?re[nrs]?\s+wahl\b|\bbesser\s+als\b|\bbetter\s+(?:choice|than)\b|\b(?:ü|ue)berlegen\w*"
    r"|\bschl(?:ä|ae)gt\b|\bbeats?\b|\boutperform\w*|\bbesiegt\b",
    re.IGNORECASE,
)
# Vergleichsseite fail-closed: jedes Pfad-Wort, das auf einen Vergleich deutet (W3)
_VERGLEICH = re.compile(
    r"vergleich|compar\w*|alternativ\w*|(?:^|[/_.?#=&-])(?:vs|versus)(?:$|[/_.?#=&-])",
    re.IGNORECASE,
)
# Erlaubte Buchstaben in Live-Text: Latein mit deutschen und westeuropäischen Akzenten. Alles andere kann ein Doppelgänger sein.
_ERLAUBTE_BUCHSTABEN = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]")
# Beleg nur als Link oder Dateiverweis (W4)
_BELEG = re.compile(r"^(?:https://[^\s/]+\.[^\s/]+/\S*|datei:[\w./-]+\.(?:pdf|png|jpe?g|csv|xlsx?|docx?|txt|md))$", re.IGNORECASE)
_UNSICHTBAR = re.compile("[\u00ad\u200b\u200c\u200d\u2060\ufeff\u180e]")
_STRICHE = re.compile("[-\u2010\u2011\u2012\u2013\u2014\u2212]")

# Quelle (hybridos main): .claude/plans/done/suche-sichtbar-bauen/03-vergleichsseiten.md Z. 24, 29, 36 (Vergleichsseiten 13.10.,
# Commits ff35cdbc7f und 11c26f8bb2), bestätigt in .claude/plans/done/suche-ausbau/05-bestenliste.md Z. 10 (Bestenliste 16.10., a005734502)
ABSICHT_KEINE_PREISE = ("Auf Vergleichsseiten steht seit 16.10. kein Preis. Loadcasts Preis wechselt je App-Store-Land, "
                        "und eine fremde Zahl kommt nur mit Beleg auf die Seite")
UWG_WERTUNG = "Wertungssatz, braucht Beleg (UWG-Regel der Seite)"


def normalisiere(text: str) -> str:
    """HTML-Entities, Unicode-Formen, unsichtbare Zeichen und Bindestriche vereinheitlichen."""
    t = html.unescape(text or "")
    t = unicodedata.normalize("NFKC", t)
    t = _UNSICHTBAR.sub("", t)
    t = _STRICHE.sub(" ", t)
    return re.sub(r"[ \t\u00a0]+", " ", t)


def _frage_kern(frage: str) -> str:
    return re.sub(r"\s+", " ", normalisiere(frage)).strip().strip("„“”\"«»").strip().lower()


def entferne_fragen_zitate(text: str, erlaubte_fragen: Iterable[str] = ()) -> str:
    """Nimmt nur zitierte Nutzerfragen heraus, die wortgleich in Peecs Fragenliste stehen. Alles andere bleibt Live-Text."""
    erlaubt = {_frage_kern(f) for f in erlaubte_fragen if f}

    def ersetze(m: re.Match[str]) -> str:
        inhalt = next(g for g in m.groups() if g is not None)
        return " " if _frage_kern(inhalt) in erlaubt else m.group(0)

    return _FRAGEN_ZITAT.sub(ersetze, normalisiere(text))


def ist_vergleichsseite(seite: str) -> bool:
    return bool(_VERGLEICH.search(normalisiere(seite or "").replace(" ", "-")))


def ist_gueltiger_beleg(beleg: str | None) -> bool:
    return bool(beleg) and bool(_BELEG.match(beleg.strip()))


def _eintrag(regel: str, label: str, status: str, detail: str) -> dict[str, Any]:
    return {"regel": regel, "label": label, "bestanden": status == "ok", "status": status, "dauer_s": 0.0, "detail": detail}


def fremde_buchstaben(text: str) -> list[str]:
    """Buchstaben außerhalb von Latein und Latin-1, z. B. kyrillisches е oder das punktlose ı (Doppelgänger)."""
    return sorted({z for z in normalisiere(text) if z.isalpha() and not _ERLAUBTE_BUCHSTABEN.fullmatch(z)})


def pruefe_verbotsliste(text: str, erlaubte_fragen: Iterable[str] = ()) -> dict[str, Any]:
    """Peecs Verbotsliste auf Live-Text. Nur wortgleich bekannte Nutzerfragen im Zitat sind ausgenommen."""
    erlaubte_fragen = tuple(erlaubte_fragen)
    fremd = fremde_buchstaben(text)
    if fremd:
        return _eintrag("verbotsliste", "Verbotsliste", "abgelehnt",
                        f"Abgelehnt: Live-Text enthält Zeichen aus fremden Schriften ({', '.join(repr(z) for z in fremd)}). "
                        "Sie können Wörter der Verbotsliste tarnen.")
    eigener_text = entferne_fragen_zitate(text, erlaubte_fragen)
    treffer = [wort for wort, muster in _VERBOTS_MUSTER if muster.search(eigener_text)]
    if treffer:
        return _eintrag("verbotsliste", "Verbotsliste", "abgelehnt",
                        f"Abgelehnt: Live-Text enthält {', '.join(repr(t) for t in treffer)} (Peecs Verbotsliste).")
    ausgenommen = [wort for wort, muster in _VERBOTS_MUSTER if muster.search(normalisiere(text))]
    if ausgenommen:
        return _eintrag("verbotsliste", "Verbotsliste", "ok",
                        f"Kein Treffer im eigenen Text. {', '.join(repr(t) for t in ausgenommen)} steht nur in einer zitierten Nutzerfrage aus Peecs Fragenliste.")
    return _eintrag("verbotsliste", "Verbotsliste", "ok", "Kein Wort der Verbotsliste im Live-Text.")


def pruefe_preis_auf_vergleichsseite(text: str, seite: str, erlaubte_fragen: Iterable[str] = ()) -> dict[str, Any]:
    vergleich = ist_vergleichsseite(seite)
    if vergleich and _PREIS.search(entferne_fragen_zitate(text, erlaubte_fragen)):
        return _eintrag("keine_preise_vergleich", "Keine Preise auf Vergleichsseiten", "abgelehnt",
                        f"Abgelehnt: {ABSICHT_KEINE_PREISE}.")
    return _eintrag("keine_preise_vergleich", "Keine Preise auf Vergleichsseiten", "ok",
                    "Kein Preis auf einer Vergleichsseite." if vergleich else "Keine Vergleichsseite.")


def pruefe_wertung_mit_beleg(text: str, seite: str, beleg: str | None = None, erlaubte_fragen: Iterable[str] = ()) -> dict[str, Any]:
    if ist_vergleichsseite(seite) and _WERTUNG.search(entferne_fragen_zitate(text, erlaubte_fragen)):
        if ist_gueltiger_beleg(beleg):
            return _eintrag("wertung_braucht_beleg", "Wertung mit Beleg", "ok", f"Wertungssatz mit Beleg: {beleg.strip()[:160]}")
        grund = f"Gesperrt bis ein Beleg angehängt ist: {UWG_WERTUNG}."
        if beleg:
            grund += " Der angegebene Beleg ist kein Link (https://…) und kein Dateiverweis (datei:….pdf)."
        return _eintrag("wertung_braucht_beleg", "Wertung mit Beleg", "gesperrt_bis_beleg", grund)
    return _eintrag("wertung_braucht_beleg", "Wertung mit Beleg", "ok", "Kein Wertungssatz auf einer Vergleichsseite.")


def pruefe_live_text(text: str, seite: str, beleg: str | None = None, erlaubte_fragen: Iterable[str] = ()) -> list[dict[str, Any]]:
    """Alle drei Mandanten-Regeln für einen Text, der live gehen soll."""
    erlaubte_fragen = tuple(erlaubte_fragen)
    return [
        pruefe_verbotsliste(text, erlaubte_fragen),
        pruefe_preis_auf_vergleichsseite(text, seite, erlaubte_fragen),
        pruefe_wertung_mit_beleg(text, seite, beleg, erlaubte_fragen),
    ]


def gesamt_status(pruefungen: list[dict[str, Any]]) -> str:
    """abgelehnt schlägt gesperrt_bis_beleg schlägt text_fehlt schlägt ok."""
    stati = {p.get("status") for p in pruefungen}
    for s in ("abgelehnt", "gesperrt_bis_beleg", "text_fehlt"):
        if s in stati:
            return s
    return "ok"
