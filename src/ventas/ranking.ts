/**
 * El orden del ranking y el largo de cada barra.
 *
 * Es presentación: decide qué corte va primero según la medida que se mira y qué tanto llena su
 * barra comparado con el primero. Ningún número que se escribe sale de aquí; los valores son los
 * del servidor, leídos como número solo para ordenarlos y medirlos.
 */
import type { Corte, Medida, Orden } from './tipos';

const LOCALE = 'es-MX';

export interface Fila {
  corte: Corte;
  valor: number;
  /** De 0 a 1: lo que vendió contra lo que vendió el mejor corte de esta medida. */
  fraccion: number;
}

/** El corte en una medida, o null si no la tiene o no se puede leer como número. */
export function valorDe(corte: Corte, medida: Medida): number | null {
  const bruto =
    medida === 'kilos' ? corte.kilos : medida === 'piezas' ? corte.piezas : medida === 'ingresos' ? corte.ingresos_mxn : corte.pedidos;
  if (bruto === null) return null;
  const valor = Number(bruto);
  return Number.isFinite(valor) ? valor : null;
}

/**
 * Los cortes que tienen algo en la medida, del que más al que menos (o al revés). El empate se
 * deshace por nombre, así el orden no cambia de un momento a otro. `total` cuenta todos los que
 * entran, se enseñen o no.
 */
export function ordenarCortes(cortes: Corte[], medida: Medida, orden: Orden): { filas: Fila[]; total: number } {
  const conValor = cortes.flatMap((corte) => {
    const valor = valorDe(corte, medida);
    return valor !== null && valor > 0 ? [{ corte, valor }] : [];
  });
  const mayor = Math.max(0, ...conValor.map((fila) => fila.valor));
  const signo = orden === 'mas' ? -1 : 1;
  conValor.sort((a, b) => signo * (a.valor - b.valor) || a.corte.nombre.localeCompare(b.corte.nombre, LOCALE));
  return {
    filas: conValor.map(({ corte, valor }) => ({ corte, valor, fraccion: mayor > 0 ? valor / mayor : 0 })),
    total: conValor.length
  };
}
