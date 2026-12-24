"""Lesender Connector zu Peec AI (KI-Sichtbarkeit), reine Python-Standardbibliothek.

Zwei Wege, ein Vertrag:
- Replay (Standard, ohne PEEC_MCP_URL): liest die aufgezeichneten Antworten aus data/peec/.
  Jede Datei trägt im Feld formerCall den Aufruf, der sie erzeugt hat.
- Live (mit PEEC_MCP_URL): MCP Streamable HTTP (JSON-RPC 2.0) gegen einen echten Peec-MCP.
  Token nur aus PEEC_MCP_TOKEN, nie im Log, nie im Audit, nie in repr().

In beiden Wegen gilt dieselbe feste Liste lesender Werkzeuge. Jeder andere Name wird
vor jedem Datei- oder Netzzugriff mit PeecWerkzeugVerboten abgewiesen.
"""

from __future__ import annotations

import ipaddress
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ERLAUBTE_WERKZEUGE: frozenset[str] = frozenset(
    {"list_actions", "get_action", "get_optimize_content", "get_brand_report", "get_readiness"}
)
REPLAY_ORDNER = Path(__file__).resolve().parent / "data" / "peec"
PROTOKOLL_VERSION = "2025-06-18"
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
# Token geht nur an Peec (W5). Loopback nur für lokale Tests mit einem Fake-Server.
PEEC_HOSTS = ("peec.ai",)
GESAMTFRIST_SEKUNDEN = 60.0
HTTP_TIMEOUT_SEKUNDEN = 20.0
# Lesen darf wiederholt werden, es ändert nichts. Das Gate wiederholt beim Schreiben nie (gate_core.py, OUTCOME_UNKNOWN).
MAX_LESEVERSUCHE = 3
PAUSE_SEKUNDEN = 0.5  # verdoppelt sich nach jedem Versuch
VORUEBERGEHEND = {429, 502, 503, 504}
MAX_ANTWORT_BYTES = 4_000_000


class PeecFehler(Exception):
    """Allgemeiner Fehler des Connectors (ohne Token im Text)."""


class _PeecVoruebergehend(PeecFehler):
    """Überlastet oder zu langsam. Ein zweiter Versuch kann helfen, bei 401 oder 404 nicht."""


class PeecWerkzeugVerboten(PeecFehler):
    """Werkzeugname steht nicht auf der festen Liste lesender Werkzeuge."""


class PeecKeineAufzeichnung(PeecFehler):
    """Replay: zu diesem Aufruf gibt es keine Aufzeichnung (fehlt, nicht leer)."""


def pruefe_werkzeug(name: Any) -> str:
    """Gibt den Namen zurück, wenn er exakt auf der festen Liste steht, sonst PeecWerkzeugVerboten."""
    if not isinstance(name, str) or name not in ERLAUBTE_WERKZEUGE:
        raise PeecWerkzeugVerboten(
            f"Werkzeug {name!r} ist nicht erlaubt. Erlaubt sind nur: {', '.join(sorted(ERLAUBTE_WERKZEUGE))}."
        )
    return name


