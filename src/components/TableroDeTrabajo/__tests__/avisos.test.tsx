import '@testing-library/jest-dom/jest-globals';
import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { api } from '@src/lib/api';
import TableroDeTrabajo from '../TableroDeTrabajo';
import type { PedidoDeTrabajo, Tablero } from '../tipos';

jest.mock('@src/lib/api', () => ({ api: { get: jest.fn(), post: jest.fn() } }));

type Llamada = jest.Mock<(...args: unknown[]) => Promise<unknown>>;
const get = api.get as unknown as Llamada;
const post = api.post as unknown as Llamada;

const TURNO_MS = 20_000;
const MINUTO_MS = 60_000;

const pedido = (id: string, mas: Partial<PedidoDeTrabajo> = {}): PedidoDeTrabajo => ({
  id,
  folio: id,
  dia: '',
  estado: 'Pagado',
  articulos: ['2 kg Arrachera'],
  nota: 'Sin grasa',
  entrega: '2027-01-02T14:30:00-06:00',
  atrasado: false,
  tipo: 'pickup',
  telefono: '********67',
  direccion: '',
  mueve: null,
  pide_codigo: false,
  ...mas
});
const ETAPAS = { taken: [], preparing: [], ready: [] };
const libre = (mas: Partial<Tablero> = {}): Tablero => ({
  papel: 'carnicero',
  nombre: 'Beto',
  abierta: true,
  columnas: [
    { id: 'taken', titulo: 'Tomado', corto: 'Tomado' },
    { id: 'preparing', titulo: 'En preparación', corto: 'Preparar' },
    { id: 'ready', titulo: 'Listo', corto: 'Listo' }
  ],
  pedidos: ETAPAS,
  modo: 'libre',
  en_fila: 0,
  nuevos: [],
  pendientes: [],
  ...mas
});
const solo = (mas: Partial<Tablero> = {}): Tablero => libre({ modo: 'automatico', ...mas });
const reparte = (ready: PedidoDeTrabajo[] = []): Tablero => ({
  ...libre(),
  papel: 'repartidor',
  columnas: [
    { id: 'ready', titulo: 'Listo para ruta', corto: 'Listos' },
    { id: 'out_for_delivery', titulo: 'En ruta', corto: 'En ruta' },
    { id: 'delivered', titulo: 'Entregado', corto: 'Entregados' }
  ],
  pedidos: { ready, out_for_delivery: [], delivered: [] }
});

/** The sound of the browser. It stays silent until somebody touches the page. */
class SonidoFalso {
  static todos: SonidoFalso[] = [];
  static tocaron = true;
  static notas = () => SonidoFalso.todos.reduce((suma, uno) => suma + uno.notas, 0);
  state = SonidoFalso.tocaron ? 'running' : 'suspended';
  currentTime = 0;
  destination = {};
  onstatechange: (() => void) | null = null;
  notas = 0;
  constructor() {
    SonidoFalso.todos.push(this);
  }
  resume = jest.fn(async () => {
    if (!SonidoFalso.tocaron) return;
    this.state = 'running';
    this.onstatechange?.();
  });
  close = jest.fn(async () => {
    this.state = 'closed';
  });
  createGain = () => ({
    gain: { value: 0, setValueAtTime: () => undefined, exponentialRampToValueAtTime: () => undefined },
    connect: (siguiente: unknown) => siguiente
  });
  createOscillator = () => ({
    type: 'sine',
    frequency: { value: 0 },
    connect: (siguiente: unknown) => siguiente,
    start: () => {
      this.notas += 1;
    },
    stop: () => undefined
  });
}

/** The notices of the system, as a computer with the permission given shows them. */
class NoticiaFalsa {
  static permission = 'granted';
  static requestPermission = jest.fn(async () => 'granted');
  static vistas: string[] = [];
  onclick: (() => void) | null = null;
  constructor(titulo: string, opciones: { body?: string } = {}) {
    NoticiaFalsa.vistas.push([titulo, opciones.body].filter(Boolean).join(' '));
  }
  close = () => undefined;
}

