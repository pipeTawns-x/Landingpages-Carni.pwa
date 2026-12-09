/**
 * "Mejora en su lugar": the two searches of the store (Lupa.tsx, the legacy sheet, and
 * LupaTienda.tsx, the Django pages) share ONE hook for the placeholder cycle, the debounce and
 * the recent searches (carni_busquedas_v1, at most five). Each keeps only its data source.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const read = (file) => fs.readFileSync(path.resolve(__dirname, '../..', file), 'utf8');

for (const file of ['Lupa.tsx', 'LupaTienda.tsx']) {
  test(`${file} takes text, placeholder, debounce and recents from useBusqueda`, () => {
    const source = read(`src/components/Lupa/${file}`);
    assert.match(source, /from '\.\/useBusqueda'/);
    assert.doesNotMatch(source, /setInterval|setTimeout|rememberTerm|readRecientes|writeRecientes|PALABRAS_ROTATIVAS/);
  });
}

test('the hook owns the cycle, the debounce and the five-recents cap', () => {
  const hook = read('src/components/Lupa/useBusqueda.ts');
  assert.match(hook, /setInterval/);
  assert.match(hook, /DEBOUNCE_MS\s*=\s*250/);
  assert.match(hook, /rememberTerm/);
  assert.match(read('src/components/Lupa/terminos.ts'), /MAX_RECIENTES\s*=\s*5/);
});
