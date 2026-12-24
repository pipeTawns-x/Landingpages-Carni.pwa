const TRAZOS = {
  camion: 'M3 6.5h11v10H3zM14 10h4l3 3v3.5h-7zM7 19a1.75 1.75 0 1 0 0-3.5A1.75 1.75 0 0 0 7 19ZM17.5 19a1.75 1.75 0 1 0 0-3.5 1.75 1.75 0 0 0 0 3.5Z',
  bolsa: 'M5.5 8h13l1 12h-15zM9 10.5V7a3 3 0 0 1 6 0v3.5',
  ticket: 'M6 3h12v18l-2-1.5-2 1.5-2-1.5-2 1.5-2-1.5L6 21zM9.5 8h5M9.5 12h5',
  flecha: 'M5 12h14M13 6l6 6-6 6'
} as const;

/** One icon of the panel. It is decoration: the text beside it, or the label of its button, names it. */
export function Icono({ nombre, clase = 'icono' }: { nombre: keyof typeof TRAZOS; clase?: string }) {
  return (
    <svg
      className={clase}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d={TRAZOS[nombre]} />
    </svg>
  );
}