const soltar = jest.fn(async () => undefined);
const despierta = jest.fn(async (_tipo: string) => ({ released: false, release: soltar }));
const seVe = (visible: boolean) =>
  Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => (visible ? 'visible' : 'hidden') });

const interruptor = () => screen.getByRole('switch', { name: 'Avisos' });
const mensaje = () => screen.getAllByRole('status')[0];

async function abre(tablero: Tablero) {
  get.mockResolvedValue({ data: tablero });
  await act(async () => {
    render(<TableroDeTrabajo />);
  });
}
const enciende = () =>
  act(async () => {
    fireEvent.click(interruptor());
  });
const pasa = (ms: number) =>
  act(async () => {
    await jest.advanceTimersByTimeAsync(ms);
  });
/** The next time the board asks, the store answers this. How many notes it played. */
async function llega(tablero: Tablero): Promise<number> {
  const antes = SonidoFalso.notas();
  get.mockResolvedValue({ data: tablero });
  await pasa(TURNO_MS);
  return SonidoFalso.notas() - antes;
}

beforeEach(() => {
  jest.useFakeTimers();
  get.mockReset();
  post.mockReset();
  soltar.mockClear();
  despierta.mockClear();
  window.localStorage.clear();
  SonidoFalso.todos = [];
  SonidoFalso.tocaron = true;
  NoticiaFalsa.vistas = [];
  NoticiaFalsa.permission = 'granted';
  NoticiaFalsa.requestPermission.mockClear();
  Object.assign(window, { AudioContext: SonidoFalso, Notification: NoticiaFalsa });
  Object.assign(navigator, { wakeLock: { request: despierta } });
  seVe(true);
});
afterEach(() => {
  jest.useRealTimers();
  Reflect.deleteProperty(window, 'matchMedia');
});

