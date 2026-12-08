/**
 * E2E, browser layer (headless Brave): every public page at a phone and a desktop width keeps
 * the header's buttons on screen, never scrolls sideways, keeps the assistant's button in the
 * corner, and stays inside the Core Web Vitals budget (LCP 2.5 s, CLS 0.1). Skips without Brave
 * or without the preview.
 */
import { after, before, describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { BASE, previewIsUp } from './cliente.mjs';
import { braveIsInstalled, openBrave } from './brave.mjs';

const skip = !braveIsInstalled() ? 'Brave is not installed' : !(await previewIsUp()) ? 'preview not running' : false;
const PAGES = ['/', '/productos/', '/acceso/', '/carrito/'];
const SIZES = [
  { name: 'phone', width: 390, height: 844 },
  { name: 'desktop', width: 1440, height: 900 }
];

describe('public pages in Brave', { skip }, () => {
  let brave;
  before(async () => {
    brave = await openBrave();
  });
  after(() => brave?.close());

  for (const size of SIZES) {
    for (const page of PAGES) {
      test(`${page} at ${size.width} px`, async () => {
        await brave.visit(`${BASE}${page}`, size);
        const facts = await brave.evaluate(`(() => {
          const inView = (selector) => {
            const box = document.querySelector(selector)?.getBoundingClientRect();
            return Boolean(box) && box.width > 0 && box.left >= 0 && box.right <= innerWidth && box.top >= 0;
          };
          const fab = document.getElementById('chatToggle')?.getBoundingClientRect();
          return {
            overflow: document.documentElement.scrollWidth > innerWidth,
            header: (innerWidth < 520 ? ['#menuToggle', '#searchBtn', '#cartBtn'] : ['#menuToggle', '#searchBtn', '#contactBtn', '#cartBtn']).every(inView),
            fabGap: fab ? Math.round(innerHeight - fab.bottom) : null,
            lcp: Math.round(window.__lcp),
            cls: window.__cls
          };
        })()`);
        assert.equal(facts.overflow, false, 'no horizontal scroll');
        assert.equal(facts.header, true, 'menu, search, cart (and contact from 520 px) on screen');
        if (facts.fabGap !== null) assert.ok(facts.fabGap < 40, `assistant button in the corner (gap ${facts.fabGap})`);
        assert.ok(facts.lcp < 2500, `LCP ${facts.lcp} ms`);
        assert.ok(facts.cls < 0.1, `CLS ${facts.cls}`);
      });
    }
  }

  test('the goodbye page: the shutter ends down, Don Carlos in front, nothing off screen', async () => {
    await brave.visit(`${BASE}/hasta-pronto/`, { width: 390, height: 844 });
    await new Promise((resolve) => setTimeout(resolve, 1200));
    const facts = await brave.evaluate(`(() => {
      const shutter = document.querySelector('.despedida__cortina');
      const carlos = document.querySelector('.despedida__carlos').getBoundingClientRect();
      return {
        overflow: document.documentElement.scrollWidth > innerWidth,
        down: getComputedStyle(shutter).transform === 'matrix(1, 0, 0, 1, 0, 0)',
        carlosInView: carlos.top >= 0 && carlos.bottom <= innerHeight && carlos.width > 0,
        scripts: document.scripts.length
      };
    })()`);
    assert.deepEqual(facts, { overflow: false, down: true, carlosInView: true, scripts: 0 });
  });

  test('the goodbye page with reduced motion: the shutter is down from the first frame', async () => {
    await brave.visit(`${BASE}/hasta-pronto/`, { width: 390, height: 844, reduce: true });
    const facts = await brave.evaluate(`({
      running: document.getAnimations().length,
      transform: getComputedStyle(document.querySelector('.despedida__cortina')).transform
    })`);
    assert.deepEqual(facts, { running: 0, transform: 'none' });
  });

  test('the landing with reduced motion runs no CSS animation and keeps its content', async () => {
    await brave.visit(`${BASE}/`, { width: 1440, height: 900, reduce: true });
    const facts = await brave.evaluate(`({
      running: document.getAnimations().filter((a) => a.playState === 'running' && a.effect?.getTiming().iterations === Infinity).length,
      sections: ['ofertas', 'preguntas', 'contacto'].every((id) => document.getElementById(id))
    })`);
    assert.equal(facts.running, 0);
    assert.equal(facts.sections, true);
  });

  // ---- Section 0 (2026-12-01): the reviews carousel and the Louis Vuitton search ---------------

  const reviewsFacts = `(() => {
    const section = document.querySelector('#resenasReactRoot .review-wall');
    const lanes = [...section.querySelectorAll('[data-review-lane]')];
    const cards = [...section.querySelectorAll('ul:not([aria-hidden]) blockquote')];
    const tracks = lanes.map(lane => getComputedStyle(lane.querySelector('.review-wall__track')));
    return {
      lanes: lanes.length, cards: cards.length, unique: new Set(cards.map(el => el.textContent)).size,
      copies: section.querySelectorAll('ul[aria-hidden="true"]').length,
      live: section.querySelector('.review-wall__lanes').getAttribute('aria-live'),
      control: section.querySelector('button').getBoundingClientRect().height,
      paused: section.querySelector('button').getAttribute('aria-pressed'),
      disabled: section.querySelector('button').disabled,
      rating: /4[.,]7/.test(section.textContent) && /61/.test(section.textContent),
      profile: !!section.querySelector('a[href*="google.com/maps"]'),
      horizontalOverflow: document.documentElement.scrollWidth > innerWidth,
      accessible: lanes.every(lane => lane.tabIndex === 0 && getComputedStyle(lane).overflowX === 'auto'),
      transforms: tracks.map(track => track.transform),
      animation: tracks.map(track => track.animationName),
      directions: tracks.map(track => track.animationDirection),
      hygiene: /piso|embols|levant/i.test(section.textContent)
    };
  })()`;
  const showReviews = () => brave.evaluate("document.querySelector('[data-review-lane]').scrollIntoView({block:'center',behavior:'instant'})");
  for (const reduce of [false, true]) {
    for (const size of SIZES) {
      test(`reviews ribbons at ${size.name} (reduced motion: ${reduce})`, async () => {
        await brave.visit(`${BASE}/`, { ...size, reduce });
        await showReviews();
        await brave.move(0, 0);
        const facts = await brave.evaluate(reviewsFacts);
        assert.equal(facts.lanes, 2);
        assert.ok(facts.cards >= 7);
        assert.equal(facts.unique, facts.cards);
        assert.equal(facts.copies, reduce ? 0 : 2);
        assert.ok(facts.control >= 44);
        assert.equal(facts.live, 'off');
        assert.ok(facts.rating && facts.profile && !facts.hygiene && !facts.horizontalOverflow);
        assert.equal(facts.disabled, reduce);
        if (reduce) {
          assert.equal(facts.accessible, true);
          assert.deepEqual(facts.animation, ['none', 'none']);
        } else {
          assert.deepEqual(facts.directions, ['normal', 'reverse']);
          await new Promise(resolve => setTimeout(resolve, 320));
          const later = await brave.evaluate(reviewsFacts);
          for (let i = 0; i < 2; i++) assert.notEqual(later.transforms[i], facts.transforms[i]);
        }
      });
    }
  }

  const searchFacts = `(() => {
    const panel = document.getElementById('site-search');
    const header = document.getElementById('mainHeader').getBoundingClientRect();
    const input = panel.querySelector('input[type="search"]');
    const form = input.closest('form').getBoundingClientRect();
    const popin = panel.querySelector('[data-lupa-popin]');
    const popinStyle = popin ? getComputedStyle(popin) : null;
    const back = getComputedStyle(panel, '::backdrop');
    const box = panel.getBoundingClientRect();
    return {
      open: panel.matches(':popover-open'),
      headerBottom: Math.round(header.bottom),
      fieldTop: Math.round(form.top),
      fieldWidth: Math.round(form.width),
      fieldCentre: Math.round(form.left + form.width / 2),
      pill: parseFloat(getComputedStyle(input.closest('form')).borderTopLeftRadius) >= form.height / 2 - 1,
      panelHeight: Math.round(box.height),
      innerWidth: innerWidth,
      innerHeight: innerHeight,
      dim: back.backgroundImage + ' ' + back.backgroundColor,
      trends: /Búsquedas de tendencias/.test(panel.textContent),
      popin: Boolean(popin),
      popinMax: popinStyle?.maxHeight ?? null,
      popinHeight: popin ? Math.round(popin.getBoundingClientRect().height) : null,
      recents: panel.querySelectorAll('[data-lupa-recientes] li').length,
      close: Boolean(panel.querySelector('[data-search-close]')),
      brokenLinks: [...panel.querySelectorAll('a[href]')].filter((a) => /products\.html/.test(a.getAttribute('href'))).length
    };
  })()`;

  const open = async (path, size) => {
    await brave.visit(`${BASE}${path}`, size);
    await brave.evaluate(`document.getElementById('searchBtn').click()`);
    await new Promise((resolve) => setTimeout(resolve, 700));
  };

  for (const page of ['/', '/productos/', '/acceso/']) {
    for (const size of SIZES) {
      test(`${page} search at ${size.width} px: LV field under the header, popin, dimmed page`, async () => {
        await open(page, size);
        const f = await brave.evaluate(searchFacts);
        assert.equal(f.open, true, 'opens on the first click');
        assert.ok(f.fieldTop >= f.headerBottom - 1, `field under the header (${f.fieldTop} vs ${f.headerBottom})`);
        const expected = Math.min(640, size.width - 32);
        assert.ok(Math.abs(f.fieldWidth - expected) <= 2, `field is 40rem wide (${f.fieldWidth})`);
        assert.ok(Math.abs(f.fieldCentre - size.width / 2) <= 2, 'centred');
        assert.equal(f.pill, true, 'pill-shaped');
        assert.ok(f.panelHeight < f.innerHeight * 0.95, `not fullscreen (${f.panelHeight} of ${f.innerHeight})`);
        assert.match(f.dim, /rgba\(0, 0, 0, 0\.55\)/, 'page dimmed with rgba(0,0,0,.55)');
        assert.equal(f.trends, true, '«Búsquedas de tendencias»');
        assert.equal(f.popin, true, 'a suggestions popin');
        assert.notEqual(f.popinMax, 'none', 'the popin has a max-height');
        assert.ok(f.popinHeight <= Math.min(0.7 * f.innerHeight, 576) + 1, `popin max-height min(70vh, 36rem) (${f.popinHeight})`);
        assert.equal(f.close, true, 'a visible X');
        assert.equal(f.brokenLinks, 0, 'no products.html links');
      });
    }
  }

  test('the search closes with Escape, with the X and with a tap outside', async () => {
    await open('/', { width: 1440, height: 900 });
    await brave.press('Escape');
    assert.equal((await brave.evaluate(searchFacts)).open, false, 'Escape closes');

    await brave.evaluate(`document.getElementById('searchBtn').click()`);
    await new Promise((resolve) => setTimeout(resolve, 600));
    const x = await brave.evaluate(`(() => { const b = document.querySelector('#site-search [data-search-close]').getBoundingClientRect(); return { x: b.left + b.width / 2, y: b.top + b.height / 2 }; })()`);
    await brave.clickAt(x.x, x.y);
    assert.equal((await brave.evaluate(searchFacts)).open, false, 'the X closes');

    await brave.evaluate(`document.getElementById('searchBtn').click()`);
    await new Promise((resolve) => setTimeout(resolve, 600));
    await brave.clickAt(720, 880);
    assert.equal((await brave.evaluate(searchFacts)).open, false, 'a tap outside closes');
  });

  test('recent searches live in carni_busquedas_v1, at most five, and the results go to Django routes', async () => {
    await brave.visit(`${BASE}/`, { width: 1440, height: 900 });
    await brave.evaluate(`localStorage.setItem('carni_busquedas_v1', JSON.stringify(['uno', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete']))`);
    await open('/', { width: 1440, height: 900 });
    assert.equal((await brave.evaluate(searchFacts)).recents, 5, 'five recents shown, never seven');

    await brave.evaluate(`document.querySelector('#site-search input[type="search"]').focus()`);
    await brave.type('bis');
    await new Promise((resolve) => setTimeout(resolve, 900));
    const links = await brave.evaluate(`[...document.querySelectorAll('#site-search a[href]')].map((a) => a.getAttribute('href'))`);
    assert.ok(links.length > 0 && links.every((href) => href.startsWith('/')), `Django links (${links.slice(0, 3)})`);

    await brave.press('Enter');
    await new Promise((resolve) => setTimeout(resolve, 2500));
    const stored = await brave.evaluate(`JSON.parse(localStorage.getItem('carni_busquedas_v1'))`);
    assert.equal(stored.length, 5, 'capped at five');
    assert.equal(stored[0], 'bis', 'the last search first');
    assert.match(await brave.evaluate('location.pathname + location.search'), /^\/productos\/\?q=bis/);
  });

  // ---- Section 0, correction batch ----------------------------------------------------------

  const center = (selector) =>
    brave.evaluate(`(() => { const b = document.querySelector(${JSON.stringify(selector)}).getBoundingClientRect(); return { x: b.left + b.width / 2, y: b.top + b.height / 2 }; })()`);
  const active = () => brave.evaluate(`document.activeElement?.id || document.activeElement?.tagName`);
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  for (const way of ['Escape', 'the X', 'a tap outside']) {
    test(`closing the search with ${way} returns focus to #searchBtn`, async () => {
      await open('/', { width: 1440, height: 900 });
      if (way === 'Escape') await brave.press('Escape');
      if (way === 'the X') {
        const x = await center('#site-search [data-search-close]');
        await brave.clickAt(x.x, x.y);
      }
      if (way === 'a tap outside') await brave.clickAt(720, 880);
      await wait(300);
      assert.equal((await brave.evaluate(searchFacts)).open, false, 'closed');
      assert.equal(await active(), 'searchBtn', 'focus is back on the magnifier, not on <body>');
    });
  }

  test('with an empty field the popin opens straight on «Búsquedas de tendencias»', async () => {
    await open('/', { width: 1440, height: 900 });
    const text = await brave.evaluate(`document.getElementById('site-search').textContent`);
    assert.ok(!/Escribe al menos dos letras/.test(text), 'no instruction line in the empty state');
    assert.match(text, /Búsquedas de tendencias/);
  });

  test('without JavaScript the magnifier opens the native popover, its form goes to the catalogue, Escape returns focus', async () => {
    await brave.visit(`${BASE}/`, { width: 1440, height: 900, noScript: true });
    const at = await center('#searchBtn');
    await brave.clickAt(at.x, at.y);
    await wait(500);
    const facts = await brave.evaluate(`(() => { const p = document.getElementById('site-search'); return { open: p.matches(':popover-open'), scripts: document.getElementById('site-search').querySelector('form').action, trends: /Búsquedas de tendencias/.test(p.textContent), empty: !/Escribe al menos/.test(p.textContent) }; })()`);
    assert.equal(facts.open, true, 'native popover opened with no script');
    assert.match(facts.scripts, /\/productos\/$/);
    assert.equal(facts.trends && facts.empty, true);
    await brave.press('Escape');
    await wait(300);
    assert.equal(await active(), 'searchBtn', 'focus back on the magnifier with no script');

    await brave.evaluate(`document.getElementById('searchBtn').click()`);
    await wait(500);
    await brave.type('bis');
    await brave.press('Enter');
    await wait(2500);
    assert.match(await brave.evaluate('location.pathname + location.search'), /^\/productos\/\?q=bis/);
  });

  test('the search at 390 x 844: open, type, see results, close', async () => {
    await open('/', { width: 390, height: 844 });
    await brave.evaluate(`document.querySelector('#site-search input[type="search"]').focus()`);
    await brave.type('bis');
    await wait(900);
    const facts = await brave.evaluate(`(() => { const pop = document.querySelector('[data-lupa-popin]').getBoundingClientRect(); return { results: document.querySelectorAll('#site-search .site-search__result').length, fits: pop.left >= 0 && pop.right <= innerWidth && pop.bottom <= innerHeight, overflow: document.documentElement.scrollWidth > innerWidth }; })()`);
    assert.ok(facts.results > 0, 'suggestions on a phone');
    assert.equal(facts.fits, true, 'the popin fits the phone screen');
    assert.equal(facts.overflow, false);
    const x = await center('#site-search [data-search-close]');
    await brave.clickAt(x.x, x.y);
    assert.equal((await brave.evaluate(searchFacts)).open, false, 'the X closes it');
    assert.equal(await active(), 'searchBtn');
  });

  test('review ribbons pause on hover, respect deliberate pause and focus, and restart on request', async () => {
    await brave.visit(`${BASE}/`, { width: 1440, height: 900 });
    await showReviews();
    const card = await center('[data-review-lane]');
    await brave.move(card.x, card.y);
    await wait(100);
    const held = await brave.evaluate(reviewsFacts);
    await wait(320);
    assert.deepEqual((await brave.evaluate(reviewsFacts)).transforms, held.transforms);
    await brave.move(0, 0);
    await wait(320);
    assert.notDeepEqual((await brave.evaluate(reviewsFacts)).transforms, held.transforms);
    await brave.evaluate("document.querySelector('.review-wall__heading a').focus()");
    await brave.evaluate("document.activeElement.blur()");
    assert.equal((await brave.evaluate(reviewsFacts)).paused, 'true');
    assert.equal((await brave.evaluate(reviewsFacts)).accessible, true);
    await brave.evaluate("document.querySelector('.review-wall__pause').click()");
    assert.equal((await brave.evaluate(reviewsFacts)).copies, 2);
  });
});
