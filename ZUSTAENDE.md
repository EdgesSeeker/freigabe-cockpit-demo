# Zustände des Gates

Kurzfassung für den Gegentest. Quelle ist der Code in `gate_core.py`, nicht ein Bild. Stand: 22.12. (mit Not-Aus, `display_hash` und Grenze je Agent).

## Vorschlag (Tabelle `proposals.status`)

| Von | Ereignis | Nach | Bedingung |
|---|---|---|---|
| (neu) | Agent schlägt vor | `PENDING_APPROVAL` | Stufe 2 oder 3, Inhalt und ID nicht gesperrt |
| (neu) | Agent schlägt vor | `AUTO_APPROVED` | Stufe 1 |
| (neu) | Agent schlägt vor | keiner, 403 | Inhalt oder ID gesperrt |
| (neu) | Agent schlägt vor | keiner, 400 `ziel_nicht_erlaubt` | Berichtsempfänger nicht auf der Liste des Mandanten, Entwurf nicht unter `entwurf/` oder mit `..` |
| (neu) | Agent schlägt vor | keiner, 400 | Feld zu lang, unsichtbare Zeichen in einer Kennung oder Bidi-Steuerzeichen |
| (neu) | Agent schlägt vor | keiner, 429 `warteschlange_voll` | schon 50 offene Vorschläge für diesen Mandanten oder 40 offene dieses Agenten |
| (neu) | Agent schlägt vor | keiner, 429 `rate_limit` | schon 30 Vorschläge dieses Agenten in den letzten 60 Sekunden |
| (neu) | Agent schlägt vor | keiner, 409 `ausfuehrung_unklar` | derselbe Inhalt ist `EXECUTING`, `OUTCOME_UNKNOWN` oder `ESCALATED_MANUAL` |
| `PENDING_APPROVAL` | Reviewer gibt frei (auch mit Edit) | `APPROVED` | in der Frist, Sperre gegen den endgültigen Inhalt frei, Zielsystem unverändert |
| `PENDING_APPROVAL` | Reviewer gibt frei | bleibt, 403 `content_blocked` | Inhalt oder ID inzwischen gesperrt |
| `PENDING_APPROVAL` | Reviewer gibt frei | `EXPIRED`, 410 | Frist vorbei |
| `PENDING_APPROVAL` | Reviewer gibt frei | bleibt, 409 `display_mismatch` | die Karte hat sich seit dem Anzeigen geändert (ohne `display_hash` 400) |
| `PENDING_APPROVAL` | Reviewer gibt frei | bleibt, 423 `not_aus_aktiv` | Not-Aus gilt. Ablehnen geht weiter |
| `PENDING_APPROVAL` oder `EXPIRED` (nie entschieden) | Reviewer lehnt ab | `REJECTED`, sperrt ID und Inhalt | auch nach Fristende |
| `APPROVED` | Ticket wird mit Agent- oder Reviewer-Token eingelöst | bleibt, 403 | nur die Rolle executor führt aus, das Ticket bleibt unverbraucht |
| `APPROVED` | Ticket wird eingelöst | `EXECUTING` | Ticket gültig, Sperre frei, Zielsystem unverändert, kein Vorgang gleichen Inhalts unklar. Ticket verbraucht und Aufruf vermerkt in einer Transaktion, erst danach geht genau ein Schreibaufruf raus |
| `APPROVED` | Ticket wird eingelöst | bleibt, 403 `content_blocked` | Inhalt oder ID nach der Freigabe gesperrt |
| `APPROVED` | Ticket wird eingelöst | bleibt, 409 `ausfuehrung_unklar` | ein Vorgang gleichen Inhalts ist `EXECUTING`, `OUTCOME_UNKNOWN` oder `ESCALATED_MANUAL` |
| `EXECUTING` | Ziel bestätigt | `EXECUTED` | |
| `EXECUTING` | Ziel lehnt eindeutig ab (`ZielAbgelehnt`) | `FAILED_DEFINITE`, 409 | nichts geändert, Korrektur braucht einen neuen Vorschlag |
| `EXECUTING` | Zeitüberschreitung, Abbruch, 5xx, unbekannter Fehler | `OUTCOME_UNKNOWN`, 504 | kein Neuversuch |
| `EXECUTING` | Gate stirbt während des Aufrufs | `OUTCOME_UNKNOWN` beim nächsten Start | danach sofort Lese-Abgleich |
| `OUTCOME_UNKNOWN` | Lese-Abgleich findet die Änderung | `RECONCILED_OK` | |
| `OUTCOME_UNKNOWN` | Lese-Abgleich findet das Ziel unverändert | `RECONCILED_NOT_EXECUTED` | erst jetzt darf derselbe Inhalt neu vorgeschlagen werden |
| `OUTCOME_UNKNOWN` | Lese-Abgleich unklar, Frist (15 Minuten) vorbei | `ESCALATED_MANUAL` | ein Mensch klärt es |
| `OUTCOME_UNKNOWN` | Lese-Abgleich unklar, Frist läuft | bleibt, 202 | |
| `ESCALATED_MANUAL` | Reviewer klärt mit Begründung (`POST /v1/resolve`, `angekommen`) | `RECONCILED_OK` | Lese-Abgleich zeigt nicht eindeutig „unverändert“ |
| `ESCALATED_MANUAL` | Reviewer klärt mit Begründung (`POST /v1/resolve`, `nicht_ausgefuehrt`) | `RECONCILED_NOT_EXECUTED` | Lese-Abgleich zeigt nicht eindeutig „angekommen“. Danach darf derselbe Inhalt neu vorgeschlagen werden |
| `ESCALATED_MANUAL` | Klärung widerspricht dem eindeutigen Lese-Abgleich | bleibt, 409 `widerspruch` | mit Protokoll-Eintrag |
| jeder außer `OUTCOME_UNKNOWN` | Lese-Abgleich (`POST /v1/reconcile`) | bleibt, 409 `not_unknown` | mit Protokoll-Eintrag |
| `APPROVED` | Ticket abgelaufen oder vom Reviewer verworfen | `EXPIRED` | nie ausgeführt |

