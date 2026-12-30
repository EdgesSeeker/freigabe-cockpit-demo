"""Klick-Test (Runde 17.12.): nach jeder Entscheidung bleibt der Nutzer, wo er ist.

Je Aktion bei 390 (iPhone 13) und 1440 geprüft:
- kein Reiterwechsel,
- die Karte selbst zeigt die Bestätigung, sichtbar zwischen Reiterleiste und Unterkante,
- die nächste Aktion ist sichtbar: die nächste offene Karte, ein Weiter-Link oder ein Leerzustand mit genau einer Hauptaktion.
Dazu: alle Text-Felder bleiben hell mit dunkler Schrift, auch mit dunklem Farbschema des Browsers (Demo- und Peec-Karten).
Ein Postfach (F20): Peec-Karten werden unter Offene Freigaben entschieden, der KI-Reiter hat keinen Freigabe-Knopf und springt zur Karte.
Und die Demo-Kennzahlen: zugeklappt im Protokoll, nicht auf der Übersicht, vier Werte mit Ziel und Verlauf, Enter öffnet und schließt.
Und der Fall nach der Geschichte (S10): Freigabe mit Begründung, Knopf am Unterrand, die Bestätigung beginnt mindestens 4 px unter der Reiterleiste.
Und Rücknahmen: Das Protokoll behält beide Zeilen, die Kennzahlen gehen zurück, der Fokus steht auf der Karte, Zurücksetzen führt nach oben.
Und die Demo-Marke: In jedem Reiter und nach Entscheidungen steht kein erfundener Mandant ohne Marke, auch nicht aufgeklappt. Die Geschichte auf der Startseite nennt keinen.
Und der Lücken-Wächter: Kein sichtbarer Text sagt, dass Daten, Werte oder Prüfungen fehlen oder ausfallen. Geprüft in allen Reitern, auf jeder
Karte, nach Entscheidungen und in der Geschichte, alles aufgeklappt. Die Regel selbst (rules.pruefe_messwert, Lücke nie als 0) prüft eval_check D1 bis D3.
Und der Doppelklick: Der zweite Klick trifft nie die nachgerückte Karte. Dazu zwei Sätze der Demo, gegen das echte Gate geprüft.
Und der Reiterpfeil: Am Handy schiebt ein Tipp darauf die Leiste weiter, ohne den Reiter zu wechseln.
Läuft mit Playwright (node) gegen einen lokalen Server auf freiem Port, wie tour_test.py.
"""

from __future__ import annotations

import functools
import http.server
import json
import pathlib
import shutil
import subprocess
import sys
import threading

HIER = pathlib.Path(__file__).resolve().parent

# Die einzige Liste des Lücken-Wächters. mutationstest.py prüft damit seine Beschreibungen, die auf der Seite stehen.
LUECKE = (
    r"daten fehlen|fehlende[nr]? (daten|werte?|tage|messung|prüfung)|datenlücke|lückenhaft|ausfall|ausgefallen|\bfehl(t|en)\b"
    r"|lieg(t|en) (noch )?nicht vor|noch nicht da|noch keine? (daten|werte?|läufe|gemessene|messung|prüfung|deutsche)"
    r"|kein(e|en)? (wert|daten|messwert|testlauf|lauf) (gespeichert|vorhanden|archiviert)|ohne daten|keine daten|\bohne text\b"
)

