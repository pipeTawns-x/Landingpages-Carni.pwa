/**
 * The sums of the live summary, in whole cents and thousandths so no float ever rounds a price.
 * They are a guide: the server keeps the price she typed and computes its own totals.
 */
export function toCents(text: string): number | null {
  return toScaled(text, 2);
}

export function toMilli(text: string): number | null {
  return toScaled(text, 3);
}

/** A positive decimal typed with a point or a comma, as an integer of its `digits`-th parts. */
function toScaled(text: string, digits: number): number | null {
  const found = /^(\d{0,7})(?:[.,](\d*))?$/.exec(text.trim());
  if (!found || !/\d/.test(text)) return null;
  const fraction = (found[2] ?? '').replace(/0+$/, '');
  if (fraction.length > digits) return null;
  const value = Number(found[1] || '0') * 10 ** digits + Number(fraction.padEnd(digits, '0') || '0');
  return value > 0 ? value : null;
}

/** Thousandths back to the shortest text: 1250 is "1.25", 1000 is "1". */
export function fromMilli(milli: number): string {
  return String(milli / 1000);
}

/** "$1,245", and "$122.50" when there are cents. */
export function money(cents: number): string {
  const digits = cents % 100 === 0 ? 0 : 2;
  return `$${(cents / 100).toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;
}
