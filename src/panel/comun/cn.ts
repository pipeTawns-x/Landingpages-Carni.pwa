/**
 * Joins class names and drops the empty ones. Shared by the panel islands
 * (src/panel/pedidos and src/panel/caja), so neither re-implements it.
 */
export function cn(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(' ');
}
