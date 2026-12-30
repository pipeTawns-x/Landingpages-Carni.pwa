import { initEmbers } from '../ui/embers';
import { initSiteShell } from '../ui/site-shell';
import { wireBolsa } from './bolsa';
import { wireCarril } from './carril';
import { wireFiltro } from './filtro';
import { wireMoreProducts } from './ver-mas';
import { wireConfigurador } from './configurador';

/**
 * What the Django products page (backend/ventas/templates/ventas/productos.html) needs from the
 * browser. Django already painted the page: the header, the catalogue or the sheet, the cart
 * drawer, the footer and the assistant are plain HTML, and the cart is the one of the session.
 * This wires the behaviour on top of them; the page works, less comfortably, without any of it.
 *
 * Nothing here talks to Supabase and nothing keeps a second copy of the cart in localStorage.
 */
export function initServerProducts(): void {
  // The assistant loads after the page so it never delays the first paint.
  void import('../asistente/montar').then(({ montarChat }) => montarChat());
  initSiteShell();
  initEmbers();
  wireBolsa();
  wireCarril();
  wireFiltro();
  wireMoreProducts();
  wireConfigurador();
}
