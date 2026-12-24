/**
 * El tablero de ventas: la petición, las tarjetas que eligen la medida, la lista de cortes, la
 * temporalidad, los fallos y la tabla. Las piezas dibujadas (barras, mosaico, media luna) van en
 * `tablero.test.tsx`.
 *
 * Se prueba por su interfaz pública, la que ve quien usa el panel: lo que escribe en la pantalla,
 * lo que contesta cuando se toca un control y lo que anuncia a un lector de pantalla. El único
 * doble es `fetch`, la frontera con el servidor; las respuestas son las que `test_grafica.py`
 * calcula a mano, así que las cifras de aquí y las de la tabla del servidor son las mismas.
 */
import { describe, expect, jest, test } from '@jest/globals';
import '@testing-library/jest-dom/jest-globals';
import { act, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { Estado } from '../GraficaVentas';
import {
  VENTAS_12_CORTES,
  VENTAS_7,
  VENTAS_8_SEMANAS,
  VENTAS_DE_ANTES,
  VENTAS_HORA,
  VENTAS_MES,
  VENTAS_SOLO_PIEZAS,
  VENTAS_VACIAS,
  fetchDoble,
  fingirMovimiento,
  pendiente,
  respuestaJson,
  servirTableros
} from './datosDeEjemplo';
import {
  ENDPOINT,
  abrir,
  barras,
  celdas,
  cifra,
  dibujar,
  esperarTablero,
  medida,
  nombres,
  opcion,
  parteDe,
  prepararTablero,
  renglon,
  renglones,
  tarjeta
} from './tablero';

const MENSAJE_503 = 'No se pudieron cargar las ventas. Inténtalo de nuevo en un momento.';

prepararTablero();

/** Lo que se le ha pedido al servidor, en orden: «?por=dia&hasta=2026-12-06». */
const pedidas = () => fetchDoble.mock.calls.map(([entrada]) => new URL(String(entrada), 'http://localhost').search);
const lista = () => screen.queryByRole('list', { name: 'Todos los cortes' });
const filasDeLaTabla = () => within(screen.getByRole('table')).getAllByRole('row');

describe('la petición', () => {
  test('pide los datos con el mismo GET de Ajax que usa la página, con la temporalidad en la dirección', async () => {
    await abrir();

    expect(fetchDoble).toHaveBeenCalledTimes(1);
    const [entrada, opciones] = fetchDoble.mock.calls[0];
    const url = new URL(String(entrada), 'http://localhost');
    expect(url.pathname).toBe(ENDPOINT);
    expect(Object.fromEntries(url.searchParams)).toEqual({ por: 'dia' });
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
    // La espera la dibuja la página: la isla no enseña controles que todavía no mueven nada.
    expect(screen.queryByRole('radio')).not.toBeInTheDocument();
    expect(lista()).not.toBeInTheDocument();

    espera.resolver(respuestaJson(VENTAS_7));
    await esperarTablero();
    expect(container.querySelector('[aria-busy]')).toHaveAttribute('aria-busy', 'false');
  });
});

describe('las tarjetas de estadísticas', () => {
  test('enseñan los totales que sumó el servidor, escritos como la tabla', async () => {
    await abrir();

    expect(cifra('Ingresos')).toBe('$1,990.00');
    expect(cifra('Kilos')).toBe('8.8 kg');
    expect(cifra('Pedidos')).toBe('5');
    expect(cifra('Piezas')).toBe('2');
  });

  test('cada una dice con palabras cuánto cambió contra lo de antes', async () => {
    const user = userEvent.setup();
    await abrir();
    expect(tarjeta('Ingresos')).toHaveTextContent('subió696 %contra los 7 días de antes');
    expect(tarjeta('Piezas')).toHaveTextContent('subió100 %contra los 7 días de antes');

    await user.click(opcion('Mes'));

    await waitFor(() => expect(tarjeta('Kilos')).toHaveTextContent('bajó82 %contra los 12 meses de antes'));
    expect(tarjeta('Ingresos')).toHaveTextContent('bajó68 %contra los 12 meses de antes');
  });

  test('si antes no hubo nada con qué comparar lo dice, en lugar de inventar un porcentaje', async () => {
    await abrir();

    expect(tarjeta('Kilos')).toHaveTextContent('Sin ventas los 7 días de antes');
    expect(tarjeta('Kilos')).not.toHaveTextContent('%');
  });

  test('una medida que no cambió lo dice sin flecha de subida ni de bajada', async () => {
    await abrir({}, { dia: { ...VENTAS_7, cambio: { ...VENTAS_7.cambio, pedidos: '0' } } });

    expect(tarjeta('Pedidos')).toHaveTextContent('sin cambio,0 %contra los 7 días de antes');
    expect(tarjeta('Pedidos')).not.toHaveTextContent(/[↑↓]/);
  });

  test('los pedidos del total se cuentan una vez: no son la suma de la columna de la tabla', async () => {
    await abrir();

    const columna = filasDeLaTabla().slice(1, -1).map((fila) => Number(celdas(fila)[3]));
    expect(columna.reduce((suma, pedidos) => suma + pedidos, 0)).toBe(7);
    expect(cifra('Pedidos')).toBe('5');
  });

  test('el tablero dice de qué día a qué día va', async () => {
    await abrir();

    expect(screen.getByText('7 al 13 dic 2026')).toBeInTheDocument();
  });

  test('elegir una cambia la medida de todo el tablero, y solo una está elegida', async () => {
    const user = userEvent.setup();
    await abrir();
    expect(medida('Ingresos')).toBeChecked();

    await user.click(medida('Kilos'));

    expect(medida('Kilos')).toBeChecked();
    expect(medida('Ingresos')).not.toBeChecked();
    expect(screen.getByRole('region', { name: 'Kilos por día' })).toBeInTheDocument();
    expect(nombres()).toEqual(['Molida', 'Bistec']);
  });
});

describe('la lista de cortes', () => {
  test('abre por ingresos, del que más dejó al que menos, con el valor de cada uno', async () => {
    await abrir();

    expect(nombres()).toEqual(['Bistec', 'Molida', 'Camiseta']);
    expect(within(renglon('Bistec')).getByText('$860.00')).toBeInTheDocument();
    expect(within(renglon('Molida')).getByText('$630.00')).toBeInTheDocument();
    expect(within(renglon('Camiseta')).getByText('$500.00')).toBeInTheDocument();
    expect(opcion('Más vendidos')).toBeChecked();
  });

  test('cada corte lleva a su página y dice lo vendido, sus pedidos y su parte del total', async () => {
    await abrir();

    expect(within(renglon('Bistec')).getByRole('link')).toHaveAttribute('href', '/panel/productos/1/');
    expect(within(renglon('Bistec')).getByText('4.3 kg · 3 pedidos · 43.2 %')).toBeInTheDocument();
    expect(within(renglon('Camiseta')).getByText('2 piezas · 1 pedido · 25.1 %')).toBeInTheDocument();
  });

  test('el detalle no repite la medida que ya se lee en grande', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(medida('Kilos'));
    expect(within(renglon('Bistec')).getByText('3 pedidos · 48.9 %')).toBeInTheDocument();

    await user.click(medida('Pedidos'));
    expect(within(renglon('Bistec')).getByText('4.3 kg · 60.0 %')).toBeInTheDocument();
  });

  test('por kilos solo entran los cortes que se venden por kilo y lo dice', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(medida('Kilos'));

    expect(nombres()).toEqual(['Molida', 'Bistec']);
    expect(within(renglon('Molida')).getByText('4.5 kg')).toBeInTheDocument();
    expect(screen.getByText(/Los cortes que se venden por pieza \(1\) no tienen kilos/)).toBeInTheDocument();
  });

  test('por piezas solo entran los cortes que se venden por pieza', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(medida('Piezas'));

    expect(nombres()).toEqual(['Camiseta']);
    expect(within(renglon('Camiseta')).getByText('2')).toBeInTheDocument();
  });

  test('por pedidos el empate se desempata por nombre', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(medida('Pedidos'));

    expect(nombres()).toEqual(['Bistec', 'Molida', 'Camiseta']);
    expect(within(renglon('Bistec')).getByText('3')).toBeInTheDocument();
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

    expect(parteDe(renglon('Bistec'))).toBe(1);
    expect(parteDe(renglon('Molida'))).toBeCloseTo(630 / 860, 3);

    await user.click(opcion('Menos vendidos'));
    expect(parteDe(renglon('Bistec'))).toBe(1);
    expect(parteDe(renglon('Camiseta'))).toBeCloseTo(500 / 860, 3);
  });

  test('con más de ocho cortes enseña ocho y un botón que abre el resto', async () => {
    const user = userEvent.setup();
    await abrir({}, { dia: VENTAS_12_CORTES });

    expect(renglones()).toHaveLength(8);
    const boton = screen.getByRole('button', { name: 'Ver los 12 cortes' });
    expect(boton).toHaveAttribute('aria-expanded', 'false');

    await user.click(boton);

    expect(renglones()).toHaveLength(12);
    expect(screen.getByRole('button', { name: 'Ver solo los 8 primeros' })).toHaveAttribute('aria-expanded', 'true');
  });

  test('una medida que ningún corte tiene lo dice en lugar de dejar el tablero vacío sin explicación', async () => {
    const user = userEvent.setup();
    await abrir({}, { dia: VENTAS_SOLO_PIEZAS });

    await user.click(medida('Kilos'));

    expect(lista()).not.toBeInTheDocument();
    expect(screen.queryByRole('region', { name: /por día$/ })).not.toBeInTheDocument();
    expect(screen.getByText('En este periodo ningún corte se vendió por kilo.')).toBeInTheDocument();
  });

  test('con el teclado se llega a cada cosa en el orden en que se ve', async () => {
    const user = userEvent.setup();
    await abrir();
    const paradas = [
      screen.getByRole('button', { name: 'Ver los 7 días de antes' }),
      screen.getByRole('button', { name: 'Ver los 7 días de después' }),
      opcion('Día'),
      medida('Ingresos'),
      barras()[6],
      screen.getByRole('link', { name: 'Ver Bistec' })
    ];

    for (const parada of paradas) {
      await user.tab();
      expect(parada).toHaveFocus();
    }
  });
});

