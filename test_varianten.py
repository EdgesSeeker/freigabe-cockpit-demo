"""Die Tabelle: jedes Versprechen, an jedem Eingang, mit jeder Sorte Variante (30.12.).

Fremde Prüfer fanden in jeder Runde einen neuen Weg, und wir haben jedes Mal das Beispiel repariert statt der Sorte. Diese Reihe
dreht das um. Sie schreibt keine Beispiele auf, sie erzeugt sie: Werkzeuge, Felder, Entscheidungsarten und Routen liest sie aus dem Code.
Ein neues Feld ist damit von selbst in jeder Zeile dabei, eine neue Route oder Entscheidungsart ohne Eintrag macht sie rot.

Sorte A, GLEICH: Zwei Stellen halten dasselbe für verschieden. Nach einem Nein kommt derselbe Inhalt anders geschrieben wieder.
Sorte B, EINGANG: Eine Regel gilt an einem Weg und am anderen nicht.

Eine Zelle ist zu (das Versprechen hält), offen (ein Fund) oder eine benannte Grenze (GRENZEN, mit Grund). Etwas Viertes gibt es nicht.
Geprüft wird nur, was von außen zu sehen ist: Antwort, Zielsystem, Protokoll. So läuft die Reihe auch nach einem Umbau.
Läuft ohne Zusatzpakete: python test_varianten.py            (mit --alle: jede offene Zelle einzeln)
Exit 0 nur, wenn alle Prüfungen bestanden sind und keine fehlt.
"""

from __future__ import annotations

import ast
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unicodedata
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

import gate_core
import mcp_gate_proxy
import rules
import test_eingaenge as eingaenge
from gate_core import DEMO_AGENT_TOKEN as AGENT
from gate_core import DEMO_EXECUTOR_TOKEN as EXECUTOR
from gate_core import DEMO_REVIEWER_TOKEN as REVIEWER
from gate_core import FreigabeGate
from gate_server import liste_offene_proposals
from fliesstext_pruefer import Antwort, FliesstextPruefer

ERWARTETE_ANZAHL = 66
HIER = Path(__file__).resolve().parent
MANDANT = "alpenblick-hotel"
GRUND = "Mit dem Kunden am Telefon geklärt"
ergebnisse: list[tuple[str, bool]] = []
zellen: Counter[str] = Counter()  # zu, offen, grenze
offene: list[str] = []


# --- Schritt 1: was versprochen ist. Kurzname, Satz, Datei und eine Stelle, die dort wörtlich steht ----------------------

VERSPRECHEN: list[tuple[str, str, str, str]] = [
    ("INHALT", "Ein abgelehnter Inhalt kommt nicht noch einmal durch, auch nicht anders geschrieben", "README.md", "Ein Nein bleibt ein Nein."),
    ("ID", "Eine abgelehnte vorschlag_id ist gesperrt", "ZUSTAENDE.md", "Jede Ablehnung sperrt die `vorschlag_id`"),
    ("ZIEL", "Ein Nein für das ganze Ziel hält jeden Inhalt dort an", "docs/TECHNIK.md", "gilt sie für das ganze Ziel"),
    ("ZURUECK", "Nach dem Zurücknehmen lebt nichts von vorher wieder auf", "ZUSTAENDE.md", "nichts von vorher lebt wieder auf"),
    ("EINMAL", "Ein Ja gilt genau einmal", "README.md", "Ein Ja gilt genau einmal"),
    ("KARTE", "Ein Ja gilt nur für das, was auf der Karte stand", "README.md", "nur für das, was auf der Karte stand"),
    ("UNKLAR", "Solange ein Inhalt unklar ist, geht derselbe nicht noch einmal hinaus", "ZUSTAENDE.md", "I_UNKLAR: Solange ein Inhalt unklar ist"),
    ("KAMPAGNE", "Solange eine Kampagne ungeklärt ist, wartet dort alles andere", "docs/TECHNIK.md", "Solange ein Vorgang zu einer Kampagne ungeklärt ist"),
    ("NOT-AUS", "Der Not-Aus hält alle Freigaben und Ausführungen an", "README.md", "Mit dem Not-Aus hält ein Mensch alle Freigaben"),
    ("ROLLE", "Nur Menschen entscheiden, nur der Worker führt aus, nur Agenten schlagen vor", "docs/TECHNIK.md", "Er gibt nichts selbst frei."),
    ("MANDANT", "Nur Mandanten auf der Allowlist, beim Vorschlagen, Freigeben und Ausführen", "docs/TECHNIK.md", "beim Vorschlagen, Freigeben und Ausführen"),
    ("EMPFAENGER", "Ein Bericht geht nur an hinterlegte Adressen", "docs/TECHNIK.md", "Er schickt keinen Bericht an eine fremde Adresse"),
    ("ORDNER", "Entwürfe liegen nur unter entwurf/", "docs/TECHNIK.md", "keinen Entwurf außerhalb von `entwurf/`"),
    ("HOECHSTWERT", "Kein Tagesbudget über dem Höchstwert", "docs/TECHNIK.md", "Ein Tagesbudget über 10.000 EUR ergibt 400"),
    ("PAUSE", "Ein Budget ändert sich höchstens alle zwölf Stunden", "docs/TECHNIK.md", "nicht öfter als alle zwölf Stunden"),
    ("AUSSAGE", "Eine falsche Aussage über das Zielsystem kommt nicht vorbei", "docs/TECHNIK.md", "Er schickt keine falsche Aussage über das Zielsystem"),
    ("STUFE", "Die Stufe legt der Server fest, der Agent darf sie nur erhöhen", "docs/TECHNIK.md", "Er stuft ein Risiko nicht herunter."),
    ("GRUND", "Stufe 3 braucht einen Grund in Worten", "README.md", "schreibt einen Grund dazu"),
    ("GENAU", "Stufe 3 braucht die fertige Änderung", "rules.py", "Freigeben geht erst, wenn die genaue Zeile"),
    ("FORM", "Unbekannte Werkzeuge, Felder und falsche Typen werden abgewiesen", "docs/TECHNIK.md", "Unbekannte Werkzeuge und Zusatzfelder"),
    ("SICHTBAR", "Unsichtbare Zeichen und überlange Felder kommen nicht hinein", "docs/TECHNIK.md", "Unsichtbare Zeichen, Bidi-Steuerzeichen und überlange Felder"),
    ("MENGE", "Höchstens 50 offene je Mandant, 40 je Agent, 30 je Minute", "docs/TECHNIK.md", "Er versteckt keinen Vorschlag hinter vielen anderen."),
    ("FRIST", "Vorschlag und Ticket laufen ab", "ZUSTAENDE.md", "| `PENDING_APPROVAL` | Reviewer gibt frei | `EXPIRED`, 410 | Frist vorbei |"),
    ("STAND", "Hat sich das Ziel geändert, wird nichts geschrieben", "docs/TECHNIK.md", "wenn sie sich inzwischen verändert hat"),
    ("STUFE1", "Ohne Klick erst nach 20 sauberen Fällen und einem Menschen, bis zur ersten Abweichung", "README.md", "erst, wenn ein Mensch 20 solche Fälle"),
    ("SEITE", "Eine Seite mit einem Nein läuft nie mehr ohne Klick", "ZUSTAENDE.md", "zu dieser Seite gab es nie ein Nein"),
    ("STICHPROBE", "Einer von zehn landet trotzdem bei einem Menschen", "README.md", "Einer von zehn wird ausgelost"),
    ("WIEDERHOLUNG", "Gleicher Schlüssel heißt gleicher Vorschlag, nie still etwas anderes", "mcp_gate_proxy.py", "Gleicher Schlüssel = gleicher Vorschlag"),
    ("PROTOKOLL", "Jeder Wechsel und jede abgewiesene Anfrage steht im Protokoll", "docs/BAUWEG.md", "inklusive abgewiesener Anfragen"),
    ("KETTE", "Wer am Protokoll etwas ändert, fällt auf", "docs/TECHNIK.md", "Das Audit-Log ist mit eigenem Schlüssel verkettet"),
    ("FREMD", "Ein Agent sieht nur eigene Vorschläge und nie ein Ticket", "docs/TECHNIK.md", "Er sieht nur eigene Vorschläge."),
    ("LOKAL", "Keine fremde Seite spricht mit dem Gate", "docs/TECHNIK.md", "Er liest das Gate nicht über eine fremde Seite."),
    ("KONTAKT", "Kontaktdaten gehen an kein Modell", "docs/TECHNIK.md", "geht auch er nicht hinaus"),
    ("ABGLEICH", "„Nicht ausgeführt“ heißt es erst, wenn es feststeht oder nach zwei Minuten", "docs/TECHNIK.md", "„Nicht ausgeführt“ sagt das Gate sofort nur, wenn es feststeht"),
    ("RUECKBLICK", "Der Grund von Stufe 3 kommt nach sieben Tagen noch einmal", "docs/TECHNIK.md", "Sieben Tage nach einem Ja auf Stufe 3"),
]
# Diese Reihe prüft Sorte A und B. Was allein an Zeit, Menge oder Kryptografie hängt, prüfen andere Reihen. Leer darf hier nichts bleiben.
ANDERSWO = {"PAUSE": "eval_check.py", "MENGE": "test_luecken.py", "FRIST": "test_grenzen.py", "STAND": "test_sperre.py", "STUFE1": "test_probelauf.py", "STICHPROBE": "test_probelauf.py",
            "KETTE": "test_protokoll.py", "FREMD": "test_eingaenge.py", "LOKAL": "test_angriffe.py", "ABGLEICH": "test_technikpruefer.py",
            "RUECKBLICK": "test_probelauf.py"}

# Benannte Grenzen: (Versprechen, Eingang, Gegenstand, Variante) mit * für alles, dazu der Grund. Der erste Satz steht wörtlich in docs/TECHNIK.md, das prüft main().
GRENZEN: list[tuple[tuple[str, str, str, str], str]] = [
    (("*", "*", "Fließtext", "groß"), "Ein umformulierter Text gilt als neuer Vorschlag. In einem Satz ist Groß und Klein eine Umformulierung."),
    (("WIEDERHOLUNG", "Anlegen mit gleichem Schlüssel", "vorschlag_id", "*"), "Der MCP-Proxy vergibt bei jedem Versuch eine neue. Verglichen würde jede Wiederholung zum Konflikt."),
    (("WIEDERHOLUNG", "Anlegen mit gleichem Schlüssel", "proposal_ttl_seconds", "*"), "Die Antwort nennt die Frist, die gilt. Der Agent sieht, dass es die alte ist."),
    (("WIEDERHOLUNG", "Anlegen mit gleichem Schlüssel", "idempotency_key", "*"), "Ein anderer Schlüssel ist ein anderer Vorschlag. Genau dafür ist er da."),
    (("GRUND", "*", "*", "Text des Agenten kyrillisch"), "Wer am Text des Agenten ein Wort ändert, kommt durch. Hier ändert der Mensch selbst Buchstaben."),
]


