# Freigabe-Cockpit

Wenn KI-Agenten liefern, wird das Prüfen zum Engpass. Ich habe dieses kleine Demo-Cockpit gebaut, um sichere Routine im Sammelbericht zu bündeln und echte Risiken sauber freizugeben.
Das Python-Skript `rules.py` leitet die Mindest-Risikostufe serverseitig aus dem Werkzeug ab, trennt jede Aktion in drei Risikostufen, prüft Mandanten-Allowlist, 12-Stunden-Ads-Cooldown, De-Indexierungs-Risiken und neue Automatik-Regeln zuerst im Observe Mode, zieht bei Fehlern eine gezielte Notbremse je Einzelregel, markiert fehlende Daten sauber statt sie als 0 auszugeben und sperrt abgelehnte Vorschläge dauerhaft über ihren Inhalts-Hash.
Alle 49 automatischen Prüffälle laufen ohne Zusatzpakete über `python eval_check.py`, und `python demo_connector.py` startet das lokale HTTP- und SQLite-Durchsetzungs-Gate (`handoff.py`, `gate_core.py`, `gate_server.py`) und prüft 14 lokale Sicherheits-Szenarien inklusive HMAC-Siegel, TOCTOU, Replay, 30 gleichzeitiger Anfragen, Ablaufzeit, State-Witness und hash-verkettetem Audit-Log mit Integritätsprüfung.
Stufe 1 heißt im lokalen Gate nur „automatisch freigegeben“: Das Gate stellt dafür bewusst noch kein Ausführungs-Ticket aus, die automatische Ausführung zeigt bisher nur die Klick-Demo. `python test_review_funde.py` prüft zusätzlich die Funde aus einem strengen Senior-Review.
In dieser Demo liegt das simulierte Zielsystem in derselben SQLite-Datenbank, weshalb der Einmal-Verbrauch dort atomar greift. Im echten Betrieb mit einem externen Aufruf an Google Ads oder n8n braucht es zusätzlich einen klaren Rückweg, der fehlgeschlagene Aufrufe als Fehler protokolliert, nicht still wiederholt und bei Bedarf sauber zurückrollt.
Jeder Protokoll-Eintrag hält Entscheidung, Begründung und Nachprüfung fest, ähnlich wie ein kleines ADR für Marketing-Freigaben.
Ohne gesetzte Umgebungsvariablen `GATE_AGENT_TOKEN`, `GATE_REVIEWER_TOKEN` und `GATE_HMAC_SECRET` gelten die öffentlichen Demo-Werte, die ausschließlich für den lokalen Test gedacht sind.
Parallel schreibt `python generate_data.py` das statische JSON für die sofort klickbare Oberfläche `index.html`, ganz ohne offenen API-Schlüssel im Browser.
Alle Mandanten, Pakete, Zahlen, Vorprüfungs-Laufzeiten und 30-Tage-Protokoll-Einträge in dieser Demo sind vollständig erfunden, und die vier Cockpit-Kennzahlen werden direkt aus diesem Demo-Protokoll berechnet.
Wie ich vor der ersten Zeile Code gedacht und entschieden habe, habe ich kurz in [docs/BAUWEG.md](docs/BAUWEG.md) aufgeschrieben.

## Lokal mit echtem Agenten testen (MCP + `/live`)

1. Gate starten: `python gate_server.py` (läuft lokal auf `http://127.0.0.1:8787`).
2. Live-Freigabe im Browser öffnen: `http://127.0.0.1:8787/live` und das Demo-Reviewer-Token (`demo-reviewer-approver-token-99`) eingeben.
3. MCP-Proxy (`mcp_gate_proxy.py`, nur `AGENT_TOKEN`, 100 % Standardbibliothek) in Claude Code einhängen:
   `claude mcp add freigabe-gate -- python mcp_gate_proxy.py`
4. Im Agenten eine Budget-Änderung vorschlagen lassen (z. B. `alpenblick-hotel` / `skiurlaub-tirol` auf `120` EUR) → Karte erscheint unter `/live` → nach Begründung und Klick führt der Python-Worker das Ticket einmalig aus (`python test_mcp_proxy.py` prüft diesen Durchstich automatisch).
