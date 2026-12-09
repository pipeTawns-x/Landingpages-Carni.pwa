const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const code=fs.readFileSync(path.resolve(__dirname,'../../js/modules/ui/hero-video.js'),'utf8');
const modulePromise=import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}`);
function emitter(extra={}) { const listeners={}; return Object.assign(extra,{addEventListener:(n,f)=>{listeners[n]=f;},removeEventListener:n=>delete listeners[n],fire:n=>listeners[n]?.()}); }
async function setup(reduced=false) {
 const {initHeroVideo}=await modulePromise;
 const media=emitter({matches:reduced});
 const document=emitter({hidden:false});
 let observer,plays=0,pauses=0;
 const video=emitter({paused:true,removeAttribute:()=>{},play:()=>{plays++;video.paused=false;return Promise.resolve();},pause:()=>{pauses++;video.paused=true;}});
 const button=emitter({hidden:true,textContent:'',setAttribute:()=>{}});
 const window={matchMedia:()=>media,IntersectionObserver:class {constructor(fn){observer=fn;}observe(){}disconnect(){}}};
 const cleanup=initHeroVideo(video,button,{window,document});
 return {media,document,video,button,cleanup,intersect:value=>observer([{isIntersecting:value}]),plays:()=>plays,pauses:()=>pauses};
}
test('offscreen video waits, visible video plays, hidden tab pauses',async()=>{const f=await setup();assert.equal(f.plays(),0);f.intersect(true);assert.equal(f.plays(),1);f.document.hidden=true;f.document.fire('visibilitychange');assert.equal(f.video.paused,true);});
test('reduced motion prevents automatic playback and reacts to preference changes',async()=>{const f=await setup(true);f.intersect(true);assert.equal(f.plays(),0);f.media.matches=false;f.media.fire('change');assert.equal(f.plays(),1);f.media.matches=true;f.media.fire('change');assert.equal(f.video.paused,true);});
test('manual pause survives leaving the viewport and returning',async()=>{const f=await setup();f.intersect(true);f.button.fire('click');f.intersect(false);f.intersect(true);assert.equal(f.plays(),1);assert.equal(f.button.textContent,'Reproducir video');});
test('manual playback can be requested with reduced motion',async()=>{const f=await setup(true);f.intersect(true);f.button.fire('click');assert.equal(f.plays(),1);assert.equal(f.button.hidden,false);});
test('rejected autoplay remains an actionable paused state',async()=>{const f=await setup();f.video.play=()=>Promise.reject(new Error('autoplay blocked'));f.intersect(true);await new Promise(r=>setImmediate(r));assert.equal(f.button.textContent,'Reproducir video');});
test('cleanup pauses and removes listeners',async()=>{const f=await setup();f.intersect(true);f.cleanup();const count=f.plays();f.button.fire('click');assert.equal(f.plays(),count);assert.equal(f.video.paused,true);});

// The Django landing: ventas/index.html is the real index.html painted by Django.
const root = path.resolve(__dirname, '../..');
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8');

test('Django landing keeps the mounts of the real index and loads only the Vite entry', () => {
  const template = read('backend/ventas/templates/ventas/index.html');

  assert.match(template, /{% vite_asset "src\/entry\/home\.tsx" %}/);
  for (const id of ['categoriesReactRoot', 'showcaseReactRoot', 'resenasReactRoot']) {
    assert.ok(template.includes(`id="${id}"`), id);
  }
  // The assistant is the partial /productos/ paints too.
  assert.match(template, /{% include "ventas\/parciales\/_chat\.html" %}/);
  assert.ok(read('backend/ventas/templates/ventas/parciales/_chat.html').includes('id="chatPanel"'));
  // The header is the shared partial of every public page (S19.3); its ids live there.
  assert.match(template, /{% include "ventas\/parciales\/_cabecera\.html" with activo="inicio" sobre_video=True %}/);
  const header = read('backend/ventas/templates/ventas/parciales/_cabecera.html');
  for (const id of ['mainHeader', 'menuToggle', 'searchBtn', 'contactBtn', 'cartBtn']) {
    assert.ok(header.includes(`id="${id}"`), id);
  }
  assert.ok(template.includes('data-server-store'), 'the entry needs the marker to pick the Django branch');
  assert.doesNotMatch(template, /\sstyle=|\sonclick=/, 'the CSP refuses inline styles and handlers');
  assert.doesNotMatch(template, /ventas\/tienda\/|fonts\.googleapis|cdn\./);
  assert.doesNotMatch(template, /<script(?![^>]*(?:src=|application\/ld\+json))/, 'no inline script');
});

test('the home entry sets Bootstrap first and splits the Django branch from the legacy one', () => {
  const entry = read('src/entry/home.tsx');

  assert.ok(entry.indexOf('bootstrap-js.js') < entry.indexOf('bootstrap-first.css'));
  assert.ok(entry.indexOf('bootstrap-first.css') < entry.indexOf('css/styles.css'));
  assert.match(entry, /data-server-store[\s\S]*landing\/server-store[\s\S]*landing\/legacy-home/);
  assert.doesNotMatch(entry, /^import .*bootstrap-global/m, 'bootstrap-global would bring Bootstrap CSS after the site');
});

test('the Django branch mounts the reviews and never talks to Supabase', () => {
  const store = read('src/landing/server-store.tsx');

  assert.match(store, /resenasReactRoot[\s\S]*<Testimonios/);
  assert.doesNotMatch(store, /supabase|fetchCategories|entry\/shared/);
});

test('the Django branch lets the visitor pause the rotating showcase and respects reduced motion', () => {
  const store = read('src/landing/server-store.tsx');

  assert.match(store, /data-showcase-pause/);
  assert.match(store, /prefers-reduced-motion: reduce[\s\S]*addEventListener\('change'/);
  assert.match(store, /ride: false/, 'a paused carousel must not restart on mouse leave');
});

test('the Django pages drive the one header with the same module, the static landing keeps its own', () => {
  // The Django landing, products and sign-in pages share parciales/_cabecera.html, so they share
  // its script (src/ui/site-shell.ts). The static index.html of the Vite dev server keeps the
  // older header and its module.
  for (const file of ['src/landing/server-store.tsx', 'src/products/server-products.ts', 'src/acceso/server-acceso.ts', 'src/entry/shell.ts']) {
    assert.match(read(file), /import \{ initSiteShell \} from '(?:@src\/ui|\.\.\/ui)\/site-shell'/, file);
  }
  assert.match(read('src/landing/legacy-home.tsx'), /import \{ governHeader \} from '\.\/header-state'/);
});

// The scroll choreography of the landing (src/landing/landing-motion.ts, GSAP and ScrollTrigger).
test('landing motion runs only when motion is allowed, reverts when it is not, and never moves the film', () => {
  const source = read('src/landing/landing-motion.ts');

  assert.match(source, /prefers-reduced-motion: no-preference/);
  assert.match(source, /gsap\.matchMedia\(\)/);
  assert.match(source, /revert\(\)/);
  assert.doesNotMatch(source, /home-hero-video__media|querySelector\([^)]*video/, 'the film is never a target');
  assert.doesNotMatch(source, /autoAlpha/, 'visibility:hidden would take a hidden card out of the tab order');
  assert.match(source, /clearProps/, 'clip-path and transforms are cleared at the end: the final state is the CSS one');
  assert.match(source, /ScrollTrigger\.batch/);
  assert.match(source, /resenasReactRoot/, 'React owns the reviews: the titles split must skip them');
});

test('the CSS hides nothing for the motion and the hero opens only when motion is allowed', () => {
  const css = read('css/components/store-motion.css');

  assert.doesNotMatch(css, /storefront-frame|scale\(1\.04\)/, 'the old zoom of the film is gone');
  assert.doesNotMatch(css, /\[data-(rise|bento-tile|kinetic-line)\][^{]*\{[^}]*opacity:\s*0/);
  assert.match(css, /@media \(prefers-reduced-motion: no-preference\)[\s\S]*home-hero-video__frame[\s\S]*hero-open/);
  assert.match(css, /\.home-hero-video \{[^}]*aspect-ratio: 16 \/ 9/);
});

test('the home entry loads the motion after the page and survives its failure', () => {
  const entry = read('src/entry/home.tsx');

  assert.match(entry, /import\('@src\/landing\/landing-motion'\)[\s\S]*initLandingMotion[\s\S]*catch/);
});

test('the boutique follows the scroll independently of the hero film', () => {
  const html = read('backend/ventas/templates/ventas/index.html');
  assert.doesNotMatch(html, /class="hero-hearth"|data-store-hearth/);
  const engine = read('src/boutique/scene.js');
  for (const token of ['#bento', 'drawImage', 'prefers-reduced-motion: reduce', 'visibilitychange', 'clipPath']) assert.ok(engine.includes(token));
});
test('public pages share a still boutique photo without requiring canvas', () => {
  for(const page of ['index','productos','acceso']){
    assert.match(read('backend/ventas/templates/ventas/'+page+'.html'), /<body[^>]+data-boutique/);
  }
  assert.match(read('css/components/boutique-scene.css'), /url\("\.\.\/\.\.\/src\/boutique\/1-1440.webp"\)/);
});
