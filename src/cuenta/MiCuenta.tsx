import { useEffect, useState } from 'react';
import { Asistente } from '@src/asistente/Asistente';
import { Trabajo } from '@src/components/TableroDeTrabajo/Trabajo';
import { TarjetaNivel } from '@src/components/TarjetaNivel/TarjetaNivel';
import { pintarRetrato } from '@src/ui/retrato';
import { Cargando, Fallo } from './Estados';
import { useCuenta, useResumen, type Recurso } from './hooks';
import { Equis } from './Iconos';
import { Perfil } from './Perfil';
import { Compras } from './secciones/Compras';
import { Datos } from './secciones/Datos';
import { Puntos } from './secciones/Puntos';
import type { Cuenta } from './tipos';

const SECCIONES = ['Compras', 'Puntos', 'Asistente', 'Datos'] as const;
export type Seccion = (typeof SECCIONES)[number] | 'Trabajo';

interface MiCuentaProps {
  whatsapp?: string;
  inicial?: Seccion;
  cerrar: () => void;
}

/** The work board, once the store says that this account works in it. */
function Taller({ cuenta }: { cuenta: Recurso<Cuenta> }): JSX.Element {
  if (cuenta.estado === 'error') return <Fallo falla={cuenta.falla} reintentar={cuenta.recargar} />;
  return cuenta.estado === 'listo' ? <Trabajo /> : <Cargando />;
}

export function MiCuenta({ whatsapp, inicial = 'Compras', cerrar }: MiCuentaProps): JSX.Element {
  const cuenta = useCuenta();
  const resumen = useResumen();
  const [elegida, setElegida] = useState<Seccion>(inicial);
  const datos = cuenta.estado === 'listo' ? cuenta.datos : null;
  const trabaja = datos?.trabaja_en_la_tienda ?? false;
  const secciones: Seccion[] = trabaja ? [...SECCIONES, 'Trabajo'] : [...SECCIONES];
  // `#trabajo` in the hands of who does not work in the store is just the account.
  const seccion: Seccion = elegida === 'Trabajo' && datos && !trabaja ? 'Compras' : elegida;

  // The header and the menu behind show the same face: they change with the photo and the zone.
  useEffect(() => {
    if (datos) pintarRetrato(datos);
  }, [datos]);

  return (
    <div className="mi-cuenta__marco" data-seccion={seccion} data-ancho={seccion === 'Trabajo' ? 'tablero' : undefined}>
      <h2 id="mi-cuenta-titulo" className="visually-hidden">
        Mi cuenta
      </h2>
      <button type="button" className="mi-cuenta__cerrar" data-cerrar aria-label="Cerrar" onClick={cerrar}>
        <Equis />
      </button>

      <div className="mi-cuenta__lado">
        <Perfil cuenta={cuenta} />
        {datos ? <TarjetaNivel cuenta={datos} resumen={resumen} /> : <div className="nivel nivel--espera" />}
      </div>

      <nav className="mi-cuenta__secciones" aria-label="Secciones de tu cuenta">
        {secciones.map((nombre) => (
          <button
            key={nombre}
            type="button"
            aria-current={nombre === seccion ? 'true' : undefined}
            onClick={() => setElegida(nombre)}
          >
            {nombre}
          </button>
        ))}
      </nav>

      <div className="mi-cuenta__cuerpo">
        <div className="mi-cuenta__contenido" key={seccion}>
          {seccion === 'Compras' ? <Compras /> : null}
          {seccion === 'Puntos' ? <Puntos cuenta={cuenta} resumen={resumen} /> : null}
          {seccion === 'Asistente' ? <Asistente lugar="cuenta" whatsapp={whatsapp} /> : null}
          {seccion === 'Datos' ? <Datos cuenta={cuenta} /> : null}
          {seccion === 'Trabajo' ? <Taller cuenta={cuenta} /> : null}
        </div>
      </div>
    </div>
  );
}
