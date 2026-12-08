/**
 * The menu's text roll: each label is split into letters with two stacked layers, the letters
 * are staggered from the centre (0.035 s per step), the label stays one accessible name, and the
 * script enhancement of the Django menu produces the same structure as the React component.
 */
import { afterEach, describe, expect, jest, test } from '@jest/globals';
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { MenuAnimado, RodarTexto } from '../MenuAnimado';
import { activarRodar, partirPalabras, retrasoLetra } from '../rodar';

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

describe('letter stagger', () => {
  test('is 0.035 s times the distance from the centre of the label', () => {
    expect(retrasoLetra(0, 5)).toBeCloseTo(0.07);
    expect(retrasoLetra(2, 5)).toBe(0);
    expect(retrasoLetra(4, 5)).toBeCloseTo(0.07);
    expect(retrasoLetra(0, 6)).toBeCloseTo(0.0875);
    expect(retrasoLetra(2, 6)).toBeCloseTo(0.0175);
  });

  test('splits a label into words, keeping the position of each letter in the whole label', () => {
    const palabras = partirPalabras('Sobre Nosotros');
    expect(palabras.map((p) => p.map((l) => l.letra).join(''))).toEqual(['Sobre', 'Nosotros']);
    expect(palabras[1][0].indice).toBe(5);
    expect(palabras[1][0].total).toBe(13);
  });

  test('a label with only spaces has no letters', () => {
    expect(partirPalabras('   ')).toEqual([]);
  });
});

describe('RodarTexto', () => {
  test('one accessible name, and the letters are hidden from screen readers', () => {
    const el = montar(<a href="/productos/"><RodarTexto texto="Productos" /></a>);
    const rodar = el.querySelector('.rodar') as HTMLElement;

    expect(rodar.getAttribute('aria-hidden')).toBe('true');
    expect(el.querySelector('.visually-hidden, .rodar__solo-lectores')?.textContent).toBe('Productos');
    expect(el.querySelectorAll('.rodar__letra')).toHaveLength(9);
  });

  test('each letter has a top layer and a bottom layer with the same character', () => {
    const el = montar(<RodarTexto texto="Inicio" />);
    const letras = [...el.querySelectorAll('.rodar__letra')];

    expect(letras).toHaveLength(6);
    for (const letra of letras) {
      const capas = letra.querySelectorAll('.rodar__capa');
      expect(capas).toHaveLength(2);
      expect(capas[0].textContent).toBe(capas[1].textContent);
      expect(capas[1].classList.contains('rodar__capa--abajo')).toBe(true);
    }
  });

  test('the centre letters start first', () => {
    const el = montar(<RodarTexto texto="Inicio" />);
    const retrasos = [...el.querySelectorAll<HTMLElement>('.rodar__letra')].map((l) => Number(l.style.getPropertyValue('--rodar-retraso').replace('s', '')));

    expect(retrasos[0]).toBeGreaterThan(retrasos[2]);
    expect(retrasos[2]).toBeCloseTo(retrasos[3]);
    expect(retrasos[5]).toBeCloseTo(retrasos[0]);
  });
});

describe('MenuAnimado', () => {
  const enlaces = [
    { texto: 'Inicio', href: '/' },
    { texto: 'Productos', href: '/productos/', actual: true },
    { texto: 'Contacto', alActivar: jest.fn() }
  ];

  test('renders links for routes, a button for actions, and marks the current page', () => {
    const el = montar(<MenuAnimado enlaces={enlaces} etiqueta="Secciones" />);

    expect(el.querySelector('nav')?.getAttribute('aria-label')).toBe('Secciones');
    expect(el.querySelectorAll('a')).toHaveLength(2);
    expect(el.querySelector('a[href="/productos/"]')?.getAttribute('aria-current')).toBe('page');
    expect(el.querySelector('a[href="/"]')?.hasAttribute('aria-current')).toBe(false);
    expect(el.querySelectorAll('button')).toHaveLength(1);
  });

  test('keeps the keyboard: links and buttons are focusable and the button fires its action', () => {
    const el = montar(<MenuAnimado enlaces={enlaces} etiqueta="Secciones" />);
    const boton = el.querySelector('button') as HTMLButtonElement;

    boton.focus();
    expect(document.activeElement).toBe(boton);
    act(() => boton.click());
    expect(enlaces[2].alActivar).toHaveBeenCalledTimes(1);
  });
});

describe('activarRodar on the Django menu', () => {
  function menu(): HTMLElement {
    const nav = document.createElement('nav');
    nav.className = 'site-menu__nav';
    nav.innerHTML =
      '<a href="/" class="site-menu__link">Inicio</a>' +
      '<a href="/productos/" class="site-menu__link" aria-current="page">Productos</a>' +
      '<button type="button" class="site-menu__link" popovertarget="site-contact">Contacto</button>';
    document.body.append(nav);
    return nav;
  }

  test('wraps the text of every entry, keeps the element, its href and its focus', () => {
    const nav = menu();
    const antes = nav.querySelector('a') as HTMLAnchorElement;

    expect(activarRodar(nav)).toBe(3);
    expect(nav.querySelector('a')).toBe(antes);
    expect(antes.getAttribute('href')).toBe('/');
    expect(antes.getAttribute('aria-label')).toBe('Inicio');
    expect(antes.querySelectorAll('.rodar__letra')).toHaveLength(6);
    expect(nav.querySelector('button')?.getAttribute('aria-label')).toBe('Contacto');
    expect(nav.querySelector('a[aria-current]')?.getAttribute('aria-current')).toBe('page');
  });

  test('running it twice does not split the letters again', () => {
    const nav = menu();
    activarRodar(nav);

    expect(activarRodar(nav)).toBe(0);
    expect(nav.querySelectorAll('a')[0].querySelectorAll('.rodar')).toHaveLength(1);
  });
});
