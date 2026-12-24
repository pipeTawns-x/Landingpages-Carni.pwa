/**
 * Cómo se llaman las seis temporalidades, sus barras y aquello contra lo que se comparan. Las fechas
 * son las que manda el servidor: el primer día de cada barra.
 */
import { describe, expect, test } from '@jest/globals';
import { compararCon, enQuePeriodo, esTemporalidad, nombrarBarra, nombrarRango, rotularBarra, TODAS } from '../temporalidad';
import type { Barra, Temporalidad, Ventas } from '../tipos';
import {
  VENTAS_7,
  VENTAS_8_SEMANAS,
  VENTAS_ANIO,
  VENTAS_DE_ANTES,
  VENTAS_HORA,
  VENTAS_MES,
  VENTAS_SEMESTRE
} from './datosDeEjemplo';

const barra = (fecha: string, hora: number | null = null): Barra => ({ ...VENTAS_7.serie[0], fecha, hora });

describe('las temporalidades', () => {
  test('son seis, de la más corta a la más larga, y ninguna otra', () => {
    expect(TODAS).toEqual(['hora', 'dia', 'semana', 'mes', 'semestre', 'anio']);
    expect(['dia', 'siglo', 7, undefined].map(esTemporalidad)).toEqual([true, false, false, false]);
  });

  test.each<[Temporalidad, Barra, string]>([
    ['hora', barra('2026-12-13', 11), 'de 11 am a 12 pm'],
    ['dia', barra('2026-12-19'), 'sábado, 19 de diciembre'],
    ['semana', barra('2026-10-27'), 'del 27 de octubre al 2 de noviembre'],
    ['mes', barra('2026-12-01'), 'diciembre de 2026'],
    ['semestre', barra('2026-01-01'), 'enero a junio de 2026'],
    ['semestre', barra('2025-07-01'), 'julio a diciembre de 2025'],
    ['anio', barra('2024-01-01'), '2024']
  ])('una barra de «%s» se dice completa', (por, una, nombre) => {
    expect(nombrarBarra(por, una)).toBe(nombre);
  });

  test('abajo de su barra se lee lo corto, y lo que se repite va solo donde cambia', () => {
    const rotulos = (por: Temporalidad, ...barras: Barra[]): string[] =>
      barras.map((una, lugar) => {
        const { principal, resto = '', segundo } = rotularBarra(por, una, lugar === 0);
        return `${principal}${resto}${segundo ? ` ${segundo}` : ''}`;
      });

    expect(rotulos('hora', barra('2026-12-13', 10), barra('2026-12-13', 11), barra('2026-12-13', 12), barra('2026-12-13', 13))).toEqual([
      '10 am',
      '11',
      '12 pm',
      '1'
    ]);
    expect(rotulos('dia', barra('2026-12-19'))).toEqual(['sáb 19']);
    expect(rotulos('semana', barra('2026-10-27'))).toEqual(['27 oct']);
    expect(rotulos('mes', barra('2025-11-01'), barra('2025-12-01'), barra('2026-01-01'))).toEqual(['nov 2025', 'dic', 'ene 2026']);
    expect(rotulos('semestre', barra('2025-07-01'), barra('2026-01-01'))).toEqual(['jul-dic 2025', 'ene-jun 2026']);
    expect(rotulos('anio', barra('2025-01-01'))).toEqual(['2025']);
  });

  test('si el año cambia en la segunda barra, la primera no lo dice: no cabrían los dos', () => {
    expect(rotularBarra('mes', barra('2025-12-01'), true).segundo).toBeUndefined();
  });
});

describe('el rango', () => {
  test.each<[string, Pick<Ventas, 'por' | 'desde' | 'hasta'>]>([
    ['dom 13 dic 2026', VENTAS_HORA],
    ['7 al 13 dic 2026', VENTAS_7],
    ['30 nov al 6 dic 2026', VENTAS_DE_ANTES],
    ['19 oct al 13 dic 2026', VENTAS_8_SEMANAS],
    ['19 nov 2025 al 13 ene 2026', { por: 'semana', desde: '2025-11-19', hasta: '2026-01-13' }],
    ['ene a dic 2026', VENTAS_MES],
    ['feb 2026 a ene 2027', { por: 'mes', desde: '2026-02-01', hasta: '2027-01-05' }],
    ['ene 2024 a dic 2026', VENTAS_SEMESTRE],
    ['2022 a 2026', VENTAS_ANIO]
  ])('se escribe corto: «%s»', (escrito, ventas) => {
    expect(nombrarRango(ventas)).toBe(escrito);
  });
});

describe('cuánto cubre y contra qué se compara', () => {
  test.each<[string, Ventas]>([
    ['hoy', VENTAS_HORA],
    ['ese día', { ...VENTAS_HORA, en_curso: null }],
    ['en 7 días', VENTAS_7],
    ['en 8 semanas', VENTAS_8_SEMANAS],
    ['en 12 meses', VENTAS_MES],
    ['en 3 años', VENTAS_SEMESTRE],
    ['en 5 años', VENTAS_ANIO]
  ])('dentro de una frase: «%s»', (frase, ventas) => {
    expect(enQuePeriodo(ventas)).toBe(frase);
  });

  test.each<[string, string, Ventas]>([
    ['contra ayer a esta hora', 'Ayer a esta hora no había ventas', VENTAS_HORA],
    ['contra el día anterior', 'Sin ventas el día anterior', { ...VENTAS_HORA, en_curso: null }],
    ['contra los 7 días de antes', 'Sin ventas los 7 días de antes', VENTAS_7],
    ['contra las 8 semanas de antes', 'Sin ventas las 8 semanas de antes', VENTAS_8_SEMANAS],
    ['contra los 12 meses de antes', 'Sin ventas los 12 meses de antes', VENTAS_MES],
    ['este semestre contra el anterior', 'Sin ventas el semestre anterior', VENTAS_SEMESTRE],
    ['el último semestre contra el anterior', 'Sin ventas el semestre anterior', { ...VENTAS_SEMESTRE, en_curso: null }],
    ['2026 contra 2025 a esta fecha', 'Sin ventas en 2025', VENTAS_ANIO],
    ['2026 contra 2025', 'Sin ventas en 2025', { ...VENTAS_ANIO, en_curso: null }]
  ])('«%s», y sin nada con qué comparar «%s»', (contra, sinVentas, ventas) => {
    expect(compararCon(ventas)).toEqual({ contra, sinVentas });
  });
});
