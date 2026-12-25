"""Tour-Test: jeder Schritt der Kurzen Tour zeigt sein Ziel ganz, zwischen Reiterleiste und Tour-Feld, und nichts liegt darüber.

Läuft mit Playwright (node, require('playwright')) gegen index.html über einen lokalen Server auf einem freien Port.
Geprüft bei 390 (iPhone 13) und 1440, dazu einmal bei 390 mit prefers-reduced-motion.
Die Schritte folgen Abbildung 1 (SEQ). Schritt 1 und 2 zeigen auf eine große Karte, nicht auf eine Textzeile.
Schritt 3 bittet um ein Ja und nutzt dieselbe Karte wie das Cockpit: Diff mit Vorschau, Wirkung, Prüfungen, Verlauf (zu), Empfehlung.
Diff und Prüfungen klappen auf einen Klick auf. Ist die Karte höher als der Streifen, steht ihr Anfang oben und Freigeben ist nach eigenem Scrollen frei erreichbar. Je Zustand (Schritt 1, 2, 3 vor und nach dem Klick, 4 vor und nach dem zweiten Versuch,
5 mit heiler Kette und nach "Ein Zeichen ändern"):
  das Ziel wird gefunden, seine Bounding-Box liegt ganz zwischen Reiterleiste und Tour-Feld, kein fremdes Element verdeckt es,
  der Ausschnitt sitzt auf dem Ziel, der Klick-Knopf liegt im selben Streifen, das Ergebnis des Klicks steht an der Karte.
  Der Text hat genau zwei Sätze und keine Fachwörter, die Leiste steht in einer Zeile und trägt das Wort aus Abbildung 1.
  Schritt 5 rechnet die Kette wirklich: der Test rechnet jedes Glied mit crypto.subtle nach, ändert ein Zeichen (die Kette bricht
  genau dort) und nimmt die Änderung zurück. Die Frage steht in Schritt 1 und im Schluss, der Schluss hat eine Zeile je Schritt
  und nennt die Zahlen aus data/testlauf-data.js und data/mutationstest-data.js nur als aufgezeichneten Lauf.
In jedem Zustand: kein sichtbarer Knopf im Ziel, der nichts tut (er ist sonst sichtbar ruhig gestellt und ein Klick darauf ändert nichts), höchstens ein werbender Knopf,
keine fremde Textzeile unter der Kante des Rahmens und keine halb unter der Reiterleiste, keine Sekundenzahl in Knopf und Tour. Schritt 5 lädt zum Klick auf „Ein Zeichen ändern“ ein.
Danach: Schluss-Bildschirm mit genau einer Aktion, und alle drei Wege aus der Tour (Schluss-Aktion, Tour beenden, Esc) räumen auf.
Mit --stoppuhr läuft die Tour einmal bei 390 mit 4 Sekunden Lesepause je Schritt und gibt die Dauer aus (schneller Durchlauf, steht nicht mehr im Knopf).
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
const [url, lesepause] = [process.argv[1], Number(process.argv[2] || 0)];
const KARTE = '#card-monatsbericht-nov-alpenblick';
(async () => {
  const b = await chromium.launch();
  const out = { schritte: [], fehler: [], aufraeumen: [], schluss: [], ketten: [], karten: [], belege: [], still: [], start: [], dauer_ms: null };
  const handy = devices['iPhone 13'];
  const groessen = lesepause ? [['390', handy]] : [['390', handy], ['1440', { viewport: { width: 1440, height: 900 } }], ['390 ohne Bewegung', { ...handy, reducedMotion: 'reduce' }]];
  for (const [name, opt] of groessen) {
    const ctx = await b.newContext(opt); const p = await ctx.newPage();
    p.on('pageerror', (e) => out.fehler.push(name + ': ' + e.message));
    await p.goto(url); await p.waitForTimeout(300);
    const ruhe = () => p.waitForFunction(() => document.body.dataset.tourRuhe === '1', null, { timeout: 5000 });
    // Ein Zustand der Tour: Ziel, Streifen, Verdeckung, Ausschnitt, Klick-Knopf, Ergebnis an der Karte
    // Steht das Ziel wirklich? Karten können kurz nach einem Klick noch einmal ihre Höhe ändern, die Tour gleitet dann nach.
    const steht = async () => {
      const lage = () => p.evaluate(() => { const z = document.querySelector('.tour-ziel'); const q = z ? z.getBoundingClientRect() : { top: 0, height: 0 }; return [Math.round(q.top), Math.round(q.height), Math.round(scrollY), document.body.dataset.tourRuhe].join(); });
      let vorher = await lage();
      for (let i = 0; i < 12; i++) { await p.waitForTimeout(250); const jetzt = await lage(); if (jetzt === vorher && jetzt.endsWith('1')) return; vorher = jetzt; }
    };
    const pruefe = async (zustand, ergebnisSel) => {
      await ruhe();
      if (!lesepause) await steht();
      const r = await p.evaluate(([karte, ergebnisSel]) => {
        const z = document.querySelector('.tour-ziel'), t = document.getElementById('tour'), l = document.getElementById('tour-licht'), tabs = document.querySelector('.tabs');
        if (!z || !t || !l) return { gefunden: false };
        const a = z.getBoundingClientRect(), oben = tabs.getBoundingClientRect().bottom, unten = t.getBoundingClientRect().top, li = l.getBoundingClientRect();
        const imStreifen = (q) => q.height > 0 && q.top >= oben - 0.5 && q.bottom <= unten + 0.5 && q.left >= 0 && q.right <= innerWidth + 0.5;
        const ab = Math.min(a.bottom, unten), punkte = [[a.left + a.width / 2, (a.top + ab) / 2], [a.left + 4, a.top + 4], [a.right - 4, a.top + 4], [a.left + 4, ab - 4], [a.right - 4, ab - 4]];
        const frei = punkte.every(([x, y]) => { const e = document.elementFromPoint(x, y); return e && (z.contains(e) || e.contains(z)) && !t.contains(e); });
        const k = document.querySelector('.tour-klick'), erg = ergebnisSel ? document.querySelector(ergebnisSel) : null;
        const text = t.querySelector('.tour-text').innerText, leiste = t.querySelector('.tour-leiste'), wort = leiste.querySelector('.jetzt span');
        const sichtbarerText = t.innerText + ' ' + [...document.querySelectorAll('.tour-beleg, .tour-kette')].map((e) => e.innerText).join(' ');
        return { gefunden: true, titel: t.querySelector('.tour-leiste .jetzt span').textContent, sichtbar: imStreifen(a), frei, hoch: a.height > unten - oben, anfang: a.top >= oben - 0.5 && a.top <= oben + 40 && a.left >= 0 && a.right <= innerWidth + 0.5,
          ausschnitt: Math.abs(li.top - a.top) <= 10 && Math.abs(li.bottom - a.bottom) <= 10 && Math.abs(li.left - a.left) <= 10 && Math.abs(li.right - a.right) <= 10,
          klick: k ? imStreifen(k.getBoundingClientRect()) : null,
          ergebnis: ergebnisSel ? Boolean(erg && imStreifen(erg.getBoundingClientRect())) : null,
          saetze: (text.match(/[.!?](?=\s|$)/g) || []).length, fachwort: /HMAC|regel-cwv|Prüffall|Hash-Glied/.test(sichtbarerText), text_ganz: sichtbarerText,
          leiste: leiste.children.length === 5 && leiste.getBoundingClientRect().height <= 30 && wort.scrollWidth <= wort.clientWidth + 1
            && SEQ[tour.schritt].satz.toLowerCase().includes(wort.textContent.toLowerCase()),
          frage: t.innerText.includes(TOUR_FRAGE),
          // Klasse T1/T3: jeder sichtbare Knopf im Ziel tut entweder etwas (der eine Knopf, die Kette, Aufklapper der Karte) oder ist sichtbar ruhig gestellt
          tote: [...z.querySelectorAll("button, a[href], summary, input, textarea, select, [role='button']")].filter((e) => e.checkVisibility({ contentVisibilityAuto: true, visibilityProperty: true }) && e.getBoundingClientRect().height > 0)
            .filter((e) => !e.matches(TOUR_BEDIENBAR) && !(e.classList.contains('tour-still') && getComputedStyle(e).pointerEvents === 'none' && Number(getComputedStyle(e).opacity) < 0.7)).map((e) => (e.innerText || e.tagName).trim().slice(0, 40)),
          werbend: document.querySelectorAll('.tour-klick, #tour .btn-primary').length,
          // Klasse T2: keine fremde Textzeile liegt unter der Kante des Rahmens um das Ziel
          angeschnitten: [...document.querySelectorAll('#view-container *, .shell > *')].filter((e) => !z.contains(e) && !e.contains(z) && !t.contains(e) && [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())
              && e.checkVisibility({ contentVisibilityAuto: true, visibilityProperty: true }))
            .filter((e) => { const q = e.getBoundingClientRect(); if (!q.height || q.right <= li.left || q.left >= li.right || q.bottom <= oben || q.top >= unten) return false;
              return (q.top < li.top + 3 && q.bottom > li.top - 1) || (q.top < li.bottom + 1 && q.bottom > li.bottom - 3); }).map((e) => e.innerText.trim().slice(0, 40)),
          // Keine Textzeile oberhalb des Ziels steht halb unter der Reiterleiste (zeilengenau, über Range.getClientRects)
          halb: (() => { const lauf = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), ber = document.createRange(), treffer = [];
            for (let n = lauf.nextNode(); n; n = lauf.nextNode()) { const e = n.parentElement; if (!n.textContent.trim() || !e || z.contains(e) || t.contains(e) || e.closest('.tabs, #tour-licht, script, style')) continue;
              if (!e.checkVisibility({ contentVisibilityAuto: true, visibilityProperty: true })) continue;
              ber.selectNodeContents(n); for (const q of ber.getClientRects()) if (q.height && q.width && q.right > 0 && q.left < innerWidth && q.top < oben - 1.5 && q.bottom > oben + 1.5) treffer.push(n.textContent.trim().slice(0, 40)); }
            return treffer; })(),
          sekunden: /\d+\s*Sekunden/.test(sichtbarerText),
          trenner: /[·–—]/.test(sichtbarerText), feld_im_bild: t.getBoundingClientRect().bottom <= innerHeight && t.getBoundingClientRect().top >= 0 };
      }, [KARTE, ergebnisSel || null]);
      r.groesse = name; r.zustand = zustand; out.schritte.push(r);
    };
    const sauber = async (weg, tab) => {
      await p.waitForTimeout(150);
      const r = await p.evaluate(() => ({ feld: !!document.getElementById('tour'), licht: !!document.getElementById('tour-licht'),
        marken: document.querySelectorAll('.tour-ziel, .tour-klick, .tour-knapp, .tour-ein-teil, .tour-komplett, .tour-mehr, .tour-beleg, .tour-kette').length,
        body: document.body.classList.contains('tour-an') || 'tourRuhe' in document.body.dataset,
        erledigt: state.erledigteIds.length, gezogen: Object.keys(state.gezogeneSicherungen).length, warn: state.warnKarten.length,
        sicherung: localStorage.getItem(TOUR_SICHERUNG), gespeichert: localStorage.getItem(STORAGE_KEY), tab: activeTab, y: scrollY }));
      r.ok = !r.feld && !r.licht && r.marken === 0 && !r.body && r.erledigt === 0 && r.gezogen === 0 && r.warn === 0 && r.sicherung === null && r.gespeichert === null && r.tab === tab && Math.abs(r.y - (tab === 'uebersicht' ? y0 : 0)) < 2;
      r.groesse = name; r.weg = weg; out.aufraeumen.push(r);
    };
    const pause = async () => { if (lesepause) await p.waitForTimeout(lesepause); };

    out.start.push({ groesse: name, knopf: await p.evaluate(() => document.querySelector('[data-tour-start]').innerText.trim()) });
    // Nach der Tour steht die Seite wieder dort, wo der Leser sie gestartet hat
    await p.locator('[data-tour-start]').scrollIntoViewIfNeeded(); const y0 = await p.evaluate(() => scrollY);
    const start = Date.now();
    await p.click('[data-tour-start]');
    await pruefe('1'); await pause();
    // Ein ruhig gestellter Knopf tut wirklich nichts: Klick mitten darauf, Schritt und Reiter bleiben
    const stillKlick = async (wo) => {
      const q = await p.evaluate(() => { const e = [...document.querySelectorAll('.tour-ziel .tour-still')].find((e) => e.getBoundingClientRect().height > 0); if (!e) return null; e.scrollIntoView({ block: 'nearest' }); const r = e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2, text: e.innerText.trim() }; });
      if (!q) return out.still.push({ groesse: name, wo, gefunden: false });
      const vor = await p.evaluate(() => [tour.schritt, activeTab, state.erledigteIds.length, tour.bild].join());
      await p.mouse.click(q.x, q.y); await p.waitForTimeout(200);
      out.still.push({ groesse: name, wo, gefunden: true, text: q.text, bleibt: vor === await p.evaluate(() => [tour.schritt, activeTab, state.erledigteIds.length, tour.bild].join()) });
    };
    if (!lesepause) await stillKlick('1');
    out.karten.push({ groesse: name, schritt: 1, ...(await p.evaluate(() => { const z = document.querySelector('.tour-ziel'), x = document.querySelector('#tour .tour-text').innerText, n = peecData.zaehlung;
      return { ist: z.classList.contains('ki-entscheiden'), hoehe: z.getBoundingClientRect().height, teile: z.querySelectorAll('li').length === 3 && [...z.querySelectorAll('li')].every((l) => l.offsetHeight > 0) && z.querySelector('p').innerText.includes(`${n.gesamt} Vorschläge gemacht. ${n.brauchen_freigabe} davon`),
        zahlen: x.includes(`Von ${n.gesamt} Vorschlägen entscheidest du ${n.brauchen_freigabe},`) }; })) });
    await p.click('[data-tour="weiter"]');
    await pruefe('2'); await pause();
    out.karten.push({ groesse: name, schritt: 2, ...(await p.evaluate(() => { const z = document.querySelector('.tour-ziel');
      const karte = document.getElementById('card-peec-a31'), teile = [...karte.querySelectorAll('.pk-sum li')].filter((l) => l.checkVisibility());
      return { ist: activeTab === 'offen' && (z === karte || (karte.contains(z) && z === teile[0])), hoehe: z.getBoundingClientRect().height, zahlen: true,
        teile: teile.length === 1 && !!teile[0].querySelector('.pk-chip.ab') && /abgelehnt/.test(teile[0].innerText) && /Preis/.test(teile[0].innerText) && !karte.querySelector('.actions button:not(.tour-still)')?.offsetHeight }; })) });
    await p.click('[data-tour="weiter"]');
    await pruefe('3 vor Klick'); await pause();
    {
      // Die Tour bittet um ein Ja: dieselbe Karte wie im Cockpit. Erst die Fakten, dann die Empfehlung, Diff mit Vorschau, Verlauf zu, kein Schalter
      const vorher = await p.evaluate(() => { const z = document.querySelector('.tour-ziel');
        const zeilen = [...z.querySelectorAll('.fact-row, .fact-details > .fact-summary')].filter((e) => e.offsetHeight > 0 && e.checkVisibility({ contentVisibilityAuto: true, visibilityProperty: true }));
        // Der Satz oben nennt dieselbe Zahl wie der Diff
        const satz = z.querySelector('.card-satz'), zahl = '5.013';
        const kernOk = !!satz && satz.checkVisibility() && satz.innerText.includes(zahl) && alleFreigabeKarten().find((k) => k.id === 'monatsbericht-nov-alpenblick').diff.hinzugefuegt[0].includes(zahl);
        const alles = z.querySelector('.karte-alles'), allesZu = !!alles && !alles.open && alles.innerText.includes('Verlauf');
        const hoch = (sel) => { const e = z.querySelector(sel); return !!e && e.offsetHeight > 0; };
        const k = alleFreigabeKarten().find((k) => k.id === 'monatsbericht-nov-alpenblick'), vor = z.querySelector('.diff-vorschau');
        return { sichtbar: zeilen.map((e) => e.querySelector('.fact-label').textContent.trim()), kern: kernOk, alles_zu: allesZu, vorschau: hoch('.diff-vorschau') && vor.innerText.includes(k.diff.entfernt[0]) && vor.innerText.includes(k.diff.hinzugefuegt[0]),
          diff_zu: !z.querySelector('.mit-vorschau').open, verlauf_zu: !z.querySelector('.pr-timeline').closest('details').open, schalter: !!z.querySelector('.tour-mehr, .karte-mehr'),
          wirkung: (([...z.querySelectorAll('.fact-row')].find((r) => r.querySelector('.fact-label').textContent === 'Wirkung') || {}).innerText || '').replace(/\s+/g, ' '), faktoren: k.risiko_faktoren,
          text: document.querySelector('#tour .tour-text').innerText, gruen: k.pruefungen.filter((x) => x.bestanden).length }; });
      let zeile = null;
      if (!lesepause) {
        // Ein Klick auf den Diff zeigt alle Zeilen, ein Klick auf die Prüfungen zeigt, was geprüft wurde
        const auf = async (sel, innen) => { await p.locator(sel).click(); await p.waitForTimeout(150);
          const ok = await p.evaluate((innen) => { const e = document.querySelector(innen); return !!e && e.closest('details').open && e.getBoundingClientRect().height > 0 && !(document.querySelector('.tour-ziel .diff-vorschau').offsetHeight > 0 && e.closest('.mit-vorschau')); }, innen);
          await p.locator(sel).click(); await p.waitForTimeout(150); return ok; };
        const diffAuf = await auf('.tour-ziel .mit-vorschau > .fact-summary', '.tour-ziel .mit-vorschau .fact-expand-full .diff-line:nth-child(4)');
        const pruefAuf = await auf('.tour-ziel .fact-details:has(.gate-head-inline) > .fact-summary', '.tour-ziel .gate-expand-item');
        zeile = diffAuf && pruefAuf;
      }
      // Der Leser scrollt selbst bis Freigeben: der Knopf steht dann frei im Streifen und die Tour holt die Seite nicht zurück
      const rest = () => p.evaluate(() => Math.round(document.querySelector('.tour-klick').getBoundingClientRect().bottom - (document.getElementById('tour').getBoundingClientRect().top - 24)));
      for (let i = 0; i < 20; i++) { const d = await rest(); if (Math.abs(d) < 2) break; await p.mouse.wheel(0, Math.max(-300, Math.min(300, d))); await p.waitForTimeout(250); }
      const y1 = await p.evaluate(() => scrollY); await p.waitForTimeout(lesepause ? 0 : 700);
      const knopf = await p.evaluate((y1) => { const k = document.querySelector('.tour-klick'), q = k.getBoundingClientRect(), oben = document.querySelector('.tabs').getBoundingClientRect().bottom, t = document.getElementById('tour').getBoundingClientRect();
        const e = document.elementFromPoint(q.left + q.width / 2, q.top + q.height / 2);
        return { im_streifen: q.top >= oben - 0.5 && q.bottom <= t.top + 0.5, frei: !!e && (k.contains(e) || e.contains(k)), bleibt: Math.abs(scrollY - y1) < 2, feld_im_bild: t.bottom <= innerHeight && t.top >= 0 }; }, y1);
      out.belege.push({ groesse: name, vorher, zeile, knopf });
      if (!lesepause) { await stillKlick('3'); out.still[out.still.length - 1].auflage_weg = await p.evaluate(() => { const e = document.querySelector('.tour-ziel .tools-row'); return !e || e.offsetHeight === 0; }); }
    }
    await p.fill('#note-monatsbericht-nov-alpenblick', 'Zahlen geprüft, Versand ok'); await p.click('.tour-klick');
    await pruefe('3 nach Klick', KARTE + ' .tour-beleg');
    const belegHash = await p.evaluate(() => ({ hash: tour.hash, gezeigt: document.querySelector('.tour-beleg').innerText }));
    await p.click('[data-tour="weiter"]');
    await pruefe('4 vor Versuch', KARTE + ' .tour-beleg'); await pause();
    await p.click('[data-tour="replay"]');
    await pruefe('4 nach Versuch', KARTE + ' .tour-abprall');
    await p.click('[data-tour="weiter"]');
    const ketteFertig = () => p.waitForFunction(() => { const k = document.querySelector('.tour-kette'); return k && k.dataset.fertig === '1'; }, null, { timeout: 8000 });
    // Rechnet die Kette unabhängig von der Seite nach: gleiche Regel wie pruefe_audit_kette (prev_hash, dann entry_hash)
    const kette = () => p.evaluate(async () => {
      const hex = async (s) => [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)))].map((b) => b.toString(16).padStart(2, '0')).join('');
      const kanon = (o) => JSON.stringify(Object.keys(o).sort().reduce((a, k) => { a[k] = o[k]; return a; }, {}));
      let prev = 'GENESIS', bruch = null;
      for (let i = 0; i < tour.kette.glieder.length; i++) {
        const { entry_hash, ...ohne } = tour.kette.glieder[i];
        if (ohne.prev_hash !== prev || (await hex(kanon(ohne))) !== entry_hash) { bruch = i; break; }
        prev = entry_hash;
      }
      const li = [...document.querySelectorAll('.tour-glieder li')];
      return { n: tour.kette.glieder.length, eintraege: state.neueProtokolle.length + baseData.protokoll.length, bruch, seite_bruch: tour.kette.bruch,
        ok: li.filter((x) => x.classList.contains('ok')).length, bruch_li: li.findIndex((x) => x.classList.contains('bruch')),
        kopf: document.querySelector('.tour-kette-kopf').innerText, text: document.querySelector('#tour .tour-text').innerText, einladung: document.querySelector('[data-kette="aendern"]').classList.contains('tour-einladung'), knopf: document.querySelector('[data-kette="aendern"]').innerText.trim(), demo: /Demo/.test(document.querySelector('.tour-kette').innerText) };
    });
    await ketteFertig();
    await pruefe('5 Kette heil', '.tour-kette .tour-glieder'); await pause();
    if (!lesepause) {
      const heil = await kette();
      await p.click('[data-kette="aendern"]'); await p.waitForTimeout(60); await ketteFertig();
      await pruefe('5 Kette geändert', '.tour-kette .tour-glieder');
      const kaputt = await kette();
      await p.click('[data-kette="aendern"]'); await p.waitForTimeout(60); await ketteFertig(); await ruhe();
      const wieder = await kette();
      out.ketten.push({ beleg: belegHash, ja: await p.evaluate(() => { const e = state.neueProtokolle.find((x) => x.id === 'monatsbericht-nov-alpenblick'); return (tour.kette.glieder.find((g) => g.vorgangs_id === e.vorgangs_id) || {}).entry_hash; }), groesse: name, heil, kaputt, wieder });
    }
    await p.click('[data-tour="schluss"]'); await ruhe();
    if (lesepause) { out.dauer_ms = Date.now() - start; await ctx.close(); continue; }
    out.schluss.push(await p.evaluate((name) => { const t = document.getElementById('tour'), q = t.getBoundingClientRect();
      return { groesse: name, aktionen: t.querySelectorAll('button:not(.tour-zu), a').length, ende: t.querySelectorAll('[data-tour="ende-aktion"]').length,
        beenden: t.querySelectorAll('.tour-zu').length, im_bild: q.top >= 0 && q.bottom <= innerHeight && q.left >= 0 && q.right <= innerWidth,
        passt: t.scrollHeight <= t.clientHeight + 1, frage: t.innerText.includes(TOUR_FRAGE), zeilen: t.querySelectorAll('.tour-antwort li').length,
        fachwort: /HMAC|regel-cwv|Prüffall|Hash-Glied/.test(t.innerText),
        lauf: (() => { const l = t.querySelector('.tour-lauf'), tl = window.TESTLAUF_DATA, mt = window.MUTATIONSTEST; if (!l || !tl || !mt) return false;
          const gruen = tl.laeufe.filter((x) => x.exit_code === 0 && x.bestanden === x.gesamt).length, x = l.innerText;
          return x.includes('Aufgezeichneter Lauf') && !/live/i.test(x) && x.includes(`${gruen} von ${tl.laeufe.length} Testreihen grün`)
            && x.includes(`${mt.erkannt} von ${mt.gesamt} eingebauten Fehlern`) && x.includes(tl.zeit.slice(8, 10) + '.' + tl.zeit.slice(5, 7) + '.'); })(),
        mail: /@/.test(t.innerText), demo: /Demo/.test(t.innerText), trenner: /[·–—]/.test(t.innerText) }; }, name));
    await p.click('[data-tour="ende-aktion"]'); await sauber('Schluss-Aktion', 'offen');
    // Zweiter Weg: mitten in der Tour beenden, nach dem eigenen Klick
    await p.click('.tab[data-tab="uebersicht"]'); await p.click('[data-tour-start]'); await ruhe();
    await p.click('[data-tour="weiter"]'); await p.click('[data-tour="weiter"]'); await ruhe(); await p.fill('#note-monatsbericht-nov-alpenblick', 'Zahlen geprüft, Versand ok'); await p.click('.tour-klick'); await ruhe();
    await p.click('[data-tour="beenden"]'); await sauber('Tour beenden', 'uebersicht');
    // Dritter Weg: Esc im letzten Schritt, mit geänderter Kette
    await p.click('[data-tour-start]'); await ruhe();
    await p.click('[data-tour="weiter"]'); await p.click('[data-tour="weiter"]'); await ruhe(); await p.fill('#note-monatsbericht-nov-alpenblick', 'Zahlen geprüft, Versand ok'); await p.click('.tour-klick'); await ruhe();
    await p.click('[data-tour="weiter"]'); await p.click('[data-tour="replay"]'); await p.click('[data-tour="weiter"]'); await ruhe(); await ketteFertig();
    await p.click('[data-kette="aendern"]'); await p.waitForTimeout(60); await ketteFertig();
    await p.keyboard.press('Escape'); await sauber('Esc', 'uebersicht');
    await ctx.close();
  }
  await b.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.log(JSON.stringify({ abbruch: String(e) })); process.exit(0); });
"""


