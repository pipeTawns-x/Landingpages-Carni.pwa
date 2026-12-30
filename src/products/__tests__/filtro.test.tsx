/**
 * The price and the order of the catalogue: the form Django paints sends itself.
 */
import { describe, expect, it, jest } from '@jest/globals';

import { wireFiltro } from '../filtro';

const FORM = `
  <form data-filtro action="/productos/">
    <input type="hidden" name="category" value="3">
    <fieldset data-filtro-precio>
      <input name="precio_desde" value="">
      <input name="precio_hasta" value="200">
    </fieldset>
    <select name="orden" data-filtro-orden>
      <option value="" selected>A–Z</option>
      <option value="precio">Más barato</option>
    </select>
    <button type="submit">Aplicar</button>
  </form>
  <a href="#otro">otro</a>`;

function mount() {
  document.body.innerHTML = FORM;
  const form = document.querySelector('form') as HTMLFormElement;
  form.requestSubmit = jest.fn();
  wireFiltro();
  const [low, high] = Array.from(form.querySelectorAll<HTMLInputElement>('fieldset input'));
  return { form, low, high, order: form.querySelector('select') as HTMLSelectElement };
}

function leaves(from: HTMLElement, to: HTMLElement | null) {
  from.dispatchEvent(new FocusEvent('focusout', { bubbles: true, relatedTarget: to }));
}

describe('wireFiltro', () => {
  it('sends the order as soon as it is chosen', () => {
    const { form, order } = mount();
    order.value = 'precio';
    order.dispatchEvent(new Event('change', { bubbles: true }));
    expect(form.requestSubmit).toHaveBeenCalledTimes(1);
  });

  it('waits for the second price while the person goes from one box to the other', () => {
    const { form, low, high } = mount();
    low.value = '20';
    leaves(low, high);
    expect(form.requestSubmit).not.toHaveBeenCalled();
    high.value = '100';
    leaves(high, null);
    expect(form.requestSubmit).toHaveBeenCalledTimes(1);
  });

  it('sends nothing when nothing changed', () => {
    const { form, low, high } = mount();
    leaves(low, null);
    high.value = '100';
    high.value = '200';
    leaves(high, document.querySelector('a'));
    expect(form.requestSubmit).not.toHaveBeenCalled();
  });

  it('keeps the empty boxes out of the address', () => {
    const { form } = mount();
    const formData = new FormData();
    formData.append('category', '3');
    formData.append('precio_desde', '');
    formData.append('precio_hasta', '200');
    form.dispatchEvent(Object.assign(new Event('formdata'), { formData }));
    expect([...formData.keys()]).toEqual(['category', 'precio_hasta']);
  });

  it('is wired once and does nothing on a page without the form', () => {
    const { form, order } = mount();
    wireFiltro();
    order.value = 'precio';
    order.dispatchEvent(new Event('change', { bubbles: true }));
    expect(form.requestSubmit).toHaveBeenCalledTimes(1);

    document.body.innerHTML = '';
    expect(() => wireFiltro()).not.toThrow();
  });
});