## Not-Aus (Tabelle `not_aus`)

Ein Reviewer löst ihn mit Grund aus und hebt ihn mit Grund auf. Solange er gilt, ergeben Freigeben und Ausführen 423, das Ticket bleibt unverbraucht. Nach dem Aufheben gilt kein Ticket, das vor dem Auslösen oder in derselben Sekunde entstand (409 `ticket_vor_not_aus`, dann neu freigeben). Die Sekunde ist Absicht. Im Zweifel hält das Gate an.

## Freigabe und Ticket (Tabelle `approvals.status`)

`APPROVED` (Ticket ausgestellt) wird beim Einlösen in derselben Transaktion `CONSUMED`, zusammen mit dem Eintrag in `dispatches` (`proposal_id` als Primärschlüssel, also höchstens ein Schreibaufruf je Ticket). Ein zweites Senden ergibt 409 `replay_blocked`. Verworfen oder abgelaufen wird `EXPIRED`. Eine Ablehnung legt `REJECTED` an, ohne Ticket.

## Sperre (Tabellen `blocked_ids`, `blocked_hashes`)

Jede Ablehnung sperrt die `vorschlag_id` und den Inhalts-Hash. Geprüft wird beim Anlegen, beim Freigeben (gegen den endgültigen Inhalt) und beim Ausführen, jeweils in der Transaktion des Zustandswechsels. Eine Sperre wird nie aufgehoben.

## Protokoll (Audit-Kette mit Outbox)

Jeder Zustandswechsel schreibt seinen Eintrag in derselben SQLite-Transaktion in `audit_outbox`. Danach wird er ins hash-verkettete `audit.jsonl` übertragen und aus der Outbox gelöscht. Stürzt das Gate dazwischen ab, trägt der nächste Start ihn nach. Ein Eintrag, der schon im Log steht, aber noch in der Outbox liegt, wird nicht doppelt geschrieben. Der Anker neben dem Log zeigt ein abgeschnittenes Ende.

## Regeln, die immer gelten

- I3a: Ein gesperrter Inhalt wird nie freigegeben.
- I3b: Ein gesperrter Inhalt wird nie ausgeführt, auch nicht mit einem älteren Ticket.
- I2: Ein Ticket wird höchstens einmal eingelöst.
- I10: Kein Zustandswechsel bleibt ohne Protokoll-Eintrag.
- I_SENDEN: Nie zwei Schreibaufrufe mit demselben Ticket, auch nicht nach einer Zeitüberschreitung.
- I_UNKLAR: Solange ein Inhalt unklar ist, wird er weder neu vorgeschlagen noch von einem Geschwister gesendet.

Stufe 1 (AUTO) stellt kein Ticket aus und sendet nicht über diesen Weg. AUTO bleiben nur interne, umkehrbare, kostenlose Aktionen (`rules.py`).

Geprüft durch `test_grenzen.py` (alle 84 Zellen aus 12 Zuständen mal 7 Ereignissen: 8 gültig, 76 abgelehnt), `test_angriffe.py` (Angriffe aus ANGRIFFE.md), `test_sperre.py` (I3a, I3b), `test_protokoll.py` (I10, F2, F6), `test_ausgang.py` (OUTCOME_UNKNOWN, I_SENDEN, I_UNKLAR), `eval_check.py` (I2 mit 30 parallelen Versuchen) und `modell_gate.py` (alle sechs im Modell). `pruefe_modell.py` prüft das Modell gegen `modell_erwartungen.json`: normal ok, `--alt` muss I3a, I3b, I10 und I_UNKLAR verletzen, `--ohne-verbrauch` muss I_SENDEN verletzen.
