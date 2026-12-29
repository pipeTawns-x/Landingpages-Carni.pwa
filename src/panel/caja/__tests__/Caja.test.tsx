import { afterEach, describe, expect, it, jest } from '@jest/globals';
import '@testing-library/jest-dom/jest-globals';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { crearApi, lineasParaServidor } from '../api';
import { Caja } from '../Caja';
import type { ApiCaja, ConfigCaja, CotizacionServidor, ProductoCaja, ResultadoRegistro } from '../tipos';

const BISTEC: ProductoCaja = {
  id: 7,
  name: 'Bistec',
  category: 'Res',
  price_per_kg: '200.00',
  list_price: null,
  price_unit: 'kg',
  unit_label: 'kg',
  sale_modes: ['money', 'weight', 'pieces'],
  asks_thickness: false,
  avg_piece_weight_kg: '0.150',
  thickness_default_in: null
};

/** The same cut with 10 % off today. */
const REBAJADO: ProductoCaja = { ...BISTEC, price_per_kg: '180.00', list_price: '200.00' };

function cotizacion(total: string, extra: Partial<CotizacionServidor> = {}): CotizacionServidor {
  return { total_mxn: total, total_usd: null, discount_mxn: '0.00', checks: [], lines: [], ...extra };
}

const INVITACION = 'https://wa.me/524441234567?text=Hola%20Ana';
const URL_PEDIDO = '/panel/ventas/pedidos/34da1628-0f2b-4a53-9f0a-7c1f0d6a1b22/';

const CONFIG: ConfigCaja = {
  currency: 'MXN',
  store: { name: 'Carnicería El Señor de La Misericordia', lines: ['Agua Marina 110', 'San Luis Potosí'], phone: '+52 444 271 5470' },
  channels: [
    ['mostrador', 'Mostrador'],
    ['whatsapp', 'WhatsApp']
  ],
  payments: [['efectivo', 'Efectivo']],
  deliveries: [
    ['pickup', 'Recoger en tienda'],
    ['delivery', 'Envío a domicilio']
  ],
  customer: null,
  privacy: '/privacidad/'
};

function hacerApi(extra: Partial<ApiCaja> = {}): ApiCaja {
  return {
    buscarProductos: jest.fn<ApiCaja['buscarProductos']>().mockResolvedValue([BISTEC]),
    buscarClientes: jest.fn<ApiCaja['buscarClientes']>().mockResolvedValue([]),
    buscarCuenta: jest.fn<ApiCaja['buscarCuenta']>().mockResolvedValue({ found: false }),
    cotizar: jest.fn<ApiCaja['cotizar']>().mockResolvedValue(null),
    cobrar: jest.fn<ApiCaja['cobrar']>().mockResolvedValue({ ok: true, order_url: URL_PEDIDO }),
    registrarCliente: jest.fn<ApiCaja['registrarCliente']>().mockResolvedValue({ ok: true, name: 'Ana Pérez', invitation: INVITACION }),
    ...extra
  };
}

