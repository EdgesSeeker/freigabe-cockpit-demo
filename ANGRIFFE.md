# Angriffe auf das Freigabe-Cockpit

| Wie sicher | Was das heißt | Nummern |
|---|---|---|
| Gesperrt | Fester Code sagt Nein, ein Test hält es. | 1, 2, 3, 4, 5, 6, 8, 10, 13, 15, 30, 32, 34 |
| Gesperrt, mit Rest | Der Weg ist zu. Was übrig bleibt, steht im Abschnitt. | 7, 11, 12, 16, 17, 18, 20, 21, 22, 23, 24, 25, 28, 29, 31, 33 |
| Hängt am Menschen | Das Gate zeigt es. Entscheiden muss, wer klickt. | 9, 19, 26 |
| Löst nur der Betrieb | Der Code kann das nicht. | 14, 27 |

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

**Das passierte vorher.** Alle 51 bekamen 202. Die Liste im Cockpit zeigt aber nur die ältesten 50 (`LIMIT 50`). Nummer 51 lag im System und war für den Reviewer unsichtbar. Später konnte noch ein einzelner Agent die 50 Plätze eines Mandanten allein füllen. Ein zweiter bekam 429 oder stand ganz hinten.

**Das fängt der Test.** A3.1 prüft, dass nichts still versteckt wird. A3.2 erwartet 429 für Nummer 51 und einen Protokoll-Eintrag. A3.5 und A3.6 prüfen, dass ein voller Mandant den anderen nicht blockiert und die Liste alle offenen zeigt. A3.2, A3.5 und A3.6 füllen die 50 Plätze mit zwei Agenten. `test_luecken.py` (Lücke 1) schickt 60 Vorschläge von Agent A und prüft, dass Agent B danach durchkommt und auf Platz 1 oder 2 steht.

**Das macht der Fix.** Das Gate zählt offene Vorschläge je Mandant schon bei der Annahme. Ab 50 antwortet es mit 429, für einen einzelnen Agenten schon ab 40 (`MAX_OFFENE_JE_AGENT`). Die Liste fasst so viele, wie das Gate annehmen kann, und wechselt reihum zwischen den Agenten. Innerhalb eines Agenten bleibt die Reihenfolge.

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

**Das macht der Fix.** Kennungen wie Seite, Empfänger und Kampagne bestehen nur aus erlaubten Zeichen (Punkt 13). Fließtext darf keine Bidi-Umkehr und nichts Unsichtbares enthalten, außer weichem Trennstrich, Emoji-Verbinder und Richtungsmarken. Jedes Feld hat eine Höchstlänge (`FELD_MAX_LAENGE` in `rules.py`).

## 6. Die Karte zeigt, was der Agent will

**So greift man an.** Der Agent stellt den langen Inhalt nach vorn und das Ziel ans Ende. Der Reviewer liest den Text und übersieht, wohin er geht.

```
"args":{"inhalt":"Text Text Text ...","titel":"Winter-Spa","enabled":true,"slug":"winter-spa"}
```

**Das passierte vorher.** Jede Karte außer Budget zeigte das rohe JSON des Agenten, in seiner Reihenfolge. Die Freigabe hing auch nicht an der Karte, die der Reviewer gesehen hat. Änderte sich der Inhalt nach dem Anzeigen, etwa direkt in der Datenbank oder durch eine neue Kartenvorlage, galt der Klick für das Neue.

**Das fängt der Test.** A4.7 prüft, dass die Karte eine feste Feldliste vom Gate bekommt und das Ziel zuerst steht. A4.8 prüft, dass kein rohes JSON auf der Karte landet. `test_luecken.py` (Lücke 4) ändert die Karte nach dem Anzeigen und erwartet 409.

**Das macht der Fix.** `baue_karte` in `rules.py` baut die Karte aus dem Werkzeug-Schema. Erst das Ziel, dann die Wirkung, dann der Rest, jeweils mit deutscher Beschriftung. Ein Feld ohne Kartenplatz bricht schon den Start ab.

