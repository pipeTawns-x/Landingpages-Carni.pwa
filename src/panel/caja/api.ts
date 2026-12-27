import { normalizarCantidad } from '@src/lib/solicitudLinea';
import type { ApiCaja, LineaTicket } from './tipos';

interface Rutas {
  buscar: string;
  cliente: string;
  cuenta: string;
  cotizar: string;
  cobrar: string;
  alta: string;
  csrf: () => string;
}

// The answer was lost on the way: the sale may be in the store already.
const SIN_RESPUESTA = 'No llegó la respuesta de la tienda. Revisa en Pedidos si la venta quedó, antes de repetirla.';
// A page instead of data: the session ended, so the sale was never asked for.
const SIN_SESION = 'Tu acceso al panel terminó y la venta no se registró. Entra otra vez y repítela.';

/** The lines as the server reads them: no price, no total, only what was asked for. */
export function lineasParaServidor(lineas: LineaTicket[]) {
  return lineas.map((l) => ({
    product_id: l.producto.id,
    mode: l.mode,
    amount: normalizarCantidad(l.amount),
    unit: l.mode === 'weight' ? l.unit : null,
    thickness_in: l.mode === 'pieces' ? l.thickness_in : null,
    note: l.note
  }));
}

export function crearApi(rutas: Rutas): ApiCaja {
  const pedir = (url: string, cuerpo: unknown) =>
    fetch(url, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': rutas.csrf() },
      body: JSON.stringify(cuerpo)
    });

  return {
    async buscarProductos(texto) {
      const r = await fetch(`${rutas.buscar}?q=${encodeURIComponent(texto)}`, { credentials: 'same-origin' });
      return r.ok ? (await r.json()).results : [];
    },
    async buscarClientes(telefono) {
      const r = await fetch(`${rutas.cliente}?phone=${encodeURIComponent(telefono)}`, { credentials: 'same-origin' });
      return r.ok ? (await r.json()).results : [];
    },
    async buscarCuenta(telefono) {
      const r = await pedir(rutas.cuenta, { phone: telefono });
      return r.ok ? await r.json() : null;
    },
    async cotizar(lineas, currency) {
      const r = await pedir(rutas.cotizar, { lines: lineasParaServidor(lineas), currency });
      if (r.ok) return await r.json();
      const datos = r.status === 422 ? await r.json().catch(() => null) : null;
      return datos?.errors?.lines ? { refused: datos.errors.lines } : null;
    },
    async cobrar(cuerpo) {
      const r = await pedir(rutas.cobrar, cuerpo).catch(() => null);
      if (!r) return { ok: false, errors: { lines: SIN_RESPUESTA } };
      const datos = await r.json().catch(() => ({}));
      if (r.ok && datos.order_url) return { ok: true, paid: datos.paid, order_url: datos.order_url, points: datos.points, quote: datos.quote };
      if (r.ok) return { ok: false, errors: { lines: SIN_SESION } };
      if (r.status === 409 && datos.checks) return { ok: false, errors: {}, checks: datos.checks };
      return { ok: false, errors: datos.errors ?? { lines: 'No se pudo registrar la venta.' } };
    },
    // The form of the sign-up page, sent as the page sends it: the header asks for data back.
    async registrarCliente({ nombre, whatsapp, aviso }) {
      const campos = new URLSearchParams({ nombre, whatsapp });
      if (aviso) campos.set('aviso', 'on');
      const r = await fetch(rutas.alta, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'X-Requested-With': 'XMLHttpRequest', 'X-CSRFToken': rutas.csrf() },
        body: campos
      });
      const datos = await r.json().catch(() => ({}));
      if (r.ok && datos.invitation) return { ok: true, name: datos.name, invitation: datos.invitation };
      return { ok: false, errors: datos.errors ?? { red: 'No se pudo registrar al cliente. Inténtalo de nuevo.' }, owner: datos.owner ?? null };
    }
  };
}
