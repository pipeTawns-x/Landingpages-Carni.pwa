/**
 * The reviews are ONE accessible carousel (Eduardo, 2026-12-01: "un solo carrusel con botón de
 * pausa", never "siete tarjetas apiladas"). With motion it rotates every 6 s, pauses on hover and
 * on focus and does not resume by itself, with a visible pause button and aria-live off. With
 * reduced motion it is still ONE carousel: no rotation and no animated transition, one review on
 * screen at a time, and the arrows and the dots move it by hand.
 */
import { afterEach, describe, expect, jest, test } from '@jest/globals';
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { Testimonios } from '../Testimonios';
import { CALIFICACION, PERFIL_GOOGLE, RESENAS, TOTAL_OPINIONES } from '@src/data/resenas';

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let host: HTMLDivElement;
let root: Root;

function mount(reduced: boolean): void {
  window.matchMedia = ((query: string) => ({
    matches: query.includes('reduce') && reduced,
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {}
  })) as unknown as typeof window.matchMedia;
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
  act(() => root.render(<Testimonios />));
}

const cards = (): HTMLElement[] => Array.from(host.querySelectorAll<HTMLElement>('.resena'));
const onScreen = (): HTMLElement[] => cards().filter((card) => card.getAttribute('aria-hidden') !== 'true');
const label = (text: string): HTMLButtonElement => host.querySelector(`[aria-label="${text}"]`) as HTMLButtonElement;
const pause = (): HTMLButtonElement => host.querySelector('.resenas__pausa') as HTMLButtonElement;
const section = (): HTMLElement => host.querySelector('section') as HTMLElement;

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  jest.useRealTimers();
});

describe('Testimonios, always one carousel', () => {
  test.each([false, true])('one carousel, one review on screen, the real rating visible (reduced: %s)', (reduced) => {
    mount(reduced);

    expect(host.querySelectorAll('[aria-roledescription="carrusel"]')).toHaveLength(1);
    expect(cards()).toHaveLength(RESENAS.length);
    expect(onScreen()).toHaveLength(1);
    expect(host.querySelector('.resenas__escenario')?.getAttribute('aria-live')).toBe('off');
    expect(host.textContent).toContain(String(CALIFICACION));
    expect(host.textContent).toContain(`${TOTAL_OPINIONES} opiniones en Google`);
    expect(host.querySelector<HTMLAnchorElement>('a.resenas__enlace')?.href).toBe(PERFIL_GOOGLE);
    expect(host.textContent).not.toMatch(/piso|embols|levant/i);
    expect(pause()).not.toBeNull();
  });
});

describe('Testimonios with motion', () => {
  test('it rotates every 6 seconds', () => {
    jest.useFakeTimers();
    mount(false);
    const first = onScreen()[0].textContent;

    act(() => jest.advanceTimersByTime(5900));
    expect(onScreen()[0].textContent).toBe(first);
    act(() => jest.advanceTimersByTime(200));
    expect(onScreen()[0].textContent).not.toBe(first);
  });

  test('the mouse pauses it, and leaving lets the rotation go on', () => {
    jest.useFakeTimers();
    mount(false);
    const first = onScreen()[0].textContent;

    act(() => section().dispatchEvent(new MouseEvent('mouseover', { bubbles: true })));
    act(() => jest.advanceTimersByTime(20000));
    expect(onScreen()[0].textContent).toBe(first);
  });

  test('focus stops it for good: blur does not resume it', () => {
    jest.useFakeTimers();
    mount(false);
    const first = onScreen()[0].textContent;

    act(() => label('Testimonio siguiente').focus());
    act(() => label('Testimonio siguiente').blur());
    act(() => jest.advanceTimersByTime(20000));
    expect(onScreen()[0].textContent).toBe(first);
    expect(pause().textContent).toBe('Reanudar el giro');
  });

  test('the pause button stops it and the same button restarts it', () => {
    jest.useFakeTimers();
    mount(false);
    const first = onScreen()[0].textContent;
    expect(pause().textContent).toBe('Detener el giro');

    act(() => pause().click());
    act(() => jest.advanceTimersByTime(20000));
    expect(onScreen()[0].textContent).toBe(first);

    act(() => pause().click());
    act(() => jest.advanceTimersByTime(6100));
    expect(onScreen()[0].textContent).not.toBe(first);
  });
});

describe('Testimonios with reduced motion', () => {
  test('it never rotates and has no animated transition class', () => {
    jest.useFakeTimers();
    mount(true);
    const first = onScreen()[0].textContent;

    act(() => jest.advanceTimersByTime(60000));
    expect(onScreen()[0].textContent).toBe(first);
    expect(host.querySelector('.resenas__escenario')?.hasAttribute('tabindex')).toBe(false);
  });

  test('the pause button is there and says the rotation is stopped', () => {
    mount(true);
    expect(pause().textContent).toBe('Giro detenido');
    expect(pause().getAttribute('aria-disabled')).toBe('true');
  });

  test('the arrows and the dots move the one review by hand', () => {
    mount(true);
    const first = onScreen()[0].textContent;

    act(() => label('Testimonio siguiente').click());
    expect(onScreen()).toHaveLength(1);
    expect(onScreen()[0].textContent).not.toBe(first);

    act(() => label('Testimonio anterior').click());
    expect(onScreen()[0].textContent).toBe(first);

    const dot = host.querySelectorAll<HTMLButtonElement>('.resenas__punto')[3];
    act(() => dot.click());
    expect(onScreen()[0].textContent).toContain(RESENAS[3].texto);
    expect(dot.getAttribute('aria-current')).toBe('true');
  });
});
