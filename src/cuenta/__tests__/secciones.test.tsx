import '@testing-library/jest-dom/jest-globals';
import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';
import { act, fireEvent, screen, within } from '@testing-library/react';
import { api } from '@src/lib/api';
import { abrirMiCuenta } from '../montar';

jest.mock('@src/lib/api', () => ({ api: { get: jest.fn(), post: jest.fn(), put: jest.fn(), delete: jest.fn() } }));

type Llamada = jest.Mock<(...args: unknown[]) => Promise<unknown>>;
const get = api.get as unknown as Llamada;
const post = api.post as unknown as Llamada;
const put = api.put as unknown as Llamada;
const borrar = api.delete as unknown as Llamada;

// The answers below follow the contract of «Mi cuenta» word by word.
const CUENTA = {
  nombre: 'Ana López',
  correo: 'ana@example.com',
  telefono: '*** *** 1234',
  puntos: 120,
  nivel: 'Bronce',
  lugar_del_nivel: 1,
  foto: null,
  ubicacion: 'San Luis Potosí',
  trabaja_en_la_tienda: true
};
const compra = (id: string, total: string, articulos = '1 kg Rib Eye') => ({
  id,
  folio: id.slice(0, 8),
  fecha: '2026-12-28T13:05:00-06:00',
  canal: 'en línea',
  estado: 'Entregado',
  cancelada: false,
  avance: null,
  articulos,
  total
});
const PRIMERAS = {
  total: 2,
  siguiente: 'http://localhost/api/v1/cuenta/compras/?cuantos=10&despues=cD0y',
  anterior: null,
  compras: [compra('aaaaaaaa-0000', '395.00')]
};
const RESTO = { total: 2, siguiente: null, anterior: null, compras: [compra('bbbbbbbb-0000', '1520.50', '2 kg Arrachera')] };
const DETALLE = {
  ...compra('aaaaaaaa-0000', '395.00'),
  renglones: [
    { producto: 7, nombre: 'Rib Eye', cantidad: '1.000', unidad: 'kg', importe: '395.00', url: '/productos/7/' },
    { producto: null, nombre: 'Chorizo de temporada', cantidad: '2', unidad: 'pza', importe: '80.00', url: '' }
  ]
};
const RESUMEN = {
  semana: {
    gastado: '1250.00',
    nivel: 'Bronce',
    siguiente: { nombre: 'Plata', desde: '5000.00', falta: '3750.00' },
    termina: '2027-01-03'
  },
  favoritos: [{ producto: 7, nombre: 'Rib Eye', veces: 3, cantidad: '4.500', unidad: 'kg', url: '/productos/7/' }],
  meses: [{ mes: '2026-12', compras: 2, total: '1915.50' }]
};
const CASA = { id: 1, calle: 'Damián Carmona 100', ciudad: 'San Luis Potosí', estado: 'SLP', pais: 'México', codigo_postal: '78000', en_facturas: true };
const OFICINA = { ...CASA, id: 2, calle: 'Carranza 200', en_facturas: false };

let datos: Record<string, unknown>;

const falla = (status: number, data: unknown) => Promise.reject({ response: { status, data } });

beforeEach(() => {
  jest.resetAllMocks();
  datos = {
    'cuenta/': CUENTA,
    'cuenta/compras/': PRIMERAS,
    'cuenta/compras/aaaaaaaa-0000/': DETALLE,
    'cuenta/resumen/': RESUMEN,
    'cuenta/direcciones/': { direcciones: [CASA, OFICINA] },
    'cuenta/facturacion/': { direccion: 1 },
    'asistente/mensajes/': { mensajes: [] }
  };
  get.mockImplementation((ruta: unknown, config: unknown) => {
    const despues = (config as { params?: { despues?: string } } | undefined)?.params?.despues;
    if (ruta === 'cuenta/compras/' && despues === 'cD0y') return Promise.resolve({ data: RESTO });
    const data = datos[ruta as string];
    return data ? Promise.resolve({ data }) : falla(404, { detail: 'No existe.' });
  });
});

