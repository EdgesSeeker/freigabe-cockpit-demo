"""Zustandsbehafteter Gate-Kern mit SQLite, getrennten Rollen-Tokens und hash-verkettetem Audit-Log.

Reine Python-3.12-Standardbibliothek (sqlite3, json, hmac, hashlib, threading, time, uuid).
Wird vom HTTP-Server (gate_server.py) aufgerufen und erzwingt:
- Serverseitige Rollen-Trennung (AGENT_TOKEN vs. REVIEWER_TOKEN gegen Selbstfreigabe)
- Idempotenz bei /v1/proposals über idempotency_key
- Serverseitige Risikoklassen aus rules.py (inkl. Stufe-3-Pflichtnotiz & Inhalts-Hash-Sperre)
- Atomarer Einmal-Verbrauch in SQLite gegen Replay (UPDATE ... WHERE status='APPROVED')
- Hash-verkettetes audit.jsonl mit Integritätsprüfung (erlaubt, editiert, abgelehnt, abgewiesen)
"""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
import hmac
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Iterator

from handoff import audit_json, erzeuge_payload_hash, erzeuge_state_witness, pruefe_ticket, signiere_ticket
from rules import (
    pruefe_werkzeug_args,
    berechne_display_hash,
    erzeuge_sperr_hash,
    pruefe_feldtext,
    pruefe_ziel,
    bestimme_server_risikofaktoren,
    bewerte_risiko,
    darf_inhalt_vorgeschlagen_werden,
    darf_vorgeschlagen_werden,
    pruefe_ads_budget_cooldown,
    pruefe_begruendung,
    pruefe_freigabe_entscheidung,
    pruefe_genaue_aenderung,
    pruefe_mandanten_allowlist,
    pruefe_validate_only_ergebnis,
)

DEMO_AGENT_TOKEN = "demo-agent-readonly-token-01"
DEMO_REVIEWER_TOKEN = "demo-reviewer-approver-token-99"
# Lücke 3 (21.12.): eigene Rolle zum Ausführen. Wer freigibt, löst das Ticket nicht selbst ein.
DEMO_EXECUTOR_TOKEN = "demo-executor-worker-token-77"
# Fund H (21.12.): eigener Schlüssel für die Audit-Kette, getrennt vom Ticket-Schlüssel
DEMO_AUDIT_SECRET = "demo-audit-kette-schluessel-21"
DEMO_HMAC_SECRET = "demo-server-only-hmac-secret-key-2026"
DEFAULT_ERLAUBTE_MANDANTEN = ("alpenblick-hotel", "bergwerk-sport")
MIN_TTL_SEKUNDEN = 60
MAX_TTL_SEKUNDEN = 86_400
# OUTCOME_UNKNOWN (17.12.): so lange darf ein Vorgang ohne klares Ergebnis stehen. Danach geht er an einen Menschen.
# 15 Minuten, weil ein Lese-Abgleich bei Google Ads Sekunden braucht und ein Budget, dessen Stand niemand kennt, nicht stundenlang offen sein soll.
UNKNOWN_FRIST_SEK = 900
# Abgewiesene Aufrufe mit gültigem Token, die ein Agent in Schleife schicken kann: wie .unauthorized höchstens einmal pro Minute
_GEDROSSELT = frozenset({"execute.forbidden_role", "execute.reconcile_forbidden", "execute.reconcile_unauthorized",
                         "execute.resolve_forbidden", "execute.resolve_unauthorized", "http.internal_error"})
_PROPOSAL_ID = re.compile(r"[a-zA-Z0-9_-]{1,64}")
# Fund E (21.12.): vorschlag_id und idempotency_key nur druckbares ASCII, höchstens 200 Zeichen
_KENNUNG_ANFRAGE = re.compile(r"[\x20-\x7e]{1,200}")
ABWEISUNGEN_PRO_MINUTE = 10
LOG_TEXT_MAX = 500  # längere Texte einer Abweisung kommen gekürzt ins Protokoll


def _id_sperrschluessel(mandant_id: str, vorschlag_id: str) -> str:
    """Fund G (21.12.): eine gesperrte vorschlag_id gilt nur im eigenen Mandanten. Der Inhalts-Hash trägt den Mandanten schon."""
    return f"{mandant_id}\x1f{vorschlag_id}"
# Warteschlange (20.12.): mehr offene Vorschläge je Mandant nimmt das Gate nicht an, statt sie in der Liste zu verstecken.
MAX_OFFENE_VORSCHLAEGE = 50
# Lücke 1 (21.12.): ein Agent allein füllt die Warteschlange eines Mandanten nicht. Gezählt je Agent und Mandant.
# Über 23 (Peec-Wochenrunde) und über dem Rate-Limit, unter 50. So bleiben für andere Agenten mindestens 10 Plätze.
MAX_OFFENE_JE_AGENT = 40
# Rate-Limit je Agent: neue Vorschläge in einem gleitenden Fenster von 60 Sekunden
RATE_LIMIT_PRO_MINUTE = 30  # die Peec-Wochenrunde schickt 23 auf einmal, das muss durchgehen


class ZielAbgelehnt(Exception):
    """Das Zielsystem hat eindeutig abgelehnt, bevor es etwas geändert hat (zum Beispiel 400 oder 422)."""


class WarteschlangeVoll(Exception):
    """Vorschlag nicht angenommen: zu viele offene Vorschläge oder zu viele in der letzten Minute."""

    def __init__(self, code: str, event: str, grund: str) -> None:
        super().__init__(grund)
        self.code, self.event, self.grund = code, event, grund


class ZielUnklar(Exception):
    """Zeitüberschreitung, Verbindungsabbruch oder 5xx: ob die Änderung angekommen ist, ist offen."""


def _pruefe_ttl_sekunden(daten: dict[str, Any], feldname: str, default: int) -> tuple[int | None, str | None]:
    """Prüft eine TTL-Angabe strikt als Ganzzahl zwischen 60 und 86400 Sekunden (kein bool)."""
    if feldname not in daten:
        return default, None
    wert = daten[feldname]
    if isinstance(wert, bool) or not isinstance(wert, int):
        return (
            None,
            f"{feldname} muss eine Ganzzahl zwischen {MIN_TTL_SEKUNDEN} und {MAX_TTL_SEKUNDEN} Sekunden sein (kein Text oder Wahrheitswert).",
        )
    if wert < MIN_TTL_SEKUNDEN or wert > MAX_TTL_SEKUNDEN:
        return (
            None,
            f"{feldname} muss zwischen {MIN_TTL_SEKUNDEN} und {MAX_TTL_SEKUNDEN} Sekunden liegen.",
        )
    return wert, None


def _berechne_audit_entry_hash(eintrag_ohne_hash: dict[str, Any], schluessel: str) -> str:
    """HMAC-SHA256 einer Audit-Zeile mit eigenem Audit-Schlüssel (Fund H, 21.12.).
    Ohne Schlüssel lässt sich nach einer Löschung keine gültige Kette neu rechnen."""
    return hmac.new(schluessel.encode("utf-8"), audit_json(eintrag_ohne_hash).encode("utf-8"), hashlib.sha256).hexdigest()


def pruefe_audit_kette(audit_pfad: str | Path, schluessel: str = DEMO_AUDIT_SECRET) -> dict[str, Any]:
    """Prüft die HMAC-Kette von audit.jsonl auf nachträgliche Aenderungen oder Löschungen."""
    pfad = Path(audit_pfad)
    if not pfad.exists():
        return {"gueltig": True, "eintraege": 0, "fehler": None}

    zeilen = [z for z in pfad.read_text(encoding="utf-8").splitlines() if z.strip()]
    erwarteter_prev = "GENESIS"
    for idx, zeile in enumerate(zeilen, start=1):
        try:
            obj = json.loads(zeile)
        except json.JSONDecodeError as err:
            return {"gueltig": False, "eintraege": idx - 1, "fehler": f"Zeile {idx}: ungültiges JSON ({err})."}
        if not isinstance(obj, dict):
            return {"gueltig": False, "eintraege": idx - 1, "fehler": f"Zeile {idx}: kein JSON-Objekt."}
        if obj.get("prev_hash") != erwarteter_prev:
            return {
                "gueltig": False,
                "eintraege": idx - 1,
                "fehler": f"Zeile {idx}: prev_hash stimmt nicht (Kette unterbrochen oder Zeile gelöscht).",
            }
        gespeicherter_hash = obj.get("entry_hash")
        ohne_hash = {k: v for k, v in obj.items() if k != "entry_hash"}
        berechnet = _berechne_audit_entry_hash(ohne_hash, schluessel)
        if not isinstance(gespeicherter_hash, str) or not hmac.compare_digest(gespeicherter_hash, berechnet):
            return {
                "gueltig": False,
                "eintraege": idx - 1,
                "fehler": f"Zeile {idx}: entry_hash stimmt nicht (Eintrag manipuliert).",
            }
        erwarteter_prev = gespeicherter_hash

    return {"gueltig": True, "eintraege": len(zeilen), "fehler": None, "letzter_hash": erwarteter_prev}


