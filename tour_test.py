"""Tour-Test: spielt die Startseite durch. Sie ist die Tour: eine Bühne mit Tor, eine Zeile, ein Knopf.

Läuft mit Playwright (node, require('playwright')) gegen index.html über einen lokalen Server auf einem freien Port.
Größen: 390 (iPhone 13), 1440, 390 mit prefers-reduced-motion, 320 (schmales Handy) und 844 quer.

Vier feste Fälle, je Größe (Fall 3 einmal, mit gebremstem Netz):
1. Wer stur alle 700 ms auf dieselbe Stelle tippt, kommt ohne Schleife zu den Offenen Freigaben.
2. Dasselbe über Ablehnen.
3. Langsam geladen erscheint „nicht vollständig laden“ nie und nichts verschiebt sich. Fehlt eine Datendatei wirklich, steht die Meldung da.
4. Bühne, Zeile und Knopf liegen in jedem Bild auf denselben Pixeln, gemessen in jedem gezeichneten Bild beider Wege.

Dazu jeder Schritt einzeln: ein Satz, ein Hauptknopf, der Knopf ist die einzige dunkle Fläche, nichts läuft über.
Die Durchfahrt, angehalten und zu festen Zeiten gemessen: Großes fährt erst, wenn das Tor offen ist, die Karte liegt vor dem hinteren und
hinter dem vorderen Pfosten und kommt dahinter wieder heraus. Bewegt wird nur transform. Beim Stopp rührt sich das Tor nicht.
Zahlen und Zeiten auf der Bühne kommen aus den Karten der Demo, die Prozent rechnet der Test selbst nach.
Alle Wege hinaus (Beenden, Esc, anderer Reiter, neu laden, zurücksetzen) führen auf den Anfang, und die Demo bleibt unberührt.

`python tour_test.py --gegenprobe` baut absichtlich gebrochene Kopien und verlangt, dass genau die passende Prüfung rot wird.
"""

from __future__ import annotations

import concurrent.futures
import functools
import http.server
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading

HIER = pathlib.Path(__file__).resolve().parent

