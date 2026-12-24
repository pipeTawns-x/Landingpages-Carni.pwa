/** La foto de un corte o, si no tiene o no carga, su inicial sobre las rayas del tablero. */
import { useState } from 'react';

interface FotoCorteProps {
  foto: string;
  nombre: string;
  className: string;
}

export function FotoCorte({ foto, nombre, className }: FotoCorteProps): JSX.Element {
  const [rota, setRota] = useState('');
  if (foto === '' || rota === foto) {
    return (
      <span
        aria-hidden="true"
        className={`rayado grid place-items-center bg-surface-1 font-display text-titulo text-text-muted ${className}`}
      >
        {nombre.charAt(0)}
      </span>
    );
  }
  return <img src={foto} alt="" loading="lazy" decoding="async" onError={() => setRota(foto)} className={`object-cover ${className}`} />;
}