describe('el anuncio para lectores de pantalla', () => {
  test('hay una sola región viva y dice el resultado de cada cambio, no cada pieza que se movió', async () => {
    const user = userEvent.setup();
    await abrir();

    expect(screen.getAllByRole('status')).toHaveLength(1);
    expect(screen.getByRole('status')).toHaveTextContent('Ventas por día, 7 al 13 dic 2026: 3 cortes.');

    await user.click(medida('Kilos'));
    expect(screen.getByRole('status')).toHaveTextContent('Cortes por kilos, de más a menos vendido: 2 cortes.');

    await user.click(opcion('Menos vendidos'));
    expect(screen.getByRole('status')).toHaveTextContent('Cortes por kilos, de menos a más vendido: 2 cortes.');
    expect(screen.getAllByRole('status')).toHaveLength(1);
  });

  test('el foco se queda en el control que se tocó', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(medida('Kilos'));

    expect(medida('Kilos')).toHaveFocus();
  });
});

describe('la temporalidad', () => {
  test('al elegir el mes pide los doce meses, enseña sus números y lo deja en la dirección', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(opcion('Mes'));

    await waitFor(() => expect(cifra('Pedidos')).toBe('6'));
    expect(pedidas()).toEqual(['?por=dia', '?por=mes']);
    expect(screen.getByText('ene a dic 2026')).toBeInTheDocument();
    expect(cifra('Ingresos')).toBe('$2,240.00');
    expect(opcion('Mes')).toBeChecked();
    expect(window.location.search).toBe('?por=mes');
    expect(screen.getByRole('status')).toHaveTextContent('Ventas por mes, ene a dic 2026: 3 cortes.');
  });

  test('mientras llegan las otras ventas sigue enseñando las que ya tenía', async () => {
    const user = userEvent.setup();
    await abrir();
    const espera = pendiente<Response>();
    fetchDoble.mockReturnValue(espera.promesa);

    await user.click(opcion('Mes'));

    expect(cifra('Pedidos')).toBe('5');
    expect(screen.getByRole('status')).toHaveTextContent('Cargando las ventas');
    espera.resolver(respuestaJson(VENTAS_MES));
    await waitFor(() => expect(cifra('Pedidos')).toBe('6'));
  });

  test('si llegan en desorden gana la última que se pidió', async () => {
    const user = userEvent.setup();
    await abrir();
    const lenta = pendiente<Response>();
    const rapida = pendiente<Response>();
    fetchDoble.mockReset();
    fetchDoble.mockReturnValueOnce(lenta.promesa).mockReturnValueOnce(rapida.promesa);

    await user.click(opcion('Mes'));
    await user.click(opcion('Día'));
    rapida.resolver(respuestaJson(VENTAS_7));
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Ventas por día'));
    // Lo que sigue a una respuesta son solo microtareas: un turno del reloj basta para que ya hayan
    // pasado, y `act` deja pintado en la pantalla lo que la isla hubiera pintado.
    await act(async () => {
      lenta.resolver(respuestaJson(VENTAS_MES));
      await new Promise((resolver) => setTimeout(resolver, 0));
    });

    expect(cifra('Pedidos')).toBe('5');
    expect(opcion('Día')).toBeChecked();
  });

  test('ofrece las que le dice el servidor y, sin que le diga nada, las seis', async () => {
    const fichas = () => within(screen.getByRole('group', { name: 'Cada barra es' })).getAllByRole('radio');
    const { unmount } = await abrir({ temporalidades: ['dia', 'anio'] });
    expect(fichas().map((ficha) => ficha.getAttribute('value'))).toEqual(['dia', 'anio']);
    unmount();

    await abrir();
    expect(fichas().map((ficha) => ficha.closest('label')?.textContent)).toEqual(['Hora', 'Día', 'Semana', 'Mes', '6 meses', 'Año']);
  });

  test('el aviso de una dirección mal escrita se enseña hasta que se elige otra cosa', async () => {
    const user = userEvent.setup();
    await abrir({ aviso: 'Esa fecha no existe.' });

    expect(screen.getByText('Esa fecha no existe. Se muestran los últimos 7 días.')).toBeInTheDocument();

    await user.click(opcion('Mes'));
    await waitFor(() => expect(cifra('Pedidos')).toBe('6'));
    expect(screen.queryByText(/Esa fecha no existe/)).not.toBeInTheDocument();
  });
});

