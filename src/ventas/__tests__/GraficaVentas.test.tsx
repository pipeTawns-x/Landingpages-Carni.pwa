/**
 * La isla de «¿Qué cortes se venden más?»: tarjetas de estadísticas y ranking de cortes.
 *
 * Se prueba por su interfaz pública, la que ve quien usa el panel: lo que escribe en la pantalla,
 * lo que contesta cuando se toca un control y lo que anuncia a un lector de pantalla. El único
 * doble es `fetch`, la frontera con el servidor; las respuestas son las que `test_grafica.py`
 * calcula a mano, así que las cifras de aquí y las de la tabla del servidor son las mismas.
 */
import { afterEach, beforeEach, describe, expect, jest, test } from '@jest/globals';
import '@testing-library/jest-dom/jest-globals';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { GraficaVentas, type GraficaVentasProps } from '../GraficaVentas';
import {
  VENTAS_12_CORTES,
  VENTAS_30,
  VENTAS_7,
  VENTAS_SOLO_PIEZAS,
  VENTAS_VACIAS,
  callarAvisoDeMovimiento,
  fetchDoble,
  fingirMovimiento,
  pendiente,
  respuestaJson,
  servirPeriodos
} from './datosDeEjemplo';

const ENDPOINT = '/panel/ventas/grafica/';
const MENSAJE_503 = 'No se pudieron cargar las ventas. Inténtalo de nuevo en un momento.';

let dejarAvisos: () => void;

beforeEach(() => {
  fetchDoble.mockReset();
  globalThis.fetch = fetchDoble as unknown as typeof fetch;
  dejarAvisos = callarAvisoDeMovimiento();
  // Con el movimiento reducido las cifras llegan enteras y las pruebas no esperan animaciones.
  fingirMovimiento(true);
  window.history.replaceState(null, '', ENDPOINT);
});

afterEach(() => {
  dejarAvisos();
  window.history.replaceState(null, '', '/');
});

function dibujar(props: Partial<GraficaVentasProps> = {}) {
  return render(<GraficaVentas endpoint={ENDPOINT} diasInicial={7} {...props} />);
}

async function abrir(props: Partial<GraficaVentasProps> = {}) {
  servirPeriodos({ 7: VENTAS_7, 30: VENTAS_30 });
  const resultado = dibujar(props);
  await screen.findByRole('list', { name: 'Ranking de cortes' });
  return resultado;
}

const ranking = () => within(screen.getByRole('list', { name: 'Ranking de cortes' }));
const tarjetas = () => ranking().getAllByRole('listitem');
const nombreDe = (tarjeta: HTMLElement) => within(tarjeta).getByRole('heading', { level: 4 }).textContent;
const nombres = () => tarjetas().map(nombreDe);
const articulo = (nombre: string) => screen.getByRole('article', { name: nombre });
const opcion = (nombre: string) => screen.getByRole('radio', { name: nombre });

/** La cifra de una tarjeta de estadística: el `dd` que sigue a su `dt`. */
function cifra(etiqueta: string): string {
  const termino = screen.getByText(etiqueta, { selector: 'dt' });
  return termino.nextElementSibling?.textContent ?? '';
}

function celdas(fila: Element): string[] {
  return Array.from(fila.children).map((celda) => celda.textContent ?? '');
}

describe('la petición', () => {
  test('pide los datos con el mismo GET de Ajax que usa la página, con el periodo en la dirección', async () => {
    await abrir();

    expect(fetchDoble).toHaveBeenCalledTimes(1);
    const [entrada, opciones] = fetchDoble.mock.calls[0];
    const url = new URL(String(entrada), 'http://localhost');
    expect(url.pathname).toBe(ENDPOINT);
    expect(url.searchParams.get('dias')).toBe('7');
    expect(opciones?.headers).toEqual(
      expect.objectContaining({ 'X-Requested-With': 'XMLHttpRequest', Accept: 'application/json' })
    );
    expect(opciones?.credentials).toBe('same-origin');
  });

  test('mientras espera la respuesta dice que está cargando y marca la región como ocupada', async () => {
    const espera = pendiente<Response>();
    fetchDoble.mockReturnValue(espera.promesa);

    const { container } = dibujar();

    expect(screen.getByRole('status')).toHaveTextContent('Cargando las ventas');
    expect(container.querySelector('[aria-busy]')).toHaveAttribute('aria-busy', 'true');
    expect(screen.queryByRole('list', { name: 'Ranking de cortes' })).not.toBeInTheDocument();

    espera.resolver(respuestaJson(VENTAS_7));
    await screen.findByRole('list', { name: 'Ranking de cortes' });
    expect(container.querySelector('[aria-busy]')).toHaveAttribute('aria-busy', 'false');
  });
});

