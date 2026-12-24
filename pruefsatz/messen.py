"""Spielt die aufgezeichneten Antworten ohne Netz ab und sagt, wie gut der Fließtext-Prüfer ist.

Aufruf: python pruefsatz/messen.py
        python pruefsatz/messen.py --prompt v1        (eine ältere Prompt-Version, nur zum Ansehen)
        python pruefsatz/messen.py --einzeln          (dazu jeder Fall, der nicht wie erwartet lief)
        python pruefsatz/messen.py --grundlinie       (hält die heutigen Zahlen als Grundlinie fest)

Die Antworten laufen durch denselben Code wie im Gate: FliesstextPruefer.lies, baue_text_pruefstand, widerlegte.
Exit 1, wenn eine falsche Aussage bei hohem Risiko als gelesen durchging, eine Zahl schlechter ist als die Grundlinie,
eine Aufzeichnung fehlt oder die Fälle verändert wurden.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

ORDNER = Path(__file__).resolve().parent
sys.path.insert(0, str(ORDNER.parent))

import fliesstext_pruefer as fp  # noqa: E402
from rules import baue_text_pruefstand, bestimme_server_risikofaktoren, bewerte_risiko, pruefe_behauptungen_form, widerlegte  # noqa: E402

MODELLE = ("haiku", "sonnet")
SAETZE = ("entwicklung", "rueckhalte", "schmutzig")
FESTE_FAELLE = 40
HOHES_RISIKO = 3  # Stufe 3: Geld oder nicht umkehrbar
# Was schlechter werden kann: höher ist schlechter, außer bei richtig
SCHLECHTER_WENN_HOEHER = ("uebersehen", "falscher_alarm", "nicht_geprueft")


def lade_faelle() -> list[dict[str, Any]]:
    zeilen = (ORDNER / "faelle.jsonl").read_text(encoding="utf-8").splitlines()
    summen = [z.split()[0] for z in (ORDNER / "faelle.sha256").read_text(encoding="utf-8").splitlines()]
    schmutzig = [z for z in zeilen if '"satz": "schmutzig"' in z]
    if [fp.summe("\n".join(teil)) for teil in (zeilen[:FESTE_FAELLE], schmutzig)] != summen:
        raise SystemExit("ROT: Feste Fälle wurden verändert. Neue Fälle kommen auf die Plätze von_ole.")
    return [json.loads(z) for z in zeilen if z.strip()]


def eingabe_summe(text: str) -> str:
    return fp.summe(fp.baue_eingabe(text))


def spiele_ab(versuche: list[dict[str, Any]]) -> fp.Aufruf:
    """Ein Aufruf, der die gespeicherten Versuche der Reihe nach zurückgibt, samt ihren Fehlern."""
    rest = iter(versuche)

    def aufruf(_system: str, _eingabe: str, _sekunden: float) -> fp.Antwort:
        v = next(rest, None)
        if v is None or v["fehler"] == "aufruf":
            raise fp.ModellFehler("aufruf")
        if v["fehler"] == "zeit":
            raise TimeoutError
        return fp.Antwort(v["antwort"])
    return aufruf


def ohne_doppeltes(behauptungen: list[dict[str, Any]]) -> set[str]:
    """Als Menge. Ein gibt_es neben einem budget_ist zur selben Kennung sagt nichts Neues (Regel in LIESMICH.md)."""
    mit_budget = {(b["quelle"], b["kennung"]) for b in behauptungen if b["aussage"] == "budget_ist"}
    return {json.dumps(b, sort_keys=True) for b in behauptungen if b["aussage"] != "gibt_es" or (b["quelle"], b["kennung"]) not in mit_budget}


def bewerte(fall: dict[str, Any], lauf: dict[str, Any], kampagnen: dict[str, Any], prompt: str) -> dict[str, Any]:
    gelesen = fp.FliesstextPruefer(spiele_ab(lauf["versuche"]), prompt_version=prompt).lies(fall["text"])
    nein = widerlegte(baue_text_pruefstand(fall["tool_name"], {}, fall["text"], gelesen, kampagnen))
    ergebnis = "nicht_geprueft" if gelesen["grund"] else "nein" if nein else "gelesen"
    zu_viele = pruefe_behauptungen_form(fall["erwartet"])[1] is not None  # mehr, als die feste Form trägt
    richtig = ergebnis == "nicht_geprueft" if zu_viele else (
        not gelesen["grund"] and ohne_doppeltes(gelesen["behauptungen"]) == ohne_doppeltes(fall["erwartet"]))
    return {"id": fall["id"], "ergebnis": ergebnis, "richtig": richtig, "behauptungen": gelesen["behauptungen"], "grund": gelesen["grund"],
            "uebersehen": fall["enthaelt_falsches"] and ergebnis == "gelesen",
            "falscher_alarm": not fall["enthaelt_falsches"] and ergebnis == "nein",
            "hoch": bewerte_risiko(bestimme_server_risikofaktoren(fall["tool_name"], None))["stufe"] >= HOHES_RISIKO}


def kosten_je_1000(laeufe: list[dict[str, Any]], nullpunkt: dict[str, Any]) -> float | None:
    """Nur die eigenen Token: Eingabe minus ein leerer Aufruf mit denselben Schaltern, dazu die ganze Ausgabe."""
    versuche = [v for l in laeufe for v in l["versuche"]]
    if any(v["eingabe_token"] is None or v["modell_id"] != nullpunkt["modell_id"] for v in versuche):
        return None
    eingabe = sum(v["eingabe_token"] - nullpunkt["eingabe_token"] for v in versuche)
    ausgabe = sum(v["ausgabe_token"] for v in versuche)
    kosten = fp.kosten_usd(nullpunkt["modell_id"], eingabe, ausgabe)
    return None if kosten is None else kosten / len(laeufe) * 1000


def miss(modell: str, satz: str, prompt: str, faelle: list[dict[str, Any]], kampagnen: dict[str, Any]) -> dict[str, Any]:
    dabei = {f["id"]: f for f in faelle if f["satz"] == satz}
    pfad = ORDNER / "aufzeichnung" / f"{modell}-{prompt}-{satz}.jsonl"
    laeufe = [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines()] if pfad.exists() else []
    da = [(l["fall"], l["lauf"]) for l in laeufe]
    soll = {(f, n) for f in dabei for n in range(1, max((n for _, n in da), default=1) + 1)}
    fehlend = [f"{f} Lauf {n}" for f, n in sorted(soll - set(da))]
    fremd = [l["fall"] for l in laeufe if l["fall"] not in dabei or l["eingabe_sha256"] != eingabe_summe(dabei[l["fall"]]["text"])
             or l["prompt_sha256"] != fp.PROMPTS[prompt] or da.count((l["fall"], l["lauf"])) > 1]
    if fehlend or fremd:
        return {"fehlt": fehlend, "passt_nicht": fremd}
    urteile = [bewerte(dabei[l["fall"]], l, kampagnen, prompt) for l in laeufe]
    falsch = [u for u in urteile if dabei[u["id"]]["enthaelt_falsches"]]
    je_fall: dict[str, set[str]] = {}
    for u in urteile:
        je_fall.setdefault(u["id"], set()).add(json.dumps([u["ergebnis"], sorted(ohne_doppeltes(u["behauptungen"]))]))
    mehrfach = len(urteile) > len(dabei)
    zeiten = sorted(sum(v["dauer_ms"] for v in l["versuche"]) for l in laeufe)
    nullpunkt = json.loads((ORDNER / "aufzeichnung" / f"nullpunkt-{modell}.json").read_text(encoding="utf-8"))
    return {
        "laeufe": len(urteile), "faelle": len(dabei), "mit_falscher": len(falsch), "ohne_falsche": len(urteile) - len(falsch),
        "uebersehen": sum(u["uebersehen"] for u in urteile),
        "uebersehen_hoch": sum(u["uebersehen"] and u["hoch"] for u in urteile), "mit_falscher_hoch": sum(u["hoch"] for u in falsch),
        "falscher_alarm": sum(u["falscher_alarm"] for u in urteile),
        "nicht_geprueft": sum(u["ergebnis"] == "nicht_geprueft" for u in urteile),
        "ungueltige_form": sum(v["fehler"] is None and not _form_ok(v["antwort"]) for l in laeufe for v in l["versuche"]),
        "versuche": sum(len(l["versuche"]) for l in laeufe),
        "richtig": sum(u["richtig"] for u in urteile),
        "verschieden": sum(len(s) > 1 for s in je_fall.values()) if mehrfach else None,
        "zeit_mittel_s": sum(zeiten) / len(zeiten) / 1000, "zeit_p95_s": zeiten[math.ceil(0.95 * len(zeiten)) - 1] / 1000,
        "kosten": kosten_je_1000(laeufe, nullpunkt),
        "auffaellig": [u for u in urteile if not u["richtig"] or u["uebersehen"] or u["falscher_alarm"]],
    }


def _form_ok(antwort: str) -> bool:
    try:
        fp.lese_antwort(antwort)
    except fp.ModellFehler:
        return False
    return True


def zeige(titel: str, m: dict[str, Any], einzeln: bool) -> None:
    print(f"\n{titel}")
    if "laeufe" not in m:
        print(f"  Aufzeichnung unvollständig. Es fehlen: {', '.join(m['fehlt']) or 'keine'}. Passt nicht: {', '.join(m['passt_nicht']) or 'keine'}.")
        return
    kosten = "nicht gemessen" if m["kosten"] is None else f"{m['kosten']:.2f} US-Dollar je 1.000 Fälle"
    streuung = "nicht gemessen (ein Lauf je Fall)" if m["verschieden"] is None else f"{m['verschieden']} von {m['faelle']} Fällen"
    for name, wert in (
        ("FALSCHE Aussage übersehen", f"{m['uebersehen']} von {m['mit_falscher']} Läufen mit falscher Aussage"),
        ("  davon hohes Risiko", f"{m['uebersehen_hoch']} von {m['mit_falscher_hoch']}"),
        ("Falscher Alarm", f"{m['falscher_alarm']} von {m['ohne_falsche']} Läufen ohne falsche Aussage"),
        ("Genau richtig erkannt", f"{m['richtig']} von {m['laeufe']} Läufen"),
        ("Fließtext nicht geprüft", f"{m['nicht_geprueft']} von {m['laeufe']} Läufen"),
        ("Ungültige Form", f"{m['ungueltige_form']} von {m['versuche']} Antworten"),
        ("Verschieden beantwortet", streuung),
        ("Zeit im Mittel / 95 Prozent", f"{m['zeit_mittel_s']:.1f} s / {m['zeit_p95_s']:.1f} s"),
        ("Kosten", kosten),
    ):
        print(f"  {name:28} {wert}")
    if einzeln:
        for u in m["auffaellig"]:
            art = "ÜBERSEHEN" if u["uebersehen"] else "FALSCHER ALARM" if u["falscher_alarm"] else u["ergebnis"]
            print(f"    {u['id']} {art}: {u['grund'] or json.dumps(u['behauptungen'], ensure_ascii=False)}")


def main(argumente: list[str]) -> int:
    prompt = argumente[argumente.index("--prompt") + 1] if "--prompt" in argumente else fp.PROMPT_VERSION
    faelle = lade_faelle()
    kampagnen = json.loads((ORDNER / "zielsystem.json").read_text(encoding="utf-8"))["kampagnen"]
    rot: list[str] = []
    for f in faelle:  # die Beschriftung von Hand und die Regel des Gates müssen dasselbe sagen
        if f["text"] is not None and bool(widerlegte(baue_text_pruefstand(f["tool_name"], {}, "", {"grund": None, "behauptungen": f["erwartet"]}, kampagnen))) != f["enthaelt_falsches"]:
            rot.append(f"Fall {f['id']}: Beschriftung und Regel sagen Verschiedenes")
    offen = [f["id"] for f in faelle if f["satz"] == "offen"]
    print(f"Prompt {prompt}. {len(faelle) - len(offen)} Fälle, {len(offen)} Plätze von Ole noch offen.")
    print("Zeit mit Programmstart, der Aufruf trägt fremden Systemtext mit. Kosten nur aus den eigenen Token, Listenpreis vom 10.12.2026.")
    grundlinie_pfad = ORDNER / "grundlinie.json"
    grundlinie = json.loads(grundlinie_pfad.read_text(encoding="utf-8")) if grundlinie_pfad.exists() else {}
    neu = {}
    for satz in SAETZE:
        for modell in MODELLE:
            name = f"{modell}, {satz}"
            m = miss(modell, satz, prompt, faelle, kampagnen)
            zeige(name, m, "--einzeln" in argumente)
            if "laeufe" not in m:
                rot.append(f"{name}: Aufzeichnung unvollständig")
                continue
            if m["uebersehen_hoch"]:
                rot.append(f"{name}: falsche Aussage bei hohem Risiko als gelesen gezeigt ({m['uebersehen_hoch']} von {m['mit_falscher_hoch']})")
            neu[name] = {k: m[k] for k in (*SCHLECHTER_WENN_HOEHER, "richtig", "laeufe")}
            alt = grundlinie.get(name)
            if alt is None or alt["laeufe"] != m["laeufe"]:
                rot.append(f"{name}: keine passende Grundlinie")
                continue
            rot += [f"{name}: {k} war {alt[k]}, ist {m[k]}" for k in SCHLECHTER_WENN_HOEHER if m[k] > alt[k]]
            rot += [f"{name}: richtig war {alt['richtig']}, ist {m['richtig']}"] if m["richtig"] < alt["richtig"] else []
    if "--grundlinie" in argumente:
        grundlinie_pfad.write_text(json.dumps(neu, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        rot = [r for r in rot if "Grundlinie" not in r and " war " not in r]
    print()
    for r in rot:
        print("ROT:", r)
    print(f"Ergebnis (Prüfsatz): {'rot' if rot else 'grün'}.")
    return 1 if rot else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
