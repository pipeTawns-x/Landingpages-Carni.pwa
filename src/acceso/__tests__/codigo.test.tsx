// The six boxes of the code: one real field (so the phone can fill it by itself and a paste just
// works) with six painted boxes on top of it.
import { describe, expect, it, jest } from '@jest/globals';
import { fireEvent } from '@testing-library/react';
import { wireCodeBoxes } from '../codigo';

function page(): { form: HTMLFormElement; field: HTMLInputElement; boxes: () => string[]; sent: ReturnType<typeof jest.fn> } {
  document.body.innerHTML = `
    <form id="form-verificar">
      <div data-codigo data-estado="">
        <input name="code" type="text">
        <span><i></i><i></i><i></i><i></i><i></i><i></i></span>
      </div>
      <button type="submit">Confirmar</button>
    </form>`;
  const form = document.querySelector('form') as HTMLFormElement;
  const sent = jest.fn((event: Event) => event.preventDefault());
  form.addEventListener('submit', sent);
  wireCodeBoxes();
  return {
    form,
    field: form.querySelector('input') as HTMLInputElement,
    boxes: () => [...form.querySelectorAll('i')].map((box) => box.textContent ?? ''),
    sent
  };
}

describe('the boxes of the code', () => {
  it('paints one digit per box and marks the one being typed', () => {
    const { field, boxes, sent, form } = page();

    fireEvent.input(field, { target: { value: '12' } });

    expect(boxes()).toEqual(['1', '2', '', '', '', '']);
    expect(form.querySelectorAll('i')[2].hasAttribute('data-activa')).toBe(true);
    expect(sent).not.toHaveBeenCalled();
  });

  it('cleans what is pasted and sends it once the six are there', () => {
    const { field, boxes, sent } = page();

    fireEvent.input(field, { target: { value: ' 123 456 ' } });

    expect(field.value).toBe('123456');
    expect(boxes()).toEqual(['1', '2', '3', '4', '5', '6']);
    expect(sent).toHaveBeenCalledTimes(1);
  });

  it('keeps only digits, six at most', () => {
    const { field } = page();

    fireEvent.input(field, { target: { value: 'ab9-8x7654321' } });

    expect(field.value).toBe('987654');
  });

  it('forgets the green or red of the last try as soon as the person types', () => {
    const { field, form } = page();
    const frame = form.querySelector('[data-codigo]') as HTMLElement;
    frame.dataset.estado = 'mal';

    fireEvent.input(field, { target: { value: '3' } });

    expect(frame.dataset.estado).toBe('');
  });

  it('empties the boxes when the script empties the field for a new code', async () => {
    const { field, boxes, form } = page();
    fireEvent.input(field, { target: { value: '123' } });

    // static/tienda/acceso.js clears the value and then writes the state of the frame.
    field.value = '';
    (form.querySelector('[data-codigo]') as HTMLElement).dataset.estado = 'mal';
    await Promise.resolve();

    expect(boxes()).toEqual(['', '', '', '', '', '']);
  });
});
