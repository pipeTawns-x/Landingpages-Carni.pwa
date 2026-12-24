/**
 * Cómo se escriben los números: igual que la tabla que dibuja el servidor (`floatformat` "3g" y
 * "2g" de Django, en es-MX), para que la tarjeta y la tabla digan exactamente lo mismo. Los
 * valores esperados son los mismos que prueba `backend/ventas/tests/test_grafica.py`.
 */
import { describe, expect, test } from '@jest/globals';
import {
  dineroBreve,
  enteroDeNumero,
  formatearCantidad,
  formatearDiaCorto,
  formatearDiaLargo,
  formatearDinero,
  formatearHora,
  formatearKilos,
  formatearMesCorto,
  formatearMesLargo,
  formatearPedidos,
  formatearPiezas,
  formatearPorcentaje,
  formatearSemana,
  formatearTramo,
  formatearVendido,
  kilosDeTabla,
  kilosBreves,
  numeroDelDia
} from '../formato';
import { VENTAS_7 } from './datosDeEjemplo';

describe('formato', () => {
  test('los kilos llevan tres decimales y la coma de los miles, y no pierden ninguno', () => {
    expect(formatearKilos('4.300')).toBe('4.3 kg');
    expect(formatearKilos('1003.500')).toBe('1,003.5 kg');
    expect(formatearKilos('0.000')).toBe('0 kg');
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

    expect(formatearCantidad(bistec)).toBe('4.3 kg');
    expect(formatearCantidad(camiseta)).toBe('2 piezas');
  });

  test('un paquete se cuenta en paquetes, no en piezas', () => {
    const paquete = { ...VENTAS_7.cortes[2], unidad: 'paquete' as const };

    expect(formatearCantidad(paquete)).toBe('2 paquetes');
    expect(formatearCantidad({ ...paquete, piezas: 1 })).toBe('1 paquete');
  });

  test('lo vendido del periodo suma las piezas a los kilos solo si las hubo', () => {
    expect(formatearVendido('8.800', 2)).toBe('8.8 kg y 2 piezas');
    expect(formatearVendido('8.800', 1)).toBe('8.8 kg y 1 pieza');
    expect(formatearVendido('2.000', 0)).toBe('2 kg');
    expect(formatearVendido('2.000', 1, kilosDeTabla)).toBe('2.000 kg y 1 pieza');
  });

  test('un día se escribe con su nombre completo o corto, y no se mueve con la zona horaria', () => {
    expect(formatearDiaLargo('2026-12-07')).toBe('lunes, 7 de diciembre');
    expect(formatearDiaCorto('2026-12-12')).toBe('sáb');
    expect(numeroDelDia('2026-12-07')).toBe('7');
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

  test('una semana se nombra por su primer día y el último, y no repite el mes si es el mismo', () => {
    expect(formatearSemana('2026-10-27')).toBe('del 27 de octubre al 2 de noviembre');
    expect(formatearSemana('2026-12-07')).toBe('del 7 al 13 de diciembre');
  });

  test('un mes se escribe corto o largo, sin moverse con la zona horaria', () => {
    expect(formatearMesCorto('2026-10-01')).toBe('oct');
    expect(formatearMesLargo('2026-10-01')).toBe('octubre');
  });

  test('encima de una barra una cifra grande va sin centavos ni gramos, y una chica va entera', () => {
    expect(dineroBreve(9999.5)).toBe('$9,999.50');
    expect(dineroBreve(1027896.2)).toBe('$1,027,896');
    expect(kilosBreves(999.5)).toBe('999.5 kg');
    expect(kilosBreves(5120.75)).toBe('5,121 kg');
  });

  test('las horas se dicen como en México, y un tramo no repite «pm»', () => {
    expect([0, 9, 12, 13, 23].map(formatearHora)).toEqual(['12 am', '9 am', '12 pm', '1 pm', '11 pm']);
    expect(formatearTramo(9, 10)).toBe('de 9 a 10 am');
    expect(formatearTramo(11, 12)).toBe('de 11 am a 12 pm');
    expect(formatearTramo(12, 14)).toBe('de 12 a 2 pm');
    expect(formatearTramo(23, 24)).toBe('de 11 pm a 12 am');
  });
});
