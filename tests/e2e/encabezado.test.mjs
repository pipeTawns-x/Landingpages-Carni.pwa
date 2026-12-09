/**
 * E2E, browser layer (headless Brave): section 1 of the 2026-12-01 design prompt, the store
 * header, the same on the three Django pages. Each test is one request of Eduardo's, with its
 * Engram number (#3590 prompt, #3421 Louis Vuitton header and Contacto panel, #501 black after
 * scroll, #720 and #3411 the logo):
 * - left: menu and search; centre: the logo; right: Contacto, account, cart; no weather;
 * - transparent over the film (landing), black once the page scrolls, never white, and black
 *   from the top where there is no film (/productos/, /acceso/);
 * - the logo: white spaced capitals, a gold subtitle with a line on each side, text and no image;
 * - the Contacto panel: tel:, mailto:, WhatsApp, «Contáctanos» to the landing's contact section
 *   and the FAQ, all equal to backend/ventas/negocio.py;
 * - the cart drawer: «Tu pedido», its empty state and its lines, Escape closes it and the focus
 *   goes back to the cart button.
 * Skips without Brave or without the preview (CARNI_E2E_URL, default 127.0.0.1:8010).
 */
import { after, before, describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { BASE, previewIsUp } from './cliente.mjs';
import { braveIsInstalled, openBrave } from './brave.mjs';

const skip = !braveIsInstalled() ? 'Brave is not installed' : !(await previewIsUp()) ? 'preview not running' : false;
const PAGES = ['/', '/productos/', '/acceso/'];
const SIZES = [
  { name: 'desktop', width: 1440, height: 900 },
  { name: 'phone', width: 390, height: 844 }
];
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** The business data, read from the one source the pages read (never edited here). */
const negocioSource = readFileSync(new URL('../../backend/ventas/negocio.py', import.meta.url), 'utf8');
const negocio = (key) => negocioSource.match(new RegExp(`"${key}":\\s*"([^"]+)"`))[1];
const NEGOCIO = {
  telefono: negocio('telefono'),
  telefono_href: negocio('telefono_href'),
  correo: negocio('correo'),
  whatsapp_href: negocio('whatsapp_href')
};

/** Luminance 0..1 of a computed `rgb()` or `rgba()` colour. */
const luminance = `(css) => {
  const [r, g, b] = css.match(/[\\d.]+/g).slice(0, 3).map(Number);
  return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255;
}`;

describe('section 1: the store header in Brave', { skip }, () => {
  let brave;
  before(async () => {
    brave = await openBrave();
  });
  after(() => brave?.close());

  // ---- Layout ------------------------------------------------------------------------------

  for (const size of SIZES) {
    for (const page of PAGES) {
      test(`${page} at ${size.width} px: ${size.width < 520 ? 'menu, search, logo, cart: Contacto and account live in the menu' : 'menu and search left, logo centre, Contacto, account and cart right'}, no weather`, async () => {
        await brave.visit(`${BASE}${page}`, size);
        const facts = await brave.evaluate(`(() => {
          const header = document.getElementById('mainHeader');
          const centre = (el) => { const b = el.getBoundingClientRect(); return b.left + b.width / 2; };
          const parts = {
            menu: document.getElementById('menuToggle'),
            search: document.getElementById('searchBtn'),
            logo: header.querySelector('.site-header__wordmark'),
            contact: document.getElementById('contactBtn'),
            account: header.querySelector('a[href="/acceso/"]'),
            cart: document.getElementById('cartBtn')
          };
          const shown = (el) => el.getBoundingClientRect().width > 0;
          const visibleParts = Object.fromEntries(Object.entries(parts).filter(([, el]) => shown(el)));
          const xs = Object.fromEntries(Object.entries(visibleParts).map(([k, el]) => [k, Math.round(centre(el))]));
          const logo = parts.logo.getBoundingClientRect();
          const right = shown(parts.contact) ? parts.contact : parts.cart;
          const neighbours = [parts.search, right].map((el) => el.getBoundingClientRect());
          return {
            xs,
            hidden: Object.keys(parts).filter((k) => !shown(parts[k])),
            logoOffCentre: Math.abs(centre(parts.logo) - innerWidth / 2),
            clear: neighbours[0].right <= logo.left + 1 && logo.right <= neighbours[1].left + 1,
            overflow: document.documentElement.scrollWidth > innerWidth,
            weather: /\\d\\s*°|clima|weather/i.test(document.body.textContent) || Boolean(document.querySelector('[data-weather], .weather, .clima'))
          };
        })()`);
        const { xs } = facts;
        if (size.width < 520) {
          assert.deepEqual(facts.hidden.sort(), ['account', 'contact'], 'a phone bar holds only menu, search and cart (capture 04)');
          assert.ok(xs.menu < xs.search && xs.search < xs.logo && xs.logo < xs.cart, `order ${JSON.stringify(xs)}`);
        } else {
          assert.deepEqual(facts.hidden, [], 'every button shows from 520 px');
          assert.ok(xs.menu < xs.search && xs.search < xs.logo && xs.logo < xs.contact && xs.contact < xs.account && xs.account < xs.cart, `order ${JSON.stringify(xs)}`);
        }
        assert.ok(facts.logoOffCentre <= 2, `the logo is centred (${facts.logoOffCentre}px off)`);
        assert.equal(facts.clear, true, 'the logo touches neither the search nor Contacto');
        assert.equal(facts.overflow, false, 'no horizontal scroll');
        assert.equal(facts.weather, false, 'no weather anywhere');
      });
    }
  }

  // ---- The logo (#3411, #720) --------------------------------------------------------------

  for (const size of SIZES) {
    test(`the logo at ${size.width} px is text: white spaced CARNICERÍA over a gold subtitle with a line each side, no image`, async () => {
      await brave.visit(`${BASE}/productos/`, size);
      const facts = await brave.evaluate(`(() => {
        const lum = ${luminance};
        const link = document.querySelector('.site-header__wordmark');
        const name = link.querySelector('.site-wordmark__name');
        const tag = link.querySelector('.site-wordmark__tag');
        const rules = [...link.querySelectorAll('.site-wordmark__rule')];
        const box = (el) => el?.getBoundingClientRect();
        const t = tag && getComputedStyle(tag);
        const n = name && getComputedStyle(name);
        return {
          images: link.querySelectorAll('img, picture, svg').length,
          name: name?.textContent.trim(),
          tag: tag?.textContent.trim(),
          nameLum: n ? lum(n.color) : null,
          nameSpacing: n ? parseFloat(n.letterSpacing) / parseFloat(n.fontSize) : 0,
          tagColour: t?.color,
          tagVisible: Boolean(tag) && t.display !== 'none' && box(tag).width > 0,
          rules: rules.length,
          rulesBothSides: rules.length === 2 && box(rules[0]).right <= box(tag).left + box(rules[0]).width + 24 && box(rules[0]).left < box(rules[1]).left,
          ruleHeight: rules[0] ? box(rules[0]).height : null,
          ruleWidth: rules[0] ? box(rules[0]).width : null,
          label: link.getAttribute('aria-label'),
          legacy: /fuego|mezquite|toro/i.test(link.textContent)
        };
      })()`);
      assert.equal(facts.images, 0, 'the wordmark is typeset, not a picture');
      assert.equal(facts.name, 'CARNICERÍA');
      assert.equal(facts.tag, 'EL SEÑOR DE LA MISERICORDIA');
      assert.ok(facts.nameLum > 0.85, `white capitals (luminance ${facts.nameLum})`);
      assert.ok(facts.nameSpacing >= 0.18, `spaced letters (${facts.nameSpacing}em)`);
      assert.equal(facts.tagColour, 'rgb(228, 209, 176)', 'the subtitle is gold #E4D1B0');
      assert.equal(facts.rules, 2, 'a line on each side of the subtitle');
      assert.equal(facts.legacy, false, 'no «Fuego y Mezquite», no bull');
      assert.match(facts.label, /Carnicería El Señor de La Misericordia/);
      assert.equal(facts.tagVisible, true, 'the full wordmark shows on every width, the phone included');
      assert.equal(facts.rulesBothSides, true, 'a line left and a line right of the subtitle');
      assert.equal(facts.ruleHeight, 1, 'lines of 1 px');
      assert.ok(facts.ruleWidth >= 8, `lines of a visible length (${facts.ruleWidth})`);
    });
  }


  // ---- The phone bar (capture 04): three buttons and the full wordmark -----------------------

  for (const page of PAGES) {
    test(`${page} at 390 px: the full wordmark with both lines sits between the search and the cart, centred, touching nothing`, async () => {
      await brave.visit(`${BASE}${page}`, { width: 390, height: 844 });
      const f = await brave.evaluate(`(() => {
        const box = (el) => el.getBoundingClientRect();
        const tag = document.querySelector('.site-wordmark__tag');
        const rules = [...document.querySelectorAll('.site-wordmark__rule')].map(box);
        const search = box(document.getElementById('searchBtn'));
        const cart = box(document.getElementById('cartBtn'));
        const t = box(tag);
        return {
          shown: getComputedStyle(tag).display !== 'none' && t.width > 0,
          fits: rules.length === 2 && rules[0].left >= search.right - 1 && rules[1].right <= cart.left + 1,
          centre: Math.abs(t.left + t.width / 2 - innerWidth / 2),
          fontSize: parseFloat(getComputedStyle(tag).fontSize),
          contactHidden: box(document.getElementById('contactBtn')).width === 0,
          accountHidden: box(document.querySelector('#mainHeader a[href="/acceso/"]')).width === 0
        };
      })()`);
      assert.equal(f.shown, true, 'the gold subtitle is visible at 390 px');
      assert.equal(f.fits, true, 'both lines fit between the search and the cart');
      assert.ok(f.centre <= 2, `centred (${f.centre}px off)`);
      assert.ok(f.fontSize >= 8, `legible (${f.fontSize}px)`);
      assert.equal(f.contactHidden && f.accountHidden, true, 'Contacto and the account button leave the bar');
    });

    test(`${page} at 390 px: Contacto is reachable from the menu, and so is the account`, async () => {
      await brave.visit(`${BASE}${page}`, { width: 390, height: 844 });
      await brave.evaluate("document.getElementById('menuToggle').focus(); document.getElementById('menuToggle').click()");
      await sleep(700);
      const menu = await brave.evaluate(`(() => {
        const menu = document.getElementById('site-menu');
        const entry = [...menu.querySelectorAll('.site-menu__link')].find((el) => el.textContent.trim() === 'Contacto');
        const account = [...menu.querySelectorAll('a')].find((a) => a.getAttribute('href') === '/acceso/');
        return { open: menu.matches(':popover-open'), contact: entry?.getAttribute('popovertarget') ?? null, account: Boolean(account) && account.getBoundingClientRect().width > 0 };
      })()`);
      assert.equal(menu.open, true);
      assert.equal(menu.contact, 'site-contact', 'the «Contacto» entry opens the contact panel');
      assert.equal(menu.account, true, 'the sign-in is one tap away in the menu');

      const at = await brave.evaluate(`(() => { const e = [...document.querySelectorAll('#site-menu .site-menu__link')].find((el) => el.textContent.trim() === 'Contacto'); const b = e.getBoundingClientRect(); return { x: b.left + b.width / 2, y: b.top + b.height / 2 }; })()`);
      await brave.clickAt(at.x, at.y);
      await sleep(800);
      const state = `(() => { const c = document.getElementById('site-contact'); const b = c.getBoundingClientRect(); return { contact: c.matches(':popover-open'), menu: document.getElementById('site-menu').matches(':popover-open'), covers: b.left <= 0 && b.right >= innerWidth }; })()`;
      const after = await brave.evaluate(state);
      assert.equal(after.contact, true, 'the contact panel opens');
      assert.equal(after.covers, true, 'on a phone it covers the whole screen, on top of the menu');

      // One step back each time: Escape closes the panel and leaves the menu, a second one closes the menu.
      await brave.press('Escape');
      assert.deepEqual(await brave.evaluate(state).then(({ contact, menu }) => ({ contact, menu })), { contact: false, menu: true });
      await brave.press('Escape');
      assert.equal((await brave.evaluate(state)).menu, false);
    });
  }

  // ---- The scrim over the film: the subtitle reads on a bright frame ---------------------------

  test('over the film a dark scrim runs from the top of the bar and fades out; once the bar is black it is gone', async () => {
    await brave.visit(`${BASE}/`, { width: 1440, height: 900 });
    const scrim = `(() => {
      const header = document.getElementById('mainHeader');
      const s = getComputedStyle(header, '::before');
      const first = s.backgroundImage.match(/rgba?\\([^)]*\\)/)?.[0] ?? '';
      const alpha = first ? Number(first.match(/[\\d.]+/g)[3] ?? 1) : 0;
      return {
        gradient: /linear-gradient/.test(s.backgroundImage),
        topAlpha: alpha,
        opacity: Number(s.opacity),
        reach: Math.round(parseFloat(s.height) - header.getBoundingClientRect().height),
        clicks: s.pointerEvents
      };
    })()`;
    const top = await brave.evaluate(scrim);
    assert.equal(top.gradient, true, 'a gradient');
    assert.ok(top.topAlpha >= 0.6, `dark enough at the top edge (alpha ${top.topAlpha})`);
    assert.equal(top.opacity, 1);
    assert.ok(top.reach >= 24, `it reaches below the bar so the subtitle sits inside it (${top.reach}px)`);
    assert.equal(top.clicks, 'none', 'it never takes a click');

    await brave.evaluate('window.scrollTo(0, 1400)');
    await sleep(900);
    assert.equal((await brave.evaluate(scrim)).opacity, 0, 'gone when the bar turns black');
  });

  // ---- The bar: transparent over the film, black after scroll, never white (#501) ----------

  const barFacts = `(() => {
    const lum = ${luminance};
    const header = document.getElementById('mainHeader');
    const layer = getComputedStyle(header, '::after');
    const own = getComputedStyle(header);
    const alpha = (css) => (css.match(/[\\d.]+/g)[3] === undefined ? 1 : Number(css.match(/[\\d.]+/g)[3]));
    return {
      layerOpacity: Number(layer.opacity),
      layerBg: layer.backgroundColor,
      layerLum: lum(layer.backgroundColor),
      ownAlpha: alpha(own.backgroundColor),
      ownLum: lum(own.backgroundColor),
      solid: header.classList.contains('is-solid')
    };
  })()`;

  for (const size of SIZES) {
    test(`the landing at ${size.width} px: transparent over the video, black after the scroll, never white`, async () => {
      await brave.visit(`${BASE}/`, size);
      const top = await brave.evaluate(barFacts);
      assert.equal(top.layerOpacity, 0, 'no black layer over the film');
      assert.equal(top.ownAlpha, 0, 'the bar itself is transparent');

      await brave.evaluate('window.scrollTo(0, 1400)');
      await sleep(900);
      const down = await brave.evaluate(barFacts);
      assert.equal(down.solid, true, 'is-solid after the film leaves');
      assert.equal(down.layerOpacity, 1, 'the black layer is fully in');
      assert.ok(down.layerLum < 0.1, `black, not white (${down.layerBg})`);
      assert.ok(down.ownAlpha === 0 || down.ownLum < 0.1, 'whatever the bar paints itself is black too');
    });
  }

  for (const page of ['/productos/', '/acceso/']) {
    for (const size of SIZES) {
      test(`${page} at ${size.width} px: no film behind the header, so it is solid black from the very top`, async () => {
        await brave.visit(`${BASE}${page}`, size);
        const top = await brave.evaluate(barFacts);
        assert.equal(top.layerOpacity, 1, 'the black layer is in at scroll 0');
        assert.ok(top.layerLum < 0.1, `black (${top.layerBg})`);

        await brave.evaluate('window.scrollTo(0, 600)');
        await sleep(700);
        const down = await brave.evaluate(barFacts);
        assert.equal(down.layerOpacity, 1);
        assert.ok(down.layerLum < 0.1);
      });
    }
  }

  // ---- The Contacto panel (#3421) ----------------------------------------------------------

  const panelFacts = `(() => {
    const panel = document.getElementById('site-contact');
    const links = [...panel.querySelectorAll('a[href]')].map((a) => ({ href: a.getAttribute('href'), text: a.textContent.replace(/\\s+/g, ' ').trim() }));
    const close = panel.querySelector('[popovertargetaction="hide"]');
    const box = panel.getBoundingClientRect();
    return {
      open: panel.matches(':popover-open'),
      links,
      text: panel.textContent.replace(/\\s+/g, ' '),
      close: Boolean(close) && close.getBoundingClientRect().width >= 44,
      inView: box.right <= innerWidth + 1 && box.left >= -1 && box.bottom <= innerHeight + 1,
      title: panel.querySelector('.site-contact__title')?.textContent.trim(),
      rows: panel.querySelectorAll('.site-contact__list li').length,
      address: links.some((l) => /google\\.com\\/maps/.test(l.href)) || [...panel.querySelectorAll('strong')].some((el) => el.textContent.trim() === 'Dirección'),
      hoursBanner: Boolean(panel.querySelector('.site-contact__lead')),
      focused: document.activeElement?.id ?? ''
    };
  })()`;

  for (const page of PAGES) {
    for (const size of SIZES) {
      test(`${page} at ${size.width} px: Contacto opens a panel with phone, e-mail, WhatsApp, «Contáctanos» and the FAQ, from negocio.py`, async () => {
        await brave.visit(`${BASE}${page}`, size);
        // From 520 px the bar's own button opens the panel; under it, the menu's «Contacto» entry does.
        const viaBar = size.width >= 520;
        await brave.evaluate(
          viaBar
            ? "document.getElementById('contactBtn').focus(); document.getElementById('contactBtn').click()"
            : "document.querySelector('#site-menu [popovertarget=\"site-contact\"]').click()"
        );
        await sleep(700);
        const f = await brave.evaluate(panelFacts);
        const hrefs = f.links.map((l) => l.href);
        assert.equal(f.open, true, 'the button opens the panel');
        assert.ok(hrefs.includes(NEGOCIO.telefono_href), `tel link ${NEGOCIO.telefono_href}`);
        assert.ok(f.text.includes(NEGOCIO.telefono), 'the phone is written out');
        assert.ok(hrefs.includes(`mailto:${NEGOCIO.correo}`), 'mailto link');
        assert.ok(f.text.includes(NEGOCIO.correo), 'the e-mail is written out');
        assert.ok(hrefs.includes(NEGOCIO.whatsapp_href), 'WhatsApp link');
        const contactanos = f.links.find((l) => l.text.startsWith('Contáctanos'));
        assert.ok(contactanos, '«Contáctanos» is a link');
        assert.equal(contactanos.href, '/#contacto', 'it leads to the contact section of the landing');
        assert.ok(hrefs.includes('/#preguntas'), 'the FAQ link');
        assert.equal(f.title, 'Contacto', 'the panel is titled «Contacto», so «Contáctanos» is not said twice');
        assert.equal(f.rows, 5, 'five rows: phone, e-mail, WhatsApp, «Contáctanos», FAQ');
        assert.equal(f.address, false, 'no «Dirección» row');
        assert.equal(f.hoursBanner, false, 'no hours banner');
        assert.match(f.text, /Preguntas frecuentes/);
        assert.equal(f.close, true, 'a 44 px close button');
        assert.equal(f.inView, true, 'the panel fits the screen');

        await brave.press('Escape');
        const closed = await brave.evaluate(panelFacts);
        assert.equal(closed.open, false, 'Escape closes it');
        if (viaBar) assert.equal(closed.focused, 'contactBtn', 'the focus goes back to Contacto');
      });
    }
  }

  test('«Contáctanos» on the landing closes the panel and scrolls to the contact section', async () => {
    await brave.visit(`${BASE}/`, { width: 1440, height: 900 });
    await brave.evaluate("document.getElementById('contactBtn').click()");
    await sleep(600);
    const at = await brave.evaluate(`(() => { const a = [...document.querySelectorAll('#site-contact a')].find((l) => /Contáctanos/.test(l.textContent)); const b = a.getBoundingClientRect(); return { x: b.left + b.width / 2, y: b.top + b.height / 2 }; })()`);
    await brave.clickAt(at.x, at.y);
    await sleep(1800);
    const f = await brave.evaluate(`({ open: document.getElementById('site-contact').matches(':popover-open'), top: Math.round(document.getElementById('contacto').getBoundingClientRect().top), scrolled: scrollY > 600 })`);
    assert.equal(f.open, false, 'the panel closes so the section is not hidden behind it');
    assert.equal(f.scrolled, true, 'the page went down');
    assert.ok(f.top < 450, `the contact section is on screen (top ${f.top})`);
  });

  // ---- The cart drawer ---------------------------------------------------------------------

  const drawerFacts = `(() => {
    const dialog = document.getElementById('bolsa');
    const q = (s) => dialog.querySelector(s);
    const box = dialog.getBoundingClientRect();
    const lines = [...dialog.querySelectorAll('.bolsa__linea')];
    const first = lines[0];
    const targets = [...dialog.querySelectorAll('button, a[href]')].filter((el) => el.getBoundingClientRect().width > 0);
    return {
      open: dialog.matches(':modal'),
      title: q('#bolsa-titulo')?.textContent.trim(),
      count: q('.bolsa__cuenta')?.textContent.trim(),
      empty: Boolean(q('.bolsa__vacio')),
      emptyText: q('.bolsa__vacio')?.textContent.replace(/\\s+/g, ' ').trim(),
      emptyIcon: Boolean(q('.bolsa__vacio svg')),
      emptyIconBox: q('.bolsa__vacio-icono') ? (() => { const c = getComputedStyle(q('.bolsa__vacio-icono')); return { radius: c.borderTopLeftRadius, border: c.borderTopWidth, bg: c.backgroundColor }; })() : null,
      tile: first?.querySelector('.bolsa__inicial') ? { text: first.querySelector('.bolsa__inicial').textContent.trim(), shown: first.querySelector('.bolsa__inicial').getBoundingClientRect().width > 0 } : null,
      catalogue: [...dialog.querySelectorAll('a[href]')].some((a) => a.getAttribute('href') === '/productos/' && a.getBoundingClientRect().width > 0),
      primary: q('.bolsa__principal')?.textContent.trim(),
      payLink: Boolean([...dialog.querySelectorAll('a[href="/carrito/"]')].find((a) => a.getBoundingClientRect().width > 0)),
      lines: lines.length,
      firstName: first?.querySelector('.bolsa__nombre')?.textContent.trim(),
      firstAmount: first?.querySelector('.bolsa__cantidad')?.textContent.trim(),
      firstImage: first?.querySelector('img') ? { w: first.querySelector('img').getAttribute('width'), h: first.querySelector('img').getAttribute('height') } : null,
      removeLabel: first?.querySelector('.bolsa__quitar')?.getAttribute('aria-label'),
      removeSize: first ? Math.round(first.querySelector('.bolsa__quitar').getBoundingClientRect().width) : null,
      summary: Boolean(q('.bolsa__resumen')),
      summaryText: q('.bolsa__resumen')?.textContent.replace(/\\s+/g, ' ').trim(),
      smallTargets: targets.filter((el) => { const b = el.getBoundingClientRect(); return b.width < 44 || b.height < 44; }).map((el) => el.className || el.tagName),
      inView: box.right <= innerWidth + 1 && box.bottom <= innerHeight + 1 && box.left >= -1,
      overflow: dialog.scrollWidth > dialog.clientWidth,
      badge: document.querySelector('#cartBtn [data-cart-count]')?.textContent.trim() ?? null,
      focused: document.activeElement?.id ?? ''
    };
  })()`;

  for (const size of SIZES) {
    test(`the cart drawer at ${size.width} px, empty: «Tu pedido», an invitation to the catalogue, Escape closes and the focus returns to the cart button`, async () => {
      await brave.visit(`${BASE}/productos/`, size);
      await brave.evaluate("localStorage.clear(); document.getElementById('cartBtn').focus()");
      await brave.evaluate("document.getElementById('cartBtn').click()");
      await sleep(700);
      const f = await brave.evaluate(drawerFacts);
      assert.equal(f.open, true, 'a modal dialog');
      assert.equal(f.title, 'Tu pedido');
      assert.equal(f.count, 'Sin productos');
      assert.equal(f.empty, true);
      assert.match(f.emptyText, /Tu carrito está vacío\./);
      assert.equal(f.emptyIcon, true, 'an icon in the empty state, not a grey line');
      assert.deepEqual(f.emptyIconBox, { radius: '0px', border: '0px', bg: 'rgba(0, 0, 0, 0)' }, 'the icon stands alone: no circle around it');
      assert.equal(f.catalogue, true, 'a visible way to the catalogue');
      assert.equal(f.primary, 'Seguir comprando', 'with nothing to pay, the main action is the catalogue');
      assert.deepEqual(f.smallTargets, [], 'every control is at least 44 px');
      assert.equal(f.inView, true, 'inside the screen');

      await brave.press('Escape');
      const closed = await brave.evaluate(drawerFacts);
      assert.equal(closed.open, false, 'Escape closes the drawer');
      assert.equal(closed.focused, 'cartBtn', 'the focus goes back to the cart button');
    });
  }

  for (const size of SIZES) {
    test(`the cart drawer at ${size.width} px, with a line: photo, name, amount, remove, summary and the way to pay`, async () => {
      await brave.visit(`${BASE}/productos/`, size);
      const status = await brave.evaluate(`(async () => {
        const token = document.querySelector('[data-csrf]').value;
        const href = [...document.querySelectorAll('a[href]')].map((a) => a.getAttribute('href')).find((h) => /^\\/productos\\/\\d+\\/$/.test(h));
        const response = await fetch('/carrito/agregar/' + href.match(/\\d+/)[0] + '/', {
          method: 'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded', 'X-CSRFToken': token },
          body: new URLSearchParams({ mode: 'weight', amount: '1', unit: 'kg', csrfmiddlewaretoken: token })
        });
        return response.status;
      })()`);
      assert.ok(status < 400, `the line was added (${status})`);

      await brave.visit(`${BASE}/productos/`, size);
      await brave.evaluate("document.getElementById('cartBtn').click()");
      await sleep(700);
      const f = await brave.evaluate(drawerFacts);
      assert.equal(f.open, true);
      assert.equal(f.count, '1 producto');
      assert.equal(f.lines, 1);
      assert.ok(f.firstName && f.firstName.length > 1, 'the product name');
      assert.match(f.firstAmount, /1 kg/);
      assert.ok(f.firstImage && f.firstImage.w && f.firstImage.h, 'the photo declares its size');
      assert.match(f.removeLabel, /^Quitar .+ del pedido$/);
      assert.ok(f.removeSize >= 44, `remove is a 44 px target (${f.removeSize})`);
      assert.equal(f.summary, true, 'a summary block');
      assert.match(f.summaryText, /1 producto/);
      assert.match(f.summaryText, /peso real/i, 'it says the final price comes with the real weight');
      assert.equal(f.payLink, true, 'the way to the cart and the payment');
      assert.equal(f.primary, 'Ver carrito y pagar', 'the main action is to pay');
      assert.equal(f.badge, '1', 'the header counts the line');
      assert.equal(f.tile?.shown, false, 'the photo is there, so the fallback tile stays out of sight');

      // A photo that does not load leaves a tile with the product's initial, never an empty square.
      await brave.evaluate("document.querySelector('.bolsa__foto img').src = '/img/no-existe-seccion-1.webp'");
      await sleep(900);
      const broken = await brave.evaluate(drawerFacts);
      assert.equal(broken.tile?.shown, true, 'the fallback tile shows when the photo fails');
      assert.equal(broken.tile?.text, f.firstName.charAt(0).toUpperCase(), "the tile carries the product's initial");
      assert.deepEqual(f.smallTargets, [], 'every control is at least 44 px');
      assert.equal(f.overflow, false, 'nothing scrolls sideways');

      await brave.press('Escape');
      const closed = await brave.evaluate(drawerFacts);
      assert.equal(closed.open, false);
      assert.equal(closed.focused, 'cartBtn');

      // Leave the session as it was found.
      await brave.evaluate(`(async () => {
        const token = document.querySelector('[data-csrf]').value;
        const pk = document.querySelector('.bolsa__linea form')?.getAttribute('action');
        if (pk) await fetch(pk, { method: 'POST', redirect: 'manual', headers: { 'Content-Type': 'application/x-www-form-urlencoded', 'X-CSRFToken': token }, body: new URLSearchParams({ csrfmiddlewaretoken: token, next: '/productos/' }) });
      })()`);
    });
  }
});
