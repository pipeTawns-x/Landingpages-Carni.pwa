import { beforeEach, describe, expect, it } from '@jest/globals';
import { cents, verdict, wireCorte } from '../corte';

const row = (method: string, sold: string) =>
  `<li data-forma="${method}" data-vendido="${sold}"><b data-debe></b>
     <input name="counted_${method}"><output data-resultado></output></li>`;

function type(name: string, value: string) {
  const box = document.querySelector<HTMLInputElement>(`[name="${name}"]`)!;
  box.value = value;
  box.dispatchEvent(new Event('input', { bubbles: true }));
}
const result = (method: string) => document.querySelector(`[data-forma="${method}"] [data-resultado]`)!.textContent;

describe('the cash close while it is counted', () => {
  beforeEach(() => {
    document.body.innerHTML = `<form data-corte><input name="opening_cash" value="500"><input name="cash_out" value="0">
      <ul>${row('efectivo', '5200.00')}${row('tarjeta', '3200.00')}${row('dolares', '20.00')}</ul><p data-suma></p></form>`;
    wireCorte();
  });

  it('says nothing until something is counted', () => {
    expect(result('efectivo')).toBe('');
    expect(document.querySelector('[data-suma]')!.textContent).toBe('');
  });

  it('adds the change of the opening to the cash and takes away what left the drawer', () => {
    expect(document.querySelector('[data-debe]')!.textContent).toBe('$5,700.00');
    type('cash_out', '200');
    expect(document.querySelector('[data-debe]')!.textContent).toBe('$5,500.00');
  });

  it('tells what is missing, what is left over and what matches', () => {
    type('counted_efectivo', '5,650');
    type('counted_tarjeta', '$3,210.00');
    expect(result('efectivo')).toBe('Faltan $50.00');
    expect(result('tarjeta')).toBe('Sobran $10.00');
    expect(document.querySelector('[data-suma]')!.textContent).toBe('Faltan $40.00');
    type('counted_tarjeta', '3200');
    expect(result('tarjeta')).toBe('Cuadra');
  });

  it('keeps the dollars out of the sum in pesos', () => {
    type('counted_efectivo', '5700');
    type('counted_dolares', '15');
    expect(result('dolares')).toBe('Faltan US$5.00');
    expect(document.querySelector('[data-suma]')!.textContent).toBe('Cuadra');
  });

  it('does not lose cents nor read what is not an amount', () => {
    expect(cents('0.29')).toBe(29);
    expect(cents('hola')).toBeNull();
    expect(cents('')).toBeNull();
    expect(verdict(-1)).toBe('Faltan $0.01');
  });
});
