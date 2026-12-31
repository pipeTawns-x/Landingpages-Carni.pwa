import '@testing-library/jest-dom/jest-globals';
import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { api } from '@src/lib/api';
import { cuadroDe, NO_SE_ABRE } from '../foto';
import type { Recurso } from '../hooks';
import { TarjetaNivel } from '@src/components/TarjetaNivel/TarjetaNivel';
import { Perfil } from '../Perfil';
import type { Cuenta, Resumen } from '../tipos';

jest.mock('@src/lib/api', () => ({ api: { get: jest.fn(), post: jest.fn(), put: jest.fn(), delete: jest.fn() } }));

type Llamada = jest.Mock<(...args: unknown[]) => Promise<unknown>>;
const put = api.put as unknown as Llamada;
const borrar = api.delete as unknown as Llamada;
const recargar = jest.fn();

const CUENTA: Cuenta = {
  nombre: 'Carla Villar',
  correo: 'carla@example.com',
  telefono: null,
  puntos: 1520,
  nivel: 'Nivel 2',
  lugar_del_nivel: 2,
  foto: null,
  ubicacion: 'San Luis Potosí',
  papel: null,
  trabaja_en_la_tienda: false
};
const SEMANA: Resumen['semana'] = {
  gastado: '6000.00',
  nivel: 'Nivel 2',
  siguiente: { nombre: 'Nivel 3', desde: '10000.00', falta: '4000.00' },
  termina: '2027-01-03'
};
const listo = <T,>(datos: T): Recurso<T> => ({ estado: 'listo', datos, recargar }) as unknown as Recurso<T>;
const resumen = (cambio: Partial<Resumen['semana']> = {}): Recurso<Resumen> =>
  listo({ semana: { ...SEMANA, ...cambio }, favoritos: [], meses: [] } as Resumen);

beforeEach(() => {
  jest.resetAllMocks();
});

describe('the square of a photo', () => {
  it.each([
    [400, 400, { x: 0, y: 0, lado: 400 }],
    [1000, 400, { x: 300, y: 0, lado: 400 }],
    [400, 1000, { x: 0, y: 210, lado: 400 }]
  ])('of %i × %i keeps the short side, and more of the top than of the bottom', (ancho, alto, cuadro) => {
    expect(cuadroDe(ancho, alto)).toEqual(cuadro);
  });
});

describe('the photo of the profile', () => {
  const pincel = { fillRect: jest.fn(), drawImage: jest.fn() };
  const global_ = globalThis as { createImageBitmap?: unknown };

  beforeEach(() => {
    global_.createImageBitmap = async () => ({ width: 1000, height: 400, close: () => undefined });
    jest.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(pincel as never);
    jest
      .spyOn(HTMLCanvasElement.prototype, 'toBlob')
      .mockImplementation((alTener, tipo) => alTener(new Blob(['foto'], { type: tipo })));
    put.mockResolvedValue({ data: {} });
    borrar.mockResolvedValue({ data: {} });
  });
  afterEach(() => {
    jest.restoreAllMocks();
    delete global_.createImageBitmap;
  });

  const elige = () =>
    act(async () => void fireEvent.change(screen.getByLabelText('Elegir una foto'), { target: { files: [new File(['x'], 'yo.png')] } }));

  it('goes out as a small square JPEG, and the account is read again', async () => {
    render(<Perfil cuenta={listo(CUENTA)} />);
    expect(screen.getByText('CV')).toBeInTheDocument();
    await elige();

    expect(pincel.drawImage).toHaveBeenCalledWith(expect.anything(), 300, 0, 400, 400, 0, 0, 256, 256);
    expect(put).toHaveBeenCalledWith('cuenta/foto/', expect.any(Blob), { headers: { 'Content-Type': 'image/jpeg' } });
    expect(recargar).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('status')).toHaveTextContent('Tu foto quedó guardada.');
  });

  it('says so when the browser cannot open the file, and sends nothing', async () => {
    global_.createImageBitmap = () => Promise.reject(new Error('InvalidStateError'));
    render(<Perfil cuenta={listo(CUENTA)} />);
    await elige();

    expect(screen.getByRole('alert')).toHaveTextContent(NO_SE_ABRE);
    expect(put).not.toHaveBeenCalled();
  });

  it('gives the words of the store when it refuses the photo', async () => {
    put.mockRejectedValue(Object.assign(new Error('413'), { response: { status: 413, data: { detail: 'Esa foto pesa demasiado.' } } }));
    render(<Perfil cuenta={listo(CUENTA)} />);
    await elige();
    expect(screen.getByRole('alert')).toHaveTextContent('Esa foto pesa demasiado.');
  });

  it('can be taken off, only when there is one', async () => {
    const { rerender } = render(<Perfil cuenta={listo(CUENTA)} />);
    expect(screen.queryByRole('button', { name: 'Quitar' })).not.toBeInTheDocument();

    rerender(<Perfil cuenta={listo({ ...CUENTA, foto: '/api/v1/cuenta/foto/?v=1' })} />);
    expect(screen.getByRole('img', { name: 'Tu foto' })).toHaveAttribute('src', '/api/v1/cuenta/foto/?v=1');
    await act(async () => void fireEvent.click(screen.getByRole('button', { name: 'Quitar' })));
    expect(borrar).toHaveBeenCalledWith('cuenta/foto/');
  });
});

describe('the card of the level', () => {
  const cara = (texto: string) => screen.getByText(texto).closest('.nivel__cara');

  it('turns over with its button, and only the side in view is read aloud', async () => {
    render(<TarjetaNivel cuenta={CUENTA} resumen={resumen()} />);
    expect(cara('Nivel 2')).toHaveAttribute('aria-hidden', 'false');
    expect(cara('1,520')).toHaveAttribute('aria-hidden', 'true');

    await act(async () => void fireEvent.click(screen.getByRole('button', { name: 'Ver tus puntos y lo que te falta' })));

    expect(cara('1,520')).toHaveAttribute('aria-hidden', 'false');
    expect(cara('1,520')).toHaveTextContent('Te faltan $4,000.00 para Nivel 3');
    expect(screen.getByRole('button', { name: 'Ver tu nivel' })).toBeInTheDocument();
  });

  it.each([
    [null, 'papel'],
    [1, 'cobre'],
    [2, 'plata'],
    [3, 'oro'],
    [5, 'oro']
  ])('the level in place %s is made of %s', (lugar, metal) => {
    const { container } = render(<TarjetaNivel cuenta={{ ...CUENTA, lugar_del_nivel: lugar }} resumen={resumen()} />);
    expect(container.querySelector('.nivel')).toHaveAttribute('data-metal', metal);
  });

  it('says there is nothing above the highest level', () => {
    render(<TarjetaNivel cuenta={CUENTA} resumen={resumen({ siguiente: null })} />);
    expect(screen.getByText('Ya estás en el nivel más alto.')).toBeInTheDocument();
  });
});
