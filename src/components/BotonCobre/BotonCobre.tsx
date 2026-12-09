import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { cn } from './cn';
import './styles.css';

export interface BotonCobreProps {
  children: ReactNode;
  /** With an href the button is a link. */
  href?: string;
  /** `bolsa` is the icon button of the header. */
  variante?: 'normal' | 'bolsa';
  /** The accessible name, needed when the content is only an icon. */
  etiqueta?: string;
  className?: string;
  onClick?: ButtonHTMLAttributes<HTMLButtonElement>['onClick'];
}

/**
 * A pill with a flowing copper ring around a dark surface (the liquid-metal button of 21st.dev
 * rebuilt in CSS, in the copper of the wall logo). The ring and its static reduced-motion form
 * are in styles.css; the press ripple comes from the delegated script in onda.ts.
 */
export function BotonCobre({ children, href, variante = 'normal', etiqueta, className, onClick }: BotonCobreProps): JSX.Element {
  const clase = cn('boton-cobre', variante === 'bolsa' && 'boton-cobre--bolsa', className);
  if (href) {
    return (
      <a className={clase} href={href} aria-label={etiqueta}>
        {children}
      </a>
    );
  }
  return (
    <button className={clase} type="button" aria-label={etiqueta} onClick={onClick}>
      {children}
    </button>
  );
}
