/** One hook for each resource of the account. Each one stops its request when its screen closes. */

import { useEffect, useRef, useState } from 'react';
import { api } from '@src/lib/api';
import { fallaDe, type Falla } from './fallas';
import type {
  CamposDireccion,
  Compra,
  CompraDetalle,
  Cuenta,
  Direccion,
  Facturacion,
  PaginaDeCompras,
  Pedido,
  Resumen
} from './tipos';

export type Estado<T> = { estado: 'cargando' } | { estado: 'listo'; datos: T } | { estado: 'error'; falla: Falla };

export type Recurso<T> = Estado<T> & { recargar: () => void };

/** Loading, ready or failed. Asking again after a change keeps what is on screen until it arrives. */
function useRecurso<T>(ruta: string): Recurso<T> {
  const [estado, setEstado] = useState<Estado<T>>({ estado: 'cargando' });
  const [intento, setIntento] = useState(0);

  useEffect(() => {
    const corte = new AbortController();
    setEstado((ya) => (ya.estado === 'listo' ? ya : { estado: 'cargando' }));
    api
      .get<T>(ruta, { signal: corte.signal })
      .then(({ data }) => {
        if (!corte.signal.aborted) setEstado({ estado: 'listo', datos: data });
      })
      .catch((error) => {
        if (!corte.signal.aborted) setEstado({ estado: 'error', falla: fallaDe(error) });
      });
    return () => corte.abort();
  }, [ruta, intento]);

  return { ...estado, recargar: () => setIntento((n) => n + 1) };
}

export const useCuenta = () => useRecurso<Cuenta>('cuenta/');
export const useResumen = () => useRecurso<Resumen>('cuenta/resumen/');
export const useCompra = (id: string) => useRecurso<CompraDetalle>(`cuenta/compras/${id}/`);
export const useTrabajo = () => useRecurso<{ pedidos: Pedido[] }>('trabajo/pedidos/');
export const useFacturacion = () => useRecurso<Facturacion>('cuenta/facturacion/');

export function useDirecciones() {
  const recurso = useRecurso<{ direcciones: Direccion[] }>('cuenta/direcciones/');
  return {
    ...recurso,
    guardar: (id: number | null, campos: CamposDireccion) =>
      id === null ? api.post('cuenta/direcciones/', campos) : api.put(`cuenta/direcciones/${id}/`, campos),
    borrar: (id: number) => api.delete(`cuenta/direcciones/${id}/`)
  };
}

const POR_CHAROLA = 10;

/** The purchases, a tray at a time: `siguiente` says where the next one starts. */
export function useCompras() {
  const [compras, setCompras] = useState<Compra[]>([]);
  const [total, setTotal] = useState(0);
  const [despues, setDespues] = useState<string | null>(null);
  const [estado, setEstado] = useState<'cargando' | 'listo' | 'error'>('cargando');
  const [falla, setFalla] = useState<Falla | null>(null);
  const [trayendo, setTrayendo] = useState(false);
  const corte = useRef<AbortController | null>(null);
  // The end of the list can come into view again before the screen is painted.
  const ocupado = useRef(false);

  async function pedir(desde: string | null): Promise<void> {
    if (ocupado.current) return;
    ocupado.current = true;
    const control = new AbortController();
    corte.current = control;
    setFalla(null);
    if (desde === null) setEstado('cargando');
    else setTrayendo(true);
    try {
      const { data } = await api.get<PaginaDeCompras>('cuenta/compras/', {
        signal: control.signal,
        params: desde === null ? { cuantos: POR_CHAROLA } : { cuantos: POR_CHAROLA, despues: desde }
      });
      if (control.signal.aborted) return;
      setCompras((ya) => (desde === null ? data.compras : [...ya, ...data.compras]));
      setTotal(data.total);
      setDespues(data.siguiente ? new URL(data.siguiente, window.location.href).searchParams.get('despues') : null);
      setEstado('listo');
    } catch (error) {
      if (control.signal.aborted) return;
      setFalla(fallaDe(error));
      if (desde === null) setEstado('error');
    } finally {
      if (corte.current === control) {
        ocupado.current = false;
        setTrayendo(false);
      }
    }
  }

  useEffect(() => {
    void pedir(null);
    return () => {
      corte.current?.abort();
      ocupado.current = false;
    };
  }, []);

  return {
    estado,
    compras,
    total,
    falla,
    trayendo,
    hayMas: despues !== null,
    mas: () => {
      if (despues !== null) void pedir(despues);
    },
    reintentar: () => void pedir(null)
  };
}
