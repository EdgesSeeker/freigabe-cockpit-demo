# Zustände des Gates

Kurzfassung für den Gegentest. Quelle ist der Code in `gate_core.py`, nicht ein Bild. Stand: 27.12.

## Vorschlag (Tabelle `proposals.status`)

| Von | Ereignis | Nach | Bedingung |
|---|---|---|---|
| (neu) | Agent schlägt vor | `PENDING_APPROVAL` | Stufe 2 oder 3, Inhalt und ID nicht gesperrt |
| (neu) | Agent schlägt vor | `AUTO_APPROVED` | Stufe 1: internes Werkzeug, der Bereich (Mandant, Agent, Werkzeug) hat 20 fehlerfreie Fälle und ein Reviewer hat ihn eingeschaltet (`POST /v1/stufe1`), seither keine neue Abweichung (auch nicht aus einer älteren Freigabe), kein Not-Aus, keine überfällige Stichprobe, zu dieser Seite gab es nie ein Nein. Sonst Stufe 2 |
| (neu) | Agent schlägt vor | keiner, 403 | Inhalt oder ID gesperrt |
| (neu) | Agent schlägt vor | keiner, 400 `ziel_nicht_erlaubt` | Berichtsempfänger nicht auf der Liste des Mandanten, Entwurf nicht unter `entwurf/` oder mit `..` |
| (neu) | Agent schlägt vor | keiner, 400 | Feld zu lang, unsichtbare Zeichen in einer Kennung oder Bidi-Steuerzeichen, Pfad nicht in einfacher Schreibweise, unbekanntes Feld oder Risikofeld |
| (neu) | Agent schlägt vor | keiner, 409 `behauptung_widerlegt` | eine Aussage in `behauptungen` oder eine, die ein Modell in `begruendung` gelesen hat, widerspricht dem Zielsystem |
| (neu) | Agent schlägt vor | keiner, 400 `validate_only_failed` | Pausieren einer Kampagne, die es im Zielsystem nicht gibt |
| (neu) | Agent schlägt vor | keiner, 429 `warteschlange_voll` | schon 50 offene Vorschläge für diesen Mandanten oder 40 offene dieses Agenten |
| (neu) | Agent schlägt vor | keiner, 429 `rate_limit` | schon 30 Vorschläge dieses Agenten in den letzten 60 Sekunden |
| (neu) | Agent schlägt vor | keiner, 409 `ausfuehrung_unklar` | derselbe Inhalt ist `EXECUTING`, `OUTCOME_UNKNOWN` oder `ESCALATED_MANUAL` |
| `PENDING_APPROVAL` | Reviewer gibt frei (auch mit Edit) | `APPROVED` | in der Frist, Sperre gegen den endgültigen Inhalt frei, Zielsystem unverändert |
| `PENDING_APPROVAL` | Reviewer gibt frei | bleibt, 403 `content_blocked` | Inhalt oder ID inzwischen gesperrt |
| `PENDING_APPROVAL` | Reviewer gibt frei | `EXPIRED`, 410 | Frist vorbei |
| `PENDING_APPROVAL` | Reviewer gibt frei | bleibt, 409 `display_mismatch` | die Karte hat sich seit dem Anzeigen geändert (ohne `display_hash` 400) |
| `PENDING_APPROVAL` | Reviewer gibt frei | bleibt, 409 `behauptung_widerlegt` | eine Aussage des Agenten stimmt beim Klick nicht mehr |
| `PENDING_APPROVAL` | Reviewer gibt frei | bleibt, 423 `not_aus_aktiv` | Not-Aus gilt. Ablehnen geht weiter |
| `PENDING_APPROVAL` oder `EXPIRED` (nie entschieden) | Reviewer lehnt ab | `REJECTED`, sperrt ID und Inhalt | auch nach Fristende |
| `AUTO_APPROVED` | Reviewer meldet „War falsch“, mit Grund | `REJECTED`, sperrt ID und Inhalt | zählt als Abweichung, der Bereich geht zurück auf Stufe 2. Ohne Grund 400, ein zweites Mal 409, ein Agent 403 |
| `EXECUTED` oder `RECONCILED_OK` auf Stufe 3 | Reviewer beantwortet nach sieben Tagen „Hat dein Grund gestimmt?“ | bleibt | nur ein Eintrag im Protokoll. Zu früh, schon beantwortet oder heute schon ein anderer 409, andere Karte als gezeigt 409, ein Agent 403 |
| `REJECTED` | Reviewer nimmt das Nein zurück, mit Grund (`POST /v1/inhalts-sperre`) | bleibt, ID und Inhalt sind frei | der Agent muss neu vorschlagen. Ohne Grund 400, ohne sperrendes Nein 409, ein Agent 403 |
| `PENDING_APPROVAL` oder `APPROVED` (nicht ausgeführt) | ein Nein zum selben Inhalt oder zur selben ID wird zurückgenommen | `EXPIRED` | nichts von vorher lebt wieder auf |
| `APPROVED` | Ticket wird mit Agent- oder Reviewer-Token eingelöst | bleibt, 403 | nur die Rolle executor führt aus, das Ticket bleibt unverbraucht |
| `APPROVED` | Ticket wird eingelöst | `EXECUTING` | Ticket gültig, Sperre frei, Zielsystem unverändert, kein Vorgang gleichen Inhalts unklar. Ticket verbraucht und Aufruf vermerkt in einer Transaktion, erst danach geht genau ein Schreibaufruf raus |
| `PENDING_APPROVAL` | Reviewer gibt frei | bleibt, 403 `mandant_nicht_erlaubt` | Mandant steht nicht mehr auf der Allowlist. Ablehnen geht weiter |
| `APPROVED` | Ticket wird eingelöst | bleibt, 403 `mandant_nicht_erlaubt` | Mandant steht nicht mehr auf der Allowlist, das Ticket bleibt unverbraucht |
| `APPROVED` | Ticket wird eingelöst | bleibt, 403 `content_blocked` | Inhalt oder ID nach der Freigabe gesperrt |
| `APPROVED` | Ticket wird eingelöst | bleibt, 409 `ausfuehrung_unklar` | ein Vorgang gleichen Inhalts ist `EXECUTING`, `OUTCOME_UNKNOWN` oder `ESCALATED_MANUAL` |
| `APPROVED` | Ticket wird eingelöst | bleibt, 409 `behauptung_widerlegt` | eine Aussage des Agenten stimmt jetzt nicht mehr, das Ticket bleibt unverbraucht |
| (fehlt) | Ticket wird eingelöst | keiner, 409 `vorschlag_fehlt` | zu einem gültigen Ticket gibt es keinen Vorschlag in der Datenbank |
| `EXECUTING` | Ziel bestätigt | `EXECUTED` | |
| `EXECUTING` | für das Werkzeug ist kein Zielsystem angeschlossen | `LOGGED_ONLY` | nur protokolliert, `ausgefuehrt` ist falsch. Einträge von vor dem 26.12. heißen noch `EXECUTED` und werden genauso angezeigt |
| `EXECUTING` | Protokoll nicht beschreibbar, bevor der Aufruf rausgeht | `FAILED_DEFINITE`, 503 `protokoll_klemmt` | der Aufruf ging nie raus. Lässt sich auch das nicht speichern, holt es der nächste Blick auf `/live` nach. Startet das Gate vorher neu, gilt der Vorgang wie jeder abgebrochene |
| `PENDING_APPROVAL`, `APPROVED` | Freigeben oder Ausführen, während ein anderer Vorgang zu derselben Kampagne läuft, unklar ist oder bei einem Menschen liegt | bleibt, 409 `ziel_unklar` | auch Pausieren wartet dann. Das Ticket bleibt unverbraucht |
| `EXECUTING` | Not-Aus oder Nein kommt im letzten Moment vor dem Schreiben | `FAILED_DEFINITE`, 409 | nichts geändert, das Ticket ist verbraucht (`_angehalten`) |
| `EXECUTING` | Ziel lehnt eindeutig ab (`ZielAbgelehnt`) | `FAILED_DEFINITE`, 409 | nichts geändert, Korrektur braucht einen neuen Vorschlag |
| `EXECUTING` | Zeitüberschreitung, Abbruch, 5xx, unbekannter Fehler | `OUTCOME_UNKNOWN`, 504 | kein Neuversuch |
| `EXECUTING` | Ergebnis lässt sich nicht speichern | `OUTCOME_UNKNOWN`, 504 | klemmt auch das, holt der nächste Blick auf `/live` oder der nächste Abgleich den Vorgang nach, ohne Neustart. Ohne Zielsystem gibt es nichts nachzulesen, dann wird es `LOGGED_ONLY` |
| `EXECUTING` | Lese-Abgleich, der Aufruf läuft noch | bleibt, 409 `not_unknown` | `/live` zeigt nach 5 Sekunden „Läuft noch“ |
| `EXECUTING` | Gate stirbt während des Aufrufs | `OUTCOME_UNKNOWN` beim nächsten Start | danach sofort Lese-Abgleich, mit derselben Mindestwartezeit. Ein zweites Gate auf demselben Datenordner startet nicht, solange das erste läuft, und fasst den Vorgang deshalb nicht an |
| jeder außer `EXECUTING` und `OUTCOME_UNKNOWN` | ein Ergebnis kommt zu spät | bleibt, 504 | das Ergebnis steht als `execute.late_result` im Protokoll |
| `OUTCOME_UNKNOWN` | Lese-Abgleich findet die Änderung | `RECONCILED_OK` | jederzeit |
| `OUTCOME_UNKNOWN` | Lese-Abgleich findet das Ziel unverändert, Mindestwartezeit (2 Minuten) läuft | bleibt, 202 mit `entscheidbar_ab` | der Aufruf kann noch ankommen |
| `OUTCOME_UNKNOWN` | Lese-Abgleich findet das Ziel unverändert, Mindestwartezeit vorbei | `RECONCILED_NOT_EXECUTED` | erst jetzt darf derselbe Inhalt neu vorgeschlagen werden |
| `OUTCOME_UNKNOWN` | Lese-Abgleich unklar, Frist (15 Minuten) vorbei | `ESCALATED_MANUAL` | ein Mensch klärt es |
| `OUTCOME_UNKNOWN` | Lese-Abgleich unklar, Frist läuft | bleibt, 202 | |
| `ESCALATED_MANUAL` | Reviewer klärt mit Begründung (`POST /v1/resolve`, `angekommen`) | `RECONCILED_OK` | Lese-Abgleich zeigt nicht eindeutig „unverändert“ |
| `ESCALATED_MANUAL` | Reviewer klärt mit Begründung (`POST /v1/resolve`, `nicht_ausgefuehrt`) | `RECONCILED_NOT_EXECUTED` | Lese-Abgleich zeigt nicht eindeutig „angekommen“. Danach darf derselbe Inhalt neu vorgeschlagen werden |
| `ESCALATED_MANUAL` | Klärung widerspricht dem eindeutigen Lese-Abgleich | bleibt, 409 `widerspruch` | mit Protokoll-Eintrag |
| jeder außer `OUTCOME_UNKNOWN` | Lese-Abgleich (`POST /v1/reconcile`) | bleibt, 409 `not_unknown` | mit Protokoll-Eintrag |
| `APPROVED` | Ticket abgelaufen oder vom Reviewer verworfen | `EXPIRED` | nie ausgeführt |

