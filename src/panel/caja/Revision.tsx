import { useEffect, useId, useRef } from 'react';

interface Props {
  avisos: string[];
  /** What is charged, already written in its currency. */
  importe: string;
  /** The order is only saved, to be paid later (WhatsApp). */
  porCobrar?: boolean;
  onCorregir: () => void;
  onCobrar: () => void;
}

/** One question before charging a ticket out of the ordinary. «Corregir» has the focus. */
export function Revision({ avisos, importe, porCobrar, onCorregir, onCobrar }: Props): JSX.Element {
  const id = useId();
  const dialogo = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const ventana = dialogo.current;
    if (ventana?.showModal) ventana.showModal();
    else ventana?.setAttribute('open', '');
  }, []);

  return (
    <dialog
      ref={dialogo}
      className="caja-revision"
      aria-labelledby={id}
      onCancel={(evento) => {
        evento.preventDefault();
        onCorregir();
      }}
    >
      <h2 id={id} className="font-display text-titulo">
        Revisa el ticket
      </h2>
      <ul role="list" className="flex flex-col gap-2">
        {avisos.map((aviso) => (
          <li key={aviso}>{aviso}</li>
        ))}
      </ul>
      <div className="caja-revision__botones">
        <button type="button" className="boton-vidrio caja-boton" autoFocus onClick={onCorregir}>
          Corregir
        </button>
        <button type="button" className="caja-boton-tinta" onClick={onCobrar}>
          {porCobrar ? 'Está bien, guardar pedido' : `Está bien, cobrar ${importe}`}
        </button>
      </div>
    </dialog>
  );
}
