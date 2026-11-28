/**
 * The goodbye page after closing a session (round 3): Don Carlos pulls the metal shutter of the
 * shop down, in CSS only (no script, CSP 'self'), and the page sends the person to
 * /acceso/?salir=1, where the store signs them out of Supabase. A meta refresh does the sending,
 * and a link does it at once for whoever does not want to wait. With reduced motion the shutter is
 * simply down.
 *
 * Accepted finding (orchestrator, round 3): axe's `meta-refresh` rule (WCAG 2.2.1) flags any
 * automatic redirect under 20 hours. The 5 s refresh stays because the spec says the page "manda
 * a /acceso/?salir=1" and the destination is only the sign-in page; the link leaves at once.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '../..');
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8');
const html = read('backend/ventas/templates/ventas/tienda/despedida.html');
const css = read('css/pages/despedida.css').replace(/\/\*[\s\S]*?\*\//g, '');

test('the page runs no script and loads only the styles of the shell', () => {
  assert.doesNotMatch(html, /<script/);
  assert.doesNotMatch(html, /vite_asset/);
  assert.match(html, /\{% vite_styles "src\/entry\/shell\.ts" %\}/);
  assert.doesNotMatch(html, /\sstyle="/);
  assert.match(read('src/entry/shell.ts'), /import '\.\.\/\.\.\/css\/pages\/despedida\.css\?shell';/);
});

test('it sends the person to the sign-in with salir=1, by itself and with a link', () => {
  assert.match(html, /<meta http-equiv="refresh" content="[0-9]+;url=\{% url 'ventas:acceso' %\}\?salir=1">/);
  assert.match(html, /<a [^>]*href="\{% url 'ventas:acceso' %\}\?salir=1"/);
});

test('Don Carlos and the shutter are on the page, the shutter hidden from screen readers', () => {
  assert.match(html, /<img [^>]*src="\/img\/mascota\/don-carlos-[a-z]+\.webp"[^>]*width="[0-9]+" height="[0-9]+"[^>]*alt="[^"]+"/);
  assert.match(html, /class="despedida__cortina"[^>]*aria-hidden="true"/);
  assert.match(html, /<h1[^>]*>[^<]+<\/h1>/);
});

test('every class of the page is defined in its own stylesheet (it is not a Tailwind page)', () => {
  const classes = [...html.matchAll(/class="([^"]+)"/g)].flatMap((match) => match[1].split(/\s+/));
  assert.ok(classes.length > 5);
  for (const name of classes) {
    assert.match(css, new RegExp(`\\.${name}\\b`), name);
  }
});

test('the sign never cuts the shop name: it wraps on a phone instead of an ellipsis', () => {
  const sign = css.match(/\.despedida__letrero\s*\{([^}]*)\}/);
  assert.ok(sign, 'no .despedida__letrero rule');
  assert.doesNotMatch(sign[1], /text-overflow|white-space:\s*nowrap/);
  assert.match(sign[1], /text-wrap:\s*balance/);
});

test('the shutter comes down with transform only, and with reduced motion it is simply down', () => {
  const keyframes = css.match(/@keyframes despedida-cortina\s*\{([\s\S]*?)\n\}/);
  assert.ok(keyframes, 'no @keyframes despedida-cortina');
  assert.doesNotMatch(keyframes[1], /\b(top|height|bottom|margin|padding)\s*:/);
  assert.match(keyframes[1], /transform\s*:/);
  const reduce = css.match(/@media \(prefers-reduced-motion: reduce\)\s*\{([\s\S]*?)\n\}/);
  assert.ok(reduce, 'no reduced-motion block');
  assert.match(reduce[1], /animation:\s*none/);
  assert.match(reduce[1], /transform:\s*none/);
});
