/**
 * Los globales de Jest se importan a mano: `tsconfig.json` fija `types` sin los
 * de Jest, así que `describe` y `expect` no existen para TypeScript aunque sí
 * existan al ejecutar.
 */
import { describe, expect, test } from '@jest/globals';
import semilla from '@src/data/semillaCatalogo.json';
import {
  FOTOS_DE_CATEGORIA,
  FOTOS_VETADAS,
  elegirPresentacion,
  unidadDe,
  type Presentacion
} from '../presentacionProducto';

/**
 * Se prueba contra la copia real del catálogo (la semilla de 87 productos) y no
 * contra datos inventados: lo que importa es que las listas de la landing caigan
 * en la presentación que el diseño espera.
 */
const FILAS = semilla as Array<{ id: number; name: string; image_url: string | null; category_slug: string }>;

function lista(ids: number[]): Array<{ id: number; foto: string | null }> {
  return ids.map((id) => {
    const fila = FILAS.find((f) => f.id === id);
    if (!fila) {
      throw new Error(`El producto ${id} no está en la semilla`);
    }
    return { id, foto: fila.image_url };
  });
}

function presentaciones(ids: number[]): Presentacion[] {
  const mapa = elegirPresentacion(lista(ids));
  return ids.map((id) => mapa.get(id) as Presentacion);
}

