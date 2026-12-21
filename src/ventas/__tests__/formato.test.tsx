/**
 * Cómo se escriben los números: igual que la tabla que dibuja el servidor (`floatformat` "3g" y
 * "2g" de Django, en es-MX), para que la tarjeta y la tabla digan exactamente lo mismo. Los
 * valores esperados son los mismos que prueba `backend/ventas/tests/test_grafica.py`.
 */
import { describe, expect, test } from '@jest/globals';
import {
  enteroDeNumero,
  formatearCantidad,
  formatearDinero,
  formatearFecha,
  formatearKilos,
  formatearPedidos,
  formatearPiezas,
  formatearPorcentaje,
  formatearVendido
} from '../formato';
import { VENTAS_7 } from './datosDeEjemplo';

describe('formato', () => {
  test('los kilos llevan tres decimales y la coma de los miles, y no pierden ninguno', () => {
    expect(formatearKilos('4.300')).toBe('4.300 kg');
    expect(formatearKilos('1003.500')).toBe('1,003.500 kg');
    expect(formatearKilos('0.000')).toBe('0.000 kg');
  });

  test('el dinero lleva el signo de pesos, dos decimales y la coma de los miles', () => {
    expect(formatearDinero('860.00')).toBe('$860.00');
    expect(formatearDinero('12975.60')).toBe('$12,975.60');
    expect(formatearDinero('0.00')).toBe('$0.00');
  });

  test('una pieza va en singular y las demás en plural, como el servidor', () => {
    expect(formatearPiezas(1)).toBe('1 pieza');
    expect(formatearPiezas(2)).toBe('2 piezas');
    expect(formatearPiezas(0)).toBe('0 piezas');
  });

  test('los pedidos van en singular con uno', () => {
    expect(formatearPedidos(1)).toBe('1 pedido');
    expect(formatearPedidos(3)).toBe('3 pedidos');
  });

  test('lo vendido de un corte son sus kilos o, si se vende por pieza, sus piezas', () => {
    const [bistec, , camiseta] = VENTAS_7.cortes;

    expect(formatearCantidad(bistec)).toBe('4.300 kg');
    expect(formatearCantidad(camiseta)).toBe('2 piezas');
  });

  test('lo vendido del periodo suma las piezas a los kilos solo si las hubo', () => {
    expect(formatearVendido('8.800', 2)).toBe('8.800 kg y 2 piezas');
    expect(formatearVendido('8.800', 1)).toBe('8.800 kg y 1 pieza');
    expect(formatearVendido('2.000', 0)).toBe('2.000 kg');
  });

  test('las fechas se escriben día, mes y año sin pasar por Date, que movería el día con la zona', () => {
    expect(formatearFecha('2026-12-07')).toBe('07/12/2026');
  });

  test('una cuenta entera va sin separador de miles, como el servidor, y una cuenta a medias se redondea', () => {
    expect(enteroDeNumero(5)).toBe('5');
    expect(enteroDeNumero(1234)).toBe('1234');
    expect(enteroDeNumero(2.6)).toBe('3');
  });

  test('el porcentaje es el texto del servidor con su signo', () => {
    expect(formatearPorcentaje('43.2')).toBe('43.2 %');
    expect(formatearPorcentaje('100.0')).toBe('100.0 %');
  });
});
