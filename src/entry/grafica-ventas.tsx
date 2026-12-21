// The sales chart of the panel (/panel/ventas/grafica/): stat cards and the ranking of cuts, one
// React island on the page Django draws. It asks the same address for JSON with an Ajax GET and
// draws what the server added up; see src/ventas/GraficaVentas.tsx.
import { montarGrafica } from '@src/ventas/montar';

montarGrafica();
