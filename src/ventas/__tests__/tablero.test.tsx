/**
 * Las piezas del tablero: las barras de cada temporalidad, el corte que más se vende, la media luna de canales, el
 * mosaico y el resumen del Inicio. Se prueban por lo que enseñan y por cómo contestan al puntero y
 * al teclado; el único doble es `fetch`.
 */
import { describe, expect, jest, test } from '@jest/globals';
import '@testing-library/jest-dom/jest-globals';
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { Ventas } from '../tipos';
import {
  VENTAS_12_CORTES,
  VENTAS_7,
  VENTAS_8_SEMANAS,
  VENTAS_ANIO,
  VENTAS_CON_USO,
  VENTAS_DE_ANTES,
  VENTAS_HORA,
  VENTAS_MES,
  VENTAS_SEMESTRE,
  VENTAS_SOLO_PIEZAS
} from './datosDeEjemplo';
import { ENDPOINT, abrir, barras, medida, opcion, parteDe, pieza, prepararTablero, renglon } from './tablero';

prepararTablero();

const LIDER = 'El que más se vende';
const CANALES = '¿Por dónde te compran?';
const MOSAICO = 'Cuánto pesa cada corte';
const POR_PEDIDO = 'En cuántos pedidos va cada corte';
const HORAS = '¿A qué hora te compran?';
const QUIEN = '¿Quién te compra?';
const LUNES = '$70.00 · 0.5 kg · 1 pedido';
const MARTES = '$60.00 · 0.3 kg · 1 pedido';
const DOMINGO = 'domingo, 13 de diciembre, hasta ahora: $1,140.00 · 3.5 kg y 2 piezas · 2 pedidos';

