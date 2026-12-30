import { describe, expect, it, jest } from '@jest/globals';
import '@testing-library/jest-dom/jest-globals';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Tablero } from '../Tablero';
import { moverPedido } from '../moverPedido';
import type { DatosTablero, Pedido } from '../tipos';

function pedido(id: string, status: Pedido['status'], extra: Partial<Pedido> = {}): Pedido {
  return {
    id,
    folio: id.slice(0, 8),
    folioDay: '',
    customer: `Cliente ${id}`,
    total: '385.00',
    summary: 'Arrachera, Bistec',
    channel: 'Mostrador',
    deliveryType: 'pickup',
    deliveryLabel: 'Recoger en tienda',
    status,
    statusLabel: 'Pagado',
    secondBatch: false,
    late: false,
    promised: '22/12, 16:00',
    paidAgo: '2 horas',
    stageAgo: '',
    createdAt: '2026-12-10T12:00:00Z',
    detailUrl: `/panel/pedidos/${id}/`,
    moveUrl: `/panel/pedidos/${id}/mover/`,
    assignee: null,
    ...extra
  };
}

const datos: DatosTablero = {
  csrfToken: 'token-de-prueba',
  boardUrl: '/panel/pedidos/',
  columns: [
    { status: 'confirmed', label: 'Pagado', short: 'Pagado', orders: [pedido('aaaaaaaa', 'confirmed')] },
    {
      status: 'preparing',
      label: 'En preparación',
      short: 'Preparando',
      orders: [pedido('bbbbbbbb', 'preparing', { assignee: { name: 'Ana Ruiz', initials: 'AR' } })]
    },
    { status: 'ready', label: 'Listo', short: 'Listo', orders: [] },
    { status: 'out_for_delivery', label: 'En camino', short: 'En camino', orders: [] },
    { status: 'delivered', label: 'Entregado', short: 'Entregado', orders: [] }
  ],
  flow: {
    pickup: {
      confirmed: [{ to: 'preparing', label: 'Pasar a preparación' }],
      preparing: [{ to: 'ready', label: 'Marcar listo' }]
    },
    delivery: {}
  }
};

function respuesta(init: { status: number; body?: string; redirected?: boolean; url?: string }): Response {
  return {
    status: init.status,
    ok: init.status >= 200 && init.status < 300,
    redirected: init.redirected ?? false,
    url: init.url ?? 'http://localhost/panel/pedidos/',
    text: async () => init.body ?? ''
  } as unknown as Response;
}

