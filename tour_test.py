"""Tour-Test: spielt die Startseite durch. Sie ist die Tour: eine Bühne mit Tor, eine Zeile, ein Knopf.

Läuft mit Playwright (node, require('playwright')) gegen index.html über einen lokalen Server auf einem freien Port.
Größen: 390 (iPhone 13), 1440, 390 mit prefers-reduced-motion, 320 (schmales Handy) und 844 quer.

Die Tour startet erst mit dem Kreis auf dem Tor. Kleines fährt ohne Klick durch, Kundensichtbares braucht einen Klick, Geld Grund
und Klick. Den Knopf unter der Zeile gibt es nur, wenn der Mensch gebraucht wird.

Fest geprüft, je Größe (Laden einmal):
1. Vor dem Start bewegt sich nichts (über 3 Sekunden beobachtet), der Startknopf auf dem Tor ist im Bild und die einzige dunkle Fläche,
   unter der Zeile ist keine Lücke und kein Knopf. Ein Klick auf den Rand der Bühne startet auch.
2. Danach kommen ohne weiteren Klick die drei kleinen Karten durch, ohne Knopf und ohne Lücke, bei 390 jede mindestens eine Sekunde ganz
   zu lesen. Danach bleibt die Bühne bei „Freigeben“ stehen.
3. Das Budget kommt nie ohne eingetragenen Grund durch: „Mit Begründung freigeben“ erscheint erst nach „Grund eintragen“. Dazwischen bleibt
   der Platz offen, der Knopf unsichtbar.
4. Klicks und Enter auf den weggeblendeten Knopf bewirken nichts, an seiner Stelle liegt weder ein Link noch „Demo zurücksetzen“.
5. Zurücksetzen oder Reiterwechsel führen auf den Anfang, von selbst läuft nichts los. Danach und nach einem Doppelklick auf den Startknopf
   gibt es genau einen Ablauf.
6. Wer stur alle 700 ms auf die Stelle des Knopfs tippt, kommt durch, und Bühne, Zeile und Knopf liegen in jedem Bild auf denselben Pixeln.
7. Der Startknopf geht, bevor die Daten da sind, und das Nachladen setzt die Tour nicht zurück. Langsam geladen erscheint „nicht vollständig
   laden“ nie und nichts verschiebt sich. Fehlt eine Datendatei wirklich, steht die Meldung da.
8. Nach jedem „Freigeben“ geht das Tor auf und die Karte fährt durch.
9. Nur mit der Tastatur: Tab erreicht den Startknopf, Enter startet, der Fokus liegt danach auf dem Knopf, der Ring ist nie abgeschnitten.

Dazu jeder Schritt einzeln: Schild, Satz und Knopf, der bereite Knopf ist die einzige dunkle Fläche, sonst gibt es ihn nicht, nichts läuft
über. Jede Zeile der Tour hat höchstens 46 Zeichen und ist bei 390 einzeilig. Schildtext, Licht und Markierung sind im Fehlerbild rot.
Das offene Tor: die Unterkante läuft parallel zum Balken und ragt nur als schmaler Streifen heraus. Das Schild passt mit jedem Text auf den Balken.
Die Durchfahrt, angehalten und zu festen Zeiten gemessen: Großes fährt erst, wenn das Tor offen ist, die Karte liegt vor dem hinteren und
hinter dem vorderen Pfosten und kommt dahinter wieder heraus. Bewegt wird nur transform.
Zahlen und Zeiten auf der Bühne kommen aus den Karten der Demo, die Prozent rechnet der Test selbst nach.
Die Demo bleibt von der Tour unberührt.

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
// [Schild, Satz, Knopf, Titel der Karte]
const KLEINES = ['Defekter Link', 'Tippfehler', 'Alter Bildtext'];
const GRUND = 'Budget war oft schon um 15 Uhr leer.';
// Knopf null: es gibt keinen Knopf. Titel null: keine Karte.
const START = ['Tour starten', 'So läuft das, in einer halben Minute.', null, null];
const KLEIN_SATZ = 'Kleinigkeiten macht der KI-Agent allein.', DREI = 'Drei erledigt, ohne dich.', ZURUECK = 'Zurück an den Agenten.';
const ZEITEN = ['Wartet auf dich', 'Das sehen Kunden. Also fragt er dich.', 'Freigeben', 'Öffnungszeiten'];
const FEHLER = ['Fehler gefunden', 'Er sagt 40 Euro. Im Konto stehen 80.', null, 'Budget auf 140 €, Agent sagt: bisher 40 €'];
const GRUNDLOS = ['Wartet auf dich', 'Geld geht nur mit einem Grund raus.', 'Grund eintragen', 'Budget auf 140 €, Agent sagt: bisher 80 €'];
const BEGRUENDET = ['Wartet auf dich', GRUND, 'Mit Begründung freigeben', 'Budget auf 140 €, Agent sagt: bisher 80 €'];
const SCHLUSS = ['Freigabe', 'Ohne dein Ja geht nichts Wichtiges raus.', 'Selbst ausprobieren', null];
const SAETZE = [START[1], KLEIN_SATZ, DREI, ZEITEN[1], 'Der Agent will mehr Geld für Werbung.', FEHLER[1], ZURUECK, 'Der Agent hat nachgebessert.', GRUNDLOS[1], GRUND, SCHLUSS[1]];
const SCHILDER = ['Tour starten', 'Läuft allein', 'Wartet auf dich', 'Freigegeben', 'Wird geprüft', 'Fehler gefunden', 'Wird geprüft', 'Wartet auf dich', 'Freigegeben', 'Freigabe'];
const KNOEPFE = ['Freigeben', 'Grund eintragen', 'Mit Begründung freigeben', 'Selbst ausprobieren'];
const TITEL = [...KLEINES, 'Öffnungszeiten', FEHLER[3], GRUNDLOS[3]];
// Läuft in der Seite: misst die Bühne
const HELFER = () => {
  window.T = {
    el: (id) => document.getElementById(id),
    titel() { const k = T.el('karte'), b = k.querySelector('b'), a = [...k.querySelectorAll('small')].find((x) => x.textContent.startsWith('Agent sagt')); return !b || T.el('fahrt').hidden ? '' : b.textContent + (a ? ', ' + a.textContent : ''); },
    opak: () => Number(getComputedStyle(T.el('start-knopf')).opacity),
    platz: () => T.el('start-tat').getBoundingClientRect().height,
    zeilen() { const z = T.el('start-zeile'), g = document.createRange(); g.selectNodeContents(z); return Math.round(g.getBoundingClientRect().height / parseFloat(getComputedStyle(z).lineHeight)); },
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
    roh: () => [T.el('schild').textContent, T.el('start-zeile').textContent, T.el('start-knopf').hasAttribute('aria-disabled'), T.el('start-los').hidden, T.el('start-tat').classList.contains('da'), T.el('fahrt').hidden, T.el('buehne').className, T.el('tuer').style.transform, T.el('fahrt').style.transform, ['tuer', 'fahrt'].map((i) => T.el(i).getAnimations().length)].join('#'),
    // Schreibt jedes gezeichnete Bild mit, bis ende() gerufen wird
    spur() {
      const s = (window.S = []), sieh = () => { if (window.S !== s) return; const m = T.messe(), k = T.el('start-knopf'), z = T.el('start-zeile'), r = T.rot(), g = z.firstElementChild;
        s.push({ ...m, t: performance.now(), platz: T.platz(), opak: T.opak(), an: document.getAnimations().filter((a) => !(a instanceof CSSTransition) && a.playState === 'running').length, zeilen: T.zeilen(), schild: T.el('schild').textContent, satz: z.textContent, knopf: k.textContent, bereit: !k.hasAttribute('aria-disabled'), titel: T.titel(), rot: r.licht || r.marke, feld: z.classList.contains('feld'), grund_ganz: Boolean(g) && g.getAnimations().length === 0, felder: T.felder() });
        requestAnimationFrame(sieh); }; sieh();
    },
    ende() { const s = window.S; window.S = null; return s; },
    // Wartet, bis alle CSS-Übergänge auf der Startseite fertig sind. Ohne das ist die Sichtbarkeit von Knopf manchmal noch die alte.
    async nachgezogen() { const t0 = performance.now(); do { await new Promise(requestAnimationFrame); } while (performance.now() - t0 < 600 && document.getAnimations().some((a) => a instanceof CSSTransition)); await new Promise(requestAnimationFrame); },
    leer: () => T.el('start-knopf').hasAttribute('aria-disabled') && T.opak() === 0, // nicht bereit: durchsichtig
    zu: () => T.leer() && T.platz() < 3, // und auch der Platz ist weg
    messe() {
      const r = (e) => e.getBoundingClientRect(), k = r(T.el('karte')), b = r(T.el('buehne')), [front, seite] = ['nv', 'ns'].map((n) => r(document.querySelector(`#buehne [fill="url(#tor-${n})"]`)));
      const hinten = r(document.querySelector('#buehne [fill="url(#tor-fv)"]'));
      const vorn = { left: front.left, right: seite.right }, mitte = (a, c) => { const l = Math.max(a.left, c.left), z = Math.min(a.right, c.right, innerWidth); return z - l > 4 ? (l + z) / 2 : null; };
      // Was liegt dort obenauf? Die leere Fläche einer SVG zählt nicht, nur was gezeichnet ist.
      const oben = (x) => { if (x === null) return null; const e = document.elementsFromPoint(x, k.top + k.height / 2).find((n) => n.tagName !== 'svg'); return T.el('karte').contains(e) ? 'karte' : e && e.ownerSVGElement === T.el('buehne').querySelector(':scope > svg:last-of-type') ? 'pfosten' : 'sonst'; };
      return { links: k.left, rechts: k.right, breite: k.width, ...T.tor(), vorn, oeffnung: { left: hinten.left, right: front.left }, rand: b.right, anfang: b.left, am_vorderen: oben(mitte(k, vorn)), am_hinteren: oben(mitte(k, hinten)) };
    },
    async animation(el) { for (let i = 0; i < 240; i++) { const a = el.getAnimations().find((x) => !(x instanceof CSSTransition)); if (a) return a; await new Promise(requestAnimationFrame); } throw new Error('keine Fahrt an ' + el.id); },
    felder: () => [...new Set(document.getAnimations().filter((a) => a.effect.target.id !== 'start-tat' /* der Platz des Knopfs, nicht die Bühne */).flatMap((a) => a.effect.getKeyframes().flatMap((f) => Object.keys(f))))].filter((f) => !['offset', 'computedOffset', 'easing', 'composite'].includes(f)).sort().join(),
    bild() {
      const k = T.el('start-knopf'), aus = k.hasAttribute('aria-disabled');
      return ['schild', 'start-zeile'].map((i) => { const e = T.el(i); return e.textContent + getComputedStyle(e).visibility; })
        .concat(aus, aus ? '' : k.textContent, T.opak(), Math.round(T.platz()), T.el('start-los').hidden, T.el('buehne').className, T.el('fahrt').hidden ? '' : T.el('karte').outerHTML, getComputedStyle(T.el('fahrt')).transform, T.verschub(T.el('tuer'))).join('#');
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
      const demo = () => p.evaluate(() => T.demo()), bereit = (k) => p.waitForFunction((k) => !T.el('start-knopf').hasAttribute('aria-disabled') && T.el('start-knopf').textContent === k, k, { timeout: 20000 });
      await p.reload(); await p.waitForTimeout(400);
      const anfang = await p.evaluate(() => T.bild());
      // Eine eigene Entscheidung von vorher muss alles überstehen
      await p.click('.tab[data-tab="offen"]'); await p.click('#q-geo-faq-bergwerk'); await p.waitForTimeout(1100); /* Doppelklick-Schutz */ await p.click('#approve-geo-faq-bergwerk'); await p.waitForTimeout(200); await p.click('.tab[data-tab="uebersicht"]');
      const eigen = await demo(); pruefe('eigene Entscheidung steht', eigen.includes('"erledigteIds":["geo-faq-bergwerk"]'), eigen.slice(0, 120));
      // Zurück auf den Anfang: dort steht alles still. Nach dem Start läuft genau ein Ablauf bis „Freigeben“.
      const neustart = async (was, weg, { doppelt = false, bleibt = true } = {}) => {
        if (weg) await weg();
        await p.evaluate(() => T.nachgezogen());
        const erst = await p.evaluate(() => T.bild()), stand = await demo();
        await p.waitForTimeout(3500); // länger als jede Pause im Ablauf, ein alter Ablauf meldet sich bis dahin
        const spaeter = await p.evaluate(() => T.bild()), laeuft = await p.evaluate(() => document.getAnimations().filter((a) => a.playState === 'running').length);
        pruefe(was + ': zurück am Anfang, nichts fährt von selbst', erst === anfang && spaeter === anfang && laeuft === 0 && (!bleibt || stand === eigen), JSON.stringify([erst === anfang, spaeter === anfang, laeuft, spaeter.slice(0, 160)]));
        if (doppelt) await p.dblclick('#start-los'); else await p.click('#start-los');
        const r = await p.evaluate(async () => {
          const titel = [], saetze = []; let meiste = 0, t0 = performance.now(), da = 0;
          const neu = (l, w) => { if (w && l.at(-1) !== w) l.push(w); };
          while (performance.now() - t0 < 25000 && !(da && performance.now() - da > 2500)) {
            neu(titel, T.titel()); neu(saetze, T.el('start-zeile').textContent);
            meiste = Math.max(meiste, ...['tuer', 'fahrt'].map((i) => T.el(i).getAnimations().length));
            if (!da && T.el('start-knopf').textContent === 'Freigeben' && !T.el('start-knopf').hasAttribute('aria-disabled')) da = performance.now();
            await new Promise(requestAnimationFrame);
          }
          return { titel, saetze: saetze.filter((s) => s !== 'So läuft das, in einer halben Minute.'), meiste, offen: T.tor().offen, los: T.el('start-los').hidden, demo: T.demo() };
        });
        pruefe(was + ': danach ein einziger Ablauf', r.los && JSON.stringify(r.titel) === JSON.stringify([...KLEINES, 'Öffnungszeiten']) && JSON.stringify(r.saetze) === JSON.stringify([KLEIN_SATZ, DREI, ZEITEN[1]]) && r.meiste <= 1 && Math.abs(r.offen) < 0.005 && r.demo === stand, JSON.stringify([r.los, r.titel, r.saetze, r.meiste, r.offen]));
      };
      return { demo, bereit, anfang, eigen, neustart };
  };
  const gruppen = {
    // ---------- Jeder Schritt einzeln, mit gemessener Fahrt ----------
    async schritte(p, pruefe, name) {
      const ruhig = name.includes('ohne Bewegung'), breite = p.viewportSize().width;
      // Dunkle Flächen, gezählt am fertigen Bild: Kacheln von 10 mal 10 Pixeln, die ganz dunkel sind. Schrift ist dafür zu dünn.
      const dunkel = async () => {
        const png = (await p.screenshot({ scale: 'css' })).toString('base64');
        return p.evaluate(async (png) => {
          const img = await createImageBitmap(new Blob([Uint8Array.from(atob(png), (c) => c.charCodeAt(0))])), c = Object.assign(document.createElement('canvas'), { width: img.width, height: img.height }).getContext('2d'); c.drawImage(img, 0, 0);
          const s = T.el('start').getBoundingClientRect(), q = T.el('start-knopf').getBoundingClientRect(), o = document.querySelector('#start-los svg').getBoundingClientRect(), r = { knopf: 0, los: 0, sonst: 0 };
          const in_ = (e, x, y) => x >= e.left - 1 && x + 10 <= e.right + 1 && y >= e.top - 1 && y + 10 <= e.bottom + 1;
          for (let y = Math.max(0, Math.ceil(s.top)); y + 10 <= Math.min(s.bottom, img.height); y += 5) for (let x = 0; x + 10 <= img.width; x += 5) {
            const d = c.getImageData(x, y, 10, 10).data; let voll = true;
            for (let i = 0; voll && i < d.length; i += 4) voll = 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2] < 100;
            if (voll) r[in_(o, x, y) && !T.el('start-los').hidden ? 'los' : in_(q, x, y) && T.platz() >= 3 ? 'knopf' : 'sonst'] += 1;
          }
          return r;
        }, png);
      };
      // Ein Bild. Mit Knopf: er ist bereit und die einzige dunkle Fläche. Ohne: kein Knopf, keine Lücke. Am Start ist nur der Kreis dunkel.
      const bild = async (was, [schild, satz, knopf, titel]) => {
        await p.waitForTimeout(450); // Knopf und Platz sind fertig
        const r = await p.evaluate(() => {
          const s = T.el('start'), k = T.el('karte'), kn = T.el('start-knopf'), bu = T.el('buehne').getBoundingClientRect(), kr = k.getBoundingClientRect();
          const weite = (e) => { const g = document.createRange(); g.selectNodeContents(e); return g.getBoundingClientRect(); };
          const sichtbar = [...s.querySelectorAll('button')].filter((e) => T.sicht(e) && (e !== kn || T.platz() >= 3)).map((e) => e.id).join();
          const unten = (sichtbar === 'start-knopf' ? kn : T.el('start-zeile')).getBoundingClientRect().bottom, kreis = document.querySelector('#start-los svg').getBoundingClientRect(), reiter = document.querySelector('.tabs').getBoundingClientRect().bottom;
          return { schild: T.el('schild').textContent, auf_balken: T.schild(), satz: T.el('start-zeile').textContent, knopf: kn.textContent, bereit: !kn.hasAttribute('aria-disabled'), zu: T.zu(), platz: T.platz(), titel: T.titel(), karte_da: T.sicht(k) && kr.left < bu.right - 1 && kr.right > bu.left,
            sichtbar, kreis_im_bild: T.el('start-los').hidden || (kreis.width >= 44 && kreis.top >= reiter && kreis.bottom <= innerHeight && kreis.left >= 0 && kreis.right <= innerWidth),
            passt: unten <= innerHeight && bu.top >= reiter - 1, quer: document.documentElement.scrollWidth > innerWidth,
            ueber: T.el('fahrt').hidden ? [] : [...k.children].filter((e) => weite(e).right > kr.right - 2 || weite(e).left < kr.left).map((e) => e.textContent),
            im_bild: kr.left >= 0 && kr.right <= innerWidth, tor_zu: Math.abs(T.tor().offen) < 0.005, ruhe: document.getAnimations().filter((a) => a.playState === 'running').length === 0, schriftgrad: Number(T.el('schild').getAttribute('font-size')) / 1000 * bu.width, klein: Math.min(99, ...[...k.querySelectorAll('*')].map((e) => parseFloat(getComputedStyle(e).fontSize))),
            zeilen: T.zeilen(), h1: document.querySelectorAll('h1').length, fremd: s.querySelectorAll('img, canvas, video, [role=dialog]').length };
        });
        r.dunkel = await dunkel();
        const schlecht = []; const soll = (ok, w) => { if (!ok) schlecht.push(w); };
        const start = schild === START[0];
        soll(r.schild === schild && r.satz === satz && r.bereit === Boolean(knopf) && (!knopf || r.knopf === knopf), 'steht da: ' + [r.schild, r.satz, r.knopf, r.bereit]); soll(r.auf_balken, 'Schild passt nicht auf den Balken'); soll(titel ? r.titel === titel && r.karte_da && r.im_bild : !r.karte_da, 'Karte ' + r.titel + ' ' + r.karte_da + r.im_bild);
        soll(r.sichtbar === (knopf ? 'start-knopf' : start ? 'start-los' : ''), 'Knöpfe ' + r.sichtbar); soll(knopf || r.zu, 'Knopf oder Lücke unter der Zeile, Platz ' + r.platz); soll(r.kreis_im_bild, 'Startknopf nicht im Bild');
        soll(knopf ? r.dunkel.knopf > 20 && !r.dunkel.sonst && !r.dunkel.los : start ? r.dunkel.los > 8 && !r.dunkel.sonst && !r.dunkel.knopf : !r.dunkel.los && !r.dunkel.sonst && !r.dunkel.knopf, 'dunkle Flächen ' + JSON.stringify(r.dunkel));
        soll(r.passt, 'nicht alles im Bild'); soll(!r.quer, 'rollt quer'); soll(!r.ueber.length, 'läuft über: ' + r.ueber); soll(r.tor_zu, 'Tor steht offen'); soll(r.ruhe, 'etwas bewegt sich noch');
        soll(r.schriftgrad >= (breite < 360 ? 10.8 : 13), 'Schild ' + r.schriftgrad); soll(r.klein >= (breite < 360 ? 9.9 : 12), 'kleinste Schrift ' + r.klein); soll(r.zeilen <= (breite < 360 ? 2 : 1), 'Satz über ' + r.zeilen + ' Zeilen');
        soll(!/[·–—]|HMAC|SHA|Hash|Token|Regel|Stufe/.test(r.schild + r.satz + r.knopf + (titel || '')) && r.satz.length <= 46, 'Wortwahl'); soll(r.h1 === 1 && !r.fremd, 'fremdes Element');
        pruefe('Bild ' + was, !schlecht.length, schlecht.join(', '));
      };
      const bereit = (knopf) => p.waitForFunction((k) => !T.el('start-knopf').hasAttribute('aria-disabled') && T.el('start-knopf').textContent === k, knopf, { timeout: 20000 });
      // Angehalten, dreimal dorthin, wo der weggeblendete Knopf ist oder gleich kommt, dazu Enter: nichts ändert sich, dort liegt nichts anderes
      const blassTippen = async (wo) => {
        await p.evaluate(() => T.halt());
        const stand = () => p.evaluate(() => T.bild() + '#' + T.el('start-knopf').textContent + '#' + location.href + '#' + T.demo() + '#' + document.getAnimations().filter((a) => !(a instanceof CSSTransition)).length);
        const vorher = await stand(), q = await p.locator('#start-knopf').boundingBox(), x = q.x + q.width / 2, y = q.y + q.height / 2;
        const trifft = await p.evaluate(([x, y]) => { const e = document.elementFromPoint(x, y), z = e && e.closest('a, button'); return z && z.id !== 'start-knopf' ? z.id || z.href : ''; }, [x, y]);
        for (let i = 0; i < 3; i++) await p.mouse.click(x, y);
        await p.evaluate(() => T.el('start-knopf').focus({ preventScroll: true })); await p.keyboard.press('Enter');
        await p.waitForTimeout(150); const nachher = await stand();
        pruefe('Klick auf den inaktiven Knopf bewirkt nichts: ' + wo, vorher === nachher && !trifft, trifft + ' ' + nachher.slice(0, 200));
      };
      // Wo der Mensch nicht gebraucht wird: spätestens nach einer halben Sekunde ist der Knopf weg und der Platz zu
      const luecken = (spur) => { let seit = null; return spur.filter((x) => { if (x.bereit) { seit = null; return false; } if (seit === null) seit = x.t; return x.t - seit > 500 && (x.platz >= 3 || x.opak > 0); }); };
      const torPruefen = (was, o) => pruefe('Offenes Tor, ' + was + ': Unterkante parallel zum Balken, nur ein schmaler Streifen', Boolean(o) && o.neigung <= 0.02 && o.streifen.every((s) => s > 3 && s < 30) && o.daneben < 2.5, JSON.stringify(o && [o.neigung, o.streifen, o.daneben]));
      // Eine Fahrt nach einem „Freigeben“, angehalten und zu festen Zeiten gemessen: die Karte steht am Tor und wartet, bis es offen ist.
      const fahrt = async (was) => {
        const m = await p.evaluate(async (ruhig) => {
          const [tuer, fahrt, knopf] = ['tuer', 'fahrt', 'start-knopf'].map(T.el), vorher = T.messe(); knopf.click();
          if (ruhig) { await new Promise((r) => setTimeout(r, 500)); const steht = T.messe(), an = [tuer, fahrt].flatMap((e) => e.getAnimations()).length; return { vorher, steht, an, blass: T.zu(), blau: T.el('buehne').className, schild: T.el('schild').textContent }; }
          const t = await T.animation(tuer), dauer = t.effect.getTiming().duration, faehrt_mit = fahrt.getAnimations().length; t.pause();
          t.currentTime = 0; const zu = T.messe(); t.currentTime = dauer / 2; const halb = T.messe();
          const felder = T.felder(); t.finish();
          const f = await T.animation(fahrt); f.pause(); const d = f.effect.getTiming().duration, werte = [];
          for (let i = 0; i <= 20; i++) { f.currentTime = d * i / 20 - (i === 20 ? 0.01 : 0); werte.push(T.messe()); }
          await new Promise((r) => setTimeout(r, 450)); // der Knopf ist weg und der Platz zu
          const blass = T.zu(), blau = T.el('buehne').className, schild = T.el('schild').textContent; f.finish();
          return { vorher, zu, halb, faehrt_mit, felder, werte, blass, blau, schild };
        }, ruhig);
        const w = ruhig ? [m.steht] : m.werte, vp = w[0].vorn, schlecht = []; const soll = (ok, x) => { if (!ok) schlecht.push(x); };
        soll(Math.abs(m.vorher.offen) < 0.005, 'Tor war schon offen'); soll(m.blass, 'Knopf oder Lücke steht noch da'); soll(m.blau === 'buehne an', 'Licht ' + m.blau);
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
      const quelle = await p.evaluate(() => { const k = (id) => baseData.freigabe_karten.find((x) => x.id === id); return { budget: k('ads-budget-alpenblick'), faq: k('geo-faq-bergwerk') }; });
      const zahl = (t) => /"daily_budget_eur": (\d+)/.exec(t)[1], vor = zahl(quelle.budget.diff.entfernt[0]), nach = zahl(quelle.budget.diff.hinzugefuegt[0]);
      const karte = () => p.evaluate(() => { const k = T.el('karte'), m = k.querySelector('mark'); return { text: k.innerText.replace(/\s+/g, ' '), marke: m && m.textContent, licht: T.el('buehne').className }; });

      // Vor dem Start: über 3 Sekunden bewegt sich nichts
      await p.reload(); await p.waitForTimeout(100);
      const s0 = await p.evaluate(() => { T.spur(); return T.bild(); });
      await p.waitForTimeout(3000);
      const still = await p.evaluate(() => T.ende()), s1 = await p.evaluate(() => T.bild());
      const ruht = (x) => x.schild === START[0] && x.satz === START[1] && !x.bereit && x.opak === 0 && x.platz < 3 && x.an === 0 && x.titel === '' && Math.abs(x.offen) < 0.005;
      pruefe('vor dem Start bewegt sich nichts, kein Knopf und keine Lücke unter der Zeile', s0 === s1 && still.length > 30 && still.every(ruht) && await p.evaluate(() => !T.el('start-los').hidden && T.el('fahrt').hidden), JSON.stringify([s0 === s1, still.length, still.find((x) => !ruht(x))]).slice(0, 300));
      await bild('Start', START);
      const passt = await p.evaluate((texte) => texte.filter((t) => !T.schild(t)), [...new Set(SCHILDER)]);
      pruefe('Schild passt mit jedem Text auf den Balken', !passt.length, 'passt nicht: ' + passt);
      await blassTippen('am Start');

      // Der Start geht von der ganzen Bühne aus, geklickt wird am Rand. Ab hier klickt niemand mehr, jedes Bild wird mitgeschrieben.
      const rand = await p.evaluate(() => {
        const r = T.el('buehne').getBoundingClientRect(), l = Math.max(r.left, 0) + 8, re = Math.min(r.right, innerWidth) - 8;
        const punkte = [[l, r.top + 8], [re, r.top + 8], [l, r.bottom - 8], [re, r.bottom - 8]];
        return { punkte, daneben: punkte.filter(([x, y]) => { const e = document.elementFromPoint(x, y); return !e || !e.closest('#start-los'); }).length };
      });
      await p.evaluate(() => T.spur()); await p.mouse.click(...rand.punkte[0]); await p.waitForTimeout(100);
      const los = await p.evaluate(() => T.el('start-los').hidden);
      pruefe('ein Klick auf den Rand der Bühne startet auch', !rand.daneben && los, JSON.stringify([rand, los]));
      if (!los) throw new Error('die Tour startet nicht');

      // Stufe 1
      await bereit('Freigeben');
      const klein = await p.evaluate(() => T.ende()), alles = [...klein];
      const lauf = klein.filter((x) => x.schild === 'Läuft allein'), namen = [...new Set(lauf.map((x) => x.titel).filter(Boolean))];
      const durch = KLEINES.filter((n) => lauf.some((x) => x.titel === n && x.offen > 0.9 && x.links < (ruhig ? x.vorn.right : x.vorn.left) - 2 && x.rechts > x.vorn.right + 2 && x.am_vorderen === 'pfosten'));
      const stetig = ruhig || KLEINES.every((n) => { const w = lauf.filter((x) => x.titel === n); return w.length > 10 && w.every((x, i) => !i || x.links >= w[i - 1].links - 0.01); });
      const felder = [...new Set(lauf.flatMap((x) => x.felder.split(',')))].filter(Boolean);
      const mitKnopf = klein.slice(0, klein.findIndex((x) => x.bereit)).filter((x) => x.platz >= 3 || x.opak > 0);
      pruefe('ohne jeden Klick fahren die drei kleinen Karten durch, ohne Knopf und ohne Lücke', JSON.stringify(namen) === JSON.stringify(KLEINES) && durch.length === 3 && stetig && lauf.every((x) => !x.bereit && x.am_vorderen !== 'karte' && (!x.titel || x.am_vorderen !== 'pfosten' || x.offen > 0.9)) && !mitKnopf.length && felder.every((f) => ['transform', 'opacity', 'backgroundColor', 'color'].includes(f)), JSON.stringify([namen, durch, stetig, felder, mitKnopf.length, lauf.filter((x) => x.bereit || x.am_vorderen === 'karte' || (x.titel && x.am_vorderen === 'pfosten' && x.offen <= 0.9)).slice(0, 2).map((x) => [x.satz, x.titel, x.bereit, x.am_vorderen, x.offen, x.links, x.rechts])]));
      if (name === '390') { // so lange ist jede kleine Karte ganz zu sehen, links vom vorderen Pfosten
        const zeiten = KLEINES.map((n) => { const w = lauf.filter((x) => x.titel === n && x.links >= 0 && x.rechts <= x.vorn.left); return w.length ? Math.round(w.at(-1).t - w[0].t) : 0; });
        pruefe('jede kleine Karte steht lange genug zu lesen da (1000 ms)', zeiten.every((z) => z >= 1000), JSON.stringify(zeiten));
      }
      const drei = lauf.filter((x) => x.satz === DREI);
      pruefe('nach den drei Karten: „Drei erledigt, ohne dich.“, und das Tor schließt', drei.length > 10 && drei.every((x) => !x.titel && x.platz < 3) && (ruhig || drei[0].offen > 0.9) && Math.abs(drei.at(-1).offen) < 0.005, JSON.stringify([drei.length, drei[0] && drei[0].offen, drei.length && drei.at(-1).offen]));
      torPruefen('von selbst', lauf.reduce((a, x) => (!a || x.offen > a.offen ? x : a), null));

      // Stufe 2
      await bild('Öffnungszeiten', ZEITEN); const z = await karte();
      pruefe('Öffnungszeiten: Zeiten aus der Demo-Karte, die das Gate als Stufe 2 führt', z.text.includes('Website') && z.text.includes('08 bis 19 Uhr') && quelle.faq.risiko.stufe === 2 && quelle.faq.diff.hinzugefuegt.join(' ').includes('08:00 bis 19:00'), z.text);
      const steht = await p.evaluate(() => T.bild()); await p.waitForTimeout(6000);
      pruefe('ohne Klick bleibt die Bühne bei Freigeben stehen', await p.evaluate(() => T.bild()) === steht && await p.evaluate(() => document.getAnimations().filter((a) => a.playState === 'running').length === 0), (await p.evaluate(() => T.bild())).slice(0, 200));
      // Gedrückt: der Knopf wird sofort kleiner und dann blasser
      const druck = await p.evaluate(() => [getComputedStyle(T.el('start-knopf')).webkitTapHighlightColor]);
      const q = await p.locator('#start-knopf').boundingBox(); await p.mouse.move(q.x + q.width / 2, q.y + q.height / 2); await p.mouse.down(); await p.waitForTimeout(60);
      druck.push(await p.evaluate(() => new DOMMatrix(getComputedStyle(T.el('start-knopf')).transform).a)); await p.waitForTimeout(240);
      druck.push(await p.evaluate(() => T.opak())); await p.mouse.move(2, 2); await p.mouse.up();
      pruefe('gedrückt sieht man am Knopf, kein graues Rechteck', druck[0] === 'rgba(0, 0, 0, 0)' && druck[1] < 0.99 && druck[2] < 0.8, JSON.stringify(druck));
      await p.evaluate(() => T.spur());
      await fahrt('Öffnungszeiten');
      // Stufe 3: erst prüft die Maschine
      await p.waitForFunction(() => T.el('schild').textContent === 'Fehler gefunden', null, { timeout: 15000 }); await p.waitForTimeout(400);
      await blassTippen('im Fehlerbild');
      await bild('Fehler', FEHLER); const s = await karte(), rot = await p.evaluate(() => T.rot());
      pruefe('Fehlerbild: Schildtext, Licht und Markierung sind rot, bevor der Knopf bereit ist', rot.schild && rot.licht && rot.marke, JSON.stringify(rot));
      pruefe('Fehler: die falsche Zahl ist markiert, das Budget aus der Demo-Karte steht daneben', quelle.budget.risiko.stufe === 3 && s.marke === 'bisher 40 €' && vor !== '40' && s.text.includes(`Budget auf ${nach} €`) && s.text.endsWith(`Im Konto: ${vor} €`) && FEHLER[1].endsWith(`Im Konto stehen ${vor}.`), JSON.stringify([s, nach, vor]));
      await p.evaluate(() => T.weiter()); await bereit('Grund eintragen');
      const sp = await p.evaluate(() => T.ende()); alles.push(...sp);
      const offenes = luecken(sp);
      pruefe('nach dem Freigeben und beim Prüfen gibt es keinen Knopf und keine Lücke', !offenes.length, JSON.stringify(offenes.slice(0, 2).map((x) => [x.satz, x.platz, x.opak])));
      const abFehler = sp.slice(sp.findIndex((x) => x.schild === 'Fehler gefunden')), frei = abFehler.filter((x) => x.bereit);
      const alt = abFehler.filter((x) => x.titel === FEHLER[3]), letzte = alt[alt.length - 1];
      const zur = abFehler.filter((x) => x.satz === ZURUECK);
      pruefe('beim Zurückfahren steht „Zurück an den Agenten.“', zur.length > 10 && zur.every((x) => x.schild === 'Wird geprüft' && !x.bereit) && (ruhig || zur.some((x) => x.breite > zur[0].breite + 5)), JSON.stringify([zur.length, zur[0] && [zur[0].schild, zur[0].breite]]));
      pruefe('Zurück an den Agenten von selbst: das Tor bleibt zu, die Karte wechselt außerhalb der Bühne', abFehler.every((x) => Math.abs(x.offen) < 0.005) && abFehler[0].schild === 'Fehler gefunden' && frei.length > 0 && frei.every((x) => x.knopf === 'Grund eintragen' && !x.rot && x.titel === GRUNDLOS[3]) && (ruhig || letzte.rechts <= letzte.anfang + 1), JSON.stringify([letzte && [letzte.rechts, letzte.anfang], frei[0] && frei[0].knopf]));
      // (b): nie ohne Grund
      await bild('Grund fehlt', GRUNDLOS); const n = await karte();
      pruefe('neue Fassung: richtige Zahl wie im Konto, der Grund kommt aus der Demo-Karte', n.text.includes(`Budget auf ${nach} €`) && n.text.includes(`Agent sagt: bisher ${vor} €`) && n.text.includes(`Im Konto: ${vor} €, stimmt`) && quelle.budget.was_getan.includes('bereits um 15 Uhr') && GRUND.includes('um 15 Uhr') && !n.marke && n.licht.trim() === 'buehne', JSON.stringify(n));
      const ohne = await p.evaluate(() => T.bild()); await p.waitForTimeout(3000);
      const vorKlick = await p.evaluate(() => T.bild()) === ohne;
      await p.evaluate(() => T.spur()); await p.click('#start-knopf');
      // Ohne Bewegung steht der Grund sofort da, dann gibt es keinen weggeblendeten Knopf zum Antippen
      if (ruhig) pruefe('Klick auf den inaktiven Knopf bewirkt nichts: beim Schreiben des Grundes', true);
      else { await p.waitForTimeout(350); /* der Knopf ist ausgeblendet */ await blassTippen('beim Schreiben des Grundes'); await p.evaluate(() => T.weiter()); }
      await bereit('Mit Begründung freigeben');
      const tippt = await p.evaluate(() => T.ende()), mit = tippt.filter((x) => x.bereit && x.knopf === 'Mit Begründung freigeben'); alles.push(...tippt);
      let seit = null; const falsch = tippt.filter((x) => { if (x.bereit) { seit = null; return x.platz < 40; } if (seit === null) seit = x.t; return x.platz < 40 || (x.t - seit > 300 && x.opak > 0); });
      pruefe('zwischen „Grund eintragen“ und „Mit Begründung freigeben“ bleibt der Platz offen, der Knopf unsichtbar', !falsch.length && (ruhig || tippt.some((x) => !x.bereit && x.opak === 0)), JSON.stringify(falsch.slice(0, 2).map((x) => [x.bereit, x.platz, x.opak])));
      pruefe('das Budget kommt nie ohne Grund durch: erst steht der Grund in der Zeile, dann „Mit Begründung freigeben“', vorKlick && sp.every((x) => x.knopf !== 'Mit Begründung freigeben') && tippt.every((x) => Math.abs(x.offen) < 0.005) && mit.length > 0 && mit.every((x) => x.satz === GRUND && x.feld && x.grund_ganz) && (ruhig || tippt.some((x) => !x.bereit && x.satz === GRUND && !x.grund_ganz)), JSON.stringify([vorKlick, mit[0] && [mit[0].satz, mit[0].feld, mit[0].grund_ganz]]));
      await bild('Grund steht da', BEGRUENDET);
      pruefe('der Grund steht wie in einem Feld', await p.evaluate(() => { const c = getComputedStyle(T.el('start-zeile'), '::before'); return T.el('start-zeile').classList.contains('feld') && parseFloat(c.borderTopWidth) >= 1; }), '');
      await fahrt('Budget'); await bereit('Selbst ausprobieren');
      await bild('Schluss', SCHLUSS);
      const grenze = breite < 360 ? 2 : 1, lang = alles.filter((x) => x.satz.length > 46 || x.zeilen > grenze || /[·–—]/.test(x.satz + x.schild));
      pruefe('jede Zeile der Tour: höchstens 46 Zeichen, bei 390 einzeilig, ohne Striche', alles.some((x) => x.satz === DREI) && alles.some((x) => x.satz === ZURUECK) && !lang.length, JSON.stringify(lang.slice(0, 2).map((x) => [x.satz, x.zeilen])));
      await p.click('#start-knopf'); await p.waitForTimeout(200);
      pruefe('der letzte Knopf führt zu den Offenen Freigaben', await p.isVisible('#view-container article.card') && !(await p.isVisible('#start')) && await p.evaluate(() => activeTab === 'offen' && scrollY === 0), '');
    },

    // ---------- Stur tippen, alle 700 ms dieselbe Stelle ----------
    async stur(p, pruefe) {
      await p.reload(); await p.waitForSelector('#start-los'); await p.waitForTimeout(300);
      const vorher = await p.evaluate(() => T.demo());
      const stelle = await p.evaluate(() => { const r = T.el('start-knopf').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; });
      await p.evaluate(() => {
        window.lagen = {}; window.freigaben = []; window.tabu = 0; window.fehlerMitKnopf = 0;
        document.addEventListener('click', (e) => { if (e.target.closest('#start a, footer a, #reset-btn')) { window.tabu += 1; e.preventDefault(); e.stopPropagation(); } }, true);
        window.folge = { saetze: [], schilder: [], knoepfe: [], titel: [], mitOhneGrund: 0, fehlerFrei: 0, fehler: [] };
        const F = window.folge, neu = (liste, w) => { if (liste.at(-1) !== w) { liste.push(w); return true; } return false; };
        const lies = () => { const z = T.el('start-zeile').textContent, k = T.el('start-knopf').textContent, s = T.el('schild').textContent; neu(F.saetze, z); neu(F.schilder, s); neu(F.knoepfe, k); if (T.titel()) neu(F.titel, T.titel());
          const frei = !T.el('start-knopf').hasAttribute('aria-disabled'); if (frei && k === 'Mit Begründung freigeben' && z !== 'Budget war oft schon um 15 Uhr leer.') F.mitOhneGrund += 1;
          if (s === 'Fehler gefunden') { if (frei) F.fehlerFrei += 1; if (!F.fehler[0]) F.fehler[0] = performance.now(); } else if (F.fehler[0] && !F.fehler[1]) F.fehler[1] = performance.now(); };
        lies(); new MutationObserver(lies).observe(T.el('start'), { subtree: true, childList: true, characterData: true, attributes: true });
        let zuletzt = '';
        const sieh = () => { if (T.el('start').hidden) return; for (const s of ['#start h1', '#buehne', '#start-zeile', '#start-knopf']) { // Beim Drücken wird der Knopf gewollt um 3 Prozent kleiner. Das rechnet sich heraus, ein verschobener oder anders großer Knopf nicht.
            const e = document.querySelector(s), r = e.getBoundingClientRect(), g = s === '#start-knopf' ? new DOMMatrix(getComputedStyle(e).transform).a : 1, b = r.width / g, h = r.height / g;
            (window.lagen[s] = window.lagen[s] || new Set()).add([r.x + (r.width - b) / 2, r.y + (r.height - h) / 2, b, h].map((v) => v.toFixed(1)).join('/')); }
          // Je Freigabe: wie weit ging das Tor auf, und kam die Karte hinter den vorderen Pfosten?
          const sch = T.el('schild').textContent; if (sch === 'Freigegeben') { if (zuletzt !== sch) window.freigaben.push({ offen: 0, durch: false }); const m = T.messe(), f = window.freigaben.at(-1); f.offen = Math.max(f.offen, m.offen); f.durch = f.durch || (m.offen > 0.9 && m.am_vorderen === 'pfosten'); }
          if (sch === 'Fehler gefunden' && !T.zu()) window.fehlerMitKnopf += 1;
          zuletzt = sch; requestAnimationFrame(sieh); }; sieh();
      });
      // Vor dem Start bewirkt Tippen auf die Stelle nichts, gestartet wird mit dem Kreis
      for (let i = 0; i < 3; i++) await p.mouse.click(...stelle);
      await p.waitForTimeout(700);
      const nichts = await p.evaluate(() => T.el('schild').textContent === 'Tour starten' && !T.el('start-los').hidden && window.folge.saetze.length === 1);
      pruefe('stur: vor dem Start bewirkt Tippen auf die Stelle des Knopfs nichts', nichts, '');
      await p.click('#start-los', { position: await p.evaluate(() => { const a = document.querySelector('#start-los svg').getBoundingClientRect(), b = T.el('start-los').getBoundingClientRect(); return { x: a.x - b.x + a.width / 2, y: a.y - b.y + a.height / 2 }; }) });
      const t0 = Date.now(); let n = 0, da = false;
      while (!da && Date.now() - t0 < 55000) { await p.mouse.click(...stelle); n += 1; await p.waitForTimeout(Math.max(0, t0 + n * 700 - Date.now())); da = await p.evaluate(() => T.el('start').hidden); }
      const dauer = (Date.now() - t0) / 1000; await p.mouse.click(...stelle); await p.waitForTimeout(150); // einer zu viel darf nichts entscheiden
      const r = await p.evaluate(() => ({ tab: activeTab, F: window.folge, freigaben: window.freigaben, erledigt: state.erledigteIds.length, tabu: window.tabu, mitKnopf: window.fehlerMitKnopf, lagen: Object.fromEntries(Object.entries(window.lagen).map(([k, v]) => [k, [...v]])), demo: T.demo() }));
      // Nach dem letzten Knopf setzt der Reiterwechsel die Bühne zurück: was danach kommt, ist der Anfang
      const bis = (ist, soll) => JSON.stringify(ist.slice(0, soll.length)) === JSON.stringify(soll) && ist.length <= soll.length + 1;
      pruefe('stur: jeder Schritt genau einmal, dann Offene Freigaben', da && r.tab === 'offen' && bis(r.F.saetze, SAETZE) && bis(r.F.schilder, SCHILDER) && bis(r.F.knoepfe, KNOEPFE) && bis(r.F.titel, TITEL) && dauer < 36, JSON.stringify([r.tab, n, dauer, r.F]));
      pruefe('stur: nie „Mit Begründung freigeben“ ohne Grund', r.F.mitOhneGrund === 0 && r.F.knoepfe.indexOf('Grund eintragen') > 0 && r.F.knoepfe.indexOf('Grund eintragen') < r.F.knoepfe.indexOf('Mit Begründung freigeben'), JSON.stringify(r.F.knoepfe));
      pruefe('stur: nie auf einen Link oder „Demo zurücksetzen“ getippt', r.tabu === 0, String(r.tabu));
      pruefe('stur: der Fehler steht mindestens 2 Sekunden da, ohne Knopf', r.F.fehlerFrei === 0 && r.mitKnopf === 0 && r.F.fehler[1] - r.F.fehler[0] >= 2000, JSON.stringify([r.F.fehlerFrei, r.F.fehler]));
      pruefe('stur: kein Freigeben endet am geschlossenen Tor', r.freigaben.length === 2 && r.freigaben.every((f) => f.offen > 0.9 && f.durch), JSON.stringify(r.freigaben));
      pruefe('stur: keine Karte der Demo entschieden', r.erledigt === 0 && r.demo === vorher, String(r.erledigt));
      const wandert = Object.entries(r.lagen).filter(([, v]) => v.length !== 1);
      pruefe('stur: Bühne, Zeile und Knopf in jedem Bild auf denselben Pixeln', Object.keys(r.lagen).length === 4 && !wandert.length, JSON.stringify(wandert).slice(0, 300));
    },

    // ---------- Neu starten: zurücksetzen oder Reiterwechsel, mitten in jeder Art von Schritt ----------
    async raus(p, pruefe) {
      const { bereit, neustart } = await zurueckAnfang(p, pruefe);
      const reset = () => p.evaluate(() => T.el('reset-btn').click());
      const reiter = async () => { await p.click('.tab[data-tab="protokoll"]'); await p.click('.tab[data-tab="uebersicht"]'); };
      await p.click('#start-los'); await bereit('Freigeben'); await p.click('#start-knopf'); await p.waitForTimeout(700);
      await neustart('Zurücksetzen mitten in der Fahrt', reset, { bleibt: false });
      await p.click('#start-knopf'); await p.waitForFunction(() => T.el('schild').textContent === 'Fehler gefunden'); await p.waitForTimeout(500);
      await neustart('Reiterwechsel im Fehlerbild', reiter, { bleibt: false });
      await p.click('#start-knopf'); await bereit('Grund eintragen'); await p.click('#start-knopf'); await p.waitForTimeout(400);
      await neustart('Zurücksetzen beim Grund', reset, { bleibt: false });
      await neustart('Doppelklick auf den Startknopf', reset, { doppelt: true, bleibt: false });
    },

    // ---------- Die anderen Wege zurück: Reiter, neu laden, Tastatur, zurücksetzen ----------
    async wege(p, pruefe) {
      const { demo, bereit, anfang, eigen, neustart } = await zurueckAnfang(p, pruefe);
      await p.click('#start-los'); await bereit('Freigeben');
      await p.click('#start-knopf'); await p.waitForTimeout(700); await p.click('.tab[data-tab="protokoll"]'); await p.waitForTimeout(200); const dort = await p.isVisible('#view-container h1') && !(await p.isVisible('#start'));
      const vorher = await p.evaluate(() => T.roh()); await p.waitForTimeout(3000);
      pruefe('anderer Reiter: die Bühne ist zurückgesetzt und läuft dort nicht weiter', dort && vorher === await p.evaluate(() => T.roh()) && vorher === `${START[0]}#${START[1]}#true#false#false#true#buehne###0,0`, vorher);
      await neustart('zurück auf die Übersicht', () => p.click('.tab[data-tab="uebersicht"]'));
      await p.click('#start-knopf'); await p.waitForTimeout(700);
      await neustart('neu geladen', async () => { await p.reload(); await p.waitForTimeout(400); });
      // Nur mit der Tastatur: Tab zum Startknopf, danach bleibt der Fokus auf dem Knopf unter der Zeile
      await p.reload(); await p.waitForTimeout(400);
      let n = 0; while (n < 20 && !(await p.evaluate(() => document.activeElement.id === 'start-los'))) { await p.keyboard.press('Tab'); n += 1; }
      const ringLos = await p.evaluate(() => { const c = getComputedStyle(document.querySelector('#start-los svg')); return document.activeElement.id === 'start-los' && document.activeElement.matches(':focus-visible') && c.outlineStyle !== 'none' && parseFloat(c.outlineWidth) >= 2; });
      pruefe('Tastatur: Tab erreicht den Startknopf, mit sichtbarem Ring', ringLos, String(n));
      await p.keyboard.press('Enter'); await p.waitForTimeout(100);
      let fokus = await p.evaluate(() => document.activeElement.id === 'start-knopf' && T.el('start-los').hidden); const ringe = [];
      pruefe('Tastatur: Enter startet, der Fokus liegt danach auf dem Knopf', fokus, await p.evaluate(() => document.activeElement.id + ' ' + T.el('start-los').hidden));
      for (const k of ['Freigeben', 'Grund eintragen', 'Mit Begründung freigeben', 'Selbst ausprobieren']) {
        await bereit(k); await p.waitForTimeout(450); fokus = fokus && await p.evaluate(() => document.activeElement.id === 'start-knopf');
        // Der Ring liegt ganz in dem Kasten, der abschneidet
        ringe.push(await p.evaluate(() => { const e = T.el('start-knopf'), c = getComputedStyle(e), w = parseFloat(c.outlineWidth), d = w + parseFloat(c.outlineOffset), a = e.getBoundingClientRect(), b = e.parentElement.getBoundingClientRect();
          return e.matches(':focus-visible') && c.outlineStyle !== 'none' && w >= 2 && b.left <= a.left - d && b.right >= a.right + d && b.top <= a.top - d && b.bottom >= a.bottom + d; }));
        await p.keyboard.press('Enter');
      }
      pruefe('Tastatur: der Fokusring des Knopfs ist in jedem Schritt da und nicht abgeschnitten', ringe.every(Boolean), JSON.stringify(ringe));
      await p.waitForTimeout(200); pruefe('nur mit Enter bis zu den Offenen Freigaben', fokus && await p.evaluate(() => activeTab === 'offen') && await demo() === eigen, String(fokus));
      await p.click('.tab[data-tab="uebersicht"]'); await p.click('#start-los'); await bereit('Freigeben'); await p.click('#start-knopf'); await bereit('Grund eintragen');
      const z = await p.evaluate(async () => { T.el('reset-btn').click(); await T.nachgezogen(); return [T.bild(), state.erledigteIds.length, scrollY]; });
      pruefe('Zurücksetzen mitten in der Tour führt auf den Anfang', z[0] === anfang && z[1] === 0 && z[2] === 0, JSON.stringify([z[1], z[2], z[0].slice(0, 200)]));
    },
  };

  // ---------- Laden. Eigene Seiten, weil Netz und Dateien verändert werden. ----------
  const laden = async (pruefe) => {
    const MELDUNG = 'nicht vollständig laden';
    const seite = async (vorbereiten) => {
      const ctx = await b.newContext(handy), p = await ctx.newPage(), fehler = []; p.setDefaultTimeout(20000); p.on('pageerror', (e) => fehler.push(e.message));
      await p.addInitScript(HELFER);
      await p.addInitScript(() => { window.L = { meldung: 0, frueh: 0, bilder: 0, vorDaten: 0, halb: 0, zahlen: [], schub: [], titel: [], torVorDaten: 0 };
        new PerformanceObserver((l) => l.getEntries().forEach((e) => L.schub.push(e.value))).observe({ type: 'layout-shift', buffered: true });
        const da = (e) => Boolean(e) && T.sicht(e), sieh = () => { const h = document.querySelector('#start h1'); if (da(h)) { L.bilder += 1; if (!window.COCKPIT_DATA) L.vorDaten += 1; if (!da(document.getElementById('start-los')) || !da(document.querySelector('footer'))) L.halb += 1; }
          const t = document.querySelector('#karte b'); if (t && L.titel.at(-1) !== t.textContent) L.titel.push(t.textContent); const tuer = document.getElementById('tuer'); if (tuer && !window.COCKPIT_DATA && T.verschub(tuer) < -20) L.torVorDaten += 1;
          if ([...document.querySelectorAll('p, div')].some((e) => !e.children.length && e.textContent.includes('nicht vollständig laden') && da(e))) L.meldung += 1; const z = document.getElementById('cnt-offen'); if (da(z) && !window.COCKPIT_DATA) L.frueh += 1; if (da(z) && L.zahlen.at(-1) !== z.textContent) L.zahlen.push(z.textContent); requestAnimationFrame(sieh); }; requestAnimationFrame(sieh); });
      if (vorbereiten) await vorbereiten(p, ctx); return { p, ctx, fehler };
    };
    const bremse = async (p, ctx) => { const c = await ctx.newCDPSession(p); await c.send('Network.enable'); await c.send('Network.emulateNetworkConditions', { offline: false, latency: 250, downloadThroughput: 90 * 1024, uploadThroughput: 50 * 1024 }); };
    // Gestartet wird sofort, die Daten kommen erst, wenn die kleinen Karten schon fahren
    const spaet = (p) => p.route('**/data/cockpit-data.js', async (r) => { await new Promise((w) => setTimeout(w, 3000)); await r.continue(); });
    const fertig = (p) => p.waitForFunction(() => !document.querySelector('.tabs').classList.contains('laedt'));
    const amZiel = (p) => p.waitForFunction(() => T.el('start-knopf').textContent === 'Freigeben' && !T.el('start-knopf').hasAttribute('aria-disabled'), null, { timeout: 20000 }).then(() => true, () => false);
    await Promise.all([
      (async () => {
        const { p, ctx, fehler } = await seite(bremse); p.goto(url).catch(() => {}); await p.waitForSelector('#start-los'); await fertig(p); await p.waitForTimeout(400); const l = await p.evaluate(() => window.L);
        pruefe('gebremst: die Meldung erscheint in keinem Bild', l.meldung === 0 && l.vorDaten >= 20 && !fehler.length, JSON.stringify([l, fehler]));
        pruefe('gebremst: ab dem ersten Bild steht alles da und nichts verschiebt sich', l.bilder > 0 && l.halb === 0 && l.schub.length === 0, JSON.stringify(l));
        pruefe('gebremst: die Zahl im Reiter erscheint erst, wenn die Daten da sind, und wechselt nie', JSON.stringify(l.zahlen) === '["13"]' && l.frueh === 0, JSON.stringify([l.zahlen, l.frueh])); await ctx.close();
      })(),
      (async () => {
        const { p, ctx, fehler } = await seite(spaet); p.goto(url).catch(() => {}); await p.waitForSelector('#start-los'); const frueh = await p.evaluate(() => !window.COCKPIT_DATA); await p.click('#start-los'); await fertig(p); const ziel = await amZiel(p); await p.waitForTimeout(300); const l = await p.evaluate(() => window.L);
        pruefe('die Tour läuft vor den Daten los, und das Nachladen setzt sie nicht zurück', frueh && ziel && l.torVorDaten >= 10 && JSON.stringify(l.titel) === JSON.stringify([...KLEINES, 'Öffnungszeiten']) && !fehler.length, JSON.stringify([frueh, ziel, l.torVorDaten, l.titel, fehler])); await ctx.close();
      })(),
      (async () => {
        const { p, ctx, fehler } = await seite(spaet); p.goto(url).catch(() => {}); await p.waitForSelector('#start-los');
        await p.click('.tab[data-tab="offen"]'); const sofort = await p.evaluate(() => !window.COCKPIT_DATA && document.querySelector('.tab.active').dataset.tab === 'offen'); await fertig(p); await p.waitForTimeout(200);
        pruefe('früher Tipp auf einen Reiter kommt an', sofort && await p.isVisible('#view-container article.card') && !(await p.isVisible('#start')) && !fehler.length, JSON.stringify([sofort, fehler])); await ctx.close();
      })(),
      ...[['404', (r) => r.fulfill({ status: 404, body: '' })], ['Abbruch', (r) => r.abort()]].map(([art, tu]) => (async () => {
        const { p, ctx } = await seite((p) => p.route('**/cockpit-data.js', tu)); await p.goto(url); await p.waitForTimeout(400); const steht = await p.isVisible(`text=${MELDUNG}`); await p.click('#start-los'); const geht = await amZiel(p);
        pruefe(`cockpit-data.js fehlt (${art}): die Meldung steht da, die Tour geht trotzdem`, steht && geht, JSON.stringify([steht, geht])); await ctx.close();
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

  const auftraege = [];
  for (const [gruppe, tu] of Object.entries(gruppen)) for (const [name, opt] of groessen) auftraege.push([gruppe, name, async () => {
    const ctx = await b.newContext(opt), p = await ctx.newPage(); p.setDefaultTimeout(15000); await p.addInitScript(HELFER);
    p.on('pageerror', (e) => out.fehler.push(name + ': ' + e.message)); p.on('console', (m) => { if (m.type() === 'error') out.fehler.push(name + ' Konsole: ' + m.text()); });
    const pruefe = (was, ok, info = '') => out.pruefungen.push({ groesse: name, was, ok: ok === true, info: ok === true ? '' : info });
    await p.goto(url); await p.waitForTimeout(400); await tu(p, pruefe, name); await ctx.close();
  }]);
  auftraege.push(['laden', '390', () => laden((was, ok, info = '') => out.pruefungen.push({ groesse: '390', was, ok: ok === true, info: ok === true ? '' : info }))]);
  const offen = auftraege.filter(([g, n]) => (!nurGruppe || g === nurGruppe) && (!nurGroesse || n === nurGroesse));
  await Promise.all(Array.from({ length: 12 }, () => 0).map(async () => { while (offen.length) { const [g, n, tu] = offen.shift(); try { await tu(); } catch (e) { out.pruefungen.push({ groesse: n, was: 'Durchlauf ' + g, ok: false, info: String(e.stack).slice(0, 900) }); } } }));
  await b.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.log(JSON.stringify({ abbruch: String(e) })); process.exit(0); });
"""

