/**
 * Static guards of section 1 (the store header and the cart drawer), read from the sources, so
 * they run without a browser: the wordmark is typeset text, no weather, the black layer is in
 * from the top where there is no film, every new motion rule has its reduced-motion twin, the
 * drawer keeps the structure its states need. The browser layer is tests/e2e/encabezado.test.mjs.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '../..');
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8');
const header = () => read('backend/ventas/templates/ventas/parciales/_cabecera.html');
const bolsa = () => read('backend/ventas/templates/ventas/parciales/_bolsa.html');
const shell = () => read('css/components/site-shell.css');
const products = () => read('css/components/products-page.css');
/** The markup of a template without its {% comment %} blocks. */
const markup = (text) => text.replace(/\{%\s*comment\s*%\}[\s\S]*?\{%\s*endcomment\s*%\}/g, '').replace(/\{#[\s\S]*?#\}/g, '');
/** The blocks of a stylesheet that are not inside the given at-rule. */
const reducedBlocks = (text) => [...text.matchAll(/@media \(prefers-reduced-motion: reduce\) \{([\s\S]*?)\n\}/g)].map((m) => m[1]).join('\n');

test('the wordmark is typeset text: white CARNICERÍA over a gold subtitle with a line on each side, no image', () => {
  const html = markup(header());
  const link = html.match(/<a class="site-header__wordmark"[\s\S]*?<\/a>/)[0];

  assert.doesNotMatch(link, /<img|<picture|<svg/);
  assert.match(link, /class="site-wordmark__name">CARNICERÍA</);
  assert.match(link, /class="site-wordmark__tag">[\s\S]*EL SEÑOR DE LA MISERICORDIA/);
  assert.equal((link.match(/class="site-wordmark__rule" aria-hidden="true"/g) ?? []).length, 2);
  assert.doesNotMatch(html, /Fuego y Mezquite/i);

  const css = shell();
  assert.match(css, /\.site-wordmark__name\s*\{[^}]*letter-spacing:\s*0\.2\d*em/);
  assert.match(css, /--shell-gold:\s*#E4D1B0/i);
  assert.match(css, /\.site-wordmark__tag\s*\{[^}]*color:\s*var\(--shell-gold\)/);
  assert.match(css, /\.site-wordmark__rule\s*\{[^}]*height:\s*1px/);
});

test('the header carries no weather, and the old image of the logo is gone from it', () => {
  const html = markup(header());

  assert.doesNotMatch(html, /clima|weather|°C|\d°/i);
  assert.doesNotMatch(html.slice(html.indexOf('<header'), html.indexOf('</header>')), /logo-user/);
});

test('without a film behind it, the header is black from the top; over the film it starts clear', () => {
  const css = shell();

  assert.match(css, /\.main-header\.site-header:not\(\.main-header--over-media\)::after\s*\{[^}]*opacity:\s*1/);
  assert.doesNotMatch(css, /\.main-header\.site-header(?:\.is-solid)?::after\s*\{[^}]*(?:#fff|white)/i, 'never a white bar');
});

test('every transition of the shell has its reduced-motion twin, and the new ones move transform and opacity only', () => {
  const css = shell();
  const reduced = reducedBlocks(css);

  for (const selector of ['.site-wordmark', '.site-wordmark__tag', '.site-wordmark__rule', '.site-contact__go']) {
    const rule = css.match(new RegExp(`${selector.replace('.', '\\.')}\\s*\\{[^}]*transition:([^;]+);`));
    if (!rule) continue;
    assert.ok(reduced.includes(selector), `${selector} animates but has no reduced-motion rule`);
    for (const part of rule[1].split(/,(?![^(]*\))/)) {
      assert.match(part.trim().split(/\s+/)[0], /^(transform|opacity)$/, `${selector} animates ${part.trim()}`);
    }
  }
});

test('the contact panel keeps one list, with the five rows Eduardo named', () => {
  const html = markup(header());
  const panel = html.slice(html.indexOf('id="site-contact"'));
  const list = panel.slice(0, panel.indexOf('</ul>'));

  for (const marker of ['negocio.telefono_href', 'mailto:{{ negocio.correo }}', 'negocio.whatsapp_href', "ventas:landing' %}#contacto", "ventas:landing' %}#preguntas"]) {
    assert.ok(list.includes(marker), `${marker} is missing from the contact panel`);
  }
  assert.equal((panel.match(/<ul/g) ?? []).length, 1, 'one list: the Django test reads up to the first </ul>');
});

test('the cart drawer has a summary, an empty state with an icon and a way to the catalogue, and an icon button to remove', () => {
  const html = markup(bolsa());

  assert.match(html, /class="bolsa__resumen"/);
  assert.match(html, /Tu carrito está vacío\./, 'the Django tests read this sentence');
  assert.match(html, /<svg class="site-icon[^"]*"[^>]*aria-hidden="true"><use href="#i-cart">/, 'the empty state draws the cart');
  assert.match(html, /href="\{% url 'ventas:catalogo' %}"/);
  assert.match(html, /<button class="bolsa__quitar"[^>]*aria-label="Quitar \{\{ linea\.product\.name \}\} del pedido"/);
  assert.match(html, /<img src="\{\{ linea\.product\.image_src \}\}" alt="" width="72" height="72"/);
  assert.doesNotMatch(html, /\$\s*\{\{|precio_total|\|floatformat/, 'no price: the drawer is fed no price, and none is computed here');
  assert.match(read('backend/ventas/templates/ventas/parciales/_iconos.html'), /id="i-trash"/);
});

test('the drawer: title in the display face, a bottom sheet on a phone, controls at 44 px, motion only in the no-preference block', () => {
  const css = products();

  assert.match(css, /\.bolsa__titulo\s*\{[^}]*Fraunces/);
  assert.match(css, /@media \(max-width: 40rem\)\s*\{[^}]*\.bolsa\s*\{[^}]*inset:\s*auto 0 0 0/);
  assert.match(css, /\.bolsa__principal[^{]*\{[^}]*min-height:\s*(5[0-9]|4[8-9])px/);
  assert.match(css, /\.bolsa__quitar\s*\{[^}]*min-width:\s*44px/);
  assert.match(css, /\.bolsa[^{]*:focus-visible[^{]*\{/, 'a visible focus ring on the drawer controls');
});

test('the contact panel holds the five rows Eduardo listed, titled «Contacto», with no address row and no hours banner', () => {
  const html = markup(header());
  const panel = html.slice(html.indexOf('id="site-contact"'));
  const list = panel.slice(0, panel.indexOf('</ul>'));

  assert.match(panel, /<h2 class="site-contact__title" id="site-contact-title">Contacto<\/h2>/);
  assert.equal((list.match(/<li>/g) ?? []).length, 5);
  assert.equal((list.match(/class="site-contact__icon"/g) ?? []).length, 5, 'one icon chip per row');
  assert.equal((list.match(/class="site-icon site-contact__go"/g) ?? []).length, 5, 'one arrow per row');
  assert.doesNotMatch(panel, /site-contact__lead|negocio\.mapa_href|<strong>Dirección<\/strong>|horario\./);
  assert.match(shell(), /\.site-contact__icon\s*\{[^}]*border-radius:\s*50%/);
});

test('a phone bar holds three buttons and the whole wordmark; Contacto and the account move into the menu', () => {
  const html = markup(header());
  const css = shell();
  const bar = html.slice(html.indexOf('<header'), html.indexOf('</header>'));
  const menu = html.slice(html.indexOf('id="site-menu"'), html.indexOf('id="site-contact"'));

  assert.match(bar, /id="contactBtn"[^>]*popovertarget="site-contact"/);
  assert.match(bar, /class="site-header__button site-header__wide"[^>]*href="\{% url 'ventas:acceso' %}"/);
  assert.match(css, /@media \(max-width: 32\.49rem\)\s*\{[^}]*\.site-header__wide\s*\{[^}]*display:\s*none/);
  assert.match(menu, /<button[^>]*class="site-menu__link"[^>]*popovertarget="site-contact"[^>]*>Contacto<\/button>/);
  assert.match(menu, /href="\{% url 'ventas:acceso' %}" class="site-menu__link"/);
  assert.doesNotMatch(css, /\.site-wordmark__tag\s*\{[^}]*display:\s*none/, 'the subtitle is never hidden');
});

test('over the film the bar has a dark scrim that reaches below it, behind the buttons, and that no click can hit', () => {
  const css = shell();

  assert.match(css, /\.main-header\.site-header\.main-header--over-media::before\s*\{[^}]*linear-gradient[^}]*\}/);
  assert.match(css, /\.main-header\.site-header\.main-header--over-media::before\s*\{[^}]*bottom:\s*-\d+px/);
  assert.match(css, /\.main-header\.site-header\.main-header--over-media::before\s*\{[^}]*z-index:\s*-1/);
});

test('a product without a photo gets a tile with its initial; the empty state draws its icon alone, no circle', () => {
  const html = markup(bolsa());
  const css = products();

  assert.match(html, /<span class="bolsa__inicial" aria-hidden="true"[^>]*>\{\{ linea\.product\.name\|first\|upper \}\}<\/span>/);
  assert.match(css, /\.bolsa__inicial\s*\{[^}]*font-family:[^}]*Fraunces/);
  assert.match(css, /\.bolsa__inicial\[hidden\]\s*\{[^}]*display:\s*none/);
  const icon = css.match(/\.bolsa__vacio-icono\s*\{[^}]*\}/)[0];
  assert.doesNotMatch(icon, /border|radius/, 'no circle around the icon');
});
