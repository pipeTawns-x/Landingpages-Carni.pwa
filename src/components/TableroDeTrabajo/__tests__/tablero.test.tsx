import '@testing-library/jest-dom/jest-globals';
import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';
import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { api } from '@src/lib/api';
import TableroDeTrabajo from '../TableroDeTrabajo';
import { paraCuando } from '../TarjetaDeTrabajo';
import type { PedidoDeTrabajo, Tablero } from '../tipos';

jest.mock('@src/lib/api', () => ({ api: { get: jest.fn(), post: jest.fn() } }));

type Llamada = jest.Mock<(...args: unknown[]) => Promise<unknown>>;
const get = api.get as unknown as Llamada;
const post = api.post as unknown as Llamada;

const pedido = (id: string, mas: Partial<PedidoDeTrabajo> = {}): PedidoDeTrabajo => ({
  id,
  folio: id,
  dia: '',
  estado: 'Pagado',
  articulos: ['2 kg Arrachera'],
  nota: '',
  entrega: '2026-12-31T14:30:00-06:00',
  atrasado: false,
  tipo: 'pickup',
  telefono: '********67',
  direccion: '',
  mueve: null,
  pide_codigo: false,
  ...mas
});
const TOMAR = { a: 'taken', texto: 'Tomar pedido' };
const carnicero = (mas: Partial<Tablero> = {}): Tablero => ({
  papel: 'carnicero',
  nombre: 'Beto',
  abierta: true,
  columnas: [
    { id: 'taken', titulo: 'Tomado', corto: 'Tomado' },
    { id: 'preparing', titulo: 'En preparación', corto: 'Preparar' },
    { id: 'ready', titulo: 'Listo', corto: 'Listo' }
  ],
  pedidos: { taken: [], preparing: [], ready: [] },
  modo: 'libre',
  en_fila: 0,
  nuevos: [],
  pendientes: [],
  ...mas
});
const repartidor = (mas: Partial<Tablero> = {}): Tablero => ({
  ...carnicero(),
  papel: 'repartidor',
  columnas: [
    { id: 'ready', titulo: 'Listo para ruta', corto: 'Listos' },
    { id: 'out_for_delivery', titulo: 'En ruta', corto: 'En ruta' },
    { id: 'delivered', titulo: 'Entregado', corto: 'Entregados' }
  ],
  pedidos: { ready: [], out_for_delivery: [], delivered: [] },
  ...mas
});
const niega = (status: number, detail: string, mas: { tablero?: Tablero } = {}) =>
  Object.assign(new Error('no'), { response: { status, data: { detail, ...mas } } });

async function abre(tablero: Tablero) {
  get.mockResolvedValue({ data: tablero });
  await act(async () => {
    render(<TableroDeTrabajo />);
  });
}
// The kanban has a live region of its own, for whoever drags with the keyboard.
const aviso = () => screen.getAllByRole('status')[0];
const columna = (nombre: RegExp) => screen.getByRole('region', { name: nombre });
const pulsa = (nombre: string, donde: HTMLElement = document.body) =>
  act(async () => {
    fireEvent.click(within(donde).getByRole('button', { name: nombre }));
  });

beforeEach(() => {
  get.mockReset();
  post.mockReset();
});
afterEach(() => {
  jest.useRealTimers();
});

