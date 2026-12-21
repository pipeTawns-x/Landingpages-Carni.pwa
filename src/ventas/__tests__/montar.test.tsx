/**
 * El montaje: cómo la isla se acomoda en la página que dibuja Django. La página trae su propia
 * versión sin script (la tabla), y la isla solo la esconde cuando ya tiene los datos en pantalla.
 */
import { afterEach, beforeEach, describe, expect, test } from '@jest/globals';
import '@testing-library/jest-dom/jest-globals';
import { act, screen, waitFor } from '@testing-library/react';
import type { Root } from 'react-dom/client';
import { montarGrafica } from '../montar';
import {
  VENTAS_30,
  VENTAS_7,
  callarAvisoDeMovimiento,
  fetchDoble,
  fingirMovimiento,
  respuestaJson,
  servirPeriodos
} from './datosDeEjemplo';

const pagina = (atributos = 'data-endpoint="/panel/ventas/grafica/" data-dias="30" data-periodos="7,30" data-aviso="El periodo debe ser de 7 o 30 días."') => `
  <section data-grafica-ventas ${atributos}>
    <div data-grafica-isla></div>
    <div data-grafica-respaldo><table><tbody><tr><td>respaldo</td></tr></tbody></table></div>
  </section>`;

let raices: Array<Root | null>;
let dejarAvisos: () => void;

/** Monta dentro de `act`, como lo haría el navegador al cargar la página, y recuerda la raíz para desmontarla. */
function montar(): Root | null {
  let raiz: Root | null = null;
  act(() => {
    raiz = montarGrafica();
  });
  raices.push(raiz);
  return raiz;
}

beforeEach(() => {
  raices = [];
  document.body.innerHTML = pagina();
  fetchDoble.mockReset();
  globalThis.fetch = fetchDoble as unknown as typeof fetch;
  dejarAvisos = callarAvisoDeMovimiento();
  fingirMovimiento(true);
});

afterEach(() => {
  act(() => raices.forEach((raiz) => raiz?.unmount()));
  dejarAvisos();
  document.body.innerHTML = '';
});

describe('montarGrafica', () => {
  test('monta la isla en su lugar con la dirección y el periodo que trae la página', async () => {
    servirPeriodos({ 7: VENTAS_7, 30: VENTAS_30 });

    montar();

    await screen.findByRole('list', { name: 'Ranking de cortes' });
    const url = new URL(String(fetchDoble.mock.calls[0][0]), 'http://localhost');
    expect(url.pathname).toBe('/panel/ventas/grafica/');
    expect(url.searchParams.get('dias')).toBe('30');
    expect(document.querySelector('[data-grafica-isla]')).toContainElement(screen.getByRole('list', { name: 'Ranking de cortes' }));
  });

  test('le pasa el aviso del periodo mal escrito', async () => {
    servirPeriodos({ 30: VENTAS_30 });

    montar();

    expect(await screen.findByText('El periodo debe ser de 7 o 30 días. Se muestran los últimos 30 días.')).toBeInTheDocument();
  });

  test('ofrece los periodos que el servidor puso en la página', async () => {
    document.body.innerHTML = pagina('data-endpoint="/panel/ventas/grafica/" data-dias="7" data-periodos="7,30,90"');
    servirPeriodos({ 7: VENTAS_7 });

    montar();

    await screen.findByRole('list', { name: 'Ranking de cortes' });
    expect(screen.getAllByRole('radio', { name: /^Últimos \d+ días$/ }).map((ficha) => ficha.getAttribute('value'))).toEqual(['7', '30', '90']);
  });

  test('si la página no dice el periodo ni cuáles hay, pide siete días y ofrece siete y treinta', async () => {
    document.body.innerHTML = pagina('data-endpoint="/panel/ventas/grafica/" data-periodos="nada"');
    servirPeriodos({ 7: VENTAS_7 });

    montar();

    await screen.findByRole('list', { name: 'Ranking de cortes' });
    expect(new URL(String(fetchDoble.mock.calls[0][0]), 'http://localhost').searchParams.get('dias')).toBe('7');
    expect(screen.getAllByRole('radio', { name: /^Últimos \d+ días$/ })).toHaveLength(2);
  });

  test('esconde la página del servidor cuando ya tiene los datos y no antes', async () => {
    servirPeriodos({ 30: VENTAS_30 });
    const respaldo = document.querySelector<HTMLElement>('[data-grafica-respaldo]') as HTMLElement;

    montar();
    expect(respaldo).toBeVisible();

    await screen.findByRole('list', { name: 'Ranking de cortes' });
    await waitFor(() => expect(respaldo).not.toBeVisible());
    expect(respaldo).toHaveAttribute('hidden');
  });

  test('deja la página del servidor a la vista si no consigue los datos', async () => {
    fetchDoble.mockResolvedValue(respuestaJson({ error: 'No se pudieron cargar las ventas.' }, { status: 503 }));
    const respaldo = document.querySelector<HTMLElement>('[data-grafica-respaldo]') as HTMLElement;

    montar();

    await screen.findByRole('alert');
    expect(respaldo).toBeVisible();
    expect(respaldo).not.toHaveAttribute('hidden');
  });

  test('en una página que no es la gráfica no hace nada', () => {
    document.body.innerHTML = '<main>otra página</main>';

    expect(montar()).toBeNull();

    expect(fetchDoble).not.toHaveBeenCalled();
    expect(document.body.innerHTML).toBe('<main>otra página</main>');
  });

  test('sin la dirección de los datos no monta nada y deja la página del servidor', () => {
    document.body.innerHTML = pagina('data-dias="7"');

    expect(montar()).toBeNull();

    expect(fetchDoble).not.toHaveBeenCalled();
    expect(document.querySelector('[data-grafica-respaldo]')).toBeVisible();
  });

  test('montarla dos veces no la dibuja dos veces ni pide los datos dos veces', async () => {
    servirPeriodos({ 30: VENTAS_30 });

    expect(montar()).not.toBeNull();
    expect(montar()).toBeNull();

    await screen.findByRole('list', { name: 'Ranking de cortes' });
    expect(fetchDoble).toHaveBeenCalledTimes(1);
    expect(screen.getAllByRole('list', { name: 'Ranking de cortes' })).toHaveLength(1);
  });
});
