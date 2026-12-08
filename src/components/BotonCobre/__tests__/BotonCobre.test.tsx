/**
 * The copper liquid-metal button: a link or a button with the ring painted by CSS, one accessible
 * name, and a soft ripple on press that the delegated script adds only when motion is allowed.
 */
import { afterEach, describe, expect, jest, test } from '@jest/globals';
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { BotonCobre } from '../BotonCobre';
import { activarBotonesCobre, crearOnda } from '../onda';

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

let host: HTMLDivElement | undefined;
let root: Root | undefined;

function montar(nodo: JSX.Element): HTMLDivElement {
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
  act(() => root!.render(nodo));
  return host;
}

afterEach(() => {
  act(() => root?.unmount());
  host?.remove();
  document.body.replaceChildren();
  host = undefined;
  root = undefined;
});

describe('BotonCobre', () => {
  test('with an href it is a link, without it a button of type button', () => {
    const el = montar(
      <>
        <BotonCobre href="/productos/">Res</BotonCobre>
        <BotonCobre onClick={() => undefined}>Abrir</BotonCobre>
      </>
    );

    expect(el.querySelector('a.boton-cobre')?.getAttribute('href')).toBe('/productos/');
    expect(el.querySelector('button.boton-cobre')?.getAttribute('type')).toBe('button');
  });

  test('the icon-only variant keeps its accessible name', () => {
    const el = montar(<BotonCobre variante="bolsa" etiqueta="Carrito" href="/carrito/"><svg aria-hidden="true" /></BotonCobre>);
    const enlace = el.querySelector('a') as HTMLAnchorElement;

    expect(enlace.getAttribute('aria-label')).toBe('Carrito');
    expect(enlace.classList.contains('boton-cobre--bolsa')).toBe(true);
  });

  test('the button fires onClick and stays focusable', () => {
    const alPulsar = jest.fn();
    const el = montar(<BotonCobre onClick={alPulsar}>Abrir</BotonCobre>);
    const boton = el.querySelector('button') as HTMLButtonElement;

    boton.focus();
    expect(document.activeElement).toBe(boton);
    act(() => boton.click());
    expect(alPulsar).toHaveBeenCalledTimes(1);
  });
});

describe('ripple', () => {
  function boton(): HTMLAnchorElement {
    const a = document.createElement('a');
    a.className = 'boton-cobre';
    a.href = '/x';
    a.textContent = 'Res';
    document.body.append(a);
    return a;
  }

  test('adds one wave inside a clipped layer and removes it when its animation ends', () => {
    const a = boton();
    crearOnda(a, 10, 8);
    const onda = a.querySelector('.boton-cobre__onda') as HTMLElement;

    expect(a.querySelector('.boton-cobre__ondas')?.getAttribute('aria-hidden')).toBe('true');
    expect(onda).not.toBeNull();
    onda.dispatchEvent(new Event('animationend'));
    expect(a.querySelector('.boton-cobre__onda')).toBeNull();
  });

  test('the delegated listener makes a wave on pointerdown, and none with reduced motion', () => {
    const a = boton();
    const original = window.matchMedia;
    window.matchMedia = ((q: string) => ({ matches: q.includes('reduce'), media: q, addEventListener() {}, removeEventListener() {} })) as unknown as typeof window.matchMedia;
    activarBotonesCobre();
    a.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true, clientX: 3, clientY: 3 }));
    expect(a.querySelector('.boton-cobre__onda')).toBeNull();

    window.matchMedia = ((q: string) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {} })) as unknown as typeof window.matchMedia;
    a.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true, clientX: 3, clientY: 3 }));
    expect(a.querySelector('.boton-cobre__onda')).not.toBeNull();
    window.matchMedia = original;
  });
});
