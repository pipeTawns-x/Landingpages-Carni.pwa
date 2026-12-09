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

test('the cart drawer has a summary, an empty state with the cart illustration and a way to the catalogue, and an icon button to remove', () => {
  const html = markup(bolsa());

  assert.match(html, /class="bolsa__resumen"/);
  assert.match(html, /Tu carrito está vacío\./, 'the Django tests read this sentence');
  assert.match(html, /<img class="bolsa__vacio-foto" src="\/img\/comercio-v1\/vacio-carrito-800\.webp" alt=""/, 'the empty state shows the same illustration as the cart page');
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
  assert.match(bar, /class="site-header__button site-header__wide boton-cobre"[^>]*href="\{% url 'ventas:acceso' %}"/);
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

test('scroll keeps the shared bar height fixed while the subtitle fades upward, including reduced motion', () => {
  const css = shell();
  assert.match(css, /\.site-header\.is-compact \.site-wordmark__tag\s*\{[^}]*opacity:\s*0[^}]*transform:\s*translateY\(-4px\)/);
  assert.match(css, /\.site-wordmark__tag\s*\{[^}]*transition:\s*opacity[^;]*transform/);
  assert.ok(reducedBlocks(css).includes('.site-wordmark__tag'));
  assert.doesNotMatch(css, /transition:[^;]*(?:\bheight|\bfont-size)/);
});

test('the shared shell isolates panel typography and legacy header surfaces on every entry', () => {
  const css = shell();
  assert.match(css, /\.dark-premium \.main-header\.site-header\s*\{[^}]*background:\s*transparent[^}]*box-shadow:\s*none/);
  assert.match(css, /\.main-header\.site-header:focus-within::after\s*\{[^}]*opacity:\s*1/);
  assert.match(css, /@media \(hover: hover\) and \(pointer: fine\)\s*\{\s*\.main-header\.site-header:hover::after\s*\{[^}]*opacity:\s*1/);
  assert.match(css, /\.site-menu,\s*\.site-contact,\s*\.site-search\s*\{[^}]*font-family:\s*var\(--shell-sans\)/);
});

test('the fullscreen menu and contact drawer keep readable spacing and keyboard-visible links', () => {
  const css = shell();
  assert.match(css, /\.site-menu__nav\s*\{[^}]*max-width:\s*100%/);
  assert.match(css, /\.site-menu__link\s*\{[^}]*font-size:\s*clamp\(2\.25rem, 6vw, 4\.25rem\)/);
  assert.match(css, /\.site-menu__link\s*\{[^}]*min-height:\s*44px/);
  assert.match(css, /\.site-menu__link:focus-visible\s*\{[^}]*outline:\s*2px/);
  assert.match(css, /\.site-contact__head\s*\{[^}]*margin-bottom:\s*2rem/);
  assert.match(css, /\.site-contact__text\s*\{[^}]*gap:\s*0\.375rem/);
});

/* --- Menu: text roll for the sections, copper liquid-metal buttons (unit J of L10) --------- */
const component = (name, file) => read(`src/components/${name}/${file}`);
const scssOf = (name) => component(name, 'styles.scss').replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, '');

test('the menu keeps its native popover and its links; the roll is added by script, never by changing the markup', () => {
  const html = markup(header());
  const menu = html.slice(html.indexOf('id="site-menu"'), html.indexOf('id="site-contact"'));

  assert.match(html, /<div class="site-menu" id="site-menu" popover aria-label="Menú">/);
  assert.equal((menu.match(/class="site-menu__link"/g) ?? []).length, 6, 'six entries, plain text, so the menu works without script');
  assert.doesNotMatch(menu, /rodar__letra/);
});

test('the categories of the menu and the bag button of the bar are copper liquid-metal buttons', () => {
  const html = markup(header());
  const menu = html.slice(html.indexOf('id="site-menu"'), html.indexOf('id="site-contact"'));
  const bar = html.slice(html.indexOf('<header'), html.indexOf('</header>'));

  assert.match(menu, /class="site-menu__chip boton-cobre"/);
  assert.match(bar, /<a class="site-header__button site-header__cart boton-cobre[^"]*" href="\{% url 'ventas:carrito' %}" id="cartBtn"/);
  assert.match(bar, /aria-label="Carrito"/, 'the bag keeps its accessible name');
});