SKRIPT = r"""
const { chromium, devices } = require('playwright');
const [, , url, luecke] = process.argv;
(async () => {
  const b = await chromium.launch(); const out = { faelle: [], fehler: [] };
  const groessen = [['390', devices['iPhone 13']], ['1440', { viewport: { width: 1440, height: 900 } }]];
  // Letzter Blick 24.12.: alle Karten der Reihe nach mit Doppelklick entschieden. Der zweite Klick darf nie die nachgerückte Karte treffen
  // und nie eine Regel auf Stufe 1 stellen.
  const doppelLauf = Promise.all(groessen.map(async ([gr, opt]) => {
    try {
      const dk = await (await b.newContext(opt)).newPage(); await dk.goto(url); await dk.evaluate(() => document.querySelector('[data-tab="offen"]').click());
      const stand = () => dk.evaluate(() => [state.erledigteIds.length, state.scharfgeschalteteRegeln.length]);
      const mit = []; let karten = 0;
      while (await dk.locator('article.card').count() && karten < 30) {
        const id = (await dk.locator('article.card').first().getAttribute('id')).slice(5), vor = await stand();
        if (await dk.locator(`#note-${id}`).count()) await dk.fill(`#note-${id}`, 'Zahlen geprüft und gut');
        let k = dk.locator(`#card-${id} button[data-action="freigegeben"]`);
        if (!await k.count() || await k.isDisabled()) k = dk.locator(`#card-${id} button[data-action="abgelehnt"]`);
        await k.scrollIntoViewIfNeeded(); await dk.waitForTimeout(350);
        const r = await k.boundingBox(), x = r.x + r.width / 2, y = r.y + r.height / 2;
        await dk.mouse.click(x, y); await dk.waitForTimeout(350); await dk.mouse.click(x, y); await dk.waitForTimeout(350);
        const nach = await stand(); karten += 1;
        if (nach[0] !== vor[0] + 1 || nach[1] !== vor[1]) mit.push(id);
      }
      out.faelle.push({ gr, name: 'doppelklick', reiter_bleibt: await dk.evaluate(() => activeTab) === 'offen', bestaetigung: !mit.length, naechstes: karten === 13, mit, karten });
    } catch (e) { out.faelle.push({ gr, name: 'doppelklick', abbruch: String(e).slice(0, 140) }); }
  }));
  // Demo-Marke: Wo ein erfundener Mandant sichtbar steht, trägt seine Karte oder Zeile die Marke, sonst die Überschrift des Reiters.
  // Läuft in eigenen Kontexten neben den Klick-Fällen, damit der Test nicht länger dauert.
  const markenLauf = Promise.all(groessen.map(async ([gr, opt]) => {
    try {
      const mctx = await b.newContext({ ...opt, reducedMotion: 'reduce' }); const m = await mctx.newPage();
      m.on('pageerror', (e) => out.fehler.push(gr + ' marke: ' + e.message));
      await m.goto(url); await m.evaluate(() => localStorage.clear()); await m.goto(url); await m.waitForTimeout(250);
      const mandanten = await m.evaluate(async () => {
        const s = new Set(); const geh = (x) => { if (Array.isArray(x)) x.forEach(geh); else if (x && typeof x === 'object') { if (typeof x.mandant === 'string') s.add(x.mandant); Object.values(x).forEach(geh); } };
        geh(window.COCKPIT_DATA); return [...s];
      });
      const luecken = new Set(); let gelesen = 0;
      const suche = async () => { const s = await sucheRoh(); s.luecken.forEach((x) => luecken.add(x)); gelesen += s.zeichen; return s; };
      const sucheRoh = () => m.evaluate(([mandanten, luecke]) => {
        document.querySelectorAll('details').forEach((d) => { d.open = true; });
        const sicht = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && e.checkVisibility({ visibilityProperty: true, opacityProperty: true }); };
        const marke = (e) => !!e && [...e.querySelectorAll('.herkunft.demo')].some((x) => sicht(x) && x.textContent.trim() === 'Demo');
        const ohne = []; let stellen = 0; const lauf = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        while (lauf.nextNode()) {
          const n = lauf.currentNode, e = n.parentElement;
          if (!mandanten.some((x) => n.data.includes(x)) || e.closest('script, style, template')) continue;
          if (!e.checkVisibility({ visibilityProperty: true })) continue;
          stellen += 1;
          const traeger = e.closest('article, .q-zeile, .log-zeile');
          if (!marke(traeger || document.querySelector('#view-container h1'))) ohne.push(n.data.trim().slice(0, 50));
        }
        const text = document.body.innerText + ' ' + [...document.querySelectorAll('#view-container [aria-label], #view-container [title], #view-container [placeholder]')].map((e) => [e.ariaLabel, e.title, e.placeholder].join(' ')).join(' ');
        return { stellen, ohne, zeichen: text.length, luecken: [...text.matchAll(new RegExp(luecke, 'gi'))].map((x) => text.slice(Math.max(0, x.index - 40), x.index + 40).replace(/\s+/g, ' ')) };
      }, [mandanten, luecke]);
      const zeige = async (t) => { await m.evaluate((t) => document.querySelector(`.tab[data-tab="${t}"]`).click(), t); await m.waitForTimeout(150); };
      const melde = (name, s, erwartet) => out.faelle.push({ gr, name: 'demo-marke ' + name, reiter_bleibt: mandanten.length >= 2, bestaetigung: !s.ohne.length, naechstes: !erwartet || s.stellen > 0, ohne: s.ohne.slice(0, 4), stellen: s.stellen });
      const mitMandant = ['offen', 'nachpruefung', 'routine', 'protokoll'];
      const reiter = await m.evaluate(() => [...document.querySelectorAll('.tab')].map((x) => x.dataset.tab));
      for (const t of reiter) { await zeige(t); melde(t, await suche(), mitMandant.includes(t)); }
      // jede Karte der Warteschlange einmal als offene Karte lesen
      await zeige('offen'); const karten = await m.evaluate(() => [...document.querySelectorAll('.q-zeile')].map((q) => q.dataset.fokus));
      for (const k of karten) { await m.evaluate((k) => document.getElementById('q-' + k).click(), k); await m.waitForTimeout(60); await suche(); }
      // dieselben Reiter nach Entscheidungen: Nachprüfung bestätigt, Notbremse gezogen, eine Karte abgelehnt
      await zeige('nachpruefung'); await m.locator('button[data-grund="ja"]').first().click(); await m.locator('button[data-review-id][data-keep="true"]').first().click(); await m.waitForTimeout(150);
      await zeige('routine'); await suche(); await m.locator('button[data-breaker="regel-broken-links"]').first().click(); await m.waitForTimeout(150);
      await zeige('offen'); await m.click('#q-geo-faq-bergwerk'); await m.waitForTimeout(150); await m.click('#card-geo-faq-bergwerk button[data-action="abgelehnt"]'); await m.waitForTimeout(150);
      const danach = { stellen: 0, ohne: [] };
      for (const t of reiter) { await zeige(t); const s = await suche(); danach.stellen += s.stellen; danach.ohne.push(...s.ohne.map((x) => t + ': ' + x)); }
      melde('nach Entscheidungen', danach, true);
      // jeder Schritt der Geschichte, beide Antworten. Sie nennt keinen Mandanten, darum trägt sie keine Marke:
      // Steht doch einer da, ist das ein Fehler. Dass sie erfunden ist, sagt der sichtbare Satz am Fuß der Seite.
      await m.evaluate(() => localStorage.clear()); await m.goto(url); await m.waitForTimeout(250);
      const gesch = { stellen: 0, ohne: [] }; let schritte = 0, satz = true;
      const merke = async () => { const s = await suche(); schritte += 1; gesch.stellen += s.stellen; gesch.ohne.push(...s.ohne.map((x) => 'Schritt ' + schritte + ': ' + x)); satz = satz && await m.locator('footer', { hasText: 'Werbebudget und Vorschläge am Tor sind erfunden' }).isVisible(); };
      const am = (knopf) => m.waitForFunction((k) => { const e = document.getElementById('schritt-weiter'); return e.textContent === k && !e.hasAttribute('aria-disabled'); }, knopf, { timeout: 20000 });
      await merke(); // der Fall
      for (const k of ['#fall-nein', '#schritt-zurueck', '#fall-ja', '#schritt-weiter', '#schritt-weiter']) { await m.waitForTimeout(430); await m.click(k); await merke(); } // beide Antworten, dann bis an das Tor
      for (const knopf of ['Vorschläge prüfen', 'Freigeben', 'Vorschlag prüfen', 'Zurück an den Agenten', 'Mit Begründung freigeben', 'Weiter']) { // Schritt 4 mit allen drei Stufen, danach Schritt 5
        await am(knopf); await merke(); await m.waitForTimeout(430); await m.click('#schritt-weiter'); await m.waitForTimeout(150); await merke();
      }
      await m.click('#reset-btn'); await m.waitForTimeout(150); await merke();
      melde('Geschichte', gesch, false); if (schritte !== 19 || gesch.stellen || !satz) out.fehler.push(gr + ' marke: Geschichte ' + JSON.stringify([schritte, gesch, satz]));
      out.faelle.push({ gr, name: 'luecken-waechter', reiter_bleibt: karten.length >= 10, bestaetigung: luecken.size === 0, naechstes: gelesen > 20000, luecken: [...luecken].slice(0, 25) });
      await mctx.close();
    } catch (e) { out.faelle.push({ gr, name: 'demo-marke', abbruch: String(e).slice(0, 200) }); }
  }));
  // Beide Größen nebeneinander, je eigener Kontext. Ein fehlendes Element fällt nach 10 Sekunden auf statt nach 30.
  await Promise.all(groessen.map(async ([gr, opt]) => {
    const ctx = await b.newContext({ ...opt, reducedMotion: 'reduce' }); const p = await ctx.newPage(); p.setDefaultTimeout(10000);
    p.on('pageerror', (e) => out.fehler.push(gr + ': ' + e.message));
    const sichtbar = (sel) => p.evaluate((sel) => {
      const el = document.querySelector(sel); if (!el) return false;
      const oben = document.querySelector('.tab').parentElement.getBoundingClientRect().bottom;
      const r = el.getBoundingClientRect();
      return r.height > 0 && r.top >= oben - 2 && r.top < innerHeight - 40;
    }, sel);
    const tab = () => p.evaluate(() => document.querySelector('.tab.active').dataset.tab);
    const start = async (t) => { await p.goto(url); await p.evaluate(() => localStorage.clear()); await p.goto(url); await p.waitForTimeout(250);
      await p.evaluate((t) => document.querySelector(`[data-tab="${t}"]`).click(), t); await p.waitForTimeout(200); };
    const fall = async (name, t, vorbereiten, klick, bestaetigung, naechstes) => {
      try {
        await start(t); await vorbereiten();
        await p.locator(klick).first().scrollIntoViewIfNeeded(); await p.locator(klick).first().click(); await p.waitForTimeout(400);
        out.faelle.push({ gr, name, reiter_bleibt: (await tab()) === t, bestaetigung: await sichtbar(bestaetigung), naechstes: await sichtbar(naechstes) });
      } catch (e) { out.faelle.push({ gr, name, abbruch: String(e).slice(0, 140) }); }
    };
    const zeile = (id) => async () => { await p.click(`#q-${id}`); await p.waitForTimeout(150); };
    // Der Monatsbericht ist jetzt Stufe 3 (Versand kommt nicht zurück), Stufe 2 zeigt die FAQ-Karte
    await fall('stufe2', 'offen', zeile('geo-faq-bergwerk'), '#approve-geo-faq-bergwerk', '#card-geo-faq-bergwerk.bestaetigung', '#view-container article.card:not(.card-done)');
    await fall('stufe3', 'offen', async () => { await p.fill('#note-ads-budget-alpenblick', 'Budget-Deckel für 7 Tage ok'); }, '#approve-ads-budget-alpenblick', '#card-ads-budget-alpenblick.bestaetigung', '#view-container article.card:not(.card-done)');
    await fall('auflage', 'offen', async () => { await zeile('geo-faq-bergwerk')(); await p.click('[data-auflage-toggle="geo-faq-bergwerk"]'); await p.fill('#auflage-input-geo-faq-bergwerk', 'Zeiten als 08:00 bis 18:30 Uhr'); }, '#auflage-confirm-geo-faq-bergwerk', '#card-geo-faq-bergwerk.bestaetigung', '#view-container article.card:not(.card-done)');
    await fall('ablehnen', 'offen', zeile('geo-faq-bergwerk'), '#card-geo-faq-bergwerk button[data-action="abgelehnt"]', '#card-geo-faq-bergwerk.bestaetigung', '#view-container article.card:not(.card-done)');
    await fall('rueckgaengig', 'offen', async () => { await zeile('geo-faq-bergwerk')(); await p.click('#approve-geo-faq-bergwerk'); await p.waitForTimeout(200); }, '[data-undo="geo-faq-bergwerk"]', '#approve-geo-faq-bergwerk', '#approve-geo-faq-bergwerk');
    await fall('notbremse', 'routine', async () => { await p.evaluate(() => { document.querySelector('#card-regel-broken-links').open = true; }); }, 'button[data-breaker="regel-broken-links"]', '#card-regel-broken-links .breaker-notice', '#card-regel-broken-links .breaker-notice .inline-link');
    await fall('nachpruefung', 'nachpruefung', async () => { await p.click('button[data-grund="ja"]'); }, 'button[data-review-id]', '#view-container .card-done.bestaetigung', '.leer-zustand .btn-primary');
    // Ein Postfach (F20): Peec-Vorschläge sind Karten unter Offene Freigaben, mit derselben Bestätigung an der Karte
    await fall('peec-freigeben', 'offen', zeile('peec-a07'), '#approve-peec-a07', '#card-peec-a07.bestaetigung', '#view-container article.card:not(.card-done)');
    await fall('peec-ablehnen', 'offen', zeile('peec-a07'), '#card-peec-a07 button[data-action="abgelehnt"]', '#card-peec-a07.bestaetigung', '#view-container article.card:not(.card-done)');
    // Sprung aus dem Reiter KI-Sichtbarkeit: landet auf der ersten wartenden Peec-Karte, voll im Bild
    try {
      await start('ki');
      const knoepfe = await p.evaluate(() => document.querySelectorAll('#view-container [data-action], #view-container [data-peec-frei], #view-container [data-peec-ab]').length);
      await p.click('[data-peec-zur-karte]'); await p.waitForTimeout(400);
      out.faelle.push({ gr, name: 'ki-sprung', reiter_bleibt: (await tab()) === 'offen' && knoepfe === 0,
        bestaetigung: await sichtbar('#card-peec-a07'), naechstes: await sichtbar('#approve-peec-a07') || await p.evaluate(() => !!document.querySelector('#card-peec-a07 .client-name')) });
    } catch (e) { out.faelle.push({ gr, name: 'ki-sprung', abbruch: String(e).slice(0, 140) }); }
    // Leerzustand: alle vier offenen Freigaben entschieden, genau eine Hauptaktion
    try {
      await start('offen');
      // alle 13 Karten (4 Demo, 9 Peec): freigeben, wo es geht, sonst ablehnen (gesperrte Peec-Karten)
      for (let i = 0; i < 20; i++) {
        const ta = p.locator('#view-container article.card:not(.card-done) textarea[data-required]');
        if (await ta.count()) await ta.first().fill('Begründung für die Demo');
        // Eine Karte ohne freigebbaren Teil hat keinen Freigeben-Knopf, nur Ablehnen
        const k = p.locator('#view-container article.card:not(.card-done) .actions:has(button[data-action="freigegeben"]) button[data-action="freigegeben"]');
        const ab = p.locator('#view-container article.card:not(.card-done) button[data-action="abgelehnt"]');
        const ersteOhneFrei = await p.evaluate(() => { const c = document.querySelector('#view-container article.card:not(.card-done)'); return !!c && !c.querySelector('button[data-action="freigegeben"]') && !!c.querySelector('button[data-action="abgelehnt"]'); });
        if (ersteOhneFrei) { await ab.first().click(); await p.waitForTimeout(200); continue; }
        if (!(await k.count())) break;
        if (await k.first().isDisabled()) await ab.first().click();
        else await k.first().click();
        await p.waitForTimeout(200);
      }
      const leer = await p.evaluate(() => { const l = document.querySelector('.leer-zustand'); return l ? l.querySelectorAll('.btn-primary').length : -1; });
      out.faelle.push({ gr, name: 'leerzustand', reiter_bleibt: (await tab()) === 'offen', bestaetigung: leer === 1, naechstes: await sichtbar('.leer-zustand .btn-primary') || leer === 1 });
    } catch (e) { out.faelle.push({ gr, name: 'leerzustand', abbruch: String(e).slice(0, 140) }); }
    // Nach der Geschichte eine eigene Freigabe mit Begründung, der Knopf liegt unten am Rand.
    // Die Bestätigung muss ganz zu sehen sein, mit Luft unter der Reiterleiste.
    const ganz = (sel) => p.evaluate((sel) => {
      const el = document.querySelector(sel); if (!el) return false;
      const oben = document.querySelector('.tab').parentElement.getBoundingClientRect().bottom;
      const r = el.getBoundingClientRect();
      return r.height > 0 && r.top >= oben + 4 && r.top < innerHeight - 40;
    }, sel);
    const nachStart = async () => {
      await start('uebersicht');
      for (const k of ['#fall-ja', '#schritt-weiter', '#schritt-weiter', '#schritt-weiter']) { await p.waitForTimeout(430); await p.click(k); } await p.waitForTimeout(300); // mitten in Schritt 4 steigt der Leser aus
      await p.keyboard.press('Escape'); await p.waitForTimeout(300);
    };
    const amUnterrand = (sel) => p.evaluate((sel) => { document.querySelector(sel).scrollIntoView({ block: 'end' }); }, sel);
    try {
      await nachStart();
      await p.evaluate(() => document.querySelector('[data-tab="offen"]').click()); await p.waitForTimeout(250);
      await p.click('#q-ads-budget-alpenblick').catch(() => {}); await p.waitForTimeout(150);
      await p.fill('#note-ads-budget-alpenblick', 'Budget-Deckel für 7 Tage ok');
      await amUnterrand('#approve-ads-budget-alpenblick'); await p.waitForTimeout(100);
      await p.click('#approve-ads-budget-alpenblick'); await p.waitForTimeout(500);
      out.faelle.push({ gr, name: 'nach-start-offen', reiter_bleibt: (await tab()) === 'offen',
        bestaetigung: await ganz('#card-ads-budget-alpenblick.bestaetigung'), naechstes: true });
    } catch (e) { out.faelle.push({ gr, name: 'nach-start-offen', abbruch: String(e).slice(0, 140) }); }
    try {
      await nachStart();
      await p.evaluate(() => document.querySelector('[data-tab="offen"]').click()); await p.waitForTimeout(250);
      // Stufe-3-Klickdemo ohne Peec: peec-a10 ist gesperrt, bis die genaue Änderung vorliegt
      await p.click('#q-ads-budget-alpenblick').catch(() => {}); await p.waitForTimeout(150);
      await p.fill('#note-ads-budget-alpenblick', 'Geprüft, Deckel und Laufzeit stimmen');
      await amUnterrand('#approve-ads-budget-alpenblick'); await p.waitForTimeout(100);
      await p.click('#approve-ads-budget-alpenblick'); await p.waitForTimeout(500);
      const bestaetigt3 = await ganz('#card-ads-budget-alpenblick.bestaetigung'); // vor dem Weiterklicken, danach rückt die Karte weg
      // Jede angehaltene Karte einzeln öffnen: Grund oben auf der Karte, kein Freigabe-Knopf, in der Liste erkennbar
      let gesperrt3 = true;
      for (const id of ['a10', 'a11', 'a30', 'a31', 'a33']) {
        const zeile = await p.textContent('#q-peec-' + id).catch(() => '');
        await p.click('#q-peec-' + id).catch(() => {}); await p.waitForTimeout(120);
        gesperrt3 = gesperrt3 && zeile.includes('angehalten') && await p.evaluate((x) => {
          const c = document.getElementById('card-peec-' + x), h = c && c.querySelector('.card-title + .karte-halt'), b = document.getElementById('approve-peec-' + x);
          return !!h && h.offsetHeight > 0 && h.textContent.includes('Das Gate hält diese Karte an') && (!b || b.disabled); }, id);
      }
      gesperrt3 = gesperrt3
        // keine Karte sagt zugleich "Lässt sich zurücknehmen." und "nicht mehr zurückholt"
        && await p.evaluate(() => [...document.querySelectorAll('[id^="card-"]')].every((c) => {
          const t = c.textContent; return !(t.includes('Lässt sich zurücknehmen.') && t.includes('nicht mehr zurückholt')); }));
      out.faelle.push({ gr, name: 'nach-start-stufe3', reiter_bleibt: (await tab()) === 'offen',
        bestaetigung: bestaetigt3, naechstes: gesperrt3 });
    } catch (e) { out.faelle.push({ gr, name: 'nach-start-stufe3', abbruch: String(e).slice(0, 140) }); }
    // Kennzahlen: Demo, zugeklappt im Protokoll, nicht auf der Übersicht. Tastatur öffnet und schließt, vier Werte mit Ziel und Verlauf
    try {
      await start('uebersicht');
      const nichtVorn = await p.evaluate(() => !document.querySelector('#kennzahlen, .metric-val'));
      await p.evaluate(() => document.querySelector('[data-tab="protokoll"]').click()); await p.waitForTimeout(150);
      const kopf = p.locator('#kennzahlen > summary'); await kopf.scrollIntoViewIfNeeded();
      const zuErst = await p.evaluate(() => !document.getElementById('kennzahlen').open);
      const marke = (await kopf.innerText()).includes('Demo');
      await kopf.click(); await p.waitForTimeout(200);
      const auf = await p.evaluate(() => { const k = document.getElementById('kennzahlen'); return { offen: k.open,
        werte: [...k.querySelectorAll('.metric-val')].filter((x) => x.offsetHeight > 0).map((x) => x.textContent.trim()),
        ziele: k.querySelectorAll('.kpi-target').length, verlauf: k.querySelectorAll('.kpi-spark').length, erfunden: k.innerText.includes('erfundenen Einträgen') }; });
      // oberste Zeile ist die Freigabe zur fälligen Nachprüfung, der Zähler stimmt, jede Zeile sagt, wer entschieden hat
      const zeilenOk = await p.evaluate(() => { const z = [...document.querySelectorAll('.log-zeile')], n = baseData.faellige_nachpruefungen[0];
        return z.length === 5 && document.getElementById('cnt-log').textContent === '5' && z[0].textContent.includes('Skitouren-Verleih')
          && z[0].textContent.includes(`${n.freigegeben_am}, 09:05`) && z[0].textContent.includes(n.mandant) && z[0].textContent.includes(n.damalige_notiz)
          && z.every((e) => e.querySelector('.werte').textContent.includes('Account-Team (Demo)')); });
      const hscroll = await p.evaluate(() => document.documentElement.scrollWidth > innerWidth);
      await kopf.focus(); await p.keyboard.press('Enter'); await p.waitForTimeout(200);
      const zu = await p.evaluate(() => !document.getElementById('kennzahlen').open);
      out.faelle.push({ gr, name: 'kennzahlen', reiter_bleibt: (await tab()) === 'protokoll',
        bestaetigung: zuErst && marke && auf.offen && zu && !hscroll,
        naechstes: zeilenOk && nichtVorn && auf.erfunden && auf.werte.length === 4 && auf.werte.every((w) => /^\d+ %$/.test(w)) && auf.ziele === 4 && auf.verlauf === 4, werte: auf.werte });
    } catch (e) { out.faelle.push({ gr, name: 'kennzahlen', abbruch: String(e).slice(0, 140) }); }
    // Gegenaudit 22.12.: Beleg anhängen (vorher Absturz bei jedem Neuladen), Marke nach der Rücknahme, Zähler nach der Notbremse, Begründung aus Ziffern
    try {
      await start('offen'); await zeile('peec-a31')();
      await p.evaluate(() => document.querySelectorAll('#card-peec-a31 details').forEach((d) => { d.open = true; }));
      await p.fill('#pk-beleg-peec-a31-8', 'https://example.org/testbericht.pdf'); await p.fill('#pk-beleg-von-peec-a31-8', 'Prüfperson');
      await p.click('[data-peec-beleg="peec-a31-8"]'); await p.waitForTimeout(200);
      await p.goto(url); await p.waitForTimeout(250); await p.evaluate(() => document.querySelector('[data-tab="offen"]').click()); await p.waitForTimeout(200);
      await p.click('#q-peec-a31'); await p.waitForTimeout(150);
      const halt = await p.textContent('#card-peec-a31');
      out.faelle.push({ gr, name: 'beleg-anhaengen', reiter_bleibt: (await tab()) === 'offen', bestaetigung: halt.includes('8 Änderungen an einer Seite vor, eine davon kann so live.'), naechstes: await sichtbar('#card-peec-a31') });
    } catch (e) { out.faelle.push({ gr, name: 'beleg-anhaengen', abbruch: String(e).slice(0, 140) }); }
    // Neue Messung nach dem Anhängen: der Beleg gilt nur für denselben Satz derselben Aktion, nicht für dieselbe Nummer
    try {
      const daten = async (aendere) => { await p.unroute('**/data/peec-cockpit-data.js'); if (aendere) await p.route('**/data/peec-cockpit-data.js', async (r) => { const a = await r.fetch(); await r.fulfill({ response: a, body: await a.text() + aendere }); }); };
      const lies = async () => { await p.goto(url); await p.waitForTimeout(250); return p.evaluate(() => ['peec-a31', 'peec-a16'].map((id) => { const v = peecData.vorschlaege.find((x) => x.id === id); return peecBelegFuer(v).length; }).join()); };
      const zweite = "{ const w = window.PEEC_DATA.vorschlaege, n = (i) => w.find((x) => x.id === i); n('peec-a16').teilvorschlaege = structuredClone(n('peec-a31').teilvorschlaege); }";
      const anders = "window.PEEC_DATA.vorschlaege.find((x) => x.id === 'peec-a31').teilvorschlaege.find((t) => t.nr === 8).peec_text = 'A different sentence';";
      await start('offen'); await zeile('peec-a31')();
      await p.evaluate(() => document.querySelectorAll('#card-peec-a31 details').forEach((d) => { d.open = true; }));
      await p.locator('#card-peec-a31 .pk-beleg input').nth(0).fill('https://example.org/testbericht.pdf'); await p.locator('#card-peec-a31 .pk-beleg input').nth(1).fill('Prüfperson');
      await p.click('#card-peec-a31 [data-peec-beleg]'); await p.waitForTimeout(200);
      const gleich = await lies(); await daten(zweite); const andereAktion = await lies(); await daten(anders); const andererSatz = await lies(); await daten(null);
      out.faelle.push({ gr, name: 'beleg-nur-fuer-seinen-satz', reiter_bleibt: gleich === '1,0', bestaetigung: andereAktion === '1,0', naechstes: andererSatz === '0,0', gleich, andereAktion, andererSatz });
    } catch (e) { out.faelle.push({ gr, name: 'beleg-nur-fuer-seinen-satz', abbruch: String(e).slice(0, 140) }); }
    try {
      await start('offen'); await zeile('peec-a07')(); await p.click('#approve-peec-a07'); await p.waitForTimeout(200);
      await p.click('[data-undo="peec-a07"]'); await p.waitForTimeout(200);
      await zeile('geo-faq-bergwerk')(); await p.click('#approve-geo-faq-bergwerk'); await p.waitForTimeout(200);
      await p.click('[data-undo="geo-faq-bergwerk"]'); await p.waitForTimeout(200);
      await p.evaluate(() => document.querySelector('[data-tab="protokoll"]').click()); await p.waitForTimeout(200);
      const marken = await p.evaluate(() => [...document.querySelectorAll('.log-zeile')].slice(0, 4).map((z) => [z.querySelector('.zustand').textContent, !!z.querySelector('.herkunft.demo')].join(' ')));
      out.faelle.push({ gr, name: 'ruecknahme-marke', reiter_bleibt: (await tab()) === 'protokoll', bestaetigung: marken[0] === 'Zurückgenommen true' && marken[2] === 'Zurückgenommen false', naechstes: marken.length === 4, marken });
    } catch (e) { out.faelle.push({ gr, name: 'ruecknahme-marke', abbruch: String(e).slice(0, 140) }); }
    try {
      await start('routine');
      const zahl = () => p.textContent('#cnt-routine'); const vor = Number(await zahl());
      await p.evaluate(() => { document.querySelector('#card-regel-broken-links').open = true; }); await p.locator('button[data-breaker="regel-broken-links"]').first().click(); await p.waitForTimeout(200);
      const nach = Number(await zahl());
      out.faelle.push({ gr, name: 'notbremse-zaehler', reiter_bleibt: (await tab()) === 'routine', bestaetigung: nach === vor - 1, naechstes: (await p.innerText('#view-container')).includes(nach + ' Aufgaben liefen allein durch'), vor, nach });
    } catch (e) { out.faelle.push({ gr, name: 'notbremse-zaehler', abbruch: String(e).slice(0, 140) }); }
    try {
      await start('offen'); await p.click('#q-ads-budget-alpenblick').catch(() => {}); await p.waitForTimeout(150);
      const an = async (t) => { await p.fill('#note-ads-budget-alpenblick', t); return p.isEnabled('#approve-ads-budget-alpenblick'); };
      const leer = [await an('123456'), await an('aaaaa'), await an('.....')];
      out.faelle.push({ gr, name: 'begruendung-woerter', reiter_bleibt: (await tab()) === 'offen', bestaetigung: leer.every((x) => !x), naechstes: await an('Deckel ist ok'), leer });
    } catch (e) { out.faelle.push({ gr, name: 'begruendung-woerter', abbruch: String(e).slice(0, 140) }); }
    // Zwei Klicks, bevor die Seite neu gezeichnet ist: ein Eintrag
    try {
      await start('offen'); await zeile('geo-faq-bergwerk')();
      const vorher = Number(await p.textContent('#cnt-log'));
      await p.evaluate(() => { const k = document.querySelector('#approve-geo-faq-bergwerk'); k.click(); k.click(); }); await p.waitForTimeout(200);
      const nachher = Number(await p.textContent('#cnt-log'));
      out.faelle.push({ gr, name: 'doppelklick', reiter_bleibt: (await tab()) === 'offen', bestaetigung: nachher === vorher + 1, naechstes: await sichtbar('#card-geo-faq-bergwerk.bestaetigung'), vorher, nachher });
    } catch (e) { out.faelle.push({ gr, name: 'doppelklick', abbruch: String(e).slice(0, 140) }); }
    // Ein Nein bleibt, wie im Gate: kein Knopf zum Zurücknehmen, auch nach dem Neuladen liegt die Karte nicht wieder offen
    try {
      await start('offen'); await zeile('geo-faq-bergwerk')();
      await p.click('#card-geo-faq-bergwerk button[data-action="abgelehnt"]'); await p.waitForTimeout(200);
      const da = await sichtbar('#card-geo-faq-bergwerk.bestaetigung'), knopf = await p.locator('[data-undo]').count();
      await p.goto(url); await p.waitForTimeout(250); await p.evaluate(() => document.querySelector('[data-tab="offen"]').click()); await p.waitForTimeout(200);
      out.faelle.push({ gr, name: 'nein-bleibt', reiter_bleibt: (await tab()) === 'offen', bestaetigung: da && knopf === 0, naechstes: await p.locator('#approve-geo-faq-bergwerk, #q-geo-faq-bergwerk').count() === 0, knopf });
    } catch (e) { out.faelle.push({ gr, name: 'nein-bleibt', abbruch: String(e).slice(0, 140) }); }
    // Was die Karte „nicht zurücknehmen“ nennt, bekommt nach der Freigabe kein „Rückgängig“. Ein verschickter Bericht ist weg.
    try {
      const undo = {};
      await start('offen');
      for (const id of ['ads-budget-alpenblick', 'monatsbericht-nov-alpenblick']) {
        if (await p.locator(`#q-${id}`).count()) await zeile(id)(); await p.fill(`#note-${id}`, 'Zahlen geprüft und gut'); await p.waitForTimeout(1100); await p.click(`#approve-${id}`); await p.waitForTimeout(300);
        undo[id] = [await sichtbar(`#card-${id}.bestaetigung`), await p.locator(`[data-undo="${id}"]`).count()].join();
      }
      const text = await p.evaluate(() => { nimmZurueck('monatsbericht-nov-alpenblick'); return state.erledigteIds.includes('monatsbericht-nov-alpenblick'); });
      out.faelle.push({ gr, name: 'verschickt-bleibt-verschickt', reiter_bleibt: undo['monatsbericht-nov-alpenblick'] === 'true,0', bestaetigung: text, naechstes: undo['ads-budget-alpenblick'] === 'true,1', undo });
    } catch (e) { out.faelle.push({ gr, name: 'verschickt-bleibt-verschickt', abbruch: String(e).slice(0, 140) }); }
    // Reiterpfeil (30.12.): Am Handy schiebt ein Tipp auf den Pfeil die Leiste weiter, bis jeder Reiter einmal frei stand. Gewechselt wird dabei
    // nicht. Am Ende ist der Pfeil weg, und der letzte Reiter lässt sich antippen. Am Rechner gibt es keinen Pfeil.
    try {
      await start('uebersicht');
      const leiste = () => p.evaluate(() => {
        const l = document.querySelector('.tabs'), r = l.getBoundingClientRect(), anfang = l.classList.contains('am-anfang'), ende = l.classList.contains('am-ende');
        const frei = [...l.querySelectorAll('.tab')].filter((t) => { const b = t.getBoundingClientRect(); return b.left >= r.left + (anfang ? -1 : 24) && b.right <= r.right - (ende ? -1 : 40); }).map((t) => t.dataset.tab);
        const letzter = [...l.querySelectorAll('.tab')].pop().getBoundingClientRect().right - 6;
        return { x: ende && anfang === false ? letzter : r.right - 10, y: r.top + r.height / 2, links: Math.round(l.scrollLeft), ende, frei, tasten: l.querySelectorAll('button, a, [tabindex], [role]').length };
      });
      const tipp = async (s) => { if (gr === '390') await p.touchscreen.tap(s.x, s.y); else await p.mouse.click(s.x, s.y); await p.waitForTimeout(600); };
      let s = await leiste(), weiter = true, blieb = true, tipps = 0; const gesehen = new Set(s.frei);
      while (!s.ende && tipps < 8) {
        const vor = s.links; await tipp(s); tipps += 1; s = await leiste(); s.frei.forEach((t) => gesehen.add(t));
        weiter = weiter && s.links > vor; blieb = blieb && (await tab()) === 'uebersicht';
      }
      await tipp(s);
      const danach = await tab();
      out.faelle.push({ gr, name: 'reiterpfeil', reiter_bleibt: blieb, bestaetigung: gr === '390' ? weiter && s.ende && tipps >= 1 && tipps <= 4 : s.ende && tipps === 0,
        naechstes: gesehen.size === 7 && s.tasten === 7 && danach === (gr === '390' ? 'architektur' : 'uebersicht'), tipps, gesehen: [...gesehen], tasten: s.tasten, danach, links: s.links });
    } catch (e) { out.faelle.push({ gr, name: 'reiterpfeil', abbruch: String(e).slice(0, 140) }); }
    // Rücknahmen: Protokoll behält beide Zeilen, Kennzahlen gehen zurück, Fokus und Seitenanfang stimmen,
    // die Begründung bleibt, die Lage-Zeile steht nie halb unter der Reiterleiste
    try {
      await start('protokoll');
      const kz = () => p.$$eval('.metric-val', (e) => e.map((x) => x.textContent.trim()).join());
      const geh = async (t) => { await p.evaluate((t) => document.querySelector(`[data-tab="${t}"]`).click(), t); await p.waitForTimeout(150); };
      const vorher = await kz();
      await geh('offen'); if (await p.locator('#q-ads-budget-alpenblick').count()) await zeile('ads-budget-alpenblick')();
      await p.fill('#note-ads-budget-alpenblick', 'Grund bleibt stehen'); await p.click('#approve-ads-budget-alpenblick'); await p.waitForTimeout(900);
      const lageFrei = await p.evaluate(() => { const t = document.querySelector('.tabs').getBoundingClientRect().bottom, l = document.querySelector('.lage-bar').getBoundingClientRect(); return l.top >= t || l.bottom <= t; });
      await p.click('[data-undo="ads-budget-alpenblick"]'); await p.waitForTimeout(150);
      const grundBleibt = await p.inputValue('#note-ads-budget-alpenblick') === 'Grund bleibt stehen' && await p.isEnabled('#approve-ads-budget-alpenblick');
      await zeile('geo-faq-bergwerk')();
      await p.click('#approve-geo-faq-bergwerk'); await p.waitForTimeout(200);
      const fokus = await p.evaluate(() => document.activeElement.id === 'card-geo-faq-bergwerk');
      await p.click('[data-undo="geo-faq-bergwerk"]'); await p.waitForTimeout(150);
      await geh('protokoll'); const zahlenZurueck = vorher === await kz();
      await geh('routine'); await p.evaluate(() => { document.querySelector('#card-regel-broken-links').open = true; });
      await p.click('button[data-breaker="regel-broken-links"]'); await p.waitForTimeout(150);
      const zeilen = await p.evaluate(() => Number(document.getElementById('cnt-log').textContent));
      await geh('offen'); await p.evaluate(() => { const e = document.querySelector('[id^="q-breaker-"]'); if (e) e.click(); }); await p.waitForTimeout(100);
      await p.evaluate(() => document.querySelector('[data-notbremse-zurueck]').click()); await p.waitForTimeout(150);
      const protokollBleibt = await p.evaluate(() => Number(document.getElementById('cnt-log').textContent)) === zeilen + 1;
      const aktiv = await p.evaluate(() => [...document.querySelectorAll('.tab[aria-current="page"]')].map((t) => t.dataset.tab).join()) === 'offen';
      await geh('architektur'); await p.evaluate(() => scrollTo(0, document.body.scrollHeight)); await p.click('#reset-btn'); await p.waitForTimeout(150);
      const oben = await p.evaluate(() => scrollY) === 0;
      out.faelle.push({ gr, name: 'ruecknahmen', reiter_bleibt: aktiv && oben, bestaetigung: fokus && zahlenZurueck && lageFrei && grundBleibt, naechstes: protokollBleibt, aktiv, oben, fokus, zahlenZurueck, lageFrei, grundBleibt });
    } catch (e) { out.faelle.push({ gr, name: 'ruecknahmen', abbruch: String(e).slice(0, 140) }); }
    await ctx.close();
    // Formularfelder hell, auch wenn Browser oder Einbettung ein dunkles Farbschema vorgeben
    try {
      const dctx = await b.newContext({ ...opt, colorScheme: 'dark' }); const d = await dctx.newPage();
      await d.goto(url); await d.evaluate(() => localStorage.clear()); await d.goto(url); await d.waitForTimeout(250);
      // wie eine Einbettung, die von außen ein dunkles Schema erzwingt
      await d.addStyleTag({ content: ':root { color-scheme: dark !important; }' });
      const pruefe = () => d.evaluate(() => {
        const lum = (c) => { const m = c.match(/\d+(\.\d+)?/g).map(Number); const [r, g, bl] = m.slice(0, 3).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * bl; };
        return [...document.querySelectorAll('textarea, input:not([type=range]):not([type=checkbox]):not([type=radio]), select')].filter((e) => e.offsetParent)
          .map((e) => { const cs = getComputedStyle(e); return { id: e.id || e.className, hell: lum(cs.backgroundColor) > 0.85, dunkleSchrift: lum(cs.color) < 0.2 }; });
      });
      const felder = [];
      await d.evaluate(() => document.querySelector('[data-tab="offen"]').click()); await d.waitForTimeout(200);
      felder.push(...(await pruefe()));
      // Peec-Karte mit Begründung und Beleg-Feldern
      await d.click('#q-peec-a31'); await d.waitForTimeout(200);
      await d.click('#alles-peec-a31 > summary'); await d.waitForTimeout(150);
      felder.push(...(await pruefe()));
      const schlecht = felder.filter((f) => !f.hell || !f.dunkleSchrift);
      out.faelle.push({ gr, name: 'felder-hell', reiter_bleibt: felder.length >= 3, bestaetigung: !schlecht.length, naechstes: true, schlecht: schlecht.slice(0, 3) });
      await dctx.close();
    } catch (e) { out.faelle.push({ gr, name: 'felder-hell', abbruch: String(e).slice(0, 140) }); }
  }));
  await markenLauf; await doppelLauf; await b.close(); console.log(JSON.stringify(out));
})().catch((e) => console.log(JSON.stringify({ abbruch: String(e) })));
"""


