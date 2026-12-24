interface TituloProps {
  id: string;
  /** Lo que se lee en el celular: una palabra. */
  corto: string;
  /** El título completo, donde hay lugar. */
  children: string;
  className?: string;
}

/**
 * El título de una tarjeta: una palabra en el celular y completo en la computadora. El lector de
 * pantalla oye el completo en los dos, así que el nombre de la sección no cambia.
 */
export function Titulo({ id, corto, children, className = '' }: TituloProps): JSX.Element {
  return (
    <h3 id={id} className={`text-titulo ${className}`}>
      <span aria-hidden="true" className="lg:hidden">
        {corto}
      </span>
      <span className="sr-only lg:not-sr-only">{children}</span>
    </h3>
  );
}
