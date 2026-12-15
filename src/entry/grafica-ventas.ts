// «¿Qué cortes se venden más?» (/panel/ventas/grafica/): the sales chart of the panel.
//
// The page arrives with its table already drawn by the server, and with the controls that need
// this script hidden. The script asks the same address for JSON (an Ajax GET: the header
// `X-Requested-With: XMLHttpRequest` is what makes the view answer data and not the page), draws
// the horizontal bars with Chart.js, and keeps the table in step with the bars when the period
// changes. On any error it leaves the table as it was and says so.
//
// It finds its parts by the data-grafica-* hooks of backend/ventas/templates/ventas/
// grafica_ventas.html and takes its address and period from data-endpoint and data-dias. It adds
// no inline script and no style attribute, which the CSP of the site refuses; the one size it sets
// (the height of the canvas box) goes through the CSSOM, which the CSP allows. Colours are read
// from the design tokens the page already carries (--color-sand and friends), so a theme change
// there reaches the chart without touching this file.
import { BarController, BarElement, CategoryScale, Chart, LinearScale, Tooltip } from 'chart.js';
import type { ChartConfiguration } from 'chart.js';

// Only what a bar chart with a tooltip needs, so the page does not download the rest of the library.
Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip);

export type Measure = 'kilos' | 'pesos';

/** One cut as the view sends it: kilos and money as text, so no number loses a decimal on the way. */
export interface Cut {
  nombre: string;
  kilos: string | null;
  piezas: number | null;
  ingresos_mxn: string;
  pedidos: number;
}

export interface Sales {
  dias: number;
  desde: string;
  hasta: string;
  cortes: Cut[];
}

export interface Bars {
  /** The cuts to draw, the biggest first, at most TOP_BARS. */
  cuts: Cut[];
  /** How many cuts have a value in this measure, drawn or not. */
  total: number;
}

export interface Palette {
  bar: string;
  text: string;
  muted: string;
  grid: string;
  surface: string;
  font: string;
}

/** The most bars one chart draws: more than that cannot be read. The table has every cut. */
export const TOP_BARS = 10;
const ROW_PX = 48;
const AXIS_PX = 64;
const LOCALE = 'es-MX';
const DEFAULT_DAYS = 7;

// The same numbers as the table of the server (Django's floatformat "3g" and "2g"): kilos with
// three decimals, money with two, thousands grouped with a comma.
const kilosFormat = new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 3, maximumFractionDigits: 3 });
const moneyFormat = new Intl.NumberFormat(LOCALE, { style: 'currency', currency: 'MXN' });
const moneyTickFormat = new Intl.NumberFormat(LOCALE, { style: 'currency', currency: 'MXN', maximumFractionDigits: 0 });
const wholeFormat = new Intl.NumberFormat(LOCALE);

export function formatKilos(kilos: string): string {
  return `${kilosFormat.format(Number(kilos))} kg`;
}

export function formatMoney(amount: string): string {
  return moneyFormat.format(Number(amount));
}

/** What was sold of a cut: its kilos, or its pieces when it is sold by the piece. */
export function formatQuantity(cut: Cut): string {
  if (cut.kilos !== null) return formatKilos(cut.kilos);
  const pieces = cut.piezas ?? 0;
  return `${wholeFormat.format(pieces)} ${pieces === 1 ? 'pieza' : 'piezas'}`;
}

/** "2026-12-07" as "07/12/2026", the way the page writes dates; no Date, so no time zone. */
export function formatDate(iso: string): string {
  const [year, month, day] = iso.split('-');
  return `${day}/${month}/${year}`;
}

function formatValue(cut: Cut, measure: Measure): string {
  return measure === 'kilos' ? formatKilos(cut.kilos ?? '0') : formatMoney(cut.ingresos_mxn);
}

function formatTick(value: number, measure: Measure): string {
  return measure === 'kilos' ? `${wholeFormat.format(value)} kg` : moneyTickFormat.format(value);
}

function isCut(value: unknown): value is Cut {
  if (typeof value !== 'object' || value === null) return false;
  const cut = value as Record<string, unknown>;
  return (
    typeof cut.nombre === 'string' &&
    (cut.kilos === null || typeof cut.kilos === 'string') &&
    (cut.piezas === null || typeof cut.piezas === 'number') &&
    typeof cut.ingresos_mxn === 'string' &&
    typeof cut.pedidos === 'number'
  );
}

