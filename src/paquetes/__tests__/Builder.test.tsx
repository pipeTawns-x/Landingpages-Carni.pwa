/**
 * The package builder, tested through the page Django draws: what the owner reads and taps, and
 * what ends up in the hidden field `lineas`. The catalogue below is a fixture with the real list
 * prices of supabase/seed.sql.
 */
import { beforeEach, describe, expect, test } from '@jest/globals';
import '@testing-library/jest-dom/jest-globals';
import { act, fireEvent, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { mountBuilder } from '../mount';

const item = (id: number, name: string, category: string, price: string, unit: string, image = '') => ({
  id,
  name,
  category,
  price,
  unit,
  image,
  active: true
});

const CATALOG = [
  item(1, 'T-Bone', 'Cortes especiales', '250.00', 'kg', '/img/tbone.webp'),
  item(2, 'Rib Eye', 'Cortes especiales', '230.00', 'kg', '/img/ribeye.webp'),
  item(3, 'Arrachera', 'Cortes especiales', '270.00', 'kg'),
  item(4, 'Costilla de Cerdo Marinada', 'Cerdo', '190.00', 'kg'),
  item(5, 'Queso Asadero Grande', 'Otros', '90.00', 'piece'),
  item(6, 'Salchicha para Asar', 'Embutidos', '75.00', 'package'),
  item(7, 'Chistorra', 'Embutidos', '85.00', 'package'),
  item(8, 'Cebolla Cambray', 'Otros', '55.00', 'piece'),
  { ...item(9, 'Corte retirado', 'Cerdo', '10.00', 'kg'), active: false }
];

const UNO = [1, 2, 3, 4, 5, 6, 7, 8].map((product) => ({ product, amount: '1', detail: '', is_extra: product > 4 }));

async function open(lines: unknown = '', price = '1225', serves = '10', image = '') {
  document.body.innerHTML = `
    <form>
      <input type="hidden" id="id_lineas" name="lineas" />
      <div data-package-builder></div>
      <input id="id_price_per_kg" value="${price}" />
      <input id="id_serves" value="${serves}" />
      <div data-package-summary></div>
      <div data-package-photo-note></div>
      <input id="id_image_url" value="${image}" />
    </form>
    <script type="application/json" id="package-catalog">${JSON.stringify(CATALOG)}</script>`;
  field().value = typeof lines === 'string' ? lines : JSON.stringify(lines);
  await act(async () => {
    mountBuilder();
  });
  return userEvent.setup();
}

const field = () => document.querySelector<HTMLInputElement>('#id_lineas')!;
const written = () => JSON.parse(field().value) as Array<Record<string, unknown>>;
const summary = () => document.querySelector<HTMLElement>('[data-package-summary]')!;
const row = (name: string) => within(screen.getByRole('listitem', { name }));
const search = () => screen.getByRole('searchbox', { name: 'Buscar un producto' });

beforeEach(() => {
  document.body.innerHTML = '';
});

describe('the live summary', () => {
  test('Paquete Uno: parts, price, saving and price per person', async () => {
    await open(UNO);

    expect(summary()).toHaveTextContent('Por separado$1,245');
    expect(summary()).toHaveTextContent('El paquete$1,225');
    expect(summary()).toHaveTextContent('Por persona$122.50');
    expect(summary()).toHaveTextContent('El cliente ahorra $20');
  });

  test('says when it costs more, and nothing when it costs the same; follows the price typed', async () => {
    await open(UNO, '1280');
    expect(summary()).toHaveTextContent('Cuesta $35 más que por separado');

    fireEvent.input(document.querySelector('#id_price_per_kg')!, { target: { value: '1245' } });

    expect(summary()).not.toHaveTextContent(/ahorra|Cuesta/);
  });

  test('without a price it promises nothing', async () => {
    await open(UNO, '', '');

    expect(summary()).toHaveTextContent('Por separado$1,245');
    expect(summary()).not.toHaveTextContent(/ahorra|Cuesta|Por persona/);
  });
});

describe('finding and adding', () => {
  test('finds by name without accents or by category, and adds with one tap', async () => {
    const user = await open();

    await user.type(search(), 'embut');
    await user.click(screen.getByRole('button', { name: /Agregar Chistorra/ }));

    expect(written()).toEqual([{ product: 7, name: '', amount: '1', unit: 'package', detail: '', is_extra: false }]);
    expect(screen.getByRole('button', { name: /Chistorra ya está/ })).toHaveAttribute('aria-disabled', 'true');
    expect(screen.queryByRole('button', { name: /Rib Eye/ })).not.toBeInTheDocument();
  });

  test('a product that is not for sale cannot be added, and an empty search says so', async () => {
    const user = await open();

    await user.type(search(), 'retirado');

    expect(screen.getByText('No hay ningún producto con «retirado».')).toBeInTheDocument();
  });

  test('Enter in the search box does not send the form', async () => {
    await open();

    expect(fireEvent.keyDown(search(), { key: 'Enter' })).toBe(false);
  });
});

describe('each line', () => {
  test('kilos move in quarters and pieces in whole numbers, never down to zero', async () => {
    const user = await open([
      { product: 2, amount: '1' },
      { product: 5, amount: '1' }
    ]);

    await user.click(row('Rib Eye').getByRole('button', { name: 'Más Rib Eye' }));
    await user.click(row('Queso Asadero Grande').getByRole('button', { name: 'Menos Queso Asadero Grande' }));
    expect(written().map((line) => line.amount)).toEqual(['1.25', '1']);

    for (let i = 0; i < 6; i += 1) await user.click(row('Rib Eye').getByRole('button', { name: 'Menos Rib Eye' }));
    expect(written()[0].amount).toBe('0.25');
  });

  test('marks a complement, moves and removes', async () => {
    const user = await open([
      { product: 1, amount: '1' },
      { product: 2, amount: '1' }
    ]);

    await user.click(row('Rib Eye').getByRole('checkbox', { name: 'Complemento' }));
    await user.click(row('Rib Eye').getByRole('button', { name: 'Subir Rib Eye' }));
    expect(written().map((line) => [line.product, line.is_extra])).toEqual([
      [2, true],
      [1, false]
    ]);

    await user.click(row('Rib Eye').getByRole('button', { name: 'Quitar Rib Eye' }));
    expect(written().map((line) => line.product)).toEqual([1]);
  });

  test('something outside the catalogue says it takes nothing from the stock', async () => {
    const user = await open();

    await user.click(screen.getByText('Agregar algo que no está en el catálogo'));
    expect(screen.getByText(/No se descuenta del inventario/)).toBeInTheDocument();
    await user.type(screen.getByRole('textbox', { name: 'Qué es' }), 'Chile güero');
    await user.selectOptions(screen.getByRole('combobox', { name: 'Se cuenta en' }), 'kg');
    await user.click(screen.getByRole('button', { name: 'Agregar al paquete' }));

    expect(written()).toEqual([
      { product: null, name: 'Chile güero', amount: '1', unit: 'kg', detail: '', is_extra: false }
    ]);
  });

  test('keeps what the server sends back, even an amount it refused', async () => {
    await open([{ product: 5, amount: '1.5', detail: '450 g', is_extra: true }]);

    expect(row('Queso Asadero Grande').getByRole('textbox', { name: 'Cantidad de Queso Asadero Grande' })).toHaveValue(
      '1.5'
    );
    expect(written()[0]).toMatchObject({ amount: '1.5', detail: '450 g', is_extra: true });
  });

  test('contents it cannot read leave an empty package and no error', async () => {
    await open('{not json');

    expect(screen.getByText('Todavía no lleva nada.')).toBeInTheDocument();
  });
});

describe('the photo note', () => {
  test('without a photo it shows the one of the first cut that has one', async () => {
    await open([
      { product: 3, amount: '1' },
      { product: 2, amount: '1' }
    ]);

    const note = document.querySelector<HTMLElement>('[data-package-photo-note]')!;
    expect(note).toHaveTextContent('Sin foto propia, se usará la de Rib Eye.');
    expect(within(note).getByRole('img')).toHaveAttribute('src', '/img/ribeye.webp');
  });

  test('with a photo of its own it says nothing', async () => {
    await open(UNO, '1225', '10', '/img/own.webp');

    expect(document.querySelector('[data-package-photo-note]')).toBeEmptyDOMElement();
  });
});
