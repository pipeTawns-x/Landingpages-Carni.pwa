/**
 * The text roll of the menu: every letter has two stacked layers; on hover or keyboard focus the
 * top one leaves upward and the bottom one comes in from below, letter by letter from the centre.
 * The split and the delay live here so the React component and the script that enhances the
 * Django menu (`activarRodar`) produce the same structure, which the stylesheet then moves.
 */

/** Seconds between one letter and the next one away from the centre of the label. */
export const PASO_LETRA = 0.035;

export interface LetraRodante {
  letra: string;
  /** Position among the letters of the whole label (spaces do not count). */
  indice: number;
  total: number;
}

/** `0.035 * |i - (n - 1) / 2|`: the centre moves first, the edges follow. */
export function retrasoLetra(indice: number, total: number): number {
  return PASO_LETRA * Math.abs(indice - (total - 1) / 2);
}

/** The label as words of letters, so a line break can only fall between words. */
export function partirPalabras(texto: string): LetraRodante[][] {
  const palabras = texto.split(/\s+/).filter(Boolean);
  const total = palabras.reduce((suma, palabra) => suma + [...palabra].length, 0);
  let indice = 0;
  return palabras.map((palabra) => [...palabra].map((letra) => ({ letra, indice: indice++, total })));
}

export function formatoRetraso(segundos: number): string {
  return `${Number(segundos.toFixed(4))}s`;
}

/** The decorative structure of one label. Hidden from assistive technology: the host carries the name. */
export function construirRodar(texto: string): HTMLElement {
  const rodar = document.createElement('span');
  rodar.className = 'rodar';
  rodar.setAttribute('aria-hidden', 'true');
  partirPalabras(texto).forEach((palabra, posicion) => {
    if (posicion > 0) rodar.append(' ');
    const envoltura = document.createElement('span');
    envoltura.className = 'rodar__palabra';
    for (const { letra, indice, total } of palabra) {
      const caja = document.createElement('span');
      caja.className = 'rodar__letra';
      caja.style.setProperty('--rodar-retraso', formatoRetraso(retrasoLetra(indice, total)));
      const arriba = document.createElement('span');
      arriba.className = 'rodar__capa';
      arriba.textContent = letra;
      const abajo = document.createElement('span');
      abajo.className = 'rodar__capa rodar__capa--abajo';
      abajo.textContent = letra;
      caja.append(arriba, abajo);
      envoltura.append(caja);
    }
    rodar.append(envoltura);
  });
  return rodar;
}

/**
 * Enhances the entries of the full-screen menu in place: same element, same href, same focus;
 * only its text becomes the roll and the name moves to `aria-label`. Returns how many it changed;
 * a second call changes none. Without script the entries stay plain text.
 */
export function activarRodar(raiz: ParentNode = document, selector = '.site-menu__link'): number {
  let cambiados = 0;
  raiz.querySelectorAll<HTMLElement>(selector).forEach((elemento) => {
    if (elemento.querySelector('.rodar')) return;
    const texto = (elemento.textContent ?? '').replace(/\s+/g, ' ').trim();
    if (!texto) return;
    if (!elemento.hasAttribute('aria-label')) elemento.setAttribute('aria-label', texto);
    elemento.replaceChildren(construirRodar(texto));
    cambiados += 1;
  });
  return cambiados;
}
