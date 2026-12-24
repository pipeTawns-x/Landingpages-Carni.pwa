/**
 * Si la isla falla al dibujarse, la página que dibujó el servidor vuelve a estar a la vista aunque
 * ya se hubiera escondido: nunca se queda la pantalla vacía.
 */
import { afterEach, describe, expect, jest, test } from '@jest/globals';
import '@testing-library/jest-dom/jest-globals';
import { act } from '@testing-library/react';
import { montarGrafica } from '../montar';

jest.mock('../GraficaVentas', () => ({
  GraficaVentas: () => {
    throw new Error('no se pudo dibujar');
  }
}));

afterEach(() => {
  document.body.innerHTML = '';
});

describe('montarGrafica cuando la isla falla', () => {
  test('deja la página del servidor a la vista', () => {
    document.body.innerHTML = `
      <section data-grafica-ventas data-endpoint="/panel/ventas/grafica/" data-por="dia">
        <div data-grafica-isla></div>
        <div data-grafica-respaldo hidden>respaldo</div>
      </section>`;
    const consola = jest.spyOn(console, 'error').mockImplementation(() => undefined);

    let raiz: ReturnType<typeof montarGrafica> = null;
    act(() => {
      raiz = montarGrafica();
    });

    expect(document.querySelector('[data-grafica-respaldo]')).toBeVisible();
    expect(document.querySelector('[data-grafica-isla]')).toBeEmptyDOMElement();
    act(() => raiz?.unmount());
    consola.mockRestore();
  });
});
