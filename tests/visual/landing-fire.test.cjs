/**
 * The fire of the public pages and the one source of the contact data, checked on the files:
 * - every animation of the new shell, ember and landing styles stops with reduced motion;
 * - the Contact section's fire glow is tied to the scroll by GSAP ScrollTrigger, only while motion
 *   is allowed, and the stylesheet moves it with opacity and transform only;
 * - the e-mail and the WhatsApp link live in ventas/negocio.py: no public template writes them.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '../..');
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8');

/** The body of every `@media` block whose condition contains `condition`. */
function mediaBlocks(css, condition) {
  const blocks = [];
  let index = css.indexOf('@media');
  while (index !== -1) {
    const open = css.indexOf('{', index);
    const head = css.slice(index, open);
    let depth = 1;
    let cursor = open + 1;
    while (depth > 0 && cursor < css.length) {
      if (css[cursor] === '{') depth += 1;
      if (css[cursor] === '}') depth -= 1;
      cursor += 1;
    }
    if (head.includes(condition)) blocks.push(css.slice(open + 1, cursor - 1));
    index = css.indexOf('@media', cursor);
  }
  return blocks;
}

const withoutBlocks = (css, blocks) => blocks.reduce((rest, block) => rest.replace(block, ''), css);
const stripComments = (css) => css.replace(/\/\*[\s\S]*?\*\//g, '');

for (const file of [
  'css/components/embers.css',
  'css/components/site-shell.css',
  'css/pages/landing-sections.css'
]) {
  test(`${file}: no animation runs with reduced motion`, () => {
    const css = stripComments(read(file));
    const allowed = mediaBlocks(css, 'prefers-reduced-motion: no-preference');
    const reduce = mediaBlocks(css, 'prefers-reduced-motion: reduce').join('\n');
    const unguarded = (withoutBlocks(css, allowed).match(/(^|[;{\s])animation(-name)?\s*:\s*(?!none)[^;]+/g) || [])
      .filter((declaration) => !reduce.includes(declaration.trim()));
    const stopsEverything = /animation(-name)?\s*:\s*none/.test(reduce);
    assert.ok(
      unguarded.length === 0 || stopsEverything,
      `animations outside a no-preference block and never stopped: ${unguarded.join(' | ')}`
    );
  });
}

test('the Contact fire glow follows the scroll with ScrollTrigger, only with motion allowed', () => {
  const motion = read('src/landing/landing-motion.ts');
  const fire = motion.match(/function stokeFire\([\s\S]*?\n}\n/);
  assert.ok(fire, 'landing-motion.ts has no stokeFire()');
  assert.match(fire[0], /\[data-embers-local\]/);
  assert.match(fire[0], /'--heat'/);
  assert.match(fire[0], /scrub/);
  const allowed = motion.slice(motion.indexOf("media.add('(prefers-reduced-motion: no-preference)'"));
  assert.match(allowed, /stokeFire\(scope\)/);
});

test('the stylesheet moves the fire glow with opacity and transform only', () => {
  const css = stripComments(read('css/components/embers.css'));
  const uses = css.match(/[a-z-]+\s*:[^;]*var\(--heat[^;]*;/g) || [];
  assert.ok(uses.length > 0, 'embers.css never reads --heat');
  for (const use of uses) {
    assert.match(use, /^(opacity|transform)\s*:/, `--heat drives a layout or paint property: ${use}`);
  }
});

test('no public template writes the e-mail or the WhatsApp link: they come from ventas/negocio.py', () => {
  const dir = path.join(root, 'backend/ventas/templates/ventas');
  const files = [];
  const walk = (folder) =>
    fs.readdirSync(folder, { withFileTypes: true }).forEach((entry) => {
      const full = path.join(folder, entry.name);
      if (entry.isDirectory()) walk(full);
      else if (entry.name.endsWith('.html')) files.push(full);
    });
  walk(dir);
  assert.ok(files.length > 10);
  for (const file of files) {
    const html = fs.readFileSync(file, 'utf8');
    assert.doesNotMatch(html, /contacto@carniceriasenmisericordia\.com/, path.relative(root, file));
    assert.doesNotMatch(html, /wa\.me\//, path.relative(root, file));
  }
  const negocio = read('backend/ventas/negocio.py');
  assert.match(negocio, /contacto@carniceriasenmisericordia\.com/);
  assert.match(negocio, /whatsapp_href/);
});
