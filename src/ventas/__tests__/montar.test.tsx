/**
 * El montaje: cómo la isla se acomoda en la página que dibuja Django. La página trae su propia
 * versión sin script (la tabla) y lo que se ve mientras llegan los datos (la espera). La isla quita
 * las dos cuando ya tiene los datos en pantalla; si no los consigue, deja a la vista la del servidor.
 */
import { afterEach, beforeEach, describe, expect, test } from '@jest/globals';
import '@testing-library/jest-dom/jest-globals';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { Root } from 'react-dom/client';
import { montarGrafica } from '../montar';
import {
  VENTAS_7,
  VENTAS_DE_ANTES,
  VENTAS_MES,
  callarAvisoDeMovimiento,
  fetchDoble,
  fingirMovimiento,
  respuestaJson,
  servirTableros
} from './datosDeEjemplo';

const pagina = (atributos = 'data-endpoint="/panel/ventas/grafica/" data-por="mes" data-temporalidades="dia,mes" data-aviso="Esa fecha no existe."') => `
  <section data-grafica-ventas ${atributos}>
    <div data-grafica-isla></div>
    <div data-grafica-espera aria-hidden="true">espera</div>
    <div data-grafica-respaldo><table><tbody><tr><td>respaldo</td></tr></tbody></table></div>
  </section>`;