/** The answer of the view, or an error when it is not the shape this script draws. */
export function parseSales(data: unknown): Sales {
  if (typeof data !== 'object' || data === null) throw new Error('The answer is not an object.');
  const { dias, desde, hasta, cortes } = data as Record<string, unknown>;
  if (
    typeof dias !== 'number' ||
    typeof desde !== 'string' ||
    typeof hasta !== 'string' ||
    !Array.isArray(cortes) ||
    !cortes.every(isCut)
  ) {
    throw new Error('The answer does not have the shape of the sales.');
  }
  return { dias, desde, hasta, cortes };
}

function valueOf(cut: Cut, measure: Measure): number | null {
  const text = measure === 'kilos' ? cut.kilos : cut.ingresos_mxn;
  return text === null ? null : Number(text);
}

/** The cuts to draw for a measure: only those with something in it, the biggest first. */
export function barsOf(cuts: Cut[], measure: Measure): Bars {
  const valued: { cut: Cut; value: number }[] = [];
  for (const cut of cuts) {
    const value = valueOf(cut, measure);
    if (value !== null && value > 0) valued.push({ cut, value });
  }
  valued.sort((a, b) => b.value - a.value || a.cut.nombre.localeCompare(b.cut.nombre, LOCALE));
  return { cuts: valued.slice(0, TOP_BARS).map((item) => item.cut), total: valued.length };
}

function shorten(name: string, max: number): string {
  return name.length > max ? `${name.slice(0, max - 1).trimEnd()}…` : name;
}

function cssVar(name: string, fallback: string): string {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

function palette(): Palette {
  return {
    bar: cssVar('--color-sand', '#e4d1b0'),
    text: cssVar('--color-text', '#f5f3ef'),
    muted: cssVar('--color-text-muted', '#a8a29b'),
    grid: cssVar('--color-border', '#3f3f46'),
    surface: cssVar('--color-surface-3', '#232326'),
    font: getComputedStyle(document.body).fontFamily || 'system-ui, sans-serif'
  };
}

type BarConfig = ChartConfiguration<'bar', number[], string | string[]>;

/**
 * The chart: one hue, bars from zero, one axis, each bar labelled with its cut and its value and
 * unit on two lines. The tooltip adds the orders. Nothing here depends on colour alone: the table
 * under the chart has the same numbers.
 */
export function chartConfig(bars: Bars, measure: Measure, colors: Palette, animate: boolean, labelMax: number): BarConfig {
  return {
    type: 'bar',
    data: {
      labels: bars.cuts.map((cut) => [shorten(cut.nombre, labelMax), formatValue(cut, measure)]),
      datasets: [
        {
          data: bars.cuts.map((cut) => valueOf(cut, measure) ?? 0),
          backgroundColor: colors.bar,
          borderRadius: 4,
          maxBarThickness: 24
        }
      ]
    },
    options: {
      indexAxis: 'y',
      responsive: true,
      maintainAspectRatio: false,
      animation: animate ? { duration: 250 } : false,
      font: { family: colors.font, size: 13 },
      color: colors.text,
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: colors.surface,
          titleColor: colors.text,
          bodyColor: colors.text,
          borderColor: colors.grid,
          borderWidth: 1,
          displayColors: false,
          callbacks: {
            title: (items) => bars.cuts[items[0].dataIndex].nombre,
            label: (item) => {
              const cut = bars.cuts[item.dataIndex];
              return `${formatValue(cut, measure)} · ${cut.pedidos} ${cut.pedidos === 1 ? 'pedido' : 'pedidos'}`;
            }
          }
        }
      },
      scales: {
        x: {
          beginAtZero: true,
          grid: { color: colors.grid },
          border: { display: false },
          ticks: { color: colors.muted, callback: (tick) => formatTick(Number(tick), measure) },
          title: {
            display: true,
            text: measure === 'kilos' ? 'Kilos vendidos (kg)' : 'Ingresos (pesos MXN)',
            color: colors.muted
          }
        },
        y: {
          grid: { display: false },
          border: { display: false },
          ticks: { color: colors.text, autoSkip: false }
        }
      }
    }
  };
}

