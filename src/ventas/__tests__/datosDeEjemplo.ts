/**
 * Las respuestas del servidor que usan las pruebas, y los dobles de `fetch` y de `matchMedia`.
 *
 * Los números son los mismos que `backend/ventas/tests/test_grafica.py` calcula a mano para sus
 * siete y sus treinta días (los mismos pedidos, los mismos totales, las mismas participaciones):
 * si una cifra de aquí cambia, cambia allá. No es un archivo de pruebas, así que Jest no lo recoge.
 */
import { jest } from '@jest/globals';
import type { Corte, Dia, Ventas } from '../tipos';

function dia(fecha: string, extra: Partial<Dia> = {}): Dia {
  return { fecha, kilos: '0.000', piezas: 0, ingresos_mxn: '0.00', pedidos: 0, ...extra };
}

const BISTEC: Corte = {
  id: 1,
  nombre: 'Bistec',
  kilos: '4.300',
  piezas: null,
  ingresos_mxn: '860.00',
  pedidos: 3,
  participacion: { kilos: '48.9', piezas: null, ingresos: '43.2', pedidos: '60.0' }
};

const MOLIDA: Corte = {
  id: 2,
  nombre: 'Molida',
  kilos: '4.500',
  piezas: null,
  ingresos_mxn: '630.00',
  pedidos: 3,
  participacion: { kilos: '51.1', piezas: null, ingresos: '31.7', pedidos: '60.0' }
};

const CAMISETA: Corte = {
  id: 3,
  nombre: 'Camiseta',
  kilos: null,
  piezas: 2,
  ingresos_mxn: '500.00',
  pedidos: 1,
  participacion: { kilos: null, piezas: '100.0', ingresos: '25.1', pedidos: '20.0' }
};

/** Del lunes 7 al domingo 13 de diciembre de 2026, con el pedido cancelado fuera. */
export const VENTAS_7: Ventas = {
  dias: 7,
  desde: '2026-12-07',
  hasta: '2026-12-13',
  cortes: [BISTEC, MOLIDA, CAMISETA],
  totales: { kilos: '8.800', piezas: 2, ingresos_mxn: '1990.00', pedidos: 5 },
  serie: [
    dia('2026-12-07', { kilos: '0.500', ingresos_mxn: '70.00', pedidos: 1 }),
    dia('2026-12-08', { kilos: '0.300', ingresos_mxn: '60.00', pedidos: 1 }),
    dia('2026-12-09'),
    dia('2026-12-10', { kilos: '4.500', ingresos_mxn: '720.00', pedidos: 1 }),
    dia('2026-12-11'),
    dia('2026-12-12'),
    dia('2026-12-13', { kilos: '3.500', piezas: 2, ingresos_mxn: '1140.00', pedidos: 2 })
  ]
};

/** Los treinta días hasta el mismo domingo: suman la camiseta del sábado 6 de diciembre. */
export const VENTAS_30: Ventas = {
  dias: 30,
  desde: '2026-11-14',
  hasta: '2026-12-13',
  cortes: [
    { ...BISTEC, participacion: { ...BISTEC.participacion, ingresos: '38.4', pedidos: '50.0' } },
    {
      ...CAMISETA,
      piezas: 3,
      ingresos_mxn: '750.00',
      pedidos: 2,
      participacion: { kilos: null, piezas: '100.0', ingresos: '33.5', pedidos: '33.3' }
    },
    { ...MOLIDA, participacion: { ...MOLIDA.participacion, ingresos: '28.1', pedidos: '50.0' } }
  ],
  totales: { kilos: '8.800', piezas: 3, ingresos_mxn: '2240.00', pedidos: 6 },
  serie: Array.from({ length: 30 }, (_, indice) => {
    const fecha = new Date(Date.UTC(2026, 10, 14 + indice)).toISOString().slice(0, 10);
    const de7 = VENTAS_7.serie.find((hecho) => hecho.fecha === fecha);
    if (de7) return de7;
    return fecha === '2026-12-06' ? dia(fecha, { piezas: 1, ingresos_mxn: '250.00', pedidos: 1 }) : dia(fecha);
  })
};

