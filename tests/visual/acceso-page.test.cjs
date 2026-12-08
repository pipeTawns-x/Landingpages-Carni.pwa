const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '../..');
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8');
const exists = (file) => fs.existsSync(path.join(root, file));
/** A script without its comments: the guards below are about what it does, not what it says. */
const code = (file) => read(file).replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '');

/** Width and height declared in a WebP header (VP8, VP8L and VP8X). */
function webpSize(file) {
  const b = fs.readFileSync(path.join(root, file));
  const kind = b.toString('ascii', 12, 16);
  if (kind === 'VP8X') return [1 + b.readUIntLE(24, 3), 1 + b.readUIntLE(27, 3)];
  if (kind === 'VP8 ') return [b.readUInt16LE(26) & 0x3fff, b.readUInt16LE(28) & 0x3fff];
  const bits = b.readUInt32LE(21);
  return [(bits & 0x3fff) + 1, ((bits >> 14) & 0x3fff) + 1];
}

test('the entry splits the Django page from the static accessweb.html, like products.tsx', () => {
  const entry = read('src/entry/auth.tsx');
  assert.match(entry, /data-server-store/);
  assert.match(entry, /acceso-page\.css/);
  assert.match(entry, /bootstrap-first\.css\?acceso/);
  assert.match(entry, /import\('@src\/acceso\/server-acceso'\)/);
  assert.match(entry, /import\('@src\/acceso\/legacy-acceso'\)/);
  assert.ok(exists('src/acceso/legacy-acceso.tsx'), 'the old React strip moved, not deleted');
  // Nothing of the legacy page runs at load: it is a dynamic branch.
  assert.doesNotMatch(entry.replace(/import\('[^']+'\)/g, ''), /montarCarrito|montarLupa|ThemeProvider/);
});

test('the page script is UI only: it never reads a password and never talks to a server', () => {
  const script = code('src/acceso/server-acceso.ts');
  assert.doesNotMatch(script, /\.value\b/);
  assert.doesNotMatch(script, /\bfetch\(|XMLHttpRequest|localStorage|sessionStorage|supabase/i);
  assert.doesNotMatch(script, /innerHTML|insertAdjacentHTML|eval\(|new Function/);
  assert.match(script, /data-ver-clave/);
});

test('the styles are mobile first and keep motion opt-in', () => {
  const css = read('css/pages/acceso-page.css');
  assert.doesNotMatch(css, /@media \(max-width/);
  assert.match(css, /@media \(min-width: 64rem\)/);
  assert.match(css, /@media \(prefers-reduced-motion: no-preference\)/);
  assert.match(css, /@media \(prefers-reduced-motion: reduce\)/);
  // The README of the mascot sets the slide: 480 ms on this curve.
  assert.match(css, /cubic-bezier\(0\.77, 0, 0\.175, 1\)/);
  assert.match(css, /480ms/);
  // Hover only where there is a pointer that hovers.
  const outside = css.replace(/@media \(hover: hover\)\s*\{[\s\S]*?\n\}\n/g, '');
  assert.doesNotMatch(outside, /:hover/);
  assert.match(css, /:focus-visible/);
});

test('every control is at least 44 px tall on touch', () => {
  const css = read('css/pages/acceso-page.css');
  assert.match(css, /min-block-size:\s*2\.75rem/);
});

test('the mascot files exist and the sizes the template declares are their real sizes', () => {
  assert.deepEqual(webpSize('public/img/mascota/don-carlos-login.webp'), [640, 768]);
  assert.deepEqual(webpSize('public/img/mascota/don-carlos-register.webp'), [640, 640]);
  for (const name of ['don-carlos-login', 'don-carlos-register']) {
    assert.ok(fs.statSync(path.join(root, `public/img/mascota/${name}.webp`)).size < 70 * 1024, `${name} weighs too much`);
  }
});

// The three tests below were added after a review found that the checks above read the source text
// of the CSS and let three real defects through. They pin the rules that fix them; the behaviour
// itself is measured in a real browser (see the T5 correction report).

test('the keyboard ring on the dark red panel is cream, because a red ring there is 1.7:1', () => {
  const css = read('css/pages/acceso-page.css');
  const red = css.match(/([^{}]*)\{[^}]*outline:\s*3px solid var\(--acceso-rojo\)[^}]*\}/);
  assert.ok(red, 'the red ring exists for the light card');
  assert.doesNotMatch(red[1], /acceso__panel/, 'the panel buttons must not share the red ring');
  assert.match(css, /\.acceso__panel button:focus-visible\s*\{[^}]*outline:\s*3px solid var\(--acceso-crema\)/);
});

test('motion: the old pose leaves before the new one enters, and the reduced-motion fade survives the global rule', () => {
  const css = read('css/pages/acceso-page.css');
  assert.match(css, /\.acceso__pose\s*\{\s*transition:\s*opacity 130ms var\(--ease-out-strong\), translate 130ms var\(--ease-out-strong\), visibility 0s linear 130ms, scale 200ms var\(--ease-out-strong\);/);
  assert.match(css, /acceso__pose--registro\s*\{\s*transition-delay:\s*130ms;/);
  // css/styles.css forces `* { animation-duration: .01ms !important }`; only an !important of a more specific rule wins.
  const reduce = css.slice(css.lastIndexOf('@media (prefers-reduced-motion: reduce)'));
  assert.match(reduce, /#acceso > form\s*\{[^}]*animation-duration:\s*180ms !important/);
});

test('the entrance stays inside the 480 ms ceiling and nothing animates over the LCP image', () => {
  const css = read('css/pages/acceso-page.css');
  assert.doesNotMatch(css, /acceso-tarjeta/, 'the card wraps the LCP image: it must not fade');
  assert.match(css, /animation:\s*acceso-mascota 480ms var\(--ease-out-strong\) 80ms both/);
  for (const [, ms] of css.replace(/animation:\s*acceso-giro[^;]*;/, "").matchAll(/animation:\s*[\w-]+ (\d+)ms/g)) assert.ok(Number(ms) <= 480, `${ms} ms is over the ceiling`);
  // --font-sans resolves to the one value on this page; --font-display does not (styles.css redefines it).
  assert.match(css, /--acceso-sans:\s*var\(--font-sans\);/);
  assert.match(css, /--acceso-display:\s*"Fraunces Variable"/);
});

test('the two-column field grid waits for 75rem: with two columns a password input is 61 px at 768 and 69 px at 1024', () => {
  const css = read('css/pages/acceso-page.css');
  const wide = /@media \(min-width: 75rem\)\s*\{\s*\.acceso__dos\s*\{\s*grid-template-columns:\s*1fr 1fr;\s*\}\s*\}/;
  assert.match(css, wide);
  assert.doesNotMatch(css.replace(wide, ''), /\.acceso__dos\s*\{[^}]*grid-template-columns/);
});

test('on the wide card the pose never outgrows its half, so a taller card does not crop Don Carlos', () => {
  const css = read('css/pages/acceso-page.css');
  assert.match(css, /\.acceso__pose,\s*\.acceso__pose--registro\s*\{[^}]*inline-size:\s*100%;[^}]*object-fit:\s*contain;[^}]*object-position:\s*50% 100%/);
});

test('the configured access form offers a visible guest route to products without signing in', () => {
  assert.match(read('backend/ventas/templates/ventas/acceso.html'), /href="{% url 'ventas:catalogo' %}"[^>]*>Continuar sin cuenta/);
});

test('mobile: nothing on the page can push it wider than the viewport, and no white band sits under the guest link', () => {
  const css = read('css/pages/acceso-page.css');
  const rule = (selector) => {
    const found = css.match(new RegExp(`(?:^|\\n)${selector.replace(/[.#[\]]/g, '\\$&')}\\s*\\{([^}]*)\\}`));
    assert.ok(found, `${selector} has a rule`);
    return found[1];
  };
  // The scene and the card clip and shrink instead of widening the page.
  assert.match(rule('.acceso'), /overflow-x:\s*clip/);
  assert.match(rule('.acceso'), /min-inline-size:\s*0/);
  assert.match(rule('.acceso__ranura'), /max-inline-size:\s*min\(26rem,\s*100%\)/);
  assert.match(rule('#acceso'), /min-inline-size:\s*0/);
  // No fixed width above the narrowest phone (20rem) outside the wide-screen media query.
  const narrow = css.split('@media (min-width: 64rem)')[0];
  for (const [, rem] of narrow.matchAll(/(?<![-\w(])(?:inline-size|width|min-inline-size|min-width):\s*([\d.]+)rem/g)) {
    assert.ok(Number(rem) <= 20, `a fixed width of ${rem}rem would overflow a 320 px phone`);
  }
  // The guest link sits on the page, not on a white strip across it (the design has white only on the card).
  const guest = css.match(/\.acceso-guest\s*\{([^}]*)\}/)[1];
  assert.doesNotMatch(guest, /background:\s*#fff/);
});

// --- L10 unit K (Engram #3665, #3658): the orange stage, motion limits and the access components.
// The four commits of the `diseno-acceso` branch never reached `pruebas`; these pin what they
// built (orange stage, cream arch, one row per password) and the components added on top.

const strip = (text) => text.replace(/\/\*[\s\S]*?\*\//g, '');
const motionDeclarations = (sheet) =>
  [...sheet.matchAll(/(^|[\s;{])(transition|animation)\s*:\s*([^;}]+)/g)].map((match) => ({
    kind: match[2],
    value: match[3].trim(),
    times: [...match[3].matchAll(/(?<![\w.-])(\d*\.?\d+)(ms|s)\b/g)].map((t) => (t[2] === 's' ? Number(t[1]) * 1000 : Number(t[1])))
  }));
const MOVES = new Set(['transform', 'translate', 'rotate', 'scale', 'opacity', 'visibility']);

test('the photographic boutique stays visible outside the access card', () => {
  assert.ok(read('css/pages/acceso-page.css').includes('body.acceso-page[data-boutique] .acceso { background: transparent; }'));
  assert.ok(read('src/entry/auth.tsx').includes('/boutique/scene.js'));
});

test('the mascot sits directly on the red surface in both modes, without an arch or a foreground shade', () => {
  const css = strip(read('css/pages/acceso-page.css'));
  const scene = strip(read('backend/static/tienda/boutique/scene.css'));
  assert.ok(!css.includes('.acceso__mascota::before'));
  assert.match(scene, /\.acceso__mascota\s*\{background:var\(--acceso-rojo\)/);
  assert.match(scene, /\.acceso__ranura\s*\{background:linear-gradient\(135deg,#fff/);
  assert.match(scene, /\.acceso__panel\s*\{color:white;background:transparent/);
});

test('on the wide card the two password fields take a row each, so their floating label never wraps', () => {
  const css = strip(read('css/pages/acceso-page.css'));
  assert.match(css, /@media \(min-width: 75rem\)\s*\{[\s\S]*?\.acceso__dos > \.acceso-campo:nth-child\(n \+ 3\)\s*\{\s*grid-column:\s*1 \/ -1;/);
});

test('every transition moves only transform, opacity or their individual properties', () => {
  const css = strip(read('css/pages/acceso-page.css'));
  const transitions = motionDeclarations(css).filter((entry) => entry.kind === 'transition');
  assert.ok(transitions.length >= 4);
  for (const { value } of transitions) {
    for (const part of value.split(/,(?![^(]*\))/)) {
      const property = part.trim().split(/\s+/)[0];
      assert.ok(MOVES.has(property), `transition of "${property}" in "${value}"`);
    }
  }
});

test('nothing lasts more than 320 ms but the entrance and the panel slide, which last 480', () => {
  const css = strip(read('css/pages/acceso-page.css'));
  const over = motionDeclarations(css).flatMap(({ value, times }) => times.filter((ms) => ms > 320).map((ms) => ({ ms, value })));
  assert.ok(over.filter((o) => !/acceso-giro/.test(o.value)).length >= 2, 'the 480 ms exception is declared');
  for (const { ms, value } of over) {
    if (/acceso-giro/.test(value)) continue; // the looping spinner of the sending state
    assert.equal(ms, 480, `${ms} ms in "${value}"`);
    assert.match(value, /acceso-mascota|translate 480ms/);
  }
});

test('the keyframes animate opacity and the transform family only', () => {
  const css = strip(read('css/pages/acceso-page.css'));
  const frames = [...css.matchAll(/@keyframes\s+([\w-]+)\s*\{((?:[^{}]|\{[^{}]*\})*)\}/g)];
  assert.ok(frames.length >= 3);
  for (const [, name, body] of frames) {
    for (const [, property] of body.matchAll(/([\w-]+)\s*:/g)) {
      assert.ok(MOVES.has(property), `@keyframes ${name} animates ${property}`);
    }
  }
});

test('shadows go only on the white card and the red surfaces, never on Don Carlos, fields, titles or buttons', () => {
  const css = strip(read('css/pages/acceso-page.css'));
  const shadowed = [...css.matchAll(/([^{}]+)\{([^{}]*(?:box-shadow|drop-shadow|text-shadow)[^{}]*)\}/g)].map((m) => m[1].trim());
  for (const selector of ['.acceso__pose', '.acceso__pose--registro', '.acceso__titulo', '.acceso__enviar', '.acceso-campo__etiqueta', '.acceso-campo__ojo']) {
    assert.ok(!shadowed.includes(selector), `${selector} carries a shadow`);
  }
  assert.ok(shadowed.includes('.acceso__ranura'), 'the white card has its shadow');
  const wideMascot = css.slice(css.indexOf('@media (min-width: 64rem)')).match(/\.acceso__mascota\s*\{([^}]*)\}/)[1];
  assert.match(wideMascot, /box-shadow:\s*var\(--acceso-sombra-roja\)/, 'the red half has its own shadow');
});

test('component: the password strength meter is a pure score that is never stored, logged or sent', () => {
  assert.ok(exists('src/acceso/medidor-clave.ts'), 'no src/acceso/medidor-clave.ts');
  const meter = code('src/acceso/medidor-clave.ts');
  assert.match(meter, /export function puntuarClave\(/);
  assert.match(meter, /export function wireStrengthMeter\(/);
  assert.doesNotMatch(meter, /\bfetch\(|XMLHttpRequest|localStorage|sessionStorage|sendBeacon|console\.|supabase|innerHTML|eval\(/i);
  // The value is read once, handed to the pure function, and only the 0-4 level is written down.
  assert.equal([...meter.matchAll(/\.value\b/g)].length, 1, 'the password value is read in one place only');
  assert.match(read('src/acceso/server-acceso.ts'), /wireStrengthMeter\(\)/);
  // The page script itself still never reads a value.
  assert.doesNotMatch(code('src/acceso/server-acceso.ts'), /\.value\b/);
});

test('component: the meter is four bars hidden from screen readers and a text that speaks when the level changes', () => {
  const html = read('backend/ventas/templates/ventas/acceso.html');
  const block = html.match(/<div class="acceso-medidor"[\s\S]*?<\/div>/);
  assert.ok(block, 'no .acceso-medidor in the template');
  assert.match(block[0], /data-medidor="registro-clave"/);
  assert.equal((block[0].match(/<i><\/i>/g) || []).length, 4);
  assert.match(block[0], /aria-hidden="true"/);
  assert.match(block[0], /data-medidor-texto[^>]*aria-live="polite"/);
  const css = strip(read('css/pages/acceso-page.css'));
  assert.match(css, /\.acceso-medidor\[data-nivel="1"\]/);
  assert.match(css, /\.acceso-medidor\[data-nivel="4"\]/);
});

test('component: the mode switch is a real segmented control the arrow keys move', () => {
  const script = code('src/acceso/server-acceso.ts');
  assert.match(script, /ArrowRight/);
  assert.match(script, /ArrowLeft/);
  assert.match(script, /\.focus\(\)/);
});

test('component: a field that is right says it with a mark, not with colour alone', () => {
  const css = strip(read('css/pages/acceso-page.css'));
  assert.match(css, /\.acceso-campo\[data-estado="bien"\] \.acceso-campo__ayuda::before/);
  assert.match(css, /\.acceso-campo\[data-estado="mal"\] \.acceso-campo__ayuda::before/);
});

test('component: Don Carlos leans in while a field has the focus, with scale alone and only if motion is allowed', () => {
  const css = strip(read('css/pages/acceso-page.css'));
  const motion = css.match(/@media \(prefers-reduced-motion: no-preference\)\s*\{[\s\S]*?\n\}\n/g).join('\n');
  assert.match(motion, /:has\(\.acceso-campo input:focus-visible\)\s*\.acceso__pose\s*\{[^}]*scale:\s*1\.0\d/);
  assert.match(motion, /transform-origin:\s*50% 100%/);
  const reduce = css.slice(css.lastIndexOf('@media (prefers-reduced-motion: reduce)')).match(/^[^]*?\n\}\n/)[0];
  assert.doesNotMatch(reduce, /focus-visible/);
});

test('the live access page mounts the boutique behind both account modes', () => {
  const page = read('backend/ventas/templates/ventas/acceso.html');
  assert.equal(/<body[^>]+data-boutique/.test(page), true);
  assert.equal(/class="boutique-scene"/.test(page), true);
  assert.match(page, /class="acceso__pose acceso__pose--ingresar"/);
  assert.match(page, /class="acceso__pose acceso__pose--registro"/);
});

test('guest access leaves the boutique visible and links directly to the catalogue', () => {
  const page = read('backend/ventas/templates/ventas/acceso.html');
  const guest = read('css/pages/acceso-page.css').match(/\.acceso-guest\s*\{([^}]*)\}/)[1];
  assert.match(guest, /background:\s*transparent/);
  assert.match(page, /aria-label="Compra sin registro"[^>]*><a href="{% url 'ventas:catalogo' %}"/);
});

// --- L11 (Eduardo, 2026-12-08): the boutique behind, two shadows, a red half, a form with states.

const shadowAlpha = (css, token) => {
  const decl = css.match(new RegExp(token + ':\\s*([^;]+);'));
  assert.ok(decl, `no ${token}`);
  return Math.max(...[...decl[1].matchAll(/\/\s*(\.?\d*\.?\d+)\s*\)/g)].map((m) => Number(m[1])));
};

test('L11: no orange and no sand anywhere in the page stylesheet, and the stage is transparent', () => {
  const css = strip(read('css/pages/acceso-page.css'));
  assert.doesNotMatch(css, /naranja|arena|#d4561b|#b3401a|#e0c18d/i);
  assert.match(css, /\.acceso\s*\{[^}]*background:\s*transparent/);
});

test('L11: the cream arch is gone and the red half is entirely red', () => {
  const css = strip(read('css/pages/acceso-page.css'));
  assert.doesNotMatch(css, /\.acceso__mascota::(before|after)/);
  assert.doesNotMatch(css, /border-radius:\s*50% 50% 0 0|radial-gradient/);
  assert.match(css, /\.acceso__mascota\s*\{[^}]*background:\s*var\(--acceso-rojo\)/);
});

test('L11: the white card and the red half cast a strong shadow that lifts them off the boutique', () => {
  const css = strip(read('css/pages/acceso-page.css'));
  assert.ok(shadowAlpha(css, '--acceso-sombra-tarjeta') >= 0.4, 'the white card shadow is too faint');
  assert.ok(shadowAlpha(css, '--acceso-sombra-roja') >= 0.4, 'the red half shadow is too faint');
  assert.ok(shadowAlpha(css, '--acceso-sombra-roja-alta') >= 0.4, 'the red block shadow on a narrow card is too faint');
  assert.match(css, /\.acceso__ranura\s*\{[^}]*box-shadow:\s*var\(--acceso-sombra-tarjeta\)/);
  assert.match(css, /\.acceso__mascota\s*\{[^}]*box-shadow:\s*var\(--acceso-sombra-roja/);
  // The shared scene.css restyles both surfaces after this sheet: ours must be more specific.
  assert.match(css, /body\.acceso-page\[data-boutique\] \.acceso \.acceso__ranura\s*\{[^}]*box-shadow:\s*var\(--acceso-sombra-tarjeta\)/);
  assert.match(css, /body\.acceso-page\[data-boutique\] \.acceso \.acceso__mascota\s*\{[^}]*box-shadow:\s*var\(--acceso-sombra-roja/);
});

test('L11: on the wide screen the two surfaces are not clipped, so their shadows reach the boutique', () => {
  const css = strip(read('css/pages/acceso-page.css'));
  const wide = css.slice(css.indexOf('@media (min-width: 64rem)'));
  assert.match(wide, /\.acceso__ranura::before\s*\{[^}]*box-shadow:/, 'the white surface owns a shadow');
  assert.doesNotMatch(wide.match(/\.acceso__ranura\s*\{([^}]*)\}/)[1], /overflow:\s*hidden/);
});

test('L11: the submit button shows idle, sending and error, with the red pill kept', () => {
  const css = strip(read('css/pages/acceso-page.css'));
  const script = code('src/acceso/server-acceso.ts');
  assert.match(script, /function wireSubmitState/);
  assert.match(script, /wireSubmitState\(\)/);
  assert.match(script, /data-estado|dataset\.estado/);
  assert.doesNotMatch(script, /\.value\b/, 'the submit state never reads a value');
  assert.match(css, /\.acceso__enviar\[data-estado="enviando"\]/);
  assert.match(css, /\.acceso__enviar\[data-estado="error"\]/);
  const motion = css.match(/@media \(prefers-reduced-motion: no-preference\)\s*\{[\s\S]*?\n\}\n/g).join('\n');
  assert.match(motion, /acceso-giro/, 'the spinner turns only when motion is allowed');
});
