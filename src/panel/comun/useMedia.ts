import { useSyncExternalStore } from 'react';

/** True while the media query matches. Where the browser has no `matchMedia`, it is `porDefecto`. */
export function useMedia(consulta: string, porDefecto = true): boolean {
  return useSyncExternalStore(
    (avisar) => {
      const lista = window.matchMedia?.(consulta);
      lista?.addEventListener('change', avisar);
      return () => lista?.removeEventListener('change', avisar);
    },
    () => window.matchMedia?.(consulta).matches ?? porDefecto,
    () => porDefecto
  );
}
