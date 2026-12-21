/**
 * Cómo se escriben los números. Son los mismos que la tabla que dibuja el servidor (`floatformat`
 * "3g" y "2g" de Django en es-MX): los kilos con tres decimales, el dinero con dos y la coma en
 * los miles, y las cuentas enteras tal cual. Así la tarjeta y la tabla dicen exactamente lo mismo.
 *
 * Aquí solo se escribe: ninguna de estas funciones suma ni promedia dinero. Los números que llegan
 * como texto se leen con `Number` únicamente para darles formato.
 */
import type { Corte } from './tipos';

const LOCALE = 'es-MX';

const formatoKilos = new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 3, maximumFractionDigits: 3 });
const formatoDinero = new Intl.NumberFormat(LOCALE, { style: 'currency', currency: 'MXN' });

/** Un número que ya es número, como los de una cifra que va contando; lo exacto es `formatearKilos`. */
export function kilosDeNumero(kilos: number): string {
  return `${formatoKilos.format(kilos)} kg`;
}

export function dineroDeNumero(importe: number): string {
  return formatoDinero.format(importe);
}

export function formatearKilos(kilos: string): string {
  return kilosDeNumero(Number(kilos));
}

export function formatearDinero(importe: string): string {
  return dineroDeNumero(Number(importe));
}

/** Las cuentas enteras van sin separador de miles, igual que `{{ pedidos }}` en la página del servidor. */
export function enteroDeNumero(cuenta: number): string {
  return String(Math.round(cuenta));
}

export function formatearPiezas(piezas: number): string {
  return `${piezas} pieza${piezas === 1 ? '' : 's'}`;
}

export function formatearPedidos(pedidos: number): string {
  return `${pedidos} pedido${pedidos === 1 ? '' : 's'}`;
}

/** Lo vendido de un corte: sus kilos o, si se vende por pieza, sus piezas. */
export function formatearCantidad(corte: Corte): string {
  return corte.kilos !== null ? formatearKilos(corte.kilos) : formatearPiezas(corte.piezas ?? 0);
}

/** Lo vendido del periodo: los kilos y, solo si las hubo, las piezas de los cortes por pieza. */
export function formatearVendido(kilos: string, piezas: number): string {
  return piezas > 0 ? `${formatearKilos(kilos)} y ${formatearPiezas(piezas)}` : formatearKilos(kilos);
}

/** "2026-12-07" como "07/12/2026". Sin `Date`: una zona horaria movería el día. */
export function formatearFecha(iso: string): string {
  const [anio, mes, dia] = iso.split('-');
  return `${dia}/${mes}/${anio}`;
}

/** El servidor ya calculó el porcentaje: aquí solo se le pone su signo. */
export function formatearPorcentaje(porcentaje: string): string {
  return `${porcentaje} %`;
}