describe('elegirPresentacion', () => {
  test('ofertas 40, 41 y 42: foto propia, foto vetada y foto de categoría', () => {
    // 41 sigue con `premium.webp` (vetada). 42 pasó a `comercio-v1/categoria-ofertas.webp`
    // (commit 934dadf3): una foto de categoría nunca pasa por foto del producto.
    expect(presentaciones([40, 41, 42])).toEqual(['foto', 'tipografica', 'ilustrativa']);
  });

  test('populares 14, 12, 1 y 3: dos fotos propias y dos ilustrativas', () => {
    // 1 usa `res.webp` (categoría, una vez); 3 usa `diezmillo-ejemplo.webp` (generada).
    expect(presentaciones([14, 12, 1, 3])).toEqual(['foto', 'foto', 'ilustrativa', 'ilustrativa']);
  });

  test('los productos de pollo: el recorte con marca de agua y los que no tienen foto son tipográficos, el resto se rotula', () => {
    const ids = FILAS.filter((f) => f.category_slug === 'pollo').map((f) => f.id);
    expect(ids).toHaveLength(13);
    // 21 usa `pollo-detalle.webp` (vetada). 22, 23 y 25-28 son `-ejemplo`. 24 usa `categoria-pollo.webp`.
    // Los cinco de los letreros de la tienda (54 a 58) todavía no tienen foto.
    expect(presentaciones(ids)).toEqual([
      'tipografica',
      ...Array(7).fill('ilustrativa'),
      ...Array(5).fill('tipografica')
    ]);
  });

  test('pollo-detalle.webp es tipográfica: recorte del collage con marca de agua, mismo veto que pollo.webp', () => {
    const mapa = elegirPresentacion([{ id: 21, foto: '/img/products/pollo-detalle.webp' }]);
    expect(mapa.get(21)).toBe('tipografica');
  });

  test('Rib Eye (8) es foto: ya usa tomahawk.webp, que PENDIENTES.md describe como ojo de costilla', () => {
    expect(presentaciones([8])).toEqual(['foto']);
  });

  test('una foto generada `-ejemplo` nunca es foto: PENDIENTES.md y LFPC art. 32 piden rotularla', () => {
    const mapa = elegirPresentacion([
      { id: 1, foto: '/img/products/diezmillo-ejemplo.webp' },
      { id: 2, foto: '/img/products/diezmillo-ejemplo.webp?v=2' },
      { id: 3, foto: '/img/products/diezmillo-ejemplo.webp' }
    ]);
    expect([mapa.get(1), mapa.get(2), mapa.get(3)]).toEqual(['ilustrativa', 'ilustrativa', 'ilustrativa']);
  });

  test('una foto propia del producto sigue siendo foto', () => {
    const mapa = elegirPresentacion([{ id: 1, foto: '/img/products/porterhouse.webp' }]);
    expect(mapa.get(1)).toBe('foto');
  });

  test('una foto categoria-* usada una vez es ilustrativa y usada tres veces es tipográfica', () => {
    const una = elegirPresentacion([{ id: 1, foto: '/img/comercio-v1/categoria-cerdo.webp' }]);
    expect(una.get(1)).toBe('ilustrativa');
    const tres = elegirPresentacion(
      [1, 2, 3].map((id) => ({ id, foto: '/img/comercio-v1/categoria-cerdo.webp' }))
    );
    expect([1, 2, 3].map((id) => tres.get(id))).toEqual(['tipografica', 'tipografica', 'tipografica']);
  });

  test('sin foto, la presentación es tipográfica', () => {
    const mapa = elegirPresentacion([{ id: 99, foto: null }]);
    expect(mapa.get(99)).toBe('tipografica');
  });

  test('una foto de categoría que se repite más de dos veces deja de servir', () => {
    // La semilla ya no repite fotos: se prueba con una lista sintética de `res.webp`.
    const res = (ids: number[]) => ids.map((id) => ({ id, foto: '/img/products/res.webp' }));
    const tres = elegirPresentacion(res([1, 2, 3]));
    expect([1, 2, 3].map((id) => tres.get(id))).toEqual(['tipografica', 'tipografica', 'tipografica']);
    // Con dos veces todavía sirve de ilustración.
    const dos = elegirPresentacion(res([1, 2]));
    expect([1, 2].map((id) => dos.get(id))).toEqual(['ilustrativa', 'ilustrativa']);
  });

  test('la decisión se toma sobre la lista visible: la misma foto cambia de presentación', () => {
    const res = (ids: number[]) => ids.map((id) => ({ id, foto: '/img/products/res.webp' }));
    expect(elegirPresentacion(res([1])).get(1)).toBe('ilustrativa');
    expect(elegirPresentacion(res([1, 2, 3])).get(1)).toBe('tipografica');
  });

  test('solo cuenta el nombre del archivo: una URL completa o con consulta se reconoce igual', () => {
    const mapa = elegirPresentacion([
      { id: 1, foto: 'https://ejemplo.test/storage/res.webp?v=2' },
      { id: 2, foto: '/img/products/POLLO.webp' },
      { id: 3, foto: 'https://ejemplo.test/storage/propia-del-dueno.webp' }
    ]);
    expect(mapa.get(1)).toBe('ilustrativa');
    expect(mapa.get(2)).toBe('tipografica');
    expect(mapa.get(3)).toBe('foto');
  });

  test('ninguna foto vetada sirve a la vez de ilustración', () => {
    for (const vetada of FOTOS_VETADAS) {
      const mapa = elegirPresentacion([{ id: 1, foto: `/img/products/${vetada}` }]);
      expect(mapa.get(1)).toBe('tipografica');
    }
    expect(FOTOS_DE_CATEGORIA.has('res.webp')).toBe(true);
  });
});

describe('unidadDe', () => {
  test('los paquetes se cobran por paquete', () => {
    expect(unidadDe('Paquete Asador 4 a 6 Personas')).toBe('paquete');
    expect(unidadDe('Paquete Parrillada Familiar 8 a 10 Personas')).toBe('paquete');
    expect(unidadDe('Paquete Familiar de Res')).toBe('paquete');
  });

  test('"Paquete Carnitas por Kilo" se cobra por kilo', () => {
    expect(unidadDe('Paquete Carnitas por Kilo')).toBe('kg');
  });

  test('un corte suelto se cobra por kilo', () => {
    expect(unidadDe('Filete Mignon')).toBe('kg');
    // "Paquete" solo cuenta al inicio del nombre.
    expect(unidadDe('Carne para paquete')).toBe('kg');
  });
});
