/**
 * Las seis temporalidades del tablero, como en la gráfica de una casa de bolsa: cuánto junta cada
 * barra. Cuáles hay, cuántas barras trae cada una y contra qué se comparan lo decide el servidor
 * (`backend/ventas/temporalidades.py`); aquí solo se dice cómo se llaman, ellas y sus barras.
 */
import {
  formatearDiaCorto,
  formatearDiaLargo,
  formatearHora,
  formatearMesCorto,
  formatearMesLargo,
  formatearSemana,
  formatearTramo,
  numeroDelDia
} from './formato';
import type { Barra, Temporalidad, Ventas } from './tipos';

interface Nombres {
  /** La ficha con la que se elige. */
  ficha: string;
  /** Para decir qué junta cada barra: «Ingresos por mes». */
  cada: string;
  /** Cómo se presenta la barra más alta. */
  mejor: string;
}

export const TEMPORALIDADES: Readonly<Record<Temporalidad, Nombres>> = {
  hora: { ficha: 'Hora', cada: 'por hora', mejor: 'Mejor hora' },
  dia: { ficha: 'Día', cada: 'por día', mejor: 'Mejor día' },
  semana: { ficha: 'Semana', cada: 'por semana', mejor: 'Mejor semana' },
  mes: { ficha: 'Mes', cada: 'por mes', mejor: 'Mejor mes' },
  semestre: { ficha: '6 meses', cada: 'cada 6 meses', mejor: 'Mejor semestre' },
  anio: { ficha: 'Año', cada: 'por año', mejor: 'Mejor año' }
};

export const TODAS = Object.keys(TEMPORALIDADES) as ReadonlyArray<Temporalidad>;

export function esTemporalidad(valor: unknown): valor is Temporalidad {
  return (TODAS as ReadonlyArray<unknown>).includes(valor);
}

const anioDe = (fecha: string): string => fecha.slice(0, 4);
const mesDe = (fecha: string): number => Number(fecha.slice(5, 7));

/** El último mes de un semestre: junio o diciembre del mismo año. */
const cierreDelSemestre = (fecha: string): string => `${anioDe(fecha)}-${mesDe(fecha) === 1 ? '06' : '12'}-01`;

/** Una barra con todas sus letras: «sábado, 19 de diciembre», «enero a junio de 2026». */
export function nombrarBarra(por: Temporalidad, { fecha, hora }: Barra): string {
  switch (por) {
    case 'hora':
      return formatearTramo(hora ?? 0, (hora ?? 0) + 1);
    case 'dia':
      return formatearDiaLargo(fecha);
    case 'semana':
      return formatearSemana(fecha);
    case 'mes':
      return `${formatearMesLargo(fecha)} de ${anioDe(fecha)}`;
    case 'semestre':
      return `${formatearMesLargo(fecha)} a ${formatearMesLargo(cierreDelSemestre(fecha))} de ${anioDe(fecha)}`;
    default:
      return anioDe(fecha);
  }
}

export interface Rotulo {
  principal: string;
  /** Lo que sigue pegado a lo principal y solo cabe donde hay ancho: «ne» de «ene», «-jun» de «ene-jun». */
  resto?: string;
  /** El segundo renglón: el número del día, el mes, el año o la mitad del día. */
  segundo?: string;
}

/** Si la barra de un mes lleva su año: enero y la primera, menos en diciembre, que ya tiene el otro al lado. */
function llevaSuAnio(fecha: string, esLaPrimera: boolean): boolean {
  return mesDe(fecha) === 1 || (esLaPrimera && mesDe(fecha) !== 12);
}

/** Lo que se lee abajo de una barra. El año y «am» o «pm» van solo donde cambian. */
export function rotularBarra(por: Temporalidad, { fecha, hora }: Barra, esLaPrimera: boolean): Rotulo {
  switch (por) {
    case 'hora': {
      const [numero, mitad] = formatearHora(hora ?? 0).split(' ');
      return { principal: numero, segundo: esLaPrimera || hora === 12 ? mitad : undefined };
    }
    case 'dia':
      return { principal: formatearDiaCorto(fecha), segundo: numeroDelDia(fecha) };
    case 'semana':
      return { principal: numeroDelDia(fecha), segundo: formatearMesCorto(fecha) };
    case 'mes': {
      const mes = formatearMesCorto(fecha);
      return { principal: mes[0], resto: mes.slice(1), segundo: llevaSuAnio(fecha, esLaPrimera) ? anioDe(fecha) : undefined };
    }
    case 'semestre':
      return {
        principal: formatearMesCorto(fecha),
        resto: `-${formatearMesCorto(cierreDelSemestre(fecha))}`,
        segundo: anioDe(fecha)
      };
    default:
      return { principal: anioDe(fecha) };
  }
}

