/** El enlace del Inicio a la página de ventas, donde están todos los cortes y su tabla. */
import { Flecha } from './Flecha';

export function EnlaceATodos({ href }: { href: string }): JSX.Element {
  return (
    <a
      href={href}
      className="-mb-2 inline-flex min-h-11 w-fit items-center gap-1.5 text-ui font-semibold decoration-sand underline-offset-4 hover:underline"
    >
      Ver todos los cortes
      <Flecha className="size-4" />
    </a>
  );
}