/** Un periodo sin ventas: ningún corte, totales en cero y un renglón de ceros por día. */
export const VENTAS_VACIAS: Ventas = {
  dias: 7,
  desde: '2030-01-01',
  hasta: '2030-01-07',
  cortes: [],
  totales: { kilos: '0.000', piezas: 0, ingresos_mxn: '0.00', pedidos: 0 },
  serie: Array.from({ length: 7 }, (_, indice) => dia(`2030-01-0${indice + 1}`))
};

/** Doce cortes: tres más que los que la lista enseña de entrada. */
export const VENTAS_12_CORTES: Ventas = {
  ...VENTAS_7,
  cortes: Array.from({ length: 12 }, (_, indice) => ({
    id: 100 + indice,
    nombre: `Corte ${String.fromCharCode(65 + indice)}`,
    kilos: `${12 - indice}.000`,
    piezas: null,
    ingresos_mxn: `${(12 - indice) * 100}.00`,
    pedidos: 12 - indice,
    participacion: { kilos: '8.3', piezas: null, ingresos: '8.3', pedidos: '8.3' }
  }))
};

/** Un periodo en el que solo se vendió por pieza: sin kilos que dibujar. */
export const VENTAS_SOLO_PIEZAS: Ventas = {
  ...VENTAS_7,
  cortes: [CAMISETA],
  totales: { kilos: '0.000', piezas: 2, ingresos_mxn: '500.00', pedidos: 1 },
  serie: VENTAS_7.serie.map((hecho) => ({ ...hecho, kilos: '0.000' }))
};

export interface RespuestaDoble {
  ok: boolean;
  status: number;
  headers: { get: (nombre: string) => string | null };
  json: () => Promise<unknown>;
}

/** Lo mínimo de una `Response` que lee el código: estado, tipo de contenido y cuerpo JSON. */
export function respuestaJson(
  cuerpo: unknown,
  { status = 200, tipo = 'application/json' }: { status?: number; tipo?: string } = {}
): Response {
  const doble: RespuestaDoble = {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (nombre) => (nombre.toLowerCase() === 'content-type' ? tipo : null) },
    json: async () => cuerpo
  };
  return doble as unknown as Response;
}

export const fetchDoble = jest.fn<typeof fetch>();

/** Contesta a cada petición con los datos del periodo que pidió (`dias`). */
export function servirPeriodos(porDias: Record<number, unknown>): void {
  fetchDoble.mockImplementation(async (entrada) => {
    const dias = Number(new URL(String(entrada), 'http://localhost').searchParams.get('dias'));
    return respuestaJson(porDias[dias]);
  });
}

/** Una petición que se resuelve cuando la prueba lo decide, para ver el estado de espera. */
export function pendiente<T>(): { promesa: Promise<T>; resolver: (valor: T) => void; fallar: (error: Error) => void } {
  let resolver!: (valor: T) => void;
  let fallar!: (error: Error) => void;
  const promesa = new Promise<T>((alResolver, alFallar) => {
    resolver = alResolver;
    fallar = alFallar;
  });
  return { promesa, resolver, fallar };
}

/** `matchMedia` de jsdom no existe: este doble dice si la persona pidió menos movimiento. */
export function fingirMovimiento(reducido: boolean): void {
  Object.defineProperty(window, 'matchMedia', {
    configurable: true,
    writable: true,
    value: (consulta: string) => ({
      matches: reducido && consulta.includes('prefers-reduced-motion'),
      media: consulta,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      addListener: () => undefined,
      removeListener: () => undefined,
      dispatchEvent: () => false,
      onchange: null
    })
  });
}

/**
 * En desarrollo Motion avisa por consola cuando se le dice que el movimiento está reducido, y las
 * pruebas lo dicen a propósito. Calla solo ese aviso; cualquier otro `console.warn` se sigue viendo.
 * Devuelve la función que lo deja como estaba.
 */
export function callarAvisoDeMovimiento(): () => void {
  const original = console.warn;
  const espia = jest.spyOn(console, 'warn').mockImplementation((...argumentos: unknown[]) => {
    if (!String(argumentos[0]).includes('Reduced Motion')) original(...argumentos);
  });
  return () => espia.mockRestore();
}
