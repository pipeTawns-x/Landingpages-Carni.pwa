import { useEffect, useRef, useState } from 'react';
import { CALIFICACION, PERFIL_GOOGLE, RESENAS, TOTAL_OPINIONES, type Resena } from '@src/data/resenas';
import { TestimonioCard } from './TestimonioCard';
import './styles.css';

const split = Math.ceil(RESENAS.length / 2);
const rows = [RESENAS.slice(0, split), RESENAS.slice(split)];
const preference = '(prefers-reduced-motion: reduce)';

function ReviewLane({ reviews, number, moving }: { reviews: Resena[]; number: number; moving: boolean }): JSX.Element {
  return (
    <div data-review-lane={number} className="review-wall__lane" tabIndex={moving ? undefined : 0}
      role="group" aria-label={`Fila de opiniones ${number}`}>
      <div className="review-wall__track">
        {(moving ? [0, 1] : [0]).map(copy => (
          <ul key={copy} aria-hidden={copy === 1 || undefined}>
            {reviews.map(review => <li key={review.autor}><TestimonioCard {...review} /></li>)}
          </ul>
        ))}
      </div>
    </div>
  );
}

export function Testimonios(): JSX.Element {
  const section = useRef<HTMLElement>(null);
  const [paused, setPaused] = useState(false);
  const [reduced, setReduced] = useState(() => window.matchMedia(preference).matches);
  const [visible, setVisible] = useState(false);
  const [entered, setEntered] = useState(false);
  useEffect(() => {
    const q = window.matchMedia(preference);
    const sync = (): void => setReduced(q.matches);
    q.addEventListener('change', sync);
    const observer = typeof IntersectionObserver === 'undefined' ? undefined
      : new IntersectionObserver(([entry]) => {
          setVisible(entry.isIntersecting);
          if (entry.isIntersecting) setEntered(true);
        });
    if (section.current && observer) observer.observe(section.current);
    if (!observer) { setVisible(true); setEntered(true); }
    return () => { q.removeEventListener('change', sync); observer?.disconnect(); };
  }, []);
  const moving = !paused && !reduced;
  return (
    <section ref={section} className="review-wall" aria-labelledby="carni-review-heading"
      data-moving={moving} data-visible={visible} data-entered={entered}
      onFocusCapture={event => { if (event.target instanceof HTMLAnchorElement) setPaused(true); }}>
      <header className="review-wall__heading">
        <p>VOCES DE NUESTRA CARNICERÍA</p><h2 id="carni-review-heading">{['Lo', 'que', 'dicen', 'los', 'clientes'].map(word => (
          <span key={word}>{word}{' '}</span>
        ))}</h2>
        <a href={PERFIL_GOOGLE} target="_blank" rel="noopener noreferrer">
          <span aria-hidden="true">★ </span>{CALIFICACION} de 5 · {TOTAL_OPINIONES} opiniones en Google
        </a>
      </header>
      <div className="review-wall__lanes" aria-live="off">
        {rows.map((reviews, index) => <ReviewLane key={index} reviews={reviews} number={index + 1} moving={moving} />)}
      </div>
      <button className="review-wall__pause" type="button" disabled={reduced} aria-pressed={!moving}
        onClick={() => setPaused(value => !value)}>
        {reduced ? 'Movimiento reducido' : paused ? 'Reanudar movimiento' : 'Pausar movimiento'}
      </button>
    </section>
  );
}
export default Testimonios;
