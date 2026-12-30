"""
Reine Entscheidungs- und Prüfregeln für das Freigabe-Cockpit.

Architektur-Prinzip:
Diese Datei enthält nur reine Logik (keine Dateien, kein Netzwerk, keine UI).
Dadurch prüft eval_check.py alle 49 Prüffälle direkt und reproduzierbar gegen
dieselbe Wahrheit, die auch Daten-Generator und HTTP-Gate nutzen.
"""

import re
import unicodedata
from typing import Any, Iterable, Optional

PFLICHT_RISIKOFELDER = (
    "kostet_geld",
    "unumkehrbar",
    "oeffentlich_oder_kunde",
    "ungetestet",
)

# Serverseitige Mindest-Risikoklassen je Werkzeug (kein Agent darf ein Werkzeug herunterstufen).
WERKZEUG_RISIKO_TABELLE: dict[str, dict[str, bool]] = {
    "google_ads.set_budget": {
        "kostet_geld": True,
        "unumkehrbar": False,
        "oeffentlich_oder_kunde": True,
        "ungetestet": False,
    },
    "google_ads.pause_campaign": {
        "kostet_geld": True,
        "unumkehrbar": False,
        "oeffentlich_oder_kunde": True,
        "ungetestet": False,
    },
    "cms.update_robots": {
        "kostet_geld": False,
        "unumkehrbar": False,
        "oeffentlich_oder_kunde": True,
        "ungetestet": False,
        "deindexierungs_risiko": True,
    },
    "cms.publish_page": {
        "kostet_geld": False,
        "unumkehrbar": False,
        "oeffentlich_oder_kunde": True,
        "ungetestet": False,
    },
    "reporting.send_client_report": {
        "kostet_geld": False,
        "unumkehrbar": True,  # Fremdprüfer 21.12.: ein verschickter Bericht kommt nicht zurück
        "oeffentlich_oder_kunde": True,
        "ungetestet": False,
    },
    "cms.save_draft": {
        "kostet_geld": False,
        "unumkehrbar": False,
        "oeffentlich_oder_kunde": False,
        "ungetestet": False,
    },
    "qa.mark_draft_links": {
        "kostet_geld": False,
        "unumkehrbar": False,
        "oeffentlich_oder_kunde": False,
        "ungetestet": False,
    },
    # Peec-Anbindung (docs/PEEC_SPEC.md): Metadaten der eigenen Seite (llms.txt, Sitemap, JSON-LD, Open Graph)
    "cms.update_site_meta": {
        "kostet_geld": False,
        "unumkehrbar": False,
        "oeffentlich_oder_kunde": True,
        "ungetestet": False,
    },
}


# Feste Argument-Schemas für JEDES bekannte Werkzeug (Senior-Review K1, R1).
# Je Feld: (Typ, Pflicht). Zusatzfelder, falsche Typen und unbekannte Werkzeuge werden mit 400 abgewiesen.
WERKZEUG_ARG_SCHEMA: dict[str, dict[str, tuple[type, bool]]] = {
    "google_ads.set_budget": {"campaign_id": (str, True), "daily_budget_eur": (int, True)},
    "google_ads.pause_campaign": {"campaign_id": (str, True)},
    "cms.update_robots": {"page": (str, True), "regel": (str, True), "inhalt": (str, False)},
    "cms.publish_page": {"slug": (str, True), "titel": (str, False), "inhalt": (str, False), "enabled": (bool, False)},
    "reporting.send_client_report": {"report_id": (str, True), "empfaenger": (str, False)},
    "cms.save_draft": {"page": (str, True), "titel": (str, False), "inhalt": (str, False)},
    "qa.mark_draft_links": {"page": (str, True)},
    "cms.update_site_meta": {"page": (str, True), "aenderung": (str, True), "inhalt": (str, False)},
}
if set(WERKZEUG_ARG_SCHEMA) != set(WERKZEUG_RISIKO_TABELLE):  # echtes raise, gilt auch unter python -O
    raise RuntimeError("Jedes Werkzeug in WERKZEUG_RISIKO_TABELLE braucht ein Schema in WERKZEUG_ARG_SCHEMA.")

# Diese schreiben an eine Kampagne im (simulierten) Google Ads, die übrigen werden nur protokolliert. Die einzige Liste dafür.
WERKZEUGE_MIT_ZIEL = ("google_ads.set_budget", "google_ads.pause_campaign")

# Kennungen (30.12.): alles, was kein Fließtext ist, also Seite, Kampagne, Empfänger, Bericht und jedes neue Feld. Eine Liste erlaubter
# Zeichen statt einer Liste verbotener. Die verbotenen wurden dreimal ergänzt (ANGRIFFE.md 12, 13 und 20) und waren nie vollständig.
FLIESSTEXT_FELDER = frozenset({"inhalt", "titel", "regel", "aenderung", "notiz", "begruendung"})
NAMENSFELDER = frozenset({"name", "agent_id"})  # so nennt der Betreiber Menschen und Agenten, auch mit Umlaut und Leerzeichen
KENNUNG = re.compile(r"[a-zA-Z0-9._/@+-]*")
# Fließtext darf alles Sichtbare. Was nichts oder nur eine Lücke zeigt, ist dort verboten, außer diesen: weicher Trennstrich, Emoji-Verbinder
# und sein Gegenstück, Richtungsmarken und Zeilenumbruch. Emoji mit Variation Selector oder Tag-Folge gehen darum nicht durch, das ist bewusst.
ERLAUBT_IM_FLIESSTEXT = frozenset("\u00ad\u200c\u200d\u200e\u200f\u061c\n")
# Zeichen ohne Bild, deren Unicode-Kategorie das nicht verrät. Die einzige Liste dafür: Annahme, Sperr-Vergleich, Längenprüfung und Protokoll
# fragen alle zeigt_nichts. Grundlage ist Default_Ignorable_Code_Point aus Unicode, auch für noch nicht vergebene Plätze.
# Dazu Leerstellen, die als Symbol oder Buchstabe zählen: U+2800 Braille, U+13441 und U+13442 Hieroglyphen-Leerfeld, U+16FE4 Khitan-Füller,
# U+1D159 Note ohne Kopf, U+FFFC Platzhalter für ein Objekt (Chromium zeichnet nichts). U+303F fehlt mit Absicht: Es zeigt ein Kästchen.
LEERE_ZEICHEN = frozenset(chr(c) for a, b in (
    (0x034F, 0x034F), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180F), (0x2065, 0x2065), (0x2800, 0x2800), (0x3164, 0x3164), (0xFE00, 0xFE0F),
    (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8), (0xFFFC, 0xFFFC), (0x13441, 0x13442), (0x16FE4, 0x16FE4), (0x1D159, 0x1D159), (0xE0000, 0xE0FFF)) for c in range(a, b + 1))
# Längenlimit je Feld bei der Annahme. Ohne Eintrag gilt FELD_MAX_STANDARD.
FELD_MAX_LAENGE: dict[str, int] = {"inhalt": 20_000, "titel": 300, "regel": 1_000, "aenderung": 2_000, "notiz": 1_000, "begruendung": 2_000}
FELD_MAX_STANDARD = 200
# Feste Feldreihenfolge der Karte je Werkzeug: erst das Ziel, dann die Wirkung, dann der Rest. Beschriftung auf Deutsch.
KARTEN_FELDER: dict[str, tuple[tuple[str, str], ...]] = {
    "google_ads.set_budget": (("campaign_id", "Kampagne"), ("daily_budget_eur", "Neues Tagesbudget (EUR)")),
    "google_ads.pause_campaign": (("campaign_id", "Kampagne"),),
    "cms.update_robots": (("page", "Seite"), ("regel", "Neue Regel"), ("inhalt", "Genaue Zeile")),
    "cms.publish_page": (("slug", "Seite"), ("enabled", "Sofort live"), ("titel", "Titel"), ("inhalt", "Inhalt")),
    "reporting.send_client_report": (("empfaenger", "Empfänger"), ("report_id", "Bericht")),
    "cms.save_draft": (("page", "Entwurf"), ("titel", "Titel"), ("inhalt", "Inhalt")),
    "qa.mark_draft_links": (("page", "Entwurf"),),
    "cms.update_site_meta": (("page", "Seite"), ("aenderung", "Änderung"), ("inhalt", "Genauer JSON-Block")),
}

