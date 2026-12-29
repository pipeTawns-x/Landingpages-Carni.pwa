import { useState } from 'react';
import { Asistente } from '@src/asistente/Asistente';
import { useCuenta } from './hooks';
import { Compras } from './secciones/Compras';
import { Datos } from './secciones/Datos';
import { Puntos } from './secciones/Puntos';
import { Trabajo } from './secciones/Trabajo';

const SECCIONES = ['Compras', 'Puntos', 'Asistente', 'Datos'] as const;
type Seccion = (typeof SECCIONES)[number] | 'Trabajo';

interface MiCuentaProps {
  whatsapp?: string;
  cerrar: () => void;
}

export function MiCuenta({ whatsapp, cerrar }: MiCuentaProps): JSX.Element {
  const cuenta = useCuenta();
  const [seccion, setSeccion] = useState<Seccion>('Compras');
  const datos = cuenta.estado === 'listo' ? cuenta.datos : null;
  const secciones: Seccion[] = datos?.trabaja_en_la_tienda ? [...SECCIONES, 'Trabajo'] : [...SECCIONES];

  return (
    <div className="mi-cuenta__marco">
      <header className="mi-cuenta__cabeza">
        <div>
          <h2 id="mi-cuenta-titulo">Mi cuenta</h2>
          {datos?.nombre ? <p>Hola, {datos.nombre}</p> : null}
        </div>
        <button type="button" className="mi-cuenta__boton" data-cerrar onClick={cerrar}>
          Cerrar
        </button>
      </header>

      <nav className="mi-cuenta__secciones" aria-label="Secciones de tu cuenta">
        {secciones.map((nombre) => (
          <button
            key={nombre}
            type="button"
            aria-current={nombre === seccion ? 'true' : undefined}
            onClick={() => setSeccion(nombre)}
          >
            {nombre}
          </button>
        ))}
      </nav>

      <div className={`mi-cuenta__cuerpo${seccion === 'Asistente' ? ' mi-cuenta__cuerpo--chat' : ''}`}>
        <div className="mi-cuenta__contenido">
          {seccion === 'Compras' ? <Compras /> : null}
          {seccion === 'Puntos' ? <Puntos cuenta={cuenta} /> : null}
          {seccion === 'Asistente' ? <Asistente lugar="cuenta" whatsapp={whatsapp} /> : null}
          {seccion === 'Datos' ? <Datos cuenta={cuenta} /> : null}
          {seccion === 'Trabajo' ? <Trabajo /> : null}
        </div>
      </div>
    </div>
  );
}
