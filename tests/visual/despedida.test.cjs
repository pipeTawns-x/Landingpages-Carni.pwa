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

test('the shutter finishes within the 320 ms motion budget', () => {
  const rule = css.match(/animation:\s*despedida-cortina\s+([\d.]+)(ms|s)/);
  assert.ok(rule);
  const ms = Number(rule[1]) * (rule[2] === 's' ? 1000 : 1);
  assert.ok(ms > 0 && ms <= 320, `shutter duration: ${ms} ms`);
});
// --- Point 7 and 9 of Eduardo's prompt (Engram #3603, #3421): Don Carlos closes the shop, no
// checkmark, and no step of the animation passes 320 ms (the 480 ms exception is the access page's).

/** The animation shorthands of the sheet, one entry per comma-separated animation. */
function animations() {
  return [...css.matchAll(/(?:^|[\s;{])animation\s*:\s*([^;}]+)/g)].flatMap((match) =>
    match[1].split(/,(?![^(]*\))/).map((part) => {
      const times = [...part.matchAll(/(?<![\w.-])(\d*\.?\d+)(ms|s)\b/g)].map((t) => (t[2] === 's' ? Number(t[1]) * 1000 : Number(t[1])));
      return { part: part.trim(), name: part.trim().split(/\s+/)[0], duration: times[0], delay: times[1] ?? 0 };
    })
  );
}

test('no animation step lasts more than 320 ms, and the shutter is not one slow 2.6 s fall', () => {
  const steps = animations().filter((entry) => entry.name !== 'none');
  assert.ok(steps.length >= 3, 'the shutter comes down in steps, so there are several');
  for (const step of steps) {
    assert.ok(step.duration <= 320, `${step.name} lasts ${step.duration} ms`);
  }
});

test('the sequence is chained: each step starts when the one before it ends, never on top of it', () => {
  const steps = animations().filter((entry) => entry.name !== 'none').sort((x, y) => x.delay - y.delay);
  for (let i = 1; i < steps.length; i += 1) {
    const before = steps[i - 1];
    assert.ok(steps[i].delay >= before.delay + before.duration - 1, `${steps[i].name} starts at ${steps[i].delay} ms, before ${before.name} ends at ${before.delay + before.duration} ms`);
  }
  const last = steps[steps.length - 1];
  assert.ok(last.delay + last.duration < 4000, 'the whole sequence ends before the 5 s refresh');
});

test('only transform and opacity move, in every keyframe of the page', () => {
  const frames = [...css.matchAll(/@keyframes\s+([\w-]+)\s*\{((?:[^{}]|\{[^{}]*\})*)\}/g)];
  assert.ok(frames.length >= 3);
  for (const [, name, body] of frames) {
    for (const [, property] of body.matchAll(/([\w-]+)\s*:/g)) {
      assert.ok(['transform', 'opacity'].includes(property), `@keyframes ${name} animates ${property}`);
    }
  }
});

test('Don Carlos himself acts: he steps out in front of the door while the shutter closes behind him', () => {
  const carlos = css.match(/\.despedida__carlos\s*\{([^}]*)\}/);
  assert.ok(carlos, 'no .despedida__carlos rule');
  assert.match(carlos[1], /animation:/, 'Don Carlos does not move');
  const sign = css.match(/\.despedida__letrero\s*\{([^}]*)\}/);
  assert.match(sign[1], /animation:/, 'the sign over the door does not go out when the shop closes');
});

test('the farewell is not a checkmark: no tick character, no tick icon, no "palomita"', () => {
  assert.doesNotMatch(html, /[✓✔☑]|&#10003;|&#10004;|&check;|checkmark|check-circle|i-check|palomita/i);
  assert.doesNotMatch(css, /checkmark|palomita|content:\s*"[✓✔]/i);
  assert.match(html, /alt="Don Carlos[^"]*(cortina|cierra|baja)[^"]*"/i);
});

test('with reduced motion nothing animates, the sign stays lit and the shutter stands down', () => {
  const reduce = css.match(/@media \(prefers-reduced-motion: reduce\)\s*\{([\s\S]*?)\n\}/)[1];
  for (const selector of ['.despedida__cortina', '.despedida__carlos', '.despedida__letrero']) {
    assert.match(reduce, new RegExp(`${selector.replace('.', '\\.')}[^{}]*\\{[^}]*animation:\\s*none`), `${selector} still animates with reduced motion`);
  }
});