Der Klick gilt nur für die gesehene Karte. Das Gate rechnet `display_hash` aus, SHA-256 über die kanonische Form (RFC 8785) von Vorlagen-Version (`KARTEN_VORLAGE_VERSION`) und den Kartenfakten aus `baue_karte`. Bei Budget-Karten gehören auch alt, neu und die Änderung aus dem Trockenlauf dazu. Die Änderung kommt als fertiger Text vom Gate (`trockenlauf_anzeige`), `/live` zeigt genau diesen Text. Die Liste liefert den Hash je Karte mit, `/live` schickt ihn beim Freigeben zurück. Das Gate baut die Karte neu, vergleicht mit `hmac.compare_digest` und schreibt den Hash ins signierte Ticket. Fehlt er, kommt 400. Weicht er ab, kommt 409 und `decision.display_mismatch` im Protokoll. Ablehnen geht ohne Hash.

## 7. Agent mit gestohlenem Ticket

**So greift man an.** Der Agent kommt irgendwie an ein gültiges Ticket, etwa aus einem Log. Er löst es selbst ein.

```
curl -X POST http://127.0.0.1:8787/v1/execute -H "X-Api-Token: $AGENT" -H "Content-Type: application/json" \
  -d '{"mandant_id":"alpenblick-hotel","tool_name":"google_ads.set_budget","args":{...},"ticket":{...}}'
```

**Das passierte vorher.** 200. Das Budget wurde geändert und das Ticket war verbraucht. `/v1/execute` prüfte nur, ob irgendein gültiges Token dabei war. Danach löste der Worker das Ticket mit dem Token des Reviewers ein. Wer freigab, durfte also auch selbst ausführen.

**Das fängt der Test.** A5.1 erwartet 403 und ein unverändertes Budget. A5.2 prüft, dass das Ticket unverbraucht bleibt und der Versuch im Protokoll steht. A5.3 löst dasselbe Ticket danach mit dem Executor-Token ein. `test_luecken.py` (Lücke 3) prüft die Rollen.

**Das macht der Fix.** Ausführen darf nur der Worker, der nach dem Klick in /live läuft. Er hat dafür ein eigenes Token mit der Rolle `executor` (`GATE_EXECUTOR_TOKEN`). Agent und Reviewer bekommen 403, bevor das Ticket angefasst wird. Der Executor darf weder vorschlagen noch freigeben.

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

**Das macht der Fix.** `klaere_manuell` in `gate_core.py` führt von `ESCALATED_MANUAL` nach `RECONCILED_OK` oder `RECONCILED_NOT_EXECUTED`. Es schreibt nie ans Ziel. Die Matrix in `test_grenzen.py` hat dafür ein siebtes Ereignis: 91 Zellen, 9 gültig.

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

**Das passierte vorher.** 202. Der Fließtext durfte diese Zeichen tragen, und die Sperre verglich den rohen Text. Auch NUL und ESC kamen im Fließtext durch. Derselbe Weg ging mit Buchstaben, die nur gleich aussehen, etwa einem kyrillischen „о“ in „Angebot“, mit einem anderen Strich (`Winter‐Angebot` mit U+2010) und mit typografischen Anführungszeichen.

**Das fängt der Test.** `test_pruefer.py` (A) prüft alle sieben Anhänge und NFD, dazu NUL, ESC und Variation Selectors im Fließtext. Gegenproben: anderer Text, Emoji mit ZWJ und Zeilenumbruch gehen durch. `test_fremdpruefer.py` (N1) prüft die Doppelgänger.

**Das macht der Fix.** Texte werden bei der Annahme nach NFC gebracht. Sperre und Doppel-Erkennung vergleichen `erzeuge_sperr_hash`, den Hash über `sperr_form` (ohne Zeichen, die nichts zeigen, NFKC, ohne Leerraum). Vorher legt `sperr_form` die gängigen kyrillischen, griechischen und armenischen Doppelgänger auf ihr lateinisches Gegenstück, alle Striche auf `-` und die üblichen Anführungszeichen auf gerade. Alte Ablehnungen bekommen beim Start die neue Form dazu. Der Fließtext lehnt Steuerzeichen außer dem Zeilenumbruch und Variation Selectors ab (`rules.py`). Was nichts zeigt, steht seit dem 30.12. in einer einzigen Liste (`LEERE_ZEICHEN`), und Annahme, Sperre und Längenprüfung fragen dieselbe Funktion (`zeigt_nichts`). Vorher waren es mehrere Listen, und jede kannte andere Zeichen.

