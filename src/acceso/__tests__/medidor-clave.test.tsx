import { puntuarClave } from '../medidor-clave';

describe('puntuarClave', () => {
  it.each([
    ['', 0],
    ['abc', 1],
    ['abcdefgh', 2],
    ['Abcdefg1', 3],
    ['Abcdefg1xyz!', 4]
  ])('%p scores %p', (clave, nivel) => {
    expect(puntuarClave(clave)).toBe(nivel);
  });
});
