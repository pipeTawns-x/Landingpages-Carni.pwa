/**
 * Las respuestas del servidor que usan las pruebas, y los dobles de `fetch` y de `matchMedia`.
 *
 * Los números de los siete días son los mismos que `backend/ventas/tests/test_grafica.py` calcula a
 * mano (los mismos pedidos, los mismos totales, las mismas participaciones): si una cifra de aquí
 * cambia, cambia allá. Jest no lo recoge: su `testMatch` solo busca archivos `.test`.
 */
import { jest } from '@jest/globals';
import type { Barra, Canal, Corte, Temporalidad, Totales, Ventas } from '../tipos';

function dia(fecha: string, extra: Partial<Barra> = {}): Barra {
  return { fecha, hora: null, kilos: '0.000', piezas: 0, ingresos_mxn: '0.00', pedidos: 0, ...extra };
}

/** Todo se vendió en el mostrador, como en las pruebas del servidor: un canal con el cien por ciento. */
function mostrador(totales: Totales): Canal {
  const hubo = (cuenta: number | string): string | null => (Number(cuenta) > 0 ? '100.0' : null);
  return {
    canal: 'mostrador',
    nombre: 'Mostrador',
    ...totales,
    participacion: {
      kilos: hubo(totales.kilos),
      piezas: hubo(totales.piezas),
      ingresos: hubo(totales.ingresos_mxn),
      pedidos: hubo(totales.pedidos)
    }
  };
}

/** Lo que dice cómo se usó la tienda, cuando todo se vendió en el mostrador a un solo cliente. */
function uso(pedidos: number, promedio: string | null): Pick<Ventas, 'compra_promedio_mxn' | 'horas' | 'clientes' | 'entregas' | 'reembolsos'> {
  return {
    compra_promedio_mxn: promedio,
    horas: pedidos > 0 ? [{ dia: 0, hora: 12, pedidos }] : [],
    clientes: { nuevos: pedidos > 0 ? 1 : 0, regresan: 0, sin_telefono: 0 },
    entregas: pedidos > 0 ? [{ tipo: 'mostrador', nombre: 'Mostrador', pedidos }] : [],
    reembolsos: { cuantos: 0, importe_mxn: '0.00' }
  };
}

const TOTALES_7: Totales = { kilos: '8.800', piezas: 2, ingresos_mxn: '1990.00', pedidos: 5 };
const TOTALES_DEL_MES: Totales = { kilos: '8.800', piezas: 3, ingresos_mxn: '2240.00', pedidos: 6 };

const BISTEC: Corte = {
  id: 1,
  nombre: 'Bistec',
  foto: '/media/productos/bistec.webp',
  url: '/panel/productos/1/',
  unidad: 'kg',
  kilos: '4.300',
  piezas: null,
  ingresos_mxn: '860.00',
  pedidos: 3,
  participacion: { kilos: '48.9', piezas: null, ingresos: '43.2', pedidos: '60.0' }
};

const MOLIDA: Corte = {
  id: 2,
  nombre: 'Molida',
  foto: '',
  url: '/panel/productos/2/',
  unidad: 'kg',
  kilos: '4.500',
  piezas: null,
  ingresos_mxn: '630.00',
  pedidos: 3,
  participacion: { kilos: '51.1', piezas: null, ingresos: '31.7', pedidos: '60.0' }
};

const CAMISETA: Corte = {
  id: 3,
  nombre: 'Camiseta',
  foto: '',
  url: '/panel/productos/3/',
  unidad: 'pieza',
  kilos: null,
  piezas: 2,
  ingresos_mxn: '500.00',
  pedidos: 1,
  participacion: { kilos: null, piezas: '100.0', ingresos: '25.1', pedidos: '20.0' }
};