def pruefe_saetze() -> list[str]:
    """Letzter Blick 24.12.: zwei Sätze der Demo über das echte Gate, gegen das echte Gate gehalten. Gibt die falschen zurück."""
    import sqlite3
    import tempfile
    from gate_core import DEMO_AGENT_TOKEN, DEMO_REVIEWER_TOKEN, FreigabeGate

    seite, falsch = (HIER / "index.html").read_text(encoding="utf-8"), []
    with tempfile.TemporaryDirectory(prefix="klick-saetze-") as t:
        gate = FreigabeGate(db_pfad=pathlib.Path(t) / "gate.sqlite", audit_pfad=pathlib.Path(t) / "audit.jsonl")
        conn = sqlite3.connect(pathlib.Path(t) / "gate.sqlite")
        anzahl = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchone()[0]
        conn.close()
        if f"Die SQLite-Datei hat {({8: 'acht', 9: 'neun', 10: 'zehn', 11: 'elf'}).get(anzahl, anzahl)} Tabellen" not in seite:
            falsch.append(f"Tabellen: es sind {anzahl}")
        pid = gate.erstelle_proposal(DEMO_AGENT_TOKEN, {"mandant_id": "alpenblick-hotel", "tool_name": "cms.publish_page", "vorschlag_id": "auflage",
                                                        "args": {"slug": "auflage"}})[1]["proposal_id"]
        code, _ = gate.entscheide_proposal(DEMO_REVIEWER_TOKEN, pid, {"decision": "freigegeben_mit_auflage", "notiz": "Nur bis 18 Uhr",
                                                                    "display_hash": gate.anzeige_hash(pid)})
        if code != 200 and "Mit Auflage freigegeben. Im echten Gate gibt es dafür ein Ticket." in seite:
            falsch.append(f"Auflage: das Gate antwortet {code}")
    return falsch