describe('los avisos del tablero', () => {
  it('apagados, el tablero dice qué entró pero no suena ni deja la pantalla prendida', async () => {
    await abre(libre());

    expect(interruptor()).not.toBeChecked();
    expect(await llega(libre({ nuevos: [pedido('9')] }))).toBe(0);
    expect(mensaje()).toHaveTextContent('Entró el pedido 9.');
    expect(despierta).not.toHaveBeenCalled();

    seVe(false);
    get.mockClear();
    await pasa(TURNO_MS);
    expect(get).not.toHaveBeenCalled();
  });

  it('al encenderlos se oye cómo suenan, la pantalla no se apaga y el aparato se acuerda', async () => {
    await abre(libre());
    await enciende();

    expect(interruptor()).toBeChecked();
    expect(SonidoFalso.notas()).toBeGreaterThan(0);
    expect(mensaje()).toHaveTextContent('Si no lo oíste, sube el volumen.');
    expect(despierta).toHaveBeenCalledWith('screen');

    cleanup();
    await abre(libre());
    expect(interruptor()).toBeChecked();
  });

  it.each([
    ['entra uno que nadie ha tomado', libre(), libre({ nuevos: [pedido('9')] }), 'Entró el pedido 9.'],
    ['entran varios juntos', libre(), libre({ nuevos: [pedido('9'), pedido('10')] }), 'Entraron 2 pedidos.'],
    ['la tienda le da uno', solo(), solo({ pedidos: { ...ETAPAS, taken: [pedido('9')] } }), 'Te tocó el pedido 9.'],
    ['hay uno listo para llevar', reparte(), reparte([pedido('9')]), 'El pedido 9 está listo para llevar.']
  ])('suena cuando %s', async (_cuando, antes, despues, texto) => {
    await abre(antes);
    await enciende();

    expect(await llega(despues)).toBeGreaterThan(0);
    expect(mensaje()).toHaveTextContent(texto);
    expect(await llega(despues)).toBe(0);
  });

  it('no suena por lo que ya estaba al abrir ni por lo que uno mismo mueve', async () => {
    await abre(libre({ nuevos: [pedido('7', { mueve: { a: 'taken', texto: 'Tomar pedido' } })] }));
    await enciende();
    const antes = SonidoFalso.notas();

    post.mockResolvedValue({ data: libre({ pedidos: { ...ETAPAS, taken: [pedido('7')] } }) });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Tomar pedido' }));
    });

    expect(mensaje()).toHaveTextContent('Pedido 7: tomado.');
    expect(SonidoFalso.notas()).toBe(antes);
  });

  it('el que entra mientras uno mueve otro también suena', async () => {
    await abre(libre({ nuevos: [pedido('7', { mueve: { a: 'taken', texto: 'Tomar pedido' } })] }));
    await enciende();
    const antes = SonidoFalso.notas();

    post.mockResolvedValue({ data: libre({ nuevos: [pedido('8')], pedidos: { ...ETAPAS, taken: [pedido('7')] } }) });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Tomar pedido' }));
    });

    expect(mensaje()).toHaveTextContent('Pedido 7: tomado. Entró el 8.');
    expect(SonidoFalso.notas()).toBeGreaterThan(antes);
  });

  it('lo que acaba de llegar le gana al mensaje de antes', async () => {
    await abre(libre({ nuevos: [pedido('7', { mueve: { a: 'taken', texto: 'Tomar pedido' } })] }));
    await pasa(TURNO_MS - 1000);
    const tomado = { ...ETAPAS, taken: [pedido('7')] };
    post.mockResolvedValue({ data: libre({ pedidos: tomado }) });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Tomar pedido' }));
    });
    expect(mensaje()).toHaveTextContent('Pedido 7: tomado.');

    get.mockResolvedValue({ data: libre({ nuevos: [pedido('9')], pedidos: tomado }) });
    await pasa(1000);

    expect(mensaje()).toHaveTextContent('Entró el pedido 9.');
  });

  it('al minuto suena otra vez, una sola, si nadie lo ha tomado', async () => {
    await abre(libre());
    await enciende();
    await llega(libre({ nuevos: [pedido('9')] }));
    const antes = SonidoFalso.notas();

    await pasa(MINUTO_MS);
    const despues = SonidoFalso.notas();
    expect(despues).toBeGreaterThan(antes);

    await pasa(3 * MINUTO_MS);
    expect(SonidoFalso.notas()).toBe(despues);
  });

  it('si alguien lo tomó, ya no suena y el mensaje se quita solo', async () => {
    await abre(libre());
    await enciende();
    await llega(libre({ nuevos: [pedido('9')] }));
    await pasa(10_000);
    expect(mensaje()).toHaveTextContent('Entró el pedido 9.');
    const antes = SonidoFalso.notas();

    await llega(libre());
    await pasa(MINUTO_MS);

    expect(mensaje()).toBeEmptyDOMElement();
    expect(SonidoFalso.notas()).toBe(antes);
  });

  it('a quien anda en la calle no le insiste', async () => {
    await abre(reparte());
    await enciende();
    await llega(reparte([pedido('9')]));
    const antes = SonidoFalso.notas();

    await pasa(2 * MINUTO_MS);

    expect(SonidoFalso.notas()).toBe(antes);
  });

  it('detrás de otra ventana sigue preguntando, y el aviso solo lleva el número', async () => {
    await abre(libre());
    await enciende();
    seVe(false);

    expect(await llega(libre({ nuevos: [pedido('9')] }))).toBeGreaterThan(0);

    expect(NoticiaFalsa.vistas).toEqual(['Entró el pedido 9.']);
  });

  it('con la tienda cerrada la pantalla se duerme y la ventana de atrás deja de preguntar', async () => {
    await abre(libre({ abierta: false }));
    await enciende();
    expect(despierta).not.toHaveBeenCalled();

    seVe(false);
    get.mockClear();
    await pasa(3 * TURNO_MS);
    expect(get).not.toHaveBeenCalled();
  });

  it('si la sesión se acaba lo dice, suena una vez y deja entrar', async () => {
    await abre(libre());
    await enciende();
    const antes = SonidoFalso.notas();
    get.mockRejectedValue(Object.assign(new Error('no'), { response: { status: 401, data: { detail: 'Entra a tu cuenta para ver esto.' } } }));

    await pasa(TURNO_MS);
    const despues = SonidoFalso.notas();
    await pasa(3 * TURNO_MS);

    expect(screen.getByRole('alert')).toHaveTextContent('Ya no te están llegando pedidos. Entra a tu cuenta para ver esto.');
    expect(screen.getByRole('link', { name: 'Entrar' })).toHaveAttribute('href', '/acceso/');
    expect(despues).toBeGreaterThan(antes);
    expect(SonidoFalso.notas()).toBe(despues);
  });

  it('una pregunta perdida no es noticia; tres seguidas sí, y al volver se quita', async () => {
    await abre(libre());
    await enciende();
    get.mockRejectedValue(new Error('sin internet'));

    await pasa(2 * TURNO_MS);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    const antes = SonidoFalso.notas();
    await pasa(TURNO_MS);
    expect(screen.getByRole('alert')).toHaveTextContent('Ya no te están llegando pedidos.');
    expect(SonidoFalso.notas()).toBeGreaterThan(antes);

    await llega(libre());
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('si el navegador todavía no deja sonar lo dice, y con el primer toque ya suena', async () => {
    window.localStorage.setItem('carni-avisos-trabajo', 'si');
    SonidoFalso.tocaron = false;
    await abre(libre());
    await pasa(1000);
    expect(screen.getByText('Toca la pantalla para que pueda sonar.')).toBeInTheDocument();
    expect(await llega(libre({ nuevos: [pedido('9')] }))).toBe(0);

    SonidoFalso.tocaron = true;
    await act(async () => {
      fireEvent.pointerUp(document.body);
    });

    expect(screen.queryByText('Toca la pantalla para que pueda sonar.')).not.toBeInTheDocument();
    expect(await llega(libre({ nuevos: [pedido('9'), pedido('10')] }))).toBeGreaterThan(0);
  });

  it('a un iPhone le pide la pantalla otra vez con el primer toque', async () => {
    window.localStorage.setItem('carni-avisos-trabajo', 'si');
    despierta.mockRejectedValueOnce(new Error('NotAllowedError'));
    await abre(libre());
    expect(despierta).toHaveBeenCalledTimes(1);

    const toca = () =>
      act(async () => {
        fireEvent.pointerUp(document.body);
      });
    await toca();
    await toca();

    expect(despierta).toHaveBeenCalledTimes(2);
  });

  it.each([
    ['una computadora', true, 1],
    ['un celular', false, 0]
  ])('en %s, el permiso del sistema se pide o no', async (_donde, raton, veces) => {
    NoticiaFalsa.permission = 'default';
    window.matchMedia = ((consulta: string) => ({
      matches: consulta.includes('pointer') ? raton : true,
      addEventListener: () => undefined,
      removeEventListener: () => undefined
    })) as unknown as typeof window.matchMedia;
    await abre(libre());
    await enciende();

    expect(NoticiaFalsa.requestPermission).toHaveBeenCalledTimes(veces);
  });

  it('al apagarlos deja de sonar y la pantalla vuelve a dormirse', async () => {
    await abre(libre());
    await enciende();
    await enciende();

    expect(interruptor()).not.toBeChecked();
    expect(soltar).toHaveBeenCalled();
    expect(await llega(libre({ nuevos: [pedido('9')] }))).toBe(0);
  });
});
