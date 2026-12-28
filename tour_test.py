"""Tour-Test: spielt die Startseite durch. Sie erzählt eine Geschichte in fünf Schritten, danach kommen die Offenen Freigaben.

Läuft mit Playwright (node, require('playwright')) gegen index.html über einen lokalen Server auf einem freien Port.
Größen: 390 (iPhone 13), 1440, 390 mit prefers-reduced-motion, 320 (schmales Handy) und 844 quer.

Die Geschichte (seit 26.12.): Fall, Auflösung, Problem, Idee, Beweis. Es ist immer nur ein Schritt da. Der Leser tippt selbst Freigeben oder
Ablehnen, erst danach steht da, was nicht stimmte. Geprüft wird je Schritt: eine Überschrift, ein Textblock, höchstens zwei
Schriftgrößen, eine Handlung, alles zu Lesende steht über dem Knopf, die Zahlen rechnet der Test nach (Karte der Demo, Punkte gezählt).

Schritt 4 (seit 28.12. mit allen drei Stufen) steht still, bis der Leser tippt. Dann fährt Kleines ohne Klick durch (Stufe 1), was Kunden sehen
braucht einen Klick (Stufe 2), und der Fall vom Anfang geht zurück an den Agenten und danach nur mit Grund durch (Stufe 3). Den Knopf gibt es nur,
wenn der Mensch gebraucht wird. Eine Tour hinter der Geschichte gibt es nicht mehr, „Selbst ausprobieren“ führt zu den Offenen Freigaben.

Fest geprüft, je Größe (Laden einmal):
1. Schritt 1 steht still (über 3 Sekunden beobachtet) und verrät nichts: kein Tor, keine 80. Ein Doppeltipp überspringt keinen Schritt.
2. Nach einem Klick in Schritt 4 kommen die drei kleinen Karten ohne weiteren Klick durch, ohne Knopf, bei 390 jede mindestens eine Sekunde ganz
   zu lesen. Solange steht da, warum sie das dürfen: klein und 20 Mal ohne Fehler. Danach schließt das Tor.
3. Das Budget kommt nie ohne eingetragenen Grund durch: das Tor geht erst auf, wenn der ganze Grund im Feld steht. Solange
   geprüft wird oder etwas fährt, ist der Knopf unsichtbar.
4. Klicks und Enter auf den weggeblendeten Knopf bewirken nichts, an seiner Stelle liegt weder ein Link noch „Demo zurücksetzen“.
5. Zurücksetzen führt auf Schritt 1, ein Reiterwechsel aus Schritt 4 an den Anfang von Schritt 4, von selbst läuft nichts los. Danach und nach
   einem Doppelklick auf „Vorschläge prüfen“ gibt es genau einen Ablauf.
6. Wer stur alle 700 ms auf den Hauptknopf tippt, kommt durch, sieht jeden Schritt und jede Karte genau einmal und entscheidet keine Karte der
   Demo. Überschrift, Tor, Text und Knopf liegen in Schritt 4 in jedem Bild auf denselben Pixeln.
   Der Hauptknopf liegt in allen fünf Schritten auf derselben Höhe, der Fuß beginnt unter dem ersten Bildschirm. Gemessen
   auch bei 375, 360 und 430 Breite. Bei 320 und quer darf der Knopf rutschen, abgeschnitten ist nichts. Am Rechner (1440, 1280, 1024, 900 und
   1366 Breite) stehen links Überschrift, Text und Knopf, rechts das Bild, beides mittig, und der Knopf ist ohne Scrollen da.
7. Die Geschichte geht, bevor die Daten da sind, und das Nachladen setzt sie nicht zurück. Langsam geladen erscheint „nicht vollständig
   laden“ nie und nichts verschiebt sich. Fehlt eine Datendatei wirklich, steht die Meldung da.
8. Nach jedem „Freigeben“ geht das Tor auf und die Karte fährt durch.
9. Nur mit der Tastatur: Tab und Enter führen durch die Geschichte, der Fokus liegt danach auf der neuen Überschrift, in Schritt 4 bleibt er auf
   dem Knopf. Der Ring ist nie abgeschnitten.

Dazu jeder Halt in Schritt 4 einzeln: Schild, Überschrift, Text und Knopf, der bereite Knopf ist die einzige dunkle Fläche, sonst gibt es ihn nicht, nichts
läuft über. Die Stufe am Schild ist die, die unter dem Tor dunkel steht. Jede wechselnde Überschrift hat höchstens 46 Zeichen und zwei Zeilen.
Schildtext, Licht und Markierung sind im Fehlerbild rot. Das offene Tor: die Unterkante läuft parallel zum Balken und ragt nur als schmaler
Streifen heraus. Das Schild passt mit jedem Text auf den Balken.
Die Durchfahrt, angehalten und zu festen Zeiten gemessen: die Karte fährt erst, wenn das Tor offen ist, sie liegt vor dem hinteren und
hinter dem vorderen Pfosten und kommt dahinter wieder heraus. Bewegt wird nur transform.
Zahlen und Zeiten auf der Bühne kommen aus den Karten der Demo, die Prozent rechnet der Test selbst nach.
Die Demo bleibt von der Geschichte unberührt.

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
const KLEINES = ['Defekter Link', 'Tippfehler', 'Alter Bildtext'];
const GRUND = 'Budget war oft schon um 15 Uhr leer.';
const KLEIN_SATZ = 'Drei kleine laufen allein durch.';
// Der eine Textblock in Schritt 4: erst ein Satz, dann die drei Stufen, am Ende die Grenze
const FUENF = 'Der Agent hat fünf Vorschläge.', STUFEN = 'Stufe 1 Klein und 20 Mal ohne Fehler. Läuft allein. Stufe 2 Kunden sehen es. Ein Klick. Stufe 3 Es kostet Geld. Nur mit Grund.', GRENZE = 'Zahlen prüft es selbst nach. Ob ein Satz stimmt, liest du.';
const IDEE = 'Also schaut mein Freigabe-Cockpit nach, bevor es dich fragt.';
// Schritt 4: wo die Bühne auf den Leser wartet. [Schild, Überschrift, Knopf, Titel der Karte, Stufe, Textblock], bevor er tippt. Titel null: keine Karte.
const BUDGET = 'Budget auf 140 €, Agent sagt: bisher ', ZEITEN = 'Skiservice-Zeiten';
const VIER = [['Freigabe', IDEE, 'Vorschläge prüfen', KLEINES[0], '', FUENF],
  ['Stufe 2', 'Das sehen Kunden. Also fragt es dich.', 'Freigeben', ZEITEN, '2', STUFEN],
  ['Stufe 3', 'Jetzt die Karte vom Anfang.', 'Vorschlag prüfen', BUDGET + '120 €', '3', STUFEN],
  ['Fehler gefunden', 'Diesmal merkt es das Cockpit.', 'Zurück an den Agenten', BUDGET + '120 €', '3', STUFEN],
  ['Stufe 3', 'Jetzt stimmt die Zahl. Jetzt fragt es dich.', 'Mit Begründung freigeben', BUDGET + '80 €', '3', STUFEN],
  ['Freigegeben', 'Von fünf brauchten dich nur zwei.', 'Weiter', null, '', GRENZE]];
// Alles, was in Schritt 4 nacheinander auf dem Schild, in der Überschrift und auf den Karten steht
const SAETZE = [IDEE, KLEIN_SATZ, ...VIER.slice(1).map((x) => x[1])];
const SCHILDER = ['Freigabe', 'Stufe 1', 'Stufe 2', 'Freigegeben', 'Stufe 3', 'Wird geprüft', 'Fehler gefunden', 'Wird geprüft', 'Stufe 3', 'Freigegeben'];
const TITEL = [...KLEINES, ZEITEN, BUDGET + '120 €', BUDGET + '80 €'];
// Die Geschichte. Je Schritt die Überschrift, bei Schritt 2 und 3 je nachdem, was der Leser getippt hat, und der Hauptknopf.
const UEBER = { ja: ['Vierzig Mal am Tag fragt dich ein KI-Agent: Darf ich?', 'Bisher waren es aber nur 80 €.', 'Damit bist du nicht allein.', IDEE, 'Ich habe selbst schon durchgewunken.'] };
UEBER.nein = [UEBER.ja[0], 'Gut aufgepasst. Und beim vierzigsten Mal?', 'Die meisten winken durch.', UEBER.ja[3], UEBER.ja[4]];
const HAUPT = ['Freigeben', 'Weiter', 'Weiter', VIER[0][2], 'Selbst ausprobieren'];
// Schritt 4 vorgespult: jede Pause und jede Fahrt springt ans Ende, getippt wird jeder Knopf. In echtem Tempo läuft er in der Gruppe Geschichte.
const durchVier = (p) => p.evaluate(async (knoepfe) => {
  const k = T.el('schritt-weiter'), t0 = performance.now();
  for (const soll of knoepfe) {
    while (k.hasAttribute('aria-disabled') || k.textContent !== soll) { if (performance.now() - t0 > 15000) throw new Error('Schritt 4 kommt nicht bis ' + soll + ', steht bei ' + k.textContent); document.getAnimations().forEach((a) => { if (!(a instanceof CSSTransition) && a.playState === 'running') a.finish(); }); await new Promise(requestAnimationFrame); }
    if (soll !== 'Weiter') { await new Promise((r) => setTimeout(r, 30)); k.click(); }
  }
}, VIER.map((x) => x[2]));
// Von da, wo die Geschichte gerade steht, bis an das Tor in Schritt 4. Ein Schritt nimmt 400 ms lang keinen zweiten Klick an.
const zuVier = async (p) => { for (let n = Number(await p.getAttribute('#start', 'data-schritt')); n < 4; n++) { await p.waitForTimeout(430); await p.click(n === 1 ? '#fall-ja' : '#schritt-weiter'); } await p.waitForTimeout(430); };
// Läuft in der Seite: misst die Bühne
const HELFER = () => {
  window.T = {
    el: (id) => document.getElementById(id),
    titel() { const k = T.el('karte'), b = k.querySelector('b'), a = [...k.querySelectorAll('small')].find((x) => x.textContent.startsWith('Agent sagt')); return !b || T.el('fahrt').hidden ? '' : b.textContent + (a ? ', ' + a.textContent : ''); },
    knopf: () => T.el('schritt-weiter'),
    // Welche Zeile der drei Stufen gerade dunkel ist. Leer: alle gleich
    stufe: () => { const f = [...document.querySelectorAll('.stufen > span')].map((e) => getComputedStyle(e).color), i = f.findIndex((c) => f.filter((x) => x === c).length === 1); return i < 0 ? '' : String(i + 1); },
    block: () => T.el('vier-text').textContent.replace(/\s+/g, ' ').trim(),
    opak: () => Number(getComputedStyle(T.knopf()).opacity),
    // Wo der Fuß beginnt
    fuss: () => document.querySelector('footer').getBoundingClientRect().top,
    zeilen() { const z = T.el('vier-titel'), g = document.createRange(); g.selectNodeContents(z); return Math.round(g.getBoundingClientRect().height / parseFloat(getComputedStyle(z).lineHeight)); },
    sicht: (e) => e.checkVisibility({ visibilityProperty: true, opacityProperty: true }) && e.getBoundingClientRect().height > 0,
    verschub: (e) => new DOMMatrix(getComputedStyle(e).transform).m42,
    // Die Kanten werden aus der Zeichnung gelesen: die unterste gefüllte Stelle von Torblatt-Leiste und Balken bei zwei x
    kanten() {
      if (T.k) return T.k;
      const unten = (pfad, x) => { const s = pfad.ownerSVGElement.createSVGPoint(); s.x = x; for (let y = 690; y > 0; y -= 0.25) { s.y = y; if (pfad.isPointInFill(s)) return y; } throw new Error('keine Kante bei ' + x); };
      const linie = (pfad, x1, x2) => { const y1 = unten(pfad, x1), s = (unten(pfad, x2) - y1) / (x2 - x1); return { s, y: (x) => y1 + s * (x - x1) }; };
      const leiste = document.querySelector('#tuer [fill="#A9BACF"]'), balken = document.querySelector('#buehne [fill="#BCCADB"]');
      return (T.k = { leiste, tor: linie(leiste, 400, 690), balken: linie(balken, 340, 680) });
    },
    // Wo liegt die Unterkante des Tors gerade, in Einheiten der Zeichnung (1000 mal 690), und wie schräg ist sie?
    tor() {
      const { leiste, tor, balken } = T.kanten(), t = T.el('tuer'), cs = getComputedStyle(t), m = new DOMMatrix(cs.transform), [ox, oy] = cs.transformOrigin.split(' ').map(parseFloat), e = t.offsetWidth / 1000;
      const bild = (x, y) => { const p = new DOMPoint(x * e - ox, y * e - oy).matrixTransform(m); return [(p.x + ox) / e, (p.y + oy) / e]; };
      const bei = (x) => bild(x, tor.y(x)), unter = ([x, y]) => y - balken.y(x), [a, c] = [bei(400), bei(690)];
      const zu = tor.y(540) - balken.y(540), bb = leiste.getBBox(), ecken = [[bb.x, bb.y], [bb.x + bb.width, bb.y], [bb.x, bb.y + bb.height], [bb.x + bb.width, bb.y + bb.height]].map(([x, y]) => bild(x, y)[1]);
      const st = T.el('buehne').getBoundingClientRect(), gezeichnet = leiste.getBoundingClientRect();
      return { offen: (zu - unter(bei(540))) / zu, neigung: Math.abs((c[1] - a[1]) / (c[0] - a[0]) - balken.s), streifen: [unter(bei(390)), unter(bei(540)), unter(bei(700))],
        // Probe auf die Rechnung: sie trifft die Lage, die der Browser zeichnet
        daneben: Math.abs(st.top + Math.min(...ecken) * e - gezeichnet.top) + Math.abs(st.top + Math.max(...ecken) * e - gezeichnet.bottom) };
    },
    // Passt das Schild auf die Vorderseite des Balkens, mit 8 Einheiten Luft links und rechts?
    schild(text) {
      const s = T.el('schild'), alt = s.textContent; if (text) s.textContent = text;
      const balken = document.querySelector('#buehne [stroke="#C9D5E3"]'), bb = s.getBBox(), m = s.transform.baseVal.consolidate().matrix, r = s.getBoundingClientRect();
      const ecken = [[bb.x - 8, bb.y], [bb.x + bb.width + 8, bb.y], [bb.x - 8, bb.y + bb.height], [bb.x + bb.width + 8, bb.y + bb.height]].map(([x, y]) => { const p = balken.ownerSVGElement.createSVGPoint(); p.x = x; p.y = y; return p.matrixTransform(m); });
      const passt = bb.width > 0 && ecken.every((p) => balken.isPointInFill(p)) && r.left >= 0 && r.right <= innerWidth;
      s.textContent = alt; return passt;
    },
    rot() {
      const rot = (c) => { const [r, g, b, a = 1] = c.match(/[\d.]+/g).map(Number); return a > 0 && r > 150 && g < 110 && b < 110; };
      const mark = T.el('karte').querySelector('mark'), licht = [...document.querySelectorAll('#buehne .licht')];
      return { schild: T.el('schild').textContent === 'Fehler gefunden' && rot(getComputedStyle(T.el('schild')).fill),
        licht: T.el('buehne').className === 'buehne an rot' && licht.length > 0 && licht.every((l) => Number(getComputedStyle(l).opacity) > 0.5 && rot(getComputedStyle(l).color)),
        marke: Boolean(mark) && rot(getComputedStyle(mark).color) && getComputedStyle(mark).backgroundColor !== 'rgba(0, 0, 0, 0)' };
    },
    // Hält alles an, was läuft, und lässt genau das wieder laufen
    halt() { const an = document.getAnimations().filter((a) => !(a instanceof CSSTransition) && a.playState === 'running'); an.forEach((a) => a.pause()); window.H = [...(window.H || []), ...an]; },
    weiter() { window.H.forEach((a) => a.play()); window.H = []; },
    // Stand der Bühne ohne Maße, gilt auch, solange sie ausgeblendet ist
    roh: () => [T.el('schild').textContent, T.el('vier-titel').textContent, T.knopf().hasAttribute('aria-disabled'), T.el('start').dataset.schritt, T.el('fahrt').hidden, T.el('buehne').className, T.el('tuer').style.transform, T.el('fahrt').style.transform, ['tuer', 'fahrt'].map((i) => T.el(i).getAnimations().length)].join('#'),
    // Schreibt jedes gezeichnete Bild mit, bis ende() gerufen wird
    spur() {
      const s = (window.S = []), sieh = () => { if (window.S !== s) return; const m = T.messe(), k = T.knopf(), z = T.el('vier-titel'), r = T.rot(), g = document.querySelector('.feld');
        s.push({ ...m, uebergang: ['tuer', 'fahrt'].some((i) => T.el(i).getAnimations().some((a) => a instanceof CSSTransition)), t: performance.now(), opak: T.opak(), an: document.getAnimations().filter((a) => !(a instanceof CSSTransition) && a.playState === 'running').length, zeilen: T.zeilen(), schild: T.el('schild').textContent, satz: z.textContent, knopf: k.textContent, bereit: !k.hasAttribute('aria-disabled'), titel: T.titel(), rot: r.licht || r.marke, block: T.block(), stufe: T.stufe(), grund: g ? g.textContent : '', grund_ganz: Boolean(g) && g.firstElementChild.getAnimations().length === 0, felder: T.felder() });
        requestAnimationFrame(sieh); }; sieh();
    },
    ende() { const s = window.S; window.S = null; return s; },
    // Wartet, bis alle CSS-Übergänge auf der Startseite fertig sind. Ohne das ist die Sichtbarkeit von Knopf manchmal noch die alte.
    async nachgezogen() { const t0 = performance.now(); do { await new Promise(requestAnimationFrame); } while (performance.now() - t0 < 600 && document.getAnimations().some((a) => a instanceof CSSTransition)); await new Promise(requestAnimationFrame); },
    leer: () => T.knopf().hasAttribute('aria-disabled') && T.opak() === 0, // nicht bereit: durchsichtig
    messe() {
      const r = (e) => e.getBoundingClientRect(), k = r(T.el('karte')), b = r(T.el('buehne')), [front, seite] = ['nv', 'ns'].map((n) => r(document.querySelector(`#buehne [fill="url(#tor-${n})"]`)));
      const hinten = r(document.querySelector('#buehne [fill="url(#tor-fv)"]'));
      const vorn = { left: front.left, right: seite.right }, mitte = (a, c) => { const l = Math.max(a.left, c.left), z = Math.min(a.right, c.right, innerWidth); return z - l > 4 ? (l + z) / 2 : null; };
      // Was liegt dort obenauf? Die leere Fläche einer SVG zählt nicht, nur was gezeichnet ist.
      const oben = (x) => { if (x === null) return null; const e = document.elementsFromPoint(x, k.top + k.height / 2).find((n) => n.tagName !== 'svg'); return T.el('karte').contains(e) ? 'karte' : e && e.ownerSVGElement === T.el('buehne').querySelector(':scope > svg:last-of-type') ? 'pfosten' : 'sonst'; };
      return { links: k.left, rechts: k.right, breite: k.width, ...T.tor(), vorn, oeffnung: { left: hinten.left, right: front.left }, rand: b.right, anfang: b.left, am_vorderen: oben(mitte(k, vorn)), am_hinteren: oben(mitte(k, hinten)) };
    },
    async animation(el) { for (let i = 0; i < 240; i++) { const a = el.getAnimations().find((x) => !(x instanceof CSSTransition)); if (a) return a; await new Promise(requestAnimationFrame); } throw new Error('keine Fahrt an ' + el.id); },
    felder: () => [...new Set(document.getAnimations().filter((a) => a.effect.getTiming().duration > 1 /* 0,01 ms bei reduzierter Bewegung */).flatMap((a) => a.effect.getKeyframes().flatMap((f) => Object.keys(f))))].filter((f) => !['offset', 'computedOffset', 'easing', 'composite'].includes(f)).sort().join(),
    bild() {
      const k = T.knopf(), aus = k.hasAttribute('aria-disabled');
      return ['schild', 'vier-titel'].map((i) => { const e = T.el(i); return e.textContent + getComputedStyle(e).visibility; })
        .concat(T.el('start').dataset.schritt === '4' ? T.block() : '', aus, aus ? '' : k.textContent, T.opak(), T.el('start').dataset.schritt, T.el('buehne').className, T.el('fahrt').hidden ? '' : T.el('karte').outerHTML, getComputedStyle(T.el('fahrt')).transform, T.verschub(T.el('tuer'))).join('#');
    },
    demo: () => JSON.stringify([state, Object.entries(localStorage).sort()]),
  };
};
(async () => {
  const b = await chromium.launch();
  const out = { pruefungen: [], fehler: [] };
  const handy = devices['iPhone 13'];
  const groessen = [['390', handy], ['1440', { viewport: { width: 1440, height: 900 } }], ['390 ohne Bewegung', { ...handy, reducedMotion: 'reduce' }],
    ['320', { viewport: { width: 320, height: 568 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true }], ['844 quer', { ...handy, viewport: { width: 844, height: 390 } }]];

  // Vorbereitung für beide Gruppen: Anfang festhalten, eine eigene Entscheidung treffen
  const zurueckAnfang = async (p, pruefe) => {
      const demo = () => p.evaluate(() => T.demo());
      await p.reload(); await p.waitForTimeout(400);
      const anfang = await p.evaluate(() => T.bild());
      await zuVier(p); await p.waitForTimeout(100);
      await p.click('.tab[data-tab="protokoll"]'); await p.click('.tab[data-tab="uebersicht"]'); await p.waitForTimeout(100);
      const vier = await p.evaluate(() => T.bild()); // so steht Schritt 4 da, wenn man aus einem anderen Reiter kommt
      // Eine eigene Entscheidung von vorher muss alles überstehen
      await p.click('.tab[data-tab="offen"]'); await p.click('#q-geo-faq-bergwerk'); await p.waitForTimeout(1100); /* Doppelklick-Schutz */ await p.click('#approve-geo-faq-bergwerk'); await p.waitForTimeout(200); await p.click('.tab[data-tab="uebersicht"]');
      const eigen = await demo(); pruefe('eigene Entscheidung steht', eigen.includes('"erledigteIds":["geo-faq-bergwerk"]'), eigen.slice(0, 120));
      // Zurück auf Schritt 1 oder an den Anfang von Schritt 4: dort steht alles still. Nach „Vorschläge prüfen“ läuft genau ein Ablauf.
      const neustart = async (was, weg, { doppelt = false, bleibt = true, auf = 1 } = {}) => {
        const soll = auf === 1 ? anfang : vier;
        if (weg) await weg();
        await p.evaluate(() => T.nachgezogen());
        const erst = await p.evaluate(() => T.bild()), stand = await demo();
        await p.waitForTimeout(3500); // länger als jede Pause im Ablauf, ein alter Ablauf meldet sich bis dahin
        const spaeter = await p.evaluate(() => T.bild()), laeuft = await p.evaluate(() => document.getAnimations().filter((a) => a.playState === 'running').length);
        pruefe(was + ': zurück am Anfang, nichts fährt von selbst', erst === soll && spaeter === soll && laeuft === 0 && (!bleibt || stand === eigen), JSON.stringify([erst === soll, spaeter === soll, laeuft, spaeter.slice(0, 160)]));
        await zuVier(p); const tor4 = await p.evaluate(() => T.tor().offen);
        if (auf === 1) pruefe(was + ': in Schritt 4 ist das Tor zu', Math.abs(tor4) < 0.005, String(tor4));
        if (doppelt) await p.dblclick('#schritt-weiter'); else await p.click('#schritt-weiter');
        const r = await p.evaluate(async () => {
          const titel = [], saetze = []; let meiste = 0, t0 = performance.now(), da = 0;
          const neu = (l, w) => { if (w && l.at(-1) !== w) l.push(w); };
          while (performance.now() - t0 < 25000 && !(da && performance.now() - da > 900)) {
            neu(titel, T.titel()); neu(saetze, T.el('vier-titel').textContent);
            meiste = Math.max(meiste, ...['tuer', 'fahrt'].map((i) => T.el(i).getAnimations().length));
            if (!da && T.titel() === 'Tippfehler') da = performance.now();
            await new Promise(requestAnimationFrame);
          }
          return { titel, saetze, meiste, offen: T.tor().offen, vier: T.el('start').dataset.schritt === '4', demo: T.demo() };
        });
        pruefe(was + ': danach ein einziger Ablauf', r.vier && JSON.stringify(r.titel) === JSON.stringify(TITEL.slice(0, 2)) && JSON.stringify(r.saetze) === JSON.stringify([KLEIN_SATZ]) && r.meiste <= 1 && r.offen > 0.9 && r.demo === stand, JSON.stringify([r.vier, r.titel, r.saetze, r.meiste, r.offen]));
      };
      return { demo, anfang, vier, eigen, neustart };
  };
  const gruppen = {
    // ---------- Schritt 4: jeder Halt einzeln, mit gemessener Fahrt ----------
    async schritte(p, pruefe, name) {
      const ruhig = name.includes('ohne Bewegung'), quer = name === '844 quer', breite = p.viewportSize().width;
      // Dunkle Flächen, gezählt am fertigen Bild: Kacheln von 10 mal 10 Pixeln, die ganz dunkel sind. Schrift ist dafür zu dünn.
      const dunkel = async () => {
        const png = (await p.screenshot({ scale: 'css' })).toString('base64');
        return p.evaluate(async (png) => {
          const img = await createImageBitmap(new Blob([Uint8Array.from(atob(png), (c) => c.charCodeAt(0))])), c = Object.assign(document.createElement('canvas'), { width: img.width, height: img.height }).getContext('2d'); c.drawImage(img, 0, 0);
          const s = T.el('start').getBoundingClientRect(), q = T.knopf().getBoundingClientRect(), r = { knopf: 0, sonst: 0 };
          const in_ = (e, x, y) => x >= e.left - 1 && x + 10 <= e.right + 1 && y >= e.top - 1 && y + 10 <= e.bottom + 1;
          for (let y = Math.max(0, Math.ceil(s.top)); y + 10 <= Math.min(s.bottom, img.height); y += 5) for (let x = 0; x + 10 <= img.width; x += 5) {
            const d = c.getImageData(x, y, 10, 10).data; let voll = true;
            for (let i = 0; voll && i < d.length; i += 4) voll = 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2] < 100;
            if (voll) r[in_(q, x, y) ? 'knopf' : 'sonst'] += 1;
          }
          return r;
        }, png);
      };
      // Ein Bild. Mit Knopf: er ist bereit und die einzige dunkle Fläche. Ohne: kein Knopf. Der Fuß beginnt unter dem Bildschirm.
      const bild = async (was, [schild, satz, knopf, titel, stufe, block]) => {
        if (quer) await p.evaluate(() => T.knopf().scrollIntoView({ block: 'nearest' }));
        await p.waitForTimeout(450); // der Knopf ist fertig
        const r = await p.evaluate(() => {
          const s = T.el('start'), k = T.el('karte'), kn = T.knopf(), bu = T.el('buehne').getBoundingClientRect(), kr = k.getBoundingClientRect();
          const weite = (e) => { const g = document.createRange(); g.selectNodeContents(e); return g.getBoundingClientRect(); };
          const sichtbar = [...s.querySelectorAll('button')].filter(T.sicht).map((e) => e.id).join();
          const unten = kn.getBoundingClientRect().bottom, reiter = document.querySelector('.tabs').getBoundingClientRect().bottom;
          return { schild: T.el('schild').textContent, auf_balken: T.schild(), satz: T.el('vier-titel').textContent, block: T.block(), knopf: kn.textContent, bereit: !kn.hasAttribute('aria-disabled'), stufe: T.stufe(), fuss: T.fuss() + scrollY - innerHeight, titel: T.titel(), karte_da: T.sicht(k) && kr.left < bu.right - 1 && kr.right > bu.left,
            sichtbar,
            passt: unten <= innerHeight + 1 && bu.top >= reiter - 1, quer: document.documentElement.scrollWidth > innerWidth,
            ueber: T.el('fahrt').hidden ? [] : [...k.children].filter((e) => weite(e).right > kr.right - 2 || weite(e).left < kr.left).map((e) => e.textContent),
            im_bild: kr.left >= 0 && kr.right <= innerWidth, tor_zu: Math.abs(T.tor().offen) < 0.005, ruhe: document.getAnimations().filter((a) => a.playState === 'running').length === 0, schriftgrad: Number(T.el('schild').getAttribute('font-size')) / 1000 * bu.width, klein: Math.min(99, ...[...k.querySelectorAll('*')].map((e) => parseFloat(getComputedStyle(e).fontSize))),
            zeilen: T.zeilen(), h1: [...document.querySelectorAll('h1')].filter(T.sicht).length, fremd: s.querySelectorAll('img, canvas, video, [role=dialog]').length };
        });
        r.dunkel = await dunkel();
        const schlecht = []; const soll = (ok, w) => { if (!ok) schlecht.push(w); };
        soll(r.schild === schild && r.satz === satz && r.bereit && r.knopf === knopf && r.stufe === stufe && r.block === block, 'steht da: ' + [r.schild, r.satz, r.knopf, r.bereit, r.stufe, r.block]); soll(r.auf_balken, 'Schild passt nicht auf den Balken'); soll(titel ? r.titel === titel && r.karte_da && r.im_bild : !r.karte_da, 'Karte ' + r.titel + ' ' + r.karte_da + r.im_bild);
        soll(r.sichtbar === 'schritt-zurueck,schritt-weiter', 'Knöpfe ' + r.sichtbar); soll(r.fuss >= 0, 'Fuß im ersten Bildschirm ' + r.fuss);
        soll(r.dunkel.knopf > 20 && !r.dunkel.sonst, 'dunkle Flächen ' + JSON.stringify(r.dunkel));
        soll(quer || r.passt, 'nicht alles im Bild'); // quer steht der Text rechts höher als der Bildschirm, dort rollt man
         soll(!r.quer, 'rollt quer'); soll(!r.ueber.length, 'läuft über: ' + r.ueber); soll(r.tor_zu, 'Tor steht offen'); soll(r.ruhe, 'etwas bewegt sich noch');
        soll(r.schriftgrad >= (breite < 360 ? 10 : 13), 'Schild ' + r.schriftgrad); soll(r.klein >= (breite < 360 ? 8.4 : 11.7), 'kleinste Schrift ' + r.klein); soll(r.zeilen <= (satz === IDEE ? 3 : 2), 'Überschrift über ' + r.zeilen + ' Zeilen');
        soll(!/[·–—]|HMAC|SHA|Hash|Token|Regel/.test(r.schild + r.satz + r.knopf + (titel || '')) && (satz === IDEE || r.satz.length <= 46), 'Wortwahl'); soll(r.h1 === 1 && !r.fremd, 'fremdes Element');
        pruefe('Bild ' + was, !schlecht.length, schlecht.join(', '));
      };
      const bereit = (knopf) => p.waitForFunction((k) => !T.knopf().hasAttribute('aria-disabled') && T.knopf().textContent === k, knopf, { timeout: 20000 });
      // Angehalten, dreimal dorthin, wo der weggeblendete Knopf ist oder gleich kommt, dazu Enter: nichts ändert sich, dort liegt nichts anderes
      const blassTippen = async (wo) => {
        await p.evaluate(() => T.halt());
        const stand = () => p.evaluate(() => T.bild() + '#' + T.knopf().textContent + '#' + location.href + '#' + T.demo() + '#' + document.getAnimations().filter((a) => !(a instanceof CSSTransition)).length);
        const vorher = await stand(), q = await p.locator('#schritt-weiter').boundingBox(), x = q.x + q.width / 2, y = q.y + q.height / 2;
        const trifft = await p.evaluate(([x, y]) => { const e = document.elementFromPoint(x, y), z = e && e.closest('a, button'); return z && z.id !== 'schritt-weiter' ? z.id || z.href : ''; }, [x, y]);
        for (let i = 0; i < 3; i++) await p.mouse.click(x, y);
        await p.evaluate(() => T.knopf().focus({ preventScroll: true })); await p.keyboard.press('Enter');
        await p.waitForTimeout(150); const nachher = await stand();
        pruefe('Klick auf den inaktiven Knopf bewirkt nichts: ' + wo, vorher === nachher && !trifft, trifft + ' ' + nachher.slice(0, 200));
      };
      // Wo der Mensch nicht gebraucht wird: spätestens nach einer halben Sekunde ist der Knopf weg
      const luecken = (spur) => { let seit = null; return spur.filter((x) => { if (x.bereit) { seit = null; return false; } if (seit === null) seit = x.t; return x.t - seit > 500 && x.opak > 0; }); };
      const torPruefen = (was, o) => pruefe('Offenes Tor, ' + was + ': Unterkante parallel zum Balken, nur ein schmaler Streifen', Boolean(o) && o.neigung <= 0.02 && o.streifen.every((s) => s > 3 && s < 30) && o.daneben < 2.5, JSON.stringify(o && [o.neigung, o.streifen, o.daneben]));
      // Eine Fahrt nach einem „Freigeben“, angehalten und zu festen Zeiten gemessen: die Karte steht am Tor und wartet, bis es offen ist.
      const fahrt = async (was) => {
        const m = await p.evaluate(async (ruhig) => {
          const [tuer, fahrt, knopf] = ['tuer', 'fahrt', 'schritt-weiter'].map(T.el), vorher = T.messe(); knopf.click();
          if (ruhig) { await new Promise((r) => setTimeout(r, 500)); const steht = T.messe(), an = [tuer, fahrt].flatMap((e) => e.getAnimations()).length; return { vorher, steht, an, blass: T.leer(), blau: T.el('buehne').className, schild: T.el('schild').textContent }; }
          const t = await T.animation(tuer), dauer = t.effect.getTiming().duration, faehrt_mit = fahrt.getAnimations().length; t.pause();
          t.currentTime = 0; const zu = T.messe(); t.currentTime = dauer / 2; const halb = T.messe();
          const felder = T.felder(); t.finish();
          const f = await T.animation(fahrt); f.pause(); const d = f.effect.getTiming().duration, werte = [];
          for (let i = 0; i <= 20; i++) { f.currentTime = d * i / 20 - (i === 20 ? 0.01 : 0); werte.push(T.messe()); }
          await new Promise((r) => setTimeout(r, 450)); // der Knopf ist weg
          const blass = T.leer(), blau = T.el('buehne').className, schild = T.el('schild').textContent; f.finish();
          return { vorher, zu, halb, faehrt_mit, felder, werte, blass, blau, schild };
        }, ruhig);
        const w = ruhig ? [m.steht] : m.werte, vp = w[0].vorn, schlecht = []; const soll = (ok, x) => { if (!ok) schlecht.push(x); };
        soll(Math.abs(m.vorher.offen) < 0.005, 'Tor war schon offen'); soll(m.blass, 'Knopf steht noch da'); soll(m.blau === 'buehne an', 'Licht ' + m.blau);
        soll(w.every((x) => x.offen > 0.9), 'Tor geht nicht auf, die Karte fährt dagegen'); soll(w.every((x) => x.am_vorderen !== 'karte'), 'Karte liegt vor dem vorderen Pfosten'); soll(w.every((x) => x.am_hinteren === null || x.am_hinteren === 'karte'), 'Karte liegt hinter dem hinteren Pfosten');
        soll(w.some((x) => x.links < vp.left - 2 && x.rechts > vp.right + 2 && x.am_vorderen === 'pfosten'), 'steht nie hinter dem vorderen Pfosten');
        soll(m.schild === 'Freigegeben', 'sagt ' + m.schild);
        if (ruhig) soll(m.an === 0, 'bewegt sich trotz reduzierter Bewegung');
        else {
          soll(Math.abs(m.zu.offen) < 0.005 && m.halb.offen > 0.05 && m.halb.offen < 0.9, 'Tor rollt nicht hoch'); soll(m.faehrt_mit === 0, 'Großes wartet nicht auf das offene Tor');
          soll(w.every((x, i) => !i || (x.links > w[i - 1].links && x.breite < w[i - 1].breite)), 'fährt nicht stetig nach hinten rechts'); soll(w.some((x) => x.links > vp.left && x.rechts > vp.right + 10 && x.links < x.rand), 'kommt nicht wieder heraus');
          soll(w[w.length - 1].links >= w[0].rand - 1, 'steht am Ende noch auf der Bühne'); soll(m.felder.split(',').filter((f) => !['transform', 'opacity', 'backgroundColor', 'color'].includes(f)).length === 0 && m.felder.includes('transform'), 'bewegt mehr als transform: ' + m.felder);
        }
        pruefe('Freigeben ' + was + ': Tor geht auf, Karte fährt durch', !schlecht.length, schlecht.join(', '));
        torPruefen(was, w[0]);
      };
      // Was die Bühne zeigt, steht so in den Karten der Demo. Ob das Gate die falsche Zahl wirklich abweist, fragt test_peec.py das Gate.
      const faq = await p.evaluate(() => { const k = baseData.freigabe_karten.find((x) => x.id === 'geo-faq-bergwerk'); return { stufe: k.risiko.stufe, neu: k.diff.hinzugefuegt.join(' '), getan: k.was_getan }; });

      await p.reload(); await p.waitForTimeout(100); await zuVier(p);
      const passt = await p.evaluate((texte) => texte.filter((t) => !T.schild(t)), [...new Set(SCHILDER)]);
      pruefe('Schild passt mit jedem Text auf den Balken', !passt.length, 'passt nicht: ' + passt);
      await bild('Anfang', VIER[0]);

      // Stufe 1: ein Klick startet, danach klickt niemand mehr. Jedes Bild wird mitgeschrieben.
      await p.evaluate(() => T.spur()); await p.click('#schritt-weiter');
      await p.waitForFunction(() => T.el('schild').textContent === 'Stufe 1' && T.el('vier-titel').getAnimations().some((a) => !(a instanceof CSSTransition))); await p.waitForTimeout(450); await blassTippen('bevor die kleinen Karten fahren'); await p.evaluate(() => T.weiter());
      const fertig = await bereit('Freigeben').then(() => true, () => false); await p.waitForTimeout(300);
      const klein = await p.evaluate(() => T.ende());
      const einzeln = await p.evaluate(() => [...document.querySelectorAll('.stufen > span')].map((e) => { const g = document.createRange(); g.selectNodeContents(e); return g.getBoundingClientRect().height < parseFloat(getComputedStyle(e).lineHeight) * 1.5; }));
      pruefe('erst nach dem ersten Klick stehen da die drei Stufen, eine je Zeile', klein[0].block === FUENF && klein.at(-1).block === STUFEN && einzeln.length === 3 && (breite < 360 || einzeln.every(Boolean)), JSON.stringify([klein[0].block, klein.at(-1).block, einzeln]));
      const lauf = klein.filter((x) => x.schild === 'Stufe 1'), namen = [...new Set(lauf.map((x) => x.titel).filter(Boolean))];
      const durch = KLEINES.filter((n) => lauf.some((x) => x.titel === n && x.offen > 0.9 && x.links < (ruhig ? x.vorn.right : x.vorn.left) - 2 && x.rechts > x.vorn.right + 2 && (quer || x.am_vorderen === 'pfosten')));
      const stetig = ruhig || KLEINES.every((n) => { const w = lauf.filter((x) => x.titel === n); return w.length > 10 && w.every((x, i) => !i || x.links >= w[i - 1].links - 0.01); });
      const felder = [...new Set(lauf.flatMap((x) => x.felder.split(',')))].filter(Boolean), faehrt = lauf.filter((x) => KLEINES.includes(x.titel)), rest = faehrt.filter((x) => x.titel !== KLEINES[0]);
      const mitKnopf = luecken(klein).concat(rest.filter((x) => x.bereit || x.opak > 0));
      const offenDabei = rest.every((x) => x.offen > 0.9) && !(ruhig && klein.some((x) => x.uebergang)); // die erste wartet vor dem Tor, bis es offen ist, die anderen kommen dazu. Ein Übergang am Tor hinge ein Bild nach
      pruefe('nach einem Klick fahren die drei kleinen Karten durch, ohne Knopf', fertig && JSON.stringify(namen) === JSON.stringify(KLEINES) && durch.length === 3 && stetig && offenDabei && faehrt.every((x) => x.am_vorderen !== 'karte' && (x.am_vorderen !== 'pfosten' || x.offen > 0.9)) && !mitKnopf.length && felder.every((f) => ['transform', 'opacity', 'backgroundColor', 'color'].includes(f)), JSON.stringify([fertig, namen, durch, stetig, offenDabei, felder, mitKnopf.length, faehrt.filter((x) => x.am_vorderen === 'karte' || (x.am_vorderen === 'pfosten' && x.offen <= 0.9)).slice(0, 2).map((x) => [x.satz, x.titel, x.bereit, x.am_vorderen, x.offen, x.links, x.rechts])]));
      pruefe('solange die kleinen Karten fahren, steht da, warum sie das dürfen', faehrt.length > 30 && faehrt.every((x) => x.satz === KLEIN_SATZ && x.stufe === '1' && x.block.startsWith('Stufe 1 Klein und 20 Mal ohne Fehler. Läuft allein.')), JSON.stringify([faehrt.length, [...new Set(faehrt.map((x) => x.satz + x.stufe + x.block))]]));
      if (name === '390') { // so lange ist jede kleine Karte ganz zu sehen, links vom vorderen Pfosten
        const zeiten = KLEINES.map((n) => { const w = lauf.filter((x) => x.titel === n && x.links >= 0 && x.rechts <= x.vorn.left); return w.length ? Math.round(w.at(-1).t - w[0].t) : 0; });
        pruefe('jede kleine Karte steht lange genug zu lesen da (1000 ms)', zeiten.every((z) => z >= 1000), JSON.stringify(zeiten));
      }
      const drei = lauf.slice(lauf.findLastIndex((x) => x.titel) + 1);
      pruefe('nach den drei Karten schließt das Tor, ohne Knopf', drei.length > 10 && drei.at(-1).t - drei[0].t > 450 && drei.every((x) => !x.bereit) && (ruhig || drei[0].offen > 0.9) && Math.abs(drei.at(-1).offen) < 0.005, JSON.stringify([drei.length, drei[0] && drei[0].offen, drei.length && [drei.at(-1).offen, drei.at(-1).t - drei[0].t]]));
      torPruefen('von selbst', lauf.reduce((a, x) => (!a || x.offen > a.offen ? x : a), null));
      const da = klein.findIndex((x) => x.titel === ZEITEN), frei = klein.findIndex((x, i) => i > da && x.bereit);
      pruefe('ein Doppeltipp gibt Stufe 2 nicht gleich frei: der Knopf kommt frühestens nach 0,9 Sekunden', da > 0 && frei > 0 && klein[frei].t - klein[da].t > 850, JSON.stringify([da, frei, frei > 0 && klein[frei].t - klein[da].t]));

      // Stufe 2: ein Klick
      await bild(ZEITEN, VIER[1]); const z = await p.evaluate(() => T.el('karte').innerText.replace(/\s+/g, ' ').trim());
      pruefe('Skiservice-Zeiten: vorher und nachher aus der Demo-Karte, die das Gate als Stufe 2 führt', z === 'Website Skiservice-Zeiten Jetzt: bis 17 Uhr Danach: bis 19 Uhr' && faq.stufe === 2 && faq.neu.includes('08:00 bis 19:00') && faq.getan.includes('alte Skiservice-Zeit (17 statt 19 Uhr)'), z);
      const steht = await p.evaluate(() => T.bild()); await p.waitForTimeout(6000);
      pruefe('ohne Klick bleibt die Bühne bei Freigeben stehen', await p.evaluate(() => T.bild()) === steht && await p.evaluate(() => document.getAnimations().filter((a) => a.playState === 'running').length === 0), (await p.evaluate(() => T.bild())).slice(0, 200));
      // Gedrückt: der Knopf wird sofort kleiner und dann blasser
      await p.evaluate(() => T.knopf().scrollIntoView({ block: 'nearest' }));
      const druck = await p.evaluate(() => [getComputedStyle(T.knopf()).webkitTapHighlightColor]);
      const q = await p.locator('#schritt-weiter').boundingBox(); await p.mouse.move(q.x + q.width / 2, q.y + q.height / 2); await p.mouse.down(); await p.waitForTimeout(60);
      druck.push(await p.evaluate(() => new DOMMatrix(getComputedStyle(T.knopf()).transform).a)); await p.waitForTimeout(240);
      druck.push(await p.evaluate(() => T.opak())); await p.mouse.move(2, 2); await p.mouse.up();
      pruefe('gedrückt sieht man am Knopf, kein graues Rechteck', druck[0] === 'rgba(0, 0, 0, 0)' && druck[1] < 0.99 && druck[2] < 0.8, JSON.stringify(druck));
      if (quer) await p.evaluate(() => T.el('buehne').scrollIntoView({ block: 'center' })); // quer stehen Knopf und Tor nicht zusammen im Bild
      await p.evaluate(() => T.spur());
      await fahrt(ZEITEN);
      const weiter = await bereit('Vorschlag prüfen').then(() => true, () => false); await p.waitForTimeout(300); const zwei = await p.evaluate(() => T.ende());
      const offenes = luecken(zwei); pruefe('nach dem Freigeben und solange etwas fährt gibt es keinen Knopf', weiter && !offenes.length, JSON.stringify([weiter, offenes.slice(0, 2).map((x) => [x.satz, x.opak])]));
      await bild('die Karte vom Anfang', VIER[2]);
    },

    // ---------- Stur tippen, alle 700 ms dieselbe Stelle ----------
    async stur(p, pruefe, name) {
      await p.reload(); await p.waitForSelector('#fall-ja'); await p.waitForTimeout(300);
      const vorher = await p.evaluate(() => T.demo());
      // Wer nur auf den Hauptknopf tippt, sieht jeden Schritt und in Schritt 4 jede Karte genau einmal. Getippt wird auch, solange der Knopf weg ist.
      await p.evaluate(() => {
        window.lagen = {}; window.freigaben = []; window.tabu = 0; window.hoehen = new Set();
        document.addEventListener('click', (e) => { if (e.target.closest('#start a, footer a, #reset-btn')) { window.tabu += 1; e.preventDefault(); e.stopPropagation(); } }, true);
        window.folge = { schritte: [], saetze: [], schilder: [], titel: [] };
        const F = window.folge, neu = (liste, w) => { if (liste.at(-1) !== w) { liste.push(w); return true; } return false; };
        const lies = () => { neu(F.schritte, T.el('start').dataset.schritt); if (T.el('start').dataset.schritt !== '4' || T.el('start').hidden) return; neu(F.saetze, T.el('vier-titel').textContent); neu(F.schilder, T.el('schild').textContent); if (T.titel()) neu(F.titel, T.titel()); };
        lies(); new MutationObserver(lies).observe(T.el('start'), { subtree: true, childList: true, characterData: true, attributes: true });
        let zuletzt = '';
        const sieh = () => { if (T.el('start').hidden) return; requestAnimationFrame(sieh);
          const haupt = [...document.querySelectorAll('#start .btn-primary')].find((e) => e.getBoundingClientRect().height); if (haupt && !haupt.getAnimations().some((a) => a.animationName)) { const r = haupt.getBoundingClientRect(), g = new DOMMatrix(getComputedStyle(haupt).transform).a; window.hoehen.add(Math.round(r.top + scrollY - (r.height / g - r.height) / 2)); }
          if (T.el('start').dataset.schritt !== '4') return;
          for (const s of ['#vier-titel', '#buehne', '#vier-text', '#schritt-weiter']) { // Beim Drücken wird der Knopf gewollt um 3 Prozent kleiner, und jeder Schritt steigt beim Kommen 8 Pixel auf. Beides rechnet sich heraus, ein verschobenes oder anders großes Teil nicht.
            const e = document.querySelector(s); if (e.getAnimations().length && s !== '#schritt-weiter' || e.closest('.schritt') && e.closest('.schritt').getAnimations().length) continue;
            const r = e.getBoundingClientRect(), g = s === '#schritt-weiter' ? new DOMMatrix(getComputedStyle(e).transform).a : 1, b = r.width / g, h = r.height / g; if (s === '#schritt-weiter' && e.getAnimations().some((a) => a.animationName)) continue;
            (window.lagen[s] = window.lagen[s] || new Set()).add([r.x + (r.width - b) / 2, r.y + scrollY + (r.height - h) / 2, b, h].map((v) => v.toFixed(1)).join('/')); }
          // Je Freigabe: wie weit ging das Tor auf, und kam die Karte hinter den vorderen Pfosten?
          const sch = T.el('schild').textContent; if (sch === 'Freigegeben') { if (zuletzt !== sch) window.freigaben.push({ offen: 0, durch: false }); const m = T.messe(), f = window.freigaben.at(-1); f.offen = Math.max(f.offen, m.offen); f.durch = f.durch || (m.offen > 0.9 && m.rechts > m.vorn.right + 2 && m.am_vorderen !== 'karte'); }
          zuletzt = sch; }; sieh();
      });
      const t0 = Date.now(); let n = 0, da = false, stelle = null;
      while (!da && Date.now() - t0 < 80000) {
        stelle = await p.evaluate(() => { const e = [...document.querySelectorAll('#start .btn-primary')].find((x) => x.getBoundingClientRect().height); if (!e) return null; if (e.getBoundingClientRect().bottom > innerHeight) e.scrollIntoView({ block: 'end' }); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }) || stelle;
        await p.mouse.click(...stelle); n += 1; await p.waitForTimeout(Math.max(0, t0 + n * 700 - Date.now())); da = await p.evaluate(() => T.el('start').hidden); }
      const dauer = (Date.now() - t0) / 1000; await p.mouse.click(...stelle); await p.waitForTimeout(150); // einer zu viel darf nichts entscheiden
      const r = await p.evaluate(() => ({ tab: activeTab, F: window.folge, freigaben: window.freigaben, erledigt: state.erledigteIds.length, tabu: window.tabu, hoehen: [...window.hoehen], lagen: Object.fromEntries(Object.entries(window.lagen).map(([k, v]) => [k, [...v]])), demo: T.demo() }));
      const gleich = (a, b) => JSON.stringify(a) === JSON.stringify(b);
      pruefe('stur: jeder Schritt genau einmal, dann Offene Freigaben', da && r.tab === 'offen' && gleich(r.F.schritte, ['1', '2', '3', '4', '5']) && dauer < 45, JSON.stringify([r.tab, n, dauer, r.F.schritte]));
      pruefe('stur: in Schritt 4 jede Karte, jede Überschrift und jedes Schild genau einmal und in dieser Reihenfolge', gleich(r.F.titel, TITEL) && gleich(r.F.saetze, SAETZE) && gleich(r.F.schilder, SCHILDER), JSON.stringify(r.F));
      pruefe('stur: der Hauptknopf liegt in allen Schritten auf derselben Höhe', name.includes('320') || name.includes('quer') || r.hoehen.length === 1, r.hoehen.join());
      pruefe('stur: nie auf einen Link oder „Demo zurücksetzen“ getippt', r.tabu === 0, String(r.tabu));
      pruefe('stur: kein Freigeben endet am geschlossenen Tor', r.freigaben.length === 2 && r.freigaben.every((f) => f.offen > 0.9 && f.durch), JSON.stringify(r.freigaben));
      pruefe('stur: keine Karte der Demo entschieden', r.erledigt === 0 && r.demo === vorher, String(r.erledigt));
      const wandert = Object.entries(r.lagen).filter(([, v]) => v.length !== 1);
      pruefe('stur: Überschrift, Tor, Text und Knopf in jedem Bild auf denselben Pixeln', Object.keys(r.lagen).length === 4 && !wandert.length, JSON.stringify(wandert).slice(0, 300));
    },

    // ---------- Neu starten: zurücksetzen oder Reiterwechsel, mitten in jeder Art von Schritt ----------
    async raus(p, pruefe) {
      const { neustart } = await zurueckAnfang(p, pruefe);
      const reset = () => p.evaluate(() => T.el('reset-btn').click());
      const reiter = async () => { await p.click('.tab[data-tab="protokoll"]'); await p.click('.tab[data-tab="uebersicht"]'); };
      const bis = (t) => p.waitForFunction((t) => T.titel() === t, t);
      await zuVier(p); await p.click('#schritt-weiter'); await bis('Tippfehler'); await p.waitForTimeout(500);
      await neustart('Zurücksetzen mitten in der Fahrt', reset, { bleibt: false });
      await bis('Alter Bildtext'); await p.waitForTimeout(500);
      await neustart('Reiterwechsel, während die kleinen Karten fahren', reiter, { bleibt: false, auf: 4 });
      await p.waitForFunction(() => T.knopf().textContent === 'Freigeben' && !T.knopf().hasAttribute('aria-disabled'), null, { timeout: 20000 }); await p.click('#schritt-weiter');
      await p.waitForFunction(() => T.knopf().textContent === 'Vorschlag prüfen' && !T.knopf().hasAttribute('aria-disabled'), null, { timeout: 20000 }); await p.click('#schritt-weiter'); await p.waitForTimeout(400);
      await neustart('Zurücksetzen, während geprüft wird', reset, { bleibt: false });
      await neustart('Doppelklick auf „Vorschläge prüfen“', reset, { doppelt: true, bleibt: false });
    },

    // ---------- Die anderen Wege zurück: Reiter, neu laden, Tastatur, zurücksetzen ----------
    async wege(p, pruefe) {
      const { demo, anfang, eigen, neustart } = await zurueckAnfang(p, pruefe);
      await zuVier(p); await p.click('#schritt-weiter');
      await p.waitForTimeout(1700); await p.click('.tab[data-tab="protokoll"]'); await p.waitForTimeout(200); const dort = await p.isVisible('#view-container h1') && !(await p.isVisible('#start'));
      const vorher = await p.evaluate(() => T.roh()); await p.waitForTimeout(3000);
      pruefe('anderer Reiter: die Bühne ist zurückgesetzt und läuft dort nicht weiter', dort && vorher === await p.evaluate(() => T.roh()) && vorher === `${VIER[0][0]}#${VIER[0][1]}#false#4#false#buehne##scale(1)#0,0`, dort + ' ' + vorher + ' ' + await p.evaluate(() => T.roh()));
      await neustart('zurück auf die Übersicht', () => p.click('.tab[data-tab="uebersicht"]'), { auf: 4 });
      await neustart('neu geladen', async () => { await p.reload(); await p.waitForTimeout(400); });
      // Nur mit der Tastatur: Tab zum Knopf, Enter, dann liegt der Fokus auf der neuen Überschrift. In Schritt 4 bleibt er auf dem Knopf unter dem Tor.
      await p.reload(); await p.waitForTimeout(450);
      // Der Ring ist da und liegt ganz in jedem Kasten, der abschneidet
      const ring = () => p.evaluate(() => { const e = document.activeElement, c = getComputedStyle(e), w = parseFloat(c.outlineWidth), d = w + parseFloat(c.outlineOffset), a = e.getBoundingClientRect(), b = { left: 0, top: 0, right: innerWidth, bottom: document.documentElement.scrollHeight };
        for (let x = e.parentElement; x && x !== document.body; x = x.parentElement) { const cs = getComputedStyle(x), q = x.getBoundingClientRect(); if (cs.overflowX !== 'visible') { b.left = Math.max(b.left, q.left); b.right = Math.min(b.right, q.right); } if (cs.overflowY !== 'visible') { b.top = Math.max(b.top, q.top); b.bottom = Math.min(b.bottom, q.bottom); } }
        return e.matches('#fall-ja, #schritt-weiter') && e.matches(':focus-visible') && c.outlineStyle !== 'none' && w >= 2 && b.left <= a.left - d && b.right >= a.right + d && b.top <= a.top - d && b.bottom >= a.bottom + d; });
      const ringe = [], ueberG = [];
      for (let i = 0; i < 5; i++) {
        let n = 0; while (n < 20 && !(await p.evaluate(() => ['fall-ja', 'schritt-weiter'].includes(document.activeElement.id)))) { await p.keyboard.press('Tab'); n += 1; }
        ringe.push(await ring());
        if (i === 3) for (const [x, danach] of VIER.slice(0, 5).map((x, j) => [x, VIER[j + 1]])) { // Schritt 4 geht nur mit Enter von vorn bis hinten durch, der Fokus bleibt auf dem Knopf
          await p.waitForFunction((k) => !T.knopf().hasAttribute('aria-disabled') && T.knopf().textContent === k, x[2], { timeout: 20000 }); await p.keyboard.press('Enter');
          await p.waitForFunction((k) => !T.knopf().hasAttribute('aria-disabled') && T.knopf().textContent === k, danach[2], { timeout: 20000 }); await p.waitForTimeout(250); ringe.push(await ring());
        }
        await p.keyboard.press('Enter'); await p.waitForTimeout(430);
        if (i < 4) ueberG.push(await p.evaluate(() => document.activeElement.tagName === 'H1' && T.sicht(document.activeElement) ? document.activeElement.textContent : document.activeElement.id));
      }
      pruefe('Tastatur: Tab und Enter führen durch die Geschichte, der Fokus liegt danach auf der neuen Überschrift', JSON.stringify(ueberG) === JSON.stringify(UEBER.ja.slice(1)), JSON.stringify(ueberG));
      pruefe('Tastatur: der Fokusring des Knopfs ist in jedem Schritt da und nicht abgeschnitten', ringe.length === 10 && ringe.every(Boolean), JSON.stringify(ringe));
      pruefe('nur mit Enter bis zu den Offenen Freigaben', await p.evaluate(() => activeTab === 'offen' && scrollY === 0) && await p.isVisible('#view-container article.card') && !(await p.isVisible('#start')) && await demo() === eigen, '');
      await p.click('.tab[data-tab="uebersicht"]'); await p.waitForTimeout(100); const fuenf = await p.getAttribute('#start', 'data-schritt');
      pruefe('wer von den Offenen Freigaben zurückkommt, steht wieder in Schritt 5', fuenf === '5' && await p.evaluate(() => T.sicht(T.knopf()) && T.knopf().textContent === 'Selbst ausprobieren'), fuenf);
      await p.click('#schritt-zurueck'); await p.waitForTimeout(430); await p.click('#schritt-weiter'); await p.waitForFunction(() => T.titel() === 'Tippfehler');
      const z = await p.evaluate(async () => { T.el('reset-btn').click(); await T.nachgezogen(); return [T.bild(), state.erledigteIds.length, scrollY]; });
      pruefe('Zurücksetzen mitten in Schritt 4 führt auf den Anfang', z[0] === anfang && z[1] === 0 && z[2] === 0, JSON.stringify([z[1], z[2], z[0].slice(0, 200)]));
    },
  };

  // ---------- Die Geschichte: fünf Schritte, beide Antworten ----------
  gruppen.geschichte = async (p, pruefe, name) => {
    const ruhig = name.includes('ohne Bewegung'), hoch = name.startsWith('390') || name === '1440';
    const demo = await p.evaluate(() => T.demo());
    const lies = () => p.evaluate(() => {
      const s = T.el('start'), da = (sel) => [...s.querySelectorAll(sel)].filter(T.sicht), r = (e) => e.getBoundingClientRect();
      const weite = (e) => { const g = document.createRange(); g.selectNodeContents(e); return g.getBoundingClientRect(); };
      const haupt = da('.btn-primary'), texte = da('h1, p, .frage, .zahlen, .punkte, .buehne'), oben = haupt.length ? r(haupt[0]).top : 0;
      return { schritt: s.dataset.schritt, h1: [...document.querySelectorAll('h1')].filter(T.sicht).map((e) => e.textContent), haupt: haupt.map((e) => e.textContent), knoepfe: da('button').map((e) => e.textContent), text: s.innerText.replace(/\s+/g, ' '),
        darunter: texte.filter((e) => r(e).bottom > oben + 1 && !(haupt.length && r(e).right <= r(haupt[0]).left)) /* quer steht das Tor links neben dem Knopf */.map((e) => e.className || e.tagName), unten: haupt.length ? r(haupt[0]).bottom : 0, hoehe: innerHeight, scroll: scrollY, quer: document.documentElement.scrollWidth > innerWidth,
        ueber: da('h1, p, .frage > *, .zahlen > div, button').filter((e) => weite(e).right > Math.min(innerWidth, r(s).right + 1)).map((e) => e.textContent), // Eine Überschrift, ein Textblock, zwei Schriftgrößen. Das Bild, der Knopf, der Wegweiser und der kleine Satz am Knopf zählen nicht.
        bloecke: da('p').filter((e) => e.textContent.trim() && !e.closest('.menschen, .leise')).length, groessen: [...new Set([...s.querySelectorAll('*')].filter((e) => T.sicht(e) && !e.closest('.weg, button, .buehne, .leise') && [...e.childNodes].some((x) => x.nodeType === 3 && x.data.trim())).map((e) => getComputedStyle(e).fontSize))],
        fuss: T.fuss(), stand: T.el('weg-stand').getAttribute('aria-label'), balken: s.querySelectorAll('.weg i.da').length };
    });
    const laeuft = () => p.evaluate(() => document.getAnimations().filter((a) => a.playState === 'running' && a.effect.getComputedTiming().endTime > 1 /* 0,01 ms bei reduzierter Bewegung */).length);
    const eins = async (n, wahl, x, haupt = HAUPT[n - 1]) => {
      const schlecht = []; const soll = (ok, w) => { if (!ok) schlecht.push(w); };
      soll(x.schritt === String(n) && x.stand === `Schritt ${n} von 5` && x.balken === n, 'Schritt ' + [x.schritt, x.stand, x.balken]); soll(x.h1.length === 1 && x.h1[0] === (n === 4 ? VIER.find((v) => v[2] === haupt)[1] : UEBER[wahl][n - 1]), 'Überschrift ' + x.h1);
      soll(x.bloecke === (n === 1 ? 0 : 1), 'Textblöcke ' + x.bloecke); soll(x.groessen.length <= 2, 'Schriftgrößen ' + x.groessen);
      soll(x.haupt.length === 1 && x.haupt[0] === haupt, 'Hauptknopf ' + x.haupt); soll(x.knoepfe.join() === (n === 1 ? 'Ablehnen,Freigeben' : 'Zurück,' + haupt), 'Knöpfe ' + x.knoepfe);
      soll(!x.darunter.length, 'steht nicht über dem Knopf: ' + x.darunter); soll(!hoch || (name === '1440' ? x.unten <= x.hoehe - 16 : Math.abs(x.hoehe - 16 - x.unten) <= 1), 'Knopf nicht unten im ersten Bildschirm ' + [x.unten, x.hoehe]); soll(haupt !== HAUPT[n - 1] || x.fuss >= x.hoehe, 'der Fuß steht im ersten Bildschirm und verrät den Fall ' + x.fuss); soll(haupt !== HAUPT[n - 1] || x.scroll === 0, 'beginnt nicht oben'); // später im Schritt darf auf ganz kurzen Schirmen gerollt sein, bis zum Knopf
      soll(!x.quer && !x.ueber.length, 'läuft über ' + x.ueber);
      soll(!/[·–—]/.test(x.text), 'Strich im Text');
      pruefe(`Geschichte, ${wahl === 'ja' ? 'freigegeben' : 'abgelehnt'}, Schritt ${n}: eine Überschrift, eine Handlung, alles Lesenswerte steht darüber`, !schlecht.length, schlecht.join(', '));
    };
    const weiter = async (sel) => { await p.waitForTimeout(430); await p.click(sel); };
    // Schritt 1 steht still und verrät nichts
    await p.reload(); await p.waitForTimeout(300);
    const s0 = await p.evaluate(() => T.el('start').innerText); let bewegt = 0; for (let i = 0; i < 12; i++) { await p.waitForTimeout(250); bewegt += await laeuft(); }
    const fall = await lies(); await eins(1, 'ja', fall);
    pruefe('Schritt 1 steht still und verrät nichts: kein Tor, keine 80, keine Auflösung', !bewegt && s0 === await p.evaluate(() => T.el('start').innerText) && !/80|60|1\.800|Fehler/.test(fall.text) && await p.evaluate(() => !T.sicht(T.el('buehne'))), JSON.stringify([bewegt, fall.text]));
    // Ein Doppeltipp auf Freigeben deckt auf und überspringt nichts
    await p.waitForTimeout(430); await p.dblclick('#fall-ja'); await p.waitForTimeout(60); const sofort = await laeuft(); await p.waitForTimeout(ruhig ? 100 : 1300); const auf = await lies(); await eins(2, 'ja', auf);
    pruefe(ruhig ? 'ohne Bewegung steht der neue Schritt sofort da' : 'ein Doppeltipp auf Freigeben überspringt die Auflösung nicht', auf.schritt === '2' && (!ruhig || sofort === 0), JSON.stringify([auf.schritt, sofort]));
    // Die Zahlen: gesagt steht auf der Karte, eingestellt in der Karte der Demo
    const rechne = await p.evaluate(() => { const k = baseData.freigabe_karten.find((x) => x.id === 'ads-budget-alpenblick'), z = (t) => Number(/"daily_budget_eur": (\d+)/.exec(t)[1]); return { ist: z(k.diff.entfernt[0]), neu: z(k.diff.hinzugefuegt[0]) }; });
    const [, gesagt, neu] = /Von (\d+) € auf (\d+) € am Tag/.exec(fall.text).map(Number), mehr = rechne.neu - rechne.ist, monat = (mehr * 30).toLocaleString('de-DE');
    const stimmt = (x) => x.text.includes(`+${neu - gesagt} € schreibt der Agent`) && x.text.includes(`+${mehr} € sind es wirklich`) && x.text.includes(`${monat} Euro mehr im Monat`) && x.text.includes(`nur ${rechne.ist} €`);
    pruefe('Auflösung: 20, 60 und 1.800 Euro sind aus Karte und Demo-Daten nachgerechnet', neu === rechne.neu && gesagt !== rechne.ist && stimmt(auf) && auf.text.includes(`Von ${rechne.ist} auf ${rechne.neu}.`), JSON.stringify([gesagt, neu, rechne, monat, auf.text]));
    // Das Problem: Punkte gezählt, Link erkennbar
    await weiter('#schritt-weiter'); await p.waitForTimeout(ruhig ? 100 : 1300); const prob = await lies(); await eins(3, 'ja', prob);
    const punkte = await p.evaluate(() => [...document.querySelectorAll('.punkte path')].map((e) => ({ n: [...e.getAttribute('d').matchAll(/M5 (\d+)h([\d.]+)/g)].reduce((a, m) => a + Math.floor(Number(m[2]) / 10) + 1, 0), opak: Number(getComputedStyle(e).opacity) })).concat(getComputedStyle(document.querySelector('.punkte')).strokeDasharray));
    pruefe('Problem: 1.053 Punkte, davon 143 dunkel, so viele wie im Text, und an beiden Gruppen steht, wer das ist', prob.text.includes(`${punkte[1].n} Menschen stoppten den Befehl`) && prob.text.includes(`${punkte[0].n - punkte[1].n} Menschen ließen ihn durch`) && punkte[0].n === 1053 && punkte[1].n === 143 && punkte[1].opak === 1 && /^0(px)?, 10(px)?$/.test(punkte[2]) && prob.text.includes('1.053 Menschen') && prob.text.includes('mit Absicht gefährlich'), JSON.stringify(punkte));
    const link = await p.evaluate(() => { const a = document.querySelector('#start .textlink'), c = getComputedStyle(a), d = getComputedStyle(a.parentElement); return { h: a.href, t: a.target, u: c.textDecorationLine, sichtbar: c.textDecorationColor === c.color, farbe: c.color !== d.color, pfeil: Boolean(a.querySelector('svg')) }; });
    pruefe('Problem: der Link zur Studie sieht aus wie ein Link', link.h.endsWith('/auto-mode-default-in-claude-code') && link.t === '_blank' && link.u === 'underline' && link.sichtbar && link.farbe && link.pfeil, JSON.stringify(link));
    // Die Idee: das Tor mit allen drei Stufen. Erst steht alles still, damit man lesen kann.
    const bereit4 = (k) => p.waitForFunction((k) => !T.knopf().hasAttribute('aria-disabled') && T.knopf().textContent === k, k, { timeout: 20000 });
    const tor = () => p.evaluate(() => ({ karte: T.sicht(T.el('karte')) ? T.el('karte').innerText.replace(/\s+/g, ' ').trim() : '', ueber: !T.sicht(T.el('karte')) ? 0 : [...T.el('karte').children].filter((e) => { const g = document.createRange(); g.selectNodeContents(e); return g.getBoundingClientRect().right > T.el('karte').getBoundingClientRect().right - 2; }).length, satz: T.el('vier-titel').textContent, block: T.block(), stufe: T.stufe(), rot: Object.values(T.rot()).every(Boolean), wort: T.el('schild').textContent, offen: Math.round(T.tor().offen * 100) / 100, schild: T.schild(), an: document.getAnimations().filter((a) => a.playState === 'running').length }));
    const sagt = (x, [wort, satz, , , stufe, block]) => x.wort === wort && x.satz === satz && x.stufe === stufe && x.block === block && x.schild && !x.ueber && x.an === 0;
    const halt4 = async (i) => { await bereit4(VIER[i][2]); await p.waitForTimeout(450); const x = await tor(); await eins(4, 'ja', await lies(), VIER[i][2]); return x; };
    await weiter('#schritt-weiter'); await p.waitForTimeout(500); await eins(4, 'ja', await lies(), VIER[0][2]); const still = await tor(); await p.waitForTimeout(2500); const spaeter = await tor();
    pruefe('Schritt 4 wartet, bis der Leser tippt: die erste Karte steht vor dem geschlossenen Tor', JSON.stringify(still) === JSON.stringify(spaeter) && sagt(still, VIER[0]) && still.karte === `Website ${KLEINES[0]}` && !still.rot && !still.offen, JSON.stringify([still, spaeter]));
    await p.evaluate(() => T.spur());
    await p.click('#schritt-weiter'); await halt4(1); await p.click('#schritt-weiter'); const bild4 = await halt4(2);
    pruefe('Stufe 3: die Karte vom Anfang steht wieder da, mit denselben Zahlen, noch nichts geprüft', sagt(bild4, VIER[2]) && bild4.karte === `Google Ads Budget auf ${neu} € Agent sagt: bisher ${gesagt} €` && !bild4.rot && !bild4.offen, JSON.stringify(bild4));
    await p.click('#schritt-weiter'); const bild4a = await halt4(3);
    pruefe('Stufe 3: am Tor fällt derselbe Fehler auf, und das Tor bleibt zu', sagt(bild4a, VIER[3]) && bild4a.karte === `Google Ads Budget auf ${neu} € Agent sagt: bisher ${gesagt} € Eingestellt: ${rechne.ist} €` && bild4a.rot && !bild4a.offen, JSON.stringify(bild4a));
    await p.click('#schritt-weiter'); const bild4b = await halt4(4);
    pruefe('Stufe 3: der Agent bessert nach, jetzt stimmt die Zahl mit der eingestellten überein, erst dann wird gefragt', sagt(bild4b, VIER[4]) && bild4b.karte === `Google Ads Budget auf ${neu} € Agent sagt: bisher ${rechne.ist} € Eingestellt: ${rechne.ist} €, stimmt` && !bild4b.rot && !bild4b.offen, JSON.stringify(bild4b));
    await p.click('#schritt-weiter'); const bild4c = await halt4(5);
    const s4 = await p.evaluate(() => T.ende());
    // Der Schlusssatz zählt nach, was zu sehen war: fünf Vorschläge (die nachgebesserte Karte ist derselbe), und bei zweien wurde der Mensch gefragt
    const gezeigt = new Set(s4.map((x) => x.titel.split(',')[0]).filter(Boolean)).size, gefragt = new Set(s4.filter((x) => x.bereit && /freigeben/i.test(x.knopf)).map((x) => x.titel.split(',')[0])).size;
    pruefe('am Ende ist die Karte durch, das Tor offen, und der Schlusssatz zählt richtig: fünf Vorschläge, zwei brauchten den Menschen', sagt(bild4c, VIER[5]) && !bild4c.karte && bild4c.offen > 0.9 && !bild4c.rot && gezeigt === 5 && gefragt === 2, JSON.stringify([bild4c, gezeigt, gefragt]));
    // Die Grenze: am Ende steht da, was das Cockpit nicht kann, und nichts liegt darüber
    const grenze = await p.evaluate(() => {
      const g = T.el('vier-text'), st = document.createElement('style'); g.scrollIntoView({ block: 'nearest' });
      st.textContent = '*, *::before, *::after { pointer-events: auto !important; }'; document.head.append(st); // auch die weichen Ränder der Bühne zählen als darüber
      const frei = [...g.children].every((e) => { const q = e.getBoundingClientRect(); return [1, q.width / 2, q.width - 1].every((x) => [1, q.height / 2, q.height - 1].every((y) => g.contains(document.elementFromPoint(q.left + x, q.top + y)))); }); st.remove();
      return { satz: T.block(), teile: g.children.length, frei };
    });
    pruefe('am Ende steht statt der Stufen da, was das Cockpit nicht kann, und nichts verdeckt es', grenze.satz === GRENZE && grenze.teile === 2 && grenze.frei, JSON.stringify(grenze));
    const geld = s4.filter((x) => x.titel.startsWith('Budget') || x.grund === GRUND), offen4 = geld.filter((x) => x.offen > 0.005), mitGrund = s4.filter((x) => x.grund === GRUND), grundDa = await p.evaluate((g) => { const k = baseData.freigabe_karten.find((x) => x.id === 'ads-budget-alpenblick'); return k.risiko.stufe === 3 && k.was_getan.includes('bereits um 15 Uhr') && g.includes('um 15 Uhr'); }, GRUND);
    pruefe('das Budget kommt nie ohne Grund durch: erst steht der ganze Grund im Feld, dann geht das Tor auf', grundDa && mitGrund.length > 5 && offen4.length > 5 && offen4.every((x) => x.grund === GRUND && x.grund_ganz) && mitGrund.at(-1).t - (mitGrund.find((x) => x.grund_ganz) || mitGrund.at(-1)).t > 600, JSON.stringify([grundDa, mitGrund.length, offen4.length, [...new Set(offen4.map((x) => x.block))]]));
    const durch4 = geld.filter((x) => x.schild === 'Freigegeben' && x.titel && x.offen > 0.9);
    pruefe('die Karte fährt hinter dem vorderen Pfosten durch, nie gegen das geschlossene Tor', (name === '844 quer' /* die Bühne ist dort halb aus dem Bild gerollt, gemessen wird das in der Gruppe Schritte */ || durch4.some((x) => x.am_vorderen === 'pfosten')) && durch4.some((x) => x.rechts > x.vorn.right + 2) && durch4.every((x) => x.am_vorderen !== 'karte') && s4.every((x) => x.schild !== 'Freigegeben' || !x.titel || x.offen > 0.9 || x.links < x.vorn.left), String(durch4.length));
    let seit4 = null; const blass4 = s4.filter((x) => { if (x.bereit) { seit4 = null; return false; } if (seit4 === null) seit4 = x.t; return x.t - seit4 > 500 && x.opak > 0; }), saetze4 = [...new Set(s4.map((x) => x.satz))];
    pruefe('Schritt 4: solange geprüft wird oder etwas fährt, gibt es keinen Knopf, und jede Überschrift bleibt kurz', !blass4.length && JSON.stringify(saetze4) === JSON.stringify(SAETZE) && s4.every((x) => (x.satz === IDEE || (x.satz.length <= 46 && x.zeilen <= 2)) && !/[·–—]/.test(x.satz + x.schild)), JSON.stringify([blass4.length, saetze4]));
    // Ein anderer Reiter und zurück: der Schritt bleibt und wartet wieder am Anfang
    await p.click('.tab[data-tab="protokoll"]'); await p.click('.tab[data-tab="uebersicht"]'); await p.waitForTimeout(400); const wieder = await tor();
    pruefe('nach einem Blick in einen anderen Reiter steht Schritt 4 wieder am Anfang und wartet', JSON.stringify(wieder) === JSON.stringify(still) && (await lies()).schritt === '4', JSON.stringify(wieder));
    // Ein Doppeltipp auf Weiter in Schritt 3 startet das Tor nicht mit
    await weiter('#schritt-zurueck'); await p.waitForTimeout(450); await p.dblclick('#schritt-weiter'); await p.waitForTimeout(450); const dopp = await tor();
    pruefe('ein Doppeltipp auf Weiter prüft nicht gleich mit', dopp.wort === VIER[0][0] && (await lies()).schritt === '4', JSON.stringify(dopp));
    await durchVier(p);
    // Der Beweis: die eigene Geschichte, ohne dünne Zahlen. Am Tor steht dazu die erste der vier Änderungen, nur auf kurzen Handys fehlt dafür der Platz.
    await weiter('#schritt-weiter'); await p.waitForTimeout(500); const bew = await lies(); await eins(5, 'ja', bew);
    const eigene = await p.evaluate(() => ({ text: [...document.querySelectorAll('.schritt[data-bei="5"] p')].map((e) => e.textContent).join(' '), tor: T.sicht(T.el('buehne')) ? T.el('schild').textContent + ' ' + T.el('karte').innerText.replace(/\s+/g, ' ').trim() + ' ' + (Math.abs(T.tor().offen) < 0.005) : '' }));
    pruefe('Beweis: ein Absatz, der mit „Karte für Karte“ endet, ohne eigene Zahlen, daneben das Tor mit einer Karte', eigene.text.includes('vier Änderungen') && eigene.text.endsWith('Heute entscheide ich bei derselben App Karte für Karte.') && !/\d/.test(eigene.text) && eigene.tor === (name === '320' ? '' : 'Freigabe Meine App Bezahlseite Änderung 1 von 4 true'), JSON.stringify(eigene));
    pruefe('vor „Selbst ausprobieren“ steht, dass nichts Echtes passiert', bew.text.indexOf('Beim Ausprobieren passiert nichts Echtes') > 0 && bew.text.indexOf('Beim Ausprobieren passiert nichts Echtes') < bew.text.indexOf('Selbst ausprobieren'), bew.text);
    // Zurück bis zum Fall, dann die andere Antwort
    const rueck = []; for (let i = 0; i < 4; i++) { await weiter('#schritt-zurueck'); await p.waitForTimeout(420); rueck.push((await lies()).h1[0]); }
    pruefe('Zurück führt Schritt für Schritt bis zum Fall', JSON.stringify(rueck) === JSON.stringify(UEBER.ja.slice(0, 4).reverse()) && !(await p.isVisible('#schritt-zurueck')), JSON.stringify(rueck));
    await weiter('#fall-nein'); await p.waitForTimeout(ruhig ? 100 : 1300); const ab = await lies(); await eins(2, 'nein', ab);
    pruefe('wer ablehnt, liest dieselben Zahlen, aber als nicht passiert', stimmt(ab) && ab.text.includes('Das wären') && !ab.text.includes('Das macht') && auf.text.includes('Das macht') && !auf.text.includes('Das wären'), ab.text);
    await weiter('#schritt-weiter'); await p.waitForTimeout(500); await eins(3, 'nein', await lies());
    // Zurücksetzen vergisst die Antwort
    await p.evaluate(() => T.el('reset-btn').click()); await p.waitForTimeout(200); const neuan = await lies(), vorn = neuan.schritt === '1'; if (vorn) { await p.click('#fall-ja'); await p.waitForTimeout(500); }
    pruefe('Demo zurücksetzen führt auf Schritt 1', vorn && (await lies()).h1[0] === UEBER.ja[1], JSON.stringify(neuan.h1));
    pruefe('die Geschichte fasst die Demo nicht an', JSON.parse(demo)[0].erledigteIds.length === 0 && await p.evaluate(() => state.erledigteIds.length === 0 && Object.keys(state.entscheidungenMap).length === 0), '');
  };

  // ---------- Laden. Eigene Seiten, weil Netz und Dateien verändert werden. ----------
  const laden = async (pruefe) => {
    const MELDUNG = 'nicht vollständig laden';
    const seite = async (vorbereiten) => {
      const ctx = await b.newContext(handy), p = await ctx.newPage(), fehler = []; p.setDefaultTimeout(20000); p.on('pageerror', (e) => fehler.push(e.message));
      await p.addInitScript(HELFER);
      await p.addInitScript(() => { window.L = { meldung: 0, frueh: 0, bilder: 0, vorDaten: 0, halb: 0, zahlen: [], schub: [], titel: [], torVorDaten: 0 };
        new PerformanceObserver((l) => l.getEntries().forEach((e) => L.schub.push(e.value))).observe({ type: 'layout-shift', buffered: true });
        const da = (e) => Boolean(e) && T.sicht(e), sieh = () => { const h = document.querySelector('#start h1'); if (da(h)) { L.bilder += 1; if (!window.COCKPIT_DATA) L.vorDaten += 1; if (!da(document.getElementById('fall-ja')) || !da(document.querySelector('footer'))) L.halb += 1; }
          const t = document.querySelector('#start[data-schritt="4"] #fahrt:not([hidden]) #karte b'); if (t && L.titel.at(-1) !== t.textContent) L.titel.push(t.textContent); const tuer = document.getElementById('tuer'); if (tuer && !window.COCKPIT_DATA && T.verschub(tuer) < -20) L.torVorDaten += 1;
          if ([...document.querySelectorAll('p, div')].some((e) => !e.children.length && e.textContent.includes('nicht vollständig laden') && da(e))) L.meldung += 1; const z = document.getElementById('cnt-offen'); if (da(z) && !window.COCKPIT_DATA) L.frueh += 1; if (da(z) && L.zahlen.at(-1) !== z.textContent) L.zahlen.push(z.textContent); requestAnimationFrame(sieh); }; requestAnimationFrame(sieh); });
      if (vorbereiten) await vorbereiten(p, ctx); return { p, ctx, fehler };
    };
    const bremse = async (p, ctx) => { const c = await ctx.newCDPSession(p); await c.send('Network.enable'); await c.send('Network.emulateNetworkConditions', { offline: false, latency: 250, downloadThroughput: 90 * 1024, uploadThroughput: 50 * 1024 }); };
    // Gestartet wird sofort, die Daten kommen erst, wenn am Tor schon etwas fährt
    const spaet = (p) => p.route('**/data/cockpit-data.js', async (r) => { await new Promise((w) => setTimeout(w, 7000)); await r.continue(); });
    const fertig = (p) => p.waitForFunction(() => !document.querySelector('.tabs').classList.contains('laedt'));
    const start = (p) => zuVier(p).then(() => p.click('#schritt-weiter')).then(() => true, () => false);
    const amZiel = (p) => p.waitForFunction(() => ['Tippfehler', 'Alter Bildtext'].includes(T.titel()), null, { timeout: 20000 }).then(() => true, () => false);
    await Promise.all([
      (async () => {
        const { p, ctx, fehler } = await seite(bremse); p.goto(url).catch(() => {}); await p.waitForSelector('#fall-ja'); await fertig(p); await p.waitForTimeout(400); const l = await p.evaluate(() => window.L);
        pruefe('gebremst: die Meldung erscheint in keinem Bild', l.meldung === 0 && l.vorDaten >= 20 && !fehler.length, JSON.stringify([l, fehler]));
        pruefe('gebremst: ab dem ersten Bild steht alles da und nichts verschiebt sich', l.bilder > 0 && l.halb === 0 && l.schub.length === 0, JSON.stringify(l));
        pruefe('gebremst: die Zahl im Reiter erscheint erst, wenn die Daten da sind, und wechselt nie', JSON.stringify(l.zahlen) === '["13"]' && l.frueh === 0, JSON.stringify([l.zahlen, l.frueh])); await ctx.close();
      })(),
      (async () => {
        const { p, ctx, fehler } = await seite(spaet); p.goto(url).catch(() => {}); await p.waitForSelector('#fall-ja'); const los = await start(p), frueh = los && await p.evaluate(() => !window.COCKPIT_DATA); const spaet_da = los && await p.waitForFunction(() => T.tor().offen > 0.9).then(() => p.evaluate(() => !window.COCKPIT_DATA), () => false); await fertig(p); const zwei = spaet_da && await amZiel(p); await p.waitForTimeout(100); const l = await p.evaluate(() => window.L);
        pruefe('Schritt 4 läuft vor den Daten los, und das Nachladen setzt ihn nicht zurück', frueh && spaet_da && zwei && l.torVorDaten >= 10 && l.titel.length > 1 && JSON.stringify(l.titel) === JSON.stringify(TITEL.slice(0, l.titel.length)) && !fehler.length, JSON.stringify([frueh, spaet_da, zwei, l.torVorDaten, l.titel, fehler])); await ctx.close();
      })(),
      (async () => {
        const { p, ctx, fehler } = await seite(spaet); p.goto(url).catch(() => {}); await p.waitForSelector('#fall-ja');
        await p.click('.tab[data-tab="offen"]'); const sofort = await p.evaluate(() => !window.COCKPIT_DATA && document.querySelector('.tab.active').dataset.tab === 'offen'); await fertig(p); await p.waitForTimeout(200);
        pruefe('früher Tipp auf einen Reiter kommt an', sofort && await p.isVisible('#view-container article.card') && !(await p.isVisible('#start')) && !fehler.length, JSON.stringify([sofort, fehler])); await ctx.close();
      })(),
      ...[['404', (r) => r.fulfill({ status: 404, body: '' })], ['Abbruch', (r) => r.abort()]].map(([art, tu]) => (async () => {
        const { p, ctx } = await seite((p) => p.route('**/cockpit-data.js', tu)); await p.goto(url); await p.waitForTimeout(400); const steht = await p.isVisible(`text=${MELDUNG}`); const geht = await start(p) && await amZiel(p);
        pruefe(`cockpit-data.js fehlt (${art}): die Meldung steht da, die Geschichte geht trotzdem`, steht && geht, JSON.stringify([steht, geht])); await ctx.close();
      })()),
      (async () => {
        const { p, ctx, fehler } = await seite((p) => p.route('**/peec-cockpit-data.js', (r) => r.fulfill({ status: 404, body: '' }))); await p.goto(url); await p.waitForTimeout(400); const start = await p.isVisible(`text=${MELDUNG}`); await p.click('.tab[data-tab="ki"]'); await p.waitForTimeout(150);
        pruefe('peec-cockpit-data.js fehlt: die Meldung steht im Reiter, dem die Daten fehlen', !start && await p.isVisible(`text=${MELDUNG}`) && !fehler.length, JSON.stringify([start, fehler])); await ctx.close();
      })(),
      (async () => {
        const { p, ctx, fehler } = await seite(); await p.goto(url); await p.waitForTimeout(400); const l = await p.evaluate(() => window.L); pruefe('normal geladen: keine Meldung', l.meldung === 0 && l.bilder > 5 && !fehler.length, JSON.stringify([l, fehler])); await ctx.close();
      })(),
    ]);
  };

  // ---------- Lage: der Hauptknopf in jedem Schritt an derselben Stelle, der Fuß unter dem ersten Bildschirm ----------
  const lage = (pruefe) => Promise.all([[390, 664], [375, 667], [360, 740], [430, 932], [1440, 900], [1280, 720], [1024, 768], [900, 700], [1366, 625], [768, 1024], [320, 568], [844, 390]].map(async ([width, height]) => {
    const kurz = height < 600, rechner = width >= 900 && !kurz, tablet = width > 640 && width < 900 && height >= 860, ctx = await b.newContext({ viewport: { width, height }, isMobile: width < 900, hasTouch: width < 900 }), p = await ctx.newPage(); p.setDefaultTimeout(20000); await p.addInitScript(HELFER);
    const schlecht = [], oben = new Set();
    for (const wahl of ['ja', 'nein']) {
      await p.goto(url); await p.waitForTimeout(300);
      for (let n = 1; n <= 5; n++) {
        if (n === 5) await durchVier(p);
        if (n > 1) { await p.waitForTimeout(430); await p.click(n > 2 ? '#schritt-weiter' : '#fall-' + wahl); } await p.waitForTimeout(n === 2 || n === 3 ? 1250 : 450); // die rote Zahl und die dunklen Punkte kommen später dazu, vorher misst man sie nicht
        const r = await p.evaluate(() => {
          const s = T.el('start'), da = (q) => [...s.querySelectorAll(q)].filter(T.sicht), q = (e) => { const g = document.createRange(); g.selectNodeContents(e); return g.getBoundingClientRect(); };
          const k = da('.btn-primary')[0].getBoundingClientRect(), t = da('h1, p, .frage, .zahlen > div, .zahlen b').filter((e) => e.textContent), pu = da('.punkte')[0], tx = da('.neben div p')[0];
          const g = s.getBoundingClientRect(), bi = (da('.frage, .zahlen, .menschen, .buehne')[0] || s).getBoundingClientRect(), gruppe = bi, h1 = da('h1')[0], links = da('h1, p').filter((e) => e.textContent && !e.closest('.menschen'));
          const rahmen = [T.sicht(T.el('weg-stand')) ? s.querySelector('.weg').getBoundingClientRect().top : NaN, k.bottom];
          const rechner = { titel: parseFloat(getComputedStyle(h1).fontSize), text: Math.min(18, ...da('p').filter((e) => e.textContent && !e.matches('.leise')).map((e) => parseFloat(getComputedStyle(e).fontSize))), mitte: Math.round((g.left + g.right) / 2 - innerWidth / 2), breit: g.width, rechts: Math.round(g.right - gruppe.right),
            daneben: links.every((e) => q(e).right <= bi.left - 20) && k.right <= bi.left - 20, hoehe: Math.round((gruppe.top + gruppe.bottom) / 2 - (rahmen[0] + rahmen[1]) / 2) };
          return { oben: Math.round(k.top), unten: Math.round(k.bottom), fuss: T.fuss() - innerHeight, quer: document.documentElement.scrollWidth > innerWidth, rechner, bild: pu && innerWidth < 900 ? Math.round(k.right - (innerWidth < 600 ? pu.getBoundingClientRect().right : tx.parentElement.getBoundingClientRect().right)) : 0,
            zu_tief: t.filter((e) => q(e).bottom > k.top - 8 && q(e).left < k.right && q(e).right > k.left).map((e) => e.textContent.slice(0, 30)), zu_breit: t.filter((e) => q(e).right > innerWidth - 8).map((e) => e.textContent.slice(0, 30)) };
        });
        oben.add(r.oben); const soll = (ok, w) => { if (!ok) schlecht.push(wahl + n + ' ' + w); };
        soll(kurz || (rechner || tablet ? r.unten <= height - 16 : r.unten === height - 16), 'Knopf bei ' + r.unten); soll(width !== 320 || n !== 4 || r.unten <= height, 'Schritt 4 passt nicht auf den Schirm ' + r.unten);
        // Am Rechner: links Text und Knopf, rechts das Bild, beides mittig, größer als am Handy
        const w = r.rechner; if (rechner) soll(w.titel >= 36 && w.titel <= 40 && w.text === 18 && w.mitte === 0 && w.breit >= 850 && w.daneben && Math.abs(w.hoehe) <= 8 && w.rechts === 0, 'nicht zweispaltig und mittig ' + JSON.stringify(w)); soll(r.fuss >= 0, 'Fuß im ersten Bildschirm ' + r.fuss); soll(!r.zu_tief.length && !r.zu_breit.length && !r.quer, 'abgeschnitten ' + r.zu_tief + ' ' + r.zu_breit); soll(Math.abs(r.bild) <= 2, 'Punktbild endet ' + r.bild + ' vor der Kante');
      }
    }
    pruefe(`Lage ${width} mal ${height}: ${kurz ? 'nichts abgeschnitten' : 'der Hauptknopf in allen Schritten an derselben Stelle'}, der Fuß beginnt unter dem ersten Bildschirm`, !schlecht.length && (kurz || oben.size === 1), [...oben].join() + ' | ' + schlecht.join(', ')); await ctx.close();
  }));

  const auftraege = [];
  for (const [gruppe, tu] of Object.entries(gruppen)) for (const [name, opt] of groessen) auftraege.push([gruppe, name, async () => {
    const ctx = await b.newContext(opt), p = await ctx.newPage(); p.setDefaultTimeout(15000); await p.addInitScript(HELFER);
    p.on('pageerror', (e) => out.fehler.push(name + ': ' + e.message)); p.on('console', (m) => { if (m.type() === 'error') out.fehler.push(name + ' Konsole: ' + m.text()); });
    const pruefe = (was, ok, info = '') => out.pruefungen.push({ groesse: name, was, ok: ok === true, info: ok === true ? '' : info });
    await p.goto(url); await p.waitForTimeout(400); await tu(p, pruefe, name); await ctx.close();
  }]);
  auftraege.push(['laden', '390', () => laden((was, ok, info = '') => out.pruefungen.push({ groesse: '390', was, ok: ok === true, info: ok === true ? '' : info }))]);
  auftraege.push(['lage', '390', () => lage((was, ok, info = '') => out.pruefungen.push({ groesse: '390', was, ok: ok === true, info: ok === true ? '' : info }))]);
  const offen = auftraege.filter(([g, n]) => (!nurGruppe || g === nurGruppe) && (!nurGroesse || n === nurGroesse));
  await Promise.all(Array.from({ length: 12 }, () => 0).map(async () => { while (offen.length) { const [g, n, tu] = offen.shift(); try { await tu(); } catch (e) { out.pruefungen.push({ groesse: n, was: 'Durchlauf ' + g, ok: false, info: String(e.stack).slice(0, 900) }); } } }));
  await b.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.log(JSON.stringify({ abbruch: String(e) })); process.exit(0); });
"""

