import { describe, expect, it } from '@jest/globals';
import { codigo39 } from '../codigoDeBarras';

describe('codigo39', () => {
  it('dibuja diez caracteres de cinco barras, sin encimarlas y dentro del ancho', () => {
    const codigo = codigo39('34da1628');

    expect(codigo?.barras).toHaveLength(10 * 5);
    // Six narrow elements and three wide ones, plus the narrow gap between characters.
    expect(codigo?.ancho).toBe(10 * 16 - 1);
    codigo?.barras.reduce((fin, barra) => {
      expect(barra.x).toBeGreaterThanOrEqual(fin === 0 ? 0 : fin + 1);
      return barra.x + barra.ancho;
    }, 0);
  });

  it('cada número de pedido da barras distintas, sin importar mayúsculas', () => {
    const todos = '0123456789abcdef'.split('').map((c) => JSON.stringify(codigo39(c)));

    expect(new Set(todos).size).toBe(16);
    expect(codigo39('ABCDEF')).toEqual(codigo39('abcdef'));
  });

  it('no inventa barras para lo que no sabe escribir', () => {
    expect(codigo39('')).toBeNull();
    expect(codigo39('pedido')).toBeNull();
    expect(codigo39('12*34')).toBeNull();
  });
});