describe('Tablero de pedidos', () => {
  it('dibuja las cinco etapas a la vez, cada una con su contador', () => {
    render(<Tablero datos={datos} />);

    const etapas = ['Pagado', 'En preparación', 'Listo', 'En camino', 'Entregado'];
    for (const etapa of etapas) {
      expect(screen.getByRole('heading', { name: new RegExp(etapa) })).toBeInTheDocument();
    }
    expect(document.querySelectorAll('[data-kanban-col]')).toHaveLength(5);
    expect(screen.getByText('Cliente aaaaaaaa')).toBeInTheDocument();
  });

  it('muestra quién despacha el pedido y nada donde nadie lo ha tomado', () => {
    render(<Tablero datos={datos} />);

    expect(document.querySelectorAll('[data-assignee]')).toHaveLength(1);
    expect(screen.getByText('Despacha Ana Ruiz')).toBeInTheDocument();
    expect(screen.getByText('AR')).toBeInTheDocument();
  });

  it('en el celular muestra una etapa a la vez y deja elegir cuál', async () => {
    const original = window.matchMedia;
    window.matchMedia = (() => Object.assign(new EventTarget(), { matches: false })) as unknown as typeof window.matchMedia;
    render(<Tablero datos={datos} />);
    const etapas = within(screen.getByRole('group', { name: 'Etapa que se muestra' }));

    expect(etapas.getAllByRole('button')).toHaveLength(5);
    const enPreparacion = screen.getByText('Cliente bbbbbbbb').closest('.etapa');
    expect(enPreparacion).toHaveAttribute('data-oculta');
    await userEvent.click(etapas.getByRole('button', { name: /Preparando/ }));
    expect(enPreparacion).not.toHaveAttribute('data-oculta');
    window.matchMedia = original;
  });

  it('el pedido de otro día lleva su fecha junto al número, y el de hoy no', () => {
    const orders = [pedido('aaaaaaaa', 'confirmed', { folio: '9' }), pedido('cccccccc', 'confirmed', { folio: '9', folioDay: '28 dic' })];
    const columns = datos.columns.map((columna) => (columna.status === 'confirmed' ? { ...columna, orders } : columna));
    render(<Tablero datos={{ ...datos, columns }} />);

    const numero = (id: string) => document.querySelector(`[data-order-card="${id}"] .tp__numero`);
    expect(numero('aaaaaaaa')).toHaveTextContent(/^#9$/);
    expect(numero('cccccccc')).toHaveTextContent(/^#9 · 28 dic$/);
  });

  it('la tarjeta lleva cliente y total arriba, luego lo que lleva, cómo sale y hace cuánto', () => {
    render(<Tablero datos={datos} />);

    const tarjeta = document.querySelector('[data-order-card="aaaaaaaa"]') as HTMLElement;
    expect(within(tarjeta).getByRole('link', { name: 'Cliente aaaaaaaa' })).toHaveAttribute('href', '/panel/pedidos/aaaaaaaa/');
    expect(within(tarjeta).getByText('$385.00')).toBeInTheDocument();
    expect(within(tarjeta).getByText('Arrachera, Bistec')).toBeInTheDocument();
    const cifras = within(within(tarjeta).getByTestId('tarjeta-datos'));
    expect(cifras.getByText('Recoger en tienda')).toBeInTheDocument();
    expect(cifras.getByText('hace 2 horas')).toBeInTheDocument();
    expect(cifras.getByText('#aaaaaaaa')).toBeInTheDocument();
  });

  it('un pedido a domicilio dice Domicilio', () => {
    const aDomicilio: DatosTablero = {
      ...datos,
      columns: datos.columns.map((columna) =>
        columna.status === 'confirmed'
          ? { ...columna, orders: [pedido('cccccccc', 'confirmed', { deliveryType: 'delivery', deliveryLabel: 'Envío a domicilio' })] }
          : columna
      )
    };
    render(<Tablero datos={aDomicilio} />);

    expect(screen.getByText('Domicilio')).toBeInTheDocument();
  });

  it('un pedido atrasado se tiñe y lo dice, sin borde rojo', () => {
    const atrasado: DatosTablero = {
      ...datos,
      columns: datos.columns.map((columna) =>
        columna.status === 'confirmed' ? { ...columna, orders: [pedido('dddddddd', 'confirmed', { late: true })] } : columna
      )
    };
    render(<Tablero datos={atrasado} />);

    const tarjeta = document.querySelector('[data-order-card="dddddddd"]') as HTMLElement;
    expect(within(tarjeta).getByText(/Atrasado/)).toBeInTheDocument();
    const cuerpo = tarjeta.querySelector('[data-tarjeta]') as HTMLElement;
    expect(cuerpo.className).toContain('tarjeta-atrasada');
    expect(cuerpo.className).not.toMatch(/border-(danger|red)/);
  });

  it('cada etapa lleva punto de color, nombre y contador; la vacía muestra un aviso tranquilo', () => {
    render(<Tablero datos={datos} />);

    const listo = document.querySelector('[data-kanban-col="ready"]') as HTMLElement;
    expect(listo.querySelector('[data-col-dot]')).not.toBeNull();
    expect(within(listo).getByRole('heading', { name: /Listo/ })).toBeInTheDocument();
    expect(listo.querySelector('[data-col-count]')).toHaveTextContent('0');
    expect(within(listo).getByText('Nada por aquí por ahora.')).toBeInTheDocument();
    const pagado = document.querySelector('[data-kanban-col="confirmed"]') as HTMLElement;
    expect(pagado.querySelector('[data-col-count]')).toHaveTextContent('1');
    expect(within(pagado).queryByText('Nada por aquí por ahora.')).not.toBeInTheDocument();
  });

  it('con el teclado, el botón de la tarjeta manda el movimiento con el token CSRF', async () => {
    const hacerFetch = jest.fn<typeof fetch>().mockResolvedValue(respuesta({ status: 200, redirected: true }));
    const mover = (p: Pick<Pedido, 'moveUrl'>, destino: Parameters<typeof moverPedido>[1], csrf: string, board: string) =>
      moverPedido(p, destino, csrf, board, hacerFetch);
    const usuario = userEvent.setup();
    render(<Tablero datos={datos} mover={mover} />);

    await usuario.tab();
    const boton = screen.getByRole('button', { name: 'Pasar a preparación' });
    boton.focus();
    await usuario.keyboard('{Enter}');

    expect(hacerFetch).toHaveBeenCalledTimes(1);
    const [url, init] = hacerFetch.mock.calls[0] as [string, RequestInit & { headers: Record<string, string>; body: string }];
    expect(url).toBe('/panel/pedidos/aaaaaaaa/mover/');
    expect(init.method).toBe('POST');
    expect(init.headers['X-CSRFToken']).toBe('token-de-prueba');
    const cuerpo = new URLSearchParams(init.body);
    expect(cuerpo.get('status')).toBe('preparing');
    expect(cuerpo.get('csrfmiddlewaretoken')).toBe('token-de-prueba');

    const preparacion = document.querySelector('[data-kanban-col="preparing"]') as HTMLElement;
    expect(await within(preparacion).findByText('Cliente aaaaaaaa')).toBeInTheDocument();
    await screen.findByText(/ahora en En preparación/);
    expect(document.querySelector('[data-board-notice]')).toHaveTextContent('ahora en En preparación');
  });

  it('mientras la tienda contesta, la tarjeta que se movió no se puede arrastrar otra vez', async () => {
    const mover = jest.fn<typeof moverPedido>(() => new Promise(() => undefined));
    render(<Tablero datos={datos} mover={mover} />);
    const tarjeta = (): Element | null => document.querySelector('[data-order-card="aaaaaaaa"]');
    expect(tarjeta()).toHaveAttribute('aria-disabled', 'false');

    await userEvent.click(screen.getByRole('button', { name: /Pasar a preparación/ }));

    expect(tarjeta()).toHaveAttribute('aria-disabled', 'true');
    expect(document.querySelector('[data-order-card="bbbbbbbb"]')).toHaveAttribute('aria-disabled', 'false');
  });

  it('con un 409 la tarjeta vuelve a su etapa y el motivo del servidor se anuncia', async () => {
    const razon = 'Ese cambio de estado no está permitido.';
    // The server answers with the whole page: the menu comes before the message.
    const html = `<nav><ul><li><a><svg></svg><span>Inicio</span></a></li></ul></nav><ul><li data-mensaje=""><svg></svg><span>${razon}</span></li></ul>`;
    const hacerFetch = jest.fn<typeof fetch>().mockResolvedValue(respuesta({ status: 409, body: html }));
    const mover = (p: Pick<Pedido, 'moveUrl'>, destino: Parameters<typeof moverPedido>[1], csrf: string, board: string) =>
      moverPedido(p, destino, csrf, board, hacerFetch);
    const usuario = userEvent.setup();
    render(<Tablero datos={datos} mover={mover} />);

    await usuario.click(screen.getByRole('button', { name: 'Pasar a preparación' }));

    const aviso = await screen.findByText(razon);
    expect(aviso.closest('[aria-live="polite"]')).not.toBeNull();
    const pagado = document.querySelector('[data-kanban-col="confirmed"]') as HTMLElement;
    expect(within(pagado).getByText('Cliente aaaaaaaa')).toBeInTheDocument();
    const preparacion = document.querySelector('[data-kanban-col="preparing"]') as HTMLElement;
    expect(within(preparacion).queryByText('Cliente aaaaaaaa')).not.toBeInTheDocument();
  });
});

describe('moverPedido', () => {
  it('una respuesta que acaba en otra página es una sesión terminada', async () => {
    const hacerFetch = jest.fn<typeof fetch>()

      .mockResolvedValue(respuesta({ status: 200, redirected: true, url: 'http://localhost/acceso/' }));

    const resultado = await moverPedido({ moveUrl: '/x/' }, 'ready', 't', '/panel/pedidos/', hacerFetch);

    expect(resultado).toEqual({ ok: false, razon: expect.stringContaining('sesión') });
  });

  it('sin red devuelve un motivo y no lanza', async () => {
    const hacerFetch = jest.fn<typeof fetch>().mockRejectedValue(new TypeError('fallo'));

    const resultado = await moverPedido({ moveUrl: '/x/' }, 'ready', 't', '/panel/pedidos/', hacerFetch);

    expect(resultado.ok).toBe(false);
  });
});
