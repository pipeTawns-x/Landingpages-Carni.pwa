import { describe, expect, it } from '@jest/globals';
import '@testing-library/jest-dom/jest-globals';
import { render, screen } from '@testing-library/react';
import { AvatarIniciales } from '../AvatarIniciales';
import { columnaDe, moverEntre } from '../kanbanUtil';

const columnas = {
  a: [{ id: '1' }, { id: '2' }],
  b: [{ id: '3' }],
  c: []
};

describe('kanbanUtil', () => {
  it('encuentra la columna de una tarjeta y la de una columna vacía', () => {
    expect(columnaDe(columnas, '3')).toBe('b');
    expect(columnaDe(columnas, 'c')).toBe('c');
    expect(columnaDe(columnas, 'zzz')).toBeUndefined();
  });

  it('mueve la tarjeta a otra columna en el lugar de la tarjeta sobre la que cae', () => {
    const siguiente = moverEntre(columnas, '1', '3');

    expect(siguiente.a.map((i) => i.id)).toEqual(['2']);
    expect(siguiente.b.map((i) => i.id)).toEqual(['1', '3']);
  });

  it('en una columna vacía la tarjeta cae al final y dentro de la misma columna no cambia nada', () => {
    expect(moverEntre(columnas, '1', 'c').c.map((i) => i.id)).toEqual(['1']);
    expect(moverEntre(columnas, '1', '2')).toBe(columnas);
  });
});

describe('AvatarIniciales', () => {
  it('muestra las iniciales como adorno y el nombre como texto', () => {
    render(<AvatarIniciales despachador={{ name: 'Ana Ruiz', initials: 'AR' }} />);

    expect(screen.getByText('AR')).toHaveAttribute('aria-hidden', 'true');
    expect(screen.getByText('Despacha Ana Ruiz')).toBeInTheDocument();
  });

  it('sin nombre muestra el signo de interrogación y no inventa uno', () => {
    render(<AvatarIniciales despachador={{ name: '', initials: '?' }} />);

    expect(screen.getByText('?')).toBeInTheDocument();
    expect(screen.getByText(/sin nombre registrado/)).toBeInTheDocument();
  });
});
