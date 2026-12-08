const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const ts = require('typescript');
const path = require('node:path');
const root = path.resolve(__dirname, '../..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8');
function emitter(extra = {}) {
  const listeners = {};
  return Object.assign(extra, { addEventListener(name, fn) { listeners[name] = fn; }, fire(name, event = {}) { listeners[name]?.(event); } });
}
function setup(reduced = false) {
  let now = 0, tick, latest;
  const slides = [0, 1, 2].map(index => ({ classList: { contains: () => index === 0 }, setAttribute(name, value) { this[name] = value; } }));
  const photos = slides.map(() => ({ dataset: {} }));
  const carousel = emitter({ contains: target => target === 'inside', querySelectorAll: selector => selector === '[data-cut-photo]' ? photos : slides });
  const button = emitter({ hidden: true, setAttribute(name, value) { this[name] = value; } });
  const progress = { style: {} }, countdown = {};
  const media = emitter({ matches: reduced });
  const document = emitter({ hidden: false, getElementById: () => carousel, querySelector: selector => selector.includes('pause') ? button : selector.includes('progress') ? progress : countdown });
  const window = { matchMedia: () => media, setInterval: callback => { tick = callback; }, bootstrap: { Carousel: class {
    static getInstance() { return latest; }
    constructor(element, options) { this.options = options; latest = this; }
    next() { this.step = 1; }
    prev() { this.step = -1; }
    dispose() {}
    pause() { this.cycling = false; }
    cycle() { this.cycling = true; }
  } } };
  const source = read('src/landing/server-store.tsx');
  const controller = source.slice(source.indexOf('function controlCarousel()'), source.indexOf('export function initServerStore'));
  const code = ts.transpile(`const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)'); ${controller}; controlCarousel();`);
  vm.runInNewContext(code, { window, document, Date: { now: () => now }, Math });
  return { button, carousel, media, document, progress, countdown, slides, photos, latest: () => latest, advance(ms) { now += ms; tick?.(); } };
}
test('existing product carousel links to its actual cut, with timer before heading and cards', () => {
  const template = read('backend/ventas/templates/ventas/index.html');
  const section = template.slice(template.indexOf('id="showcaseReactRoot"'), template.indexOf('<!-- Entre lo que'));
  assert.equal((section.match(/id="showcaseCarousel"/g) || []).length, 1);
  assert.match(section, /showcase__slide-cta[^>]+href="{% url 'ventas:producto' producto.pk %}"/);
  assert.match(section, /data-showcase-progress/);
  assert.match(section, /aria-live="off"/);
  assert.ok(section.indexOf('showcaseCarousel') < section.indexOf('id="showcase-title"'));
  assert.ok(section.indexOf('id="showcase-title"') < section.indexOf('class="showcase__cards"'));
});
test('timer follows Bootstrap slides and gives each cut a full five seconds', () => {
  const f = setup();
  f.advance(2500);
  assert.equal(f.progress.style.transform, 'scaleX(0.5)');
  assert.equal(f.countdown.textContent, 'Cambio en 3 s');
  f.carousel.fire('slid.bs.carousel', { to: 1 });
  assert.equal(f.slides[1]['aria-hidden'], 'false');
  assert.equal(f.slides[0]['aria-hidden'], 'true');
  assert.equal(f.progress.style.transform, 'scaleX(0)');
});
test('manual pause survives mouse leave; keyboard focus and tab visibility also stop rotation', () => {
  const f = setup();
  f.button.fire('click');
  f.carousel.fire('mouseenter'); f.carousel.fire('mouseleave');
  assert.equal(f.latest().cycling, false);
  assert.equal(f.button['aria-pressed'], 'true');
  f.button.fire('click');
  f.carousel.fire('focusin');
  assert.equal(f.latest().cycling, false);
  f.carousel.fire('focusout', { relatedTarget: 'inside' });
  assert.equal(f.latest().cycling, false);
  f.carousel.fire('focusout', { relatedTarget: null });
  assert.equal(f.latest().cycling, true);
  f.document.hidden = true; f.document.fire('visibilitychange');
  assert.equal(f.latest().cycling, false);
});
test('reduced motion starts still and preference changes affect playback', () => {
  const f = setup(true);
  assert.equal(f.latest().cycling, false);
  assert.equal(f.button.textContent, 'Reanudar carrusel');
  f.media.matches = false; f.media.fire('change');
  assert.equal(f.latest().cycling, true);
});

