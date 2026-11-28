/**
 * The reviews (Eduardo: "las 7 reseñas van en carrusel, no apiladas"). With motion they rotate;
 * with reduced motion they stop rotating but stay a carousel: one horizontal row the visitor
 * scrolls, every review readable by a screen reader, the row reachable by keyboard and moved by
 * the arrows, never a stack.
 */
import { afterEach, beforeEach, describe, expect, jest, test } from '@jest/globals';
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { Testimonios } from '../Testimonios';
import { RESENAS } from '@src/data/resenas';

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let host: HTMLDivElement;
let root: Root;
let scrolled: Element[];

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

const track = (): HTMLElement => host.querySelector('.resenas__escenario') as HTMLElement;
const cards = (): HTMLElement[] => Array.from(host.querySelectorAll<HTMLElement>('.resena'));
const next = (): HTMLButtonElement =>
  host.querySelector('[aria-label="Testimonio siguiente"]') as HTMLButtonElement;

beforeEach(() => {
  scrolled = [];
  Element.prototype.scrollIntoView = function scrollIntoView(this: Element) {
    scrolled.push(this);
  } as Element['scrollIntoView'];
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  jest.useRealTimers();
});

describe('Testimonios with reduced motion', () => {
  test('every review is readable and the row is reachable by keyboard', () => {
    mount(true);

    expect(cards()).toHaveLength(RESENAS.length);
    expect(cards().filter((card) => card.getAttribute('aria-hidden') === 'true')).toHaveLength(0);
    expect(track().tabIndex).toBe(0);
    expect(track().getAttribute('aria-label')).toBe('Reseñas: desliza o usa las flechas para ver más');
  });

  test('the arrows move the row to the next review, and mounting scrolls nothing', () => {
    mount(true);
    expect(scrolled).toHaveLength(0);

    act(() => next().click());

    expect(scrolled).toEqual([cards()[1]]);
  });
});

describe('Testimonios with motion', () => {
  test('only the review on screen is read, and the track takes no focus of its own', () => {
    jest.useFakeTimers();
    mount(false);

    expect(cards().filter((card) => card.getAttribute('aria-hidden') === 'true')).toHaveLength(RESENAS.length - 1);
    expect(track().hasAttribute('tabindex')).toBe(false);

    act(() => next().click());
    expect(scrolled).toHaveLength(0);
  });
});
