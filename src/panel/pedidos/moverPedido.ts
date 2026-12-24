import type { Estado, Pedido } from './tipos';

export type ResultadoMovimiento = { ok: true } | { ok: false; razon: string };

type Fetch = typeof fetch;

const SIN_CONEXION = 'No hay conexión con el servidor. El pedido sigue en su etapa.';
const SESION = 'Tu sesión terminó. Vuelve a entrar al panel y repite el movimiento.';

/** The reason the server wrote in its messages, read from the board it draws again on a refusal. */
function razonDelServidor(html: string): string | null {
  const doc = new DOMParser().parseFromString(html, 'text/html');
  const texto = doc.querySelector('[data-mensaje] span')?.textContent?.trim();
  return texto || null;
}

/**
 * Asks the server to move an order, with the same fields the form of the page sends (`status`) and
 * the CSRF token. The server keeps every rule: a refusal (409 or 422) comes back with its reason.
 */
export async function moverPedido(
  pedido: Pick<Pedido, 'moveUrl'>,
  destino: Estado,
  csrfToken: string,
  boardUrl: string,
  hacerFetch: Fetch = (...args) => fetch(...args)
): Promise<ResultadoMovimiento> {
  if (!pedido.moveUrl) {
    return { ok: false, razon: 'Este pedido ya no puede cambiar de etapa.' };
  }
  let respuesta: Response;
  try {
    respuesta = await hacerFetch(pedido.moveUrl, {
      method: 'POST',
      credentials: 'same-origin',
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
        'X-CSRFToken': csrfToken
      },
      body: new URLSearchParams({ status: destino, csrfmiddlewaretoken: csrfToken }).toString()
    });
  } catch {
    return { ok: false, razon: SIN_CONEXION };
  }

  if (respuesta.status === 409 || respuesta.status === 422) {
    const razon = razonDelServidor(await respuesta.text());
    return {
      ok: false,
      razon:
        razon ??
        (respuesta.status === 409
          ? 'Otra persona ya movió este pedido. Recarga el tablero.'
          : 'Ese pedido no puede pasar a esa etapa por cómo sale de la tienda.')
    };
  }
  if (respuesta.status === 403) {
    return { ok: false, razon: 'El servidor no aceptó la solicitud (CSRF). Recarga la página.' };
  }
  if (!respuesta.ok) {
    return { ok: false, razon: 'No se pudo mover el pedido. Intenta de nuevo.' };
  }
  // A move answers with a redirect to the board; one that ends elsewhere is the login page.
  if (respuesta.redirected && new URL(respuesta.url).pathname !== new URL(boardUrl, respuesta.url).pathname) {
    return { ok: false, razon: SESION };
  }
  return { ok: true };
}
