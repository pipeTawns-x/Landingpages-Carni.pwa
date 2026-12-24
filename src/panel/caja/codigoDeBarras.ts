/**
 * Code 39 of the number of an order (0 to 9, A to F), so the bars of the ticket can be read by any
 * scanner. Each character is nine elements, bar and space in turn: `n` narrow, `w` wide.
 */
const ELEMENTOS: Record<string, string> = {
  '0': 'nnnwwnwnn', '1': 'wnnwnnnnw', '2': 'nnwwnnnnw', '3': 'wnwwnnnnn', '4': 'nnnwwnnnw', '5': 'wnnwwnnnn',
  '6': 'nnwwwnnnn', '7': 'nnnwnnwnw', '8': 'wnnwnnwnn', '9': 'nnwwnnwnn', A: 'wnnnnwnnw', B: 'nnwnnwnnw',
  C: 'wnwnnwnnn', D: 'nnnnwwnnw', E: 'wnnnwwnnn', F: 'nnwnwwnnn', '*': 'nwnnwnwnn'
};
const ANCHO = { n: 1, w: 3 } as const;

export interface Barras {
  ancho: number;
  barras: Array<{ x: number; ancho: number }>;
}

/** The bars of `texto`, or null when it has a character that is not of an order number. */
export function codigo39(texto: string): Barras | null {
  const caracteres = `*${texto.toUpperCase()}*`.split('');
  if (texto === '' || caracteres.slice(1, -1).some((c) => c === '*' || !ELEMENTOS[c])) return null;
  const barras: Barras['barras'] = [];
  let x = 0;
  for (const caracter of caracteres) {
    ELEMENTOS[caracter].split('').forEach((elemento, n) => {
      const ancho = ANCHO[elemento as 'n' | 'w'];
      if (n % 2 === 0) barras.push({ x, ancho });
      x += ancho;
    });
    x += 1;
  }
  return { ancho: x - 1, barras };
}