/** De cuándo a cuándo va el tablero, corto para que quepa entre las flechas de un teléfono. */
export function nombrarRango({ por, desde, hasta }: Pick<Ventas, 'por' | 'desde' | 'hasta'>): string {
  const [anio, ultimoAnio] = [anioDe(desde), anioDe(hasta)];
  if (por === 'anio') return `${anio} a ${ultimoAnio}`;
  if (por === 'hora') return `${formatearDiaCorto(desde)} ${numeroDelDia(desde)} ${formatearMesCorto(desde)} ${anio}`;

  const [mes, ultimoMes] = [formatearMesCorto(desde), formatearMesCorto(hasta)];
  if (por === 'mes' || por === 'semestre') {
    return anio === ultimoAnio ? `${mes} a ${ultimoMes} ${anio}` : `${mes} ${anio} a ${ultimoMes} ${ultimoAnio}`;
  }
  const cierre = `${numeroDelDia(hasta)} ${ultimoMes} ${ultimoAnio}`;
  if (anio !== ultimoAnio) return `${numeroDelDia(desde)} ${mes} ${anio} al ${cierre}`;
  return mes === ultimoMes ? `${numeroDelDia(desde)} al ${cierre}` : `${numeroDelDia(desde)} ${mes} al ${cierre}`;
}

/** Cuánto tiempo cubre el tablero: «7 días», «3 años», «hoy». */
export function nombrarDuracion({ por, serie, en_curso: enCurso }: Pick<Ventas, 'por' | 'serie' | 'en_curso'>): string {
  const cuantas = serie.length;
  switch (por) {
    case 'hora':
      return enCurso === null ? 'ese día' : 'hoy';
    case 'dia':
      return `${cuantas} días`;
    case 'semana':
      return `${cuantas} semanas`;
    case 'mes':
      return `${cuantas} meses`;
    case 'semestre':
      return `${cuantas / 2} años`;
    default:
      return `${cuantas} años`;
  }
}

/** La duración dentro de una frase: «9 clientes en 7 días», «9 clientes hoy». */
export function enQuePeriodo(ventas: Pick<Ventas, 'por' | 'serie' | 'en_curso'>): string {
  const duracion = nombrarDuracion(ventas);
  return ventas.por === 'hora' ? duracion : `en ${duracion}`;
}

/** Qué dicen las flechas que llevan al tablero de antes y al de después. */
export function nombrarFlechas({ por, serie, en_curso: enCurso }: Pick<Ventas, 'por' | 'serie' | 'en_curso'>): Record<'antes' | 'despues', string> {
  if (por === 'hora') return { antes: 'Ver el día anterior', despues: 'Ver el día siguiente' };
  const ver = `Ver ${por === 'semana' ? 'las' : 'los'} ${nombrarDuracion({ por, serie, en_curso: enCurso })}`;
  return { antes: `${ver} de antes`, despues: `${ver} de después` };
}

export interface Comparacion {
  /** Lo que sigue al porcentaje: «contra los 7 días de antes». */
  contra: string;
  /** Lo que se dice cuando no hay con qué comparar. */
  sinVentas: string;
}

/** Contra qué se compara el tablero. Todo entero, menos los semestres y los años: el último contra el de antes. */
export function compararCon({ por, serie, en_curso: enCurso }: Pick<Ventas, 'por' | 'serie' | 'en_curso'>): Comparacion {
  const vaCorriendo = enCurso !== null;
  if (por === 'hora') {
    return vaCorriendo
      ? { contra: 'contra ayer a esta hora', sinVentas: 'Ayer a esta hora no había ventas' }
      : { contra: 'contra el día anterior', sinVentas: 'Sin ventas el día anterior' };
  }
  if (por === 'semestre') {
    return {
      contra: vaCorriendo ? 'este semestre contra el anterior' : 'el último semestre contra el anterior',
      sinVentas: 'Sin ventas el semestre anterior'
    };
  }
  if (por === 'anio') {
    const este = Number(anioDe(serie[serie.length - 1].fecha));
    return {
      contra: `${este} contra ${este - 1}${vaCorriendo ? ' a esta fecha' : ''}`,
      sinVentas: `Sin ventas en ${este - 1}`
    };
  }
  const antes = `${por === 'semana' ? 'las' : 'los'} ${nombrarDuracion({ por, serie, en_curso: enCurso })} de antes`;
  return { contra: `contra ${antes}`, sinVentas: `Sin ventas ${antes}` };
}
