// The shared shell for the Django pages that are not Vite pages of their own: the panel frame
// (backend/templates/panel/base.html, ember background only) and the store frame of the cart,
// the privacy notice and the order confirmation (ventas/tienda/base.html: the one header plus the
// embers), and the styles of the goodbye page (ventas/tienda/despedida.html, styles only). Same modules as the landing, products and acceso entries, so there is one header and
// one ember background, never a copy. `?shell` keeps these styles out of a chunk shared with the
// other entries, which `{% vite_asset %}` would list after their own rules.
import '../../css/components/site-shell.css?shell';
import '../../css/components/search-sheet.css?shell';
import '../../css/components/embers.css?shell';
import '../../css/pages/despedida.css?shell';
import { initEmbers } from '@src/ui/embers';
import { initSiteShell } from '@src/ui/site-shell';
import { wireSummaryTotal } from '@src/ui/resumen-total';
import { programarLupaTienda } from '@src/components/Lupa/programar';

import '../../backend/static/tienda/search-discovery.css';

initSiteShell();
initEmbers();
wireSummaryTotal();
programarLupaTienda();
