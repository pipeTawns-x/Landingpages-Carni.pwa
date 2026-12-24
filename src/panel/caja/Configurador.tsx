import { useId, useState, type FormEvent } from 'react';
import { cotizarLinea, type ModoVenta, type UnidadPeso } from '@src/lib/cotizarLinea';
import { normalizarCantidad } from '@src/lib/solicitudLinea';
import { formatearDinero } from '@src/ventas/formato';
import { Precio } from './Precio';
import type { LineaTicket, ProductoCaja } from './tipos';

export const ETIQUETA_MODO: Record<ModoVenta, string> = {
  money: 'Por precio ($)',
  weight: 'Por peso',
  pieces: 'Por pieza'
};

/** The estimate of a line (the server's quote is the one that counts: this is only a preview). */
export function estimarLinea(l: Pick<LineaTicket, 'producto' | 'mode' | 'amount' | 'unit' | 'thickness_in'>): string | null {
  try {
    return cotizarLinea(l.producto, {
      mode: l.mode,
      amount: normalizarCantidad(l.amount),
      unit: l.unit,
      thickness_in: l.thickness_in,
      currency: 'MXN'
    }).line_total_mxn;
  } catch {
    return null;
  }
}

/** The same line without the discount of today: a money line buys the same kilos. */
export function estimarDeLista(l: Pick<LineaTicket, 'producto' | 'mode' | 'amount' | 'unit' | 'thickness_in'>): string | null {
  const deHoy = estimarLinea(l);
  const { list_price: lista, price_per_kg: hoy } = l.producto;
  if (deHoy === null || lista === null) return deHoy;
  if (l.mode === 'money') return ((Number(deHoy) * Number(lista)) / Number(hoy)).toFixed(2);
  return estimarLinea({ ...l, producto: { ...l.producto, price_per_kg: lista } });
}

function modoInicial(p: ProductoCaja): ModoVenta {
  if (p.sale_modes.includes('weight')) return 'weight';
  return p.sale_modes[0] ?? 'pieces';
}

interface Props {
  producto: ProductoCaja;
  onAgregar: (linea: Omit<LineaTicket, 'clave'>) => void;
  onCancelar: () => void;
}

/**
 * Price, grams or piece: the settings a cashier gives a product before it goes to the ticket.
 * A beige glass panel with dark ink, the look of the configurator of the product sheet in the store.
 */
export function Configurador({ producto, onAgregar, onCancelar }: Props): JSX.Element {
  const id = useId();
  const [mode, setMode] = useState<ModoVenta>(modoInicial(producto));
  const [amount, setAmount] = useState('');
  const [unit, setUnit] = useState<UnidadPeso>('kg');
  const [grosor, setGrosor] = useState('');
  const [note, setNote] = useState('');

  const linea = {
    producto,
    mode,
    amount,
    unit: mode === 'weight' ? unit : null,
    thickness_in: mode === 'pieces' && grosor.trim() ? normalizarCantidad(grosor) : null,
    note: note.trim()
  };
  const total = amount.trim() ? estimarLinea(linea) : null;

  const agregar = (e?: FormEvent) => {
    e?.preventDefault();
    if (total === null) return;
    onAgregar({ ...linea, amount: normalizarCantidad(amount) });
  };

  return (
    <form className="caja-configurador flex flex-col gap-4 p-5" onSubmit={agregar} aria-label={`Configurar ${producto.name}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="caja-etiqueta uppercase tracking-wider">{producto.category}</p>
          <h3 className="font-display text-titulo leading-tight">{producto.name}</h3>
        </div>
        <span className="shrink-0 rounded-pill border border-border px-3 py-1 tabular-nums text-ui">
          <Precio hoy={producto.price_per_kg} antes={producto.list_price} /> / {producto.unit_label}
        </span>
      </div>

      <div role="radiogroup" aria-label="Forma de venta" className="flex flex-wrap gap-2">
        {producto.sale_modes.map((m) => (
          <button key={m} type="button" role="radio" aria-checked={m === mode} className="caja-opcion" onClick={() => setMode(m)}>
            {ETIQUETA_MODO[m]}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-3">
        <label className="flex flex-col gap-1.5" htmlFor={`${id}-cantidad`}>
          <span className="caja-etiqueta">{mode === 'money' ? 'Monto en pesos' : mode === 'weight' ? 'Cantidad' : 'Piezas'}</span>
          <input
            id={`${id}-cantidad`}
            className="caja-campo caja-campo--grande"
            inputMode="decimal"
            autoFocus
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
          />
        </label>
        {mode === 'weight' ? (
          <label className="flex flex-col gap-1.5" htmlFor={`${id}-unidad`}>
            <span className="caja-etiqueta">Unidad</span>
            <select id={`${id}-unidad`} className="caja-campo caja-campo--grande" value={unit} onChange={(e) => setUnit(e.target.value as UnidadPeso)}>
              <option value="kg">kg</option>
              <option value="g">gramos</option>
              <option value="lb">libras</option>
            </select>
          </label>
        ) : null}
        {mode === 'pieces' && producto.asks_thickness ? (
          <label className="flex flex-col gap-1.5" htmlFor={`${id}-grosor`}>
            <span className="caja-etiqueta">Grosor (pulgadas)</span>
            <input id={`${id}-grosor`} className="caja-campo caja-campo--grande" inputMode="decimal" value={grosor} onChange={(e) => setGrosor(e.target.value)} />
          </label>
        ) : null}
      </div>

      <label className="flex flex-col gap-1.5" htmlFor={`${id}-nota`}>
        <span className="caja-etiqueta">Nota del corte (opcional)</span>
        <input id={`${id}-nota`} className="caja-campo" maxLength={200} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
        <span className="font-display text-titulo tabular-nums" aria-live="polite">
          {total === null ? <span className="text-ui text-text-muted">Escribe la cantidad</span> : `≈ ${formatearDinero(String(total))} MXN`}
        </span>
        <div className="flex gap-2">
          <button type="button" className="boton-vidrio caja-boton" onClick={onCancelar}>
            Cancelar
          </button>
          <button type="submit" className="caja-boton-tinta" disabled={total === null}>
            Agregar al ticket
          </button>
        </div>
      </div>
    </form>
  );
}
