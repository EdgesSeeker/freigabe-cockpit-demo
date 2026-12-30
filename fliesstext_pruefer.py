"""Liest die Begründung eines Agenten mit einem Sprachmodell und zieht Aussagen in die feste Form von rules.py.

Das Modell entscheidet nichts. Es liefert nur Aussagen, und rules.py liest sie im Zielsystem nach. Klappt etwas nicht
(Zeit, Aufruf, Form, Obergrenze), ist das Ergebnis „nicht geprüft“ mit einem festen Grund. Text aus dem Modell kommt nie
auf die Karte, nur Kennungen und Zahlen, die pruefe_behauptungen_form angenommen hat.
Gemessen wird das mit pruefsatz/messen.py.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

from rules import PRUEFBARE_QUELLE, gelesener_text, pruefe_behauptungen_form

HIER = Path(__file__).resolve().parent
# Version und Prüfsumme gehören zusammen: eine geänderte Prompt-Datei ohne neue Version startet nicht.
PROMPTS = {
    "v1": "10c9fa171684e9ddff8853b872441cc4e20642510fb2f9cffd4392e0d5df2bb3",
}
PROMPT_VERSION = "v1"
ZEITLIMIT_SEKUNDEN = 10.0  # für beide Versuche zusammen
MAX_VERSUCHE = 2
# Obergrenzen, danach heißt es „nicht geprüft“. Ein Agent allein darf nicht alles verbrauchen.
FENSTER_SEKUNDEN = 24 * 3600
MAX_AUFRUFE = 500  # je Fenster, alle Agenten zusammen
MAX_JE_AGENT = 100  # je Fenster
MAX_GLEICHZEITIG = 3  # so viele Programme laufen höchstens zugleich, wer wartet, verbraucht sein Zeitlimit

# Sieht etwas so aus, geht der Text an kein Modell. Lieber einmal zu oft: dann liest der Mensch ohne Hilfe.
# Namen erkennt das nicht, dafür bräuchte es wieder ein Modell.
_STRICH = r"[\s().,/\u2010-\u2015\u2212-]"
KONTAKTDATEN = re.compile(
    r"[^\s@]+@[^\s@]+\.[^\s@]+"  # Mailadresse
    rf"|\b[a-z]{{2}}\d{{2}}(?=(?:\D{{0,6}}\d){{8}})(?:{_STRICH}?[a-z0-9]{{4}}){{2,}}",  # IBAN: Land, zwei Prüfziffern, Vierergruppen
    re.IGNORECASE)
NUMMER_ANFANG = re.compile(r"(?<!\w)(?<!\d[.,-])[+0]")
NUMMER = re.compile(rf"[+0](?:{_STRICH}*\d){{7,}}")  # Telefonnummer: beginnt mit + oder 0, dann mindestens sieben Ziffern
# Fängt es wie ein Datum oder ein Betrag an, ist es keine Nummer. „01-12-26 345 67“ gilt trotzdem als eine, dort ist beides möglich.
_TAG, _MONAT = r"0[1-9]", r"(?:0?[1-9]|1[0-2])"
DATUM_ODER_BETRAG = re.compile(
    rf"{_TAG}\.{_MONAT}\.(?:20\d\d(?!\d)|\d\d(?!\.?\d)|(?!\d))"  # 01.12.2026, 01.12.26, 01.12.
    rf"|{_TAG}([/-]){_MONAT}\1(?:20\d\d(?!\d)|\d\d(?!{_STRICH}*\d))"  # 01-12-2026, 01/12/26
    r"|0[.,]\d{1,2}(?!\d)")  # 0,80


def enthaelt_kontaktdaten(text: str) -> bool:
    """Geprüft wird der Text, wie er kam, und so, wie man ihn liest (30.12.): Ein weicher Trennstrich in einer IBAN oder eine arabische Ziffer
    in einer Telefonnummer versteckt sie nicht. Ein Treffer reicht."""
    return any(_kontaktdaten_in(t) for t in (text, gelesener_text(text)))


def _kontaktdaten_in(text: str) -> bool:
    if KONTAKTDATEN.search(text):
        return True
    ab = 0
    while anfang := NUMMER_ANFANG.search(text, ab):
        harmlos = DATUM_ODER_BETRAG.match(text, anfang.start())
        if not harmlos and NUMMER.match(text, anfang.start()):
            return True
        ab = (harmlos or anfang).end()
    return False


# Listenpreise in US-Dollar je Million Token (Eingabe, Ausgabe), Anthropic, Stand 10.12.2026, ohne Zwischenspeicher-Rabatt
PREISE = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-6": (2.00, 10.00)}


class Antwort(NamedTuple):
    text: str
    modell: str | None = None
    eingabe_token: int | None = None  # mit dem Text, den das Programm claude selbst mitschickt
    ausgabe_token: int | None = None


# (Systemtext, Eingabe, Sekunden) -> Antwort. Mehr weiß der Rest des Programms vom Modell nicht.
Aufruf = Callable[[str, str, float], Antwort]


class ModellFehler(Exception):
    """Der Aufruf hat keine brauchbare Antwort gebracht."""


def summe(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def kosten_usd(modell: str | None, eingabe_token: int, ausgabe_token: int) -> float | None:
    """Zum Listenpreis. None, wenn zu diesem Modell kein Preis bekannt ist, statt null zu behaupten."""
    preis = PREISE.get(modell or "")
    return None if preis is None else (eingabe_token * preis[0] + ausgabe_token * preis[1]) / 1_000_000


def lade_prompt(version: str = PROMPT_VERSION) -> str:
    text = (HIER / "pruefsatz" / f"prompt-{version}.txt").read_text(encoding="utf-8")
    if summe(text) != PROMPTS[version]:
        raise RuntimeError(f"prompt-{version}.txt passt nicht zur Prüfsumme. Ein geänderter Prompt braucht eine neue Version.")
    return text


def baue_eingabe(text: str) -> str:
    """Als JSON verpackt, damit der Text des Agenten nicht aus seinem Feld ausbrechen kann."""
    return json.dumps({"text": text}, ensure_ascii=False)


def lese_antwort(antwort: str) -> list[dict[str, Any]]:
    """Streng: genau ein JSON-Objekt mit genau einem Feld. Alles andere ist ein Fehler, nichts wird still weggelassen."""
    try:
        daten = json.loads(antwort)
    except (ValueError, RecursionError) as err:
        raise ModellFehler("form") from err
    if not isinstance(daten, dict) or set(daten) != {"behauptungen"} or not isinstance(daten["behauptungen"], list):
        raise ModellFehler("form")
    behauptungen, fehler = pruefe_behauptungen_form(daten["behauptungen"])
    if fehler:
        raise ModellFehler("form")
    # Fall W11 (24.12.): einmal nannte das Modell bei einem Tagesbudget die Quelle „cms“. Dort liest das Gate nicht nach, eine
    # falsche Zahl wäre durchgegangen. Ein Tagesbudget gibt es nur bei Kampagnen, das muss kein Modell entscheiden.
    return [{**b, "quelle": PRUEFBARE_QUELLE} if b["aussage"] == "budget_ist" else b for b in behauptungen]


class FliesstextPruefer:
    def __init__(self, aufruf: Aufruf, *, prompt_version: str = PROMPT_VERSION, zeitlimit: float = ZEITLIMIT_SEKUNDEN,
                 max_aufrufe: int = MAX_AUFRUFE, max_je_agent: int = MAX_JE_AGENT) -> None:
        self._aufruf, self._prompt, self._version = aufruf, lade_prompt(prompt_version), prompt_version
        self._zeitlimit, self._max, self._max_je_agent = zeitlimit, max_aufrufe, max_je_agent
        self._aufrufe: list[tuple[float, str]] = []
        self._schloss, self._plaetze = threading.Lock(), threading.BoundedSemaphore(MAX_GLEICHZEITIG)

    def _darf_aufrufen(self, agent: str) -> bool:
        jetzt = time.monotonic()
        with self._schloss:
            self._aufrufe = [(t, a) for t, a in self._aufrufe if t > jetzt - FENSTER_SEKUNDEN]
            if len(self._aufrufe) >= self._max or sum(a == agent for _, a in self._aufrufe) >= self._max_je_agent:
                return False
            self._aufrufe.append((jetzt, agent))
            return True

    def _frage(self, eingabe: str, ende: float) -> Antwort:
        if not self._plaetze.acquire(timeout=max(0.0, ende - time.monotonic())):
            raise TimeoutError
        try:
            rest = ende - time.monotonic()
            if rest <= 0:
                raise TimeoutError
            return self._aufruf(self._prompt, eingabe, rest)
        finally:
            self._plaetze.release()

    def lies(self, text: str, agent: str = "") -> dict[str, Any]:
        """{"grund": None, "behauptungen": [...], "aufrufe": [...]} oder mit Grund und ohne Behauptungen. Wirft nie.

        "aufrufe" ist für das Protokoll: je Versuch ein Eintrag mit Prüfsummen statt Text. So lässt sich später sagen, welches
        Modell mit welcher Anweisung geantwortet hat, ohne dass Kundendaten ein zweites Mal gespeichert sind."""
        if enthaelt_kontaktdaten(text):
            return {"grund": "Dort sieht etwas nach Kontaktdaten oder einer IBAN aus, darum ging der Text an keine KI.", "behauptungen": [], "aufrufe": []}
        ende = time.monotonic() + self._zeitlimit
        grund = "Das Modell hat nicht geantwortet."
        eingabe, aufrufe = baue_eingabe(text), []
        for _ in range(MAX_VERSUCHE):
            if time.monotonic() >= ende:
                grund = "Das Modell war zu langsam."
                break
            if not self._darf_aufrufen(agent):
                grund = "Die Obergrenze an Modell-Aufrufen ist erreicht."
                break
            start = time.monotonic()
            aufruf: dict[str, Any] = {"ergebnis": "keine_antwort", "modell": None, "prompt_version": self._version, "prompt_sha256": PROMPTS[self._version],
                                      "eingabe_sha256": summe(eingabe), "antwort_sha256": None, "eingabe_token": None, "ausgabe_token": None}
            aufrufe.append(aufruf)
            try:
                antwort = self._frage(eingabe, ende)
                aufruf.update(modell=antwort.modell, antwort_sha256=summe(antwort.text),
                              eingabe_token=antwort.eingabe_token, ausgabe_token=antwort.ausgabe_token)
                if time.monotonic() > ende:
                    raise TimeoutError
                behauptungen = lese_antwort(antwort.text)
                aufruf["ergebnis"] = "gelesen"
                return {"grund": None, "behauptungen": behauptungen, "aufrufe": aufrufe}
            except TimeoutError:
                aufruf["ergebnis"], grund = "zu_langsam", "Das Modell war zu langsam."
            except ModellFehler as err:
                if str(err) == "form":
                    aufruf["ergebnis"], grund = "falsche_form", "Die Antwort des Modells hatte die falsche Form."
                else:
                    grund = "Das Modell hat nicht geantwortet."
            except Exception:  # noqa: BLE001  was auch immer im Aufruf bricht, der Vorschlag geht ungeprüft an den Menschen
                grund = "Das Modell hat nicht geantwortet."
            finally:
                aufruf["dauer_ms"] = round((time.monotonic() - start) * 1000)
        return {"grund": grund, "behauptungen": [], "aufrufe": aufrufe}


def rufe_claude_cli(modell: str, system: str, eingabe: str, sekunden: float) -> dict[str, Any]:
    """Ein Aufruf über die Kommandozeile, ohne Werkzeuge und in einem leeren Ordner. Gibt das ganze Ergebnis-JSON zurück."""
    befehl = ["claude", "-p", "--model", modell, "--output-format", "json", "--max-turns", "1", "--safe-mode",
              "--no-session-persistence", "--tools", "", "--system-prompt", system]
    with tempfile.TemporaryDirectory(prefix="pruefer-") as leer:
        try:
            lauf = subprocess.run(befehl, input=eingabe, capture_output=True, text=True, encoding="utf-8", cwd=leer, timeout=sekunden)
        except subprocess.TimeoutExpired as err:
            raise TimeoutError from err
        except OSError as err:
            raise ModellFehler("aufruf") from err
    try:
        daten = json.loads(lauf.stdout)
    except ValueError as err:
        raise ModellFehler("aufruf") from err
    if lauf.returncode != 0 or not isinstance(daten, dict) or daten.get("is_error") or not isinstance(daten.get("result"), str):
        raise ModellFehler("aufruf")
    return daten


def als_antwort(daten: dict[str, Any], modell: str) -> Antwort:
    """Aus dem Ergebnis-JSON der Kommandozeile. Fehlt eine Zahl oder das Modell, bleibt das Feld leer, die Antwort gilt trotzdem."""
    u, modelle = daten.get("usage") or {}, daten.get("modelUsage") or {}
    # Das Programm kann nebenbei ein kleines Hilfsmodell nutzen. Im Protokoll steht das Modell, das gefragt war.
    name = next((m for m in modelle if modell in m), None)
    teile = [u.get("input_tokens"), u.get("cache_creation_input_tokens") or 0, u.get("cache_read_input_tokens") or 0]
    ausgabe = u.get("output_tokens")
    if not all(isinstance(z, int) for z in (*teile, ausgabe)):
        return Antwort(daten["result"], name)
    return Antwort(daten["result"], name, sum(teile), ausgabe)


def claude_cli(modell: str) -> Aufruf:
    return lambda system, eingabe, sekunden: als_antwort(rufe_claude_cli(modell, system, eingabe, sekunden), modell)
