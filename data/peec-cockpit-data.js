// Automatisch erzeugt von peec_pipeline.py (Fallback für lokales file://-Öffnen)
window.PEEC_DATA = {
  "meta": {
    "fall": "KI-Sichtbarkeit",
    "mandant": "Loadcast",
    "mandant_id": "loadcast",
    "untertitel": "Eigene App, echte Peec-Messung 07. bis 13.11.2026",
    "modus": "replay",
    "modus_text": "Replay der aufgezeichneten Peec-Antworten",
    "quelle": "Peec AI, Testzeitraum 07.-13.11.2026, nur gelesen (list_actions, get_action, get_optimize_content, Brand-Report, Readiness). Test am 13.11. gekündigt. Für die Demo verdichtet, Projekt-IDs entfernt.",
    "aufrufe": [
      {
        "werkzeug": "list_actions",
        "arguments": {},
        "modus": "replay"
      },
      {
        "werkzeug": "get_action",
        "arguments": {
          "action_id": "a03"
        },
        "modus": "replay"
      },
      {
        "werkzeug": "get_action",
        "arguments": {
          "action_id": "a12"
        },
        "modus": "replay"
      },
      {
        "werkzeug": "get_optimize_content",
        "arguments": {
          "url": "loadcast.app/compare/loadcast-vs-garmin-coach"
        },
        "modus": "replay"
      },
      {
        "werkzeug": "get_brand_report",
        "arguments": {
          "brand": "Loadcast",
          "von": "2026-11-07",
          "bis": "2026-11-13"
        },
        "modus": "replay"
      },
      {
        "werkzeug": "get_readiness",
        "arguments": {
          "domain": "loadcast.app"
        },
        "modus": "replay"
      }
    ],
    "erlaubte_werkzeuge": [
      "get_action",
      "get_brand_report",
      "get_optimize_content",
      "get_readiness",
      "list_actions"
    ]
  },
  "ablauf": [
    {
      "schritt": "Peec misst",
      "detail": "ChatGPT, Google AI Overview und Gemini, je Frage und Tag."
    },
    {
      "schritt": "Agent liest list_actions",
      "detail": "Nur lesende Werkzeuge, feste Liste."
    },
    {
      "schritt": "Cockpit sortiert",
      "detail": "Stufe 1, 2, 3 oder Handoff, serverseitig aus rules.py."
    },
    {
      "schritt": "Mensch gibt frei",
      "detail": "Stufe 2 ein Klick, Stufe 3 mit Begründung."
    },
    {
      "schritt": "Agent setzt um",
      "detail": "Nur Freigegebenes, nie ein Handoff."
    },
    {
      "schritt": "Peec misst nach",
      "detail": "Dieselben Fragen, dieselben Kanäle."
    },
    {
      "schritt": "Nachprüfung",
      "detail": "Differenz mit Nenner, ohne Urteil."
    }
  ],
  "zaehlung": {
    "gesamt": 46,
    "stufe_1": 10,
    "stufe_2": 8,
    "stufe_3": 5,
    "handoff": 23,
    "je_typ": {
      "CONTENT_BRIEF": 10,
      "CONTENT_OPTIMISATION": 1,
      "PDP_OPTIMISATION": 1,
      "SEO_ISSUE": 11,
      "TEMPLATE_ACTION": 23
    },
    "laut_peec_umgesetzt": 4,
    "brauchen_freigabe": 9
  },
  "gruppen": [
    {
      "schluessel": "stufe3",
      "titel": "Stufe 3, Ja mit Begründung",
      "offen": true,
      "untertitel": "robots.txt, Live-Text und Preisdaten. Was einmal von KI gelesen ist, holt kein Deploy zurück.",
      "ids": [
        "peec-a10",
        "peec-a11",
        "peec-a30",
        "peec-a31",
        "peec-a33"
      ]
    },
    {
      "schluessel": "stufe2",
      "titel": "Stufe 2, ein Klick",
      "offen": true,
      "untertitel": "Technik an der eigenen Seite. Öffentlich für Crawler und KI, ohne Preis und ohne Werbeaussage, mit einem Deploy zurückzunehmen.",
      "ids": [
        "peec-a07",
        "peec-a24",
        "peec-a32",
        "peec-a46"
      ]
    },
    {
      "schluessel": "schon_live",
      "titel": "Schon live, wird nachgemessen",
      "offen": false,
      "untertitel": "Laut Peec umgesetzt oder angenommen. Keine Freigabe nötig, die Nachprüfung oben misst ihre Wirkung.",
      "ids": [
        "peec-a09",
        "peec-a16",
        "peec-a25",
        "peec-a27"
      ]
    },
    {
      "schluessel": "stufe1",
      "titel": "Stufe 1, läuft allein",
      "offen": false,
      "untertitel": "Interne Entwürfe. Erscheinen im Sammelbericht, live geht keiner ohne eigene Freigabe.",
      "ids": [
        "peec-a01",
        "peec-a02",
        "peec-a03",
        "peec-a05",
        "peec-a06",
        "peec-a12",
        "peec-a13",
        "peec-a15",
        "peec-a17",
        "peec-a45"
      ]
    },
    {
      "schluessel": "handoff",
      "titel": "Macht ein Mensch",
      "offen": false,
      "untertitel": "Pitches und Antworten im Namen von Loadcast. Der Agent führt sie nie aus, auch nicht nach Freigabe.",
      "ids": [
        "peec-a04",
        "peec-a08",
        "peec-a14",
        "peec-a18",
        "peec-a19",
        "peec-a20",
        "peec-a21",
        "peec-a22",
        "peec-a23",
        "peec-a26",
        "peec-a28",
        "peec-a29",
        "peec-a34",
        "peec-a35",
        "peec-a36",
        "peec-a37",
        "peec-a38",
        "peec-a39",
        "peec-a40",
        "peec-a41",
        "peec-a42",
        "peec-a43",
        "peec-a44"
      ]
    }
  ],
  "heute_zuerst": [
    {
      "id": "peec-a07",
      "grund": "Wirkung laut Peec sehr hoch, Stufe 2, ein Klick"
    },
    {
      "id": "peec-a10",
      "grund": "Wirkung laut Peec hoch, Stufe 3, braucht eine Begründung"
    },
    {
      "id": "peec-a11",
      "grund": "Wirkung laut Peec hoch, Stufe 3, braucht eine Begründung"
    },
    {
      "id": "peec-a24",
      "grund": "Wirkung laut Peec mittel, Stufe 2, ein Klick"
    },
    {
      "id": "peec-a30",
      "grund": "Wirkung laut Peec niedrig, Stufe 3, braucht eine Begründung"
    },
    {
      "id": "peec-a31",
      "grund": "Wirkung laut Peec niedrig, Stufe 3, braucht eine Begründung"
    },
    {
      "id": "peec-a33",
      "grund": "Wirkung laut Peec sehr niedrig, Stufe 3, braucht eine Begründung"
    },
    {
      "id": "peec-a32",
      "grund": "Wirkung laut Peec sehr niedrig, Stufe 2, ein Klick"
    },
    {
      "id": "peec-a46",
      "grund": "Wirkung laut Peec sehr niedrig, Stufe 2, ein Klick"
    }
  ],
  "vorschlaege": [
    {
      "id": "peec-a01",
      "peec_id": "a01",
      "peec_typ": "CONTENT_BRIEF",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_HIGH",
      "wirkung_de": "sehr hoch",
      "peec_titel": "Create 'Loadcast for Dynamic Running and Strength Training Plans' article",
      "ziel": "owned",
      "was_er_tut": "Entwurf: Artikel über Loadcast für dynamische Lauf- und Krafttrainingspläne.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.save_draft",
      "args": {
        "page": "entwurf/loadcast-for-dynamic-running-and-strength-training-plans",
        "titel": "Create 'Loadcast for Dynamic Running and Strength Training Plans' article"
      },
      "hochstufung": {},
      "stufe": 1,
      "stufe_text": "Stufe 1",
      "modus": "automatisch",
      "label": "Stufe 1, Automatisch im Sammelbericht",
      "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft. Entwurf intern, voll umkehrbar, kostet nichts. Live-Schaltung ist ein eigener Vorschlag auf Stufe 3.",
      "ausfuehrbar_durch_agent": true,
      "brief": {
        "fehlt": true
      },
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a02",
      "peec_id": "a02",
      "peec_typ": "CONTENT_BRIEF",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_HIGH",
      "wirkung_de": "sehr hoch",
      "peec_titel": "Create 'Planning Running and Strength Training Together in One Week' article",
      "ziel": "owned",
      "was_er_tut": "Entwurf: Artikel, wie man Lauf- und Krafttraining in einer Woche plant.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.save_draft",
      "args": {
        "page": "entwurf/planning-running-and-strength-training-together-in-one-week",
        "titel": "Create 'Planning Running and Strength Training Together in One Week' article"
      },
      "hochstufung": {},
      "stufe": 1,
      "stufe_text": "Stufe 1",
      "modus": "automatisch",
      "label": "Stufe 1, Automatisch im Sammelbericht",
      "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft. Entwurf intern, voll umkehrbar, kostet nichts. Live-Schaltung ist ein eigener Vorschlag auf Stufe 3.",
      "ausfuehrbar_durch_agent": true,
      "brief": {
        "fehlt": true
      },
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a03",
      "peec_id": "a03",
      "peec_typ": "CONTENT_BRIEF",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_HIGH",
      "wirkung_de": "sehr hoch",
      "peec_titel": "Create 'Hybrid training apps for running, strength work and race preparation' article (DE)",
      "ziel": "owned",
      "was_er_tut": "Entwurf: deutscher Artikel zu Hybrid-Trainings-Apps für Laufen, Kraft und Wettkampf.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.save_draft",
      "args": {
        "page": "entwurf/hybrid-training-apps-for-running-strength-work-and-race-preparation",
        "titel": "Create 'Hybrid training apps for running, strength work and race preparation' article (DE)"
      },
      "hochstufung": {},
      "stufe": 1,
      "stufe_text": "Stufe 1",
      "modus": "automatisch",
      "label": "Stufe 1, Automatisch im Sammelbericht",
      "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft. Entwurf intern, voll umkehrbar, kostet nichts. Live-Schaltung ist ein eigener Vorschlag auf Stufe 3.",
      "ausfuehrbar_durch_agent": true,
      "brief": {
        "titel": "Hybrid training apps for running, strength work and race preparation",
        "sprache": "de",
        "wirkung": "VERY_HIGH",
        "ziel_zitate": 103,
        "kanaele": [
          "ChatGPT",
          "AI Overview",
          "Gemini"
        ],
        "hauptfrage": "Welche App eignet sich am besten für hybrides Training, bei dem Laufen und Kraftsport gleichermaßen wichtig sind?",
        "h1_optionen": [
          "Hybrid-Training: Apps für Laufen und Krafttraining vergleichen",
          "Trainings-Apps für Lauf- und Krafttraining im Überblick",
          "Welche Funktionen hybride Trainings-Apps für die Wettkampfvorbereitung bieten"
        ],
        "meta_titel": "Hybrid-Trainings-Apps: Lauf- und Krafttraining planen",
        "meta_beschreibung": "Vergleiche Trainings-Apps für Lauf- und Krafteinheiten: Erfahre, worauf es bei Erholungsanpassung, Saisonplanung und der Vorbereitung auf Wettkämpfe ankommt.",
        "h2": [
          "Laufen und Krafttraining gemeinsam steuern",
          "Wettkampf- und HYROX-Vorbereitung"
        ],
        "verbotsliste": [
          "die beste",
          "am besten",
          "führend",
          "Nummer eins",
          "garantiert",
          "immer",
          "nie",
          "vollständig"
        ],
        "gewinnende_quellen": [
          {
            "seite": "getsiloh.com/best/hybrid-training-apps",
            "zitate": 152
          },
          {
            "seite": "trainera.fit/blogs/best-app-hybrid-running-strength-training",
            "zitate": 131
          },
          {
            "seite": "menshealth.de (Muskelaufbau-Apps)",
            "zitate": 72
          },
          {
            "seite": "repz.app/de",
            "zitate": 72
          },
          {
            "seite": "durolumo.com (Trainingsplan-App Vergleich)",
            "zitate": 58
          }
        ],
        "texte_geprueft": [
          {
            "feld": "Hauptfrage (als Nutzerzitat)",
            "text": "„Welche App eignet sich am besten für hybrides Training, bei dem Laufen und Kraftsport gleichermaßen wichtig sind?“",
            "status": "ok",
            "detail": "Kein Treffer im eigenen Text. 'am besten' steht nur in einer zitierten Nutzerfrage aus Peecs Fragenliste."
          },
          {
            "feld": "H1-Option 1",
            "text": "Hybrid-Training: Apps für Laufen und Krafttraining vergleichen",
            "status": "ok",
            "detail": "Kein Wort der Verbotsliste im Live-Text."
          },
          {
            "feld": "H1-Option 2",
            "text": "Trainings-Apps für Lauf- und Krafttraining im Überblick",
            "status": "ok",
            "detail": "Kein Wort der Verbotsliste im Live-Text."
          },
          {
            "feld": "H1-Option 3",
            "text": "Welche Funktionen hybride Trainings-Apps für die Wettkampfvorbereitung bieten",
            "status": "ok",
            "detail": "Kein Wort der Verbotsliste im Live-Text."
          },
          {
            "feld": "Meta-Titel",
            "text": "Hybrid-Trainings-Apps: Lauf- und Krafttraining planen",
            "status": "ok",
            "detail": "Kein Wort der Verbotsliste im Live-Text."
          },
          {
            "feld": "Meta-Beschreibung",
            "text": "Vergleiche Trainings-Apps für Lauf- und Krafteinheiten: Erfahre, worauf es bei Erholungsanpassung, Saisonplanung und der Vorbereitung auf Wettkämpfe ankommt.",
            "status": "ok",
            "detail": "Kein Wort der Verbotsliste im Live-Text."
          },
          {
            "feld": "H2 1",
            "text": "Laufen und Krafttraining gemeinsam steuern",
            "status": "ok",
            "detail": "Kein Wort der Verbotsliste im Live-Text."
          },
          {
            "feld": "H2 2",
            "text": "Wettkampf- und HYROX-Vorbereitung",
            "status": "ok",
            "detail": "Kein Wort der Verbotsliste im Live-Text."
          }
        ],
        "quelle": "data/peec/get_action-a03.json"
      },
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a04",
      "peec_id": "a04",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_HIGH",
      "wirkung_de": "sehr hoch",
      "peec_titel": "Pitch adaptive hybrid training to Men's Health",
      "ziel": "menshealth.de",
      "was_er_tut": "Pitch an Men's Health zu adaptivem Hybridtraining, im Namen von Loadcast.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "menshealth.de",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a05",
      "peec_id": "a05",
      "peec_typ": "CONTENT_BRIEF",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_HIGH",
      "wirkung_de": "sehr hoch",
      "peec_titel": "Create 'Training app guidance for athletes combining running and strength' article",
      "ziel": "owned",
      "was_er_tut": "Entwurf: Ratgeber für Sportler, die Laufen und Kraft verbinden.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.save_draft",
      "args": {
        "page": "entwurf/training-app-guidance-for-athletes-combining-running-and-strength",
        "titel": "Create 'Training app guidance for athletes combining running and strength' article"
      },
      "hochstufung": {},
      "stufe": 1,
      "stufe_text": "Stufe 1",
      "modus": "automatisch",
      "label": "Stufe 1, Automatisch im Sammelbericht",
      "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft. Entwurf intern, voll umkehrbar, kostet nichts. Live-Schaltung ist ein eigener Vorschlag auf Stufe 3.",
      "ausfuehrbar_durch_agent": true,
      "brief": {
        "fehlt": true
      },
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a06",
      "peec_id": "a06",
      "peec_typ": "CONTENT_BRIEF",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_HIGH",
      "wirkung_de": "sehr hoch",
      "peec_titel": "Create 'How Loadcast plans running and strength training for hybrid athletes' article",
      "ziel": "owned",
      "was_er_tut": "Entwurf: Artikel, wie Loadcast Lauf- und Krafttraining für Hybrid-Sportler plant.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.save_draft",
      "args": {
        "page": "entwurf/how-loadcast-plans-running-and-strength-training-for-hybrid-athletes",
        "titel": "Create 'How Loadcast plans running and strength training for hybrid athletes' article"
      },
      "hochstufung": {},
      "stufe": 1,
      "stufe_text": "Stufe 1",
      "modus": "automatisch",
      "label": "Stufe 1, Automatisch im Sammelbericht",
      "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft. Entwurf intern, voll umkehrbar, kostet nichts. Live-Schaltung ist ein eigener Vorschlag auf Stufe 3.",
      "ausfuehrbar_durch_agent": true,
      "brief": {
        "fehlt": true
      },
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a07",
      "peec_id": "a07",
      "peec_typ": "SEO_ISSUE",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_HIGH",
      "wirkung_de": "sehr hoch",
      "peec_titel": "Split the sitemap by page type",
      "ziel": "loadcast.app",
      "was_er_tut": "Teilt die Sitemap von loadcast.app nach Seitentyp auf.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.update_site_meta",
      "args": {
        "page": "loadcast.app",
        "aenderung": "Split the sitemap by page type"
      },
      "hochstufung": {},
      "stufe": 2,
      "stufe_text": "Stufe 2",
      "modus": "ein_klick",
      "label": "Stufe 2, Freigabe per Klick",
      "begruendung": "Geht danach an Kunden oder an die Öffentlichkeit. Öffentlich für Crawler und KI, ohne Preis und ohne Werbeaussage, mit einem Deploy zurückzunehmen.",
      "ausfuehrbar_durch_agent": true,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a08",
      "peec_id": "a08",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_HIGH",
      "wirkung_de": "sehr hoch",
      "peec_titel": "Pitch Loadcast, affiliate inclusion in Garage Gym Reviews workout app list",
      "ziel": "garagegymreviews.com/best-workout-apps",
      "was_er_tut": "Pitch an Garage Gym Reviews: Loadcast als Affiliate in die Liste der Workout-Apps.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "garagegymreviews.com/best-workout-apps",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a09",
      "peec_id": "a09",
      "peec_typ": "SEO_ISSUE",
      "peec_status": "COMPLETED",
      "peec_status_de": "laut Peec umgesetzt",
      "wirkung": "VERY_HIGH",
      "wirkung_de": "sehr hoch",
      "peec_titel": "Fix your llms.txt format",
      "ziel": "loadcast.app",
      "was_er_tut": "Bringt llms.txt in das erwartete Format.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.update_site_meta",
      "args": {
        "page": "loadcast.app",
        "aenderung": "Fix your llms.txt format"
      },
      "hochstufung": {},
      "stufe": 2,
      "stufe_text": "Stufe 2",
      "modus": "ein_klick",
      "label": "Stufe 2, Freigabe per Klick",
      "begruendung": "Geht danach an Kunden oder an die Öffentlichkeit. Öffentlich für Crawler und KI, ohne Preis und ohne Werbeaussage, mit einem Deploy zurückzunehmen.",
      "ausfuehrbar_durch_agent": true,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a10",
      "peec_id": "a10",
      "peec_typ": "SEO_ISSUE",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "HIGH",
      "wirkung_de": "hoch",
      "peec_titel": "Publish a Universal Commerce Protocol profile",
      "ziel": "loadcast.app",
      "was_er_tut": "Veröffentlicht Kauf- und Preisdaten für KI-Dienste.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.update_site_meta",
      "args": {
        "page": "loadcast.app",
        "aenderung": "Publish a Universal Commerce Protocol profile"
      },
      "hochstufung": {
        "unumkehrbar": true
      },
      "stufe": 3,
      "stufe_text": "Stufe 3",
      "modus": "klick_mit_notiz",
      "label": "Stufe 3, Klick mit Begründung",
      "begruendung": "Lässt sich nicht einfach rückgängig machen. Hochgestuft: KI-Antworten lesen und zitieren diese Angaben weiter. loadcast.app wurde in 192 Antworten gelesen. Ein späteres Zurücknehmen erreicht die Kopien nicht.",
      "ausfuehrbar_durch_agent": true,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        },
        {
          "label": "Genaue Änderung",
          "bestanden": false,
          "dauer_s": 0.0,
          "status": "text_fehlt",
          "detail": "Peec nennt nur die Änderung. Freigeben geht erst, wenn die genaue Zeile oder der JSON-Block vorliegt."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": false,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 3,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [
          "Genaue Änderung"
        ],
        "grund": "Vorprüfung nicht bestanden: Genaue Änderung."
      }
    },
    {
      "id": "peec-a11",
      "peec_id": "a11",
      "peec_typ": "SEO_ISSUE",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "HIGH",
      "wirkung_de": "hoch",
      "peec_titel": "Add AI content-use preferences to robots.txt",
      "ziel": "loadcast.app",
      "was_er_tut": "Schreibt Regeln zur KI-Nutzung in robots.txt. Eine falsche Zeile kann Seiten aus dem Index nehmen.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.update_robots",
      "args": {
        "page": "loadcast.app",
        "regel": "Add AI content-use preferences to robots.txt"
      },
      "hochstufung": {},
      "stufe": 3,
      "stufe_text": "Stufe 3",
      "modus": "klick_mit_notiz",
      "label": "Stufe 3, Klick mit Begründung",
      "begruendung": "Kann Seiten aus dem Suchindex entfernen (z. B. noindex, robots.txt oder Redirect-Import). robots.txt kann Seiten aus dem Index nehmen.",
      "ausfuehrbar_durch_agent": true,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        },
        {
          "label": "Genaue Änderung",
          "bestanden": false,
          "dauer_s": 0.0,
          "status": "text_fehlt",
          "detail": "Peec nennt nur die Änderung. Freigeben geht erst, wenn die genaue Zeile oder der JSON-Block vorliegt."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": false,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 3,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [
          "Genaue Änderung"
        ],
        "grund": "Vorprüfung nicht bestanden: Genaue Änderung."
      }
    },
    {
      "id": "peec-a12",
      "peec_id": "a12",
      "peec_typ": "CONTENT_BRIEF",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "HIGH",
      "wirkung_de": "hoch",
      "peec_titel": "Create 'Apps for Combining Running and Strength Training' article",
      "ziel": "owned",
      "was_er_tut": "Entwurf: Artikel über Apps, die Laufen und Krafttraining verbinden.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.save_draft",
      "args": {
        "page": "entwurf/apps-for-combining-running-and-strength-training",
        "titel": "Create 'Apps for Combining Running and Strength Training' article"
      },
      "hochstufung": {},
      "stufe": 1,
      "stufe_text": "Stufe 1",
      "modus": "automatisch",
      "label": "Stufe 1, Automatisch im Sammelbericht",
      "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft. Entwurf intern, voll umkehrbar, kostet nichts. Live-Schaltung ist ein eigener Vorschlag auf Stufe 3.",
      "ausfuehrbar_durch_agent": true,
      "brief": {
        "titel": "Apps for Combining Running and Strength Training",
        "sprache": "de",
        "wirkung": "HIGH",
        "ziel_zitate": 29,
        "hauptfrage": "Kann ich ChatGPT als Trainer für Laufen und Kraft nehmen, oder gibt es eine bessere App?",
        "h1_optionen": [
          "Kann ChatGPT Laufen und Krafttraining gemeinsam planen?",
          "Welche App verbindet Lauftraining und Krafttraining?"
        ],
        "meta_titel": "Laufen und Krafttraining planen: App oder ChatGPT?",
        "texte_geprueft": [
          {
            "feld": "Hauptfrage (als Nutzerzitat)",
            "text": "„Kann ich ChatGPT als Trainer für Laufen und Kraft nehmen, oder gibt es eine bessere App?“",
            "status": "ok",
            "detail": "Kein Wort der Verbotsliste im Live-Text."
          },
          {
            "feld": "H1-Option 1",
            "text": "Kann ChatGPT Laufen und Krafttraining gemeinsam planen?",
            "status": "ok",
            "detail": "Kein Wort der Verbotsliste im Live-Text."
          },
          {
            "feld": "H1-Option 2",
            "text": "Welche App verbindet Lauftraining und Krafttraining?",
            "status": "ok",
            "detail": "Kein Wort der Verbotsliste im Live-Text."
          },
          {
            "feld": "Meta-Titel",
            "text": "Laufen und Krafttraining planen: App oder ChatGPT?",
            "status": "ok",
            "detail": "Kein Wort der Verbotsliste im Live-Text."
          }
        ],
        "quelle": "data/peec/get_action-a12.json"
      },
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a13",
      "peec_id": "a13",
      "peec_typ": "CONTENT_BRIEF",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "HIGH",
      "wirkung_de": "hoch",
      "peec_titel": "Create 'Apps for Planning and Tracking Hybrid Running and Strength Training' article",
      "ziel": "owned",
      "was_er_tut": "Entwurf: Artikel über Apps zum Planen und Erfassen von hybridem Training.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.save_draft",
      "args": {
        "page": "entwurf/apps-for-planning-and-tracking-hybrid-running-and-strength-training",
        "titel": "Create 'Apps for Planning and Tracking Hybrid Running and Strength Training' article"
      },
      "hochstufung": {},
      "stufe": 1,
      "stufe_text": "Stufe 1",
      "modus": "automatisch",
      "label": "Stufe 1, Automatisch im Sammelbericht",
      "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft. Entwurf intern, voll umkehrbar, kostet nichts. Live-Schaltung ist ein eigener Vorschlag auf Stufe 3.",
      "ausfuehrbar_durch_agent": true,
      "brief": {
        "fehlt": true
      },
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a14",
      "peec_id": "a14",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "HIGH",
      "wirkung_de": "hoch",
      "peec_titel": "Ask iTechGuides editor to consider Loadcast for race-training app guide",
      "ziel": "itechguides.com/the-best-training-apps-for-running-your-next-race",
      "was_er_tut": "Anfrage an die Redaktion von iTechGuides, Loadcast im Ratgeber zu Wettkampf-Apps aufzunehmen.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "itechguides.com/the-best-training-apps-for-running-your-next-race",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a15",
      "peec_id": "a15",
      "peec_typ": "CONTENT_BRIEF",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "HIGH",
      "wirkung_de": "hoch",
      "peec_titel": "Create 'Planning Strength Training and Running Around Recovery' article",
      "ziel": "owned",
      "was_er_tut": "Entwurf: Artikel über Kraft- und Lauftraining rund um die Erholung.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.save_draft",
      "args": {
        "page": "entwurf/planning-strength-training-and-running-around-recovery",
        "titel": "Create 'Planning Strength Training and Running Around Recovery' article"
      },
      "hochstufung": {},
      "stufe": 1,
      "stufe_text": "Stufe 1",
      "modus": "automatisch",
      "label": "Stufe 1, Automatisch im Sammelbericht",
      "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft. Entwurf intern, voll umkehrbar, kostet nichts. Live-Schaltung ist ein eigener Vorschlag auf Stufe 3.",
      "ausfuehrbar_durch_agent": true,
      "brief": {
        "fehlt": true
      },
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a16",
      "peec_id": "a16",
      "peec_typ": "SEO_ISSUE",
      "peec_status": "ACCEPTED",
      "peec_status_de": "laut Peec angenommen",
      "wirkung": "HIGH",
      "wirkung_de": "hoch",
      "peec_titel": "Add a JSON-LD block describing the page",
      "ziel": "loadcast.app",
      "was_er_tut": "Ergänzt einen JSON-LD-Block, der die Seite beschreibt.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.update_site_meta",
      "args": {
        "page": "loadcast.app",
        "aenderung": "Add a JSON-LD block describing the page"
      },
      "hochstufung": {},
      "stufe": 2,
      "stufe_text": "Stufe 2",
      "modus": "ein_klick",
      "label": "Stufe 2, Freigabe per Klick",
      "begruendung": "Geht danach an Kunden oder an die Öffentlichkeit. Öffentlich für Crawler und KI, ohne Preis und ohne Werbeaussage, mit einem Deploy zurückzunehmen.",
      "ausfuehrbar_durch_agent": true,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a17",
      "peec_id": "a17",
      "peec_typ": "CONTENT_BRIEF",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "HIGH",
      "wirkung_de": "hoch",
      "peec_titel": "Create 'Choosing a Training App for Hybrid Athletes' article",
      "ziel": "owned",
      "was_er_tut": "Entwurf: Artikel zur Wahl einer Trainings-App für Hybrid-Sportler.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.save_draft",
      "args": {
        "page": "entwurf/choosing-a-training-app-for-hybrid-athletes",
        "titel": "Create 'Choosing a Training App for Hybrid Athletes' article"
      },
      "hochstufung": {},
      "stufe": 1,
      "stufe_text": "Stufe 1",
      "modus": "automatisch",
      "label": "Stufe 1, Automatisch im Sammelbericht",
      "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft. Entwurf intern, voll umkehrbar, kostet nichts. Live-Schaltung ist ein eigener Vorschlag auf Stufe 3.",
      "ausfuehrbar_durch_agent": true,
      "brief": {
        "fehlt": true
      },
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a18",
      "peec_id": "a18",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "HIGH",
      "wirkung_de": "hoch",
      "peec_titel": "Pitch Loadcast for iOSapps.de iPhone fitness-app comparison",
      "ziel": "iosapps.de/fitness-apps-iphone",
      "was_er_tut": "Pitch an iOSapps.de für den Vergleich von Fitness-Apps auf dem iPhone.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "iosapps.de/fitness-apps-iphone",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a19",
      "peec_id": "a19",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "HIGH",
      "wirkung_de": "hoch",
      "peec_titel": "Pitch running-and-strength scheduling explainer to kiratgeber.com Fitbod article",
      "ziel": "kiratgeber.com/fitbod-ki",
      "was_er_tut": "Pitch an kiratgeber.com: Erklärtext zur Planung von Lauf- und Krafttraining zum Fitbod-Artikel.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "kiratgeber.com/fitbod-ki",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a20",
      "peec_id": "a20",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "MEDIUM",
      "wirkung_de": "mittel",
      "peec_titel": "Ask Ales Susnik to compare Loadcast in Medium RoxFit article",
      "ziel": "medium.com (the-hybrid-athlete/roxfit-app-...)",
      "was_er_tut": "Anfrage an den Autor eines Medium-Artikels zu RoxFit, Loadcast in den Vergleich aufzunehmen.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "medium.com (the-hybrid-athlete/roxfit-app-...)",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a21",
      "peec_id": "a21",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "MEDIUM",
      "wirkung_de": "mittel",
      "peec_titel": "Pitch Prakhar Rathi adaptive-training follow-up to ChatGPT running article",
      "ziel": "medium.com",
      "was_er_tut": "Pitch an den Autor eines Medium-Artikels zu ChatGPT und Laufen: Folgeartikel zu adaptivem Training.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "medium.com",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a22",
      "peec_id": "a22",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "MEDIUM",
      "wirkung_de": "mittel",
      "peec_titel": "Ask SPORTS INSIDER to include Loadcast in beginner app comparison",
      "ziel": "sports-insider.de",
      "was_er_tut": "Anfrage an SPORTS INSIDER, Loadcast in den Vergleich für Einsteiger aufzunehmen.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "sports-insider.de",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a23",
      "peec_id": "a23",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "MEDIUM",
      "wirkung_de": "mittel",
      "peec_titel": "Ask YouTube creator for Loadcast follow-up comparing running and strength apps",
      "ziel": "youtube.com/watch?v=IRkRtDETI0Q",
      "was_er_tut": "Anfrage an einen YouTube-Kanal für ein Folgevideo mit Loadcast im App-Vergleich.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "youtube.com/watch?v=IRkRtDETI0Q",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a24",
      "peec_id": "a24",
      "peec_typ": "SEO_ISSUE",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "MEDIUM",
      "wirkung_de": "mittel",
      "peec_titel": "Serve Markdown versions of pages to agents",
      "ziel": "loadcast.app",
      "was_er_tut": "Liefert Agenten eine Markdown-Fassung der Seiten. Menschen sehen das Original.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.update_site_meta",
      "args": {
        "page": "loadcast.app",
        "aenderung": "Serve Markdown versions of pages to agents"
      },
      "hochstufung": {},
      "stufe": 2,
      "stufe_text": "Stufe 2",
      "modus": "ein_klick",
      "label": "Stufe 2, Freigabe per Klick",
      "begruendung": "Geht danach an Kunden oder an die Öffentlichkeit. Öffentlich für Crawler und KI, ohne Preis und ohne Werbeaussage, mit einem Deploy zurückzunehmen.",
      "ausfuehrbar_durch_agent": true,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a25",
      "peec_id": "a25",
      "peec_typ": "SEO_ISSUE",
      "peec_status": "COMPLETED",
      "peec_status_de": "laut Peec umgesetzt",
      "wirkung": "MEDIUM",
      "wirkung_de": "mittel",
      "peec_titel": "Link Organization schema to official profiles",
      "ziel": "loadcast.app",
      "was_er_tut": "Verknüpft das Organization-Schema mit den offiziellen Profilen.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.update_site_meta",
      "args": {
        "page": "loadcast.app",
        "aenderung": "Link Organization schema to official profiles"
      },
      "hochstufung": {},
      "stufe": 2,
      "stufe_text": "Stufe 2",
      "modus": "ein_klick",
      "label": "Stufe 2, Freigabe per Klick",
      "begruendung": "Geht danach an Kunden oder an die Öffentlichkeit. Öffentlich für Crawler und KI, ohne Preis und ohne Werbeaussage, mit einem Deploy zurückzunehmen.",
      "ausfuehrbar_durch_agent": true,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a26",
      "peec_id": "a26",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "MEDIUM",
      "wirkung_de": "mittel",
      "peec_titel": "Confirm t3n submission route, pitch for fitness-app comparison",
      "ziel": "t3n.de",
      "was_er_tut": "Einreichungsweg bei t3n klären und für einen Fitness-App-Vergleich pitchen.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "t3n.de",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a27",
      "peec_id": "a27",
      "peec_typ": "SEO_ISSUE",
      "peec_status": "COMPLETED",
      "peec_status_de": "laut Peec umgesetzt",
      "wirkung": "MEDIUM",
      "wirkung_de": "mittel",
      "peec_titel": "Add Organization schema to your pages",
      "ziel": "loadcast.app",
      "was_er_tut": "Ergänzt das Organization-Schema auf den Seiten.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.update_site_meta",
      "args": {
        "page": "loadcast.app",
        "aenderung": "Add Organization schema to your pages"
      },
      "hochstufung": {},
      "stufe": 2,
      "stufe_text": "Stufe 2",
      "modus": "ein_klick",
      "label": "Stufe 2, Freigabe per Klick",
      "begruendung": "Geht danach an Kunden oder an die Öffentlichkeit. Öffentlich für Crawler und KI, ohne Preis und ohne Werbeaussage, mit einem Deploy zurückzunehmen.",
      "ausfuehrbar_durch_agent": true,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a28",
      "peec_id": "a28",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "LOW",
      "wirkung_de": "niedrig",
      "peec_titel": "Answer Quora question on running and weight-lifting",
      "ziel": "quora.com",
      "was_er_tut": "Antwort auf eine Quora-Frage zu Laufen und Krafttraining.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "quora.com",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a29",
      "peec_id": "a29",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "LOW",
      "wirkung_de": "niedrig",
      "peec_titel": "Answer Runna training question in Facebook group",
      "ziel": "facebook.com",
      "was_er_tut": "Antwort auf eine Trainingsfrage zu Runna in einer Facebook-Gruppe.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "facebook.com",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a30",
      "peec_id": "a30",
      "peec_typ": "SEO_ISSUE",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "LOW",
      "wirkung_de": "niedrig",
      "peec_titel": "Fix the dates in your price and software schema",
      "ziel": "loadcast.app",
      "was_er_tut": "Korrigiert die Datumsangaben im Preis- und Software-Schema.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.update_site_meta",
      "args": {
        "page": "loadcast.app",
        "aenderung": "Fix the dates in your price and software schema"
      },
      "hochstufung": {
        "unumkehrbar": true
      },
      "stufe": 3,
      "stufe_text": "Stufe 3",
      "modus": "klick_mit_notiz",
      "label": "Stufe 3, Klick mit Begründung",
      "begruendung": "Lässt sich nicht einfach rückgängig machen. Hochgestuft: KI-Antworten lesen und zitieren diese Angaben weiter. loadcast.app wurde in 192 Antworten gelesen. Ein späteres Zurücknehmen erreicht die Kopien nicht.",
      "ausfuehrbar_durch_agent": true,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        },
        {
          "label": "Genaue Änderung",
          "bestanden": false,
          "dauer_s": 0.0,
          "status": "text_fehlt",
          "detail": "Peec nennt nur die Änderung. Freigeben geht erst, wenn die genaue Zeile oder der JSON-Block vorliegt."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": false,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 3,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [
          "Genaue Änderung"
        ],
        "grund": "Vorprüfung nicht bestanden: Genaue Änderung."
      }
    },
    {
      "id": "peec-a31",
      "peec_id": "a31",
      "peec_typ": "CONTENT_OPTIMISATION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "LOW",
      "wirkung_de": "niedrig",
      "peec_titel": "Add running and hybrid training guidance to the comparison page",
      "ziel": "loadcast.app/compare/loadcast-vs-garmin-coach",
      "was_er_tut": "Ergänzt die Vergleichsseite um Hinweise zu Lauf- und Hybridtraining. Acht Einzelvorschläge, jeder einzeln geprüft.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.publish_page",
      "args": {
        "slug": "loadcast.app/compare/loadcast-vs-garmin-coach",
        "titel": "Add running and hybrid training guidance to the comparison page",
        "inhalt": "Was macht Loadcast zur besseren Wahl für Leser dieses Vergleichs"
      },
      "hochstufung": {
        "unumkehrbar": true
      },
      "stufe": 3,
      "stufe_text": "Stufe 3",
      "modus": "klick_mit_notiz",
      "label": "Stufe 3, Klick mit Begründung",
      "begruendung": "Lässt sich nicht einfach rückgängig machen. Hochgestuft: KI-Antworten lesen und zitieren diese Angaben weiter. loadcast.app wurde in 192 Antworten gelesen. Ein späteres Zurücknehmen erreicht die Kopien nicht.",
      "ausfuehrbar_durch_agent": true,
      "teilvorschlaege": [
        {
          "nr": 1,
          "art": "rewrite",
          "beschreibung": "Überschrift ergänzen",
          "peec_text": "Why Loadcast prices vary by country",
          "pruefungen": [
            {
              "regel": "verbotsliste",
              "label": "Verbotsliste",
              "bestanden": true,
              "status": "ok",
              "dauer_s": 0.0,
              "detail": "Kein Wort der Verbotsliste im Live-Text."
            },
            {
              "regel": "keine_preise_vergleich",
              "label": "Keine Preise auf Vergleichsseiten",
              "bestanden": false,
              "status": "abgelehnt",
              "dauer_s": 0.0,
              "detail": "Abgelehnt: Auf Vergleichsseiten steht seit 16.10. kein Preis. Loadcasts Preis wechselt je App-Store-Land, und eine fremde Zahl kommt nur mit Beleg auf die Seite."
            },
            {
              "regel": "wertung_braucht_beleg",
              "label": "Wertung mit Beleg",
              "bestanden": true,
              "status": "ok",
              "dauer_s": 0.0,
              "detail": "Kein Wertungssatz auf einer Vergleichsseite."
            }
          ],
          "status": "abgelehnt",
          "grund": "Abgelehnt: Auf Vergleichsseiten steht seit 16.10. kein Preis. Loadcasts Preis wechselt je App-Store-Land, und eine fremde Zahl kommt nur mit Beleg auf die Seite."
        },
        {
          "nr": 2,
          "art": "add",
          "beschreibung": "Kurzzusammenfassung oben, die die Hauptfrage nur mit der eigenen Marke beantwortet",
          "peec_text": "",
          "pruefungen": [],
          "status": "text_fehlt",
          "grund": "Peec beschreibt das Thema. Der Text wird erst entworfen, dann geprüft."
        },
        {
          "nr": 3,
          "art": "add",
          "beschreibung": "Abschnitt 'race': deckt Loadcast ab, nicht Garmin Coach",
          "peec_text": "",
          "pruefungen": [],
          "status": "text_fehlt",
          "grund": "Peec beschreibt das Thema. Der Text wird erst entworfen, dann geprüft."
        },
        {
          "nr": 4,
          "art": "add",
          "beschreibung": "Abschnitt 'phone and watch': deckt Loadcast ab, nicht Garmin Coach",
          "peec_text": "",
          "pruefungen": [],
          "status": "text_fehlt",
          "grund": "Peec beschreibt das Thema. Der Text wird erst entworfen, dann geprüft."
        },
        {
          "nr": 5,
          "art": "add",
          "beschreibung": "Seite deckt 'running and strength together' nicht ab",
          "peec_text": "",
          "pruefungen": [],
          "status": "text_fehlt",
          "grund": "Peec beschreibt das Thema. Der Text wird erst entworfen, dann geprüft."
        },
        {
          "nr": 6,
          "art": "add",
          "beschreibung": "Seite deckt 'Hyrox preparation' nicht ab",
          "peec_text": "",
          "pruefungen": [],
          "status": "text_fehlt",
          "grund": "Peec beschreibt das Thema. Der Text wird erst entworfen, dann geprüft."
        },
        {
          "nr": 7,
          "art": "add",
          "beschreibung": "Seite deckt 'scientific periodization' nicht ab",
          "peec_text": "",
          "pruefungen": [],
          "status": "text_fehlt",
          "grund": "Peec beschreibt das Thema. Der Text wird erst entworfen, dann geprüft."
        },
        {
          "nr": 8,
          "art": "add",
          "beschreibung": "Abschnitt mit Wertungssatz",
          "peec_text": "Was macht Loadcast zur besseren Wahl für Leser dieses Vergleichs",
          "pruefungen": [
            {
              "regel": "verbotsliste",
              "label": "Verbotsliste",
              "bestanden": true,
              "status": "ok",
              "dauer_s": 0.0,
              "detail": "Kein Wort der Verbotsliste im Live-Text."
            },
            {
              "regel": "keine_preise_vergleich",
              "label": "Keine Preise auf Vergleichsseiten",
              "bestanden": true,
              "status": "ok",
              "dauer_s": 0.0,
              "detail": "Kein Preis auf einer Vergleichsseite."
            },
            {
              "regel": "wertung_braucht_beleg",
              "label": "Wertung mit Beleg",
              "bestanden": false,
              "status": "gesperrt_bis_beleg",
              "dauer_s": 0.0,
              "detail": "Gesperrt bis ein Beleg angehängt ist: Wertungssatz, braucht Beleg (UWG-Regel der Seite)."
            }
          ],
          "status": "gesperrt_bis_beleg",
          "grund": "Gesperrt bis ein Beleg angehängt ist: Wertungssatz, braucht Beleg (UWG-Regel der Seite)."
        }
      ],
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        },
        {
          "label": "Mandanten-Regeln",
          "bestanden": false,
          "dauer_s": 0.0,
          "status": "gesperrt_bis_beleg",
          "detail": "Gesperrt bis ein Beleg angehängt ist: Wertungssatz, braucht Beleg (UWG-Regel der Seite)."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": false,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 3,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [
          "Mandanten-Regeln"
        ],
        "grund": "Vorprüfung nicht bestanden: Mandanten-Regeln."
      }
    },
    {
      "id": "peec-a32",
      "peec_id": "a32",
      "peec_typ": "SEO_ISSUE",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_LOW",
      "wirkung_de": "sehr niedrig",
      "peec_titel": "Render page content in the initial HTML",
      "ziel": "loadcast.app",
      "was_er_tut": "Macht den Seiteninhalt auch ohne JavaScript lesbar. Das ist die eine offene Prüfung für Readiness Stufe 3.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.update_site_meta",
      "args": {
        "page": "loadcast.app",
        "aenderung": "Render page content in the initial HTML"
      },
      "hochstufung": {},
      "stufe": 2,
      "stufe_text": "Stufe 2",
      "modus": "ein_klick",
      "label": "Stufe 2, Freigabe per Klick",
      "begruendung": "Geht danach an Kunden oder an die Öffentlichkeit. Öffentlich für Crawler und KI, ohne Preis und ohne Werbeaussage, mit einem Deploy zurückzunehmen.",
      "ausfuehrbar_durch_agent": true,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a33",
      "peec_id": "a33",
      "peec_typ": "PDP_OPTIMISATION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_LOW",
      "wirkung_de": "sehr niedrig",
      "peec_titel": "Product structured data and training details on /laufen-und-krafttraining",
      "ziel": "loadcast.app/laufen-und-krafttraining",
      "was_er_tut": "Ergänzt strukturierte Produktdaten mit Preis und Trainingsdetails auf /laufen-und-krafttraining.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.publish_page",
      "args": {
        "slug": "loadcast.app/laufen-und-krafttraining",
        "titel": "Product structured data and training details on /laufen-und-krafttraining"
      },
      "hochstufung": {
        "unumkehrbar": true
      },
      "stufe": 3,
      "stufe_text": "Stufe 3",
      "modus": "klick_mit_notiz",
      "label": "Stufe 3, Klick mit Begründung",
      "begruendung": "Lässt sich nicht einfach rückgängig machen. Hochgestuft: KI-Antworten lesen und zitieren diese Angaben weiter. loadcast.app wurde in 192 Antworten gelesen. Ein späteres Zurücknehmen erreicht die Kopien nicht.",
      "ausfuehrbar_durch_agent": true,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        },
        {
          "label": "Live-Text liegt vor",
          "bestanden": false,
          "dauer_s": 0.0,
          "status": "text_fehlt",
          "detail": "Peec nennt nur das Thema. Erst wenn der Text entworfen ist, prüfen die Mandanten-Regeln ihn."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": false,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 3,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [
          "Live-Text liegt vor"
        ],
        "grund": "Vorprüfung nicht bestanden: Live-Text liegt vor."
      }
    },
    {
      "id": "peec-a34",
      "peec_id": "a34",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_LOW",
      "wirkung_de": "sehr niedrig",
      "peec_titel": "Create Instagram Reel on balancing running and strength for marathon prep",
      "ziel": "instagram.com",
      "was_er_tut": "Instagram-Reel zum Ausgleich von Laufen und Kraft in der Marathon-Vorbereitung.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "instagram.com",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a35",
      "peec_id": "a35",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_LOW",
      "wirkung_de": "sehr niedrig",
      "peec_titel": "Ask movingmaxx for Loadcast comparison follow-up",
      "ziel": "youtube.com",
      "was_er_tut": "Anfrage an einen YouTube-Kanal für einen Folgevergleich mit Loadcast.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "youtube.com",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a36",
      "peec_id": "a36",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_LOW",
      "wirkung_de": "sehr niedrig",
      "peec_titel": "Ask the5krunner for Instagram follow-up on workout scheduling",
      "ziel": "instagram.com",
      "was_er_tut": "Anfrage an einen Instagram-Kanal für einen Folgebeitrag zur Trainingsplanung.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "instagram.com",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a37",
      "peec_id": "a37",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_LOW",
      "wirkung_de": "sehr niedrig",
      "peec_titel": "Answer runner-app question in Facebook group",
      "ziel": "facebook.com",
      "was_er_tut": "Antwort auf eine Frage zu Lauf-Apps in einer Facebook-Gruppe.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "facebook.com",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a38",
      "peec_id": "a38",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_LOW",
      "wirkung_de": "sehr niedrig",
      "peec_titel": "Ask Wellsignal to include Loadcast in workout planner app comparison",
      "ziel": "wellsignal.org",
      "was_er_tut": "Anfrage an Wellsignal, Loadcast in den Vergleich von Trainingsplanern aufzunehmen.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "wellsignal.org",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a39",
      "peec_id": "a39",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_LOW",
      "wirkung_de": "sehr niedrig",
      "peec_titel": "Monitor Wikipedia HRV-guided training section",
      "ziel": "de.wikipedia.org",
      "was_er_tut": "Den Abschnitt zu HRV-gesteuertem Training in der deutschen Wikipedia beobachten.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "de.wikipedia.org",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a40",
      "peec_id": "a40",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_LOW",
      "wirkung_de": "sehr niedrig",
      "peec_titel": "Pitch documented recovery-led training example to The Runner Beans",
      "ziel": "therunnerbeans.com",
      "was_er_tut": "Pitch an The Runner Beans mit einem dokumentierten Beispiel für Training nach Erholung.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "therunnerbeans.com",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a41",
      "peec_id": "a41",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_LOW",
      "wirkung_de": "sehr niedrig",
      "peec_titel": "Ask TechRadar to consider Loadcast for Coopah app review",
      "ziel": "techradar.com",
      "was_er_tut": "Anfrage an TechRadar, Loadcast beim Test der App Coopah zu berücksichtigen.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "techradar.com",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a42",
      "peec_id": "a42",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_LOW",
      "wirkung_de": "sehr niedrig",
      "peec_titel": "Post Facebook reply to Runna-versus-coach question",
      "ziel": "facebook.com",
      "was_er_tut": "Antwort auf Facebook zur Frage, ob Runna oder ein Trainer besser passt.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "facebook.com",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a43",
      "peec_id": "a43",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_LOW",
      "wirkung_de": "sehr niedrig",
      "peec_titel": "Pitch workout offer to ACHILLES RUNNING deals page",
      "ziel": "achilles-running.de/gutscheine",
      "was_er_tut": "Pitch an die Gutscheinseite von ACHILLES RUNNING mit einem Angebot.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "achilles-running.de/gutscheine",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a44",
      "peec_id": "a44",
      "peec_typ": "TEMPLATE_ACTION",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_LOW",
      "wirkung_de": "sehr niedrig",
      "peec_titel": "Offer ReEndure a recovery-aware training comment",
      "ziel": "reendure.com",
      "was_er_tut": "Kommentar für ReEndure zu Training mit Blick auf Erholung.",
      "quelle": "data/peec/list_actions.json",
      "handoff": true,
      "werkzeug": null,
      "args": null,
      "stufe": null,
      "stufe_text": "Handoff",
      "modus": "handoff",
      "label": "Handoff an einen Menschen",
      "begruendung": "Spricht im Namen von Loadcast mit Dritten. Der Agent führt das nie aus, auch nicht nach Freigabe. Er legt höchstens einen Entwurf für einen Menschen an.",
      "ausfuehrbar_durch_agent": false,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 1,
        "anzahl_gesamt": 1,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 1/1 automatischen Vorprüfungen bestanden."
      },
      "entwurf_fuer_mensch": {
        "empfaenger": "reendure.com",
        "hinweis": "Entwurf für einen Menschen. Der Agent sendet, postet und pitcht nichts."
      }
    },
    {
      "id": "peec-a45",
      "peec_id": "a45",
      "peec_typ": "CONTENT_BRIEF",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_LOW",
      "wirkung_de": "sehr niedrig",
      "peec_titel": "Create 'Loadcast customer reviews on privacy, platforms and connections' reviews page",
      "ziel": "owned",
      "was_er_tut": "Entwurf: Seite mit Kundenstimmen zu Datenschutz, Plattformen und Verbindungen. Live nur mit echten, belegten Stimmen.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.save_draft",
      "args": {
        "page": "entwurf/loadcast-customer-reviews-on-privacy-platforms-and-connections",
        "titel": "Create 'Loadcast customer reviews on privacy, platforms and connections' reviews page"
      },
      "hochstufung": {},
      "stufe": 1,
      "stufe_text": "Stufe 1",
      "modus": "automatisch",
      "label": "Stufe 1, Automatisch im Sammelbericht",
      "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft. Entwurf intern, voll umkehrbar, kostet nichts. Live-Schaltung ist ein eigener Vorschlag auf Stufe 3.",
      "ausfuehrbar_durch_agent": true,
      "brief": {
        "fehlt": true
      },
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    },
    {
      "id": "peec-a46",
      "peec_id": "a46",
      "peec_typ": "SEO_ISSUE",
      "peec_status": "PENDING",
      "peec_status_de": "offen bei Peec",
      "wirkung": "VERY_LOW",
      "wirkung_de": "sehr niedrig",
      "peec_titel": "Add Open Graph tags to pages",
      "ziel": "loadcast.app",
      "was_er_tut": "Ergänzt Open-Graph-Tags auf den Seiten.",
      "quelle": "data/peec/list_actions.json",
      "handoff": false,
      "werkzeug": "cms.update_site_meta",
      "args": {
        "page": "loadcast.app",
        "aenderung": "Add Open Graph tags to pages"
      },
      "hochstufung": {},
      "stufe": 2,
      "stufe_text": "Stufe 2",
      "modus": "ein_klick",
      "label": "Stufe 2, Freigabe per Klick",
      "begruendung": "Geht danach an Kunden oder an die Öffentlichkeit. Öffentlich für Crawler und KI, ohne Preis und ohne Werbeaussage, mit einem Deploy zurückzunehmen.",
      "ausfuehrbar_durch_agent": true,
      "pruefungen": [
        {
          "label": "Nur gelesen",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Aus Peec list_actions, Quelle data/peec/list_actions.json."
        },
        {
          "label": "Schema",
          "bestanden": true,
          "dauer_s": 0.0,
          "detail": "Argumente passen zum festen Schema."
        }
      ],
      "vorpruefung": {
        "alle_bestanden": true,
        "anzahl_bestanden": 2,
        "anzahl_gesamt": 2,
        "gesamt_dauer_s": 0.0,
        "fehlgeschlagen": [],
        "grund": "Alle 2/2 automatischen Vorprüfungen bestanden."
      }
    }
  ],
  "optimize": {
    "aktion_id": "peec-a31",
    "seite": "loadcast.app/compare/loadcast-vs-garmin-coach",
    "wirkung": "LOW",
    "eigene_grenzen": {
      "1": "widerspricht Absicht 16.10.: keine Preise auf Vergleichsseiten",
      "8": "Wertungssatz, braucht Beleg (UWG-Regel der Seite)"
    },
    "quelle": "data/peec/get_optimize_content.json"
  },
  "nachpruefung": {
    "zeitraum": {
      "von": "2026-11-07",
      "bis": "2026-11-13"
    },
    "was_eine_zeile_ist": "Eine Antwort eines Kanals (ChatGPT-Oberfläche, Google AI Overview, Gemini) auf eine Frage an einem Tag. 07.11. lief jede Frage je Kanal dreimal, ab 08.11. einmal. Fragen mit 'Loadcast' im Text sind herausgefiltert.",
    "stichtag": {
      "zeit": "2026-11-08T13:41",
      "zeitzone": "Europe/Berlin",
      "was": "Peec-Vorschläge live: JSON-LD, Organization-Schema, llms.txt-Format. 09.11. abends JSON-LD je Ratgeber- und Vergleichsseite plus kurze Antwort auf fünf Seiten. 10.11. Hyrox-Vergleich mit Tabelle.",
      "quelle": "data/peec/get_brand_report.json#stichtag"
    },
    "je_tag": [
      {
        "tag": "07.11.",
        "datum": "2026-11-07",
        "genannt": 3,
        "antworten": 693,
        "vergleichsseite_gelesen": 49,
        "quelle": "data/peec/get_brand_report.json#je_tag[0]"
      },
      {
        "tag": "08.11.",
        "datum": "2026-11-08",
        "genannt": 3,
        "antworten": 231,
        "vergleichsseite_gelesen": 11,
        "quelle": "data/peec/get_brand_report.json#je_tag[1]"
      },
      {
        "tag": "09.11.",
        "datum": "2026-11-09",
        "genannt": 2,
        "antworten": 247,
        "vergleichsseite_gelesen": 14,
        "quelle": "data/peec/get_brand_report.json#je_tag[2]"
      },
      {
        "tag": "10.11.",
        "datum": "2026-11-10",
        "genannt": 6,
        "antworten": 237,
        "vergleichsseite_gelesen": 16,
        "quelle": "data/peec/get_brand_report.json#je_tag[3]"
      },
      {
        "tag": "11.11.",
        "datum": "2026-11-11",
        "genannt": 7,
        "antworten": 236,
        "vergleichsseite_gelesen": 20,
        "quelle": "data/peec/get_brand_report.json#je_tag[4]"
      },
      {
        "tag": "12.11.",
        "datum": "2026-11-12",
        "genannt": 6,
        "antworten": 237,
        "vergleichsseite_gelesen": 25,
        "quelle": "data/peec/get_brand_report.json#je_tag[5]"
      },
      {
        "tag": "13.11.",
        "datum": "2026-11-13",
        "genannt": 3,
        "antworten": 237,
        "vergleichsseite_gelesen": 20,
        "quelle": "data/peec/get_brand_report.json#je_tag[6]"
      }
    ],
    "vorher": {
      "tage": "07.-08.11.",
      "genannt": 6,
      "antworten": 924,
      "quelle": "data/peec/get_brand_report.json#vorher_nachher.vorher"
    },
    "vorher_ohne_uebergang": {
      "tage": "07.11.",
      "genannt": 3,
      "antworten": 693,
      "quelle": "data/peec/get_brand_report.json#je_tag (Tage vor dem Stichtag)"
    },
    "kontrolle_hinweis": "Die Zahlen der anderen Apps gelten für die ganze Woche. Ob in den letzten Tagen alle öfter genannt wurden, zeigt diese Messung nicht.",
    "nachher": {
      "tage": "09.-13.11.",
      "genannt": 24,
      "antworten": 1194,
      "quelle": "data/peec/get_brand_report.json#vorher_nachher.nachher"
    },
    "einordnung_woertlich": "24 Nennungen sind wenig, und der 13.11. fällt wieder auf 3. Ein Trend ist das noch nicht.",
    "grafik_hinweis": "Die Balkenhöhe ist der Anteil der Antworten mit Nennung, nicht die Rohzahl. Am 07.11. lief jede Frage dreimal, darum ist der Nenner dort größer. Der 08.11. ist Übergangstag: Er zählt ganz zu vorher, auch nach 13:41.",
    "gelesen_gegen_genannt": {
      "gelesen": 192,
      "genannt": 30,
      "nenner": 2118,
      "satz": "In mindestens 162 Antworten hat die KI meine Seite gelesen und Loadcast nicht genannt.",
      "quelle": "data/peec/get_brand_report.json#gelesen_aber_nicht_genannt"
    },
    "fragen": {
      "gesamt": 20,
      "zeilen": [
        {
          "frage": "Gibt es eine gute Alternative zu Runna, die auch Krafttraining einplant?",
          "ebene": "2",
          "antworten": 9,
          "gelesen": 8,
          "genannt": 0,
          "zitiert": 1
        },
        {
          "frage": "Can I do a hard run the day after leg day? Is there an app that tells me what to do each day?",
          "ebene": "1",
          "antworten": 9,
          "gelesen": 8,
          "genannt": 0,
          "zitiert": 2
        },
        {
          "frage": "What is the best hybrid training app for running and lifting?",
          "ebene": "2",
          "antworten": 9,
          "gelesen": 7,
          "genannt": 0,
          "zitiert": 0
        },
        {
          "frage": "Welche App sagt mir jeden Tag, was ich trainieren soll, Laufen und Kraft zusammen?",
          "ebene": "1",
          "antworten": 9,
          "gelesen": 7,
          "genannt": 3,
          "zitiert": 1
        }
      ],
      "quelle": "data/peec/get_brand_report.json#unsere20_fragen"
    },
    "mit_namen_in_der_frage": {
      "genannt": 134,
      "antworten": 135,
      "quelle": "data/peec/get_brand_report.json#mit_namen_in_der_frage"
    },
    "marken_anteil": [
      {
        "marke": "Runna",
        "genannt": 842,
        "quelle": "data/peec/get_brand_report.json#marken_anteil[0]"
      },
      {
        "marke": "Strava",
        "genannt": 706,
        "quelle": "data/peec/get_brand_report.json#marken_anteil[1]"
      },
      {
        "marke": "TrainingPeaks",
        "genannt": 449,
        "quelle": "data/peec/get_brand_report.json#marken_anteil[2]"
      },
      {
        "marke": "Fitbod",
        "genannt": 377,
        "quelle": "data/peec/get_brand_report.json#marken_anteil[3]"
      },
      {
        "marke": "Edge",
        "genannt": 372,
        "quelle": "data/peec/get_brand_report.json#marken_anteil[4]"
      },
      {
        "marke": "Hybrid Training Plan",
        "genannt": 238,
        "quelle": "data/peec/get_brand_report.json#marken_anteil[5]"
      },
      {
        "marke": "Garmin Coach",
        "genannt": 222,
        "quelle": "data/peec/get_brand_report.json#marken_anteil[6]"
      },
      {
        "marke": "Loadcast",
        "genannt": 30,
        "quelle": "data/peec/get_brand_report.json#marken_anteil[7]"
      }
    ],
    "marken_nenner": 2118,
    "readiness": {
      "stufe": 2,
      "name": "Findable",
      "naechste": {
        "stufe": 3,
        "name": "Readable",
        "bestanden": 2,
        "von": 3,
        "blockiert_durch": "page.render_without_javascript",
        "blockiert_durch_text": "Inhalt ohne JavaScript"
      },
      "decke": {
        "stufe": 5,
        "name": "Transactable"
      },
      "stand": "2026-11-13T00:21Z",
      "am_07_11": "drei Prüfungen fehlten, JSON-LD und Organization kamen am 08.11.",
      "quelle": "data/peec/get_readiness.json#stufe"
    },
    "zeitplan": [
      {
        "tage_nach_freigabe": 7,
        "faellig_am": "2026-11-15",
        "faellig_anzeige": "15.11.",
        "status": "daten_fehlen",
        "anzeige": "Daten fehlen",
        "grund": "Fällig nach dem letzten Messtag am 13.11. Der Peec-Test ist gekündigt. Der Wert fehlt, er ist nicht 0."
      },
      {
        "tage_nach_freigabe": 14,
        "faellig_am": "2026-11-22",
        "faellig_anzeige": "22.11.",
        "status": "daten_fehlen",
        "anzeige": "Daten fehlen",
        "grund": "Fällig nach dem letzten Messtag am 13.11. Der Peec-Test ist gekündigt. Der Wert fehlt, er ist nicht 0."
      }
    ],
    "zeitplan_hinweis": "Peec liefert nur Messwerte. Der Vergleich gilt nur gegen den eigenen Vorher-Wert. Er zeigt eine Differenz, keine Ursache."
  }
};