def _kanon(arguments: dict[str, Any] | None) -> str:
    return json.dumps(arguments or {}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


class _KeineWeiterleitung(urllib.request.HTTPRedirectHandler):
    """Folgt keiner Weiterleitung: sonst ginge das Bearer-Token an einen fremden oder unverschlüsselten Host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        raise PeecFehler(f"Peec-MCP leitet um (HTTP {code}). Weiterleitungen werden nicht verfolgt.")


class _Basis:
    modus = "basis"

    def __init__(self) -> None:
        self.aufrufe: list[dict[str, Any]] = []

    def rufe(self, werkzeug: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        name = pruefe_werkzeug(werkzeug)  # immer zuerst, in jedem Modus
        if arguments is not None and not isinstance(arguments, dict):
            raise PeecFehler("arguments muss ein Objekt sein.")
        args = dict(arguments or {})
        ergebnis = self._rufe(name, args)
        # Log hält nur Werkzeug, Argumente, Modus und Zeit (kein Token, keine Kopfzeilen)
        self.aufrufe.append({"werkzeug": name, "arguments": args, "modus": self.modus, "zeit": int(time.time())})
        return ergebnis

    def _rufe(self, name: str, args: dict[str, Any]) -> dict[str, Any]:  # pragma: no cover
        raise NotImplementedError


class ReplayClient(_Basis):
    """Liest aufgezeichnete Peec-Antworten. Argumente müssen zum formerCall passen."""

    modus = "replay"

    def __init__(self, ordner: str | Path = REPLAY_ORDNER) -> None:
        super().__init__()
        self.ordner = Path(ordner)
        self._index: dict[tuple[str, str], Path] = {}
        for pfad in sorted(self.ordner.glob("*.json")):
            daten = json.loads(pfad.read_text(encoding="utf-8"))
            call = daten.get("formerCall") or {}
            werkzeug = call.get("tool")
            if werkzeug not in ERLAUBTE_WERKZEUGE:
                raise PeecFehler(f"{pfad.name}: formerCall nennt kein erlaubtes Werkzeug.")
            schluessel = (werkzeug, _kanon(call.get("arguments")))
            if schluessel in self._index:
                raise PeecFehler(f"{pfad.name}: formerCall doppelt.")
            self._index[schluessel] = pfad

    def _rufe(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        pfad = self._index.get((name, _kanon(args)))
        if pfad is None:
            raise PeecKeineAufzeichnung(f"Keine Aufzeichnung für {name} mit {_kanon(args)}.")
        daten = json.loads(pfad.read_text(encoding="utf-8"))
        daten["_datei"] = f"data/peec/{pfad.name}"
        return daten

    def aufzeichnungen(self) -> list[dict[str, Any]]:
        """Alle formerCalls, nach Werkzeug sortiert (für get_action ohne festen Index)."""
        return [{"tool": w, "arguments": json.loads(a)} for (w, a) in sorted(self._index)]


class LiveClient(_Basis):
    """MCP Streamable HTTP gegen einen echten Peec-MCP. Liest nur."""

    modus = "live"

    def __init__(self, url: str, token: str | None = None, *, timeout: float = HTTP_TIMEOUT_SEKUNDEN,
                 gesamtfrist: float = GESAMTFRIST_SEKUNDEN) -> None:
        super().__init__()
        teile = urllib.parse.urlsplit(url)
        if teile.scheme not in ("http", "https") or not teile.hostname:
            raise PeecFehler("PEEC_MCP_URL muss eine http(s)-Adresse sein.")
        host = teile.hostname.lower().rstrip(".")
        if teile.username is not None or teile.password is not None or "@" in teile.netloc:
            raise PeecFehler("PEEC_MCP_URL darf keine Benutzerdaten enthalten.")
        if teile.scheme == "http" and host not in LOOPBACK_HOSTS:
            raise PeecFehler("Unverschlüsseltes http ist nur für Loopback erlaubt.")
        if host not in LOOPBACK_HOSTS:
            try:
                ipaddress.ip_address(host)
                raise PeecFehler("PEEC_MCP_URL darf keine IP-Adresse sein, nur ein Peec-Host.")
            except ValueError:
                pass
            if not any(host == h or host.endswith("." + h) for h in PEEC_HOSTS):
                raise PeecFehler(f"Host nicht erlaubt. Das Token geht nur an {', '.join(PEEC_HOSTS)} und seine Unterdomänen.")
        self.url = url
        self.__token = token or ""
        self._timeout = timeout
        self._gesamtfrist = gesamtfrist
        self._session_id: str | None = None
        self._naechste_id = 1
        self._initialisiert = False
        self._opener = (
            urllib.request.build_opener(urllib.request.ProxyHandler({}), _KeineWeiterleitung)
            if host in LOOPBACK_HOSTS  # derselbe normalisierte Host wie bei der Prüfung (Punkt am Ende, Großschreibung)
            else urllib.request.build_opener(_KeineWeiterleitung)
        )

    def __repr__(self) -> str:  # Token taucht nie auf
        return f"LiveClient(url={self.url!r}, token={'gesetzt' if self.__token else 'fehlt'})"

    __str__ = __repr__

    def _kopf(self) -> dict[str, str]:
        kopf = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOKOLL_VERSION,
        }
        if self.__token:
            kopf["Authorization"] = f"Bearer {self.__token}"
        if self._session_id:
            kopf["Mcp-Session-Id"] = self._session_id
        return kopf

    def _post(self, nachricht: dict[str, Any]) -> dict[str, Any] | None:
        """Höchstens MAX_LESEVERSUCHE, alle zusammen innerhalb der Gesamtfrist."""
        ende = time.monotonic() + self._gesamtfrist
        for versuch in range(1, MAX_LESEVERSUCHE + 1):
            try:
                return self._sende(nachricht, ende)
            except _PeecVoruebergehend:
                pause = PAUSE_SEKUNDEN * 2 ** (versuch - 1)
                if versuch == MAX_LESEVERSUCHE or time.monotonic() + pause >= ende:
                    raise
                time.sleep(pause)
        raise AssertionError("unerreichbar")

    def _sende(self, nachricht: dict[str, Any], ende: float) -> dict[str, Any] | None:
        anfrage = urllib.request.Request(
            self.url, data=json.dumps(nachricht).encode("utf-8"), headers=self._kopf(), method="POST"
        )
        try:
            with self._opener.open(anfrage, timeout=max(0.01, min(self._timeout, ende - time.monotonic()))) as antwort:
                sid = antwort.headers.get("Mcp-Session-Id")
                if sid:
                    self._session_id = sid
                art = (antwort.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                roh = self._lese_mit_frist(antwort, ende)
        except PeecFehler:
            raise
        except urllib.error.HTTPError as err:
            art_des_fehlers = _PeecVoruebergehend if err.code in VORUEBERGEHEND else PeecFehler
            raise art_des_fehlers(f"Peec-MCP antwortet mit HTTP {err.code}.") from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as err:
            zu_langsam = isinstance(err, TimeoutError) or isinstance(getattr(err, "reason", None), TimeoutError)
            art_des_fehlers = _PeecVoruebergehend if zu_langsam else PeecFehler
            raise art_des_fehlers(f"Peec-MCP nicht erreichbar ({type(err).__name__}).") from None
        if len(roh) > MAX_ANTWORT_BYTES:
            raise PeecFehler("Antwort des Peec-MCP ist zu groß.")
        if "id" not in nachricht or not roh.strip():
            return None
        text = roh.decode("utf-8", errors="replace")
        if art == "text/event-stream":
            return self._aus_sse(text, nachricht["id"])
        try:
            daten = json.loads(text)
        except json.JSONDecodeError:
            raise PeecFehler("Antwort des Peec-MCP ist kein JSON.") from None
        return daten if isinstance(daten, dict) else None

    def _lese_mit_frist(self, antwort: Any, ende: float) -> bytes:
        """Liest in Stücken und bricht nach einer Gesamtfrist ab, auch wenn der Server Byte für Byte tröpfelt (K1)."""
        teile: list[bytes] = []
        groesse = 0
        while True:
            if time.monotonic() > ende:
                raise PeecFehler("Peec-MCP antwortet zu langsam (Gesamtfrist überschritten).")
            stueck = antwort.read1(65_536) if hasattr(antwort, "read1") else antwort.read(65_536)
            if not stueck:
                return b"".join(teile)
            teile.append(stueck)
            groesse += len(stueck)
            if groesse > MAX_ANTWORT_BYTES:
                return b"".join(teile)

    @staticmethod
    def _aus_sse(text: str, erwartete_id: Any) -> dict[str, Any] | None:
        puffer: list[str] = []
        for zeile in text.splitlines() + [""]:
            if zeile.startswith("data:"):
                puffer.append(zeile[5:].lstrip())
            elif zeile == "" and puffer:
                try:
                    daten = json.loads("\n".join(puffer))
                except json.JSONDecodeError:
                    daten = None
                puffer = []
                if isinstance(daten, dict) and daten.get("id") == erwartete_id:
                    return daten
        raise PeecFehler("Keine passende Antwort im Ereignisstrom des Peec-MCP.")

    def _anfrage(self, methode: str, params: dict[str, Any]) -> dict[str, Any]:
        msg_id = self._naechste_id
        self._naechste_id += 1
        antwort = self._post({"jsonrpc": "2.0", "id": msg_id, "method": methode, "params": params})
        if not isinstance(antwort, dict):
            raise PeecFehler(f"Leere Antwort auf {methode}.")
        if "error" in antwort:
            fehler = antwort.get("error") or {}
            raise PeecFehler(f"Peec-MCP meldet Fehler {fehler.get('code')}: {str(fehler.get('message', ''))[:200]}")
        ergebnis = antwort.get("result")
        if not isinstance(ergebnis, dict):
            raise PeecFehler(f"Antwort auf {methode} ohne result.")
        return ergebnis

    def _initialisiere(self) -> None:
        if self._initialisiert:
            return
        self._anfrage(
            "initialize",
            {
                "protocolVersion": PROTOKOLL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "freigabe-cockpit-peec", "version": "0.1.0"},
            },
        )
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self._initialisiert = True

    def _rufe(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        self._initialisiere()
        ergebnis = self._anfrage("tools/call", {"name": name, "arguments": args})
        if ergebnis.get("isError"):
            raise PeecFehler(f"Peec-Werkzeug {name} meldet einen Fehler.")
        if isinstance(ergebnis.get("structuredContent"), dict):
            return dict(ergebnis["structuredContent"])
        for teil in ergebnis.get("content") or []:
            if isinstance(teil, dict) and teil.get("type") == "text":
                try:
                    daten = json.loads(teil.get("text") or "")
                except json.JSONDecodeError:
                    continue
                if isinstance(daten, dict):
                    return daten
        raise PeecFehler(f"Peec-Werkzeug {name} lieferte kein JSON-Objekt.")


def erstelle_client(umgebung: dict[str, str] | None = None) -> ReplayClient | LiveClient:
    """Ohne PEEC_MCP_URL immer Replay. Mit PEEC_MCP_URL Live, Token aus PEEC_MCP_TOKEN."""
    env = os.environ if umgebung is None else umgebung
    url = (env.get("PEEC_MCP_URL") or "").strip()
    if not url:
        return ReplayClient()
    return LiveClient(url, (env.get("PEEC_MCP_TOKEN") or "").strip() or None)


if __name__ == "__main__":
    client = erstelle_client()
    antwort = client.rufe("list_actions")
    print(f"{client.modus}: {len(antwort.get('actions', []))} Aktionen gelesen.")
