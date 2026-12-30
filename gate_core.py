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
import secrets
import sqlite3
import sys
import tempfile
import threading
import time
import uuid
import weakref
from pathlib import Path
from typing import Any, Callable, Iterator

from handoff import erzeuge_payload_hash, erzeuge_sha256_hash, erzeuge_state_witness, pruefe_ticket, signiere_ticket
from protokoll import DEMO_AUDIT_SECRET, Protokoll
from rules import (
    FLIESSTEXT_FELDER,
    OHNE_QUELLE,
    WERKZEUGE_MIT_ZIEL,
    abgeschrieben,
    lies_anfrage,
    pruefe_vorgang,
    pruefe_werkzeug_args,
    stufe_heute,
    _normalisiere_texte,
    baue_pruefstand,
    baue_text_pruefstand,
    pruefe_text_behauptungen,
    pruefe_behauptungen_form,
    pruefe_risikofaktoren_form,
    sperr_ziel,
    ziel_einer_aktion,
    widerlegte,
    berechne_display_hash,
    erzeuge_sperr_hash,
    gleiche_kennung,
    pruefe_feldtext,
    bestimme_server_risikofaktoren,
    bewerte_observe_status,
    bewerte_risiko,
    darf_inhalt_vorgeschlagen_werden,
    darf_vorgeschlagen_werden,
    pruefe_ads_budget_cooldown,
    baue_karte,
    pruefe_begruendung,
    pruefe_mandanten_allowlist,
    pruefe_validate_only_ergebnis,
)

DEMO_AGENT_TOKEN = "demo-agent-readonly-token-01"
DEMO_REVIEWER_TOKEN = "demo-reviewer-approver-token-99"
# Lücke 3 (21.12.): eigene Rolle zum Ausführen. Wer freigibt, löst das Ticket nicht selbst ein.
DEMO_EXECUTOR_TOKEN = "demo-executor-worker-token-77"
DEMO_HMAC_SECRET = "demo-server-only-hmac-secret-key-2026"
AGENT_NAME, REVIEWER_NAME, EXECUTOR_NAME = "ad-ops-agent", "account-team@agentur.example", "ausfuehr-worker"  # zu den drei Token oben
DEFAULT_ERLAUBTE_MANDANTEN = ("alpenblick-hotel", "bergwerk-sport")
MIN_TTL_SEKUNDEN = 60
MAX_TTL_SEKUNDEN = 86_400
# OUTCOME_UNKNOWN (17.12.): so lange darf ein Vorgang ohne klares Ergebnis stehen. Danach geht er an einen Menschen.
# 15 Minuten, weil ein Lese-Abgleich bei Google Ads Sekunden braucht und ein Budget, dessen Stand niemand kennt, nicht stundenlang offen sein soll.
UNKNOWN_FRIST_SEK = 900
# Technik-Prüfer (26.12.): so lange nach einem unklaren Aufruf schließt der Lese-Abgleich nicht auf „nicht ausgeführt“.
# 2 Minuten, weil ein Aufruf ohne Antwort noch unterwegs sein kann: doppelt so lange, wie der Worker selbst wartet (60 Sekunden).
ABGLEICH_MINDESTWARTE_SEK = 120
PROPOSAL_ID = re.compile(r"[a-zA-Z0-9_-]{1,64}")  # auch der Server prüft damit
# Fund E (21.12.): vorschlag_id und idempotency_key nur druckbares ASCII, höchstens 200 Zeichen. Seit 30.12. ohne Leerzeichen,
# sonst wären „budget 1“ und „budget  1“ zwei IDs, die auf der Seite gleich aussehen.
_KENNUNG_ANFRAGE = re.compile(r"[\x21-\x7e]{1,200}")
# 24.12.: ein unbekanntes Feld wird abgewiesen statt still ignoriert, sonst hält der Agent eine Angabe für geprüft
PROPOSAL_FELDER = frozenset({"mandant_id", "tool_name", "args", "vorschlag_id", "idempotency_key", "risiko_faktoren",
                             "proposal_ttl_seconds", "behauptungen", "begruendung"})
ENTSCHEID_FELDER = frozenset({"decision", "notiz", "display_hash", "edited_args", "reichweite", "ticket_ttl_seconds"})
AUSFUEHR_FELDER = frozenset({"mandant_id", "tool_name", "args", "ticket"})
# Freigaben, aus denen (noch) keine Abweichung folgt: läuft noch, nie ausgeführt oder angekommen. Alles andere ist eine.
_OHNE_ABWEICHUNG = frozenset({"APPROVED", "EXPIRED", "EXECUTING", "EXECUTED", "LOGGED_ONLY", "RECONCILED_OK"})
# Rückblick (27.12.): ein Pflichtgrund hilft erst, wenn ihn später jemand liest.
RUECKBLICK_NACH_SEK = 7 * 86_400  # so lange nach dem Ja steht der eigene Grund neben dem, was heute im Ziel steht
RUECKBLICK_PAUSE_SEK = 86_400  # höchstens einer am Tag. Kämen alle auf einmal, würde auch das nur weggeklickt.
GRUND_URTEILE = {"grund_stimmte": 1, "grund_stimmte_nicht": 0}
# Diese und die anderen Grenzen stehen auch in Texten. Nach dem Ändern zeigt „python testlauf.py --zahlen“ die bekannten Zeilen, die noch die alte Zahl nennen.
PROBELAUF_FAELLE = 20  # Lücke 3 (24.12.): so viele fehlerfreie Fälle mit verschiedenem Inhalt, bevor ein Mensch Stufe 1 einschalten darf
STICHPROBE_BLOCK = 10  # 25.12.: aus so vielen allein gelaufenen Fällen geht genau einer an einen Menschen zum Nachsehen


def _id_sperrschluessel(mandant_id: str, vorschlag_id: str) -> str:
    """Wann zwei IDs dieselbe sind, entscheidet nur diese Funktion. Groß und Klein zählen gleich (30.12.), und eine gesperrte vorschlag_id
    gilt nur im eigenen Mandanten (Fund G, 21.12.). Der Inhalts-Hash trägt den Mandanten schon."""
    return f"{mandant_id}\x1f{gleiche_kennung(vorschlag_id)}"


def _bereich(daten: dict[str, Any]) -> tuple[str, str]:
    """Mandant und Werkzeug aus einer Anfrage, an jedem Eingang in derselben Schreibweise (Fund 3, 24.12.)."""
    return daten.get("mandant_id", "").strip().lower(), daten.get("tool_name", "").strip().lower()


def _uhr(jetzt_ts: float | None) -> int:
    """Nach einem BEGIN IMMEDIATE noch einmal fragen (30.12.): Das Warten auf die Datenbank dauert bis zu zehn Sekunden, und solange läuft eine Frist weiter."""
    return int(time.time() if jetzt_ts is None else jetzt_ts)


def _agent_schluessel(agent_id: str, idempotency_key: str) -> str:
    """Fund 10 (24.12.): ein idempotency_key gilt nur für den Agenten, der ihn geschickt hat. Sonst bekäme ein anderer
    dessen Vorschlag zurück. Das Trennzeichen kann in der Anfrage nicht vorkommen (_KENNUNG_ANFRAGE)."""
    return f"{agent_id}\x1f{idempotency_key}"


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


class GleicheKarte(Exception):
    """Ohne eigenen Schlüssel eingereicht, und genau diese Karte wartet schon."""

    def __init__(self, proposal_id: str, proposal_expires_at: int) -> None:
        super().__init__(proposal_id)
        self.proposal_id, self.proposal_expires_at = proposal_id, proposal_expires_at


class DatenBelegt(RuntimeError):
    """In diesem Datenordner arbeitet schon ein anderes Gate."""


class SpaetesErgebnis(RuntimeError):
    """Der Vorgang war schon entschieden, als sein Ergebnis kam. Der Status bleibt, das Ergebnis steht im Protokoll."""