describe('Caja', () => {
  it('searches the catalogue while typing, from two characters on', async () => {
    const api = hacerApi();
    render(<Caja api={api} config={CONFIG} />);

    await userEvent.type(screen.getByRole('combobox', { name: 'Buscar producto' }), 'b');
    await new Promise((r) => setTimeout(r, 250));
    expect(api.buscarProductos).not.toHaveBeenCalled();

    await userEvent.type(screen.getByRole('combobox', { name: 'Buscar producto' }), 'is');
    expect(await screen.findByRole('option', { name: /Bistec/ })).toBeInTheDocument();
    expect(api.buscarProductos).toHaveBeenCalledWith('bis');
  });

  it('picks the product with the keyboard, configures it and adds it to the ticket', async () => {
    const api = hacerApi();
    render(<Caja api={api} config={CONFIG} />);
    const buscador = screen.getByRole('combobox', { name: 'Buscar producto' });

    await userEvent.type(buscador, 'bis');
    await screen.findByRole('option', { name: /Bistec/ });
    await userEvent.keyboard('{ArrowDown}{Enter}');

    const forma = await screen.findByRole('form', { name: 'Configurar Bistec' });
    await userEvent.selectOptions(within(forma).getByLabelText('Unidad'), 'g');
    await userEvent.type(within(forma).getByLabelText('Cantidad'), '500');
    await userEvent.type(within(forma).getByLabelText('Cantidad'), '{Enter}');

    const ticket = screen.getByRole('list', { name: 'Productos del ticket' });
    expect(within(ticket).getByText('Bistec')).toBeInTheDocument();
    expect(within(ticket).getByLabelText('Cantidad de Bistec')).toHaveValue('500');
  });

  it('updates the total when the quantity changes and when a line is removed', async () => {
    const api = hacerApi();
    render(<Caja api={api} config={CONFIG} />);
    await userEvent.type(screen.getByRole('combobox', { name: 'Buscar producto' }), 'bis');
    await screen.findByRole('option', { name: /Bistec/ });
    await userEvent.keyboard('{ArrowDown}{Enter}');
    await userEvent.type(screen.getByLabelText('Cantidad'), '1{Enter}');
    expect(screen.getByTestId('total')).toHaveTextContent('$200.00');

    const cantidad = screen.getByLabelText('Cantidad de Bistec');
    await userEvent.clear(cantidad);
    await userEvent.type(cantidad, '2');
    expect(screen.getByTestId('total')).toHaveTextContent('$400.00');

    await userEvent.click(screen.getByRole('button', { name: 'Quitar Bistec' }));
    expect(screen.getByTestId('total')).toHaveTextContent('$0.00');
  });

  it('never passes the quote from before a change off as the total of the ticket', async () => {
    const cotizar = jest.fn<ApiCaja['cotizar']>().mockResolvedValueOnce(cotizacion('190.00')).mockReturnValue(new Promise(() => {}));
    render(<Caja api={hacerApi({ cotizar })} config={CONFIG} />);
    await userEvent.type(screen.getByRole('combobox', { name: 'Buscar producto' }), 'bis');
    await screen.findByRole('option', { name: /Bistec/ });
    await userEvent.keyboard('{ArrowDown}{Enter}');
    await userEvent.type(screen.getByLabelText('Cantidad'), '1{Enter}');
    expect(await screen.findByRole('button', { name: 'Cobrar $190.00' })).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText('Cantidad de Bistec'), '0');

    expect(screen.getByTestId('total')).toHaveTextContent('$2,000.00');
    expect(screen.getByRole('button', { name: 'Cobrar $2,000.00' })).toBeInTheDocument();
  });

  it('gives no total and takes no charge while a line has no readable amount', async () => {
    render(<Caja api={hacerApi()} config={CONFIG} />);
    await userEvent.type(screen.getByRole('combobox', { name: 'Buscar producto' }), 'bis');
    await screen.findByRole('option', { name: /Bistec/ });
    await userEvent.keyboard('{ArrowDown}{Enter}');
    await userEvent.type(screen.getByLabelText('Cantidad'), '1{Enter}');

    await userEvent.clear(screen.getByLabelText('Cantidad de Bistec'));

    expect(screen.getByTestId('total')).toHaveTextContent('—');
    expect(screen.getByRole('button', { name: 'Cobrar' })).toBeDisabled();
  });

  it('writes the thousands with a comma, as the ticket does', async () => {
    render(<Caja api={hacerApi()} config={CONFIG} />);
    await userEvent.type(screen.getByRole('combobox', { name: 'Buscar producto' }), 'bis');
    await screen.findByRole('option', { name: /Bistec/ });
    await userEvent.keyboard('{ArrowDown}{Enter}');
    await userEvent.type(screen.getByLabelText('Cantidad'), '8{Enter}');

    expect(within(screen.getByRole('list', { name: 'Productos del ticket' })).getByText('$1,600.00')).toBeInTheDocument();
    expect(screen.getByTestId('total')).toHaveTextContent('$1,600.00');
    expect(screen.getByRole('button', { name: 'Cobrar $1,600.00' })).toBeInTheDocument();
  });

  it('shows the total of the server once it answers', async () => {
    const api = hacerApi({ cotizar: jest.fn<ApiCaja['cotizar']>().mockResolvedValue(cotizacion('199.99')) });
    render(<Caja api={api} config={CONFIG} />);
    await userEvent.type(screen.getByRole('combobox', { name: 'Buscar producto' }), 'bis');
    await screen.findByRole('option', { name: /Bistec/ });
    await userEvent.keyboard('{ArrowDown}{Enter}');
    await userEvent.type(screen.getByLabelText('Cantidad'), '1{Enter}');

    await waitFor(() => expect(screen.getByTestId('total')).toHaveTextContent('$199.99'));
  });

  it('gives each line the amount the server closed it at, so the lines add up to the total', async () => {
    const lines = [{ line_total_mxn: '1350.08', discount_mxn: '150.01' }];
    const api = hacerApi({ cotizar: jest.fn<ApiCaja['cotizar']>().mockResolvedValue(cotizacion('1350.08', { discount_mxn: '150.01', lines })) });
    render(<Caja api={api} config={CONFIG} />);
    await userEvent.type(screen.getByRole('combobox', { name: 'Buscar producto' }), 'bis');
    await screen.findByRole('option', { name: /Bistec/ });
    await userEvent.keyboard('{ArrowDown}{Enter}');
    await userEvent.type(screen.getByLabelText('Cantidad'), '7.5{Enter}');

    const ticket = within(screen.getByRole('list', { name: 'Productos del ticket' }));
    expect(ticket.getByText('$1,500.00')).toBeInTheDocument();
    expect(await ticket.findByText('$1,350.08')).toBeInTheDocument();
    expect(ticket.getByText('Antes $1,500.09')).toBeInTheDocument();
  });

  it('asks for the address only for delivery', async () => {
    render(<Caja api={hacerApi()} config={CONFIG} />);
    expect(screen.queryByLabelText('Dirección de entrega')).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('radio', { name: 'Envío a domicilio' }));
    expect(screen.getByLabelText('Dirección de entrega')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('radio', { name: 'Recoger en tienda' }));
    expect(screen.queryByLabelText('Dirección de entrega')).not.toBeInTheDocument();
  });

  it('keeps what was typed and shows the server error by its field', async () => {
    const api = hacerApi({
      cobrar: jest.fn<ApiCaja['cobrar']>().mockResolvedValue({ ok: false, errors: { delivery_address: 'Un envío necesita la dirección de entrega.' } })
    });
    render(<Caja api={api} config={CONFIG} />);
    await userEvent.type(screen.getByRole('combobox', { name: 'Buscar producto' }), 'bis');
    await screen.findByRole('option', { name: /Bistec/ });
    await userEvent.keyboard('{ArrowDown}{Enter}');
    await userEvent.type(screen.getByLabelText('Cantidad'), '1{Enter}');
    await userEvent.click(screen.getByRole('radio', { name: 'Envío a domicilio' }));
    await userEvent.type(screen.getByLabelText('Nombre'), 'Ana');

    await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));

    expect(await screen.findByText('Un envío necesita la dirección de entrega.')).toBeInTheDocument();
    expect(screen.getByLabelText('Nombre')).toHaveValue('Ana');
    expect(api.cobrar).toHaveBeenCalledWith(expect.objectContaining({ delivery_type: 'delivery' }));
  });

  async function agregarBistec(cantidad = '500') {
    await userEvent.type(screen.getByRole('combobox', { name: 'Buscar producto' }), 'bis');
    await screen.findByRole('option', { name: /Bistec/ });
    await userEvent.keyboard('{ArrowDown}{Enter}');
    const forma = await screen.findByRole('form', { name: 'Configurar Bistec' });
    await userEvent.selectOptions(within(forma).getByLabelText('Unidad'), 'g');
    await userEvent.type(within(forma).getByLabelText('Cantidad'), `${cantidad}{Enter}`);
  }

  it('sends the same key on every try of a ticket and a new one for the next sale', async () => {
    const cobrar = jest
      .fn<ApiCaja['cobrar']>()
      .mockResolvedValueOnce({ ok: false, errors: { lines: 'No llegó.' } })
      .mockResolvedValue({ ok: true, paid: true, order_url: URL_PEDIDO });
    render(<Caja api={hacerApi({ cobrar })} config={CONFIG} />);
    await agregarBistec();

    await userEvent.click(screen.getByRole('button', { name: /^Cobrar/ }));
    await screen.findByText('No llegó.');
    await userEvent.click(screen.getByRole('button', { name: /^Cobrar/ }));
    await userEvent.click(await screen.findByRole('button', { name: 'Nueva venta' }));
    await agregarBistec();
    await userEvent.click(screen.getByRole('button', { name: /^Cobrar/ }));

    const claves = cobrar.mock.calls.map(([cuerpo]) => cuerpo.sale_key);
    expect(claves[0]).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
    expect(claves[1]).toBe(claves[0]);
    expect(claves[2]).not.toBe(claves[0]);
  });

  it('draws the configurator as a glass panel of its own', async () => {
    render(<Caja api={hacerApi()} config={CONFIG} />);
    await userEvent.type(screen.getByRole('combobox', { name: 'Buscar producto' }), 'bis');
    await screen.findByRole('option', { name: /Bistec/ });
    await userEvent.keyboard('{ArrowDown}{Enter}');

    expect(await screen.findByRole('form', { name: 'Configurar Bistec' })).toHaveClass('caja-configurador');
  });

  it('shows a clear empty state in the ticket until something is added', async () => {
    render(<Caja api={hacerApi()} config={CONFIG} />);
    const ticket = screen.getByRole('region', { name: 'Ticket' });
    expect(within(ticket).getByText(/El ticket está vacío/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Cobrar/ })).toBeDisabled();

    await agregarBistec();
    expect(within(ticket).queryByText(/El ticket está vacío/)).not.toBeInTheDocument();
  });

  it('describes each line with its weight and its price, and shows subtotal and total', async () => {
    const api = hacerApi({ cotizar: jest.fn<ApiCaja['cotizar']>().mockResolvedValue(cotizacion('99.50', { total_usd: '5.50' })) });
    render(<Caja api={api} config={CONFIG} />);
    await agregarBistec('500');

    const linea = within(screen.getByRole('list', { name: 'Productos del ticket' })).getByRole('listitem');
    expect(linea).toHaveTextContent('500 g');
    expect(linea).toHaveTextContent('$100.00');
    expect(screen.getByTestId('subtotal')).toHaveTextContent('$100.00');
    await waitFor(() => expect(screen.getByTestId('total')).toHaveTextContent('$99.50'));
    expect(screen.queryByText('Descuento')).not.toBeInTheDocument();
    expect(screen.getByTestId('total-usd')).toHaveTextContent('US$5.50');
  });

  it('keeps the pay button in a bar of its own so it is always reachable', async () => {
    render(<Caja api={hacerApi()} config={CONFIG} />);
    const barra = screen.getByTestId('barra-pago');
    expect(within(barra).getByRole('button', { name: /Cobrar/ })).toBeInTheDocument();
  });

  it('asks for the phone before the name, and the name is optional', async () => {
    const api = hacerApi();
    render(<Caja api={api} config={CONFIG} alCobrar={() => undefined} />);
    const telefono = screen.getByRole('combobox', { name: 'Teléfono' });
    const nombre = screen.getByLabelText('Nombre');
    expect(telefono.compareDocumentPosition(nombre) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

    await agregarBistec();
    await userEvent.type(telefono, '4441234567');
    await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));

    expect(api.cobrar).toHaveBeenCalledWith(expect.objectContaining({ customer_phone: '4441234567', customer_name: '' }));
  });

  it('lets the loyalty toggle be used with only the phone', async () => {
    const api = hacerApi();
    render(<Caja api={api} config={CONFIG} alCobrar={() => undefined} />);
    const puntos =screen.getByRole('checkbox', { name: /¿Quiere sus puntos\?/ });
    expect(puntos).toBeDisabled();

    await userEvent.type(screen.getByRole('combobox', { name: 'Teléfono' }), '4441234567');
    expect(puntos).toBeEnabled();
    await userEvent.click(puntos);
    await agregarBistec();
    await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));

    expect(api.cobrar).toHaveBeenCalledWith(expect.objectContaining({ wants_points: true, customer_phone: '4441234567' }));
  });

  it('keeps the toggle off until the phone has ten digits', async () => {
    render(<Caja api={hacerApi()} config={CONFIG} />);
    const puntos = screen.getByRole('checkbox', { name: /¿Quiere sus puntos\?/ });
    await userEvent.type(screen.getByRole('combobox', { name: 'Teléfono' }), '4441234');
    expect(puntos).toBeDisabled();
    await userEvent.type(screen.getByRole('combobox', { name: 'Teléfono' }), '567');
    expect(puntos).toBeEnabled();
  });

  it('prints what happened with the points, and opens the order only when asked', async () => {
    const alCobrar = jest.fn<(url: string) => void>();
    const api = hacerApi({
      cobrar: jest.fn<ApiCaja['cobrar']>().mockResolvedValue({ ok: true, order_url: URL_PEDIDO, points: { outcome: 'awarded_to_phone', points: 12 } })
    });
    render(<Caja api={api} config={CONFIG} alCobrar={alCobrar} />);
    await userEvent.type(screen.getByRole('combobox', { name: 'Teléfono' }), '444 123 4321');
    await userEvent.click(screen.getByRole('checkbox', { name: /¿Quiere sus puntos\?/ }));
    await agregarBistec();
    await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));

    expect(await screen.findByText('Se registraron 12 puntos al teléfono ···4321')).toBeInTheDocument();
    expect(alCobrar).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Ver pedido' }));
    expect(alCobrar).toHaveBeenCalledWith(URL_PEDIDO);
  });

  it('prints the number of the day the store gave to the sale', async () => {
    const api = hacerApi({ cobrar: jest.fn<ApiCaja['cobrar']>().mockResolvedValue({ ok: true, order_url: URL_PEDIDO, folio: '14' }) });
    render(<Caja api={api} config={CONFIG} />);
    await agregarBistec();
    await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));

    const ticket = await screen.findByRole('article', { name: 'Ticket' });
    expect(await within(ticket).findByText('#14')).toBeInTheDocument();
    expect(within(ticket).queryByText('#34da1628')).not.toBeInTheDocument();
  });

  it('prints the ticket of the sale and starts the next one empty, with the cursor in the search', async () => {
    const api = hacerApi();
    render(<Caja api={api} config={CONFIG} />);
    await agregarBistec();
    await userEvent.type(screen.getByRole('combobox', { name: 'Teléfono' }), '444 123 4321');
    await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));

    const ticket = await screen.findByRole('article', { name: 'Ticket' });
    expect(await within(ticket).findByText('#34da1628')).toBeInTheDocument();
    expect(within(ticket).getByText(/Bistec/)).toBeInTheDocument();
    expect(within(ticket).getByText('Efectivo, recoger en tienda')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Nueva venta' }));

    expect(screen.queryByRole('article', { name: 'Ticket' })).not.toBeInTheDocument();
    expect(screen.getByText(/El ticket está vacío/)).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: 'Teléfono' })).toHaveValue('');
    expect(screen.getByRole('combobox', { name: 'Buscar producto' })).toHaveFocus();
  });

  it('prints what the store charged, even when the sale goes before the quote', async () => {
    const linea = { quantity_kg: '0.500', pieces: null, unit_price: '190.00', line_total_mxn: '95.00', discount_mxn: '0.00' };
    const api = hacerApi({
      cotizar: jest.fn<ApiCaja['cotizar']>(() => new Promise(() => undefined)),
      cobrar: jest.fn<ApiCaja['cobrar']>().mockResolvedValue({ ok: true, order_url: URL_PEDIDO, quote: cotizacion('95.00', { lines: [linea] }) })
    });
    render(<Caja api={api} config={CONFIG} />);
    await agregarBistec();
    await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));

    const ticket = await screen.findByRole('article', { name: 'Ticket' });
    expect(await within(ticket).findAllByText(/95\.00/)).not.toHaveLength(0);
    expect(within(ticket).queryByText(/100\.00/)).not.toBeInTheDocument();
  });

  it('puts the printer away when the server refuses the sale, and keeps the ticket', async () => {
    const api = hacerApi({ cobrar: jest.fn<ApiCaja['cobrar']>().mockResolvedValue({ ok: false, errors: { lines: 'No hay stock.' } }) });
    render(<Caja api={api} config={CONFIG} />);
    await agregarBistec();
    await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));

    expect(await screen.findByText('No hay stock.')).toBeInTheDocument();
    expect(screen.queryByRole('article', { name: 'Ticket' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Cobrar/ })).toBeEnabled();
  });

  describe('the channel of the sale', () => {
    const elegirWhatsApp = () => userEvent.selectOptions(screen.getByLabelText('Canal'), 'whatsapp');

    it('charges at the counter and thanks on the paper once the server says it is paid', async () => {
      const api = hacerApi({ cobrar: jest.fn<ApiCaja['cobrar']>().mockResolvedValue({ ok: true, paid: true, order_url: URL_PEDIDO }) });
      render(<Caja api={api} config={CONFIG} />);
      await agregarBistec();
      await userEvent.click(screen.getByRole('button', { name: 'Cobrar $100.00' }));

      const ticket = await screen.findByRole('article', { name: 'Ticket' });
      expect(within(ticket).getByText('Gracias por tu compra')).toBeInTheDocument();
      expect(within(ticket).queryByText('Por cobrar')).not.toBeInTheDocument();
    });

    it('saves a WhatsApp order instead of charging it, and the paper says it is still to be paid', async () => {
      let contestar: (r: Awaited<ReturnType<ApiCaja['cobrar']>>) => void = () => undefined;
      const api = hacerApi({ cobrar: jest.fn<ApiCaja['cobrar']>(() => new Promise((r) => (contestar = r))) });
      render(<Caja api={api} config={CONFIG} />);
      await agregarBistec();
      expect(await screen.findByText('Total estimado; el servidor lo confirma al cobrar.')).toBeInTheDocument();
      await elegirWhatsApp();
      expect(screen.getByText('Total estimado; el servidor lo confirma al guardar.')).toBeInTheDocument();
      expect(screen.queryByRole('button', { name: /Cobrar/ })).not.toBeInTheDocument();
      await userEvent.click(screen.getByRole('button', { name: 'Guardar pedido' }));

      expect(screen.getByRole('button', { name: 'Guardando…' })).toBeDisabled();
      const impresora = screen.getByRole('dialog', { name: 'Guardando el pedido' });
      expect(within(impresora).getByRole('status')).toHaveTextContent('Guardando');

      await act(async () => contestar({ ok: true, paid: false, order_url: URL_PEDIDO }));
      const ticket = screen.getByRole('article', { name: 'Ticket' });
      expect(within(ticket).getByText('Por cobrar')).toBeInTheDocument();
      expect(within(ticket).queryByText('Gracias por tu compra')).not.toBeInTheDocument();
      expect(screen.getByRole('dialog', { name: 'Pedido guardado' })).toBeInTheDocument();
    });

    it('says the points of a WhatsApp order wait for its payment', async () => {
      const api = hacerApi({
        cobrar: jest.fn<ApiCaja['cobrar']>().mockResolvedValue({ ok: true, paid: false, order_url: URL_PEDIDO, points: { outcome: 'awarded_to_phone', points: 12 } })
      });
      render(<Caja api={api} config={CONFIG} />);
      await agregarBistec();
      await elegirWhatsApp();
      await userEvent.click(screen.getByRole('button', { name: 'Guardar pedido' }));

      expect(await screen.findByText('12 puntos se suman cuando se confirme el pago')).toBeInTheDocument();
    });

    it('asks to save, not to charge, a WhatsApp order out of the ordinary', async () => {
      const api = hacerApi({ cotizar: jest.fn<ApiCaja['cotizar']>().mockResolvedValue(cotizacion('199999800.00', { checks: ['Revisa el peso.'] })) });
      render(<Caja api={api} config={CONFIG} />);
      await agregarBistec('999999');
      await screen.findByText('Revisa el peso.');
      await elegirWhatsApp();
      await userEvent.click(screen.getByRole('button', { name: 'Guardar pedido' }));

      const pregunta = await screen.findByRole('dialog', { name: 'Revisa el ticket' });
      await userEvent.click(within(pregunta).getByRole('button', { name: 'Está bien, guardar pedido' }));
      expect(api.cobrar).toHaveBeenCalledWith(expect.objectContaining({ channel: 'whatsapp', reviewed: true }));
    });
  });

  it('does not send the loyalty request when the phone is erased afterwards', async () => {
    const api = hacerApi();
    render(<Caja api={api} config={CONFIG} alCobrar={() => undefined} />);
    const telefono = screen.getByRole('combobox', { name: 'Teléfono' });
    await userEvent.type(telefono, '4441234567');
    await userEvent.click(screen.getByRole('checkbox', { name: /¿Quiere sus puntos\?/ }));
    await userEvent.clear(telefono);
    await agregarBistec();
    await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));

    expect(api.cobrar).toHaveBeenCalledWith(expect.objectContaining({ wants_points: false }));
  });

  describe('a discount of today', () => {
    const conRebaja = (extra: Partial<ApiCaja> = {}) =>
      hacerApi({ buscarProductos: jest.fn<ApiCaja['buscarProductos']>().mockResolvedValue([REBAJADO]), ...extra });

    it('shows the price of today and the list price crossed out, in the search and in the settings', async () => {
      render(<Caja api={conRebaja()} config={CONFIG} />);
      await userEvent.type(screen.getByRole('combobox', { name: 'Buscar producto' }), 'bis');
      const opcion = await screen.findByRole('option', { name: /Bistec/ });
      expect(opcion).toHaveTextContent('Antes $200.00 $180.00 / kg');
      expect(within(opcion).getByText('Antes $200.00').tagName).toBe('S');

      await userEvent.keyboard('{ArrowDown}{Enter}');
      expect(await screen.findByRole('form', { name: 'Configurar Bistec' })).toHaveTextContent('Antes $200.00 $180.00 / kg');
    });

    it('says what the discount takes off before the server answers', async () => {
      render(<Caja api={conRebaja()} config={CONFIG} />);
      await agregarBistec('1000');

      const linea = within(screen.getByRole('list', { name: 'Productos del ticket' })).getByRole('listitem');
      expect(linea).toHaveTextContent('Antes $200.00 $180.00');
      expect(screen.getByTestId('subtotal')).toHaveTextContent('$200.00');
      expect(screen.getByTestId('descuento')).toHaveTextContent('-$20.00');
      expect(screen.getByTestId('total')).toHaveTextContent('$180.00');
    });

    it('takes the discount of the server, and the three figures always add up', async () => {
      const api = conRebaja({
        cotizar: jest.fn<ApiCaja['cotizar']>().mockResolvedValue(
          cotizacion('179.90', { discount_mxn: '20.05', lines: [{ line_total_mxn: '179.90', discount_mxn: '20.05' }] })
        )
      });
      render(<Caja api={api} config={CONFIG} />);
      await agregarBistec('1000');

      await waitFor(() => expect(screen.getByTestId('total')).toHaveTextContent('$179.90'));
      expect(screen.getByTestId('descuento')).toHaveTextContent('-$20.05');
      expect(screen.getByTestId('subtotal')).toHaveTextContent('$199.95');
      await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));

      const papel = await screen.findByRole('article', { name: 'Ticket' });
      expect(papel).toHaveTextContent('1000 g Bistec$199.95');
      expect(papel).toHaveTextContent('Descuento-$20.05');
      expect(papel).toHaveTextContent('Total$179.90');
    });
  });

  it('goes back to the search after adding a product, ready for the next one', async () => {
    render(<Caja api={hacerApi()} config={CONFIG} />);
    await agregarBistec();

    expect(screen.getByRole('combobox', { name: 'Buscar producto' })).toHaveFocus();
    expect(screen.getByRole('combobox', { name: 'Buscar producto' })).toHaveValue('');
  });

  it('prints the address of a delivery', async () => {
    render(<Caja api={hacerApi()} config={CONFIG} />);
    await agregarBistec();
    await userEvent.click(screen.getByRole('radio', { name: 'Envío a domicilio' }));
    await userEvent.type(screen.getByLabelText('Dirección de entrega'), 'Agua Marina 110');
    await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));

    const papel = await screen.findByRole('article', { name: 'Ticket' });
    expect(within(papel).getByText('Entregar en').nextElementSibling).toHaveTextContent('Agua Marina 110');
  });

  describe('charging in the other currency', () => {
    /** The button of the page's header (ventas/ventas.html): without the island, a link that reloads. */
    function hacerBoton(): HTMLAnchorElement {
      const boton = document.createElement('a');
      boton.href = '?currency=USD';
      boton.setAttribute('aria-label', 'Cobrar en USD');
      boton.setAttribute('data-caja-moneda', '');
      boton.innerHTML = '<span>Cobrar en</span><span data-caja-otra>USD</span>';
      document.body.append(boton);
      return boton;
    }

    async function conUnBistec(api: ApiCaja) {
      render(<Caja api={api} config={CONFIG} />);
      await userEvent.type(screen.getByRole('combobox', { name: 'Buscar producto' }), 'bis');
      await screen.findByRole('option', { name: /Bistec/ });
      await userEvent.keyboard('{ArrowDown}{Enter}');
      await userEvent.type(screen.getByLabelText('Cantidad'), '1{Enter}');
    }

    it('waits for the dollars of a ticket that has just changed', async () => {
      const boton = hacerBoton();
      const cotizar = jest.fn<ApiCaja['cotizar']>(async (lineas, moneda) =>
        lineas[0].amount === '10' ? new Promise(() => {}) : cotizacion('200.00', { total_usd: moneda === 'USD' ? '11.03' : null })
      );
      await conUnBistec(hacerApi({ cotizar }));
      await userEvent.click(boton);
      expect(await screen.findByTestId('total-usd')).toHaveTextContent('US$11.03');

      await userEvent.type(screen.getByLabelText('Cantidad de Bistec'), '0');

      expect(screen.getByTestId('total-usd')).toHaveTextContent('…');
      expect(screen.queryByRole('button', { name: /11\.03/ })).not.toBeInTheDocument();
      boton.remove();
    });

    it('keeps the ticket, quotes it again and offers the way back', async () => {
      const boton = hacerBoton();
      const cotizar = jest.fn<ApiCaja['cotizar']>(async (_lineas, moneda) => cotizacion('200.00', { total_usd: moneda === 'USD' ? '11.03' : null }));
      const api = hacerApi({ cotizar });
      await conUnBistec(api);

      await userEvent.click(boton);

      expect(screen.getByLabelText('Cantidad de Bistec')).toHaveValue('1');
      expect(await screen.findByTestId('total-usd')).toHaveTextContent('US$11.03');
      expect(boton).toHaveAccessibleName('Cobrar en MXN');
      expect(boton).toHaveTextContent('Cobrar enMXN');
      expect(boton).toHaveAttribute('href', '?currency=MXN');

      await userEvent.click(screen.getByRole('button', { name: 'Cobrar US$11.03' }));
      expect(api.cobrar).toHaveBeenCalledWith(expect.objectContaining({ currency: 'USD' }));
      const papel = await screen.findByRole('article', { name: 'Ticket' });
      expect(within(papel).getByText('$200.00', { selector: 'strong' })).toBeInTheDocument();
      expect(within(papel).getByText('US$11.03')).toBeInTheDocument();
      boton.remove();
    });

    it('starts the next sale in the currency of the page', async () => {
      const boton = hacerBoton();
      await conUnBistec(hacerApi());
      await userEvent.click(boton);
      await userEvent.click(screen.getByRole('button', { name: 'Cobrar $200.00' }));

      await userEvent.click(await screen.findByRole('button', { name: 'Nueva venta' }));

      expect(boton).toHaveAccessibleName('Cobrar en USD');
      boton.remove();
    });
  });

  it('asks the server for the number that was meant, however it was typed in the ticket', () => {
    const linea = { clave: 'l1', producto: BISTEC, mode: 'weight' as const, unit: 'kg' as const, thickness_in: null, note: '' };

    expect(lineasParaServidor([{ ...linea, amount: '1,5' }])[0].amount).toBe('1.5');
    expect(lineasParaServidor([{ ...linea, amount: '1,500' }])[0].amount).toBe('1500');
  });

  it('writes in words an amount typed with commas', async () => {
    render(<Caja api={hacerApi()} config={CONFIG} />);
    await userEvent.type(screen.getByRole('combobox', { name: 'Buscar producto' }), 'bis');
    await screen.findByRole('option', { name: /Bistec/ });
    await userEvent.keyboard('{ArrowDown}{Enter}');
    await userEvent.click(screen.getByRole('radio', { name: /precio/i }));
    await userEvent.type(screen.getByLabelText('Monto en pesos'), '1,500{Enter}');
    const cantidad = screen.getByLabelText('Cantidad de Bistec');
    await userEvent.clear(cantidad);
    await userEvent.type(cantidad, '2,500');

    expect(screen.getByText(/\$2,500\.00 en pesos/)).toBeInTheDocument();
    expect(screen.getByTestId('total')).toHaveTextContent('$2,500.00');
  });

  describe('a ticket out of the ordinary', () => {
    const AVISO = 'Bistec: 999,999 kg en una línea. Lo normal es hasta 30 kg.';

    it('asks before charging it, and charges only when the cashier says it is right', async () => {
      const api = hacerApi({ cotizar: jest.fn<ApiCaja['cotizar']>().mockResolvedValue(cotizacion('199999800.00', { checks: [AVISO] })) });
      render(<Caja api={api} config={CONFIG} />);
      await agregarBistec('999999');
      expect(await screen.findByText(AVISO)).toBeInTheDocument();

      await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));
      const pregunta = await screen.findByRole('dialog', { name: 'Revisa el ticket' });
      expect(pregunta).toHaveTextContent(AVISO);
      expect(api.cobrar).not.toHaveBeenCalled();

      await userEvent.click(within(pregunta).getByRole('button', { name: 'Corregir' }));
      expect(screen.queryByRole('dialog', { name: 'Revisa el ticket' })).not.toBeInTheDocument();
      expect(api.cobrar).not.toHaveBeenCalled();

      await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));
      await userEvent.click(await screen.findByRole('button', { name: 'Está bien, cobrar $199,999,800.00' }));
      expect(api.cobrar).toHaveBeenCalledWith(expect.objectContaining({ reviewed: true }));
      expect(await screen.findByRole('article', { name: 'Ticket' })).toBeInTheDocument();
    });

    it('asks too when only the server noticed it, at the charge', async () => {
      const api = hacerApi({
        cobrar: jest
          .fn<ApiCaja['cobrar']>()
          .mockResolvedValueOnce({ ok: false, errors: {}, checks: [AVISO] })
          .mockResolvedValueOnce({ ok: true, order_url: URL_PEDIDO })
      });
      render(<Caja api={api} config={CONFIG} />);
      await agregarBistec('999999');
      await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));

      expect(api.cobrar).toHaveBeenCalledWith(expect.objectContaining({ reviewed: false }));
      const pregunta = await screen.findByRole('dialog', { name: 'Revisa el ticket' });
      expect(screen.queryByRole('article', { name: 'Ticket' })).not.toBeInTheDocument();
      await userEvent.click(within(pregunta).getByRole('button', { name: /Está bien, cobrar/ }));

      expect(api.cobrar).toHaveBeenLastCalledWith(expect.objectContaining({ reviewed: true }));
      expect(await screen.findByRole('article', { name: 'Ticket' })).toBeInTheDocument();
    });
  });

  describe('web account by phone (R12)', () => {
    const CUENTA = { found: true as const, masked_name: 'Ma*** C.', token: 'tok-1' };

    async function buscar(api: ApiCaja, telefono = '4441234567') {
      render(<Caja api={api} config={CONFIG} alCobrar={() => undefined} />);
      await userEvent.type(screen.getByRole('combobox', { name: 'Teléfono' }), telefono);
      await userEvent.click(screen.getByRole('button', { name: 'Buscar cuenta' }));
    }

    it('offers the optional identifier with its hint, and searches only with a valid phone', async () => {
      const api = hacerApi();
      render(<Caja api={api} config={CONFIG} />);
      expect(screen.getByText('Identificador de usuario')).toBeInTheDocument();
      expect(screen.getByText('Busca su cuenta web con el teléfono de arriba')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Buscar cuenta' })).toBeDisabled();
      await userEvent.type(screen.getByRole('combobox', { name: 'Teléfono' }), '4441234567');
      expect(screen.getByRole('button', { name: 'Buscar cuenta' })).toBeEnabled();
    });

    it('shows the masked name and asks the cashier to confirm it with the customer', async () => {
      const api = hacerApi({ buscarCuenta: jest.fn<ApiCaja['buscarCuenta']>().mockResolvedValue(CUENTA) });
      await buscar(api);
      expect(await screen.findByText('Cuenta web: Ma*** C. — confírmalo con el cliente')).toBeInTheDocument();
      expect(screen.getByRole('checkbox', { name: 'El cliente confirmó que es su cuenta' })).not.toBeChecked();
      expect(api.buscarCuenta).toHaveBeenCalledWith('4441234567');
    });

    it('says the points stay on the phone when there is no account', async () => {
      await buscar(hacerApi());
      expect(await screen.findByText('Sin cuenta web: los puntos quedan en el teléfono')).toBeInTheDocument();
      expect(screen.queryByRole('checkbox', { name: 'El cliente confirmó que es su cuenta' })).not.toBeInTheDocument();
    });

    it('sends the token only after the cashier confirmed the account', async () => {
      const api = hacerApi({ buscarCuenta: jest.fn<ApiCaja['buscarCuenta']>().mockResolvedValue(CUENTA) });
      await buscar(api);
      await screen.findByText(/Cuenta web/);
      await userEvent.click(screen.getByRole('checkbox', { name: /¿Quiere sus puntos\?/ }));
      await agregarBistec();
      await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));
      const sinConfirmar = (api.cobrar as jest.Mock).mock.calls[0][0] as Record<string, unknown>;
      expect(sinConfirmar).not.toHaveProperty('account_token');
      expect(sinConfirmar).not.toHaveProperty('account_confirmed');
    });

    it('adds account_token and account_confirmed when confirmed', async () => {
      const api = hacerApi({ buscarCuenta: jest.fn<ApiCaja['buscarCuenta']>().mockResolvedValue(CUENTA) });
      await buscar(api);
      await screen.findByText(/Cuenta web/);
      await userEvent.click(screen.getByRole('checkbox', { name: 'El cliente confirmó que es su cuenta' }));
      await userEvent.click(screen.getByRole('checkbox', { name: /¿Quiere sus puntos\?/ }));
      await agregarBistec();
      await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));
      expect(api.cobrar).toHaveBeenCalledWith(expect.objectContaining({ wants_points: true, account_token: 'tok-1', account_confirmed: true }));
    });

    it('clears the match and the confirmation when the phone is edited', async () => {
      const api = hacerApi({ buscarCuenta: jest.fn<ApiCaja['buscarCuenta']>().mockResolvedValue(CUENTA) });
      await buscar(api);
      await userEvent.click(await screen.findByRole('checkbox', { name: 'El cliente confirmó que es su cuenta' }));
      await userEvent.type(screen.getByRole('combobox', { name: 'Teléfono' }), '1');
      expect(screen.queryByText(/Cuenta web/)).not.toBeInTheDocument();
      expect(screen.queryByRole('checkbox', { name: 'El cliente confirmó que es su cuenta' })).not.toBeInTheDocument();
      await userEvent.click(screen.getByRole('checkbox', { name: /¿Quiere sus puntos\?/ }));
      await agregarBistec();
      await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));
      expect(api.cobrar).toHaveBeenCalledWith(expect.not.objectContaining({ account_token: expect.anything() }));
    });

    it('does not say there is no account when the search itself failed', async () => {
      const api = hacerApi({ buscarCuenta: jest.fn<ApiCaja['buscarCuenta']>().mockResolvedValue(null) });
      await buscar(api);

      expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo buscar la cuenta');
      expect(screen.queryByText(/Sin cuenta web/)).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: 'Registrar cliente' })).not.toBeInTheDocument();
    });

    it('names the masked account on the ticket line when the points were credited to it', async () => {
      const api = hacerApi({
        buscarCuenta: jest.fn<ApiCaja['buscarCuenta']>().mockResolvedValue(CUENTA),
        cobrar: jest.fn<ApiCaja['cobrar']>().mockResolvedValue({ ok: true, order_url: URL_PEDIDO, points: { outcome: 'credited_to_account', points: 5 } })
      });
      await buscar(api);
      await userEvent.click(await screen.findByRole('checkbox', { name: 'El cliente confirmó que es su cuenta' }));
      await userEvent.click(screen.getByRole('checkbox', { name: /¿Quiere sus puntos\?/ }));
      await agregarBistec();
      await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));
      expect(await screen.findByText('Se abonaron 5 puntos a la cuenta Ma*** C.')).toBeInTheDocument();
    });
  });

  describe('a customer with no web account', () => {
    const REGISTRAR = { name: 'Registrar cliente' };
    const registrarCon = (respuesta: ResultadoRegistro) =>
      hacerApi({ registrarCliente: jest.fn<ApiCaja['registrarCliente']>().mockResolvedValue(respuesta) });

    async function sinCuenta(api: ApiCaja, nombre = 'Ana Pérez') {
      render(<Caja api={api} config={CONFIG} alCobrar={() => undefined} />);
      await agregarBistec();
      await userEvent.type(screen.getByRole('combobox', { name: 'Teléfono' }), '444 123 4567');
      if (nombre) await userEvent.type(screen.getByLabelText('Nombre'), nombre);
      await userEvent.click(screen.getByRole('button', { name: 'Buscar cuenta' }));
      await screen.findByText('Sin cuenta web: los puntos quedan en el teléfono');
    }

    it('is signed up with the name and the phone of the ticket, which stays open', async () => {
      const api = hacerApi();
      await sinCuenta(api);
      await userEvent.click(screen.getByRole('checkbox', { name: /aceptó el aviso de privacidad/ }));
      await userEvent.click(screen.getByRole('button', REGISTRAR));

      expect(api.registrarCliente).toHaveBeenCalledWith({ nombre: 'Ana Pérez', whatsapp: '444 123 4567', aviso: true });
      expect(await screen.findByText('Cliente registrado: Ana Pérez')).toBeInTheDocument();
      const invitacion = screen.getByRole('link', { name: /Enviar invitación/ });
      expect(invitacion).toHaveAttribute('href', INVITACION);
      expect(invitacion).toHaveAttribute('target', '_blank');
      expect(invitacion).toHaveAttribute('rel', 'noopener noreferrer');
      expect(screen.queryByRole('button', REGISTRAR)).not.toBeInTheDocument();
      expect(within(screen.getByRole('list', { name: 'Productos del ticket' })).getByText('Bistec')).toBeInTheDocument();
    });

    it('can read the privacy notice in another tab before accepting it', async () => {
      await sinCuenta(hacerApi());
      const aviso = screen.getByRole('link', { name: 'aviso de privacidad' });
      expect(aviso).toHaveAttribute('href', '/privacidad/');
      expect(aviso).toHaveAttribute('target', '_blank');
      expect(screen.getByRole('checkbox', { name: /aceptó el aviso de privacidad/ })).not.toBeChecked();
    });

    it('hears from the server what is missing', async () => {
      const errors = { nombre: 'Escribe el nombre del cliente.', aviso: 'Falta que el cliente acepte el aviso de privacidad.' };
      const api = registrarCon({ ok: false, errors, owner: null });
      await sinCuenta(api, '');
      await userEvent.click(screen.getByRole('button', REGISTRAR));

      expect(api.registrarCliente).toHaveBeenCalledWith({ nombre: '', whatsapp: '444 123 4567', aviso: false });
      expect(await screen.findByText(errors.nombre)).toBeInTheDocument();
      expect(screen.getByText(errors.aviso)).toBeInTheDocument();
      expect(screen.queryByRole('link', { name: /Enviar invitación/ })).not.toBeInTheDocument();
    });

    it('stops saying what is missing as each thing is corrected', async () => {
      const errors = { nombre: 'Escribe el nombre del cliente.', aviso: 'Falta que el cliente acepte el aviso de privacidad.' };
      await sinCuenta(registrarCon({ ok: false, errors, owner: null }), '');
      await userEvent.click(screen.getByRole('button', REGISTRAR));
      await screen.findByText(errors.nombre);

      await userEvent.type(screen.getByLabelText('Nombre'), 'Ana');
      expect(screen.queryByText(errors.nombre)).not.toBeInTheDocument();
      expect(screen.getByText(errors.aviso)).toBeInTheDocument();
      await userEvent.click(screen.getByRole('checkbox', { name: /aceptó el aviso de privacidad/ }));
      expect(screen.queryByText(errors.aviso)).not.toBeInTheDocument();
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    });

    it('who already gave that number goes on the ticket instead of being typed again', async () => {
      await sinCuenta(registrarCon({ ok: false, errors: { whatsapp: 'Ese WhatsApp ya está registrado.' }, owner: 'Ana Ramírez' }), 'Ana');
      await userEvent.click(screen.getByRole('button', REGISTRAR));

      expect(await screen.findByText('Ese número ya es de Ana Ramírez.')).toBeInTheDocument();
      await userEvent.click(screen.getByRole('button', { name: 'Usar su registro' }));
      expect(screen.getByLabelText('Nombre')).toHaveValue('Ana Ramírez');
      expect(screen.queryByText('Ese número ya es de Ana Ramírez.')).not.toBeInTheDocument();
    });

    it('is told when the server could not be reached, and can try again', async () => {
      const api = hacerApi({ registrarCliente: jest.fn<ApiCaja['registrarCliente']>().mockRejectedValue(new Error('sin red')) });
      await sinCuenta(api);
      await userEvent.click(screen.getByRole('button', REGISTRAR));

      expect(await screen.findByText('No se pudo registrar al cliente. Inténtalo de nuevo.')).toBeInTheDocument();
      expect(screen.getByRole('button', REGISTRAR)).toBeEnabled();
    });

    it('is only offered once the search found no account', async () => {
      const cuenta = { found: true as const, masked_name: 'Ma*** C.', token: 'tok-1' };
      render(<Caja api={hacerApi({ buscarCuenta: jest.fn<ApiCaja['buscarCuenta']>().mockResolvedValue(cuenta) })} config={CONFIG} />);
      await userEvent.type(screen.getByRole('combobox', { name: 'Teléfono' }), '4441234567');
      expect(screen.queryByRole('button', REGISTRAR)).not.toBeInTheDocument();
      await userEvent.click(screen.getByRole('button', { name: 'Buscar cuenta' }));
      await screen.findByText(/Cuenta web/);
      expect(screen.queryByRole('button', REGISTRAR)).not.toBeInTheDocument();
    });
  });

  it('starts with the customer the server put on the ticket, and the next sale with nobody', async () => {
    render(<Caja api={hacerApi()} config={{ ...CONFIG, customer: { name: 'Ana Ramírez', phone: '4441234567' } }} />);
    expect(screen.getByLabelText('Nombre')).toHaveValue('Ana Ramírez');
    expect(screen.getByRole('combobox', { name: 'Teléfono' })).toHaveValue('4441234567');

    await agregarBistec();
    await userEvent.click(screen.getByRole('button', { name: /Cobrar/ }));
    await userEvent.click(await screen.findByRole('button', { name: 'Nueva venta' }));
    expect(screen.getByLabelText('Nombre')).toHaveValue('');
    expect(screen.getByRole('combobox', { name: 'Teléfono' })).toHaveValue('');
  });
});

