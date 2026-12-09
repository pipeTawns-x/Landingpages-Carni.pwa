/**
 * The assistant's floating button sits in the bottom corner of the public pages. Its drawer is
 * hidden with `visibility`, so it still takes room in the widget's column: if the column runs top
 * to bottom with the button first, the hidden drawer pushes the button ~560 px up, over the page
 * (the marquee under the film at 390 px). The shell reverses the column, so the button anchors at
 * the bottom and the drawer opens above it, while the button stays first in the focus order.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '../..');
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8');

test('the chat button comes before its drawer in the markup, so it is reached first', () => {
  const html = read('backend/ventas/templates/ventas/parciales/_chat.html');
  const button = html.indexOf('id="chatToggle"');
  const drawer = html.indexOf('id="chatPanel"');
  assert.ok(button > -1 && drawer > -1);
  assert.ok(button < drawer);
});

test('the shell stacks the widget from the bottom, so the hidden drawer never lifts the button', () => {
  const css = read('css/components/site-shell.css').replace(/\/\*[\s\S]*?\*\//g, '');
  const rule = css.match(/(^|\n)\.chat-widget\s*\{([^}]*)\}/);
  assert.ok(rule, 'site-shell.css has no .chat-widget rule');
  assert.match(rule[2], /flex-direction:\s*column-reverse/);
});
