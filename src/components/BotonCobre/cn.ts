/** Joins the class names that are set. Enough for this folder; no package needed. */
export const cn = (...clases: Array<string | false | null | undefined>): string => clases.filter(Boolean).join(' ');
