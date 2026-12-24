# Panel con menos vistas y el fondo animado de vuelta

Objetivo: nueve vistas y no más, el fondo de la boutique visible detrás de todas y nada de lo ya acordado perdido.
Rama `practicas-ebac` (un commit por unidad de trabajo, sin push hasta que Eduardo vea el panel). Pruebas: `manage.py test` en SQLite y Jest en Docker.

## Qué se pidió, por vista
- **Fondo:** «devuélveme el background. Animado, bien hecho, ya sin errores». «No le pongas un background encima del background animado, background negro, no». «no lo opaques». «hazlas letras de color negro». Nunca más «las flamas».
- **Pedidos:** el tablero «que se vea completo», «que sea responsivo». «lo de entregas va en pedidos», «una sección abajo». «tengo un botón que me lleva a hacer una nueva venta».
- **Inventario:** «Una sola vista, la vista de inventario»: productos y precios en una tabla, stock, entradas y conteo, paquetes, promociones y descuentos, y el historial con «todas las compras, desde la más reciente hasta la primera».
- **Compras, Descuentos, Lealtad:** «elimina eso»; viven dentro de Inventario y de Clientes.
- **Clientes:** «voy a poder yo modificar y configurar el plan de afiliados». Sin tabla de clientes; los puntos de un cliente se suman o canjean ahí (L14).
- **Asistente:** «desde el asistente, una sección de agenda», «como una aplicación de calendario común y corriente», con avisos.
- **Productividad:** «sí es una vista». **BuildAds y ProductAds:** «perfecto». **Ajustes:** «mándame recursos, yo voy, los reviso».
- **Regla:** «no me vuelvas a desperdiciar lo que ya hemos trabajado entregándome una mejora».

## Qué no se hace
- Ninguna capa oscura sobre el fondo ni texto claro sobre vidrio.
- No se borra una función: si una página desaparece, su acción queda en la vista que la absorbe.
- No se rediseña Ajustes hasta que Eduardo elija una referencia.
- La agenda no manda texto a ninguna IA de terceros: la frase se lee con reglas en el servidor.

## Tareas
- [x] T1 Fondo, vidrio claro y menú de nueve vistas (`panel/menu.py`, `src/panel/fondo/`, `static/panel/vidrio.css`).
- [x] T2 Pedidos: tablero completo, entregas e historial abajo (`ventas/views/tablero.py`, `static/panel/operaciones.css`).
- [x] T3 Inventario único (`panel/inventario.py`, `panel/views_inventario.py`, `templates/panel/parciales/inventario_*.html`).
- [x] T4 Clientes: plan de afiliados (`panel/views.py`, `templates/panel/clientes.html`).
- [x] T5 Agenda dentro del Asistente (`panel/agenda.py`, migración `panel/0004`).
- [x] T6 Pruebas adaptadas y nuevas (`panel/test_marco.py`, `test_inventario_secciones.py`, `test_agenda.py`, `test_clientes_plan.py`, `ventas/tests/test_productividad.py`).
- [x] T7 Eduardo vio el panel: «ahí en fuera todo parece perfecto»; pide los cambios de L7.
- [x] T8 Celular: encabezado y menú de abajo como secciones, sin contenido debajo; títulos cortos con iconos animados (`static/panel/marco.css`, `parciales/{accion,icono_vivo}.html`).
- [x] T9 Inventario: «Stock +» en vez de «Recibí +» y «Conté», bote de basura directo en la fila, tarjetas en celular y tableta; las categorías son una lista en celular (`parciales/inventario_{filas,productos}.html`).
- [x] T10 Asistente: chat dentro de la vista (referencia 21st.dev ai-chat) que contesta con los datos de la tienda y apunta, mueve o borra en la agenda con confirmación (`panel/asistente.py`, `panel/views_agenda.py`).
- [x] T11 Ajustes por secciones, interactivo (referencia 21st.dev settings); guarda datos de la tienda, mínimos, zonas y dólares (`panel/{ajustes,views_ajustes}.py`, `ventas/negocio.py`, migración `ventas/0003_store_profile`).
- [x] T12 Nueva venta: el ticket se imprime animado al cobrar (referencia 21st.dev receipt-printer, MIT) (`src/panel/caja/Impresora.tsx`, `static/panel/caja.css`).
- [x] T13 Eduardo lo vio: «Va quedando, pero nos falta mucho»; pide los cambios de L11.
- [x] T14 «Cómo va la tienda» con seis temporalidades: hora, día, semana, mes, 6 meses y año.
- [x] T15 Abogado del diablo y agente de pruebas sobre todo el panel; se corrige lo que encuentren.
- [x] T16 Impeccable y unslop en las tarjetas del Inicio.
- [x] T17 Eduardo lo ve y dice si se sube: «okey la m19» (L15).

