// Automatisch erzeugt von generate_data.py (Fallback für lokales file://-Öffnen)
window.COCKPIT_DATA = {
  "meta": {
    "titel": "Freigabe-Cockpit",
    "hinweis": "Demo mit erfundenen Mandanten und Zahlen. Erzeugt von generate_data.py, geprüft durch 35 automatische Prüffälle in eval_check.py.",
    "erzeugt_am": "2026-12-13",
    "prueffaelle_anzahl": 35,
    "geblockte_wiederholungen": 1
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
      "was_freizugeben": "Tagesbudget auf 140 EUR setzen (+1.800 EUR pro Monat bei voller Auslastung). Automatische Wiedervorlage nach 7 Tagen.",
      "empfehlung": "freigeben",
      "empfehlung_text": "Freigeben mit Deckel auf 140 EUR und Nachprüfung am 19.12.",
      "risiko_faktoren": {
        "kostet_geld": true,
        "unumkehrbar": false,
        "oeffentlich_oder_kunde": true,
        "ungetestet": false
      },
      "diff": {
        "datei": "campaigns/alpenblick-skiurlaub.json",
        "entfernt": [
          "  \"daily_budget_eur\": 80,",
          "  \"max_monthly_spend_eur\": 2400"
        ],
        "hinzugefuegt": [
          "  \"daily_budget_eur\": 140,",
          "  \"max_monthly_spend_eur\": 4200,",
          "  \"review_date\": \"2026-12-19\""
        ]
      },
      "daten_check": {
        "status": "gemessen",
        "anzeige": "11",
        "warnung": false,
        "grund": "Quelle vollständig gemessen."
      },
      "nachpruefung_tage": 7,
      "nachpruefung_datum": "19.12.2026",
      "bericht": {
        "quelle": "Google Ads Kampagnenbericht, 28.11. bis 11.12.2026 (gemessen)",
        "schritte": [
          "08:02 Kampagne 'Skiurlaub Tirol' geladen (14 Tage, 80 EUR Tagesbudget).",
          "08:03 Auslieferungs-Stopp an 11 von 14 Tagen vor 15:00 Uhr festgestellt, CPA stabil bei 29 EUR (Ziel <= 35 EUR).",
          "08:04 Durch rules.py geprüft: kostet_geld = true -> Stufe 3 (Klick mit Pflicht-Notiz) erzwungen."
        ],
        "begruendung_lang": "Die Kampagne verliert nachmittags rund 35 % mögliche Suchanfragen mit stabiler Abschlussquote. Der Vorschlag begrenzt das Risiko über einen harten Deckel von 140 EUR pro Tag und plant automatisch nach 7 Tagen eine Nachprüfung ein."
      },
      "risiko": {
        "stufe": 3,
        "modus": "klick_mit_notiz",
        "label": "Stufe 3, Klick mit Pflicht-Notiz",
        "begruendung": "Verändert Budget oder löst Kosten aus."
      },
      "vorpruefung": "validate_only OK · 12h-Cooldown frei · Mandanten-Allowlist OK"
    },
    {
      "id": "monatsbericht-nov-alpenblick",
      "agent": "Reporting-Agent",
      "mandant": "Alpenblick Hotel",
      "paket": "Retainer Komplett, 2.500 EUR/Mo",
      "titel": "Monatsbericht November mit markierter Datenlücke freigeben",
      "was_getan": "Search Console, GA4, Google Ads und 20 GEO-Prompts für November zusammengeführt. Vom 18. bis 20.11. lieferte die Search-Console-API keine Daten.",
      "was_freizugeben": "PDF-Entwurf an das Account-Team übergeben. Die 3 Ausfalltage stehen ausdrücklich als „Daten fehlen“ statt als 0 Klicks.",
      "empfehlung": "freigeben",
      "empfehlung_text": "Freigeben. Die Datenlücke ist sichtbar markiert und verfälscht den Monatsvergleich nicht.",
      "risiko_faktoren": {
        "kostet_geld": false,
        "unumkehrbar": false,
        "oeffentlich_oder_kunde": true,
        "ungetestet": false
      },
      "diff": {
        "datei": "reports/2026-11-alpenblick-summary.md",
        "entfernt": [
          "- Search Console Klicks (18.-20.11.): 0 (-42 % zum Vormonat)",
          "- Bewertung: Deutlicher Einbruch in der dritten Novemberwoche."
        ],
        "hinzugefuegt": [
          "- Search Console Klicks (18.-20.11.): Daten fehlen (3 Tage API-Ausfall)",
          "- Bewertung: Monatsvergleich ohne Ausfalltage stabil (+4 %)."
        ]
      },
      "daten_check": {
        "status": "daten_fehlen",
        "anzeige": "Daten fehlen",
        "warnung": true,
        "grund": "Datenlücke (3 Tage API-Ausfall), kein echter Rückgang belegt."
      },
      "nachpruefung_tage": 14,
      "nachpruefung_datum": "26.12.2026",
      "bericht": {
        "quelle": "Google Search Console, GA4, Google Ads, 20 GEO-Prompts, 01.11. bis 30.11.2026 (teilweise lückenhaft)",
        "schritte": [
          "07:40 Alle vier Datenquellen für Alpenblick Hotel abgerufen.",
          "07:41 Lücke vom 18. bis 20.11. in Search Console erkannt (HTTP 503 / keine Zeilen). pruefe_messwert() setzt 'Daten fehlen' statt 0.",
          "07:42 Durch rules.py geprüft: oeffentlich_oder_kunde = true -> Stufe 2 (1 Klick vor Versand)."
        ],
        "begruendung_lang": "Ohne den Fehlende-Daten-Schutz hätte der Bericht einen scheinbaren Klick-Einbruch von 42 % ausgewiesen und unnötige Rückfragen beim Kunden ausgelöst. Bereinigt um die 3 Ausfalltage liegt der Monat leicht im Plus (+4 %)."
      },
      "risiko": {
        "stufe": 2,
        "modus": "ein_klick",
        "label": "Stufe 2, Freigabe per Klick",
        "begruendung": "Sichtbar für Kunden oder öffentlich auf der Website."
      },
      "vorpruefung": "Mandanten-Allowlist OK · Staging-Entwurf (kein Live-Schreibzugriff)"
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
      "nachpruefung_tage": 14,
      "nachpruefung_datum": "26.12.2026",
      "bericht": {
        "quelle": "Wöchentliche GEO-Prompt-Prüfung (4 KI-Assistenten), 10.12.2026 (gemessen)",
        "schritte": [
          "06:12 Prompt 'Wann hat der Skiservice bei Bergwerk Sport offen?' gegen 4 KI-Systeme geprüft.",
          "06:13 Drei Systeme nannten die alte Zeit (17 Uhr) aus einem älteren Verzeichnis-Eintrag; aktuelle Website hatte keinen HTML-Text dazu.",
          "06:14 Durch rules.py geprüft: oeffentlich_oder_kunde = true -> Stufe 2 (1 Klick zur Übergabe an Redaktion)."
        ],
        "begruendung_lang": "Ein kurzer, klar strukturierter FAQ-Abschnitt direkt im HTML der Service-Seite macht die aktuelle Uhrzeit für Suchmaschinen und KI-Antworten zuverlässig auffindbar. Nach 14 Tagen prüft der GEO-Lauf automatisch, ob die neue Zeit übernommen wurde."
      },
      "risiko": {
        "stufe": 2,
        "modus": "ein_klick",
        "label": "Stufe 2, Freigabe per Klick",
        "begruendung": "Sichtbar für Kunden oder öffentlich auf der Website."
      },
      "vorpruefung": "Mandanten-Allowlist OK · Staging-Entwurf (kein Live-Schreibzugriff)"
    },
    {
      "id": "observe-alt-texte-alpenblick",
      "agent": "Redaktions-Agent",
      "mandant": "Alpenblick Hotel",
      "paket": "Retainer Komplett, 2.500 EUR/Mo",
      "titel": "Bild-Alt-Texte für 6 neue Zimmerfotos im Entwurf ergänzen",
      "was_getan": "Sechs neu hochgeladene Zimmerfotos der Winter-Galerie im CMS-Entwurf geprüft und beschreibende Alt-Texte für Barrierefreiheit und Bildsuche vorgeschlagen.",
      "was_freizugeben": "Sechs Alt-Texte im Entwurfs-Ordner speichern. Keine Live-Schaltung ohne Redaktions-Check.",
      "empfehlung": "freigeben",
      "empfehlung_text": "Freigeben. Dies ist Fall 20 von 20 in der Probefahrt (Observe Mode) für automatische Stufe-1-Freischaltung.",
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
          "  \"zimmer-suite-sued.jpg\": \"\""
        ],
        "hinzugefuegt": [
          "  \"zimmer-suite-sued.jpg\": \"Helle Süd-Suite mit Holzbalkon und Blick auf die Tiroler Alpen im Winter\""
        ]
      },
      "daten_check": {
        "status": "gemessen",
        "anzeige": "6",
        "warnung": false,
        "grund": "Quelle vollständig gemessen."
      },
      "nachpruefung_tage": 7,
      "nachpruefung_datum": "19.12.2026",
      "bericht": {
        "quelle": "CMS-Mediathek Alpenblick Hotel (Entwurfs-Ordner, 6 Bilder), 12.12.2026",
        "schritte": [
          "09:10 Sechs neue Zimmerfotos ohne Alt-Text im Entwurfs-Ordner erkannt.",
          "09:11 Beschreibende Alt-Texte gegen Längen- und Markenregeln geprüft.",
          "09:12 Regel 'regel-bild-alt-texte-hotel' steht im Observe-Modus (19/19 Übereinstimmungen mit dem Menschen). Schatten-Urteil = Stufe 1, zur Sicherheit noch 1-Klick-Prüfung bis 20/20."
        ],
        "begruendung_lang": "Neue Automatik-Regeln laufen zuerst im Beobachtungsmodus (Observe Mode) mit. Erst bei 20 von 20 Übereinstimmungen ohne Abweichung schlägt das Cockpit vor, diese Regel auf Stufe 1 (automatisch im Wochenbericht) scharfzuschalten."
      },
      "risiko": {
        "stufe": 2,
        "modus": "ein_klick",
        "label": "Stufe 2, Freigabe per Klick",
        "begruendung": "Noch nicht gegen Prüfregeln gelaufen."
      },
      "vorpruefung": "Mandanten-Allowlist OK · Staging-Entwurf (kein Live-Schreibzugriff)"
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
      "verbessert": true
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
      "diff": {
        "datei": "wordpress/drafts/winter-urlaub-tipps.html",
        "entfernt": [
          "<a href=\"/winter-spa-2025\">Wellness-Angebote ansehen</a>",
          "<a href=\"/skiverleih-alt\">Direkt zum Skiverleih</a>"
        ],
        "hinzugefuegt": [
          "<!-- QA-Hinweis: Zielseite /winter-spa-2025 liefert 404 (Vorschlag: /wellness-winter) -->",
          "<!-- QA-Hinweis: Zielseite /skiverleih-alt liefert 404 (Vorschlag: /skiservice) -->"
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
      "kpi_ziel": "20/20 Antworten vollständig ohne Ausfall",
      "mandant": "Beide Demo-Mandanten",
      "agent": "GEO-Mess-Agent",
      "titel": "20 wöchentliche GEO-Testfragen ausgeführt und im Archiv gespeichert",
      "zeitpunkt": "10.12.2026, 06:00",
      "details": {
        "quelle": "Fester 20-Fragen-Satz, 4 KI-Assistenten, Wochenlauf KW 50",
        "befund": "Alle 20 Antworten vollständig abgefragt und mit Zeitstempel abgelegt. Ein Befund (veraltete Skiservice-Zeit bei Bergwerk Sport) wurde automatisch als Stufe-2-Karte nach oben eskaliert.",
        "rueckweg": "Reiner Lese- und Archivlauf, verändert keine Kundenseite."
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
    }
  ],
  "protokoll": [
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
      "gesperrt": false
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
      "gesperrt": false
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
      "gesperrt": false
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
      "wiedervorlage": "Dauerhaft gesperrt",
      "gesperrt": true
    }
  ],
  "agenten_score": {
    "entscheidungen_gesamt": 4,
    "empfehlung_gefolgt": 3,
    "trefferquote_pct": 75,
    "nachgeprueft_gesamt": 3,
    "messwert_verbessert_anzahl": 2,
    "wirkung_pct": 67
  },
  "datenmodell_tabellen": [
    {
      "name": "regeln",
      "zweck": "Speichert Werkzeug, vier Risikofelder, Status (observe, aktiv, pausiert_nach_fehler) und Observe-Trefferzähler.",
      "felder": "regel_id, werkzeug, risiko_felder, status, aktive_stufe, observe_treffer, schwelle"
    },
    {
      "name": "vorgaenge",
      "zweck": "Speichert offene und entschiedene Karten inklusive Vorgangs-ID gegen Doppelklicks, Hash und optionaler Auflage.",
      "felder": "vorgangs_id, mandant_id, regel_id, stufe, schatten_urteil, entscheidung, auflage, freigegeben_von, fassung_hash"
    },
    {
      "name": "nachpruefungen",
      "zweck": "Steuert den Outer Loop nach 24 Stunden, 7 oder 14 Tagen mit klarem Vorher-Nachher-Vergleich je KPI.",
      "felder": "vorgangs_id, faellig_am, kpi_name, wert_vorher, wert_nachher, ergebnis"
    },
    {
      "name": "vorfaelle_evals",
      "zweck": "Hält jeden echten Fehler, Revert oder jede Ablehnung dauerhaft als neuen automatischen Prüffall fest.",
      "felder": "vorfall_id, regel_id, ursache, erwartete_stufe, erstellt_am"
    }
  ]
};
