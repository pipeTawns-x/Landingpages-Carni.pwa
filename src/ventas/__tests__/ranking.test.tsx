/**
 * El orden del ranking: qué cortes entran según la medida, cuál va primero y qué tan larga es la
 * barra de cada uno. Funciones puras: lo que entra es la respuesta del servidor, tal cual.
 */
import { describe, expect, test } from '@jest/globals';
import { ordenarCortes, valorDe } from '../ranking';
import { VENTAS_7 } from './datosDeEjemplo';

const nombres = (medida: Parameters<typeof ordenarCortes>[1], orden: Parameters<typeof ordenarCortes>[2]) =>
  ordenarCortes(VENTAS_7.cortes, medida, orden).filas.map((fila) => fila.corte.nombre);

describe('ordenarCortes', () => {
  test('ingresos: el que más dejó va primero y los tres cortes entran', () => {
    expect(nombres('ingresos', 'mas')).toEqual(['Bistec', 'Molida', 'Camiseta']);
    expect(ordenarCortes(VENTAS_7.cortes, 'ingresos', 'mas').total).toBe(3);
  });

  test('menos vendidos es el orden contrario, con las mismas barras', () => {
    const arriba = ordenarCortes(VENTAS_7.cortes, 'ingresos', 'mas').filas;
    const abajo = ordenarCortes(VENTAS_7.cortes, 'ingresos', 'menos').filas;

    expect(abajo.map((fila) => fila.corte.nombre)).toEqual(['Camiseta', 'Molida', 'Bistec']);
    // La barra mide contra el mejor corte, venga el orden que venga: el líder sigue llenando la suya.
    expect(abajo.find((fila) => fila.corte.nombre === 'Bistec')?.fraccion).toBe(1);
    expect(abajo.find((fila) => fila.corte.nombre === 'Molida')?.fraccion).toBeCloseTo(
      arriba.find((fila) => fila.corte.nombre === 'Molida')?.fraccion ?? -1
    );
  });

  test('la barra de cada corte es lo que vendió contra lo que vendió el primero', () => {
    const fracciones = Object.fromEntries(
      ordenarCortes(VENTAS_7.cortes, 'ingresos', 'mas').filas.map((fila) => [fila.corte.nombre, fila.fraccion])
    );

    expect(fracciones.Bistec).toBe(1);
    expect(fracciones.Molida).toBeCloseTo(630 / 860, 4);
    expect(fracciones.Camiseta).toBeCloseTo(500 / 860, 4);
  });

  test('kilos: solo entran los cortes que se venden por kilo', () => {
    expect(nombres('kilos', 'mas')).toEqual(['Molida', 'Bistec']);
    expect(ordenarCortes(VENTAS_7.cortes, 'kilos', 'mas').total).toBe(2);
  });

  test('piezas: solo entran los cortes que se venden por pieza', () => {
    expect(nombres('piezas', 'mas')).toEqual(['Camiseta']);
  });

  test('pedidos: el empate se desempata por nombre, también al revés', () => {
    expect(nombres('pedidos', 'mas')).toEqual(['Bistec', 'Molida', 'Camiseta']);
    expect(nombres('pedidos', 'menos')).toEqual(['Camiseta', 'Bistec', 'Molida']);
  });

  test('un corte sin nada en esa medida no entra: ni un cero ni un número ilegible', () => {
    const cortes = [
      { ...VENTAS_7.cortes[0], kilos: '0.000' },
      { ...VENTAS_7.cortes[1], kilos: 'abc' }
    ];

    expect(ordenarCortes(cortes, 'kilos', 'mas')).toEqual({ filas: [], total: 0 });
  });

  test('sin cortes no hay filas', () => {
    expect(ordenarCortes([], 'ingresos', 'mas')).toEqual({ filas: [], total: 0 });
  });
});

describe('valorDe', () => {
  test('lee la medida pedida como número, o nada si el corte no la tiene', () => {
    const [bistec, , camiseta] = VENTAS_7.cortes;

    expect(valorDe(bistec, 'kilos')).toBe(4.3);
    expect(valorDe(bistec, 'piezas')).toBeNull();
    expect(valorDe(camiseta, 'kilos')).toBeNull();
    expect(valorDe(camiseta, 'piezas')).toBe(2);
    expect(valorDe(bistec, 'ingresos')).toBe(860);
    expect(valorDe(bistec, 'pedidos')).toBe(3);
  });
});