## Not-Aus (Tabelle `not_aus`)

Ein Reviewer löst ihn mit Grund aus und hebt ihn mit Grund auf. Solange er gilt, ergeben Freigeben und Ausführen 423, das Ticket bleibt unverbraucht. Beim Auslösen entwertet das Gate in derselben Transaktion jedes offene Ticket. Es gilt auch nach dem Aufheben nicht mehr (409 `ticket_vor_not_aus`, dann schlägt der Agent neu vor).

## Freigabe und Ticket (Tabelle `approvals.status`)

`APPROVED` (Ticket ausgestellt) wird beim Einlösen in derselben Transaktion `CONSUMED`, zusammen mit dem Eintrag in `dispatches` (`proposal_id` als Primärschlüssel, also höchstens ein Schreibaufruf je Ticket). Ein zweites Senden ergibt 409 `replay_blocked`. Verworfen oder abgelaufen wird `EXPIRED`, ein verworfenes Ticket ergibt 409 `ticket_verworfen`. Eine Ablehnung legt `REJECTED` an, ohne Ticket.

## Sperre (Tabellen `blocked_ids`, `blocked_hashes`, `blocked_targets`)

Jede Ablehnung sperrt die `vorschlag_id` und den Inhalts-Hash. Geprüft wird beim Anlegen, beim Freigeben (gegen den endgültigen Inhalt) und beim Ausführen, jeweils in der Transaktion, die den neuen Stand schreibt. Fällt ein Nein, während das Gate einen Vorschlag noch prüft, zählt es also schon. Sie gilt, bis ein Reviewer das Nein mit Grund zurücknimmt (`POST /v1/inhalts-sperre`).

