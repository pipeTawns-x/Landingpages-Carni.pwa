/**
 * Each product its own photo (Eduardo: Alas Adobadas and Alas Naturales showed the same image).
 * The catalogue paints `image_url` from the products of supabase/seed.sql, so two products with
 * the same path show the same photo. Photos already in public/img are matched to the product they
 * really show. The others carry a generated example photo, named `-ejemplo`, or no photo at all:
 * both are listed in public/img/products/PENDIENTES.md. A photo is never reused to fill a gap.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { createHash } = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

const seed = fs.readFileSync(path.resolve(__dirname, '../../supabase/seed.sql'), 'utf8');
/** (category, name, description, price, image, ...) rows of the products insert. */
const catalogue = [...seed.matchAll(/\(\s*'[a-z-]+',\s*'([^']+)',\s*(?:'(?:[^']|'')*'|NULL),\s*[0-9.]+,\s*'((?:\/img\/[^']+)?)'/g)].map(
  (match) => ({ name: match[1], image: match[2] })
);
const withPhoto = (rows) => rows.filter(({ image }) => image);
const products = withPhoto(catalogue);

test('the seed lists the 87 products of the catalogue, 54 of them with a photo', () => {
  assert.equal(catalogue.length, 87);
  assert.equal(products.length, 54);
});

test('every product without a photo is listed in PENDIENTES.md as a photo to take', () => {
  const pending = fs.readFileSync(path.resolve(__dirname, '../../public/img/products/PENDIENTES.md'), 'utf8');
  const listed = [...pending.matchAll(/^- \[ \] (.+)$/gm)].map((match) => match[1]);
  const missing = catalogue.filter(({ image }) => !image).map(({ name }) => name);
  assert.deepEqual(listed.sort(), missing.sort());
});

// Reviewed visually: a whole, raw bird on a board, not the collage of separate chicken cuts.
const wholeChicken = '/img/comercio-v1/categoria-pollo.webp';
const reviewedWholeChicken = '89e09472c3e1ca7b74414079ec72c1610aeec3c102cab31c3f3dd00686aedb98';
// The existing 800px export has different bytes but depicts the very same scene.
const wholeChickenHashes = new Set([
  reviewedWholeChicken,
  '7c49308f049b81dc9580241d9f6f2abf902ed15c54560991b8f29c7749505121',
]);
const fallback = JSON.parse(fs.readFileSync(path.resolve(__dirname, '../../src/data/semillaCatalogo.json'), 'utf8'));
const offline = fallback.map(({ name, image_url: image }) => ({ name, image }));
const photoHash = (image) => createHash('sha256')
  .update(fs.readFileSync(path.resolve(__dirname, '../../public', image.slice(1))))
  .digest('hex');

for (const [source, rows] of [
  ['SQL seed', products],
  ['offline catalogue', withPhoto(offline)],
]) {
  test(`${source}: Pollo Entero uses the reviewed whole-bird photo exclusively`, () => {
    assert.equal(rows.find(({ name }) => name === 'Pollo Entero')?.image, wholeChicken);
    assert.equal(photoHash(wholeChicken), reviewedWholeChicken);
    const usersOfScene = rows.filter(({ image }) => wholeChickenHashes.has(photoHash(image)));
    assert.deepEqual(usersOfScene.map(({ name }) => name), ['Pollo Entero']);
  });
}

const sources = [
  ['SQL seed', products],
  ['offline catalogue', withPhoto(offline)],
];

for (const [source, rows] of sources) {
  test(`${source}: no two products share a photo`, () => {
    const byImage = new Map();
    for (const { name, image } of rows) {
      byImage.set(image, [...(byImage.get(image) ?? []), name]);
    }
    const shared = [...byImage].filter(([, names]) => names.length > 1);
    assert.deepEqual(
      shared.map(([image, names]) => `${image}: ${names.join(', ')}`),
      []
    );
  });

  test(`${source}: no two products share the same photo bytes under different paths`, () => {
    const byHash = new Map();
    for (const { name, image } of rows) {
      const hash = photoHash(image);
      byHash.set(hash, [...(byHash.get(hash) ?? []), `${name} (${image})`]);
    }
    assert.deepEqual([...byHash.values()].filter((names) => names.length > 1), []);
  });
}

test('the offline catalogue and the SQL seed give every product the same photo', () => {
  const seedImages = Object.fromEntries(catalogue.map(({ name, image }) => [name, image]));
  const fallbackImages = Object.fromEntries(offline.map(({ name, image }) => [name, image]));
  assert.deepEqual(fallbackImages, seedImages);
});

// Matched by looking at the file, not by its name: the old names of several files did not match
// what they show (tomahawk.webp is a boneless ribeye; rib-eye.webp and ney_york_strip.webp are T-bones).
const reviewedMatches = {
  'Bistec de Res': '/img/products/res.webp',
  'Rib Eye': '/img/products/tomahawk.webp',
  Porterhouse: '/img/products/porterhouse.webp',
  'T-Bone': '/img/products/ney_york_strip.webp',
  'Chuleta de Cerdo': '/img/products/cerdo.webp',
  'Lomo de Cerdo': '/img/comercio-v1/categoria-cerdo.webp',
  'Retazo con Hueso': '/img/comercio-v1/categoria-carnes-rojas.webp',
  Ranchera: '/img/products/embutidos.webp',
  Longaniza: '/img/comercio-v1/categoria-embutidos.webp',
  'Bistec Adobado': '/img/products/preparadas.webp',
  'Paquete Asador 4 a 6 Personas': '/img/products/premium.webp',
  'Paquete Parrillada Familiar 8 a 10 Personas': '/img/comercio-v1/categoria-ofertas.webp',
  'Pierna y Muslo': '/img/products/pollo-detalle.webp',
  'Gorra Bordada': '/img/comercio-v1/categoria-merch.webp',
  'Hielera Rígida': '/img/products/merch-detalle.webp',
};

for (const [source, rows] of sources) {
  test(`${source}: the existing photos are assigned to the product they show`, () => {
    const actual = Object.fromEntries(rows.filter(({ name }) => name in reviewedMatches).map(({ name, image }) => [name, image]));
    assert.deepEqual(actual, reviewedMatches);
  });
}

test('every example photo the seed uses is named -ejemplo and listed in PENDIENTES.md', () => {
  const pending = fs.readFileSync(path.resolve(__dirname, '../../public/img/products/PENDIENTES.md'), 'utf8');
  const generated = products.filter(({ image }) => image.startsWith('/img/products/') && image.includes('-ejemplo'));
  assert.ok(generated.length > 0, 'expected generated example photos');
  for (const { name, image } of generated) {
    assert.ok(pending.includes(path.basename(image)), `${name}: ${image} is not listed in PENDIENTES.md`);
  }
  // Anything under products/ that is not a historical file must carry the example suffix.
  const historical = /^(bravette_steak|cerdo|embutidos|filet_mignon|flak_steak|frutasverduras|merch|ney_york_strip|otrosproductos|pollo|porterhouse|premium|preparadas|res|rib-eye|skirt_steak|tomahawk|top_sirloin)(-alto|-detalle)?\.(webp|png)$/;
  for (const { name, image } of products) {
    if (image.startsWith('/img/products/') && !historical.test(path.basename(image))) {
      assert.match(image, /-ejemplo\.webp$/, `${name}: ${image} must be labelled -ejemplo`);
    }
  }
});

test('every photo the seed names exists in public/img', () => {
  for (const { name, image } of products) {
    assert.ok(fs.existsSync(path.resolve(__dirname, '../../public', image.slice(1))), `${name}: ${image}`);
  }
});