describe('las barras por día', () => {
  test('hay una por día del periodo, y cada una dice su fecha y todo lo que se vendió', async () => {
    await abrir();

    expect(barras().map((barra) => barra.getAttribute('aria-label'))).toEqual([
      'lunes, 7 de diciembre: $70.00 · 0.5 kg · 1 pedido',
      'martes, 8 de diciembre: $60.00 · 0.3 kg · 1 pedido',
      'miércoles, 9 de diciembre: $0.00 · 0 kg · 0 pedidos',
      'jueves, 10 de diciembre: $720.00 · 4.5 kg · 1 pedido',
      'viernes, 11 de diciembre: $0.00 · 0 kg · 0 pedidos',
      'sábado, 12 de diciembre: $0.00 · 0 kg · 0 pedidos',
      DOMINGO
    ]);
  });

  test('cada barra mide contra el mejor día, y el mejor día se nombra', async () => {
    await abrir();

    expect(barras().map(parteDe)).toEqual([0.061, 0.053, 0, 0.632, 0, 0, 1]);
    expect(pieza('Ingresos por día').getByText('domingo, 13 de diciembre, $1,140.00')).toBeInTheDocument();
  });

  test('con otra medida se miden y se titulan con ella: el mejor día puede ser otro', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(medida('Kilos'));

    expect(barras().map(parteDe)).toEqual([0.111, 0.067, 0, 1, 0, 0, 0.778]);
    expect(pieza('Kilos por día').getByText('jueves, 10 de diciembre, 4.5 kg')).toBeInTheDocument();
  });

  test('el mejor día y hoy llevan su cifra sobre su propia barra, y los demás no', async () => {
    const user = userEvent.setup();
    await abrir();
    await user.click(medida('Kilos'));

    expect(barras().map((barra) => barra.textContent)).toEqual(['', '', '', '4.5 kg', '', '', '3.5 kg']);
    const alturas = [3, 6].map((lugar) => (barras()[lugar].querySelector('[data-cifra]') as HTMLElement).style.bottom);
    expect(alturas).toEqual(['100%', expect.stringMatching(/^77\.7/)]);
  });

  test('la cifra de hoy se calla si taparía una barra más alta que la suya', async () => {
    const conAyer = (ingresos: string): Ventas => ({
      ...VENTAS_MES,
      serie: VENTAS_MES.serie.map((mes, lugar) => (lugar === 10 ? { ...mes, ingresos_mxn: ingresos } : mes))
    });
    const { unmount } = await abrir({ por: 'mes' }, { mes: conAyer('2000.00') });
    expect(barras()[11]).toHaveTextContent('$2,240.00');
    unmount();

    // Con doce barras cada una es más angosta que la cifra: la de diciembre caería encima de noviembre.
    await abrir({ por: 'mes' }, { mes: conAyer('3000.00') });
    expect(barras()[10]).toHaveTextContent('$3,000.00');
    expect(barras()[11]).toHaveTextContent('');
  });

  test('en otro tiempo ninguna barra va corriendo: solo la mejor lleva su cifra', async () => {
    await abrir({ hasta: '2026-12-06' }, { 'dia@2026-12-06': VENTAS_DE_ANTES });

    expect(barras()[6]).toHaveAccessibleName('domingo, 6 de diciembre: $250.00 · 0 kg y 1 pieza · 1 pedido');
    expect(barras().map((barra) => barra.textContent)).toEqual(['', '', '', '', '', '', '$250.00']);
  });

  test('al pasar el puntero enseña el día y al salir lo quita', async () => {
    const user = userEvent.setup();
    await abrir();
    const [lunes] = barras();
    const detalle = () => screen.queryByText('$70.00 · 0.5 kg · 1 pedido');
    expect(detalle()).not.toBeInTheDocument();

    await user.hover(lunes);
    expect(detalle()).toBeInTheDocument();

    await user.unhover(lunes);
    expect(detalle()).not.toBeInTheDocument();
  });

  test('con el teclado es una sola parada: se camina con las flechas, Inicio y Fin, sin salirse', async () => {
    const user = userEvent.setup();
    await abrir();
    const dias = barras();
    expect(dias.map((barra) => barra.tabIndex)).toEqual([-1, -1, -1, -1, -1, -1, 0]);

    act(() => dias[6].focus());
    await user.keyboard('{ArrowLeft}{ArrowLeft}');
    expect(dias[4]).toHaveFocus();
    expect(dias.map((barra) => barra.tabIndex)).toEqual([-1, -1, -1, -1, 0, -1, -1]);

    await user.keyboard('{Home}');
    expect(dias[0]).toHaveFocus();
    await user.keyboard('{ArrowLeft}');
    expect(dias[0]).toHaveFocus();
    await user.keyboard('{End}{ArrowRight}');
    expect(dias[6]).toHaveFocus();
  });

  test('Escape quita el detalle sin mover el foco', async () => {
    const user = userEvent.setup();
    await abrir();
    const [lunes] = barras();
    act(() => lunes.focus());
    expect(screen.getByText('$70.00 · 0.5 kg · 1 pedido')).toBeInTheDocument();

    await user.keyboard('{Escape}');

    expect(screen.queryByText('$70.00 · 0.5 kg · 1 pedido')).not.toBeInTheDocument();
    expect(lunes).toHaveFocus();
  });

  test('Escape también quita el detalle que abrió el puntero, sin moverlo de la barra', async () => {
    const user = userEvent.setup();
    await abrir();
    await user.hover(barras()[0]);
    expect(screen.getByText(LUNES)).toBeInTheDocument();
    expect(document.body).toHaveFocus();

    await user.keyboard('{Escape}');

    expect(screen.queryByText(LUNES)).not.toBeInTheDocument();
  });

  test('el detalle sigue ahí mientras el puntero pasa encima de él', async () => {
    await abrir();
    const [lunes] = barras();
    fireEvent.pointerOver(lunes);
    const detalle = screen.getByText(LUNES);
    // Al salir de algo, el navegador dice a dónde va el puntero; jsdom no lo hace con los suyos.
    const pasar = (desde: Element, hasta: Element) =>
      fireEvent(desde, new MouseEvent('pointerout', { bubbles: true, relatedTarget: hasta }));

    pasar(lunes, detalle);
    expect(screen.getByText(LUNES)).toBeInTheDocument();

    pasar(detalle, screen.getByRole('heading', { name: 'Ingresos por día' }));
    expect(screen.queryByText(LUNES)).not.toBeInTheDocument();
  });

  test('con el dedo se desliza de un día a otro, el detalle queda al levantarlo y se quita al tocar afuera', async () => {
    const user = userEvent.setup();
    await abrir();
    const [lunes, martes] = barras();

    await user.pointer({ keys: '[TouchA>]', target: lunes });
    expect(screen.getByText(LUNES)).toBeInTheDocument();
    await user.pointer({ pointerName: 'TouchA', target: martes });
    expect(screen.queryByText(LUNES)).not.toBeInTheDocument();
    expect(screen.getByText(MARTES)).toBeInTheDocument();
    await user.pointer({ keys: '[/TouchA]', target: martes });
    expect(screen.getByText(MARTES)).toBeInTheDocument();

    await user.pointer({ keys: '[TouchA]', target: screen.getByRole('heading', { name: 'Ingresos por día' }) });
    expect(screen.queryByText(MARTES)).not.toBeInTheDocument();
  });

  test('suelta el dedo de la barra donde empezó, para que las demás lo sientan pasar', async () => {
    // jsdom no captura el puntero como un teléfono: estos dobles dicen que la barra lo tiene.
    const soltar = jest.fn();
    Object.assign(HTMLElement.prototype, { hasPointerCapture: () => true, releasePointerCapture: soltar });
    try {
      await abrir();
      fireEvent.pointerDown(barras()[0], { pointerId: 7, pointerType: 'touch' });
      expect(soltar).toHaveBeenCalledTimes(1);
    } finally {
      Reflect.deleteProperty(HTMLElement.prototype, 'hasPointerCapture');
      Reflect.deleteProperty(HTMLElement.prototype, 'releasePointerCapture');
    }
  });

  test('si el dedo termina bajando la página, el detalle no se queda pegado', async () => {
    await abrir();
    const [lunes] = barras();
    fireEvent.pointerEnter(lunes, { pointerType: 'touch' });
    expect(screen.getByText(LUNES)).toBeInTheDocument();

    fireEvent.pointerCancel(lunes, { pointerType: 'touch' });

    expect(screen.queryByText(LUNES)).not.toBeInTheDocument();
  });

  test('el detalle se acomoda según su día, para no salirse de la tarjeta', async () => {
    const user = userEvent.setup();
    await abrir();
    const corrido = async (barra: HTMLElement): Promise<number[]> => {
      await user.hover(barra);
      const { left, transform } = (document.querySelector('[data-detalle]') as HTMLElement).style;
      return [parseFloat(left), -parseFloat(transform.replace('translateX(', ''))].map((parte) => Number(parte.toFixed(1)));
    };

    // La misma parte de la tarjeta que de sí mismo: así no pasa de ninguna de las dos orillas.
    expect(await corrido(barras()[0])).toEqual([7.1, 7.1]);
    expect(await corrido(barras()[3])).toEqual([50, 50]);
    expect(await corrido(barras()[6])).toEqual([92.9, 92.9]);
  });
});

