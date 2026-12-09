import { useCallback, useEffect, useRef, useState } from 'react';
import {
  CICLO_PLACEHOLDER_MS,
  MIN_TERM_LENGTH,
  PALABRAS_ROTATIVAS,
  readRecientes,
  rememberTerm,
  writeRecientes
} from './terminos';

export const DEBOUNCE_MS = 250;

export interface OpcionesBusqueda {
  /** Text the page already had in its field. It is not searched until the visitor edits it. */
  inicial?: string;
  /** Where the results come from: redux and Supabase in Lupa.tsx, ventas:buscar in LupaTienda.tsx. */
  alBuscar: (consulta: string, senal: AbortSignal) => void | Promise<void>;
  /** The field holds fewer than two letters: the host forgets its results. */
  alVaciar: () => void;
}

/**
 * What every search of the store does the same way, whatever its data source: the text of the
 * field, the placeholder that swaps its word every four seconds while the field is empty, the
 * debounce (one query per pause, from two letters on, the old one cancelled) and the recent
 * searches (`carni_busquedas_v1`, at most five). Lupa.tsx (the legacy sheet) and
 * LupaTienda.tsx (the Django pages) both use it and keep only their own data source.
 */
export function useBusqueda({ inicial = '', alBuscar, alVaciar }: OpcionesBusqueda) {
  const [term, setTermCrudo] = useState(inicial);
  const [recientes, setRecientes] = useState<string[]>(() => readRecientes());
  const [palabra, setPalabra] = useState(0);
  const tocado = useRef(inicial === '');
  const buscar = useRef(alBuscar);
  const vaciar = useRef(alVaciar);
  buscar.current = alBuscar;
  vaciar.current = alVaciar;

  const query = term.trim();

  const setTerm = useCallback((valor: string) => {
    tocado.current = true;
    setTermCrudo(valor);
  }, []);

  /* The placeholder swaps its word every four seconds, only while the field is empty. */
  useEffect(() => {
    if (term) {
      return;
    }
    const timer = window.setInterval(() => setPalabra((i) => (i + 1) % PALABRAS_ROTATIVAS.length), CICLO_PLACEHOLDER_MS);
    return () => window.clearInterval(timer);
  }, [term]);

  /* Debounced search: one query per pause, the previous one cancelled. */
  useEffect(() => {
    if (query.length < MIN_TERM_LENGTH) {
      vaciar.current();
      return;
    }
    if (!tocado.current) {
      return;
    }
    const control = new AbortController();
    const timer = window.setTimeout(() => {
      void buscar.current(query, control.signal);
    }, DEBOUNCE_MS);
    return () => {
      window.clearTimeout(timer);
      control.abort();
    };
  }, [query]);

  const recordar = useCallback((valor: string) => setRecientes(rememberTerm(valor.trim())), []);
  const recordarActual = useCallback(() => {
    if (query.length >= MIN_TERM_LENGTH) {
      setRecientes(rememberTerm(query));
    }
  }, [query]);
  const quitar = useCallback((valor: string) => setRecientes(writeRecientes(readRecientes().filter((t) => t !== valor))), []);

  return {
    term,
    query,
    setTerm,
    recientes,
    recordar,
    recordarActual,
    quitar,
    placeholder: `Búsqueda de ${PALABRAS_ROTATIVAS[palabra]}`
  };
}