describe('el tablero de quien prepara', () => {
  it('writes the day beside the number as the panel does, for an order of another day', async () => {
    const pedidos = { taken: [pedido('9', { dia: '28 dic' }), pedido('4')], preparing: [], ready: [] };
    await abre(carnicero({ pedidos }));

    expect(screen.getByRole('heading', { name: 'Pedido #9 · 28 dic' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Pedido #4' })).toBeInTheDocument();
  });

  it('muestra lo nuevo y sus tres etapas, y tomar un pedido lo pasa a sus manos', async () => {
    await abre(carnicero({ nuevos: [pedido('7', { mueve: TOMAR, nota: 'Sin grasa' })] }));
    expect(screen.getAllByRole('region').map((una) => una.dataset.kanbanCol)).toEqual(['new', 'taken', 'preparing', 'ready']);
    expect(within(columna(/Nuevos/)).getByText('2 kg Arrachera')).toBeInTheDocument();
    expect(screen.getByText('Sin grasa')).toBeInTheDocument();

    post.mockResolvedValue({
      data: carnicero({ pedidos: { taken: [pedido('7', { mueve: { a: 'preparing', texto: 'Empezar a preparar' } })], preparing: [], ready: [] } })
    });
    await pulsa('Tomar pedido');

    expect(post).toHaveBeenCalledWith('trabajo/pedidos/7/mover/', { a: 'taken' });
    expect(within(columna(/Tomado/)).getByRole('button', { name: 'Empezar a preparar' })).toBeInTheDocument();
    expect(aviso()).toHaveTextContent('Pedido 7: tomado.');
  });

  it('si otra persona ganó, lo dice y la tarjeta regresa', async () => {
    await abre(carnicero({ nuevos: [pedido('7', { mueve: TOMAR })] }));
    post.mockRejectedValue(niega(409, 'Ya lo tomó Luis.'));

    await pulsa('Tomar pedido');

    expect(aviso()).toHaveTextContent('Ya lo tomó Luis.');
    expect(within(columna(/Nuevos/)).getByRole('button', { name: 'Tomar pedido' })).toBeInTheDocument();
  });

  it('si dos quieren el mismo, al segundo le quedan los que siguen libres', async () => {
    const libres = [pedido('7', { mueve: TOMAR }), pedido('8', { mueve: TOMAR, articulos: ['1 kg Molida'] })];
    await abre(carnicero({ nuevos: libres }));
    post.mockRejectedValue(niega(409, 'Ya lo tomó Luis.', { tablero: carnicero({ nuevos: [libres[1]] }) }));

    await act(async () => {
      fireEvent.click(screen.getAllByRole('button', { name: 'Tomar pedido' })[0]);
    });

    expect(aviso()).toHaveTextContent('Ya lo tomó Luis.');
    expect(within(columna(/Nuevos/)).getByText('1 kg Molida')).toBeInTheDocument();
    expect(screen.queryByText('2 kg Arrachera')).not.toBeInTheDocument();
  });

  it('cuando se reparten solos no escoge: ve cuántos hay en la fila y le avisa cuál le tocó', async () => {
    const enMano = pedido('7', { mueve: { a: 'ready', texto: 'Listo para recoger' } });
    const solos = (mas: Partial<Tablero>) => carnicero({ modo: 'automatico', ...mas });
    await abre(solos({ en_fila: 1, pedidos: { taken: [], preparing: [enMano], ready: [] } }));
    expect(screen.queryByRole('region', { name: /Nuevos/ })).not.toBeInTheDocument();
    expect(screen.getByText('1 pedido en la fila')).toBeInTheDocument();

    post.mockResolvedValue({ data: solos({ pedidos: { taken: [pedido('8')], preparing: [], ready: [pedido('7')] } }) });
    await pulsa('Listo para recoger');

    expect(aviso()).toHaveTextContent('Pedido 7: listo. Te tocó el 8.');
    expect(screen.queryByText(/en la fila/)).not.toBeInTheDocument();
  });

  it('le avisa cuando le llega uno sin que haga nada', async () => {
    jest.useFakeTimers();
    await abre(carnicero({ modo: 'automatico' }));
    get.mockResolvedValue({ data: carnicero({ modo: 'automatico', pedidos: { taken: [pedido('9')], preparing: [], ready: [] } }) });
    await act(async () => {
      jest.advanceTimersByTime(20_000);
    });
    expect(aviso()).toHaveTextContent('Te tocó el pedido 9.');
  });

  it('lo listo se separa en para recoger y para envío', async () => {
    const listos = [pedido('3', { tipo: 'delivery' }), pedido('4'), pedido('5', { tipo: 'delivery' })];
    await abre(carnicero({ pedidos: { taken: [], preparing: [], ready: listos } }));

    const tarjetas = within(columna(/^Listo/)).getAllByRole('listitem').filter((uno) => uno.dataset.pedido);
    expect(tarjetas.map((uno) => [uno.dataset.pedido, uno.dataset.grupo])).toEqual([
      ['4', 'Listo para recoger'],
      ['3', 'Listo para envío'],
      ['5', undefined]
    ]);
  });

  it('mientras prepara puede palomear cada corte', async () => {
    const enMano = pedido('8', { articulos: ['2 kg Arrachera', '1 pz Chorizo'], mueve: { a: 'ready', texto: 'Listo para envío' } });
    await abre(carnicero({ pedidos: { taken: [], preparing: [enMano], ready: [] } }));

    const chorizo = screen.getByRole('checkbox', { name: '1 pz Chorizo' });
    fireEvent.click(chorizo);
    expect(chorizo).toBeChecked();
    expect(screen.getByRole('checkbox', { name: '2 kg Arrachera' })).not.toBeChecked();
  });

  it('pregunta de nuevo cada 20 segundos', async () => {
    jest.useFakeTimers();
    await abre(carnicero());
    get.mockResolvedValue({ data: carnicero({ nuevos: [pedido('9', { mueve: TOMAR })] }) });
    await act(async () => {
      jest.advanceTimersByTime(20_000);
    });
    expect(within(columna(/Nuevos/)).getByText('2 kg Arrachera')).toBeInTheDocument();
  });

  it('a board asked before a move does not undo it when it arrives late', async () => {
    jest.useFakeTimers();
    const antes = carnicero({ nuevos: [pedido('9', { mueve: TOMAR })] });
    await abre(antes);
    let llegaTarde: (respuesta: { data: Tablero }) => void = () => undefined;
    get.mockReturnValueOnce(new Promise((resolve) => (llegaTarde = resolve)));
    await act(async () => {
      jest.advanceTimersByTime(20_000);
    });
    post.mockResolvedValue({ data: carnicero({ pedidos: { taken: [pedido('9')], preparing: [], ready: [] } }) });
    await pulsa('Tomar pedido');

    await act(async () => llegaTarde({ data: antes }));

    expect(within(columna(/Tomado/)).getByText('2 kg Arrachera')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Tomar pedido' })).not.toBeInTheDocument();
  });
});

describe('el tablero de quien reparte', () => {
  const enRuta = pedido('12', {
    tipo: 'delivery',
    telefono: '+52 444 123 45 67',
    direccion: 'Privada de los Naranjos 12',
    mueve: { a: 'delivered', texto: 'Entregar' },
    pide_codigo: true
  });

  it('tiene solo sus tres etapas y en ruta ve la puerta y el teléfono', async () => {
    await abre(repartidor({ pedidos: { ready: [], out_for_delivery: [enRuta], delivered: [] } }));

    expect(screen.getAllByRole('region').map((una) => una.dataset.kanbanCol)).toEqual(['ready', 'out_for_delivery', 'delivered']);
    expect(screen.getByText('Privada de los Naranjos 12')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Llamar' })).toHaveAttribute('href', 'tel:+524441234567');
  });

  it('entrega con el código de la clienta, y uno malo no lo mueve', async () => {
    await abre(repartidor({ pedidos: { ready: [], out_for_delivery: [enRuta], delivered: [] } }));
    await pulsa('Entregar');
    expect(post).not.toHaveBeenCalled();
    const campo = screen.getByLabelText('Código de la clienta');
    const escribe = (valor: string) => fireEvent.change(campo, { target: { value: valor } });
    escribe('12a34 5');
    expect(campo).toHaveValue('12345');
    expect(screen.getByRole('button', { name: 'Entregar' })).toBeDisabled();

    escribe('111111');
    post.mockRejectedValue(niega(422, 'Código incorrecto. Quedan 4 intentos.'));
    await pulsa('Entregar');
    expect(aviso()).toHaveTextContent('Quedan 4 intentos');
    expect(campo).toHaveValue('');

    escribe('123456');
    post.mockResolvedValue({ data: repartidor({ pedidos: { ready: [], out_for_delivery: [], delivered: [pedido('12')] } }) });
    await pulsa('Entregar');
    expect(post).toHaveBeenLastCalledWith('trabajo/pedidos/12/mover/', { a: 'delivered', codigo: '123456' });
    expect(within(columna(/Entregado/)).getByText('2 kg Arrachera')).toBeInTheDocument();
  });

  it('lo que dejó a medias al cambiar el switch se queda a la vista', async () => {
    await abre(repartidor({ pendientes: [pedido('2', { mueve: { a: 'ready', texto: 'Listo para recoger' } })] }));

    const charola = screen.getByRole('region', { name: 'Termina antes de salir' });
    expect(within(charola).getByRole('button', { name: 'Listo para recoger' })).toBeInTheDocument();
  });
});

it('sin permiso, dice por qué y deja intentar otra vez', async () => {
  get.mockRejectedValue(niega(403, 'Esto es de quien trabaja en la tienda.'));
  await act(async () => {
    render(<TableroDeTrabajo />);
  });
  expect(screen.getByRole('alert')).toHaveTextContent('Esto es de quien trabaja en la tienda.');
  expect(screen.getByRole('button', { name: 'Reintentar' })).toBeInTheDocument();
});

it('la hora de entrega lleva el día solo cuando no es hoy', () => {
  const ahora = new Date('2026-12-31T09:00:00-06:00');
  expect(paraCuando('2026-12-31T14:30:00-06:00', ahora)).toBe('14:30');
  expect(paraCuando('2027-01-02T11:00:00-06:00', ahora)).toBe('sáb 2, 11:00');
  expect(paraCuando('nada', ahora)).toBe('');
});
