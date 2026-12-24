"""Fragt ein Modell nach den Fällen und speichert die rohen Antworten. Braucht Netz und die Kommandozeile claude.

Aufruf: python pruefsatz/aufzeichnen.py --modell haiku --satz entwicklung --laeufe 3
Gefragt wird nur nach Läufen, die in der Datei noch fehlen. Nichts wird überschrieben. Insgesamt gibt es höchstens MAX_GESAMT Aufrufe, gezählt über alle Dateien.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from messen import MODELLE, ORDNER, eingabe_summe, fp, lade_faelle

ZIEL = ORDNER / "aufzeichnung"
MAX_GESAMT = 400
VON_HAND = 8  # Probeaufrufe und ein Durchstich am 24.12.2026, die in keiner Datei stehen
GLEICHZEITIG = 3


def zaehle_aufrufe() -> int:
    return VON_HAND + len(list(ZIEL.glob("nullpunkt-*.json"))) + sum(
        len(json.loads(z)["versuche"]) for p in ZIEL.glob("*.jsonl") for z in p.read_text(encoding="utf-8").splitlines())


def token(a: fp.Antwort) -> dict[str, Any]:
    return {"modell_id": a.modell, "eingabe_token": a.eingabe_token, "ausgabe_token": a.ausgabe_token}


def nimm_auf(modell: str, fall: dict[str, Any], lauf: int) -> dict[str, Any]:
    versuche: list[dict[str, Any]] = []

    def aufruf(system: str, eingabe: str, sekunden: float) -> fp.Antwort:
        start = time.monotonic()
        v: dict[str, Any] = {"antwort": None, "fehler": None, "modell_id": None, "eingabe_token": None, "ausgabe_token": None}
        versuche.append(v)
        try:
            a = fp.claude_cli(modell)(system, eingabe, sekunden)
            v.update(antwort=a.text, **token(a))
            return a
        except TimeoutError:
            v["fehler"] = "zeit"
            raise
        except fp.ModellFehler:
            v["fehler"] = "aufruf"
            raise
        finally:
            v["dauer_ms"] = round((time.monotonic() - start) * 1000)

    fp.FliesstextPruefer(aufruf).lies(fall["text"])  # derselbe Weg wie im Gate, mit Zeitlimit und Wiederholung
    return {"fall": fall["id"], "lauf": lauf, "prompt_version": fp.PROMPT_VERSION, "prompt_sha256": fp.PROMPTS[fp.PROMPT_VERSION],
            "eingabe_sha256": eingabe_summe(fall["text"]), "versuche": versuche}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--modell", choices=MODELLE, required=True)
    p.add_argument("--satz", choices=("entwicklung", "rueckhalte", "schmutzig"), required=True)
    p.add_argument("--laeufe", type=int, default=1)
    a = p.parse_args()
    ZIEL.mkdir(exist_ok=True)
    datei = ZIEL / f"{a.modell}-{fp.PROMPT_VERSION}-{a.satz}.jsonl"
    schon_da = {(l["fall"], l["lauf"]) for l in map(json.loads, datei.read_text(encoding="utf-8").splitlines())} if datei.exists() else set()
    auftraege = [(f, n) for n in range(1, a.laeufe + 1) for f in lade_faelle() if f["satz"] == a.satz and (f["id"], n) not in schon_da]
    if not auftraege:
        print(f"{datei.name} ist vollständig.")
        return 0
    bisher = zaehle_aufrufe()
    if bisher + len(auftraege) * fp.MAX_VERSUCHE + 1 > MAX_GESAMT:
        print(f"Zu viele Aufrufe: {bisher} bisher, im schlimmsten Fall {len(auftraege) * fp.MAX_VERSUCHE} dazu, erlaubt sind {MAX_GESAMT}.")
        return 1
    null_pfad = ZIEL / f"nullpunkt-{a.modell}.json"
    if not null_pfad.exists():  # was der Aufruf an fremdem Text mitträgt, gemessen mit einem fast leeren Prompt
        zahlen = token(fp.claude_cli(a.modell)("x", "x", 60))
        if None in zahlen.values():
            raise SystemExit("Der leere Aufruf kam ohne Modell oder Token zurück. Nichts gespeichert.")
        null = {**zahlen,
                "programm": subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()}
        null_pfad.write_text(json.dumps(null, ensure_ascii=False) + "\n", encoding="utf-8")
    schloss = threading.Lock()
    with datei.open("a", encoding="utf-8") as aus, ThreadPoolExecutor(GLEICHZEITIG) as pool:
        def eins(auftrag: tuple[dict[str, Any], int]) -> None:
            zeile = json.dumps(nimm_auf(a.modell, *auftrag), ensure_ascii=False)
            with schloss:
                aus.write(zeile + "\n")
                aus.flush()
        list(pool.map(eins, auftraege))
    print(f"{datei.name}: {len(auftraege)} Läufe. Aufrufe insgesamt: {zaehle_aufrufe()} von {MAX_GESAMT}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
