/**
 * AGENTS.md, "Estilos": a React component keeps its own co-located `styles.scss`, compiled to the
 * sibling `styles.css` it imports, and reads the shared @theme tokens (`var(--color-*)` from
 * src/styles/tokens.css): no second token source, no styled-components palette. Product code
 * carries no course text (practice numbers, "el enunciado", gate ids) nor history comments.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '../..');
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8');
const exists = (file) => fs.existsSync(path.join(root, file));

for (const component of ['Lupa', 'Testimonios']) {
  test(`${component} has its co-located styles.scss, compiled and imported`, () => {
    const dir = `src/components/${component}`;
    assert.ok(exists(`${dir}/styles.scss`), `${dir}/styles.scss`);
    assert.ok(exists(`${dir}/styles.css`), `${dir}/styles.css (run the sass build)`);
    assert.ok(!exists(`${dir}/styles.ts`), `${dir}/styles.ts must be gone`);
    assert.match(read(`${dir}/${component}.tsx`), /import '\.\/styles\.css';/);
    const scss = read(`${dir}/styles.scss`).replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, '');
    assert.doesNotMatch(scss, /#[0-9a-fA-F]{3,8}\b|rgba?\(|carniTheme/, 'colors only from var(--color-*)');
    assert.match(scss, /var\(--color-/);
  });
}

test('the reviews layout lives with the component, not in the landing stylesheet', () => {
  assert.doesNotMatch(read('css/pages/landing-sections.css'), /resenas__/);
});

test('Lupa carries no course text, no dead query and no history comments', () => {
  const source = read('src/components/Lupa/Lupa.tsx');
  assert.doesNotMatch(source, /Pr[aá]ctica|enunciado|\(D6\)|`D6`|RESULT_SELECT|Antes era|Antes esta/);
});

test('the two review ribbons share an explicit pause with no slide selectors', () => {
  const source = read('src/components/Testimonios/Testimonios.tsx');
  assert.doesNotMatch(source, /role="tablist"|role="tab"|aria-roledescription="carrusel"/);
  assert.match(source, /aria-pressed=/);
  assert.match(source, /aria-live="off"/);
  assert.match(source, /data-review-lane=/);
});