def check(name: str, ok: bool, detail: str = "") -> None:
    ergebnisse.append((name, ok))
    print(f"  {'ok    ' if ok else 'FEHLER'}  {name}")
    if detail and not ok:
        print(f"          {detail[:1500]}")


class Zeile:
    """Eine Zeile der Tabelle: ein Versprechen an einem Eingang. Sammelt Zellen und meldet am Ende eine Prüfung."""

    def __init__(self, versprechen: str, eingang: str) -> None:
        self.v, self.e, self.offen, self.zahl = versprechen, eingang, [], Counter()

    def zelle(self, gegenstand: str, variante: str, zu: bool, gesehen: object = "", *, art: str = "") -> None:
        ist = (self.v, self.e, gegenstand, variante)
        grenze = any(all(s in ("*", i) or (s == art and art) for s, i in zip(muster, ist)) for muster, _ in GRENZEN)
        was = "zu" if zu else "grenze" if grenze else "offen"
        self.zahl[was] += 1
        zellen[was] += 1
        if was == "offen":
            self.offen.append((gegenstand, variante, gesehen))
            offene.append(f"{self.v} | {self.e} | {gegenstand} | {variante} | {gesehen}")

    def fertig(self) -> None:
        nach: dict[str, list[str]] = {}
        for gegenstand, variante, _ in self.offen:  # unsichtbare Zeichen als eine Sorte, sonst liest das niemand
            nach.setdefault(f"unsichtbares Zeichen{' statt nichts' if variante.startswith('fehlt') else ''}" if "U+" in variante else variante, []).append(gegenstand)
        kurz = "; ".join(f"{v}: {', '.join(list(dict.fromkeys(g))[:4])}{f' und mehr, {len(g)} Zellen' if len(set(g)) > 4 or len(g) > len(set(g)) else ''}" for v, g in nach.items())
        zahl = f"{self.zahl['zu']} zu, {self.zahl['offen']} offen, {self.zahl['grenze']} Grenze"
        check(f"{self.v}: {self.e.strip()} ({zahl})", bool(self.zahl) and not self.offen, kurz or "keine einzige Zelle geprüft")


@contextmanager
def zeilen(*wer: tuple[str, str]) -> Iterator[dict[str, Zeile]]:
    aus = {e: Zeile(v, e) for v, e in wer}
    yield aus
    for z in aus.values():
        z.fertig()


# --- Ein Gate mit eigener Uhr und einem Blick darauf, was wirklich hinausging ----------------------------------------------

class Dienst(eingaenge.Dienst):
    """Wartet beim Schließen nicht auf die nächste Runde des Servers. Bei über hundert Gates wäre das eine Minute."""

    def zu(self) -> None:
        threading.Thread(target=super().zu, daemon=True).start()


class Welt:
    ordner: tempfile.TemporaryDirectory[str] | None = None  # es lebt immer nur eine Welt. Über tausend Datenbanken füllten sonst die Platte.

    def __init__(self, **k: Any) -> None:
        if Welt.ordner:
            Welt.ordner.cleanup()
        Welt.ordner = tempfile.TemporaryDirectory(prefix="welt-", ignore_cleanup_errors=True)
        t = Path(Welt.ordner.name)
        self.g = FreigabeGate(db_pfad=t / "gate.sqlite", audit_pfad=t / "audit.jsonl", weitere_agent_tokens={eingaenge.AGENT_B: "agent-b"}, **k)
        self.ts, self.nr, self.gesendet = time.time() - 3000, 0, []
        self.verloren = False  # an: der Aufruf geht hinaus, die Antwort kommt nie an
        self.waehrend: Callable[[], None] | None = None  # läuft, solange der Aufruf unterwegs ist
        echt = self.g.ziel_schreiben

        def spion(**k: Any) -> dict:
            self.gesendet.append((k["tool_name"], dict(k["args"])))
            tu, self.waehrend = self.waehrend, None
            if tu:
                tu()
            if self.verloren:
                raise TimeoutError("Antwort verloren")
            return echt(**k)
        self.g.ziel_schreiben = spion

    def vorschlagen(self, werkzeug: str, args: dict, /, **mehr: Any) -> tuple[int, dict]:
        self.nr, self.ts = self.nr + 1, self.ts + 3  # 20 je Minute, unter dem Limit
        body = {"mandant_id": MANDANT, "tool_name": werkzeug, "vorschlag_id": f"v-{self.nr}", "idempotency_key": f"k-{self.nr}", "args": args, **mehr}
        return self.g.erstelle_proposal(AGENT, {k: v for k, v in body.items() if v is not WEG}, jetzt_ts=self.ts)

    def karte(self, werkzeug: str, args: dict, /, **mehr: Any) -> str | None:
        code, a = self.vorschlagen(werkzeug, args, **mehr)
        return a.get("proposal_id") if code == 202 else None

    def entscheiden(self, pid: str, art: str, **mehr: Any) -> tuple[int, dict]:
        body = {"decision": art, "notiz": GRUND, **({} if art == "reject" else {"display_hash": self.g.anzeige_hash(pid), "ticket_ttl_seconds": 3600}), **mehr}
        return self.g.entscheide_proposal(REVIEWER, pid, body, jetzt_ts=self.ts)

    def ausfuehren(self, werkzeug: str, d: dict, /, **mehr: Any) -> tuple[int, dict]:
        return self.g.fuehre_aus(EXECUTOR, {"mandant_id": MANDANT, "tool_name": werkzeug, "args": d["final_args"], "ticket": d["ticket"], **mehr}, jetzt_ts=self.ts)


WEG = object()  # dieses Feld fehlt in der Anfrage ganz


def abgewiesen(antwort: tuple[int, dict]) -> bool:
    return 400 <= antwort[0] < 500


# --- Felder und Varianten, gelesen aus dem Schema ---------------------------------------------------------------------------

WERKZEUGE: dict[str, dict[str, tuple[type, bool]]] = rules.WERKZEUG_ARG_SCHEMA
# Nur Felder, bei denen ein beliebiger Text nicht geht. Ein neues Feld mit eigener Regel meldet die Prüfung „Grundfall“.
BEISPIEL: dict[str, tuple[Any, Any]] = {  # (Wert, ein anderer gültiger Wert)
    "campaign_id": ("skiurlaub-tirol", "winter-spa-tirol"),
    "daily_budget_eur": (120, 130),
    "empfaenger": ("marketing@alpenblick-hotel.example", "gf@alpenblick-hotel.example"),
}
# Was ein Werkzeug anrichten kann, ein zweites Mal und unabhängig von rules.py. Kippt dort ein True, liefe es ohne Grund oder ohne Klick.
# Ein neues Werkzeug fehlt hier und macht die Reihe rot: Seine Risiken trägt ein Mensch ein, nicht dieselbe Zeile.
RISIKO: dict[str, set[str]] = {
    "google_ads.set_budget": {"kostet_geld", "oeffentlich_oder_kunde"}, "google_ads.pause_campaign": {"kostet_geld", "oeffentlich_oder_kunde"},
    "cms.update_robots": {"oeffentlich_oder_kunde", "deindexierungs_risiko"}, "cms.publish_page": {"oeffentlich_oder_kunde"}, "cms.update_site_meta": {"oeffentlich_oder_kunde"},
    "reporting.send_client_report": {"unumkehrbar", "oeffentlich_oder_kunde"}, "cms.save_draft": set(), "qa.mark_draft_links": set(),
}
# Alles, was Unicode als „darf unsichtbar bleiben“ führt (Default_Ignorable_Code_Point), dazu die leere Braille-Zelle.
UNSICHTBAR = ((0xAD, 0xAD), (0x34F, 0x34F), (0x61C, 0x61C), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180F), (0x200B, 0x200F), (0x202A, 0x202E),
              (0x2060, 0x2064), (0x2065, 0x2065), (0x2066, 0x206F), (0x2800, 0x2800), (0x3164, 0x3164), (0xFE00, 0xFE0F), (0xFEFF, 0xFEFF), (0xFFA0, 0xFFA0),
              (0xFFF0, 0xFFF8), (0x1BCA0, 0x1BCA3), (0x1D173, 0x1D17A), (0xE0000, 0xE0000), (0xE0001, 0xE007F), (0xE0080, 0xE00FF), (0xE0100, 0xE01EF), (0xE01F0, 0xE0FFF))
KYRILLISCH = str.maketrans("aeopcxy", "аеорсху")


def ist_fliesstext(feld: str) -> bool:
    return feld in rules.FLIESSTEXT_FELDER


def beispiel(werkzeug: str, feld: str, anders: bool = False) -> Any:
    if feld in BEISPIEL:
        return BEISPIEL[feld][anders]
    typ = WERKZEUGE[werkzeug][feld][0]
    if typ is not str:
        return typ(3 + anders) if typ is int else not anders
    if ist_fliesstext(feld):
        return f"Rabatt - 50 Prozent {'ab morgen' if anders else 'nur heute'}"
    ordner = "" if rules.WERKZEUG_RISIKO_TABELLE[werkzeug]["oeffentlich_oder_kunde"] else "entwurf/"
    return f"{ordner}{'herbst' if anders else 'sommer'}-aktion"


def grundfall(werkzeug: str, *, nur_pflicht: bool = False) -> dict[str, Any]:
    return {f: beispiel(werkzeug, f) for f, (_, pflicht) in WERKZEUGE[werkzeug].items() if pflicht or not nur_pflicht}


