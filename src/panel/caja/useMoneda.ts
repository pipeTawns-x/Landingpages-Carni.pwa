import { useEffect, useState } from 'react';
import type { ConfigCaja } from './tipos';

type Moneda = ConfigCaja['currency'];

const otraDe = (moneda: Moneda): Moneda => (moneda === 'MXN' ? 'USD' : 'MXN');
const boton = () => document.querySelector<HTMLAnchorElement>('[data-caja-moneda]');

/**
 * The currency of the ticket, changed by «Cobrar en USD» in the header of the page. Without the
 * island that button is a link that loads the page again, and with it the sale half done; here it
 * changes the ticket in place. The next sale starts in the currency of the page.
 */
export function useMoneda(inicial: Moneda): Moneda {
  const [moneda, setMoneda] = useState(inicial);

  useEffect(() => {
    const enlace = boton();
    if (!enlace) return undefined;
    const cambiar = (evento: MouseEvent) => {
      // A click meant for another tab is still a link.
      if (evento.metaKey || evento.ctrlKey || evento.shiftKey) return;
      evento.preventDefault();
      setMoneda(otraDe);
    };
    enlace.addEventListener('click', cambiar);
    return () => enlace.removeEventListener('click', cambiar);
  }, []);

  useEffect(() => {
    const enlace = boton();
    const texto = enlace?.querySelector('[data-caja-otra]');
    if (!enlace || !texto) return;
    const otra = otraDe(moneda);
    texto.textContent = otra;
    enlace.setAttribute('aria-label', `Cobrar en ${otra}`);
    enlace.setAttribute('href', `?currency=${otra}`);
  }, [moneda]);

  return moneda;
}
