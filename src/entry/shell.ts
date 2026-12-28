// The shared shell for the Django pages that are not Vite pages of their own: the store frame of
// the cart, the summary, the paid order and the privacy notice (ventas/tienda/base.html: the one
// header over the store scene), and the styles of the goodbye page (ventas/tienda/despedida.html, styles only). Same modules as the landing, products and acceso entries, so there is one header and
// one scene, never a copy. `?shell` keeps these styles out of a chunk shared with the
// other entries, which `{% vite_asset %}` would list after their own rules.
import '../../css/components/site-shell.css?shell';
import '../../css/components/search-sheet.css?shell';
import '../../css/components/boutique-scene.css?shell';
import '../../css/components/tienda-clara.css?shell';
import '../../css/pages/despedida.css?shell';
import { initEmbers } from '@src/ui/embers';
import { initSiteShell } from '@src/ui/site-shell';
import { wireSummaryTotal } from '@src/ui/resumen-total';
import { programarLupaTienda } from '@src/components/Lupa/programar';

import '../../css/components/search-discovery.css';

initSiteShell();
// Only a page whose <body> asks for them (data-embers) gets the embers.
initEmbers();
wireSummaryTotal();
programarLupaTienda();
// The stylesheet already paints the photograph; the script only moves it with the scroll.
if (document.querySelector('.boutique-scene')) void import('../boutique/scene.js');
