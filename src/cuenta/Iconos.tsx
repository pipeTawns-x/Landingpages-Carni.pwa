/** The few icons of the window that the sprite of the page does not have. Same 24 px, 1.5 stroke. */
import type { ReactNode } from 'react';

const Icono = ({ children }: { children: ReactNode }): JSX.Element => (
  <svg
    className="mi-cuenta__icono"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.5"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    {children}
  </svg>
);

export const Camara = (): JSX.Element => (
  <Icono>
    <path d="M4 8.5A1.5 1.5 0 0 1 5.5 7h2l1.3-2h6.4l1.3 2h2A1.5 1.5 0 0 1 20 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5z" />
    <circle cx="12" cy="12.75" r="3.25" />
  </Icono>
);

export const Lugar = (): JSX.Element => (
  <Icono>
    <path d="M12 21s-6.5-5.4-6.5-10.5a6.5 6.5 0 0 1 13 0C18.5 15.6 12 21 12 21z" />
    <circle cx="12" cy="10.5" r="2.25" />
  </Icono>
);

export const Equis = (): JSX.Element => (
  <Icono>
    <path d="M6 6l12 12M18 6L6 18" />
  </Icono>
);

export const Vuelta = (): JSX.Element => (
  <Icono>
    <path d="M4 12a8 8 0 0 1 13.7-5.6L20 8.5M20 4v4.5h-4.5M20 12a8 8 0 0 1-13.7 5.6L4 15.5M4 20v-4.5h4.5" />
  </Icono>
);

export const Adelante = (): JSX.Element => (
  <Icono>
    <path d="M9 5l7 7-7 7" />
  </Icono>
);
