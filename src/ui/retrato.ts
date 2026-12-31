/**
 * The face of the account in the header and in the menu. Django prints the same page for everybody
 * who signed in (the service worker keeps pages), so who it is comes from `/api/v1/cuenta/` and is
 * written here, as text. Without an answer the link stays as Django wrote it: icon and «Mi cuenta».
 */

export interface Persona {
  nombre: string;
  foto: string | null;
  ubicacion: string | null;
}

export const primerNombre = (nombre: string): string => nombre.trim().split(/\s+/)[0] ?? '';

/** «Carla Villar» as «CV», «Ana» as «A», nothing for who gave no name. */
export function iniciales(nombre: string): string {
  const palabras = nombre.trim().split(/\s+/).filter(Boolean);
  const letras = palabras.length > 1 ? [palabras[0], palabras[1]] : palabras;
  return letras.map((p) => [...p][0]?.toLocaleUpperCase('es-MX') ?? '').join('');
}

function pintarFoto(hueco: HTMLElement, persona: Persona): void {
  hueco.dataset.icono ??= hueco.innerHTML; // our own markup, printed by Django
  const letras = iniciales(persona.nombre);
  const sinFoto = (): void => {
    if (letras) hueco.textContent = letras;
    else hueco.innerHTML = hueco.dataset.icono ?? '';
  };
  sinFoto();
  if (!persona.foto) return;
  const foto = document.createElement('img');
  foto.alt = '';
  foto.width = 256;
  foto.height = 256;
  foto.decoding = 'async';
  // It covers the initials once it is here; if it never arrives, they stay.
  foto.addEventListener('load', () => hueco.replaceChildren(foto), { once: true });
  foto.src = persona.foto;
}

/** Writes the person on every account link of the page. «Mi cuenta» calls it after a change. */
export function pintarRetrato(persona: Persona, raiz: ParentNode = document): void {
  const nombre = primerNombre(persona.nombre);
  raiz.querySelectorAll<HTMLElement>('[data-retrato]').forEach((enlace) => {
    const foto = enlace.querySelector<HTMLElement>('[data-retrato-foto]');
    if (foto) pintarFoto(foto, persona);
    const corto = enlace.querySelector('[data-retrato-corto]');
    if (corto) corto.textContent = nombre || 'Mi cuenta';
    const completo = enlace.querySelector('[data-retrato-nombre]');
    if (completo) completo.textContent = persona.nombre.trim() || 'Mi cuenta';
    const zona = enlace.querySelector('[data-retrato-zona]');
    if (zona && persona.ubicacion) zona.textContent = persona.ubicacion;
    if (enlace.hasAttribute('aria-label')) {
      enlace.setAttribute('aria-label', nombre ? `Mi cuenta, ${nombre}` : 'Mi cuenta');
    }
  });
}

export async function traerRetrato(raiz: Document = document): Promise<void> {
  if (!raiz.querySelector('[data-retrato]')) return;
  try {
    const respuesta = await fetch('/api/v1/cuenta/', {
      headers: { Accept: 'application/json' },
      credentials: 'same-origin'
    });
    if (respuesta.ok) pintarRetrato((await respuesta.json()) as Persona, raiz);
  } catch {
    // Offline, or a page kept by the service worker: the link still works as it is.
  }
}