def _lauf(lesepause_ms: int = 0) -> dict:
    if not shutil.which("node"):
        raise RuntimeError("node fehlt")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(HIER))

    class Leise(handler.func):  # type: ignore[misc,name-defined]
        def log_message(self, *a):  # noqa: D401
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Leise, directory=str(HIER)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/index.html"
        lauf = subprocess.run(["node", "-e", SKRIPT, url, str(lesepause_ms)], capture_output=True, text=True, timeout=180)
        daten = json.loads(lauf.stdout.strip().splitlines()[-1]) if lauf.stdout.strip() else {"abbruch": lauf.stderr[-300:]}
    finally:
        server.shutdown()
    if "abbruch" in daten:
        raise RuntimeError(daten["abbruch"])
    return daten


def pruefe_tour() -> dict:
    d = _lauf()
    s = d["schritte"]
    # Schritt 3 vor dem Klick zeigt die Karte komplett: ist sie höher als der Streifen, zählt ihr Anfang oben im Streifen
    schlecht = [(x["groesse"], x["zustand"]) for x in s if not (x.get("gefunden") and (x["sichtbar"] or (x["zustand"] == "3 vor Klick" and x["hoch"] and x["anfang"])) and x["frei"] and x["ausschnitt"] and x["feld_im_bild"])]
    klick_fehlt = [(b["groesse"], b["knopf"]) for b in d["belege"] if not all(b["knopf"].values())]
    text_schlecht = [(x["groesse"], x["zustand"], x["saetze"]) for x in s if x.get("gefunden") and (x["saetze"] != 2 or x["fachwort"] or not x["leiste"]
                     or x["frage"] != (x["zustand"] == "1"))]
    kette_schlecht = []
    for k in d["ketten"]:
        h, c, w = k["heil"], k["kaputt"], k["wieder"]
        mitte = h["n"] // 2
        gut = (h["n"] == h["eintraege"] >= 5 and h["bruch"] is None and h["seite_bruch"] is None and h["ok"] == h["n"] and f"{h['n']} von {h['n']} Gliedern passen" in h["kopf"] and h["demo"]
               and c["bruch"] == c["seite_bruch"] == c["bruch_li"] == mitte and c["ok"] == mitte and f"bricht an Glied {mitte + 1}" in c["kopf"]
               and w["bruch"] is None and w["seite_bruch"] is None and w["ok"] == w["n"])
        # Die Prüfsumme am Beleg in Schritt 3 ist genau das Glied, das Schritt 5 für dieses Ja rechnet
        if not (k["ja"] and k["beleg"]["hash"] == "sha256:" + k["ja"] and k["beleg"]["hash"][:24] in k["beleg"]["gezeigt"]):
            gut = False
        if not gut:
            kette_schlecht.append((k["groesse"], h, c, w, k["beleg"], k["ja"]))
    ohne_ergebnis = [(x["groesse"], x["zustand"]) for x in s if x.get("gefunden") and x["ergebnis"] is False]
    trenner = [(x["groesse"], x["zustand"]) for x in s if x.get("trenner")]
    # Ein Knopf je Schritt: kein toter Knopf im Ziel, höchstens ein werbender Knopf, ruhig gestellte Knöpfe tun nichts
    tote = [(x["groesse"], x["zustand"], x["tote"], x["werbend"]) for x in s if x.get("gefunden") and (x["tote"] or x["werbend"] != 1)]
    still_schlecht = [x for x in d["still"] if not (x["gefunden"] and x["bleibt"] and x.get("auflage_weg", True))]
    angeschnitten = [(x["groesse"], x["zustand"], x["angeschnitten"]) for x in s if x.get("gefunden") and x["angeschnitten"]]
    halb = [(x["groesse"], x["zustand"], x["halb"]) for x in s if x.get("gefunden") and x["halb"]]
    sekunden = [(x["groesse"], x["zustand"]) for x in s if x.get("sekunden")] + [x for x in d["start"] if x["knopf"] != "Kurze Tour, fünf Schritte"]
    ticket = [(x["groesse"], x["zustand"]) for x in s if x.get("gefunden") and x["zustand"] == "3 nach Klick" and "gilt 5 Minuten" not in x["text_ganz"]]
    einladung = [(k["groesse"],) for k in d["ketten"] if not (k["heil"]["einladung"] and k["heil"]["knopf"] == "Ein Zeichen ändern" and "Probier es: Klick auf Ein Zeichen ändern." in k["heil"]["text"] and not k["kaputt"]["einladung"])]
    karte_schlecht = [(x["groesse"], x["schritt"], round(x["hoehe"])) for x in d["karten"] if not (x["ist"] and x["teile"] and x["zahlen"] and x["hoehe"] >= 150)]
    belege_schlecht = []
    for b in d["belege"]:
        v = b["vorher"]
        f = v["faktoren"]
        wirkung = ("Lässt sich nicht zurücknehmen." if f["unumkehrbar"] else "Lässt sich zurücknehmen.") + " " + ("Nach außen sichtbar." if f["oeffentlich_oder_kunde"] else "Bleibt intern.")
        # Kartenmuster 20.12.: die Zahl steht im Satz oben, Befund und Verlauf liegen unter "Alles ansehen"
        gut = (v["sichtbar"] == ["Diff", "Wirkung", "Prüfungen", "Empfehlung"] and v["kern"] and v["alles_zu"] and v["vorschau"] and v["diff_zu"] and v["verlauf_zu"] and not v["schalter"]
               and wirkung in v["wirkung"] and b["zeile"]
               and f"dass {v['gruen']} Prüfungen grün sind" in v["text"])
        if not gut:
            belege_schlecht.append((b["groesse"], v, b["zeile"]))
    schluss_schlecht = [x for x in d["schluss"] if not (x["aktionen"] == 1 and x["ende"] == 1 and x["beenden"] == 1 and x["im_bild"] and x["passt"] and x["demo"] and x["frage"] and x["zeilen"] == 5 and x["lauf"]
                                                      and not x["fachwort"] and not x["mail"] and not x["trenner"])]
    unsauber = [(x["groesse"], x["weg"]) for x in d["aufraeumen"] if not x["ok"]]
    ok = (not halb and not tote and len(d["still"]) == 6 and not still_schlecht and not angeschnitten and not sekunden and not ticket and not einladung and len(s) == 24 and not schlecht and not klick_fehlt and not ohne_ergebnis and not trenner and not text_schlecht and len(d["ketten"]) == 3 and not kette_schlecht and len(d["karten"]) == 6 and not karte_schlecht and len(d["belege"]) == 3 and not belege_schlecht and len(d["schluss"]) == 3 and not schluss_schlecht
          and len(d["aufraeumen"]) == 9 and not unsauber and not d["fehler"])
    grund = (f"{len(s)} Zustände geprüft (8 je Größe, 390, 1440, 390 ohne Bewegung), nicht ganz sichtbar oder verdeckt: {schlecht}, "
             f"Freigeben nach eigenem Scrollen nicht frei im Streifen: {klick_fehlt}, Ergebnis nicht an der Karte: {ohne_ergebnis}, Trenner im Text: {trenner}, "
             f"nicht zwei Sätze, Fachwort, Leiste oder Frage falsch: {text_schlecht}, Kette falsch gerechnet oder gezeigt: {kette_schlecht}, Schritt 1 oder 2 nicht auf der großen Karte: {karte_schlecht}, Karte in Schritt 3 nicht nach Konzept (Zahl im Satz oben, Diff-Vorschau, Wirkung, Prüfungen, Empfehlung, Befund und Verlauf unter Alles ansehen, Diff und Prüfungen aufklappbar): {belege_schlecht}, "
             f"toter oder zweiter werbender Knopf im Ziel: {tote}, ruhig gestellter Knopf tut doch etwas: {still_schlecht}, Textzeile unter der Rahmenkante: {angeschnitten}, Textzeile halb unter der Reiterleiste: {halb}, Sekundenzahl in Knopf oder Tour: {sekunden}, "
             f"Ticket ohne 5 Minuten: {ticket}, Einladung in Schritt 5 fehlt: {einladung}, "
             f"Schluss mit Fehler: {schluss_schlecht}, nicht aufgeräumt ({len(d['aufraeumen'])} Wege): {unsauber}, JS-Fehler: {d['fehler']}")
    return {"ok": ok, "grund": grund}


if __name__ == "__main__":
    if "--stoppuhr" in sys.argv:
        d = _lauf(4000)
        print(f"Stoppuhr 390 mit 4 s Lesepause je Schritt: {d['dauer_ms'] / 1000:.1f} s")
    else:
        ergebnis = pruefe_tour()
        print(ergebnis)
        sys.exit(0 if ergebnis["ok"] else 1)