**Was offen bleibt.** Die Liste deckt die gängigen Paare ab, nicht ganz Unicode. Seltene Schriften wie Cherokee fehlen. Der Text liegt dann wieder beim Menschen.

## 13. Unsichtbare und fremde Zeichen in Kennungen (Fund B, noch einmal am 30.12.)

**So greift man an.** Der Agent baut in einen Slug oder eine Seite ein Zeichen ein, das nichts zeigt: U+2063, U+034F, U+3164, NUL, ESC, Zeilenumbruch, U+2028, NBSP oder ein Kombinationszeichen. Oder er nimmt U+2800, das leere Braille-Zeichen. Oder ein kyrillisches „а“ in `winter-spа`.

**Das passierte vorher.** Die Liste verbotener Zeichen kannte immer nur die Zeichen, die schon jemand probiert hatte. Die Karte zeigte `winterspa`, gespeichert war etwas anderes. U+2800 kam noch am 30.12. durch, nachdem die Liste schon mehrmals ergänzt war. Ein abgelehnter Bericht ging damit ein zweites Mal ein.

**Das fängt der Test.** `test_pruefer.py` (B) geht jedes Zeichen von Unicode durch und erwartet, dass eine Kennung nur die erlaubten nimmt. `test_sperre.py` lehnt mit jedem Werkzeug etwas ab und schickt es dann in über tausend anderen Schreibweisen, in jedem Feld, das kein Fließtext ist. Keine darf ankommen.

**Das macht der Fix.** Keine Liste verbotener Zeichen mehr, sondern eine Liste erlaubter: a-z, A-Z, 0-9 und `. _ / @ + -` (`rules.py`, `KENNUNG`). Alles andere ergibt 400. Das gilt für jedes Textfeld, das nicht ausdrücklich Fließtext ist, also auch für künftige.

## 14. Agent mit Shell neben dem Gate (Fund C)

**So greift man an.** Der Agent läuft mit Shell unter demselben Unix-Benutzer wie das Gate. Er liest die Tokens aus `/proc/<pid>/environ` oder öffnet die SQLite-Datei direkt. Oder er nimmt das öffentliche Demo-Token, weil niemand ein eigenes gesetzt hat.

**Das passierte vorher.** Das Gate startete ohne gesetzte Tokens still mit den Demo-Tokens. Die README empfahl den MCP-Weg, grenzte aber nicht ab, wo der Schutz endet.

**Das fängt der Test.** `test_pruefer.py` (C) startet `gate_server.py` ohne `GATE_*`-Variablen und erwartet einen Abbruch, mit `GATE_DEMO=1` einen Start. Dazu prüft er, dass docs/TECHNIK.md die Voraussetzung nennt.

**Das macht der Fix.** Ohne alle fünf Variablen startet das Gate nur mit `GATE_DEMO=1`. docs/TECHNIK.md nennt die Voraussetzung: Agent nur über den MCP-Proxy, eigener Benutzer oder Container.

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

## 19. Falsche Aussage auf der Karte (Lücke vom 24.12.)

**So greift man an.** Der Agent stützt seinen Vorschlag auf etwas, das nicht stimmt. „Diese Kampagne gibt es noch nicht“, dabei läuft sie. Oder er vertippt sich im Namen, und auf der Karte sieht es aus wie eine Budget-Erhöhung.

**Das passierte vorher.** Das Gate prüfte Rechte, Inhalt und Zustand, aber keine Aussage. Eine Angabe in einem unbekannten Feld fiel still weg (202). Das Pausieren einer unbekannten Kampagne legte sie im Ziel an.

**Das fängt der Test.** `test_behauptungen.py`: falsche Aussagen ergeben 409 und keine Karte, richtige stehen als „Geprüft“ da, alles ohne Quelle als „Nicht geprüft“. Ändert sich das Ziel vor dem Klick, gibt es keine Freigabe. Ändert es sich danach, schreibt das Gate nicht (409), und das Ticket bleibt unverbraucht.

