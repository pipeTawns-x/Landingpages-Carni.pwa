import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { api } from '@src/lib/api';

export interface AsistenteProps {
  /** Where the chat is shown: the floating drawer of the store, or inside «Mi cuenta». */
  lugar?: 'tienda' | 'cuenta';
  /** The WhatsApp address of Ajustes: the only outside address that becomes a link. */
  whatsapp?: string;
  /** Still sent by `ui/Carcasa`, which nothing mounts yet. */
  pagina?: 'inicio' | 'catalogo';
}

interface Producto {
  id: number;
  nombre: string;
  precio: string;
  foto: string;
  direccion: string;
}

interface Mensaje {
  rol: 'persona' | 'asistente';
  texto: string;
  productos?: Producto[];
  aviso?: string;
}

const RUTA = 'asistente/mensajes/';
// The model can take a while the first time it is loaded.
const ESPERA_MS = 45_000;
const SIN_RESPUESTA = 'No pude enviar tu mensaje. Revisa tu conexión e intenta otra vez.';
const SALUDOS = {
  tienda: '¡Hola! Pregúntame por nuestros cortes, recetas, horarios o envíos.',
  cuenta: '¡Hola! Pregúntame por tu última compra, nuestros cortes o una receta.'
};
// Our own pages and a WhatsApp number; anything glued to a domain is left as text.
const DIRECCIONES = /(?<![\w.\-/])(\/productos\/[\w\-/]*|\/acceso\/[\w\-/]*|(?:https:\/\/)?wa\.me\/\d+)/g;

/** The text of an answer, with our own addresses as links. Never markup. */
function conEnlaces(texto: string, whatsapp: string): ReactNode[] {
  const nuestro = whatsapp.replace(/^https:\/\//, '');
  return texto.split(DIRECCIONES).map((parte, i) => {
    if (i % 2 === 0) return parte;
    if (parte.startsWith('/')) {
      return (
        <a key={i} href={parte}>
          {parte}
        </a>
      );
    }
    if (parte.replace(/^https:\/\//, '') !== nuestro) return parte;
    return (
      <a key={i} href={whatsapp} target="_blank" rel="noopener noreferrer">
        {parte}
      </a>
    );
  });
}

function Productos({ productos }: { productos: Producto[] }): JSX.Element {
  return (
    <ul className="chat-productos">
      {productos.map((p) => (
        <li key={p.id}>
          <a className="chat-producto" href={p.direccion}>
            {p.foto ? <img src={p.foto} alt="" width="48" height="48" loading="lazy" /> : <span />}
            <span className="chat-producto__nombre">{p.nombre}</span>
            <strong className="chat-producto__precio">{p.precio}</strong>
          </a>
        </li>
      ))}
    </ul>
  );
}

/** The conversation with the store: messages, products, and the form. */
export function Asistente({ lugar = 'tienda', whatsapp = '' }: AsistenteProps): JSX.Element {
  const [mensajes, setMensajes] = useState<Mensaje[]>([]);
  const [texto, setTexto] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState('');
  const historial = useRef<HTMLDivElement>(null);
  // The window of «Mi cuenta» can be open over the floating chat: each one has its own ids.
  const id = lugar === 'cuenta' ? 'cuentaChat' : 'chat';
  // A second Enter can arrive before the disabled button is painted.
  const ocupado = useRef(false);

  useEffect(() => {
    let vivo = true;
    api
      .get<{ mensajes: Mensaje[] }>(RUTA)
      .then(({ data }) => {
        if (vivo) setMensajes((ya) => [...data.mensajes, ...ya]);
      })
      // Without the saved conversation the chat still works.
      .catch(() => {});
    return () => {
      vivo = false;
    };
  }, []);

  useEffect(() => {
    const caja = historial.current;
    if (caja) caja.scrollTop = caja.scrollHeight;
  }, [mensajes, enviando, error]);

  async function enviar(evento: FormEvent): Promise<void> {
    evento.preventDefault();
    const dicho = texto.trim();
    if (!dicho || ocupado.current) return;
    ocupado.current = true;
    setEnviando(true);
    setError('');
    setTexto('');
    setMensajes((ya) => [...ya, { rol: 'persona', texto: dicho }]);
    try {
      const { data } = await api.post(RUTA, { mensaje: dicho }, { timeout: ESPERA_MS });
      setMensajes((ya) => [
        ...ya.slice(0, -1),
        // As the store kept it: a card or a password does not stay on the screen either.
        { rol: 'persona', texto: data.mensaje ?? dicho },
        { rol: 'asistente', texto: data.respuesta, productos: data.productos, aviso: data.aviso }
      ]);
    } catch (fallo) {
      const dado = (fallo as { response?: { data?: { error?: string } } }).response?.data?.error;
      setError(dado ?? SIN_RESPUESTA);
      // Not sent: it goes back to the field.
      setMensajes((ya) => ya.slice(0, -1));
      setTexto(dicho);
    } finally {
      ocupado.current = false;
      setEnviando(false);
    }
  }

  async function borrar(): Promise<void> {
    setError('');
    try {
      await api.delete(RUTA);
      setMensajes([]);
    } catch {
      setError('No pude borrar la conversación. Intenta otra vez.');
    }
  }

  return (
    <>
      <div className="chat-messages" id={`${id}Messages`} ref={historial} role="log" aria-live="polite" aria-label="Mensajes del chat">
        <p className="chat-bubble chat-bubble--bot">{SALUDOS[lugar]}</p>
        {mensajes.map((m, i) =>
          m.rol === 'persona' ? (
            <p key={i} className="chat-bubble chat-bubble--user">
              {m.texto}
            </p>
          ) : (
            <div key={i} className="chat-turno">
              <p className="chat-bubble chat-bubble--bot">{conEnlaces(m.texto, whatsapp)}</p>
              {m.productos?.length ? <Productos productos={m.productos} /> : null}
              {m.aviso ? <p className="chat-turno__aviso">{m.aviso}</p> : null}
            </div>
          )
        )}
        {enviando ? <p className="chat-bubble chat-bubble--bot">Escribiendo…</p> : null}
      </div>

      {error ? (
        <p className="chat-error" role="alert">
          {error}
        </p>
      ) : null}
      <div className="chat-pie">
        <p>El chat revisa los mensajes de riesgo. No escribas contraseñas ni datos de tu tarjeta.</p>
        {mensajes.length ? (
          <button type="button" onClick={borrar} disabled={enviando}>
            Borrar conversación
          </button>
        ) : null}
      </div>

      <form className="chat-input" id={`${id}Form`} onSubmit={enviar} noValidate>
        <label className="visually-hidden" htmlFor={`${id}Input`}>
          Escribe tu mensaje
        </label>
        <input
          className="chat-input__field"
          id={`${id}Input`}
          type="text"
          placeholder="Escribe tu mensaje..."
          autoComplete="off"
          maxLength={500}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
        />
        <button className="chat-input__send" id={`${id}Send`} type="submit" aria-label="Enviar mensaje" disabled={enviando}>
          <svg className="site-icon" aria-hidden="true">
            <use href="#i-send" />
          </svg>
        </button>
      </form>
    </>
  );
}
