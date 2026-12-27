import { describe, expect, it } from '@jest/globals';
import { cuerpoDeCuenta, cuerpoDePuntos, mensajeDePuntos, puedePedirPuntos } from '../puntos';

describe('puntos (the phone rule mirrors normalize_phone of the server)', () => {
  it('needs a Mexican phone of ten digits', () => {
    expect(puedePedirPuntos('')).toBe(false);
    expect(puedePedirPuntos('444 12')).toBe(false);
    expect(puedePedirPuntos('4441234')).toBe(false);
    expect(puedePedirPuntos('1234567890')).toBe(false);
    expect(puedePedirPuntos('444 123 4567')).toBe(true);
    expect(puedePedirPuntos('+52 1 444 123 4567')).toBe(true);
    expect(puedePedirPuntos('(444) 123-4567')).toBe(true);
  });

  it('asks for points only when the toggle is on and the phone is valid', () => {
    expect(cuerpoDePuntos('4441234567', true)).toEqual({ wants_points: true });
    expect(cuerpoDePuntos('4441234567', false)).toEqual({ wants_points: false });
    expect(cuerpoDePuntos('', true)).toEqual({ wants_points: false });
    expect(cuerpoDePuntos('4441234', true)).toEqual({ wants_points: false });
  });

  it('says what happened with the points, showing only the last four digits', () => {
    expect(mensajeDePuntos({ outcome: 'awarded_to_phone', points: 12 }, '444 123 4321')).toBe('Se registraron 12 puntos al teléfono ···4321');
    expect(mensajeDePuntos({ outcome: 'credited_to_account', points: 5 }, '4441234321')).toBe('Se abonaron 5 puntos a la cuenta del cliente');
    expect(mensajeDePuntos({ outcome: 'not_eligible', points: 0 }, '4441234321')).toBe('Este pedido no genera puntos.');
    expect(mensajeDePuntos({ outcome: 'program_inactive', points: 0 }, '4441234321')).toMatch(/no está activo/);
    expect(mensajeDePuntos({ outcome: 'invalid_phone', points: 0 }, '4441234321')).toMatch(/no es válido/);
    expect(mensajeDePuntos({ outcome: 'failed', points: 0 }, '4441234321')).toMatch(/quedó registrada/);
  });

  it('sends the account fields only for a confirmed match', () => {
    expect(cuerpoDeCuenta('tok', true)).toEqual({ account_token: 'tok', account_confirmed: true });
    expect(cuerpoDeCuenta('tok', false)).toEqual({});
    expect(cuerpoDeCuenta(null, true)).toEqual({});
  });

  it('names the masked account when the points were credited to it', () => {
    expect(mensajeDePuntos({ outcome: 'credited_to_account', points: 1 }, '4441234321', 'Ma*** C.')).toBe('Se abonaron 1 punto a la cuenta Ma*** C.');
  });
});
