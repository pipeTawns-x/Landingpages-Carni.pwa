/**
 * El reparto del mosaico: un rectángulo que se divide en losetas del tamaño de lo que vale cada una.
 *
 * El área de cada loseta es exactamente su parte del total y el orden se respeta: la primera queda
 * arriba a la izquierda y la última, abajo a la derecha. Entre todas las formas de partir la caja
 * en dos, y cada mitad en dos, se queda con la que deja las losetas mejor proporcionadas. Son muy
 * pocas losetas (seis como máximo), así que probarlas todas no cuesta nada.
 */
export interface Rectangulo {
  izquierda: number;
  arriba: number;
  ancho: number;
  alto: number;
}

/** Un poco más ancha que alta: así caben la cifra arriba y el nombre abajo. */
const PROPORCION = 1.4;

interface Reparto {
  /** Qué tan lejos quedan sus losetas de esa proporción; el reparto con menos gana. */
  costo: number;
  losetas: Rectangulo[];
}

function sumar(partes: ReadonlyArray<number>): number {
  return partes.reduce((total, parte) => total + parte, 0);
}

function costoDe({ ancho, alto }: Rectangulo): number {
  const proporcion = ancho / alto / PROPORCION;
  return Math.max(proporcion, 1 / proporcion) ** 2;
}

function mejorReparto(partes: ReadonlyArray<number>, caja: Rectangulo): Reparto {
  let mejor: Reparto = partes.length === 1 ? { costo: costoDe(caja), losetas: [caja] } : { costo: Infinity, losetas: [] };
  for (let corte = 1; corte < partes.length; corte += 1) {
    const primeras = partes.slice(0, corte);
    const segundas = partes.slice(corte);
    const fraccion = sumar(primeras) / sumar(partes);
    const ancho = caja.ancho * fraccion;
    const alto = caja.alto * fraccion;
    const mitades: Array<[Rectangulo, Rectangulo]> = [
      [
        { ...caja, ancho },
        { ...caja, izquierda: caja.izquierda + ancho, ancho: caja.ancho - ancho }
      ],
      [
        { ...caja, alto },
        { ...caja, arriba: caja.arriba + alto, alto: caja.alto - alto }
      ]
    ];
    for (const [una, otra] of mitades) {
      const a = mejorReparto(primeras, una);
      if (a.costo >= mejor.costo) continue;
      const b = mejorReparto(segundas, otra);
      if (a.costo + b.costo < mejor.costo) mejor = { costo: a.costo + b.costo, losetas: [...a.losetas, ...b.losetas] };
    }
  }
  return mejor;
}

/** Reparte `partes` en una caja de `ancho` por `alto`. Devuelve cada loseta en porcentaje de la caja. */
export function repartir(partes: ReadonlyArray<number>, ancho: number, alto: number): Rectangulo[] {
  if (partes.length === 0 || ancho <= 0 || alto <= 0 || partes.some((parte) => !(parte > 0))) return [];
  return mejorReparto(partes, { izquierda: 0, arriba: 0, ancho, alto }).losetas.map((loseta) => ({
    izquierda: (loseta.izquierda / ancho) * 100,
    arriba: (loseta.arriba / alto) * 100,
    ancho: (loseta.ancho / ancho) * 100,
    alto: (loseta.alto / alto) * 100
  }));
}
