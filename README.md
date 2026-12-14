# Freigabe-Cockpit gegen Freigabe-Müdigkeit

Ich habe dieses kleine Demo-Cockpit gebaut, um zu zeigen, wie Menschen viele KI-Agenten prüfen können, ohne 30 Mal am Tag blind auf Ja zu klicken.
Das Python-Skript `rules.py` trennt jede Aktion in drei Risikostufen, prüft Mandanten-Allowlist, 12-Stunden-Ads-Cooldown, De-Indexierungs-Risiken und neue Automatik-Regeln zuerst im Observe Mode, zieht bei Fehlern eine gezielte Notbremse je Einzelregel, markiert fehlende Daten sauber statt sie als 0 auszugeben und blockiert bereits abgelehnte Vorschläge dauerhaft.
Alle 39 automatischen Prüffälle laufen ohne Zusatzpakete über `python eval_check.py`, und `python demo_connector.py` startet das lokale HTTP- und SQLite-Durchsetzungs-Gate (`handoff.py`, `gate_core.py`, `gate_server.py`) und prüft 13 echte Sicherheits-Szenarien inklusive HMAC-Siegel, TOCTOU, Replay, Ablaufzeit, State-Witness und append-only Audit-Log.
Jeder Protokoll-Eintrag hält Entscheidung, Begründung und Nachprüfung fest, ähnlich wie ein kleines ADR für Marketing-Freigaben.
Ohne gesetzte Umgebungsvariablen `GATE_AGENT_TOKEN`, `GATE_REVIEWER_TOKEN` und `GATE_HMAC_SECRET` gelten die öffentlichen Demo-Werte, die ausschließlich für den lokalen Test gedacht sind.
Parallel schreibt `python generate_data.py` das statische JSON für die sofort klickbare Oberfläche `index.html`, ganz ohne offenen API-Schlüssel im Browser.
Alle Mandanten, Pakete, Zahlen und Berichte in dieser Demo sind vollständig erfunden.
Wie ich vor der ersten Zeile Code gedacht und entschieden habe, habe ich kurz in [docs/BAUWEG.md](docs/BAUWEG.md) aufgeschrieben.
