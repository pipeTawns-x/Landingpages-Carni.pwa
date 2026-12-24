import { createRoot } from 'react-dom/client';
import { Tablero } from '@src/panel/pedidos/Tablero';
import type { DatosTablero } from '@src/panel/pedidos/tipos';
import { instalarTicket } from '@src/panel/pedidos/ticket';

/**
 * Progressive enhancement of the orders board (ventas/tablero.html). The page already draws the
 * board with plain forms; when this script runs it reads the page's data, mounts the island and
 * hides that fallback. If the data or the mount point is missing, the fallback stays.
 */
function montar(): void {
  const punto = document.querySelector<HTMLElement>('[data-board-island]');
  const json = document.getElementById('tablero-datos')?.textContent;
  if (!punto || !json) return;
  let datos: DatosTablero;
  try {
    datos = JSON.parse(json) as DatosTablero;
  } catch {
    return;
  }
  createRoot(punto).render(<Tablero datos={datos} />);
  const respaldo = document.querySelector('[data-board-fallback]');
  // The ticket dialogs are drawn inside the fallback's cards; a hidden ancestor would hide them
  // even when opened, so they move out to where the island's "Ver ticket" can reach them.
  const destino = document.querySelector('[data-board-dialogs]');
  if (respaldo && destino) destino.append(...respaldo.querySelectorAll('dialog'));
  respaldo?.setAttribute('hidden', '');
}

instalarTicket(document);
montar();
