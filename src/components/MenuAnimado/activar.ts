import { activarBotonesCobre } from '../BotonCobre/onda';
import { activarRodar } from './rodar';

/**
 * One call for every Django page with the shared header: the text roll of the menu entries and the
 * ripple of the copper buttons. Safe to call twice; each part skips what it already did.
 */
export function activarMenuAnimado(raiz: Document = document): void {
  activarRodar(raiz);
  activarBotonesCobre(raiz);
}
