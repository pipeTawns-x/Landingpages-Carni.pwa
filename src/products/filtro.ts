/**
 * The price and the order of the catalogue (backend/ventas/templates/ventas/parciales/_catalogo.html).
 *
 * The form works on its own: it travels in the address and has its button. Here it sends itself,
 * the order as soon as it is chosen and the prices when the person leaves both boxes, so typing
 * the first one never takes the page away before the second.
 */
export function wireFiltro(root: ParentNode = document): void {
  const form = root.querySelector<HTMLFormElement>('[data-filtro]');
  const prices = form?.querySelector<HTMLElement>('[data-filtro-precio]');
  if (!form || !prices || form.dataset.enhanced) return;
  form.dataset.enhanced = 'true';

  const asked = () => JSON.stringify([...new FormData(form)]);
  // An empty box is not part of the address.
  form.addEventListener('formdata', ({ formData }) => {
    for (const [name, value] of [...formData]) if (!value) formData.delete(name);
  });
  const shown = asked();
  const send = () => {
    if (asked() !== shown) form.requestSubmit();
  };

  form.querySelector('[data-filtro-orden]')?.addEventListener('change', send);
  prices.addEventListener('focusout', event => {
    if (!prices.contains(event.relatedTarget as Node | null)) send();
  });
}
