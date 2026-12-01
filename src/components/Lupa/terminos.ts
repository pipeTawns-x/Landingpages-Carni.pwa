/**
 * What the two search surfaces of the store share and that needs no React or Supabase: the
 * trending terms, the placeholder words and the recent searches Eduardo asked for in #544
 * (`carni_busquedas_v1`, at most five). The legacy sheet (Lupa.tsx) and the Django search
 * (LupaTienda.tsx) both read them from here, so the two can never disagree about the limit.
 */

export const TENDENCIAS = ['arrachera', 'rib eye', 'pollo', 'promos'] as const;

export const PALABRAS_ROTATIVAS = ['un corte', 'una promoción'] as const;

export const RECIENTES_KEY = 'carni_busquedas_v1'; // gitleaks:allow (a localStorage key name, not a credential)
export const MAX_RECIENTES = 5;
export const MIN_TERM_LENGTH = 2;
export const CICLO_PLACEHOLDER_MS = 4000;

export function readRecientes(): string[] {
  try {
    const raw = window.localStorage.getItem(RECIENTES_KEY);
    const parsed = raw ? (JSON.parse(raw) as unknown) : [];
    return Array.isArray(parsed)
      ? parsed.filter((x): x is string => typeof x === 'string').slice(0, MAX_RECIENTES)
      : [];
  } catch {
    return [];
  }
}

export function writeRecientes(terms: string[]): string[] {
  const limpios = terms.slice(0, MAX_RECIENTES);
  try {
    window.localStorage.setItem(RECIENTES_KEY, JSON.stringify(limpios));
  } catch {
    /* No storage available: recent searches are not critical. */
  }
  return limpios;
}

/** The term goes first, once, and the list never grows past the limit. */
export function rememberTerm(term: string): string[] {
  return writeRecientes([term, ...readRecientes().filter((t) => t !== term)]);
}
