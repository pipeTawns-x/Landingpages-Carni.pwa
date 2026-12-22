/** The lines of a package as the builder holds them, and their trip through the hidden field. */
import { toCents, toMilli } from './money';

export type Unit = 'kg' | 'piece' | 'package';

export interface CatalogItem {
  id: number;
  name: string;
  category: string;
  price: string;
  unit: Unit;
  image: string;
  active: boolean;
}

export interface Line {
  /** Stable for React while the line moves; not sent. */
  key: number;
  product: number | null;
  name: string;
  amount: string;
  unit: Unit;
  detail: string;
  is_extra: boolean;
}

export type Catalog = ReadonlyMap<number, CatalogItem>;

const UNITS: readonly Unit[] = ['kg', 'piece', 'package'];

let lastKey = 0;
export const newKey = (): number => (lastKey += 1);

export function lineName(line: Line, catalog: Catalog): string {
  return line.product === null ? line.name : (catalog.get(line.product)?.name ?? '');
}

/** "kg", "pieza" or "piezas", "paquete" or "paquetes". */
export function unitLabel(unit: Unit, amount: string): string {
  if (unit === 'kg') return 'kg';
  const word = unit === 'piece' ? 'pieza' : 'paquete';
  return toMilli(amount) === 1000 ? word : `${word}s`;
}

/** What the hidden field holds: what the server sent back, or nothing when it cannot be read. */
export function readLines(raw: string, catalog: Catalog): Line[] {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return [];
  }
  if (!Array.isArray(parsed)) return [];
  return parsed.flatMap((entry: unknown): Line[] => {
    if (typeof entry !== 'object' || entry === null) return [];
    const { product, name, amount, unit, detail, is_extra } = entry as Record<string, unknown>;
    const id = product === null || product === undefined || product === '' ? null : Number(product);
    const item = id === null ? undefined : catalog.get(id);
    if (id !== null && !item) return [];
    return [
      {
        key: newKey(),
        product: id,
        name: typeof name === 'string' ? name : '',
        amount: String(amount ?? ''),
        unit: item?.unit ?? UNITS.find((known) => known === unit) ?? 'piece',
        detail: typeof detail === 'string' ? detail : '',
        is_extra: is_extra === true
      }
    ];
  });
}

/** The contract of `packages.clean_lines`. A comma in an amount is the point she meant. */
export function writeLines(lines: readonly Line[]): string {
  return JSON.stringify(
    lines.map(({ product, name, amount, unit, detail, is_extra }) => ({
      product,
      name,
      amount: amount.trim().replace(',', '.'),
      unit,
      detail,
      is_extra
    }))
  );
}

/** What the catalogue lines cost one by one, rounded once at the end like the server does. */
export function partsCents(lines: readonly Line[], catalog: Catalog): number {
  const millicents = lines.reduce((sum, line) => {
    const item = line.product === null ? undefined : catalog.get(line.product);
    return sum + (item ? (toCents(item.price) ?? 0) * (toMilli(line.amount) ?? 0) : 0);
  }, 0);
  return Math.floor((millicents + 500) / 1000);
}