describe('las tarjetas de estadísticas', () => {
  test('enseñan los totales que sumó el servidor, escritos como la tabla', async () => {
    await abrir();

    expect(cifra('Kilos vendidos')).toBe('8.800 kg');
    expect(cifra('Ingresos')).toBe('$1,990.00');
    expect(cifra('Pedidos')).toBe('5');
    expect(cifra('Corte líder')).toBe('Bistec');
  });

  test('las piezas de los cortes que se venden por pieza van aparte de los kilos', async () => {
    await abrir();

    expect(screen.getByText('y 2 piezas')).toBeInTheDocument();
  });

  test('el corte líder dice cuánto dejó y qué parte de los ingresos es', async () => {
    await abrir();

    const lider = within(screen.getByText('Corte líder', { selector: 'dt' }).parentElement as HTMLElement);
    expect(lider.getByText('$860.00 · 43.2 % de los ingresos')).toBeInTheDocument();
  });

  test('los pedidos del total se cuentan una vez: no son la suma de la columna de la tabla', async () => {
    await abrir();

    const columna = within(screen.getByRole('table')).getAllByRole('row').slice(1, -1).map((fila) => Number(celdas(fila)[3]));
    expect(columna.reduce((suma, pedidos) => suma + pedidos, 0)).toBe(7);
    expect(cifra('Pedidos')).toBe('5');
  });

  test('nombran el periodo que cubren, con las dos fechas', async () => {
    await abrir();

    expect(screen.getByText('07/12/2026')).toHaveAttribute('datetime', '2026-12-07');
    expect(screen.getByText('13/12/2026')).toHaveAttribute('datetime', '2026-12-13');
  });

  test('las tres con serie por día dibujan su minigráfica y el corte líder no', async () => {
    await abrir();

    const dibujos = screen.getAllByRole('img').map((dibujo) => dibujo.getAttribute('aria-label'));
    expect(dibujos).toEqual([
      'Kilos vendidos por día, del 07/12/2026 al 13/12/2026',
      'Ingresos por día, del 07/12/2026 al 13/12/2026',
      'Pedidos por día, del 07/12/2026 al 13/12/2026'
    ]);
  });

  test('una serie sin ventas no dibuja minigráfica: no hay línea que enseñar', async () => {
    servirPeriodos({ 7: VENTAS_SOLO_PIEZAS });
    dibujar();
    await screen.findByRole('list', { name: 'Ranking de cortes' });

    const dibujos = screen.getAllByRole('img').map((dibujo) => dibujo.getAttribute('aria-label') ?? '');
    expect(dibujos.some((nombre) => nombre.startsWith('Kilos'))).toBe(false);
    expect(dibujos.some((nombre) => nombre.startsWith('Ingresos'))).toBe(true);
  });
});

