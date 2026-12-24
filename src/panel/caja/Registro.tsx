import { useState } from 'react';
import type { ApiCaja, ResultadoRegistro } from './tipos';

interface Props {
  nombre: string;
  telefono: string;
  /** The page of the privacy notice, for the customer to read before accepting it. */
  privacidad: string;
  registrar: ApiCaja['registrarCliente'];
  /** The number already had a customer: the name of the register goes on the ticket. */
  onNombre: (nombre: string) => void;
}

interface Envio {
  datos: Record<string, string | boolean>;
  respuesta: ResultadoRegistro;
}

const SIN_RESPUESTA: ResultadoRegistro = {
  ok: false,
  errors: { red: 'No se pudo registrar al cliente. Inténtalo de nuevo.' },
  owner: null
};

/**
 * The sign-up of a customer whose phone has no web account, with the name and the phone already
 * written on the ticket. The cashier never leaves the sale: the server answers with the invitation
 * and WhatsApp opens in another tab. Who does not want an account goes on without one.
 */
export function Registro({ nombre, telefono, privacidad, registrar, onNombre }: Props): JSX.Element {
  const [aviso, setAviso] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [envio, setEnvio] = useState<Envio | null>(null);
  const datos = { nombre, whatsapp: telefono, aviso };
  const respuesta = envio?.respuesta;

  const enviar = async () => {
    setEnviando(true);
    setEnvio({ datos, respuesta: await registrar(datos).catch(() => SIN_RESPUESTA) });
    setEnviando(false);
  };

  if (respuesta?.ok) {
    return (
      <div className="flex flex-col gap-2">
        <p role="status">Cliente registrado: {respuesta.name}</p>
        <a className="caja-opcion self-start" href={respuesta.invitation} target="_blank" rel="noopener noreferrer">
          Enviar invitación por WhatsApp
        </a>
      </div>
    );
  }

  const dueno = respuesta?.owner ?? null;
  // What is missing stops being said as soon as its field changes; the rest stays.
  const ahora: Envio['datos'] = datos;
  const faltas = Object.entries(respuesta?.errors ?? {}).filter(([campo]) => ahora[campo] === envio?.datos[campo]);
  return (
    <div className="flex flex-col gap-2">
      <span className="caja-etiqueta">¿Quiere abrir su cuenta?</span>
      <label className="caja-puntos">
        <input type="checkbox" className="size-5" checked={aviso} onChange={(e) => setAviso(e.target.checked)} />
        <span>
          El cliente aceptó el{' '}
          <a className="font-semibold underline underline-offset-4" href={privacidad} target="_blank" rel="noopener noreferrer">
            aviso de privacidad
          </a>
        </span>
      </label>
      {dueno ? (
        <div role="alert" className="flex flex-col gap-2">
          <p>Ese número ya es de {dueno}.</p>
          <button
            type="button"
            className="caja-opcion self-start"
            onClick={() => {
              onNombre(dueno);
              setEnvio(null);
            }}
          >
            Usar su registro
          </button>
        </div>
      ) : faltas.length > 0 ? (
        <ul role="alert" className="flex flex-col gap-1 text-meta text-red-text">
          {faltas.map(([campo, texto]) => (
            <li key={campo}>{texto}</li>
          ))}
        </ul>
      ) : null}
      <button type="button" className="caja-opcion self-start" disabled={enviando} onClick={enviar}>
        Registrar cliente
      </button>
    </div>
  );
}
