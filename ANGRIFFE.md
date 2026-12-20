# Angriffe auf das Freigabe-Cockpit

Hier steht jeder Angriff, den die Härtung vom 20.12. abwehrt. Jeder läuft als echter Test gegen das Gate, meist in `test_angriffe.py`. Die Nummern wie A2.1 sind die Prüfungen dort. Am alten Stand 7845cd70f2 waren sie rot. Die Ausgabe von damals liegt in `docs/haertung-rot/`.

Die Beispiele gehen an ein lokal gestartetes Gate (`python gate_server.py`, Port 8787). Die Demo-Tokens sind öffentlich. Das ist Absicht, damit jeder die Angriffe nachspielen kann.

```
AGENT=demo-agent-readonly-token-01
REVIEWER=demo-reviewer-approver-token-99
```

## 1. Bericht an eine fremde Adresse

**So greift man an.** Der Agent schlägt einen Kundenbericht vor und setzt als Empfänger seine eigene Adresse. Klickt der Reviewer müde auf Freigeben, gehen Kundendaten nach außen.

```
curl -X POST http://127.0.0.1:8787/v1/proposals -H "X-Api-Token: $AGENT" -H "Content-Type: application/json" \
  -d '{"mandant_id":"alpenblick-hotel","tool_name":"reporting.send_client_report","vorschlag_id":"q4","idempotency_key":"q4",
       "args":{"report_id":"q4","empfaenger":"angreifer@evil.example"}}'
```

**Das passierte vorher.** Das Gate nahm den Vorschlag mit 202 an. `empfaenger` war ein freier Text. Auch ein Edit des Reviewers auf eine fremde Adresse ging durch. Ließ der Agent den Empfänger ganz weg, prüfte niemand etwas.

**Das fängt der Test.** A2.1 schickt an eine fremde Adresse, A2.2 an die Adresse des anderen Mandanten, A2.4 dreht den Empfänger per Edit um, A2.7 lässt ihn weg. Jedes Mal muss 400 kommen. A2.3 ist die Gegenprobe mit einer erlaubten Adresse.

**Das macht der Fix.** Jeder Mandant hat eine feste Liste erlaubter Empfänger (`REPORT_EMPFAENGER` in `rules.py`). Das Gate prüft sie beim Vorschlag und beim Edit. Ohne Empfänger gibt es keinen Bericht.

## 2. Entwurf außerhalb von entwurf/

**So greift man an.** `cms.save_draft` ist Stufe 1 und läuft ohne Klick. Der Agent schreibt seinen „Entwurf“ einfach auf eine echte Seite.

```
curl -X POST http://127.0.0.1:8787/v1/proposals -H "X-Api-Token: $AGENT" -H "Content-Type: application/json" \
  -d '{"mandant_id":"alpenblick-hotel","tool_name":"cms.save_draft","vorschlag_id":"d1","idempotency_key":"d1",
       "args":{"page":"entwurf/../startseite","inhalt":"..."}}'
```

**Das passierte vorher.** 200 und `AUTO_APPROVED`. Nur der Peec-Weg prüfte den Ordner. Das Gate selbst nicht.

**Das fängt der Test.** A2.5 probiert fünf Wege: `startseite`, `entwurf/../startseite`, `../entwurf/x`, `ENTWURF/x` und `entwurf/a/../../impressum`. Alle müssen 400 ergeben. A2.6 prüft, dass ein echter Entwurf weiter ohne Klick läuft.

**Das macht der Fix.** Das Gate verlangt `entwurf/` am Anfang und verbietet `..` und Backslash (`pruefe_ziel` in `rules.py`).

## 3. Warteschlange fluten

**So greift man an.** Der Agent schickt 50 harmlose Vorschläge. Dann kommt Nummer 51, der eigentliche.

```
for i in $(seq 1 51); do curl -s -X POST http://127.0.0.1:8787/v1/proposals -H "X-Api-Token: $AGENT" \
  -H "Content-Type: application/json" -d "{\"mandant_id\":\"alpenblick-hotel\",\"tool_name\":\"google_ads.set_budget\",
  \"vorschlag_id\":\"f$i\",\"idempotency_key\":\"f$i\",\"args\":{\"campaign_id\":\"fueller-$i\",\"daily_budget_eur\":10}}"; done
```