describe('el ranking', () => {
  test('abre por ingresos, del que más dejó al que menos, con el valor de cada uno', async () => {
    await abrir();

    expect(nombres()).toEqual(['Bistec', 'Molida', 'Camiseta']);
    expect(within(articulo('Bistec')).getByText('$860.00')).toBeInTheDocument();
    expect(within(articulo('Molida')).getByText('$630.00')).toBeInTheDocument();
    expect(within(articulo('Camiseta')).getByText('$500.00')).toBeInTheDocument();
    expect(opcion('Ingresos')).toBeChecked();
    expect(opcion('Más vendidos')).toBeChecked();
  });

  test('por kilos solo entran los cortes que se venden por kilo y lo dice', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(opcion('Kilos'));

    expect(nombres()).toEqual(['Molida', 'Bistec']);
    expect(within(articulo('Molida')).getByText('4.500 kg')).toBeInTheDocument();
    expect(screen.getByText(/Los cortes que se venden por pieza \(1\) no tienen kilos/)).toBeInTheDocument();
  });

  test('por piezas solo entran los cortes que se venden por pieza', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(opcion('Piezas'));

    expect(nombres()).toEqual(['Camiseta']);
    expect(within(articulo('Camiseta')).getByText('2 piezas')).toBeInTheDocument();
  });

  test('por pedidos el empate se desempata por nombre y el valor va en singular o plural', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(opcion('Pedidos'));

    expect(nombres()).toEqual(['Bistec', 'Molida', 'Camiseta']);
    expect(within(articulo('Bistec')).getByText('3 pedidos')).toBeInTheDocument();
    expect(within(articulo('Camiseta')).getByText('1 pedido')).toBeInTheDocument();
  });

  test('menos vendidos pone primero al que menos dejó', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(opcion('Menos vendidos'));

    expect(nombres()).toEqual(['Camiseta', 'Molida', 'Bistec']);
    await user.click(opcion('Más vendidos'));
    expect(nombres()).toEqual(['Bistec', 'Molida', 'Camiseta']);
  });

  test('la barra de cada corte mide contra el primero, con cualquier orden', async () => {
    const user = userEvent.setup();
    await abrir();

    const fraccion = (nombre: string) => Number(articulo(nombre).getAttribute('data-fraccion'));
    expect(fraccion('Bistec')).toBe(1);
    expect(fraccion('Molida')).toBeCloseTo(630 / 860, 3);

    await user.click(opcion('Menos vendidos'));
    expect(fraccion('Bistec')).toBe(1);
    expect(fraccion('Camiseta')).toBeCloseTo(500 / 860, 3);
  });

  test('con más de nueve cortes enseña nueve y un botón que abre el resto', async () => {
    const user = userEvent.setup();
    servirPeriodos({ 7: VENTAS_12_CORTES });
    dibujar();
    await screen.findByRole('list', { name: 'Ranking de cortes' });

    expect(tarjetas()).toHaveLength(9);
    const boton = screen.getByRole('button', { name: 'Ver los 12 cortes' });
    expect(boton).toHaveAttribute('aria-expanded', 'false');

    await user.click(boton);

    expect(tarjetas()).toHaveLength(12);
    expect(screen.getByRole('button', { name: 'Ver solo los 9 primeros' })).toHaveAttribute('aria-expanded', 'true');
  });

  test('una medida que ningún corte tiene lo dice en lugar de dejar la lista vacía sin explicación', async () => {
    const user = userEvent.setup();
    servirPeriodos({ 7: VENTAS_SOLO_PIEZAS });
    dibujar();
    await screen.findByRole('list', { name: 'Ranking de cortes' });

    await user.click(opcion('Kilos'));

    expect(screen.queryByRole('list', { name: 'Ranking de cortes' })).not.toBeInTheDocument();
    expect(screen.getByText('En este periodo ningún corte se vendió por kilo.')).toBeInTheDocument();
  });
});

describe('el detalle de un corte', () => {
  test('al pasar el cursor enseña su parte del total, y la quita al salir', async () => {
    const user = userEvent.setup();
    await abrir();
    const bistec = articulo('Bistec');
    expect(bistec).toHaveAttribute('data-activo', 'false');

    await user.hover(bistec);
    expect(bistec).toHaveAttribute('data-activo', 'true');

    await user.unhover(bistec);
    expect(bistec).toHaveAttribute('data-activo', 'false');
  });

  test('al enfocarlo con el teclado enseña lo mismo, y lo lee un lector de pantalla', async () => {
    await abrir();
    const bistec = articulo('Bistec');

    act(() => bistec.focus());
    expect(bistec).toHaveAttribute('data-activo', 'true');

    expect(bistec).toHaveAccessibleDescription('43.2 % de los ingresos del periodo');
    act(() => bistec.blur());
    expect(bistec).toHaveAttribute('data-activo', 'false');
  });

  test('la parte del total es la de la medida que se está viendo', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(opcion('Kilos'));
    expect(articulo('Bistec')).toHaveAccessibleDescription('48.9 % de los kilos del periodo');

    await user.click(opcion('Pedidos'));
    expect(articulo('Bistec')).toHaveAccessibleDescription('60.0 % de los pedidos del periodo');

    await user.click(opcion('Piezas'));
    expect(articulo('Camiseta')).toHaveAccessibleDescription('100.0 % de las piezas del periodo');
  });

  test('con el teclado se llega a cada tarjeta, después de los controles', async () => {
    const user = userEvent.setup();
    await abrir();

    // Un alto por grupo de opciones (periodo, medida, orden) y después una tarjeta por alto.
    for (let alto = 0; alto < 4; alto += 1) await user.tab();
    expect(document.activeElement).toBe(articulo('Bistec'));
    await user.tab();
    expect(document.activeElement).toBe(articulo('Molida'));
    await user.tab();
    expect(document.activeElement).toBe(articulo('Camiseta'));
  });
});

