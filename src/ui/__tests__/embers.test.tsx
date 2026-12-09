/**
 * The ember field (src/ui/embers.ts): it moves only while motion is allowed, the tab is visible
 * and its section is on screen; with reduced motion it paints one still frame and never loops.
 */
import { afterEach, beforeEach, describe, expect, jest, test } from '@jest/globals';
import { createEmberField } from '../embers';

type Listener = () => void;

function fakeContext() {
  const gradient = { addColorStop: jest.fn() };
  return {
    clearRect: jest.fn(),
    fillRect: jest.fn(),
    setTransform: jest.fn(),
    createLinearGradient: jest.fn(() => gradient),
    createRadialGradient: jest.fn(() => gradient),
    fillStyle: '',
    globalCompositeOperation: 'source-over'
  };
}

let reduced = false;
const motionListeners: Listener[] = [];
let observerCallback: ((entries: Array<{ isIntersecting: boolean }>) => void) | null = null;
let context: ReturnType<typeof fakeContext>;
let raf: jest.SpiedFunction<typeof window.requestAnimationFrame>;
let caf: jest.SpiedFunction<typeof window.cancelAnimationFrame>;

beforeEach(() => {
  reduced = false;
  motionListeners.length = 0;
  observerCallback = null;
  context = fakeContext();
  jest
    .spyOn(HTMLCanvasElement.prototype, 'getContext')
    .mockImplementation(() => context as unknown as CanvasRenderingContext2D);
  window.matchMedia = ((query: string) => ({
    get matches() {
      return query.includes('reduce') && reduced;
    },
    media: query,
    addEventListener: (_: string, listener: Listener) => motionListeners.push(listener),
    removeEventListener: (_: string, listener: Listener) =>
      motionListeners.splice(motionListeners.indexOf(listener), 1)
  })) as unknown as typeof window.matchMedia;
  (window as unknown as { IntersectionObserver: unknown }).IntersectionObserver = class {
    constructor(callback: typeof observerCallback) {
      observerCallback = callback;
    }
    observe(): void {}
    disconnect(): void {}
  };
  raf = jest.spyOn(window, 'requestAnimationFrame').mockImplementation(() => 7);
  caf = jest.spyOn(window, 'cancelAnimationFrame').mockImplementation(() => {});
  Object.defineProperty(document, 'hidden', { configurable: true, value: false });
});

afterEach(() => {
  jest.restoreAllMocks();
});

describe('createEmberField', () => {
  test('with reduced motion it paints one still frame and never asks for an animation frame', () => {
    reduced = true;

    const stop = createEmberField(document.createElement('canvas'), window);

    expect(context.clearRect).toHaveBeenCalledTimes(1);
    expect(raf).not.toHaveBeenCalled();
    stop();
  });

  test('with motion allowed the page layer loops, and turning on reduced motion stops it', () => {
    const stop = createEmberField(document.createElement('canvas'), window);
    expect(raf).toHaveBeenCalledTimes(1);

    reduced = true;
    motionListeners.forEach((listener) => listener());

    expect(caf).toHaveBeenCalledWith(7);
    expect(context.clearRect).toHaveBeenCalledTimes(2);
    stop();
    expect(motionListeners).toHaveLength(0);
  });

  test('a hidden tab stops the loop and a visible one starts it again', () => {
    const stop = createEmberField(document.createElement('canvas'), window);
    raf.mockClear();

    Object.defineProperty(document, 'hidden', { configurable: true, value: true });
    document.dispatchEvent(new Event('visibilitychange'));
    expect(caf).toHaveBeenCalled();

    Object.defineProperty(document, 'hidden', { configurable: true, value: false });
    document.dispatchEvent(new Event('visibilitychange'));
    expect(raf).toHaveBeenCalledTimes(1);
    stop();
  });

  test('a section layer waits until its section is on screen', () => {
    const section = document.createElement('section');
    const stop = createEmberField(document.createElement('canvas'), section);
    expect(raf).not.toHaveBeenCalled();

    observerCallback!([{ isIntersecting: true }]);
    expect(raf).toHaveBeenCalledTimes(1);

    observerCallback!([{ isIntersecting: false }]);
    expect(caf).toHaveBeenCalled();
    stop();
  });
});
