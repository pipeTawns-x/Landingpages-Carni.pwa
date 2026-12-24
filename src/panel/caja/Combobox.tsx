import { useId, useState, type KeyboardEvent, type ReactNode } from 'react';
import { cn } from '../comun/cn';

interface Props<T> {
  etiqueta: string;
  texto: string;
  onTexto: (texto: string) => void;
  items: T[];
  clave: (item: T) => string | number;
  onElegir: (item: T) => void;
  renderItem: (item: T) => ReactNode;
  placeholder?: string;
  inputMode?: 'text' | 'tel' | 'search';
  vacio?: string;
}

/**
 * Combobox of the WAI-ARIA pattern (list autocomplete): the text field keeps focus, the arrows
 * move a highlighted option, Enter picks it and Escape closes the list.
 */
export function Combobox<T>({
  etiqueta,
  texto,
  onTexto,
  items,
  clave,
  onElegir,
  renderItem,
  placeholder,
  inputMode = 'text',
  vacio
}: Props<T>): JSX.Element {
  const id = useId();
  const [abierto, setAbierto] = useState(false);
  const [activo, setActivo] = useState(-1);
  const hayLista = abierto && texto.trim() !== '' && (items.length > 0 || Boolean(vacio && texto.trim().length > 1));

  const elegir = (item: T) => {
    setAbierto(false);
    setActivo(-1);
    onElegir(item);
  };

  const alTeclear = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setAbierto(true);
      setActivo((a) => (items.length ? (a + 1) % items.length : -1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setAbierto(true);
      setActivo((a) => (items.length ? (a <= 0 ? items.length - 1 : a - 1) : -1));
    } else if (e.key === 'Enter') {
      // Enter never submits a form from here: it only picks the highlighted option.
      e.preventDefault();
      if (abierto && activo >= 0 && items[activo]) elegir(items[activo]);
    } else if (e.key === 'Escape') {
      setAbierto(false);
      setActivo(-1);
    }
  };

  return (
    <div className="relative">
      <label htmlFor={`${id}-campo`} className="caja-etiqueta mb-1.5 block">
        {etiqueta}
      </label>
      <input
        id={`${id}-campo`}
        role="combobox"
        aria-expanded={hayLista}
        aria-controls={`${id}-lista`}
        aria-autocomplete="list"
        aria-activedescendant={activo >= 0 ? `${id}-op-${activo}` : undefined}
        autoComplete="off"
        inputMode={inputMode}
        className="caja-campo"
        placeholder={placeholder}
        value={texto}
        onChange={(e) => {
          onTexto(e.target.value);
          setAbierto(true);
          setActivo(-1);
        }}
        onFocus={() => setAbierto(true)}
        onBlur={() => setAbierto(false)}
        onKeyDown={alTeclear}
      />
      <ul
        id={`${id}-lista`}
        role="listbox"
        aria-label={etiqueta}
        hidden={!hayLista}
        className="vidrio caja-lista left-0 right-0 top-full z-20 mt-1 max-h-72 overflow-auto rounded-control p-1"
      >
        {items.map((item, i) => (
          <li
            key={clave(item)}
            id={`${id}-op-${i}`}
            role="option"
            aria-selected={i === activo}
            className={cn('cursor-pointer rounded-control px-3 py-2', i === activo && 'bg-surface-3')}
            onMouseDown={(e) => {
              // mousedown, not click: the input would lose focus and close the list first.
              e.preventDefault();
              elegir(item);
            }}
            onMouseEnter={() => setActivo(i)}
          >
            {renderItem(item)}
          </li>
        ))}
        {items.length === 0 && vacio ? <li className="px-3 py-2 text-meta text-text-muted">{vacio}</li> : null}
      </ul>
    </div>
  );
}