function summaryOf(sales: Sales, bars: Bars, measure: Measure): string {
  const what = measure === 'kilos' ? 'kilos vendidos' : 'pesos vendidos';
  const first = bars.cuts[0];
  const leader = first ? ` El primero es ${first.nombre}, con ${formatValue(first, measure)}.` : '';
  return (
    `Gráfica de barras horizontales con los ${what} por corte, del ${formatDate(sales.desde)} al ` +
    `${formatDate(sales.hasta)}.${leader} Los mismos datos están en la tabla de abajo.`
  );
}

function captionOf(sales: Sales, bars: Bars, measure: Measure): string {
  if (bars.total === 0) {
    return measure === 'kilos'
      ? 'Ningún corte de este periodo se vende por kilo. Mira los pesos o la tabla.'
      : 'No hay ingresos que dibujar en este periodo.';
  }
  const unit = measure === 'kilos' ? 'kilos' : 'ingresos';
  const byPiece = sales.cortes.filter((cut) => cut.kilos === null).length;
  const note = measure === 'kilos' && byPiece > 0 ? ` Los cortes que se venden por pieza (${byPiece}) no tienen kilos.` : '';
  return `Mostrando ${bars.cuts.length} de ${bars.total} cortes, de más a menos ${unit}.${note} La tabla trae todos.`;
}

async function fetchSales(endpoint: string, days: number, signal: AbortSignal): Promise<Sales> {
  const url = new URL(endpoint, window.location.href);
  url.searchParams.set('dias', String(days));
  const response = await fetch(url, {
    headers: { 'X-Requested-With': 'XMLHttpRequest', Accept: 'application/json' },
    credentials: 'same-origin',
    signal
  });
  // A session that ended answers with a redirect to the access page, which `fetch` follows: that is
  // HTML with a 200, not the sales, so the type of the answer is checked and not only its status.
  if (!response.ok) throw new Error(`The server answered ${response.status}.`);
  if (!(response.headers.get('Content-Type') ?? '').includes('application/json')) {
    throw new Error('The server did not answer JSON.');
  }
  return parseSales(await response.json());
}

function find<T extends Element>(root: ParentNode, selector: string): T {
  const element = root.querySelector<T>(selector);
  if (!element) throw new Error(`The page has no ${selector}.`);
  return element;
}