afterEach(async () => {
  await act(async () => document.querySelector('dialog')?.close());
  document.body.innerHTML = '';
  delete (window as { IntersectionObserver?: unknown }).IntersectionObserver;
});

async function abre(seccion?: string): Promise<HTMLElement> {
  document.body.innerHTML = '<a href="/acceso/" data-mi-cuenta>Mi cuenta</a>';
  await act(async () => abrirMiCuenta(document.querySelector('a') as HTMLElement));
  const ventana = screen.getByRole('dialog', { name: 'Mi cuenta' });
  if (seccion) await pulsa(seccion);
  return ventana;
}

const pulsa = (nombre: string | RegExp, donde: HTMLElement = document.body) =>
  act(async () => void fireEvent.click(within(donde).getByRole('button', { name: nombre })));

const tarjetas = () => screen.getAllByRole('listitem');

describe('Compras', () => {
  it('says it is loading, then shows each purchase as a card', async () => {
    let llega: (v: unknown) => void = () => {};
    get.mockImplementation((ruta: unknown) =>
      ruta === 'cuenta/compras/'
        ? new Promise((resolver) => {
            llega = resolver;
          })
        : Promise.resolve({ data: datos[ruta as string] })
    );
    await abre();
    expect(screen.getByText('Cargando…')).toHaveAttribute('role', 'status');

    await act(async () => llega({ data: PRIMERAS }));

    const [tarjeta] = tarjetas();
    expect(tarjeta).toHaveTextContent('28 dic 2026');
    expect(tarjeta).toHaveTextContent('Entregado');
    expect(tarjeta).toHaveTextContent('1 kg Rib Eye');
    expect(tarjeta).toHaveTextContent('$395.00');
  });

  it('offers to try again when it fails', async () => {
    datos['cuenta/compras/'] = undefined;
    await abre();
    expect(screen.getByRole('alert')).toHaveTextContent('No existe.');

    datos['cuenta/compras/'] = PRIMERAS;
    await pulsa('Reintentar');

    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(tarjetas()).toHaveLength(1);
  });

  it('asks to sign in again when the session is over', async () => {
    get.mockImplementation(() => falla(401, { detail: 'Entra a tu cuenta para ver esto.' }));
    await abre();
    const aviso = screen.getByRole('alert');
    expect(aviso).toHaveTextContent('Entra a tu cuenta para ver esto.');
    expect(within(aviso).getByRole('link', { name: 'Entrar' })).toHaveAttribute('href', '/acceso/');
  });

  it('brings more when the end of the list comes into view, with no page numbers', async () => {
    let alVer: (e: Array<{ isIntersecting: boolean }>) => void = () => {};
    (window as { IntersectionObserver?: unknown }).IntersectionObserver = class {
      constructor(avisa: typeof alVer) {
        alVer = avisa;
      }
      observe(): void {}
      disconnect(): void {}
    };
    await abre();
    expect(screen.getByText('1 de 2 compras')).toBeInTheDocument();

    await act(async () => alVer([{ isIntersecting: true }]));

    expect(tarjetas()).toHaveLength(2);
    expect(screen.getByText('2 de 2 compras')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Ver más compras' })).not.toBeInTheDocument();
  });

  it('says the store did not answer when it fails, and not that there is no internet', async () => {
    get.mockImplementation((ruta: unknown) =>
      ruta === 'cuenta/compras/' ? falla(500, '<h1>Server Error (500)</h1>') : Promise.resolve({ data: CUENTA })
    );
    await abre();

    expect(screen.getByText('La tienda no pudo contestar. Intenta otra vez en un momento.')).toBeInTheDocument();
  });

  it('opens a purchase with its lines, links only what is still sold, and goes back', async () => {
    await abre();
    await pulsa(/28 dic 2026/);

    expect(screen.getByRole('button', { name: 'Volver' })).toHaveFocus();
    expect(screen.getByRole('link', { name: 'Rib Eye' })).toHaveAttribute('href', '/productos/7/');
    expect(screen.getByText('Chorizo de temporada')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Chorizo de temporada' })).not.toBeInTheDocument();
    expect(screen.getByText('1 kg')).toBeInTheDocument();

    await pulsa('Volver');
    expect(screen.getByRole('button', { name: /28 dic 2026/ })).toHaveFocus();
  });
});

describe('El camino de un pedido', () => {
  const PASOS = ['Recibido', 'Pagado', 'Preparando', 'Listo', 'Entregado'];
  const enCasa = (cambio: object) => {
    datos['cuenta/compras/'] = { ...PRIMERAS, total: 1, siguiente: null, compras: [{ ...compra('aaaaaaaa-0000', '395.00'), ...cambio }] };
  };

  it('shows the steps of an order on its way, and says which one it is in', async () => {
    enCasa({ estado: 'Preparando', avance: { pasos: PASOS, va_en: 2 } });
    await abre();

    const pasos = within(screen.getByRole('list', { name: 'Pasos de tu pedido' })).getAllByRole('listitem');
    expect(pasos.map((p) => p.textContent)).toEqual(PASOS);
    expect(pasos.findIndex((p) => p.getAttribute('aria-current') === 'step')).toBe(2);
  });

  it('shows no steps once it was handed over, or when it was cancelled', async () => {
    enCasa({ estado: 'Cancelado', cancelada: true });
    await abre();

    expect(screen.getByText(/^Cancelado/)).toBeInTheDocument();
    expect(screen.queryByRole('list', { name: 'Pasos de tu pedido' })).not.toBeInTheDocument();
  });
});

describe('Puntos', () => {
  it('shows the points, this week’s level, what is left and what is bought the most', async () => {
    await abre('Puntos');

    const seccion = document.querySelector('.mi-cuenta__contenido') as HTMLElement;
    expect(seccion).toHaveTextContent('Bronce');
    expect(seccion).toHaveTextContent('Te faltan $3,750.00 para Plata');
    const barra = screen.getByRole('progressbar');
    expect(barra).toHaveAttribute('value', '1250');
    expect(barra).toHaveAttribute('max', '5000');
    expect(screen.getByRole('heading', { name: 'Lo que más llevas' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Rib Eye/ })).toHaveAttribute('href', '/productos/7/');
  });

  it('tells apart the same cut bought by the kilo and by the piece', async () => {
    const quejas = jest.spyOn(console, 'error').mockImplementation(() => undefined);
    const [ribeye] = RESUMEN.favoritos;
    datos['cuenta/resumen/'] = { ...RESUMEN, favoritos: [ribeye, { ...ribeye, cantidad: '2', unidad: 'piezas' }] };

    await abre('Puntos');

    expect(screen.getAllByRole('link', { name: /Rib Eye/ })).toHaveLength(2);
    expect(quejas).not.toHaveBeenCalled();
    quejas.mockRestore();
  });

  it('says so at the highest level', async () => {
    datos['cuenta/resumen/'] = { ...RESUMEN, semana: { ...RESUMEN.semana, siguiente: null } };
    await abre('Puntos');
    expect(screen.getByText('Ya estás en el nivel más alto.')).toBeInTheDocument();
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument();
  });
});

describe('Datos', () => {
  const direccion = (calle: string) => screen.getByText(calle).closest('li') as HTMLElement;
  const llena = (campo: string, valor: string) => fireEvent.change(screen.getByLabelText(campo), { target: { value: valor } });

  it('shows who the account is, its addresses, which one the invoices use and how to leave', async () => {
    await abre('Datos');

    expect(screen.getByText('ana@example.com')).toBeInTheDocument();
    expect(screen.getByText('*** *** 1234')).toBeInTheDocument();
    expect(direccion('Damián Carmona 100')).toHaveTextContent('En facturas');
    expect(direccion('Carranza 200')).not.toHaveTextContent('En facturas');
    expect(screen.getByRole('link', { name: 'Cerrar sesión' })).toHaveAttribute('href', '/acceso/?salir=1');
  });

  it('adds an address and shows what the server says is wrong', async () => {
    await abre('Datos');
    await pulsa('Agregar dirección');
    llena('Calle y número', 'Hidalgo 1');
    llena('Ciudad', 'San Luis Potosí');
    llena('Estado', 'SLP');
    llena('Código postal', '7800');
    post.mockImplementationOnce(() => falla(400, { codigo_postal: ['Escribe los 5 dígitos.'] }));

    await pulsa('Guardar');

    expect(screen.getByText('Escribe los 5 dígitos.')).toBeInTheDocument();
    expect(screen.getByLabelText('Código postal')).toHaveAccessibleDescription('Escribe los 5 dígitos.');

    llena('Código postal', '78000');
    post.mockResolvedValueOnce({ data: {} });
    datos['cuenta/direcciones/'] = { direcciones: [CASA, OFICINA, { ...OFICINA, id: 3, calle: 'Hidalgo 1' }] };
    await pulsa('Guardar');

    expect(post).toHaveBeenLastCalledWith('cuenta/direcciones/', {
      calle: 'Hidalgo 1',
      ciudad: 'San Luis Potosí',
      estado: 'SLP',
      pais: 'México',
      codigo_postal: '78000'
    });
    expect(direccion('Hidalgo 1')).toBeInTheDocument();
    expect(screen.queryByLabelText('Calle y número')).not.toBeInTheDocument();
  });

  it('edits an address with what it already has', async () => {
    await abre('Datos');
    await pulsa('Editar', direccion('Carranza 200'));
    expect(screen.getByLabelText('Calle y número')).toHaveValue('Carranza 200');
    llena('Calle y número', 'Carranza 300');
    put.mockResolvedValue({ data: {} });
    await pulsa('Guardar');
    expect(put).toHaveBeenCalledWith('cuenta/direcciones/2/', expect.objectContaining({ calle: 'Carranza 300' }));
  });

  it('deletes only after asking, and shows why the billing one stays', async () => {
    await abre('Datos');
    await pulsa('Borrar', direccion('Damián Carmona 100'));
    expect(borrar).not.toHaveBeenCalled();
    borrar.mockImplementationOnce(() => falla(409, { detail: 'Esa dirección está en tus facturas. Elige otra antes.' }));

    await pulsa('Sí, borrar');

    expect(borrar).toHaveBeenCalledWith('cuenta/direcciones/1/');
    expect(screen.getByRole('alert')).toHaveTextContent('Esa dirección está en tus facturas. Elige otra antes.');
    expect(direccion('Damián Carmona 100')).toBeInTheDocument();
  });

  it('chooses and removes the address of the invoices', async () => {
    await abre('Datos');
    put.mockResolvedValue({ data: { direccion: 2 } });
    datos['cuenta/facturacion/'] = { direccion: 2 };
    await pulsa('Usar en facturas', direccion('Carranza 200'));

    expect(put).toHaveBeenCalledWith('cuenta/facturacion/', { direccion: 2 });
    expect(direccion('Carranza 200')).toHaveTextContent('En facturas');

    borrar.mockResolvedValue({});
    datos['cuenta/facturacion/'] = { direccion: null };
    await pulsa('Quitar de facturas', direccion('Carranza 200'));
    expect(borrar).toHaveBeenCalledWith('cuenta/facturacion/');
    expect(screen.queryByText('En facturas')).not.toBeInTheDocument();
  });

  it('stops at five addresses', async () => {
    datos['cuenta/direcciones/'] = { direcciones: [1, 2, 3, 4, 5].map((id) => ({ ...OFICINA, id, calle: `Calle ${id}` })) };
    await abre('Datos');
    expect(screen.queryByRole('button', { name: 'Agregar dirección' })).not.toBeInTheDocument();
    expect(screen.getByText('Ya tienes 5 direcciones, el máximo.')).toBeInTheDocument();
  });
});