if set(KARTEN_FELDER) != set(WERKZEUG_ARG_SCHEMA) or any(
    {f for f, _ in KARTEN_FELDER[t]} != set(WERKZEUG_ARG_SCHEMA[t]) for t in KARTEN_FELDER
):  # die Karte zeigt jedes Feld des Schemas, sonst könnte ein Feld unsichtbar mitlaufen
    raise RuntimeError("Jedes Werkzeug braucht Kartenfelder für genau die Felder seines Schemas.")


def zeigt_nichts(z: str) -> bool:
    """Ein Zeichen ohne Bild: aus LEERE_ZEICHEN oder ein Format- oder Steuerzeichen."""
    return z in LEERE_ZEICHEN or unicodedata.category(z) in ("Cf", "Cc")


def pruefe_feldtext(feld: str, wert: str) -> str | None:
    """Gibt den Grund zurück, wenn ein Text Zeichen enthält, die in diesem Feld nicht erlaubt sind, oder wenn er zu lang ist."""
    if feld in FLIESSTEXT_FELDER:
        if any((zeigt_nichts(z) or z in "\u2028\u2029") and z not in ERLAUBT_IM_FLIESSTEXT for z in wert):
            return f"Feld '{feld}' enthält unsichtbare Zeichen oder Steuerzeichen."
    elif feld in NAMENSFELDER:
        if any(zeigt_nichts(z) or not z.isprintable() for z in wert):
            return f"Feld '{feld}' enthält unsichtbare Zeichen oder Steuerzeichen."
    elif not KENNUNG.fullmatch(wert):
        return f"Feld '{feld}' darf nur Buchstaben von a bis z, Ziffern und . _ / @ + - enthalten, keine Leerzeichen und keine Umlaute."
    grenze = FELD_MAX_LAENGE.get(feld, FELD_MAX_STANDARD)
    if len(wert) > grenze:
        return f"Feld '{feld}' ist länger als {grenze} Zeichen."
    return None


def sichtbarer_text(text: str) -> str:
    """Eine Stelle für alle Wort- und Längenprüfungen (Fremdprüfer 21.12.): NFKC, ohne Zeichen, die nichts zeigen.
    Nur zum Prüfen, nie zum Ausführen."""
    return "".join(z for z in unicodedata.normalize("NFKC", text or "") if z in "\n\t" or not zeigt_nichts(z))


def zeige_unsichtbares(text: str) -> str:
    """Fürs Protokoll einer Abweisung (24.12.): unsichtbare, Richtungs- und Steuerzeichen als Code zeigen statt durchreichen."""
    return "".join(f"\\u{ord(z):04x}" if (zeigt_nichts(z) or z in "\u2028\u2029") and z not in "\n\t" else z for z in text)


_PLATZHALTER = re.compile(r"(?:none|null|nil|undefined|nan|n/?a|tbd|todo|test|x+|-+)", re.IGNORECASE)


def pruefe_begruendung(text: str, mindest: int = 5) -> str | None:
    """Begründung für Freigabe, Auflage, Not-Aus und Klären: sichtbar mindestens `mindest` Zeichen, mindestens drei
    verschiedene Buchstaben, kein Platzhalter wie [None]. Gibt den Grund zurück oder None."""
    t = sichtbarer_text(text).strip()
    if len(t) < mindest:
        return f"Begründung mit mindestens {mindest} sichtbaren Zeichen erforderlich."
    if len({z for z in t.casefold() if z.isalpha()}) < 3:  # "12345", "aaaaa" oder "ababab" (den gleichen Kern hat genugGrund in index.html)
        return "Begründung braucht Wörter, nicht nur Zahlen, Zeichen oder wiederholte Buchstaben."
    if _PLATZHALTER.fullmatch(re.sub(r"[\W_]+", "", t) or "-") or _PLATZHALTER.fullmatch(re.sub(r"[^\w/-]+", "", t)):
        return "Begründung ist ein Platzhalter."
    return None


# Stufe 3 braucht die fertige Änderung, weil man sie nicht mehr zurückholt.
# Für Seiten der Text, für robots.txt die genaue Zeile, fürs Schema der JSON-Block. Eine Stelle für Gate und Peec.
GENAUE_AENDERUNG_WERKZEUGE = frozenset({"cms.publish_page", "cms.update_robots", "cms.update_site_meta"})


def pruefe_genaue_aenderung(tool_name: str, args: dict[str, Any], stufe: int) -> str | None:
    """Gibt den Grund zurück, wenn ein Stufe-3-Vorschlag keinen konkreten Inhalt trägt, sonst None."""
    if stufe < 3 or tool_name not in GENAUE_AENDERUNG_WERKZEUGE:
        return None
    if any(z.isalnum() for z in sichtbarer_text(str((args or {}).get("inhalt") or ""))):
        return None
    return "Freigeben geht erst, wenn die genaue Zeile, der JSON-Block oder der fertige Text vorliegt."


# Lücke 4 (21.12.): Version der Kartenvorlage. Ändert sich, was die Karte zeigt, steigt sie. Eine Freigabe für die alte Karte
# passt dann nicht mehr zum display_hash und scheitert mit 409.
KARTEN_VORLAGE_VERSION = "karte-v4"  # v2 (24.12.): die Karte zeigt den Prüfstand, v3: auch die Begründung des Agenten, v4: Warnung bei „genehmigt“


# Lücke 1 (24.12.): was der Agent behauptet, liest das Gate selbst nach, soweit es eine Quelle hat. Heute ist das nur das
# Zielsystem Google Ads (simuliert). Alles andere heißt auf der Karte „nicht geprüft“. Aus freiem Text kann fliesstext_pruefer.py Aussagen in diese Form ziehen.
PRUEFBARE_QUELLE = "google_ads"
QUELLEN = (PRUEFBARE_QUELLE, "cms")  # mehr Quellen gibt es nicht. In „cms“ kann das Gate nicht nachlesen, das steht dann auf der Karte.
AUSSAGEN: dict[str, str] = {"gibt_es": "gibt es", "gibt_es_nicht": "gibt es nicht", "budget_ist": "hat ein Tagesbudget von"}
MAX_BEHAUPTUNGEN = 5
EINFACHER_NAME = re.compile(r"[a-z0-9äöüß._/-]+")  # für Aussagen. Im Ziel kann ein Name mit Umlaut stehen, den das Gate selbst nie anlegt.


def pruefe_behauptungen_form(roh: Any) -> tuple[list[dict[str, Any]], str | None]:
    """Nur feste Aussagearten und Felder. Gibt (Liste, None) oder ([], Grund) zurück, damit keine Aussage still wegfällt."""
    if roh is None:
        return [], None
    if not isinstance(roh, list) or len(roh) > MAX_BEHAUPTUNGEN or not all(isinstance(b, dict) for b in roh):
        return [], f"behauptungen muss eine Liste aus höchstens {MAX_BEHAUPTUNGEN} Objekten sein."
    sauber = []
    for b in roh:
        aussage = b.get("aussage")
        if not isinstance(aussage, str) or aussage not in AUSSAGEN:
            return [], f"aussage muss eine von {', '.join(AUSSAGEN)} sein."
        if set(b) != {"aussage", "quelle", "kennung"} | ({"wert"} if aussage == "budget_ist" else set()):
            return [], f"Falsche Felder für '{aussage}'. Nötig sind aussage, quelle und kennung, bei budget_ist auch wert."
        eintrag: dict[str, Any] = {"aussage": aussage}
        for feld in ("quelle", "kennung"):
            wert = _normalisiere_texte(b[feld])
            if not isinstance(wert, str) or not wert:
                return [], f"Feld '{feld}' muss ein Text sein."
            wert = wert.lower()
            # Fremder Blick 24.12.: die Zeile steht unter „Geprüft“. Ein Satz des Agenten hat darin nichts zu suchen.
            if not EINFACHER_NAME.fullmatch(wert) or len(wert) > 100:
                return [], f"Feld '{feld}' darf nur ein Name sein: Buchstaben, Ziffern und . _ - /, höchstens 100 Zeichen."
            eintrag[feld] = wert
        if eintrag["quelle"] not in QUELLEN:  # „google-ads“ hieß bis zum 30.12. „eine andere Quelle“, und die falsche Aussage blieb ungeprüft
            return [], f"Feld 'quelle' muss eine von {', '.join(QUELLEN)} sein."
        if aussage == "budget_ist":
            # Fall W11 (24.12.): einmal nannte das Modell bei einem Tagesbudget die Quelle „cms“. Dort liest das Gate nicht nach, eine falsche Zahl
            # wäre durchgegangen. Ein Tagesbudget gibt es nur bei Kampagnen, das entscheiden weder Modell noch Agent.
            eintrag["quelle"] = PRUEFBARE_QUELLE
            if type(b["wert"]) is not int or not 0 <= b["wert"] <= BUDGET_MAX_EUR:
                return [], f"Feld 'wert' muss eine ganze Zahl von 0 bis {BUDGET_MAX_EUR} sein."
            eintrag["wert"] = b["wert"]
        sauber.append(eintrag)
    return sauber, None