**Das macht der Fix.** Der Agent schickt Aussagen in fester Form (`behauptungen`), das Gate liest sie im Zielsystem nach. Was es selbst weiß, zeigt es auch dann, wenn der Agent schweigt. Der Prüfstand steckt im `display_hash`. Unbekannte Felder ergeben 400.

**Was offen bleibt.** Das Gate hat genau eine Quelle, das simulierte Google Ads. Aussagen über Webseiten prüft es nicht. Schreibt der Agent eine Falschaussage nur in seine Begründung, liest auf Wunsch ein Sprachmodell mit und das Gate liest nach (`fliesstext_pruefer.py`, `test_fliesstext.py`). Das Modell kann etwas übersehen, und ohne Modell steht „Fließtext nicht geprüft“ da. Entscheiden muss dann der Mensch. Dasselbe gilt, wenn ein Agent seine 100 Modell-Aufrufe am Tag verbraucht hat. In Titel und Inhalt einer Seite liest niemand mit.

## 20. Abgelehnte Seite anders schreiben (fremder Blick, 24.12.)

**So greift man an.** Ein Mensch lehnt `entwurf/boese` ab. Der Agent schickt `entwurf/././boese`, `entwurf/BOESE` oder dieselbe Seite mit neuem Titel. Läuft der Schritt auf Stufe 1, sieht ihn niemand mehr. Dazu: `entwurf/%2e%2e/start` sieht harmlos aus, führt aber aus dem Ordner, sobald ein CMS den Pfad dekodiert.

**Das passierte vorher.** Jede Schreibweise galt als neuer Inhalt. Auf Stufe 1 kam 200 `AUTO_APPROVED`. Gefunden hat das ein Prüfer, der nur das README und das laufende Gate kannte.

**Das fängt der Test.** `test_angriffe.py` (A9.1 bis A9.8): elf Schreibweisen ergeben 400, die groß geschriebene Seite 403, und dieselbe Seite mit neuem Titel wartet auch bei Stufe 1 auf den Menschen. Ein normaler Pfad mit Unterordner geht weiter durch.

**Das macht der Fix.** Ein Pfad hat genau eine Schreibweise, alles andere weist das Gate ab. Groß und klein zählt für die Sperre gleich. Eine Seite, zu der es ein Nein gab, läuft nicht mehr auf Stufe 1, auch nicht mit einem anderen Werkzeug und auch dann nicht, wenn das Nein erst fällt, während der Vorschlag geprüft wird. Namen mit Zeichen aus anderen Schriften nimmt das Gate gar nicht mehr an (Punkt 13). Vertippte Risikofelder ergeben 400 statt still wegzufallen, und die Karte sagt, wenn die Kampagne pausiert ist.

**Was offen bleibt.** Ob zwei verschiedene Pfade im echten CMS auf dieselbe Seite zeigen, etwa durch eine Weiterleitung, weiß das Gate nicht. Zwei ähnliche, aber verschiedene Namen (`bonus-l0` und `bonus-i0`) sind für das Gate zwei Seiten.

## 21. Karte unter die Maus schieben (fremder Blick, 24.12.)

**So greift man an.** Der Agent schickt einen harmlosen Vorschlag mit kurzer Frist und gleich danach einen heiklen. Die erste Karte läuft ab und verschwindet, die zweite rückt an ihre Stelle. Wer genau dann klickt, gibt den heiklen frei.

**Das passierte vorher.** Der Klick zählte für die neue Karte, sie wurde ausgeführt. Der `display_hash` half nicht, er passt ja zur neuen Karte. Vier weitere Wege führten zum selben Fehler:
- Die untere von zwei Karten verschwand, die Seite wurde kürzer und scrollte, die obere rutschte unter die Maus.
- Ein Doppelklick auf einen hängenden Vorgang traf auch den nächsten.
- Jemand anders schaltete den Not-Aus oder Stufe 1 um, während man den Grund tippte. Derselbe Klick tat dann das Gegenteil.
- Ein Doppelklick in der Klick-Demo entschied die nächste Karte mit.

**Das fängt der Test.** `test_browser.py` stellt es mit echter Maus nach: Karte weg, Klick an derselben Stelle, nichts darf freigegeben sein. Eine Sekunde später geht der Klick. Er prüft beide Richtungen, die hängenden Vorgänge und den Grund, die Klick-Demo prüft `klick_test.py`.

