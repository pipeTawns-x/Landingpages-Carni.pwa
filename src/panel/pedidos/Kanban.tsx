import { useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  MouseSensor,
  TouchSensor,
  closestCorners,
  defaultDropAnimationSideEffects,
  useDroppable,
  useSensor,
  useSensors,
  type Announcements,
  type DragEndEvent,
  type DragOverEvent,
  type DragStartEvent,
  type DropAnimation
} from '@dnd-kit/core';
import {
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy
} from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { cn } from '../comun/cn';
import { useMedia } from '../comun/useMedia';
import { columnaDe, moverEntre, type Columnas } from './kanbanUtil';

export interface ColumnaKanban {
  id: string;
  titulo: string;
  /** The name that fits in a fifth of a phone. */
  corto?: string;
}

export interface KanbanProps<T extends { id: string }> {
  columnas: ColumnaKanban[];
  items: Columnas<T>;
  /** Called once when a drop leaves a card in another column, with where it came from and went. */
  onMove: (columnaOrigen: string, indiceOrigen: number, columnaDestino: string, indiceDestino: number) => void;
  renderTarjeta: (item: T) => ReactNode;
  /** The text a screen reader says for a card ("Pedido de Ana"). */
  etiqueta: (item: T) => string;
  claseTarjeta?: (item: T) => string;
  atributosTarjeta?: (item: T) => Record<string, string>;
  /** A card that stays where it is for now: its last move is still on the way. */
  quieta?: (item: T) => boolean;
  /** Where the card flies while it is dragged; a modal dialog needs a layer above it. */
  capa?: HTMLElement | null;
}

// The source card stays in the list at 40 % while its copy flies over the board.
const DROP_ANIMATION: DropAnimation = {
  duration: 220,
  easing: 'cubic-bezier(0.23, 1, 0.32, 1)',
  sideEffects: defaultDropAnimationSideEffects({ styles: { active: { opacity: '0.4' } } })
};

type Partes<T extends { id: string }> = Pick<KanbanProps<T>, 'renderTarjeta' | 'claseTarjeta' | 'atributosTarjeta' | 'quieta'>;

function Tarjeta<T extends { id: string }>({
  item,
  columna,
  arrastrable,
  props
}: {
  item: T;
  columna: string;
  arrastrable: boolean;
  props: Partes<T>;
}) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } = useSortable({
    id: item.id,
    data: { columna },
    disabled: { draggable: !arrastrable || Boolean(props.quieta?.(item)) }
  });
  return (
    <li
      ref={(nodo) => {
        setNodeRef(nodo);
        setActivatorNodeRef(nodo);
      }}
      {...(arrastrable ? attributes : {})}
      // dnd-kit says role="button"; the card holds links and buttons, so it stays a list item.
      role="listitem"
      {...(arrastrable ? listeners : {})}
      {...props.atributosTarjeta?.(item)}
      className={cn('etapa__tarjeta', props.claseTarjeta?.(item))}
      style={{
        transform: CSS.Translate.toString(transform),
        transition,
        opacity: isDragging ? 0.4 : undefined
      }}
    >
      {props.renderTarjeta(item)}
    </li>
  );
}

function ColumnaVista<T extends { id: string }>({
  columna,
  items,
  visible,
  destino,
  arrastrable,
  props
}: {
  columna: ColumnaKanban;
  items: T[];
  visible: boolean;
  destino: boolean;
  arrastrable: boolean;
  props: Partes<T>;
}) {
  const { setNodeRef } = useDroppable({ id: columna.id });
  const titulo = `kanban-${columna.id}`;
  return (
    <section
      aria-labelledby={titulo}
      data-kanban-col={columna.id}
      data-oculta={visible ? undefined : ''}
      data-destino={destino ? '' : undefined}
      className="vidrio etapa"
    >
      <h3 id={titulo} className="etapa__titulo">
        <span data-col-dot className="col-dot" aria-hidden="true" />
        <span className="etapa__nombre">{columna.titulo}</span>
        <span className="etapa__corto">{columna.corto ?? columna.titulo}</span>
        <span data-col-count className="etapa__cuenta tabular-nums">
          {items.length}
        </span>
      </h3>
      <SortableContext items={items.map((item) => item.id)} strategy={verticalListSortingStrategy}>
        <ul ref={setNodeRef} role="list" className="etapa__lista">
          {items.map((item) => (
            <Tarjeta key={item.id} item={item} columna={columna.id} arrastrable={arrastrable} props={props} />
          ))}
          {items.length === 0 && <li className="etapa__vacia">Nada por aquí por ahora.</li>}
        </ul>
      </SortableContext>
    </section>
  );
}

/**
 * A kanban whose columns always fit, side by side, in the width they are given: dragging with the
 * mouse (10 px to start), with a finger held on the card, or with the keyboard (space, arrows,
 * space). On a phone the stages are five buttons and one column shows at a time, with nothing to
 * scroll sideways and nothing to drag: the button of the card moves it.
 */
