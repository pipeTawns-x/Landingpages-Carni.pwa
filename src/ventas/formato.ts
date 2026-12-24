/**
 * Cómo se escriben los números: el dinero con dos decimales y la coma en los miles, y las cuentas
 * enteras tal cual. Los kilos, como se dicen en el mostrador (21 kg, 14.75 kg); solo la tabla los
 * lleva hasta el gramo, igual que la que dibuja el servidor (`floatformat` "3g" de Django en es-MX),
 * para que los puntos queden en columna.
 *
 * Aquí solo se escribe: ninguna de estas funciones suma ni promedia dinero. Los números que llegan
 * como texto se leen con `Number` únicamente para darles formato.
 */
import type { Corte } from './tipos';

const LOCALE = 'es-MX';

const formatoKilos = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 3 });
const formatoGramos = new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 3, maximumFractionDigits: 3 });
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

/** Los kilos de un renglón de la tabla, siempre con sus tres decimales. */
export function kilosDeTabla(kilos: string): string {
  return `${formatoGramos.format(Number(kilos))} kg`;
}

export function formatearDinero(importe: string): string {
  return dineroDeNumero(Number(importe));
}

/** «US$1,500.00»: next to pesos, a dollar always says it is one. */
export function formatearDolares(importe: string): string {
  return `US${formatearDinero(importe)}`;
}

/** Encima de una barra una cifra grande va sin centavos ni gramos: lo exacto se lee al señalarla. */
const formatoDineroRedondo = new Intl.NumberFormat(LOCALE, { style: 'currency', currency: 'MXN', maximumFractionDigits: 0 });
const formatoRedondo = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });

export function dineroBreve(importe: number): string {
  return importe < 10_000 ? dineroDeNumero(importe) : formatoDineroRedondo.format(importe);
}

export function kilosBreves(kilos: number): string {
  return kilos < 1_000 ? kilosDeNumero(kilos) : `${formatoRedondo.format(kilos)} kg`;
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

/** Lo vendido de un corte: sus kilos o, si se cuenta por pieza o por paquete, cuántos fueron. */
export function formatearCantidad(corte: Corte, enKilos = formatearKilos): string {
  if (corte.kilos !== null) return enKilos(corte.kilos);
  const cuenta = corte.piezas ?? 0;
  return `${cuenta} ${corte.unidad}${cuenta === 1 ? '' : 's'}`;
}

/** Lo vendido del periodo: los kilos y, solo si las hubo, las piezas de los cortes por pieza. */
export function formatearVendido(kilos: string, piezas: number, enKilos = formatearKilos): string {
  return piezas > 0 ? `${enKilos(kilos)} y ${formatearPiezas(piezas)}` : enKilos(kilos);
}

/** El servidor ya calculó el porcentaje: aquí solo se le pone su signo. */
export function formatearPorcentaje(porcentaje: string): string {
  return `${porcentaje} %`;
}

/** Un día como instante UTC, para que ninguna zona horaria lo mueva al escribir su nombre. */
function instante(iso: string): Date {
  const [anio, mes, dia] = iso.split('-').map(Number);
  return new Date(Date.UTC(anio, mes - 1, dia));
}

const formatoDiaLargo = new Intl.DateTimeFormat(LOCALE, { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });
const formatoDiaCorto = new Intl.DateTimeFormat(LOCALE, { weekday: 'short', timeZone: 'UTC' });

/** "2026-12-19" como "sábado, 19 de diciembre". */
export function formatearDiaLargo(iso: string): string {
  return formatoDiaLargo.format(instante(iso));
}

/** "2026-12-19" como "sáb". */
export function formatearDiaCorto(iso: string): string {
  return formatoDiaCorto.format(instante(iso)).replace('.', '');
}

/** El número del día del mes, sin cero: "2026-12-07" como "7". */
export function numeroDelDia(iso: string): string {
  return String(Number(iso.slice(8)));
}

const formatoMesCorto = new Intl.DateTimeFormat(LOCALE, { month: 'short', timeZone: 'UTC' });
const formatoMesLargo = new Intl.DateTimeFormat(LOCALE, { month: 'long', timeZone: 'UTC' });
const formatoDiaYMes = new Intl.DateTimeFormat(LOCALE, { day: 'numeric', month: 'long', timeZone: 'UTC' });

/** "2026-10-27" como "oct". */
export function formatearMesCorto(iso: string): string {
  return formatoMesCorto.format(instante(iso)).replace('.', '');
}

/** "2026-10-27" como "octubre". */
export function formatearMesLargo(iso: string): string {
  return formatoMesLargo.format(instante(iso));
}

/** Los siete días que empiezan en uno: "del 27 de octubre al 2 de noviembre". */
export function formatearSemana(iso: string): string {
  const primero = instante(iso);
  const ultimo = new Date(primero);
  ultimo.setUTCDate(ultimo.getUTCDate() + 6);
  const mismoMes = primero.getUTCMonth() === ultimo.getUTCMonth();
  return `del ${mismoMes ? primero.getUTCDate() : formatoDiaYMes.format(primero)} al ${formatoDiaYMes.format(ultimo)}`;
}

function mitadDelDia(hora: number): string {
  return hora % 24 < 12 ? 'am' : 'pm';
}

function enDoce(hora: number): number {
  return hora % 12 === 0 ? 12 : hora % 12;
}

/** Las 13 como "1 pm". */
export function formatearHora(hora: number): string {
  return `${enDoce(hora)} ${mitadDelDia(hora)}`;
}

/** De una hora a otra: "de 12 a 1 pm", y "de 11 am a 12 pm" si cambia la mitad del día. */
export function formatearTramo(desde: number, hasta: number): string {
  const inicio = mitadDelDia(desde) === mitadDelDia(hasta) ? enDoce(desde) : formatearHora(desde);
  return `de ${inicio} a ${formatearHora(hasta)}`;
}