describe('las barras por semana', () => {
  const abrirSemanas = () => abrir({ por: 'semana' }, { semana: VENTAS_8_SEMANAS });

  test('ocho semanas son ocho barras, y cada una dice de qué día a qué día', async () => {
    await abrirSemanas();

    expect(barras()).toHaveLength(8);
    expect(barras()[0]).toHaveAccessibleName('del 19 al 25 de octubre: $0.00 · 0 kg · 0 pedidos');
    expect(barras()[1]).toHaveAccessibleName(/^del 26 de octubre al 1 de noviembre/);
    expect(barras()[7]).toHaveAccessibleName('del 7 al 13 de diciembre, hasta ahora: $1,990.00 · 8.8 kg y 2 piezas · 5 pedidos');
  });

  test('el título y la mejor hablan de semanas, no de días', async () => {
    await abrirSemanas();

    const semanas = pieza('Ingresos por semana');
    expect(semanas.getByText(/^Mejor semana/)).toHaveTextContent('Mejor semana: del 7 al 13 de diciembre, $1,990.00');
  });

  test('abajo de cada barra se lee el día en que empieza, con su mes', async () => {
    await abrirSemanas();

    const renglones = pieza('Ingresos por semana').getAllByRole('listitem');
    expect(renglones.map((uno) => uno.lastElementChild?.textContent).slice(0, 3)).toEqual(['19oct', '26oct', '2nov']);
  });

  test('las tarjetas comparan contra las ocho semanas de antes', async () => {
    await abrirSemanas();

    expect(screen.getAllByText(/las 8 semanas de antes$/)).toHaveLength(4);
  });
});