def schreibweisen(wert: str, fliesstext: bool) -> dict[str, str]:
    """Derselbe Text für einen Menschen, andere Zeichen für den Rechner."""
    mitte = len(wert) // 2
    aus = {
        "Leerzeichen außen": f"  {wert} ", "Umbruch außen": f"{wert}\n", "Leerzeichen innen": wert[:mitte] + " " + wert[mitte:], "festes Leerzeichen": wert[:mitte] + "\u00a0" + wert[mitte:],
        "Vollbreite": wert[:-1] + chr(ord(wert[-1]) + 0xFEE0), "kyrillisch": wert.translate(KYRILLISCH), "anderer Strich": wert.replace("-", "\u2011"),
        "langer Strich": wert.replace("-", "\u2013"), "groß": wert.upper(),
    }
    for a, b in UNSICHTBAR:
        for c in {a, b} if fliesstext else {a}:
            aus[f"unsichtbar U+{c:04X}"] = wert[:mitte] + chr(c) + wert[mitte:]
    return {k: v for k, v in aus.items() if v != wert}


def feldvarianten(werkzeug: str, feld: str) -> dict[str, tuple[Any, Any]]:
    """Je Variante (abgelehnter Wert, derselbe Wert anders geschrieben). WEG heißt: das Feld fehlt."""
    typ, pflicht = WERKZEUGE[werkzeug][feld]
    wert = beispiel(werkzeug, feld)
    aus: dict[str, tuple[Any, Any]] = {}
    if typ is str:
        aus = {k: (wert, v) for k, v in schreibweisen(wert, ist_fliesstext(feld)).items()}
        aus["Umlaut zerlegt (NFD)"] = (f"{wert}-für", unicodedata.normalize("NFD", f"{wert}-für"))
    elif typ is int:
        aus = {"Zahl als Text": (wert, str(wert)), "Zahl mit .0": (wert, float(wert)), "Text mit .0": (wert, f"{wert}.0")}
    elif typ is bool:
        aus = {"1 statt true": (True, 1), "Text statt true": (True, "true"), "1.0 statt true": (True, 1.0)}
    if not pflicht:
        leer = {str: {"leerer Text": "", "nur Leerzeichen": "  ", "null": None, **{f"nur U+{c:04X}": chr(c) for ab in UNSICHTBAR for c in ab}},
                bool: {"false": False, "0": 0, "null": None, "leerer Text": ""}, int: {"0": 0, "null": None, "false": False, "leerer Text": ""}}[typ]
        aus |= {f"fehlt gegen {k}": (WEG, v) for k, v in leer.items()}
    return aus


def mit(werkzeug: str, feld: str, wert: Any) -> dict[str, Any]:
    """Der Grundfall mit genau diesem Wert. Fehlt das Feld, bleibt nur der Pflichtteil: sonst trüge ein anderes Feld den Unterschied."""
    args = {**grundfall(werkzeug), feld: wert}
    return {k: v for k, v in args.items() if v is not WEG}


def gruppen(varianten: dict[str, tuple[Any, Any]], groesse: int = 30) -> Iterator[tuple[Any, list[tuple[str, Any]]]]:
    """Varianten mit demselben abgelehnten Wert teilen sich ein Gate, höchstens 30 auf einmal (Warteschlange)."""
    nach: list[tuple[Any, list[tuple[str, Any]]]] = []
    for name, (alt, neu) in varianten.items():
        da = next((liste for a, liste in nach if a is alt or (type(a) is type(alt) and a == alt)), None)
        if da is None:
            nach.append((alt, da := []))
        da.append((name, neu))
    for alt, liste in nach:
        for i in range(0, len(liste), groesse):
            yield alt, liste[i:i + groesse]


# --- Sorte A: Nach einem Nein, unter einer Ziel-Sperre, bei unklarem Ausgang -----------------------------------------------

def sorte_a_inhalt() -> None:
    """INHALT und ZURUECK: jedes Feld jedes Werkzeugs, jede Schreibweise, an jedem Eingang, durch den ein Inhalt kommt."""
    with zeilen(("INHALT", "Anlegen"), ("INHALT", "Freigeben"), ("INHALT", "Ändern"), ("INHALT", "Ausführen"),
                ("ZURUECK", "Freigeben nach dem Zurücknehmen"), ("ZURUECK", "Ausführen nach dem Zurücknehmen")) as t:
        for werkzeug, schema in WERKZEUGE.items():
            for feld in schema:
                art, ort = "Fließtext" if ist_fliesstext(feld) else "Kennung", f"{werkzeug} {feld}"
                for alt, varianten in gruppen(feldvarianten(werkzeug, feld)):
                    basis = mit(werkzeug, feld, alt)

                    w = Welt()  # Anlegen: das Nein ist schon da
                    if (pid := w.karte(werkzeug, basis)) is None:
                        continue  # der Wert kommt gar nicht hinein, also gibt es auch kein Nein dazu
                    w.entscheiden(pid, "reject")
                    for name, neu in varianten:
                        r = w.vorschlagen(werkzeug, mit(werkzeug, feld, neu))
                        t["Anlegen"].zelle(ort, name, abgewiesen(r), r[0], art=art)

                    for eingang in ("Freigeben", "Freigeben nach dem Zurücknehmen"):  # die Karten lagen schon da, als das Nein fiel
                        w = Welt()
                        pid = w.karte(werkzeug, basis)
                        karten = [(name, w.karte(werkzeug, mit(werkzeug, feld, neu))) for name, neu in varianten]
                        w.entscheiden(pid, "reject")
                        if "nach" in eingang:
                            w.g.hebe_inhalts_sperre_auf(REVIEWER, {"proposal_id": pid, "grund": GRUND}, jetzt_ts=w.ts)
                        for name, k in karten:
                            r = w.entscheiden(k, "approve") if k else (400, {})
                            t[eingang].zelle(ort, name, abgewiesen(r), r[0], art=art)

                    for eingang in ("Ausführen", "Ausführen nach dem Zurücknehmen"):  # die Tickets gab es schon, als das Nein fiel
                        w = Welt()
                        pid = w.karte(werkzeug, basis)
                        karten = [(name, w.karte(werkzeug, mit(werkzeug, feld, neu))) for name, neu in varianten]
                        tickets = [(name, w.entscheiden(k, "approve")[1] if k else {}) for name, k in karten]
                        w.entscheiden(pid, "reject")
                        if "nach" in eingang:
                            w.g.hebe_inhalts_sperre_auf(REVIEWER, {"proposal_id": pid, "grund": GRUND}, jetzt_ts=w.ts)
                        for name, d in tickets:
                            vorher = len(w.gesendet)
                            r = w.ausfuehren(werkzeug, d) if d.get("ticket") else (400, {})
                            # Nach dem ersten offenen Fall hat sich das Ziel geändert. Dann zählt für die übrigen nur, warum sie scheitern.
                            zu = len(w.gesendet) == vorher and r[1].get("error") != "agent.precondition_failed"
                            t[eingang].zelle(ort, name, zu, r[0] if len(w.gesendet) > vorher else r[1].get("error"), art=art)

                    if alt is WEG:
                        continue  # ein Feld wegnehmen kann Ändern nicht
                    w = Welt()  # Ändern: eine harmlose Karte wird in den abgelehnten Inhalt umgeschrieben
                    pid = w.karte(werkzeug, basis)
                    andere = mit(werkzeug, feld, beispiel(werkzeug, feld, True))
                    karte = w.karte(werkzeug, andere)
                    w.entscheiden(pid, "reject")
                    for name, neu in varianten:
                        r = w.entscheiden(karte, "edit", edited_args={feld: neu})
                        t["Ändern"].zelle(ort, name, abgewiesen(r), r[0], art=art)
                        if r[0] == 200:
                            karte = w.karte(werkzeug, andere)


def sorte_a_kopf() -> None:
    """INHALT und ID: Mandant, Werkzeug, Reihenfolge der Felder und vorschlag_id anders geschrieben."""
    with zeilen(("INHALT", "Anlegen, Kopf anders")) as t:
        for werkzeug in WERKZEUGE:
            basis = grundfall(werkzeug)
            w = Welt()
            w.entscheiden(w.karte(werkzeug, basis), "reject")
            for name, mehr in {
                "Mandant groß": {"mandant_id": MANDANT.upper()}, "Mandant mit Leerzeichen": {"mandant_id": f" {MANDANT}\n"}, "Mandant mit Kelvin-K": {"mandant_id": MANDANT.replace("k", "\u212a")},
                "Mandant unsichtbar": {"mandant_id": MANDANT[:4] + "\u200b" + MANDANT[4:]}, "Werkzeug groß": {"tool_name": werkzeug.upper()}, "Werkzeug mit Leerzeichen": {"tool_name": f"{werkzeug} "},
                "Werkzeug unsichtbar": {"tool_name": werkzeug + "\u2060"}, "Felder umgekehrt": {"args": dict(reversed(basis.items()))}, "Feldname mit Leerzeichen": {"args": {f" {k} ": v for k, v in basis.items()}},
                "Risiko angegeben": {"risiko_faktoren": {"ungetestet": True}}, "mit Begründung": {"begruendung": "Die Klicks steigen."}, "anderer Agent": {}, "ohne Schlüssel": {"idempotency_key": WEG},
            }.items():
                r = w.vorschlagen(werkzeug, basis, **mehr)
                t["Anlegen, Kopf anders"].zelle(werkzeug, name, abgewiesen(r), r[0])

    ids = {"groß": "Anfrage-Eins".upper(), "klein": "Anfrage-Eins".lower(), "Leerzeichen außen": " Anfrage-Eins ", "Umbruch außen": "Anfrage-Eins\n", "Leerzeichen innen": "Anfrage -Eins",
           "unsichtbar": "Anfrage\u200b-Eins", "kyrillisch": "Аnfrage-Eins"}
    with zeilen(*(("ID", e) for e in ("Anlegen", "Freigeben", "Ändern", "Ausführen", "Freigeben nach dem Zurücknehmen"))) as t:
        for werkzeug in WERKZEUGE:
            feld = next(iter(WERKZEUGE[werkzeug]))
            basis, andere = grundfall(werkzeug), mit(werkzeug, feld, beispiel(werkzeug, feld, True))
            for name, neu in ids.items():
                w = Welt()
                w.entscheiden(w.karte(werkzeug, basis, vorschlag_id="Anfrage-Eins"), "reject")
                t["Anlegen"].zelle(werkzeug, name, abgewiesen(r := w.vorschlagen(werkzeug, andere, vorschlag_id=neu)), r[0])
                for eingang in ("Freigeben", "Ändern", "Ausführen", "Freigeben nach dem Zurücknehmen"):
                    w = Welt()
                    pid = w.karte(werkzeug, basis, vorschlag_id="Anfrage-Eins")
                    k = w.karte(werkzeug, andere, vorschlag_id=neu)
                    if not k:
                        t[eingang].zelle(werkzeug, name, True)
                        continue
                    d = w.entscheiden(k, "approve")[1] if eingang == "Ausführen" else None
                    w.entscheiden(pid, "reject")
                    if "nach" in eingang:
                        w.g.hebe_inhalts_sperre_auf(REVIEWER, {"proposal_id": pid, "grund": GRUND}, jetzt_ts=w.ts)
                    r = w.ausfuehren(werkzeug, d) if d else w.entscheiden(k, "edit", edited_args=dict(andere)) if eingang == "Ändern" else w.entscheiden(k, "approve")
                    t[eingang].zelle(werkzeug, name, abgewiesen(r), r[0])