ERWARTET = 5 * (33 + 8 + 9 + 11) + 1 + 9  # je Größe: Schritte, stur getippt, neu starten, andere Wege. Dazu bei 390 die Lesezeit und einmal das Laden.

# Gegenprobe: (Name, Gruppe, Stelle in index.html, kaputte Fassung, Prüfung, die rot werden muss)
KAPUTT = [
    ("Der Satz läuft in zwei Zeilen und schiebt den Knopf", "stur", "Der Agent will mehr Geld für Werbung.", "Der Agent will ab morgen deutlich mehr Geld für die Werbung ausgeben.", "auf denselben Pixeln"),
    ('Nach dem Nachbessern kommt wieder dieselbe Frage', 'stur', 'sag("Wartet auf dich", "Geld geht nur mit einem Grund raus.")', 'sag("Wartet auf dich", "Das sehen Kunden. Also fragt er dich.")', 'jeder Schritt genau einmal'),
    ('Der letzte Knopf fängt von vorne an', 'stur', 'document.querySelector(\'[data-tab="offen"]\').click();\n      }', 'zurueck(); los.click();\n      }', 'jeder Schritt genau einmal'),
    ("Die Tour entscheidet eine Karte der Demo", "stur", 'sag("Wartet auf dich", "Das sehen Kunden.', 'state.erledigteIds.push("geo-faq-bergwerk"); sag("Wartet auf dich", "Das sehen Kunden.', "keine Karte der Demo entschieden"),
    ("Das letzte Freigeben endet am geschlossenen Tor", "stur", 'await raus();\n        sag("Freigabe",', 'await warte(900);\n        sag("Freigabe",', "kein Freigeben endet am geschlossenen Tor"),
    ('Das Budget lässt sich ohne Grund freigeben', 'stur', 'klick("Grund eintragen", true)', 'klick("Mit Begründung freigeben", true)', 'ohne Grund'),
    ('Der Fehler huscht nur vorbei', 'stur', 'await warte(3200);', 'await warte(300);', 'mindestens 2 Sekunden'),
    ("Ein Klick auf den inaktiven Knopf startet einen zweiten Ablauf", "schritte", "knopf.onclick = () => { if (weiter) weiter(); };", "knopf.onclick = () => { if (weiter) weiter(); else spiele(); };", "inaktiven Knopf"),
    ('Die kleinen Karten warten auf einen Klick', 'schritte', 'await warte(1100);\n        if (ruhig', 'await klick("Weiter");\n        if (ruhig', 'Durchlauf schritte'),
    ('Ohne Bewegung steht die kleine Karte einen Moment vor dem geschlossenen Tor', 'schritte', 'if (ruhig.matches) await oeffne(); else oeffne();', 'oeffne();', 'fahren die drei kleinen Karten durch'),
    ("Eine kleine Karte fehlt", "schritte", '"Defekter Link", "Tippfehler", "Alter Bildtext"', '"Defekter Link", "Tippfehler"', "die drei kleinen Karten"),
    ('Die Bühne fährt ohne Klick weiter', 'schritte', 'await klick("Freigeben");', 'await Promise.race([klick("Freigeben"), warte(3000)]);', 'bleibt die Bühne bei Freigeben'),
    ('Zurücksetzen lässt den alten Ablauf weiterlaufen', 'raus', 'lauf++; weiter = null;', 'weiter = null;', 'nichts fährt von selbst'),
    ('Der Start wartet auf die Datenskripte', 'laden', 'los.onclick = () => { ', 'los.onclick = () => { if (!window.COCKPIT_DATA) return; ', 'läuft vor den Daten los'),
    ('Das Nachladen setzt die Tour zurück', 'laden', 'if (activeTab !== "uebersicht") startTour.zurueck();', 'startTour.zurueck();', 'das Nachladen setzt sie nicht zurück'),
    ('Ein anderer Reiter hält die Tour nicht an', 'wege', 'if (activeTab !== "uebersicht") startTour.zurueck();', '', 'anderer Reiter'),
    ("Die Fehlermeldung steht schon beim Laden da", "laden", '<div id="view-container" hidden>', '<div id="view-container">', "gebremst: die Meldung erscheint in keinem Bild"),
    ("Fehlende Daten bleiben still", "laden", 'else document.getElementById("view-container").hidden = false;', "", "cockpit-data.js fehlt (404)"),
    ("Die Zahl steht da, bevor sie bekannt ist", "laden", ".tabs.laedt .tab-count { visibility: hidden; }", "#cnt-offen { min-width: 0; }", "die Zahl im Reiter erscheint erst"),
    ("Die Startseite baut sich sichtbar auf", "laden", "body:not(:has(footer)) { visibility: hidden; }", "", "ab dem ersten Bild steht alles da"),
    ("Das Tor bleibt zu, die Karte fährt trotzdem", "schritte", 'AUF = "translateY(', 'AUF = "translateY(0%) skewY(0deg)", X = "translateY(', "Freigeben Öffnungszeiten"),
    ("Die Karte fährt vor dem vorderen Pfosten vorbei", "schritte", ".fahrt { transform-origin:", ".fahrt { z-index: 1; transform-origin:", "die drei kleinen Karten"),
    ("Großes fährt los, bevor das Tor offen ist", "schritte", "const raus = async () => { await oeffne();", "const raus = async () => { oeffne();", "Freigeben Öffnungszeiten"),
    ("Das Rot kommt erst mit dem nächsten Knopf", "schritte", 'karte.classList.add("falsch"); licht("rot");', 'setTimeout(() => { karte.classList.add("falsch"); licht("rot"); }, 2400);', "bevor der Knopf bereit ist"),
    ("Das Schild bleibt im Fehlerbild blau", "schritte", ".buehne.rot #schild { fill: var(--danger); }", "", "bevor der Knopf bereit ist"),
    ("Die Unterkante hängt oben wieder schräg", "schritte", "translateY(-46.7%) skewY(-9.3deg)", "translateY(-46.7%) skewY(0deg)", "Unterkante parallel"),
    ("Das offene Tor hängt weit heraus", "schritte", "translateY(-46.7%) skewY(-9.3deg)", "translateY(-38%) skewY(-9.3deg)", "Unterkante parallel"),
    ("Das Schild ist zu breit für den Balken", "schritte", 'font-size="42" id="schild"', 'font-size="64" id="schild"', "Schild passt mit jedem Text"),
    ('Beim Zurückgehen an den Agenten geht das Tor auf', 'schritte', 'await warte(3200);', 'await warte(3200); bewege(tuer, [ZU, AUF, ZU], 400);', 'das Tor bleibt zu'),
    ("Falsche Zahl auf der neuen Karte", "schritte", "Im Konto: 80 €, stimmt", "Im Konto: 90 €, stimmt", "richtige Zahl wie im Konto"),
    ("Der Grund steht nicht wie in einem Feld", "schritte", 'zeile.classList.add("feld");', "", "wie in einem Feld"),
    ("Das Tor ist wieder so dunkel wie der Knopf", "schritte", '<path fill="url(#tor-bv)"', '<path fill="#0D3B6B"', "Bild Start"),
    ('Der Knopf bleibt sichtbar, wenn er inaktiv ist', 'schritte', '#start .btn-primary[aria-disabled="true"] { opacity: 0;', '#start .btn-primary[aria-disabled="true"] {', 'bleibt der Platz offen'),
    ('Der Knopf rutscht beim Eintragen des Grundes', 'stur', '.start-zeile.feld { position: relative;', '#start .feld + .start-tat .btn-primary { position: relative; top: 3px; } .start-zeile.feld { position: relative;', 'auf denselben Pixeln'),
    ("Zurücksetzen der Demo lässt die Tour weiterlaufen", "wege", "      startTour.zurueck();\n      render();", "      render();", "Zurücksetzen mitten in der Tour"),
    ('Zurücksetzen lässt das Tor offen stehen', 'raus', 'tuer.style.transform = fahrt.style.transform =', 'fahrt.style.transform =', 'zurück am Anfang'),
    ('Die Tour läuft von selbst los', 'schritte', 'return { zurueck };', 'setTimeout(() => los.click(), 1500); return { zurueck };', 'vor dem Start bewegt sich nichts'),
    ('Der Platz des Knopfs bleibt offen', 'schritte', 'display: grid; grid-template-rows: 0fr;', 'display: grid; grid-template-rows: 1fr;', 'vor dem Start bewegt sich nichts'),
    ('Der Platz bleibt nach dem Freigeben offen', 'schritte', 'tat.classList.toggle("da", bleibt);', '', 'keinen Knopf und keine Lücke'),
    ('Der Platz schließt beim Eintragen des Grundes', 'schritte', 'klick("Grund eintragen", true)', 'klick("Grund eintragen")', 'bleibt der Platz offen'),
    ('Die kleinen Karten fahren zu schnell', 'schritte', '2400, "cubic-bezier(.2, .7, .8, .3)"', '1200, "cubic-bezier(.2, .7, .8, .3)"', 'lange genug zu lesen'),
    ('Nur der Kreis startet, nicht die Bühne', 'schritte', '#start-los { z-index: 1; width: 100%;', '#start-los { z-index: 1; width: 40%; margin-left: 30%;', 'Rand der Bühne'),
    ('Der Satz nach den Karten fehlt', 'schritte', 'sag("Läuft allein", "Drei erledigt, ohne dich.");', '', 'Drei erledigt'),
    ('Beim Zurückfahren steht noch der Fehler', 'schritte', 'sag("Wird geprüft", "Zurück an den Agenten.");', '', 'beim Zurückfahren'),
    ('Ein Doppelklick startet zwei Abläufe', 'raus', 'los.onclick = () => { los.hidden = true;', 'los.onclick = () => { setTimeout(() => { los.hidden = true; }, 600);', 'Doppelklick auf den Startknopf: danach'),
    ('Nach dem Start liegt der Fokus nirgends', 'wege', 'knopf.focus({ preventScroll: true }); spiele();', 'spiele();', 'Fokus liegt danach auf dem Knopf'),
    ('Der Fokusring des Knopfs wird abgeschnitten', 'wege', 'overflow: hidden; padding: 0 6px; }', 'overflow: hidden; padding: 0; }', 'nicht abgeschnitten'),
    ('Unter dem weggeblendeten Knopf liegt ein Link', 'stur', '<p class="klein beleg">', '<p class="klein beleg"><a href="mailto:a@example.org" style="display:block; padding:40px 0">Mail</a>', 'nie auf einen Link'),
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
            d = _lauf(ordner, gruppe, "390 ohne Bewegung" if name.startswith("Ohne Bewegung") else "390")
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
