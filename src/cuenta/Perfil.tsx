import { useRef, useState, type ChangeEvent } from 'react';
import { iniciales } from '@src/ui/retrato';
import { fallaDe } from './fallas';
import { quitarFoto, subirFoto, TIPOS } from './foto';
import type { Recurso } from './hooks';
import { Camara, Lugar } from './Iconos';
import type { Cuenta } from './tipos';

const LADO_EN_PANTALLA = 112;
const PAPELES = { carnicero: 'Trabajas en la tienda', repartidor: 'Hoy repartes' } as const;

/** Who the account is: the photo inside the copper ring of the store, the name and the zone. */
export function Perfil({ cuenta }: { cuenta: Recurso<Cuenta> }): JSX.Element {
  const datos = cuenta.estado === 'listo' ? cuenta.datos : null;
  const archivo = useRef<HTMLInputElement>(null);
  const [ocupado, setOcupado] = useState(false);
  const [aviso, setAviso] = useState<{ texto: string; mal: boolean } | null>(null);

  async function cambiar(accion: () => Promise<unknown>, hecho: string): Promise<void> {
    setAviso(null);
    setOcupado(true);
    try {
      await accion();
      setAviso({ texto: hecho, mal: false });
      cuenta.recargar();
    } catch (error) {
      // What the browser could not open is an Error with its own words; the rest, of the server.
      const propio = error instanceof Error && !('response' in error) && !('isAxiosError' in error);
      setAviso({ texto: propio ? error.message : fallaDe(error).mensaje, mal: true });
    } finally {
      setOcupado(false);
    }
  }

  function elegida(evento: ChangeEvent<HTMLInputElement>): void {
    const foto = evento.target.files?.[0];
    evento.target.value = ''; // so the same file can be chosen again after a failure
    if (foto) void cambiar(() => subirFoto(foto), 'Tu foto quedó guardada.');
  }

  return (
    <div className="mi-cuenta__perfil" aria-busy={ocupado}>
      <span className="mi-cuenta__foto boton-cobre" data-ocupado={ocupado || undefined}>
        {datos?.foto ? (
          <img key={datos.foto} src={datos.foto} alt="Tu foto" width={LADO_EN_PANTALLA} height={LADO_EN_PANTALLA} />
        ) : (
          <span aria-hidden="true">{datos ? iniciales(datos.nombre) : ''}</span>
        )}
      </span>
      <div className="mi-cuenta__quien">
        <p className="mi-cuenta__nombre">{datos ? datos.nombre || 'Mi cuenta' : ' '}</p>
        {datos?.ubicacion ? (
          <p className="mi-cuenta__zona">
            <Lugar />
            {datos.ubicacion}
          </p>
        ) : null}
        {datos?.papel ? <p className="mi-cuenta__zona">{PAPELES[datos.papel]}</p> : null}
      </div>
      {datos ? (
        <div className="mi-cuenta__cambiar">
          <input ref={archivo} type="file" accept={TIPOS} hidden aria-label="Elegir una foto" onChange={elegida} />
          <button type="button" className="mi-cuenta__boton" disabled={ocupado} onClick={() => archivo.current?.click()}>
            <Camara />
            {datos.foto ? 'Cambiar foto' : 'Poner mi foto'}
          </button>
          {datos.foto ? (
            <button
              type="button"
              className="mi-cuenta__boton mi-cuenta__boton--quieto"
              disabled={ocupado}
              onClick={() => void cambiar(quitarFoto, 'Quitamos tu foto.')}
            >
              Quitar
            </button>
          ) : null}
        </div>
      ) : null}
      <p className={aviso?.mal ? 'mi-cuenta__aviso mi-cuenta__mal' : 'mi-cuenta__aviso'} role={aviso?.mal ? 'alert' : 'status'}>
        {ocupado ? 'Guardando…' : aviso?.texto}
      </p>
    </div>
  );
}
