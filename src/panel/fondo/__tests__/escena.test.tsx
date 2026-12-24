import { afterEach, beforeEach, describe, expect, it, jest } from '@jest/globals';
import { CAMBIO_MS, PAUSA_MS, ambiente, animarEscena, bajada, disolvencia, espera, vaiven } from '../escena';

describe('el recorrido de las cinco tomas', () => {
  it('va de la primera a la última y regresa, sin saltar', () => {
    expect([0, 1, 4, 5, 7, 8, 9].map(vaiven)).toEqual([0, 1, 4, 3, 1, 0, 1]);
  });

  it('cada toma se queda un rato y luego se disuelve en la siguiente', () => {
    expect(disolvencia(1.1)).toEqual({ base: 1, mezcla: 0 });
    expect(disolvencia(1.525).mezcla).toBeCloseTo(0.5);
    expect(disolvencia(1.9)).toEqual({ base: 1, mezcla: 1 });
    expect(disolvencia(4)).toEqual({ base: 4, mezcla: 0 });
  });

  it('sola descansa, cambia y vuelve a descansar', () => {
    expect(ambiente(PAUSA_MS)).toBe(0);
    expect(ambiente(PAUSA_MS + CAMBIO_MS / 2)).toBeCloseTo(0.5);
    expect(ambiente(PAUSA_MS + CAMBIO_MS)).toBe(1);
    expect(espera(0)).toBe(PAUSA_MS);
    expect(espera(PAUSA_MS + 10)).toBe(0);
  });
});

describe('bajada', () => {
  const medidas = (caja: HTMLElement, alto: number, visible: number) => {
    Object.defineProperty(caja, 'scrollHeight', { value: alto, configurable: true });
    Object.defineProperty(caja, 'clientHeight', { value: visible, configurable: true });
  };
  afterEach(() => {
    document.body.innerHTML = '';
    Reflect.deleteProperty(document.documentElement, 'scrollHeight');
    window.scrollY = 0;
  });

  it('en el celular mide la sección que se desliza, entre el header y el menú', () => {
    document.body.innerHTML = '<div data-desliza style="overflow-y: auto"></div>';
    const panel = document.querySelector('[data-desliza]') as HTMLElement;
    medidas(panel, 1000, 600);
    panel.scrollTop = 100;

    expect(bajada()).toBe(0.25);
  });

  it('en la computadora mide la ventana, y sin nada que bajar es cero', () => {
    document.body.innerHTML = '<div data-desliza></div>';
    Object.defineProperty(document.documentElement, 'scrollHeight', { value: innerHeight + 400, configurable: true });
    window.scrollY = 200;
    expect(bajada()).toBe(0.5);

    Object.defineProperty(document.documentElement, 'scrollHeight', { value: innerHeight, configurable: true });
    expect(bajada()).toBe(0);
  });
});

describe('animarEscena', () => {
  let reduce = false;
  const pinta = jest.fn();

  beforeEach(() => {
    jest.useFakeTimers();
    reduce = false;
    pinta.mockClear();
    window.matchMedia = (() => Object.assign(new EventTarget(), { matches: reduce })) as unknown as typeof window.matchMedia;
    jest.spyOn(HTMLImageElement.prototype, 'complete', 'get').mockReturnValue(true);
    jest.spyOn(HTMLImageElement.prototype, 'naturalWidth', 'get').mockReturnValue(1440);
    jest.spyOn(HTMLImageElement.prototype, 'naturalHeight', 'get').mockReturnValue(810);
    jest.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(
      new Proxy({}, { get: (_, nombre) => (nombre === 'drawImage' ? pinta : () => undefined), set: () => true }) as never
    );
    document.body.innerHTML = '<div class="boutique-scene"><canvas></canvas></div>';
    delete document.documentElement.dataset.superficie;
  });
  afterEach(() => {
    jest.useRealTimers();
    jest.restoreAllMocks();
  });

  const empezar = () => animarEscena(document.querySelector('.boutique-scene') as HTMLElement, (toma, ancho) => `/${toma}-${ancho}.webp`);

  it('pinta al abrir y sigue sola aunque la página no se mueva', () => {
    const parar = empezar();
    jest.advanceTimersByTime(100);
    const alAbrir = pinta.mock.calls.length;
    expect(alAbrir).toBeGreaterThan(0);

    jest.advanceTimersByTime(PAUSA_MS + CAMBIO_MS);
    expect(pinta.mock.calls.length).toBeGreaterThan(alAbrir);

    parar();
    const alParar = pinta.mock.calls.length;
    jest.advanceTimersByTime(3 * PAUSA_MS);
    expect(pinta.mock.calls.length).toBe(alParar);
  });

  it('no se mueve con movimiento reducido ni con el vidrio apagado', () => {
    for (const prepara of [() => { reduce = true; }, () => { reduce = false; document.documentElement.dataset.superficie = 'solido'; }]) {
      prepara();
      pinta.mockClear();
      const parar = empezar();
      jest.advanceTimersByTime(100);
      const antes = pinta.mock.calls.length;
      jest.advanceTimersByTime(3 * (PAUSA_MS + CAMBIO_MS));
      expect(pinta.mock.calls.length).toBe(antes);
      parar();
    }
  });

  it('sin lienzo no hace nada', () => {
    document.body.innerHTML = '<div class="boutique-scene"></div>';

    expect(() => empezar()()).not.toThrow();
  });
});