describe('las flechas del tiempo', () => {
  const flecha = (nombre: string) => screen.getByRole('button', { name: nombre });
  const DOS_SEMANAS = { dia: VENTAS_7, 'dia@2026-12-06': VENTAS_DE_ANTES, 'dia@2026-12-13': VENTAS_7 };

  test('la de antes trae los siete días anteriores y deja el día en la dirección; la de después regresa', async () => {
    const user = userEvent.setup();
    await abrir({}, DOS_SEMANAS);

    await user.click(flecha('Ver los 7 días de antes'));
    expect(await screen.findByText('30 nov al 6 dic 2026')).toBeInTheDocument();
    expect(cifra('Ingresos')).toBe('$250.00');
    expect(window.location.search).toBe('?por=dia&hasta=2026-12-06');

    await user.click(flecha('Ver los 7 días de después'));
    expect(await screen.findByText('7 al 13 dic 2026')).toBeInTheDocument();
    expect(pedidas()).toEqual(['?por=dia', '?por=dia&hasta=2026-12-06', '?por=dia&hasta=2026-12-13']);
    // Ya es el tablero de hoy: la dirección no se queda con una fecha que mañana sería de ayer.
    expect(window.location.search).toBe('?por=dia');
  });

  test('donde no hay más la flecha se apaga sin perder el foco, y no pide nada', async () => {
    const user = userEvent.setup();
    await abrir({}, DOS_SEMANAS);
    expect(flecha('Ver los 7 días de después')).toHaveAttribute('aria-disabled', 'true');
    await user.click(flecha('Ver los 7 días de después'));
    expect(fetchDoble).toHaveBeenCalledTimes(1);

    await user.click(flecha('Ver los 7 días de antes'));
    await screen.findByText('30 nov al 6 dic 2026');

    expect(flecha('Ver los 7 días de antes')).toHaveAttribute('aria-disabled', 'true');
    expect(flecha('Ver los 7 días de antes')).toHaveFocus();
  });

  test('«Hoy» regresa de un solo toque, y solo aparece cuando se mira otro tiempo', async () => {
    const user = userEvent.setup();
    await abrir({}, DOS_SEMANAS);
    expect(screen.queryByRole('button', { name: 'Hoy' })).not.toBeInTheDocument();

    await user.click(flecha('Ver los 7 días de antes'));
    await user.click(await screen.findByRole('button', { name: 'Hoy' }));

    expect(await screen.findByText('7 al 13 dic 2026')).toBeInTheDocument();
    expect(pedidas().slice(-1)[0]).toBe('?por=dia');
    expect(screen.queryByRole('button', { name: 'Hoy' })).not.toBeInTheDocument();
  });

  test('cambiar de temporalidad se queda en el tiempo que se miraba', async () => {
    const user = userEvent.setup();
    await abrir({}, { ...DOS_SEMANAS, 'semana@2026-12-06': { ...VENTAS_8_SEMANAS, en_curso: null, despues: '2026-12-13' } });
    await user.click(flecha('Ver los 7 días de antes'));
    await screen.findByText('30 nov al 6 dic 2026');

    await user.click(opcion('Semana'));

    await waitFor(() => expect(pedidas().slice(-1)[0]).toBe('?por=semana&hasta=2026-12-06'));
    await waitFor(() => expect(flecha('Ver las 8 semanas de antes')).toBeInTheDocument());
  });

  test('por hora caminan de un día a otro', async () => {
    await abrir({ por: 'hora' }, { hora: VENTAS_HORA });

    expect(flecha('Ver el día anterior')).toHaveAttribute('aria-disabled', 'false');
    expect(flecha('Ver el día siguiente')).toHaveAttribute('aria-disabled', 'true');
  });
});

