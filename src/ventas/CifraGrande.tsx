/**
 * Una cifra en grande: el entero manda y los decimales y la unidad van a media altura, como en el
 * precio de un cartel. Un lector de pantalla recibe la cifra entera, de corrido.
 */
const PARTES = /^(.*?\d)(\.\d+)?(\s*kg)?$/;

export function CifraGrande({ texto }: { texto: string }): JSX.Element {
  const partes = PARTES.exec(texto);
  const menor = partes ? `${partes[2] ?? ''}${partes[3] ?? ''}` : '';
  return (
    <>
      <span className="sr-only">{texto}</span>
      <span aria-hidden="true">
        {partes ? partes[1] : texto}
        {menor ? <span className="text-[0.5em] font-medium tracking-normal opacity-80">{menor}</span> : null}
      </span>
    </>
  );
}

/**
 * El tamaño de un renglón de cifras: lo decide la más larga, para que las cuatro midan igual y
 * ninguna se salga de su tarjeta. Crece con el ancho de la tarjeta (`cqi`), no con el de la ventana.
 */
export function tamanoDeCifras(textos: ReadonlyArray<string>): string {
  const largo = Math.max(...textos.map((texto) => texto.length));
  if (largo <= 9) return 'text-[clamp(1.5rem,21cqi,3rem)]';
  return largo <= 11 ? 'text-[clamp(1.5rem,17.5cqi,3rem)]' : 'text-[clamp(1.25rem,14cqi,3rem)]';
}