const RUTAS = { buscar: '', cliente: '', cuenta: '', cotizar: '', cobrar: '', alta: '/panel/clientes/alta/', csrf: () => 'token' };

describe('charging a sale', () => {
  const anterior = globalThis.fetch;
  afterEach(() => {
    globalThis.fetch = anterior;
  });

  it.each([
    ['mostrador', 'Cobrar'],
    ['whatsapp', 'Guardar pedido']
  ])('says to try again, as the sale is not repeated, when the answer never arrived (%s)', async (channel, boton) => {
    globalThis.fetch = jest.fn<typeof fetch>().mockRejectedValue(new TypeError('Failed to fetch'));
    const respuesta = await crearApi(RUTAS).cobrar({ channel });

    expect(respuesta).toEqual({ ok: false, errors: { lines: `No llegó la respuesta de la tienda. Vuelve a tocar «${boton}» en este mismo ticket: la venta no se repite.` } });
  });

  it.each([500, 502, 503])('says the same when the server answers %i', async (status) => {
    globalThis.fetch = jest.fn<typeof fetch>().mockResolvedValue({ ok: false, status, json: async () => ({ errors: { lines: 'x' } }) } as Response);

    expect(await crearApi(RUTAS).cobrar({ channel: 'mostrador' })).toEqual({ ok: false, errors: { lines: expect.stringMatching(/la venta no se repite/) } });
  });

  it('takes a page instead of data (a session that ended) as a sale that was not made', async () => {
    const pagina = { ok: true, status: 200, json: () => Promise.reject(new Error('html')) } as unknown as Response;
    globalThis.fetch = jest.fn<typeof fetch>().mockResolvedValue(pagina);
    const respuesta = await crearApi(RUTAS).cobrar({});

    expect(respuesta).toEqual({ ok: false, errors: { lines: expect.stringMatching(/Entra otra vez y repítela/) } });
  });

  it('brings the order and the numbers the store charged', async () => {
    const datos = { ok: true, paid: false, order_url: URL_PEDIDO, quote: cotizacion('95.00') };
    globalThis.fetch = jest.fn<typeof fetch>().mockResolvedValue({ ok: true, status: 200, json: async () => datos } as Response);

    expect(await crearApi(RUTAS).cobrar({})).toEqual(datos);
  });
});