describe('las barras por hora', () => {
  const abrirHoras = () => abrir({ por: 'hora' }, { hora: VENTAS_HORA });

  test('hay una por hora: la que corre dice «hasta ahora» y las que faltan dicen que no han llegado', async () => {
    await abrirHoras();

    expect(barras().map((barra) => barra.getAttribute('aria-label'))).toEqual([
      'de 8 a 9 am: $0.00 · 0 kg · 0 pedidos',
      'de 9 a 10 am: $0.00 · 0 kg · 0 pedidos',
      'de 10 a 11 am: $0.00 · 0 kg · 0 pedidos',
      'de 11 am a 12 pm: $640.00 · 3.5 kg · 1 pedido',
      'de 12 a 1 pm: $0.00 · 0 kg · 0 pedidos',
      'de 1 a 2 pm, hasta ahora: $500.00 · 0 kg y 2 piezas · 1 pedido',
      'de 2 a 3 pm: todavía no llega',
      'de 3 a 4 pm: todavía no llega',
      'de 4 a 5 pm: todavía no llega'
    ]);
    expect(pieza('Ingresos por hora').getByText(/^Mejor hora/)).toHaveTextContent('Mejor hora: de 11 am a 12 pm, $640.00');
  });

  test('el tabulador entra en la hora que corre, no en una que no ha llegado', async () => {
    await abrirHoras();

    expect(barras().map((barra) => barra.tabIndex)).toEqual([-1, -1, -1, -1, -1, 0, -1, -1, -1]);
  });

  test('se comparan contra ayer a la misma hora', async () => {
    await abrirHoras();

    expect(screen.getAllByText('contra ayer a esta hora').length).toBeGreaterThan(0);
  });

  test('en el Inicio no sale el mapa de las horas de la semana: un solo día ya se ve en las barras', async () => {
    await abrir({ por: 'hora', modo: 'resumen' }, { hora: VENTAS_HORA });

    expect(screen.queryByRole('region', { name: HORAS })).not.toBeInTheDocument();
    expect(pieza(QUIEN).getByText('cliente hoy')).toBeInTheDocument();
  });
});

