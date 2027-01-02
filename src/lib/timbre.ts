/**
 * How this device calls somebody who is not looking at it: it rings, and behind another window it
 * shows a notice of the system. The browser makes the notes, so there is no audio file to download.
 */

/** Two pairs of high notes: small speakers play them louder than low ones. */
const NOTAS = [
  { hz: 988, desde: 0 },
  { hz: 1319, desde: 0.16 },
  { hz: 988, desde: 0.6 },
  { hz: 1319, desde: 0.76 }
];
const DURA_S = 0.5;
const VOLUMEN = 0.7;
/** A new bell takes a moment to start: before that it is too soon to say that it cannot ring. */
const ESPERA_MS = 500;

export interface Timbre {
  /** A browser keeps a page silent until somebody touches it: this goes inside that touch. */
  despertar: () => Promise<void>;
  sonar: () => void;
  cerrar: () => void;
}

function tocar(contexto: AudioContext): void {
  const salida = contexto.createGain();
  salida.gain.value = VOLUMEN;
  salida.connect(contexto.destination);
  for (const { hz, desde } of NOTAS) {
    const inicio = contexto.currentTime + desde;
    const nota = contexto.createOscillator();
    const fuerza = contexto.createGain();
    nota.type = 'triangle';
    nota.frequency.value = hz;
    // A hit and a fade, like a bell. An exponential ramp cannot touch zero.
    fuerza.gain.setValueAtTime(0.001, inicio);
    fuerza.gain.exponentialRampToValueAtTime(1, inicio + 0.01);
    fuerza.gain.exponentialRampToValueAtTime(0.001, inicio + DURA_S);
    nota.connect(fuerza);
    fuerza.connect(salida);
    nota.start(inicio);
    nota.stop(inicio + DURA_S);
  }
}

/** `alPoder` hears whether the browser lets it ring, and every time that changes. */
export function crearTimbre(alPoder: (puede: boolean) => void): Timbre {
  let contexto: AudioContext | null = null;
  try {
    contexto = new AudioContext();
  } catch {
    // Without sound the board still says it, and so does the notice of the system.
  }
  const puede = () => contexto?.state === 'running';
  const avisar = () => alPoder(puede());
  const reloj = window.setTimeout(avisar, ESPERA_MS);
  if (contexto) contexto.onstatechange = avisar;

  return {
    async despertar() {
      if (!contexto || puede()) return;
      try {
        await contexto.resume();
      } catch {
        // It was closed in the meantime.
      }
    },
    sonar() {
      if (contexto && puede()) tocar(contexto);
    },
    cerrar() {
      window.clearTimeout(reloj);
      if (!contexto) return;
      contexto.onstatechange = null;
      contexto.close().catch(() => undefined);
    }
  };
}

let noticia: Notification | null = null;

/** Only behind another window: in view, the page says it. Whoever passes by reads it too. */
export function mostrarNoticia(texto: string): void {
  if (document.visibilityState === 'visible' || !('Notification' in window)) return;
  if (Notification.permission !== 'granted') return;
  try {
    noticia?.close();
    noticia = new Notification(texto);
    noticia.onclick = () => window.focus();
  } catch {
    // Android only shows them from a service worker. The sound does not need it.
  }
}

/** A computer keeps a page working behind another window; a phone puts it to sleep, so it is not asked. */
export function pedirPermiso(): void {
  if (!window.matchMedia?.('(pointer: fine)').matches || !('Notification' in window)) return;
  if (Notification.permission === 'default') void Notification.requestPermission();
}