test('using Bootstrap slide controls does not restart playback after an explicit pause', () => {
  const f = setup();
  f.button.fire('click');
  // Bootstrap's data API calls _maybeEnableCycle after both arrows and indicators.
  if (f.latest().options.ride) f.latest().cycle();
  f.carousel.fire('slid.bs.carousel', { to: 1 });
  assert.equal(f.latest().cycling, false);
});

test('each showcase slide carries its actual selection number and weight price', () => {
  const template = read('backend/ventas/templates/ventas/index.html');
  const slide = template.slice(template.indexOf('class="carousel-item'), template.indexOf('data-showcase-step="prev"'));
  assert.match(slide, /showcase__edition/);
  assert.match(slide, /forloop.counter\|stringformat:"02d"/);
  assert.match(slide, /diapositivas\|length\|stringformat:"02d"/);
  assert.match(slide, /showcase__slide-price[^>]*>\$\{\{ producto.price_per_kg \}\}/);
  assert.match(slide, /showcase__slide-unit">\/ kg/);
});

test('showcase overrides legacy panel and grid declarations at mobile and desktop widths', () => {
  const { JSDOM } = require('jsdom');
  const postcss = require('postcss');
  function forWidth(css, width) {
    const tree = postcss.parse(css);
    tree.walkAtRules('media', rule => {
      const min = rule.params.match(/min-width:\s*(\d+)px/);
      const max = rule.params.match(/max-width:\s*(\d+)px/);
      if (rule.params.includes('prefers-') || (min && width < +min[1]) || (max && width > +max[1])) rule.remove();
      else rule.replaceWith(...rule.nodes);
    });
    tree.walkAtRules('import', rule => rule.remove());
    return tree.toString();
  }
  const entry = read('src/entry/home.tsx');
  assert.ok(entry.indexOf('css/styles.css') < entry.indexOf('css/pages/landing-sections.css'));
  for (const width of [390, 1440]) {
    const dom = new JSDOM(`<div id="showcaseReactRoot"><div id="showcaseCarousel" class="showcase__carousel"><div class="carousel-inner"><div class="carousel-item active"><img class="showcase__slide-img"><div class="carousel-caption showcase__caption"><p class="showcase__slide-price"></p></div></div></div></div></div>`);
    for (const file of ['css/styles.css', 'css/pages/landing-sections.css']) {
      const style = dom.window.document.createElement('style');
      style.textContent = forWidth(read(file), width);
      dom.window.document.head.append(style);
    }
    const computed = selector => dom.window.getComputedStyle(dom.window.document.querySelector(selector));
    assert.equal(computed('.showcase__caption').position, 'static');
    assert.equal(computed('.showcase__caption').backgroundColor, 'rgb(21, 21, 23)');
    assert.equal(computed('.carousel-item.active').gridTemplateColumns,
      width < 900 ? 'minmax(0, 1fr)' : 'minmax(0, 8fr) minmax(0, 5fr)');
    assert.equal(computed('.showcase__slide-price').fontVariantNumeric, 'tabular-nums');
    dom.window.close();
  }
});


test('product photos rotate circularly while Bootstrap owns the active product and CTA', () => {
  const f = setup();
  const positions = () => f.photos.map(photo => photo.dataset.position);
  assert.deepEqual(positions(), ['front', 'next', 'previous']);
  f.carousel.fire('slide.bs.carousel', { to: 1 });
  assert.deepEqual(positions(), ['previous', 'front', 'next']);
  f.carousel.fire('slide.bs.carousel', { to: 2 });
  assert.deepEqual(positions(), ['next', 'previous', 'front']);
  f.carousel.fire('slide.bs.carousel', { to: 0 });
  assert.deepEqual(positions(), ['front', 'next', 'previous']);
});

test('both step buttons move the same carousel instance even when its timer is paused', () => {
  const f = setup();
  f.button.fire('click');
  for (const [direction, step] of [['next', 1], ['prev', -1]]) {
    f.carousel.fire('click', {target:{closest:() => ({dataset:{showcaseStep:direction}})}});
    assert.equal(f.latest().step, step);
    assert.equal(f.latest().cycling, false);
  }
});
