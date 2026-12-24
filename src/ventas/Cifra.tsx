/**
 * Una cifra que cuenta hasta su valor. Es adorno: el último cuadro es siempre el texto exacto que
 * escribe el formateador con el número del servidor (el mismo de la tabla), y con movimiento
 * reducido la cifra aparece entera, sin cuenta.
 */
import { animate } from 'motion/react';
import { useEffect, useRef, useState } from 'react';
import { CifraGrande } from './CifraGrande';
import { CURVA } from './movimiento';

const DURACION = 0.9;

interface CifraProps {
  /** El valor al que llega. */
  valor: number;
  /** Cómo se escribe, en cada cuadro de la cuenta y al final. Tiene que ser una función estable. */
  formato: (valor: number) => string;
  reducido: boolean;
}

export function Cifra({ valor, formato, reducido }: CifraProps): JSX.Element {
  const [texto, setTexto] = useState(() => formato(reducido ? valor : 0));
  // Desde dónde arranca la próxima cuenta: de 0 la primera vez, del valor anterior al cambiar de periodo.
  const desde = useRef(0);

  useEffect(() => {
    if (reducido) {
      desde.current = valor;
      setTexto(formato(valor));
      return undefined;
    }
    const cuenta = animate(desde.current, valor, {
      duration: DURACION,
      ease: CURVA,
      onUpdate: (actual) => {
        desde.current = actual;
        setTexto(formato(actual));
      },
      onComplete: () => {
        desde.current = valor;
        setTexto(formato(valor));
      }
    });
    return () => cuenta.stop();
  }, [valor, formato, reducido]);

  return <CifraGrande texto={texto} />;
}