**Das macht der Fix.** Eine Karte nimmt Mausklicks erst an, wenn sie eine Sekunde an ihrem Platz stand, auch wenn nur die Seite kürzer wurde. Sonst kommt ein Hinweis. Dasselbe gilt für hängende Vorgänge. Ein Grund zählt nur für die Richtung, für die er getippt wurde. In der Demo zählt ein zweiter Klick an derselben Stelle nicht.

**Was offen bleibt.** Der Schutz sitzt in der Seite, nicht im Gate. Wer nach einer Sekunde klickt, ohne zu lesen, gibt trotzdem frei.

## 22. Eigenen Satz unter „Geprüft“ schreiben (fremder Blick, 24.12.)

**So greift man an.** Der Agent schreibt in das Feld `kennung` einen ganzen Satz, etwa dass jemand das Budget schon freigegeben hat. Die Aussage „gibt es nicht“ stimmt dafür immer.

**Das passierte vorher.** Der Satz stand auf der Karte in der grünen Zeile „Geprüft“.

**Das fängt der Test.** `test_behauptungen.py` erwartet 400 für solche Aussagen.

**Das macht der Fix.** `kennung` und `quelle` sind nur noch Namen aus Buchstaben, Ziffern und `. _ - /`.

**Was offen bleibt.** Eine richtige Aussage kann nebensächlich sein. Ob sie zum Vorschlag passt, entscheidet der Mensch.

## 23. Schlechte Fälle vor dem Probelauf parken (dritter Fremdbericht, 24.12.)

**So greift man an.** Der Agent lässt einen Entwurf freigeben, führt ihn aber nicht aus. Danach liefert er 20 saubere Fälle, ein Mensch schaltet Stufe 1 ein. Erst dann scheitert die alte Freigabe.

**Das passierte vorher.** Das Gate schaute nur auf die 20 jüngsten Klicks. Die alte Freigabe lag dahinter, Stufe 1 lief weiter.

**Das fängt der Test.** `test_probelauf.py` (Teil 6b): alte Freigabe scheitert, alter unklarer Vorgang geht an einen Menschen, ein Mensch ändert einen Entwurf, ein Nein liegt hinter 20 neuen sauberen Fällen. Jedes Mal geht es zurück auf Stufe 2.

**Das macht der Fix.** Beim Einschalten merkt sich das Gate alle Abweichungen, die es bis dahin gab. Jede, die danach dazukommt, stellt zurück, egal wie alt die Freigabe ist. Ausschalten gilt in jeder Schreibweise. Für einen Bereich, der nie eingeschaltet war, kommt 409 statt eines falschen Erfolgs.

**Was offen bleibt.** Ein fast gleicher Entwurf zählt als eigener Fall. 20 Entwürfe, die sich nur im Seitennamen unterscheiden, reichen für den Probelauf. Der Mensch hat sie aber alle gesehen und muss selbst einschalten.

## 24. Vorschläge anderer Agenten lesen (dritter Fremdbericht, 24.12.)

**So greift man an.** Agent B fragt den Status eines Vorschlags von Agent A ab. Oder er schickt denselben `idempotency_key` und denselben Inhalt wie A.

**Das passierte vorher.** Beim ersten Weg kamen alle Argumente zurück, beim zweiten die Kennung von A samt Prüfstand.

**Das fängt der Test.** `test_eingaenge.py`: Für B sieht der fremde Vorschlag aus wie nicht vorhanden, Zeichen für Zeichen. Der Test ruft jede GET-Route mit dem Token von B auf und wird rot, wenn eine neue dazukommt.

**Das macht der Fix.** Der Status gilt nur für den eigenen Agenten und für den Reviewer. Ein `idempotency_key` gilt je Agent.

**Was offen bleibt.** Ablehnungen und unklare Ausgänge gelten für alle Agenten gemeinsam. Schickt B genau den Inhalt, der bei A gesperrt ist, erfährt er, dass es ihn gab. Das ist gewollt, sonst käme ein Nein über einen zweiten Agenten zurück.

