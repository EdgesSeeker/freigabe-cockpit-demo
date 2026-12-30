"""Das Protokoll des Gates: eine Datei, an die nur angehängt wird, und bei der jede Änderung auffällt.

Jede Zeile trägt den Hash der Zeile davor und eine Signatur mit eigenem Schlüssel (HMAC). So fällt eine geänderte oder
gelöschte Zeile auf. Ein Anker in einer zweiten Datei zählt mit, damit auch ein abgeschnittenes Ende auffällt.
Bricht das Schreiben mitten in einer Zeile ab, bleibt das Bruchstück stehen, und der nächste Eintrag nennt es als Lücke.
Wer in Schleife abgewiesen wird, füllt das Protokoll nicht: Der Rest wird gezählt und mit der nächsten Zeile genannt.
Was hineinkommt und wann, entscheidet gate_core.py.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from handoff import audit_json
from rules import zeige_unsichtbares

# Fund H (21.12.): eigener Schlüssel für die Audit-Kette, getrennt vom Ticket-Schlüssel
DEMO_AUDIT_SECRET = "demo-audit-kette-schluessel-21"
# Abgewiesene Aufrufe mit gültigem Token, die ein Agent in Schleife schicken kann: wie .unauthorized höchstens einmal pro Minute
_GEDROSSELT = frozenset({"execute.forbidden_role", "execute.reconcile.forbidden_role", "execute.resolve.forbidden_role", "http.internal_error"})
ABWEISUNGEN_PRO_MINUTE = 10
LUECKE = "protokoll.luecke"  # Eintrag direkt nach einer Zeile, die beim Schreiben abbrach
LOG_TEXT_MAX = 500  # längere Texte einer Abweisung kommen gekürzt ins Protokoll


def _berechne_audit_entry_hash(eintrag_ohne_hash: dict[str, Any], schluessel: str) -> str:
    """HMAC-SHA256 einer Audit-Zeile mit eigenem Audit-Schlüssel (Fund H, 21.12.).
    Ohne Schlüssel lässt sich nach einer Löschung keine gültige Kette neu rechnen."""
    return hmac.new(schluessel.encode("utf-8"), audit_json(eintrag_ohne_hash).encode("utf-8"), hashlib.sha256).hexdigest()


def _zeilen(pfad: Path) -> list[bytes]:
    """Alle nicht leeren Zeilen als Bytes. Getrennt nur am Umbruch, den schreibe setzt: Ein Bruchstück kann mitten in einem Zeichen enden."""
    return [z for z in pfad.read_bytes().split(b"\n") if z.strip()] if pfad.exists() else []


def _objekt(zeile: bytes) -> dict[str, Any] | None:
    """Der Eintrag einer Zeile. None: Bruchstück."""
    try:
        obj = json.loads(zeile.decode("utf-8"))
    except (ValueError, RecursionError):  # auch UnicodeDecodeError
        return None
    return obj if isinstance(obj, dict) else None


def _fingerabdruck(zeile: bytes) -> str:
    return hashlib.sha256(zeile).hexdigest()


def pruefe_audit_kette(audit_pfad: str | Path, schluessel: str = DEMO_AUDIT_SECRET, *, ohne_ende: bool = False) -> dict[str, Any]:
    """Prüft die HMAC-Kette von audit.jsonl auf nachträgliche Aenderungen oder Löschungen.

    Eine unlesbare Zeile ist nur dann keine Fälschung, wenn der Eintrag direkt danach sie mit Fingerabdruck als Lücke nennt.
    „eintraege“ zählt die lesbaren Zeilen, „luecken“ die unlesbaren."""
    erwarteter_prev = "GENESIS"
    eintraege = luecken = 0
    offen: list[str] = []  # Fingerabdrücke unlesbarer Zeilen seit dem letzten Eintrag
    erste_offene = 0

    def nein(fehler: str) -> dict[str, Any]:
        return {"gueltig": False, "eintraege": eintraege, "luecken": luecken, "fehler": fehler}

    for idx, zeile in enumerate(_zeilen(Path(audit_pfad)), start=1):
        obj = _objekt(zeile)
        if obj is None:
            erste_offene = erste_offene if offen else idx
            offen.append(_fingerabdruck(zeile))
            continue
        genannt = obj.get("bruchstuecke") if obj.get("event") == LUECKE else []
        if genannt != offen:
            return nein(f"Zeile {erste_offene}: unlesbar, und der nächste Eintrag nennt sie nicht als Lücke." if offen
                        else f"Zeile {idx}: nennt eine Lücke, die nicht da ist.")
        # Verglichen wird die Zeile selbst, nicht nur ihr Inhalt (fremder Blick 30.12.): Bei einem doppelten Feld gilt sonst das letzte, und davor
        # könnte „Die Chefin hat zugestimmt“ stehen. Unter Windows endet eine Zeile mit CR LF.
        if zeile.removesuffix(b"\r") != json.dumps(obj, ensure_ascii=False).encode("utf-8", "surrogatepass"):
            return nein(f"Zeile {idx}: steht nicht so da, wie das Gate sie geschrieben hat (Eintrag manipuliert).")
        if obj.get("prev_hash") != erwarteter_prev:
            return nein(f"Zeile {idx}: prev_hash stimmt nicht (Kette unterbrochen oder Zeile gelöscht).")
        gespeicherter_hash = obj.get("entry_hash")
        ohne_hash = {k: v for k, v in obj.items() if k != "entry_hash"}
        berechnet = _berechne_audit_entry_hash(ohne_hash, schluessel)
        if not isinstance(gespeicherter_hash, str) or not hmac.compare_digest(gespeicherter_hash.encode("utf-8"), berechnet.encode("utf-8")):
            return nein(f"Zeile {idx}: entry_hash stimmt nicht (Eintrag manipuliert).")
        erwarteter_prev = gespeicherter_hash
        luecken += len(offen)
        offen = []
        eintraege += 1
    if offen and not ohne_ende:
        return nein(f"Zeile {erste_offene}: unlesbar, das Schreiben brach mitten in der Zeile ab. Der nächste Eintrag hält die Lücke fest.")
    return {"gueltig": True, "eintraege": eintraege, "luecken": luecken, "fehler": None, "letzter_hash": erwarteter_prev}


class Protokoll:
    def __init__(self, pfad: Path, schluessel: str) -> None:
        self.pfad = pfad
        self.pfad.parent.mkdir(parents=True, exist_ok=True)
        self._schluessel = schluessel
        self._anker_pfad = pfad.with_name(pfad.name + ".anker.json")
        self._schloss = threading.Lock()
        self._stand: tuple[str, int] | None = None
        self._anker_fortschreiben = True
        # Zähler für gebündelte Fehlversuche: global je Ereignisname, nur im Speicher, nach Neustart leer (Senior-Review n5)
        self._fehlversuche: dict[str, tuple[int | None, int]] = {}
        # Fund E (21.12.): Abweisungen (4xx) je Ereignis und Akteur höchstens ABWEISUNGEN_PRO_MINUTE Zeilen, Rest gezählt
        self._abweisungen: dict[tuple[str, str], tuple[int, int, int]] = {}
        self._ketten_merker: tuple[tuple[Any, ...], dict[str, Any]] | None = None
        self.kettenpruefungen_voll = 0
        self._datei_kennung: tuple[Any, ...] | None = None

    def schreibe(
        self,
        *,
        event: str,
        status_code: int,
        akteur_rolle: str,
        akteur_id: str,
        details: dict[str, Any],
        jetzt_ts: float | None = None,
    ) -> None:
        """Hängt einen hash-verketteten Audit-Eintrag als JSONL-Zeile an."""
        with self._schloss:
            # Senior-Review W8: Fehlversuche ohne gültiges Token je Ereignis höchstens einmal pro Minute schreiben, Rest zählen
            # Ein Zustandswechsel aus der Outbox wird nie gedrosselt, sonst fehlt er im Protokoll
            if "outbox_id" in details:
                pass
            elif event.endswith(".unauthorized") or event in _GEDROSSELT:
                jetzt = int(time.time() if jetzt_ts is None else jetzt_ts)
                letzter, unterdrueckt = self._fehlversuche.get(event, (None, 0))
                if letzter is not None and 0 <= jetzt - letzter < 60:  # springt die Uhr zurück, zählt eine neue Minute
                    self._fehlversuche[event] = (letzter, unterdrueckt + 1)
                    return
                if unterdrueckt:
                    details = {**details, "zusammengefasst_vorher": unterdrueckt}
                self._fehlversuche[event] = (jetzt, 0)
            elif 400 <= status_code < 500:
                jetzt = int(time.time() if jetzt_ts is None else jetzt_ts)
                schluessel = (event, akteur_id)
                start, anzahl, unterdrueckt = self._abweisungen.get(schluessel, (jetzt, 0, 0))
                if not 0 <= jetzt - start < 60:
                    if unterdrueckt:
                        details = {**details, "zusammengefasst_vorher": unterdrueckt}
                    start, anzahl, unterdrueckt = jetzt, 0, 0
                if anzahl >= ABWEISUNGEN_PRO_MINUTE:
                    self._abweisungen[schluessel] = (start, anzahl, unterdrueckt + 1)
                    return
                self._abweisungen[schluessel] = (start, anzahl + 1, unterdrueckt)
            if status_code >= 400:
                details = {k: self._log_wert(v) for k, v in details.items()}
            # Letzter Hash und Anzahl im Speicher (Senior-Review k10): nur beim ersten Eintrag einmal lesen
            # Senior-Review n2: hat jemand anderes Log oder Anker verändert, Stand neu einlesen
            if self._stand is not None and self._ketten_kennung() != self._datei_kennung:
                self._stand = None
            if self._stand is None:
                self._lies_stand()
            self._haenge_an({
                "ts": int(time.time() if jetzt_ts is None else jetzt_ts),
                "event": event,
                "status_code": status_code,
                "akteur_rolle": akteur_rolle,
                "akteur_id": akteur_id,
                **details,
            })

    def _haenge_an(self, kern: dict[str, Any]) -> None:
        """Eine Zeile mit Kette und Signatur anhängen, danach den Anker nachziehen. Der Aufrufer hält _schloss."""
        assert self._stand is not None
        prev_hash, anzahl_vorher = self._stand
        eintrag = {**kern, "prev_hash": prev_hash}
        eintrag["entry_hash"] = _berechne_audit_entry_hash(eintrag, self._schluessel)
        self._stand = None  # bricht das Schreiben ab, liest der nächste Eintrag das Dateiende neu und findet das Bruchstück
        with self.pfad.open("a", encoding="utf-8") as f:
            f.write(json.dumps(eintrag, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self._stand = (eintrag["entry_hash"], anzahl_vorher + 1)
        if self._anker_fortschreiben:
            self._schreibe_anker(eintrag["entry_hash"], anzahl_vorher + 1)
        self._datei_kennung = self._ketten_kennung()

    def _lies_stand(self) -> None:
        """Letzten Hash und Anzahl aus der Datei holen. Endet sie mit einem Bruchstück, kommt es als Lücke ins Protokoll (Technik-Prüfer, 26.12.)."""
        zeilen = _zeilen(self.pfad)
        ganze = len(zeilen)
        while ganze and _objekt(zeilen[ganze - 1]) is None:
            ganze -= 1
        # Passt das Log nicht zum Anker, bleibt der Anker stehen. Sonst machte die nächste Zeile ein gekürztes Log wieder gültig.
        # Ein Bruchstück am Ende zählt dafür nicht: Was davor steht, muss zum Anker passen.
        self._anker_fortschreiben = bool(self._pruefe_voll(ohne_ende=True)["gueltig"])
        if self._anker_fortschreiben and not self._anker_pfad.exists():
            self._schreibe_anker("GENESIS", 0)
        prev_hash = str((_objekt(zeilen[ganze - 1]) or {}).get("entry_hash", "GENESIS")) if ganze else "GENESIS"
        self._stand = (prev_hash, sum(_objekt(z) is not None for z in zeilen))
        if zeilen and not self.pfad.read_bytes().endswith(b"\n"):
            with self.pfad.open("ab") as f:  # der neue Eintrag beginnt auf einer eigenen Zeile
                f.write(b"\n")
        if zeilen[ganze:]:
            self._haenge_an({"ts": int(time.time()), "event": LUECKE, "status_code": 500, "akteur_rolle": "system", "akteur_id": "gate",
                             "bruchstuecke": [_fingerabdruck(z) for z in zeilen[ganze:]], "zeile": ganze + 1,
                             "grund": "Das Schreiben brach mitten in einer Zeile ab. Was dort stehen sollte, ist nicht mehr lesbar."})

    @staticmethod
    def _log_wert(wert: Any) -> Any:
        """Ein Wert aus einer abgewiesenen Anfrage: gekürzt, und Unsichtbares steht als Code da (24.12.)."""
        text = (wert if isinstance(wert, str) else json.dumps(wert, ensure_ascii=False, default=str))[:LOG_TEXT_MAX + 1]
        sichtbar = zeige_unsichtbares(text)
        if len(sichtbar) > LOG_TEXT_MAX:
            return sichtbar[:LOG_TEXT_MAX] + "…"
        return wert if sichtbar == text else sichtbar

    def _schreibe_anker(self, letzter_hash: str, anzahl: int) -> None:
        """Anker getrennt vom Log, mit dem Audit-Schlüssel signiert: so fällt auch ein abgeschnittenes Ende auf.
        Eigene Datei statt SQLite, weil schreibe oft innerhalb einer offenen Schreib-Transaktion läuft."""
        anker_tmp = self._anker_pfad.with_suffix(".tmp")
        kern = {"letzter_hash": letzter_hash, "anzahl": anzahl}
        anker_tmp.write_text(json.dumps({**kern, "signatur": _berechne_audit_entry_hash(kern, self._schluessel)}), encoding="utf-8")
        anker_tmp.replace(self._anker_pfad)

    def pruefe(self) -> dict[str, Any]:
        """Prüft die Hash-Kette des eigenen Protokolls und vergleicht ihr Ende mit dem Anker.

        Die Kette allein erkennt geänderte und gelöschte Zeilen, aber kein abgeschnittenes Ende.
        Der Anker (eigene Datei neben dem Log) zählt mit und ist mit dem Audit-Schlüssel signiert. Grenze: wer beide Dateien
        löscht, ein älteres Paar zurückspielt oder den Schlüssel hat; dagegen hilft nur ein Anker außerhalb des Servers.
        Fund E (21.12.): ändern sich Log und Anker nicht (Größe, Änderungszeit, Inode), gilt das gemerkte Ergebnis.
        """
        with self._schloss:
            kennung = self._ketten_kennung()
            if kennung is not None and self._ketten_merker is not None and self._ketten_merker[0] == kennung:
                return dict(self._ketten_merker[1])
            ergebnis = self._pruefe_voll()
            self.kettenpruefungen_voll += 1
            if kennung is not None:
                self._ketten_merker = (kennung, dict(ergebnis))
            return ergebnis

    def _ketten_kennung(self) -> tuple[Any, ...] | None:
        try:
            a, b = self.pfad.stat(), self._anker_pfad.stat()
        except FileNotFoundError:
            return None
        return (a.st_size, a.st_mtime_ns, a.st_ino, b.st_size, b.st_mtime_ns, b.st_ino)

    def _pruefe_voll(self, *, ohne_ende: bool = False) -> dict[str, Any]:
        """Volle Prüfung von Kette und Anker. Der Aufrufer hält _schloss. ohne_ende: Bruchstücke am Dateiende zählen nicht mit."""
        ergebnis = pruefe_audit_kette(self.pfad, self._schluessel, ohne_ende=ohne_ende)
        if not ergebnis["gueltig"]:
            return ergebnis
        if not self._anker_pfad.exists():
            if not ergebnis["eintraege"]:
                return ergebnis
            return {"gueltig": False, "eintraege": ergebnis["eintraege"], "fehler": "Anker-Datei fehlt, das Log hat aber Einträge."}
        # Kaputter Anker darf die Prüfung nicht abstürzen lassen (Senior-Review W7)
        try:
            anker = json.loads(self._anker_pfad.read_text(encoding="utf-8"))
            anker_anzahl, anker_hash = int(anker["anzahl"]), str(anker["letzter_hash"])
            soll = _berechne_audit_entry_hash({"letzter_hash": anker_hash, "anzahl": anker_anzahl}, self._schluessel)
            anker_echt = hmac.compare_digest(str(anker.get("signatur", "")), soll)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {"gueltig": False, "eintraege": ergebnis.get("eintraege", 0), "fehler": "Anker-Datei ist unlesbar oder beschädigt."}
        if not anker_echt:
            return {"gueltig": False, "eintraege": ergebnis.get("eintraege", 0),
                    "fehler": "Anker-Signatur passt nicht zum Audit-Schlüssel. Anker wurde ohne Schlüssel geändert."}
        zeilen = [obj for obj in map(_objekt, _zeilen(self.pfad)) if obj is not None]
        hashes = ["GENESIS", *(obj.get("entry_hash") for obj in zeilen)]
        if len(zeilen) == anker_anzahl and hashes[-1] == anker_hash:
            return ergebnis
        if len(zeilen) == anker_anzahl + 1 and hashes[-2] == anker_hash:
            # Absturz zwischen Log-Zeile und Anker: Kette ist ganz, nur der Anker hinkt um einen Eintrag nach
            return {**ergebnis, "hinweis": "Anker hinkt um einen Eintrag nach (Schreiben unterbrochen). Kette selbst ist vollständig."}
        return {
            "gueltig": False,
            "eintraege": len(zeilen),
            "fehler": f"Ende der Kette fehlt: Anker erwartet {anker_anzahl} Einträge, Log hat {len(zeilen)}.",
        }

    def lese(self) -> list[dict[str, Any]]:
        """Liest alle bisherigen Audit-Zeilen aus audit.jsonl."""
        with self._schloss:
            return [_objekt(z) or {"ts": None, "event": "protokoll.unlesbar", "status_code": 500, "akteur_rolle": "system", "akteur_id": "gate",
                                   "grund": f"Zeile {nr} ist nicht lesbar.", "roh": self._log_wert(z.decode("utf-8", errors="replace"))}
                    for nr, z in enumerate(_zeilen(self.pfad), start=1)]

    def letzte_outbox_id(self) -> int | None:
        """outbox_id des letzten Log-Eintrags. Nur der letzte kann nach einem Absturz doppelt sein (schreiben vor löschen)."""
        if not self.pfad.exists():
            return None
        with self.pfad.open("rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 65536))
            zeilen = f.read().split(b"\n")
        for zeile in reversed(zeilen):
            obj = _objekt(zeile)
            if obj is not None and obj.get("event") != LUECKE:  # ein Bruchstück und seine Lücke zählen nicht als Eintrag
                wert = obj.get("outbox_id")
                return int(wert) if isinstance(wert, int) else None
        return None