const parte = (nombre: 'espera' | 'respaldo') => document.querySelector<HTMLElement>(`[data-grafica-${nombre}]`) as HTMLElement;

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
  test('monta la isla en su lugar con la dirección y la temporalidad que trae la página', async () => {
    servirTableros({ dia: VENTAS_7, mes: VENTAS_MES });

    montar();

    await screen.findByRole('list', { name: 'Todos los cortes' });
    const url = new URL(String(fetchDoble.mock.calls[0][0]), 'http://localhost');
    expect(url.pathname).toBe('/panel/ventas/grafica/');
    expect(Object.fromEntries(url.searchParams)).toEqual({ por: 'mes' });
    expect(document.querySelector('[data-grafica-isla]')).toContainElement(screen.getByRole('list', { name: 'Todos los cortes' }));
  });

  test('con data-modo="resumen", como en el Inicio, trae lo principal y el enlace a la página de ventas', async () => {
    document.body.innerHTML = pagina('data-modo="resumen" data-endpoint="/panel/ventas/grafica/" data-por="dia"');
    servirTableros({ dia: VENTAS_7 });

    montar();

    expect(await screen.findByRole('link', { name: 'Ver todos los cortes' })).toHaveAttribute('href', '/panel/ventas/grafica/?por=dia');
    expect(screen.queryByRole('list', { name: 'Todos los cortes' })).not.toBeInTheDocument();
  });

  test('abre en el día que trae la página, cuando es de otro tiempo', async () => {
    document.body.innerHTML = pagina('data-endpoint="/panel/ventas/grafica/" data-por="dia" data-hasta="2026-12-06"');
    servirTableros({ 'dia@2026-12-06': VENTAS_DE_ANTES });

    montar();

    expect(await screen.findByText('30 nov al 6 dic 2026')).toBeInTheDocument();
  });

  test('le pasa el aviso de una dirección mal escrita', async () => {
    servirTableros({ mes: VENTAS_MES });

    montar();

    expect(await screen.findByText('Esa fecha no existe. Se muestran los últimos 7 días.')).toBeInTheDocument();
  });

  test('ofrece las temporalidades que el servidor puso en la página', async () => {
    document.body.innerHTML = pagina('data-endpoint="/panel/ventas/grafica/" data-por="dia" data-temporalidades="dia,semana,siglo"');
    servirTableros({ dia: VENTAS_7 });

    montar();

    await screen.findByRole('list', { name: 'Todos los cortes' });
    expect(within(screen.getByRole('group', { name: 'Cada barra es' })).getAllByRole('radio').map((ficha) => ficha.getAttribute('value'))).toEqual([
      'dia',
      'semana'
    ]);
  });

  test('si la página no dice cuál ni cuáles hay, pide la de día y ofrece las seis', async () => {
    document.body.innerHTML = pagina('data-endpoint="/panel/ventas/grafica/" data-por="siglo" data-hasta="ayer" data-temporalidades="nada"');
    servirTableros({ dia: VENTAS_7 });

    montar();

    await screen.findByRole('list', { name: 'Todos los cortes' });
    expect(new URL(String(fetchDoble.mock.calls[0][0]), 'http://localhost').search).toBe('?por=dia');
    expect(within(screen.getByRole('group', { name: 'Cada barra es' })).getAllByRole('radio')).toHaveLength(6);
  });

  test('quita la espera y la página del servidor cuando ya tiene los datos y no antes', async () => {
    servirTableros({ mes: VENTAS_MES });

    montar();
    // Mientras llegan, la hoja de estilos decide cuál de las dos se ve: la isla no toca ninguna.
    expect(parte('espera')).not.toHaveAttribute('hidden');
    expect(parte('respaldo')).not.toHaveAttribute('hidden');
    expect(parte('respaldo')).not.toHaveAttribute('data-a-la-vista');

    await screen.findByRole('list', { name: 'Todos los cortes' });
    await waitFor(() => expect(parte('respaldo')).toHaveAttribute('hidden'));
    expect(parte('espera')).toHaveAttribute('hidden');
  });

  test('si no consigue los datos quita la espera y pone a la vista la página del servidor', async () => {
    fetchDoble.mockResolvedValue(respuestaJson({ error: 'No se pudieron cargar las ventas.' }, { status: 503 }));

    montar();

    await screen.findByRole('alert');
    expect(parte('espera')).toHaveAttribute('hidden');
    expect(parte('respaldo')).not.toHaveAttribute('hidden');
    expect(parte('respaldo')).toHaveAttribute('data-a-la-vista');
  });

  test('al reintentar la página del servidor se queda a la vista hasta que llegan los datos', async () => {
    const user = userEvent.setup();
    fetchDoble.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    montar();
    const boton = await screen.findByRole('button', { name: 'Reintentar' });
    let contestar: (respuesta: Response) => void = () => undefined;
    fetchDoble.mockReturnValueOnce(new Promise<Response>((resolver) => (contestar = resolver)));

    await user.click(boton);

    expect(parte('respaldo')).toHaveAttribute('data-a-la-vista');
    expect(parte('respaldo')).not.toHaveAttribute('hidden');
    expect(parte('espera')).toHaveAttribute('hidden');

    await act(async () => contestar(respuestaJson(VENTAS_MES)));
    await screen.findByRole('list', { name: 'Todos los cortes' });
    expect(parte('respaldo')).toHaveAttribute('hidden');
  });

  test('en una página que no es la gráfica no hace nada', () => {
    document.body.innerHTML = '<main>otra página</main>';

    expect(montar()).toBeNull();

    expect(fetchDoble).not.toHaveBeenCalled();
    expect(document.body.innerHTML).toBe('<main>otra página</main>');
  });

  test('sin la dirección de los datos no monta nada y deja la página del servidor', () => {
    document.body.innerHTML = pagina('data-por="dia"');

    expect(montar()).toBeNull();

    expect(fetchDoble).not.toHaveBeenCalled();
    expect(document.querySelector('[data-grafica-respaldo]')).toBeVisible();
  });

  test('montarla dos veces no la dibuja dos veces ni pide los datos dos veces', async () => {
    servirTableros({ mes: VENTAS_MES });

    expect(montar()).not.toBeNull();
    expect(montar()).toBeNull();

    await screen.findByRole('list', { name: 'Todos los cortes' });
    expect(fetchDoble).toHaveBeenCalledTimes(1);
    expect(screen.getAllByRole('list', { name: 'Todos los cortes' })).toHaveLength(1);
  });
});