def laufe_node(skript: str, *werte: str, zeit: int) -> subprocess.CompletedProcess[str]:
    """Das Skript kommt über die Standardeingabe, nicht als „node -e“: Unter Windows darf eine Befehlszeile höchstens 32.767 Zeichen lang sein.
    process.argv beginnt damit wie bei einer Datei, der erste Wert ist process.argv[2]."""
    return subprocess.run(["node", "-", *werte], input=skript, capture_output=True, text=True, encoding="utf-8", timeout=zeit)


def pruefe_klicks() -> dict:
    if not shutil.which("node"):
        raise RuntimeError("node fehlt")

    class Leise(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    class Server(http.server.ThreadingHTTPServer):
        def handle_error(self, *a):  # abgebrochene Verbindungen des Browsers sind kein Fehler
            pass

    server = Server(("127.0.0.1", 0), functools.partial(Leise, directory=str(HIER)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/index.html"
        lauf = laufe_node(SKRIPT, url, LUECKE, zeit=300)
        d = json.loads(lauf.stdout.strip().splitlines()[-1]) if lauf.stdout.strip() else {"abbruch": lauf.stderr[-300:]}
    finally:
        server.shutdown()
    if "abbruch" in d:
        raise RuntimeError(d["abbruch"])
    schlecht = [f for f in d["faelle"] if not (f.get("reiter_bleibt") and f.get("bestaetigung") and f.get("naechstes"))]
    saetze = pruefe_saetze()
    return {"ok": not schlecht and not d["fehler"] and not saetze and len(d["faelle"]) == 72,
            "grund": f"{len(d['faelle'])} Fälle, falsche Sätze: {saetze}, nicht erfüllt: {[(f['gr'], f['name'], {k: v for k, v in f.items() if k not in ('gr', 'name')}) for f in schlecht]}, JS-Fehler: {d['fehler']}"}


if __name__ == "__main__":
    # Exit-Code ungleich 0 bei jedem roten Fall (Fund von Fable 17.12.: vorher endete der Test immer mit 0)
    try:
        ergebnis = pruefe_klicks()
    except Exception as fehler:  # node, Browser oder Server fehlen: das ist nicht grün
        ergebnis = {"ok": False, "grund": f"nicht ausführbar: {fehler}"}
    print(ergebnis)
    sys.exit(0 if ergebnis["ok"] else 1)
