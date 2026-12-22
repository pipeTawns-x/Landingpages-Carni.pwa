/** The line icons of the panel: one stroke, drawn inline, hidden from screen readers. */
const PATHS = {
  plus: 'M12 5v14M5 12h14',
  minus: 'M5 12h14',
  check: 'M5 12.5 9.5 17 19 7.5',
  up: 'm6 15 6-6 6 6',
  down: 'm6 9 6 6 6-6',
  close: 'M6 6l12 12M18 6 6 18',
  search: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14ZM16.5 16.5 21 21',
  box: 'm12 3 8 4.5v9L12 21l-8-4.5v-9ZM4 7.5l8 4.5 8-4.5M12 12v9'
};

export function Icon({ name }: { name: keyof typeof PATHS }): JSX.Element {
  return (
    <svg className="size-5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d={PATHS[name]} />
    </svg>
  );
}

/** The photo of a product, or a quiet box when it has none. Decorative: the name is next to it. */
export function Thumb({ src }: { src: string }): JSX.Element {
  return src ? (
    <img className="size-12 shrink-0 rounded-control border border-border object-cover" src={src} alt="" loading="lazy" width="48" height="48" />
  ) : (
    <span aria-hidden="true" className="grid size-12 shrink-0 place-items-center rounded-control border border-border bg-surface-3 text-text-muted">
      <Icon name="box" />
    </span>
  );
}
