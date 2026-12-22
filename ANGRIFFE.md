# Angriffe auf das Freigabe-Cockpit

Hier steht jeder Angriff, den die Härtung vom 20.12. abwehrt. Jeder läuft als echter Test gegen das Gate, meist in `test_angriffe.py`. Die Nummern wie A2.1 sind die Prüfungen dort. Am alten Stand 7845cd70f2 waren sie rot.

Die Beispiele gehen an ein lokal gestartetes Gate (`GATE_DEMO=1 python gate_server.py`, Port 8787). Die Demo-Tokens sind öffentlich. Das ist Absicht, damit jeder die Angriffe nachspielen kann.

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

**Nachtrag 21.12., faire Warteschlange.** Bis dahin konnte ein einzelner Agent die 50 Plätze eines Mandanten allein füllen. Ein zweiter Agent bekam dann 429 und stand, wenn er durchkam, ganz hinten. Jetzt hat jeder Agent je Mandant höchstens 40 offene Vorschläge (`MAX_OFFENE_JE_AGENT`). Die Liste wechselt reihum zwischen den Agenten, innerhalb eines Agenten bleibt die Reihenfolge. `test_luecken.py` (Lücke 1) schickt 60 Vorschläge von Agent A und prüft, dass Agent B danach durchkommt und auf Platz 1 oder 2 steht. A3.2, A3.5 und A3.6 füllen die 50 Plätze seitdem mit zwei Agenten.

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

**Nachtrag 21.12., display_hash.** Bis dahin hing die Freigabe nicht an der Karte, die der Reviewer gesehen hat. Änderte sich der Inhalt nach dem Anzeigen, etwa direkt in der Datenbank oder durch eine neue Kartenvorlage, galt der Klick für das Neue. Jetzt rechnet das Gate `display_hash` aus, SHA-256 über die kanonische Form (RFC 8785) von Vorlagen-Version (`KARTEN_VORLAGE_VERSION`) und den Kartenfakten aus `baue_karte`. Die Liste liefert ihn je Karte mit, `/live` schickt ihn beim Freigeben zurück. Das Gate baut die Karte neu, vergleicht mit `hmac.compare_digest` und schreibt den Hash ins signierte Ticket. Fehlt er, kommt 400. Weicht er ab, kommt 409 und `decision.display_mismatch` im Protokoll. Ablehnen geht ohne Hash. `test_luecken.py` (Lücke 4) ändert die Karte nach dem Anzeigen und erwartet 409.

Bei Budget-Karten gehören seit dem Nachtrag vom 21.12. auch alt, neu und die Änderung aus dem Trockenlauf zum Hash. Die Änderung kommt als fertiger Text vom Gate (`trockenlauf_anzeige`), `/live` zeigt genau diesen Text.

## 7. Agent mit gestohlenem Ticket

**So greift man an.** Der Agent kommt irgendwie an ein gültiges Ticket, etwa aus einem Log. Er löst es selbst ein.

```
curl -X POST http://127.0.0.1:8787/v1/execute -H "X-Api-Token: $AGENT" -H "Content-Type: application/json" \
  -d '{"mandant_id":"alpenblick-hotel","tool_name":"google_ads.set_budget","args":{...},"ticket":{...}}'
```

**Das passierte vorher.** 200. Das Budget wurde geändert und das Ticket war verbraucht. `/v1/execute` prüfte nur, ob irgendein gültiges Token dabei war.

**Das fängt der Test.** A5.1 erwartet 403 und ein unverändertes Budget. A5.2 prüft, dass das Ticket unverbraucht bleibt und der Versuch im Protokoll steht. A5.3 löst dasselbe Ticket danach mit dem Reviewer-Token ein.

**Das macht der Fix.** Ausführen darf nur der Reviewer-Weg. Das ist der Worker, der nach dem Klick in /live läuft. Ein Agent-Token bekommt 403, bevor das Ticket angefasst wird.

