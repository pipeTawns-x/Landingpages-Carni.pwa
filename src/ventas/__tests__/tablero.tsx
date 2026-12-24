/**
 * Lo que comparten las pruebas del tablero: dejarlo listo, dibujarlo con datos de ejemplo y leer lo
 * que enseña. Jest no lo recoge: su `testMatch` solo busca archivos `.test`.
 */
import { afterEach, beforeEach } from '@jest/globals';
import { render, screen, within, type RenderResult } from '@testing-library/react';
import { GraficaVentas, type GraficaVentasProps } from '../GraficaVentas';
import {
  VENTAS_7,
  VENTAS_MES,
  callarAvisoDeMovimiento,
  fetchDoble,
  fingirMovimiento,
  servirTableros,
  type Tableros
} from './datosDeEjemplo';

export const ENDPOINT = '/panel/ventas/grafica/';

/** Antes de cada prueba pone el doble de `fetch` y el movimiento reducido; después deja todo como estaba. */
export function prepararTablero(): void {
  let dejarAvisos: () => void;

  beforeEach(() => {
    fetchDoble.mockReset();
    globalThis.fetch = fetchDoble as unknown as typeof fetch;
    dejarAvisos = callarAvisoDeMovimiento();
    // Con el movimiento reducido las cifras llegan enteras y las pruebas no esperan animaciones.
    fingirMovimiento(true);
    window.history.replaceState(null, '', ENDPOINT);
  });

  afterEach(() => {
    dejarAvisos();
    window.history.replaceState(null, '', '/');
  });
}

export function dibujar(props: Partial<GraficaVentasProps> = {}): RenderResult {
  return render(<GraficaVentas endpoint={ENDPOINT} por="dia" {...props} />);
}

/** El título de las barras termina diciendo cuánto junta cada una. */
const BARRAS = /(por (hora|día|semana|mes|año)|cada 6 meses)$/;

/** Espera a que el tablero ya tenga sus datos en pantalla. */
export async function esperarTablero(): Promise<void> {
  await screen.findByRole('region', { name: BARRAS });
}

export async function abrir(
  props: Partial<GraficaVentasProps> = {},
  tableros: Tableros = { dia: VENTAS_7, mes: VENTAS_MES }
): Promise<RenderResult> {
  servirTableros(tableros);
  const resultado = dibujar(props);
  await esperarTablero();
  return resultado;
}

/** Una pieza del tablero, por su título. */
export const pieza = (titulo: string | RegExp) => within(screen.getByRole('region', { name: titulo }));

/** Una opción de temporalidad o de orden, por su nombre exacto. */
export const opcion = (nombre: string) => screen.getByRole('radio', { name: nombre });

/** La tarjeta de una medida: por dentro es un botón de radio y su nombre empieza por la medida. */
export const medida = (nombre: string) => screen.getByRole('radio', { name: new RegExp(`^${nombre}`) });
export const tarjeta = (nombre: string) => medida(nombre).closest('label') as HTMLElement;

/** La cifra de una tarjeta, completa y de corrido: la que recibe un lector de pantalla. */
export const cifra = (nombre: string) => tarjeta(nombre).querySelector('span.sr-only')?.textContent ?? '';

export const renglones = () => within(screen.getByRole('list', { name: 'Todos los cortes' })).getAllByRole('listitem');
export const nombreDe = (renglon: HTMLElement) => within(renglon).getByRole('link').textContent ?? '';
export const nombres = () => renglones().map(nombreDe);
export const renglon = (nombre: string) => renglones().find((uno) => nombreDe(uno) === nombre) as HTMLElement;

export const barras = () => pieza(BARRAS).getAllByRole('button');

/** Qué tanto llena su lugar la barra que hay dentro de un elemento, de 0 a 1. */
export const parteDe = (elemento: HTMLElement) => Number(elemento.querySelector('[data-parte]')?.getAttribute('data-parte'));

export const celdas = (fila: Element) => Array.from(fila.children).map((celda) => celda.textContent ?? '');
