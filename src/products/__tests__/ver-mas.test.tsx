import { expect, jest, test } from '@jest/globals';
import { wireMoreProducts } from '../ver-mas';

const page = (ids: number[], next = '') => `<ul data-product-grid>${ids.map(id => `<li data-product-id="${id}"><a href="/productos/${id}/">Agregar</a></li>`).join('')}</ul>
<p data-product-status></p>${next ? `<a data-more-products href="${next}">Ver más</a>` : ''}`;
const ids = () => Array.from(document.querySelectorAll('[data-product-id]'), el => el.getAttribute('data-product-id'));
const more = () => document.querySelector<HTMLAnchorElement>('[data-more-products]');
const url = (n: number) => `/productos/?page=${n}&category=2&q=res`;

test('appends each batch once, keeps search and category, and removes the exhausted control', async () => {
  document.body.innerHTML = page([11, 12], url(2));
  const firstCard = document.querySelector('[data-product-id]');
  const fetchPage = jest.fn<(url: string) => Promise<string>>()
    .mockResolvedValueOnce(page([12, 13], url(3))).mockResolvedValueOnce(page([14]));
  wireMoreProducts(document, fetchPage);
  const click = () => more()!.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
  expect(click()).toBe(false);
  click();
  await new Promise(resolve => setTimeout(resolve, 0));
  expect(ids()).toEqual(['11', '12', '13']);
  expect(document.querySelector('[data-product-id]')).toBe(firstCard);
  click(); await new Promise(resolve => setTimeout(resolve, 0));
  expect(ids()).toEqual(['11', '12', '13', '14']);
  expect(fetchPage.mock.calls.map(([s]) => new URL(s, location.origin).search)).toEqual([url(2), url(3)].map(s => new URL(s, location.origin).search));
  expect(more()).toBeNull();
});

test('a short category needs no request; failure on a long one preserves cards and offers retry', async () => {
  const fetchPage = jest.fn<(url: string) => Promise<string>>().mockRejectedValue(new Error('offline'));
  document.body.innerHTML = page([1]); wireMoreProducts(document, fetchPage);
  expect(more()).toBeNull(); expect(fetchPage).not.toHaveBeenCalled();
  document.body.innerHTML = page([1], url(2)); wireMoreProducts(document, fetchPage);
  more()!.click(); await new Promise(resolve => setTimeout(resolve, 0));
  expect(ids()).toEqual(['1']); expect(more()!.getAttribute('href')).toBe(url(2));
  expect(document.querySelector('[data-product-status]')!.textContent).toMatch(/intenta/i);
});

test('reinitializing the catalogue still requests the next batch exactly once', async () => {
  document.body.innerHTML = page([1], url(2));
  const read = jest.fn<(url: string) => Promise<string>>().mockResolvedValue(page([2]));
  wireMoreProducts(document, read);
  wireMoreProducts(document, read);
  more()!.click();
  await new Promise(resolve => setTimeout(resolve, 0));
  expect(read).toHaveBeenCalledTimes(1);
  expect(ids()).toEqual(['1', '2']);
});

test('near the next link loads automatically, without moving focus or loading twice', async () => {
  document.body.innerHTML = page([1], url(2));
  let notify: () => void = () => { throw Error('observer not installed'); };
  const disconnect = jest.fn();
  class Observer {
    constructor(callback: (entries: {isIntersecting: boolean}[]) => void) {
      notify = () => callback([{ isIntersecting: true }]);
    }
    observe() {}
    disconnect = disconnect;
  }
  Object.defineProperty(window, 'IntersectionObserver', { configurable: true, value: Observer });
  try {
    const read = jest.fn<(url: string) => Promise<string>>().mockResolvedValue(page([2]));
    wireMoreProducts(document, read);
    notify(); notify();
    await new Promise(resolve => setTimeout(resolve, 0));
    expect(read).toHaveBeenCalledTimes(1);
    expect(ids()).toEqual(['1', '2']);
    expect(document.activeElement).toBe(document.body);
    expect(disconnect).toHaveBeenCalled();
  } finally {
    Reflect.deleteProperty(window, 'IntersectionObserver');
  }
});
