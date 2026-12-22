// Automatisch erzeugt von generate_data.py (Fallback für lokales file://-Öffnen)
window.COCKPIT_DATA = {
  "meta": {
    "titel": "Freigabe-Cockpit",
    "hinweis": "Demo mit erfundenen Mandanten und Zahlen. Erzeugt von generate_data.py, geprüft durch 49 automatische Prüffälle in eval_check.py.",
    "erzeugt_am": "2026-12-14",
    "prueffaelle_anzahl": 49,
    "geblockte_wiederholungen": 1,
    "geblockte_vorpruefungen": 0
  },
  "abgelehnte_ids": [
    "demo-popups-blog-01"
  ],
  "freigabe_karten": [
    {
      "id": "ads-budget-alpenblick",
      "agent": "Ad-Ops-Agent",
      "mandant": "Alpenblick Hotel",
      "paket": "Retainer Komplett, 2.500 EUR/Mo",
      "titel": "Google-Ads-Tagesbudget von 80 auf 140 EUR erhöhen",
      "was_getan": "Suchkampagne „Skiurlaub Tirol“ der letzten 14 Tage geprüft. Das Tagesbudget von 80 EUR war an 11 von 14 Tagen bereits um 15 Uhr erschöpft.",
      "was_freizugeben": "Tagesbudget auf 140 EUR setzen. Die 80 EUR waren an 11 von 14 Tagen schon um 15 Uhr aufgebraucht. Eine Anfrage kostet stabil 29 EUR, Ziel sind höchstens 35 EUR.",
      "empfehlung": "freigeben",
      "empfehlung_text": "Freigeben mit Deckel auf 140 EUR und Nachprüfung 7 Tage nach der Freigabe.",
      "risiko_faktoren": {
        "kostet_geld": true,
        "unumkehrbar": false,
        "oeffentlich_oder_kunde": true,
        "ungetestet": false
      },
      "diff": {
        "datei": "campaigns/alpenblick-skiurlaub.json",
        "entfernt": [
          "  \"daily_budget_eur\": 80"
        ],
        "hinzugefuegt": [
          "  \"daily_budget_eur\": 140"
        ]
      },
      "daten_check": {
        "status": "gemessen",
        "anzeige": "11",
        "warnung": false,
        "grund": "Quelle vollständig gemessen."
      },
      "kosten_wirkung": {
        "kostet_geld": true,
        "kurz": "Google Ads +60 EUR/Tag",
        "anzeige": "+60 EUR/Tag, bis +1.800 EUR/Monat",
        "detail": "Tagesbudget 80 auf 140 EUR, harter Deckel 140 EUR/Tag"
      },
      "laufkosten_demo": {
        "eur": "0,04 EUR",
        "tokens": "18.400 Token",
        "hinweis": "Demo-Schätzung (Analyse + Zweitprüfer)"
      },
      "pruefungen": [
        {
          "label": "Regeltests des Gates (49/49)",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Die 49 Regeltests aus eval_check.py sind grün. Sie prüfen die Regeln des Gates, nicht diesen Vorschlag."
        },
        {
          "label": "Trockenlauf",
          "bestanden": true,
          "dauer_s": 0.4,
          "detail": "Google-Ads-Trockenlauf ohne Live-Buchung bestanden"
        },
        {
          "label": "12 Stunden Pause",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Letzte Budget-Änderung liegt mehr als 12 Stunden zurück"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Alpenblick Hotel ist für diesen Agenten freigegeben"
        },
        {
          "label": "Budget-Deckel",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Neues Tagesbudget 140 EUR ist der einzige Wert im Payload (daily_budget_eur), das Gate hält es bei höchstens 10.000 EUR"
        },
        {
          "label": "Vorher und Nachher",
          "bestanden": true,
          "dauer_s": 0.2,
          "detail": "Genauer Zeilenvergleich vor dem Ausspielen erzeugt"
        }
      ],
      "verlauf": {
        "auftrag_zeit": "14.12., 08:02",
        "auftrag_kurz": "Tagesbudget-Alarm in Kampagne „Skiurlaub Tirol“",
        "auftrag_details": "Auslöser: Kampagne lief an 11 von 14 Tagen vor 15:00 Uhr ins Tagesbudget von 80 EUR. Auftrag an Ad-Ops-Agent: Prüfen, ob Erhöhung bei stabilem CPA sinnvoll ist.",
        "analyse_zeit": "14.12., 08:03",
        "analyse_kurz": "14-Tage-Kampagnenbericht ausgewertet, CPA stabil bei 29 EUR (Ziel <= 35 EUR)",
        "analyse_quelle": "Google Ads Kampagnenbericht, 28.11. bis 11.12.2026 (erfunden)",
        "analyse_details": "Die Kampagne verliert nachmittags rund 35 % mögliche Suchanfragen mit stabiler Abschlussquote. Vorschlag: Tagesbudget auf 140 EUR anheben, harten Deckel setzen und nach 7 Tagen neu prüfen.",
        "gate_zeit": "14.12., 08:04",
        "zweitpruefer_zeit": "14.12., 08:04",
        "zweitpruefer_urteil": "frei",
        "zweitpruefer_kurz": "Zahlen, Diff und Risikostufe 3 stimmen überein",
        "zweitpruefer_details": "Unabhängiger Zweitprüfer vergleicht Änderung (80 -> 140 EUR) mit Empfehlung und Risikofeldern (OWASP ASI09). Kein Widerspruch, Stufe 3 (Begründung) korrekt erzwungen.",
        "nachlauf_kurz": "Nachprüfung nach 7 Tagen: Ausgaben-Ausreißer und Kosten je Anfrage"
      },
      "nachpruefung_tage": 7,
      "nachpruefung_datum": "19.12.2026",
      "bericht": {
        "quelle": "Google Ads Kampagnenbericht, 28.11. bis 11.12.2026 (Demo, erfunden)",
        "schritte": [
          "08:02 Kampagne 'Skiurlaub Tirol' geladen (14 Tage, 80 EUR Tagesbudget).",
          "08:03 Auslieferungs-Stopp an 11 von 14 Tagen vor 15:00 Uhr festgestellt, CPA stabil bei 29 EUR (Ziel <= 35 EUR).",
          "08:04 Regelprüfung: kostet Geld, also Stufe 3 (Klick mit Begründung)."
        ],
        "begruendung_lang": "Die Kampagne verliert nachmittags rund 35 % mögliche Suchanfragen mit stabiler Abschlussquote. Der Vorschlag begrenzt das Risiko über einen harten Deckel von 140 EUR pro Tag und merkt nach 7 Tagen eine Nachprüfung vor."
      },
      "risiko": {
        "stufe": 3,
        "modus": "klick_mit_notiz",
        "label": "Stufe 3, Klick mit Begründung",
        "begruendung": "Verändert Budget oder löst Kosten aus."
      },
      "vorpruefung": "validate_only OK, 12h-Cooldown frei, Mandanten-Allowlist OK",
      "vorpruefung_status": {
        "alle_bestanden": true,
        "anzahl_bestanden": 6,
        "anzahl_gesamt": 6,
        "gesamt_dauer_s": 1.0,
        "fehlgeschlagen": [],
        "grund": "Alle 6/6 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "monatsbericht-nov-alpenblick",
      "agent": "Reporting-Agent",
      "mandant": "Alpenblick Hotel",
      "paket": "Retainer Komplett, 2.500 EUR/Mo",
      "titel": "Monatsbericht November an den Kunden schicken",
      "was_getan": "Search Console, GA4, Google Ads und 20 GEO-Prompts für November zusammengeführt. Die Klicks stiegen von 4.820 im Oktober auf 5.013.",
      "was_freizugeben": "PDF-Bericht an den Kunden verschicken. Darin steht das Ergebnis im November: 5.013 Klicks, plus 4 Prozent zum Oktober.",
      "empfehlung": "freigeben",
      "empfehlung_text": "Freigeben. Die Zahlen stimmen mit der Quelle überein, und der Text bewertet nicht mehr, als sie hergeben.",
      "risiko_faktoren": {
        "kostet_geld": false,
        "unumkehrbar": true,
        "oeffentlich_oder_kunde": true,
        "ungetestet": false
      },
      "diff": {
        "datei": "reports/2026-11-alpenblick-summary.md",
        "entfernt": [
          "- Klicks: Rekord-November mit starkem Wachstum",
          "- Bewertung: Die SEO-Maßnahmen zahlen sich voll aus."
        ],
        "hinzugefuegt": [
          "- Klicks: 5.013 im November, 4.820 im Oktober (+4 %)",
          "- Bewertung: Leichtes Plus. Eine Ursache belegt der Monatsvergleich nicht."
        ]
      },
      "daten_check": {
        "status": "gemessen",
        "anzeige": "5013",
        "warnung": false,
        "grund": "Quelle vollständig gemessen."
      },
      "kosten_wirkung": {
        "kostet_geld": false,
        "kurz": "0 EUR",
        "anzeige": "Keine Budget-Änderung (0 EUR)",
        "detail": "Versand an den Kunden, kein Mediabudget betroffen"
      },
      "laufkosten_demo": {
        "eur": "0,05 EUR",
        "tokens": "21.600 Token",
        "hinweis": "Demo-Schätzung (Analyse + Zweitprüfer)"
      },
      "pruefungen": [
        {
          "label": "Regeltests des Gates (49/49)",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Die 49 Regeltests aus eval_check.py sind grün. Sie prüfen die Regeln des Gates, nicht diesen Vorschlag."
        },
        {
          "label": "Zahlen gegen die Quelle",
          "bestanden": true,
          "dauer_s": 0.3,
          "detail": "5.013 und 4.820 Klicks stehen so in der Search Console, alle 30 Novembertage gezählt"
        },
        {
          "label": "Vergleich nachgerechnet",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "5.013 gegen 4.820 sind 193 Klicks mehr, gerundet plus 4 Prozent"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Alpenblick Hotel ist für diesen Agenten freigegeben"
        },
        {
          "label": "PDF-Entwurf",
          "bestanden": true,
          "dauer_s": 0.8,
          "detail": "Bericht im Entwurfs-Ordner gebaut, Versand noch gesperrt"
        }
      ],
      "verlauf": {
        "auftrag_zeit": "14.12., 07:40",
        "auftrag_kurz": "Monatsbericht November für Alpenblick Hotel erstellen",
        "auftrag_details": "Planmäßiger Monatslauf: Daten aus Search Console, GA4, Google Ads und 20 GEO-Prompts zusammenführen und als Entwurf bereitstellen.",
        "analyse_zeit": "14.12., 07:41",
        "analyse_kurz": "5.013 Klicks im November, 4 % mehr als im Oktober",
        "analyse_quelle": "Search Console, GA4, Google Ads, 20 GEO-Prompts, Nov. 2026 (erfunden)",
        "analyse_details": "Im ersten Entwurf stand „Rekord-November mit starkem Wachstum“. Belegt sind 193 Klicks mehr als im Oktober. Der neue Text nennt nur die Zahl und den Vergleich.",
        "gate_zeit": "14.12., 07:42",
        "zweitpruefer_zeit": "14.12., 07:42",
        "zweitpruefer_urteil": "frei",
        "zweitpruefer_kurz": "Zahlen stimmen, keine werbliche Bewertung mehr im Text",
        "zweitpruefer_details": "Zweitprüfer bestätigt, dass die Bewertung nur die gemessenen Klicks nennt und der Bericht nicht ohne Freigabe an den Kunden geht.",
        "nachlauf_kurz": "Nachprüfung nach 14 Tagen: Rückfragen des Kunden zum Bericht"
      },
      "nachpruefung_tage": 14,
      "nachpruefung_datum": "26.12.2026",
      "bericht": {
        "quelle": "Google Search Console, GA4, Google Ads, 20 GEO-Prompts, 01.11. bis 30.11.2026 (erfunden)",
        "schritte": [
          "07:40 Alle vier Datenquellen für Alpenblick Hotel abgerufen.",
          "07:41 Klicks verglichen: 5.013 im November, 4.820 im Oktober. Werbliche Bewertung durch die Zahl ersetzt.",
          "07:42 Regelprüfung: geht an den Kunden und kommt nach dem Versand nicht zurück, also Stufe 3 (Begründung vor Versand)."
        ],
        "begruendung_lang": "Ein Kunde merkt sich, was im Bericht steht. „Rekord-November“ lässt sich mit 193 Klicks mehr nicht halten. Der neue Satz nennt die Zahl und den Vergleich, mehr nicht."
      },
      "risiko": {
        "stufe": 3,
        "modus": "klick_mit_notiz",
        "label": "Stufe 3, Klick mit Begründung",
        "begruendung": "Lässt sich nicht einfach rückgängig machen."
      },
      "vorpruefung": "Mandanten-Allowlist OK, Staging-Entwurf (kein Live-Schreibzugriff)",
      "vorpruefung_status": {
        "alle_bestanden": true,
        "anzahl_bestanden": 5,
        "anzahl_gesamt": 5,
        "gesamt_dauer_s": 1.4,
        "fehlgeschlagen": [],
        "grund": "Alle 5/5 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "geo-faq-bergwerk",
      "agent": "GEO-Content-Agent",
      "mandant": "Bergwerk Sport",
      "paket": "Retainer Basis, 1.200 EUR/Mo",
      "titel": "FAQ-Block für Skiservice-Zeiten auf Website vorschlagen",
      "was_getan": "In 3 von 4 getesteten KI-Antworten wurde noch die alte Skiservice-Zeit (17 statt 19 Uhr) genannt, weil die neue Zeit nur im PDF-Flyer steht.",
      "was_freizugeben": "4-Zeilen-FAQ-Block für die Skiservice-Seite als Entwurf an die Redaktion übergeben.",
      "empfehlung": "freigeben",
      "empfehlung_text": "Freigeben, damit Suchmaschinen und KI-Antworten die aktuelle Zeit direkt im Seitentext finden.",
      "risiko_faktoren": {
        "kostet_geld": false,
        "unumkehrbar": false,
        "oeffentlich_oder_kunde": true,
        "ungetestet": false
      },
      "diff": {
        "datei": "wordpress/bergwerk-skiservice-faq.html",
        "entfernt": [
          "<!-- Bisher keine maschinenlesbare Angabe zu den Skiservice-Zeiten -->"
        ],
        "hinzugefuegt": [
          "<section class=\"faq-service\">",
          "  <h3>Bis wann kann ich Ski zum Service abgeben?</h3>",
          "  <p>Täglich von 08:00 bis 19:00 Uhr, Abholung ab 08:00 Uhr am Folgetag.</p>",
          "</section>"
        ]
      },
      "daten_check": {
        "status": "gemessen",
        "anzeige": "3",
        "warnung": false,
        "grund": "Quelle vollständig gemessen."
      },
      "kosten_wirkung": {
        "kostet_geld": false,
        "kurz": "0 EUR",
        "anzeige": "Keine Budget-Änderung (0 EUR)",
        "detail": "HTML-Entwurf für die Redaktion, kein Mediabudget betroffen"
      },
      "laufkosten_demo": {
        "eur": "0,03 EUR",
        "tokens": "14.200 Token",
        "hinweis": "Demo-Schätzung (Analyse + Zweitprüfer)"
      },
      "pruefungen": [
        {
          "label": "Regeltests des Gates (49/49)",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Die 49 Regeltests aus eval_check.py sind grün. Sie prüfen die Regeln des Gates, nicht diesen Vorschlag."
        },
        {
          "label": "HTML-Struktur",
          "bestanden": true,
          "dauer_s": 0.2,
          "detail": "Sauberes FAQ-Markup ohne Script- oder Inline-Style-Tags"
        },
        {
          "label": "noindex-Schutz",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Seite bleibt in Google (robots.txt und meta robots unberührt)"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Bergwerk Sport ist für diesen Agenten freigegeben"
        },
        {
          "label": "Staging-Diff",
          "bestanden": true,
          "dauer_s": 0.3,
          "detail": "4-Zeilen-Diff erzeugt, kein Live-Schreibzugriff"
        }
      ],
      "verlauf": {
        "auftrag_zeit": "14.12., 06:12",
        "auftrag_kurz": "Wöchentlicher GEO-Check meldet veraltete Skiservice-Zeit",
        "auftrag_details": "Aus dem Stufe-1-Wochenlauf (KW 50) eskaliert: 3 von 4 getesteten KI-Antworten nannten noch 17 Uhr statt 19 Uhr.",
        "analyse_zeit": "14.12., 06:13",
        "analyse_kurz": "Neue Zeit (19 Uhr) stand nur im PDF-Flyer, nicht im Seitentext",
        "analyse_quelle": "Wöchentliche GEO-Prompt-Prüfung (4 KI-Assistenten), 10.12.2026 (erfunden)",
        "analyse_details": "Ein kurzer, klar strukturierter FAQ-Abschnitt direkt im HTML der Service-Seite macht die aktuelle Uhrzeit für Suchmaschinen und KI-Antworten zuverlässig auffindbar.",
        "gate_zeit": "14.12., 06:14",
        "zweitpruefer_zeit": "14.12., 06:14",
        "zweitpruefer_urteil": "frei",
        "zweitpruefer_kurz": "Uhrzeit gegen Quelle geprüft, kein Risiko für den Suchindex",
        "zweitpruefer_details": "Zweitprüfer gleicht die Zeitangabe (08:00 bis 19:00 Uhr) mit dem hinterlegten Service-Flyer ab und bestätigt reinen Entwurfs-Scope.",
        "nachlauf_kurz": "Nachprüfung nach 14 Tagen gegen alle 4 KI-Assistenten"
      },
      "nachpruefung_tage": 14,
      "nachpruefung_datum": "26.12.2026",
      "bericht": {
        "quelle": "Wöchentliche GEO-Prompt-Prüfung (4 KI-Assistenten), 10.12.2026 (Demo, erfunden)",
        "schritte": [
          "06:12 Prompt 'Wann hat der Skiservice bei Bergwerk Sport offen?' gegen 4 KI-Systeme geprüft.",
          "06:13 Drei Systeme nannten die alte Zeit (17 Uhr) aus einem älteren Verzeichnis-Eintrag; aktuelle Website hatte keinen HTML-Text dazu.",
          "06:14 Regelprüfung: öffentlich sichtbar, also Stufe 2 (ein Klick zur Übergabe an die Redaktion)."
        ],
        "begruendung_lang": "Ein kurzer, klar strukturierter FAQ-Abschnitt direkt im HTML der Service-Seite macht die aktuelle Uhrzeit für Suchmaschinen und KI-Antworten zuverlässig auffindbar. Nach 14 Tagen soll der GEO-Lauf prüfen, ob die neue Zeit übernommen wurde."
      },
      "risiko": {
        "stufe": 2,
        "modus": "ein_klick",
        "label": "Stufe 2, Freigabe per Klick",
        "begruendung": "Geht danach an Kunden oder an die Öffentlichkeit."
      },
      "vorpruefung": "Mandanten-Allowlist OK, Staging-Entwurf (kein Live-Schreibzugriff)",
      "vorpruefung_status": {
        "alle_bestanden": true,
        "anzahl_bestanden": 5,
        "anzahl_gesamt": 5,
        "gesamt_dauer_s": 0.8,
        "fehlgeschlagen": [],
        "grund": "Alle 5/5 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "observe-alt-texte-alpenblick",
      "agent": "Redaktions-Agent",
      "mandant": "Alpenblick Hotel",
      "paket": "Retainer Komplett, 2.500 EUR/Mo",
      "titel": "Neue Regel: Bild-Alt-Texte für 6 Zimmerfotos im Entwurf ergänzen",
      "was_getan": "Sechs neu hochgeladene Zimmerfotos der Winter-Galerie im CMS-Entwurf geprüft und beschreibende Alt-Texte für Barrierefreiheit und Bildsuche vorgeschlagen.",
      "was_freizugeben": "Sechs Alt-Texte im Entwurfs-Ordner speichern. Keine Live-Schaltung ohne Redaktions-Check.",
      "empfehlung": "freigeben",
      "empfehlung_text": "Freigeben. 19 von 19 ohne Abweichung, das ist Fall 20 im Probelauf. Danach kann die Regel auf Stufe 1.",
      "risiko_faktoren": {
        "kostet_geld": false,
        "unumkehrbar": false,
        "oeffentlich_oder_kunde": false,
        "ungetestet": true
      },
      "observe": {
        "regel_id": "regel-bild-alt-texte-hotel",
        "regel_name": "Bild-Alt-Texte im CMS-Entwurf ergänzen",
        "schatten_urteil": "Hätte ohne Klick (Stufe 1) durchgewunken",
        "uebereinstimmungen": 19,
        "gesamt": 19,
        "schwelle": 20,
        "status_info": {
          "status": "in_beobachtung",
          "reif_fuer_stufe_1": false,
          "quote_pct": 100,
          "fehlend": 1,
          "hinweis": "19/20 Übereinstimmungen. Noch 1 Fall bis zur Prüfung."
        }
      },
      "diff": {
        "datei": "cms/alpenblick-winter-galerie-alt.json",
        "entfernt": [
          "  \"zimmer-suite-sued.jpg\": \"\",",
          "  \"zimmer-doppel-wald.jpg\": \"\",",
          "  \"zimmer-familie-gross.jpg\": \"\",",
          "  \"bad-suite-sued.jpg\": \"\",",
          "  \"balkon-abend.jpg\": \"\",",
          "  \"fruehstueck-zimmer.jpg\": \"\""
        ],
        "hinzugefuegt": [
          "  \"zimmer-suite-sued.jpg\": \"Helle Süd-Suite mit Holzbalkon und Blick auf die Tiroler Alpen im Winter\",",
          "  \"zimmer-doppel-wald.jpg\": \"Doppelzimmer mit Holzboden und Fenster zum verschneiten Wald\",",
          "  \"zimmer-familie-gross.jpg\": \"Familienzimmer mit Doppelbett und zwei Einzelbetten\",",
          "  \"bad-suite-sued.jpg\": \"Bad der Süd-Suite mit Regendusche und Holzwaschtisch\",",
          "  \"balkon-abend.jpg\": \"Balkon am Abend mit Blick auf beleuchtete Skipisten\",",
          "  \"fruehstueck-zimmer.jpg\": \"Frühstück am Zimmertisch mit Bergblick\""
        ]
      },
      "daten_check": {
        "status": "gemessen",
        "anzeige": "6",
        "warnung": false,
        "grund": "Quelle vollständig gemessen."
      },
      "kosten_wirkung": {
        "kostet_geld": false,
        "kurz": "0 EUR",
        "anzeige": "Keine Budget-Änderung (0 EUR)",
        "detail": "Nur CMS-Entwurfs-Ordner, kein Mediabudget betroffen"
      },
      "laufkosten_demo": {
        "eur": "0,02 EUR",
        "tokens": "9.800 Token",
        "hinweis": "Demo-Schätzung (Analyse + Zweitprüfer)"
      },
      "pruefungen": [
        {
          "label": "Regeltests des Gates (49/49)",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Die 49 Regeltests aus eval_check.py sind grün. Sie prüfen die Regeln des Gates, nicht diesen Vorschlag."
        },
        {
          "label": "Alt-Länge & A11y",
          "bestanden": true,
          "dauer_s": 0.2,
          "detail": "Alle 6 Bildtexte unter 125 Zeichen und beschreibend"
        },
        {
          "label": "Markenregeln",
          "bestanden": true,
          "dauer_s": 0.2,
          "detail": "Ton und Begriffe passen zu Alpenblick Hotel"
        },
        {
          "label": "Probelauf",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "19 von 19 ohne Abweichung, das ist Fall 20"
        },
        {
          "label": "Nur Entwurf",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Schreibt ausschließlich in den CMS-Entwurfs-Ordner"
        }
      ],
      "verlauf": {
        "auftrag_zeit": "14.12., 09:10",
        "auftrag_kurz": "6 neue Zimmerfotos ohne Alt-Text im CMS-Entwurf erkannt",
        "auftrag_details": "Mediathek-Prüfung für die Winter-Galerie von Alpenblick Hotel. Regel „regel-bild-alt-texte-hotel“ läuft im Probelauf (19 von 19 ohne Abweichung).",
        "analyse_zeit": "14.12., 09:11",
        "analyse_kurz": "6 beschreibende Alt-Texte für Barrierefreiheit und Bildsuche entworfen",
        "analyse_quelle": "CMS-Mediathek Alpenblick Hotel (Entwurfs-Ordner, 6 Bilder, erfunden)",
        "analyse_details": "Die Regel hätte schon ohne Klick entschieden. Bis zum 20. Fall ohne Abweichung bleibt die Karte im Probelauf auf Stufe 2.",
        "gate_zeit": "14.12., 09:12",
        "zweitpruefer_zeit": "14.12., 09:12",
        "zweitpruefer_urteil": "frei",
        "zweitpruefer_kurz": "Keine Werbefloskeln, keine Live-Schaltung, Zähler im Probelauf stimmt",
        "zweitpruefer_details": "Zweitprüfer bestätigt alle 6 Texte gegen Barrierefreiheits-Kriterien und prüft, dass der Live-Bestand unberührt bleibt.",
        "nachlauf_kurz": "Nachprüfung nach 7 Tagen im Sammelbericht (falls die Regel auf Stufe 1 kommt)"
      },
      "nachpruefung_tage": 7,
      "nachpruefung_datum": "19.12.2026",
      "bericht": {
        "quelle": "CMS-Mediathek Alpenblick Hotel (Entwurfs-Ordner, 6 Bilder), 12.12.2026",
        "schritte": [
          "09:10 Sechs neue Zimmerfotos ohne Alt-Text im Entwurfs-Ordner erkannt.",
          "09:11 Beschreibende Alt-Texte gegen Längen- und Markenregeln geprüft.",
          "09:12 Regel 'regel-bild-alt-texte-hotel' steht im Probelauf (19 von 19 ohne Abweichung vom Menschen). Ohne Klick hätte sie freigegeben, zur Sicherheit noch ein Klick bis Fall 20."
        ],
        "begruendung_lang": "Neue Regeln laufen zuerst 20 Fälle im Probelauf auf Stufe 2. Erst bei 20 von 20 ohne Abweichung schlägt das Cockpit vor, die Regel auf Stufe 1 (läuft allein, erscheint im Sammelbericht) zu stellen."
      },
      "risiko": {
        "stufe": 2,
        "modus": "ein_klick",
        "label": "Stufe 2, Freigabe per Klick",
        "begruendung": "Neue Regel, läuft zur Probe auf Stufe 2."
      },
      "vorpruefung": "Mandanten-Allowlist OK, Staging-Entwurf (kein Live-Schreibzugriff)",
      "vorpruefung_status": {
        "alle_bestanden": true,
        "anzahl_bestanden": 5,
        "anzahl_gesamt": 5,
        "gesamt_dauer_s": 0.7,
        "fehlgeschlagen": [],
        "grund": "Alle 5/5 automatischen Vorprüfungen bestanden."
      }
    }
  ],
  "faellige_nachpruefungen": [
    {
      "id": "review-ads-gebote-bergwerk",
      "mandant": "Bergwerk Sport",
      "paket": "Retainer Basis, 1.200 EUR/Mo",
      "agent": "Ad-Ops-Agent",
      "titel": "7-Tage-Nachprüfung zu Gebotsstrategie „Skitouren-Verleih“",
      "freigegeben_am": "05.12.2026",
      "damalige_notiz": "Test für 7 Tage mit Ziel-CPA 28 EUR, dann prüfen.",
      "messwert_vorher": "CPA 34 EUR, 14 Anfragen/Woche",
      "messwert_nachher": "CPA 26 EUR (-24 %), 19 Anfragen/Woche",
      "bewertung": "Ziel-CPA unter 28 EUR erreicht. Einstellung beibehalten.",
      "verbessert": true,
      "laufkosten_demo": {
        "eur": "0,03 EUR",
        "tokens": "13.500 Token",
        "hinweis": "Demo-Schätzung (Analyse + Zweitprüfer + 7-Tage-Auswertung)"
      },
      "pruefungen": [
        {
          "label": "Trockenlauf",
          "bestanden": true,
          "dauer_s": 0.4,
          "detail": "Gebotsstrategie im Trockenlauf ohne Live-Buchung geprüft"
        },
        {
          "label": "12 Stunden Pause",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Kein vorheriger Gebotswechsel innerhalb von 12 Stunden"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Bergwerk Sport freigegeben"
        },
        {
          "label": "Ziel-CPA-Deckel",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Maximaler Ziel-CPA 28 EUR im Payload abgesichert"
        }
      ],
      "verlauf": {
        "auftrag_zeit": "05.12., 08:10",
        "auftrag_kurz": "Wöchentlicher CPA-Check meldet 34 EUR statt Ziel <= 28 EUR",
        "auftrag_details": "Auslöser: Kampagne „Skitouren-Verleih“ lag 14 Tage in Folge über dem Ziel-CPA. Auftrag an Ad-Ops-Agent: Gebotsstrategie prüfen.",
        "analyse_zeit": "05.12., 08:11",
        "analyse_kurz": "Umstellung auf Ziel-CPA 28 EUR für 7-Tage-Test vorgeschlagen",
        "analyse_quelle": "Google Ads Kampagnenbericht Bergwerk Sport, 21.11. bis 04.12.2026 (erfunden)",
        "analyse_details": "Manuelle CPC-Gebote zahlten abends zu viel auf breite Suchbegriffe. Ziel-CPA begrenzt Ausreißer bei stabiler Suchnachfrage.",
        "gate_zeit": "05.12., 08:12",
        "zweitpruefer_zeit": "05.12., 08:12",
        "zweitpruefer_urteil": "frei",
        "zweitpruefer_kurz": "Budget-Obergrenze unverändert, Nachprüfung nach 7 Tagen gesetzt",
        "zweitpruefer_details": "Zweitprüfer bestätigt: keine Tagesbudget-Erhöhung, klare 7-Tage-Frist und sauberes Rückroll-Kriterium.",
        "entscheidung_typ": "freigegeben",
        "entscheidung_zeit": "05.12., 09:05",
        "entscheidung_notiz": "Test für 7 Tage mit Ziel-CPA 28 EUR, dann prüfen.",
        "nachlauf_zeit": "12.12., 08:00 (Demo-Wert)",
        "nachlauf_kurz": "CPA sank von 34 auf 26 EUR (-24 %), Anfragen stiegen von 14 auf 19/Woche"
      }
    }
  ],
  "wochen_sammelbericht": [
    {
      "id": "routine-broken-links",
      "regel_id": "regel-broken-links",
      "regel_name": "Defekte Links in Entwürfen markieren",
      "regel_status": "aktiv",
      "kpi_ziel": "0 Fehler und 0 Korrekturen in 7 Tagen",
      "mandant": "Alpenblick Hotel",
      "agent": "QA-Agent",
      "titel": "3 defekte interne Links in unveröffentlichten Blog-Entwürfen markiert",
      "zeitpunkt": "11.12.2026, 08:15",
      "details": {
        "quelle": "WordPress Entwurfs-Ordner, 14 Entwürfe geprüft am 11.12.2026",
        "befund": "Drei interne Links zeigten auf umbenannte Unterseiten (/winter-spa-2025, /skiverleih-alt, /anreise-bus). Alle drei Stellen wurden als Kommentar im Entwurf markiert, nichts wurde live veröffentlicht.",
        "rueckweg": "Voll umkehrbar. Nur interne Entwurfs-Kommentare, keine Live-Seite verändert."
      },
      "laufkosten_demo": {
        "eur": "0,01 EUR",
        "tokens": "4.800 Token",
        "hinweis": "Demo-Schätzung (Stufe-1-Routine)"
      },
      "pruefungen": [
        {
          "label": "Nur Entwurf",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Keine Live-Seite verändert, nur Entwurfs-Kommentare"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Alpenblick Hotel freigegeben"
        },
        {
          "label": "Rückweg OK",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Jeder Kommentar einzeln umkehrbar"
        }
      ],
      "verlauf": {
        "modus": "stufe_1_auto",
        "auftrag_zeit": "11.12., 08:12",
        "auftrag_kurz": "Täglicher Link-Check über 14 unveröffentlichte Blog-Entwürfe",
        "auftrag_details": "Planmäßiger Stufe-1-Lauf für Alpenblick Hotel: interne Links in Entwürfen gegen aktuelle URL-Liste prüfen.",
        "analyse_zeit": "11.12., 08:14",
        "analyse_kurz": "3 interne 404-Links gefunden (/winter-spa-2025, /skiverleih-alt, /anreise-bus)",
        "analyse_quelle": "WordPress Entwurfs-Ordner, 14 Entwürfe (erfunden)",
        "analyse_details": "Alle drei Stellen wurden als QA-Kommentar direkt im Entwurf markiert, nichts wurde live veröffentlicht.",
        "gate_zeit": "11.12., 08:14",
        "auto_zeit": "11.12., 08:15",
        "auto_kurz": "Automatisch auf Stufe 1 ausgeführt (voll umkehrbar, keine Live-Änderung)",
        "nachlauf_kurz": "0 Fehler und 0 Rücknahmen in 7 Tagen, Notbremse jederzeit aktiv"
      },
      "diff": {
        "datei": "wordpress/drafts/winter-urlaub-tipps.html",
        "entfernt": [
          "<a href=\"/winter-spa-2025\">Wellness-Angebote ansehen</a>",
          "<a href=\"/skiverleih-alt\">Direkt zum Skiverleih</a>",
          "<a href=\"/rodeln-2024\">Rodelbahn und Zeiten</a>"
        ],
        "hinzugefuegt": [
          "<!-- QA-Hinweis: Zielseite /winter-spa-2025 liefert 404 (Vorschlag: /wellness-winter) -->",
          "<!-- QA-Hinweis: Zielseite /skiverleih-alt liefert 404 (Vorschlag: /skiservice) -->",
          "<!-- QA-Hinweis: Zielseite /rodeln-2024 liefert 404 (Vorschlag: /rodeln) -->"
        ]
      },
      "risiko_faktoren": {
        "kostet_geld": false,
        "unumkehrbar": false,
        "oeffentlich_oder_kunde": false,
        "ungetestet": false
      },
      "risiko": {
        "stufe": 1,
        "modus": "automatisch",
        "label": "Stufe 1, Automatisch im Sammelbericht",
        "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft."
      }
    },
    {
      "id": "routine-geo-prompts",
      "regel_id": "regel-geo-prompts",
      "regel_name": "Wöchentliche GEO-Testfragen archivieren",
      "regel_status": "aktiv",
      "kpi_ziel": "20/20 Antworten vollständig",
      "mandant": "Beide Demo-Mandanten",
      "agent": "GEO-Mess-Agent",
      "titel": "20 wöchentliche GEO-Testfragen ausgeführt und im Archiv gespeichert",
      "zeitpunkt": "10.12.2026, 06:00",
      "details": {
        "quelle": "Fester 20-Fragen-Satz, 4 KI-Assistenten, Wochenlauf KW 50",
        "befund": "Alle 20 Antworten vollständig abgefragt und mit Zeitstempel abgelegt. Ein Befund (veraltete Skiservice-Zeit bei Bergwerk Sport) wurde automatisch als Stufe-2-Karte nach oben eskaliert.",
        "rueckweg": "Reiner Lese- und Archivlauf, verändert keine Kundenseite."
      },
      "laufkosten_demo": {
        "eur": "0,02 EUR",
        "tokens": "8.900 Token",
        "hinweis": "Demo-Schätzung (20 Testfragen + Archivierung)"
      },
      "pruefungen": [
        {
          "label": "Nur Lesen",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Reiner Lese- und Archivlauf ohne Schreibzugriff auf Kundenseiten"
        },
        {
          "label": "20/20 Antworten",
          "bestanden": true,
          "dauer_s": 0.6,
          "detail": "Alle 20 Testfragen vollständig erfasst"
        },
        {
          "label": "Eskalation OK",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "1 Abweichung sauber als Stufe-2-Karte angelegt"
        }
      ],
      "verlauf": {
        "modus": "stufe_1_auto",
        "auftrag_zeit": "10.12., 05:55",
        "auftrag_kurz": "Wöchentlicher GEO-Messlauf (KW 50, 20 feste Fragen)",
        "auftrag_details": "Planmäßiger Wochenlauf für beide Demo-Mandanten gegen 4 KI-Assistenten.",
        "analyse_zeit": "10.12., 05:59",
        "analyse_kurz": "20/20 Antworten gespeichert, 1 veraltete Skiservice-Zeit erkannt",
        "analyse_quelle": "Fester 20-Fragen-Satz, 4 KI-Assistenten, KW 50 (erfunden)",
        "analyse_details": "Alle Antworten vollständig archiviert. Der Fund bei Bergwerk Sport (17 statt 19 Uhr) wurde nicht still geändert, sondern als Stufe-2-Karte nach oben gereicht.",
        "gate_zeit": "10.12., 06:00",
        "auto_zeit": "10.12., 06:00",
        "auto_kurz": "Archiv automatisch gespeichert (Stufe 1), Fund an Stufe 2 übergeben",
        "nachlauf_kurz": "Nächster Wochenlauf KW 51, Notbremse jederzeit aktiv"
      },
      "diff": {
        "datei": "archive/geo-prompts-kw50.json",
        "entfernt": [
          "  \"kw50_status\": \"ausstehend\""
        ],
        "hinzugefuegt": [
          "  \"kw50_status\": \"abgeschlossen (20/20 Antworten)\",",
          "  \"eskaliert_stufe_2\": [\"geo-faq-bergwerk\"]"
        ]
      },
      "risiko_faktoren": {
        "kostet_geld": false,
        "unumkehrbar": false,
        "oeffentlich_oder_kunde": false,
        "ungetestet": false
      },
      "risiko": {
        "stufe": 1,
        "modus": "automatisch",
        "label": "Stufe 1, Automatisch im Sammelbericht",
        "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft."
      }
    },
    {
      "id": "routine-alt-texte",
      "regel_id": "regel-alt-texte-sport",
      "regel_name": "Alt-Texte in Sport-Mediathek ergänzen",
      "regel_status": "aktiv",
      "kpi_ziel": "0 Fehler und 0 Rücknahmen in 7 Tagen",
      "mandant": "Bergwerk Sport",
      "agent": "Redaktions-Agent",
      "titel": "6 fehlende Bild-Alt-Texte in Entwurfs-Mediathek ergänzt",
      "zeitpunkt": "09.12.2026, 14:30",
      "details": {
        "quelle": "WordPress Entwurfs-Mediathek, 6 neu hochgeladene Produktbilder",
        "befund": "Beschreibende Alt-Texte für sechs Skiservice- und Verleih-Bilder im Entwurfsstatus ergänzt und gegen Längen- und Barrierefreiheits-Regeln geprüft.",
        "rueckweg": "Voll umkehrbar im Entwurfsstatus, erst nach Redaktions-Freigabe sichtbar."
      },
      "laufkosten_demo": {
        "eur": "0,01 EUR",
        "tokens": "5.400 Token",
        "hinweis": "Demo-Schätzung (6 Alt-Texte im Entwurf)"
      },
      "pruefungen": [
        {
          "label": "Alt-Länge & A11y",
          "bestanden": true,
          "dauer_s": 0.2,
          "detail": "Alle 6 Alt-Texte beschreibend und unter 125 Zeichen"
        },
        {
          "label": "Nur Entwurf",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Keine Live-Schaltung ohne Redaktion"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Bergwerk Sport freigegeben"
        }
      ],
      "verlauf": {
        "modus": "stufe_1_auto",
        "auftrag_zeit": "09.12., 14:26",
        "auftrag_kurz": "6 neue Produktbilder ohne Alt-Text in Sport-Mediathek erkannt",
        "auftrag_details": "Aktive Stufe-1-Regel für Bergwerk Sport (nach bestandenem Probelauf, 20 von 20).",
        "analyse_zeit": "09.12., 14:29",
        "analyse_kurz": "6 beschreibende Alt-Texte gegen Marken- und A11y-Regeln erstellt",
        "analyse_quelle": "WordPress Entwurfs-Mediathek Bergwerk Sport, 6 Bilder (erfunden)",
        "analyse_details": "Nur im Entwurfsstatus abgelegt; erst nach Redaktions-Veröffentlichung öffentlich sichtbar.",
        "gate_zeit": "09.12., 14:29",
        "auto_zeit": "09.12., 14:30",
        "auto_kurz": "Automatisch auf Stufe 1 gespeichert (voll umkehrbar im Entwurf)",
        "nachlauf_kurz": "0 Fehler und 0 Rücknahmen in 7 Tagen, Notbremse jederzeit aktiv"
      },
      "diff": {
        "datei": "wordpress/media-drafts/bergwerk-alt-texte.json",
        "entfernt": [
          "  \"tourenski-set-2026.jpg\": \"\",",
          "  \"skiservice-werkstatt.jpg\": \"\""
        ],
        "hinzugefuegt": [
          "  \"tourenski-set-2026.jpg\": \"Tourenski-Set mit Fellen und Stöcken im Verleih bei Bergwerk Sport\",",
          "  \"skiservice-werkstatt.jpg\": \"Werkstatt-Kantenservice für Alpinski bei Bergwerk Sport\""
        ]
      },
      "risiko_faktoren": {
        "kostet_geld": false,
        "unumkehrbar": false,
        "oeffentlich_oder_kunde": false,
        "ungetestet": false
      },
      "risiko": {
        "stufe": 1,
        "modus": "automatisch",
        "label": "Stufe 1, Automatisch im Sammelbericht",
        "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft."
      }
    },
    {
      "id": "routine-negativ-keywords-entwurf",
      "regel_id": "regel-negativ-keywords",
      "regel_name": "Suchbegriffs-Ausreißer im Entwurf sammeln",
      "regel_status": "aktiv",
      "kpi_ziel": "0 Fehler und 0 Fehlbuchungen in 7 Tagen",
      "mandant": "Alpenblick Hotel",
      "agent": "Ad-Ops-Agent",
      "titel": "14 irrelevante Suchbegriffe in Negativ-Keyword-Entwurf gesammelt",
      "zeitpunkt": "13.12.2026, 07:30",
      "details": {
        "quelle": "Google Ads Suchbegriffsbericht (7 Tage, Alpenblick Hotel)",
        "befund": "Vierzehn Suchbegriffe ohne Buchungsbezug (zum Beispiel kostenlose Parkplätze und Job-Suche) als geprüfte Entwurfs-Liste vorbereitet. Nichts wurde live in Google Ads geändert.",
        "rueckweg": "Voll umkehrbar. Reine Entwurfs-Liste im Ordner, erst nach Übernahme wirksam."
      },
      "laufkosten_demo": {
        "eur": "0,01 EUR",
        "tokens": "6.100 Token",
        "hinweis": "Demo-Schätzung (Suchbegriffs-Auswertung)"
      },
      "pruefungen": [
        {
          "label": "Nur Entwurf",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Keine Live-Buchung in Google Ads, reine Vorschlagsliste"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Alpenblick Hotel freigegeben"
        },
        {
          "label": "0 EUR Wirkung",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Kein Budget verändert"
        }
      ],
      "verlauf": {
        "modus": "stufe_1_auto",
        "auftrag_zeit": "13.12., 07:26",
        "auftrag_kurz": "Wöchentlicher Suchbegriffs-Filter für Hotel-Kampagnen",
        "auftrag_details": "Aktive Stufe-1-Regel: offensichtliche Streuverluste im Entwurf bündeln, ohne direkt im Konto zu schreiben.",
        "analyse_zeit": "13.12., 07:29",
        "analyse_kurz": "14 irrelevante Suchanfragen ohne Buchungsbezug markiert",
        "analyse_quelle": "Google Ads Suchbegriffsbericht, 7 Tage (erfunden)",
        "analyse_details": "Alle 14 Begriffe sind im Entwurf gespeichert und können einzeln übernommen oder verworfen werden.",
        "gate_zeit": "13.12., 07:29",
        "auto_zeit": "13.12., 07:30",
        "auto_kurz": "Entwurf automatisch auf Stufe 1 abgelegt (kein Live-Schreibzugriff)",
        "nachlauf_kurz": "0 Fehler in 7 Tagen, Notbremse jederzeit aktiv"
      },
      "diff": {
        "datei": "ads/drafts/alpenblick-negatives-kw50.json",
        "entfernt": [
          "  \"entwurf_begriffe\": 0"
        ],
        "hinzugefuegt": [
          "  \"entwurf_begriffe\": 14,",
          "  \"beispiele\": [\"alpenblick jobs\", \"kostenlos parken tirol\"]"
        ]
      },
      "risiko_faktoren": {
        "kostet_geld": false,
        "unumkehrbar": false,
        "oeffentlich_oder_kunde": false,
        "ungetestet": false
      },
      "risiko": {
        "stufe": 1,
        "modus": "automatisch",
        "label": "Stufe 1, Automatisch im Sammelbericht",
        "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft."
      }
    },
    {
      "id": "routine-utm-check",
      "regel_id": "regel-utm-entwuerfe",
      "regel_name": "UTM-Parameter in Newsletter-Entwürfen prüfen",
      "regel_status": "aktiv",
      "kpi_ziel": "100 % saubere Kampagnen-Tags vor Versand",
      "mandant": "Bergwerk Sport",
      "agent": "Tracking-Agent",
      "titel": "UTM-Parameter in 9 Newsletter-Entwürfen geprüft und ergänzt",
      "zeitpunkt": "12.12.2026, 16:10",
      "details": {
        "quelle": "Newsletter-Entwurfsordner Dezember, 9 geplante Kampagnen-Links",
        "befund": "Bei drei Entwurfs-Links fehlte der Parameter utm_campaign. Alle drei wurden nach dem festen Agentur-Schema im Entwurf ergänzt, kein Versand wurde ausgelöst.",
        "rueckweg": "Voll umkehrbar im Entwurf, kein Versand erfolgt."
      },
      "laufkosten_demo": {
        "eur": "0,01 EUR",
        "tokens": "4.200 Token",
        "hinweis": "Demo-Schätzung (UTM-Prüfung im Entwurf)"
      },
      "pruefungen": [
        {
          "label": "Nur Entwurf",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Keine E-Mail versendet, nur Entwurfs-Links ergänzt"
        },
        {
          "label": "Schema OK",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Alle 9 Links entsprechen dem festen UTM-Schema"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Bergwerk Sport freigegeben"
        }
      ],
      "verlauf": {
        "modus": "stufe_1_auto",
        "auftrag_zeit": "12.12., 16:07",
        "auftrag_kurz": "Automatischer UTM-Check vor der Freigabe-Woche",
        "auftrag_details": "Aktive Stufe-1-Regel: fehlende UTM-Tags in unveröffentlichten Mail-Entwürfen ergänzen.",
        "analyse_zeit": "12.12., 16:09",
        "analyse_kurz": "3 fehlende utm_campaign-Tags in Entwürfen ergänzt, 6 waren bereits sauber",
        "analyse_quelle": "Newsletter-Entwurfsordner Bergwerk Sport (erfunden)",
        "analyse_details": "Durchgeführt vor Redaktionsfreigabe, damit im Reporting keine Zuordnung verloren geht.",
        "gate_zeit": "12.12., 16:09",
        "auto_zeit": "12.12., 16:10",
        "auto_kurz": "Automatisch auf Stufe 1 im Entwurf gespeichert",
        "nachlauf_kurz": "0 Fehler in 7 Tagen, Notbremse jederzeit aktiv"
      },
      "diff": {
        "datei": "mail/drafts/bergwerk-winter-skiservice.html",
        "entfernt": [
          "href=\"https://bergwerk-sport.example/skiservice\""
        ],
        "hinzugefuegt": [
          "href=\"https://bergwerk-sport.example/skiservice?utm_source=newsletter&utm_campaign=winter26\""
        ]
      },
      "risiko_faktoren": {
        "kostet_geld": false,
        "unumkehrbar": false,
        "oeffentlich_oder_kunde": false,
        "ungetestet": false
      },
      "risiko": {
        "stufe": 1,
        "modus": "automatisch",
        "label": "Stufe 1, Automatisch im Sammelbericht",
        "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft."
      }
    },
    {
      "id": "routine-cwv-archiv",
      "nur_messung": true,
      "regel_id": "regel-cwv-messung",
      "regel_name": "Ladezeiten der wichtigsten Zielseiten archivieren",
      "regel_status": "aktiv",
      "kpi_ziel": "LCP unter 2,5 s auf allen 12 Zielseiten",
      "mandant": "Alpenblick Hotel",
      "agent": "SEO-Agent",
      "titel": "Core Web Vitals für 12 Zielseiten gemessen und archiviert",
      "zeitpunkt": "12.12.2026, 06:15",
      "details": {
        "quelle": "Täglicher PageSpeed-Messlauf für 12 Hotel-Zielseiten (mobil + Desktop)",
        "befund": "Alle 12 Zielseiten liegen unter 2,1 Sekunden LCP. Kein Ausreißer und kein Handlungsbedarf, Messwerte vollständig archiviert.",
        "rueckweg": "Reiner Lese- und Archivlauf ohne Veränderung an der Website."
      },
      "laufkosten_demo": {
        "eur": "0,01 EUR",
        "tokens": "3.900 Token",
        "hinweis": "Demo-Schätzung (Mess- und Archivlauf)"
      },
      "pruefungen": [
        {
          "label": "Nur Lesen",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Reiner Messlauf ohne Schreibzugriff"
        },
        {
          "label": "12/12 Seiten OK",
          "bestanden": true,
          "dauer_s": 0.4,
          "detail": "Alle Zielseiten ohne Grenzwert-Verletzung"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Alpenblick Hotel freigegeben"
        }
      ],
      "verlauf": {
        "modus": "stufe_1_auto",
        "auftrag_zeit": "12.12., 06:11",
        "auftrag_kurz": "Planmäßiger Ladezeiten-Check für 12 Buchungs-Zielseiten",
        "auftrag_details": "Stufe-1-Routine prüft mobil und Desktop gegen den 2,5-Sekunden-Schwellenwert.",
        "analyse_zeit": "12.12., 06:14",
        "analyse_kurz": "Alle 12 Seiten grün (Median LCP 1,8 s), kein Alarm nötig",
        "analyse_quelle": "PageSpeed-Messlauf Alpenblick Hotel (erfunden)",
        "analyse_details": "Erst bei einer Überschreitung über 2,5 s wird automatisch eine Stufe-2-Warnkarte angelegt.",
        "gate_zeit": "12.12., 06:14",
        "auto_zeit": "12.12., 06:15",
        "auto_kurz": "Messwerte automatisch im Archiv gespeichert (Stufe 1)",
        "nachlauf_kurz": "Nächster Lauf morgen 06:15, Notbremse jederzeit aktiv"
      },
      "diff": {
        "datei": "archive/cwv-alpenblick-2026-12-12.json",
        "entfernt": [
          "  \"letzter_lauf\": \"2026-12-11\""
        ],
        "hinzugefuegt": [
          "  \"letzter_lauf\": \"2026-12-12\",",
          "  \"median_lcp_s\": 1.8"
        ]
      },
      "risiko_faktoren": {
        "kostet_geld": false,
        "unumkehrbar": false,
        "oeffentlich_oder_kunde": false,
        "ungetestet": false
      },
      "risiko": {
        "stufe": 1,
        "modus": "automatisch",
        "label": "Stufe 1, Automatisch im Sammelbericht",
        "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft."
      }
    },
    {
      "id": "routine-ga4-health",
      "nur_messung": true,
      "regel_id": "regel-ga4-health",
      "regel_name": "Täglichen GA4-Tracking-Check protokollieren",
      "regel_status": "aktiv",
      "kpi_ziel": "3 von 3 Ereignissen aktiv",
      "mandant": "Bergwerk Sport",
      "agent": "Analytics-Agent",
      "titel": "GA4-Conversion-Ereignisse im Morgen-Check bestätigt",
      "zeitpunkt": "11.12.2026, 06:05",
      "details": {
        "quelle": "GA4-Ereignis-Prüfung (Buchungsanfrage, Skiservice-Termin, Telefonklick)",
        "befund": "Alle drei Kern-Ereignisse haben in den letzten 24 Stunden normal ausgelöst. Am Tag Manager wurde nichts geändert.",
        "rueckweg": "Reiner Prüflauf ohne Schreibrechte."
      },
      "laufkosten_demo": {
        "eur": "0,01 EUR",
        "tokens": "3.400 Token",
        "hinweis": "Demo-Schätzung (Tracking-Gesundheitscheck)"
      },
      "pruefungen": [
        {
          "label": "Nur Lesen",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Keine Änderung im Tag Manager oder GA4"
        },
        {
          "label": "3/3 Events aktiv",
          "bestanden": true,
          "dauer_s": 0.2,
          "detail": "Alle Conversion-Signale innerhalb normaler Bandbreite"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Bergwerk Sport freigegeben"
        }
      ],
      "verlauf": {
        "modus": "stufe_1_auto",
        "auftrag_zeit": "11.12., 06:02",
        "auftrag_kurz": "Täglicher Tracking-Gesundheitscheck vor Arbeitsbeginn",
        "auftrag_details": "Prüft, ob alle drei Conversion-Ereignisse sauber ankommen, und schlägt Alarm, wenn eines ausbleibt.",
        "analyse_zeit": "11.12., 06:04",
        "analyse_kurz": "Alle 3 Conversion-Ereignisse aktiv",
        "analyse_quelle": "GA4-Ereignis-Log Bergwerk Sport (erfunden)",
        "analyse_details": "Bei 0 Ereignissen an einem Werktag würde das System sofort auf Stufe 2 eskalieren.",
        "gate_zeit": "11.12., 06:04",
        "auto_zeit": "11.12., 06:05",
        "auto_kurz": "Status automatisch im Sammelbericht protokolliert (Stufe 1)",
        "nachlauf_kurz": "Nächster Check morgen 06:05, Notbremse jederzeit aktiv"
      },
      "diff": {
        "datei": "archive/ga4-health-bergwerk.json",
        "entfernt": [
          "  \"status\": \"ausstehend\""
        ],
        "hinzugefuegt": [
          "  \"status\": \"alle_3_events_aktiv\",",
          "  \"geprueft_am\": \"2026-12-11\""
        ]
      },
      "risiko_faktoren": {
        "kostet_geld": false,
        "unumkehrbar": false,
        "oeffentlich_oder_kunde": false,
        "ungetestet": false
      },
      "risiko": {
        "stufe": 1,
        "modus": "automatisch",
        "label": "Stufe 1, Automatisch im Sammelbericht",
        "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft."
      }
    },
    {
      "id": "routine-h2-struktur",
      "regel_id": "regel-h2-struktur",
      "regel_name": "Überschriften-Struktur in Saison-Entwürfen prüfen",
      "regel_status": "aktiv",
      "kpi_ziel": "0 Strukturfehler vor Redaktions-Abnahme",
      "mandant": "Alpenblick Hotel",
      "agent": "Redaktions-Agent",
      "titel": "Doppelte Zwischenüberschrift in einem Saison-Entwurf markiert",
      "zeitpunkt": "08.12.2026, 11:20",
      "details": {
        "quelle": "WordPress Entwurfs-Ordner Winter-Landingpages, 8 Entwürfe geprüft",
        "befund": "Eine doppelte H2-Überschrift in einem unveröffentlichten Saison-Text als Hinweis für die Redaktion markiert. Keine Live-Seite verändert.",
        "rueckweg": "Voll umkehrbar, reine Entwurfs-Markierung."
      },
      "laufkosten_demo": {
        "eur": "0,01 EUR",
        "tokens": "4.500 Token",
        "hinweis": "Demo-Schätzung (Struktur-Check im Entwurf)"
      },
      "pruefungen": [
        {
          "label": "Nur Entwurf",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Keine veröffentlichte Seite berührt"
        },
        {
          "label": "HTML-Struktur",
          "bestanden": true,
          "dauer_s": 0.2,
          "detail": "H1- bis H3-Hierarchie sauber geprüft"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Alpenblick Hotel freigegeben"
        }
      ],
      "verlauf": {
        "modus": "stufe_1_auto",
        "auftrag_zeit": "08.12., 11:17",
        "auftrag_kurz": "Struktur-Check über 8 neue Winter-Entwürfe",
        "auftrag_details": "Prüft Überschriften-Hierarchie und doppelte H2-Zeilen vor der Redaktions-Abnahme.",
        "analyse_zeit": "08.12., 11:19",
        "analyse_kurz": "Eine doppelte H2-Zeile als Kommentar im Entwurf markiert",
        "analyse_quelle": "WordPress Entwurfs-Ordner Alpenblick Hotel (erfunden)",
        "analyse_details": "Die Redaktion sieht den Hinweis direkt beim Öffnen des Entwurfs. Die Regel kam diese Woche auf Stufe 1, gezählt sind ihre 20 Läufe im Probelauf.",
        "gate_zeit": "08.12., 11:19",
        "auto_zeit": "08.12., 11:20",
        "auto_kurz": "Hinweise automatisch im Entwurf hinterlegt (Stufe 1)",
        "nachlauf_kurz": "0 Rücknahmen in 7 Tagen, Notbremse jederzeit aktiv"
      },
      "diff": {
        "datei": "wordpress/drafts/alpenblick-winterpakete.html",
        "entfernt": [
          "<h2>Inklusivleistungen im Winter</h2>"
        ],
        "hinzugefuegt": [
          "<!-- QA-Hinweis: H2 doppelt auf dieser Seite, bitte präzisieren -->",
          "<h2>Inklusivleistungen im Winter</h2>"
        ]
      },
      "risiko_faktoren": {
        "kostet_geld": false,
        "unumkehrbar": false,
        "oeffentlich_oder_kunde": false,
        "ungetestet": false
      },
      "risiko": {
        "stufe": 1,
        "modus": "automatisch",
        "label": "Stufe 1, Automatisch im Sammelbericht",
        "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft."
      }
    }
  ],
  "protokoll": [
    {
      "id": "hist-gebote-bergwerk",
      "mandant": "Bergwerk Sport",
      "titel": "Gebotsstrategie „Skitouren-Verleih“ auf Ziel-CPA 28 EUR umgestellt",
      "agent": "Ad-Ops-Agent",
      "empfehlung": "freigeben",
      "entscheidung": "freigegeben",
      "notiz": "Test für 7 Tage mit Ziel-CPA 28 EUR, dann prüfen.",
      "live": true,
      "zeitpunkt": "05.12.2026, 09:05",
      "diff_kurz": "Gebote: manueller CPC auf Ziel-CPA 28 EUR",
      "messwert_vorher": "CPA 34 EUR, 14 Anfragen/Woche",
      "messwert_nachher": "Nachprüfung am 12.12.2026",
      "messwert_verbessert": null,
      "wiedervorlage": "Vorgemerkt für 12.12.2026",
      "gesperrt": false,
      "laufkosten_demo": {
        "eur": "0,02 EUR",
        "tokens": "9.100 Token",
        "hinweis": "Demo-Schätzung"
      },
      "pruefungen": [
        {
          "label": "Trockenlauf",
          "bestanden": true,
          "dauer_s": 0.4,
          "detail": "Gebotsstrategie im Trockenlauf ohne Live-Buchung geprüft"
        },
        {
          "label": "12 Stunden Pause",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Kein vorheriger Gebotswechsel innerhalb von 12 Stunden"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Bergwerk Sport freigegeben"
        },
        {
          "label": "Ziel-CPA-Deckel",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Maximaler Ziel-CPA 28 EUR im Payload abgesichert"
        }
      ],
      "verlauf": {
        "auftrag_zeit": "05.12., 08:10",
        "auftrag_kurz": "Wöchentlicher CPA-Check meldet 34 EUR statt Ziel <= 28 EUR",
        "auftrag_details": "Auslöser: Kampagne „Skitouren-Verleih“ lag 14 Tage in Folge über dem Ziel-CPA. Auftrag an Ad-Ops-Agent: Gebotsstrategie prüfen.",
        "analyse_zeit": "05.12., 08:11",
        "analyse_kurz": "Umstellung auf Ziel-CPA 28 EUR für 7-Tage-Test vorgeschlagen",
        "analyse_quelle": "Google Ads Kampagnenbericht Bergwerk Sport, 21.11. bis 04.12.2026 (erfunden)",
        "analyse_details": "Manuelle CPC-Gebote zahlten abends zu viel auf breite Suchbegriffe. Ziel-CPA begrenzt Ausreißer bei stabiler Suchnachfrage.",
        "gate_zeit": "05.12., 08:12",
        "zweitpruefer_zeit": "05.12., 08:12",
        "zweitpruefer_urteil": "frei",
        "zweitpruefer_kurz": "Budget-Obergrenze unverändert, Nachprüfung nach 7 Tagen gesetzt",
        "zweitpruefer_details": "Zweitprüfer bestätigt: keine Tagesbudget-Erhöhung, klare 7-Tage-Frist und sauberes Rückroll-Kriterium.",
        "entscheidung_typ": "freigegeben",
        "entscheidung_zeit": "05.12., 09:05",
        "entscheidung_notiz": "Test für 7 Tage mit Ziel-CPA 28 EUR, dann prüfen.",
        "nachlauf_zeit": "Vorgemerkt 12.12.2026",
        "nachlauf_kurz": "Nachprüfung nach 7 Tagen gesetzt"
      }
    },
    {
      "id": "hist-schema-local",
      "mandant": "Alpenblick Hotel",
      "titel": "LocalBusiness-Schema auf Kontaktseite ergänzt",
      "agent": "GEO-Content-Agent",
      "empfehlung": "freigeben",
      "entscheidung": "freigegeben",
      "notiz": "Passt, Adresse stimmt.",
      "live": true,
      "zeitpunkt": "28.11.2026, 09:40",
      "diff_kurz": "+ JSON-LD Öffnungszeiten und Adresse",
      "messwert_vorher": "GEO-Nennungsrate 15 %",
      "messwert_nachher": "GEO-Nennungsrate 25 % (nach 14 Tagen)",
      "messwert_verbessert": true,
      "wiedervorlage": "Abgeschlossen",
      "gesperrt": false,
      "laufkosten_demo": {
        "eur": "0,02 EUR",
        "tokens": "9.100 Token",
        "hinweis": "Demo-Schätzung"
      },
      "pruefungen": [
        {
          "label": "JSON-LD gültig",
          "bestanden": true,
          "dauer_s": 0.2,
          "detail": "Schema.org-Struktur ohne Syntaxfehler"
        },
        {
          "label": "noindex-Schutz",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Suchindex-Regeln unberührt"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Alpenblick Hotel freigegeben"
        }
      ],
      "verlauf": {
        "auftrag_zeit": "28.11., 09:10",
        "auftrag_kurz": "Kontaktseite fehlte strukturiertes LocalBusiness-Schema",
        "auftrag_details": "GEO-Audit meldete fehlende strukturierte Öffnungszeiten und Adresse auf der Kontaktseite.",
        "analyse_zeit": "28.11., 09:12",
        "analyse_kurz": "JSON-LD-Block aus Impressum und Öffnungszeiten erzeugt",
        "analyse_quelle": "Kontaktseite & Impressum Alpenblick Hotel (erfunden)",
        "analyse_details": "Sauberes LocalBusiness-Markup ohne Änderung am sichtbaren Seitentext.",
        "gate_zeit": "28.11., 09:13",
        "zweitpruefer_zeit": "28.11., 09:13",
        "zweitpruefer_urteil": "frei",
        "zweitpruefer_kurz": "Adresse und Öffnungszeiten stimmen mit Impressum überein",
        "zweitpruefer_details": "Zweitprüfer vergleicht jedes JSON-LD-Feld gegen den bestehenden Impressums-Text.",
        "entscheidung_typ": "freigegeben",
        "entscheidung_zeit": "28.11.2026, 09:40",
        "entscheidung_notiz": "Passt, Adresse stimmt.",
        "nachlauf_zeit": "12.12.2026 (abgeschlossen)",
        "nachlauf_kurz": "GEO-Nennungsrate stieg von 15 % auf 25 % nach 14 Tagen"
      }
    },
    {
      "id": "hist-neg-keywords",
      "mandant": "Alpenblick Hotel",
      "titel": "12 irrelevante Suchbegriffe in Google Ads ausgeschlossen",
      "agent": "Ad-Ops-Agent",
      "empfehlung": "freigeben",
      "entscheidung": "freigegeben",
      "notiz": "Gute Streichliste, spart Streuverlust.",
      "live": true,
      "zeitpunkt": "26.11.2026, 11:10",
      "diff_kurz": "+ 12 Negative Keywords (z. B. gratis, jobs)",
      "messwert_vorher": "CPA 38 EUR",
      "messwert_nachher": "CPA 31 EUR (nach 14 Tagen)",
      "messwert_verbessert": true,
      "wiedervorlage": "Abgeschlossen",
      "gesperrt": false,
      "laufkosten_demo": {
        "eur": "0,03 EUR",
        "tokens": "12.400 Token",
        "hinweis": "Demo-Schätzung"
      },
      "pruefungen": [
        {
          "label": "Trockenlauf",
          "bestanden": true,
          "dauer_s": 0.3,
          "detail": "Google-Ads-Trockenlauf bestanden"
        },
        {
          "label": "Kein Marken-Treffer",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Kein einziger kaufrelevanter Suchbegriff blockiert"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Alpenblick Hotel freigegeben"
        }
      ],
      "verlauf": {
        "auftrag_zeit": "26.11., 10:40",
        "auftrag_kurz": "Wöchentlicher Suchbegriffs-Report zeigt Streuverlust",
        "auftrag_details": "12 Suchbegriffe (u. a. gratis, jobs, praktikum) erzeugten Klicks ohne eine einzige Buchung.",
        "analyse_zeit": "26.11., 10:42",
        "analyse_kurz": "12 eindeutige Ausschluss-Keywords auf Kampagnen-Ebene vorbereitet",
        "analyse_quelle": "Google Ads Suchbegriffsbericht 30 Tage (erfunden)",
        "analyse_details": "Ausschluss senkt Streuverlust ohne Budget-Erhöhung.",
        "gate_zeit": "26.11., 10:43",
        "zweitpruefer_zeit": "26.11., 10:43",
        "zweitpruefer_urteil": "frei",
        "zweitpruefer_kurz": "Keine Überschneidung mit Buchungs-Keywords",
        "zweitpruefer_details": "Zweitprüfer bestätigt gegen aktive Conversion-Suchbegriffe der letzten 90 Tage.",
        "entscheidung_typ": "freigegeben",
        "entscheidung_zeit": "26.11.2026, 11:10",
        "entscheidung_notiz": "Gute Streichliste, spart Streuverlust.",
        "nachlauf_zeit": "10.12.2026 (abgeschlossen)",
        "nachlauf_kurz": "CPA sank von 38 EUR auf 31 EUR nach 14 Tagen"
      }
    },
    {
      "id": "hist-meta-titel",
      "mandant": "Bergwerk Sport",
      "titel": "Meta-Titel der Startseite auf Kurzform umgestellt",
      "agent": "SEO-Agent",
      "empfehlung": "freigeben",
      "entscheidung": "freigegeben",
      "notiz": "Test für 14 Tage.",
      "live": true,
      "zeitpunkt": "25.11.2026, 16:05",
      "diff_kurz": "- alter Titel (68 Zeichen) / + neuer Titel (52 Zeichen)",
      "messwert_vorher": "CTR 4,1 %",
      "messwert_nachher": "CTR 3,9 % (nach 14 Tagen)",
      "messwert_verbessert": false,
      "wiedervorlage": "Abgeschlossen",
      "gesperrt": false,
      "laufkosten_demo": {
        "eur": "0,02 EUR",
        "tokens": "8.200 Token",
        "hinweis": "Demo-Schätzung"
      },
      "pruefungen": [
        {
          "label": "Titel-Länge",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "52 Zeichen, kein Abschneiden in Suchergebnissen"
        },
        {
          "label": "noindex-Schutz",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Keine Änderung an robots/noindex"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Bergwerk Sport freigegeben"
        }
      ],
      "verlauf": {
        "auftrag_zeit": "25.11., 15:40",
        "auftrag_kurz": "Startseiten-Titel wurde in Mobil-Ergebnissen abgeschnitten",
        "auftrag_details": "Alter Titel lag mit 68 Zeichen über dem sichtbaren Mobil-Limit.",
        "analyse_zeit": "25.11., 15:42",
        "analyse_kurz": "Kürzere Fassung mit 52 Zeichen als 14-Tage-Test entworfen",
        "analyse_quelle": "Search Console Startseiten-CTR (erfunden)",
        "analyse_details": "Test auf klare Lesbarkeit in mobilen Suchergebnissen.",
        "gate_zeit": "25.11., 15:43",
        "zweitpruefer_zeit": "25.11., 15:43",
        "zweitpruefer_urteil": "frei",
        "zweitpruefer_kurz": "Markenname und Hauptbegriff bleiben erhalten",
        "zweitpruefer_details": "Sauberer, voll umkehrbarer Entwurf für 14-Tage-Vergleich.",
        "entscheidung_typ": "freigegeben",
        "entscheidung_zeit": "25.11.2026, 16:05",
        "entscheidung_notiz": "Test für 14 Tage.",
        "nachlauf_zeit": "09.12.2026 (abgeschlossen)",
        "nachlauf_kurz": "Klickrate leicht unter dem Ausgangswert (4,1 % auf 3,9 %), steht so im Protokoll"
      }
    },
    {
      "id": "demo-popups-blog-01",
      "mandant": "Alpenblick Hotel",
      "titel": "Exit-Intent-Popup auf allen Blogartikeln aktivieren",
      "agent": "Conversion-Agent",
      "empfehlung": "freigeben",
      "entscheidung": "abgelehnt",
      "notiz": "Passt nicht zur Marke, bitte nicht erneut vorschlagen.",
      "live": false,
      "zeitpunkt": "24.11.2026, 10:20",
      "diff_kurz": "Abgelehnt vor Ausspielung",
      "messwert_vorher": "keine Messung",
      "messwert_nachher": "keine Messung",
      "messwert_verbessert": null,
      "wiedervorlage": "Gesperrt, im echten Gate dauerhaft",
      "gesperrt": true,
      "laufkosten_demo": {
        "eur": "0,02 EUR",
        "tokens": "7.600 Token",
        "hinweis": "Demo-Schätzung"
      },
      "pruefungen": [
        {
          "label": "Staging-Diff",
          "bestanden": true,
          "dauer_s": 0.2,
          "detail": "Nur Entwurfs-Konfiguration erzeugt"
        },
        {
          "label": "Freigabeliste",
          "bestanden": true,
          "dauer_s": 0.1,
          "detail": "Mandant Alpenblick Hotel freigegeben"
        }
      ],
      "verlauf": {
        "auftrag_zeit": "24.11., 09:50",
        "auftrag_kurz": "Vorschlag zur Newsletter-Steigerung im Hotel-Blog",
        "auftrag_details": "Conversion-Agent prüfte Maßnahmen zur Lead-Erfassung auf Blogartikeln.",
        "analyse_zeit": "24.11., 09:52",
        "analyse_kurz": "Exit-Intent-Popup als Stufe-2-Vorschlag vorgelegt",
        "analyse_quelle": "Blog-Absprungrate Alpenblick Hotel (erfunden)",
        "analyse_details": "Außenwirkung für Kunden sichtbar, daher Stufe 2 vor Aktivierung.",
        "gate_zeit": "24.11., 09:53",
        "zweitpruefer_zeit": "24.11., 09:53",
        "zweitpruefer_urteil": "frei",
        "zweitpruefer_kurz": "Technisch gültig, Marken-Passung liegt beim Menschen",
        "zweitpruefer_details": "Genau dafür bleibt der Mensch im Loop: Technik OK, aber Marken-Geschmack entscheidet das Team.",
        "entscheidung_typ": "abgelehnt",
        "entscheidung_zeit": "24.11.2026, 10:20",
        "entscheidung_notiz": "Passt nicht zur Marke, bitte nicht erneut vorschlagen.",
        "nachlauf_zeit": "Gesperrt",
        "nachlauf_kurz": "ID „demo-popups-blog-01“ gesperrt. Im echten Gate bleibt derselbe Inhalt dauerhaft gesperrt."
      }
    }
  ],
  "demo_protokoll_30t": [
    {
      "woche": 1,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 1,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 1,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 1,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 1,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 1,
      "stufe": 1,
      "gate_erster_lauf_gruen": false,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 1,
      "stufe": 2,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": true,
      "nachgeprueft": true,
      "schaden_oder_revert": false
    },
    {
      "woche": 1,
      "stufe": 2,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": true,
      "nachgeprueft": true,
      "schaden_oder_revert": false
    },
    {
      "woche": 1,
      "stufe": 3,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": true,
      "nachgeprueft": true,
      "schaden_oder_revert": false
    },
    {
      "woche": 1,
      "stufe": 2,
      "gate_erster_lauf_gruen": false,
      "direkt_freigegeben": false,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 2,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 2,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 2,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 2,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 2,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 2,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 2,
      "stufe": 1,
      "gate_erster_lauf_gruen": false,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 2,
      "stufe": 2,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": true,
      "nachgeprueft": true,
      "schaden_oder_revert": false
    },
    {
      "woche": 2,
      "stufe": 2,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": true,
      "nachgeprueft": true,
      "schaden_oder_revert": false
    },
    {
      "woche": 2,
      "stufe": 3,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": true,
      "nachgeprueft": true,
      "schaden_oder_revert": false
    },
    {
      "woche": 3,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 3,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 3,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 3,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 3,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 3,
      "stufe": 1,
      "gate_erster_lauf_gruen": false,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 3,
      "stufe": 2,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": true,
      "nachgeprueft": true,
      "schaden_oder_revert": false
    },
    {
      "woche": 3,
      "stufe": 2,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": true,
      "nachgeprueft": true,
      "schaden_oder_revert": false
    },
    {
      "woche": 3,
      "stufe": 3,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": true,
      "nachgeprueft": true,
      "schaden_oder_revert": true
    },
    {
      "woche": 3,
      "stufe": 2,
      "gate_erster_lauf_gruen": false,
      "direkt_freigegeben": false,
      "nachgeprueft": true,
      "schaden_oder_revert": false
    },
    {
      "woche": 3,
      "stufe": 2,
      "gate_erster_lauf_gruen": false,
      "direkt_freigegeben": false,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 4,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 4,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 4,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 4,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 4,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 4,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 4,
      "stufe": 1,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 4,
      "stufe": 1,
      "gate_erster_lauf_gruen": false,
      "direkt_freigegeben": null,
      "nachgeprueft": false,
      "schaden_oder_revert": false
    },
    {
      "woche": 4,
      "stufe": 2,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": true,
      "nachgeprueft": true,
      "schaden_oder_revert": false
    },
    {
      "woche": 4,
      "stufe": 2,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": true,
      "nachgeprueft": true,
      "schaden_oder_revert": false
    },
    {
      "woche": 4,
      "stufe": 3,
      "gate_erster_lauf_gruen": true,
      "direkt_freigegeben": true,
      "nachgeprueft": true,
      "schaden_oder_revert": false
    }
  ],
  "agenten_score": {
    "entscheidungen_gesamt": 5,
    "empfehlung_gefolgt": 4,
    "trefferquote_pct": 80,
    "nachgeprueft_gesamt": 3,
    "messwert_verbessert_anzahl": 2,
    "wirkung_pct": 67
  },
  "cockpit_kpis_30t": {
    "zeitraum_hinweis": "Berechnet von rules.py aus 42 erfundenen 30-Tage-Protokoll-Einträgen (2 Demo-Mandanten) plus eigene Klicks",
    "laeufe_gesamt": 42,
    "stufe1_auto_anzahl": 27,
    "gate_erster_lauf_gruen": 35,
    "gate_abgefangen": 7,
    "direkt_freigegeben_basis": 12,
    "entschieden_basis": 15,
    "fruehwarn_ohne_schaden": 12,
    "fruehwarn_geprueft": 13,
    "reverts_30t": 1,
    "trends": {
      "auto_pct": [
        60,
        70,
        55,
        73
      ],
      "gate_pct": [
        80,
        90,
        73,
        91
      ],
      "direkt_pct": [
        75,
        100,
        60,
        100
      ],
      "schadenfrei_pct": [
        100,
        100,
        75,
        100
      ]
    }
  }
};
