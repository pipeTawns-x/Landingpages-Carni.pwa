import { afterEach, expect, test } from '@jest/globals';
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { Testimonios } from '../Testimonios';
import { CALIFICACION, PERFIL_GOOGLE, RESENAS, TOTAL_OPINIONES } from '@src/data/resenas';

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
let host: HTMLDivElement;
let root: Root;
function mount(reduced = false): void {
  window.matchMedia = (() => ({ matches: reduced, addEventListener() {}, removeEventListener() {} })) as unknown as typeof window.matchMedia;
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
  act(() => root.render(<Testimonios />));
}
afterEach(() => { act(() => root.unmount()); host.remove(); });

test('two ribbons present all genuine reviews, without announcing looping copies', () => {
  mount();
  expect(host.querySelectorAll('[data-review-lane]')).toHaveLength(2);
  const originals = Array.from(host.querySelectorAll('ul:not([aria-hidden]) blockquote')).map(el => el.textContent);
  expect(originals).toEqual(RESENAS.map(r => '«' + r.texto + '»'));
  expect(host.querySelectorAll('ul[aria-hidden="true"]')).toHaveLength(2);
  expect(host.querySelector('a')?.href).toBe(PERFIL_GOOGLE);
  expect(host.textContent).toContain(String(CALIFICACION));
  expect(host.textContent).toContain(String(TOTAL_OPINIONES));
  expect(host.querySelectorAll('img')).toHaveLength(0);
});
test('pause makes both rows manually scrollable without loop copies; restart restores movement', () => {
  mount();
  const button = host.querySelector('button')!;
  act(() => button.click());
  expect(button.getAttribute('aria-pressed')).toBe('true');
  expect(host.querySelectorAll('[data-review-lane][tabindex="0"]')).toHaveLength(2);
  expect(host.querySelectorAll('ul[aria-hidden="true"]')).toHaveLength(0);
  act(() => button.click());
  expect(host.querySelectorAll('ul[aria-hidden="true"]')).toHaveLength(2);
});
test('reduced motion starts with two readable static rows', () => {
  mount(true);
  expect(host.querySelectorAll('[data-review-lane][tabindex="0"]')).toHaveLength(2);
  expect(host.querySelector('button')?.disabled).toBe(true);
  expect(host.querySelectorAll('ul[aria-hidden="true"]')).toHaveLength(0);
});
test('reading the source link with the keyboard stops both ribbons until explicitly resumed', () => {
  mount();
  const link = host.querySelector('a')!;
  act(() => link.focus());
  act(() => link.blur());
  expect(host.querySelectorAll('[data-review-lane][tabindex="0"]')).toHaveLength(2);
  act(() => host.querySelector('button')!.click());
  expect(host.querySelectorAll('ul[aria-hidden="true"]')).toHaveLength(2);
});