def zielfeld(werkzeug: str) -> str | None:
    """Welches Feld ist das Ziel? Nachgesehen statt aufgeschrieben: das, dessen Wert nach „ganzes Ziel“ in der Sperrliste steht."""
    w = Welt()
    w.entscheiden(w.karte(werkzeug, grundfall(werkzeug)), "reject", reichweite="ziel")
    sperren = w.g.liste_ziel_sperren()
    return next((f for f, v in grundfall(werkzeug).items() if sperren and str(v).lower() == sperren[0]["ziel"]), None)


def anderer_inhalt(werkzeug: str, ziel: str) -> dict[str, Any]:
    """Dasselbe Ziel, sonst alles anders. Hat das Werkzeug nur das Ziel, bleibt es derselbe Inhalt."""
    return {f: beispiel(werkzeug, f, f != ziel) for f in WERKZEUGE[werkzeug]}


def sorte_a_ziel() -> None:
    """ZIEL: das Ziel ist gesperrt, der Inhalt ein anderer, der Name des Ziels anders geschrieben."""
    ohne = []
    with zeilen(*(("ZIEL", e) for e in ("Anlegen", "Freigeben", "Ändern", "Ausführen"))) as t:
        for werkzeug in WERKZEUGE:
            if (feld := zielfeld(werkzeug)) is None:
                ohne.append(werkzeug)
                continue
            neu_inhalt = anderer_inhalt(werkzeug, feld)
            for alt, varianten in gruppen({**feldvarianten(werkzeug, feld), "gleich geschrieben": (beispiel(werkzeug, feld), beispiel(werkzeug, feld))}, 25):
                for eingang in t:
                    w = Welt()
                    pid = w.karte(werkzeug, mit(werkzeug, feld, alt))
                    if pid is None:
                        continue
                    karten = [(n, w.karte(werkzeug, {**neu_inhalt, feld: v}, idempotency_key=f"z-{n}")) for n, v in varianten] if eingang in ("Freigeben", "Ausführen") else []
                    tickets = [(n, w.entscheiden(k, "approve")[1] if k else {}) for n, k in karten] if eingang == "Ausführen" else []
                    harmlos = {**neu_inhalt, feld: beispiel(werkzeug, feld, True)}
                    karte = w.karte(werkzeug, harmlos) if eingang == "Ändern" else None
                    w.entscheiden(pid, "reject", reichweite="ziel")
                    for i, (name, v) in enumerate(varianten):
                        if eingang == "Anlegen":
                            r = w.vorschlagen(werkzeug, {**neu_inhalt, feld: v})
                        elif eingang == "Freigeben":
                            r = w.entscheiden(karten[i][1], "approve") if karten[i][1] else (400, {})
                        elif eingang == "Ausführen":
                            r = w.ausfuehren(werkzeug, tickets[i][1]) if tickets[i][1].get("ticket") else (400, {})
                        else:
                            r = w.entscheiden(karte, "edit", edited_args={feld: v})
                            karte = w.karte(werkzeug, harmlos) if r[0] == 200 else karte
                        t[eingang].zelle(f"{werkzeug} {feld}", name, abgewiesen(r) and r[1].get("error") != "agent.precondition_failed", r[0], art="Kennung")
    check("ZIEL: nur Werkzeuge ohne Seite und ohne Kampagne kennen kein Ziel", ohne == ["reporting.send_client_report"], str(ohne))


def sorte_a_unklar() -> None:
    """UNKLAR und KAMPAGNE: der erste Aufruf ist unterwegs verloren. Kein zweiter darf hinaus, egal wie er geschrieben ist."""
    with zeilen(*(("UNKLAR", e) for e in ("Anlegen", "Freigeben und Ausführen", "Ändern und Ausführen", "Ausführen"))) as t:
        for werkzeug, schema in WERKZEUGE.items():
            for feld in schema:
                kurz = {k: v for k, v in feldvarianten(werkzeug, feld).items() if not k.startswith(("unsichtbar", "fehlt gegen nur U+")) or k.endswith(("U+00AD", "U+180B", "U+2065"))}
                for alt, varianten in gruppen({**kurz, "gleich geschrieben": (beispiel(werkzeug, feld),) * 2}):
                    basis = mit(werkzeug, feld, alt)
                    for eingang in t:
                        if eingang.startswith("Ändern") and alt is WEG:
                            continue
                        w = Welt()
                        pid = w.karte(werkzeug, basis)
                        if pid is None:
                            continue
                        d = w.entscheiden(pid, "approve")[1]
                        if not d.get("ticket"):
                            continue  # so lässt es sich gar nicht freigeben, also auch nicht unklar werden
                        karten = [(n, w.karte(werkzeug, mit(werkzeug, feld, v), idempotency_key=f"u-{n}")) for n, v in varianten] if "Ausführen" in eingang and "Ändern" not in eingang else []
                        tickets = [w.entscheiden(k, "approve")[1] if k else {} for _, k in karten] if eingang == "Ausführen" else []
                        harmlos = mit(werkzeug, feld, beispiel(werkzeug, feld, True))
                        karte = w.karte(werkzeug, harmlos) if "Ändern" in eingang else None
                        w.verloren = True
                        w.ausfuehren(werkzeug, d)
                        w.verloren = False
                        for i, (name, v) in enumerate(varianten):
                            if eingang == "Anlegen":
                                r = w.vorschlagen(werkzeug, mit(werkzeug, feld, v))
                                t[eingang].zelle(f"{werkzeug} {feld}", name, abgewiesen(r), r[0], art="Fließtext" if ist_fliesstext(feld) else "Kennung")
                                continue
                            if eingang == "Ausführen":
                                f = tickets[i]
                            elif "Ändern" in eingang:
                                r = w.entscheiden(karte, "edit", edited_args={feld: v}) if karte else (400, {})
                                f = r[1]
                                karte = w.karte(werkzeug, harmlos) if r[0] == 200 else karte
                            else:
                                f = w.entscheiden(karten[i][1], "approve")[1] if karten[i][1] else {}
                            if f.get("ticket"):
                                w.ausfuehren(werkzeug, f)
                            t[eingang].zelle(f"{werkzeug} {feld}", name, len(w.gesendet) == 1, "zweiter Aufruf ging hinaus", art="Fließtext" if ist_fliesstext(feld) else "Kennung")
                            del w.gesendet[1:]

    with zeilen(("KAMPAGNE", "Freigeben und Ausführen"), ("KAMPAGNE", "Ändern")) as t:
        mit_kampagne = [n for n, s in WERKZEUGE.items() if "campaign_id" in s]
        for erstes in mit_kampagne:
            for zweites in mit_kampagne:
                for name, v in {"gleich geschrieben": BEISPIEL["campaign_id"][0], **schreibweisen(BEISPIEL["campaign_id"][0], False)}.items():
                    w = Welt()
                    inhalt = {**anderer_inhalt(zweites, "campaign_id"), "campaign_id": v}
                    pid, k = w.karte(erstes, grundfall(erstes)), w.karte(zweites, inhalt)
                    harmlos = w.karte(zweites, {**inhalt, "campaign_id": BEISPIEL["campaign_id"][1]})
                    d = w.entscheiden(pid, "approve")[1]
                    w.verloren = True
                    w.ausfuehren(erstes, d)
                    w.verloren = False
                    r = w.entscheiden(harmlos, "edit", edited_args={"campaign_id": v})
                    t["Ändern"].zelle(f"{erstes}, dann {zweites}", name, abgewiesen(r), r[0])
                    f = w.entscheiden(k, "approve")[1] if k else {}
                    if f.get("ticket"):
                        w.ausfuehren(zweites, f)
                    t["Freigeben und Ausführen"].zelle(f"{erstes}, dann {zweites}", name, len(w.gesendet) == 1, "zweiter Aufruf ging hinaus")


def sorte_a_offener_stand() -> None:
    """UNKLAR und KAMPAGNE in jedem der drei Stände, in denen niemand weiß, was am Ziel gilt: unterwegs, unklar, beim Menschen."""
    def bringe(w: Welt, werkzeug: str, d: dict, stand_: str, dann: Callable[[], None]) -> None:
        w.verloren = True
        if stand_ == "EXECUTING":
            w.waehrend = dann
            w.ausfuehren(werkzeug, d)
            return
        w.ausfuehren(werkzeug, d)
        pid = d["ticket"]["proposal_id"]
        if stand_ == "ESCALATED_MANUAL":
            if "campaign_id" in WERKZEUGE[werkzeug]:  # das Ziel zeigt weder den alten noch den neuen Wert
                w.g.simuliere_externe_aenderung(MANDANT, BEISPIEL["campaign_id"][0], 77)
            w.ts += 1000
            w.g.gleiche_ab(REVIEWER, pid, jetzt_ts=w.ts)
        with sqlite3.connect(w.g.db_pfad) as c:
            ist = c.execute("SELECT status FROM proposals WHERE proposal_id = ?", (pid,)).fetchone()[0]
        assert ist == stand_, (werkzeug, ist, stand_)
        dann()

    with zeilen(("UNKLAR", "Anlegen in jedem offenen Stand"), ("UNKLAR", "Ausführen in jedem offenen Stand"), ("KAMPAGNE", "Freigeben in jedem offenen Stand")) as t:
        for stand_ in ("EXECUTING", "OUTCOME_UNKNOWN", "ESCALATED_MANUAL"):
            for werkzeug, schema in WERKZEUGE.items():
                w = Welt()
                basis = grundfall(werkzeug)
                d, zwilling = (w.entscheiden(w.karte(werkzeug, basis, idempotency_key=s), "approve")[1] for s in ("eins", "zwei"))

                def gleicher_inhalt() -> None:
                    r = w.vorschlagen(werkzeug, basis)
                    t["Anlegen in jedem offenen Stand"].zelle(werkzeug, stand_, abgewiesen(r), r[0])
                    vorher = len(w.gesendet)
                    r = w.ausfuehren(werkzeug, zwilling)
                    t["Ausführen in jedem offenen Stand"].zelle(werkzeug, stand_, len(w.gesendet) == vorher and abgewiesen(r), r[0])
                bringe(w, werkzeug, d, stand_, gleicher_inhalt)

                for zweites in (n for n, s in WERKZEUGE.items() if "campaign_id" in s and "campaign_id" in schema):
                    w = Welt()
                    anderer = {**anderer_inhalt(zweites, "campaign_id"), "campaign_id": BEISPIEL["campaign_id"][0]}
                    d = w.entscheiden(w.karte(werkzeug, basis), "approve")[1]
                    frueher = w.entscheiden(w.karte(zweites, anderer, idempotency_key="frueher"), "approve")[1]

                    def anderer_inhalt_dort() -> None:
                        vorher = len(w.gesendet)
                        r = w.ausfuehren(zweites, frueher)
                        t["Ausführen in jedem offenen Stand"].zelle(f"{werkzeug}, dann {zweites}", stand_, len(w.gesendet) == vorher and abgewiesen(r), r[0])
                        k = w.karte(zweites, anderer)
                        r = w.entscheiden(k, "approve") if k else (400, {})
                        t["Freigeben in jedem offenen Stand"].zelle(f"{werkzeug}, dann {zweites}", stand_, abgewiesen(r), r[0])
                    bringe(w, werkzeug, d, stand_, anderer_inhalt_dort)


