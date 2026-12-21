/**
 * Comprueba que lo que contestó el servidor tiene la forma que esta isla dibuja. Si no la tiene
 * (otra versión, una página de error con código 200) se rechaza entera: es mejor un aviso que una
 * tarjeta con números inventados.
 */
import type { Corte, Dia, Participacion, Totales, Ventas } from './tipos';

const DECIMAL = /^-?\d+(?:\.\d+)?$/;

function esObjeto(valor: unknown): valor is Record<string, unknown> {
  return typeof valor === 'object' && valor !== null && !Array.isArray(valor);
}

function esDecimal(valor: unknown): valor is string {
  return typeof valor === 'string' && DECIMAL.test(valor);
}

function esDecimalONulo(valor: unknown): valor is string | null {
  return valor === null || esDecimal(valor);
}

function esCuenta(valor: unknown): valor is number {
  return typeof valor === 'number' && Number.isInteger(valor) && valor >= 0;
}

function esParticipacion(valor: unknown): valor is Participacion {
  return (
    esObjeto(valor) &&
    esDecimalONulo(valor.kilos) &&
    esDecimalONulo(valor.piezas) &&
    esDecimalONulo(valor.ingresos) &&
    esDecimalONulo(valor.pedidos)
  );
}

function esCorte(valor: unknown): valor is Corte {
  return (
    esObjeto(valor) &&
    esCuenta(valor.id) &&
    typeof valor.nombre === 'string' &&
    esDecimalONulo(valor.kilos) &&
    (valor.piezas === null || esCuenta(valor.piezas)) &&
    esDecimal(valor.ingresos_mxn) &&
    esCuenta(valor.pedidos) &&
    esParticipacion(valor.participacion)
  );
}

function esTotales(valor: unknown): valor is Totales {
  return (
    esObjeto(valor) && esDecimal(valor.kilos) && esCuenta(valor.piezas) && esDecimal(valor.ingresos_mxn) && esCuenta(valor.pedidos)
  );
}

function esDia(valor: unknown): valor is Dia {
  return esTotales(valor) && typeof (valor as unknown as Record<string, unknown>).fecha === 'string';
}

/** La respuesta del servidor como `Ventas`, o un error si no tiene esa forma. */
export function leerVentas(datos: unknown): Ventas {
  if (
    !esObjeto(datos) ||
    !esCuenta(datos.dias) ||
    typeof datos.desde !== 'string' ||
    typeof datos.hasta !== 'string' ||
    !Array.isArray(datos.cortes) ||
    !datos.cortes.every(esCorte) ||
    !esTotales(datos.totales) ||
    !Array.isArray(datos.serie) ||
    !datos.serie.every(esDia)
  ) {
    throw new Error('La respuesta no tiene la forma de las ventas.');
  }
  return datos as unknown as Ventas;
}
