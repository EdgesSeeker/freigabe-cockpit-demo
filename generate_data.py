"""
Erzeugt data/cockpit.json und data/cockpit-data.js für die Demo-Website.

Architektur:
Keine Live-KI und kein API-Schlüssel im Browser. Dieses Skript führt die
reinen Regeln aus rules.py einmalig aus und schreibt das Ergebnis als statisches JSON.
Alle Mandanten, Pakete, Zahlen und Berichte sind vollständig erfunden.
"""

from pathlib import Path
import json

from rules import (
    berechne_agenten_score,
    bewerte_observe_status,
    bewerte_risiko,
    darf_vorgeschlagen_werden,
    pruefe_messwert,
)


def baue_demo_daten() -> dict:
    # Bereits früher abgelehnte Vorschläge (werden durch rules.py dauerhaft gesperrt)
    abgelehnte_ids = ["demo-popups-blog-01"]

    roh_karten = [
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
                "kostet_geld": True,
                "unumkehrbar": False,
                "oeffentlich_oder_kunde": True,
                "ungetestet": False,
            },
            "diff": {
                "datei": "campaigns/alpenblick-skiurlaub.json",
                "entfernt": [
                    '  "daily_budget_eur": 80,',
                    '  "max_monthly_spend_eur": 2400',
                ],
                "hinzugefuegt": [
                    '  "daily_budget_eur": 140,',
                    '  "max_monthly_spend_eur": 4200,',
                    '  "review_date": "2026-12-19"',
                ],
            },
            "daten_check": pruefe_messwert(11, tage_ausfall=0),
            "nachpruefung_tage": 7,
            "nachpruefung_datum": "19.12.2026",
            "bericht": {
                "quelle": "Google Ads Kampagnenbericht, 28.11. bis 11.12.2026 (gemessen)",
                "schritte": [
                    "08:02 Kampagne 'Skiurlaub Tirol' geladen (14 Tage, 80 EUR Tagesbudget).",
                    "08:03 Auslieferungs-Stopp an 11 von 14 Tagen vor 15:00 Uhr festgestellt, CPA stabil bei 29 EUR (Ziel <= 35 EUR).",
                    "08:04 Durch rules.py geprüft: kostet_geld = true -> Stufe 3 (Klick mit Pflicht-Notiz) erzwungen.",
                ],
                "begruendung_lang": "Die Kampagne verliert nachmittags rund 35 % mögliche Suchanfragen mit stabiler Abschlussquote. Der Vorschlag begrenzt das Risiko über einen harten Deckel von 140 EUR pro Tag und plant automatisch nach 7 Tagen eine Nachprüfung ein.",
            },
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
                "kostet_geld": False,
                "unumkehrbar": False,
                "oeffentlich_oder_kunde": True,
                "ungetestet": False,
            },
            "diff": {
                "datei": "reports/2026-11-alpenblick-summary.md",
                "entfernt": [
                    "- Search Console Klicks (18.-20.11.): 0 (-42 % zum Vormonat)",
                    "- Bewertung: Deutlicher Einbruch in der dritten Novemberwoche.",
                ],
                "hinzugefuegt": [
                    "- Search Console Klicks (18.-20.11.): Daten fehlen (3 Tage API-Ausfall)",
                    "- Bewertung: Monatsvergleich ohne Ausfalltage stabil (+4 %).",
                ],
            },
            "daten_check": pruefe_messwert(None, tage_ausfall=3),
            "nachpruefung_tage": 14,
            "nachpruefung_datum": "26.12.2026",
            "bericht": {
                "quelle": "Google Search Console, GA4, Google Ads, 20 GEO-Prompts, 01.11. bis 30.11.2026 (teilweise lückenhaft)",
                "schritte": [
                    "07:40 Alle vier Datenquellen für Alpenblick Hotel abgerufen.",
                    "07:41 Lücke vom 18. bis 20.11. in Search Console erkannt (HTTP 503 / keine Zeilen). pruefe_messwert() setzt 'Daten fehlen' statt 0.",
                    "07:42 Durch rules.py geprüft: oeffentlich_oder_kunde = true -> Stufe 2 (1 Klick vor Versand).",
                ],
                "begruendung_lang": "Ohne den Fehlende-Daten-Schutz hätte der Bericht einen scheinbaren Klick-Einbruch von 42 % ausgewiesen und unnötige Rückfragen beim Kunden ausgelöst. Bereinigt um die 3 Ausfalltage liegt der Monat leicht im Plus (+4 %).",
            },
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
                "kostet_geld": False,
                "unumkehrbar": False,
                "oeffentlich_oder_kunde": True,
                "ungetestet": False,
            },
            "diff": {
                "datei": "wordpress/bergwerk-skiservice-faq.html",
                "entfernt": [
                    "<!-- Bisher keine maschinenlesbare Angabe zu den Skiservice-Zeiten -->",
                ],
                "hinzugefuegt": [
                    '<section class="faq-service">',
                    "  <h3>Bis wann kann ich Ski zum Service abgeben?</h3>",
                    "  <p>Täglich von 08:00 bis 19:00 Uhr, Abholung ab 08:00 Uhr am Folgetag.</p>",
                    "</section>",
                ],
            },
            "daten_check": pruefe_messwert(3, tage_ausfall=0),
            "nachpruefung_tage": 14,
            "nachpruefung_datum": "26.12.2026",
            "bericht": {
                "quelle": "Wöchentliche GEO-Prompt-Prüfung (4 KI-Assistenten), 10.12.2026 (gemessen)",
                "schritte": [
                    "06:12 Prompt 'Wann hat der Skiservice bei Bergwerk Sport offen?' gegen 4 KI-Systeme geprüft.",
                    "06:13 Drei Systeme nannten die alte Zeit (17 Uhr) aus einem älteren Verzeichnis-Eintrag; aktuelle Website hatte keinen HTML-Text dazu.",
                    "06:14 Durch rules.py geprüft: oeffentlich_oder_kunde = true -> Stufe 2 (1 Klick zur Übergabe an Redaktion).",
                ],
                "begruendung_lang": "Ein kurzer, klar strukturierter FAQ-Abschnitt direkt im HTML der Service-Seite macht die aktuelle Uhrzeit für Suchmaschinen und KI-Antworten zuverlässig auffindbar. Nach 14 Tagen prüft der GEO-Lauf automatisch, ob die neue Zeit übernommen wurde.",
            },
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
                "kostet_geld": False,
                "unumkehrbar": False,
                "oeffentlich_oder_kunde": False,
                "ungetestet": True,
            },
            "observe": {
                "regel_id": "regel-bild-alt-texte-hotel",
                "regel_name": "Bild-Alt-Texte im CMS-Entwurf ergänzen",
                "schatten_urteil": "Hätte ohne Klick (Stufe 1) durchgewunken",
                "uebereinstimmungen": 19,
                "gesamt": 19,
                "schwelle": 20,
                "status_info": bewerte_observe_status(19, 19, schwelle=20),
            },
            "diff": {
                "datei": "cms/alpenblick-winter-galerie-alt.json",
                "entfernt": [
                    '  "zimmer-suite-sued.jpg": ""',
                ],
                "hinzugefuegt": [
                    '  "zimmer-suite-sued.jpg": "Helle Süd-Suite mit Holzbalkon und Blick auf die Tiroler Alpen im Winter"',
                ],
            },
            "daten_check": pruefe_messwert(6, tage_ausfall=0),
            "nachpruefung_tage": 7,
            "nachpruefung_datum": "19.12.2026",
            "bericht": {
                "quelle": "CMS-Mediathek Alpenblick Hotel (Entwurfs-Ordner, 6 Bilder), 12.12.2026",
                "schritte": [
                    "09:10 Sechs neue Zimmerfotos ohne Alt-Text im Entwurfs-Ordner erkannt.",
                    "09:11 Beschreibende Alt-Texte gegen Längen- und Markenregeln geprüft.",
                    "09:12 Regel 'regel-bild-alt-texte-hotel' steht im Observe-Modus (19/19 Übereinstimmungen mit dem Menschen). Schatten-Urteil = Stufe 1, zur Sicherheit noch 1-Klick-Prüfung bis 20/20.",
                ],
                "begruendung_lang": "Neue Automatik-Regeln laufen zuerst im Beobachtungsmodus (Observe Mode) mit. Erst bei 20 von 20 Übereinstimmungen ohne Abweichung schlägt das Cockpit vor, diese Regel auf Stufe 1 (automatisch im Wochenbericht) scharfzuschalten.",
            },
        },
        {
            # Bereits abgelehnt -> wird durch rules.py dauerhaft ausgefiltert
            "id": "demo-popups-blog-01",
            "agent": "Conversion-Agent",
            "mandant": "Alpenblick Hotel",
            "paket": "Retainer Komplett, 2.500 EUR/Mo",
            "titel": "Exit-Intent-Popup auf allen Blogartikeln aktivieren",
            "was_getan": "Vorschlag zur Lead-Steigerung im Blog.",
            "was_freizugeben": "Popup aktivieren.",
            "empfehlung": "freigeben",
            "empfehlung_text": "Wird wegen früherer Ablehnung dauerhaft blockiert.",
            "risiko_faktoren": {
                "kostet_geld": False,
                "unumkehrbar": False,
                "oeffentlich_oder_kunde": True,
                "ungetestet": False,
            },
            "diff": {
                "datei": "wordpress/popup.json",
                "entfernt": ['"enabled": false'],
                "hinzugefuegt": ['"enabled": true'],
            },
            "daten_check": pruefe_messwert(1, tage_ausfall=0),
            "nachpruefung_tage": 14,
            "nachpruefung_datum": "26.12.2026",
        },
    ]

    # Automatische Wiedervorlage: Entscheidung von vor 7 Tagen kommt mit echten Zahlen zurück
    faellige_nachpruefungen = [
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
            "verbessert": True,
        }
    ]

    roh_routine = [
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
                "rueckweg": "Voll umkehrbar. Nur interne Entwurfs-Kommentare, keine Live-Seite verändert.",
            },
            "diff": {
                "datei": "wordpress/drafts/winter-urlaub-tipps.html",
                "entfernt": [
                    '<a href="/winter-spa-2025">Wellness-Angebote ansehen</a>',
                    '<a href="/skiverleih-alt">Direkt zum Skiverleih</a>',
                ],
                "hinzugefuegt": [
                    '<!-- QA-Hinweis: Zielseite /winter-spa-2025 liefert 404 (Vorschlag: /wellness-winter) -->',
                    '<!-- QA-Hinweis: Zielseite /skiverleih-alt liefert 404 (Vorschlag: /skiservice) -->',
                ],
            },
            "risiko_faktoren": {
                "kostet_geld": False,
                "unumkehrbar": False,
                "oeffentlich_oder_kunde": False,
                "ungetestet": False,
            },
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
                "rueckweg": "Reiner Lese- und Archivlauf, verändert keine Kundenseite.",
            },
            "diff": {
                "datei": "archive/geo-prompts-kw50.json",
                "entfernt": [
                    '  "kw50_status": "ausstehend"',
                ],
                "hinzugefuegt": [
                    '  "kw50_status": "abgeschlossen (20/20 Antworten)",',
                    '  "eskaliert_stufe_2": ["geo-faq-bergwerk"]',
                ],
            },
            "risiko_faktoren": {
                "kostet_geld": False,
                "unumkehrbar": False,
                "oeffentlich_oder_kunde": False,
                "ungetestet": False,
            },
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
                "rueckweg": "Voll umkehrbar im Entwurfsstatus, erst nach Redaktions-Freigabe sichtbar.",
            },
            "diff": {
                "datei": "wordpress/media-drafts/bergwerk-alt-texte.json",
                "entfernt": [
                    '  "tourenski-set-2026.jpg": "",',
                    '  "skiservice-werkstatt.jpg": ""',
                ],
                "hinzugefuegt": [
                    '  "tourenski-set-2026.jpg": "Tourenski-Set mit Fellen und Stöcken im Verleih bei Bergwerk Sport",',
                    '  "skiservice-werkstatt.jpg": "Werkstatt-Kantenservice für Alpinski bei Bergwerk Sport"',
                ],
            },
            "risiko_faktoren": {
                "kostet_geld": False,
                "unumkehrbar": False,
                "oeffentlich_oder_kunde": False,
                "ungetestet": False,
            },
        },
    ]

    # Vorbelegtes Protokoll der Vorwoche (damit Kennzahlen sofort nachvollziehbar sind)
    protokoll = [
        {
            "id": "hist-schema-local",
            "mandant": "Alpenblick Hotel",
            "titel": "LocalBusiness-Schema auf Kontaktseite ergänzt",
            "agent": "GEO-Content-Agent",
            "empfehlung": "freigeben",
            "entscheidung": "freigegeben",
            "notiz": "Passt, Adresse stimmt.",
            "live": True,
            "zeitpunkt": "28.11.2026, 09:40",
            "diff_kurz": "+ JSON-LD Öffnungszeiten und Adresse",
            "messwert_vorher": "GEO-Nennungsrate 15 %",
            "messwert_nachher": "GEO-Nennungsrate 25 % (nach 14 Tagen)",
            "messwert_verbessert": True,
            "wiedervorlage": "Abgeschlossen",
            "gesperrt": False,
        },
        {
            "id": "hist-neg-keywords",
            "mandant": "Alpenblick Hotel",
            "titel": "12 irrelevante Suchbegriffe in Google Ads ausgeschlossen",
            "agent": "Ad-Ops-Agent",
            "empfehlung": "freigeben",
            "entscheidung": "freigegeben",
            "notiz": "Gute Streichliste, spart Streuverlust.",
            "live": True,
            "zeitpunkt": "26.11.2026, 11:10",
            "diff_kurz": "+ 12 Negative Keywords (z. B. gratis, jobs)",
            "messwert_vorher": "CPA 38 EUR",
            "messwert_nachher": "CPA 31 EUR (nach 14 Tagen)",
            "messwert_verbessert": True,
            "wiedervorlage": "Abgeschlossen",
            "gesperrt": False,
        },
        {
            "id": "hist-meta-titel",
            "mandant": "Bergwerk Sport",
            "titel": "Meta-Titel der Startseite auf Kurzform umgestellt",
            "agent": "SEO-Agent",
            "empfehlung": "freigeben",
            "entscheidung": "freigegeben",
            "notiz": "Test für 14 Tage.",
            "live": True,
            "zeitpunkt": "25.11.2026, 16:05",
            "diff_kurz": "- alter Titel (68 Zeichen) / + neuer Titel (52 Zeichen)",
            "messwert_vorher": "CTR 4,1 %",
            "messwert_nachher": "CTR 3,9 % (nach 14 Tagen)",
            "messwert_verbessert": False,
            "wiedervorlage": "Abgeschlossen",
            "gesperrt": False,
        },
        {
            "id": "demo-popups-blog-01",
            "mandant": "Alpenblick Hotel",
            "titel": "Exit-Intent-Popup auf allen Blogartikeln aktivieren",
            "agent": "Conversion-Agent",
            "empfehlung": "freigeben",
            "entscheidung": "abgelehnt",
            "notiz": "Passt nicht zur Marke, bitte nicht erneut vorschlagen.",
            "live": False,
            "zeitpunkt": "24.11.2026, 10:20",
            "diff_kurz": "Abgelehnt vor Ausspielung",
            "messwert_vorher": "keine Messung",
            "messwert_nachher": "keine Messung",
            "messwert_verbessert": None,
            "wiedervorlage": "Dauerhaft gesperrt",
            "gesperrt": True,
        },
    ]

    karten = []
    geblockte_wiederholungen = 0
    for fall in roh_karten:
        if not darf_vorgeschlagen_werden(fall["id"], abgelehnte_ids):
            geblockte_wiederholungen += 1
            continue
        risiko = bewerte_risiko(fall["risiko_faktoren"])
        vorpruefung = (
            "validate_only OK · 12h-Cooldown frei · Mandanten-Allowlist OK"
            if fall["id"] == "ads-budget-alpenblick"
            else "Mandanten-Allowlist OK · Staging-Entwurf (kein Live-Schreibzugriff)"
        )
        karten.append({**fall, "risiko": risiko, "vorpruefung": vorpruefung})

    sammelbericht = []
    for item in roh_routine:
        risiko = bewerte_risiko(item["risiko_faktoren"])
        sammelbericht.append({**item, "risiko": risiko})

    return {
        "meta": {
            "titel": "Freigabe-Cockpit",
            "hinweis": "Demo mit erfundenen Mandanten und Zahlen. Erzeugt von generate_data.py, geprüft durch 35 automatische Prüffälle in eval_check.py.",
            "erzeugt_am": "2026-12-13",
            "prueffaelle_anzahl": 35,
            "geblockte_wiederholungen": geblockte_wiederholungen,
        },
        "abgelehnte_ids": abgelehnte_ids,
        "freigabe_karten": karten,
        "faellige_nachpruefungen": faellige_nachpruefungen,
        "wochen_sammelbericht": sammelbericht,
        "protokoll": protokoll,
        "agenten_score": berechne_agenten_score(protokoll),
        "datenmodell_tabellen": [
            {
                "name": "regeln",
                "zweck": "Speichert Werkzeug, vier Risikofelder, Status (observe, aktiv, pausiert_nach_fehler) und Observe-Trefferzähler.",
                "felder": "regel_id, werkzeug, risiko_felder, status, aktive_stufe, observe_treffer, schwelle",
            },
            {
                "name": "vorgaenge",
                "zweck": "Speichert offene und entschiedene Karten inklusive Vorgangs-ID gegen Doppelklicks, Hash und optionaler Auflage.",
                "felder": "vorgangs_id, mandant_id, regel_id, stufe, schatten_urteil, entscheidung, auflage, freigegeben_von, fassung_hash",
            },
            {
                "name": "nachpruefungen",
                "zweck": "Steuert den Outer Loop nach 24 Stunden, 7 oder 14 Tagen mit klarem Vorher-Nachher-Vergleich je KPI.",
                "felder": "vorgangs_id, faellig_am, kpi_name, wert_vorher, wert_nachher, ergebnis",
            },
            {
                "name": "vorfaelle_evals",
                "zweck": "Hält jeden echten Fehler, Revert oder jede Ablehnung dauerhaft als neuen automatischen Prüffall fest.",
                "felder": "vorfall_id, regel_id, ursache, erwartete_stufe, erstellt_am",
            },
        ],
    }


def main() -> None:
    basis = Path(__file__).parent
    ausgabe_pfad = basis / "data" / "cockpit.json"
    fallback_js = basis / "data" / "cockpit-data.js"
    ausgabe_pfad.parent.mkdir(parents=True, exist_ok=True)
    daten = baue_demo_daten()
    json_text = json.dumps(daten, ensure_ascii=False, indent=2) + "\n"
    ausgabe_pfad.write_text(json_text, encoding="utf-8")
    fallback_js.write_text(
        "// Automatisch erzeugt von generate_data.py (Fallback für lokales file://-Öffnen)\n"
        f"window.COCKPIT_DATA = {json_text.strip()};\n",
        encoding="utf-8",
    )
    print(
        f"OK: {ausgabe_pfad} + cockpit-data.js geschrieben "
        f"({len(daten['freigabe_karten'])} Freigabe-Karten, "
        f"{len(daten['faellige_nachpruefungen'])} Nachprüfung fällig, "
        f"{len(daten['wochen_sammelbericht'])} Sammelbericht-Einträge, "
        f"{daten['meta']['geblockte_wiederholungen']} geblockte Wiederholung)."
    )


if __name__ == "__main__":
    main()