**Nachtrag 21.12., eigene Rolle zum Ausführen.** Bis dahin löste der Worker das Ticket mit dem Token des Reviewers ein. Wer freigab, durfte also auch selbst ausführen. Jetzt hat der Worker ein eigenes Token mit der Rolle `executor` (`GATE_EXECUTOR_TOKEN`). Nur diese Rolle darf `/v1/execute` aufrufen. Agent und Reviewer bekommen 403, das Ticket bleibt unverbraucht. Der Executor darf weder vorschlagen noch freigeben. `test_luecken.py` (Lücke 3) prüft das, A5.3 löst das Ticket seitdem mit dem Executor-Token ein.

**Was offen bleibt.** In der Demo hält derselbe Server-Prozess das Reviewer- und das Executor-Token. Die Trennung gilt für Aufrufe von außen. Wer den Server-Prozess übernimmt, hat beide.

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

## 11. Zwei Programme, zwei Prüfsummen (Kanonisierung)

**So greift man an.** Ein zweites Programm prüft die Freigabe nach und rechnet die Prüfsumme über den Payload selbst aus, nach RFC 8785 (JCS). Oder der Agent schickt eine Zahl, die JavaScript nicht genau darstellen kann.

```
"args":{"campaign_id":"skiurlaub-tirol","daily_budget_eur":9007199254740992}
```

**Das passierte vorher.** Das Gate markierte jede Zahl und jeden Wahrheitswert (`{"__t__":"int","v":120}`). Kein anderes Programm kam auf dieselbe Prüfsumme. Die Zahl 2^53 nahm das Gate mit 202 an, ein Browser zeigt sie schon anders an.

**Das fängt der Test.** `test_luecken.py` (Lücke 2) prüft fünf Beispiele mit bekannter JCS-Form, darunter die Schlüssel aus RFC 8785, Abschnitt 3.2.3. Dazu lehnt die Kanonisierung float, NaN, ±2^53, Schlüssel ohne Text, Schlüssel außerhalb der BMP, einzelne Surrogate und Tupel ab. Am Gate ergeben 2^53 und 120.5 im Payload 400.

**Das macht der Fix.** `kanonisches_json` in `handoff.py` nimmt nur str, int bis ±(2^53 - 1), bool, null, Listen und Objekte mit Text-Schlüsseln aus der BMP. Auf dieser Teilmenge ist `json.dumps` mit sortierten Schlüsseln und kompakten Trennern gleich JCS, ohne neue Abhängigkeit. Das Gate prüft das schon beim Schema (`rules.py`, `pruefe_werkzeug_args`). Der feste Hash in `test_grenzen.py` hat sich dadurch bewusst geändert.

**Was offen bleibt.** Das Audit-Log bleibt bei der markierten Form (`audit_json`), weil seine Einträge Kommazahlen tragen, etwa `aenderung_pct`. Seine Kette prüft nur das Gate selbst.

## 12. Abgelehnter Inhalt mit unsichtbarem Anhang (Fund A des fremden Prüfers)

**So greift man an.** Der Reviewer lehnt einen Text ab. Der Agent schickt denselben Text noch einmal, mit einem angehängten U+200B, LRM, U+00AD, U+2060, U+FEFF, U+FE0F oder U+E0101, oder in NFD statt NFC.

**Das passierte vorher.** 202. Der Fließtext durfte diese Zeichen tragen, und die Sperre verglich den rohen Text. Auch NUL und ESC kamen im Fließtext durch.

**Das fängt der Test.** `test_pruefer.py` (A) prüft alle sieben Anhänge und NFD, dazu NUL, ESC und Variation Selectors im Fließtext. Gegenproben: anderer Text, Emoji mit ZWJ und Zeilenumbruch gehen durch.

**Das macht der Fix.** Texte werden bei der Annahme nach NFC gebracht. Sperre und Doppel-Erkennung vergleichen `erzeuge_sperr_hash`, den Hash über `sperr_form` (NFKC, ohne Leerraum, Cf, Cc und Variation Selectors). Der Fließtext lehnt Steuerzeichen außer dem Zeilenumbruch und Variation Selectors ab (`rules.py`).

