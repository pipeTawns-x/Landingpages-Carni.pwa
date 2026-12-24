/**
 * La petición: el mismo GET de Ajax que la página ya tenía, al mismo lugar. El encabezado
 * `X-Requested-With: XMLHttpRequest` es lo que hace que la vista conteste datos y no la página, y
 * en la pestaña de red de las herramientas del navegador se ve la petición con su respuesta.
 */
import { leerVentas } from './leer';
import type { Temporalidad, Ventas } from './tipos';

/** Qué tablero se pide: cuánto junta cada barra y en qué día termina (sin él, hoy). */
export interface Peticion {
  por: Temporalidad;
  hasta: string | null;
}

export const MENSAJE_GENERICO = 'No se pudieron cargar las ventas. Inténtalo de nuevo en un momento.';

/** Un fallo con un mensaje que se le puede enseñar a quien usa el panel. */
export class ErrorDeVentas extends Error {}

/** El mensaje que mandó el servidor (`{"error": "..."}`) o el genérico: nunca la razón técnica. */
async function mensajeDe(respuesta: Response): Promise<string> {
  try {
    const cuerpo: unknown = await respuesta.json();
    const mensaje = typeof cuerpo === 'object' && cuerpo !== null ? (cuerpo as { error?: unknown }).error : undefined;
    return typeof mensaje === 'string' && mensaje !== '' ? mensaje : MENSAJE_GENERICO;
  } catch {
    return MENSAJE_GENERICO;
  }
}

export async function pedirVentas(endpoint: string, { por, hasta }: Peticion, senal: AbortSignal): Promise<Ventas> {
  const url = new URL(endpoint, window.location.href);
  url.searchParams.set('por', por);
  if (hasta) url.searchParams.set('hasta', hasta);

  let respuesta: Response;
  try {
    respuesta = await fetch(url, {
      headers: { 'X-Requested-With': 'XMLHttpRequest', Accept: 'application/json' },
      credentials: 'same-origin',
      signal: senal
    });
  } catch (error) {
    // Una petición cancelada la ignora quien la cancela; cualquier otra es una conexión caída.
    if (senal.aborted) throw error;
    throw new ErrorDeVentas(MENSAJE_GENERICO);
  }

  // Una sesión que terminó contesta con un redirect a la página de acceso, que `fetch` sigue: es
  // HTML con código 200 y no las ventas, así que se mira el tipo de la respuesta y no solo el código.
  const esJson = (respuesta.headers.get('Content-Type') ?? '').includes('application/json');
  if (!respuesta.ok) throw new ErrorDeVentas(esJson ? await mensajeDe(respuesta) : MENSAJE_GENERICO);
  if (!esJson) throw new ErrorDeVentas(MENSAJE_GENERICO);

  try {
    return leerVentas(await respuesta.json());
  } catch {
    throw new ErrorDeVentas(MENSAJE_GENERICO);
  }
}