describe('cuando algo falla', () => {
  test('si la primera carga falla dice qué pasó y reintenta con un botón', async () => {
    const user = userEvent.setup();
    fetchDoble.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    dibujar();

    const alerta = await screen.findByRole('alert');
    expect(alerta).toHaveTextContent('No se pudieron cargar las ventas.');
    expect(lista()).not.toBeInTheDocument();

    fetchDoble.mockReset();
    const espera = pendiente<Response>();
    fetchDoble.mockReturnValue(espera.promesa);
    await user.click(within(alerta).getByRole('button', { name: 'Reintentar' }));
    // Quien pulsó el botón ve que algo pasa: el mismo aviso de la primera carga, ahora escrito.
    expect(screen.getByRole('status')).toHaveTextContent('Cargando las ventas');
    expect(screen.getByRole('status')).not.toHaveClass('sr-only');

    espera.resolver(respuestaJson(VENTAS_7));
    await esperarTablero();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveClass('sr-only');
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
    fetchDoble.mockResolvedValue(respuestaJson({ por: 'dia', desde: '2026-12-07', hasta: '2026-12-13', cortes: 'nada' }));
    dibujar();

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(lista()).not.toBeInTheDocument();
  });

  test('si falla al cambiar de temporalidad se queda con lo que había, lo dice y deja reintentar', async () => {
    const user = userEvent.setup();
    await abrir();
    fetchDoble.mockReset();
    fetchDoble.mockRejectedValueOnce(new TypeError('Failed to fetch'));

    await user.click(opcion('Mes'));

    const alerta = await screen.findByRole('alert');
    expect(alerta).toHaveTextContent('No se pudieron cargar las ventas por mes. Se sigue mostrando lo de antes.');
    expect(cifra('Pedidos')).toBe('5');
    expect(opcion('Día')).toBeChecked();

    servirTableros({ mes: VENTAS_MES });
    await user.click(within(alerta).getByRole('button', { name: 'Reintentar' }));
    await waitFor(() => expect(cifra('Pedidos')).toBe('6'));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  test('un periodo sin ventas lo dice, no dibuja tarjetas y deja elegir otro', async () => {
    servirTableros({ dia: VENTAS_VACIAS });
    dibujar();

    expect(await screen.findByText('Aún no hay ventas en este periodo.')).toBeInTheDocument();
    expect(lista()).not.toBeInTheDocument();
    expect(screen.queryByRole('radio', { name: /^Ingresos/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('region')).not.toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(opcion('Mes')).toBeEnabled();
  });

  test('un día sin ventas se dice con sus palabras: hoy todavía no, y otro día no hubo', async () => {
    const sinVentas = { ...VENTAS_VACIAS, por: 'hora', en_curso: 0, serie: [{ ...VENTAS_VACIAS.serie[0], hora: 8 }] };
    servirTableros({ hora: sinVentas });
    const { unmount } = dibujar({ por: 'hora' });
    expect(await screen.findByText('Hoy todavía no hay ventas.')).toBeInTheDocument();
    unmount();

    servirTableros({ hora: { ...sinVentas, en_curso: null } });
    dibujar({ por: 'hora' });
    expect(await screen.findByText('Ese día no hubo ventas.')).toBeInTheDocument();
  });
});

describe('la tabla con los mismos números', () => {
  test('lleva un renglón por corte, escrito como el del servidor, y el total al final', async () => {
    await abrir();

    expect(filasDeLaTabla().slice(1).map(celdas)).toEqual([
      ['Bistec', '4.300 kg', '$860.00', '3'],
      ['Molida', '4.500 kg', '$630.00', '3'],
      ['Camiseta', '2 piezas', '$500.00', '1'],
      ['Total', '8.800 kg y 2 piezas', '$1,990.00', '5']
    ]);
  });

  test('lo que dice el tablero y lo que dice la tabla es lo mismo, corte por corte y en total', async () => {
    await abrir();

    for (const [nombre, , ingresos] of filasDeLaTabla().slice(1, -1).map(celdas)) {
      expect(within(renglon(nombre)).getByText(ingresos)).toBeInTheDocument();
    }
    const total = celdas(filasDeLaTabla().slice(-1)[0]);
    expect(cifra('Ingresos')).toBe(total[2]);
    expect(cifra('Pedidos')).toBe(total[3]);
    // The table writes the kilos to the gram, so its points line up; the board, as they are said.
    const [kilos, piezas] = total[1].split(' y ');
    expect(parseFloat(cifra('Kilos'))).toBe(parseFloat(kilos));
    expect(kilos).toBe('8.800 kg');
    expect(`${cifra('Piezas')} piezas`).toBe(piezas);
  });

  test('cambia con la temporalidad', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(opcion('Mes'));

    await waitFor(() => {
      const filas = filasDeLaTabla().slice(1).map(celdas);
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
    await abrir();

    expect(raiz()).toHaveAttribute('data-movimiento', 'completo');
    // La cuenta arranca lejos del final: la cifra no llega de golpe.
    expect(cifra('Ingresos')).not.toBe('$1,990.00');
    await waitFor(() => expect(cifra('Ingresos')).toBe('$1,990.00'), { timeout: 3000 });
    await waitFor(() => expect(cifra('Kilos')).toBe('8.8 kg'), { timeout: 3000 });
  });
});

describe('el aviso a quien la monta', () => {
  test('dice que ya tiene los datos en pantalla para que la página del servidor se esconda', async () => {
    const alEstado = jest.fn<(estado: Estado) => void>();
    await abrir({ alEstado });

    expect(alEstado.mock.calls).toEqual([['esperando'], ['listo']]);
  });

  test('dice que no los tiene si la primera carga falla, para que la página del servidor se quede', async () => {
    const alEstado = jest.fn<(estado: Estado) => void>();
    fetchDoble.mockRejectedValue(new TypeError('Failed to fetch'));
    dibujar({ alEstado });

    await screen.findByRole('alert');
    expect(alEstado.mock.calls).toEqual([['esperando'], ['fallo']]);
  });

  test('una vez que hay datos, un cambio de temporalidad que falla no los quita', async () => {
    const user = userEvent.setup();
    const alEstado = jest.fn<(estado: Estado) => void>();
    await abrir({ alEstado });
    fetchDoble.mockRejectedValue(new TypeError('Failed to fetch'));

    await user.click(opcion('Mes'));

    await screen.findByRole('alert');
    expect(alEstado).toHaveBeenLastCalledWith('listo');
  });
});
