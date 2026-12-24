import { createRoot } from 'react-dom/client';
import { Caja } from '@src/panel/caja/Caja';
import { crearApi } from '@src/panel/caja/api';
import type { ConfigCaja } from '@src/panel/caja/tipos';

/**
 * The cash register of /panel/ventas/nueva/. It enhances the server page: the template keeps its
 * plain forms, and this island hides them (`caja-activa`) only once it is mounted.
 */
const raiz = document.getElementById('caja-root');

if (raiz?.dataset.config) {
  const config = JSON.parse(raiz.dataset.config) as ConfigCaja & {
    urls: { buscar: string; cliente: string; cuenta: string; cotizar: string; cobrar: string; alta: string };
  };
  const api = crearApi({
    ...config.urls,
    csrf: () => document.querySelector<HTMLInputElement>('input[name=csrfmiddlewaretoken]')?.value ?? ''
  });
  document.documentElement.classList.add('caja-activa');
  createRoot(raiz).render(<Caja api={api} config={config} />);
}
