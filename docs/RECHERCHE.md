# Wie lösen es andere? Auszug aus der Recherche

Vor dem Bau habe ich mit Perplexity Deep Research nachgesehen, wie andere Freigabe-Cockpits für KI-Agenten bauen (Stand 11.12.2026).
Das hier ist ein kurzer Auszug, nur die Muster und Beispiele.

**Wichtig:** Perplexity hat die Quellen genannt. Einzeln geprüft habe ich sie nicht. Alles unten ist das, was die Recherche fand, keine geprüfte Tatsache.

## Das Grundmuster

Laut Recherche bestehen solche Cockpits fast immer aus drei Teilen:

1. Der Agent pausiert (zum Beispiel LangGraph `interrupt`, n8n „Wait“, Make „Human in the Loop“).
2. Ein Mensch entscheidet per Slack, E-Mail oder Webformular.
3. Die Entscheidung landet in einer Tabelle oder Datenbank.

Für SEO gab es viele n8n-Vorlagen. Für Google Ads und GEO fand die Recherche kaum etwas Belastbares.

## Beispiele, die die Recherche nennt

| Beispiel | Karte | Stufen | Protokoll |
|---|---|---|---|
| LangGraph `interrupt` und Agent Inbox | Payload mit den Details der Aktion. Annehmen, bearbeiten, ablehnen oder antworten. | Je Werkzeug, Lesen läuft automatisch. | Checkpointer, in Produktion eine Datenbank. Das Agent-Inbox-Repo ist laut Recherche archiviert. |
| LLManager (LangChain) | Begründung und Antwortvorschlag, dann Prüfung. | Kriterien für Annahme und Ablehnung als Konfiguration. | Korrekturen werden als Lernbeispiele gespeichert. Laut Recherche archiviert. |
| n8n: WordPress-SEO mit Slack-Freigabe | Vorher und nachher für Titel und Meta-Description. | Ja oder nein, unklare Fälle gehen in eine Prüfliste. | Tabelle mit URL, Entscheidung, alt und neu, Zeitpunkt. Abgelehntes wird nie neu vorgeschlagen. |
| n8n: FAQ-Schema und SEO-Briefs aus der Search Console | Digest per E-Mail. | Ein Freigabeschritt. | Änderungs-Log und eine Nachmessung nach 14 Tagen. |
| Make: „automatisch unter einer Schwelle, darüber ein Mensch“ | Freigabe per Gmail oder Slack. | Automatisch, einfache Freigabe, Freigabe mit Notiz. | Warteschlange in Google Sheets. |

## Was laut Recherche schiefgeht

- Freigabe-Müdigkeit: Wer fast alles freigibt, prüft irgendwann nicht mehr. Die genannte Zahl stammt aus zweiter Hand und ist nicht geprüft.
- Seiteneffekte gehören hinter die Pause und müssen sich gefahrlos wiederholen lassen, sonst wird beim Wiederanlauf doppelt ausgeführt.
- Nach einer Bearbeitung führte ein Agent teils den ursprünglichen Aufruf aus.

## Was ich daraus übernommen habe

- Vorher und nachher auf der Karte (n8n SEO-Fix).
- Stufen nach Risiko: automatisch, ein Klick, Klick mit Begründung (Make).
- Ein Protokoll mit Nachprüfung nach 7 oder 14 Tagen (n8n Search Console). Abgelehntes wird nicht neu vorgeschlagen (n8n SEO-Fix).
- Die Lücke, die die Recherche zeigt: kaum Cockpits mit Stufen für GEO und Google Ads. Genau dort setzt dieses Cockpit an. Ob es solche Cockpits intern bei Agenturen gibt, weiß ich nicht.

## Quellen, wie Perplexity sie nennt (nicht einzeln geprüft)

- LangChain Docs, Interrupts: https://docs.langchain.com/oss/python/langgraph/interrupts
- langchain-ai/agent-inbox: https://github.com/langchain-ai/agent-inbox
- langchain-ai/llmanager: https://github.com/langchain-ai/llmanager
- n8n, WordPress-SEO mit Slack-Freigabe: https://n8n.io/workflows/21817-fix-wordpress-seo-titles-and-meta-descriptions-with-gemini-and-slack-approval/
- n8n, FAQ-Schema und SEO-Briefs: https://n8n.io/workflows/22741-generate-faq-schema-and-seo-briefs-with-search-console-openai-and-sheets/
- n8n, GEO mit Freigabe: https://n8n.io/workflows/8768-google-form-ai-seo-geo-optimization-human-approval/
- Make, Human in the Loop: https://www.make.com/integrations/human-in-the-loop-enterprise und https://www.make.com/blog/human-in-the-loop