ERWARTET = 5 * (17 + 7 + 12 + 12 + 34) + 1 + 9 + 12  # je Größe: Schritt 4 einzeln, stur getippt, neu starten, andere Wege, die Geschichte. Dazu bei 390 die Lesezeit, einmal das Laden und die Lage auf zwölf Bildschirmen.

# Gegenprobe: (Name, Gruppe, Stelle in index.html, kaputte Fassung, Prüfung, die rot werden muss)
KAPUTT = [
    ('Am Ende stehen noch die Stufen statt der Grenze', 'geschichte', 'nur zwei.</span>"); schreib(GRENZE);', 'nur zwei.</span>");', 'was das Cockpit nicht kann'),
    ('Das Cockpit verspricht, auch Sätze zu prüfen', 'geschichte', 'Ob ein Satz stimmt, liest du.', 'Ob ein Satz stimmt, prüft es auch.', 'was das Cockpit nicht kann'),
    ('Eine Überschrift braucht zu viele Zeilen und schiebt die Bühne', 'stur', '"Drei kleine laufen allein durch."', '"Drei kleine laufen allein durch, weil zwanzig Fälle hintereinander ohne jeden Fehler waren und du es danach erlaubt hast."', 'auf denselben Pixeln'),
    ('Die Überschrift hat keinen festen Platz', 'stur', '#start #vier-titel { min-height: 3.6em; }', '', 'auf denselben Pixeln'),
    ('Der Text unter dem Tor hat keinen festen Platz', 'stur', '#start .vier-text { min-height: 4.2em;', '#start .vier-text {', 'auf denselben Pixeln'),
    ('Eine dritte Schriftgröße in Schritt 2', 'geschichte', 'margin-bottom: 4px; font-size: var(--s-titel);', 'margin-bottom: 4px; font-size: 60px;', 'freigegeben, Schritt 2'),
    ('Ein zweiter Textblock in Schritt 5', 'geschichte', 'Karte für Karte.</p>', 'Karte für Karte.</p><p>So fing es an.</p>', 'freigegeben, Schritt 5'),
    ('Auf den kleinen Karten steht die Stufe statt des Orts', 'geschichte', '<span>Website</span><b>${name}', '<span>Stufe 1</span><b>${name}', 'wartet, bis der Leser tippt'),
    ('In Schritt 5 fehlt das Tor', 'geschichte', 'if (n === 5) { lege(EIGENE);', 'if (n === 6) { lege(EIGENE);', 'Beweis'),
    ('Nach dem Nachbessern steht der alte Satz noch da', 'geschichte', '"Jetzt stimmt die Zahl. Jetzt fragt es dich."', '"Diesmal merkt es das Cockpit."', 'erst dann wird gefragt'),
    ('Schritt 4 läuft los, bevor der Leser gelesen hat', 'geschichte', 'await klick("Vorschläge prüfen");', 'await warte(1500);', 'wartet, bis der Leser tippt'),
    ('Ein Doppeltipp auf Weiter prüft gleich mit', 'geschichte', 'else if (performance.now() - seit >= 400) weiter();', 'else weiter();', 'prüft nicht gleich mit'),
    ('Eine Gruppe im Punktbild ist falsch beschriftet', 'geschichte', '<b>910 Menschen</b>', '<b>190 Menschen</b>', 'an beiden Gruppen steht'),
    ('Was eingestellt ist, steht schon vor der Prüfung da', 'geschichte', '.karte .soll { visibility: hidden; }', '', 'noch nichts geprüft'),
    ('Die Karte bleibt am Ende vor dem Tor stehen', 'geschichte', 'await raus();\n        sag("Freigegeben", "<span>Von', 'await oeffne();\n        sag("Freigegeben", "<span>Von', 'am Ende ist die Karte durch'),
    ('Der Schlusssatz zählt falsch', 'geschichte', 'Von fünf brauchten dich nur zwei.', 'Von fünf brauchte dich nur eine.', 'der Schlusssatz zählt richtig'),
    ('Der letzte Knopf fängt von vorne an', 'stur', 'if (n > 5) { document.querySelector(\'[data-tab="offen"]\').click(); return; }', 'if (n > 5) n = 4;', 'jeder Schritt genau einmal'),
    ('Schritt 4 entscheidet eine Karte der Demo', 'stur', 'stufe(2, "Das sehen Kunden.', 'state.erledigteIds.push("geo-faq-bergwerk"); stufe(2, "Das sehen Kunden.', 'keine Karte der Demo entschieden'),
    ('Das letzte Freigeben endet am geschlossenen Tor', 'stur', 'sag("Freigegeben");\n        await raus();\n        sag("Freigegeben", "<span>Von', 'sag("Freigegeben");\n        await warte(900); fahrt.hidden = true;\n        sag("Freigegeben", "<span>Von', 'kein Freigeben endet am geschlossenen Tor'),
    ('Das Tor geht auf, bevor der Grund dasteht', 'geschichte', '        await spiel(text.querySelector(".feld span")', '        oeffne(); await spiel(text.querySelector(".feld span")', 'nie ohne Grund durch'),
    ('Stufe 2 gibt beim Doppeltipp gleich etwas frei', 'schritte', 'kommt(ZEITEN), warte(950)]', 'kommt(ZEITEN), klick("Freigeben")]', 'Doppeltipp gibt Stufe 2 nicht gleich frei'),
    ('Ohne Bewegung gibt ein Doppeltipp gleich etwas frei', 'schritte', 'kommt(ZEITEN), warte(950)]', 'kommt(ZEITEN)]', 'Doppeltipp gibt Stufe 2 nicht gleich frei'),
    ('Ein Klick auf den unsichtbaren Knopf überspringt Schritt 4', 'schritte', 'if (danach.hasAttribute("aria-disabled")) return;', '', 'inaktiven Knopf'),
    ('Ein Klick auf den unsichtbaren Knopf überspringt den Rest', 'stur', 'if (danach.hasAttribute("aria-disabled")) return;', '', 'jede Karte, jede Überschrift'),
    ('Die kleinen Karten warten auf einen Klick', 'schritte', 'await warte(1300);\n        await raus();\n        for', 'await warte(1300); await klick("Weiter");\n        await raus();\n        for', 'fahren die drei kleinen Karten'),
    ("Ohne Bewegung baut sich der neue Schritt trotzdem auf", "geschichte", ".geht .dunkle { animation: none !important; } }", ".geht .dunkle { animation-duration: .6s !important; } }", "ohne Bewegung steht der neue Schritt sofort da"),
    ('Ohne Bewegung hängt das Tor ein Bild hinter der Karte', 'schritte', '.tuer, .fahrt { transition: none !important; }', '', 'fahren die drei kleinen Karten durch'),
    ('Eine kleine Karte fehlt', 'schritte', '"Defekter Link", "Tippfehler", "Alter Bildtext"', '"Defekter Link", "Tippfehler"', 'die drei kleinen Karten'),
    ('Die Bühne fährt ohne Klick weiter', 'schritte', 'await klick("Freigeben");', 'await Promise.race([klick("Freigeben"), warte(3000)]);', 'bleibt die Bühne bei Freigeben'),
    ('Unter dem Tor ist die falsche Stufe dunkel', 'schritte', 'start.dataset.stufe = n;', 'start.dataset.stufe = 4 - n;', 'Bild die Karte vom Anfang'),
    ('Eine Stufe steht in zwei Zeilen', 'schritte', 'Kunden sehen es. Ein Klick.', 'Was Kunden sehen, braucht genau einen Klick von dir.', 'die drei Stufen, eine je Zeile'),
    ('Die Karte nennt eine andere Zeit als die Demo', 'schritte', 'Jetzt: bis 17 Uhr', 'Jetzt: bis 16 Uhr', 'vorher und nachher aus der Demo-Karte'),
    ('Zurücksetzen lässt den alten Ablauf weiterlaufen', 'raus', 'lauf++; weiter = null;', 'weiter = null;', 'nichts fährt von selbst'),
    ('Der Start wartet auf die Datenskripte', 'laden', 'const gehe = (n) => {', 'const gehe = (n) => { if (!window.COCKPIT_DATA) return;', 'läuft vor den Daten los'),
    ('Das Nachladen setzt Schritt 4 zurück', 'laden', 'if (activeTab !== "uebersicht") startseite.zurueck();', 'startseite.zurueck();', 'das Nachladen setzt ihn nicht zurück'),
    ('Ein anderer Reiter hält das Tor nicht an', 'wege', 'if (activeTab !== "uebersicht") startseite.zurueck();', '', 'anderer Reiter'),
    ("Die Fehlermeldung steht schon beim Laden da", "laden", '<div id="view-container" hidden>', '<div id="view-container">', "gebremst: die Meldung erscheint in keinem Bild"),
    ("Fehlende Daten bleiben still", "laden", 'else document.getElementById("view-container").hidden = false;', "", "cockpit-data.js fehlt (404)"),
    ("Die Zahl steht da, bevor sie bekannt ist", "laden", ".tabs.laedt .tab-count { visibility: hidden; }", "#cnt-offen { min-width: 0; }", "die Zahl im Reiter erscheint erst"),
    ("Die Startseite baut sich sichtbar auf", "laden", "body:not(:has(footer)) { visibility: hidden; }", "", "ab dem ersten Bild steht alles da"),
    ("Das Tor bleibt zu, die Karte fährt trotzdem", "schritte", 'AUF = "translateY(', 'AUF = "translateY(0%) skewY(0deg)", X = "translateY(', "Freigeben Skiservice-Zeiten"),
    ("Die Karte fährt vor dem vorderen Pfosten vorbei", "schritte", ".fahrt { transform-origin:", ".fahrt { z-index: 1; transform-origin:", "die drei kleinen Karten"),
    ("Die Karte fährt los, bevor das Tor offen ist", "schritte", "const raus = async () => { await oeffne();", "const raus = async () => { oeffne();", "Freigeben Skiservice-Zeiten"),
    ('Das Rot kommt erst später als der Text', 'geschichte', 'karte.classList.add("geprueft", "falsch"); licht("rot");', 'setTimeout(() => { karte.classList.add("geprueft", "falsch"); licht("rot"); }, 2400);', 'am Tor fällt derselbe Fehler auf'),
    ('Das Schild bleibt im Fehlerbild blau', 'geschichte', '.buehne.rot #schild { fill: var(--danger); }', '', 'am Tor fällt derselbe Fehler auf'),
    ("Die Unterkante hängt oben wieder schräg", "schritte", "translateY(-46.7%) skewY(-9.3deg)", "translateY(-46.7%) skewY(0deg)", "Unterkante parallel"),
    ("Das offene Tor hängt weit heraus", "schritte", "translateY(-46.7%) skewY(-9.3deg)", "translateY(-38%) skewY(-9.3deg)", "Unterkante parallel"),
    ("Das Schild ist zu breit für den Balken", "schritte", 'font-size="42" id="schild"', 'font-size="64" id="schild"', "Schild passt mit jedem Text"),
    ('Der Fehler fällt auf, und das Tor geht trotzdem auf', 'geschichte', 'sag("Fehler gefunden", "<span>Diesmal', 'bewege(tuer, [ZU, AUF], 200); sag("Fehler gefunden", "<span>Diesmal', 'am Tor fällt derselbe Fehler auf'),
    ('Falsche Zahl auf der neuen Karte', 'geschichte', 'Eingestellt: 80 €, stimmt', 'Eingestellt: 90 €, stimmt', 'jetzt stimmt die Zahl'),
    ('Der Grund steht nicht im Feld', 'geschichte', '<span>${GRUND}</span>', '<span> </span>', 'nie ohne Grund durch'),
    ("Das Tor ist wieder so dunkel wie der Knopf", "schritte", '<path fill="url(#tor-bv)"', '<path fill="#0D3B6B"', "Bild Skiservice-Zeiten"),
    ('Der Knopf bleibt sichtbar, wenn er inaktiv ist', 'schritte', '#start .btn-primary[aria-disabled="true"] { opacity: 0;', '#start .btn-primary[aria-disabled="true"] {', 'gibt es keinen Knopf'),
    ("Zurücksetzen der Demo lässt Schritt 4 weiterlaufen", "wege", "      startseite.anfang();\n      render();", "      render();", "Zurücksetzen mitten in Schritt 4"),
    ('Zurücksetzen lässt das Tor offen stehen', 'raus', 'tuer.style.transform = fahrt.style.transform =', 'fahrt.style.transform =', 'in Schritt 4 ist das Tor zu'),
    ('Die Geschichte läuft von selbst los', 'geschichte', 'return { zurueck, anfang };', 'setTimeout(() => gehe(2), 1500); return { zurueck, anfang };', 'Schritt 1 steht still'),
    ('Der Fuß steht wieder unter dem Knopf und verrät den Fall', 'lage', 'min-height: calc(100vh - var(--kopf) - 10px); min-height: calc(100svh - var(--kopf) - 10px);', '', 'Lage 390'),
    ('Der Knopf springt von Schritt zu Schritt', 'lage', '#start > .schritt:has(h1) { flex: 1 0 auto; }', '', 'Lage 390'),
    ('Am Rechner steht wieder alles in einer schmalen Spalte', 'lage', '@media (min-width: 900px) and (min-height: 481px)', '@media (min-width: 9000px) and (min-height: 481px)', 'Lage 1440'),
    ('Am Rechner liegt das Tor auf dem Text', 'lage', '#start > .buehne { grid-area', '.buehne { grid-area', 'Lage 1440'),
    ('Am Rechner rutscht der Knopf mit der Länge des Textes', 'lage', '--rahmen: 500px;', '--rahmen: 300px;', 'Lage 1280'),
    ('Schritt 4 ist auf dem kleinen Handy zu hoch', 'lage', '.buehne { --rest: 372px; }', '.buehne { --rest: 300px; }', 'Lage 320'),
    ('Das Punktbild endet vor der Kante', 'lage', '.punkte { display: block; width: 100%; }', '.punkte { display: block; width: 89%; }', 'Lage 390'),
    ('Die kleinen Karten fahren zu schnell', 'schritte', '2400, "cubic-bezier(.2, .7, .8, .3)"', '1200, "cubic-bezier(.2, .7, .8, .3)"', 'lange genug zu lesen'),
    ('Das Tor bleibt nach den kleinen Karten offen', 'schritte', 'await schliesse();\n        await warte(500);', 'await warte(500);', 'schließt das Tor, ohne Knopf'),
    ('Bei den kleinen Karten steht nicht, warum sie das dürfen', 'schritte', 'Klein und 20 Mal ohne Fehler. Läuft allein.', 'Kleines macht der KI-Agent allein.', 'warum sie das dürfen'),
    ('Ein Doppelklick startet zwei Abläufe', 'raus', 'danach.onclick = () => {', 'danach.addEventListener("dblclick", () => { if (schritt === 4) amTor(); }); danach.onclick = () => {', 'Doppelklick auf „Vorschläge prüfen“: danach'),
    ('Ein Doppeltipp überspringt die Auflösung', 'geschichte', 'if (performance.now() - seit < 400) return;', '', 'Doppeltipp'),
    ('Die Auflösung steht schon beim Fall', 'geschichte', 'Von 120 € auf 140 € am Tag', 'Von 120 € auf 140 € am Tag, bisher waren es 80 €', 'verrät nichts'),
    ('Zwei Schritte stehen gleichzeitig da', 'geschichte', 'data-bei="3" hidden>', 'data-bei="2 3" hidden>', 'freigegeben, Schritt 2'),
    ('Der Satz zur Demo steht unter dem Knopf', 'geschichte', '<p class="leise" data-bei="5" hidden>Beim Ausprobieren passiert nichts Echtes.</p>', '', 'dass nichts Echtes passiert'),
    ('Die Rechnung zum Monat ist falsch', 'geschichte', 'Das macht 1.800 Euro', 'Das macht 1.600 Euro', 'nachgerechnet'),
    ('Ein dunkler Punkt zu viel', 'geschichte', 'M5 35h70.5', 'M5 35h80.5', '143 dunkel'),
    ('Der Link sieht aus wie Text', 'geschichte', 'text-decoration-color: currentColor;', 'text-decoration-color: transparent;', 'wie ein Link'),
    ('Am Tor steht eine andere Zahl als beim Fall', 'geschichte', 'Von 120 € auf 140 € am Tag', 'Von 110 € auf 140 € am Tag', 'mit denselben Zahlen'),
    ('Wer ablehnt, liest den Satz für alle', 'geschichte', 'nein.onclick = () => { start.classList.add("nein");', 'nein.onclick = () => {', 'abgelehnt, Schritt 2'),
    ('In Schritt 5 steht wieder eine dünne Zahl', 'geschichte', 'Heute entscheide ich bei derselben App', 'Bisher waren es 99 Karten. Heute entscheide ich bei derselben App', 'Beweis'),
    ('Schritt 4 ist nach einem Reiterwechsel leer', 'geschichte', 'if (schritt === 4) amTor();', '', 'steht Schritt 4 wieder am Anfang'),
    ('Zurücksetzen lässt die Geschichte stehen', 'geschichte', 'start.classList.remove("geht", "nein"); stelle(1);', 'start.classList.remove("geht", "nein");', 'führt auf Schritt 1'),
    ('Der neue Schritt beginnt nicht oben', 'geschichte', 'start.classList.add("geht");\n        window.scrollTo(0, 0);', 'start.classList.add("geht");\n        document.body.style.minHeight = "200vh"; window.scrollTo(0, 60);', 'Schritt 2'),
    ('Die Überschrift bekommt keinen Fokus', 'wege', '.find((e) => e.offsetParent).focus({ preventScroll: true });', ';', 'führen durch die Geschichte'),
    ('Quer bleibt die Startseite unter dem anderen Reiter stehen', 'wege', '#start:not([hidden]):has(.buehne', '#start:has(.buehne', 'anderer Reiter'),
    ('Der Fokusring des Knopfs wird abgeschnitten', 'wege', '#start { --kopf: 88px;', '#start { overflow: hidden; --kopf: 88px;', 'nicht abgeschnitten'),
    ('Über dem weggeblendeten Knopf liegt ein Link', 'stur', '        <button class="btn-primary" id="schritt-weiter"', '        <a data-bei="4" hidden href="mailto:a@example.org" style="display:block; position:relative; z-index:2; height:70px; margin-bottom:-70px">Mail</a>\n        <button class="btn-primary" id="schritt-weiter"', 'nie auf einen Link'),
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
            d = _lauf(ordner, gruppe, "390 ohne Bewegung" if name.startswith("Ohne Bewegung") else "844 quer" if name.startswith("Quer") else "390")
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
