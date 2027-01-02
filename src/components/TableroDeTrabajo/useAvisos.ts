import { useCallback, useEffect, useRef, useState } from 'react';
import { crearTimbre, mostrarNoticia, pedirPermiso, type Timbre } from '@src/lib/timbre';

const LLAVE = 'carni-avisos-trabajo'; // gitleaks:allow (a localStorage key name, not a credential)
const VIBRA_MS = [200, 100, 200];

function guardados(): boolean {
  try {
    return window.localStorage.getItem(LLAVE) === 'si';
  } catch {
    return false;
  }
}

function guardar(encendidos: boolean): void {
  try {
    window.localStorage.setItem(LLAVE, encendidos ? 'si' : 'no');
  } catch {
    // A private window does not remember: the switch lasts while the page is open.
  }
}

export interface Avisos {
  encendidos: boolean;
  /** False while the browser waits for a touch to let the page ring. */
  suena: boolean;
  cambiar: () => void;
  llamar: (texto: string) => void;
}

/** The switch «Avisos» of this device, and the bell, which only exists while the switch is on. */
export function useAvisos(): Avisos {
  const [encendidos, setEncendidos] = useState(guardados);
  const [suena, setSuena] = useState(true);
  const timbre = useRef<Timbre | null>(null);

  useEffect(() => {
    if (!encendidos) return undefined;
    timbre.current ??= crearTimbre(setSuena);
    const despertar = () => void timbre.current?.despertar();
    despertar();
    const cuando = ['pointerup', 'keydown', 'visibilitychange'];
    cuando.forEach((suceso) => document.addEventListener(suceso, despertar));
    return () => {
      cuando.forEach((suceso) => document.removeEventListener(suceso, despertar));
      timbre.current?.cerrar();
      timbre.current = null;
    };
  }, [encendidos]);

  const llamar = useCallback((texto: string) => {
    if (!timbre.current) return;
    timbre.current.sonar();
    navigator.vibrate?.(VIBRA_MS);
    mostrarNoticia(texto);
  }, []);

  function cambiar(): void {
    guardar(!encendidos);
    setEncendidos(!encendidos);
    if (encendidos) return;
    // Inside the press, the only moment when every browser lets a page ring and ask for permission.
    setSuena(true);
    timbre.current ??= crearTimbre(setSuena);
    void timbre.current.despertar().then(() => timbre.current?.sonar());
    pedirPermiso();
  }

  return { encendidos, suena, cambiar, llamar };
}

/** Keeps the screen on. The browser lets go of it when the page is hidden, so it is asked again. */
export function usePantallaEncendida(activa: boolean): void {
  useEffect(() => {
    if (!activa || !navigator.wakeLock) return undefined;
    let candado: WakeLockSentinel | null = null;
    let pidiendo = false;
    let sigue = true;
    const pedir = async () => {
      if (pidiendo || document.visibilityState !== 'visible' || (candado && !candado.released)) return;
      pidiendo = true;
      try {
        const nuevo = await navigator.wakeLock.request('screen');
        if (sigue) candado = nuevo;
        else await nuevo.release();
      } catch {
        // Low battery, or an iPhone that waits for a touch: until then the screen sleeps as always.
      } finally {
        pidiendo = false;
      }
    };
    void pedir();
    const cuando = ['visibilitychange', 'pointerup'];
    cuando.forEach((suceso) => document.addEventListener(suceso, pedir));
    return () => {
      sigue = false;
      cuando.forEach((suceso) => document.removeEventListener(suceso, pedir));
      void candado?.release();
    };
  }, [activa]);
}