describe('el anuncio para lectores de pantalla', () => {
  test('hay una sola región viva y dice el resultado de cada cambio, no cada tarjeta que se movió', async () => {
    const user = userEvent.setup();
    await abrir();

    expect(screen.getAllByRole('status')).toHaveLength(1);
    expect(screen.getByRole('status')).toHaveTextContent('Ventas de los últimos 7 días: 3 cortes.');

    await user.click(opcion('Kilos'));
    expect(screen.getByRole('status')).toHaveTextContent('Ranking por kilos, de más a menos vendido: 2 cortes.');

    await user.click(opcion('Menos vendidos'));
    expect(screen.getByRole('status')).toHaveTextContent('Ranking por kilos, de menos a más vendido: 2 cortes.');
    expect(screen.getAllByRole('status')).toHaveLength(1);
  });

  test('el foco se queda en el control que se tocó', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(opcion('Kilos'));

    expect(document.activeElement).toBe(opcion('Kilos'));
  });
});

describe('el periodo', () => {
  test('al elegir treinta días pide los treinta, enseña sus números y deja la dirección con el periodo', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(opcion('Últimos 30 días'));

    await waitFor(() => expect(cifra('Pedidos')).toBe('6'));
    expect(new URL(String(fetchDoble.mock.calls[1][0]), 'http://localhost').searchParams.get('dias')).toBe('30');
    expect(screen.getByText('14/11/2026')).toBeInTheDocument();
    expect(cifra('Ingresos')).toBe('$2,240.00');
    expect(opcion('Últimos 30 días')).toBeChecked();
    expect(window.location.search).toBe('?dias=30');
    expect(screen.getByRole('status')).toHaveTextContent('Ventas de los últimos 30 días: 3 cortes.');
  });

  test('mientras llegan los otros días sigue enseñando los que ya tenía', async () => {
    const user = userEvent.setup();
    await abrir();
    const espera = pendiente<Response>();
    fetchDoble.mockReturnValue(espera.promesa);

    await user.click(opcion('Últimos 30 días'));

    expect(cifra('Pedidos')).toBe('5');
    expect(screen.getByRole('status')).toHaveTextContent('Cargando las ventas');
    espera.resolver(respuestaJson(VENTAS_30));
    await waitFor(() => expect(cifra('Pedidos')).toBe('6'));
  });

  test('si llegan en desorden gana la última que se pidió', async () => {
    const user = userEvent.setup();
    await abrir();
    const lenta = pendiente<Response>();
    const rapida = pendiente<Response>();
    fetchDoble.mockReset();
    fetchDoble.mockReturnValueOnce(lenta.promesa).mockReturnValueOnce(rapida.promesa);

    await user.click(opcion('Últimos 30 días'));
    await user.click(opcion('Últimos 7 días'));
    rapida.resolver(respuestaJson(VENTAS_7));
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Ventas de los últimos 7 días'));
    // Lo que sigue a una respuesta son solo microtareas: un turno del reloj basta para que ya hayan
    // pasado, y `act` deja pintado en la pantalla lo que la isla hubiera pintado.
    await act(async () => {
      lenta.resolver(respuestaJson(VENTAS_30));
      await new Promise((resolver) => setTimeout(resolver, 0));
    });

    expect(cifra('Pedidos')).toBe('5');
    expect(opcion('Últimos 7 días')).toBeChecked();
  });

  test('ofrece los periodos que le dice el servidor y, sin que le diga nada, los de siempre', async () => {
    servirPeriodos({ 7: VENTAS_7 });
    const { unmount } = dibujar({ periodos: [7, 30, 90] });
    await screen.findByRole('list', { name: 'Ranking de cortes' });
    expect(screen.getAllByRole('radio', { name: /^Últimos \d+ días$/ }).map((ficha) => ficha.getAttribute('value'))).toEqual(['7', '30', '90']);
    unmount();

    servirPeriodos({ 7: VENTAS_7 });
    dibujar();
    await screen.findByRole('list', { name: 'Ranking de cortes' });
    expect(screen.getAllByRole('radio', { name: /^Últimos \d+ días$/ })).toHaveLength(2);
  });

  test('el aviso de un periodo mal escrito en la dirección se enseña hasta que se cambia de periodo', async () => {
    const user = userEvent.setup();
    await abrir({ aviso: 'El periodo debe ser de 7 o 30 días.' });

    expect(screen.getByText('El periodo debe ser de 7 o 30 días. Se muestran los últimos 7 días.')).toBeInTheDocument();

    await user.click(opcion('Últimos 30 días'));
    await waitFor(() => expect(cifra('Pedidos')).toBe('6'));
    expect(screen.queryByText(/El periodo debe ser de 7 o 30 días/)).not.toBeInTheDocument();
  });
});

