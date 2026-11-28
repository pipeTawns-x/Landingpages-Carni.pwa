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
            header: ['#menuToggle', '#searchBtn', '#contactBtn', '#cartBtn'].every(inView),
            fabGap: fab ? Math.round(innerHeight - fab.bottom) : null,
            lcp: Math.round(window.__lcp),
            cls: window.__cls
          };
        })()`);
        assert.equal(facts.overflow, false, 'no horizontal scroll');
        assert.equal(facts.header, true, 'menu, search, contact and cart on screen');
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
});
