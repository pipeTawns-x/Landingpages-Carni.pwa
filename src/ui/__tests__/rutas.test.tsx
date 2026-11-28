/**
 * The canonical routes the React shell links to: Django serves the store at "/" and each product
 * at /productos/<id>/ (ventas:producto); the old static files (landing.html, products.html#…)
 * are not where a customer should land.
 */
import { describe, expect, test } from '@jest/globals';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { RUTA_INICIO, rutaDelProducto } from '../rutas';

describe('rutas', () => {
  test('home is the root and a product is its Django sheet', () => {
    expect(RUTA_INICIO).toBe('/');
    expect(rutaDelProducto(41)).toBe('/productos/41/');
    expect(rutaDelProducto('7')).toBe('/productos/7/');
  });

  test('the header and the shell use them instead of the old static files', () => {
    for (const file of ['Encabezado.tsx', 'Carcasa.tsx']) {
      const source = readFileSync(resolve(__dirname, '..', file), 'utf8');
      expect(source).not.toMatch(/landing\.html|products\.html/);
      expect(source).toMatch(/from '\.\/rutas'/);
    }
  });

  test('the search of the old pages also opens the Django sheet of the product', () => {
    const source = readFileSync(resolve(__dirname, '../../components/Lupa/montar.tsx'), 'utf8');
    expect(source).not.toMatch(/products\.html#/);
    expect(source).toMatch(/rutaDelProducto\(producto\.id\)/);
    expect(source).toMatch(/from '@src\/ui\/rutas'/);
  });
});