SKRIPT = r"""
const { chromium, devices } = require('playwright');
const [, url, nurGruppe = '', nurGroesse = ''] = process.argv;
const START = ['Was darf allein raus, und was braucht dich?', 'Tour starten', 'Defekter Link'];
const SCHRITTE = (ja) => [
  ['Das sieht ein Kunde. Also wartet es auf dich.', 'Freigeben', 'Skiservice-Zeiten'],
  ['Der Monatsbericht. Den holt keiner zurück.', 'Freigeben', 'Rekord-November'],
  [ja ? 'Stopp. Bei Großem reicht ein Klick nicht.' : 'Gut gesehen. Es sind nur plus 4 Prozent.', 'Zurückschicken', 'Rekord-November'],
  ['Jetzt stimmt es, und der Grund steht dabei.', 'Freigeben', '5.013 Klicks'],
  ['Kleines läuft allein. Großes wartet auf dich.', 'Selbst ausprobieren', null],
];
// Läuft in der Seite: misst die Bühne
const HELFER = () => {
  window.T = {
    el: (id) => document.getElementById(id),
    sicht: (e) => e.checkVisibility({ visibilityProperty: true, opacityProperty: true }) && e.getBoundingClientRect().height > 0,
    verschub: (e) => new DOMMatrix(getComputedStyle(e).transform).m42,
    messe() {
      const r = (e) => e.getBoundingClientRect(), k = r(T.el('karte')), b = r(T.el('buehne')), [front, seite] = ['nv', 'ns'].map((n) => r(document.querySelector(`#buehne [fill="url(#tor-${n})"]`)));
      const hinten = r(document.querySelector('#buehne [fill="url(#tor-fv)"]')), blatt = r(document.querySelector('#tuer [fill="url(#tor-la)"]'));
      const vorn = { left: front.left, right: seite.right }, mitte = (a, c) => { const l = Math.max(a.left, c.left), z = Math.min(a.right, c.right, innerWidth); return z - l > 4 ? (l + z) / 2 : null; };
      // Was liegt dort obenauf? Die leere Fläche einer SVG zählt nicht, nur was gezeichnet ist.
      const oben = (x) => { if (x === null) return null; const e = document.elementsFromPoint(x, k.top + k.height / 2).find((n) => n.tagName !== 'svg'); return T.el('karte').contains(e) ? 'karte' : e && e.ownerSVGElement === T.el('buehne').querySelector(':scope > svg:last-of-type') ? 'pfosten' : 'sonst'; };
      return { links: k.left, rechts: k.right, breite: k.width, offen: -T.verschub(T.el('tuer')) / blatt.height, vorn, oeffnung: { left: hinten.left, right: front.left }, rand: b.right, anfang: b.left, am_vorderen: oben(mitte(k, vorn)), am_hinteren: oben(mitte(k, hinten)) };
    },
    async animation(el) { for (let i = 0; i < 240; i++) { const a = el.getAnimations().find((x) => !(x instanceof CSSTransition)); if (a) return a; await new Promise(requestAnimationFrame); } throw new Error('keine Fahrt an ' + el.id); },
    felder: () => [...new Set(document.getAnimations().flatMap((a) => a.effect.getKeyframes().flatMap((f) => Object.keys(f))))].filter((f) => !['offset', 'computedOffset', 'easing', 'composite'].includes(f)).sort().join(),
    bild: () => ['start-zeile', 'start-knopf', 'start-nein', 'start-ende'].map((i) => { const e = T.el(i); return e.textContent + getComputedStyle(e).visibility + (e.getAttribute('aria-disabled') || ''); })
      .concat(T.el('buehne').className, T.el('karte').outerHTML, getComputedStyle(T.el('fahrt')).transform, T.verschub(T.el('tuer'))).join('#'),
    demo: () => JSON.stringify([state, Object.entries(localStorage).sort()]),
  };
};
(async () => {
  const b = await chromium.launch();
  const out = { pruefungen: [], fehler: [] };
  const handy = devices['iPhone 13'];
  const groessen = [['390', handy], ['1440', { viewport: { width: 1440, height: 900 } }], ['390 ohne Bewegung', { ...handy, reducedMotion: 'reduce' }],
    ['320', { viewport: { width: 320, height: 568 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true }], ['844 quer', { ...handy, viewport: { width: 844, height: 390 } }]];

  const gruppen = {
    // ---------- Startseite und jeder Schritt einzeln, mit gemessener Fahrt. Einmal mit Ja, einmal mit Nein. ----------
    async schritte(p, pruefe, name) {
      const ruhig = name.includes('ohne Bewegung'), breite = p.viewportSize().width;
      // Dunkle Flächen, gezählt am fertigen Bild: Kacheln von 10 mal 10 Pixeln, die ganz dunkel sind. Schrift ist dafür zu dünn.
      const dunkel = async () => {
        const png = (await p.screenshot({ scale: 'css' })).toString('base64');
        return p.evaluate(async (png) => {
          const img = await createImageBitmap(new Blob([Uint8Array.from(atob(png), (c) => c.charCodeAt(0))])), c = Object.assign(document.createElement('canvas'), { width: img.width, height: img.height }).getContext('2d'); c.drawImage(img, 0, 0);
          const s = T.el('start').getBoundingClientRect(), q = T.el('start-knopf').getBoundingClientRect(), r = { knopf: 0, sonst: 0 };
          for (let y = Math.max(0, Math.ceil(s.top)); y + 10 <= Math.min(s.bottom, img.height); y += 5) for (let x = 0; x + 10 <= img.width; x += 5) {
            const d = c.getImageData(x, y, 10, 10).data; let voll = true;
            for (let i = 0; voll && i < d.length; i += 4) voll = 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2] < 100;
            if (voll) r[x >= q.left - 1 && x + 10 <= q.right + 1 && y >= q.top - 1 && y + 10 <= q.bottom + 1 ? 'knopf' : 'sonst'] += 1;
          }
          return r;
        }, png);
      };
      const bild = async (was, [satz, knopf, titel], { nein = false, ende = true } = {}) => {
        await p.waitForTimeout(260); // der Knopf ist fertig umgefärbt
        const r = await p.evaluate(() => {
          const s = T.el('start'), k = T.el('karte'), kn = T.el('start-knopf'), q = kn.getBoundingClientRect(), bu = T.el('buehne').getBoundingClientRect(), kr = k.getBoundingClientRect();
          const weite = (e) => { const g = document.createRange(); g.selectNodeContents(e); return g.getBoundingClientRect(); };
          const i = k.querySelector('i'), zeilen = [...k.querySelectorAll('small')].map((e) => weite(e).right);
          return { satz: T.el('start-zeile').textContent, knopf: kn.textContent, bereit: !kn.hasAttribute('aria-disabled'), titel: k.querySelector('b').textContent, karte_da: kr.left < bu.right - 1 && kr.right > bu.left,
            nein: T.sicht(T.el('start-nein')), ende: T.sicht(T.el('start-ende')),
            passt: q.bottom <= innerHeight && T.el('start-ende').getBoundingClientRect().bottom <= innerHeight && bu.top >= document.querySelector('.tabs').getBoundingClientRect().bottom - 1, quer: document.documentElement.scrollWidth > innerWidth,
            ueber: [...k.children].filter((e) => weite(e).right > kr.right - 2 || weite(e).left < kr.left).map((e) => e.textContent), stoesst: Boolean(i && Number(getComputedStyle(i).opacity)) && zeilen.some((z) => z > i.getBoundingClientRect().left),
            im_bild: kr.left >= 0 && kr.right <= innerWidth, zu: T.verschub(T.el('tuer')) === 0, ruhe: document.getAnimations().length === 0, schild: 0.034 * bu.width, klein: Math.min(...[...k.querySelectorAll('*')].map((e) => parseFloat(getComputedStyle(e).fontSize))),
            zeilen: Math.round(weite(T.el('start-zeile')).height / parseFloat(getComputedStyle(T.el('start-zeile')).lineHeight)), h1: document.querySelectorAll('h1').length, fremd: s.querySelectorAll('img, canvas, video, [role=dialog]').length };
        });
        r.dunkel = await dunkel();
        const schlecht = []; const soll = (ok, w) => { if (!ok) schlecht.push(w); };
        soll(r.satz === satz && r.knopf === knopf && r.bereit, 'steht da: ' + [r.satz, r.knopf, r.bereit]); soll(titel ? r.titel === titel && r.karte_da && r.im_bild : !r.karte_da, 'Karte ' + r.titel + ' ' + r.karte_da + r.im_bild);
        soll(r.nein === nein && r.ende === ende, 'Ablehnen ' + r.nein + ', Beenden ' + r.ende); soll(r.dunkel.knopf > 20 && r.dunkel.sonst === 0, 'dunkle Flächen ' + JSON.stringify(r.dunkel));
        soll(r.passt, 'nicht alles im Bild'); soll(!r.quer, 'rollt quer'); soll(!r.ueber.length, 'läuft über: ' + r.ueber); soll(!r.stoesst, 'Text stößt an die Marke'); soll(r.zu, 'Tor steht offen'); soll(r.ruhe, 'etwas bewegt sich noch');
        soll(r.schild >= (breite < 360 ? 10.8 : 13), 'Schild ' + r.schild); soll(r.klein >= (breite < 360 ? 9.9 : 12), 'kleinste Schrift ' + r.klein); soll(r.zeilen <= (breite < 360 ? 2 : 1), 'Satz über ' + r.zeilen + ' Zeilen');
        soll(!/[·–—]|HMAC|SHA|Hash|Token|Regel/.test(r.satz + r.knopf) && r.satz.length <= 46, 'Wortwahl'); soll(r.h1 === 1 && !r.fremd, 'fremdes Element');
        pruefe('Bild ' + was, !schlecht.length, schlecht.join(', '));
      };
      const bereit = () => p.waitForFunction(() => !T.el('start-knopf').hasAttribute('aria-disabled'), null, { timeout: 15000 });
      // Eine Fahrt, angehalten und zu festen Zeiten gemessen. gross: die Karte steht am Tor und wartet, bis es offen ist.
      const fahrt = async (was, gross) => {
        const m = await p.evaluate(async ([gross, ruhig]) => {
          const [tuer, fahrt, knopf] = ['tuer', 'fahrt', 'start-knopf'].map(T.el), vorher = T.messe(); knopf.click();
          if (ruhig) { await new Promise((r) => setTimeout(r, 500)); const steht = T.messe(), an = [tuer, fahrt].flatMap((e) => e.getAnimations()).length; return { vorher, steht, an, blass: knopf.getAttribute('aria-disabled') === 'true', blau: T.el('buehne').className }; }
          const t = await T.animation(tuer), dauer = t.effect.getTiming().duration, faehrt_mit = fahrt.getAnimations().length; t.pause();
          t.currentTime = 0; const zu = T.messe(); t.currentTime = dauer / 2; const halb = T.messe();
          const f1 = gross ? null : fahrt.getAnimations()[0]; if (f1) f1.pause(); const felder = T.felder(); t.finish();
          const f = f1 || await T.animation(fahrt); f.pause(); const d = f.effect.getTiming().duration, werte = [];
          for (let i = 0; i <= 20; i++) { f.currentTime = d * i / 20 - (i === 20 ? 0.01 : 0); werte.push(T.messe()); }
          const blass = knopf.getAttribute('aria-disabled') === 'true', blau = T.el('buehne').className, text = knopf.textContent; f.finish();
          return { vorher, zu, halb, faehrt_mit, felder, werte, blass, blau, text };
        }, [gross, ruhig]);
        const w = ruhig ? [m.steht] : m.werte, vp = w[0].vorn, schlecht = []; const soll = (ok, x) => { if (!ok) schlecht.push(x); };
        soll(m.vorher.offen === 0, 'Tor war schon offen'); soll(m.blass, 'Knopf nicht blass'); soll(m.blau === 'buehne an', 'Licht ' + m.blau);
        soll(w.every((x) => x.offen > 0.7), 'Karte fährt gegen das Tor'); soll(w.every((x) => x.am_vorderen !== 'karte'), 'Karte liegt vor dem vorderen Pfosten'); soll(w.every((x) => x.am_hinteren === null || x.am_hinteren === 'karte'), 'Karte liegt hinter dem hinteren Pfosten');
        // Ohne Bewegung gibt es nur das eine Bild hinter dem Tor, und die kleine Karte ist schmal: da steckt sie links noch im Pfosten
        soll(w.some((x) => x.links < (ruhig && !gross ? vp.right : vp.left) - 2 && x.rechts > vp.right + 2 && x.am_vorderen === 'pfosten'), 'steht nie hinter dem vorderen Pfosten');
        if (ruhig) soll(m.an === 0, 'bewegt sich trotz reduzierter Bewegung');
        else {
          soll(m.zu.offen === 0 && m.halb.offen > 0.05 && m.halb.offen < 0.75, 'Tor rollt nicht hoch'); soll(gross ? m.faehrt_mit === 0 : m.faehrt_mit === 1, gross ? 'Großes wartet nicht auf das offene Tor' : 'Kleines wartet');
          soll(w.every((x, i) => !i || (x.links > w[i - 1].links && x.breite < w[i - 1].breite)), 'fährt nicht stetig nach hinten rechts'); soll(w.some((x) => x.links > vp.left && x.rechts > vp.right + 10 && x.links < x.rand), 'kommt nicht wieder heraus');
          soll(w[w.length - 1].links >= Math.min(w[0].rand, 1e9) - 1, 'steht am Ende noch auf der Bühne'); soll(m.felder.split(',').filter((f) => !['transform', 'opacity', 'backgroundColor', 'color'].includes(f)).length === 0 && m.felder.includes('transform'), 'bewegt mehr als transform: ' + m.felder);
          soll(m.text === (gross ? 'Geht raus' : 'Kein Klick nötig'), 'Knopf sagt ' + m.text);
        }
        pruefe('Fahrt ' + was, !schlecht.length, schlecht.join(', ')); await bereit();
      };
      // Was die Bühne zeigt, steht so in den Karten der Demo. Die Prozent rechnet der Test selbst.
      const quelle = await p.evaluate(() => { const k = (id) => baseData.freigabe_karten.find((x) => x.id === id); return { bericht: k('monatsbericht-nov-alpenblick').diff, stufe: k('monatsbericht-nov-alpenblick').risiko.stufe, faq: k('geo-faq-bergwerk') }; });
      const [, nach, mNach, vor, mVor] = /([\d.]+) im (\p{L}+), ([\d.]+) im (\p{L}+)/u.exec(quelle.bericht.hinzugefuegt[0]), zahl = (t) => Number(t.replace('.', '')), prozent = Math.round((zahl(nach) / zahl(vor) - 1) * 100);
      const karte = () => p.evaluate(() => { const k = T.el('karte'), m = k.querySelector('mark'), i = k.querySelector('i'), farbe = (e) => getComputedStyle(e).backgroundColor; return { text: k.innerText.replace(/\s+/g, ' '), markiert: Boolean(m) && farbe(m) !== 'rgba(0, 0, 0, 0)' && getComputedStyle(i).opacity === '1', marke: i && i.textContent, licht: T.el('buehne').className }; });

      await bild('Start', START, { ende: false });
      const druck = await p.evaluate(() => [getComputedStyle(T.el('start-knopf')).webkitTapHighlightColor]);
      const q = await p.locator('#start-knopf').boundingBox(); await p.mouse.move(q.x + q.width / 2, q.y + q.height / 2); await p.mouse.down(); await p.waitForTimeout(60);
      druck.push(await p.evaluate(() => Number(getComputedStyle(T.el('start-knopf')).opacity))); await p.mouse.move(2, 2); await p.mouse.up();
      pruefe('gedrückt sieht man am Knopf, kein graues Rechteck', druck[0] === 'rgba(0, 0, 0, 0)' && druck[1] < 0.8, JSON.stringify(druck));
      for (const ja of [true, false]) {
        const [ski, bericht, stopp, neu, schluss] = SCHRITTE(ja), weg = ja ? 'Ja: ' : 'Nein: ';
        if (ja) await fahrt('Kleines von selbst', false); else { await p.click('#start-knopf'); await bereit(); }
        if (ja) { await bild('Skiservice', ski); const k = await karte(); pruefe('Skiservice: Zeiten aus der Demo-Karte, Stufe 2', k.text.includes('Stufe 2') && k.text.includes('08 bis 19 Uhr') && quelle.faq.risiko.stufe === 2 && quelle.faq.diff.hinzugefuegt.join(' ').includes('08:00 bis 19:00'), k.text); await fahrt('Stufe 2 nach dem Ja', true); }
        else { await p.click('#start-knopf'); await bereit(); }
        if (ja) { await bild('Monatsbericht', bericht, { nein: true }); const k = await karte(); pruefe('Monatsbericht: Zahlen aus der Demo-Karte, noch nichts verraten', k.text.includes('Stufe 3') && quelle.stufe === 3 && k.text.includes(`${mVor} ${vor}`) && k.text.includes(`${mNach} ${nach}`) && !k.markiert && quelle.bericht.entfernt.join(' ').includes('Rekord'), JSON.stringify(k)); }
        // Stopp: in jedem gezeichneten Bild bleibt das Tor zu und die Karte davor
        const halt = await p.evaluate(async (sel) => { document.querySelector(sel).click(); let offen = 0, rechts = -1e9, blass = true; const t0 = performance.now(); while (performance.now() - t0 < 700) { await new Promise(requestAnimationFrame); const m = T.messe(); offen = Math.max(offen, m.offen); rechts = Math.max(rechts, m.rechts); blass = blass && T.el('start-knopf').hasAttribute('aria-disabled'); } return { offen, vor: rechts < T.messe().vorn.left, blass }; }, ja ? '#start-knopf' : '#start-nein');
        await bereit(); await bild(weg + 'zurückschicken', stopp); const s = await karte();
        pruefe(weg + 'Tor bleibt zu, Rekord und die Prozent sind markiert', halt.offen === 0 && halt.vor && halt.blass && s.markiert && s.marke === `+${prozent} %` && prozent === 4 && s.licht.trim() === (ja ? 'buehne an rot' : 'buehne'), JSON.stringify([halt, s, prozent]));
        // Die Karte wechselt ihren Text erst, wenn sie ganz von der Bühne ist
        const wechsel = await p.evaluate(async () => { const b = () => T.el('karte').querySelector('b').textContent, alt = b(); T.el('start-knopf').click(); let vorher = T.messe(); for (let i = 0; i < 400 && b() === alt; i++) { vorher = T.messe(); await new Promise(requestAnimationFrame); } return { draussen: vorher.rechts <= vorher.anfang + 1, offen: vorher.offen }; });
        await bereit(); await bild(weg + 'neue Fassung', neu); const n = await karte();
        pruefe(weg + 'neue Fassung mit Zahl, Prozent und Grund, der Wechsel passiert außerhalb der Bühne', n.text.includes(`${nach} Klicks`) && n.text.includes(`plus ${prozent} Prozent`) && /Grund: \S+ \S+/.test(n.text) && !/Rekord/.test(n.text) && (ruhig || wechsel.draussen) && wechsel.offen === 0 && n.licht.trim() === 'buehne', JSON.stringify([n, wechsel]));
        if (ja) await fahrt('Stufe 3 mit Grund', true); else { await p.click('#start-knopf'); await bereit(); }
        await bild(weg + 'Schluss', schluss); await p.click('#start-knopf'); await p.waitForTimeout(200);
        pruefe(weg + 'der letzte Knopf führt zu den Offenen Freigaben', await p.isVisible('#view-container article.card') && !(await p.isVisible('#start')) && await p.evaluate(() => activeTab === 'offen' && scrollY === 0), '');
        await p.click('.tab[data-tab="uebersicht"]'); await p.waitForTimeout(200);
      }
    },

    // ---------- Fall 1, 2 und 4: stur tippen, alle 700 ms dieselbe Stelle ----------
    async stur(p, pruefe) {
      for (const ja of [true, false]) {
        await p.goto(url); await p.waitForTimeout(400); const vorher = await p.evaluate(() => T.demo());
        const [stelle, daneben] = await p.evaluate(() => ['start-knopf', 'start-nein'].map((i) => { const r = T.el(i).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }));
        await p.evaluate(() => {
          window.lagen = {}; window.saetze = [];
          const sieh = () => { if (T.el('start').hidden) return; for (const s of ['#start h1', '#buehne', '#start-zeile', '#start-knopf', '.start-neben']) { const r = document.querySelector(s).getBoundingClientRect(); (window.lagen[s] = window.lagen[s] || new Set()).add([r.x, r.y, r.width, r.height].map((v) => v.toFixed(2)).join('/')); }
            const z = T.el('start-zeile').textContent; if (window.saetze.at(-1) !== z) window.saetze.push(z); requestAnimationFrame(sieh); }; sieh();
        });
        const t0 = Date.now(); let n = 0, da = false;
        while (!da && Date.now() - t0 < 45000) {
          // Am Satz entschieden, nicht am Knopf: der Satz steht knapp eine Sekunde früher da. Sonst träfe ein Tipp genau beim Wechsel noch Freigeben.
          const [x, y] = !ja && (await p.textContent('#start-zeile')).startsWith('Der Monatsbericht') ? daneben : stelle;
          await p.mouse.click(x, y); n += 1; await p.waitForTimeout(Math.max(0, t0 + n * 700 - Date.now())); da = await p.evaluate(() => T.el('start').hidden);
        }
        const dauer = (Date.now() - t0) / 1000; await p.mouse.click(...stelle); await p.waitForTimeout(150); // einer zu viel darf nichts entscheiden
        const r = await p.evaluate(() => ({ tab: activeTab, saetze: window.saetze, erledigt: state.erledigteIds.length, lagen: Object.fromEntries(Object.entries(window.lagen).map(([k, v]) => [k, [...v]])), demo: T.demo() }));
        const soll = [START[0], 'Kleines läuft allein.', ...SCHRITTE(ja).map((s) => s[0])], weg = ja ? 'Hauptknopf' : 'Ablehnen';
        pruefe(`stur ${weg}: jeder Satz genau einmal, dann Offene Freigaben`, da && r.tab === 'offen' && JSON.stringify(r.saetze) === JSON.stringify(soll) && dauer < 30, JSON.stringify([r.tab, n, dauer, r.saetze]));
        pruefe(`stur ${weg}: keine Karte der Demo entschieden`, r.erledigt === 0 && r.demo === vorher, String(r.erledigt));
        const wandert = Object.entries(r.lagen).filter(([, v]) => v.length !== 1);
        pruefe(`stur ${weg}: Bühne, Zeile und Knopf in jedem Bild auf denselben Pixeln`, Object.keys(r.lagen).length === 5 && !wandert.length, JSON.stringify(wandert).slice(0, 300));
      }
    },

    // ---------- Alle Wege hinaus führen auf den Anfang, die Demo bleibt, wie sie war ----------
    async raus(p, pruefe) {
      const bild = () => p.evaluate(() => T.bild()), demo = () => p.evaluate(() => T.demo()), bereit = () => p.waitForFunction(() => !T.el('start-knopf').hasAttribute('aria-disabled'), null, { timeout: 15000 });
      // Eine eigene Entscheidung von vorher muss alles überstehen
      await p.click('.tab[data-tab="offen"]'); await p.click('#q-geo-faq-bergwerk'); await p.waitForTimeout(1100); /* Doppelklick-Schutz */ await p.click('#approve-geo-faq-bergwerk'); await p.waitForTimeout(200); await p.click('.tab[data-tab="uebersicht"]'); await p.waitForTimeout(200);
      const anfang = await bild(), eigen = await demo(); const gleich = async (was, ok = true) => { const [x, y] = [await bild(), await demo()]; pruefe(was, ok && x === anfang && y === eigen, x.slice(0, 200)); };
      pruefe('eigene Entscheidung steht', eigen.includes('"erledigteIds":["geo-faq-bergwerk"]'), eigen.slice(0, 120));
      for (const ms of [250, 1500, 2700]) { await p.click('#start-knopf'); await p.waitForTimeout(ms); await p.click('#start-ende'); await p.waitForTimeout(600); await gleich(`Beenden nach ${ms} ms`, await p.evaluate(() => document.activeElement.id === 'start-knopf')); }
      await p.click('#start-knopf'); await bereit(); await p.click('#start-knopf'); await p.waitForTimeout(700); await p.keyboard.press('Escape'); await p.waitForTimeout(600); await gleich('Esc in der Fahrt');
      await p.click('#start-knopf'); await p.waitForTimeout(700); await p.click('.tab[data-tab="protokoll"]'); await p.waitForTimeout(200); const dort = await p.isVisible('#view-container h1') && !(await p.isVisible('#start'));
      await p.click('.tab[data-tab="uebersicht"]'); await p.waitForTimeout(3000); await gleich('anderer Reiter und zurück', dort);
      await p.click('#start-knopf'); await p.waitForTimeout(700); await p.reload(); await p.waitForTimeout(400); await gleich('neu geladen');
      // Nur mit der Tastatur: der Fokus bleibt die ganze Zeit auf dem einen Knopf
      await p.focus('#start-knopf'); let fokus = true;
      for (let i = 0; i < 6; i++) { await p.keyboard.press('Enter'); if (i < 5) { await bereit(); fokus = fokus && await p.evaluate(() => document.activeElement.id === 'start-knopf'); } }
      await p.waitForTimeout(200); pruefe('nur mit Enter bis zu den Offenen Freigaben', fokus && await p.evaluate(() => activeTab === 'offen') && await demo() === eigen, String(fokus));
      await p.click('.tab[data-tab="uebersicht"]'); await p.click('#start-knopf'); await p.waitForTimeout(500); await p.click('#reset-btn'); await p.waitForTimeout(600);
      pruefe('Zurücksetzen mitten in der Tour', await bild() === anfang && await p.evaluate(() => state.erledigteIds.length === 0 && scrollY === 0), '');
    },
  };

  // ---------- Fall 3: Laden. Eigene Seiten, weil Netz und Dateien verändert werden. ----------
  const laden = async (pruefe) => {
    const MELDUNG = 'nicht vollständig laden';
    const seite = async (vorbereiten) => {
      const ctx = await b.newContext(handy), p = await ctx.newPage(), fehler = []; p.setDefaultTimeout(15000); p.on('pageerror', (e) => fehler.push(e.message));
      await p.addInitScript(HELFER);
      await p.addInitScript(() => { window.L = { meldung: 0, frueh: 0, bilder: 0, vorDaten: 0, halb: 0, zahlen: [], schub: [] };
        new PerformanceObserver((l) => l.getEntries().forEach((e) => L.schub.push(e.value))).observe({ type: 'layout-shift', buffered: true });
        const da = (e) => Boolean(e) && T.sicht(e), sieh = () => { const h = document.querySelector('#start h1'); if (da(h)) { L.bilder += 1; if (!window.COCKPIT_DATA) L.vorDaten += 1; if (!da(document.getElementById('start-knopf')) || !da(document.querySelector('footer'))) L.halb += 1; }
          if ([...document.querySelectorAll('p, div')].some((e) => !e.children.length && e.textContent.includes('nicht vollständig laden') && da(e))) L.meldung += 1; const z = document.getElementById('cnt-offen'); if (da(z) && !window.COCKPIT_DATA) L.frueh += 1; if (da(z) && L.zahlen.at(-1) !== z.textContent) L.zahlen.push(z.textContent); requestAnimationFrame(sieh); }; requestAnimationFrame(sieh); });
      if (vorbereiten) await vorbereiten(p, ctx); return { p, ctx, fehler };
    };
    const bremse = async (p, ctx) => { const c = await ctx.newCDPSession(p); await c.send('Network.enable'); await c.send('Network.emulateNetworkConditions', { offline: false, latency: 250, downloadThroughput: 90 * 1024, uploadThroughput: 50 * 1024 }); };
    const fertig = (p) => p.waitForFunction(() => !document.querySelector('.tabs').classList.contains('laedt'));
    {
      const { p, ctx, fehler } = await seite(bremse); p.goto(url).catch(() => {}); await p.waitForSelector('#start-knopf'); await fertig(p); await p.waitForTimeout(400); const l = await p.evaluate(() => window.L);
      pruefe('gebremst: die Meldung erscheint in keinem Bild', l.meldung === 0 && l.vorDaten >= 20 && !fehler.length, JSON.stringify([l, fehler]));
      pruefe('gebremst: ab dem ersten Bild steht alles da und nichts verschiebt sich', l.bilder > 0 && l.halb === 0 && l.schub.length === 0, JSON.stringify(l));
      pruefe('gebremst: die Zahl im Reiter erscheint erst, wenn die Daten da sind, und wechselt nie', JSON.stringify(l.zahlen) === '["13"]' && l.frueh === 0, JSON.stringify([l.zahlen, l.frueh])); await ctx.close();
    }
    {
      const { p, ctx, fehler } = await seite(bremse); p.goto(url).catch(() => {}); await p.waitForSelector('#start-knopf'); await p.click('#start-knopf'); await p.waitForTimeout(150);
      const spielt = await p.evaluate(() => !window.COCKPIT_DATA && T.el('start-zeile').textContent === 'Kleines läuft allein.'); await p.click('.tab[data-tab="offen"]'); const sofort = await p.evaluate(() => !window.COCKPIT_DATA && document.querySelector('.tab.active').dataset.tab === 'offen'); await fertig(p); await p.waitForTimeout(200);
      pruefe('gebremst: die Tour geht vor den Daten, ein früher Tipp auf einen Reiter kommt an', spielt && sofort && await p.isVisible('#view-container article.card') && !(await p.isVisible('#start')) && !fehler.length, JSON.stringify([spielt, sofort, fehler])); await ctx.close();
    }
    for (const [art, tu] of [['404', (r) => r.fulfill({ status: 404, body: '' })], ['Abbruch', (r) => r.abort()]]) {
      const { p, ctx } = await seite((p) => p.route('**/cockpit-data.js', tu)); await p.goto(url); await p.waitForTimeout(400); const steht = await p.isVisible(`text=${MELDUNG}`); await p.click('#start-knopf'); await p.waitForTimeout(150);
      pruefe(`cockpit-data.js fehlt (${art}): die Meldung steht da, die Tour geht trotzdem`, steht && await p.textContent('#start-zeile') === 'Kleines läuft allein.', String(steht)); await ctx.close();
    }
    {
      const { p, ctx, fehler } = await seite((p) => p.route('**/peec-cockpit-data.js', (r) => r.fulfill({ status: 404, body: '' }))); await p.goto(url); await p.waitForTimeout(400); const start = await p.isVisible(`text=${MELDUNG}`); await p.click('.tab[data-tab="ki"]'); await p.waitForTimeout(150);
      pruefe('peec-cockpit-data.js fehlt: die Meldung steht im Reiter, dem die Daten fehlen', !start && await p.isVisible(`text=${MELDUNG}`) && !fehler.length, JSON.stringify([start, fehler])); await ctx.close();
    }
    {
      const { p, ctx, fehler } = await seite(); await p.goto(url); await p.waitForTimeout(400); const l = await p.evaluate(() => window.L); pruefe('normal geladen: keine Meldung', l.meldung === 0 && l.bilder > 5 && !fehler.length, JSON.stringify([l, fehler])); await ctx.close();
    }
  };

  const auftraege = [];
  for (const [gruppe, tu] of Object.entries(gruppen)) for (const [name, opt] of groessen) auftraege.push([gruppe, name, async () => {
    const ctx = await b.newContext(opt), p = await ctx.newPage(); p.setDefaultTimeout(15000); await p.addInitScript(HELFER);
    p.on('pageerror', (e) => out.fehler.push(name + ': ' + e.message)); p.on('console', (m) => { if (m.type() === 'error') out.fehler.push(name + ' Konsole: ' + m.text()); });
    const pruefe = (was, ok, info = '') => out.pruefungen.push({ groesse: name, was, ok: ok === true, info: ok === true ? '' : info });
    await p.goto(url); await p.waitForTimeout(400); await tu(p, pruefe, name); await ctx.close();
  }]);
  auftraege.push(['laden', '390', () => laden((was, ok, info = '') => out.pruefungen.push({ groesse: '390', was, ok: ok === true, info: ok === true ? '' : info }))]);
  const offen = auftraege.filter(([g, n]) => (!nurGruppe || g === nurGruppe) && (!nurGroesse || n === nurGroesse));
  await Promise.all([1, 2, 3, 4].map(async () => { while (offen.length) { const [g, n, tu] = offen.shift(); try { await tu(); } catch (e) { out.pruefungen.push({ groesse: n, was: 'Durchlauf ' + g, ok: false, info: String(e).slice(0, 300) }); } } }));
  await b.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.log(JSON.stringify({ abbruch: String(e) })); process.exit(0); });
"""

