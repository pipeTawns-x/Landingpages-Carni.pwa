/**
 * Comprueba que lo que contestó el servidor tiene la forma que esta isla dibuja. Si no la tiene
 * (otra versión, una página de error con código 200) se rechaza entera: es mejor un aviso que una
 * tarjeta con números inventados.
 */
import { esTemporalidad } from './temporalidad';
import type { Anterior, Barra, Canal, Clientes, Corte, Entrega, HoraDeCompra, Medida, Reembolsos, Totales, Ventas } from './tipos';

const DECIMAL = /^-?\d+(?:\.\d+)?$/;
const FECHA = /^\d{4}-\d{2}-\d{2}$/;
const UNIDADES = new Set<unknown>(['kg', 'pieza', 'paquete']);

function esObjeto(valor: unknown): valor is Record<string, unknown> {
  return typeof valor === 'object' && valor !== null && !Array.isArray(valor);
}

function esDecimal(valor: unknown): valor is string {
  return typeof valor === 'string' && DECIMAL.test(valor);
}

function esDecimalONulo(valor: unknown): valor is string | null {
  return valor === null || esDecimal(valor);
}

/** Un día como «2026-12-22»: con otra cosa la isla no podría escribir su nombre. */
function esFecha(valor: unknown): valor is string {
  return typeof valor === 'string' && FECHA.test(valor) && !Number.isNaN(Date.parse(valor));
}

/** La lee el navegador, no una expresión: él decide a qué sitio lleva un `//otro` o un `/\otro`. */
function leerDireccion(valor: unknown): URL | null {
  if (typeof valor !== 'string' || valor === '') return null;
  try {
    return new URL(valor, window.location.origin);
  } catch {
    return null;
  }
}

/** Una foto, de este sitio o de otro, por http(s): nunca `javascript:` ni `data:`. */
function esFoto(valor: unknown): valor is string {
  return /^https?:$/.test(leerDireccion(valor)?.protocol ?? '');
}

/** La página de un corte: siempre de este mismo sitio. */
function esPagina(valor: unknown): valor is string {
  return leerDireccion(valor)?.origin === window.location.origin;
}

function esCuenta(valor: unknown): valor is number {
  return typeof valor === 'number' && Number.isInteger(valor) && valor >= 0;
}

/** Las cuatro medidas, cada una con un número en texto o sin él: así vienen las partes y los cambios. */
function traeLasMedidas(valor: unknown): valor is Record<Medida, string | null> {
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
    (valor.foto === '' || esFoto(valor.foto)) &&
    esPagina(valor.url) &&
    UNIDADES.has(valor.unidad) &&
    esDecimalONulo(valor.kilos) &&
    (valor.piezas === null || esCuenta(valor.piezas)) &&
    // Lo que se vende por kilo trae kilos, y lo demás su cuenta: nunca las dos cosas ni ninguna.
    (valor.unidad === 'kg' ? valor.kilos !== null && valor.piezas === null : valor.kilos === null && valor.piezas !== null) &&
    esDecimal(valor.ingresos_mxn) &&
    esCuenta(valor.pedidos) &&
    traeLasMedidas(valor.participacion)
  );
}

function esTotales(valor: unknown): valor is Totales {
  return (
    esObjeto(valor) && esDecimal(valor.kilos) && esCuenta(valor.piezas) && esDecimal(valor.ingresos_mxn) && esCuenta(valor.pedidos)
  );
}

function esHoraDelDia(valor: unknown): valor is number {
  return esCuenta(valor) && valor < 24;
}

/** Las barras: cada una con su hora si el tablero es por hora, y ninguna si no. */
function sonBarras(valor: unknown, porHora: boolean): valor is Barra[] {
  return (
    Array.isArray(valor) &&
    valor.length > 0 &&
    valor.every((barra: unknown) => {
      if (!esTotales(barra)) return false;
      const { fecha, hora } = barra as unknown as Record<string, unknown>;
      return esFecha(fecha) && (porHora ? esHoraDelDia(hora) : hora === null);
    })
  );
}

function esCanal(valor: unknown): valor is Canal {
  const canal = valor as Record<string, unknown>;
  return (
    esTotales(valor) &&
    typeof canal.canal === 'string' &&
    typeof canal.nombre === 'string' &&
    traeLasMedidas(canal.participacion)
  );
}

function esAnterior(valor: unknown): valor is Anterior {
  const anterior = valor as Record<string, unknown>;
  return esTotales(valor) && esFecha(anterior.desde) && esFecha(anterior.hasta);
}

function esHora(valor: unknown): valor is HoraDeCompra {
  return (
    esObjeto(valor) && esCuenta(valor.dia) && valor.dia < 7 && esHoraDelDia(valor.hora) && esCuenta(valor.pedidos)
  );
}

function esEntrega(valor: unknown): valor is Entrega {
  return esObjeto(valor) && typeof valor.tipo === 'string' && typeof valor.nombre === 'string' && esCuenta(valor.pedidos);
}

function sonClientes(valor: unknown): valor is Clientes {
  return esObjeto(valor) && esCuenta(valor.nuevos) && esCuenta(valor.regresan) && esCuenta(valor.sin_telefono);
}

function sonReembolsos(valor: unknown): valor is Reembolsos {
  return esObjeto(valor) && esCuenta(valor.cuantos) && esDecimal(valor.importe_mxn);
}

/** La respuesta del servidor como `Ventas`, o un error si no tiene esa forma. */
export function leerVentas(datos: unknown): Ventas {
  if (
    !esObjeto(datos) ||
    !esTemporalidad(datos.por) ||
    !esFecha(datos.desde) ||
    !esFecha(datos.hasta) ||
    !Array.isArray(datos.cortes) ||
    !datos.cortes.every(esCorte) ||
    !esTotales(datos.totales) ||
    !sonBarras(datos.serie, datos.por === 'hora') ||
    !(datos.en_curso === null || (esCuenta(datos.en_curso) && datos.en_curso < datos.serie.length)) ||
    !(datos.antes === null || esFecha(datos.antes)) ||
    !(datos.despues === null || esFecha(datos.despues)) ||
    !Array.isArray(datos.canales) ||
    !datos.canales.every(esCanal) ||
    !esAnterior(datos.anterior) ||
    !traeLasMedidas(datos.cambio) ||
    !esDecimalONulo(datos.compra_promedio_mxn) ||
    !Array.isArray(datos.horas) ||
    !datos.horas.every(esHora) ||
    !Array.isArray(datos.entregas) ||
    !datos.entregas.every(esEntrega) ||
    !sonClientes(datos.clientes) ||
    !sonReembolsos(datos.reembolsos)
  ) {
    throw new Error('La respuesta no tiene la forma de las ventas.');
  }
  return datos as unknown as Ventas;
}