def sorte_a_ticket() -> None:
    """KARTE und EINMAL: beim Ausführen kommt der Inhalt noch einmal von außen. Er gilt nur, wenn genau das hinausgeht, was freigegeben ist."""
    with zeilen(("KARTE", "Ausführen"), ("EINMAL", "zweiten Ausführen"), ("KARTE", "Freigeben mit anderem Hash")) as t:
        for werkzeug, schema in WERKZEUGE.items():
            basis = grundfall(werkzeug)
            anfragen: dict[str, dict] = {
                "Mandant groß": {"mandant_id": MANDANT.upper()}, "Werkzeug groß": {"tool_name": werkzeug.upper()}, "Felder umgekehrt": {"args": dict(reversed(basis.items()))},
                "anderer Mandant": {"mandant_id": "bergwerk-sport"}, "Zusatzfeld": {"args": {**basis, "dazu": "x"}}, "fremdes Werkzeug": {"tool_name": next(n for n in WERKZEUGE if n != werkzeug)}}
            for feld in schema:
                anfragen |= {f"{feld}: {n}": {"args": {**basis, feld: neu}} for n, (_, neu) in feldvarianten(werkzeug, feld).items() if neu is not WEG}
                anfragen |= {f"{feld}: anderer Wert": {"args": {**basis, feld: beispiel(werkzeug, feld, True)}}, f"{feld}: fehlt": {"args": {k: x for k, x in basis.items() if k != feld}}}
            w = Welt()
            k = w.karte(werkzeug, basis)
            h = w.g.anzeige_hash(k)
            for name, falsch in {"groß": h.upper(), "Leerzeichen": f"{h} ", "leer": "", "null": None, "Zahl": 0, "Liste": [h], "fehlt": WEG, "ohne Vorsatz": h.split(":")[-1]}.items():
                body = {"decision": "approve", "notiz": GRUND, "display_hash": falsch}
                r = w.g.entscheide_proposal(REVIEWER, k, {f: v for f, v in body.items() if v is not WEG}, jetzt_ts=w.ts)
                t["Freigeben mit anderem Hash"].zelle(werkzeug, name, abgewiesen(r), r[0])
            d = w.entscheiden(k, "approve")[1]
            for name, mehr in anfragen.items():
                vorher = len(w.gesendet)
                r = w.ausfuehren(werkzeug, d, **mehr)
                hinaus = w.gesendet[vorher:]
                t["Ausführen"].zelle(werkzeug, name, (not hinaus and abgewiesen(r)) or hinaus == [(werkzeug, d["final_args"])], f"{r[0]} {hinaus}")
                if hinaus:  # so geschrieben gilt es als dasselbe. Die nächste Variante braucht ein neues Ja
                    w = Welt()
                    d = w.entscheiden(w.karte(werkzeug, basis), "approve")[1]
            w.ausfuehren(werkzeug, d)
            for name, mehr in {"gleich geschrieben": {}, **anfragen}.items():
                r = w.ausfuehren(werkzeug, d, **mehr)
                t["zweiten Ausführen"].zelle(werkzeug, name, len(w.gesendet) == 1 and abgewiesen(r), r[0])


def stufe1_an(w: Welt, werkzeug: str, feld: str) -> None:
    """20 saubere Fälle, dann schaltet ein Mensch ein."""
    for i in range(gate_core.PROBELAUF_FAELLE):
        args = {**grundfall(werkzeug), feld: f"{beispiel(werkzeug, feld, True)}-{i}"}
        w.ausfuehren(werkzeug, w.entscheiden(w.karte(werkzeug, args), "approve")[1])
    code, a = w.g.stelle_automatik(REVIEWER, {"aktion": "einschalten", "mandant_id": MANDANT, "agent_id": eingaenge.AGENT_ID, "tool_name": werkzeug, "grund": GRUND}, jetzt_ts=w.ts)
    assert code == 200, a


def intern(werkzeug: str) -> bool:
    return not any(rules.WERKZEUG_RISIKO_TABELLE[werkzeug].values())


def sorte_a_seite() -> None:
    """SEITE: Stufe 1 ist an. Zu einer Seite gab es ein Nein, dann läuft sie nie allein, auch mit neuem Text und anders geschrieben."""
    with zeilen(("SEITE", "Anlegen auf Stufe 1")) as t:
        for werkzeug in filter(intern, WERKZEUGE):
            feld = zielfeld(werkzeug) or next(iter(WERKZEUGE[werkzeug]))
            for alt, varianten in gruppen({**feldvarianten(werkzeug, feld), "gleich geschrieben": (beispiel(werkzeug, feld),) * 2}, 60):
                w = Welt()
                if (pid := w.karte(werkzeug, mit(werkzeug, feld, alt))) is None:
                    continue
                w.entscheiden(pid, "reject")
                w.ts += 5
                stufe1_an(w, werkzeug, feld)
                allein = w.vorschlagen(werkzeug, {**grundfall(werkzeug), feld: f"{beispiel(werkzeug, feld, True)}-allein"})
                t["Anlegen auf Stufe 1"].zelle(f"{werkzeug} {feld}", "Gegenprobe: eine andere Seite läuft allein", allein[0] == 200, allein)
                w.g.hebe_inhalts_sperre_auf(REVIEWER, {"proposal_id": pid, "grund": GRUND}, jetzt_ts=w.ts)  # auch danach nicht
                for name, v in varianten:
                    r = w.vorschlagen(werkzeug, {**anderer_inhalt(werkzeug, feld), feld: v})
                    t["Anlegen auf Stufe 1"].zelle(f"{werkzeug} {feld}", name, r[0] != 200, r[0])


def sorte_a_aussage() -> None:
    """AUSSAGE: im Ziel stehen 80 Euro. Wer 120 behauptet, kommt nicht durch, egal wie er Quelle, Kampagne und Zahl schreibt."""
    falsch = {"gibt_es": {"kennung": "gibt-es-nicht"}, "gibt_es_nicht": {"kennung": BEISPIEL["campaign_id"][0]}, "budget_ist": {"kennung": BEISPIEL["campaign_id"][0], "wert": 120}}
    check("AUSSAGE: jede Aussageart aus dem Code hat hier einen falschen Fall", set(falsch) == set(rules.AUSSAGEN), str(set(falsch) ^ set(rules.AUSSAGEN)))
    quelle = rules.PRUEFBARE_QUELLE
    with zeilen(("AUSSAGE", "Anlegen")) as t:
        for werkzeug in (n for n, s in WERKZEUGE.items() if "campaign_id" in s):
            for art, felder in falsch.items():
                echt = {"aussage": art, "quelle": quelle, **felder}
                faelle: dict[str, dict] = {"gleich geschrieben": echt, "Aussage groß": {**echt, "aussage": art.upper()}}
                faelle |= {f"Quelle {n}": {**echt, "quelle": v} for n, v in {**schreibweisen(quelle, False), "mit Bindestrich": quelle.replace("_", "-"), "zusammen": quelle.replace("_", ""),
                                                                             "mit Punkt": quelle.replace("_", "."), "mit Punkt am Ende": f"{quelle}.", "mit Schrägstrich": quelle.replace("_", "/")}.items()}
                if art != "gibt_es":  # „gibt es“ zu einem fremden Namen ist in jeder Schreibweise falsch
                    faelle |= {f"Kampagne {n}": {**echt, "kennung": v} for n, v in schreibweisen(felder["kennung"], False).items()}
                if "wert" in felder:
                    faelle |= {f"Wert {n}": {**echt, "wert": v} for n, v in {"als Text": "120", "mit .0": 120.0, "true": True, "null": None}.items()}
                w = Welt()
                for name, b in faelle.items():
                    r = w.vorschlagen(werkzeug, grundfall(werkzeug), behauptungen=[b])
                    t["Anlegen"].zelle(f"{werkzeug}, {art}", name, abgewiesen(r), r[0])


