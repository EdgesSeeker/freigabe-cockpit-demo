// Automatisch erzeugt von mutationstest.py (Fallback für lokales file://-Öffnen)
window.MUTATIONSTEST = {
 "zeit": "2026-12-22T16:45Z",
 "original": [
  {
   "reihe": "eval_check.py",
   "exit_code": 0,
   "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
  },
  {
   "reihe": "demo_connector.py",
   "exit_code": 0,
   "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
  },
  {
   "reihe": "test_mcp_proxy.py",
   "exit_code": 0,
   "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
  },
  {
   "reihe": "test_review_funde.py",
   "exit_code": 0,
   "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
  },
  {
   "reihe": "test_sperre.py",
   "exit_code": 0,
   "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
  },
  {
   "reihe": "test_protokoll.py",
   "exit_code": 0,
   "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
  },
  {
   "reihe": "test_ausgang.py",
   "exit_code": 0,
   "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
  },
  {
   "reihe": "test_peec.py",
   "exit_code": 0,
   "zeile": "Ergebnis (Peec-Anbindung): 110/110 Prüfungen bestanden."
  },
  {
   "reihe": "test_grenzen.py",
   "exit_code": 0,
   "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
  },
  {
   "reihe": "test_angriffe.py",
   "exit_code": 0,
   "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
  },
  {
   "reihe": "test_luecken.py",
   "exit_code": 0,
   "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
  },
  {
   "reihe": "test_pruefer.py",
   "exit_code": 0,
   "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
  },
  {
   "reihe": "test_not_aus.py",
   "exit_code": 0,
   "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
  },
  {
   "reihe": "test_fremdpruefer.py",
   "exit_code": 0,
   "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
  }
 ],
 "erkannt": 44,
 "gesamt": 45,
 "mutationen": [
  {
   "id": "M01",
   "was": "Einmal-Verbrauch: Status-Bedingung beim Verbrauch des Tickets weg",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "eval_check.py",
    "demo_connector.py",
    "test_review_funde.py",
    "test_grenzen.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 1,
     "zeile": "Absturz: sqlite3.IntegrityError: UNIQUE constraint failed: dispatches.proposal_id"
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 1,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 13/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Review-Funde): 28/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 1,
     "zeile": "Absturz: sqlite3.IntegrityError: UNIQUE constraint failed: dispatches.proposal_id"
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M02",
   "was": "Einmal-Verbrauch: Prüfung der Zeilenzahl weg",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "eval_check.py",
    "demo_connector.py",
    "test_review_funde.py",
    "test_grenzen.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 1,
     "zeile": "Absturz: sqlite3.IntegrityError: UNIQUE constraint failed: dispatches.proposal_id"
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 1,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 13/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Review-Funde): 28/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 1,
     "zeile": "Absturz: sqlite3.IntegrityError: UNIQUE constraint failed: dispatches.proposal_id"
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M03",
   "was": "Agent darf selbst freigeben (Rollentrennung weg)",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "eval_check.py",
    "demo_connector.py",
    "test_mcp_proxy.py",
    "test_review_funde.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 1,
     "zeile": "Ergebnis: 47/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 1,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 8/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 1,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 10/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Review-Funde): 28/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M04",
   "was": "Reviewer darf Vorschläge anlegen",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "eval_check.py",
    "test_review_funde.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 1,
     "zeile": "Ergebnis: 48/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Review-Funde): 28/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M05",
   "was": "Token-Vergleich mit == statt compare_digest",
   "datei": "gate_core.py",
   "status": "ueberlebt",
   "rot_in": [],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ],
   "begruendung": "Erwartet. == und compare_digest liefern dasselbe Ergebnis, der Unterschied ist nur die Laufzeit (Timing-Angriff). Ein Funktionstest kann ihn nicht sehen."
  },
  {
   "id": "M06",
   "was": "Audit-Kette: prev_hash wird nicht geprüft",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "eval_check.py",
    "test_review_funde.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 1,
     "zeile": "Ergebnis: 48/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Review-Funde): 28/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M07",
   "was": "Audit-Kette: Eintrags-Hash wird nicht geprüft",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "eval_check.py",
    "test_review_funde.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 1,
     "zeile": "Ergebnis: 48/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Review-Funde): 28/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M08",
   "was": "Idempotenz: anderer Inhalt mit gleichem Schlüssel wird nicht erkannt",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "eval_check.py",
    "test_review_funde.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 1,
     "zeile": "Ergebnis: 48/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Review-Funde): 28/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M09",
   "was": "Frist: abgelaufener Vorschlag darf freigegeben werden",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "eval_check.py",
    "test_review_funde.py",
    "test_protokoll.py",
    "test_grenzen.py",
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 1,
     "zeile": "Ergebnis: 48/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Review-Funde): 28/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Protokoll): 8/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Grenzen): 13/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 50/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M10",
   "was": "Zielsystem extern geändert wird bei der Freigabe nicht erkannt",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "eval_check.py",
    "test_review_funde.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 1,
     "zeile": "Ergebnis: 48/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Review-Funde): 27/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M11",
   "was": "Sperre: abgelehnte ID darf wieder vorgelegt werden",
   "datei": "rules.py",
   "status": "erkannt",
   "rot_in": [
    "eval_check.py",
    "test_review_funde.py",
    "test_pruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 1,
     "zeile": "Ergebnis: 47/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Review-Funde): 28/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Prüferfunde): 59/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M12",
   "was": "Sperre: abgelehnter Inhalt darf wieder vorgelegt werden",
   "datei": "rules.py",
   "status": "erkannt",
   "rot_in": [
    "eval_check.py",
    "demo_connector.py",
    "test_review_funde.py",
    "test_sperre.py",
    "test_protokoll.py",
    "test_pruefer.py",
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 1,
     "zeile": "Ergebnis: 48/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 1,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 12/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Review-Funde): 24/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Sperre): 8/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Protokoll): 7/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Prüferfunde): 57/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 42/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M13",
   "was": "Budget-Cooldown: 12 Stunden Wartezeit aus",
   "datei": "rules.py",
   "status": "erkannt",
   "rot_in": [
    "eval_check.py",
    "demo_connector.py",
    "test_review_funde.py",
    "test_grenzen.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 1,
     "zeile": "Ergebnis: 47/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 1,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 12/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Review-Funde): 28/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Grenzen): 14/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M14",
   "was": "Mandanten-Allowlist: fremder Mandant erlaubt",
   "datei": "rules.py",
   "status": "erkannt",
   "rot_in": [
    "eval_check.py",
    "demo_connector.py",
    "test_review_funde.py",
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 1,
     "zeile": "Ergebnis: 47/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 1,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 12/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Review-Funde): 28/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 50/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "P01",
   "was": "Peec: Verbotsliste lehnt nichts mehr ab",
   "datei": "peec_regeln.py",
   "status": "erkannt",
   "rot_in": [
    "test_peec.py",
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Peec-Anbindung): 106/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 50/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "P02",
   "was": "Peec: Preis auf Vergleichsseite geht durch",
   "datei": "peec_regeln.py",
   "status": "erkannt",
   "rot_in": [
    "test_peec.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 1,
     "zeile": "Absturz: StopIteration"
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "P03",
   "was": "Peec: jeder Text zählt als Beleg",
   "datei": "peec_regeln.py",
   "status": "erkannt",
   "rot_in": [
    "test_peec.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 1,
     "zeile": "Absturz: AttributeError: 'NoneType' object has no attribute 'strip'"
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "P04",
   "was": "Peec: Token geht an jeden Host (Positivliste aus)",
   "datei": "peec_connector.py",
   "status": "erkannt",
   "rot_in": [
    "test_peec.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Peec-Anbindung): 107/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "P05",
   "was": "Peec: fremde Werkzeugnamen erlaubt",
   "datei": "peec_connector.py",
   "status": "erkannt",
   "rot_in": [
    "test_peec.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 1,
     "zeile": "Absturz: peec_connector.PeecKeineAufzeichnung: Keine Aufzeichnung für update_action mit {}."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "P06",
   "was": "Peec: Freigabe ist nicht an den gesehenen Text gebunden",
   "datei": "peec_mapping.py",
   "status": "erkannt",
   "rot_in": [
    "test_peec.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Peec-Anbindung): 107/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "P07",
   "was": "Peec: Wache führt Handoffs aus",
   "datei": "peec_mapping.py",
   "status": "erkannt",
   "rot_in": [
    "test_peec.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Peec-Anbindung): 107/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M15",
   "was": "Sperre: Freigeben prüft die Sperre nicht (auch nach Edit)",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "test_sperre.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Sperre): 5/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M16",
   "was": "Sperre: Ausführen prüft die Sperre nicht (altes Ticket nach Ablehnung)",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "test_sperre.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Sperre): 7/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M17",
   "was": "Verwerfen über /live wird wieder als system/gate geloggt",
   "datei": "gate_server.py",
   "status": "erkannt",
   "rot_in": [
    "test_protokoll.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Protokoll): 8/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M18",
   "was": "Ablehnen nach Fristende zählt nicht mehr (Inhalt bleibt frei)",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "test_protokoll.py",
    "test_grenzen.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Protokoll): 7/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Grenzen): 15/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M19",
   "was": "Kein Abgleich beim Start: Outbox und laufende Aufrufe werden nach einem Absturz nicht nachgetragen",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "test_protokoll.py",
    "test_ausgang.py",
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Protokoll): 6/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Ausgang): 10/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 50/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M20",
   "was": "Ausgang unbekannt gilt als Erfolg",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "test_ausgang.py",
    "test_grenzen.py",
    "test_angriffe.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Ausgang): 5/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Grenzen): 12/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Angriffe): 41/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M21",
   "was": "Neuer Vorschlag gleichen Inhalts trotz unklarem Ausgang",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "test_ausgang.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Ausgang): 10/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M22",
   "was": "Geschwister sendet trotz unklarem Ausgang (Fund aus modell_gate)",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "test_ausgang.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Ausgang): 10/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M23",
   "was": "Lese-Abgleich erkennt nie, dass nichts angekommen ist",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "test_ausgang.py",
    "test_grenzen.py",
    "test_angriffe.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 1,
     "zeile": "Absturz: KeyError: 'proposal_id'"
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Grenzen): 14/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Angriffe): 46/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M24",
   "was": "Not-Aus hält die Ausführung nicht an",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "test_not_aus.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 1,
     "zeile": "Absturz: sqlite3.OperationalError: cannot rollback - no transaction is active"
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "M25",
   "was": "Not-Aus hält die Freigabe nicht an",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "test_not_aus.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Not-Aus): 12/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "P08",
   "was": "Postfach: gesperrte Peec-Karte lässt sich freigeben",
   "datei": "index.html",
   "status": "erkannt",
   "rot_in": [
    "test_peec.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Peec-Anbindung): 109/110 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "P09",
   "was": "Postfach: Peec-Karten kommen nicht in die Warteschlange",
   "datei": "index.html",
   "status": "erkannt",
   "rot_in": [
    "test_peec.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Peec-Anbindung): 107/110 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Fremdprüfer): 51/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "F01",
   "was": "Anker-Signatur wird nicht geprüft",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 50/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "F02",
   "was": "Begründung ohne Wörter zählt",
   "datei": "rules.py",
   "status": "erkannt",
   "rot_in": [
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 47/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "F03",
   "was": "Füllzeichen im Fließtext erlaubt",
   "datei": "rules.py",
   "status": "erkannt",
   "rot_in": [
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 49/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "F04",
   "was": "Notiz steht nicht im Audit-Ereignis der Freigabe",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 50/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "F05",
   "was": "Kundenbericht wieder umkehrbar",
   "datei": "rules.py",
   "status": "erkannt",
   "rot_in": [
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 50/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "F06",
   "was": "Stufe 3 ohne konkreten Inhalt freigebbar",
   "datei": "rules.py",
   "status": "erkannt",
   "rot_in": [
    "test_peec.py",
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Peec-Anbindung): 106/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 50/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "F07",
   "was": "Ticket von vor dem Not-Aus bleibt gültig",
   "datei": "gate_core.py",
   "status": "erkannt",
   "rot_in": [
    "test_not_aus.py",
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Not-Aus): 15/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 50/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "F08",
   "was": "Proxy prüft proposal_id nur am Anfang",
   "datei": "mcp_gate_proxy.py",
   "status": "erkannt",
   "rot_in": [
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 50/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "F09",
   "was": "Verbotsliste ohne gemeinsame Normalisierung",
   "datei": "peec_regeln.py",
   "status": "erkannt",
   "rot_in": [
    "test_peec.py",
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Peec-Anbindung): 106/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 50/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "N01",
   "was": "Gleich aussehende Buchstaben umgehen die Sperre",
   "datei": "rules.py",
   "status": "erkannt",
   "rot_in": [
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 46/51 Prüfungen bestanden."
    }
   ]
  },
  {
   "id": "N02",
   "was": "Not-Aus prüft die Aktion vor dem Token",
   "datei": "gate_server.py",
   "status": "erkannt",
   "rot_in": [
    "test_fremdpruefer.py"
   ],
   "reihen": [
    {
     "reihe": "eval_check.py",
     "exit_code": 0,
     "zeile": "Ergebnis: 49/49 Prüffälle bestanden."
    },
    {
     "reihe": "demo_connector.py",
     "exit_code": 0,
     "zeile": "Ergebnis (HTTP-Gate + Connector): 14/14 Szenarien bestanden."
    },
    {
     "reihe": "test_mcp_proxy.py",
     "exit_code": 0,
     "zeile": "Ergebnis (MCP-Proxy + HTTP-Gate): 15/15 Prüfungen bestanden."
    },
    {
     "reihe": "test_review_funde.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Review-Funde): 29/29 Prüfungen bestanden."
    },
    {
     "reihe": "test_sperre.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Sperre): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_protokoll.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Protokoll): 9/9 Prüfungen bestanden."
    },
    {
     "reihe": "test_ausgang.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Ausgang): 11/11 Prüfungen bestanden."
    },
    {
     "reihe": "test_peec.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Peec-Anbindung): 108/108 Prüfungen bestanden."
    },
    {
     "reihe": "test_grenzen.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Grenzen): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_angriffe.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Angriffe): 47/47 Prüfungen bestanden."
    },
    {
     "reihe": "test_luecken.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Lücken): 41/41 Prüfungen bestanden."
    },
    {
     "reihe": "test_pruefer.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Prüferfunde): 60/60 Prüfungen bestanden."
    },
    {
     "reihe": "test_not_aus.py",
     "exit_code": 0,
     "zeile": "Ergebnis (Not-Aus): 16/16 Prüfungen bestanden."
    },
    {
     "reihe": "test_fremdpruefer.py",
     "exit_code": 1,
     "zeile": "Ergebnis (Fremdprüfer): 50/51 Prüfungen bestanden."
    }
   ]
  }
 ]
};
