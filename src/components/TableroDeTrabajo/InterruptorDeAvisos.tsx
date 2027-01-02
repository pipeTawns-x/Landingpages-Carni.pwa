import type { Avisos } from './useAvisos';

interface InterruptorProps extends Pick<Avisos, 'encendidos' | 'suena'> {
  alCambiar: () => void;
}

/** The switch of the bell. It says what it does while it is off, and why it is silent if it is. */
export function InterruptorDeAvisos({ encendidos, suena, alCambiar }: InterruptorProps): JSX.Element {
  const pista = encendidos ? 'Toca la pantalla para que pueda sonar.' : 'Con este tablero abierto, suena cuando te llega un pedido.';
  return (
    <div className="trabajo__avisos">
      <button type="button" role="switch" aria-checked={encendidos} className="trabajo__interruptor" onClick={alCambiar}>
        <svg className="trabajo__icono" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 1.5h-15L6 16.5ZM10 20.5a2.1 2.1 0 0 0 4 0" />
          {encendidos ? <path d="M2.5 9.5A9 9 0 0 1 5 4.5M21.5 9.5A9 9 0 0 0 19 4.5" /> : null}
        </svg>
        Avisos
        <span className="trabajo__palanca" aria-hidden="true" />
      </button>
      {encendidos && suena ? null : <p>{pista}</p>}
    </div>
  );
}