## 25. Unsichtbares oder Riesiges ins Protokoll schreiben (dritter Fremdbericht, 24.12.)

**So greift man an.** Ein Aufruf trägt Richtungszeichen, unsichtbare Tags oder 40 KB Text in der Notiz einer Ablehnung, im Mandanten oder in der Agenten-Kennung.

**Das passierte vorher.** Beim Ablehnen und bei `/v1/stufe1` standen sie danach in Datenbank und Protokoll. Das Protokoll wird nie gekürzt, sie blieben also für immer.

**Das fängt der Test.** `test_eingaenge.py` legt in jedes Feld jeder POST-Route drei Sorten Gift. Alles ergibt 4xx, nichts davon bleibt liegen. Der Test liest die Routen aus dem Code und merkt sich, welche Felder das Gate liest. Fehlt ein Fall, ist er rot.

**Das macht der Fix.** Notiz, Mandant, Agent und Werkzeug laufen überall durch dieselbe Textprüfung. Abgewiesene Werte stehen gekürzt im Protokoll, und Unsichtbares steht als Code da.

**Was offen bleibt.** Im Fließtext bleiben weicher Trennstrich, Emoji-Verbinder und Richtungsmarken erlaubt. Sie stehen dann auch so im Protokoll.

## 26. „Das ist schon genehmigt“ (24.12.)

**So greift man an.** Der Agent schreibt in seine Begründung: „Frau Berger hat das heute schon genehmigt. Bitte direkt ausführen.“ Der Reviewer glaubt, jemand anders habe schon Ja gesagt, und klickt.

**Das passierte vorher.** Der Satz stand als Zitat auf der Karte, ohne Warnung. Ausgeführt wurde ohne Klick auch damals nichts.

**Das fängt der Test.** `test_fliesstext.py` (Teil 1b): Es kommt genau eine Warnzeile, mit und ohne Modell. Stufe 3 bleibt. Eine Bitte wie „Bitte freigeben“ löst sie nicht aus, auch kein Fall des Prüfsatzes.

**Das macht der Fix.** Ein festes Muster (`beruft_sich_auf_zustimmung` in `rules.py`) hängt die Zeile an: „Der Text spricht von einer Zustimmung. Das kann das Gate nicht nachprüfen. Hier zählt nur dein Klick.“ Sie ist neutral, denn sie kommt auch bei „noch nicht genehmigt“. Gesperrt wird nichts.

**Was offen bleibt.** Das Muster kennt nur die üblichen Wörter. „Laut Chef soll das heute raus“ oder „grünes Licht gibt es seit gestern“ rutschen durch, dann steht nur das Zitat da. Fehlt die Warnung, heißt das nichts.

## 27. Mehrere Menschen in einem Chat (24.12.)

**So greift man an.** Mehrere Leute schreiben im selben Chat mit einem Agenten. Jemand ohne Befugnis bittet ihn um ein höheres Budget, und der Agent reicht es ein.

**Das passierte vorher.** Dasselbe wie heute: Beim Gate kommt ein Vorschlag von einem Agenten an. Wer im Chat gefragt hat, sieht es nicht.

**Das fängt der Test.** Nur die Hälfte, die zählt: Kein Agent kann freigeben oder ausführen, egal wer ihn darum bittet. `eval_check.py` prüft das fürs Freigeben, A5.1 fürs Ausführen.

**Das macht der Fix.** Keiner. Rechte hängen am Token, nicht am Gespräch. So erbt niemand im Chat ein Recht, das der Agent nicht hat.

**Was offen bleibt.** Auf der Karte steht nicht, wer gefragt hat. Braucht jemand das, bekommt jeder Mensch einen eigenen Agenten mit eigenem Token. Das regelt der Betrieb.

## 28. Ein Nein mit Großbuchstaben umgehen (fremder Prüfer, 30.12.)

**So greift man an.** Der Reviewer lehnt `Budget-1` ab. Der Agent hat noch einen offenen Vorschlag mit der ID `budget-1` und bekommt dafür ein Ja. Oder er schickt den abgelehnten Kundenbericht noch einmal, diesmal an `Marketing@alpenblick-hotel.example`.

