export type Columnas<T extends { id: string }> = Record<string, T[]>;

/** The column an id belongs to: the id of a column itself, or the column that holds the card. */
export function columnaDe<T extends { id: string }>(columnas: Columnas<T>, id: string): string | undefined {
  if (id in columnas) return id;
  return Object.keys(columnas).find((clave) => columnas[clave].some((item) => item.id === id));
}

/**
 * Moves the dragged card into the column of `overId` (a card or an empty column), at the place of
 * that card. Returns the same object when nothing changes, so React skips the render.
 */
export function moverEntre<T extends { id: string }>(
  columnas: Columnas<T>,
  activoId: string,
  sobreId: string
): Columnas<T> {
  const desde = columnaDe(columnas, activoId);
  const hacia = columnaDe(columnas, sobreId);
  if (!desde || !hacia || desde === hacia) return columnas;
  const item = columnas[desde].find((candidato) => candidato.id === activoId);
  if (!item) return columnas;
  const destino = columnas[hacia];
  const lugar = destino.findIndex((candidato) => candidato.id === sobreId);
  const indice = lugar < 0 ? destino.length : lugar;
  return {
    ...columnas,
    [desde]: columnas[desde].filter((candidato) => candidato.id !== activoId),
    [hacia]: [...destino.slice(0, indice), item, ...destino.slice(indice)]
  };
}
