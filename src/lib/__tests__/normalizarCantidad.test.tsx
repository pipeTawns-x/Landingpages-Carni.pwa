import { expect, test } from '@jest/globals';
import { normalizarCantidad } from '../solicitudLinea';

test.each([
  ['1,500', '1500'],
  ['1,250.50', '1250.50'],
  ['12,345,678', '12345678'],
  ['1,5', '1.5'],
  ['0,750', '0.750'],
  ['1.', '1'],
  [' 2.25 ', '2.25'],
  ['', '']
])('%s se lee como %s', (escrito, leido) => {
  expect(normalizarCantidad(escrito)).toBe(leido);
});