class DatenSperre:
    """Ein Datenordner gehört genau einem Prozess (Technik-Prüfer, 26.12.). Ein zweiter hielte laufende Aufrufe für abgebrochen und
    zerbräche die Audit-Kette. Das Betriebssystem hält die Sperre: Stirbt der Prozess, ist sie weg, auch wenn die Datei liegen bleibt.
    Im selben Prozess teilen sich mehrere Gates die Sperre. Sie endet mit dem letzten von ihnen."""

    _offen: weakref.WeakValueDictionary[str, DatenSperre] = weakref.WeakValueDictionary()
    _schloss = threading.RLock()

    def __init__(self, pfad: Path, ordner: Path) -> None:
        self._fd = os.open(pfad, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self._fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as err:
            os.close(self._fd)
            raise DatenBelegt(f"In {ordner} läuft schon ein Gate. Beende es, oder nimm mit GATE_DATEN einen anderen Ordner.") from err
        weakref.finalize(self, os.close, self._fd)

    @staticmethod
    def pfad(ordner: Path) -> Path:
        if os.name == "nt":  # Windows löscht keinen Ordner mit offener Datei. Dort liegt die Sperre im Temp-Ordner des Benutzers.
            return Path(tempfile.gettempdir()) / f"gate-{hashlib.sha256(os.path.normcase(ordner.resolve()).encode()).hexdigest()[:24]}.sperre"
        return ordner.resolve() / "gate.sperre"

    @classmethod
    def fuer(cls, ordner: Path) -> DatenSperre:
        ordner.mkdir(parents=True, exist_ok=True)
        pfad = cls.pfad(ordner)
        with cls._schloss:
            sperre = cls._offen.get(str(pfad))
            if sperre is None:
                sperre = cls._offen[str(pfad)] = cls(pfad, ordner)
            return sperre


class ZielUnklar(Exception):
    """Zeitüberschreitung, Verbindungsabbruch oder 5xx: ob die Änderung angekommen ist, ist offen."""


def anzeige_status(gespeichert: str, proposal_expires_at: int, jetzt: int, ticket_json: str | None) -> str:
    """Nach Fristablauf heißt ein offener Vorschlag EXPIRED, ebenso eine Freigabe mit abgelaufenem Ticket.
    Nur Anzeige, kein Schreiben. In der Datenbank räumt verwerfe_abgelaufene_freigaben auf."""
    if gespeichert == "PENDING_APPROVAL" and jetzt > int(proposal_expires_at):
        return "EXPIRED"
    if gespeichert == "APPROVED" and jetzt > int(json.loads(ticket_json or "{}").get("ticket_expires_at", 0)):
        return "EXPIRED"
    return gespeichert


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


def _rueckblick_budget(args: dict[str, Any], vorher: dict[str, Any], heute: dict[str, Any]) -> tuple[str, str]:
    neu = args["daily_budget_eur"]
    return (f"Budget {neu} EUR" if vorher.get("campaign_status") == "NEW" else f"Budget {vorher['daily_budget_eur']} EUR auf {neu} EUR",
            f"{heute['daily_budget_eur']} EUR, {'unverändert' if heute['daily_budget_eur'] == neu else 'inzwischen geändert'}")


# Was im Rückblick steht: was freigegeben wurde und was heute im Ziel steht. Jedes Werkzeug mit Zielsystem hat seinen eigenen Satz (30.12.).
# Vorher hieß jedes neue Werkzeug dort „Kampagne pausieren“. Fehlt der Satz, startet das Gate nicht.
RUECKBLICK_TEXT: dict[str, Callable[[dict[str, Any], dict[str, Any], dict[str, Any]], tuple[str, str]]] = {
    "google_ads.set_budget": _rueckblick_budget,
    "google_ads.pause_campaign": lambda args, vorher, heute: (
        "Kampagne pausieren", "pausiert, unverändert" if heute["campaign_status"] == "PAUSED" else "läuft wieder"),
}
if set(RUECKBLICK_TEXT) != set(WERKZEUGE_MIT_ZIEL):  # echtes raise, gilt auch unter python -O
    raise RuntimeError("Jedes Werkzeug in WERKZEUGE_MIT_ZIEL braucht seinen Satz in RUECKBLICK_TEXT.")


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
        weitere_reviewer_tokens: dict[str, str] | None = None,
        lies_fliesstext: Callable[[str, str], dict[str, Any]] | None = None,
    ) -> None:
        self.db_pfad = Path(db_pfad)
        self.audit_pfad = Path(audit_pfad)
        self.agent_token = agent_token
        self.reviewer_token = reviewer_token
        self.executor_token = executor_token
        self.weitere_agent_tokens = dict(weitere_agent_tokens or {})  # Token -> Agent-Kennung (Lücke 1)
        self.weitere_reviewer_tokens = dict(weitere_reviewer_tokens or {})  # Token -> Person (Alltag 1)
        self._pruefe_tokens()
        self.hmac_secret = hmac_secret
        self._sperre = DatenSperre.fuer(self.db_pfad.parent)  # vor allem anderen: erst wenn der Ordner uns gehört, wird aufgeräumt
        self.protokoll = Protokoll(self.audit_pfad, audit_secret)
        self.erlaubte_mandanten = erlaubte_mandanten
        # 24.12.: FliesstextPruefer.lies oder nichts. Ohne Modell steht „Fließtext nicht geprüft“ auf der Karte.
        self.lies_fliesstext = lies_fliesstext or (lambda _text, _agent: {"grund": "Es ist kein Modell eingeschaltet.", "behauptungen": []})
        self._outbox_lock = threading.Lock()
        self._zaehler = threading.local()  # wie oft dieser Thread etwas ins Protokoll gab, auch wenn die Drosselung es nur gezählt hat
        self._nie_gesendet: set[str] = set()  # hier steht fest, dass kein Aufruf rausging, es ließ sich nur noch nicht speichern
        self._laeuft: set[str] = set()  # Schreibaufrufe, die dieser Prozess gerade macht. EXECUTING ohne Eintrag hier ist verwaist.
        self.zufall = secrets.randbelow  # zieht die Stichprobe, nicht vorhersagbar. Austauschbar für Tests.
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
                    proposal_expires_at INTEGER NOT NULL,
                    auto_nr INTEGER,
                    stichprobe INTEGER,
                    gesehen_am INTEGER,
                    wartet_auf_stichprobe INTEGER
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
                    consumed_at INTEGER,
                    aufgehoben_am INTEGER,
                    vor_not_aus INTEGER,
                    grund_gesehen_am INTEGER,
                    grund_stimmte INTEGER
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
                    unklar_seit INTEGER,
                    ohne_ziel INTEGER
                );

                CREATE TABLE IF NOT EXISTS not_aus (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    aktiv INTEGER NOT NULL,
                    grund TEXT NOT NULL,
                    seit INTEGER NOT NULL,
                    von TEXT NOT NULL
                );

                -- 24.12.: ein Nein, das auf Wunsch des Menschen für das ganze Ziel gilt, je Werkzeug, bis er es aufhebt
                CREATE TABLE IF NOT EXISTS blocked_targets (
                    mandant_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    ziel TEXT NOT NULL,
                    notiz TEXT NOT NULL,
                    von TEXT NOT NULL,
                    seit INTEGER NOT NULL,
                    PRIMARY KEY (mandant_id, tool_name, ziel)
                );

                -- Lücke 3 (24.12.): Stufe 1 gilt nur, wo ein Mensch sie nach dem Probelauf eingeschaltet hat.
                CREATE TABLE IF NOT EXISTS stufe1_regeln (
                    mandant_id TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    aktiv INTEGER NOT NULL,
                    seit INTEGER NOT NULL,
                    von TEXT NOT NULL,
                    grund TEXT NOT NULL,
                    bekannt_json TEXT NOT NULL,
                    PRIMARY KEY (mandant_id, agent_id, tool_name)
                );

                -- Scheibe 3 (24.12.): jeder Aufruf eines Modells, für die Zeile „KI“ in /live. Dasselbe steht im Protokoll.
                CREATE TABLE IF NOT EXISTS ki_aufrufe (
                    aufruf_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts INTEGER NOT NULL,
                    agent_id TEXT NOT NULL,
                    vorschlag_id TEXT NOT NULL,
                    modell TEXT,
                    ergebnis TEXT NOT NULL,
                    eingabe_token INTEGER,
                    ausgabe_token INTEGER,
                    dauer_ms INTEGER NOT NULL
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
            # Datenbanken des öffentlichen Stands vom 21.12. kennen diese Spalten noch nicht. auto_nr bleibt bei alten Fällen leer, der erste Block beginnt danach.
            for tabelle, spalte in (("proposals", "auto_nr"), ("proposals", "stichprobe"), ("proposals", "gesehen_am"), ("proposals", "wartet_auf_stichprobe"),
                                    ("dispatches", "ohne_ziel"), ("approvals", "aufgehoben_am"), ("approvals", "vor_not_aus"),
                                    ("approvals", "grund_gesehen_am"), ("approvals", "grund_stimmte")):
                if spalte not in {r[1] for r in conn.execute(f"PRAGMA table_info({tabelle})")}:
                    conn.execute(f"ALTER TABLE {tabelle} ADD COLUMN {spalte} INTEGER")
                    if spalte == "vor_not_aus":  # Gab es je einen Not-Aus, gilt im Zweifel kein offenes Ticket mehr
                        conn.execute("UPDATE approvals SET vor_not_aus = 1 WHERE status = 'APPROVED' AND EXISTS (SELECT 1 FROM not_aus)")
            # Eine Sperre von vor dem 30.12. nennt ID und Ziel in der alten Form. Sie zieht hier in die neue um und bleibt bestehen.
            for (alt,) in conn.execute("SELECT vorschlag_id FROM blocked_ids").fetchall():
                mandant, trenner, vorschlag = alt.partition("\x1f")
                if trenner and (neu := _id_sperrschluessel(mandant, vorschlag)) != alt:
                    conn.execute("UPDATE OR REPLACE blocked_ids SET vorschlag_id = ? WHERE vorschlag_id = ?", (neu, alt))
            for r in conn.execute("SELECT rowid, ziel FROM blocked_targets").fetchall():
                if (neu := gleiche_kennung(r["ziel"])) not in ("", r["ziel"]):
                    conn.execute("UPDATE OR REPLACE blocked_targets SET ziel = ? WHERE rowid = ?", (neu, r["rowid"]))
            # Ändert sich sperr_form oder das Schema, trägt eine alte Ablehnung noch die alte Form. Hier bekommt sie die neue dazu, über denselben
            # Weg wie ein neuer Vorschlag. Besteht der alte Inhalt das Schema nicht mehr, kann ihn auch niemand mehr vorschlagen.
            for r in conn.execute("SELECT p.mandant_id, p.tool_name, p.args_json, p.vorschlag_id, a.notiz, a.decided_at FROM proposals p "
                                  "JOIN approvals a ON a.proposal_id = p.proposal_id WHERE p.status = 'REJECTED' AND a.aufgehoben_am IS NULL").fetchall():
                roh = json.loads(r["args_json"])
                try:
                    neu = erzeuge_sperr_hash(r["mandant_id"], r["tool_name"], pruefe_werkzeug_args(r["tool_name"], roh)[0] or roh)
                except ValueError:  # etwa eine Kommazahl, die es bis zum 15.12. gab
                    continue
                conn.execute("INSERT OR IGNORE INTO blocked_hashes (payload_hash, vorschlag_id, grund, blocked_at) VALUES (?, ?, ?, ?)",
                             (neu, r["vorschlag_id"], r["notiz"], r["decided_at"]))

    def _abweisen(self, event: str, status_code: int, akteur_rolle: str, akteur_id: str,
                  details: dict[str, Any], jetzt_ts: float | None, antwort: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """Schreibt die Audit-Zeile und gibt Status und Antwort zurück (eine Stelle statt vieler gleicher Blöcke)."""
        self._log_audit(event=event, status_code=status_code, akteur_rolle=akteur_rolle,
                        akteur_id=akteur_id, details=details, jetzt_ts=jetzt_ts)
        return status_code, antwort

    def _log_audit(self, **eintrag: Any) -> None:
        if "outbox_id" not in eintrag["details"]:  # die Outbox kann den Eintrag eines anderen Threads nachtragen
            self._zaehler.stand = self.eintraege_dieses_threads() + 1
        self.protokoll.schreibe(**eintrag)

    def eintraege_dieses_threads(self) -> int:
        return getattr(self._zaehler, "stand", 0)

    def pruefe_audit_kette(self) -> dict[str, Any]:
        return self.protokoll.pruefe()

    def lese_audit_log(self) -> list[dict[str, Any]]:
        return self.protokoll.lese()

    def _pruefe_tokens(self) -> None:
        """Ein Token gehört zu genau einer Rolle und einem Menschen, und ein Name zu genau einem Token (30.12.). Sonst könnte ein Agent sich selbst
        freigeben, oder im Protokoll stünde bei zweien dieselbe Person. Der Start scheitert laut."""
        weitere = [*self.weitere_agent_tokens.items(), *self.weitere_reviewer_tokens.items()]
        alle = [self.agent_token, self.reviewer_token, self.executor_token, *(t for t, _ in weitere)]
        if not all(alle) or len(set(alle)) != len(alle):
            raise ValueError("Ein Token ist leer oder doppelt vergeben. Jede Rolle und jede Person braucht ein eigenes.")
        for _, name in weitere:
            if not name.strip() or pruefe_feldtext("name", name):
                raise ValueError("Zu jedem weiteren Token gehört ein Name ohne unsichtbare Zeichen.")
        namen = [gleiche_kennung(n) for n in (AGENT_NAME, REVIEWER_NAME, EXECUTOR_NAME, *(n for _, n in weitere))]
        if len(set(namen)) != len(namen):
            raise ValueError("Zwei Token haben denselben Namen. Im Protokoll wäre nicht zu sehen, wer es war.")

    def identifiziere_akteur(self, token: str | None) -> tuple[str, str] | None:
        """Ermittelt Rolle und ID serverseitig anhand getrennter Demo-Tokens (zeitkonstant)."""
        if not token:
            return None
        # Als Bytes vergleichen: compare_digest wirft bei Nicht-ASCII-Strings einen TypeError
        token_bytes = token.encode("utf-8")
        if hmac.compare_digest(token_bytes, self.agent_token.encode("utf-8")):
            return ("agent", AGENT_NAME)
        if hmac.compare_digest(token_bytes, self.reviewer_token.encode("utf-8")):
            return ("reviewer", REVIEWER_NAME)
        if hmac.compare_digest(token_bytes, self.executor_token.encode("utf-8")):
            return ("executor", EXECUTOR_NAME)
        for weiteres, agent_id in self.weitere_agent_tokens.items():
            if hmac.compare_digest(token_bytes, weiteres.encode("utf-8")):
                return ("agent", agent_id)
        for weiteres, person in self.weitere_reviewer_tokens.items():
            if hmac.compare_digest(token_bytes, weiteres.encode("utf-8")):
                return ("reviewer", person)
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

    @staticmethod
    def _kampagnen_in_conn(conn: sqlite3.Connection, mandant_id: str) -> dict[str, dict[str, Any]]:
        """Alle Kampagnen eines Mandanten im Zielsystem, nur lesend. Die Quelle für den Prüfstand."""
        zeilen = conn.execute("SELECT state_json FROM target_state WHERE mandant_id = ?", (mandant_id,)).fetchall()
        return {z["campaign_id"]: z for z in (json.loads(r["state_json"]) for r in zeilen)}

    @staticmethod
    def _wert_vor_letzter_aenderung(conn: sqlite3.Connection, mandant_id: str, zustand: dict[str, Any]) -> int | None:
        """Das Budget vor der letzten Änderung, wenn sie durch dieses Gate lief und selbst keine Korrektur war. Sonst None.
        Zeitpunkt und Betrag müssen zum Ziel passen. Hat inzwischen jemand von außen geändert, ist unklar, was „zurück“ heißt."""
        for r in conn.execute(
            "SELECT d.zustand_vorher_json, d.final_args_json, p.args_json, p.validate_only_json FROM dispatches d JOIN proposals p ON p.proposal_id = d.proposal_id "
            "WHERE p.mandant_id = ? AND p.tool_name = 'google_ads.set_budget' AND p.status IN ('EXECUTED', 'RECONCILED_OK') AND d.gesendet_at = ? "
            "ORDER BY d.rowid DESC", (mandant_id, zustand.get("last_budget_change_at")),
        ):
            final, vorher = json.loads(r["final_args_json"]), json.loads(r["zustand_vorher_json"])
            if final.get("campaign_id") != zustand.get("campaign_id") or final.get("daily_budget_eur") != zustand.get("daily_budget_eur"):
                continue
            war_korrektur = json.loads(r["validate_only_json"]).get("korrektur") and final == json.loads(r["args_json"])
            return None if war_korrektur or vorher.get("campaign_status") == "NEW" else vorher.get("daily_budget_eur")
        return None

    def _falsche_aussage(self, conn: sqlite3.Connection, prop: sqlite3.Row) -> str | None:
        """Liest die Aussagen des Agenten jetzt noch einmal im Ziel nach. Gibt den Grund zurück, wenn eine nicht mehr stimmt."""
        gespeichert = json.loads(prop["validate_only_json"])
        tool_name, args, kampagnen = prop["tool_name"], json.loads(prop["args_json"]), self._kampagnen_in_conn(conn, prop["mandant_id"])
        return widerlegte(baue_pruefstand(tool_name, args, gespeichert.get("behauptungen") or [], kampagnen)
                          + pruefe_text_behauptungen(tool_name, args, gespeichert.get("text_behauptungen") or [], kampagnen))

    def warum_veraltet(self, conn: sqlite3.Connection, prop: sqlite3.Row) -> str | None:
        """Nur Anzeige: würde der Klick jetzt mit 409 abgewiesen, weil sich das Ziel geändert hat? Entschieden wird beim Klick."""
        ziel = self._lese_ziel_zustand_in_conn(conn, prop["mandant_id"], str(json.loads(prop["args_json"]).get("campaign_id", "")))
        if erzeuge_state_witness(ziel) != prop["state_witness_hash"]:
            return "Das Ziel hat sich seit dem Vorschlag geändert."
        return self._falsche_aussage(conn, prop)

    def _trockenlauf(self, tool_name: str, ziel_zustand: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
        if tool_name == "google_ads.set_budget":
            return self._google_ads_validate_only(ziel_zustand, args)
        if tool_name in WERKZEUGE_MIT_ZIEL and ziel_zustand.get("campaign_status") == "NEW":  # gilt auch für jedes neue Werkzeug
            return {"validate_only_ok": False, "grund": "Diese Kampagne gibt es im Zielsystem nicht. Neu anlegen geht nur mit einem Budget."}
        return {"validate_only_ok": True, "hinweis": "Trockenlauf bestanden."}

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
        self._zaehler.stand = self.eintraege_dieses_threads() + 1
        if eintrag.get("jetzt_ts") is None:
            eintrag["jetzt_ts"] = int(time.time())
        conn.execute("INSERT INTO audit_outbox (eintrag_json) VALUES (?)", (json.dumps(eintrag, ensure_ascii=False),))

    def _leere_outbox(self) -> int:
        """Überträgt vorgemerkte Einträge in Reihenfolge ins Audit-Log und löscht sie danach. Gibt die Anzahl zurück."""
        with self._outbox_lock:
            conn = sqlite3.connect(self.db_pfad, timeout=10.0)
            conn.row_factory = sqlite3.Row
            try:
                zeilen = conn.execute("SELECT outbox_id, eintrag_json FROM audit_outbox ORDER BY outbox_id").fetchall()
                schon_im_log = self.protokoll.letzte_outbox_id() if zeilen else None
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

    def _merke_ki_aufrufe(self, aufrufe: list[dict[str, Any]], mandant_id: str, agent_id: str, vorschlag_id: str, now: int) -> None:
        """Schreibt jeden Aufruf des Modells in die Tabelle und ins Protokoll, auch wenn der Vorschlag danach abgewiesen wird."""
        with self._connect() as conn:
            for a in aufrufe:
                conn.execute(
                    "INSERT INTO ki_aufrufe (ts, agent_id, vorschlag_id, modell, ergebnis, eingabe_token, ausgabe_token, dauer_ms) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (now, agent_id, vorschlag_id, a["modell"], a["ergebnis"], a["eingabe_token"], a["ausgabe_token"], a["dauer_ms"]))
                self._vormerken(conn, event="ki.gelesen", status_code=200, akteur_rolle="system", akteur_id="fliesstext-pruefer",
                                details={"mandant_id": mandant_id, "agent_id": agent_id, "vorschlag_id": vorschlag_id, **a}, jetzt_ts=now)
        self._leere_outbox()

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

    def offen_am_ziel(self, conn: sqlite3.Connection, mandant_id: str, args: dict[str, Any], ausser_proposal_id: str) -> dict[str, Any] | None:
        """Ein Vorgang an derselben Kampagne, der läuft, unklar ist oder bei einem Menschen liegt. Käme danach ein zweiter,
        könnte der erste ihn noch überschreiben, und kein Abgleich hielte die beiden auseinander (Technik-Prüfer, 26.12.)."""
        ziel = ziel_einer_aktion(args)
        if ziel is None or ziel[0] != "kampagne":  # nur Kampagnen haben ein Zielsystem
            return None
        for r in conn.execute(
            "SELECT p.proposal_id, p.status, d.final_args_json FROM proposals p JOIN dispatches d ON d.proposal_id = p.proposal_id "
            "WHERE p.status IN ('EXECUTING', 'OUTCOME_UNKNOWN', 'ESCALATED_MANUAL') AND p.mandant_id = ? AND p.proposal_id != ?",
            (mandant_id, ausser_proposal_id),
        ).fetchall():
            if ziel_einer_aktion(json.loads(r["final_args_json"])) == ziel:
                return {"proposal_id": str(r["proposal_id"]), "laeuft": r["status"] == "EXECUTING" and r["proposal_id"] in self._laeuft}
        return None

    @staticmethod
    def _warum_warten(offen: dict[str, Any]) -> str:
        if offen["laeuft"]:
            return f"Bei dieser Kampagne läuft noch ein anderer Aufruf ({offen['proposal_id']}). Bitte warten."
        return f"Zu dieser Kampagne ist noch ein Vorgang ungeklärt ({offen['proposal_id']}). Klär ihn zuerst, er steht unter „Ungeklärt“."

    @staticmethod
    def _ziel_gesperrt(conn: sqlite3.Connection, mandant_id: str, tool_name: str, args: dict[str, Any]) -> bool:
        ziel = ziel_einer_aktion(args)
        return bool(ziel and conn.execute("SELECT 1 FROM blocked_targets WHERE mandant_id = ? AND tool_name = ? AND ziel = ?",
                                          (mandant_id, tool_name, ziel[1])).fetchone())

    def _verwirf_freigaben_zum_ziel(self, conn: sqlite3.Connection, mandant_id: str, tool_name: str, ziel: tuple[str, str],
                                    rolle: str, akteur_id: str, now: int) -> None:
        """Eine Freigabe von vor der Sperre lebt nach dem Aufheben nicht wieder auf, so wie beim Not-Aus."""
        for r in conn.execute("SELECT a.proposal_id, a.final_args_json FROM approvals a JOIN proposals p ON p.proposal_id = a.proposal_id "
                              "WHERE a.status = 'APPROVED' AND p.mandant_id = ? AND p.tool_name = ?", (mandant_id, tool_name)).fetchall():
            if ziel_einer_aktion(json.loads(r["final_args_json"])) != ziel:
                continue
            conn.execute("UPDATE approvals SET status = 'EXPIRED' WHERE proposal_id = ?", (r["proposal_id"],))
            conn.execute("UPDATE proposals SET status = 'EXPIRED' WHERE proposal_id = ? AND status = 'APPROVED'", (r["proposal_id"],))
            self._vormerken(conn, event="approval.expired_unexecuted", status_code=410, akteur_rolle=rolle, akteur_id=akteur_id,
                            details={"proposal_id": r["proposal_id"], "grund": "Das Ziel wurde gesperrt, die Freigabe nie ausgeführt."}, jetzt_ts=now)

    def liste_ziel_sperren(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            return [dict(r) for r in conn.execute("SELECT mandant_id, tool_name, ziel, notiz, von, seit FROM blocked_targets ORDER BY seit, rowid")]

    def hebe_ziel_sperre_auf(self, token: str | None, daten: dict[str, Any], *, jetzt_ts: float | None = None) -> tuple[int, dict[str, Any]]:
        """POST /v1/ziel-sperre: nur ein Reviewer, mit Grund. Der abgelehnte Inhalt selbst bleibt gesperrt."""
        akteur = self.identifiziere_akteur(token)
        now = _uhr(jetzt_ts)
        if not akteur or akteur[0] != "reviewer":
            grund = "Eine Sperre hebt nur ein Reviewer auf."
            return self._abweisen("ziel_sperre.forbidden" if akteur else "ziel_sperre.unauthorized", 403 if akteur else 401,
                                  akteur[0] if akteur else "unbekannt", akteur[1] if akteur else "unbekannt", {"grund": grund}, now,
                                  {"error": "forbidden" if akteur else "unauthorized", "grund": grund})
        daten, fehler = lies_anfrage(daten, ("mandant_id", "tool_name", "ziel", "grund"))
        mandant_id, tool_name = _bereich(daten)
        bereich = {"mandant_id": mandant_id, "tool_name": tool_name, "ziel": daten.get("ziel", "")}
        grund = daten.get("grund", "").strip()
        # ziel wird nur nachgeschlagen, wie die Tabelle es hält. Dort steht die Vergleichsform, und die besteht pruefe_feldtext nicht immer (İ)
        fehler = fehler or pruefe_feldtext("mandant_id", mandant_id) or pruefe_feldtext("tool_name", tool_name) or pruefe_feldtext("notiz", grund) or pruefe_begruendung(grund)
        if fehler:  # die Werte selbst kommen nicht ins Protokoll
            return self._abweisen("ziel_sperre.bad_request", 400, *akteur, {"grund": fehler}, now, {"error": "bad_request", "grund": fehler})
        with self._connect() as conn:
            weg = conn.execute("DELETE FROM blocked_targets WHERE mandant_id = ? AND tool_name = ? AND ziel = ?", tuple(bereich.values())).rowcount
            if weg:
                self._vormerken(conn, event="ziel_sperre.aufgehoben", status_code=200, akteur_rolle=akteur[0], akteur_id=akteur[1],
                                details={**bereich, "grund": grund}, jetzt_ts=now)
        if not weg:
            grund = "Für dieses Ziel und Werkzeug gibt es keine Sperre."
            return self._abweisen("ziel_sperre.nicht_gefunden", 409, *akteur, {"mandant_id": mandant_id, "tool_name": tool_name, "grund": grund}, now, {"error": "nicht_gesperrt", "grund": grund})
        self._leere_outbox()
        return 200, {**bereich, "gesperrt": False}

    def liste_inhalts_sperren(self, limit: int = 50) -> dict[str, Any]:
        """Jedes Nein, das noch sperrt, das Neueste zuerst."""
        sperrt = "FROM proposals p JOIN approvals a ON a.proposal_id = p.proposal_id WHERE p.status = 'REJECTED' AND a.aufgehoben_am IS NULL"
        with self._connect() as conn:
            gesamt = conn.execute(f"SELECT COUNT(*) {sperrt}").fetchone()[0]
            zeilen = conn.execute("SELECT p.proposal_id, p.mandant_id, p.tool_name, p.args_json, a.notiz, a.decided_by AS von, a.decided_at AS seit "
                                  f"{sperrt} ORDER BY a.decided_at DESC, a.rowid DESC LIMIT ?", (limit,)).fetchall()
        return {"gesamt": gesamt, "faelle": [
            {**{f: r[f] for f in ("proposal_id", "mandant_id", "tool_name", "notiz", "von", "seit")},
             "karte": baue_karte(r["tool_name"], json.loads(r["args_json"]))} for r in zeilen]}

    def hebe_inhalts_sperre_auf(self, token: str | None, daten: dict[str, Any], *, jetzt_ts: float | None = None) -> tuple[int, dict[str, Any]]:
        """POST /v1/inhalts-sperre: ein Reviewer nimmt ein Nein zurück, mit Grund. Der Agent darf danach neu vorschlagen, das gibt eine neue Karte.
        Der alte Vorschlag bleibt abgelehnt, und Stufe 1 gilt für dieses Ziel weiter nicht."""
        akteur = self.identifiziere_akteur(token)
        now = _uhr(jetzt_ts)
        if not akteur or akteur[0] != "reviewer":
            grund = "Ein Nein nimmt nur ein Reviewer zurück."
            return self._abweisen("inhalts_sperre.forbidden" if akteur else "inhalts_sperre.unauthorized", 403 if akteur else 401,
                                  akteur[0] if akteur else "unbekannt", akteur[1] if akteur else "unbekannt", {"grund": grund}, now,
                                  {"error": "forbidden" if akteur else "unauthorized", "grund": grund})
        daten, fehler = lies_anfrage(daten, ("proposal_id", "grund"))
        proposal_id, grund = daten.get("proposal_id", "").strip(), daten.get("grund", "").strip()
        fehler = fehler or pruefe_feldtext("proposal_id", proposal_id) or pruefe_feldtext("notiz", grund) or pruefe_begruendung(grund)
        if fehler:  # die Werte selbst kommen nicht ins Protokoll
            return self._abweisen("inhalts_sperre.bad_request", 400, *akteur, {"grund": fehler}, now, {"error": "bad_request", "grund": fehler})
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            now = _uhr(jetzt_ts)
            nein = conn.execute("SELECT p.* FROM proposals p JOIN approvals a ON a.proposal_id = p.proposal_id "
                                "WHERE p.proposal_id = ? AND p.status = 'REJECTED' AND a.aufgehoben_am IS NULL", (proposal_id,)).fetchone()
            if nein:
                ziel_gesperrt = self._nimm_nein_zurueck(conn, nein, akteur, grund, now)
        if not nein:
            grund = "Zu diesem Vorschlag gibt es kein Nein, das noch sperrt."
            return self._abweisen("inhalts_sperre.nicht_gefunden", 409, *akteur, {"grund": grund}, now, {"error": "nicht_gesperrt", "grund": grund})
        self._leere_outbox()
        return 200, {"proposal_id": proposal_id, "gesperrt": False, "ziel_gesperrt": ziel_gesperrt}

    def _nimm_nein_zurueck(self, conn: sqlite3.Connection, nein: sqlite3.Row, akteur: tuple[str, str], grund: str, now: int) -> bool:
        """Löscht die Sperre von Inhalt und ID und verwirft, was sie bisher aufhielt. Gibt zurück, ob das Ziel selbst noch gesperrt ist."""
        mandant_id, tool_name, args = nein["mandant_id"], nein["tool_name"], json.loads(nein["args_json"])
        sperr_hash = erzeuge_sperr_hash(mandant_id, tool_name, args)
        zeilen = conn.execute("SELECT p.proposal_id, p.vorschlag_id, p.tool_name, p.status, p.args_json, a.final_args_json FROM proposals p "
                              "LEFT JOIN approvals a ON a.proposal_id = p.proposal_id WHERE p.mandant_id = ? "
                              "AND p.status IN ('REJECTED', 'PENDING_APPROVAL', 'APPROVED') AND a.aufgehoben_am IS NULL", (mandant_id,)).fetchall()
        gleich = {z["proposal_id"] for z in zeilen
                  if z["tool_name"] == tool_name and erzeuge_sperr_hash(mandant_id, tool_name, json.loads(z["final_args_json"] or z["args_json"])) == sperr_hash}
        id_von = {z["proposal_id"]: _id_sperrschluessel(mandant_id, z["vorschlag_id"]) for z in zeilen}
        ids = {id_von[z["proposal_id"]] for z in zeilen if z["proposal_id"] in gleich and z["status"] == "REJECTED"}
        conn.execute("DELETE FROM blocked_hashes WHERE payload_hash = ?", (sperr_hash,))
        andere = {id_von[z["proposal_id"]] for z in zeilen if z["status"] == "REJECTED" and z["proposal_id"] not in gleich}  # ein anderes Nein hält seine ID weiter fest
        conn.executemany("DELETE FROM blocked_ids WHERE vorschlag_id = ?", [(i,) for i in ids - andere])
        for z in zeilen:
            pid = z["proposal_id"]
            if z["status"] == "REJECTED" and pid in gleich:
                conn.execute("UPDATE approvals SET aufgehoben_am = ? WHERE proposal_id = ?", (now, pid))
            elif z["status"] != "REJECTED" and (pid in gleich or id_von[pid] in ids):  # nichts Altes lebt wieder auf
                conn.execute("UPDATE approvals SET status = 'EXPIRED' WHERE proposal_id = ? AND status = 'APPROVED'", (pid,))
                conn.execute("UPDATE proposals SET status = 'EXPIRED' WHERE proposal_id = ?", (pid,))
                self._vormerken(conn, event="approval.expired_unexecuted" if z["status"] == "APPROVED" else "proposal.expired", status_code=410,
                                akteur_rolle=akteur[0], akteur_id=akteur[1], jetzt_ts=now,
                                details={"proposal_id": pid, "grund": "Ein Nein zum selben Inhalt oder zur selben ID wurde zurückgenommen. Was davor lag, gilt nicht mehr."})
            else:
                continue
            # Sonst bekäme der Agent mit demselben Schlüssel die alte Karte zurück statt einer neuen
            conn.execute("UPDATE proposals SET idempotency_key = 'aufgehoben' || char(31) || proposal_id || char(31) || idempotency_key WHERE proposal_id = ?", (pid,))
        self._vormerken(conn, event="inhalts_sperre.aufgehoben", status_code=200, akteur_rolle=akteur[0], akteur_id=akteur[1],
                        details={"proposal_id": nein["proposal_id"], "vorschlag_id": nein["vorschlag_id"], "mandant_id": mandant_id, "tool_name": tool_name,
                                 "payload_hash": sperr_hash, "grund": grund}, jetzt_ts=now)
        return self._ziel_gesperrt(conn, mandant_id, tool_name, args)

    @classmethod
    def _sperrgrund_in_conn(cls, conn: sqlite3.Connection, mandant_id: str, vorschlag_id: str, payload_hash: str,
                            tool_name: str, args: dict[str, Any]) -> str | None:
        """Eine Ablehnung gilt immer: beim Anlegen, beim Freigeben (auch mit Edit, auf den endgültigen Inhalt)
        und beim Ausführen, auch gegen eine frühere Freigabe desselben Inhalts. Liefert den Grund oder None.
        Wird innerhalb der Transaktion des Zustandswechsels aufgerufen, damit zwischen Prüfung und Schreiben keine Ablehnung durchrutscht."""
        if conn.execute("SELECT 1 FROM blocked_ids WHERE vorschlag_id = ?", (_id_sperrschluessel(mandant_id, vorschlag_id),)).fetchone():
            return f"Vorschlag '{vorschlag_id}' wurde abgelehnt und ist gesperrt, bis ein Mensch das Nein zurücknimmt."
        if conn.execute("SELECT 1 FROM blocked_hashes WHERE payload_hash = ?", (payload_hash,)).fetchone():
            return "Ein Vorschlag mit genau diesem Inhalt wurde abgelehnt. Die Ablehnung gilt auch hier."
        if cls._ziel_gesperrt(conn, mandant_id, tool_name, args):
            return "Dieses Ziel ist für dieses Werkzeug gesperrt, bis ein Mensch es aufhebt."
        return None

    def erstelle_proposal(
        self,
        token: str | None,
        daten: dict[str, Any],
        *,
        jetzt_ts: float | None = None,
        gelesen: dict[str, Any] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """POST /v1/proposals — Prüft Sperre, Server-Risiko und Dry-Run, liefert DENY / AUTO_APPROVED / PENDING_APPROVAL.
        `gelesen` setzt nur das Gate selbst: was das Modell in der Begründung fand, wenn der Durchgang von vorn beginnt."""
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
        now = _uhr(jetzt_ts)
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

        daten, form_fehler = lies_anfrage(daten, PROPOSAL_FELDER)
        if form_fehler:
            return self._abweisen("proposal.rejected_bad_request", 400, rolle, akteur_id, {"grund": form_fehler}, now, {"error": "bad_request", "grund": form_fehler})
        mandant_id, tool_name = _bereich(daten)
        vorschlag_id = daten.get("vorschlag_id", "").strip()
        eigener_schluessel = daten.get("idempotency_key", "").strip()
        idempotency_key = eigener_schluessel or f"idem-{uuid.uuid4().hex[:10]}"
        for name, wert in (("vorschlag_id", vorschlag_id), ("idempotency_key", idempotency_key)):
            if wert and not _KENNUNG_ANFRAGE.fullmatch(wert):
                grund = f"{name} nur aus druckbarem ASCII ohne Leerzeichen und höchstens 200 Zeichen."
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

        args, code, grund = pruefe_vorgang(mandant_id, tool_name, raw_args)
        if code == "argumente":
            grund = f"Ungültige Argumente: {grund}"
            return self._abweisen(
                "proposal.rejected_bad_request",
                400,
                rolle,
                akteur_id,
                {"vorschlag_id": vorschlag_id, "grund": grund},
                now,
                {"error": "bad_request", "grund": grund},
            )

        gemeldet = sorted(k for k, v in (risiko_faktoren if isinstance(risiko_faktoren, dict) else {}).items() if v is True)  # false meldet nichts
        args = dict(sorted(args.items()))  # Feste Reihenfolge: gespeichert und verglichen wird der Text
        behauptungen, form_fehler = pruefe_behauptungen_form(daten.get("behauptungen"))
        begruendung = _normalisiere_texte(daten.get("begruendung", ""))
        form_fehler = form_fehler or pruefe_risikofaktoren_form(risiko_faktoren) or pruefe_feldtext("begruendung", begruendung)
        if form_fehler:
            return self._abweisen(
                "proposal.rejected_bad_request", 400, rolle, akteur_id,
                {"vorschlag_id": vorschlag_id, "grund": form_fehler}, now,
                {"error": "bad_request", "grund": form_fehler},
            )

        if code:
            return self._abweisen(
                "proposal.denied_target",
                400,
                rolle,
                akteur_id,
                {"vorschlag_id": vorschlag_id, "mandant_id": mandant_id, "grund": grund},
                now,
                {"error": "bad_request", "code": code, "grund": grund},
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
                "SELECT p.*, a.ticket_json FROM proposals p LEFT JOIN approvals a ON a.proposal_id = p.proposal_id "
                "WHERE p.idempotency_key IN (?, ?) AND p.agent_id = ?",  # der bloße Schlüssel stammt aus alten Datenbanken
                (_agent_schluessel(akteur_id, idempotency_key), idempotency_key, akteur_id),
            ).fetchone()
            if vorhanden:
                vorhanden_hash = erzeuge_payload_hash(
                    vorhanden["mandant_id"],
                    vorhanden["tool_name"],
                    json.loads(vorhanden["args_json"]),
                )
                alte_begruendung = next((z["text"] for z in json.loads(vorhanden["validate_only_json"]).get("pruefstand") or []
                                         if z["status"] == "zitat"), "")
                alt = json.loads(vorhanden["validate_only_json"])
                # Risiko und Aussagen zählen mit (30.12.), sonst fiele eine nachgereichte Warnung still weg. Alte Datenbanken kennen das Risiko des Agenten nicht.
                gleich = alte_begruendung == begruendung and (alt.get("behauptungen") or []) == behauptungen and alt.get("risiko_agent", gemeldet) == gemeldet
                if not hmac.compare_digest(vorhanden_hash, inhalt_hash) or not gleich:
                    grund_konflikt = "idempotency_key wurde bereits für einen anderen Vorschlag verwendet: anderer Inhalt, andere Begründung, andere Aussagen oder anderes Risiko."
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
                    "outcome": anzeige_status(vorhanden["status"], vorhanden["proposal_expires_at"], now, vorhanden["ticket_json"]),
                    "proposal_id": vorhanden["proposal_id"],
                    "dedupliziert": True,
                    "risiko": json.loads(vorhanden["risiko_json"]),
                    "validate_only": json.loads(vorhanden["validate_only_json"]),
                    "state_witness_hash": vorhanden["state_witness_hash"],
                    "proposal_expires_at": vorhanden["proposal_expires_at"],
                }

            # 2. Ablehnungs-Sperre aus rules.py pruefen (sowohl ID als auch Inhalts-Hash!)
            gesperrte = [r["vorschlag_id"] for r in conn.execute("SELECT vorschlag_id FROM blocked_ids").fetchall()]
            gesperrte_hashes = [r["payload_hash"] for r in conn.execute("SELECT payload_hash FROM blocked_hashes").fetchall()]
            if not darf_vorgeschlagen_werden(_id_sperrschluessel(mandant_id, vorschlag_id), gesperrte) or not darf_inhalt_vorgeschlagen_werden(sperr_hash, gesperrte_hashes):
                grund_text = (
                    f"Vorschlag '{vorschlag_id}' wurde zuvor abgelehnt und ist gesperrt, bis ein Mensch das Nein zurücknimmt."
                    if not darf_vorgeschlagen_werden(_id_sperrschluessel(mandant_id, vorschlag_id), gesperrte)
                    else "Inhaltlich identischer Vorschlag wurde zuvor abgelehnt und ist gesperrt, auch mit neuer ID, bis ein Mensch das Nein zurücknimmt."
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

            if self._ziel_gesperrt(conn, mandant_id, tool_name, args):
                # Die Notiz des Menschen geht nicht an den Agenten, sie kann Internes enthalten
                grund_text = "Für dieses Ziel hat ein Mensch Nein gesagt. Schlage hier mit diesem Werkzeug nichts mehr vor."
                return self._abweisen("proposal.denied_target", 403, rolle, akteur_id,
                                      {"vorschlag_id": vorschlag_id, "mandant_id": mandant_id, "tool_name": tool_name, "grund": grund_text}, now,
                                      {"outcome": "DENY", "code": "ziel_gesperrt", "grund": grund_text})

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
                             "grund": "Derselbe Inhalt hat ein unklares Ergebnis. Erst nach dem Abgleich kommt ein neuer Vorschlag."},
                )

        # 3. Risiko serverseitig aus Werkzeugnamen ableiten (Agent darf nur hochstufen, nie herunterstufen!)
        server_faktoren = bestimme_server_risikofaktoren(
            tool_name,
            risiko_faktoren if isinstance(risiko_faktoren, dict) else None,
        )
        risiko = bewerte_risiko(server_faktoren)
        wartet_auf_stichprobe = False
        if risiko["stufe"] == 1 and not self._stufe1_gilt(mandant_id, akteur_id, tool_name, now, args):
            # Lücke 3 (24.12.): ohne bestandenen Probelauf und Klick eines Menschen bleibt es Stufe 2.
            # Der Agent bekommt dieselbe Antwort, wenn eine Stichprobe ungesehen ist. Den Grund liest nur der Mensch.
            with self._connect() as conn:
                stand = self._stufe1_stand(conn, mandant_id, akteur_id, tool_name)
            # Nur wenn der Fall sonst allein liefe. Nach einem früheren Nein zur Seite hätte er ohnehin gewartet.
            wartet_auf_stichprobe = stand["frei"] and stand["stichprobe_wartet"] and self._stufe1_gilt(mandant_id, akteur_id, tool_name, now, args, True)
            risiko = bewerte_risiko({**server_faktoren, "ungetestet": True})

        # 4. Ausgangszustand lesen, 12h-Google-Ads-Cooldown & Dry-Run (validate_only) pruefen
        campaign_id = str(args.get("campaign_id", ""))
        ziel_zustand = self.lese_ziel_zustand(mandant_id, campaign_id)

        korrektur = False
        if tool_name == "google_ads.set_budget":
            letzte_ts = ziel_zustand.get("last_budget_change_at")
            stunden_her = ((now - int(letzte_ts)) / 3600.0) if letzte_ts is not None else None
            with self._connect() as conn:
                wert_davor = self._wert_vor_letzter_aenderung(conn, mandant_id, ziel_zustand)
            cooldown = pruefe_ads_budget_cooldown(stunden_her, 12.0, wert_davor, args.get("daily_budget_eur"))
            korrektur = cooldown["code"] == "korrektur"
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

        dry_run = self._trockenlauf(tool_name, ziel_zustand, args)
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

        if begruendung and gelesen is None:
            # Das Modell kann Sekunden brauchen. Danach beginnt der Durchgang von vorn, damit Sperren, Cooldown und Zustand
            # auf der Karte nicht älter sind als die Antwort. Gefragt wird nur einmal.
            gelesen = self.lies_fliesstext(begruendung, akteur_id)
            self._merke_ki_aufrufe(gelesen.get("aufrufe") or [], mandant_id, akteur_id, vorschlag_id, now)
            return self.erstelle_proposal(token, daten, jetzt_ts=jetzt_ts, gelesen=gelesen)

        # Lücke 1 (24.12.): Aussagen des Agenten im Zielsystem nachlesen. Eine falsche kommt nicht zum Menschen.
        with self._connect() as conn:
            kampagnen = self._kampagnen_in_conn(conn, mandant_id)
        dry_run["pruefstand"] = baue_pruefstand(tool_name, args, behauptungen, kampagnen)
        dry_run["behauptungen"] = behauptungen
        dry_run["risiko_agent"] = gemeldet
        if korrektur:
            dry_run["korrektur"] = True  # daran erkennt _wert_vor_letzter_aenderung sie wieder: je Änderung nur eine
            dry_run["pruefstand"].insert(0, {"status": "korrektur", "text": f"Zurück auf {args['daily_budget_eur']} EUR, den Wert vor der letzten Änderung. Dafür gilt die Pause von 12 Stunden nicht."})
        if gelesen:
            dry_run["pruefstand"] += baue_text_pruefstand(tool_name, args, begruendung, gelesen, kampagnen)
            dry_run["text_behauptungen"] = gelesen["behauptungen"]
        falsch = widerlegte(dry_run["pruefstand"])
        if falsch:
            return self._abweisen(
                "proposal.denied_claim", 409, rolle, akteur_id,
                {"vorschlag_id": vorschlag_id, "mandant_id": mandant_id, "grund": falsch}, now,
                {"outcome": "DENY", "code": "behauptung_widerlegt", "grund": falsch},
            )

        witness_hash = erzeuge_state_witness(ziel_zustand)
        proposal_id = f"prop-{uuid.uuid4().hex[:10]}"
        proposal_expires_at = now + frist_sek
        outcome = "AUTO_APPROVED" if risiko["stufe"] == 1 else "PENDING_APPROVAL"

        try:
            self._speichere_proposal(
                proposal_id, _agent_schluessel(akteur_id, idempotency_key), vorschlag_id, mandant_id, akteur_id, tool_name,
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
                gleiche_karte_suchen=not eigener_schluessel,
                wartet_auf_stichprobe=wartet_auf_stichprobe,
            )
        except GleicheKarte as schon_da:
            return 202, {
                "outcome": "PENDING_APPROVAL",
                "proposal_id": schon_da.proposal_id,
                "dedupliziert": True,
                "risiko": risiko,
                "validate_only": dry_run,
                "state_witness_hash": witness_hash,
                "proposal_expires_at": schon_da.proposal_expires_at,
            }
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
            return self.erstelle_proposal(token, daten, jetzt_ts=jetzt_ts, gelesen=gelesen)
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
        gleiche_karte_suchen: bool = False,
        wartet_auf_stichprobe: bool = False,
    ) -> None:
        """Schreibt einen neuen Vorschlag. UNIQUE(idempotency_key) wirft bei parallelem Doppel IntegrityError.
        Warteschlange und Rate-Limit werden in derselben Schreib-Transaktion gezählt (BEGIN IMMEDIATE), sonst rutschen parallele durch."""
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("SELECT 1 FROM proposals WHERE idempotency_key = ?", (idempotency_key,)).fetchone():
                raise sqlite3.IntegrityError("idempotency_key schon vergeben")  # Doppel zuerst, sonst zählt es als neu
            if outcome == "AUTO_APPROVED" and not self._stufe1_stand(conn, mandant_id, akteur_id, tool_name)["frei"]:
                raise sqlite3.IntegrityError("Stufe 1 gilt nicht mehr")  # Not-Aus oder ein Nein kam dazwischen: neu bewerten
            # Technik-Prüfer (26.12.): Fiel nach der Sperrprüfung ein Nein, zählt es schon. Der Durchgang beginnt von vorn und weist ab.
            sperr_hash = erzeuge_sperr_hash(mandant_id, tool_name, args)
            if (self._sperrgrund_in_conn(conn, mandant_id, vorschlag_id, sperr_hash, tool_name, args)
                    or self._offen_gleicher_inhalt(conn, mandant_id, tool_name, sperr_hash)
                    or (outcome == "AUTO_APPROVED" and self._seite_abgelehnt(conn, mandant_id, args))):
                raise sqlite3.IntegrityError("Ein Nein kam dazwischen")
            if outcome == "AUTO_APPROVED" and self._stichprobe_wartet(conn, mandant_id, akteur_id, tool_name):
                raise sqlite3.IntegrityError("Stichprobe ungesehen")  # ein paralleler Vorschlag hat den Block gerade voll gemacht
            if gleiche_karte_suchen:
                # Gleich heißt: der Mensch sähe zweimal dieselbe Karte, mit demselben Risiko und demselben Stand im Ziel
                da = conn.execute(
                    "SELECT proposal_id, proposal_expires_at FROM proposals WHERE status = 'PENDING_APPROVAL' AND proposal_expires_at >= ? "
                    "AND agent_id = ? AND mandant_id = ? AND tool_name = ? AND args_json = ? AND risiko_json = ? AND validate_only_json = ? "
                    "AND state_witness_hash = ?",
                    (now, akteur_id, mandant_id, tool_name, json.dumps(args), json.dumps(risiko), json.dumps(dry_run), witness_hash),
                ).fetchone()
                if da:
                    raise GleicheKarte(da["proposal_id"], da["proposal_expires_at"])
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
            auto_nr, gezogen = self._ziehe_stichprobe(conn, mandant_id, akteur_id, tool_name) if outcome == "AUTO_APPROVED" else (None, False)
            conn.execute(
                """
                INSERT INTO proposals (
                    proposal_id, idempotency_key, vorschlag_id, mandant_id, agent_id,
                    tool_name, args_json, risiko_json, stufe, validate_only_json,
                    state_witness_hash, status, created_at, proposal_expires_at,
                    auto_nr, stichprobe, wartet_auf_stichprobe
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    auto_nr,
                    int(gezogen),
                    int(wartet_auf_stichprobe),
                ),
            )
            if protokoll:
                # Kein eigener Eintrag für die Ziehung: der kostet Zeit, und daran könnte der Agent den gezogenen Fall erkennen
                if auto_nr is not None:
                    protokoll["details"]["stichprobe"] = gezogen
                if wartet_auf_stichprobe:
                    protokoll["details"]["wartet_auf_stichprobe"] = True
                self._vormerken(conn, **protokoll)

    def anzeige_hash(self, proposal_id: str) -> str | None:
        """display_hash der Karte, wie /v1/proposals sie zeigt. Für Clients ohne Liste, etwa Tests und Skripte."""
        with self._connect() as conn:
            r = conn.execute("SELECT mandant_id, tool_name, args_json, validate_only_json FROM proposals WHERE proposal_id = ?",
                             (proposal_id,)).fetchone()
        return berechne_display_hash(r["mandant_id"], r["tool_name"], json.loads(r["args_json"]),
                                     json.loads(r["validate_only_json"])) if r else None

    # Lücke 3 (24.12.): Probelauf. Gezählt wird, was Menschen in genau diesem Bereich entschieden haben und was daraus wurde.
    @staticmethod
    def _stufe1_faelle(conn: sqlite3.Connection, mandant_id: str, agent_id: str, tool_name: str) -> tuple[int, int, list[str]]:
        """Zählt die letzten Fälle je Mandant, Agent und Werkzeug. Gibt (sauber, gezählt, alle Abweichungen) zurück.

        Sauber ist nur: unverändert freigegeben und ohne Fehler durchgelaufen. Derselbe Inhalt zählt einmal. Abgelehnt, geändert,
        gescheitert oder im Ausgang unklar ist eine Abweichung, eine Änderung schon ab dem Klick. Unverändert freigegeben,
        aber offen, abgelaufen oder nie ausgeführt zählt gar nicht.
        Die Liste der Abweichungen reicht über die letzten Fälle hinaus: eine alte Freigabe kann spät scheitern (Fund 2, 24.12.)."""
        gesehen: set[str] = set()
        gesamt = treffer = 0
        abweichungen: list[str] = []
        for r in conn.execute(
            "SELECT p.proposal_id, p.status, a.entscheidung, a.final_args_json FROM proposals p JOIN approvals a ON a.proposal_id = p.proposal_id "
            "WHERE p.mandant_id = ? AND p.agent_id = ? AND p.tool_name = ? ORDER BY a.decided_at DESC, a.rowid DESC", (mandant_id, agent_id, tool_name),
        ):
            # Zwei Befunde je Fall: was der Mensch entschied und was daraus wurde. Eine geänderte Freigabe kann später noch scheitern.
            befunde = [r["entscheidung"]] if r["entscheidung"] != "freigegeben" else []
            befunde += [r["status"]] if r["status"] not in _OHNE_ABWEICHUNG else []
            abweichung = bool(befunde)
            abweichungen += [f"{r['proposal_id']}:{b}" for b in befunde]
            if gesamt >= PROBELAUF_FAELLE or not (abweichung or r["status"] in ("EXECUTED", "LOGGED_ONLY", "RECONCILED_OK")):
                continue
            if not abweichung:
                inhalt = erzeuge_sperr_hash(mandant_id, tool_name, json.loads(r["final_args_json"]))
                if inhalt in gesehen:
                    continue
                gesehen.add(inhalt)
            gesamt += 1
            treffer += not abweichung
        return treffer, gesamt, abweichungen

    def _stufe1_stand(self, conn: sqlite3.Connection, mandant_id: str, agent_id: str, tool_name: str) -> dict[str, Any]:
        """Sagt, ob Stufe 1 in diesem Bereich eingeschaltet ist und gilt. Sie gilt, solange keine Abweichung dazukommt,
        die der Mensch beim Einschalten noch nicht sehen konnte."""
        regel = conn.execute("SELECT * FROM stufe1_regeln WHERE mandant_id = ? AND agent_id = ? AND tool_name = ?",
                             (mandant_id, agent_id, tool_name)).fetchone()
        treffer, gesamt, abweichungen = self._stufe1_faelle(conn, mandant_id, agent_id, tool_name)
        bekannt = set(json.loads(regel["bekannt_json"])) if regel else set()
        eingeschaltet = bool(regel and regel["aktiv"])
        aktiv = eingeschaltet and set(abweichungen) <= bekannt
        return {
            "mandant_id": mandant_id, "agent_id": agent_id, "tool_name": tool_name, "treffer": treffer, "gesamt": gesamt,
            "schwelle": PROBELAUF_FAELLE, "reif": bewerte_observe_status(treffer, gesamt, PROBELAUF_FAELLE)["reif_fuer_stufe_1"],
            "eingeschaltet": eingeschaltet, "aktiv": aktiv, "frei": aktiv and not self._not_aus_in_conn(conn)["aktiv"],
            "stichprobe_wartet": self._stichprobe_wartet(conn, mandant_id, agent_id, tool_name),
            "seit": int(regel["seit"]) if regel else None, "von": regel["von"] if regel else None, "grund": regel["grund"] if regel else None,
        }

    @staticmethod
    def _seite_abgelehnt(conn: sqlite3.Connection, mandant_id: str, args: dict[str, Any]) -> bool:
        """Zu dieser Seite hat ein Mensch schon einmal Nein gesagt: auch mit neuem Text oder anderem Werkzeug entscheidet er."""
        ziel = sperr_ziel(args)
        return any(sperr_ziel(json.loads(r["args_json"])) == ziel for r in conn.execute(
            "SELECT args_json FROM proposals WHERE mandant_id = ? AND status = 'REJECTED'", (mandant_id,)))

    def _stufe1_gilt(self, mandant_id: str, agent_id: str, tool_name: str, now: int, args: dict[str, Any], trotz_stichprobe: bool = False) -> bool:
        """Darf dieser Vorschlag ohne Klick durch? Eine Abweichung schaltet die Automatik aus, bis ein Mensch sie neu einschaltet."""
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            stand = self._stufe1_stand(conn, mandant_id, agent_id, tool_name)
            zurueckgestellt = stand["eingeschaltet"] and not stand["aktiv"]
            if zurueckgestellt:
                grund = "Seit dem Einschalten gab es eine Abweichung. Zurück auf Stufe 2."
                conn.execute("UPDATE stufe1_regeln SET aktiv = 0, seit = ?, von = 'gate', grund = ? "
                             "WHERE mandant_id = ? AND agent_id = ? AND tool_name = ?", (now, grund, mandant_id, agent_id, tool_name))
                self._vormerken(conn, event="stufe1.zurueckgestellt", status_code=200, akteur_rolle="system", akteur_id="gate",
                                details={"mandant_id": mandant_id, "agent_id": agent_id, "tool_name": tool_name, "grund": grund}, jetzt_ts=now)
            abgelehnt = self._seite_abgelehnt(conn, mandant_id, args)
        if zurueckgestellt:
            self._leere_outbox()  # Fund 6 (24.12.): sonst fehlt der Eintrag, wenn dieser Vorschlag gleich noch abgewiesen wird
        return bool(stand["frei"]) and not abgelehnt and (trotz_stichprobe or not stand["stichprobe_wartet"])

    # Stichprobe (25.12.): auf Stufe 1 läuft das Band weiter, aber aus jedem Block sieht ein Mensch genau einen Fall nach.
    @staticmethod
    def _stichprobe_wartet(conn: sqlite3.Connection, mandant_id: str, agent_id: str, tool_name: str) -> bool:
        """Ist eine Stichprobe noch ungesehen, obwohl schon der ganze Block nach ihr voll ist? Dann läuft in diesem Bereich nichts allein."""
        r = conn.execute(
            "SELECT MAX(auto_nr) AS letzte, MIN(CASE WHEN stichprobe = 1 AND gesehen_am IS NULL AND status = 'AUTO_APPROVED' THEN auto_nr END) AS offen "
            "FROM proposals WHERE mandant_id = ? AND agent_id = ? AND tool_name = ?", (mandant_id, agent_id, tool_name)).fetchone()
        return r["offen"] is not None and r["letzte"] >= ((r["offen"] - 1) // STICHPROBE_BLOCK + 2) * STICHPROBE_BLOCK

    def _ziehe_stichprobe(self, conn: sqlite3.Connection, mandant_id: str, agent_id: str, tool_name: str) -> tuple[int, bool]:
        """Nummer des neuen Falls und ob er gezogen ist. Gelost wird erst jetzt, es gibt also keine Liste, die jemand vorher lesen könnte.
        Der k-te Fall eines Blocks ohne Stichprobe gewinnt mit 1 zu (Rest des Blocks). So hat jeder Platz dieselbe Chance."""
        bereich = (mandant_id, agent_id, tool_name)
        nr = conn.execute("SELECT COALESCE(MAX(auto_nr), 0) + 1 FROM proposals WHERE mandant_id = ? AND agent_id = ? AND tool_name = ?", bereich).fetchone()[0]
        davor = (nr - 1) // STICHPROBE_BLOCK * STICHPROBE_BLOCK
        schon = conn.execute("SELECT 1 FROM proposals WHERE mandant_id = ? AND agent_id = ? AND tool_name = ? AND auto_nr > ? AND stichprobe = 1",
                             (*bereich, davor)).fetchone()
        return nr, not schon and self.zufall(davor + STICHPROBE_BLOCK - nr + 1) == 0

    def liste_stichproben(self) -> list[dict[str, Any]]:
        """Gezogene Fälle, die noch keiner angesehen hat, die ältesten zuerst. Ohne entzogene Mandanten, dort läuft ohnehin nichts mehr."""
        with self._connect() as conn:
            zeilen = [r for r in conn.execute("SELECT * FROM proposals WHERE stichprobe = 1 AND gesehen_am IS NULL AND status = 'AUTO_APPROVED' "
                                              "ORDER BY created_at, rowid").fetchall()
                      if pruefe_mandanten_allowlist(r["mandant_id"], self.erlaubte_mandanten)["erlaubt"]]
            staende = {b: self._stufe1_stand(conn, *b) for b in {(r["mandant_id"], r["agent_id"], r["tool_name"]) for r in zeilen}}
        aus = []
        for r in zeilen:
            args, dry_run = json.loads(r["args_json"]), json.loads(r["validate_only_json"])
            stand = staende[r["mandant_id"], r["agent_id"], r["tool_name"]]
            aus.append({
                **{f: r[f] for f in ("proposal_id", "mandant_id", "agent_id", "tool_name", "created_at")}, "stichprobe": True,
                "karte": baue_karte(r["tool_name"], args), "pruefstand": self._pruefstand_der_stichprobe(args, dry_run),
                "display_hash": berechne_display_hash(r["mandant_id"], r["tool_name"], args, dry_run),
                "haelt_auf": stand["frei"] and stand["stichprobe_wartet"],
            })
        return aus

    @staticmethod
    def _pruefstand_der_stichprobe(args: dict[str, Any], dry_run: dict[str, Any]) -> list[dict[str, str]]:
        """Fehlt der Text, kann niemand ehrlich „Stimmt“ sagen. Dann steht da, wo er zu lesen ist, statt des allgemeinen Satzes."""
        zeilen = dry_run.get("pruefstand") or []
        if str(args.get("inhalt") or "").strip():
            return zeilen
        wo = f"Der Text liegt hier nicht vor. Lies ihn unter {args.get('page')}, bevor du klickst."
        return [{"status": "hinweis", "text": wo}] + [z for z in zeilen if z["text"] != OHNE_QUELLE]

    def _hake_stichprobe_ab(self, conn: sqlite3.Connection, prop: sqlite3.Row, daten: dict[str, Any], akteur: tuple[str, str], now: int) -> tuple[int, dict[str, Any]]:
        """„Stimmt“: ein Reviewer hat nachgesehen. Rolle und Not-Aus sind schon geprüft, „War falsch“ ist das vorhandene Nein."""
        proposal_id, notiz = prop["proposal_id"], daten.get("notiz", "").strip()
        mandant_check = pruefe_mandanten_allowlist(prop["mandant_id"], self.erlaubte_mandanten)
        if not mandant_check["erlaubt"]:
            return self._abweisen("decision.denied_tenant", 403, *akteur, {"proposal_id": proposal_id, "mandant_id": prop["mandant_id"], "grund": mandant_check["grund"]},
                                  now, {"outcome": "DENY", "code": mandant_check["code"], "grund": mandant_check["grund"]})
        fehler = "Bei 'stimmt' gehen nur notiz und display_hash." if set(daten) - {"decision", "notiz", "display_hash"} else pruefe_feldtext("notiz", notiz)
        if fehler:
            return self._abweisen("decision.rejected_bad_request", 400, *akteur, {"proposal_id": proposal_id, "grund": fehler}, now,
                                  {"error": "bad_request", "grund": fehler})
        if not prop["stichprobe"] or prop["gesehen_am"] is not None or prop["status"] != "AUTO_APPROVED":
            grund = "Das ist keine offene Stichprobe."
            return self._abweisen("decision.already_decided", 409, *akteur, {"proposal_id": proposal_id, "status": prop["status"], "grund": grund}, now,
                                  {"error": "already_decided", "grund": grund})
        _, abweisung = self._pruefe_gezeigte_karte(prop, daten.get("display_hash"), akteur, now)
        if abweisung:
            return abweisung
        conn.execute("UPDATE proposals SET gesehen_am = ? WHERE proposal_id = ?", (now, proposal_id))
        self._vormerken(conn, event="stufe1.stichprobe_stimmt", status_code=200, akteur_rolle=akteur[0], akteur_id=akteur[1], jetzt_ts=now,
                        details={"proposal_id": proposal_id, "mandant_id": prop["mandant_id"], "agent_id": prop["agent_id"], "tool_name": prop["tool_name"], "notiz": notiz})
        conn.commit()
        self._leere_outbox()
        return 200, {"status": "AUTO_APPROVED", "proposal_id": proposal_id, "stichprobe": "stimmt"}

    # Rückblick (27.12.): eine Woche nach einem Ja auf Stufe 3 liest ein Mensch den Grund von damals noch einmal.
    def _faelliger_rueckblick(self, conn: sqlite3.Connection, now: int, proposal_id: str | None = None) -> dict[str, Any] | None:
        """Der jüngste Grund, der alt genug und noch ungelesen ist, oder mit proposal_id genau dieser. None, wenn in den letzten 24 Stunden schon einer dran war.
        Nur was wirklich am Ziel ankam. Sonst gäbe es nichts, womit sich der Grund vergleichen lässt."""
        if conn.execute("SELECT 1 FROM approvals WHERE grund_gesehen_am > ?", (now - RUECKBLICK_PAUSE_SEK,)).fetchone():
            return None
        for r in conn.execute(
            "SELECT p.*, a.notiz, a.final_args_json, a.decided_by, a.decided_at, d.zustand_vorher_json FROM approvals a "
            "JOIN proposals p ON p.proposal_id = a.proposal_id JOIN dispatches d ON d.proposal_id = a.proposal_id "
            "WHERE p.stufe >= 3 AND p.status IN ('EXECUTED', 'RECONCILED_OK') AND a.decided_at <= ? AND a.grund_gesehen_am IS NULL "
            "ORDER BY a.decided_at DESC, a.rowid DESC", (now - RUECKBLICK_NACH_SEK,)).fetchall():
            # Einträge von vor dem 26.12. heißen EXECUTED, auch wenn es gar kein Ziel gab.
            if r["tool_name"] in WERKZEUGE_MIT_ZIEL and proposal_id in (None, r["proposal_id"]) and pruefe_mandanten_allowlist(r["mandant_id"], self.erlaubte_mandanten)["erlaubt"]:
                return self._baue_rueckblick(conn, r)
        return None

    def _baue_rueckblick(self, conn: sqlite3.Connection, r: sqlite3.Row) -> dict[str, Any]:
        """Der Grund im Wortlaut, was freigegeben wurde und was das Ziel heute sagt."""
        args, tool = json.loads(r["final_args_json"]), r["tool_name"]
        heute = self._lese_ziel_zustand_in_conn(conn, r["mandant_id"], str(args["campaign_id"]))
        # Der Stand direkt vor dem Schreiben, nicht der aus dem Antrag: beim Freigeben kann jemand die Kampagne geändert haben.
        freigegeben, stand = RUECKBLICK_TEXT[tool](args, json.loads(r["zustand_vorher_json"]), heute)
        felder = [("Kampagne", str(args["campaign_id"])), ("Freigegeben", freigegeben), ("Heute im Ziel", stand)]
        karte = {"proposal_id": r["proposal_id"], "mandant_id": r["mandant_id"], "tool_name": tool, "grund": r["notiz"], "von": r["decided_by"],
                 "felder": [{"label": label, "wert": wert} for label, wert in felder]}
        return {**karte, "decided_at": int(r["decided_at"]), "rueckblick": True, "display_hash": erzeuge_sha256_hash(karte)}

    def liste_rueckblick(self, *, jetzt_ts: float | None = None) -> list[dict[str, Any]]:
        """Höchstens ein Eintrag."""
        with self._connect() as conn:
            r = self._faelliger_rueckblick(conn, _uhr(jetzt_ts))
        return [r] if r else []

    def _beantworte_rueckblick(self, conn: sqlite3.Connection, prop: sqlite3.Row, daten: dict[str, Any], art: str, akteur: tuple[str, str], now: int) -> tuple[int, dict[str, Any]]:
        """„Hat dein Grund gestimmt?“ Ja oder Nein kommt ins Protokoll, sonst ändert sich nichts. Rolle und Not-Aus sind schon geprüft."""
        proposal_id = prop["proposal_id"]
        if set(daten) - {"decision", "display_hash"}:
            grund = f"Bei '{art}' geht nur display_hash."
            return self._abweisen("decision.rejected_bad_request", 400, *akteur, {"proposal_id": proposal_id, "grund": grund}, now,
                                  {"error": "bad_request", "grund": grund})
        karte = self._faelliger_rueckblick(conn, now, proposal_id)
        if not karte:
            grund = "Dieser Grund steht gerade nicht zum Nachlesen an."
            return self._abweisen("decision.already_decided", 409, *akteur, {"proposal_id": proposal_id, "status": prop["status"], "grund": grund}, now,
                                  {"error": "already_decided", "grund": grund})
        abweisung = self._pruefe_gezeigte_karte(prop, daten.get("display_hash"), akteur, now, karte["display_hash"])[1]
        if abweisung:
            return abweisung
        conn.execute("UPDATE approvals SET grund_gesehen_am = ?, grund_stimmte = ? WHERE proposal_id = ?", (now, GRUND_URTEILE[art], proposal_id))
        self._vormerken(conn, event=f"rueckblick.{art}", status_code=200, akteur_rolle=akteur[0], akteur_id=akteur[1], jetzt_ts=now,
                        details={"proposal_id": proposal_id, "mandant_id": prop["mandant_id"], "tool_name": prop["tool_name"], "notiz": karte["grund"],
                                 "heute_im_ziel": karte["felder"][-1]["wert"]})
        conn.commit()
        self._leere_outbox()
        return 200, {"status": prop["status"], "proposal_id": proposal_id, "rueckblick": art}

    def _pruefe_gezeigte_karte(self, prop: sqlite3.Row, gezeigt: Any, akteur: tuple[str, str], now: int,
                               display_hash: str | None = None) -> tuple[str, tuple[int, dict[str, Any]] | None]:
        """Vergleicht den display_hash des Klicks mit dem der Karte, zeitkonstant. Gibt den Hash und, wenn er nicht passt, die Abweisung zurück."""
        display_hash = display_hash or berechne_display_hash(prop["mandant_id"], prop["tool_name"], json.loads(prop["args_json"]), json.loads(prop["validate_only_json"]))
        if not isinstance(gezeigt, str) or not gezeigt:
            grund = "display_hash fehlt. Freigeben geht nur mit dem Hash der angezeigten Karte."
            return display_hash, self._abweisen("decision.display_hash_missing", 400, *akteur, {"proposal_id": prop["proposal_id"], "grund": grund}, now,
                                                {"error": "display_hash_missing", "grund": grund})
        if not hmac.compare_digest(gezeigt.encode("utf-8"), display_hash.encode("utf-8")):
            grund = "Die Karte hat sich seit dem Anzeigen geändert. Bitte neu laden und erneut prüfen."
            return display_hash, self._abweisen("decision.display_mismatch", 409, *akteur, {"proposal_id": prop["proposal_id"], "grund": grund}, now,
                                                {"error": "display_mismatch", "grund": grund})
        return display_hash, None

    def liste_probelauf(self) -> list[dict[str, Any]]:
        """Alle Bereiche mit internen Werkzeugen, in denen schon etwas vorgeschlagen wurde, mit Zähler und Schalter."""
        with self._connect() as conn:
            return [
                self._stufe1_stand(conn, r["mandant_id"], r["agent_id"], r["tool_name"])
                for r in conn.execute("SELECT DISTINCT mandant_id, agent_id, tool_name FROM proposals ORDER BY 1, 2, 3").fetchall()
                if bewerte_risiko(bestimme_server_risikofaktoren(r["tool_name"]))["stufe"] == 1
            ]

    def liste_ohne_klick(self, limit: int = 50) -> dict[str, Any]:
        """Was auf Stufe 1 ohne Klick durchging und noch nicht als falsch gemeldet ist, das Neueste zuerst."""
        with self._connect() as conn:
            gesamt = conn.execute("SELECT COUNT(*) FROM proposals WHERE status = 'AUTO_APPROVED'").fetchone()[0]
            zeilen = conn.execute("SELECT proposal_id, mandant_id, agent_id, tool_name, args_json, created_at FROM proposals "
                                  "WHERE status = 'AUTO_APPROVED' ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)).fetchall()
        return {"gesamt": gesamt, "faelle": [
            {**{f: r[f] for f in ("proposal_id", "mandant_id", "agent_id", "tool_name", "created_at")},
             "karte": baue_karte(r["tool_name"], json.loads(r["args_json"]))} for r in zeilen]}

    def stelle_automatik(self, token: str | None, daten: dict[str, Any], *, jetzt_ts: float | None = None) -> tuple[int, dict[str, Any]]:
        """POST /v1/stufe1: ein Reviewer schaltet Stufe 1 für einen Bereich ein oder aus, mit Begründung.

        Einschalten geht nur nach bestandenem Probelauf und nur für Werkzeuge, die von der Sache her Stufe 1 sind."""
        akteur = self.identifiziere_akteur(token)
        now = _uhr(jetzt_ts)
        if not akteur or akteur[0] != "reviewer":
            return self._abweisen(
                "stufe1.forbidden" if akteur else "stufe1.unauthorized", 403 if akteur else 401,
                akteur[0] if akteur else "unbekannt", akteur[1] if akteur else "unbekannt",
                {"grund": "Stufe 1 nur mit Reviewer-Token."}, now,
                {"error": "forbidden" if akteur else "unauthorized", "grund": "Stufe 1 nur mit Reviewer-Token."},
            )
        rolle, akteur_id = akteur
        daten, form_fehler = lies_anfrage(daten, ("aktion", "mandant_id", "agent_id", "tool_name", "grund"))
        aktion = daten.get("aktion", "").strip().lower()
        mandant_id, tool_name = _bereich(daten)
        agent_id = daten.get("agent_id", "").strip()
        grund = daten.get("grund", "").strip()
        bereich = {"mandant_id": mandant_id, "agent_id": agent_id, "tool_name": tool_name}
        kennung_fehler = form_fehler or next(filter(None, (pruefe_feldtext(f, w) for f, w in bereich.items())), None)
        if kennung_fehler:  # Fund 9 (24.12.): der Wert selbst kommt nicht ins Protokoll
            return self._abweisen("stufe1.bad_request", 400, rolle, akteur_id, {"grund": kennung_fehler}, now,
                                  {"error": "bad_request", "grund": kennung_fehler})
        fehler = "aktion muss 'einschalten' oder 'ausschalten' sein." if aktion not in ("einschalten", "ausschalten") else (
            pruefe_feldtext("notiz", grund) or pruefe_begruendung(grund))
        if fehler:
            return self._abweisen("stufe1.bad_request", 400, rolle, akteur_id, {**bereich, "grund": fehler}, now,
                                  {"error": "bad_request", "grund": fehler})
        ein = aktion == "einschalten"
        mandant_check = pruefe_mandanten_allowlist(mandant_id, self.erlaubte_mandanten)
        if ein and not mandant_check["erlaubt"]:  # Ausschalten geht weiter, auch wenn der Mandant inzwischen entzogen ist
            return self._abweisen("stufe1.denied_tenant", 403, rolle, akteur_id, {**bereich, "grund": mandant_check["grund"]}, now,
                                  {"error": mandant_check["code"], "grund": mandant_check["grund"]})
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            now = _uhr(jetzt_ts)
            stand = self._stufe1_stand(conn, mandant_id, agent_id, tool_name)
            not_aus = self._not_aus_in_conn(conn)
            intern = bewerte_risiko(bestimme_server_risikofaktoren(tool_name))["stufe"] == 1
            # Fund 3 (24.12.): ohne Regel gibt es nichts auszuschalten. Ein Vertipper darf nicht wie ein Erfolg aussehen.
            erlaubt = intern and ((stand["reif"] and not not_aus["aktiv"]) if ein else stand["seit"] is not None)
            if erlaubt:
                conn.execute(
                    "INSERT INTO stufe1_regeln (mandant_id, agent_id, tool_name, aktiv, seit, von, grund, bekannt_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(mandant_id, agent_id, tool_name) DO UPDATE SET aktiv = excluded.aktiv, seit = excluded.seit, "
                    "von = excluded.von, grund = excluded.grund, bekannt_json = excluded.bekannt_json",
                    (mandant_id, agent_id, tool_name, int(ein), now, akteur_id, grund,
                     json.dumps(self._stufe1_faelle(conn, mandant_id, agent_id, tool_name)[2])))
                self._vormerken(conn, event="stufe1.eingeschaltet" if ein else "stufe1.ausgeschaltet", status_code=200, akteur_rolle=rolle,
                                akteur_id=akteur_id, details={**bereich, "treffer": stand["treffer"], "gesamt": stand["gesamt"], "grund": grund}, jetzt_ts=now)
                stand = self._stufe1_stand(conn, mandant_id, agent_id, tool_name)
        if not erlaubt and intern and not ein:
            warum = "Für diesen Mandanten, Agenten und dieses Werkzeug war Stufe 1 nie eingeschaltet. Bitte die Schreibweise prüfen."
            return self._abweisen("stufe1.nicht_eingeschaltet", 409, rolle, akteur_id, {**bereich, "grund": warum}, now,
                                  {"error": "nicht_eingeschaltet", "grund": warum})
        if not erlaubt and intern and not_aus["aktiv"]:
            return self._not_aus_abweisung("stufe1.not_aus", rolle, akteur_id, bereich, now, not_aus)
        if not erlaubt:
            warum = (f"{stand['treffer']} von {stand['gesamt']} Fällen ohne Abweichung. Nötig sind {PROBELAUF_FAELLE} von {PROBELAUF_FAELLE}."
                     if intern else "Dieses Werkzeug kostet Geld, geht nach außen oder ist unbekannt. Es bleibt immer beim Menschen.")
            return self._abweisen("stufe1.nicht_reif", 409, rolle, akteur_id, {**bereich, "grund": warum}, now,
                                  {"error": "nicht_reif", "grund": warum})
        self._leere_outbox()
        return 200, stand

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
            {"error": "not_aus_aktiv", "grund": f"Not-Aus gilt. Grund: {stand.get('grund')}"},
        )

    def loese_not_aus(self, token: str | None, grund: str, *, jetzt_ts: float | None = None) -> tuple[int, dict[str, Any]]:
        return self._setze_not_aus(token, grund, True, jetzt_ts)

    def hebe_not_aus_auf(self, token: str | None, grund: str, *, jetzt_ts: float | None = None) -> tuple[int, dict[str, Any]]:
        return self._setze_not_aus(token, grund, False, jetzt_ts)

    def _setze_not_aus(self, token: str | None, grund: str, aktiv: bool, jetzt_ts: float | None) -> tuple[int, dict[str, Any]]:
        akteur = self.identifiziere_akteur(token)
        now = _uhr(jetzt_ts)
        aktion = "ausloesen" if aktiv else "aufheben"
        if not akteur or akteur[0] != "reviewer":
            return self._abweisen(
                "not_aus.forbidden_role" if akteur else "not_aus.unauthorized",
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
                "INSERT INTO not_aus (id, aktiv, grund, seit, von) VALUES (1, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET aktiv = excluded.aktiv, grund = excluded.grund, seit = excluded.seit, von = excluded.von",
                (1 if aktiv else 0, grund, now, akteur_id),
            )
            if aktiv:  # Jedes offene Ticket ist ab jetzt entwertet, auch nach dem Aufheben. Ein Stempel, keine Uhrzeit (Technik-Prüfer, 26.12.)
                conn.execute("UPDATE approvals SET vor_not_aus = 1 WHERE status = 'APPROVED'")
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
        """POST /v1/proposals/{id}/decide — Nur REVIEWER_TOKEN erlaubt; approve, edit oder reject.
        Bei einer Stichprobe von Stufe 1 auch stimmt, das Gegenstück ist reject. Beim Rückblick grund_stimmte oder grund_stimmte_nicht."""
        akteur = self.identifiziere_akteur(token)
        now = _uhr(jetzt_ts)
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

        daten, form_fehler = lies_anfrage(daten, ENTSCHEID_FELDER)
        art = daten.get("decision", "").strip().lower()
        if "edited_args" in daten and art != "edit":
            form_fehler = "edited_args geht nur mit decision='edit'. Sonst gälte der alte Wert, ohne dass es jemand merkt."
        if form_fehler:
            return self._abweisen("decision.rejected_bad_request", 400, rolle, akteur_id, {"proposal_id": proposal_id, "grund": form_fehler}, now,
                                  {"error": "bad_request", "grund": form_fehler})

        with self._connect() as conn:
            if art != "reject":  # nur Ablehnen geht im Not-Aus. Eine neue Entscheidungsart ist damit von selbst angehalten.
                # Fremdprüfer 21.12.: Not-Aus in derselben Schreib-Transaktion wie die Freigabe prüfen
                conn.execute("BEGIN IMMEDIATE")
                now = _uhr(jetzt_ts)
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

            if art == "stimmt":
                return self._hake_stichprobe_ab(conn, prop, daten, akteur, now)
            if art in GRUND_URTEILE:
                return self._beantworte_rueckblick(conn, prop, daten, art, akteur, now)

            entscheidung = art
            # Fund F6 (17.12.): eine Ablehnung zählt auch nach Fristende und sperrt den Inhalt. Freigeben bleibt dann 410.
            # Abgelaufen heißt hier: Frist vorbei, noch nie entschieden (kein Eintrag in approvals).
            ablehnen_nach_frist = entscheidung == "reject" and (
                now > int(prop["proposal_expires_at"]) or prop["status"] == "EXPIRED"
            ) and not conn.execute("SELECT 1 FROM approvals WHERE proposal_id = ?", (proposal_id,)).fetchone()
            # Ein Entwurf, der auf Stufe 1 ohne Klick durchging, lässt sich als falsch melden: dasselbe Nein, nur im Nachhinein und mit Grund
            war_falsch = entscheidung == "reject" and prop["status"] == "AUTO_APPROVED"
            if prop["status"] != "PENDING_APPROVAL" and not war_falsch and not (ablehnen_nach_frist and prop["status"] == "EXPIRED"):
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

            # 23.12.: die Allowlist gilt auch beim Freigeben, falls der Mandant seit dem Vorschlag entzogen wurde. Ablehnen geht weiter.
            mandant_check = pruefe_mandanten_allowlist(prop["mandant_id"], self.erlaubte_mandanten)
            if entscheidung != "reject" and not mandant_check["erlaubt"]:
                return self._abweisen(
                    "decision.denied_tenant",
                    403,
                    rolle,
                    akteur_id,
                    {"proposal_id": proposal_id, "mandant_id": prop["mandant_id"], "grund": mandant_check["grund"]},
                    now,
                    {"outcome": "DENY", "code": mandant_check["code"], "grund": mandant_check["grund"]},
                )

            notiz = daten.get("notiz", "").strip()
            original_args = json.loads(prop["args_json"])
            reichweite = daten.get("reichweite", "inhalt")
            ziel = ziel_einer_aktion(original_args)
            if reichweite != "inhalt" and not (reichweite == "ziel" and entscheidung == "reject" and ziel):
                grund = "reichweite ist 'inhalt' oder, nur beim Ablehnen einer Seite oder Kampagne, 'ziel'."
                return self._abweisen("decision.rejected_bad_request", 400, rolle, akteur_id, {"proposal_id": proposal_id, "grund": grund}, now,
                                      {"error": "bad_request", "grund": grund})

            if entscheidung == "reject":
                # Fund 7 (24.12.): auch die Notiz einer Ablehnung bleibt für immer im Protokoll. Leer darf sie sein.
                notiz_fehler = pruefe_feldtext("notiz", notiz) or (pruefe_begruendung(notiz) if war_falsch else None)
                if notiz_fehler:
                    return self._abweisen(
                        "decision.rejected_bad_request", 400, rolle, akteur_id, {"proposal_id": proposal_id, "grund": notiz_fehler}, now,
                        {"error": "bad_request", "grund": notiz_fehler},
                    )
                if conn.execute(
                    "UPDATE proposals SET status = 'REJECTED' WHERE proposal_id = ? AND status IN ('PENDING_APPROVAL', 'EXPIRED', 'AUTO_APPROVED')", (proposal_id,)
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
                    VALUES (?, 'REJECTED', ?, ?, ?, NULL, ?, ?)
                    """,
                    (proposal_id, "war_falsch" if war_falsch else "abgelehnt", notiz or "Abgelehnt durch Reviewer.", json.dumps(original_args), akteur_id, now),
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
                if reichweite == "ziel":
                    conn.execute("INSERT INTO blocked_targets (mandant_id, tool_name, ziel, notiz, von, seit) VALUES (?, ?, ?, ?, ?, ?) "
                                 "ON CONFLICT DO UPDATE SET notiz = excluded.notiz WHERE blocked_targets.notiz = ''",  # der erste Grund bleibt stehen
                                 (prop["mandant_id"], prop["tool_name"], ziel[1], notiz, akteur_id, now))
                    self._verwirf_freigaben_zum_ziel(conn, prop["mandant_id"], prop["tool_name"], ziel, rolle, akteur_id, now)
                self._vormerken(  # F4: Eintrag in derselben Transaktion wie Ablehnung und Sperre
                    conn,
                    event="stufe1.war_falsch" if war_falsch else "decision.rejected",
                    status_code=200,
                    akteur_rolle=rolle,
                    akteur_id=akteur_id,
                    details={
                        "proposal_id": proposal_id,
                        "vorschlag_id": prop["vorschlag_id"],
                        "payload_hash": rejected_hash,
                        "notiz": notiz,
                        "reichweite": reichweite,
                    },
                    jetzt_ts=now,
                )
                conn.commit()
                self._leere_outbox()
                return 200, {
                    "status": "REJECTED",
                    "proposal_id": proposal_id,
                    "gesperrt_gegen_wiederholung": True,
                    "reichweite": reichweite,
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

            edited_args = daten.get("edited_args")
            wurde_editiert = entscheidung == "edit"
            if wurde_editiert and (not isinstance(edited_args, dict) or not edited_args):
                grund = "Bei decision='edit' muss edited_args ein JSON-Objekt sein."
                return self._abweisen("decision.rejected_bad_request", 400, rolle, akteur_id, {"proposal_id": proposal_id, "grund": grund}, now,
                                      {"error": "bad_request", "grund": grund})
            # Schema, Ziel, Pflichtgrund und Pflichtinhalt nach den Regeln von jetzt, auch für eine Karte von vor einer Änderung der Regeln
            stufe = stufe_heute(prop["tool_name"], int(prop["stufe"]))
            final_args, code, grund = pruefe_vorgang(prop["mandant_id"], prop["tool_name"], {**original_args, **(edited_args or {})}, stufe, notiz)
            zitat = next((z["text"] for z in json.loads(prop["validate_only_json"] or "{}").get("pruefstand") or [] if z["status"] == "zitat"), "")
            agententexte = "\n".join([zitat, *(str(v) for k, v in original_args.items() if k in FLIESSTEXT_FELDER)])  # jeder Text des Agenten, nicht nur die Begründung
            if code != "note_required" and stufe >= 3 and abgeschrieben(notiz, agententexte):
                code, grund = "note_required", "Das ist der Text des Agenten. Schreib in eigenen Worten, warum es in Ordnung ist."
            if code == "note_required":
                return self._abweisen("decision.note_required_blocked", 400, rolle, akteur_id, {"proposal_id": proposal_id, "stufe": stufe, "grund": grund}, now,
                                      {"error": code, "grund": grund})
            if code == "inhalt_fehlt":  # Stufe 3 nur mit konkretem Inhalt
                return self._abweisen("decision.inhalt_fehlt", 400, rolle, akteur_id, {"proposal_id": proposal_id, "stufe": stufe, "grund": grund}, now,
                                      {"error": code, "grund": grund})
            if code and wurde_editiert:
                grund = f"Ungültige edited_args: {grund}"
                return self._abweisen("decision.rejected_bad_request", 400, rolle, akteur_id, {"proposal_id": proposal_id, "grund": grund}, now,
                                      {"error": "bad_request", "grund": grund})
            if not wurde_editiert:
                final_args = original_args  # genau das stand auf der Karte
            if code:
                grund = f"Seit dem Vorschlag gelten strengere Regeln. {grund} Bitte neu vorschlagen lassen."
                return self._abweisen("decision.denied_rule", 409, rolle, akteur_id, {"proposal_id": proposal_id, "code": code, "grund": grund}, now,
                                      {"error": "regel_strenger", "grund": grund})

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
            if wurde_editiert and prop["tool_name"] in WERKZEUGE_MIT_ZIEL:
                letzte_ts = aktueller_zustand.get("last_budget_change_at") if prop["tool_name"] == "google_ads.set_budget" else None
                stunden_her = ((now - int(letzte_ts)) / 3600.0) if letzte_ts is not None else None
                cooldown = pruefe_ads_budget_cooldown(stunden_her, mindest_stunden=12.0)
                # Eine Korrektur bleibt eine, wenn nichts geändert wurde. Beim Ändern entsteht keine: das stand nicht auf der Karte.
                ist_korrektur = json.loads(prop["validate_only_json"]).get("korrektur") and final_args == original_args
                if not cooldown["erlaubt"] and not ist_korrektur:
                    return self._abweisen(
                        "decision.denied_ads_cooldown",
                        409,
                        rolle,
                        akteur_id,
                        {"proposal_id": proposal_id, "code": cooldown["code"], "grund": cooldown["grund"]},
                        now,
                        {"error": cooldown["code"], "grund": cooldown["grund"]},
                    )
                dry_run_edit = self._trockenlauf(prop["tool_name"], aktueller_zustand, final_args)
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

            offen = self.offen_am_ziel(conn, prop["mandant_id"], final_args, proposal_id)
            if offen is not None:
                grund = self._warum_warten(offen)
                return self._abweisen("decision.blocked_target_unknown", 409, rolle, akteur_id, {"proposal_id": proposal_id, "offen": offen["proposal_id"], "grund": grund}, now,
                                      {"error": "ziel_unklar", "grund": grund})

            # Lücke 1 (24.12.): beim Klick noch einmal nachlesen. Eine Aussage über eine andere Kampagne deckt der State-Witness nicht ab.
            falsch = self._falsche_aussage(conn, prop)
            if falsch:
                return self._abweisen(
                    "decision.denied_claim", 409, rolle, akteur_id, {"proposal_id": proposal_id, "grund": falsch}, now,
                    {"error": "behauptung_widerlegt", "grund": falsch + " Bitte neu vorschlagen lassen."},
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
            display_hash, abweisung = self._pruefe_gezeigte_karte(prop, daten.get("display_hash"), akteur, now)
            if abweisung:
                return abweisung

            ticket = signiere_ticket(
                proposal_id=proposal_id,
                mandant_id=prop["mandant_id"],
                tool_name=prop["tool_name"],
                args=final_args,
                ziel_zustand_vorher=aktueller_zustand,
                freigegeben_von=akteur_id,
                idempotency_key=str(prop["idempotency_key"]).split("\x1f")[-1],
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
            sperrgrund = self._sperrgrund_in_conn(conn, prop["mandant_id"], prop["vorschlag_id"], final_hash, prop["tool_name"], final_args)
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
        now = _uhr(jetzt_ts)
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
        now = _uhr(jetzt_ts)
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
        daten, form_fehler = lies_anfrage(daten, AUSFUEHR_FELDER)
        if form_fehler:
            return self._abweisen("execute.bad_request", 400, rolle, akteur_id, {"grund": form_fehler}, now, {"error": "bad_request", "grund": form_fehler})
        ticket = daten.get("ticket")
        mandant_id, tool_name = _bereich(daten)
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
            now = _uhr(jetzt_ts)
            # Not-Aus (21.12.): in derselben Transaktion wie der Ticket-Verbrauch geprüft, das Ticket bleibt unverbraucht
            stand = self._not_aus_in_conn(conn)
            if stand["aktiv"]:
                conn.execute("ROLLBACK")
                return self._not_aus_abweisung("execute.not_aus_aktiv", rolle, akteur_id, {"mandant_id": mandant_id}, now, stand)
            # Fremdprüfer 21.12.: ein Ticket von vor dem letzten Not-Aus gilt nicht mehr, auch nach dem Aufheben
            if isinstance(ticket, dict) and conn.execute("SELECT 1 FROM approvals WHERE proposal_id = ? AND status = 'APPROVED' AND vor_not_aus = 1",
                                                         (str(ticket.get("proposal_id")),)).fetchone():
                conn.execute("ROLLBACK")
                return self._abweisen(
                    "execute.ticket_vor_not_aus", 409, rolle, akteur_id,
                    {"mandant_id": mandant_id, "proposal_id": str(ticket.get("proposal_id"))}, now,
                    {"error": "ticket_vor_not_aus", "grund": "Das Ticket stammt von vor dem letzten Not-Aus. Bitte neu vorschlagen, mit neuem idempotency_key."},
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
            # 23.12.: die Allowlist gilt auch für ein schon ausgestelltes Ticket. Es bleibt unverbraucht.
            mandant_check = pruefe_mandanten_allowlist(mandant_id, self.erlaubte_mandanten)
            if not mandant_check["erlaubt"]:
                conn.execute("ROLLBACK")
                return self._abweisen(
                    "execute.denied_tenant",
                    403,
                    rolle,
                    akteur_id,
                    {"proposal_id": proposal_id, "mandant_id": mandant_id, "grund": mandant_check["grund"]},
                    now,
                    {"outcome": "DENY", "code": mandant_check["code"], "error": mandant_check["code"], "grund": mandant_check["grund"]},
                )
            # Sperre auch gegen ein schon ausgestelltes Ticket (I3b): wurde der Inhalt nach der Freigabe abgelehnt, wird nichts geschrieben
            vorschlag_zeile = conn.execute("SELECT * FROM proposals WHERE proposal_id = ?", (proposal_id,)).fetchone()
            if vorschlag_zeile is None:  # ohne Vorschlag sind weder Sperre noch Aussagen prüfbar
                conn.execute("ROLLBACK")
                grund = "Zu diesem Ticket gibt es keinen Vorschlag in der Datenbank. Nichts wurde geändert."
                return self._abweisen("execute.missing_proposal", 409, rolle, akteur_id, {"proposal_id": proposal_id, "grund": grund}, now,
                                      {"error": "vorschlag_fehlt", "grund": grund})
            ausfuehr_hash = erzeuge_sperr_hash(mandant_id, tool_name, args)
            sperrgrund = self._sperrgrund_in_conn(conn, mandant_id, str(vorschlag_zeile["vorschlag_id"]), ausfuehr_hash, tool_name, args)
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
                freigabe = conn.execute("SELECT status FROM approvals WHERE proposal_id = ?", (proposal_id,)).fetchone()
                conn.execute("ROLLBACK")
                if freigabe and freigabe["status"] == "EXPIRED":  # 23.12.: verworfen ist nicht verbraucht, der Grund muss stimmen
                    grund = "Die Freigabe wurde verworfen und nie ausgeführt. Bitte neu vorschlagen."
                    return self._abweisen(
                        "execute.blocked_ticket_verworfen", 409, rolle, akteur_id,
                        {"proposal_id": proposal_id, "grund": grund}, now,
                        {"error": "ticket_verworfen", "grund": grund},
                    )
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

            # Ein Ja von gestern hebt keine Regel von heute auf (30.12.): Schema, Ziel, Pflichtgrund und Pflichtinhalt gelten auch für ein altes Ticket
            notiz = conn.execute("SELECT notiz FROM approvals WHERE proposal_id = ?", (proposal_id,)).fetchone()["notiz"]
            _, code, grund = pruefe_vorgang(mandant_id, tool_name, args, int(vorschlag_zeile["stufe"]), notiz)
            if code:
                conn.execute("ROLLBACK")
                grund = f"Seit der Freigabe gelten strengere Regeln. {grund} Nichts wurde geändert. Bitte neu vorschlagen lassen."
                return self._abweisen("execute.denied_rule", 409, rolle, akteur_id, {"proposal_id": proposal_id, "code": code, "grund": grund}, now,
                                      {"error": "regel_strenger", "grund": grund})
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
            offen = self.offen_am_ziel(conn, mandant_id, args, proposal_id)
            if offen is not None:
                conn.execute("ROLLBACK")
                grund = f"{self._warum_warten(offen)} Nichts wurde geändert, das Ticket gilt noch."
                return self._abweisen("execute.blocked_target_unknown", 409, rolle, akteur_id, {"proposal_id": proposal_id, "offen": offen["proposal_id"], "grund": grund}, now,
                                      {"error": "ziel_unklar", "grund": grund})
            # Fund 5 (24.12.): die Freigabe stützt sich auf die Aussagen des Agenten. Stimmt eine jetzt nicht mehr, wird nichts geschrieben,
            # und das Ticket bleibt durch den Rollback unverbraucht. Der State-Witness deckt nur die Kampagne auf der Karte ab.
            falsch = self._falsche_aussage(conn, vorschlag_zeile)
            if falsch:
                conn.execute("ROLLBACK")
                return self._abweisen(
                    "execute.denied_claim", 409, rolle, akteur_id, {"proposal_id": proposal_id, "grund": falsch}, now,
                    {"error": "behauptung_widerlegt", "grund": falsch + " Nichts wurde geändert. Bitte neu vorschlagen lassen."},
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
            self._laeuft.add(proposal_id)  # vor dem COMMIT, sonst gilt der Vorgang einen Moment lang als verwaist
            try:
                conn.execute("COMMIT")
            except Exception:
                self._laeuft.discard(proposal_id)
                raise
        except Exception:
            if conn.in_transaction:  # Senior-Review k1: ROLLBACK ohne Transaktion verdeckt sonst den echten Fehler
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
        try:
            try:
                self._leere_outbox()
            except Exception as err:  # Erst das Protokoll, dann die Änderung. Der Aufruf ging nie raus, also ist das ein klares Nein.
                grund = f"Das Protokoll war nicht beschreibbar ({type(err).__name__}). Der Aufruf ging nicht raus, nichts geändert."
                return self._halte_ergebnis_fest(proposal_id, "FAILED_DEFINITE", "execute.failed_definite", 503, rolle, akteur_id, {"grund": grund}, now, ging_raus=False) or (
                    503, {"error": "protokoll_klemmt", "status": "FAILED_DEFINITE", "proposal_id": proposal_id, "grund": f"{grund} Bitte neu vorschlagen lassen."})
            return self._sende_einmal(mandant_id, tool_name, args, campaign_id, aktueller_zustand, proposal_id, now, rolle, akteur_id)
        finally:
            self._laeuft.discard(proposal_id)

    def _angehalten(self, conn: sqlite3.Connection, mandant_id: str, tool_name: str, args: dict[str, Any], proposal_id: str) -> str | None:
        """Der letzte Blick, in derselben Transaktion wie das Schreiben (fremder Blick 30.12.): Kam der Not-Aus oder ein Nein, während das Ticket
        verbraucht und das Protokoll geschrieben wurde? Nur vor dem Aufruf zu fragen reichte nicht, solange zwei auf die Datenbank warten."""
        if self._not_aus_in_conn(conn)["aktiv"]:
            return "kurz vor dem Schreiben kam der Not-Aus"
        zeile = conn.execute("SELECT vorschlag_id FROM proposals WHERE proposal_id = ?", (proposal_id,)).fetchone()
        vid = zeile["vorschlag_id"] if zeile else ""  # ohne Vorschlag schreibt nur testlauf.py direkt, Not-Aus und Sperre nach Inhalt gelten auch dort
        return self._sperrgrund_in_conn(conn, mandant_id, vid, erzeuge_sperr_hash(mandant_id, tool_name, args), tool_name, args)

    def _sende_einmal(self, mandant_id: str, tool_name: str, args: dict[str, Any], campaign_id: str, aktueller_zustand: dict[str, Any],
                      proposal_id: str, now: int, rolle: str, akteur_id: str) -> tuple[int, dict[str, Any]]:
        """Der Schreibaufruf und sein Ergebnis. Ab hier ist das Ticket verbraucht, der Vorgang steht auf EXECUTING."""
        beginn = time.monotonic()

        # Genau ein Schreibaufruf. Kein stiller Neuversuch, egal was passiert.
        try:
            neuer_zustand = self.ziel_schreiben(
                mandant_id=mandant_id, tool_name=tool_name, args=args, campaign_id=campaign_id,
                zustand_vorher=aktueller_zustand, proposal_id=proposal_id, jetzt_ts=now,
            )
        except ZielAbgelehnt as err:
            return self._halte_ergebnis_fest(proposal_id, "FAILED_DEFINITE", "execute.failed_definite", 409, rolle, akteur_id,
                                             {"grund": f"Zielsystem hat abgelehnt, nichts geändert: {err}"}, now, beginn=beginn) or (
                409, {"error": "target_rejected", "status": "FAILED_DEFINITE", "proposal_id": proposal_id,
                      "grund": f"Zielsystem hat abgelehnt, nichts geändert: {err}. Korrektur braucht einen neuen Vorschlag."})
        except Exception as err:  # Zeitüberschreitung, Abbruch, 5xx, alles Unbekannte: fail-closed als OUTCOME_UNKNOWN
            return self._halte_ergebnis_fest(proposal_id, "OUTCOME_UNKNOWN", "execute.outcome_unknown", 504, rolle, akteur_id,
                                             {"grund": f"Ergebnis unbekannt ({type(err).__name__}). Kein Neuversuch, Lese-Abgleich folgt."}, now,
                                             beginn=beginn) or (
                504, {"error": "outcome_unknown", "status": "OUTCOME_UNKNOWN", "proposal_id": proposal_id,
                      "grund": "Ob die Änderung angekommen ist, ist offen. Es gibt keinen Neuversuch. Der Lese-Abgleich klärt es."})

        # Technik-Prüfer (26.12.): Ohne Zielsystem ist nichts ausgeführt, nur das Ticket verbraucht und der Eintrag geschrieben.
        ohne_ziel = neuer_zustand.get("simuliert") is False
        status, event = ("LOGGED_ONLY", "execute.logged_only") if ohne_ziel else ("EXECUTED", "execute.succeeded")
        return self._halte_ergebnis_fest(proposal_id, status, event, 200, rolle, akteur_id, {
            "mandant_id": mandant_id,
            "tool_name": tool_name,
            "payload_hash": erzeuge_payload_hash(mandant_id, tool_name, args),
            "neuer_zustand": neuer_zustand,
        }, now, beginn=beginn, ohne_ziel=ohne_ziel) or (200, {
            "status": status,
            "proposal_id": proposal_id,
            "neuer_zustand": neuer_zustand,
            "ticket_verbraucht": True,
        })

    def _halte_ergebnis_fest(self, proposal_id: str, status: str, event: str, code: int, rolle: str, akteur_id: str,
                             details: dict[str, Any], now: int, *, beginn: float | None = None, ohne_ziel: bool = False, ging_raus: bool = True) -> tuple[int, dict[str, Any]] | None:
        """Speichert das Ergebnis. None heißt: steht in der Datenbank. Sonst die Antwort „Ausgang unklar“ (Technik-Prüfer, 26.12.).
        Klemmt auch der Vermerk „unklar“, bleibt der Vorgang auf EXECUTING, und hole_verwaiste holt ihn ohne Neustart.
        Unklar ist der Ausgang ab dem Ende des Aufrufs (beginn, monotone Uhr), nicht ab dem Klick."""
        seit = now + (0 if beginn is None else int(time.monotonic() - beginn))
        unklar = False
        for _ in range(2):
            try:
                self._setze_ergebnis(proposal_id, status, event, code, rolle, akteur_id, details, now,
                                     unklar_seit=seit if status == "OUTCOME_UNKNOWN" else None, ohne_ziel=ohne_ziel)
                gespeichert = True
            except SpaetesErgebnis as err:
                return 504, {"error": "outcome_unknown", "status": "OUTCOME_UNKNOWN", "proposal_id": proposal_id,
                             "grund": f"Der Vorgang war schon entschieden, als das Ergebnis kam ({err}). Beides steht im Protokoll. Bitte im Zielsystem nachsehen."}
            except Exception as err:  # noqa: BLE001
                fehler = type(err).__name__
                gespeichert = self._status_steht(proposal_id, status)  # Klemmte nur das Übertragen ins Protokoll, liegt der Eintrag in der Outbox.
            if gespeichert:
                if unklar:
                    break
                return None
            if ging_raus and not ohne_ziel and status != "OUTCOME_UNKNOWN":
                # Der Aufruf kann angekommen sein, sein Ergebnis steht nirgends: dann ist der Ausgang unklar. In den anderen Fällen
                # gibt es nichts, was angekommen sein könnte, also dasselbe noch einmal.
                unklar, status, event, code = True, "OUTCOME_UNKNOWN", "execute.outcome_unknown", 504
                details = {"grund": f"Das Gate konnte das Ergebnis nicht speichern ({fehler}). Kein Neuversuch, Lese-Abgleich folgt."}
        else:
            print(f"Ergebnis von {proposal_id} nicht gespeichert: {fehler}", file=sys.stderr)
        if not ging_raus:
            self._nie_gesendet.add(proposal_id)
            return 503, {"error": "protokoll_klemmt", "status": "EXECUTING", "proposal_id": proposal_id,
                         "grund": "Der Aufruf ging nicht raus, nichts geändert. Das Gate konnte aber auch das noch nicht speichern und holt es nach."}
        if ohne_ziel:
            return 504, {"error": "outcome_unknown", "status": "EXECUTING", "proposal_id": proposal_id,
                         "grund": "Nach außen ist nichts passiert, für dieses Werkzeug gibt es kein Zielsystem. Der Eintrag ließ sich noch nicht speichern und kommt nach."}
        return 504, {"error": "outcome_unknown", "status": "OUTCOME_UNKNOWN", "proposal_id": proposal_id,
                     "grund": "Der Aufruf ging raus, aber das Gate konnte das Ergebnis nicht speichern. Bitte nicht neu vorschlagen. Der Lese-Abgleich klärt es."}

    def _status_steht(self, proposal_id: str, status: str) -> bool:
        try:
            with self._connect() as conn:
                zeile = conn.execute("SELECT status FROM proposals WHERE proposal_id = ?", (proposal_id,)).fetchone()
            return bool(zeile and zeile["status"] == status)
        except sqlite3.Error:
            return False

    def _setze_ergebnis(self, proposal_id: str, status: str, event: str, code: int, rolle: str, akteur_id: str,
                        details: dict[str, Any], now: int, *, unklar_seit: int | None = None, ohne_ziel: bool = False) -> None:
        """Ergebnis eines Aufrufs festhalten: Status und Protokoll in einer Transaktion (Outbox)."""
        with self._connect() as conn:
            # Nur ein laufender oder unklarer Vorgang bekommt ein Ergebnis. Ist er schon entschieden, bleibt es dabei (26.12.).
            zu_spaet = conn.execute("UPDATE proposals SET status = ? WHERE proposal_id = ? AND status IN ('EXECUTING', 'OUTCOME_UNKNOWN')",
                                    (status, proposal_id)).rowcount != 1
            if zu_spaet:
                event, code, details = "execute.late_result", 409, {**details, "ergebnis": status}
            elif unklar_seit is not None:
                conn.execute("UPDATE dispatches SET unklar_seit = COALESCE(unklar_seit, ?) WHERE proposal_id = ?", (unklar_seit, proposal_id))
            if ohne_ziel and not zu_spaet:
                conn.execute("UPDATE dispatches SET ohne_ziel = 1 WHERE proposal_id = ?", (proposal_id,))
            self._vormerken(conn, event=event, status_code=code, akteur_rolle=rolle, akteur_id=akteur_id,
                            details={"proposal_id": proposal_id, **details}, jetzt_ts=now)
        self._leere_outbox()
        if zu_spaet:
            raise SpaetesErgebnis(status)

    def nur_protokolliert(self, proposal_id: str) -> bool:
        """Es gab damals kein Ziel, auch kein simuliertes: Ticket verbraucht, Eintrag da, sonst nichts. Seit dem 26.12. steht dafür
        LOGGED_ONLY, ältere Einträge stehen als EXECUTED mit diesem Merker in der Datenbank. Gespeichert beim Ausführen. Wird später ein Ziel angeschlossen, bleibt der alte Eintrag, was er war."""
        with self._connect() as conn:
            return conn.execute("SELECT 1 FROM dispatches WHERE proposal_id = ? AND ohne_ziel = 1", (proposal_id,)).fetchone() is not None

    def _schreibe_simuliertes_ziel(self, *, mandant_id: str, tool_name: str, args: dict[str, Any], campaign_id: str,
                                   zustand_vorher: dict[str, Any], proposal_id: str, jetzt_ts: int) -> dict[str, Any]:
        """Der Schreibaufruf ans simulierte Zielsystem (eigene Transaktion, wie ein externer Aufruf).
        Hat sich das Ziel seit der Ticket-Prüfung geändert, lehnt es eindeutig ab (Senior-Review W4: fester Dispatcher)."""
        if tool_name not in WERKZEUGE_MIT_ZIEL:
            return {"simuliert": False, "hinweis": "Für dieses Werkzeug gibt es kein simuliertes Zielsystem. Nur protokolliert."}
        conn = sqlite3.connect(self.db_pfad, timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("BEGIN IMMEDIATE")
            jetzt = self._lese_ziel_zustand_in_conn(conn, mandant_id, campaign_id)
            if erzeuge_state_witness(jetzt) != erzeuge_state_witness(zustand_vorher):
                conn.execute("ROLLBACK")
                raise ZielAbgelehnt("Zielzustand hat sich seit der Prüfung geändert")
            if grund := self._angehalten(conn, mandant_id, tool_name, args, proposal_id):
                raise ZielAbgelehnt(grund)
            neuer_zustand = dict(jetzt)
            if jetzt.get("campaign_status") == "NEW" and tool_name != "google_ads.set_budget":  # zweite Linie hinter _trockenlauf
                raise ZielAbgelehnt("Diese Kampagne gibt es nicht. Neu anlegen geht nur mit einem Budget")
            if tool_name == "google_ads.set_budget":
                neuer_zustand["daily_budget_eur"] = int(args["daily_budget_eur"])
                neuer_zustand["last_budget_change_at"] = jetzt_ts
                if neuer_zustand.get("campaign_status") == "NEW":
                    neuer_zustand["campaign_status"] = "PAUSED"
            elif tool_name == "google_ads.pause_campaign":
                neuer_zustand["campaign_status"] = "PAUSED"
            else:  # in WERKZEUGE_MIT_ZIEL eingetragen, aber ohne Schreibweg: lieber ein klares Nein als eine falsche Änderung
                raise ZielAbgelehnt(f"Für {tool_name} fehlt der Schreibweg")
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
        now = _uhr(jetzt_ts)
        if not akteur or akteur[0] != "reviewer":
            return self._abweisen(
                "execute.reconcile.unauthorized" if not akteur else "execute.reconcile.forbidden_role",
                403 if akteur else 401,
                akteur[0] if akteur else "unbekannt",
                akteur[1] if akteur else "unbekannt",
                {"grund": "Abgleich nur mit Reviewer-Token."},
                now,
                {"error": "forbidden", "grund": "Abgleich nur mit Reviewer-Token."},
            )
        if not PROPOSAL_ID.fullmatch(proposal_id):  # Review 20.12.: keine fremden Riesen-IDs ins Protokoll
            grund = "proposal_id hat kein gültiges Format."
            return self._abweisen("execute.reconcile_bad_request", 400, *akteur, {"grund": grund}, now, {"error": "bad_request", "grund": grund})
        self.hole_verwaiste(jetzt_ts=now)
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
        if tool in WERKZEUGE_MIT_ZIEL and erzeuge_state_witness(jetzt) == erzeuge_state_witness(vorher):
            return "unveraendert"
        return "unklar"

    def _gleiche_ab(self, proposal_id: str, akteur: tuple[str, str], now: int) -> tuple[int, dict[str, Any]]:
        with self._connect() as conn:
            prop = conn.execute("SELECT * FROM proposals WHERE proposal_id = ?", (proposal_id,)).fetchone()
            d = conn.execute("SELECT * FROM dispatches WHERE proposal_id = ?", (proposal_id,)).fetchone()
            if prop and prop["status"] == "EXECUTING":
                return self._nicht_unklar(proposal_id, akteur, now, "Der Aufruf läuft noch. Erst wenn er endet oder abbricht, gibt es etwas abzugleichen.")
            if not prop or not d or prop["status"] != "OUTCOME_UNKNOWN":
                return self._nicht_unklar(proposal_id, akteur, now, "Nur ein Vorgang in OUTCOME_UNKNOWN wird abgeglichen.")
            args = json.loads(d["final_args_json"])
            vorher = json.loads(d["zustand_vorher_json"])
            jetzt = self._lese_ziel_zustand_in_conn(conn, prop["mandant_id"], str(args.get("campaign_id", "")))
        befund = self._lies_abgleich(prop["tool_name"], args, vorher, jetzt)
        if befund == "angekommen":
            status, event, grund = "RECONCILED_OK", "execute.reconciled_ok", "Lese-Abgleich: die Änderung ist im Ziel."
        elif befund == "unveraendert" and now < (ab := int(d["unklar_seit"] or d["gesendet_at"]) + ABGLEICH_MINDESTWARTE_SEK):
            # Technik-Prüfer (26.12.): Der Aufruf kann noch unterwegs sein. „Noch nicht da“ ist nicht „nicht ausgeführt“.
            return 202, {"status": "OUTCOME_UNKNOWN", "proposal_id": proposal_id, "entscheidbar_ab": ab,
                         "grund": "Das Ziel ist noch unverändert, der Aufruf kann aber noch ankommen. "
                                  f"Entscheidbar ab {time.strftime('%H:%M:%S', time.localtime(ab))} Uhr."}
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
        now = _uhr(jetzt_ts)
        if not akteur or akteur[0] != "reviewer":
            return self._abweisen(
                "execute.resolve.unauthorized" if not akteur else "execute.resolve.forbidden_role",
                403 if akteur else 401,
                akteur[0] if akteur else "unbekannt",
                akteur[1] if akteur else "unbekannt",
                {"grund": "Klären nur mit Reviewer-Token."},
                now,
                {"error": "forbidden", "grund": "Klären nur mit Reviewer-Token."},
            )
        if not PROPOSAL_ID.fullmatch(proposal_id):  # Review 20.12.: keine fremden Riesen-IDs ins Protokoll
            grund = "proposal_id hat kein gültiges Format."
            return self._abweisen("execute.resolve_bad_request", 400, *akteur, {"grund": grund}, now, {"error": "bad_request", "grund": grund})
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
                grund = "Vorgang wurde parallel geklärt."
                return self._abweisen("execute.resolve_not_escalated", 409, akteur[0], akteur[1], {"proposal_id": proposal_id, "grund": grund}, now,
                                      {"error": "not_escalated", "grund": grund})
            self._vormerken(conn, event="execute.resolved_manual", status_code=200, akteur_rolle=akteur[0], akteur_id=akteur[1],
                            details={"proposal_id": proposal_id, "ergebnis": ergebnis.strip().lower(), "status": ziel_status,
                                     "notiz": notiz, "befund_abgleich": befund, "ziel_jetzt": jetzt}, jetzt_ts=now)
        self._leere_outbox()
        return 200, {"status": ziel_status, "proposal_id": proposal_id, "grund": "Von Hand geklärt und protokolliert."}

    def hole_verwaiste(self, *, jetzt_ts: float | None = None,
                       grund: str = "Der Aufruf ist abgebrochen, das Ergebnis wurde nicht gespeichert. Kein Neuversuch, Lese-Abgleich folgt.") -> None:
        """EXECUTING, aber in diesem Prozess läuft kein Aufruf dazu: Das Ergebnis ist unbekannt (Technik-Prüfer, 26.12.).
        Ohne Zielsystem ist es bekannt: Es konnte nichts ankommen, also nur protokolliert."""
        now = _uhr(jetzt_ts)
        with self._connect() as conn:
            for r in conn.execute("SELECT proposal_id, tool_name FROM proposals WHERE status = 'EXECUTING'").fetchall():
                pid, ohne_ziel = r["proposal_id"], r["tool_name"] not in WERKZEUGE_MIT_ZIEL
                nie_gesendet = pid in self._nie_gesendet
                if pid in self._laeuft or conn.execute(
                    "UPDATE proposals SET status = ? WHERE proposal_id = ? AND status = 'EXECUTING'",
                    ("FAILED_DEFINITE" if nie_gesendet else "LOGGED_ONLY" if ohne_ziel else "OUTCOME_UNKNOWN", pid)
                ).rowcount != 1:
                    continue
                if nie_gesendet:
                    self._vormerken(conn, event="execute.failed_definite", status_code=503, akteur_rolle="system", akteur_id="gate",
                                    details={"proposal_id": pid, "grund": "Eintrag nachgeholt. Der Aufruf ging nicht raus, nichts geändert."}, jetzt_ts=now)
                    continue
                if ohne_ziel:
                    conn.execute("UPDATE dispatches SET ohne_ziel = 1 WHERE proposal_id = ?", (pid,))
                    self._vormerken(conn, event="execute.logged_only", status_code=200, akteur_rolle="system", akteur_id="gate",
                                    details={"proposal_id": pid, "grund": "Eintrag nachgeholt. Für dieses Werkzeug gibt es kein Zielsystem."}, jetzt_ts=now)
                    continue
                conn.execute("UPDATE dispatches SET unklar_seit = COALESCE(unklar_seit, ?) WHERE proposal_id = ?", (now, pid))
                self._vormerken(conn, event="execute.outcome_unknown", status_code=504, akteur_rolle="system", akteur_id="gate",
                                details={"proposal_id": pid, "grund": grund}, jetzt_ts=now)
        self._leere_outbox()

    def _raeume_nach_neustart(self) -> None:
        """Lief beim Absturz ein Aufruf (EXECUTING), ist sein Ergebnis unbekannt. Danach je Vorgang ein Lese-Abgleich."""
        now = int(time.time())
        self.hole_verwaiste(jetzt_ts=now, grund="Neustart während des Aufrufs. Kein Neuversuch, Lese-Abgleich folgt.")
        with self._connect() as conn:
            offen = [r["proposal_id"] for r in conn.execute("SELECT proposal_id FROM proposals WHERE status = 'OUTCOME_UNKNOWN'").fetchall()]
        for pid in offen:
            self._gleiche_ab(pid, ("system", "gate"), now)
