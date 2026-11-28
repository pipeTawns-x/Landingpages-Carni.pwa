/**
 * Each product its own photo (Eduardo: Alas Adobadas and Alas Naturales showed the same image).
 * The catalogue paints `image_url` from the products of supabase/seed.sql, so two products with
 * the same path show the same photo. A missing photo is produced by estudio-visual, never filled
 * by reusing another product's image. Until those photos exist the check is a `todo`: it runs,
 * prints every shared image, and turns into a failing test once `PHOTOS_READY` is set to true.
 */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const PHOTOS_READY = false;

const seed = fs.readFileSync(path.resolve(__dirname, '../../supabase/seed.sql'), 'utf8');
/** (category, name, description, price, image, ...) rows of the products insert. */
const products = [...seed.matchAll(/\(\s*'[a-z-]+',\s*'([^']+)',\s*(?:'(?:[^']|'')*'|NULL),\s*[0-9.]+,\s*'(\/img\/[^']+)'/g)].map(
  (match) => ({ name: match[1], image: match[2] })
);

test('the seed lists the 53 products of the catalogue', () => {
  assert.equal(products.length, 53);
});

test(
  'no two products share a photo',
  { todo: PHOTOS_READY ? false : 'waiting for estudio-visual photos and the seed update by datos' },
  () => {
    const byImage = new Map();
    for (const { name, image } of products) {
      byImage.set(image, [...(byImage.get(image) ?? []), name]);
    }
    const shared = [...byImage].filter(([, names]) => names.length > 1);
    assert.deepEqual(
      shared.map(([image, names]) => `${image}: ${names.join(', ')}`),
      []
    );
  }
);

test('every photo the seed names exists in public/img', () => {
  for (const { name, image } of products) {
    assert.ok(fs.existsSync(path.resolve(__dirname, '../../public', image.slice(1))), `${name}: ${image}`);
  }
});