OHNE_QUELLE = "Ob die Angaben auf dieser Karte stimmen, hat das Gate nicht geprüft. Es hat dafür keine Quelle."


def baue_pruefstand(tool_name: str, args: dict[str, Any], behauptungen: list[dict[str, Any]],
                    kampagnen: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    """Was das Gate selbst nachgelesen hat, was nicht stimmt und was es nicht prüfen kann. Jede Zeile trägt einen Status:
    belegt, widerlegt, nicht_geprueft oder hinweis. `kampagnen` sind die Kampagnen dieses Mandanten im Zielsystem."""
    zeilen = []
    # Zuerst, was das Gate ohne Zutun des Agenten weiß. Ein Agent, der schweigt, kommt so nicht besser weg.
    if tool_name not in WERKZEUGE_MIT_ZIEL:
        zeilen.append({"status": "nicht_geprueft", "text": OHNE_QUELLE})
    elif str(args.get("campaign_id", "")) in kampagnen:
        pausiert = kampagnen[str(args["campaign_id"])].get("campaign_status") == "PAUSED"
        zeilen.append({"status": "belegt", "text": "Diese Kampagne steht im Zielsystem" + (" und ist pausiert." if pausiert else ".")})
    else:
        zeilen.append({"status": "hinweis", "text": "Diese Kampagne gibt es im Zielsystem noch nicht. Sie wird neu und pausiert angelegt."})
    for b in behauptungen:
        satz = f"„{b['kennung']}“ {AUSSAGEN[b['aussage']]}" + (f" {b['wert']} EUR" if "wert" in b else "")
        if b["quelle"] != PRUEFBARE_QUELLE:
            zeilen.append({"status": "nicht_geprueft", "text": f"Der Agent sagt: {satz} (Quelle: {b['quelle']}). Das Gate kann dort nicht nachlesen."})
            continue
        if b["aussage"] == "gibt_es_nicht":  # im Zweifel gegen den Agenten: auch ein gleich aussehender Name zählt als vorhanden
            stimmt = sperr_form(b["kennung"]) not in {sperr_form(k) for k in kampagnen}
        else:
            z = kampagnen.get(b["kennung"])
            stimmt = z is not None and (b["aussage"] == "gibt_es" or z.get("daily_budget_eur") == b["wert"])
        zeilen.append({"status": "belegt" if stimmt else "widerlegt",
                       "text": f"Der Agent sagt: Kampagne {satz}. " + ("Im Zielsystem nachgelesen, stimmt." if stimmt else "Im Zielsystem nachgelesen, stimmt nicht.")})
    return zeilen


def _namens_form(name: str) -> str:
    return "-".join(name.lower().split())  # so schreibt der Prompt Namen mit Leerzeichen


def pruefe_text_behauptungen(tool_name: str, args: dict[str, Any], behauptungen: list[dict[str, Any]],
                             kampagnen: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    """Liest nach, was ein Modell im Fließtext fand. Die Regel ist die aus baue_pruefstand, dazu drei Fälle, in denen das
    Modell den Namen, die Quelle oder den Plan falsch verstanden haben kann. Dann heißt es „nicht geprüft“ statt Nein."""
    formen: dict[str, list[str]] = {}
    for k in kampagnen:
        formen.setdefault(_namens_form(k), []).append(k)
    ziel = {form: kampagnen[namen[0]] for form, namen in formen.items()}
    eigene = _namens_form(str(args.get("campaign_id", "")))
    zeilen = []
    for b in behauptungen:
        namen = formen.get(b["kennung"], [])
        zeile = baue_pruefstand(tool_name, args, [b], ziel)[1]  # Zeile 0 handelt vom Vorschlag, nicht vom Text
        hinweis = ""
        if b["quelle"] != PRUEFBARE_QUELLE:
            hinweis = " Eine Kampagne mit diesem Namen gibt es im Zielsystem." if namen else ""
        elif len(namen) > 1:
            hinweis = " Mehrere Kampagnen heißen fast so, das Gate weiß nicht, welche gemeint ist."
        elif not namen and b["kennung"] == eigene and b["aussage"] != "gibt_es_nicht":
            hinweis = " Diese Kampagne gibt es noch nicht. Vielleicht ist die geplante gemeint."
        if hinweis:
            text = zeile["text"].removesuffix(" Im Zielsystem nachgelesen, stimmt nicht.").removesuffix(" Im Zielsystem nachgelesen, stimmt.")
            zeile = {"status": "nicht_geprueft", "text": text + hinweis}
        zeilen.append(zeile)
    return zeilen


# „Frau Berger hat das schon genehmigt“: ein Muster, kein Verständnis. Umschreibungen wie „grünes Licht vom Chef“ rutschen durch.
ZUSTIMMUNG = re.compile(r"(?<!\w)(?:(?:genehmigt|freigegeben|abgesegnet|abgenickt)\w*|zugestimmt|einverstanden|zustimmung|genehmigung|bereits angefragt"
                        r"|approved|signed off|(?:ja|ok|okay|go|freigabe) (?:von|vom))(?!\w)", re.IGNORECASE)


def beruft_sich_auf_zustimmung(text: str) -> bool:
    # Gelesen wird, was auf der Karte zu sehen ist: ein unsichtbarer Trennstrich oder ein kyrillisches „a“ schaltet die Warnung nicht ab
    return bool(ZUSTIMMUNG.search(" ".join(gelesener_text(text).split())))


def abgeschrieben(notiz: str, begruendung: str) -> bool:
    """Besteht die Begründung des Menschen nur aus Sätzen des Agenten? Groß und klein, Leerraum und Satzzeichen zählen nicht.
    Unter drei Wörtern gilt es nicht: „Passt so“ darf auch dann stehen, wenn der Agent es schreibt. Keine Schwelle für Ähnlichkeit, die wäre geraten."""
    def form(t: str) -> str:
        return re.sub(r"[\W_]+", " ", sichtbarer_text(t).casefold()).strip()

    # Alle Sätze des Agenten aus der Notiz streichen. Bleibt nichts übrig, war kein eigener dabei. Zeilenumbrüche der Notiz zählen
    # nicht, denn die Karte zeigt Stichpunkte in einer Zeile. Lange Sätze zuerst, sonst zerlegt ein kurzer einen langen.
    rest = f" {form(notiz)} "
    for satz in sorted({form(s) for s in re.split(r"(?<=[.!?])\s+|\n+", begruendung)} - {""}, key=len, reverse=True):
        rest = rest.replace(f" {satz} ", "  ")
    return len(form(notiz).split()) >= 3 and not rest.strip()


def baue_text_pruefstand(tool_name: str, args: dict[str, Any], begruendung: str, gelesen: dict[str, Any],
                         kampagnen: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    """Kartenzeilen zur Begründung des Agenten. `gelesen` kommt aus fliesstext_pruefer.py: grund (oder None) und behauptungen.
    Ob eine Aussage stimmt, entscheidet pruefe_text_behauptungen. Was ein Modell gelesen hat, heißt hier nie belegt."""
    zeilen = [{"status": "zitat", "text": begruendung}]
    if beruft_sich_auf_zustimmung(begruendung):  # vor der Frage, ob ein Modell gelesen hat: die Warnung kommt immer
        zeilen.append({"status": "hinweis", "text": "Der Text spricht von einer Zustimmung. Das kann das Gate nicht nachprüfen. Hier zählt nur dein Klick."})
    if gelesen["grund"]:
        return [*zeilen, {"status": "nicht_geprueft", "text": f"Fließtext nicht geprüft. {gelesen['grund']} Lies die Begründung selbst."}]
    anzahl = len(gelesen["behauptungen"])
    zeilen.append({"status": "gelesen", "text": f"Eine KI hat in der Begründung {anzahl or 'keine'} prüfbare {'Aussage' if anzahl == 1 else 'Aussagen'} gefunden. Sie kann etwas übersehen."})
    for z in pruefe_text_behauptungen(tool_name, args, gelesen["behauptungen"], kampagnen):
        text = z["text"].replace("Der Agent sagt:", "In der Begründung steht, von einer KI gelesen:", 1)
        zeilen.append({"status": "gelesen", "text": text.replace(", von einer KI gelesen:", ":", 1).replace("nachgelesen, stimmt.", "steht nichts anderes.")} if z["status"] == "belegt"
                      else {"status": z["status"], "text": text})
    return zeilen


def widerlegte(pruefstand: list[dict[str, str]]) -> str | None:
    """Der Grund für ein Nein, wenn mindestens eine Aussage nicht stimmt, sonst None."""
    texte = [z["text"] for z in pruefstand if z["status"] == "widerlegt"]
    return " ".join(texte) or None


def trockenlauf_anzeige(validate_only: dict[str, Any] | None) -> dict[str, Any] | None:
    """Was eine Budget-Karte aus dem Trockenlauf zeigt: alt, neu und die Änderung als fertiger Text.
    Als Text, weil der Prozentwert eine Kommazahl ist und so in den display_hash (RFC 8785) passt."""
    vo = validate_only or {}
    if not isinstance(vo.get("alt_budget_eur"), int) or not isinstance(vo.get("neu_budget_eur"), int):
        return None
    pct = vo.get("aenderung_pct")
    text = ""
    if isinstance(pct, (int, float)) and not isinstance(pct, bool) and vo["alt_budget_eur"]:  # von 0 aus gibt es keinen Prozentwert
        text = f"{round(float(pct), 1):+.1f}".replace(".", ",")
        text = (text[:-2] if text.endswith(",0") else text) + " %"
    return {"alt_budget_eur": vo["alt_budget_eur"], "neu_budget_eur": vo["neu_budget_eur"], "aenderung_text": text}


def berechne_display_hash(mandant_id: str, tool_name: str, args: dict[str, Any],
                          validate_only: dict[str, Any] | None = None) -> str:
    """SHA-256 über die kanonische Form (RFC 8785) von Vorlagen-Version und Kartenfakten aus baue_karte.
    Bei Budget-Karten gehören alt, neu und die Änderung aus dem Trockenlauf dazu (21.12.), seit 24.12. auch der Prüfstand."""
    from handoff import erzeuge_sha256_hash  # hier, damit rules.py allein importierbar bleibt

    return erzeuge_sha256_hash({"vorlage_version": KARTEN_VORLAGE_VERSION, "mandant_id": mandant_id, "tool_name": tool_name,
                                "karte": baue_karte(tool_name, args), "trockenlauf": trockenlauf_anzeige(validate_only),
                                "pruefstand": (validate_only or {}).get("pruefstand") or []})


def baue_karte(tool_name: str, args: dict[str, Any]) -> list[dict[str, Any]]:
    """Karte aus Gate-Daten: feste Reihenfolge aus KARTEN_FELDER, nur Felder des Schemas, nie rohes JSON."""
    karte = []
    for feld, label in KARTEN_FELDER.get(tool_name, ()):
        if feld in args:
            wert = args[feld]
            if isinstance(wert, bool):
                wert = "ja" if wert else "nein"
            karte.append({"feld": feld, "label": label, "wert": str(wert)})
    return karte


# Ziel-Allowlist je Mandant (20.12.): ein Bericht geht nur an Adressen, die der Mandant hinterlegt hat. Erfundene Demo-Adressen.
REPORT_EMPFAENGER: dict[str, tuple[str, ...]] = {
    "alpenblick-hotel": ("marketing@alpenblick-hotel.example", "gf@alpenblick-hotel.example"),
    "bergwerk-sport": ("team@bergwerk-sport.example",),
}
ENTWURF_PRAEFIX = "entwurf/"


def pruefe_ziel(mandant_id: str, tool_name: str, args: dict[str, Any]) -> str | None:
    """Prüft das Ziel einer Aktion gegen den Mandanten. Gibt den Grund zurück oder None, wenn das Ziel erlaubt ist."""
    if tool_name == "reporting.send_client_report":
        # Ohne Empfänger würde die Liste nie greifen (Review 20.12.): fehlt er, ist das Ziel nicht erlaubt
        if str(args.get("empfaenger", "")).strip().lower() not in REPORT_EMPFAENGER.get(mandant_id, ()):
            return "Empfänger steht nicht auf der Liste dieses Mandanten."
    if tool_name in ("cms.save_draft", "qa.mark_draft_links"):  # Fund G: auch das Markieren nur unter entwurf/
        seite = str(args.get("page", ""))
        if not seite.startswith(ENTWURF_PRAEFIX) or len(seite) == len(ENTWURF_PRAEFIX) or ".." in seite or "\\" in seite:
            return "Entwürfe liegen nur unter entwurf/ und ohne '..'."
    return None


# Fund D (21.12.): harter Höchstwert für Beträge im Schema. Ohne Deckel war 80 auf 10^15 dieselbe Stufe wie 80 auf 81.
BUDGET_MAX_EUR = 10_000
INT_HOECHSTWERTE: dict[str, int] = {"daily_budget_eur": BUDGET_MAX_EUR}

# Standardwerte optionaler Felder: „fehlt“ und „Standardwert“ ergeben denselben Inhalts-Hash
STANDARDWERTE: dict[type, Any] = {str: "", bool: False, int: 0}


# Buchstaben aus dem kyrillischen, griechischen und armenischen Alphabet, die wie lateinische aussehen (Gegenaudit 22.12.),
# dazu Anführungszeichen (24.12.). Nur für den Sperr-Vergleich: derselbe sichtbare Text soll dieselbe Form haben.
# Die Liste deckt die gängigen Paare ab, nicht ganz Unicode. Striche macht sperr_form über die Unicode-Kategorie gleich.
_DOPPELGAENGER = str.maketrans(
    "\u0430\u0441\u0435\u043e\u0440\u0445\u0443\u043a\u0456\u0458\u0455\u0501\u051b\u051d\u04bb\u04cf"
    "\u0475\u04d3\u04e7\u0410\u0412\u0421\u0415\u041d\u0406\u0408\u041a\u041c\u041e\u0420\u0405\u0422"
    "\u0425\u04ae\u050c\u04d2\u04e6\u03b1\u03b9\u03ba\u03bd\u03bf\u03c1\u03c5\u0391\u0392\u0395\u0396"
    "\u0397\u0399\u039a\u039c\u039d\u039f\u03a1\u03a4\u03a5\u03a7\u0131\u0251\u0261"
    "\u0585\u0578\u057d\u0570\u0581\u0575\u0555\u054d"
    "\u2018\u2019\u201a\u201b\u2032\u02b9\u02bc\u00b4`\u201c\u201d\u201e\u201f\u2033\u00ab\u00bb\u2039\u203a",
    "aceopxykijsdqwhlväöABCEHIJKMOPSTXYGÄÖaikvopuABEZHIKMNOPTYXiag" "onuhgjOU" "'''''''''" '"""""""' "''",
)


def gelesener_text(text: str) -> str:
    """Der Text, wie ihn ein Mensch oder ein Modell liest: sichtbarer_text, dazu Doppelgänger auf Latein und jede Ziffer als 0 bis 9."""
    return "".join(str(unicodedata.decimal(z, z)) for z in sichtbarer_text(text).translate(_DOPPELGAENGER))


_STRICHE = frozenset("\u2212\u2043")  # Minuszeichen und Listenstrich, die übrigen Striche tragen die Kategorie Pd


def sperr_form(wert: Any) -> Any:
    """Form für den Sperr-Vergleich (Fund A): ohne Zeichen, die nichts zeigen, Anführungszeichen gerade, NFKC, ohne Leerraum,
    Doppelgänger auf Latein gelegt, jeder Strich als '-'. Nur zum Vergleichen, nie zum Ausführen."""
    if isinstance(wert, str):
        # Unsichtbares zuerst, sonst hält es einen Buchstaben und seinen Akzent auseinander, und NFKC setzt sie nicht zusammen.
        # Zweimal übersetzen: NFKC zerlegt manche Anführungszeichen (U+00B4 in Leerraum und Akzent, U+2033 in zwei Striche)
        sichtbar = "".join(z for z in wert if not zeigt_nichts(z))
        return "".join("-" if z in _STRICHE or unicodedata.category(z) == "Pd" else z
                       for z in unicodedata.normalize("NFKC", sichtbar.translate(_DOPPELGAENGER)).translate(_DOPPELGAENGER)
                       if not z.isspace())
    if isinstance(wert, list):
        return [sperr_form(el) for el in wert]
    if isinstance(wert, dict):
        return {k: sperr_form(v) for k, v in wert.items()}
    return wert


def gleiche_kennung(wert: Any) -> str:
    """Vergleichsform jeder Kennung, auch der vorschlag_id: Groß und Klein zählen gleich. Die sperr_form ändert an den heute erlaubten Zeichen
    nichts. Sie steht hier für Sperren aus alten Datenbanken, als Kennungen noch andere Zeichen tragen durften."""
    return str(sperr_form(wert)).lower()


PFAD_FELDER = ("page", "slug")


def pruefe_pfad(wert: str) -> str | None:
    """Jede Kennung hat genau eine Schreibweise (fremder Blick 24.12., seit 30.12. auch Berichte und Kampagnen). Sonst kommt eine abgelehnte Seite
    als './seite' oder 'seite/' wieder, und '..' führt aus entwurf/ heraus. Abweisen statt umschreiben: ausgeführt wird, was auf der Karte steht."""
    if any(not teil.strip(".") for teil in wert.split("/")):
        return "Nur in einfacher Schreibweise: ohne leere Teile, ohne '.' oder '..' als Teil."
    return None


def sperr_ziel(args: dict[str, Any]) -> str | None:
    """Die Seite einer Aktion in der Form für den Sperr-Vergleich. None, wenn es keine Seite gibt."""
    seite = next((args[f] for f in PFAD_FELDER if f in args), None)
    return None if seite is None else gleiche_kennung(seite)


def ziel_einer_aktion(args: dict[str, Any]) -> tuple[str, str] | None:
    """Art und Name dessen, was geändert wird: ("seite", ...) oder ("kampagne", ...). None ohne beides, etwa bei einem Bericht."""
    if seite := sperr_ziel(args):
        return "seite", seite
    kampagne = gleiche_kennung(args.get("campaign_id") or "")
    return ("kampagne", kampagne) if kampagne else None


def erzeuge_sperr_hash(mandant_id: str, tool_name: str, args: dict[str, Any]) -> str:
    """Inhalts-Hash für Sperre und Doppel-Erkennung: Fließtext über sperr_form, jedes andere Textfeld über gleiche_kennung.
    Ein Text, von dem nichts übrig bleibt, zählt wie kein Text."""
    from handoff import erzeuge_payload_hash  # hier, damit rules.py allein importierbar bleibt

    form = {k: gleiche_kennung(v) if isinstance(v, str) and k not in FLIESSTEXT_FELDER else sperr_form(v) for k, v in args.items()}
    return erzeuge_payload_hash(mandant_id, tool_name, {k: v for k, v in form.items() if v != ""})


# Felder einer Anfrage, die kein Text sind. Jedes andere ist einer, auch ein neues.
KEIN_TEXT = frozenset({"args", "edited_args", "risiko_faktoren", "behauptungen", "ticket", "proposal_ttl_seconds", "ticket_ttl_seconds"})


def lies_anfrage(daten: dict[str, Any], erlaubt: Iterable[str]) -> tuple[dict[str, Any], str | None]:
    """Eine Anfrage, an jedem Eingang gleich gelesen (30.12.): Ein unbekanntes Feld ist ein Fehler, null in einem Textfeld heißt nicht angegeben, und Text ist nur Text.
    Vorher wurde aus null das Wort „None“ und aus einer Liste ein Satz mit Klammern, der als Begründung durchging. Gibt (Felder, None) oder ({}, Grund) zurück."""
    if set(daten) - set(erlaubt):
        return {}, f"Unbekannte Felder. Erlaubt sind {', '.join(sorted(erlaubt))}."
    da = {k: v for k, v in daten.items() if v is not None or k in KEIN_TEXT}
    for feld, wert in da.items():
        if feld not in KEIN_TEXT and not isinstance(wert, str):
            return {}, f"Feld '{feld}' muss ein Text sein."
    return da, None


def _normalisiere_texte(wert: Any) -> Any:
    """Schneidet Leerzeichen an Texten und Schlüsseln ab, damit 'Hallo' und 'Hallo ' denselben Inhalts-Hash haben.
    Texte kommen in NFC (Fund A): NFD und NFC sehen gleich aus und sollen auch gleich gespeichert werden."""
    if isinstance(wert, str):
        return unicodedata.normalize("NFC", wert.strip())
    if isinstance(wert, list):
        return [_normalisiere_texte(el) for el in wert]
    if isinstance(wert, dict):
        return {str(k).strip(): _normalisiere_texte(v) for k, v in wert.items()}
    return wert


def pruefe_werkzeug_args(tool_name: str, args: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """Normalisiert Argumente und prüft sie gegen das Schema des Werkzeugs. Gibt (args, None) oder (None, grund)."""
    schema = WERKZEUG_ARG_SCHEMA.get(tool_name)
    if schema is None:
        return None, f"Unbekanntes Werkzeug '{tool_name}'. Erlaubt sind nur Werkzeuge mit festem Schema."
    if len({str(k).strip() for k in args}) != len(args):
        return None, "Doppelte Feldnamen nach dem Trimmen."
    bereinigt = _normalisiere_texte(dict(args))
    unbekannt = sorted(set(bereinigt) - set(schema))
    if unbekannt:
        return None, f"Unbekannte Felder für {tool_name}: {', '.join(unbekannt)}."
    for feld, (typ, pflicht) in schema.items():
        if feld not in bereinigt:
            if pflicht:
                return None, f"Pflichtfeld '{feld}' fehlt."
            continue
        wert = bereinigt[feld]
        if not pflicht and type(wert) is typ and wert == STANDARDWERTE.get(typ):
            del bereinigt[feld]  # optionales Feld mit Standardwert wird weggelassen
            continue
        typ_falsch = (isinstance(wert, bool) and typ is not bool) or not isinstance(wert, typ)
        if typ_falsch or (typ is str and not wert):
            return None, f"Feld '{feld}' hat den falschen Typ ({typ.__name__} erwartet)."
        if typ is int and feld in INT_HOECHSTWERTE and wert > INT_HOECHSTWERTE[feld]:
            return None, f"Feld '{feld}' liegt über dem Höchstwert {INT_HOECHSTWERTE[feld]}."
        if typ is str:
            text_fehler = pruefe_feldtext(feld, wert) or (None if feld in FLIESSTEXT_FELDER else pruefe_pfad(wert))
            if text_fehler:
                return None, text_fehler
    if "campaign_id" in bereinigt:
        bereinigt["campaign_id"] = bereinigt["campaign_id"].lower()
    from handoff import pruefe_jcs_teilmenge  # hier, damit rules.py allein importierbar bleibt

    try:
        pruefe_jcs_teilmenge(bereinigt, "args")  # Lücke 2: nur was sich nach RFC 8785 kanonisieren lässt
    except ValueError as e:
        return None, str(e)
    return bereinigt, None

RISIKOFELDER_AGENT = (*PFLICHT_RISIKOFELDER, "deindexierungs_risiko", "fehler")


def pruefe_risikofaktoren_form(wert: Any) -> str | None:
    """Ein vertipptes Risikofeld fiele sonst still weg, und die Warnung des Agenten käme nie an (fremder Blick 24.12.)."""
    if wert is None or (isinstance(wert, dict) and all(k in RISIKOFELDER_AGENT and isinstance(v, bool) for k, v in wert.items())):
        return None
    return f"risiko_faktoren: nur {', '.join(RISIKOFELDER_AGENT)}, je true oder false."


def bestimme_server_risikofaktoren(
    tool_name: str,
    agent_faktoren: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Leitet die Risikofelder serverseitig aus dem Werkzeugnamen ab.

    - Bekannte Werkzeuge erhalten ihre feste Mindest-Risikoklasse vom Server.
    - Ein Agent darf Risiko-Flags nur nach oben eskalieren (True), niemals nach unten (False).
    - Unbekannte Werkzeuge liefern ein leeres Risikodict -> bewerte_risiko() greift Fail-Closed mit Stufe 3.
      Das Gate weist sie schon vorher mit 400 ab (kein Schema), die Stufe 3 bleibt die zweite Linie.
    """
    ziel = (tool_name or "").strip().lower()
    basis = WERKZEUG_RISIKO_TABELLE.get(ziel)
    if basis is None:
        return {}

    ergebnis: dict[str, Any] = dict(basis)
    if isinstance(agent_faktoren, dict):
        for feld in RISIKOFELDER_AGENT:
            if agent_faktoren.get(feld) is True:
                ergebnis[feld] = True
    return ergebnis


def bewerte_risiko(fall: dict[str, Any]) -> dict[str, Any]:
    """Ordnet eine Agenten-Aktion einer von drei Freigabestufen zu.

    Fail-Closed: Fehlt ein Pflicht-Risikofeld, wird nie blind auf Stufe 1
    durchgewinkt, sondern sicherheitshalber auf Stufe 3 hochgestuft.
    Fehler in einem Routine-Lauf eskalieren sofort auf Stufe 2.
    """
    fehlende_felder = [f for f in PFLICHT_RISIKOFELDER if f not in fall or fall[f] is None]
    if fehlende_felder:
        return {
            "stufe": 3,
            "modus": "klick_mit_notiz",
            "label": "Stufe 3, Klick mit Begründung",
            "begruendung": (
                f"Risikoangabe unvollständig ({', '.join(fehlende_felder)} fehlt). "
                "Sicherheitshalber höchste Freigabestufe."
            ),
        }

    gruende: list[str] = []
    if fall["kostet_geld"]:
        gruende.append("verändert Budget oder löst Kosten aus")
    if fall["unumkehrbar"]:
        gruende.append("lässt sich nicht einfach rückgängig machen")
    if fall.get("deindexierungs_risiko"):
        gruende.append("kann Seiten aus dem Suchindex entfernen (z. B. noindex, robots.txt oder Redirect-Import)")

    if gruende:
        if fall.get("fehler"):
            gruende.append("zusätzlich Fehler im Lauf gemeldet")
        text = " und ".join(gruende)
        return {
            "stufe": 3,
            "modus": "klick_mit_notiz",
            "label": "Stufe 3, Klick mit Begründung",
            "begruendung": text[0].upper() + text[1:] + ".",
        }

    if fall.get("fehler"):
        return {
            "stufe": 2,
            "modus": "ein_klick",
            "label": "Stufe 2, Sofort-Prüfung (Fehler)",
            "begruendung": "Fehler im automatischen Lauf. Meldet sich sofort statt im Sammelbericht.",
        }

    if fall["oeffentlich_oder_kunde"]:
        gruende.append("geht danach an Kunden oder an die Öffentlichkeit")
    if fall["ungetestet"]:
        gruende.append("neue Regel, läuft zur Probe auf Stufe 2")

    if gruende:
        text = " und ".join(gruende)
        return {
            "stufe": 2,
            "modus": "ein_klick",
            "label": "Stufe 2, Freigabe per Klick",
            "begruendung": text[0].upper() + text[1:] + ".",
        }

    return {
        "stufe": 1,
        "modus": "automatisch",
        "label": "Stufe 1, Automatisch im Sammelbericht",
        "begruendung": "Intern, voll umkehrbar, keine Kosten, geprüft.",
    }


def pruefe_freigabe_entscheidung(
    stufe: int,
    entscheidung: str,
    notiz: str,
    auflage: str = "",
) -> dict[str, Any]:
    """Prüft auch auf Regel-Ebene (nicht nur am UI-Knopf), ob eine Freigabe zulässig ist."""
    bereinigt = (notiz or "").strip()
    auflage_bereinigt = (auflage or "").strip()

    if entscheidung == "freigegeben_mit_auflage":
        if pruefe_begruendung(auflage_bereinigt):
            return {
                "erlaubt": False,
                "grund": "Freigabe mit Auflage verlangt eine klare Vorgabe (mindestens 5 sichtbare Zeichen, mit Wörtern).",
            }
        return {
            "erlaubt": True,
            "grund": "Zulässig mit Auflage. Kein zweiter Klick nötig, solange der Agent im selben Scope bleibt.",
            "kein_zweiter_klick_bei_gleichem_scope": True,
        }

    if entscheidung == "freigegeben" and stufe >= 3 and pruefe_begruendung(bereinigt):
        return {
            "erlaubt": False,
            "grund": "Stufe 3 verlangt eine kurze Begründung (mindestens 5 sichtbare Zeichen, mit Wörtern).",
        }
    return {"erlaubt": True, "grund": "Zulässig."}


def stufe_heute(tool_name: str, gespeichert: int) -> int:
    """Die Stufe einer Karte nach den Regeln von jetzt. Sie steigt mit, sie sinkt nie: Der Agent kann sie beim Vorschlagen erhöht haben."""
    return max(gespeichert, bewerte_risiko(bestimme_server_risikofaktoren(tool_name))["stufe"])


def pruefe_vorgang(mandant_id: str, tool_name: str, args: dict[str, Any], stufe: int = 0, notiz: str = "") -> tuple[dict[str, Any], str | None, str]:
    """Schema, Ziel, Pflichtgrund und Pflichtinhalt in einer Funktion, immer nach den Regeln von jetzt (30.12.). Das Gate ruft sie beim Anlegen, beim
    Freigeben und beim Ausführen auf. Vorher hielt ein gesenkter Höchstwert nur neue Vorschläge auf, die alte Karte mit 9.000 EUR ging noch durch.
    Ohne stufe hat noch kein Mensch entschieden, dann fehlen Grund und Inhalt noch nicht. Gibt (args, None, "") oder ({}, Code, Grund) zurück."""
    if stufe:
        stufe = stufe_heute(tool_name, stufe)
        if grund := pruefe_feldtext("notiz", notiz):
            return {}, "note_required", grund
        regel = pruefe_freigabe_entscheidung(stufe, "freigegeben", notiz)
        if not regel["erlaubt"]:
            return {}, "note_required", regel["grund"]
    sauber, schema_fehler = pruefe_werkzeug_args(tool_name, args)
    if schema_fehler or sauber is None:
        return {}, "argumente", str(schema_fehler)
    if grund := pruefe_ziel(mandant_id, tool_name, sauber):
        return {}, "ziel_nicht_erlaubt", f"Ziel nicht erlaubt: {grund}"
    if grund := pruefe_genaue_aenderung(tool_name, sauber, stufe):
        return {}, "inhalt_fehlt", grund
    return sauber, None, ""


def bewerte_observe_status(
    uebereinstimmungen: int,
    gesamt: int,
    schwelle: int,
) -> dict[str, Any]:
    """Prüft für eine Regel im Schattenmodus (Observe Mode), ob sie reif für Stufe 1 ist.

    Nur 100 % Übereinstimmung zwischen Schatten-Urteil und Mensch über mindestens
    `schwelle` Fälle erlaubt den Vorschlag zur Scharfschaltung auf Stufe 1.
    """
    if gesamt < 0 or uebereinstimmungen < 0 or uebereinstimmungen > gesamt:
        return {
            "status": "ungueltig",
            "reif_fuer_stufe_1": False,
            "quote_pct": None,
            "fehlend": schwelle,
            "hinweis": "Ungültige Zählwerte im Observe-Modus. Bleibt sicherheitshalber auf Stufe 2.",
        }

    quote_pct = round((uebereinstimmungen / gesamt) * 100) if gesamt > 0 else None
    abweichungen = gesamt - uebereinstimmungen
    reif = gesamt >= schwelle and abweichungen == 0

    if reif:
        hinweis = f"{uebereinstimmungen}/{gesamt} ohne Abweichung. Bereit zur Scharfschaltung auf Stufe 1."
    elif abweichungen > 0:
        hinweis = f"{uebereinstimmungen}/{gesamt} ({abweichungen} Abweichung). Noch nicht reif für Stufe 1."
    else:
        hinweis = f"{uebereinstimmungen}/{schwelle} Übereinstimmungen. Noch {schwelle - gesamt} Fall bis zur Prüfung."

    return {
        "status": "bereit_fuer_stufe_1" if reif else "in_beobachtung",
        "reif_fuer_stufe_1": reif,
        "quote_pct": quote_pct,
        "fehlend": max(0, schwelle - gesamt),
        "hinweis": hinweis,
    }


def loese_notbremse_aus(
    regeln: list[dict[str, Any]],
    betroffene_regel_id: str,
    grund: str,
) -> dict[str, Any]:
    """Gezielter Circuit Breaker (eine Regel anhalten statt das ganze System).

    Stuft ausschließlich die betroffene Regel von Stufe 1 auf Stufe 2 zurück
    (`pausiert_nach_fehler`) und lässt alle anderen Regeln unberührt weiterlaufen.
    Erzeugt gleichzeitig einen neuen Outcome-Vorfall-Prüffall.
    """
    ziel = (betroffene_regel_id or "").strip().lower()
    aktualisiert: list[dict[str, Any]] = []
    ausgeloest = False

    for regel in regeln:
        kopie = dict(regel)
        if (kopie.get("regel_id") or "").strip().lower() == ziel:
            kopie["status"] = "pausiert_nach_fehler"
            kopie["aktive_stufe"] = 2
            kopie["letzter_fehler"] = (grund or "Fehler im Nachlauf gemeldet.").strip()
            ausgeloest = True
        aktualisiert.append(kopie)

    return {
        "ausgeloest": ausgeloest,
        "betroffene_regel_id": betroffene_regel_id,
        "regeln": aktualisiert,
        "neuer_vorfall_prueffall": {
            "regel_id": betroffene_regel_id,
            "grund": (grund or "Fehler im Nachlauf gemeldet.").strip(),
            "erwartete_stufe_ab_sofort": 2,
        }
        if ausgeloest
        else None,
    }


def pruefe_messwert(wert: Optional[float], tage_ausfall: int = 0) -> dict[str, Any]:
    """Allgemeines Datenqualitäts-Prinzip: Fehlende Daten sind fehlend, nicht null."""
    if wert is None or tage_ausfall > 0:
        grund = (
            f"Datenlücke ({tage_ausfall} Tage API-Ausfall), kein echter Rückgang belegt."
            if tage_ausfall > 0
            else "Wert fehlt in der Quelle (nicht als 0 zählen)."
        )
        return {
            "status": "daten_fehlen",
            "anzeige": "Daten fehlen",
            "warnung": True,
            "grund": grund,
        }

    if wert == 0:
        return {
            "status": "gemessen_null",
            "anzeige": "0 (gemessen)",
            "warnung": False,
            "grund": "Quelle vollständig, Wert wurde wirklich als 0 gemessen.",
        }

    return {
        "status": "gemessen",
        "anzeige": str(wert),
        "warnung": False,
        "grund": "Quelle vollständig gemessen.",
    }


def darf_vorgeschlagen_werden(vorschlag_id: str, abgelehnte_ids: list[str]) -> bool:
    """Sperrt abgelehnte Vorschläge gegen erneutes Vorlegen (normalisiert gegen Umgehung)."""
    ziel = (vorschlag_id or "").strip().lower()
    gesperrt = {(a or "").strip().lower() for a in abgelehnte_ids}
    return ziel not in gesperrt


def darf_inhalt_vorgeschlagen_werden(payload_hash: str, abgelehnte_hashes: list[str]) -> bool:
    """Sperrt inhaltlich identische abgelehnte Vorschläge über ihren Payload-Hash (unabhängig von der ID)."""
    ziel = (payload_hash or "").strip().lower()
    if not ziel:
        return False
    gesperrt = {(h or "").strip().lower() for h in abgelehnte_hashes if (h or "").strip()}
    return ziel not in gesperrt


def berechne_agenten_score(protokoll: list[dict[str, Any]]) -> dict[str, Any]:
    """Berechnet zwei Kennzahlen für die Qualität der Agenten über das Protokoll.

    1. Trefferquote: Wie oft entschied der Mensch wie empfohlen?
    2. Wirkung: Wie oft hat sich die Zielzahl nach einer Freigabe wirklich verbessert?
    Fehlende Basiswerte bleiben None (nie als 0 % darstellen).
    """
    freigabe_typen = ("freigegeben", "freigegeben_mit_auflage")
    entschieden = [
        e for e in protokoll if e.get("entscheidung") in (*freigabe_typen, "abgelehnt")
    ]
    if entschieden:
        treffer = sum(
            1
            for e in entschieden
            if (e.get("empfehlung") == "freigeben" and e.get("entscheidung") in freigabe_typen)
            or (e.get("empfehlung") == "ablehnen" and e.get("entscheidung") == "abgelehnt")
        )
        trefferquote_pct: Optional[int] = round((treffer / len(entschieden)) * 100)
    else:
        treffer = 0
        trefferquote_pct = None

    nachgeprueft = [
        e
        for e in protokoll
        if e.get("entscheidung") in freigabe_typen
        and e.get("live") is True
        and e.get("messwert_verbessert") is not None
    ]
    if nachgeprueft:
        verbessert = sum(1 for e in nachgeprueft if e.get("messwert_verbessert") is True)
        wirkung_pct: Optional[int] = round((verbessert / len(nachgeprueft)) * 100)
    else:
        verbessert = 0
        wirkung_pct = None

    return {
        "entscheidungen_gesamt": len(entschieden),
        "empfehlung_gefolgt": treffer,
        "trefferquote_pct": trefferquote_pct,
        "nachgeprueft_gesamt": len(nachgeprueft),
        "messwert_verbessert_anzahl": verbessert,
        "wirkung_pct": wirkung_pct,
    }


def pruefe_mandanten_allowlist(
    mandant_id: str,
    erlaubte_mandanten: list[str] | tuple[str, ...] | set[str] | None,
) -> dict[str, Any]:
    """Prüft Fail-Closed, ob ein Mandant für diesen Agenten überhaupt freigegeben ist."""
    ziel = (mandant_id or "").strip().lower()
    if not ziel or not erlaubte_mandanten:
        return {
            "erlaubt": False,
            "status_code": 403,
            "code": "mandant_nicht_erlaubt",
            "grund": "Mandanten-Allowlist leer oder Mandant fehlt (Fail-Closed blockiert).",
        }
    normalisiert = {(m or "").strip().lower() for m in erlaubte_mandanten if (m or "").strip()}
    if ziel not in normalisiert:
        return {
            "erlaubt": False,
            "status_code": 403,
            "code": "mandant_nicht_erlaubt",
            "grund": f"Mandant '{mandant_id}' steht nicht in der Allowlist dieses Agenten.",
        }
    return {
        "erlaubt": True,
        "status_code": 200,
        "code": "ok",
        "grund": "Mandant ist in der Allowlist zugelassen.",
    }


def pruefe_ads_budget_cooldown(
    letzte_aenderung_vor_stunden: Optional[float],
    mindest_stunden: float = 12.0,
    wert_davor: Optional[int] = None,
    neuer_wert: Any = None,
) -> dict[str, Any]:
    """Erzwingt den 12-Stunden-Cooldown zwischen zwei Google-Ads-Budget-Änderungen.

    Eine Ausnahme (Alltag 2, 24.12.): genau zurück auf wert_davor geht sofort. Sonst liefe ein falsches Ja bis zu 12 Stunden weiter.
    wert_davor kommt vom Gate und ist None, wenn die letzte Änderung selbst eine Korrektur war oder von außen kam."""
    if letzte_aenderung_vor_stunden is None:
        return {
            "erlaubt": True,
            "status_code": 200,
            "code": "ok",
            "grund": "Keine vorherige Budget-Änderung bekannt, Cooldown frei.",
        }
    if wert_davor is not None and neuer_wert == wert_davor and 0 <= letzte_aenderung_vor_stunden < mindest_stunden:
        return {"erlaubt": True, "status_code": 200, "code": "korrektur", "grund": f"Korrektur zurück auf {wert_davor} EUR."}
    if letzte_aenderung_vor_stunden < 0 or letzte_aenderung_vor_stunden < mindest_stunden:
        rest = max(0.0, round(mindest_stunden - max(0.0, letzte_aenderung_vor_stunden), 1))
        return {
            "erlaubt": False,
            "status_code": 409,
            "code": "ads_budget_cooldown",
            "grund": (
                f"Google-Ads-Cooldown aktiv: letzte Budget-Änderung erst vor "
                f"{round(max(0.0, letzte_aenderung_vor_stunden), 1)} Stunden (mind. {int(mindest_stunden)} h, noch {rest} h)."
                + (f" Nur zurück auf {wert_davor} EUR, den Wert davor, geht sofort." if wert_davor is not None else "")
            ),
        }
    return {
        "erlaubt": True,
        "status_code": 200,
        "code": "ok",
        "grund": f"Cooldown erfüllt ({round(letzte_aenderung_vor_stunden, 1)} h >= {int(mindest_stunden)} h).",
    }


def pruefe_validate_only_ergebnis(
    validate_only_ok: Optional[bool],
    fehler_text: str = "",
) -> dict[str, Any]:
    """Prüft Fail-Closed, ob der vorgeschaltete Plattform-Trockenlauf bestanden wurde."""
    if validate_only_ok is True:
        return {
            "erlaubt": True,
            "status_code": 200,
            "code": "ok",
            "grund": "Plattform-Trockenlauf (validate_only) erfolgreich bestanden.",
        }
    grund = fehler_text.strip() or "Plattform-Trockenlauf (validate_only) fehlgeschlagen oder fehlt."
    return {
        "erlaubt": False,
        "status_code": 400,
        "code": "validate_only_failed",
        "grund": grund,
    }


def pruefe_karte_vorpruefungen(
    pruefungen: Optional[list[dict[str, Any]]],
) -> dict[str, Any]:
    """Prüft Fail-Closed, ob alle automatischen Vorprüfungen einer Karte bestanden sind.

    Eine Freigabe-Karte darf erst dann zur menschlichen Entscheidung vorrücken,
    wenn mindestens eine Vorprüfung vorliegt und jede einzelne bestanden ist.
    """
    if not pruefungen or not isinstance(pruefungen, list):
        return {
            "alle_bestanden": False,
            "anzahl_bestanden": 0,
            "anzahl_gesamt": 0,
            "fehlgeschlagen": ["keine_vorpruefungen"],
            "grund": "Keine automatischen Vorprüfungen vorhanden (Fail-Closed blockiert).",
        }

    fehlgeschlagen: list[str] = []
    bestanden_anzahl = 0
    gesamt_dauer_s = 0.0
    for eintrag in pruefungen:
        if not isinstance(eintrag, dict):
            fehlgeschlagen.append("ungueltiger_eintrag")
            continue
        label = str(eintrag.get("label") or "").strip() or "unbenannte_pruefung"
        dauer = eintrag.get("dauer_s")
        if isinstance(dauer, (int, float)) and not isinstance(dauer, bool) and dauer >= 0:
            gesamt_dauer_s += float(dauer)
        if eintrag.get("bestanden") is True:
            bestanden_anzahl += 1
        else:
            fehlgeschlagen.append(label)

    alle_ok = len(fehlgeschlagen) == 0 and bestanden_anzahl == len(pruefungen)
    return {
        "alle_bestanden": alle_ok,
        "anzahl_bestanden": bestanden_anzahl,
        "anzahl_gesamt": len(pruefungen),
        "gesamt_dauer_s": round(gesamt_dauer_s, 1),
        "fehlgeschlagen": fehlgeschlagen,
        "grund": (
            f"Alle {bestanden_anzahl}/{len(pruefungen)} automatischen Vorprüfungen bestanden."
            if alle_ok
            else f"Vorprüfung nicht bestanden: {', '.join(fehlgeschlagen)}."
        ),
    }


def berechne_lage_satz(offene_karten: list[dict[str, Any]]) -> dict[str, Any]:
    """Erzeugt einen kurzen Lage-Satz über alle offenen Freigaben.

    Ziel: In zwei Sekunden sichtbar machen, ob Handlungsbedarf besteht und ob
    eine Entscheidung Geld kostet.
    """
    anzahl = len(offene_karten)
    if anzahl == 0:
        return {
            "status": "erledigt",
            "offene_anzahl": 0,
            "geld_anzahl": 0,
            "pruefungen_gesamt": 0,
            "text": "Alle Freigaben für heute sind erledigt. Kein offener Handlungsbedarf.",
        }

    geld_karten = [
        k
        for k in offene_karten
        if (k.get("kosten_wirkung") or {}).get("kostet_geld") is True
        or (k.get("risiko_faktoren") or {}).get("kostet_geld") is True
    ]
    geld_anzahl = len(geld_karten)
    pruefungen_gesamt = sum(
        len([p for p in (k.get("pruefungen") or []) if isinstance(p, dict) and p.get("bestanden") is True])
        for k in offene_karten
    )

    wort = "Freigabe wartet" if anzahl == 1 else "Freigaben warten"
    if geld_anzahl == 1:
        kurz = ((geld_karten[0].get("kosten_wirkung") or {}).get("kurz") or "").strip()
        geld_teil = f"1 kostet Geld ({kurz})" if kurz else "1 kostet Geld"
        status = "geld"
    elif geld_anzahl > 1:
        geld_teil = f"{geld_anzahl} kosten Geld"
        status = "geld"
    else:
        geld_teil = "keine kostet Geld"
        status = "normal"

    gate_teil = (
        f" Alle {pruefungen_gesamt} Beispiel-Vorprüfungen sind grün."
        if pruefungen_gesamt > 0
        else ""
    )
    return {
        "status": status,
        "offene_anzahl": anzahl,
        "geld_anzahl": geld_anzahl,
        "pruefungen_gesamt": pruefungen_gesamt,
        "text": f"{anzahl} {wort}, {geld_teil}.{gate_teil}",
    }


def berechne_cockpit_kpis(eintraege: list[dict[str, Any]]) -> dict[str, Any]:
    """Berechnet die vier Cockpit-KPIs und Wochen-Trends direkt aus Protokoll-Einträgen.

    Jeder Eintrag beschreibt einen Lauf mit:
      - woche (int, 1..4)
      - stufe (1, 2 oder 3)
      - gate_erster_lauf_gruen (bool)
      - direkt_freigegeben (Optional[bool], nur bei Stufe 2/3 relevant)
      - nachgeprüft (bool)
      - schaden_oder_revert (bool)
    """
    gesamt = len(eintraege)
    if gesamt == 0:
        return {
            "laeufe_gesamt": 0,
            "stufe1_auto_anzahl": 0,
            "gate_erster_lauf_gruen": 0,
            "gate_abgefangen": 0,
            "direkt_freigegeben_basis": 0,
            "entschieden_basis": 0,
            "fruehwarn_ohne_schaden": 0,
            "fruehwarn_geprueft": 0,
            "reverts_30t": 0,
            "trends": {"auto_pct": [], "gate_pct": [], "direkt_pct": [], "schadenfrei_pct": []},
        }

    stufe1 = [e for e in eintraege if e.get("stufe") == 1]
    gate_gruen = [e for e in eintraege if e.get("gate_erster_lauf_gruen") is True]
    mensch_entschieden = [e for e in eintraege if e.get("direkt_freigegeben") is not None]
    direkt_frei = [e for e in mensch_entschieden if e.get("direkt_freigegeben") is True]
    nachgeprueft = [e for e in eintraege if e.get("nachgeprueft") is True]
    schadenfrei = [e for e in nachgeprueft if e.get("schaden_oder_revert") is False]
    reverts = [e for e in nachgeprueft if e.get("schaden_oder_revert") is True]

    wochen = sorted({int(e.get("woche", 1)) for e in eintraege})
    trend_auto: list[int | None] = []
    trend_gate: list[int | None] = []
    trend_direkt: list[int | None] = []
    trend_schadenfrei: list[int | None] = []

    for w in wochen:
        sub = [e for e in eintraege if int(e.get("woche", 1)) == w]
        sub_s1 = sum(1 for e in sub if e.get("stufe") == 1)
        sub_gate = sum(1 for e in sub if e.get("gate_erster_lauf_gruen") is True)
        sub_m = [e for e in sub if e.get("direkt_freigegeben") is not None]
        sub_df = sum(1 for e in sub_m if e.get("direkt_freigegeben") is True)
        sub_np = [e for e in sub if e.get("nachgeprueft") is True]
        sub_sf = sum(1 for e in sub_np if e.get("schaden_oder_revert") is False)

        # Woche ohne Daten bleibt leer (None), nie 0 und nie 100 (Satzprüfung 17.12., Nr. 26)
        trend_auto.append(round((sub_s1 / len(sub)) * 100) if sub else None)
        trend_gate.append(round((sub_gate / len(sub)) * 100) if sub else None)
        trend_direkt.append(round((sub_df / len(sub_m)) * 100) if sub_m else None)
        trend_schadenfrei.append(round((sub_sf / len(sub_np)) * 100) if sub_np else None)

    return {
        "laeufe_gesamt": gesamt,
        "stufe1_auto_anzahl": len(stufe1),
        "gate_erster_lauf_gruen": len(gate_gruen),
        "gate_abgefangen": gesamt - len(gate_gruen),
        "direkt_freigegeben_basis": len(direkt_frei),
        "entschieden_basis": len(mensch_entschieden),
        "fruehwarn_ohne_schaden": len(schadenfrei),
        "fruehwarn_geprueft": len(nachgeprueft),
        "reverts_30t": len(reverts),
        "trends": {
            "auto_pct": trend_auto,
            "gate_pct": trend_gate,
            "direkt_pct": trend_direkt,
            "schadenfrei_pct": trend_schadenfrei,
        },
    }
