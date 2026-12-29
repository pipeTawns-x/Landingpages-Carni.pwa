import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';
import '@testing-library/jest-dom/jest-globals';
import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { Impresora, avanceDelPapel, type VentaImpresa } from '../Impresora';

const VENTA: VentaImpresa = {
  fecha: new Date('2026-12-22T20:41:00-06:00'),
  cliente: 'Doña Meche',
  pago: 'Efectivo',
  entrega: 'Recoger en tienda',
  direccion: '',
  lineas: [
    { clave: 'l1', texto: '1.5 kg Arrachera', importe: '405.00' },
    { clave: 'l2', texto: '2 piezas Tomahawk', importe: null }
  ],
  descuento: '40.50',
  total: '364.50'
};
const TIENDA = { name: 'Carnicería El Señor de La Misericordia', lines: ['Agua Marina 110'], phone: '+52 444 271 5470' };
const PEDIDO = { url: '/panel/ventas/pedidos/34da1628-0f2b-4a53-9f0a-7c1f0d6a1b22/', folio: '14', codigo: '34da1628' };

describe('Impresora', () => {
  const onTerminar = jest.fn();
  const onVerPedido = jest.fn<(url: string) => void>();
  const pintar = (pedido: typeof PEDIDO | null, aviso?: string) => (
    <Impresora venta={VENTA} tienda={TIENDA} pedido={pedido} aviso={aviso} onTerminar={onTerminar} onVerPedido={onVerPedido} />
  );

  beforeEach(() => {
    jest.useFakeTimers();
    onTerminar.mockClear();
    onVerPedido.mockClear();
  });
  afterEach(() => {
    jest.useRealTimers();
  });

  it('mientras se cobra no deja salir ni imprimir', () => {
    render(pintar(null));

    expect(screen.getByRole('status')).toHaveTextContent('Cobrando');
    for (const nombre of ['Nueva venta', 'Imprimir', 'Ver pedido']) expect(screen.getByRole('button', { name: nombre })).toBeDisabled();
    fireEvent(screen.getByRole('dialog', { name: 'Cobrando la venta' }), new Event('cancel', { cancelable: true }));
    expect(onTerminar).not.toHaveBeenCalled();
  });

  it('con el pedido registrado saca el papel y deja atender al siguiente sin esperar', () => {
    const { rerender } = render(pintar(null));
    rerender(pintar(PEDIDO));

    expect(screen.getByRole('status')).toHaveTextContent('Imprimiendo');
    expect(screen.getByRole('button', { name: 'Nueva venta' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Nueva venta' })).toHaveFocus();
    act(() => {
      jest.advanceTimersByTime(3000);
    });
    expect(screen.getByRole('status')).toHaveTextContent('Jala el ticket');
    expect(screen.getByRole('article', { name: 'Ticket' }).parentElement).toHaveAttribute('data-jala');
    fireEvent.click(screen.getByRole('button', { name: 'Ver pedido' }));
    expect(onVerPedido).toHaveBeenCalledWith(PEDIDO.url);
    fireEvent(screen.getByRole('dialog', { name: 'Venta registrada' }), new Event('cancel', { cancelable: true }));
    expect(onTerminar).toHaveBeenCalledTimes(1);
  });

  it('el ticket lleva la tienda, el pedido, lo vendido, el descuento, el total y los puntos', () => {
    render(pintar(PEDIDO, 'Se registraron 12 puntos'));
    const ticket = within(screen.getByRole('article', { name: 'Ticket' }));

    for (const texto of [TIENDA.name, '#14', 'Doña Meche', '1.5 kg Arrachera', '$405.00', '2 piezas Tomahawk', '-$40.50', '$364.50', 'Efectivo, recoger en tienda', 'Se registraron 12 puntos'])
      expect(ticket.getByText(texto)).toBeInTheDocument();
    expect(ticket.getByText(/22 dic 2026/)).toBeInTheDocument();
  });

  it('un ticket más largo que la pantalla se desplaza con el dedo, no se jala', () => {
    const alto = jest.spyOn(HTMLElement.prototype, 'scrollHeight', 'get').mockReturnValue(900);
    render(pintar(PEDIDO));

    act(() => {
      jest.advanceTimersByTime(3000);
    });
    expect(screen.getByRole('status')).toHaveTextContent('Listo');
    expect(screen.getByRole('article', { name: 'Ticket' }).parentElement).not.toHaveAttribute('data-jala');
    alto.mockRestore();
  });

  it('imprime en papel de verdad', () => {
    const imprimir = jest.spyOn(window, 'print').mockImplementation(() => undefined);
    render(pintar(PEDIDO));

    fireEvent.click(screen.getByRole('button', { name: 'Imprimir' }));
    expect(imprimir).toHaveBeenCalledTimes(1);
    imprimir.mockRestore();
  });
});

describe('avanceDelPapel', () => {
  it('sale renglón por renglón, de adentro hacia afuera y sin regresarse', () => {
    const { y, times } = avanceDelPapel(10);

    expect(y).toHaveLength(times.length);
    expect(parseFloat(y[0])).toBe(-101);
    expect(parseFloat(y[y.length - 1])).toBeCloseTo(0);
    expect(times[times.length - 1]).toBe(1);
    expect([...times].sort((a, b) => a - b)).toEqual(times);
    expect(y.map(parseFloat).every((valor, n, todos) => n === 0 || valor >= todos[n - 1])).toBe(true);
  });
});