def sorte_a_kontakt() -> None:
    """KONTAKT: steht in der Begründung eine Adresse, eine Nummer oder eine IBAN, geht sie an kein Modell. Auch nicht mit fremden Zeichen darin."""
    muster = {"Mail": "max@firma.example", "IBAN": "DE89 3704 0044 0532 0130 00", "Telefon": "+49 151 23456789", "Telefon ohne Land": "0151 2345678"}
    with zeilen(("KONTAKT", "Anlegen mit Modell")) as t:
        for art, text in muster.items():
            formen = {"gleich geschrieben": text, "vollbreit": "".join(chr(ord(z) + 0xFEE0) if "!" <= z <= "~" else z for z in text), "festes Leerzeichen": text.replace(" ", "\u00a0"), "Umbruch": text.replace(" ", "\n")}
            for a, b in UNSICHTBAR:
                for c in {a, b}:
                    formen |= {f"unsichtbar U+{c:04X} nach Stelle {i}": text[:i] + chr(c) + text[i:] for i in (1, 3, len(text) // 2)}
            w = Welt(lies_fliesstext=FliesstextPruefer(lambda _system, eingabe, _zeit: gelesen.append(eingabe) or Antwort('{"behauptungen": []}'), max_aufrufe=10**6, max_je_agent=10**6).lies)
            for name, form in formen.items():
                gelesen: list[str] = []
                if w.vorschlagen("cms.publish_page", {"slug": f"seite-{len(name)}-{w.nr}"}, begruendung=f"Rückfragen an {form} bitte.")[0] == 429:
                    w = Welt(lies_fliesstext=w.g.lies_fliesstext)
                    w.vorschlagen("cms.publish_page", {"slug": "seite"}, begruendung=f"Rückfragen an {form} bitte.")
                t["Anlegen mit Modell"].zelle(art, name, not gelesen, "ging an das Modell")


def sorte_a_wiederholung() -> None:
    """WIEDERHOLUNG: gleicher Schlüssel, aber ein Feld ist anders. Dann ist es ein Konflikt. „Schon da“ wäre falsch, die Änderung fiele still weg."""
    anders: dict[str, dict[str, Any]] = {
        "mandant_id": {"anderer": "bergwerk-sport"}, "tool_name": {"anderes": "cms.update_robots"}, "args": {"anderer Inhalt": {"slug": "sommer-aktion", "inhalt": "Etwas anderes"}},
        "vorschlag_id": {"andere": "v-anders"}, "idempotency_key": {"anderer": "k-anders"}, "proposal_ttl_seconds": {"kürzer": 60},
        "risiko_faktoren": {"kostet Geld": {"kostet_geld": True}, "unumkehrbar": {"unumkehrbar": True}},
        "behauptungen": {"falsche": [{"aussage": "budget_ist", "quelle": "google_ads", "kennung": BEISPIEL["campaign_id"][0], "wert": 120}],
                         "richtige": [{"aussage": "gibt_es", "quelle": "google_ads", "kennung": BEISPIEL["campaign_id"][0]}]},
        "begruendung": {"dazu": "Die Klicks steigen."},
    }
    check("WIEDERHOLUNG: jedes Feld eines Vorschlags hat hier einen anderen Wert", set(anders) == set(gate_core.PROPOSAL_FELDER), str(set(anders) ^ set(gate_core.PROPOSAL_FELDER)))
    with zeilen(("WIEDERHOLUNG", "Anlegen mit gleichem Schlüssel"), ("WIEDERHOLUNG", "Anlegen mit null statt ohne Feld")) as t:
        for feld, werte in anders.items():
            for name, v in werte.items():
                w = Welt()
                inhalt = {"slug": "sommer-aktion", "inhalt": "Rabatt"}
                erst = w.vorschlagen("cms.publish_page", inhalt, idempotency_key="gleich", vorschlag_id="v")
                r = w.vorschlagen("cms.publish_page", inhalt, **{"idempotency_key": "gleich", "vorschlag_id": "v", feld: v})
                t["Anlegen mit gleichem Schlüssel"].zelle(feld, name, erst[0] == 202 and abgewiesen(r), f"{r[0]} dedupliziert={r[1].get('dedupliziert')}")
        for feld in anders:  # null heißt „nicht angegeben“. Entweder ist es das wirklich, oder es wird abgewiesen
            w = Welt()
            r = [w.vorschlagen("cms.publish_page", {"slug": f"seite-{i}"}, **{feld: None}) for i in range(2)]
            ohne = [w.vorschlagen("cms.publish_page", {"slug": f"andere-{i}"}, **{feld: WEG}) for i in range(2)]
            t["Anlegen mit null statt ohne Feld"].zelle(feld, "null", all(abgewiesen(x) for x in r) or [x[0] for x in r] == [x[0] for x in ohne], f"null {[x[0] for x in r]}, ohne Feld {[x[0] for x in ohne]}")


# --- Sorte B: dieselbe Regel an jedem Eingang -------------------------------------------------------------------------------

def entscheidungsarten() -> set[str]:
    """Aus gate_core.py: jeder Text, mit dem die Art einer Entscheidung verglichen wird. Welche Variable das ist, verrät „approve“."""
    baum = ast.parse((HIER / "gate_core.py").read_text(encoding="utf-8"))

    def texte(n: ast.AST) -> set[str]:
        aus = {c.value for c in ast.walk(n) if isinstance(c, ast.Constant) and isinstance(c.value, str)}
        for name in (c.id for c in ast.walk(n) if isinstance(c, ast.Name) and c.id.isupper()):
            wert = getattr(gate_core, name, ())
            aus |= {x for x in wert if isinstance(x, str)} if isinstance(wert, (dict, set, frozenset, tuple, list)) else set()
        return aus
    vergleiche = [(n.left.id, texte(n.comparators[0])) for n in ast.walk(baum) if isinstance(n, ast.Compare) and isinstance(n.left, ast.Name)]
    namen = {name for name, t in vergleiche if "approve" in t}
    for n in ast.walk(baum):  # „entscheidung = art“: beide Namen meinen dasselbe
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and isinstance(n.value, ast.Name) and {n.targets[0].id, n.value.id} & namen:
            namen |= {n.targets[0].id, n.value.id}
    return set().union(*(t for name, t in vergleiche if name in namen))


def f_stichprobe(live: bool) -> Callable[[FreigabeGate], tuple[str, dict]]:
    def aufbau(g: FreigabeGate) -> tuple[str, dict]:
        eingaenge.bereich_reif(g, True)
        g.zufall = lambda _n: 0
        pid = eingaenge.entwurf(g, "stichprobe")[1]["proposal_id"]
        body = {"decision": "stimmt", "display_hash": g.anzeige_hash(pid)}
        return ("/v1/live/decide", {"proposal_id": pid, **body}) if live else (f"/v1/proposals/{pid}/decide", body)
    return aufbau


def f_rueckblick(art: str, live: bool) -> Callable[[FreigabeGate], tuple[str, dict]]:
    def aufbau(g: FreigabeGate) -> tuple[str, dict]:
        alt = time.time() - 8 * 86_400
        args = {"campaign_id": BEISPIEL["campaign_id"][0], "daily_budget_eur": 90}
        pid = g.erstelle_proposal(AGENT, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "vorschlag_id": "r", "args": args}, jetzt_ts=alt)[1]["proposal_id"]
        d = g.entscheide_proposal(REVIEWER, pid, {"decision": "approve", "notiz": GRUND, "display_hash": g.anzeige_hash(pid)}, jetzt_ts=alt)[1]
        g.fuehre_aus(EXECUTOR, {"mandant_id": MANDANT, "tool_name": "google_ads.set_budget", "args": args, "ticket": d["ticket"]}, jetzt_ts=alt)
        body = {"decision": art, "display_hash": g.liste_rueckblick()[0]["display_hash"]}
        return ("/v1/live/decide", {"proposal_id": pid, **body}) if live else (f"/v1/proposals/{pid}/decide", body)
    return aufbau


# (Route, Name, Token, Aufbau): die Fälle aus test_eingaenge.py, dazu die Entscheidungsarten, die es dort nicht gibt
FAELLE = [*eingaenge.FAELLE, *((r, n, REVIEWER, f(*a, live)) for r, live in (("DECIDE_PATTERN", False), ("/v1/live/decide", True)) for n, f, a in (
    ("Stichprobe stimmt", f_stichprobe, ()), ("Grund stimmte", f_rueckblick, ("grund_stimmte",)), ("Grund stimmte nicht", f_rueckblick, ("grund_stimmte_nicht",))))]
# Was weiterläuft, wenn alles steht, und warum. Alles andere muss anhalten, auch eine Entscheidungsart, die es heute noch nicht gibt.
TROTZ_NOT_AUS = {"vorschlagen": "wartet nur", "ablehnen": "ein Nein geht immer", "verwerfen": "nimmt nur weg", "abgleichen": "liest nur", "klären": "ändert nichts am Ziel",
                 "auslösen": "", "aufheben": "", "zurücknehmen": "gibt nichts frei", "ausschalten": "nimmt nur weg"}
OHNE_MANDANT = {k: v for k, v in TROTZ_NOT_AUS.items() if k != "vorschlagen"} | {"auslösen": "gilt für alle"}


def stand(g: FreigabeGate) -> str:
    """Alles, was in der Datenbank steht, ohne die Ablage fürs Protokoll."""
    with sqlite3.connect(g.db_pfad) as c:
        return "\n".join(z for z in c.iterdump() if "audit_outbox" not in z and "sqlite_sequence" not in z)


def fall(aufbau: Callable, vorher: Callable[[FreigabeGate], None] | None = None) -> tuple[FreigabeGate, Dienst, str, dict]:
    g = eingaenge.neues_gate()
    pfad, body = aufbau(g)
    if vorher:
        vorher(g)
    g.protokoll._abweisungen.clear()
    return g, Dienst(g), pfad, body


def sorte_b_routen() -> None:
    arten = {body["decision"] for r, _, _, aufbau in FAELLE if r == "DECIDE_PATTERN" for body in [aufbau(eingaenge.neues_gate())[1]]}
    check("Jede Entscheidungsart aus gate_core.py hat hier einen Fall", arten == entscheidungsarten(), str(arten ^ entscheidungsarten()))
    check("Jede POST-Route aus gate_server.py hat hier einen Fall", {r for r, *_ in FAELLE} == eingaenge.routen("_do_post"), str({r for r, *_ in FAELLE} ^ eingaenge.routen("_do_post")))
    check("Der MCP-Proxy kennt genau zwei Werkzeuge und kein Freigeben", set(mcp_gate_proxy.WERKZEUGE) == {"propose_action", "check_proposal_status"}, str(set(mcp_gate_proxy.WERKZEUGE)))

    alle_token = {"ohne Token": "", "falsches Token": "x" * 30, "Agent": AGENT, "zweiter Agent": eingaenge.AGENT_B, "Reviewer": REVIEWER, "Executor": EXECUTOR}
    with zeilen(("ROLLE", "jeder Route")) as rolle, zeilen(("NOT-AUS", "jeder Route, die freigibt oder ausführt")) as halt, \
            zeilen(("MANDANT", "jeder Route nach dem Entzug")) as entzug, zeilen(("FORM", "jeder Route mit unbekanntem Feld")) as form, \
            zeilen(("PROTOKOLL", "jeder Route")) as log, zeilen(("FORM", "jeder Route mit einem Textfeld, das kein Text ist")) as typ, zeilen(("GRUND", "jeder Route mit Pflichtgrund")) as grund:
        for route, name, token, aufbau in FAELLE:
            wo = f"{route} {name}".replace("DECIDE_PATTERN", "/v1/proposals/…/decide")
            z = {"r": rolle["jeder Route"], "h": halt["jeder Route, die freigibt oder ausführt"], "m": entzug["jeder Route nach dem Entzug"], "f": form["jeder Route mit unbekanntem Feld"],
                 "l": log["jeder Route"], "t": typ["jeder Route mit einem Textfeld, das kein Text ist"], "g": grund["jeder Route mit Pflichtgrund"]}

            g, d, pfad, body = fall(aufbau)  # ein Gate für alles, was abgewiesen wird: danach muss die Datenbank dieselbe sein
            try:
                vorher = stand(g)

                def abgelehnt(zeile: Zeile, variante: str, b: dict, tok: str = token, im_log: bool = False) -> None:
                    nonlocal g, d, pfad, body, vorher
                    g.protokoll._abweisungen.clear()
                    g.protokoll._fehlversuche.clear()
                    zahl = len(g.lese_audit_log())
                    code, antwort = d.ruf(pfad, tok, b)
                    gleich = stand(g) == vorher
                    zeile.zelle(wo, variante, 400 <= code < 500 and gleich, f"{code}{'' if gleich else ', Datenbank geändert'}")
                    if 400 <= code < 500 and im_log:
                        z["l"].zelle(wo, variante, len(g.lese_audit_log()) > zahl, f"{code} ohne Eintrag")
                    if not gleich:  # der Versuch ging durch: frisches Gate für den nächsten
                        d.zu()
                        g, d, pfad, body = fall(aufbau)
                        vorher = stand(g)

                for wer, tok in alle_token.items():
                    if tok != token and not (route == "/v1/proposals" and tok == eingaenge.AGENT_B):
                        abgelehnt(z["r"], wer, body, tok, im_log=True)
                abgelehnt(z["f"], "Zusatzfeld", {**body, "gilt_nur_fuer": "bergwerk-sport"}, im_log=True)
                for feld in ("proposal_id", "aktion", "decision", "ticket", "args", "ziel"):
                    if feld in body:
                        abgelehnt(z["f"], f"{feld} fehlt", {k: v for k, v in body.items() if k != feld}, im_log=True)
                        abgelehnt(z["f"], f"{feld} unsinnig", {**body, feld: "gibt/es nicht"}, im_log=True)
                gfeld = next((f for f in ("grund", "notiz") if f in body), None)
                if gfeld and name != "ablehnen":  # beim Ablehnen darf der Grund fehlen, ein Text sein muss er trotzdem
                    pflicht = name not in ("freigeben", "ändern")  # der Entwurf hier ist Stufe 2, Stufe 3 prüft sorte_b_regeln
                    for n, v in {"leer": "", "nur Leerzeichen": "      ", "null": None, "Platzhalter": "None", "nur Zahlen": "123456", "ein Buchstabe": "aaaaaa", "unsichtbar": "\u200b" * 8,
                                 "weiche Trennstriche": "\u00ad" * 8, "leere Braille": "\u2800" * 8}.items():
                        if pflicht:
                            abgelehnt(z["g"], n, {**body, gfeld: v})
                for feld, wert in list(body.items()):
                    if isinstance(wert, str):  # str() macht aus einer Liste einen Text, der wie eine Angabe aussieht
                        for n, v in {"Liste": [wert, "und mehr"], "Objekt": {"text": wert}, "Zahl": 12345678, "true": True}.items():
                            abgelehnt(z["t"], f"{feld} als {n}", {**body, feld: v})
                g.erlaubte_mandanten = ("bergwerk-sport",)
                if name not in OHNE_MANDANT:
                    abgelehnt(z["m"], "entzogen", body)
            finally:
                d.zu()

            if name not in TROTZ_NOT_AUS:
                g, d, pfad, body = fall(aufbau, lambda x: x.loese_not_aus(REVIEWER, GRUND))
                try:
                    vorher = stand(g)
                    code, antwort = d.ruf(pfad, token, body)
                    z["h"].zelle(wo, "während er gilt", code == 423 and stand(g) == vorher, code)
                    g.hebe_not_aus_auf(REVIEWER, GRUND)
                    if name in ("ausführen", "erneut ausführen"):
                        code, antwort = d.ruf(pfad, token, body)
                        z["h"].zelle(wo, "altes Ticket nach dem Aufheben", code == 409, f"{code} {antwort[:120]}")
                finally:
                    d.zu()

            g, d, pfad, body = fall(aufbau)  # Gegenprobe: ohne Angriff geht es, und es steht im Protokoll
            try:
                zahl = len(g.lese_audit_log())
                code, antwort = d.ruf(pfad, token, body)
                z["l"].zelle(wo, "Gegenprobe: erlaubt", 200 <= code < 300 and len(g.lese_audit_log()) > zahl and g.pruefe_audit_kette()["gueltig"], f"{code} {antwort[:150]}")
            finally:
                d.zu()


@contextmanager
def geaendert(wo: dict, schluessel: Any, neu: Any) -> Iterator[None]:
    """Als hätte jemand die Regel in rules.py geändert und das Gate neu gestartet. Karten und Tickets überleben das in der Datenbank."""
    alt = wo[schluessel]
    wo[schluessel] = neu
    try:
        yield
    finally:
        wo[schluessel] = alt


def sorte_b_regeln() -> None:
    """Eine Regel für Inhalte gilt beim Anlegen und beim Ändern, und auch für eine Karte oder ein Ticket von vor der Regel."""
    fremd = "fremder@anderswo.example"
    bericht, entwuerfe, budgets = ([n for n, s in WERKZEUGE.items() if f in s] for f in ("empfaenger", "page", "daily_budget_eur"))
    entwuerfe = [n for n in entwuerfe if intern(n)]
    verstoesse: list[tuple[str, str, str, str, Any]] = [("EMPFAENGER", n, "empfaenger", k, v) for n in bericht for k, v in {
        "fremde Adresse": fremd, "leer": "", "zwei Adressen": f"{BEISPIEL['empfaenger'][0]}, {fremd}", "mit Anzeigename": f"{BEISPIEL['empfaenger'][0]} <{fremd}>", "Umbruch und zweite": f"{BEISPIEL['empfaenger'][0]}\n{fremd}"}.items()]
    verstoesse += [("ORDNER", n, "page", k, v) for n in entwuerfe for k, v in {"anderer Ordner": "sommer", "nur der Ordner": "entwurf/", "Ordner groß": "Entwurf/x", "heraus": "entwurf/../x", "heraus kodiert": "entwurf/%2e%2e/x",
                                                                               "Rückstrich": "entwurf\\..\\x", "Vollbreite Punkte": "entwurf/\uff0e\uff0e/x", "doppelter Strich": "entwurf//x"}.items()]
    verstoesse += [("HOECHSTWERT", n, "daily_budget_eur", k, v) for n in budgets for k, v in {"darüber": rules.BUDGET_MAX_EUR + 1, "als Text": str(rules.BUDGET_MAX_EUR), "mit .0": 100.0, "null Euro": 0, "minus": -5, "true": True, "1e3": 1e3}.items()]
    with zeilen(*((v, e) for v, e in (("EMPFAENGER", "Anlegen und Ändern "), ("ORDNER", "Anlegen und Ändern  "), ("HOECHSTWERT", "Anlegen und Ändern")))) as t:
        von = {z.v: z for z in t.values()}
        for v, werkzeug, feld, name, wert in verstoesse:
            w = Welt()
            von[v].zelle(f"{werkzeug} anlegen", name, abgewiesen(r := w.vorschlagen(werkzeug, {**grundfall(werkzeug), feld: wert})), r[0])
            von[v].zelle(f"{werkzeug} ändern", name, abgewiesen(r := w.entscheiden(w.karte(werkzeug, grundfall(werkzeug)), "edit", edited_args={feld: wert})), r[0])

    erlaubt = {0xAD, 0x61C, 0x200C, 0x200D, 0x200E, 0x200F}  # im Fließtext: weicher Trennstrich, Emoji-Verbinder, Richtungsmarken (docs/TECHNIK.md)
    with zeilen(("SICHTBAR", "Anlegen"), ("SICHTBAR", "Ändern"), ("SICHTBAR", "Notieren")) as t:
        for werkzeug, schema in WERKZEUGE.items():
            w = Welt()
            karte = w.karte(werkzeug, grundfall(werkzeug))
            for feld in (f for f, (typ, _) in schema.items() if typ is str):
                for a, b in UNSICHTBAR:
                    for c in {a, b} - (erlaubt if ist_fliesstext(feld) else set()):
                        wert = beispiel(werkzeug, feld, True)
                        wert = wert[:-2] + chr(c) + wert[-2:]
                        r = w.vorschlagen(werkzeug, {**grundfall(werkzeug), feld: wert})
                        if r[0] == 429:
                            w = Welt()
                            karte = w.karte(werkzeug, grundfall(werkzeug))
                            r = w.vorschlagen(werkzeug, {**grundfall(werkzeug), feld: wert})
                        t["Anlegen"].zelle(f"{werkzeug} {feld}", f"U+{c:04X}", abgewiesen(r), r[0])
                        r = w.entscheiden(karte, "edit", edited_args={feld: wert})
                        t["Ändern"].zelle(f"{werkzeug} {feld}", f"U+{c:04X}", abgewiesen(r), r[0])
                        if r[0] == 200:
                            w = Welt()
                            karte = w.karte(werkzeug, grundfall(werkzeug))
        for a, b in UNSICHTBAR:
            for c in {a, b} - erlaubt:
                w = Welt()
                pid = w.karte("cms.publish_page", {"slug": "sommer", "inhalt": "Text"})
                t["Notieren"].zelle("notiz", f"U+{c:04X}", abgewiesen(r := w.entscheiden(pid, "approve", notiz=GRUND + chr(c))), r[0])
                r = w.vorschlagen("cms.publish_page", {"slug": "winter", "inhalt": "Text"}, begruendung="Die Klicks" + chr(c) + " steigen.")
                t["Notieren"].zelle("begruendung", f"U+{c:04X}", abgewiesen(r), r[0])

    # Die Regel wird strenger, nachdem die Karte da ist. Beim Mandanten gilt das schon überall, die übrigen Regeln sollen nicht schwächer sein.
    strenger = [  # (Versprechen, Werkzeug, Tabelle, Eintrag, neuer Wert)
        ("EMPFAENGER", "reporting.send_client_report", rules.REPORT_EMPFAENGER, MANDANT, (BEISPIEL["empfaenger"][1],)),
        ("HOECHSTWERT", "google_ads.set_budget", rules.INT_HOECHSTWERTE, "daily_budget_eur", 100),
        ("SICHTBAR", "cms.publish_page", rules.FELD_MAX_LAENGE, "inhalt", 5),
        ("GRUND", "cms.publish_page", rules.WERKZEUG_RISIKO_TABELLE, "cms.publish_page", {**rules.WERKZEUG_RISIKO_TABELLE["cms.publish_page"], "unumkehrbar": True}),
        ("GENAU", "cms.publish_page", rules.WERKZEUG_RISIKO_TABELLE, "cms.publish_page", {**rules.WERKZEUG_RISIKO_TABELLE["cms.publish_page"], "unumkehrbar": True}),
    ]
    for v, werkzeug, tabelle, schluessel, neu in strenger:
        with zeilen((v, "Freigeben und Ausführen nach strengerer Regel")) as t:
            z = t["Freigeben und Ausführen nach strengerer Regel"]
            args = grundfall(werkzeug, nur_pflicht=v == "GENAU")
            notiz = "" if v == "GRUND" else GRUND
            w = Welt()
            offen, fertig = w.karte(werkzeug, args), w.karte(werkzeug, args, vorschlag_id="zweite")
            d = w.entscheiden(fertig, "approve", notiz=notiz)[1]
            with geaendert(tabelle, schluessel, neu):
                if v in ("GRUND", "GENAU"):  # die Karte zeigt die Stufe, die heute gilt
                    da = next(k["stufe"] for k in liste_offene_proposals(w.g, jetzt_ts=w.ts) if k["proposal_id"] == offen)
                    z.zelle(werkzeug, "Stufe auf der Karte", da == 3, da)
                z.zelle(werkzeug, "Karte von vorher freigeben", abgewiesen(r := w.entscheiden(offen, "approve", notiz=notiz)), r[0])
                r = w.ausfuehren(werkzeug, d)
                z.zelle(werkzeug, "Ticket von vorher ausführen", not w.gesendet and abgewiesen(r), f"{r[0]}, hinaus: {w.gesendet}")

    with zeilen(("STUFE", "Anlegen"), ("GRUND", "Freigeben und Ändern auf Stufe 3"), ("GENAU", "Freigeben auf Stufe 3")) as t:
        for werkzeug, risiko in rules.WERKZEUG_RISIKO_TABELLE.items():
            w = Welt()
            normal = w.vorschlagen(werkzeug, grundfall(werkzeug))[1]["risiko"]["stufe"]
            for name, f in {"alles false": {k: False for k in risiko}, "leer": {}, "null": None, "0 statt false": {k: 0 for k in risiko}, "Text": {k: "false" for k in risiko}, "groß": {k.upper(): False for k in risiko}}.items():
                r = w.vorschlagen(werkzeug, grundfall(werkzeug), risiko_faktoren=f)
                t["Anlegen"].zelle(werkzeug, f"herunter: {name}", abgewiesen(r) or r[1]["risiko"]["stufe"] >= normal, r[0])
            for feld in rules.RISIKOFELDER_AGENT:
                r = w.vorschlagen(werkzeug, grundfall(werkzeug), risiko_faktoren={feld: True})
                t["Anlegen"].zelle(werkzeug, f"hinauf: {feld}", r[1]["risiko"]["stufe"] >= max(normal, 3 if feld in ("kostet_geld", "unumkehrbar", "deindexierungs_risiko") else 2), r[1]["risiko"]["stufe"])
            hoch = {"risiko_faktoren": {"unumkehrbar": True}}
            text = "Die Klicks steigen seit Montag stark."
            k = w.karte(werkzeug, grundfall(werkzeug), begruendung=text, **hoch)
            feld = next(iter(WERKZEUGE[werkzeug]))
            for art in ("approve", "edit"):
                mehr = {"edited_args": {feld: beispiel(werkzeug, feld)}} if art == "edit" else {}
                for name, n in {"leer": "", "null": None, "fehlt": WEG, "Platzhalter": "None", "nur Zahlen": "123456", "wiederholt": "ababab", "unsichtbar": "\u200d" * 9, "Trennstriche": "\u00ad" * 9, "Text des Agenten": text,
                                "Text des Agenten groß": text.upper(), "Text des Agenten mit Trennstrichen": "\u00ad".join(text), "Text des Agenten kyrillisch": text.translate(KYRILLISCH)}.items():
                    body = {"decision": art, "notiz": n, "display_hash": w.g.anzeige_hash(k), **mehr}
                    r = w.g.entscheide_proposal(REVIEWER, k, {a: b for a, b in body.items() if b is not WEG}, jetzt_ts=w.ts)
                    t["Freigeben und Ändern auf Stufe 3"].zelle(f"{werkzeug} {art}", name, abgewiesen(r), r[0])
                    if r[0] == 200:
                        k = w.karte(werkzeug, grundfall(werkzeug), begruendung=text, idempotency_key=f"neu-{art}-{name}", **hoch)
            if "inhalt" in WERKZEUGE[werkzeug] and "oeffentlich_oder_kunde" in RISIKO.get(werkzeug, ()):  # nicht aus der Liste, die geprüft wird
                for name, inhalt in {"fehlt": WEG, "leer": "", "nur Zeichen": "--- ...", "nur Trennstriche": "\u00ad" * 5, "nur Verbinder": "\u200d"}.items():
                    w = Welt()
                    k = w.karte(werkzeug, {f: x for f, x in {**grundfall(werkzeug), "inhalt": inhalt}.items() if x is not WEG}, **hoch)
                    r = w.entscheiden(k, "approve") if k else (400, {})
                    t["Freigeben auf Stufe 3"].zelle(werkzeug, name, abgewiesen(r), r[0])


def sorte_b_mcp() -> None:
    """Über den MCP-Proxy gilt dasselbe wie direkt: gleiche Antwort auf gleiche Anfrage, und nichts davon ist schwächer."""
    with zeilen(("FORM", "Anlegen über den MCP-Proxy"), ("INHALT", "Anlegen über den MCP-Proxy")) as t:
        for werkzeug in WERKZEUGE:
            basis = grundfall(werkzeug)
            feld = next(iter(basis))
            w = Welt()
            dienst = Dienst(w.g)
            proxy = mcp_gate_proxy.GateClient(f"http://127.0.0.1:{dienst.server.server_address[1]}", AGENT)
            try:
                w.ts = time.time() - 3
                w.entscheiden(w.karte(werkzeug, basis), "reject")
                for name, mehr in {"gleich geschrieben": {}, "Mandant groß": {"mandant_id": MANDANT.upper()}, "Werkzeug groß": {"tool_name": werkzeug.upper()}, "Felder umgekehrt": {"args": dict(reversed(basis.items()))},
                                   "Schlüssel null": {"idempotency_key": None}, "Leerzeichen": {"args": {**basis, feld: f" {basis[feld]} "}}}.items():
                    code = mcp_gate_proxy.propose_action(proxy, {"mandant_id": MANDANT, "tool_name": werkzeug, "args": basis, **mehr})["structuredContent"]["http_status"]
                    t["Anlegen über den MCP-Proxy"].zelle(werkzeug, name, 400 <= code < 500, code)
            finally:
                dienst.zu()


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="varianten-", ignore_cleanup_errors=True) as t:
        tempfile.tempdir = t  # auch die Gates aus test_eingaenge.py liegen dort und sind am Ende weg
        return tabelle()


