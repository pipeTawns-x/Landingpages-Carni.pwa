/**
 * Monta la isla de ventas en la página que dibuja Django.
 *
 * La página trae su propia versión sin script (`[data-grafica-respaldo]`: el periodo, la tabla y el
 * total, ya sumados por el servidor) y un lugar vacío para la isla (`[data-grafica-isla]`). La
 * isla pide los datos y, solo cuando ya los tiene en pantalla, esconde la versión del servidor; si
 * no los consigue, o si algo falla al dibujarse, esa versión se queda a la vista.
 *
 * La dirección, el periodo, los periodos que el servidor admite y el aviso de un periodo mal
 * escrito vienen de los `data-*` de la sección: el servidor los decide, aquí solo se leen.
 */
import { createRoot, type Root } from 'react-dom/client';
import { GraficaVentas } from './GraficaVentas';
import { LimiteDeError } from './LimiteDeError';

const SECCION = '[data-grafica-ventas]';

function leerPeriodos(texto: string | undefined): number[] | undefined {
  const periodos = (texto ?? '')
    .split(',')
    .map((dias) => Number(dias))
    .filter((dias) => Number.isInteger(dias) && dias > 0);
  return periodos.length > 0 ? periodos : undefined;
}

/** Monta la isla y devuelve su raíz, o null si la página no la trae o ya está montada. */
export function montarGrafica(): Root | null {
  const seccion = document.querySelector<HTMLElement>(SECCION);
  const isla = seccion?.querySelector<HTMLElement>('[data-grafica-isla]');
  const endpoint = seccion?.dataset.endpoint;
  if (!seccion || !isla || !endpoint || seccion.dataset.graficaMontada === 'true') return null;
  seccion.dataset.graficaMontada = 'true';

  const respaldo = seccion.querySelector<HTMLElement>('[data-grafica-respaldo]');
  const alEstado = (listo: boolean): void => {
    if (respaldo) respaldo.hidden = listo;
  };
  const dias = Number(seccion.dataset.dias);

  const raiz = createRoot(isla);
  raiz.render(
    <LimiteDeError alFallar={() => alEstado(false)}>
      <GraficaVentas
        endpoint={endpoint}
        diasInicial={Number.isInteger(dias) && dias > 0 ? dias : 7}
        periodos={leerPeriodos(seccion.dataset.periodos)}
        aviso={seccion.dataset.aviso}
        alEstado={alEstado}
      />
    </LimiteDeError>
  );
  return raiz;
}