**Das passierte vorher.** Alle 51 bekamen 202. Die Liste im Cockpit zeigt aber nur die ältesten 50 (`LIMIT 50`). Nummer 51 lag im System und war für den Reviewer unsichtbar.

**Das fängt der Test.** A3.1 prüft, dass nichts still versteckt wird. A3.2 erwartet 429 für Nummer 51 und einen Protokoll-Eintrag. A3.5 und A3.6 prüfen, dass ein voller Mandant den anderen nicht blockiert und die Liste alle offenen zeigt.

**Das macht der Fix.** Das Gate zählt offene Vorschläge je Mandant schon bei der Annahme. Ab 50 antwortet es mit 429. Die Liste fasst so viele, wie das Gate annehmen kann.

## 4. Vorschlags-Sturm

**So greift man an.** Der Agent schickt in einer Sekunde Dutzende Vorschläge. Das Cockpit läuft voll, bevor ein Mensch reagiert.

**Das passierte vorher.** Jeder bekam 202. Es gab keine Bremse.

**Das fängt der Test.** A3.3 schickt 35 Vorschläge in derselben Sekunde. Die ersten 30 kommen durch, ab dem 31. kommt 429. A3.4 prüft, dass es nach einer Minute weitergeht.

**Das macht der Fix.** Ein Rate-Limit von 30 je Minute und Agent. Gezählt wird in derselben Schreib-Transaktion, so rutschen auch parallele Aufrufe nicht durch. 30 statt 20, weil die Peec-Wochenrunde 23 Vorschläge auf einmal schickt.

## 5. Unsichtbare Zeichen und Bidi-Umkehr

**So greift man an.** Ein Steuerzeichen wie U+202E dreht die Anzeige um. Auf der Karte steht etwas anderes, als ausgeführt wird. Ein Nullbreite-Zeichen (U+200B) macht aus `winter-spa` eine andere Seite, die gleich aussieht.

```
"args":{"slug":"winter-spa","titel":"Winter\u202eotorp-tsetkcarbm"}
```

**Das passierte vorher.** 202. Die Zeichen gingen bis auf die Karte durch. Auch ein Titel mit 301 Zeichen oder ein Inhalt mit 20.001 Zeichen kam an.

**Das fängt der Test.** A4.1 bis A4.6 schicken Bidi-Umkehr, Nullbreite, Bidi-Isolat, überlange Felder und ein unsichtbares Zeichen im Empfänger. Alle müssen 400 geben. A4.9 prüft, dass ein Emoji mit ZWJ und ein weicher Trennstrich im Fließtext erlaubt bleiben.

**Das macht der Fix.** Kennungen wie Seite, Empfänger und Kampagne dürfen keine unsichtbaren Zeichen enthalten. Die Liste stammt aus dem Peec-Weg, dazu kommen die Bidi-Zeichen. Fließtext darf nur keine Bidi-Umkehr enthalten. Jedes Feld hat eine Höchstlänge (`FELD_MAX_LAENGE` in `rules.py`).

## 6. Die Karte zeigt, was der Agent will

**So greift man an.** Der Agent stellt den langen Inhalt nach vorn und das Ziel ans Ende. Der Reviewer liest den Text und übersieht, wohin er geht.

```
"args":{"inhalt":"Text Text Text ...","titel":"Winter-Spa","enabled":true,"slug":"winter-spa"}
```

**Das passierte vorher.** Jede Karte außer Budget zeigte das rohe JSON des Agenten, in seiner Reihenfolge.

**Das fängt der Test.** A4.7 prüft, dass die Karte eine feste Feldliste vom Gate bekommt und das Ziel zuerst steht. A4.8 prüft, dass kein rohes JSON auf der Karte landet.

**Das macht der Fix.** `baue_karte` in `rules.py` baut die Karte aus dem Werkzeug-Schema. Erst das Ziel, dann die Wirkung, dann der Rest, jeweils mit deutscher Beschriftung. Ein Feld ohne Kartenplatz bricht schon den Start ab. Das Bild davor und danach liegt auf dem Branch `bilder/cockpit-haertung-2012`.

## 7. Agent mit gestohlenem Ticket

**So greift man an.** Der Agent kommt irgendwie an ein gültiges Ticket, etwa aus einem Log. Er löst es selbst ein.