export function Kanban<T extends { id: string }>(props: KanbanProps<T>) {
  const { columnas, items, onMove, etiqueta } = props;
  const [vivo, setVivo] = useState<Columnas<T> | null>(null);
  const [activo, setActivo] = useState<T | null>(null);
  const vivoRef = useRef<Columnas<T> | null>(null);
  const origen = useRef<{ columna: string; indice: number } | null>(null);
  const [visible, setVisible] = useState(
    () => (columnas.find((columna) => (items[columna.id] ?? []).length > 0) ?? columnas[0])?.id
  );
  const todasALaVista = useMedia('(min-width: 48rem)');

  const sensores = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 10 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 220, tolerance: 8 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates })
  );

  const actual = vivo ?? items;
  const titulos = Object.fromEntries(columnas.map((columna) => [columna.id, columna.titulo]));

  function fijar(siguiente: Columnas<T> | null) {
    vivoRef.current = siguiente;
    setVivo(siguiente);
  }

  function alEmpezar(evento: DragStartEvent) {
    const id = String(evento.active.id);
    const columna = columnaDe(items, id);
    if (!columna) return;
    origen.current = { columna, indice: items[columna].findIndex((item) => item.id === id) };
    setActivo(items[columna][origen.current.indice]);
    fijar(items);
  }

  function alPasarSobre(evento: DragOverEvent) {
    const { active, over } = evento;
    if (!over) return;
    const base = vivoRef.current ?? items;
    const siguiente = moverEntre(base, String(active.id), String(over.id));
    if (siguiente !== base) fijar(siguiente);
  }

  function alSoltar(evento: DragEndEvent) {
    const { active, over } = evento;
    const desde = origen.current;
    const base = vivoRef.current ?? items;
    origen.current = null;
    setActivo(null);
    fijar(null);
    if (!desde || !over) return;
    const id = String(active.id);
    const columna = columnaDe(base, id);
    if (!columna || columna === desde.columna) return;
    onMove(desde.columna, desde.indice, columna, base[columna].findIndex((item) => item.id === id));
  }

  function alCancelar() {
    origen.current = null;
    setActivo(null);
    fijar(null);
  }

  const nombreDe = (id: string | number) => {
    const columna = columnaDe(actual, String(id));
    const item = columna ? actual[columna]?.find((candidato) => candidato.id === String(id)) : undefined;
    return item ? etiqueta(item) : 'Pedido';
  };
  const anuncios: Announcements = {
    onDragStart: ({ active }) => `${nombreDe(active.id)} levantado.`,
    onDragOver: ({ active, over }) => {
      const columna = over ? columnaDe(actual, String(over.id)) : undefined;
      return columna ? `${nombreDe(active.id)} sobre la etapa ${titulos[columna]}.` : undefined;
    },
    onDragEnd: ({ active, over }) => {
      const columna = over ? columnaDe(actual, String(over.id)) : undefined;
      return columna ? `${nombreDe(active.id)} soltado en ${titulos[columna]}.` : `${nombreDe(active.id)} soltado sin cambios.`;
    },
    onDragCancel: ({ active }) => `Movimiento cancelado. ${nombreDe(active.id)} sigue en su etapa.`
  };

  return (
    <DndContext
      sensors={sensores}
      collisionDetection={closestCorners}
      onDragStart={alEmpezar}
      onDragOver={alPasarSobre}
      onDragEnd={alSoltar}
      onDragCancel={alCancelar}
      accessibility={{
        announcements: anuncios,
        screenReaderInstructions: {
          draggable:
            'Para mover un pedido, presiona espacio. Usa las flechas para elegir la etapa y espacio para soltarlo. Escape cancela.'
        }
      }}
    >
      <div role="group" aria-label="Etapa que se muestra" className="vidrio etapas-movil">
        {columnas.map((columna) => (
          <button
            key={columna.id}
            type="button"
            aria-pressed={columna.id === visible}
            onClick={() => setVisible(columna.id)}
            className="etapa-boton"
          >
            <span className="etapa-boton__cuenta tabular-nums">{(actual[columna.id] ?? []).length}</span>
            <span className="etapa-boton__nombre">{columna.corto ?? columna.titulo}</span>
          </button>
        ))}
      </div>
      <div data-board className="tablero-etapas">
        {columnas.map((columna) => (
          <ColumnaVista
            key={columna.id}
            columna={columna}
            items={actual[columna.id] ?? []}
            visible={columna.id === visible}
            destino={activo !== null && columnaDe(actual, activo.id) === columna.id}
            arrastrable={todasALaVista}
            props={props}
          />
        ))}
      </div>
      {/* In <body>, above every pane: a column clips what goes out of it. */}
      {createPortal(
        <DragOverlay dropAnimation={DROP_ANIMATION}>
          {activo ? (
            <div className={cn(props.claseTarjeta?.(activo), 'tarjeta-flotante cursor-grabbing')} {...props.atributosTarjeta?.(activo)}>
              {props.renderTarjeta(activo)}
            </div>
          ) : null}
        </DragOverlay>,
        props.capa ?? document.body
      )}
    </DndContext>
  );
}