## Bitácora
- L1 (2026-12-22, 16:35) Pedido original de Eduardo, dictado; las frases de arriba son suyas, tal cual. Mensajes después: «en el bakgraund mejora el luiquid glas que es ebackgraund se vea mas no lo opaques», «para que no se pierda el txto hazlas letras de color negro», «sí, abre ese chat y sigue con el panel».
- L2 Causa de lo perdido: la «ronda 3» del panel (10 al 12 de diciembre) estaba sin commit en el worktree `rama-pruebas`; el Inicio nuevo se construyó sobre la versión anterior. Se integró completa; copia en `~/agentic-global-respaldos/2026-12-22/carni-panel-ronda3/`.
- L3 Contraste medido: el vidrio más claro sobre el punto más oscuro de las cinco tomas da 4.70:1 con letra negra (mínimo 4.5:1).
- L4 Al adaptar las pruebas apareció un error real: confirmar un cambio grande de precio desde la tabla daba error 500 (`inventory/views.py`). Corregido.
- L5 (2026-12-22, 19:00) Pruebas: Django 2,735 OK, Jest del panel 54 OK y de la isla de ventas 168 OK, pgTAP 1,959 OK, `makemigrations --check` sin cambios, `panel.css --check` al día. En Brave, con clics: precio con confirmación, «Recibí», compra con costo, frase a la agenda, plan y niveles, arrastrar una tarjeta. Sin JavaScript, con movimiento reducido y en modo sólido las vistas siguen completas. A 320 px se salían Historial (47 px) y Asistente (14 px); corregido.
- L6 Referencias de Ajustes enviadas a Eduardo: shadcn.io «Sidebar Layout», ReUI settings-9 y settings-7, 21st.dev «settings» de LN y «Profile And Notification Cards». Las tres primeras son de pago: sirven de idea, el código es nuestro.
- L7 (2026-12-22, 19:30) Eduardo, dictado: «para el asistente de ia necesitamos algo asi https://21st.dev/community/components/s/ai-chat», «el asistente de los usuarios comunes solo es una burbuja de chat», «pero aca debe de formar parte de la vita asistente». Ajustes: «tienes en 20 step mejores estilos para, tomar en nuestra configuración, que no sea tal como la estás haciendo» (https://21st.dev/?q=settings+). Nueva venta: «para que cuando se paga, bueno, que se procese el pago, se haga un efecto así» (https://21st.dev/?preview=%2F%40emiralbayrak038%2Fcomponents%2Freceipt-printer). Inventario: «recibir con eso de conté, eso como que no es muy congruente», «Stack o stack plus o sumar stack y lo de editar», «hacer directamente un icono de basura», «trabájalo más como tarjetas». Celular: «El mobile no se ve tan estético. Los títulos, abrévialos», «poner iconos animados, en serio», «hay que hacer la partición, que se vea más estético. Que no se vea, por ejemplo, el sobrepuesto». Le gustó: menos vistas y mejores secciones, el scroll infinito, Entradas y conteo como pestañas, Paquetes, Descuentos, Historial y el menú de tres puntos.
- L8 (2026-12-22, 21:10) Pruebas después de L7: Django 2,814 OK, ruff limpio, Jest de `src/panel` y `src/ventas` 242 OK, tsc sin errores nuevos (5 viejos en `medidor-clave.test.tsx`), `makemigrations --check` sin cambios, `panel.css --check` al día. En Brave, con clics, a 320, 390 y 1440 px: Ajustes completo, plática con el Asistente, venta con ticket, precio, stock, agenda, plan y arrastre. Ninguna vista se sale a 320, 390, 768, 1024 y 1440.
- L9 Errores que aparecieron al probar y ya están corregidos: el tablero decía «Inicio» en vez del motivo al soltar un pedido en una etapa que no le toca (`src/panel/pedidos/moverPedido.ts`); el ticket impreso dejaba unos 8 cm en blanco arriba; dos archivos de pruebas `.test.ts` nunca corrían, porque Jest solo toma `.test.tsx`; la caja escribía los miles sin coma.
- L10 Para publicar: aplicar en Supabase `20261128000004_minimos_editables.sql` (los mínimos de Ajustes pasan por su función) y migrar `ventas` en Django (`scripts/render_build.sh` ya lo hace). El WhatsApp de la burbuja de la tienda sigue fijo en `js/modules/chatbot.js`.
- L11 (2026-12-22, 21:20) Eduardo, dictado, tras ver L8: «Va quedando, pero nos falta mucho. Por ejemplo, en cómo va la tienda. Solamente me deja ver 7 días, 30 días, 8 semanas. ¿Qué pasa si quiero verlo de un año? ¿Qué pasa si quiero ver, no sé, 2, 3, 4, 5 años?» «Que no sea 8 semanas, que sea […] por día, sea por semana, por mes, por cada 6 meses y por año. Y así como plus, pues sí, por hora. Con un grafo sí, como TradingView que se puede ver varias temporalidades. Pero aquí basta con hora, día, semanal, mensual, cada 6 meses y cada año. 6 temporalidades.» «se registraría así pues, el PN anual» (ganancia o venta anual). «por ejemplo, en las cards […] pasarle un impecable para dejarlo impecable». «pone al abogado del diablo a buscar detalles.» «sí hemos hecho testing, ¿no? […] si no, pues, poner a los agentes a hacer testing, a hacer pruebas. De lo que ya está. Igual el abogado del diablo que vea todo esto.» No es un sí para subir.
- L12 (2026-12-23) T14: `ventas/temporalidades.py`, `?por=` y `?hasta=`; hora = un día, día = 7, semana = 8, mes = 12, 6 meses = 6, año = 5, con flechas. T15: 19 detalles del abogado del diablo y 6 fallas del agente de pruebas, corregidos; luego clics reales en Brave sobre la vista previa, que hallaron 9 fallas más, todas corregidas con su prueba:
  - Nueva venta cobraba en dólares lo escrito en pesos: $1,500 salían en $27,195 (`checkout_total.lines_in`);
  - «1,500» por precio se leía $1.50, y Ajustes, Clientes e Inventario rechazaban la coma (`ventas/numeros.py`, `normalizarCantidad`);
  - cambiar de moneda borraba el ticket (`src/panel/caja/useMoneda.ts`);
  - Nueva venta salía sin menú en computadora (las islas ya no traen CSS propio);
  - «Cancelar» de un pedido no preguntaba, ni siquiera ya pagado;
  - fecha y hora cortadas en la agenda, y «Mover» brincaba;
  - el ejemplo no sembraba los límites de la tienda;
  - «Precio por kg» en productos por pieza y paquetes al borrar o cambiar el precio;
  - campos de Ajustes de menos de 44 px en el celular.
  T16: impeccable y unslop en las tarjetas del Inicio y Ventas por corte.
