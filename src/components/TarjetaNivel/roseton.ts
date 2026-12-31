/** The engraving of the level card: the rosette of a bank note, drawn by a turning wheel. */
export function roseton(fijo: number, rueda: number, brazo: number, vueltas: number): string {
  const puntos: string[] = [];
  const pasos = vueltas * 90;
  for (let n = 0; n <= pasos; n += 1) {
    const t = (n / pasos) * vueltas * 2 * Math.PI;
    const giro = ((fijo - rueda) / rueda) * t;
    const x = (fijo - rueda) * Math.cos(t) + brazo * Math.cos(giro);
    const y = (fijo - rueda) * Math.sin(t) - brazo * Math.sin(giro);
    puntos.push(`${x.toFixed(1)} ${y.toFixed(1)}`);
  }
  return `M${puntos.join('L')}Z`;
}