/** Del lunes 7 al domingo 13 de diciembre de 2026, con el pedido cancelado fuera. */
export const VENTAS_7: Ventas = {
  por: 'dia',
  en_curso: 6,
  antes: '2026-12-06',
  despues: null,
  desde: '2026-12-07',
  hasta: '2026-12-13',
  cortes: [BISTEC, MOLIDA, CAMISETA],
  totales: TOTALES_7,
  ...uso(5, '398.00'),
  canales: [mostrador(TOTALES_7)],
  anterior: { desde: '2026-11-30', hasta: '2026-12-06', kilos: '0.000', piezas: 1, ingresos_mxn: '250.00', pedidos: 1 },
  cambio: { kilos: null, piezas: '100', ingresos: '696', pedidos: '400' },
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

/** Los siete días de antes: una sola camiseta, el domingo 6. Ninguna de sus barras va corriendo. */
export const VENTAS_DE_ANTES: Ventas = {
  ...VENTAS_7,
  desde: '2026-11-30',
  hasta: '2026-12-06',
  en_curso: null,
  antes: null,
  despues: '2026-12-13',
  cortes: [{ ...CAMISETA, piezas: 1, ingresos_mxn: '250.00', participacion: { ...CAMISETA.participacion, ingresos: '100.0', pedidos: '100.0' } }],
  totales: { kilos: '0.000', piezas: 1, ingresos_mxn: '250.00', pedidos: 1 },
  ...uso(1, '250.00'),
  canales: [mostrador({ kilos: '0.000', piezas: 1, ingresos_mxn: '250.00', pedidos: 1 })],
  anterior: { desde: '2026-11-23', hasta: '2026-11-29', kilos: '0.000', piezas: 0, ingresos_mxn: '0.00', pedidos: 0 },
  cambio: { kilos: null, piezas: null, ingresos: null, pedidos: null },
  serie: Array.from({ length: 7 }, (_, indice) => {
    const fecha = new Date(Date.UTC(2026, 10, 30 + indice)).toISOString().slice(0, 10);
    return indice === 6 ? dia(fecha, { piezas: 1, ingresos_mxn: '250.00', pedidos: 1 }) : dia(fecha);
  })
};

/** Los doce meses hasta el mismo domingo: todo se vendió en diciembre, con la camiseta del día 6. */
export const VENTAS_MES: Ventas = {
  por: 'mes',
  en_curso: 11,
  antes: '2025-12-31',
  despues: null,
  desde: '2026-01-01',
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
  totales: TOTALES_DEL_MES,
  ...uso(6, '373.33'),
  canales: [mostrador(TOTALES_DEL_MES)],
  anterior: { desde: '2025-01-01', hasta: '2025-12-13', kilos: '50.000', piezas: 0, ingresos_mxn: '7000.00', pedidos: 1 },
  cambio: { kilos: '-82', piezas: null, ingresos: '-68', pedidos: '500' },
  serie: Array.from({ length: 12 }, (_, indice) =>
    dia(`2026-${String(indice + 1).padStart(2, '0')}-01`, indice === 11 ? TOTALES_DEL_MES : {})
  )
};

/** El domingo 13 por horas, de las 8 de la mañana a las 5 de la tarde, cuando van a dar las 2. */
export const VENTAS_HORA: Ventas = {
  ...VENTAS_7,
  por: 'hora',
  desde: '2026-12-13',
  hasta: '2026-12-13',
  en_curso: 5,
  antes: '2026-12-12',
  cortes: [BISTEC, CAMISETA],
  totales: { kilos: '3.500', piezas: 2, ingresos_mxn: '1140.00', pedidos: 2 },
  ...uso(2, '570.00'),
  canales: [mostrador({ kilos: '3.500', piezas: 2, ingresos_mxn: '1140.00', pedidos: 2 })],
  serie: Array.from({ length: 9 }, (_, indice) => {
    const hora = 8 + indice;
    if (hora === 11) return dia('2026-12-13', { hora, kilos: '3.500', ingresos_mxn: '640.00', pedidos: 1 });
    return dia('2026-12-13', hora === 13 ? { hora, piezas: 2, ingresos_mxn: '500.00', pedidos: 1 } : { hora });
  })
};

/** Seis semestres, tres años: el último va corriendo. */
export const VENTAS_SEMESTRE: Ventas = {
  ...VENTAS_MES,
  por: 'semestre',
  desde: '2024-01-01',
  en_curso: 5,
  antes: '2023-12-31',
  serie: ['2024-01-01', '2024-07-01', '2025-01-01', '2025-07-01', '2026-01-01', '2026-07-01'].map((fecha, indice) =>
    dia(fecha, indice === 5 ? TOTALES_DEL_MES : {})
  )
};

/** Cinco años: se vendió más en 2025 que en lo que va de 2026. */
export const VENTAS_ANIO: Ventas = {
  ...VENTAS_MES,
  por: 'anio',
  desde: '2022-01-01',
  en_curso: 4,
  antes: null,
  serie: [2022, 2023, 2024, 2025, 2026].map((anio, indice) => {
    if (indice === 3) return dia(`${anio}-01-01`, { kilos: '50.000', ingresos_mxn: '12345.60', pedidos: 1 });
    return dia(`${anio}-01-01`, indice === 4 ? TOTALES_DEL_MES : {});
  })
};

/** Ocho semanas hasta el mismo domingo: ocho barras de siete días, la primera desde el 19 de octubre. */
export const VENTAS_8_SEMANAS: Ventas = {
  ...VENTAS_MES,
  por: 'semana',
  desde: '2026-10-19',
  en_curso: 7,
  antes: '2026-10-18',
  anterior: { ...VENTAS_MES.anterior, desde: '2026-08-24', hasta: '2026-10-18' },
  serie: Array.from({ length: 8 }, (_, indice) => {
    const fecha = new Date(Date.UTC(2026, 9, 19 + indice * 7)).toISOString().slice(0, 10);
    if (indice === 7) return dia(fecha, TOTALES_7);
    return indice === 6 ? dia(fecha, { piezas: 1, ingresos_mxn: '250.00', pedidos: 1 }) : dia(fecha);
  })
};

/** Una semana con mucho que contar: horas, clientes nuevos y de siempre, tres formas de entrega y dos reembolsos. */
export const VENTAS_CON_USO: Ventas = {
  ...VENTAS_7,
  totales: { ...VENTAS_7.totales, pedidos: 12 },
  horas: [
    { dia: 0, hora: 9, pedidos: 1 },
    { dia: 4, hora: 18, pedidos: 2 },
    { dia: 5, hora: 12, pedidos: 6 },
    { dia: 6, hora: 11, pedidos: 3 }
  ],
  clientes: { nuevos: 3, regresan: 6, sin_telefono: 3 },
  entregas: [
    { tipo: 'mostrador', nombre: 'Mostrador', pedidos: 6 },
    { tipo: 'delivery', nombre: 'Envío a domicilio', pedidos: 4 },
    { tipo: 'pickup', nombre: 'Recoger en tienda', pedidos: 2 }
  ],
  reembolsos: { cuantos: 2, importe_mxn: '120.50' }
};

/** Un periodo sin ventas: ningún corte, totales en cero y un renglón de ceros por día. */
export const VENTAS_VACIAS: Ventas = {
  por: 'dia',
  en_curso: 6,
  antes: null,
  despues: null,
  desde: '2030-01-01',
  hasta: '2030-01-07',
  cortes: [],
  totales: { kilos: '0.000', piezas: 0, ingresos_mxn: '0.00', pedidos: 0 },
  ...uso(0, null),
  canales: [],
  anterior: { desde: '2029-12-25', hasta: '2029-12-31', kilos: '0.000', piezas: 0, ingresos_mxn: '0.00', pedidos: 0 },
  cambio: { kilos: null, piezas: null, ingresos: null, pedidos: null },
  serie: Array.from({ length: 7 }, (_, indice) => dia(`2030-01-0${indice + 1}`))
};

/** Doce cortes: cuatro más que los que la lista enseña de entrada. */
export const VENTAS_12_CORTES: Ventas = {
  ...VENTAS_7,
  cortes: Array.from({ length: 12 }, (_, indice) => ({
    id: 100 + indice,
    nombre: `Corte ${String.fromCharCode(65 + indice)}`,
    foto: '',
    url: `/panel/productos/${100 + indice}/`,
    unidad: 'kg' as const,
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
  canales: [mostrador({ kilos: '0.000', piezas: 2, ingresos_mxn: '500.00', pedidos: 1 })],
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

/** Los tableros que tiene el servidor de una prueba: por temporalidad y, si termina otro día, con él. */
export type Tableros = Partial<Record<Temporalidad | `${Temporalidad}@${string}`, unknown>>;

/** Contesta a cada petición con el tablero que pidió: «dia», o «dia@2026-12-06» si trae `hasta`. */
export function servirTableros(tableros: Tableros): void {
  fetchDoble.mockImplementation(async (entrada) => {
    const { por, hasta } = Object.fromEntries(new URL(String(entrada), 'http://localhost').searchParams);
    return respuestaJson(tableros[(hasta ? `${por}@${hasta}` : por) as Temporalidad]);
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
