/** Dates, money and quantities as «Mi cuenta» writes them. */

import { formatearPrecio } from '@src/lib/formatearPrecio';

// The store's clock, whatever the clock of the device says.
const ZONA = 'America/Mexico_City';
const DIA = new Intl.DateTimeFormat('es-MX', { timeZone: ZONA, day: 'numeric', month: 'short', year: 'numeric' });
const DIA_Y_HORA = new Intl.DateTimeFormat('es-MX', {
  timeZone: ZONA,
  weekday: 'short',
  day: 'numeric',
  month: 'short',
  hour: 'numeric',
  minute: '2-digit'
});
const MES_DE_COMPRA = new Intl.DateTimeFormat('es-MX', { timeZone: ZONA, month: 'long', year: 'numeric' });
const MES = new Intl.DateTimeFormat('es-MX', { month: 'long', year: 'numeric' });

/** With its cents: these are amounts that were charged. */
export const dinero = (valor: string | number): string => formatearPrecio(valor, 'ticket');

/** A day with no time is that day in the store, not midnight in another zone. */
const fechaDe = (valor: string): Date => new Date(/^\d{4}-\d{2}-\d{2}$/.test(valor) ? `${valor}T12:00:00-06:00` : valor);

/** «28 dic 2026». What is not a date is shown as it came. */
export function dia(valor: string): string {
  const d = fechaDe(valor);
  return Number.isNaN(d.getTime()) ? valor : DIA.format(d).replace(/\./g, '');
}

export function diaYHora(valor: string): string {
  const d = fechaDe(valor);
  return Number.isNaN(d.getTime()) ? valor : DIA_Y_HORA.format(d);
}

/** «2026-12» as «diciembre de 2026». */
export function mes(valor: string): string {
  const [anio, numero] = valor.split('-').map(Number);
  return anio && numero ? MES.format(new Date(anio, numero - 1, 1)).replace(' de ', ' ') : valor;
}

/** The month of a purchase, to head its group: «Diciembre 2026». */
export function mesDe(valor: string | undefined): string {
  const d = fechaDe(valor ?? '');
  if (Number.isNaN(d.getTime())) return '';
  const texto = MES_DE_COMPRA.format(d).replace(' de ', ' ');
  return texto.charAt(0).toLocaleUpperCase('es-MX') + texto.slice(1);
}

/** «1.000» as «1», «4.500» as «4.5». */
export function cantidad(valor: string | number, unidad: string): string {
  const n = Number(valor);
  return `${Number.isNaN(n) ? valor : n} ${unidad}`;
}