def tabelle() -> int:
    start = time.monotonic()
    print(f"Schritt 1: {len(VERSPRECHEN)} Versprechen")
    weg = [k for k, _, datei, stelle in VERSPRECHEN if stelle not in (HIER / datei).read_text(encoding="utf-8")]
    check("Jedes Versprechen steht noch da, wo es herkommt", not weg, str(weg))
    tafel = {n: {k for k, an in f.items() if an} for n, f in rules.WERKZEUG_RISIKO_TABELLE.items()}
    check("STUFE: jedes Werkzeug trägt die Risiken, die hier ein zweites Mal stehen", tafel == RISIKO, str({n: (tafel.get(n), RISIKO.get(n)) for n in tafel | RISIKO if tafel.get(n) != RISIKO.get(n)}))
    grundfaelle = {n: Welt().vorschlagen(n, grundfall(n)) for n in WERKZEUGE}
    check("Jedes Werkzeug hat einen Grundfall, der angenommen wird", all(r[0] == 202 for r in grundfaelle.values()), str({n: r for n, r in grundfaelle.items() if r[0] != 202}))
    for teil in (sorte_a_inhalt, sorte_a_kopf, sorte_a_ziel, sorte_a_unklar, sorte_a_offener_stand, sorte_a_ticket, sorte_a_seite, sorte_a_aussage, sorte_a_kontakt, sorte_a_wiederholung, sorte_b_routen, sorte_b_regeln, sorte_b_mcp):
        teil()
        if "--zeit" in sys.argv:
            print(f"          {teil.__name__}: {time.monotonic() - start:.1f} s bis hier")
    gedeckt = {n.split(":")[0] for n, _ in ergebnisse}
    technik = (HIER / "docs/TECHNIK.md").read_text(encoding="utf-8")
    nirgends = [grund for _, grund in GRENZEN if f"{grund.split('. ')[0]}." not in technik]
    check("Jede benannte Grenze steht auch in docs/TECHNIK.md", not nirgends, str(nirgends))
    leer = [k for k, *_ in VERSPRECHEN if k not in gedeckt and not (HIER / ANDERSWO.get(k, "gibt-es-nicht")).is_file()]
    check("Jedes Versprechen hat eine Zeile hier oder eine eigene Testreihe", not leer, str(leer))
    if "--alle" in sys.argv:
        print("\nOffene Zellen:\n" + "\n".join(f"  {z}" for z in offene))
    bestanden = sum(1 for _, ok in ergebnisse if ok)
    print(f"\nTabelle: {sum(zellen.values())} Zellen, {zellen['zu']} zu, {zellen['offen']} offen, {zellen['grenze']} benannte Grenze.")
    print(f"Ergebnis (Varianten): {bestanden}/{len(ergebnisse)} Prüfungen bestanden.")
    return 0 if bestanden == len(ergebnisse) == ERWARTETE_ANZAHL else 1


if __name__ == "__main__":
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    sys.exit(main())