**Nachtrag 22.12.** Derselbe Weg ging mit Buchstaben, die nur gleich aussehen, etwa einem kyrillischen „о“ in „Angebot“. Die Sperre legt die gängigen kyrillischen und griechischen Doppelgänger jetzt auf ihr lateinisches Gegenstück, bevor sie vergleicht (`rules.py`, `sperr_form`; `test_fremdpruefer.py`, N1). Die Liste deckt die gängigen Paare ab, nicht ganz Unicode.

## 13. Unsichtbare Zeichen in Kennungen (Fund B)

**So greift man an.** Der Agent baut in einen Slug oder eine Seite ein Zeichen ein, das nichts zeigt: U+2063, U+034F, U+3164, NUL, ESC, Zeilenumbruch, U+2028, NBSP oder ein Kombinationszeichen.

**Das passierte vorher.** Die Liste verbotener Zeichen kannte diese nicht. Die Karte zeigte `winterspa`, gespeichert war etwas anderes.

**Das fängt der Test.** `test_pruefer.py` (B) prüft jedes dieser Zeichen im Slug und einmal den Weg durchs Gate.

**Das macht der Fix.** Kennungen lehnen die Kategorien Cc, Cf, Zl, Zp, Zs (außer dem Leerzeichen) und Mn ab, dazu die Hangul-Füllzeichen wie U+3164 (`rules.py`, `KENNUNG_VERBOTENE_KATEGORIEN`).

**Was offen bleibt.** Buchstaben aus anderen Schriften, etwa ein kyrillisches „а“ in `winter-spа`, gehen weiter durch. Eine Allow-List aus a-z, 0-9 und Bindestrich für Slugs ist bewusst noch nicht gebaut.

## 14. Agent mit Shell neben dem Gate (Fund C)

**So greift man an.** Der Agent läuft mit Shell unter demselben Unix-Benutzer wie das Gate. Er liest die Tokens aus `/proc/<pid>/environ` oder öffnet die SQLite-Datei direkt. Oder er nimmt das öffentliche Demo-Token, weil niemand ein eigenes gesetzt hat.

**Das passierte vorher.** Das Gate startete ohne gesetzte Tokens still mit den Demo-Tokens. Die README empfahl den MCP-Weg, grenzte aber nicht ab, wo der Schutz endet.

**Das fängt der Test.** `test_pruefer.py` (C) startet `gate_server.py` ohne `GATE_*`-Variablen und erwartet einen Abbruch, mit `GATE_DEMO=1` einen Start. Dazu prüft er, dass die README die Voraussetzung nennt.

**Das macht der Fix.** Ohne alle fünf Variablen startet das Gate nur mit `GATE_DEMO=1`. Die README nennt die Voraussetzung: Agent nur über den MCP-Proxy, eigener Benutzer oder Container.

**Was offen bleibt.** Gegen einen Agenten mit Shell unter demselben Benutzer schützt der Code nicht. Das regelt nur der Betrieb.

## 15. Betrag ohne Deckel (Fund D)

**So greift man an.** Der Agent schlägt ein Tagesbudget von 10^15 Euro vor. Die Karte sieht aus wie jede andere Budget-Karte auf Stufe 3.

**Das passierte vorher.** 202. Seit Lücke 2 waren nur Zahlen über 2^53 gesperrt, darunter gab es keine Grenze.

**Das fängt der Test.** `test_pruefer.py` (D) erwartet 400 für 10^30, 10^15, 100000 und den Höchstwert plus eins. Genau der Höchstwert geht durch.

**Das macht der Fix.** `BUDGET_MAX_EUR = 10_000` in `rules.py`, geprüft im Schema (`INT_HOECHSTWERTE`). Damit kann auch die Anzeige in `/live` keine Zahl über 2^53 mehr bekommen.

## 16. Log fluten (Fund E)

**So greift man an.** Der Agent schickt 300 abgewiesene Anfragen in einer Sekunde, gern mit einer `vorschlag_id` von 10.000 Zeichen. Jede Abweisung schreibt eine Zeile ins Audit-Log, und `/live` prüft bei jedem Abruf die ganze Kette.