- L13 (2026-12-23) Pruebas: 2,922 de Django, ruff limpio, `makemigrations --check` sin cambios, Jest 370 (`src/panel`, `src/ventas`, `src/paquetes`, `src/lib`), tsc sin errores nuevos (los 5 viejos de `medidor-clave.test.tsx`). Ocho vistas a 320, 390, 768, 1024 y 1440 px: nada se sale y la consola queda limpia. Sin correr: GGA, gitleaks, pgTAP, Jest completo y un teléfono de verdad.
- L14 (2026-12-23) Tres funciones se habían perdido al rehacer el panel y regresaron, con prueba primero: la orden y el ticket de cada venta, el registro de clientes (ahora dentro del ticket, `src/panel/caja/Registro.tsx`) y «Puntos de un cliente» en Clientes. La comanda ya no parte palabras en el celular. Pruebas: Django 2,937, Jest 381, ruff limpio, tsc con los 5 errores de siempre. Respaldo: `refs/backup/panel-orden-y-registro-2026-12-23`. T17 sigue abierta.
- L15 (2026-12-23) «okey la m19»: se sube como está, en los commits 1d16ee97 a 17be5295, etiqueta `panel-nueve-vistas`. Antes de subir: títulos de una palabra en las tarjetas de ventas del celular y las fallas que encontró la revisión (L47 de `bloque-django-m17-m21.md`). Queda abierto: probarlo en un teléfono de verdad.