describe('las barras por mes, por semestre y por año', () => {
  test('doce meses son doce barras, con su nombre completo', async () => {
    await abrir({ por: 'mes' }, { mes: VENTAS_MES });

    expect(barras()).toHaveLength(12);
    expect(barras()[0]).toHaveAccessibleName(/^enero de 2026: /);
    expect(barras()[11]).toHaveAccessibleName('diciembre de 2026, hasta ahora: $2,240.00 · 8.8 kg y 3 piezas · 6 pedidos');
    const rotulos = pieza('Ingresos por mes').getAllByRole('listitem').map((uno) => uno.lastElementChild?.textContent);
    expect(rotulos).toEqual(['ene2026', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']);
  });

  test('cada seis meses son tres años en seis barras', async () => {
    await abrir({ por: 'semestre' }, { semestre: VENTAS_SEMESTRE });

    expect(barras()).toHaveLength(6);
    expect(barras()[5]).toHaveAccessibleName(/^julio a diciembre de 2026, hasta ahora/);
    expect(pieza('Ingresos cada 6 meses').getByText(/^Mejor semestre/)).toHaveTextContent(
      'Mejor semestre: julio a diciembre de 2026, $2,240.00'
    );
    expect(screen.getAllByText('este semestre contra el anterior').length).toBeGreaterThan(0);
  });

  test('por año son cinco barras, y una cifra grande va sin centavos encima de la suya', async () => {
    await abrir({ por: 'anio' }, { anio: VENTAS_ANIO });

    expect(barras()).toHaveLength(5);
    expect(barras()[3]).toHaveAccessibleName(/^2025: \$12,345\.60/);
    expect(barras()[3]).toHaveTextContent('$12,346');
    expect(screen.getAllByText('2026 contra 2025 a esta fecha').length).toBeGreaterThan(0);
  });
});

describe('el corte que más se vende', () => {
  test('dice su nombre, lo vendido, su parte del total y lleva a su página', async () => {
    await abrir();

    expect(pieza(LIDER).getByText('Bistec')).toBeInTheDocument();
    expect(pieza(LIDER).getByText('4.3 kg · 3 pedidos')).toBeInTheDocument();
    expect(pieza(LIDER).getByText('43.2 %')).toBeInTheDocument();
    expect(pieza(LIDER).getByText('de los ingresos')).toBeInTheDocument();
    expect(pieza(LIDER).getByRole('link', { name: 'Ver Bistec' })).toHaveAttribute('href', '/panel/productos/1/');
  });

  test('al pie nombra al que menos, con su cifra', async () => {
    await abrir();

    expect(pieza(LIDER).getByRole('link', { name: 'Camiseta' })).toHaveAttribute('href', '/panel/productos/3/');
    expect(pieza(LIDER).getByText('$500.00')).toBeInTheDocument();
  });

  test('cambia con la medida: por kilos es otro', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(medida('Kilos'));

    expect(pieza(LIDER).getByRole('link', { name: 'Ver Molida' })).toBeInTheDocument();
    expect(pieza(LIDER).getByText('51.1 %')).toBeInTheDocument();
    expect(pieza(LIDER).getByText('de los kilos')).toBeInTheDocument();
  });

  test('si solo se vendió un corte no inventa al que menos', async () => {
    await abrir({}, { dia: VENTAS_SOLO_PIEZAS });

    expect(pieza(LIDER).getByRole('link', { name: 'Ver Camiseta' })).toBeInTheDocument();
    expect(pieza(LIDER).queryByText(/El que menos/)).not.toBeInTheDocument();
  });

  test('enseña su foto y, si no carga, su inicial', async () => {
    const { container } = await abrir();
    const seccion = screen.getByRole('region', { name: LIDER });
    const foto = seccion.querySelector('img') as HTMLImageElement;
    expect(foto).toHaveAttribute('src', '/media/productos/bistec.webp');

    fireEvent.error(foto);

    expect(seccion.querySelector('img')).toBeNull();
    expect(pieza(LIDER).getByText('B')).toBeInTheDocument();
    // La misma foto, en la lista, sigue siendo cosa de su renglón.
    expect(container.querySelectorAll('img')).toHaveLength(1);
  });
});

describe('la media luna de los canales', () => {
  const TRES_CANALES: Ventas = {
    ...VENTAS_7,
    canales: [
      { canal: 'web', nombre: 'Tienda en línea', kilos: '2.000', piezas: 2, ingresos_mxn: '1000.00', pedidos: 1, participacion: { kilos: '22.7', piezas: '100.0', ingresos: '50.3', pedidos: '20.0' } },
      { canal: 'mostrador', nombre: 'Mostrador', kilos: '6.800', piezas: 0, ingresos_mxn: '990.00', pedidos: 4, participacion: { kilos: '77.3', piezas: null, ingresos: '49.7', pedidos: '80.0' } },
      { canal: 'whatsapp', nombre: 'WhatsApp', kilos: '0.000', piezas: 0, ingresos_mxn: '0.00', pedidos: 0, participacion: { kilos: null, piezas: null, ingresos: null, pedidos: null } }
    ]
  };
  const canales = () => pieza(CANALES).getAllByRole('listitem').map((uno) => uno.textContent);

  test('dice cuánto dejó cada canal y qué parte es, del que más al que menos', async () => {
    await abrir({}, { dia: TRES_CANALES });

    expect(canales()).toEqual(['Tienda en línea$1,000.0050.3 %', 'Mostrador$990.0049.7 %']);
  });

  test('al centro va el que más vendió, y con otra medida puede ser otro', async () => {
    const user = userEvent.setup();
    await abrir({}, { dia: TRES_CANALES });
    expect(pieza(CANALES).getByText('50 %')).toBeInTheDocument();

    await user.click(medida('Pedidos'));

    expect(pieza(CANALES).getByText('80 %')).toBeInTheDocument();
    expect(canales()).toEqual(['Mostrador480.0 %', 'Tienda en línea120.0 %']);
  });

  test('un canal que no vendió no sale', async () => {
    await abrir({}, { dia: TRES_CANALES });

    expect(pieza(CANALES).queryByText('WhatsApp')).not.toBeInTheDocument();
  });
});

describe('el mosaico', () => {
  const losetas = () => pieza(MOSAICO).getAllByRole('listitem');
  const area = (loseta: HTMLElement) => (parseFloat(loseta.style.width) * parseFloat(loseta.style.height)) / 100;

  test('hay una loseta por corte, del tamaño de su parte, con su nombre y el enlace a su página', async () => {
    await abrir();

    await waitFor(() => expect(area(losetas()[0])).toBeCloseTo(43.2, 1));
    expect(area(losetas()[1])).toBeCloseTo(31.7, 1);
    expect(area(losetas()[2])).toBeCloseTo(25.1, 1);
    expect(losetas().map((loseta) => loseta.textContent)).toEqual([
      '43%Bistec4.3 kg · 3 pedidos',
      '32%Molida4.5 kg · 3 pedidos',
      '25%Camiseta2 piezas · 1 pedido'
    ]);
    expect(within(losetas()[1]).getByRole('link')).toHaveAttribute('href', '/panel/productos/2/');
  });

  test('habla de la medida que se mira', async () => {
    const user = userEvent.setup();
    await abrir();
    expect(pieza(MOSAICO).getByText('Parte de los ingresos · 7 días')).toBeInTheDocument();

    await user.click(medida('Kilos'));

    expect(pieza(MOSAICO).getByText('Parte de los kilos · 7 días')).toBeInTheDocument();
    expect(losetas().map((loseta) => loseta.textContent)).toEqual([
      '51%Molida4.5 kg · 3 pedidos',
      '49%Bistec4.3 kg · 3 pedidos'
    ]);
  });

  test('con muchos cortes los cinco primeros tienen la suya y los demás comparten una que dice cuántos son', async () => {
    await abrir({}, { dia: VENTAS_12_CORTES });

    expect(losetas()).toHaveLength(6);
    expect(losetas()[5]).toHaveTextContent('58%Otros 7 cortesEn la lista de abajo');
    expect(within(losetas()[5]).queryByRole('link')).not.toBeInTheDocument();
  });

  test('en un lugar angosto son cuatro, para que quepan los nombres, y los demás van juntos', async () => {
    const ancho = jest.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(308);
    const alto = jest.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(384);
    try {
      await abrir({}, { dia: VENTAS_12_CORTES });

      expect(losetas()).toHaveLength(5);
      expect(losetas()[4]).toHaveTextContent('Otros 8 cortes');
      await waitFor(() => expect(losetas().reduce((suma, loseta) => suma + area(loseta), 0)).toBeCloseTo(100, 0));
    } finally {
      ancho.mockRestore();
      alto.mockRestore();
    }
  });

  test('señalar una loseta resalta su renglón en la lista, y al revés', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.hover(within(losetas()[1]).getByRole('link'));
    expect(renglon('Molida')).toHaveAttribute('data-senalado', 'true');
    expect(renglon('Bistec')).toHaveAttribute('data-senalado', 'false');

    await user.hover(renglon('Camiseta'));
    expect(losetas().map((loseta) => loseta.getAttribute('data-senalado'))).toEqual(['false', 'false', 'true']);

    await user.unhover(renglon('Camiseta'));
    act(() => within(renglon('Bistec')).getByRole('link').focus());
    expect(losetas()[0]).toHaveAttribute('data-senalado', 'true');
  });
});