ERWARTET = 5 * (21 + 6 + 9) + 8  # je Größe: Schritte und Fahrten, stur getippt, Wege hinaus. Dazu einmal das Laden.

# Gegenprobe: (Name, Gruppe, Stelle in index.html, kaputte Fassung, Prüfung, die rot werden muss)
KAPUTT = [
    ("Der Satz läuft in zwei Zeilen und schiebt den Knopf", "stur", "Der Monatsbericht. Den holt keiner zurück.", "Der Monatsbericht. Den holt danach wirklich keiner mehr zurück.", "auf denselben Pixeln"),
    ("Nach dem Zurückschicken kommt wieder die alte Karte und dieselbe Frage", "stur", 'sag("Jetzt stimmt es, und der Grund steht dabei.", "Freigeben");', 'sag("Der Monatsbericht. Den holt keiner zurück.", "Freigeben");', "jeder Satz genau einmal"),
    ("Der letzte Knopf fängt von vorne an", "stur", """document.querySelector('[data-tab="offen"]').click();\n      }""", "zurueck();\n      }", "stur Hauptknopf: jeder Satz genau einmal"),
    ("Ablehnen wirkt wie Freigeben", "stur", "if (weiter) weiter(false);", "if (weiter) weiter(true);", "stur Ablehnen: jeder Satz genau einmal"),
    ("Die Tour entscheidet eine Karte der Demo", "stur", 'sag("Kleines läuft allein.", "Kein Klick nötig");', 'sag("Kleines läuft allein.", "Kein Klick nötig"); state.erledigteIds.push("geo-faq-bergwerk");', "keine Karte der Demo entschieden"),
    ("Die Fehlermeldung steht schon beim Laden da", "laden", '<div id="view-container" hidden>', '<div id="view-container">', "gebremst: die Meldung erscheint in keinem Bild"),
    ("Fehlende Daten bleiben still", "laden", 'else document.getElementById("view-container").hidden = false;', "", "cockpit-data.js fehlt (404)"),
    ("Die Zahl steht da, bevor sie bekannt ist", "laden", ".tabs.laedt .tab-count { visibility: hidden; }", "#cnt-offen { min-width: 0; }", "die Zahl im Reiter erscheint erst"),
    ("Die Startseite baut sich sichtbar auf", "laden", "body:not(:has(footer)) { visibility: hidden; }", "", "ab dem ersten Bild steht alles da"),
    ("Das Tor bleibt zu, die Karte fährt trotzdem", "schritte", 'AUF = "translateY(', 'AUF = "translateY(0%)", X = "translateY(', "Fahrt Stufe 2"),
    ("Die Karte fährt vor dem vorderen Pfosten vorbei", "schritte", ".fahrt { transform-origin:", ".fahrt { z-index: 1; transform-origin:", "Fahrt Kleines"),
    ("Großes fährt los, bevor das Tor offen ist", "schritte", "if (von === TOR) await offen;", "", "Fahrt Stufe 2"),
    ("Beim Stopp geht das Tor auf", "schritte", 'if (ja) { licht("rot");', 'if (ja) { licht("rot"); bewege(tuer, [ZU, AUF, ZU], 400);', "Ja: Tor bleibt zu"),
    ("Falsche Prozent auf der Karte", "schritte", "<i>+4 %</i>", "<i>+40 %</i>", "Ja: Tor bleibt zu"),
    ("Das Tor ist wieder so dunkel wie der Knopf", "schritte", '<path fill="url(#tor-bv)"', '<path fill="#0D3B6B"', "Bild Start"),
    ("Der Knopf bleibt in der Fahrt dunkel", "schritte", "weiter = null; bereit(false);", "weiter = null;", "Fahrt Stufe 2"),
    ("Beenden lässt das Tor offen stehen", "raus", "tuer.style.transform = fahrt.style.transform =", "fahrt.style.transform =", "Beenden nach"),
]


