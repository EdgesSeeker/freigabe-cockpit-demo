# Freigabe-Cockpit gegen Freigabe-Müdigkeit

Ich habe dieses kleine Demo-Cockpit gebaut, um zu zeigen, wie Menschen viele KI-Agenten prüfen können, ohne 30 Mal am Tag blind auf Ja zu klicken.
Das Python-Skript `rules.py` trennt jede Aktion in drei Risikostufen, prüft neue Automatik-Regeln zuerst im Observe Mode, zieht bei Fehlern eine gezielte Notbremse je Einzelregel, markiert fehlende Daten sauber statt sie als 0 auszugeben und blockiert bereits abgelehnte Vorschläge dauerhaft.
Alle 22 automatischen Prüffälle laufen über `python eval_check.py`, und `python generate_data.py` schreibt daraus das statische JSON für die Oberfläche `index.html`, ganz ohne offenen API-Schlüssel im Browser.
Alle Mandanten, Pakete, Zahlen und Berichte in dieser Demo sind vollständig erfunden.
Wie ich vor der ersten Zeile Code gedacht und entschieden habe, habe ich kurz in [docs/BAUWEG.md](docs/BAUWEG.md) aufgeschrieben.