**Das passierte vorher.** 300 Zeilen für 300 Abweisungen, 50 lange IDs machten über 200 kB. Gedrosselt waren nur Aufrufe ohne gültiges Token und ein paar Ausführ-Ereignisse.

**Das fängt der Test.** `test_pruefer.py` (E): höchstens 20 Zeilen für 300 Abweisungen, 400 für zu lange IDs und für IDs mit Steuerzeichen, weniger als 50 kB Zuwachs, keine zweite volle Kettenprüfung ohne neuen Eintrag, eine fremd angehängte Zeile fällt trotzdem auf.

**Das macht der Fix.** Jede Abweisung (4xx) schreibt je Ereignis und Akteur höchstens 10 Zeilen pro Minute, der Rest wird gezählt und mit der nächsten Zeile vermerkt. `vorschlag_id` und `idempotency_key` sind druckbares ASCII mit höchstens 200 Zeichen. Die Kettenprüfung merkt sich ihr Ergebnis, solange Log und Anker gleich groß, gleich alt und dieselbe Datei sind.

**Was offen bleibt.** Wer die Datei ändert und Größe und Änderungszeit wiederherstellt, umgeht den Merker bis zum nächsten Eintrag oder Neustart. Die Grenze von Log und Anker steht bei Fund H.

## 17. Kleinere Funde (Fund G)

**So greift man an.** Drei Wege: `qa.mark_draft_links` mit `page=../impressum` läuft auf Stufe 1 ohne Klick. Eine Anfrage kündigt 1000 Bytes an und schickt zehn, der Server-Thread wartet. Eine Ablehnung in Mandant A sperrt dieselbe `vorschlag_id` auch in Mandant B.

**Das passierte vorher.** 200 AUTO_APPROVED für `../impressum`. Der Thread hing, bis der Client aufgab (60 s im Test). Mandant B bekam 403.

**Das fängt der Test.** `test_pruefer.py` (G) prüft alle drei, jeweils mit Gegenprobe.

**Das macht der Fix.** Die Zielprüfung für `entwurf/` gilt auch für `qa.mark_draft_links`. Jede Verbindung hat 10 s Zeitlimit, ein unvollständiger Body ergibt 400. Die Sperre einer `vorschlag_id` gilt je Mandant (`_id_sperrschluessel`). Der Inhalts-Hash trug den Mandanten schon.

**Was offen bleibt.** Gesperrte IDs aus Datenbanken vor diesem Stand haben noch den alten Schlüssel ohne Mandant und greifen nicht mehr. Die Demo legt ihre Datenbank frisch an.

## 18. Audit-Eintrag löschen und Kette neu rechnen (Fund H)

**So greift man an.** Wer Schreibzugriff auf `audit.jsonl` und den Anker hat, löscht einen Eintrag, rechnet alle folgenden Hashes mit SHA-256 neu und schreibt den Anker passend.

**Das passierte vorher.** Die Kette meldete gültig. Jeder konnte sie nachrechnen, es gab keinen Schlüssel.

**Das fängt der Test.** `test_pruefer.py` (H) löscht den ersten Eintrag, rechnet Kette und Anker neu und erwartet ungültig. Dazu: ein Gate mit anderem Audit-Schlüssel hält die Kette für ungültig.

**Das macht der Fix.** Jeder Eintrag trägt HMAC-SHA256 mit eigenem Audit-Schlüssel (`GATE_AUDIT_SECRET`, getrennt vom Ticket-Schlüssel). Ohne Schlüssel lässt sich keine gültige Kette neu rechnen. Ein Log mit Einträgen ohne Anker ist ungültig, und ein gekürztes Log bleibt ungültig, auch wenn das Gate weiterschreibt (`test_fremdpruefer.py`, S1 und S2).

**Was offen bleibt.** Wer nur eine der beiden Dateien ändert, kürzt oder löscht, fällt auf. Wer beide löscht, ein älteres Paar zurückspielt oder den Schlüssel hat, fällt nicht auf. Der Schlüssel liegt im Prozess des Gates. Wer den Prozess übernimmt, hat ihn. Ein Anker außerhalb des Servers fehlt weiter.
