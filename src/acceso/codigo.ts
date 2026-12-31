// The six boxes of the code ([data-codigo] in backend/ventas/templates/ventas/acceso.html). The one
// real field sits on top of them, so the keyboard, a paste and the autofill of a message work as in
// any input; this only cleans what is written, paints it and sends the form once the six are there.
// Checking the code is Supabase Auth's job (static/tienda/acceso.js).
const DIGITS = 6;

export function wireCodeBoxes(): void {
  document.querySelectorAll<HTMLElement>('[data-codigo]').forEach((frame) => {
    const field = frame.querySelector('input');
    const form = field?.form;
    const boxes = Array.from(frame.querySelectorAll('i'));
    if (!field || !form || !boxes.length) {
      return;
    }
    const paint = (): void => {
      const next = Math.min(field.value.length, DIGITS - 1);
      boxes.forEach((box, index) => {
        box.textContent = field.value.charAt(index);
        box.toggleAttribute('data-activa', index === next);
      });
    };
    field.addEventListener('input', () => {
      const clean = field.value.replace(/\D/g, '').slice(0, DIGITS);
      if (clean !== field.value) {
        field.value = clean;
      }
      // Green or red belongs to the code that was sent, not to the one being typed.
      frame.dataset.estado = '';
      paint();
      if (clean.length === DIGITS) {
        form.requestSubmit();
      }
    });
    // The script empties the field (a wrong code, a new one) and then writes the state.
    new MutationObserver(paint).observe(frame, { attributes: true, attributeFilter: ['data-estado'] });
    paint();
  });
}
