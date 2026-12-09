import type { Resena } from '@src/data/resenas';

export function TestimonioCard({ autor, texto, opiniones }: Resena): JSX.Element {
  const words = autor.trim().split(/\s+/);
  const initials = words[0][0] + (words.length > 1 ? words[words.length - 1][0] : '');
  return (
    <figure className="review-wall__card">
      <figcaption><span className="review-wall__avatar" aria-hidden="true">{initials}</span>
        <span><strong>{autor}</strong><small>{opiniones} opiniones en Google</small></span>
      </figcaption>
      <blockquote>«{texto}»</blockquote>
    </figure>
  );
}
export default TestimonioCard;
