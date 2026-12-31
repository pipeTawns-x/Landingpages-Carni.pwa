import { useState, type FormEvent } from 'react';
import { api } from '@src/lib/api';
import { Cargando, Fallo } from '../Estados';
import { fallaDe, type Falla } from '../fallas';
import { useDirecciones, useFacturacion, type Recurso } from '../hooks';
import type { CamposDireccion, Cuenta, Direccion } from '../tipos';

const MAXIMO = 5;
const VACIA: CamposDireccion = { calle: '', ciudad: '', estado: '', pais: 'México', codigo_postal: '' };
const CAMPOS: { nombre: keyof CamposDireccion; etiqueta: string; autocompletar: string; teclado?: 'numeric' }[] = [
  { nombre: 'calle', etiqueta: 'Calle y número', autocompletar: 'street-address' },
  { nombre: 'ciudad', etiqueta: 'Ciudad', autocompletar: 'address-level2' },
  { nombre: 'estado', etiqueta: 'Estado', autocompletar: 'address-level1' },
  { nombre: 'codigo_postal', etiqueta: 'Código postal', autocompletar: 'postal-code', teclado: 'numeric' },
  { nombre: 'pais', etiqueta: 'País', autocompletar: 'country-name' }
];

export function Datos({ cuenta }: { cuenta: Recurso<Cuenta> }): JSX.Element {
  return (
    <>
      <Quien cuenta={cuenta} />
      <Direcciones alCambiar={cuenta.recargar} />
      <a className="mi-cuenta__boton mi-cuenta__boton--ancho" href="/acceso/?salir=1">
        Cerrar sesión
      </a>
    </>
  );
}

function Quien({ cuenta }: { cuenta: Recurso<Cuenta> }): JSX.Element {
  if (cuenta.estado === 'cargando') return <Cargando />;
  if (cuenta.estado === 'error') return <Fallo falla={cuenta.falla} reintentar={cuenta.recargar} />;
  const { nombre, correo, telefono } = cuenta.datos;
  return (
    <dl className="mi-cuenta__tarjeta mi-cuenta__datos">
      <dt>Nombre</dt>
      <dd>{nombre || 'Sin nombre'}</dd>
      <dt>Correo</dt>
      <dd>{correo}</dd>
      <dt>Teléfono</dt>
      <dd>{telefono ?? 'Sin teléfono'}</dd>
    </dl>
  );
}

