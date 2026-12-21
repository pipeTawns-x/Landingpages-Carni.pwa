/**
 * El límite de error: si algo de la isla falla al dibujarse, avisa y no deja la pantalla en blanco
 * con un error sin atrapar, para que se pueda volver a enseñar la página que dibujó el servidor.
 */
import { describe, expect, jest, test } from '@jest/globals';
import '@testing-library/jest-dom/jest-globals';
import { render, screen } from '@testing-library/react';
import { LimiteDeError } from '../LimiteDeError';

function Bomba(): JSX.Element {
  throw new Error('no se pudo dibujar');
}

describe('LimiteDeError', () => {
  test('si lo de adentro falla avisa una vez, se queda vacío y deja el error a la vista en la consola', () => {
    const alFallar = jest.fn();
    const consola = jest.spyOn(console, 'error').mockImplementation(() => undefined);

    const { container } = render(
      <LimiteDeError alFallar={alFallar}>
        <Bomba />
      </LimiteDeError>
    );

    expect(alFallar).toHaveBeenCalledTimes(1);
    expect(container).toBeEmptyDOMElement();
    expect(consola).toHaveBeenCalledWith('La gráfica de ventas no se pudo dibujar.', expect.any(Error), expect.any(String));
    consola.mockRestore();
  });

  test('si lo de adentro no falla lo deja como está y no avisa de nada', () => {
    const alFallar = jest.fn();

    render(
      <LimiteDeError alFallar={alFallar}>
        <p>todo bien</p>
      </LimiteDeError>
    );

    expect(screen.getByText('todo bien')).toBeInTheDocument();
    expect(alFallar).not.toHaveBeenCalled();
  });
});