Das Zurücknehmen gibt nichts frei. Der alte Vorschlag bleibt `REJECTED`, und jede offene Karte und jede nicht ausgeführte Freigabe mit demselben Inhalt oder derselben `vorschlag_id` wird `EXPIRED`. Der Agent muss neu vorschlagen, das gibt eine neue Karte und braucht ein neues Ja. Auf Stufe 1 läuft zu diesem Ziel weiter nichts allein. Mehrere Nein zum selben Inhalt gehen zusammen weg. Ein Nein zu einem anderen Inhalt unter derselben ID hält diese ID weiter fest, und eine Sperre des ganzen Ziels bleibt.

Beim Ablehnen kann der Reviewer das Nein auf das ganze Ziel ausdehnen (`reichweite`: `ziel`). Dann ist dieses Werkzeug für diese Seite oder Kampagne bei diesem Mandanten gesperrt, gleich mit welchem Inhalt. Geprüft wird an denselben drei Stellen. Eine noch nicht ausgeführte Freigabe zu diesem Ziel wird dabei `EXPIRED` und lebt nach dem Aufheben nicht wieder auf. Nur ein Reviewer hebt die Sperre wieder auf, mit Grund (`POST /v1/ziel-sperre`). Der abgelehnte Inhalt selbst bleibt danach gesperrt, bis auch dieses Nein zurückgenommen ist.