describe('signing a customer up', () => {
  const anterior = globalThis.fetch;
  const contesta = (status: number, cuerpo: unknown) => {
    const pedir = jest.fn<typeof fetch>().mockResolvedValue({ ok: status < 400, status, json: async () => cuerpo } as Response);
    globalThis.fetch = pedir;
    return pedir;
  };
  afterEach(() => {
    globalThis.fetch = anterior;
  });

  it('sends the fields of the form of the page, and says it wants data', async () => {
    const pedir = contesta(200, { name: 'Ana Pérez', invitation: INVITACION });
    const respuesta = await crearApi(RUTAS).registrarCliente({ nombre: 'Ana Pérez', whatsapp: '444 123 4567', aviso: true });

    expect(respuesta).toEqual({ ok: true, name: 'Ana Pérez', invitation: INVITACION });
    const [url, opciones] = pedir.mock.calls[0];
    expect(url).toBe('/panel/clientes/alta/');
    expect(opciones?.method).toBe('POST');
    expect(opciones?.headers).toEqual({ 'X-Requested-With': 'XMLHttpRequest', 'X-CSRFToken': 'token' });
    expect(String(opciones?.body)).toBe('nombre=Ana+P%C3%A9rez&whatsapp=444+123+4567&aviso=on');
  });

  it('does not say the notice was accepted when it was not', async () => {
    const pedir = contesta(422, { errors: { aviso: 'Falta.' }, owner: null });
    const respuesta = await crearApi(RUTAS).registrarCliente({ nombre: 'Ana', whatsapp: '4441234567', aviso: false });

    expect(respuesta).toEqual({ ok: false, errors: { aviso: 'Falta.' }, owner: null });
    expect(String(pedir.mock.calls[0][1]?.body)).toBe('nombre=Ana&whatsapp=4441234567');
  });

  it('takes a page instead of data (a session that ended) as a failure', async () => {
    const pagina = { ok: true, status: 200, json: () => Promise.reject(new Error('html')) } as unknown as Response;
    globalThis.fetch = jest.fn<typeof fetch>().mockResolvedValue(pagina);
    const respuesta = await crearApi(RUTAS).registrarCliente({ nombre: 'Ana', whatsapp: '4441234567', aviso: true });

    expect(respuesta.ok).toBe(false);
  });
});
