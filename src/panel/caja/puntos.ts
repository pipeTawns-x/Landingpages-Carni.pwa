import type { ResultadoPuntos } from './tipos';

/**
 * Points by phone, as at a convenience store.
 *
 * The server decides: `award_phone_points` in backend/ventas/puntos_telefono.py. This file only
 * mirrors its phone rule so the toggle is enabled exactly when the server would accept the phone.
 */

/** Mirror of `normalize_phone`: the ten digits of a Mexican phone, or null when it is not one. */
export function normalizarTelefono(texto: string): string | null {
  let digitos = texto.trim().replace(/[\s.\-()]/g, '');
  if (digitos.startsWith('+')) digitos = digitos.slice(1);
  if (!/^[0-9]+$/.test(digitos)) return null;
  if (digitos.length === 13 && /^(521|044|045)/.test(digitos)) digitos = digitos.slice(3);
  else if (digitos.length === 12 && /^(52|01)/.test(digitos)) digitos = digitos.slice(2);
  return /^[2-9][0-9]{9}$/.test(digitos) ? digitos : null;
}

/** Whether the phone is enough to ask for points: a Mexican number of ten digits. */
export function puedePedirPuntos(telefono: string): boolean {
  return normalizarTelefono(telefono) !== null;
}

/** The loyalty fields of the charge body. */
export function cuerpoDePuntos(telefono: string, quiere: boolean): { wants_points: boolean } {
  return { wants_points: quiere && puedePedirPuntos(telefono) };
}

/** The account fields of the charge body: only a cashier-confirmed match is sent. */
export function cuerpoDeCuenta(token: string | null, confirmada: boolean): { account_token?: string; account_confirmed?: boolean } {
  return token && confirmada ? { account_token: token, account_confirmed: true } : {};
}

/** The line of an order that is still to be paid: its points wait for the payment. */
export function puntosEnEspera({ outcome, points }: ResultadoPuntos): string | null {
  if (outcome !== 'awarded_to_phone' && outcome !== 'credited_to_account') return null;
  return points === 1 ? '1 punto se suma cuando se confirme el pago' : `${points} puntos se suman cuando se confirme el pago`;
}

/**
 * The line of the ticket after charging: what happened with the points of the phone. It is the
 * customer's own ticket, so it shows the last four digits; logs show two (`mask_phone`).
 */
export function mensajeDePuntos(resultado: ResultadoPuntos, telefono: string, cuenta?: string | null): string {
  const final = normalizarTelefono(telefono)?.slice(-4);
  switch (resultado.outcome) {
    case 'credited_to_account':
      return `Se abonaron ${resultado.points} ${resultado.points === 1 ? 'punto' : 'puntos'} a la cuenta ${cuenta || 'del cliente'}`;
    case 'awarded_to_phone':
      return `Se registraron ${resultado.points} ${resultado.points === 1 ? 'punto' : 'puntos'} al teléfono ···${final ?? ''}`;
    case 'already_awarded':
      return 'Los puntos de este pedido ya estaban registrados.';
    case 'not_eligible':
      return 'Este pedido no genera puntos.';
    case 'program_inactive':
      return 'El programa de puntos no está activo por ahora.';
    case 'invalid_phone':
      return 'El teléfono no es válido: no se registraron puntos.';
    default:
      return 'La venta quedó registrada, pero no se pudieron registrar los puntos.';
  }
}
