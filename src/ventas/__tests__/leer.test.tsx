/**
 * Lo que la isla acepta del servidor. Una respuesta con otra forma se rechaza entera: es mejor un
 * aviso que una tarjeta con números inventados o un enlace que ejecuta algo.
 */
import { describe, expect, test } from '@jest/globals';
import { leerVentas } from '../leer';
import type { Corte, Ventas } from '../tipos';
import {
  VENTAS_7,
  VENTAS_8_SEMANAS,
  VENTAS_ANIO,
  VENTAS_CON_USO,
  VENTAS_DE_ANTES,
  VENTAS_HORA,
  VENTAS_MES,
  VENTAS_SEMESTRE,
  VENTAS_VACIAS
} from './datosDeEjemplo';

const conCorte = (cambio: Partial<Record<keyof Corte, unknown>>): unknown => ({
  ...VENTAS_7,
  cortes: [{ ...VENTAS_7.cortes[0], ...cambio }]
});
const sin = (campo: keyof Ventas): unknown => ({ ...VENTAS_7, [campo]: undefined });

describe('leerVentas', () => {
  test.each([
    ['siete días', VENTAS_7],
    ['siete días de otro tiempo', VENTAS_DE_ANTES],
    ['un día por horas', VENTAS_HORA],
    ['ocho semanas', VENTAS_8_SEMANAS],
    ['doce meses', VENTAS_MES],
    ['seis semestres', VENTAS_SEMESTRE],
    ['cinco años', VENTAS_ANIO],
    ['una semana con horas, clientes y reembolsos', VENTAS_CON_USO],
    ['un periodo vacío', VENTAS_VACIAS]
  ])('acepta la respuesta del servidor de %s', (_, ventas) => {
    expect(leerVentas(ventas)).toBe(ventas);
  });

  test.each<keyof Ventas>([
    'por',
    'desde',
    'hasta',
    'cortes',
    'totales',
    'serie',
    'en_curso',
    'antes',
    'despues',
    'canales',
    'anterior',
    'cambio',
    'compra_promedio_mxn',
    'horas',
    'clientes',
    'entregas',
    'reembolsos'
  ])(
    'sin «%s» no la acepta',
    (campo) => {
      expect(() => leerVentas(sin(campo))).toThrow('La respuesta no tiene la forma de las ventas.');
    }
  );

  test('una foto o una página puede ser de este sitio o de otro por http(s), y una foto puede faltar', () => {
    for (const foto of ['', '/static/img/bistec.webp', 'https://fotos.ejemplo.mx/bistec.webp']) {
      expect(() => leerVentas(conCorte({ foto }))).not.toThrow();
    }
  });

  test.each([
    'javascript:alert(1)',
    '//otro.sitio/x',
    '/\\otro.sitio/x',
    '/\t/otro.sitio/x',
    'https://otro.sitio/x',
    'data:text/html,hola',
    ''
  ])(
    'la página de un corte es de este sitio: «%s» no entra en la pantalla',
    (url) => {
      expect(() => leerVentas(conCorte({ url }))).toThrow();
    }
  );

  test('una foto que no es una dirección de imagen tampoco', () => {
    expect(() => leerVentas(conCorte({ foto: 'javascript:alert(1)' }))).toThrow();
  });

  test('el dinero y los kilos son texto con forma de número, y una unidad es de las tres que hay', () => {
    expect(() => leerVentas(conCorte({ ingresos_mxn: 860 }))).toThrow();
    expect(() => leerVentas(conCorte({ kilos: 'mucho' }))).toThrow();
    expect(() => leerVentas(conCorte({ unidad: 'caja' }))).toThrow();
    expect(() => leerVentas(conCorte({ unidad: 'paquete', kilos: null, piezas: 2 }))).not.toThrow();
  });

  test('lo que va por kilo trae kilos y lo demás su cuenta: nunca las dos cosas ni ninguna', () => {
    expect(() => leerVentas(conCorte({ unidad: 'kg', kilos: null, piezas: 2 }))).toThrow();
    expect(() => leerVentas(conCorte({ unidad: 'pieza', kilos: '1.000', piezas: null }))).toThrow();
    expect(() => leerVentas(conCorte({ unidad: 'pieza', kilos: null, piezas: null }))).toThrow();
  });

  test.each(['ayer', '22/12/2026', '2026-13-40', ''])('«%s» no es un día', (fecha) => {
    expect(() => leerVentas({ ...VENTAS_7, desde: fecha })).toThrow();
    expect(() => leerVentas({ ...VENTAS_7, anterior: { ...VENTAS_7.anterior, hasta: fecha } })).toThrow();
    expect(() => leerVentas({ ...VENTAS_7, serie: [{ ...VENTAS_7.serie[0], fecha }] })).toThrow();
  });

  test.each([
    { dia: 7, hora: 12, pedidos: 1 },
    { dia: 0, hora: 24, pedidos: 1 },
    { dia: 0, hora: 12, pedidos: -1 },
    { dia: 0, hora: 12 }
  ])('una hora que no existe o una cuenta que no lo es no entran: %j', (hora) => {
    expect(() => leerVentas({ ...VENTAS_7, horas: [hora] })).toThrow();
  });

  test('clientes, entregas y reembolsos son cuentas, y el dinero devuelto es texto como el demás', () => {
    expect(() => leerVentas({ ...VENTAS_7, clientes: { nuevos: 1, regresan: 'dos', sin_telefono: 0 } })).toThrow();
    expect(() => leerVentas({ ...VENTAS_7, entregas: [{ tipo: 'pickup', nombre: null, pedidos: 1 }] })).toThrow();
    expect(() => leerVentas({ ...VENTAS_7, reembolsos: { cuantos: 1, importe_mxn: 40.5 } })).toThrow();
    expect(() => leerVentas({ ...VENTAS_7, compra_promedio_mxn: 398 })).toThrow();
  });

  test('una temporalidad que no existe no se acepta', () => {
    expect(() => leerVentas({ ...VENTAS_7, por: 'siglo' })).toThrow();
  });

  test('cada barra trae su hora solo cuando el tablero es por hora, y siempre hay alguna', () => {
    const [barra] = VENTAS_7.serie;
    expect(() => leerVentas({ ...VENTAS_7, serie: [] })).toThrow();
    expect(() => leerVentas({ ...VENTAS_7, serie: [{ ...barra, hora: 12 }] })).toThrow();
    expect(() => leerVentas({ ...VENTAS_HORA, serie: [{ ...barra, hora: null }] })).toThrow();
    expect(() => leerVentas({ ...VENTAS_HORA, serie: [{ ...barra, hora: 24 }] })).toThrow();
  });

  test('la barra que va corriendo es una de las que hay', () => {
    expect(() => leerVentas({ ...VENTAS_7, en_curso: 7 })).toThrow();
    expect(() => leerVentas({ ...VENTAS_7, en_curso: -1 })).toThrow();
  });

  test.each(['antes', 'despues'])('«%s» es un día o nada', (campo) => {
    expect(() => leerVentas({ ...VENTAS_7, [campo]: 'ayer' })).toThrow();
    expect(() => leerVentas({ ...VENTAS_7, [campo]: '2026-12-06' })).not.toThrow();
  });

  test('un canal sin su parte del total no se acepta', () => {
    const canales = [{ ...VENTAS_7.canales[0], participacion: undefined }];
    expect(() => leerVentas({ ...VENTAS_7, canales })).toThrow();
  });
});