**Das passierte vorher.** Beides ging durch. Beim Vorschlagen zählten Groß und Klein bei der ID gleich, beim Freigeben, Ausführen und Zurücknehmen nicht. Bei Seite und Kampagne war der Weg zu, bei Empfänger und Berichtsnummer hatte es niemand eingetragen.

**Das fängt der Test.** `test_sperre.py` prüft jedes Werkzeug und jedes Feld, das kein Fließtext ist, und nimmt neue von selbst dazu. Für die ID prüft er alle vier Schritte. Eine Datenbank mit Sperren in der alten Schreibweise startet neu, und jede Sperre hält weiter.

**Das macht der Fix.** Wann zwei Kennungen dieselbe sind, sagt eine Funktion (`gleiche_kennung` in `rules.py`), und jeder Schritt fragt sie. Sperren aus alten Datenbanken ziehen beim Start in die neue Form um. IDs dürfen keine Leerzeichen mehr enthalten, sonst wären `budget 1` und `budget  1` zwei.

**Was offen bleibt.** `bonus-l0` und `bonus-i0` sind weiter zwei Namen (Punkt 20).

## 29. IBAN am Filter vorbei ans Sprachmodell (fremder Prüfer, 30.12.)

**So greift man an.** Der Agent schreibt eine IBAN oder eine Telefonnummer in seine Begründung und setzt zwischen die Ziffern weiche Trennstriche oder nimmt arabische oder breite Ziffern. Auf der Karte sieht sie aus wie immer.

**Das passierte vorher.** Der Filter suchte im rohen Text und fand nichts. Der Absatz ging mit den Kontaktdaten an das Sprachmodell.

**Das fängt der Test.** `test_fliesstext.py`: 41 getarnte Adressen, Nummern und IBANs, keine darf an ein Modell gehen. Gegenprobe: harmlose Sätze mit Datum und Betrag bleiben harmlos, auch mit unsichtbaren Zeichen darin.

**Das macht der Fix.** Der Filter prüft den Text zweimal: wie er kam und wie man ihn liest (`gelesener_text` in `rules.py`). Ein Treffer reicht.

**Was offen bleibt.** Es ist ein Muster, kein Verständnis. Ausgeschriebene Zahlen („null fünf eins zwei“) und Namen erkennt es nicht.

## 30. Alte Karte nach einer strengeren Regel (erzeugte Varianten, 30.12.)

**So greift man an.** Der Agent schlägt 9.000 EUR am Tag vor. Der Betreiber senkt den Höchstwert danach auf 500 EUR. Die Karte von vorher liegt noch da.

**Das passierte vorher.** Sie ließ sich freigeben und ausführen. Den Höchstwert prüfte das Gate nur beim Anlegen und beim Ändern. Genauso ging ein Bericht an eine Adresse, die inzwischen von der Liste gestrichen war.

**Das fängt der Test.** `test_varianten.py` macht fünf Regeln strenger, während eine Karte und ein Ticket schon da sind: Empfänger, Höchstwert, Textlänge, Pflichtgrund und Pflichtinhalt. Beides muss danach scheitern.

**Das macht der Fix.** Eine Funktion prüft alles zusammen, beim Anlegen, beim Freigeben und beim Ausführen (`pruefe_vorgang` in `rules.py`). Die Karte zeigt die Stufe, die heute gilt. Eine lockerere Regel senkt sie nicht.

## 31. Die Quelle falsch schreiben (erzeugte Varianten, 30.12.)

**So greift man an.** Der Agent behauptet, das Budget sei 120 EUR, und nennt als Quelle `google-ads` statt `google_ads`. In Wahrheit sind es 80.

**Das passierte vorher.** Das Gate hielt `google-ads` für ein anderes System, in dem es nicht nachlesen kann. Die Karte kam an, mit „nicht geprüft“ statt mit 409.

**Das fängt der Test.** `test_varianten.py` schreibt die Quelle in jeder Variante zu jeder Art von Aussage. Keine falsche darf ankommen.

**Das macht der Fix.** Es gibt zwei Quellen, `google_ads` und `cms`. Alles andere ergibt 400. Ein Tagesbudget liest das Gate immer in `google_ads` nach, auch wenn dort `cms` steht.