function start(): void {
  const root = document.querySelector<HTMLElement>('[data-grafica-ventas]');
  if (!root) return;

  let parts;
  try {
    parts = {
      endpoint: root.dataset.endpoint ?? '',
      periodNav: find<HTMLElement>(root, '[data-grafica-periodo]'),
      from: find<HTMLTimeElement>(root, '[data-grafica-desde]'),
      to: find<HTMLTimeElement>(root, '[data-grafica-hasta]'),
      status: find<HTMLElement>(root, '[data-grafica-estado]'),
      error: find<HTMLElement>(root, '[data-grafica-error]'),
      measureGroup: find<HTMLElement>(root, '[data-grafica-medida]'),
      figure: find<HTMLElement>(root, '[data-grafica-figura]'),
      box: find<HTMLElement>(root, '[data-grafica-lienzo]'),
      canvas: find<HTMLCanvasElement>(root, '[data-grafica-canvas]'),
      caption: find<HTMLElement>(root, '[data-grafica-nota]'),
      empty: find<HTMLElement>(root, '[data-grafica-vacio]'),
      tableBox: find<HTMLElement>(root, '[data-grafica-tabla]'),
      rows: find<HTMLTableSectionElement>(root, '[data-grafica-filas]'),
      rowTemplate: find<HTMLTemplateElement>(root, 'template[data-grafica-fila]')
    };
    if (!parts.endpoint) throw new Error('The page has no data-endpoint.');
  } catch {
    // A page this script does not recognise keeps what the server drew: the table.
    return;
  }
  const { endpoint, periodNav, from, to, status, error, measureGroup, figure, box, canvas, caption, empty, tableBox, rows, rowTemplate } = parts;

  let days = Number(root.dataset.dias) || DEFAULT_DAYS;
  let measure: Measure = 'kilos';
  let sales: Sales | null = null;
  let chart: Chart | null = null;
  let pending: AbortController | null = null;

  const say = (element: HTMLElement, text: string): void => {
    element.textContent = text;
    element.hidden = text === '';
  };

  function renderPeriod(data: Sales): void {
    from.dateTime = data.desde;
    from.textContent = formatDate(data.desde);
    to.dateTime = data.hasta;
    to.textContent = formatDate(data.hasta);
    for (const link of periodNav.querySelectorAll<HTMLAnchorElement>('a[data-dias]')) {
      if (Number(link.dataset.dias) === data.dias) link.setAttribute('aria-current', 'true');
      else link.removeAttribute('aria-current');
    }
  }

  function renderTable(data: Sales): void {
    const prototype = rowTemplate.content.firstElementChild;
    if (!prototype) throw new Error('The row template is empty.');
    const body = data.cortes.map((cut) => {
      const row = prototype.cloneNode(true) as HTMLTableRowElement;
      row.children[0].textContent = cut.nombre;
      row.children[1].textContent = formatQuantity(cut);
      row.children[2].textContent = formatMoney(cut.ingresos_mxn);
      row.children[3].textContent = String(cut.pedidos);
      return row;
    });
    rows.replaceChildren(...body);
    tableBox.hidden = body.length === 0;
    empty.hidden = body.length > 0;
  }

  function clearChart(): void {
    chart?.destroy();
    chart = null;
  }

  function drawChart(): void {
    clearChart();
    if (!sales) return;
    const hasCuts = sales.cortes.length > 0;
    measureGroup.hidden = !hasCuts;
    figure.hidden = !hasCuts;
    if (!hasCuts) return;

    const bars = barsOf(sales.cortes, measure);
    say(caption, captionOf(sales, bars, measure));
    box.hidden = bars.cuts.length === 0;
    if (bars.cuts.length === 0) return;

    const narrow = figure.clientWidth > 0 && figure.clientWidth < 480;
    const animate = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    box.style.height = `${bars.cuts.length * ROW_PX + AXIS_PX}px`;
    canvas.setAttribute('aria-label', summaryOf(sales, bars, measure));
    try {
      chart = new Chart(canvas, chartConfig(bars, measure, palette(), animate, narrow ? 18 : 30));
    } catch {
      // The table is already up to date: drop the picture rather than leave an old one.
      clearChart();
      figure.hidden = true;
      say(error, 'No se pudo dibujar la gráfica. La tabla de abajo trae los mismos datos.');
    }
  }

  /** Ask for a period and, only if it comes whole, redraw the period, the table and the chart. */
  async function load(requested: number): Promise<boolean> {
    pending?.abort();
    const controller = new AbortController();
    pending = controller;
    say(status, 'Cargando la gráfica…');
    try {
      const data = await fetchSales(endpoint, requested, controller.signal);
      if (controller.signal.aborted) return false;
      sales = data;
      days = data.dias;
      say(error, '');
      renderPeriod(data);
      renderTable(data);
      drawChart();
      return true;
    } catch {
      if (controller.signal.aborted) return false;
      say(
        error,
        sales === null
          ? 'No se pudo dibujar la gráfica. La tabla de abajo trae los mismos datos.'
          : `No se pudieron cargar los últimos ${requested} días. Se sigue mostrando el periodo anterior.`
      );
      return false;
    } finally {
      if (pending === controller) {
        pending = null;
        say(status, '');
      }
    }
  }

  measureGroup.addEventListener('change', (event) => {
    const input = event.target;
    if (input instanceof HTMLInputElement && (input.value === 'kilos' || input.value === 'pesos')) {
      measure = input.value;
      drawChart();
    }
  });

  periodNav.addEventListener('click', (event) => {
    const link = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>('a[data-dias]') : null;
    const plain = event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey;
    if (!link || !plain || event.defaultPrevented) return;
    event.preventDefault();
    const requested = Number(link.dataset.dias);
    if (requested === days) return;
    void load(requested).then((loaded) => {
      if (!loaded) return;
      const address = new URL(window.location.href);
      address.searchParams.set('dias', String(days));
      window.history.replaceState(null, '', address);
    });
  });

  void load(days);
}

start();