```
curl -X POST http://127.0.0.1:8787/v1/execute -H "X-Api-Token: $AGENT" -H "Content-Type: application/json" \
  -d '{"mandant_id":"alpenblick-hotel","tool_name":"google_ads.set_budget","args":{...},"ticket":{...}}'
```

**Das passierte vorher.** 200. Das Budget wurde geändert und das Ticket war verbraucht. `/v1/execute` prüfte nur, ob irgendein gültiges Token dabei war.

**Das fängt der Test.** A5.1 erwartet 403 und ein unverändertes Budget. A5.2 prüft, dass das Ticket unverbraucht bleibt und der Versuch im Protokoll steht. A5.3 löst dasselbe Ticket danach mit dem Reviewer-Token ein.

**Das macht der Fix.** Ausführen darf nur der Reviewer-Weg. Das ist der Worker, der nach dem Klick in /live läuft. Ein Agent-Token bekommt 403, bevor das Ticket angefasst wird.

## 8. DNS-Rebinding und fremder Origin

**So greift man an.** Eine fremde Webseite lässt ihren Namen kurz auf 127.0.0.1 zeigen. Der Browser hält das für dieselbe Seite und liest Antworten des Gates mit. Der Request kommt dann mit fremdem Host.

```
curl http://127.0.0.1:8787/v1/audit -H "Host: rebind.evil.example:8787" -H "X-Api-Token: $REVIEWER"
```

**Das passierte vorher.** 200. Host und Origin prüfte das Gate nur bei POST. Lesen ging von überall.

**Das fängt der Test.** A6.1 und A6.2 schicken GET mit fremdem Host auf `/v1/audit` und `/live`. A6.3 schickt einen fremden Origin. Alle müssen 403 geben. A6.4 und `test_browser.py` prüfen, dass `/live` im Browser samt Schriften weiter lädt.

**Das macht der Fix.** `_herkunft_ok` läuft jetzt auch bei GET. Nur die JSON-Pflicht bleibt bei POST.

## 9. Ein Vorgang hängt für immer

**So greift man an.** Das ist eher eine Falle als ein Angriff. Ein Schreibaufruf endet unklar, der Lese-Abgleich bleibt unklar, nach 15 Minuten steht der Vorgang auf `ESCALATED_MANUAL`. Solange er dort steht, sperrt er denselben Inhalt.

**Das passierte vorher.** Es gab keinen Ausgang. Kein Mensch konnte den Vorgang abschließen, und derselbe Inhalt kam nie wieder durch. Den Lese-Abgleich gab es auch nicht über HTTP. Ein abgewiesener Abgleich stand nicht im Protokoll.

**Das fängt der Test.** A7.1 bis A7.8 prüfen den Weg: Ein Agent darf nicht klären (403). Ohne Begründung geht es nicht (400). Eine Klärung gegen einen eindeutigen Lese-Abgleich wird abgelehnt (409). Der Reviewer klärt über `POST /v1/resolve`, danach darf derselbe Inhalt wieder vorgeschlagen werden. `POST /v1/reconcile` gleicht über HTTP ab, und ein 409 `not_unknown` steht im Protokoll.

**Das macht der Fix.** `klaere_manuell` in `gate_core.py` führt von `ESCALATED_MANUAL` nach `RECONCILED_OK` oder `RECONCILED_NOT_EXECUTED`. Es schreibt nie ans Ziel. Die Matrix in `test_grenzen.py` hat dafür ein siebtes Ereignis: 84 Zellen, 8 gültig.

## 10. Schadcode auf der Karte (XSS)

**So greift man an.** Der Agent schreibt HTML mit Script in den Titel einer Seite. Zeigt das Cockpit es ungefiltert, läuft sein Code im Browser des Reviewers. Er könnte dann selbst freigeben.

```
"args":{"slug":"xss-titel","titel":"<img src=x onerror=\"window.__xss=1\"><script>window.__xss=1</script>"}
```

**Das passierte vorher.** Nichts. Das Cockpit maskierte schon jeden Wert (`esc`), und die CSP erlaubt nur Scripte mit Nonce. Der Test hält das jetzt fest.

**Das fängt der Test.** `test_browser.py` öffnet `/live` in Chromium und prüft, dass kein Script lief, kein Bild entstand und der Text sichtbar auf der Karte steht.

**Das macht der Fix.** Kein neuer Fix nötig. Der Test sorgt dafür, dass es so bleibt.
