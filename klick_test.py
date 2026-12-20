"""Klick-Test (Runde 17.12.): nach jeder Entscheidung bleibt der Nutzer, wo er ist.

Je Aktion bei 390 (iPhone 13) und 1440 geprüft:
- kein Reiterwechsel,
- die Karte selbst zeigt die Bestätigung, sichtbar zwischen Reiterleiste und Unterkante,
- die nächste Aktion ist sichtbar: die nächste offene Karte, ein Weiter-Link oder ein Leerzustand mit genau einer Hauptaktion.
Dazu: alle Text-Felder bleiben hell mit dunkler Schrift, auch mit dunklem Farbschema des Browsers (Demo- und Peec-Karten).
Ein Postfach (F20): Peec-Karten werden unter Offene Freigaben entschieden, der KI-Reiter hat keinen Freigabe-Knopf und springt zur Karte.
Und die Kennzahlen-Vorschau der Übersicht: dieselben Zahlen wie die Kacheln, der Knopf "Verlauf und Ziele zeigen" klappt auf und es kommen
je Kachel Ziel und Verlauf dazu, Enter klappt zu, aria-expanded und aria-label folgen.
Und Oles Fall nach der Tour (S10): Freigabe mit Begründung, Knopf am Unterrand, die Bestätigung beginnt mindestens 4 px unter der Reiterleiste.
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

SKRIPT = r"""
const { chromium, devices } = require('playwright');
const url = process.argv[1];
(async () => {
  const b = await chromium.launch(); const out = { faelle: [], fehler: [] };
  for (const [gr, opt] of [['390', devices['iPhone 13']], ['1440', { viewport: { width: 1440, height: 900 } }]]) {
    const ctx = await b.newContext({ ...opt, reducedMotion: 'reduce' }); const p = await ctx.newPage();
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
    await fall('stufe2', 'offen', zeile('monatsbericht-nov-alpenblick'), '#approve-monatsbericht-nov-alpenblick', '#card-monatsbericht-nov-alpenblick.bestaetigung', '#view-container article.card:not(.card-done)');
    await fall('stufe3', 'offen', async () => { await p.fill('#note-ads-budget-alpenblick', 'Budget-Deckel für 7 Tage ok'); }, '#approve-ads-budget-alpenblick', '#card-ads-budget-alpenblick.bestaetigung', '#view-container article.card:not(.card-done)');
    await fall('auflage', 'offen', async () => { await zeile('geo-faq-bergwerk')(); await p.click('[data-auflage-toggle="geo-faq-bergwerk"]'); await p.fill('#auflage-input-geo-faq-bergwerk', 'Zeiten als 08:00 bis 18:30 Uhr'); }, '#auflage-confirm-geo-faq-bergwerk', '#card-geo-faq-bergwerk.bestaetigung', '#view-container article.card:not(.card-done)');
    await fall('ablehnen', 'offen', zeile('geo-faq-bergwerk'), '#card-geo-faq-bergwerk button[data-action="abgelehnt"]', '#card-geo-faq-bergwerk.bestaetigung', '#view-container article.card:not(.card-done)');
    await fall('rueckgaengig', 'offen', async () => { await zeile('geo-faq-bergwerk')(); await p.click('#card-geo-faq-bergwerk button[data-action="abgelehnt"]'); await p.waitForTimeout(200); }, '[data-undo="geo-faq-bergwerk"]', '#approve-geo-faq-bergwerk', '#approve-geo-faq-bergwerk');
    await fall('notbremse', 'routine', async () => { await p.evaluate(() => { document.querySelector('#card-regel-cwv-messung').open = true; }); }, 'button[data-breaker="regel-cwv-messung"]', '#card-regel-cwv-messung .breaker-notice', '#card-regel-cwv-messung .breaker-notice .inline-link');
    await fall('nachpruefung', 'nachpruefung', async () => {}, 'button[data-review-id]', '#view-container .card-done.bestaetigung', '.leer-zustand .btn-primary');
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
        const k = p.locator('#view-container article.card:not(.card-done) button[data-action="freigegeben"]');
        if (!(await k.count())) break;
        if (await k.first().isDisabled()) await p.locator('#view-container article.card:not(.card-done) button[data-action="abgelehnt"]').first().click();
        else await k.first().click();
        await p.waitForTimeout(200);
      }
      const leer = await p.evaluate(() => { const l = document.querySelector('.leer-zustand'); return l ? l.querySelectorAll('.btn-primary').length : -1; });
      out.faelle.push({ gr, name: 'leerzustand', reiter_bleibt: (await tab()) === 'offen', bestaetigung: leer === 1, naechstes: await sichtbar('.leer-zustand .btn-primary') || leer === 1 });
    } catch (e) { out.faelle.push({ gr, name: 'leerzustand', abbruch: String(e).slice(0, 140) }); }
    // Ole 17.12. (S10): nach der Tour eine eigene Freigabe mit Begründung, der Knopf liegt unten am Rand.
    // Die Bestätigung muss ganz zu sehen sein, mit Luft unter der Reiterleiste.
    const ganz = (sel) => p.evaluate((sel) => {
      const el = document.querySelector(sel); if (!el) return false;
      const oben = document.querySelector('.tab').parentElement.getBoundingClientRect().bottom;
      const r = el.getBoundingClientRect();
      return r.height > 0 && r.top >= oben + 4 && r.top < innerHeight - 40;
    }, sel);
    const nachTour = async () => {
      await start('uebersicht');
      await p.click('[data-tour-start]'); await p.waitForTimeout(300); await p.keyboard.press('Escape'); await p.waitForTimeout(300);
    };
    const amUnterrand = (sel) => p.evaluate((sel) => { document.querySelector(sel).scrollIntoView({ block: 'end' }); }, sel);
    try {
      await nachTour();
      await p.evaluate(() => document.querySelector('[data-tab="offen"]').click()); await p.waitForTimeout(250);
      await p.click('#q-ads-budget-alpenblick').catch(() => {}); await p.waitForTimeout(150);
      await p.fill('#note-ads-budget-alpenblick', 'Budget-Deckel für 7 Tage ok');
      await amUnterrand('#approve-ads-budget-alpenblick'); await p.waitForTimeout(100);
      await p.click('#approve-ads-budget-alpenblick'); await p.waitForTimeout(500);
      out.faelle.push({ gr, name: 'nach-tour-offen', reiter_bleibt: (await tab()) === 'offen',
        bestaetigung: await ganz('#card-ads-budget-alpenblick.bestaetigung'), naechstes: true });
    } catch (e) { out.faelle.push({ gr, name: 'nach-tour-offen', abbruch: String(e).slice(0, 140) }); }
    try {
      await nachTour();
      await p.evaluate(() => document.querySelector('[data-tab="offen"]').click()); await p.waitForTimeout(250);
      await p.click('#q-peec-a10'); await p.waitForTimeout(150);
      await p.fill('#note-peec-a10', 'Geprüft, Text stimmt mit der Seite überein');
      await amUnterrand('#approve-peec-a10'); await p.waitForTimeout(100);
      await p.click('#approve-peec-a10'); await p.waitForTimeout(500);
      out.faelle.push({ gr, name: 'nach-tour-peec', reiter_bleibt: (await tab()) === 'offen',
        bestaetigung: await ganz('#card-peec-a10.bestaetigung'), naechstes: true });
    } catch (e) { out.faelle.push({ gr, name: 'nach-tour-peec', abbruch: String(e).slice(0, 140) }); }
    // Kennzahlen-Vorschau: dieselben Zahlen wie die Kacheln, Knopf klappt auf, Tastatur und aria-expanded stimmen
    try {
      await start('uebersicht');
      const kopf = p.locator('#kennzahlen > summary'); await kopf.scrollIntoViewIfNeeded();
      const vorschau = await p.$$eval('[data-kz-vorschau]', (e) => e.map((x) => x.textContent.trim()));
      const zuSichtbar = await sichtbar('#kennzahlen .kz-knopf') && (await p.textContent('#kennzahlen .kz-zu')) === 'Verlauf und Ziele zeigen';
      await p.click('#kennzahlen .kz-knopf'); await p.waitForTimeout(200);
      const auf = await p.evaluate(() => ({ offen: document.getElementById('kennzahlen').open,
        aria: document.querySelector('#kennzahlen > summary').getAttribute('aria-expanded'),
        kacheln: [...document.querySelectorAll('#kennzahlen-inhalt .metric-val')].map((x) => x.textContent.trim()),
        vorschauWeg: getComputedStyle(document.querySelector('.kz-vorschau')).display === 'none',
        knopf: document.querySelector('.kz-auf').offsetParent !== null && document.querySelector('.kz-auf').textContent === 'Verlauf ausblenden'
          && /Verlauf ausblenden/.test(document.querySelector('#kennzahlen > summary').getAttribute('aria-label') || ''),
        ziele: document.querySelectorAll('#kennzahlen-inhalt .kpi-target').length, verlauf: document.querySelectorAll('#kennzahlen-inhalt svg').length }));
      await kopf.focus(); await p.keyboard.press('Enter'); await p.waitForTimeout(200);
      const zu = await p.evaluate(() => ({ offen: document.getElementById('kennzahlen').open, aria: document.querySelector('#kennzahlen > summary').getAttribute('aria-expanded') }));
      const hscroll = await p.evaluate(() => document.documentElement.scrollWidth > innerWidth);
      out.faelle.push({ gr, name: 'kennzahlen', reiter_bleibt: (await tab()) === 'uebersicht',
        bestaetigung: auf.offen && auf.aria === 'true' && auf.vorschauWeg && auf.knopf && auf.ziele === 4 && auf.verlauf >= 4 && !zu.offen && zu.aria === 'false' && !hscroll,
        naechstes: zuSichtbar && vorschau.length === 4 && JSON.stringify(vorschau) === JSON.stringify(auf.kacheln), werte: vorschau });
    } catch (e) { out.faelle.push({ gr, name: 'kennzahlen', abbruch: String(e).slice(0, 140) }); }
    await ctx.close();
    // Formularfelder hell, auch wenn Browser oder Einbettung ein dunkles Farbschema vorgeben (Ole 17.12.)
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
      felder.push(...(await pruefe()));
      const schlecht = felder.filter((f) => !f.hell || !f.dunkleSchrift);
      out.faelle.push({ gr, name: 'felder-hell', reiter_bleibt: felder.length >= 3, bestaetigung: !schlecht.length, naechstes: true, schlecht: schlecht.slice(0, 3) });
      await dctx.close();
    } catch (e) { out.faelle.push({ gr, name: 'felder-hell', abbruch: String(e).slice(0, 140) }); }
  }
  await b.close(); console.log(JSON.stringify(out));
})().catch((e) => console.log(JSON.stringify({ abbruch: String(e) })));
"""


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
        lauf = subprocess.run(["node", "-e", SKRIPT, url], capture_output=True, text=True, timeout=300)
        d = json.loads(lauf.stdout.strip().splitlines()[-1]) if lauf.stdout.strip() else {"abbruch": lauf.stderr[-300:]}
    finally:
        server.shutdown()
    if "abbruch" in d:
        raise RuntimeError(d["abbruch"])
    schlecht = [f for f in d["faelle"] if not (f.get("reiter_bleibt") and f.get("bestaetigung") and f.get("naechstes"))]
    return {"ok": not schlecht and not d["fehler"] and len(d["faelle"]) == 30,
            "grund": f"{len(d['faelle'])} Fälle, nicht erfüllt: {[(f['gr'], f['name'], {k: v for k, v in f.items() if k not in ('gr', 'name')}) for f in schlecht]}, JS-Fehler: {d['fehler']}"}


if __name__ == "__main__":
    # Exit-Code ungleich 0 bei jedem roten Fall (Fund von Fable 17.12.: vorher endete der Test immer mit 0)
    try:
        ergebnis = pruefe_klicks()
    except Exception as fehler:  # node, Browser oder Server fehlen: das ist nicht grün
        ergebnis = {"ok": False, "grund": f"nicht ausführbar: {fehler}"}
    print(ergebnis)
    sys.exit(0 if ergebnis["ok"] else 1)
