/**
 * El reparto del mosaico: el tamaño de cada loseta es lo que vende su corte, sin huecos ni encimes.
 * Son cuentas puras, así que se comprueban con números y no con la pantalla.
 */
import { describe, expect, test } from '@jest/globals';
import { repartir, type Rectangulo } from '../reparto';

const area = ({ ancho, alto }: Rectangulo) => (ancho * alto) / 100;
const seEnciman = (a: Rectangulo, b: Rectangulo) =>
  a.izquierda + a.ancho > b.izquierda + 1e-6 &&
  b.izquierda + b.ancho > a.izquierda + 1e-6 &&
  a.arriba + a.alto > b.arriba + 1e-6 &&
  b.arriba + b.alto > a.arriba + 1e-6;

describe('repartir', () => {
  test('el área de cada loseta es exactamente su parte del total, en el orden en que llegan', () => {
    const partes = [21.4, 19.7, 11, 10.5, 6.5, 30.9];
    const losetas = repartir(partes, 620, 380);

    expect(losetas).toHaveLength(6);
    losetas.forEach((loseta, lugar) => expect(area(loseta)).toBeCloseTo(partes[lugar], 6));
  });

  test('las losetas llenan la caja: ninguna se sale y ninguna se encima en otra', () => {
    const losetas = repartir([40, 25, 15, 12, 8], 300, 380);

    losetas.forEach((loseta, lugar) => {
      expect(loseta.izquierda).toBeGreaterThanOrEqual(0);
      expect(loseta.arriba).toBeGreaterThanOrEqual(0);
      expect(loseta.izquierda + loseta.ancho).toBeLessThanOrEqual(100 + 1e-6);
      expect(loseta.arriba + loseta.alto).toBeLessThanOrEqual(100 + 1e-6);
      losetas.slice(lugar + 1).forEach((otra) => expect(seEnciman(loseta, otra)).toBe(false));
    });
    expect(losetas.reduce((suma, loseta) => suma + area(loseta), 0)).toBeCloseTo(100, 6);
  });

  test('la primera queda arriba a la izquierda y la última termina abajo a la derecha', () => {
    const losetas = repartir([30, 25, 20, 15, 10], 620, 380);
    const ultima = losetas[losetas.length - 1];

    expect([losetas[0].izquierda, losetas[0].arriba]).toEqual([0, 0]);
    expect(ultima.izquierda + ultima.ancho).toBeCloseTo(100, 6);
    expect(ultima.arriba + ultima.alto).toBeCloseTo(100, 6);
  });

  test('ninguna loseta sale como una tira que no se pueda leer, ni ancha ni en un teléfono', () => {
    for (const [ancho, alto] of [
      [620, 380],
      [310, 384]
    ]) {
      for (const { ancho: largo, alto: altura } of repartir([21.4, 19.7, 11, 10.5, 6.5, 30.9], ancho, alto)) {
        const proporcion = (largo * ancho) / (altura * alto);
        expect(proporcion).toBeGreaterThan(0.4);
        expect(proporcion).toBeLessThan(4);
      }
    }
  });

  test('un solo corte ocupa la caja entera', () => {
    expect(repartir([7], 620, 380)).toEqual([{ izquierda: 0, arriba: 0, ancho: 100, alto: 100 }]);
  });

  test('sin partes, con una que no es mayor que cero o sin caja, no hay nada que repartir', () => {
    expect(repartir([], 620, 380)).toEqual([]);
    expect(repartir([10, 0], 620, 380)).toEqual([]);
    expect(repartir([10, NaN], 620, 380)).toEqual([]);
    expect(repartir([10, 5], 0, 380)).toEqual([]);
  });
});