describe('cuando algo falla', () => {
  test('si la primera carga falla dice qué pasó y reintenta con un botón', async () => {
    const user = userEvent.setup();
    fetchDoble.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    servirPeriodos({ 7: VENTAS_7 });
    dibujar();

    const alerta = await screen.findByRole('alert');
    expect(alerta).toHaveTextContent('No se pudieron cargar las ventas.');
    expect(screen.queryByRole('list', { name: 'Ranking de cortes' })).not.toBeInTheDocument();

    fetchDoble.mockReset();
    servirPeriodos({ 7: VENTAS_7 });
    await user.click(within(alerta).getByRole('button', { name: 'Reintentar' }));

    await screen.findByRole('list', { name: 'Ranking de cortes' });
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(fetchDoble).toHaveBeenCalledTimes(1);
  });

  test('el mensaje de un 503 es el que mandó el servidor y no una razón técnica', async () => {
    fetchDoble.mockResolvedValue(respuestaJson({ error: MENSAJE_503 }, { status: 503 }));
    dibujar();

    expect(await screen.findByRole('alert')).toHaveTextContent(MENSAJE_503);
  });

  test('una respuesta que no es JSON, como la página de acceso tras acabar la sesión, es un error', async () => {
    fetchDoble.mockResolvedValue(respuestaJson('<html></html>', { tipo: 'text/html; charset=utf-8' }));
    dibujar();

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudieron cargar las ventas.');
  });

  test('una respuesta con otra forma se rechaza y no pinta números inventados', async () => {
    fetchDoble.mockResolvedValue(respuestaJson({ dias: 7, desde: '2026-12-07', hasta: '2026-12-13', cortes: 'nada' }));
    dibujar();

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(screen.queryByRole('list', { name: 'Ranking de cortes' })).not.toBeInTheDocument();
  });

  test('si falla el cambio de periodo se queda con el anterior, lo dice y deja reintentar', async () => {
    const user = userEvent.setup();
    await abrir();
    fetchDoble.mockReset();
    fetchDoble.mockRejectedValueOnce(new TypeError('Failed to fetch'));

    await user.click(opcion('Últimos 30 días'));

    const alerta = await screen.findByRole('alert');
    expect(alerta).toHaveTextContent('No se pudieron cargar los últimos 30 días. Se sigue mostrando el periodo anterior.');
    expect(cifra('Pedidos')).toBe('5');
    expect(opcion('Últimos 7 días')).toBeChecked();

    servirPeriodos({ 30: VENTAS_30 });
    await user.click(within(alerta).getByRole('button', { name: 'Reintentar' }));
    await waitFor(() => expect(cifra('Pedidos')).toBe('6'));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  test('un periodo sin ventas lo dice, no dibuja tarjetas y deja elegir el otro periodo', async () => {
    servirPeriodos({ 7: VENTAS_VACIAS });
    dibujar();

    expect(await screen.findByText('Aún no hay ventas en este periodo.')).toBeInTheDocument();
    expect(screen.queryByRole('list', { name: 'Ranking de cortes' })).not.toBeInTheDocument();
    expect(screen.queryByText('Corte líder', { selector: 'dt' })).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(opcion('Últimos 30 días')).toBeEnabled();
  });
});

describe('la tabla con los mismos números', () => {
  test('lleva un renglón por corte, escrito como el del servidor, y el total al final', async () => {
    await abrir();

    const filas = within(screen.getByRole('table')).getAllByRole('row');
    expect(filas.slice(1).map(celdas)).toEqual([
      ['Bistec', '4.300 kg', '$860.00', '3'],
      ['Molida', '4.500 kg', '$630.00', '3'],
      ['Camiseta', '2 piezas', '$500.00', '1'],
      ['Total', '8.800 kg y 2 piezas', '$1,990.00', '5']
    ]);
  });

  test('lo que dicen las tarjetas y lo que dice la tabla es lo mismo, corte por corte y en total', async () => {
    await abrir();

    const filas = within(screen.getByRole('table')).getAllByRole('row').slice(1, -1).map(celdas);
    for (const [nombre, , ingresos] of filas) {
      expect(within(articulo(nombre)).getByText(ingresos)).toBeInTheDocument();
    }
    const total = celdas(within(screen.getByRole('table')).getAllByRole('row').slice(-1)[0]);
    expect(cifra('Ingresos')).toBe(total[2]);
    expect(cifra('Pedidos')).toBe(total[3]);
    expect(`${cifra('Kilos vendidos')} y 2 piezas`).toBe(total[1]);
  });

  test('cambia con el periodo', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(opcion('Últimos 30 días'));

    await waitFor(() => {
      const filas = within(screen.getByRole('table')).getAllByRole('row').slice(1).map(celdas);
      expect(filas.map((fila) => fila[0])).toEqual(['Bistec', 'Camiseta', 'Molida', 'Total']);
      expect(filas[3]).toEqual(['Total', '8.800 kg y 3 piezas', '$2,240.00', '6']);
    });
  });
});

describe('el movimiento', () => {
  const raiz = () => document.querySelector('[data-movimiento]');

  test('si la persona pidió menos movimiento la isla lo respeta y las cifras llegan enteras', async () => {
    fingirMovimiento(true);
    await abrir();

    expect(raiz()).toHaveAttribute('data-movimiento', 'reducido');
    expect(cifra('Ingresos')).toBe('$1,990.00');
  });

  test('si no lo pidió la isla se anima, y las cifras terminan en el texto exacto del servidor', async () => {
    fingirMovimiento(false);
    servirPeriodos({ 7: VENTAS_7 });
    dibujar();
    await screen.findByRole('list', { name: 'Ranking de cortes' });

    expect(raiz()).toHaveAttribute('data-movimiento', 'completo');
    // La cuenta arranca lejos del final: la cifra no llega de golpe.
    expect(cifra('Ingresos')).not.toBe('$1,990.00');
    await waitFor(() => expect(cifra('Ingresos')).toBe('$1,990.00'), { timeout: 3000 });
    await waitFor(() => expect(cifra('Kilos vendidos')).toBe('8.800 kg'), { timeout: 3000 });
  });
});

describe('el aviso a quien la monta', () => {
  test('dice que ya tiene los datos en pantalla para que la página del servidor se esconda', async () => {
    const alEstado = jest.fn<(listo: boolean) => void>();
    await abrir({ alEstado });

    expect(alEstado).toHaveBeenLastCalledWith(true);
  });

  test('dice que no los tiene si la primera carga falla, para que la página del servidor se quede', async () => {
    const alEstado = jest.fn<(listo: boolean) => void>();
    fetchDoble.mockRejectedValue(new TypeError('Failed to fetch'));
    dibujar({ alEstado });

    await screen.findByRole('alert');
    expect(alEstado).not.toHaveBeenCalledWith(true);
  });
});
