import { useEffect, useRef, useState, type PointerEvent } from 'react';
import { springValue, styleEffect, transformValue } from 'motion';
import './styles.css';
import { dia, dinero } from '@src/cuenta/formato';
import type { Recurso } from '@src/cuenta/hooks';
import { Vuelta } from '@src/cuenta/Iconos';
import type { Cuenta, Resumen } from '@src/cuenta/tipos';
import { roseton } from './roseton';

const GRABADO = [roseton(100, 37, 58, 37), roseton(56, 15, 34, 15)];
/** The owner names the levels; the metal goes by the place of the level, from the bottom. */
const METALES = ['papel', 'cobre', 'plata', 'oro'] as const;
const INCLINA = { x: 9, y: 13 };
const DESLIZA = 44;
const RESORTE = { stiffness: 190, damping: 22 };

const quieto = (): boolean => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;

interface TarjetaNivelProps {
  cuenta: Cuenta;
  resumen: Recurso<Resumen>;
}

/**
 * The card of the club, the one 3D moment of the store's account: it leans towards the pointer or
 * the finger, and turns over to show the points and what is missing for the next level. One button
 * covers it, so the keyboard turns it too, and only the side in view is read aloud.
 */
export function TarjetaNivel({ cuenta, resumen }: TarjetaNivelProps): JSX.Element {
  const [atras, setAtras] = useState(false);
  const cuerpo = useRef<HTMLDivElement>(null);
  const brillo = useRef<HTMLDivElement>(null);
  const toque = useRef<number | null>(null);
  const [fuerzas] = useState(() => ({
    x: springValue<number>(0, RESORTE),
    y: springValue<number>(0, RESORTE),
    vuelta: springValue<number>(0, { stiffness: 130, damping: 19 })
  }));

  useEffect(() => {
    if (!cuerpo.current || !brillo.current) return;
    const { x, y, vuelta } = fuerzas;
    const soltar = [
      styleEffect(cuerpo.current, { rotateX: x, rotateY: transformValue(() => y.get() + vuelta.get()) }),
      // The light moves against the lean, as it does on a real card.
      styleEffect(brillo.current, {
        x: transformValue(() => `${y.get() * -2.4}%`),
        y: transformValue(() => `${x.get() * 2.4}%`)
      })
    ];
    return () => soltar.forEach((s) => s());
  }, [fuerzas]);

  function voltear(): void {
    const siguiente = !atras;
    setAtras(siguiente);
    if (quieto()) fuerzas.vuelta.jump(siguiente ? 180 : 0);
    else fuerzas.vuelta.set(siguiente ? 180 : 0);
  }

  function inclinar(evento: PointerEvent<HTMLDivElement>): void {
    if (quieto()) return;
    const caja = evento.currentTarget.getBoundingClientRect();
    fuerzas.y.set(((evento.clientX - caja.left) / caja.width - 0.5) * 2 * INCLINA.y);
    fuerzas.x.set(((evento.clientY - caja.top) / caja.height - 0.5) * -2 * INCLINA.x);
  }

  function enderezar(): void {
    toque.current = null;
    fuerzas.x.set(0);
    fuerzas.y.set(0);
  }

  const semana = resumen.estado === 'listo' ? resumen.datos.semana : null;
  const metal = METALES[Math.min(cuenta.lugar_del_nivel ?? 0, METALES.length - 1)];

  return (
    <div
      className="nivel"
      data-metal={metal}
      data-atras={atras || undefined}
      onPointerDown={(e) => {
        toque.current = e.pointerType === 'mouse' ? null : e.clientX;
      }}
      onPointerMove={inclinar}
      onPointerUp={(e) => {
        // A finger that slides across turns it, like a card on a table.
        if (toque.current !== null && Math.abs(e.clientX - toque.current) > DESLIZA) voltear();
        if (e.pointerType !== 'mouse') enderezar();
      }}
      onPointerCancel={enderezar}
      onPointerLeave={enderezar}
    >
      <button
        type="button"
        className="nivel__voltear"
        aria-label={atras ? 'Ver tu nivel' : 'Ver tus puntos y lo que te falta'}
        onClick={voltear}
      />
      <div className="nivel__cuerpo" ref={cuerpo}>
        <div className="nivel__cara" aria-hidden={atras}>
          <svg className="nivel__grabado" viewBox="-110 -110 220 220" aria-hidden="true">
            {GRABADO.map((d) => (
              <path key={d.length} d={d} />
            ))}
          </svg>
          <div className="nivel__luz" ref={brillo} />
          <p className="nivel__club">Club Misericordia</p>
          <span className="nivel__pista">
            <Vuelta />
          </span>
          <p className="nivel__nombre">{cuenta.nivel ?? 'Sin nivel'}</p>
          <p className="nivel__pie">{cuenta.nivel ? 'Tu nivel de esta semana' : 'Empieza con tu próxima compra'}</p>
        </div>

        <div className="nivel__cara nivel__cara--atras" aria-hidden={!atras}>
          <p className="nivel__puntos">
            <strong>{cuenta.puntos.toLocaleString('es-MX')}</strong> {cuenta.puntos === 1 ? 'punto' : 'puntos'}
          </p>
          <span className="nivel__pista">
            <Vuelta />
          </span>
          <Falta semana={semana} atras={atras} />
        </div>
      </div>
    </div>
  );
}

function Falta({ semana, atras }: { semana: Resumen['semana'] | null; atras: boolean }): JSX.Element | null {
  if (!semana?.nivel) return null;
  if (!semana.siguiente) return <p className="nivel__falta">Ya estás en el nivel más alto.</p>;
  const { desde, falta, nombre } = semana.siguiente;
  const avance = Math.min(1, Math.max(0, Number(semana.gastado) / Number(desde)));
  return (
    <div className="nivel__falta">
      <span className="nivel__barra" aria-hidden="true">
        {/* It fills when the card turns: what was bought this week, on the way to the next level. */}
        <span style={{ transform: `scaleX(${atras ? avance : 0})` }} />
      </span>
      <p>
        Te faltan <strong>{dinero(falta)}</strong> para {nombre}
      </p>
      <p className="nivel__pie">La semana cierra el {dia(semana.termina)}</p>
    </div>
  );
}