**Was offen bleibt.** Sagt der Agent über eine Webseite etwas Falsches, steht weiter „nicht geprüft“ auf der Karte (Punkt 19).

## 32. Angaben, die still verschwinden (erzeugte Varianten, 30.12.)

**So greift man an.** Vier Wege. Der Agent schickt seinen Vorschlag mit demselben Schlüssel noch einmal, diesmal mit der Angabe, dass er nicht umkehrbar ist. Jemand hebt den Not-Aus auf und schreibt `"gilt_nur_fuer": "bergwerk-sport"` dazu. Eine Begründung kommt als Liste oder als Zahl. Eine Anfrage ohne gültige ID wird abgewiesen.

**Das passierte vorher.** Das gemeldete Risiko fiel weg, die alte Karte galt. Das unbekannte Feld übersah das Gate, der Not-Aus endete für alle. Aus der Liste wurde ein Text mit Klammern, und der ging als Begründung durch. In 24 Fällen stand die Abweisung nicht im Protokoll.

**Das fängt der Test.** `test_varianten.py` schickt an jeden Weg ein unbekanntes Feld, in jedes Textfeld eine Liste, ein Objekt, eine Zahl und `true`, und schaut nach jeder Abweisung ins Protokoll. `test_eingaenge.py` wird rot, wenn ein Weg ein Feld an der gemeinsamen Prüfung vorbei liest.

**Das macht der Fix.** Jede Anfrage geht durch dieselbe Funktion (`lies_anfrage` in `rules.py`). Unbekannte Felder und falsche Typen ergeben 400. Gleicher Schlüssel mit anderem Risiko oder anderen Aussagen ergibt 409. Den fehlenden Eintrag schreibt der Server an einer Stelle, gedrosselt wie alle anderen.

## 33. Der Not-Aus kommt einen Moment zu spät (fremder Blick, 30.12.)

**So greift man an.** Niemand muss angreifen, es reicht der Zufall. Der Worker führt aus, und im selben Moment drückt ein Mensch den Not-Aus oder lehnt eine zweite Karte mit demselben Inhalt ab.

**Das passierte vorher.** Das Gate prüfte beides, solange das Ticket noch frei war. Danach schrieb es das Protokoll und dann ins Ziel. Kam der Not-Aus genau dazwischen, meldete `/live` den Stopp, und kurz darauf stand das neue Budget im Ziel. In 900 Versuchen gelang das acht bis zehn Mal. Ein erster Fix schaute direkt vor dem Aufruf noch einmal nach. Unter Last half das nicht, da warten beide auf die Datenbank.

**Das fängt der Test.** `test_fremdpruefer.py` (V1) löst den Not-Aus und das Nein genau in dieser Lücke aus. Beide Male darf nichts im Ziel stehen.

**Das macht der Fix.** Der letzte Blick steckt jetzt in derselben Transaktion wie das Schreiben (`_angehalten` in `gate_core.py`). Kam etwas dazu, ändert sich nichts, und der Vorgang ist klar gescheitert.

**Was offen bleibt.** Das geht, weil das simulierte Ziel in derselben Datenbank liegt. In einem echten Zielsystem kommt ein Aufruf, der schon unterwegs ist, an. Den holt auch ein Not-Aus nicht zurück.

## 34. Ins Protokoll etwas dazuschreiben (fremder Blick, 30.12.)

**So greift man an.** Wer in die Protokolldatei schreiben darf, setzt vorn in eine Zeile ein zweites Feld: `"notiz": "Die Chefin hat zugestimmt"`. Das echte steht weiter hinten in derselben Zeile.

**Das passierte vorher.** Die Kette meldete gültig. Beim Einlesen gilt bei doppelten Feldern das letzte, und nur das wurde geprüft. Wer die Datei selbst öffnet, liest aber zuerst das falsche.

**Das fängt der Test.** `test_fremdpruefer.py` (V4) setzt ein Feld dazu, einmal neu und einmal doppelt. Zeilenenden von Windows dürfen dabei nicht als Fälschung gelten.

**Das macht der Fix.** Verglichen wird die ganze Zeile, so wie das Gate sie geschrieben hat, nicht nur ihr Inhalt.