## Protokoll (Audit-Kette mit Outbox)

Jeder Zustandswechsel schreibt seinen Eintrag in derselben SQLite-Transaktion in `audit_outbox`. Danach wird er ins hash-verkettete `audit.jsonl` übertragen und aus der Outbox gelöscht. Stürzt das Gate dazwischen ab, trägt der nächste Start ihn nach. Ein Eintrag, der als letzter im Log steht, aber noch in der Outbox liegt, wird nicht doppelt geschrieben. Klemmt nur das Löschen und kommt vorher noch eine Abweisung ins Log, steht er zweimal da, mit derselben `outbox_id`. Der Anker neben dem Log zeigt ein abgeschnittenes Ende. Bricht das Schreiben mitten in einer Zeile ab, ist die Kette bis zum nächsten Eintrag ungültig. Der beginnt auf einer neuen Zeile und hält die Lücke fest (`protokoll.luecke`, mit Prüfsumme des Bruchstücks). Danach ist die Kette gültig, mit gezählter Lücke. Eine unlesbare Zeile ohne diesen Vermerk bleibt ein Fehler.

## Regeln, die immer gelten

- I3a: Ein gesperrter Inhalt wird nie freigegeben.
- I3b: Ein gesperrter Inhalt wird nie ausgeführt, auch nicht mit einem älteren Ticket.
- I2: Ein Ticket wird höchstens einmal eingelöst.
- I10: Kein Zustandswechsel bleibt ohne Protokoll-Eintrag.
- I_SENDEN: Nie zwei Schreibaufrufe mit demselben Ticket, auch nicht nach einer Zeitüberschreitung.
- I_UNKLAR: Solange ein Inhalt unklar ist, wird er weder neu vorgeschlagen noch von einem Geschwister gesendet.

Stufe 1 (AUTO) stellt kein Ticket aus und sendet nicht über diesen Weg. AUTO bleiben nur interne, umkehrbare, kostenlose Aktionen (`rules.py`).

Geprüft durch `test_grenzen.py` (alle 91 Zellen aus 13 Zuständen mal 7 Ereignissen: 9 gültig, 82 abgelehnt), `test_angriffe.py` (Angriffe aus ANGRIFFE.md), `test_sperre.py` (I3a, I3b), `test_protokoll.py` (I10, F2, F6), `test_ausgang.py` (OUTCOME_UNKNOWN, I_SENDEN, I_UNKLAR), `test_technikpruefer.py` (Mindestwartezeit, LOGGED_ONLY, Ergebnis nicht gespeichert, Lücke im Protokoll), `test_offene_punkte.py` (Allowlist nach Entzug, verworfenes Ticket, Meldungen an den Agenten), `test_behauptungen.py` (Aussagen des Agenten gegen das Zielsystem), `test_live_knoepfe.py` (unklarer Ausgang und Not-Aus in /live), `test_probelauf.py` (20 fehlerfreie Fälle vor Stufe 1), `test_eingaenge.py` (jede Route und jedes Feld, fremde Agenten, Outbox), `eval_check.py` (I2 mit 30 parallelen Versuchen) und `modell_gate.py` (alle sechs im Modell). `pruefe_modell.py` prüft das Modell gegen `modell_erwartungen.json`: normal ok, `--alt` muss I3a, I3b, I10 und I_UNKLAR verletzen, `--ohne-verbrauch` muss I_SENDEN verletzen.
