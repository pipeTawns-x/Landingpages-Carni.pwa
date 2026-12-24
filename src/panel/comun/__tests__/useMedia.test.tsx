import { afterEach, describe, expect, it, jest } from '@jest/globals';
import '@testing-library/jest-dom/jest-globals';
import { act, render, screen } from '@testing-library/react';
import { useMedia } from '../useMedia';

function Muestra({ porDefecto }: { porDefecto?: boolean }) {
  return <p>{useMedia('(min-width: 48rem)', porDefecto) ? 'ancha' : 'angosta'}</p>;
}

describe('useMedia', () => {
  const original = window.matchMedia;
  afterEach(() => {
    window.matchMedia = original;
  });

  it('sigue a la pantalla cuando cambia y deja de escuchar al desmontarse', () => {
    const lista = Object.assign(new EventTarget(), { matches: false });
    const quitar = jest.spyOn(lista, 'removeEventListener');
    window.matchMedia = (() => lista) as unknown as typeof window.matchMedia;
    const { unmount } = render(<Muestra />);
    expect(screen.getByText('angosta')).toBeInTheDocument();

    act(() => {
      lista.matches = true;
      lista.dispatchEvent(new Event('change'));
    });
    expect(screen.getByText('ancha')).toBeInTheDocument();

    unmount();
    expect(quitar).toHaveBeenCalledWith('change', expect.any(Function));
  });

  it('sin matchMedia usa el valor por defecto', () => {
    window.matchMedia = undefined as unknown as typeof window.matchMedia;
    render(<Muestra porDefecto={false} />);

    expect(screen.getByText('angosta')).toBeInTheDocument();
  });
});