class _Leise(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):  # noqa: D401
        pass


class _Server(http.server.ThreadingHTTPServer):
    def handle_error(self, *a):  # abgebrochene Verbindungen des Browsers sind kein Fehler
        pass


def _lauf(ordner: pathlib.Path = HIER, gruppe: str = "", groesse: str = "") -> dict:
    if not shutil.which("node"):
        raise RuntimeError("node fehlt")
    server = _Server(("127.0.0.1", 0), functools.partial(_Leise, directory=str(ordner)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/index.html"
        lauf = subprocess.run(["node", "-e", SKRIPT, url, gruppe, groesse], capture_output=True, text=True, timeout=420)
        daten = json.loads(lauf.stdout.strip().splitlines()[-1]) if lauf.stdout.strip() else {"abbruch": lauf.stderr[-300:]}
    finally:
        server.shutdown()
        server.server_close()
    if "abbruch" in daten:
        raise RuntimeError(daten["abbruch"])
    return daten


def pruefe_tour() -> dict:
    d = _lauf()
    rot = [(p["groesse"], p["was"], p["info"]) for p in d["pruefungen"] if not p["ok"]]
    anzahl = len(d["pruefungen"])
    ok = not rot and not d["fehler"] and anzahl == ERWARTET
    return {"ok": ok, "grund": f"{anzahl - len(rot)} von {anzahl} Prüfungen grün, erwartet {ERWARTET} (390, 1440, 390 ohne Bewegung, 320, 844 quer), rot: {rot}, JS-Fehler: {d['fehler']}"}


def gegenprobe() -> bool:
    """Jede Kopie ist an einer Stelle kaputt. Bleibt die passende Prüfung grün, taugt der Test nichts."""
    original = (HIER / "index.html").read_text(encoding="utf-8")

    def eine(fall: tuple[str, str, str, str, str]) -> tuple[str, bool, str]:
        name, gruppe, alt, neu, erwartet = fall
        if original.count(alt) != 1:
            return name, False, f"Stelle {original.count(alt)} mal gefunden"
        with tempfile.TemporaryDirectory() as t:
            ordner = pathlib.Path(t)
            (ordner / "index.html").write_text(original.replace(alt, neu), encoding="utf-8")
            for teil in ("data", "fonts"):
                (ordner / teil).symlink_to(HIER / teil)
            d = _lauf(ordner, gruppe, "390")
        rot = [p["was"] for p in d["pruefungen"] if not p["ok"]]
        return name, any(erwartet in w for w in rot), f"rot: {rot}"

    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        ergebnisse = list(pool.map(eine, KAPUTT))
    for name, gut, info in ergebnisse:
        print(f"  {'erkannt' if gut else 'FEHLER '} {name}\n          {info[:260]}")
    erkannt = sum(g for _, g, _ in ergebnisse)
    print(f"Gegenprobe: {erkannt} von {len(KAPUTT)} gebrochenen Kopien erkannt")
    return erkannt == len(KAPUTT)


if __name__ == "__main__":
    if "--gegenprobe" in sys.argv:
        sys.exit(0 if gegenprobe() else 1)
    ergebnis = pruefe_tour()
    print(ergebnis["grund"])
    sys.exit(0 if ergebnis["ok"] else 1)
