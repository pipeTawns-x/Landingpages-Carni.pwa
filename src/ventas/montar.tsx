/**
 * Monta la isla de ventas en la página que dibuja Django.
 *
 * La página trae un lugar vacío para la isla (`[data-grafica-isla]`), la forma de lo que va a
 * aparecer (`[data-grafica-espera]`) y su propia versión sin script (`[data-grafica-respaldo]`, con
 * todos los números ya sumados por el servidor). Mientras llegan los datos se ve la espera, y a los
 * tres segundos la versión del servidor: eso lo decide la hoja de estilos (`isla-espera` e
 * `isla-respaldo` en panel.css), aunque este archivo nunca llegue a cargar. La isla quita las dos
 * cuando ya tiene los datos en pantalla; si no los consigue, o si algo falla al dibujarse, pone a la
 * vista la del servidor de inmediato.
 *
 * La dirección, la temporalidad, el día en que termina, las temporalidades que el servidor admite y el
 * aviso de una dirección mal escrita vienen de los `data-*` de la sección: el servidor los decide, aquí
 * solo se leen. Con
 * `data-modo="resumen"`, como en el Inicio, el tablero trae solo lo principal y su enlace al resto.
 */
import { createRoot, type Root } from 'react-dom/client';
import { GraficaVentas, type Estado } from './GraficaVentas';
import { LimiteDeError } from './LimiteDeError';
import { esTemporalidad } from './temporalidad';
import type { Temporalidad } from './tipos';

const SECCION = '[data-grafica-ventas]';
const UN_DIA = /^\d{4}-\d{2}-\d{2}$/;

function leerTemporalidades(texto: string | undefined): Temporalidad[] | undefined {
  const temporalidades = (texto ?? '').split(',').filter(esTemporalidad);
  return temporalidades.length > 0 ? temporalidades : undefined;
}

/** Monta la isla y devuelve su raíz, o null si la página no la trae o ya está montada. */
export function montarGrafica(): Root | null {
  const seccion = document.querySelector<HTMLElement>(SECCION);
  const isla = seccion?.querySelector<HTMLElement>('[data-grafica-isla]');
  const endpoint = seccion?.dataset.endpoint;
  if (!seccion || !isla || !endpoint || seccion.dataset.graficaMontada === 'true') return null;
  seccion.dataset.graficaMontada = 'true';

  const espera = seccion.querySelector<HTMLElement>('[data-grafica-espera]');
  const respaldo = seccion.querySelector<HTMLElement>('[data-grafica-respaldo]');
  const alEstado = (estado: Estado): void => {
    if (estado === 'esperando') return;
    if (espera) espera.hidden = true;
    if (!respaldo) return;
    respaldo.hidden = estado === 'listo';
    if (estado === 'fallo') respaldo.dataset.aLaVista = '';
  };
  const { por, hasta = '' } = seccion.dataset;

  const raiz = createRoot(isla);
  raiz.render(
    <LimiteDeError alFallar={() => alEstado('fallo')}>
      <GraficaVentas
        endpoint={endpoint}
        por={esTemporalidad(por) ? por : 'dia'}
        hasta={UN_DIA.test(hasta) ? hasta : null}
        temporalidades={leerTemporalidades(seccion.dataset.temporalidades)}
        aviso={seccion.dataset.aviso}
        modo={seccion.dataset.modo === 'resumen' ? 'resumen' : 'completo'}
        alEstado={alEstado}
      />
    </LimiteDeError>
  );
  return raiz;
}