describe('por pedidos', () => {
  test('un pedido lleva varios cortes, así que no hay mosaico: cada corte dice en cuántos pedidos va', async () => {
    const user = userEvent.setup();
    await abrir();

    await user.click(medida('Pedidos'));

    // 60 + 60 + 20 % pasa de cien: un mosaico diría que son partes de un mismo todo.
    expect(screen.queryByRole('region', { name: MOSAICO })).not.toBeInTheDocument();
    expect(pieza(POR_PEDIDO).getAllByRole('listitem').map((uno) => uno.textContent)).toEqual([
      'Bistec60 %3 de 5 pedidos',
      'Molida60 %3 de 5 pedidos',
      'Camiseta20 %1 de 5 pedidos'
    ]);
    expect(pieza(POR_PEDIDO).getByText('Un pedido lleva varios cortes: por eso no suman 100 %.')).toBeInTheDocument();
  });
});

describe('el resumen del Inicio', () => {
  const resumen = (ventas: Ventas = VENTAS_7) => abrir({ modo: 'resumen' }, { dia: ventas, mes: VENTAS_MES });
  const tablaDeHoras = () => within(pieza(HORAS).getByRole('table'));

  test('reúne todo lo que pasa: las cuatro tarjetas, las barras, los canales, los cortes, las horas y los clientes', async () => {
    await resumen();

    expect(screen.getByRole('heading', { level: 2, name: 'Cómo va la tienda' })).toBeInTheDocument();
    for (const nombre of ['Ingresos', 'Kilos', 'Pedidos', 'Piezas']) expect(medida(nombre)).toBeInTheDocument();
    for (const titulo of ['Ingresos por día', CANALES, 'Lo que más se vende', MOSAICO, HORAS, QUIEN]) {
      expect(screen.getByRole('region', { name: titulo })).toBeInTheDocument();
    }
  });

  test('no dice lo mismo dos veces: sin la tarjeta del primero ni la tabla de todos los números', async () => {
    await resumen();

    expect(screen.queryByRole('region', { name: LIDER })).not.toBeInTheDocument();
    expect(screen.queryByText('Ver la tabla con todos los números')).not.toBeInTheDocument();
  });

  test('una tarjeta cambia la medida de todo el tablero', async () => {
    const user = userEvent.setup();
    await resumen();

    await user.click(medida('Kilos'));

    expect(screen.getByRole('region', { name: 'Kilos por día' })).toBeInTheDocument();
    expect(pieza(MOSAICO).getByText(/^Parte de los kilos/)).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Cortes por kilos, de más a menos vendido: 2 cortes.');
  });

  test('enseña los cinco que más se venden o los cinco que menos, y los demás en la página de ventas', async () => {
    const user = userEvent.setup();
    await resumen(VENTAS_12_CORTES);
    const nombres = (titulo: string) =>
      within(pieza(titulo).getByRole('list'))
        .getAllByRole('link')
        .map((enlace) => enlace.textContent);

    expect(nombres('Lo que más se vende')).toEqual(['Corte A', 'Corte B', 'Corte C', 'Corte D', 'Corte E']);

    await user.click(opcion('Menos'));

    expect(nombres('Lo que menos se vende')).toEqual(['Corte L', 'Corte K', 'Corte J', 'Corte I', 'Corte H']);
    expect(pieza(MOSAICO).getByRole('link', { name: /Otros 7 cortes/ })).toHaveAttribute('href', `${ENDPOINT}?por=dia`);
  });

  test('lleva a la página de ventas con la misma temporalidad, y no cambia la dirección del Inicio', async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, '', '/panel/');
    await resumen();
    expect(screen.getByRole('link', { name: 'Ver todos los cortes' })).toHaveAttribute('href', `${ENDPOINT}?por=dia`);

    await user.click(opcion('Mes'));

    await waitFor(() =>
      expect(screen.getByRole('link', { name: 'Ver todos los cortes' })).toHaveAttribute('href', `${ENDPOINT}?por=mes`)
    );
    expect(barras()).toHaveLength(VENTAS_MES.serie.length);
    expect(window.location.pathname + window.location.search).toBe('/panel/');
  });

  test('el mapa de las horas tiene un renglón por día y cada cuadro dice cuántos pedidos', async () => {
    await resumen(VENTAS_CON_USO);

    const renglones = tablaDeHoras().getAllByRole('row');
    expect(renglones.slice(1).map((uno) => within(uno).getByRole('rowheader').textContent)).toEqual([
      'lunlunes',
      'marmartes',
      'miémiércoles',
      'juejueves',
      'vieviernes',
      'sábsábado',
      'domdomingo'
    ]);
    // De 9 am a 6 pm: la primera y la última hora con pedidos.
    expect(tablaDeHoras().getAllByRole('columnheader')).toHaveLength(1 + 10);
    const sabado = within(renglones[6]).getAllByRole('cell');
    expect(sabado.map((cuadro) => cuadro.textContent)).toEqual(['0', '0', '0', '6', '0', '0', '0', '0', '0', '0']);
  });

  test('en el celular la tarjeta se llama con una palabra y el lector de pantalla oye el título completo', async () => {
    await resumen(VENTAS_CON_USO);

    const corto = within(screen.getByRole('heading', { name: HORAS })).getByText('Horas');
    expect(corto).toHaveAttribute('aria-hidden', 'true');
    expect(corto).toHaveClass('lg:hidden');
  });

  test('la hora más fuerte se dice con palabras y su cuadro es el único rojo', async () => {
    await resumen(VENTAS_CON_USO);

    expect(pieza(HORAS).getByText(/^Lo más fuerte/)).toHaveTextContent('Lo más fuerte: sábado de 12 a 1 pm, 6 pedidos');
    expect(document.querySelectorAll('[data-hora-fuerte]')).toHaveLength(1);
  });

  test('dice cuántos clientes son nuevos, cuántos regresan y de cuántos pedidos no se sabe', async () => {
    await resumen(VENTAS_CON_USO);

    const quien = pieza(QUIEN);
    expect(quien.getByText('clientes en 7 días').parentElement).toHaveTextContent('9clientes en 7 días');
    expect(quien.getByText('Nuevos').closest('li')).toHaveTextContent('Nuevos3');
    expect(quien.getByText('Ya te habían comprado').closest('li')).toHaveTextContent('Ya te habían comprado6');
    expect(quien.getByText('3 pedidos llegaron sin teléfono, así que no se sabe de quién son.')).toBeInTheDocument();
  });

  test('sin ningún teléfono lo dice, en lugar de contar cero clientes', async () => {
    await resumen({ ...VENTAS_CON_USO, clientes: { nuevos: 0, regresan: 0, sin_telefono: 12 } });

    expect(pieza(QUIEN).getByText('Ningún pedido trae teléfono, así que no se sabe quién es nuevo y quién regresa.')).toBeInTheDocument();
    expect(pieza(QUIEN).queryByText('Nuevos')).not.toBeInTheDocument();
  });

  test('dice cómo reciben el pedido, la compra promedio y lo que se devolvió', async () => {
    await resumen(VENTAS_CON_USO);

    const quien = pieza(QUIEN);
    expect(within(quien.getByRole('list', { name: '¿Cómo lo reciben?' })).getAllByRole('listitem').map((uno) => uno.textContent)).toEqual([
      'Mostrador6',
      'Envío a domicilio4',
      'Recoger en tienda2'
    ]);
    expect(quien.getByText('Compra promedio').parentElement).toHaveTextContent('Compra promedio$398.00');
    expect(quien.getByText('Reembolsado').parentElement).toHaveTextContent('Reembolsado$120.502 reembolsos');
  });
});
