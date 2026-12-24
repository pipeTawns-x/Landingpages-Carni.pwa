import type { Despachador } from './tipos';

/** A circle with initials. There is no photo source yet; with one, an <img> takes its place. */
export function Iniciales({ texto, chico = false }: { texto: string; chico?: boolean }) {
  return (
    <span className={chico ? 'avatar-iniciales avatar-iniciales--chico' : 'avatar-iniciales'} aria-hidden="true">
      {texto}
    </span>
  );
}

/** Who is dispatching an order. The name is the text, the circle is decoration. */
export function AvatarIniciales({ despachador }: { despachador: Despachador }) {
  return (
    <p data-assignee className="tp__despacha">
      <Iniciales texto={despachador.initials} chico />
      <span>Despacha {despachador.name || 'alguien sin nombre registrado'}</span>
    </p>
  );
}