class FreigabeGate:
    """Kapselt SQLite-Zustand, simulierte Zielsystem-Daten und hash-verkettetes Audit-Log."""

    def __init__(
        self,
        db_pfad: str | Path,
        audit_pfad: str | Path,
        *,
        agent_token: str = DEMO_AGENT_TOKEN,
        reviewer_token: str = DEMO_REVIEWER_TOKEN,
        executor_token: str = DEMO_EXECUTOR_TOKEN,
        hmac_secret: str = DEMO_HMAC_SECRET,
        audit_secret: str = DEMO_AUDIT_SECRET,
        erlaubte_mandanten: tuple[str, ...] = DEFAULT_ERLAUBTE_MANDANTEN,
        weitere_agent_tokens: dict[str, str] | None = None,
    ) -> None:
        self.db_pfad = Path(db_pfad)
        self.audit_pfad = Path(audit_pfad)
        self._anker_pfad = self.audit_pfad.with_name(self.audit_pfad.name + ".anker.json")
        self.agent_token = agent_token
        self.reviewer_token = reviewer_token
        self.executor_token = executor_token
        self.weitere_agent_tokens = dict(weitere_agent_tokens or {})  # Token -> Agent-Kennung (Lücke 1)
        self.hmac_secret = hmac_secret
        self.audit_secret = audit_secret
        self.erlaubte_mandanten = erlaubte_mandanten
        self._audit_lock = threading.Lock()
        self._audit_stand: tuple[str, int] | None = None
        self._anker_fortschreiben = True
        # Zähler für gebündelte Fehlversuche: global je Ereignisname, nur im Speicher, nach Neustart leer (Senior-Review n5)
        self._fehlversuche: dict[str, tuple[int | None, int]] = {}
        # Fund E (21.12.): Abweisungen (4xx) je Ereignis und Akteur höchstens ABWEISUNGEN_PRO_MINUTE Zeilen, Rest gezählt
        self._abweisungen: dict[tuple[str, str], tuple[int, int, int]] = {}
        self._ketten_merker: tuple[tuple[Any, ...], dict[str, Any]] | None = None
        self.kettenpruefungen_voll = 0
        self._audit_datei_kennung: tuple[Any, ...] | None = None
        self._outbox_lock = threading.Lock()
        # Der Schreibaufruf ans Zielsystem. Austauschbar für Tests (Zeitüberschreitung, Ablehnung, Absturz).
        self.ziel_schreiben = self._schreibe_simuliertes_ziel
        self._init_db()
        self._leere_outbox()  # Abgleich beim Start: was nach einem Absturz in der Outbox liegt, kommt jetzt ins Log
        self._raeume_nach_neustart()  # ein Aufruf, der beim Absturz lief, ist OUTCOME_UNKNOWN, dann Lese-Abgleich

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_pfad, timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        self.db_pfad.parent.mkdir(parents=True, exist_ok=True)
        self.audit_pfad.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS target_state (
                    resource_key TEXT PRIMARY KEY,
                    mandant_id TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    updated_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS proposals (
                    proposal_id TEXT PRIMARY KEY,
                    idempotency_key TEXT UNIQUE NOT NULL,
                    vorschlag_id TEXT NOT NULL,
                    mandant_id TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    args_json TEXT NOT NULL,
                    risiko_json TEXT NOT NULL,
                    stufe INTEGER NOT NULL,
                    validate_only_json TEXT NOT NULL,
                    state_witness_hash TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    proposal_expires_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS approvals (
                    proposal_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    entscheidung TEXT NOT NULL,
                    notiz TEXT NOT NULL,
                    final_args_json TEXT NOT NULL,
                    ticket_json TEXT,
                    decided_by TEXT NOT NULL,
                    decided_at INTEGER NOT NULL,
                    consumed_at INTEGER
                );

                CREATE TABLE IF NOT EXISTS blocked_ids (
                    vorschlag_id TEXT PRIMARY KEY,
                    grund TEXT NOT NULL,
                    blocked_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS blocked_hashes (
                    payload_hash TEXT PRIMARY KEY,
                    vorschlag_id TEXT NOT NULL,
                    grund TEXT NOT NULL,
                    blocked_at INTEGER NOT NULL
                );

                -- Fund F4 (17.12.): Outbox für Protokoll-Einträge von Zustandswechseln. Der Eintrag entsteht in derselben
                -- SQLite-Transaktion wie der Wechsel und wird erst danach ins Audit-Log übertragen. Ein Absturz dazwischen
                -- lässt ihn hier liegen, der nächste Start (oder der nächste Aufruf) trägt ihn nach.
                -- OUTCOME_UNKNOWN (17.12.): je Ticket höchstens ein Schreibaufruf ans Zielsystem (PRIMARY KEY).
                -- Der Eintrag entsteht in der Transaktion, die das Ticket verbraucht, also vor dem Aufruf.
                CREATE TABLE IF NOT EXISTS dispatches (
                    proposal_id TEXT PRIMARY KEY,
                    gesendet_at INTEGER NOT NULL,
                    zustand_vorher_json TEXT NOT NULL,
                    final_args_json TEXT NOT NULL,
                    unklar_seit INTEGER
                );

                CREATE TABLE IF NOT EXISTS not_aus (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    aktiv INTEGER NOT NULL,
                    grund TEXT NOT NULL,
                    seit INTEGER NOT NULL,
                    von TEXT NOT NULL,
                    zuletzt_ausgeloest INTEGER
                );

                CREATE TABLE IF NOT EXISTS audit_outbox (
                    outbox_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    eintrag_json TEXT NOT NULL
                );
                """
            )

            # Simulierte Start-Konten fuer den Google-Ads-Connector (Alpenblick Hotel)
            start_eintraege = [
                (
                    "alpenblick-hotel:skiurlaub-tirol",
                    "alpenblick-hotel",
                    {
                        "mandant_id": "alpenblick-hotel",
                        "campaign_id": "skiurlaub-tirol",
                        "campaign_status": "ENABLED",
                        "daily_budget_eur": 80,
                        "currency": "EUR",
                        "last_budget_change_at": None,
                    },
                ),
                (
                    "alpenblick-hotel:winter-spa-tirol",
                    "alpenblick-hotel",
                    {
                        "mandant_id": "alpenblick-hotel",
                        "campaign_id": "winter-spa-tirol",
                        "campaign_status": "ENABLED",
                        "daily_budget_eur": 60,
                        "currency": "EUR",
                        "last_budget_change_at": None,
                    },
                ),
            ]
            for s_key, s_mandant, s_state in start_eintraege:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO target_state (resource_key, mandant_id, state_json, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (s_key, s_mandant, json.dumps(s_state), int(time.time())),
                )
            # Alte Datenbanken ohne zuletzt_ausgeloest (Fremdprüfer 21.12.) bekommen die Spalte nachgereicht
            if "zuletzt_ausgeloest" not in {r[1] for r in conn.execute("PRAGMA table_info(not_aus)")}:
                conn.execute("ALTER TABLE not_aus ADD COLUMN zuletzt_ausgeloest INTEGER")
                conn.execute("UPDATE not_aus SET zuletzt_ausgeloest = seit WHERE aktiv = 1")

    def _abweisen(self, event: str, status_code: int, akteur_rolle: str, akteur_id: str,
                  details: dict[str, Any], jetzt_ts: float | None, antwort: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """Schreibt die Audit-Zeile und gibt Status und Antwort zurück (eine Stelle statt vieler gleicher Blöcke)."""
        self._log_audit(event=event, status_code=status_code, akteur_rolle=akteur_rolle,
                        akteur_id=akteur_id, details=details, jetzt_ts=jetzt_ts)
        return status_code, antwort

    def _log_audit(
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
        with self._audit_lock:
            # Senior-Review W8: Fehlversuche ohne gültiges Token je Ereignis höchstens einmal pro Minute schreiben, Rest zählen
            # Ein Zustandswechsel aus der Outbox wird nie gedrosselt, sonst fehlt er im Protokoll
            if "outbox_id" in details:
                pass
            elif event.endswith(".unauthorized") or event in _GEDROSSELT:
                jetzt = int(time.time() if jetzt_ts is None else jetzt_ts)
                letzter, unterdrueckt = self._fehlversuche.get(event, (None, 0))
                if letzter is not None and jetzt - letzter < 60:
                    self._fehlversuche[event] = (letzter, unterdrueckt + 1)
                    return
                if unterdrueckt:
                    details = {**details, "zusammengefasst_vorher": unterdrueckt}
                self._fehlversuche[event] = (jetzt, 0)
            elif 400 <= status_code < 500:
                jetzt = int(time.time() if jetzt_ts is None else jetzt_ts)
                schluessel = (event, akteur_id)
                start, anzahl, unterdrueckt = self._abweisungen.get(schluessel, (jetzt, 0, 0))
                if jetzt - start >= 60:
                    if unterdrueckt:
                        details = {**details, "zusammengefasst_vorher": unterdrueckt}
                    start, anzahl, unterdrueckt = jetzt, 0, 0
                if anzahl >= ABWEISUNGEN_PRO_MINUTE:
                    self._abweisungen[schluessel] = (start, anzahl, unterdrueckt + 1)
                    return
                self._abweisungen[schluessel] = (start, anzahl + 1, unterdrueckt)
            if status_code >= 400:
                details = {k: v if len(str(v)) <= LOG_TEXT_MAX else str(v)[:LOG_TEXT_MAX] + "…" for k, v in details.items()}
            # Letzter Hash und Anzahl im Speicher (Senior-Review k10): nur beim ersten Eintrag einmal lesen
            # Senior-Review n2: hat jemand anderes Log oder Anker verändert, Stand neu einlesen
            if self._audit_stand is not None and self._ketten_kennung() != self._audit_datei_kennung:
                self._audit_stand = None
            if self._audit_stand is None:
                # Passt das Log nicht zum Anker, bleibt der Anker stehen. Sonst machte die nächste Zeile ein gekürztes Log wieder gültig.
                self._anker_fortschreiben = bool(self._pruefe_audit_kette_voll()["gueltig"])
                if self._anker_fortschreiben and not self._anker_pfad.exists():
                    self._schreibe_anker("GENESIS", 0)
                prev_hash, anzahl = "GENESIS", 0
                if self.audit_pfad.exists():
                    zeilen = [z for z in self.audit_pfad.read_text(encoding="utf-8").splitlines() if z.strip()]
                    anzahl = len(zeilen)
                    if zeilen:
                        try:
                            prev_hash = str(json.loads(zeilen[-1]).get("entry_hash", "GENESIS"))
                        except json.JSONDecodeError:
                            prev_hash = "BROKEN"
                self._audit_stand = (prev_hash, anzahl)
            prev_hash, anzahl_vorher = self._audit_stand

            eintrag = {
                "ts": int(time.time() if jetzt_ts is None else jetzt_ts),
                "event": event,
                "status_code": status_code,
                "akteur_rolle": akteur_rolle,
                "akteur_id": akteur_id,
                **details,
                "prev_hash": prev_hash,
            }
            eintrag["entry_hash"] = _berechne_audit_entry_hash(eintrag, self.audit_secret)
            with self.audit_pfad.open("a", encoding="utf-8") as f:
                f.write(json.dumps(eintrag, ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())
            self._audit_stand = (eintrag["entry_hash"], anzahl_vorher + 1)
            if self._anker_fortschreiben:
                self._schreibe_anker(eintrag["entry_hash"], anzahl_vorher + 1)
            self._audit_datei_kennung = self._ketten_kennung()

    def _schreibe_anker(self, letzter_hash: str, anzahl: int) -> None:
        """Anker getrennt vom Log, mit dem Audit-Schlüssel signiert: so fällt auch ein abgeschnittenes Ende auf.
        Eigene Datei statt SQLite, weil _log_audit oft innerhalb einer offenen Schreib-Transaktion läuft."""
        anker_tmp = self._anker_pfad.with_suffix(".tmp")
        kern = {"letzter_hash": letzter_hash, "anzahl": anzahl}
        anker_tmp.write_text(json.dumps({**kern, "signatur": _berechne_audit_entry_hash(kern, self.audit_secret)}), encoding="utf-8")
        anker_tmp.replace(self._anker_pfad)

    def pruefe_audit_kette(self) -> dict[str, Any]:
        """Prüft die Hash-Kette des eigenen Audit-Logs und vergleicht ihr Ende mit dem Anker.

        Die Kette allein erkennt geänderte und gelöschte Zeilen, aber kein abgeschnittenes Ende.
        Der Anker (eigene Datei neben dem Log) zählt mit und ist mit dem Audit-Schlüssel signiert. Grenze: wer beide Dateien
        löscht, ein älteres Paar zurückspielt oder den Schlüssel hat; dagegen hilft nur ein Anker außerhalb des Servers.
        Fund E (21.12.): ändern sich Log und Anker nicht (Größe, Änderungszeit, Inode), gilt das gemerkte Ergebnis.
        """
        with self._audit_lock:
            kennung = self._ketten_kennung()
            if kennung is not None and self._ketten_merker is not None and self._ketten_merker[0] == kennung:
                return dict(self._ketten_merker[1])
            ergebnis = self._pruefe_audit_kette_voll()
            self.kettenpruefungen_voll += 1
            if kennung is not None:
                self._ketten_merker = (kennung, dict(ergebnis))
            return ergebnis

    def _ketten_kennung(self) -> tuple[Any, ...] | None:
        try:
            a, b = self.audit_pfad.stat(), self._anker_pfad.stat()
        except FileNotFoundError:
            return None
        return (a.st_size, a.st_mtime_ns, a.st_ino, b.st_size, b.st_mtime_ns, b.st_ino)

    def _pruefe_audit_kette_voll(self) -> dict[str, Any]:
        """Volle Prüfung von Kette und Anker. Der Aufrufer hält _audit_lock."""
        ergebnis = pruefe_audit_kette(self.audit_pfad, self.audit_secret)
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
            soll = _berechne_audit_entry_hash({"letzter_hash": anker_hash, "anzahl": anker_anzahl}, self.audit_secret)
            anker_echt = hmac.compare_digest(str(anker.get("signatur", "")), soll)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {"gueltig": False, "eintraege": ergebnis.get("eintraege", 0), "fehler": "Anker-Datei ist unlesbar oder beschädigt."}
        if not anker_echt:
            return {"gueltig": False, "eintraege": ergebnis.get("eintraege", 0),
                    "fehler": "Anker-Signatur passt nicht zum Audit-Schlüssel. Anker wurde ohne Schlüssel geändert."}
        zeilen = []
        if self.audit_pfad.exists():
            zeilen = [z for z in self.audit_pfad.read_text(encoding="utf-8").splitlines() if z.strip()]
        hashes = [json.loads(z).get("entry_hash") for z in zeilen]
        hashes = ["GENESIS", *hashes]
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

    def lese_audit_log(self) -> list[dict[str, Any]]:
        """Liest alle bisherigen Audit-Zeilen aus audit.jsonl."""
        with self._audit_lock:
            if not self.audit_pfad.exists():
                return []
            zeilen = self.audit_pfad.read_text(encoding="utf-8").splitlines()
            return [json.loads(z) for z in zeilen if z.strip()]

    def identifiziere_akteur(self, token: str | None) -> tuple[str, str] | None:
        """Ermittelt Rolle und ID serverseitig anhand getrennter Demo-Tokens (zeitkonstant)."""
        if not token:
            return None
        # Als Bytes vergleichen: compare_digest wirft bei Nicht-ASCII-Strings einen TypeError
        token_bytes = token.encode("utf-8")
        if hmac.compare_digest(token_bytes, self.agent_token.encode("utf-8")):
            return ("agent", "ad-ops-agent")
        if hmac.compare_digest(token_bytes, self.reviewer_token.encode("utf-8")):
            return ("reviewer", "account-team@agentur.example")
        if hmac.compare_digest(token_bytes, self.executor_token.encode("utf-8")):
            return ("executor", "ausfuehr-worker")
        for weiteres, agent_id in self.weitere_agent_tokens.items():
            if hmac.compare_digest(token_bytes, weiteres.encode("utf-8")):
                return ("agent", agent_id)
        return None

    def lese_ziel_zustand(self, mandant_id: str, campaign_id: str) -> dict[str, Any]:
        """Liest den aktuellen simulierten Zustand einer Google-Ads-Kampagne aus SQLite."""
        with self._connect() as conn:
            return self._lese_ziel_zustand_in_conn(conn, mandant_id, campaign_id)

    def _lese_ziel_zustand_in_conn(self, conn: sqlite3.Connection, mandant_id: str, campaign_id: str) -> dict[str, Any]:
        m_id = mandant_id.strip().lower()
        c_id = campaign_id.strip().lower()
        if not c_id:
            return {"ziel": None}  # Senior-Review R2: Werkzeug ohne Kampagne hat kein simuliertes Ziel
        row = conn.execute(
            "SELECT state_json FROM target_state WHERE resource_key = ?",
            (f"{m_id}:{c_id}",),
        ).fetchone()
        if row:
            return json.loads(row["state_json"])
        return {
            "mandant_id": m_id,
            "campaign_id": c_id,
            "campaign_status": "NEW",
            "daily_budget_eur": 0,
            "currency": "EUR",
            "last_budget_change_at": None,
        }

    def simuliere_externe_aenderung(self, mandant_id: str, campaign_id: str, neues_budget_eur: int) -> dict[str, Any]:
        """Simuliert einen Kollegen, der außerhalb des Cockpits direkt in Google Ads ändert (State-Witness-Test)."""
        m_id = mandant_id.strip().lower()
        c_id = campaign_id.strip().lower()
        zustand = self.lese_ziel_zustand(m_id, c_id)
        zustand["daily_budget_eur"] = int(neues_budget_eur)
        key = f"{m_id}:{c_id}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO target_state (resource_key, mandant_id, state_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(resource_key) DO UPDATE SET state_json = excluded.state_json, updated_at = excluded.updated_at
                """,
                (key, m_id, json.dumps(zustand), int(time.time())),
            )
        return zustand

    def _google_ads_validate_only(self, ziel_zustand: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
        """Simuliert den Google-Ads-Trockenlauf (validate_only=true) inkl. PAUSED-Standard für neue Kampagnen."""
        alt_budget = int(ziel_zustand.get("daily_budget_eur", 0))
        neu_budget = args.get("daily_budget_eur")
        if not isinstance(neu_budget, int) or isinstance(neu_budget, bool) or neu_budget <= 0:
            return {
                "validate_only_ok": False,
                "grund": "daily_budget_eur muss eine positive ganze Zahl sein.",
            }
        ist_neu = ziel_zustand.get("campaign_status") == "NEW"
        ziel_status = "PAUSED" if ist_neu else ziel_zustand.get("campaign_status", "ENABLED")
        delta_pct = round(((neu_budget - alt_budget) / alt_budget) * 100, 1) if alt_budget > 0 else 100.0
        return {
            "validate_only_ok": True,
            "mandant_id": ziel_zustand["mandant_id"],
            "campaign_id": ziel_zustand["campaign_id"],
            "alt_budget_eur": alt_budget,
            "neu_budget_eur": neu_budget,
            "aenderung_pct": delta_pct,
            "erzwungener_status": ziel_status,
            "hinweis": "Neue Kampagnen werden standardmäßig PAUSED angelegt." if ist_neu else "Trockenlauf ohne Regelverstoß bestanden.",
        }

    def _vormerken(self, conn: sqlite3.Connection, **eintrag: Any) -> None:
        """Merkt einen Protokoll-Eintrag in derselben Transaktion wie den Zustandswechsel vor (Fund F4)."""
        if eintrag.get("jetzt_ts") is None:
            eintrag["jetzt_ts"] = int(time.time())
        conn.execute("INSERT INTO audit_outbox (eintrag_json) VALUES (?)", (json.dumps(eintrag, ensure_ascii=False),))

    def _letzte_outbox_id_im_log(self) -> int | None:
        """outbox_id des letzten Log-Eintrags. Nur der letzte kann nach einem Absturz doppelt sein (schreiben vor löschen)."""
        if not self.audit_pfad.exists():
            return None
        with self.audit_pfad.open("rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 65536))
            zeilen = [z for z in f.read().decode("utf-8", errors="replace").splitlines() if z.strip()]
        if not zeilen:
            return None
        try:
            wert = json.loads(zeilen[-1]).get("outbox_id")
        except json.JSONDecodeError:
            return None
        return int(wert) if isinstance(wert, int) else None

    def _leere_outbox(self) -> int:
        """Überträgt vorgemerkte Einträge in Reihenfolge ins Audit-Log und löscht sie danach. Gibt die Anzahl zurück."""
        with self._outbox_lock:
            conn = sqlite3.connect(self.db_pfad, timeout=10.0)
            conn.row_factory = sqlite3.Row
            try:
                zeilen = conn.execute("SELECT outbox_id, eintrag_json FROM audit_outbox ORDER BY outbox_id").fetchall()
                schon_im_log = self._letzte_outbox_id_im_log() if zeilen else None
                for z in zeilen:
                    oid = int(z["outbox_id"])
                    if oid != schon_im_log:
                        e = json.loads(z["eintrag_json"])
                        self._log_audit(
                            event=e["event"], status_code=e["status_code"], akteur_rolle=e["akteur_rolle"],
                            akteur_id=e["akteur_id"], details={**e["details"], "outbox_id": oid}, jetzt_ts=e["jetzt_ts"],
                        )
                    conn.execute("DELETE FROM audit_outbox WHERE outbox_id = ?", (oid,))
                    conn.commit()
                return len(zeilen)
            finally:
                conn.close()

    @staticmethod
    def _offen_gleicher_inhalt(conn: sqlite3.Connection, mandant_id: str, tool_name: str, sperr_hash: str,
                               ausser_proposal_id: str = "") -> str | None:
        """Liefert die proposal_id eines Vorgangs mit gleichem Inhalt, der läuft, unklar ist oder bei einem Menschen liegt."""
        for r in conn.execute(
            "SELECT proposal_id, args_json FROM proposals WHERE status IN ('EXECUTING', 'OUTCOME_UNKNOWN', 'ESCALATED_MANUAL') "
            "AND mandant_id = ? AND tool_name = ? AND proposal_id != ?", (mandant_id, tool_name, ausser_proposal_id),
        ).fetchall():
            if erzeuge_sperr_hash(mandant_id, tool_name, json.loads(r["args_json"])) == sperr_hash:
                return str(r["proposal_id"])
        return None

    @staticmethod
    def _sperrgrund_in_conn(conn: sqlite3.Connection, mandant_id: str, vorschlag_id: str, payload_hash: str) -> str | None:
        """Eine Ablehnung gilt immer: beim Anlegen, beim Freigeben (auch mit Edit, auf den endgültigen Inhalt)
        und beim Ausführen, auch gegen eine frühere Freigabe desselben Inhalts. Liefert den Grund oder None.
        Wird innerhalb der Transaktion des Zustandswechsels aufgerufen, damit zwischen Prüfung und Schreiben keine Ablehnung durchrutscht."""
        if conn.execute("SELECT 1 FROM blocked_ids WHERE vorschlag_id = ?", (_id_sperrschluessel(mandant_id, vorschlag_id),)).fetchone():
            return f"Vorschlag '{vorschlag_id}' wurde abgelehnt und ist dauerhaft gesperrt."
        if conn.execute("SELECT 1 FROM blocked_hashes WHERE payload_hash = ?", (payload_hash,)).fetchone():
            return "Ein Vorschlag mit genau diesem Inhalt wurde abgelehnt. Die Ablehnung gilt auch hier."
        return None

    def erstelle_proposal(
        self,
        token: str | None,
        daten: dict[str, Any],
        *,
        jetzt_ts: float | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """POST /v1/proposals — Prüft Sperre, Server-Risiko und Dry-Run, liefert DENY / AUTO_APPROVED / PENDING_APPROVAL."""
        akteur = self.identifiziere_akteur(token)
        if not akteur:
            return self._abweisen(
                "proposal.unauthorized",
                401,
                "unbekannt",
                "unbekannt",
                {"grund": "Ungültiges oder fehlendes API-Token."},
                jetzt_ts,
                {"error": "unauthorized", "grund": "Gültiges API-Token erforderlich."},
            )

        rolle, akteur_id = akteur
        now = int(time.time() if jetzt_ts is None else jetzt_ts)
        if rolle != "agent":
            return self._abweisen(
                "proposal.forbidden_role",
                403,
                rolle,
                akteur_id,
                {"grund": "Nur Agenten dürfen Vorschläge einreichen."},
                now,
                {"error": "forbidden", "grund": "Nur Agenten dürfen Vorschläge einreichen."},
            )

        mandant_id = str(daten.get("mandant_id", "")).strip().lower()
        tool_name = str(daten.get("tool_name", "")).strip().lower()
        vorschlag_id = str(daten.get("vorschlag_id", "")).strip()
        idempotency_key = str(daten.get("idempotency_key", "")).strip() or f"idem-{uuid.uuid4().hex[:10]}"
        for name, wert in (("vorschlag_id", vorschlag_id), ("idempotency_key", idempotency_key)):
            if wert and not _KENNUNG_ANFRAGE.fullmatch(wert):
                grund = f"{name} nur aus druckbarem ASCII und höchstens 200 Zeichen."
                return self._abweisen(
                    "proposal.rejected_bad_request",
                    400,
                    rolle,
                    akteur_id,
                    {"feld": name, "laenge": len(wert), "grund": grund},
                    now,
                    {"error": "bad_request", "grund": grund},
                )
        raw_args = daten.get("args")
        risiko_faktoren = daten.get("risiko_faktoren")
        frist_sek, ttl_fehler = _pruefe_ttl_sekunden(daten, "proposal_ttl_seconds", 3600)
        if ttl_fehler or frist_sek is None:
            grund = ttl_fehler or "Ungültige proposal_ttl_seconds."
            return self._abweisen(
                "proposal.rejected_bad_request",
                400,
                rolle,
                akteur_id,
                {"vorschlag_id": vorschlag_id, "grund": grund},
                now,
                {"error": "bad_request", "grund": grund},
            )

        if not mandant_id or not tool_name or not vorschlag_id or not isinstance(raw_args, dict):
            grund = "Pflichtfelder mandant_id, tool_name, vorschlag_id oder args fehlen."
            return self._abweisen(
                "proposal.rejected_bad_request",
                400,
                rolle,
                akteur_id,
                {"vorschlag_id": vorschlag_id, "grund": grund},
                now,
                {"error": "bad_request", "grund": grund},
            )

        args, schema_fehler = pruefe_werkzeug_args(tool_name, raw_args)
        if schema_fehler or args is None:
            grund = f"Ungültige Argumente: {schema_fehler}"
            return self._abweisen(
                "proposal.rejected_bad_request",
                400,
                rolle,
                akteur_id,
                {"vorschlag_id": vorschlag_id, "grund": grund},
                now,
                {"error": "bad_request", "grund": grund},
            )

        ziel_fehler = pruefe_ziel(mandant_id, tool_name, args)
        if ziel_fehler:
            grund = f"Ziel nicht erlaubt: {ziel_fehler}"
            return self._abweisen(
                "proposal.denied_target",
                400,
                rolle,
                akteur_id,
                {"vorschlag_id": vorschlag_id, "mandant_id": mandant_id, "grund": grund},
                now,
                {"error": "bad_request", "code": "ziel_nicht_erlaubt", "grund": grund},
            )

        try:
            inhalt_hash = erzeuge_payload_hash(mandant_id, tool_name, args)
            sperr_hash = erzeuge_sperr_hash(mandant_id, tool_name, args)  # Fund A: Sperre ohne unsichtbare Zeichen
        except ValueError as err:
            grund = f"Ungültige Argumente: {err}"
            return self._abweisen(
                "proposal.rejected_bad_request",
                400,
                rolle,
                akteur_id,
                {"vorschlag_id": vorschlag_id, "grund": grund},
                now,
                {"error": "bad_request", "grund": grund},
            )

        # 0. Mandanten-Allowlist (Fail-Closed gegen Mandanten-Verwechslung)
        mandant_check = pruefe_mandanten_allowlist(mandant_id, self.erlaubte_mandanten)
        if not mandant_check["erlaubt"]:
            return self._abweisen(
                "proposal.denied_tenant",
                403,
                rolle,
                akteur_id,
                {"mandant_id": mandant_id, "vorschlag_id": vorschlag_id, "grund": mandant_check["grund"]},
                now,
                {"outcome": "DENY", "code": mandant_check["code"], "grund": mandant_check["grund"]},
            )

        with self._connect() as conn:
            # 1. Idempotenz-Check gegen Doppel-Einreichung (bei abweichendem Inhalt: 409 Konflikt!)
            vorhanden = conn.execute(
                "SELECT * FROM proposals WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if vorhanden:
                vorhanden_hash = erzeuge_payload_hash(
                    vorhanden["mandant_id"],
                    vorhanden["tool_name"],
                    json.loads(vorhanden["args_json"]),
                )
                if not hmac.compare_digest(vorhanden_hash, inhalt_hash):
                    grund_konflikt = "idempotency_key wurde bereits für einen inhaltlich anderen Vorschlag verwendet."
                    return self._abweisen(
                        "proposal.idempotency_conflict",
                        409,
                        rolle,
                        akteur_id,
                        {
                            "idempotency_key": idempotency_key,
                            "bestehende_proposal_id": vorhanden["proposal_id"],
                            "grund": grund_konflikt,
                        },
                        now,
                        {"error": "idempotency_conflict", "grund": grund_konflikt},
                    )
                return (200 if vorhanden["status"] == "AUTO_APPROVED" else 202), {
                    "outcome": vorhanden["status"],
                    "proposal_id": vorhanden["proposal_id"],
                    "dedupliziert": True,
                    "risiko": json.loads(vorhanden["risiko_json"]),
                    "validate_only": json.loads(vorhanden["validate_only_json"]),
                    "state_witness_hash": vorhanden["state_witness_hash"],
                    "proposal_expires_at": vorhanden["proposal_expires_at"],
                }

            # 2. Dauerhafte Ablehnungs-Sperre aus rules.py pruefen (sowohl ID als auch Inhalts-Hash!)
            gesperrte = [r["vorschlag_id"] for r in conn.execute("SELECT vorschlag_id FROM blocked_ids").fetchall()]
            gesperrte_hashes = [r["payload_hash"] for r in conn.execute("SELECT payload_hash FROM blocked_hashes").fetchall()]
            if not darf_vorgeschlagen_werden(_id_sperrschluessel(mandant_id, vorschlag_id), gesperrte) or not darf_inhalt_vorgeschlagen_werden(sperr_hash, gesperrte_hashes):
                grund_text = (
                    f"Vorschlag '{vorschlag_id}' wurde zuvor abgelehnt und ist dauerhaft gesperrt."
                    if not darf_vorgeschlagen_werden(_id_sperrschluessel(mandant_id, vorschlag_id), gesperrte)
                    else "Inhaltlich identischer Vorschlag wurde zuvor abgelehnt und ist dauerhaft gesperrt (auch mit neuer ID)."
                )
                return self._abweisen(
                    "proposal.denied_blocked",
                    403,
                    rolle,
                    akteur_id,
                    {
                        "vorschlag_id": vorschlag_id,
                        "mandant_id": mandant_id,
                        "payload_hash": inhalt_hash,
                        "grund": grund_text,
                    },
                    now,
                    {
                    "outcome": "DENY",
                    "code": "dauerhaft_gesperrt",
                    "grund": grund_text,
                },
                )

            # OUTCOME_UNKNOWN (17.12.): solange derselbe Inhalt unklar ist, läuft oder bei einem Menschen liegt,
            # kommt kein neuer Vorschlag. Erst RECONCILED_NOT_EXECUTED gibt den Weg für ein neues Ticket frei.
            offen = self._offen_gleicher_inhalt(conn, mandant_id, tool_name, sperr_hash)
            if offen is not None:
                return self._abweisen(
                    "proposal.denied_outcome_unknown",
                    409,
                    rolle,
                    akteur_id,
                    {"vorschlag_id": vorschlag_id, "offen": offen, "grund": "Gleicher Inhalt mit unklarem Ergebnis."},
                    now,
                    {"outcome": "DENY", "code": "ausfuehrung_unklar",
                             "grund": f"Derselbe Inhalt ({offen}) hat ein unklares Ergebnis. Erst nach dem Abgleich kommt ein neuer Vorschlag."},
                )

        # 3. Risiko serverseitig aus Werkzeugnamen ableiten (Agent darf nur hochstufen, nie herunterstufen!)
        server_faktoren = bestimme_server_risikofaktoren(
            tool_name,
            risiko_faktoren if isinstance(risiko_faktoren, dict) else None,
        )
        risiko = bewerte_risiko(server_faktoren)

        # 4. Ausgangszustand lesen, 12h-Google-Ads-Cooldown & Dry-Run (validate_only) pruefen
        campaign_id = str(args.get("campaign_id", ""))
        ziel_zustand = self.lese_ziel_zustand(mandant_id, campaign_id)

        if tool_name == "google_ads.set_budget":
            letzte_ts = ziel_zustand.get("last_budget_change_at")
            stunden_her = ((now - int(letzte_ts)) / 3600.0) if letzte_ts is not None else None
            cooldown = pruefe_ads_budget_cooldown(stunden_her, mindest_stunden=12.0)
            if not cooldown["erlaubt"]:
                return self._abweisen(
                    "proposal.denied_ads_cooldown",
                    409,
                    rolle,
                    akteur_id,
                    {"mandant_id": mandant_id, "campaign_id": campaign_id, "grund": cooldown["grund"]},
                    now,
                    {"outcome": "DENY", "code": cooldown["code"], "grund": cooldown["grund"]},
                )

        dry_run = self._google_ads_validate_only(ziel_zustand, args) if tool_name == "google_ads.set_budget" else {
            "validate_only_ok": True,
            "hinweis": "Trockenlauf bestanden.",
        }
        dry_check = pruefe_validate_only_ergebnis(dry_run.get("validate_only_ok"), str(dry_run.get("grund", "")))
        if not dry_check["erlaubt"]:
            return self._abweisen(
                "proposal.dry_run_failed",
                400,
                rolle,
                akteur_id,
                {"vorschlag_id": vorschlag_id, "grund": dry_check["grund"]},
                now,
                {"outcome": "DENY", "code": dry_check["code"], "validate_only": dry_run},
            )

        witness_hash = erzeuge_state_witness(ziel_zustand)
        proposal_id = f"prop-{uuid.uuid4().hex[:10]}"
        proposal_expires_at = now + frist_sek
        outcome = "AUTO_APPROVED" if risiko["stufe"] == 1 else "PENDING_APPROVAL"

        try:
            self._speichere_proposal(
                proposal_id, idempotency_key, vorschlag_id, mandant_id, akteur_id, tool_name,
                args, risiko, dry_run, witness_hash, outcome, now, proposal_expires_at,
                protokoll={
                    "event": "proposal.created",
                    "status_code": 200 if outcome == "AUTO_APPROVED" else 202,
                    "akteur_rolle": rolle,
                    "akteur_id": akteur_id,
                    "details": {
                        "proposal_id": proposal_id,
                        "mandant_id": mandant_id,
                        "tool_name": tool_name,
                        "stufe": risiko["stufe"],
                        "outcome": outcome,
                    },
                    "jetzt_ts": now,
                },
            )
        except WarteschlangeVoll as voll:
            return self._abweisen(
                voll.event,
                429,
                rolle,
                akteur_id,
                {"vorschlag_id": vorschlag_id, "mandant_id": mandant_id, "grund": voll.grund},
                now,
                {"outcome": "DENY", "code": voll.code, "grund": voll.grund},
            )
        except sqlite3.IntegrityError:
            # Ein paralleler Aufruf mit demselben idempotency_key war schneller.
            # Erneut einreichen: jetzt greift der Idempotenz-Check oben (dedupliziert oder 409).
            return self.erstelle_proposal(token, daten, jetzt_ts=jetzt_ts)
        self._leere_outbox()

        return (200 if outcome == "AUTO_APPROVED" else 202), {
            "outcome": outcome,
            "proposal_id": proposal_id,
            "dedupliziert": False,
            "risiko": risiko,
            "validate_only": dry_run,
            "state_witness_hash": witness_hash,
            "proposal_expires_at": proposal_expires_at,
        }

    def _speichere_proposal(
        self,
        proposal_id: str,
        idempotency_key: str,
        vorschlag_id: str,
        mandant_id: str,
        akteur_id: str,
        tool_name: str,
        args: dict[str, Any],
        risiko: dict[str, Any],
        dry_run: dict[str, Any],
        witness_hash: str,
        outcome: str,
        now: int,
        proposal_expires_at: int,
        protokoll: dict[str, Any] | None = None,
    ) -> None:
        """Schreibt einen neuen Vorschlag. UNIQUE(idempotency_key) wirft bei parallelem Doppel IntegrityError.
        Warteschlange und Rate-Limit werden in derselben Schreib-Transaktion gezählt (BEGIN IMMEDIATE), sonst rutschen parallele durch."""
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("SELECT 1 FROM proposals WHERE idempotency_key = ?", (idempotency_key,)).fetchone():
                raise sqlite3.IntegrityError("idempotency_key schon vergeben")  # Doppel zuerst, sonst zählt es als neu
            offen = conn.execute(
                "SELECT COUNT(*) FROM proposals WHERE status = 'PENDING_APPROVAL' AND proposal_expires_at >= ? AND mandant_id = ?",
                (now, mandant_id),
            ).fetchone()[0]  # je Mandant (Review 20.12.): ein voller Mandant sperrt den anderen nicht
            if outcome == "PENDING_APPROVAL" and offen >= MAX_OFFENE_VORSCHLAEGE:
                raise WarteschlangeVoll("warteschlange_voll", "proposal.denied_queue_full",
                                        f"Schon {offen} offene Vorschläge für {mandant_id}. Erst entscheiden, dann kommt der nächste.")
            offen_agent = conn.execute(
                "SELECT COUNT(*) FROM proposals WHERE status = 'PENDING_APPROVAL' AND proposal_expires_at >= ? AND agent_id = ?"
                " AND mandant_id = ?",
                (now, akteur_id, mandant_id),
            ).fetchone()[0]
            if outcome == "PENDING_APPROVAL" and offen_agent >= MAX_OFFENE_JE_AGENT:
                raise WarteschlangeVoll("warteschlange_voll_agent", "proposal.denied_queue_full_agent",
                                        f"Schon {offen_agent} offene Vorschläge von diesem Agenten für {mandant_id}. Erst entscheiden, dann kommt der nächste.")
            letzte_minute = conn.execute(
                "SELECT COUNT(*) FROM proposals WHERE agent_id = ? AND created_at > ?", (akteur_id, now - 60)
            ).fetchone()[0]
            if letzte_minute >= RATE_LIMIT_PRO_MINUTE:
                raise WarteschlangeVoll("rate_limit", "proposal.denied_rate_limit",
                                        f"Mehr als {RATE_LIMIT_PRO_MINUTE} Vorschläge in einer Minute. Bitte kurz warten.")
            conn.execute(
                """
                INSERT INTO proposals (
                    proposal_id, idempotency_key, vorschlag_id, mandant_id, agent_id,
                    tool_name, args_json, risiko_json, stufe, validate_only_json,
                    state_witness_hash, status, created_at, proposal_expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    proposal_id,
                    idempotency_key,
                    vorschlag_id,
                    mandant_id,
                    akteur_id,
                    tool_name,
                    json.dumps(args),
                    json.dumps(risiko),
                    int(risiko["stufe"]),
                    json.dumps(dry_run),
                    witness_hash,
                    outcome,
                    now,
                    proposal_expires_at,
                ),
            )
            if protokoll:
                self._vormerken(conn, **protokoll)

    def anzeige_hash(self, proposal_id: str) -> str | None:
        """display_hash der Karte, wie /v1/proposals sie zeigt. Für Clients ohne Liste, etwa Tests und Skripte."""
        with self._connect() as conn:
            r = conn.execute("SELECT mandant_id, tool_name, args_json, validate_only_json FROM proposals WHERE proposal_id = ?",
                             (proposal_id,)).fetchone()
        return berechne_display_hash(r["mandant_id"], r["tool_name"], json.loads(r["args_json"]),
                                     json.loads(r["validate_only_json"])) if r else None

    # Not-Aus (21.12.): die vierte Lage neben Regeln, Freigabe und Ausführungsrolle. Ein Reviewer hält alle Freigaben und
    # Ausführungen auf einmal an. Neue Vorschläge kommen weiter an und warten. Unklare Ausgänge bleiben unberührt.
    def not_aus_status(self) -> dict[str, Any]:
        with self._connect() as conn:
            return self._not_aus_in_conn(conn)

    @staticmethod
    def _not_aus_in_conn(conn: sqlite3.Connection) -> dict[str, Any]:
        row = conn.execute("SELECT aktiv, grund, seit, von FROM not_aus WHERE id = 1").fetchone()
        if not row or not row["aktiv"]:
            return {"aktiv": False}
        return {"aktiv": True, "grund": row["grund"], "seit": int(row["seit"]), "von": row["von"]}

    def _not_aus_abweisung(self, event: str, rolle: str, akteur_id: str, details: dict[str, Any], now: int,
                           stand: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        return self._abweisen(
            event, 423, rolle, akteur_id, {**details, "not_aus_seit": stand.get("seit")}, now,
            {"error": "not_aus_aktiv", "grund": f"Not-Aus gilt seit {stand.get('seit')}: {stand.get('grund')}"},
        )

    def loese_not_aus(self, token: str | None, grund: str, *, jetzt_ts: float | None = None) -> tuple[int, dict[str, Any]]:
        return self._setze_not_aus(token, grund, True, jetzt_ts)

    def hebe_not_aus_auf(self, token: str | None, grund: str, *, jetzt_ts: float | None = None) -> tuple[int, dict[str, Any]]:
        return self._setze_not_aus(token, grund, False, jetzt_ts)

    def _setze_not_aus(self, token: str | None, grund: str, aktiv: bool, jetzt_ts: float | None) -> tuple[int, dict[str, Any]]:
        akteur = self.identifiziere_akteur(token)
        now = int(time.time() if jetzt_ts is None else jetzt_ts)
        aktion = "ausloesen" if aktiv else "aufheben"
        if not akteur or akteur[0] != "reviewer":
            return self._abweisen(
                "not_aus.forbidden" if akteur else "not_aus.unauthorized",
                403 if akteur else 401,
                akteur[0] if akteur else "unbekannt",
                akteur[1] if akteur else "unbekannt",
                {"aktion": aktion, "grund": "Not-Aus nur mit Reviewer-Token."},
                now,
                {"error": "forbidden", "grund": "Not-Aus nur mit Reviewer-Token."},
            )
        rolle, akteur_id = akteur
        grund = (grund or "").strip()
        grund_fehler = pruefe_feldtext("notiz", grund) or pruefe_begruendung(grund)
        if grund_fehler:
            return self._abweisen(
                "not_aus.bad_request", 400, rolle, akteur_id, {"aktion": aktion, "grund": "Grund fehlt oder ist ungültig."}, now,
                {"error": "bad_request", "grund": grund_fehler or "Grund mit mindestens 5 Zeichen erforderlich."},
            )
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO not_aus (id, aktiv, grund, seit, von, zuletzt_ausgeloest) VALUES (1, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET aktiv = excluded.aktiv, grund = excluded.grund, seit = excluded.seit, von = excluded.von, "
                "zuletzt_ausgeloest = COALESCE(excluded.zuletzt_ausgeloest, not_aus.zuletzt_ausgeloest)",
                (1 if aktiv else 0, grund, now, akteur_id, now if aktiv else None),
            )
            stand = self._not_aus_in_conn(conn)
            self._vormerken(
                conn, event="not_aus.ausgeloest" if aktiv else "not_aus.aufgehoben",
                status_code=200, akteur_rolle=rolle, akteur_id=akteur_id, details={"grund": grund}, jetzt_ts=now,
            )
        self._leere_outbox()
        return 200, stand

    def entscheide_proposal(
        self,
        token: str | None,
        proposal_id: str,
        daten: dict[str, Any],
        *,
        jetzt_ts: float | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """POST /v1/proposals/{id}/decide — Nur REVIEWER_TOKEN erlaubt; approve, edit oder reject."""
        akteur = self.identifiziere_akteur(token)
        now = int(time.time() if jetzt_ts is None else jetzt_ts)
        if not akteur:
            return self._abweisen(
                "decision.unauthorized",
                401,
                "unbekannt",
                "unbekannt",
                {"proposal_id": proposal_id, "grund": "Ungültiges oder fehlendes Reviewer-Token."},
                now,
                {"error": "unauthorized", "grund": "Gültiges Reviewer-Token erforderlich."},
            )

        rolle, akteur_id = akteur

        # Harte Trennung gegen Selbstfreigabe (Segregation of Duties)
        if rolle != "reviewer":
            return self._abweisen(
                "decision.self_approval_blocked",
                403,
                rolle,
                akteur_id,
                {"proposal_id": proposal_id, "grund": "Agent darf eigene Vorschläge nicht freigeben."},
                now,
                {
                "error": "self_approval_forbidden",
                "grund": "Selbstfreigabe verboten. Nur authentifizierte Reviewer dürfen entscheiden.",
            },
            )

        with self._connect() as conn:
            if str(daten.get("decision", "")).strip().lower() in ("approve", "edit"):
                # Fremdprüfer 21.12.: Not-Aus in derselben Schreib-Transaktion wie die Freigabe prüfen
                conn.execute("BEGIN IMMEDIATE")
                stand = self._not_aus_in_conn(conn)
                if stand["aktiv"]:
                    conn.rollback()
                    return self._not_aus_abweisung("decision.not_aus_aktiv", rolle, akteur_id, {"proposal_id": proposal_id}, now, stand)
            prop = conn.execute("SELECT * FROM proposals WHERE proposal_id = ?", (proposal_id,)).fetchone()
            if not prop:
                return self._abweisen(
                    "decision.not_found",
                    404,
                    rolle,
                    akteur_id,
                    {"proposal_id": proposal_id, "grund": "Proposal nicht gefunden."},
                    now,
                    {"error": "not_found", "grund": f"Proposal '{proposal_id}' nicht gefunden."},
                )

            entscheidung = str(daten.get("decision", "")).strip().lower()
            # Fund F6 (17.12.): eine Ablehnung zählt auch nach Fristende und sperrt den Inhalt. Freigeben bleibt dann 410.
            # Abgelaufen heißt hier: Frist vorbei, noch nie entschieden (kein Eintrag in approvals).
            ablehnen_nach_frist = entscheidung == "reject" and (
                now > int(prop["proposal_expires_at"]) or prop["status"] == "EXPIRED"
            ) and not conn.execute("SELECT 1 FROM approvals WHERE proposal_id = ?", (proposal_id,)).fetchone()
            if prop["status"] != "PENDING_APPROVAL" and not (ablehnen_nach_frist and prop["status"] == "EXPIRED"):
                return self._abweisen(
                    "decision.already_decided",
                    409,
                    rolle,
                    akteur_id,
                    {"proposal_id": proposal_id, "status": prop["status"], "grund": "Proposal bereits entschieden."},
                    now,
                    {"error": "already_decided", "grund": f"Proposal steht bereits auf Status '{prop['status']}'."},
                )

            # Proposal-Frist pruefen (Fail-Closed -> 410 GONE), außer für eine Ablehnung (F6)
            if now > int(prop["proposal_expires_at"]) and not ablehnen_nach_frist:
                conn.execute("UPDATE proposals SET status = 'EXPIRED' WHERE proposal_id = ?", (proposal_id,))
                self._vormerken(  # F4: Eintrag in derselben Transaktion wie der Wechsel
                    conn,
                    event="decision.proposal_expired",
                    status_code=410,
                    akteur_rolle=rolle,
                    akteur_id=akteur_id,
                    details={"proposal_id": proposal_id, "grund": "Proposal-Frist abgelaufen."},
                    jetzt_ts=now,
                )
                conn.commit()
                self._leere_outbox()
                return 410, {"error": "proposal_expired", "grund": "Proposal ist abgelaufen (Fail-Closed)."}

            notiz = str(daten.get("notiz") or "").strip()
            original_args = json.loads(prop["args_json"])

            if entscheidung == "reject":
                if conn.execute(
                    "UPDATE proposals SET status = 'REJECTED' WHERE proposal_id = ? AND status IN ('PENDING_APPROVAL', 'EXPIRED')", (proposal_id,)
                ).rowcount != 1:
                    # Zweiter paralleler Klick (zwei Tabs): sauber 409 mit Audit statt IntegrityError (Senior-Review W2)
                    return self._abweisen(
                        "decision.already_decided",
                        409,
                        rolle,
                        akteur_id,
                        {"proposal_id": proposal_id, "grund": "Parallel bereits entschieden."},
                        now,
                        {"error": "already_decided", "grund": "Vorschlag wurde gerade parallel entschieden."},
                    )
                conn.execute(
                    """
                    INSERT INTO approvals (proposal_id, status, entscheidung, notiz, final_args_json, ticket_json, decided_by, decided_at)
                    VALUES (?, 'REJECTED', 'abgelehnt', ?, ?, NULL, ?, ?)
                    """,
                    (proposal_id, notiz or "Abgelehnt durch Reviewer.", json.dumps(original_args), akteur_id, now),
                )
                rejected_hash = erzeuge_sperr_hash(prop["mandant_id"], prop["tool_name"], original_args)
                conn.execute(
                    "INSERT OR REPLACE INTO blocked_ids (vorschlag_id, grund, blocked_at) VALUES (?, ?, ?)",
                    (_id_sperrschluessel(prop["mandant_id"], prop["vorschlag_id"]), notiz or "Abgelehnt durch Reviewer.", now),
                )
                conn.execute(
                    "INSERT OR REPLACE INTO blocked_hashes (payload_hash, vorschlag_id, grund, blocked_at) VALUES (?, ?, ?, ?)",
                    (rejected_hash, prop["vorschlag_id"], notiz or "Abgelehnt durch Reviewer.", now),
                )
                self._vormerken(  # F4: Eintrag in derselben Transaktion wie Ablehnung und Sperre
                    conn,
                    event="decision.rejected",
                    status_code=200,
                    akteur_rolle=rolle,
                    akteur_id=akteur_id,
                    details={
                        "proposal_id": proposal_id,
                        "vorschlag_id": prop["vorschlag_id"],
                        "payload_hash": rejected_hash,
                        "notiz": notiz,
                    },
                    jetzt_ts=now,
                )
                conn.commit()
                self._leere_outbox()
                return 200, {
                    "status": "REJECTED",
                    "proposal_id": proposal_id,
                    "gesperrt_gegen_wiederholung": True,
                    "ticket": None,
                }

            if entscheidung not in ("approve", "edit"):
                grund = "decision muss 'approve', 'edit' oder 'reject' sein."
                return self._abweisen(
                    "decision.rejected_bad_request",
                    400,
                    rolle,
                    akteur_id,
                    {"proposal_id": proposal_id, "grund": grund},
                    now,
                    {"error": "bad_request", "grund": grund},
                )

            # Stufe-3-Pflichtnotiz direkt ueber rules.py pruefen (eine Wahrheit!)
            regel_check = pruefe_freigabe_entscheidung(int(prop["stufe"]), "freigegeben", notiz)
            notiz_fehler = pruefe_feldtext("notiz", notiz)  # Fremdprüfer 21.12.: keine unsichtbaren Zeichen in der Notiz
            if notiz_fehler:
                regel_check = {"erlaubt": False, "grund": notiz_fehler}
            if not regel_check["erlaubt"]:
                return self._abweisen(
                    "decision.note_required_blocked",
                    400,
                    rolle,
                    akteur_id,
                    {"proposal_id": proposal_id, "stufe": prop["stufe"], "grund": regel_check["grund"]},
                    now,
                    {"error": "note_required", "grund": regel_check["grund"]},
                )

            final_args = dict(original_args)
            wurde_editiert = False
            if entscheidung == "edit":
                edited_args = daten.get("edited_args")
                if not isinstance(edited_args, dict) or not edited_args:
                    grund = "Bei decision='edit' muss edited_args ein JSON-Objekt sein."
                    return self._abweisen(
                        "decision.rejected_bad_request",
                        400,
                        rolle,
                        akteur_id,
                        {"proposal_id": proposal_id, "grund": grund},
                        now,
                        {"error": "bad_request", "grund": grund},
                    )
                final_args.update(edited_args)
                try:
                    geprueft, schema_fehler = pruefe_werkzeug_args(prop["tool_name"], final_args)
                    if schema_fehler or geprueft is None:
                        raise ValueError(schema_fehler)
                    final_args = geprueft
                    ziel_fehler = pruefe_ziel(prop["mandant_id"], prop["tool_name"], final_args)
                    if ziel_fehler:
                        raise ValueError(f"Ziel nicht erlaubt: {ziel_fehler}")
                    erzeuge_payload_hash(prop["mandant_id"], prop["tool_name"], final_args)
                except ValueError as err:
                    grund = f"Ungültige edited_args: {err}"
                    return self._abweisen(
                        "decision.rejected_bad_request",
                        400,
                        rolle,
                        akteur_id,
                        {"proposal_id": proposal_id, "grund": grund},
                        now,
                        {"error": "bad_request", "grund": grund},
                    )
                wurde_editiert = True

            inhalt_fehler = pruefe_genaue_aenderung(prop["tool_name"], final_args, int(prop["stufe"]))
            if inhalt_fehler:  # Stufe 3 nur mit konkretem Inhalt
                return self._abweisen(
                    "decision.inhalt_fehlt", 400, rolle, akteur_id,
                    {"proposal_id": proposal_id, "stufe": prop["stufe"], "grund": inhalt_fehler}, now,
                    {"error": "inhalt_fehlt", "grund": inhalt_fehler},
                )

            campaign_id = str(final_args.get("campaign_id", "")).strip().lower()
            aktueller_zustand = self._lese_ziel_zustand_in_conn(conn, prop["mandant_id"], campaign_id)

            # Prueft State-Witness gegen gespeicherten Ausgangszustand (falls Zielsystem vor Reviewer-Klick geaendert wurde)
            if not wurde_editiert or campaign_id == str(original_args.get("campaign_id", "")).strip().lower():
                aktueller_witness = erzeuge_state_witness(aktueller_zustand)
                if not hmac.compare_digest(aktueller_witness, str(prop["state_witness_hash"])):
                    return self._abweisen(
                        "decision.precondition_failed",
                        409,
                        rolle,
                        akteur_id,
                        {"proposal_id": proposal_id, "grund": "Zielsystem wurde vor der Freigabe extern geändert."},
                        now,
                        {
                        "error": "agent.precondition_failed",
                        "grund": "Zielzustand hat sich seit dem Vorschlag geändert. Bitte Vorschlag mit aktuellen Zahlen neu einreichen.",
                    },
                    )

            # Bei Edit muessen Cooldown und validate_only erneut geprueft werden
            if wurde_editiert and prop["tool_name"] == "google_ads.set_budget":
                letzte_ts = aktueller_zustand.get("last_budget_change_at")
                stunden_her = ((now - int(letzte_ts)) / 3600.0) if letzte_ts is not None else None
                cooldown = pruefe_ads_budget_cooldown(stunden_her, mindest_stunden=12.0)
                if not cooldown["erlaubt"]:
                    return self._abweisen(
                        "decision.denied_ads_cooldown",
                        409,
                        rolle,
                        akteur_id,
                        {"proposal_id": proposal_id, "code": cooldown["code"], "grund": cooldown["grund"]},
                        now,
                        {"error": cooldown["code"], "grund": cooldown["grund"]},
                    )
                dry_run_edit = self._google_ads_validate_only(aktueller_zustand, final_args)
                dry_check_edit = pruefe_validate_only_ergebnis(dry_run_edit.get("validate_only_ok"), str(dry_run_edit.get("grund", "")))
                if not dry_check_edit["erlaubt"]:
                    return self._abweisen(
                        "decision.validate_only_failed",
                        400,
                        rolle,
                        akteur_id,
                        {"proposal_id": proposal_id, "code": dry_check_edit["code"], "grund": dry_check_edit["grund"]},
                        now,
                        {"error": dry_check_edit["code"], "grund": dry_check_edit["grund"]},
                    )

            ticket_ttl, ticket_ttl_fehler = _pruefe_ttl_sekunden(daten, "ticket_ttl_seconds", 300)
            if ticket_ttl_fehler or ticket_ttl is None:
                grund = ticket_ttl_fehler or "Ungültige ticket_ttl_seconds."
                return self._abweisen(
                    "decision.rejected_bad_request",
                    400,
                    rolle,
                    akteur_id,
                    {"proposal_id": proposal_id, "grund": grund},
                    now,
                    {"error": "bad_request", "grund": grund},
                )

            # Lücke 4 (21.12.): freigegeben wird nur die Karte, die der Reviewer gesehen hat. Das Gate baut sie aus eigenen
            # Daten neu und vergleicht den display_hash zeitkonstant, nach allen anderen Prüfungen. Weicht er ab, keine Freigabe (409).
            gezeigt = daten.get("display_hash")
            if not isinstance(gezeigt, str) or not gezeigt:
                grund = "display_hash fehlt. Freigeben geht nur mit dem Hash der angezeigten Karte."
                return self._abweisen(
                    "decision.display_hash_missing",
                    400,
                    rolle,
                    akteur_id,
                    {"proposal_id": proposal_id, "grund": grund},
                    now,
                    {"error": "display_hash_missing", "grund": grund},
                )
            display_hash = berechne_display_hash(prop["mandant_id"], prop["tool_name"], original_args,
                                                 json.loads(prop["validate_only_json"]))
            if not hmac.compare_digest(gezeigt.encode("utf-8"), display_hash.encode("utf-8")):
                grund = "Die Karte hat sich seit dem Anzeigen geändert. Bitte neu laden und erneut prüfen."
                return self._abweisen(
                    "decision.display_mismatch",
                    409,
                    rolle,
                    akteur_id,
                    {"proposal_id": proposal_id, "grund": grund},
                    now,
                    {"error": "display_mismatch", "grund": grund},
                )

            ticket = signiere_ticket(
                proposal_id=proposal_id,
                mandant_id=prop["mandant_id"],
                tool_name=prop["tool_name"],
                args=final_args,
                ziel_zustand_vorher=aktueller_zustand,
                freigegeben_von=akteur_id,
                idempotency_key=prop["idempotency_key"],
                display_hash=display_hash,
                secret=self.hmac_secret,
                gueltig_sekunden=ticket_ttl,
                jetzt_ts=now,
            )

            if conn.execute(
                "UPDATE proposals SET status = 'APPROVED' WHERE proposal_id = ? AND status = 'PENDING_APPROVAL'", (proposal_id,)
            ).rowcount != 1:
                # Zweiter paralleler Klick (zwei Tabs): sauber 409 mit Audit statt IntegrityError (Senior-Review W2)
                return self._abweisen(
                    "decision.already_decided",
                    409,
                    rolle,
                    akteur_id,
                    {"proposal_id": proposal_id, "grund": "Parallel bereits entschieden."},
                    now,
                    {"error": "already_decided", "grund": "Vorschlag wurde gerade parallel entschieden."},
                )
            # Sperre gegen den endgültigen Inhalt, in derselben Schreib-Transaktion wie der Statuswechsel (fail-closed, I3a und F5)
            final_hash = erzeuge_sperr_hash(prop["mandant_id"], prop["tool_name"], final_args)
            sperrgrund = self._sperrgrund_in_conn(conn, prop["mandant_id"], prop["vorschlag_id"], final_hash)
            if sperrgrund:
                conn.rollback()
                return self._abweisen(
                    "decision.denied_blocked",
                    403,
                    rolle,
                    akteur_id,
                    {"proposal_id": proposal_id, "vorschlag_id": prop["vorschlag_id"], "payload_hash": final_hash, "grund": sperrgrund},
                    now,
                    {"error": "content_blocked", "grund": sperrgrund},
                )
            conn.execute(
                """
                INSERT INTO approvals (proposal_id, status, entscheidung, notiz, final_args_json, ticket_json, decided_by, decided_at)
                VALUES (?, 'APPROVED', ?, ?, ?, ?, ?, ?)
                """,
                (
                    proposal_id,
                    "freigegeben_editiert" if wurde_editiert else "freigegeben",
                    notiz,
                    json.dumps(final_args),
                    json.dumps(ticket),
                    akteur_id,
                    now,
                ),
            )
            self._vormerken(  # F4: Eintrag in derselben Transaktion wie die Freigabe
                conn,
                event="decision.approved_with_edit" if wurde_editiert else "decision.approved",
                status_code=200,
                akteur_rolle=rolle,
                akteur_id=akteur_id,
                details={
                    "proposal_id": proposal_id,
                    "editiert": wurde_editiert,
                    "notiz": notiz,  # Fremdprüfer 21.12.: die Begründung liegt unter der HMAC-Kette
                    "payload_hash": ticket["payload_hash"],
                    "ticket_expires_at": ticket["ticket_expires_at"],
                },
                jetzt_ts=now,
            )

        self._leere_outbox()
        return 200, {
            "status": "APPROVED",
            "editiert": wurde_editiert,
            "final_args": final_args,
            "ticket": ticket,
        }

    def verwerfe_abgelaufene_freigaben(
        self,
        *,
        jetzt_ts: float | None = None,
        nur_id: str | None = None,
        sofort: bool = False,
        akteur: tuple[str, str] | None = None,
    ) -> list[str]:
        """Senior-Review R3: Freigaben, deren Ticket abgelaufen ist (oder die der Reviewer verwirft) und die nie ausgeführt wurden, auf EXPIRED setzen.

        Fund F2 (17.12.): verwirft ein Mensch (akteur gesetzt), steht er mit Grund "verworfen" im Protokoll, nicht system/gate."""
        now = int(time.time() if jetzt_ts is None else jetzt_ts)
        verworfen: list[str] = []
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT a.proposal_id, a.ticket_json FROM approvals a JOIN proposals p ON p.proposal_id = a.proposal_id "
                "WHERE a.status = 'APPROVED' AND p.status = 'APPROVED'"
            ).fetchall()
            for r in rows:
                try:
                    ablauf = int(json.loads(r["ticket_json"] or "{}").get("ticket_expires_at", 0))
                except (ValueError, TypeError):
                    ablauf = 0
                if nur_id is not None and r["proposal_id"] != nur_id:
                    continue
                if now <= ablauf and not sofort:
                    continue
                cur = conn.execute("UPDATE approvals SET status = 'EXPIRED' WHERE proposal_id = ? AND status = 'APPROVED'", (r["proposal_id"],))
                if cur.rowcount == 1:
                    conn.execute("UPDATE proposals SET status = 'EXPIRED' WHERE proposal_id = ? AND status = 'APPROVED'", (r["proposal_id"],))
                    verworfen.append(str(r["proposal_id"]))
                    self._vormerken(  # F4: Eintrag in derselben Transaktion wie das Verwerfen
                        conn,
                        event="approval.expired_unexecuted",
                        status_code=410,
                        akteur_rolle=akteur[0] if akteur else "system",
                        akteur_id=akteur[1] if akteur else "gate",
                        details={
                            "proposal_id": str(r["proposal_id"]),
                            "grund": "Vom Reviewer verworfen, nie ausgeführt. Bitte neu vorschlagen." if akteur
                            else "Freigabe nie ausgeführt, Ticket abgelaufen. Bitte neu vorschlagen.",
                        },
                        jetzt_ts=now,
                    )
        self._leere_outbox()
        return verworfen

    def fuehre_aus(
        self,
        token: str | None,
        daten: dict[str, Any],
        *,
        jetzt_ts: float | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """POST /v1/execute — Erzwingt Token-Auth, HMAC-Siegel, State-Witness und atomaren Einmal-Verbrauch."""
        akteur = self.identifiziere_akteur(token)
        now = int(time.time() if jetzt_ts is None else jetzt_ts)
        if not akteur:
            return self._abweisen(
                "execute.unauthorized",
                401,
                "unbekannt",
                "unbekannt",
                {"grund": "Ungültiges oder fehlendes API-Token bei /v1/execute."},
                now,
                {"error": "unauthorized", "grund": "Gültiges API-Token für /v1/execute erforderlich."},
            )

        rolle, akteur_id = akteur
        if akteur[0] != "executor":
            # Punkt 5 (20.12.): ein Agent mit einem durchgesickerten Ticket kommt hier nicht weiter.
            # Lücke 3 (21.12.): auch der Reviewer nicht. Ausführen darf nur der Worker mit eigenem Token (Rolle executor).
            # Das Ticket bleibt bei jeder Abweisung unverbraucht.
            return self._abweisen(
                "execute.forbidden_role",
                403,
                rolle,
                akteur_id,
                {"grund": "Nur die Rolle executor darf ausführen, auch mit gültigem Ticket weder Agent noch Reviewer."},
                now,
                {"error": "forbidden", "grund": "Ausführen nur mit Executor-Token."},
            )
        ticket = daten.get("ticket")
        mandant_id = str(daten.get("mandant_id", "")).strip().lower()
        tool_name = str(daten.get("tool_name", "")).strip().lower()
        raw_args = daten.get("args")

        if not ticket or not isinstance(raw_args, dict):
            return self._abweisen(
                "execute.blocked_no_ticket",
                403,
                rolle,
                akteur_id,
                {"mandant_id": mandant_id, "tool_name": tool_name, "grund": "Direkter Schreibversuch ohne Freigabe-Siegel."},
                now,
                {
                "error": "approval_required",
                "grund": "Schreibaufruf ohne gültiges HMAC-Freigabe-Siegel hart blockiert (403).",
            },
            )

        args = dict(raw_args)
        if "campaign_id" in args and isinstance(args["campaign_id"], str):
            args["campaign_id"] = args["campaign_id"].strip().lower()
        campaign_id = str(args.get("campaign_id", "")).strip().lower()

        # Eine einzige BEGIN-IMMEDIATE-Transaktion schliesst das TOCTOU-Fenster in der Demo (weil das Zielsystem in derselben SQLite-DB simuliert ist)
        conn = sqlite3.connect(self.db_pfad, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("BEGIN IMMEDIATE")
            # Not-Aus (21.12.): in derselben Transaktion wie der Ticket-Verbrauch geprüft, das Ticket bleibt unverbraucht
            stand = self._not_aus_in_conn(conn)
            if stand["aktiv"]:
                conn.execute("ROLLBACK")
                return self._not_aus_abweisung("execute.not_aus_aktiv", rolle, akteur_id, {"mandant_id": mandant_id}, now, stand)
            # Fremdprüfer 21.12.: ein Ticket von vor dem letzten Not-Aus gilt nicht mehr, auch nach dem Aufheben
            zuletzt = conn.execute("SELECT zuletzt_ausgeloest FROM not_aus WHERE id = 1").fetchone()
            freigegeben_am = ticket.get("approved_at") if isinstance(ticket, dict) else None
            if not isinstance(freigegeben_am, int):
                freigegeben_am = 0  # kein Zeitpunkt zählt als „vor dem Not-Aus“
            if zuletzt and zuletzt[0] is not None and isinstance(ticket, dict) and freigegeben_am <= int(zuletzt[0]):
                conn.execute("ROLLBACK")
                return self._abweisen(
                    "execute.ticket_vor_not_aus", 409, rolle, akteur_id,
                    {"mandant_id": mandant_id, "not_aus_ausgeloest": int(zuletzt[0])}, now,
                    {"error": "ticket_vor_not_aus", "grund": "Das Ticket stammt von vor dem letzten Not-Aus. Bitte neu freigeben."},
                )
            aktueller_zustand = self._lese_ziel_zustand_in_conn(conn, mandant_id, campaign_id)

            check = pruefe_ticket(
                ticket=ticket,
                laufzeit_mandant_id=mandant_id,
                laufzeit_tool_name=tool_name,
                laufzeit_args=args,
                aktueller_ziel_zustand=aktueller_zustand,
                secret=self.hmac_secret,
                jetzt_ts=now,
            )

            # Falls das Ticket nur am State-Witness scheitert, pruefen wir zuerst, ob es bereits verbraucht (Replay) wurde.
            if not check["gueltig"] and check["code"] == "agent.precondition_failed" and isinstance(ticket, dict):
                proposal_id_vorab = str(ticket.get("proposal_id", ""))
                vorher = conn.execute(
                    "SELECT status FROM approvals WHERE proposal_id = ?",
                    (proposal_id_vorab,),
                ).fetchone()
                if vorher and vorher["status"] == "CONSUMED":
                    conn.execute("ROLLBACK")
                    return self._abweisen(
                        "execute.blocked_replay",
                        409,
                        rolle,
                        akteur_id,
                        {"proposal_id": proposal_id_vorab, "grund": "Ticket wurde bereits verbraucht (Replay geblockt)."},
                        now,
                        {
                        "error": "replay_blocked",
                        "grund": "Freigabe-Ticket wurde bereits einmalig verbraucht (Replay geblockt).",
                    },
                    )

            if not check["gueltig"]:
                conn.execute("ROLLBACK")
                return self._abweisen(
                    f"execute.blocked_{check['code']}",
                    check["status_code"],
                    rolle,
                    akteur_id,
                    {
                        "proposal_id": ticket.get("proposal_id") if isinstance(ticket, dict) else None,
                        "code": check["code"],
                        "grund": check["grund"],
                    },
                    now,
                    {"error": check["code"], "grund": check["grund"]},
                )

            proposal_id = str(ticket["proposal_id"])
            # Sperre auch gegen ein schon ausgestelltes Ticket (I3b): wurde der Inhalt nach der Freigabe abgelehnt, wird nichts geschrieben
            vorschlag_zeile = conn.execute("SELECT vorschlag_id FROM proposals WHERE proposal_id = ?", (proposal_id,)).fetchone()
            ausfuehr_hash = erzeuge_sperr_hash(mandant_id, tool_name, args)
            sperrgrund = self._sperrgrund_in_conn(conn, mandant_id, str(vorschlag_zeile["vorschlag_id"]) if vorschlag_zeile else "", ausfuehr_hash)
            if sperrgrund:
                conn.execute("ROLLBACK")
                return self._abweisen(
                    "execute.blocked_content",
                    403,
                    rolle,
                    akteur_id,
                    {"proposal_id": proposal_id, "payload_hash": ausfuehr_hash, "grund": sperrgrund},
                    now,
                    {"error": "content_blocked", "grund": sperrgrund},
                )
            cursor = conn.execute(
                """
                UPDATE approvals
                SET status = 'CONSUMED', consumed_at = ?
                WHERE proposal_id = ? AND status = 'APPROVED'
                """,
                (now, proposal_id),
            )
            if cursor.rowcount != 1:
                conn.execute("ROLLBACK")
                return self._abweisen(
                    "execute.blocked_replay",
                    409,
                    rolle,
                    akteur_id,
                    {"proposal_id": proposal_id, "grund": "Ticket wurde bereits verbraucht (Replay geblockt)."},
                    now,
                    {
                    "error": "replay_blocked",
                    "grund": "Freigabe-Ticket wurde bereits einmalig verbraucht (Replay geblockt).",
                },
                )

            # Kein zweiter Aufruf mit gleichem Inhalt, solange ein anderer Vorgang dieses Inhalts unklar ist (gefunden von modell_gate.py,
            # I_UNKLAR: zwei Geschwister sind freigegeben, der erste wird OUTCOME_UNKNOWN, der zweite sendet sonst noch einmal)
            offen = self._offen_gleicher_inhalt(conn, mandant_id, tool_name, ausfuehr_hash, proposal_id)
            if offen is not None:
                conn.execute("ROLLBACK")
                return self._abweisen(
                    "execute.blocked_outcome_unknown",
                    409,
                    rolle,
                    akteur_id,
                    {"proposal_id": proposal_id, "offen": offen, "grund": "Gleicher Inhalt mit unklarem Ergebnis."},
                    now,
                    {"error": "ausfuehrung_unklar", "grund": f"Derselbe Inhalt ({offen}) hat ein unklares Ergebnis. Erst der Abgleich gibt den Weg frei."},
                )
            # OUTCOME_UNKNOWN (17.12.): das Ticket ist verbraucht, der Aufruf ist vermerkt, und erst nach diesem Commit
            # geht der Schreibaufruf raus. Ein zweiter Aufruf mit demselben Ticket ist damit ausgeschlossen (dispatches, PRIMARY KEY).
            conn.execute(
                "INSERT INTO dispatches (proposal_id, gesendet_at, zustand_vorher_json, final_args_json) VALUES (?, ?, ?, ?)",
                (proposal_id, now, json.dumps(aktueller_zustand), json.dumps(args)),
            )
            conn.execute("UPDATE proposals SET status = 'EXECUTING' WHERE proposal_id = ?", (proposal_id,))
            self._vormerken(
                conn,
                event="execute.dispatched",
                status_code=202,
                akteur_rolle=rolle,
                akteur_id=akteur_id,
                details={"proposal_id": proposal_id, "tool_name": tool_name, "payload_hash": erzeuge_payload_hash(mandant_id, tool_name, args)},
                jetzt_ts=now,
            )
            conn.execute("COMMIT")
        except Exception:
            if conn.in_transaction:  # Senior-Review k1: ROLLBACK ohne Transaktion verdeckt sonst den echten Fehler
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
        self._leere_outbox()

        # Genau ein Schreibaufruf. Kein stiller Neuversuch, egal was passiert.
        try:
            neuer_zustand = self.ziel_schreiben(
                mandant_id=mandant_id, tool_name=tool_name, args=args, campaign_id=campaign_id,
                zustand_vorher=aktueller_zustand, proposal_id=proposal_id, jetzt_ts=now,
            )
        except ZielAbgelehnt as err:
            self._setze_ergebnis(proposal_id, "FAILED_DEFINITE", "execute.failed_definite", 409, rolle, akteur_id,
                                 {"grund": f"Zielsystem hat abgelehnt, nichts geändert: {err}"}, now)
            return 409, {"error": "target_rejected", "status": "FAILED_DEFINITE", "proposal_id": proposal_id,
                         "grund": f"Zielsystem hat abgelehnt, nichts geändert: {err}. Korrektur braucht einen neuen Vorschlag."}
        except Exception as err:  # Zeitüberschreitung, Abbruch, 5xx, alles Unbekannte: fail-closed als OUTCOME_UNKNOWN
            self._setze_ergebnis(proposal_id, "OUTCOME_UNKNOWN", "execute.outcome_unknown", 504, rolle, akteur_id,
                                 {"grund": f"Ergebnis unbekannt ({type(err).__name__}). Kein Neuversuch, Lese-Abgleich folgt."}, now,
                                 unklar_seit=now)
            return 504, {"error": "outcome_unknown", "status": "OUTCOME_UNKNOWN", "proposal_id": proposal_id,
                         "grund": "Ob die Änderung angekommen ist, ist offen. Es gibt keinen Neuversuch. Der Lese-Abgleich klärt es."}

        self._setze_ergebnis(proposal_id, "EXECUTED", "execute.succeeded", 200, rolle, akteur_id, {
            "mandant_id": mandant_id,
            "tool_name": tool_name,
            "payload_hash": erzeuge_payload_hash(mandant_id, tool_name, args),
            "neuer_zustand": neuer_zustand,
        }, now)
        return 200, {
            "status": "EXECUTED",
            "proposal_id": proposal_id,
            "neuer_zustand": neuer_zustand,
            "ticket_verbraucht": True,
        }

    def _setze_ergebnis(self, proposal_id: str, status: str, event: str, code: int, rolle: str, akteur_id: str,
                        details: dict[str, Any], now: int, *, unklar_seit: int | None = None) -> None:
        """Ergebnis eines Aufrufs festhalten: Status und Protokoll in einer Transaktion (Outbox)."""
        with self._connect() as conn:
            conn.execute("UPDATE proposals SET status = ? WHERE proposal_id = ?", (status, proposal_id))
            if unklar_seit is not None:
                conn.execute("UPDATE dispatches SET unklar_seit = COALESCE(unklar_seit, ?) WHERE proposal_id = ?", (unklar_seit, proposal_id))
            self._vormerken(conn, event=event, status_code=code, akteur_rolle=rolle, akteur_id=akteur_id,
                            details={"proposal_id": proposal_id, **details}, jetzt_ts=now)
        self._leere_outbox()

    def _schreibe_simuliertes_ziel(self, *, mandant_id: str, tool_name: str, args: dict[str, Any], campaign_id: str,
                                   zustand_vorher: dict[str, Any], proposal_id: str, jetzt_ts: int) -> dict[str, Any]:
        """Der Schreibaufruf ans simulierte Zielsystem (eigene Transaktion, wie ein externer Aufruf).
        Hat sich das Ziel seit der Ticket-Prüfung geändert, lehnt es eindeutig ab (Senior-Review W4: fester Dispatcher)."""
        if tool_name not in ("google_ads.set_budget", "google_ads.pause_campaign"):
            return {"simuliert": False, "hinweis": "Für dieses Werkzeug gibt es kein simuliertes Zielsystem. Nur protokolliert."}
        conn = sqlite3.connect(self.db_pfad, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("BEGIN IMMEDIATE")
            jetzt = self._lese_ziel_zustand_in_conn(conn, mandant_id, campaign_id)
            if erzeuge_state_witness(jetzt) != erzeuge_state_witness(zustand_vorher):
                conn.execute("ROLLBACK")
                raise ZielAbgelehnt("Zielzustand hat sich seit der Prüfung geändert")
            neuer_zustand = dict(jetzt)
            if tool_name == "google_ads.set_budget":
                neuer_zustand["daily_budget_eur"] = int(args["daily_budget_eur"])
                neuer_zustand["last_budget_change_at"] = jetzt_ts
                if neuer_zustand.get("campaign_status") == "NEW":
                    neuer_zustand["campaign_status"] = "PAUSED"
            else:
                neuer_zustand["campaign_status"] = "PAUSED"
            conn.execute(
                """
                INSERT INTO target_state (resource_key, mandant_id, state_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(resource_key) DO UPDATE SET state_json = excluded.state_json, updated_at = excluded.updated_at
                """,
                (f"{mandant_id}:{campaign_id}", mandant_id, json.dumps(neuer_zustand), jetzt_ts),
            )
            conn.execute("COMMIT")
            return neuer_zustand
        finally:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            conn.close()

    def gleiche_ab(self, token: str | None, proposal_id: str, *, jetzt_ts: float | None = None) -> tuple[int, dict[str, Any]]:
        """POST /v1/reconcile: reiner Lese-Abgleich eines Vorgangs in OUTCOME_UNKNOWN. Nur Reviewer. Schreibt nie ans Ziel."""
        akteur = self.identifiziere_akteur(token)
        now = int(time.time() if jetzt_ts is None else jetzt_ts)
        if not _PROPOSAL_ID.fullmatch(proposal_id or ""):  # Review 20.12.: keine fremden Riesen-IDs ins Protokoll
            return 400, {"error": "bad_request", "grund": "proposal_id hat kein gültiges Format."}
        if not akteur or akteur[0] != "reviewer":
            return self._abweisen(
                "execute.reconcile_unauthorized" if not akteur else "execute.reconcile_forbidden",
                403 if akteur else 401,
                akteur[0] if akteur else "unbekannt",
                akteur[1] if akteur else "unbekannt",
                {"proposal_id": proposal_id, "grund": "Abgleich nur mit Reviewer-Token."},
                now,
                {"error": "forbidden", "grund": "Abgleich nur mit Reviewer-Token."},
            )
        return self._gleiche_ab(proposal_id, akteur, now)

    def _nicht_unklar(self, proposal_id: str, akteur: tuple[str, str], now: int, grund: str) -> tuple[int, dict[str, Any]]:
        """409 not_unknown, jetzt mit Protokoll-Eintrag (Punkt 7): auch ein abgewiesener Abgleich steht im Audit."""
        return self._abweisen(
            "execute.reconcile_not_unknown",
            409,
            akteur[0],
            akteur[1],
            {"proposal_id": proposal_id, "grund": grund},
            now,
            {"error": "not_unknown", "grund": grund},
        )

    @staticmethod
    def _lies_abgleich(tool: str, args: dict[str, Any], vorher: dict[str, Any], jetzt: dict[str, Any]) -> str:
        """Was der Lese-Abgleich im Ziel sieht: angekommen, unveraendert oder unklar."""
        if ((tool == "google_ads.set_budget" and jetzt.get("daily_budget_eur") == int(args.get("daily_budget_eur", -1))
             and erzeuge_state_witness(jetzt) != erzeuge_state_witness(vorher))
                or (tool == "google_ads.pause_campaign" and jetzt.get("campaign_status") == "PAUSED"
                    and vorher.get("campaign_status") != "PAUSED")):
            return "angekommen"
        if tool in ("google_ads.set_budget", "google_ads.pause_campaign") and erzeuge_state_witness(jetzt) == erzeuge_state_witness(vorher):
            return "unveraendert"
        return "unklar"

    def _gleiche_ab(self, proposal_id: str, akteur: tuple[str, str], now: int) -> tuple[int, dict[str, Any]]:
        with self._connect() as conn:
            prop = conn.execute("SELECT * FROM proposals WHERE proposal_id = ?", (proposal_id,)).fetchone()
            d = conn.execute("SELECT * FROM dispatches WHERE proposal_id = ?", (proposal_id,)).fetchone()
            if not prop or not d or prop["status"] != "OUTCOME_UNKNOWN":
                return self._nicht_unklar(proposal_id, akteur, now, "Nur ein Vorgang in OUTCOME_UNKNOWN wird abgeglichen.")
            args = json.loads(d["final_args_json"])
            vorher = json.loads(d["zustand_vorher_json"])
            jetzt = self._lese_ziel_zustand_in_conn(conn, prop["mandant_id"], str(args.get("campaign_id", "")))
        befund = self._lies_abgleich(prop["tool_name"], args, vorher, jetzt)
        if befund == "angekommen":
            status, event, grund = "RECONCILED_OK", "execute.reconciled_ok", "Lese-Abgleich: die Änderung ist im Ziel."
        elif befund == "unveraendert":
            status, event, grund = ("RECONCILED_NOT_EXECUTED", "execute.reconciled_not_executed",
                                    "Lese-Abgleich: das Ziel ist unverändert. Ein neuer Vorschlag mit neuem Ticket ist erlaubt.")
        elif now - int(d["unklar_seit"] or d["gesendet_at"]) > UNKNOWN_FRIST_SEK:
            status, event, grund = "ESCALATED_MANUAL", "execute.escalated_manual", "Lese-Abgleich unklar und Frist vorbei: ein Mensch klärt es."
        else:
            return 202, {"status": "OUTCOME_UNKNOWN", "proposal_id": proposal_id, "grund": "Lese-Abgleich noch unklar, kein Schreibaufruf."}
        with self._connect() as conn:
            if conn.execute("UPDATE proposals SET status = ? WHERE proposal_id = ? AND status = 'OUTCOME_UNKNOWN'",
                            (status, proposal_id)).rowcount != 1:
                conn.rollback()
                return self._nicht_unklar(proposal_id, akteur, now, "Vorgang wurde parallel abgeglichen.")
            self._vormerken(conn, event=event, status_code=200, akteur_rolle=akteur[0], akteur_id=akteur[1],
                            details={"proposal_id": proposal_id, "grund": grund, "ziel_jetzt": jetzt}, jetzt_ts=now)
        self._leere_outbox()
        return 200, {"status": status, "proposal_id": proposal_id, "grund": grund}

    def klaere_manuell(self, token: str | None, proposal_id: str, ergebnis: str, notiz: str, *,
                       jetzt_ts: float | None = None) -> tuple[int, dict[str, Any]]:
        """POST /v1/resolve (Punkt 7): ein Mensch klärt einen Vorgang in ESCALATED_MANUAL. Nur Reviewer, mit Begründung.

        ergebnis "angekommen" ergibt RECONCILED_OK, "nicht_ausgefuehrt" ergibt RECONCILED_NOT_EXECUTED. Zeigt der Lese-Abgleich
        jetzt eindeutig das Gegenteil, wird die Klärung abgelehnt (409). Schreibt nie ans Ziel."""
        akteur = self.identifiziere_akteur(token)
        now = int(time.time() if jetzt_ts is None else jetzt_ts)
        if not _PROPOSAL_ID.fullmatch(proposal_id or ""):  # Review 20.12.: keine fremden Riesen-IDs ins Protokoll
            return 400, {"error": "bad_request", "grund": "proposal_id hat kein gültiges Format."}
        if not akteur or akteur[0] != "reviewer":
            return self._abweisen(
                "execute.resolve_unauthorized" if not akteur else "execute.resolve_forbidden",
                403 if akteur else 401,
                akteur[0] if akteur else "unbekannt",
                akteur[1] if akteur else "unbekannt",
                {"proposal_id": proposal_id, "grund": "Klären nur mit Reviewer-Token."},
                now,
                {"error": "forbidden", "grund": "Klären nur mit Reviewer-Token."},
            )
        ziel_status = {"angekommen": "RECONCILED_OK", "nicht_ausgefuehrt": "RECONCILED_NOT_EXECUTED"}.get(ergebnis.strip().lower())
        notiz = notiz.strip()
        notiz_fehler = pruefe_feldtext("notiz", notiz) or pruefe_begruendung(notiz)
        if ziel_status is None or notiz_fehler:
            grund = notiz_fehler or "ergebnis muss 'angekommen' oder 'nicht_ausgefuehrt' sein, notiz mindestens 5 Zeichen."
            return self._abweisen(
                "execute.resolve_bad_request",
                400,
                akteur[0],
                akteur[1],
                {"proposal_id": proposal_id, "grund": grund},
                now,
                {"error": "bad_request", "grund": grund},
            )
        with self._connect() as conn:
            prop = conn.execute("SELECT * FROM proposals WHERE proposal_id = ?", (proposal_id,)).fetchone()
            d = conn.execute("SELECT * FROM dispatches WHERE proposal_id = ?", (proposal_id,)).fetchone()
            if not prop or not d or prop["status"] != "ESCALATED_MANUAL":
                grund = "Nur ein Vorgang in ESCALATED_MANUAL wird von Hand geklärt."
                return self._abweisen(
                    "execute.resolve_not_escalated",
                    409,
                    akteur[0],
                    akteur[1],
                    {"proposal_id": proposal_id, "grund": grund},
                    now,
                    {"error": "not_escalated", "grund": grund},
                )
            args = json.loads(d["final_args_json"])
            vorher = json.loads(d["zustand_vorher_json"])
            jetzt = self._lese_ziel_zustand_in_conn(conn, prop["mandant_id"], str(args.get("campaign_id", "")))
            befund = self._lies_abgleich(prop["tool_name"], args, vorher, jetzt)
            widerspruch = (befund == "angekommen" and ziel_status != "RECONCILED_OK") or (
                befund == "unveraendert" and ziel_status != "RECONCILED_NOT_EXECUTED")
            if widerspruch:
                grund = f"Der Lese-Abgleich zeigt jetzt eindeutig '{befund}'. Die Klärung '{ergebnis}' widerspricht dem."
                return self._abweisen(
                    "execute.resolve_contradiction",
                    409,
                    akteur[0],
                    akteur[1],
                    {"proposal_id": proposal_id, "grund": grund, "ziel_jetzt": jetzt},
                    now,
                    {"error": "widerspruch", "grund": grund},
                )
            if conn.execute("UPDATE proposals SET status = ? WHERE proposal_id = ? AND status = 'ESCALATED_MANUAL'",
                            (ziel_status, proposal_id)).rowcount != 1:
                conn.rollback()
                return 409, {"error": "not_escalated", "grund": "Vorgang wurde parallel geklärt."}
            self._vormerken(conn, event="execute.resolved_manual", status_code=200, akteur_rolle=akteur[0], akteur_id=akteur[1],
                            details={"proposal_id": proposal_id, "ergebnis": ergebnis.strip().lower(), "status": ziel_status,
                                     "notiz": notiz, "befund_abgleich": befund, "ziel_jetzt": jetzt}, jetzt_ts=now)
        self._leere_outbox()
        return 200, {"status": ziel_status, "proposal_id": proposal_id, "grund": "Von Hand geklärt und protokolliert."}

    def _raeume_nach_neustart(self) -> None:
        """Lief beim Absturz ein Aufruf (EXECUTING), ist sein Ergebnis unbekannt. Danach je Vorgang ein Lese-Abgleich."""
        now = int(time.time())
        with self._connect() as conn:
            laufend = [r["proposal_id"] for r in conn.execute("SELECT proposal_id FROM proposals WHERE status = 'EXECUTING'").fetchall()]
            for pid in laufend:
                conn.execute("UPDATE proposals SET status = 'OUTCOME_UNKNOWN' WHERE proposal_id = ? AND status = 'EXECUTING'", (pid,))
                conn.execute("UPDATE dispatches SET unklar_seit = COALESCE(unklar_seit, ?) WHERE proposal_id = ?", (now, pid))
                self._vormerken(conn, event="execute.outcome_unknown", status_code=504, akteur_rolle="system", akteur_id="gate",
                                details={"proposal_id": pid, "grund": "Neustart während des Aufrufs. Kein Neuversuch, Lese-Abgleich folgt."},
                                jetzt_ts=now)
            offen = [r["proposal_id"] for r in conn.execute("SELECT proposal_id FROM proposals WHERE status = 'OUTCOME_UNKNOWN'").fetchall()]
        self._leere_outbox()
        for pid in offen:
            self._gleiche_ab(pid, ("system", "gate"), now)
