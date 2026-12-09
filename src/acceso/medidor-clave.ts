// Password strength meter of the sign-up form (acceso.html, [data-medidor]). The password is read
// in ONE place, handed to a pure function, and only the 0-4 level is written to the page: the
// value is never stored, logged or sent, and nothing here talks to a server.
const LABELS = ['', 'Muy débil', 'Débil', 'Buena', 'Fuerte'] as const;

/** 0 (empty) to 4: length steps plus variety of character classes. Pure; keeps nothing. */
export function puntuarClave(clave: string): 0 | 1 | 2 | 3 | 4 {
  if (!clave) {
    return 0;
  }
  const classes = [/[a-záéíóúñ]/, /[A-ZÁÉÍÓÚÑ]/, /\d/, /[^\wáéíóúñÁÉÍÓÚÑ]/].filter((re) => re.test(clave)).length;
  let score = 1;
  if (clave.length >= 8) score += 1;
  if (clave.length >= 8 && classes >= 3) score += 1;
  if (clave.length >= 12 && classes >= 3) score += 1;
  return Math.min(score, 4) as 1 | 2 | 3 | 4;
}

export function wireStrengthMeter(): void {
  document.querySelectorAll<HTMLElement>('[data-medidor]').forEach((meter) => {
    const field = document.getElementById(meter.dataset.medidor ?? '');
    const text = meter.querySelector<HTMLElement>('[data-medidor-texto]');
    if (!(field instanceof HTMLInputElement) || !text) {
      return;
    }
    field.addEventListener('input', () => {
      const level = String(puntuarClave(field.value));
      // Only a change of level touches the page, so a screen reader hears it once per level.
      if (meter.dataset.nivel !== level) {
        meter.dataset.nivel = level;
        text.textContent = LABELS[Number(level)];
      }
    });
  });
}