test('all five header actions use the same copper skin without replacing native actions', () => {
  const bar = markup(header()).split('</header>')[0];
  const actions = [...bar.matchAll(/<(?:button|a) class="([^"]*site-header__button[^"]*)"([^>]+)>/g)];
  assert.equal(actions.length, 5);
  for (const [, classes, attrs] of actions) {
    assert.ok(classes.split(' ').includes('boton-cobre'), attrs);
    assert.match(attrs, /aria-label="/);
    assert.match(attrs, /(?:popovertarget|href)="/);
  }
});

test('the copper sheets are imported once, and every labelled copper action of the bar keeps a clear side padding', () => {
  const css = shell();
  assert.equal([...css.matchAll(/BotonCobre\/styles\.css/g)].length, 1, 'BotonCobre imported once');
  assert.equal([...css.matchAll(/MenuAnimado\/styles\.css/g)].length, 1, 'MenuAnimado imported once');
  // The base rule of the bar sets 0.5rem of side padding and beats the pill's: with a label the
  // text would sit against the 2px ring, unlike the roomy shape of the 21st.dev button.
  assert.match(css, /@media \(min-width: 992px\) \{\s*\.site-header__button\.boton-cobre:not\(\.site-header__cart\)[^{]*\{[^}]*padding-inline:\s*1rem/);
});

test('the shell loads the sheets of the two components and the entry wires them', () => {
  const css = shell();

  assert.match(css, /@import url\('\.\.\/\.\.\/src\/components\/BotonCobre\/styles\.css'\);/);
  assert.match(css, /@import url\('\.\.\/\.\.\/src\/components\/MenuAnimado\/styles\.css'\);/);
  // One wiring for every page with the shared header: initSiteShell runs the menu, and every entry calls it.
  assert.match(read('src/ui/site-shell.ts'), /export function initSiteShell[^]*?activarMenuAnimado\(root\);/);
  for (const name of ['MenuAnimado', 'BotonCobre']) {
    assert.ok(fs.existsSync(path.join(root, `src/components/${name}/styles.css`)), `${name}/styles.css is compiled`);
    assert.match(read(`src/components/${name}/${name}.tsx`), /import '\.\/styles\.css';/);
  }
});

test('the text roll: two layers per letter, 0.035 s stagger from the centre, easeInOut, hover and keyboard focus', () => {
  const scss = scssOf('MenuAnimado');

  assert.match(scss, /overflow:\s*hidden/);
  assert.match(scss, /line-height:\s*(?:0\.8\d*|1);/);
  assert.match(scss, /translateY\(-100%\)/);
  assert.match(scss, /translateY\(100%\)/);
  assert.match(scss, /\$easeInOut:\s*cubic-bezier\(/, 'an ease-in-out curve');
  assert.match(scss, /transition-delay:\s*var\(--rodar-retraso/);
  assert.match(scss, /:hover/);
  assert.match(scss, /:focus-visible/);
  assert.match(read('src/components/MenuAnimado/rodar.ts'), /0\.035/);
  assert.match(css_menu(), /\.site-menu__link\s*\{[^}]*text-transform:\s*uppercase/);
  assert.match(css_menu(), /\.site-menu__link\s*\{[^}]*font-weight:\s*800/);
  assert.match(css_menu(), /\.site-menu__link\s*\{[^}]*letter-spacing:\s*-0\.03em/);
});
const css_menu = () => shell().replace(/\/\*[\s\S]*?\*\//g, '');

test('the copper ring is built without a WebGL package: a masked conic gradient, with a static ring for reduced motion', () => {
  const scss = scssOf('BotonCobre');
  const reduced = scss.slice(scss.indexOf('prefers-reduced-motion'));

  assert.match(scss, /repeating-conic-gradient/);
  assert.match(scss, /mask-composite:\s*exclude/);
  assert.match(scss, /#202020/);
  assert.match(scss, /scale\(0\.98\)/);
  assert.match(scss, /translateY\(1px\)/);
  assert.match(reduced, /animation:\s*none/);
  assert.doesNotMatch(read('package.json').match(/"dependencies"[\s\S]*?\}/)[0], /paper-design/);
  for (const name of ['MenuAnimado', 'BotonCobre']) {
    const files = fs.readdirSync(path.join(root, `src/components/${name}`)).filter((f) => /\.(tsx?|scss)$/.test(f));
    for (const f of files) assert.doesNotMatch(read(`src/components/${name}/${f}`), /@paper-design|clsx|tailwind-merge/);
  }
});

test('every new animation of the menu has its reduced-motion rule', () => {
  for (const name of ['MenuAnimado', 'BotonCobre']) {
    const scss = scssOf(name);
    assert.match(scss, /@media \(prefers-reduced-motion: reduce\)/, `${name} animates and must have a reduced-motion rule`);
  }
});