/** `alCambiar`: the zone under the name of the person comes from these addresses. */
function Direcciones({ alCambiar }: { alCambiar: () => void }): JSX.Element {
  const direcciones = useDirecciones();
  const facturacion = useFacturacion();
  /** The id being edited, 'nueva' for a new one, or none. */
  const [editando, setEditando] = useState<number | 'nueva' | null>(null);
  const [porBorrar, setPorBorrar] = useState<number | null>(null);
  const [falla, setFalla] = useState<Falla | null>(null);
  const [ocupado, setOcupado] = useState(false);

  if (direcciones.estado === 'cargando' || facturacion.estado === 'cargando') return <Cargando />;
  if (direcciones.estado === 'error') return <Fallo falla={direcciones.falla} reintentar={direcciones.recargar} />;
  if (facturacion.estado === 'error') return <Fallo falla={facturacion.falla} reintentar={facturacion.recargar} />;

  const lista = direcciones.datos.direcciones;
  const enFacturas = facturacion.datos.direccion;

  async function cambiar(accion: () => Promise<unknown>): Promise<void> {
    setFalla(null);
    setOcupado(true);
    try {
      await accion();
      direcciones.recargar();
      facturacion.recargar();
      alCambiar();
    } catch (error) {
      setFalla(fallaDe(error));
    } finally {
      setOcupado(false);
    }
  }

  const terminar = (): void => {
    setEditando(null);
    direcciones.recargar();
    alCambiar();
  };

  return (
    <section aria-labelledby="mi-cuenta-direcciones">
      <h3 id="mi-cuenta-direcciones">Direcciones</h3>
      {falla ? (
        <p className="mi-cuenta__error" role="alert">
          {falla.mensaje}
        </p>
      ) : null}
      {lista.length ? null : <p className="mi-cuenta__nota">Todavía no guardas ninguna dirección.</p>}
      <ul className="mi-cuenta__tarjetas">
        {lista.map((d) => (
          <li key={d.id} className="mi-cuenta__tarjeta">
            {editando === d.id ? (
              <Formulario direccion={d} guardar={direcciones.guardar} listo={terminar} cancelar={() => setEditando(null)} />
            ) : (
              <>
                <p>
                  <strong>{d.calle}</strong>
                </p>
                <p>
                  {d.ciudad}, {d.estado}, {d.codigo_postal}, {d.pais}
                </p>
                {d.id === enFacturas ? <p className="mi-cuenta__marca">En facturas</p> : null}
                {porBorrar === d.id ? (
                  <div className="mi-cuenta__acciones">
                    <p>¿Borrar esta dirección?</p>
                    <button
                      type="button"
                      className="mi-cuenta__boton mi-cuenta__boton--fuerte"
                      disabled={ocupado}
                      onClick={() => {
                        setPorBorrar(null);
                        void cambiar(() => direcciones.borrar(d.id));
                      }}
                    >
                      Sí, borrar
                    </button>
                    <button type="button" className="mi-cuenta__boton" onClick={() => setPorBorrar(null)}>
                      No
                    </button>
                  </div>
                ) : (
                  <div className="mi-cuenta__acciones">
                    <button type="button" className="mi-cuenta__boton" onClick={() => setEditando(d.id)}>
                      Editar
                    </button>
                    <button type="button" className="mi-cuenta__boton" onClick={() => setPorBorrar(d.id)}>
                      Borrar
                    </button>
                    <button
                      type="button"
                      className="mi-cuenta__boton"
                      disabled={ocupado}
                      onClick={() =>
                        void cambiar(() =>
                          d.id === enFacturas
                            ? api.delete('cuenta/facturacion/')
                            : api.put('cuenta/facturacion/', { direccion: d.id })
                        )
                      }
                    >
                      {d.id === enFacturas ? 'Quitar de facturas' : 'Usar en facturas'}
                    </button>
                  </div>
                )}
              </>
            )}
          </li>
        ))}
      </ul>
      {editando === 'nueva' ? (
        <div className="mi-cuenta__tarjeta">
          <Formulario guardar={direcciones.guardar} listo={terminar} cancelar={() => setEditando(null)} />
        </div>
      ) : lista.length < MAXIMO ? (
        <button type="button" className="mi-cuenta__boton mi-cuenta__boton--ancho" onClick={() => setEditando('nueva')}>
          Agregar dirección
        </button>
      ) : (
        <p className="mi-cuenta__nota">Ya tienes {MAXIMO} direcciones, el máximo.</p>
      )}
    </section>
  );
}

interface FormularioProps {
  direccion?: Direccion;
  guardar: (id: number | null, campos: CamposDireccion) => Promise<unknown>;
  listo: () => void;
  cancelar: () => void;
}

function Formulario({ direccion, guardar, listo, cancelar }: FormularioProps): JSX.Element {
  const [campos, setCampos] = useState<CamposDireccion>(() => {
    if (!direccion) return VACIA;
    const { calle, ciudad, estado, pais, codigo_postal } = direccion;
    return { calle, ciudad, estado, pais, codigo_postal };
  });
  const [falla, setFalla] = useState<Falla | null>(null);
  const [guardando, setGuardando] = useState(false);

  async function enviar(evento: FormEvent): Promise<void> {
    evento.preventDefault();
    setFalla(null);
    setGuardando(true);
    try {
      await guardar(direccion?.id ?? null, campos);
      listo();
    } catch (error) {
      setFalla(fallaDe(error));
      setGuardando(false);
    }
  }

  return (
    <form className="mi-cuenta__formulario" onSubmit={enviar}>
      {falla ? (
        <p className="mi-cuenta__error" role="alert">
          {falla.mensaje}
        </p>
      ) : null}
      {CAMPOS.map(({ nombre, etiqueta, autocompletar, teclado }) => {
        const id = `direccion-${nombre}`;
        const mal = falla?.campos[nombre];
        return (
          <div key={nombre}>
            <label htmlFor={id}>{etiqueta}</label>
            <input
              id={id}
              name={nombre}
              required
              autoComplete={autocompletar}
              inputMode={teclado}
              value={campos[nombre]}
              aria-invalid={mal ? true : undefined}
              aria-describedby={mal ? `${id}-mal` : undefined}
              onChange={(e) => setCampos((ya) => ({ ...ya, [nombre]: e.target.value }))}
            />
            {mal ? (
              <p id={`${id}-mal`} className="mi-cuenta__mal">
                {mal}
              </p>
            ) : null}
          </div>
        );
      })}
      <div className="mi-cuenta__acciones">
        <button type="submit" className="mi-cuenta__boton mi-cuenta__boton--fuerte" disabled={guardando}>
          Guardar
        </button>
        <button type="button" className="mi-cuenta__boton" onClick={cancelar}>
          Cancelar
        </button>
      </div>
    </form>
  );
}
