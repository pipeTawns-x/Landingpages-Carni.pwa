# Bloque Django M17 a M21 · Carni-mvp

Objetivo: resolver las prácticas M17 a M21 dentro de la tienda real, como la M16 (100/100), de modo que cada una use la anterior y deje un avance del MVP.
Por qué: Eduardo, 2026-12-14: «todas son un complemento ya que la idea de adaptacion es darle continuidad al proyecto y lograr cada vez un avance en el mvp completo moderno y seguro para la virtualizacion del negocio y empezar las integraciones de ia».
Base: `origin/practicas-ebac` bf1829ed, con la etiqueta local `ebac-m16`. Worktree: `.claude/worktrees/rama-practicas-ebac` (HEAD suelto). Pruebas: desde `backend/`, `env -i PATH=/usr/bin:/bin HOME="$HOME" .venv/bin/python manage.py test --parallel 1` (SQLite en memoria, unos 35 s).

## El recorrido que une las cinco prácticas

1. **M20**: en el mostrador se registra a Ana, clienta nueva (`clientes:alta`), y se le manda su invitación por WhatsApp.
2. **M16**: la venta toma sus datos del registro (`ventas:cliente_elegir`, por POST; el ticket abierto la recuerda en la sesión) y se cobra medio kilo.
3. **M17**: la venta cobrada deja su ticket (`cart.Cart` y `CartItem`) y su orden (`order_manager.Order`, uno a uno, con el folio de Supabase).
4. **M18**: el administrador revisa la orden, el ticket y la clienta, con los teléfonos enmascarados.
5. **M19**: la gráfica suma ese medio kilo al corte vendido, sin datos personales.
6. **M21**: la mesa de corte imprime la comanda, que dice «500 g».

Una prueba recorre los seis pasos en orden: `ventas/tests/test_recorrido.py`.

## Criterios de aceptación (consignas literales: Engram #3859 y #3866)

- **M17**: cinco apps: `order_manager`, `address`, `billing_profile`, `cart` y `product`. `Order` es OneToOne con `Cart`, con `total` Decimal(10,2) y `created_at`. `Cart` tiene FK a `auth.User` y M2M a `Product`. `BillingProfile` tiene FK a `User` y a `Address`. `Address` y `Product` llevan los campos literales. `makemigrations` y `migrate`, solo en SQLite.
- **M18**: `admin.site.register(Order)` literal en `order_manager/admin.py` (la consigna dice `orders/admin.py`) y un `ModelAdmin` por app.
- **M19**: Chart.js; una vista cuyo `get()` responde a Ajax, con su URL; plantilla con `<canvas>`; JavaScript que pide los datos por GET.
- **M20**: un `ModelForm` de registro, sus vistas y URL; probado en el navegador; registros revisados en el admin.
- **M21**: filtros; un ciclo `for` con `divisibleby`; herencia de una base; `include` con variables.
- **Cada entrega**: un commit con su código, sus pruebas y su sección del README (tabla «Punto del enunciado | Dónde se cumple», «Más allá del mínimo», «Cómo comprobarlo» y «Funciones futuras»); etiqueta local `ebac-m1X`; mensaje del LMS solo con enlaces a esa etiqueta; un diagrama con los patrones que usa el código. La suite completa pasa en cada etiqueta.

## Qué NO hacer

- No se migra ninguna base real. No se lee ni se crea ningún `.env`.
- No se tocan `rama-pruebas`, `backend/panel/*` ni `backend/templates/panel/*`.
- No se crean ramas ni PR. El push de `HEAD:practicas-ebac` y de las etiquetas espera el OK de Eduardo, con `gitleaks` antes.
- No se edita `package.json` ni su lock: `npm` corre en el devcontainer y lo corre Eduardo (T6). Sin CDN: la CSP solo admite `'self'`.
- Django no guarda contraseñas de clientes ni crea usuarios para ellos: las cuentas viven en Supabase.
- No cambia lo que la persona ve al cobrar en M16, salvo los enlaces y los datos ya puestos del recorrido.
- El código no menciona el curso: ni EBAC, ni LMS, ni M16 a M21, ni «práctica». El README y este documento sí.
- `makemigrations` siempre con la etiqueta de la app.

## Contratos

- Guardia del panel: `panel_admin_required` (`panel/access.py:118`), antes que el método HTTP.
- `ventas.masks.mask_phone(value)`: `"•••• 4567"`; `"••••"` con cuatro dígitos o menos; `"—"` si falta. Todo teléfono en el admin pasa por ahí.
- `order_manager.services.record_counter_order(*, cashier, order_id) -> Order | None`. Lee `PanelOrder` (nunca la sesión), crea `Cart`, `CartItem` y `Order` en una transacción y es idempotente por `supabase_order_id`. Nunca lanza: cualquier error se registra en el log y devuelve `None`. La venta ya existe en la tienda, y Django no guarda la sesión de una página de error: el carrito regresaría lleno y la venta se podría cobrar dos veces.
- La clienta del ticket abierto vive en la sesión (`ventas.cart.CUSTOMER_KEY`, solo el id): la ponen y la quitan dos POST, `ventas:cliente_elegir` y `ventas:cliente_quitar`, y cobrar la quita. Así no se pierde al agregar otro producto, y un GET nunca cambia la venta.
- Un ticket con su orden, y la orden misma, son evidencia de una venta: el admin los muestra y no los cambia ni los borra, ni a un superusuario. Borrar un producto no toca los renglones de sus tickets (`DO_NOTHING`).
- `clientes.models.Cliente`: `nombre` (120), `whatsapp` (10 dígitos, único), `aviso_aceptado_el`, `registrado_por` (FK a `AUTH_USER_MODEL`, PROTECT), `creado_el`. Formulario `AltaClienteForm` (ModelForm). Rutas `clientes:alta` (`/panel/clientes/alta/`) y `clientes:invitacion` (`/panel/clientes/<pk>/invitacion/`). Si el número ya está registrado, el formulario lo dice y ofrece ese registro para la venta («Usar su registro», por POST a `ventas:cliente_elegir`).
- Pedidos que cuentan en la gráfica: los de `panel.metrics.weekly_sales` (todos menos los cancelados), en el día local de la tienda.
- Dinero en Decimal(10,2); kilos en Decimal(10,3). FK a tablas de Supabase con `db_constraint=False`.

## Dueño de cada archivo

- Grupo datos: `backend/{address,billing_profile,product,cart,order_manager}/`, `backend/ventas/admin.py`.
- Grupo clientes: `backend/clientes/`.
- Orquestador: `config/settings.py`, `config/urls.py`, `scripts/render_build.sh`, `ventas/masks.py`, `ventas/views/mostrador.py`, `ventas/templates/ventas/ventas.html`, la gráfica, la prueba del recorrido, README, este documento y git.

## Tareas

| ID | Tarea | Ruta | Estado | Commit |
|---|---|---|---|---|
| T0 | Worktree, etiqueta `ebac-m16`, base 2156 OK | inline | hecho | |
| T1 | M17: modelos, migraciones y pruebas; servicio de la orden del mostrador | delegada: data-architect (Sonnet), en paralelo con T5 | hecho | |
| T2 | M18: admin de las cinco apps y `PanelOrder` de solo lectura | la misma, después de T1; el orquestador cerró tickets y órdenes cobradas | hecho | |
| T3 | M19: gráfica «¿Qué cortes se venden más?» | dashboard-builder hizo la vista; el orquestador cerró lint y TypeScript | hecha con las referencias de Eduardo (L43) y aprobada por él (L46) | 3e55ab99, 63614743, 17be5295 |
| T4 | M21: comanda imprimible | carni-frontend-specialist | hecha, con su Word; aparte quedan sus estilos en Tailwind (L14) y el corte de caja (L15), que el enunciado no pide | c950856a |
| T5 | M20: alta de clientes en el mostrador e invitación | delegada: carni-frontend-specialist (Sonnet), en paralelo con T1 | hecho, con su Word; el registro por la web ya existía (L47) | f0d78ad9 |
| T6 | Compilar en el devcontainer la gráfica nueva y los estilos de la comanda; `chart.js` ya no se instala | la gráfica y su CSS los compiló el orquestador, con permiso de Eduardo (L41) | gráfica hecha; los estilos de la comanda quedan para después | |
| T7 | Unir: venta de M16 con M17 y M20, prueba del recorrido, suite, ruff, `makemigrations --check` | inline | hecho | |
| T8 | Verificación independiente: seguridad y datos; prueba en el navegador con la vista previa | delegada (seguridad y datos) e inline (navegador) | hecho: tres fallas, corregidas y comprobadas con las pruebas del propio revisor (L13) | |
| T9 | README, diagramas, mensajes del LMS, commits y etiquetas | inline | hechos: PDF de M17 a M19 y Word de M20 y M21, en `docs/entregas/` (L47) | 91970e8c, c49c2db1, a650551c, f0d78ad9, c950856a |
| T10 | Push de la rama y las etiquetas | con el OK de Eduardo | hecho: rama y etiquetas `ebac-m16` a `ebac-m21` en GitHub (L48) | |
| T11 | Entregar en el LMS | Eduardo | entregadas las cinco el 2026-12-24; en revisión del tutor, sin calificar (L49) | |

## Fallas conocidas

- `chart.js` no está instalado: sin T6, la página de la gráfica muestra solo la tabla.

## Avance y evidencia

- **L1**, 2026-12-14, mensaje de Eduardo: «a si es cierto es la m17 es la continuidad de la m16 y de ahi hasta la m21 no ?¿ no vas a arrancar con solo una tienes que trabajar con los agentes y sub agentes puedes orquestar a barios grupos para que trabajen en simultaneo las practicas con el detalle de que tambien trabajaran en conjunto para desarrollar las practicas de la m17 a la m21 ! todas son un complemento ya que la idea de adaptacion es darle continuidad al proyecto y lograr cada vez un avance en el mvp completo moderno y seguro para la virtualizacion del negocio y empezar las integraciones de ia y sigue el comentario del profesor».
- **L2**, comentario del profesor que pidió seguir: «Como sugerencia, podrías conservar una etiqueta o un commit específico por entrega para que cada revisión apunte a una versión estable. Al seguir ampliando los canales de venta y afiliados que mencionas, esa referencia ayudaría a distinguir el alcance de cada módulo de las funciones futuras.» De ahí sale «Funciones futuras» en cada sección del README.
- **L3**, 2026-12-14 19:35: primera ronda en pausa al 93 % de la ventana de 5 horas, con tres escritores a la vez. El regreso de la conversación borró este documento; el código quedó en disco.
- **L4**, 2026-12-14: se retoma. Suite: 2298 pruebas, 1 falla (`test_deploy`: `render_build.sh` no nombra las apps nuevas). Presupuesto: 4 % de la ventana de 5 horas. Máximo dos escritores a la vez.
- **L5**, 2026-12-14: piezas compartidas listas (`ventas/masks.py` con 3 pruebas, `settings.py`, `config/urls.py`, `render_build.sh`, esqueleto de `clientes`). `config.test_deploy`, `test_masks` y `order_manager`: 72 OK.
- **L6**, 2026-12-14: en marcha a la vez `grupo-datos` (data-architect: T1 y T2, servicio `record_counter_order`) y `grupo-clientes` (carni-frontend-specialist: T5), los dos Sonnet con esfuerzo alto.
- **L7**, 2026-12-14: M19 cerrada en código. Ruff limpio en la vista y sus pruebas, 54 OK. El TypeScript registra solo `BarController`, `BarElement`, `CategoryScale`, `LinearScale` y `Tooltip` (documentación de Chart.js, «Bundle optimization»); sus funciones puras se corrieron con Node y un doble de Chart.js: orden, kilos y piezas por separado, y tres respuestas mal formadas rechazadas. Chart.js 4.6.3 (2026-12-06): MIT, una dependencia (`@kurkle/color`), el único aviso publicado es de versiones anteriores a 2.9.4. El CI corre `vite build` sin la configuración de Django, así que no necesita la entrada `grafica`.
- **L8**, 2026-12-14: los dos grupos terminaron (M17 y M18: 55 pruebas; M20: 43). La unión la hizo el orquestador con prueba primero: 10 de 11 pruebas nuevas fallaron antes del código. Dos cambios al contrato: la clienta viaja en la sesión por POST y no en `?cliente=` (se perdía al agregar otro producto), y los tickets y órdenes cobrados quedan cerrados en el admin (un superusuario podía reescribirlos, y borrar un producto se llevaba sus renglones).
- **L9**, 2026-12-14 21:28: suite completa 2367 OK (2369 con las pruebas de L10). Cuatro errores puestos a propósito en la gráfica (contar cancelados, incluir la medianoche siguiente, un día de más, kilos en piezas): los cuatro se detectan. Recorrido entero en Brave sin ventana sobre la vista previa: registro vacío, número corto, sin aviso, correcto, repetido; venta, cobro, comanda, gráfica y admin. Consola limpia, salvo `favicon.ico` 404, que ya existía. Sin desborde a 390, 768 y 1440 px.
- **L10**, 2026-12-14: lo que el navegador enseñó y las pruebas no, cada cosa con su prueba: el aviso de privacidad se partía en tres columnas en el teléfono; «2.250 kg» se partía en dos renglones; «Este campo es obligatorio» no decía cuál; dos botones cortaban el título «Nueva venta» a 390 px; la orden cobrada enseñaba un «Guardar» que no guardaba nada.
- **L11**, 2026-12-14: dos problemas que las pruebas no cubrían, reproducidos antes de corregirlos. Si la conexión se cortaba justo después de cobrar, `InterfaceError` no es un `DatabaseError` y escapaba de `record_counter_order`: la página fallaba, el carrito regresaba lleno y se podía cobrar otra vez. Y el cliente que regresa se topaba con «ya está registrado» y nada más. También: `Product.price` existe con ese nombre (lee `price_per_kg`), que es lo que pide la consigna.
- **L12**, 2026-12-14: las cinco entregas, cada una en su propio árbol sobre bf1829ed y con su README ya numerado, pasan la suite completa: M17 2195, M18 2221, M19 2277, M20 2329 y M21 2372 pruebas OK; ruff limpio en las cinco. Los diagramas Mermaid del README se dibujaron en Brave con Mermaid 11.12.0. La imagen del principio del README estaba rota desde que `img/` pasó a `public/img/`: corregida.
- **L13**, 2026-12-14: la revisión independiente encontró tres fallas que las pruebas no veían. Cada una se corrigió con su prueba primero (12 fallas antes); la suite completa queda en 2376 pruebas.
  - Si la petición se cortaba mientras se guardaba el ticket, el carrito regresaba lleno y la venta se podía cobrar dos veces. `procesar` guarda ahora el carrito vacío en cuanto la tienda acepta la venta.
  - En `/admin/`, un filtro escrito en la dirección (`?customer_phone__startswith=4`, `?whatsapp__startswith=4`) daba el teléfono tapado dígito por dígito. Ahora responde 400.
  - «+52 444 123 45», con dos dígitos de menos, se aceptaba como el número de otra persona. Ahora pide los 10 dígitos.
  - También: el texto de una dirección ya no la muestra (queda en el historial del admin aunque se borre), y una cantidad `NaN` pierde su renglón y no el ticket.
- **L14**, 2026-12-14: los commits locales de M17 (51cd1f76), M18 (272ce593), M19 (a5f3b2de) y M20 (8a2075b4) se hicieron antes de esa revisión: se rehacen desde bf1829ed con las correcciones y se mueven sus etiquetas locales. Nada se ha subido. M21 no tiene commit: la revisión del hook (GGA) la rechazó porque la comanda lleva una hoja de estilos escrita a mano y AGENTS.md pide Tailwind v4 en las pantallas nuevas del panel. Pasa a Tailwind, con entrada propia en `backend/assets/` y los tokens compartidos, y se compila en el mismo build de Docker que la gráfica de M19.
- **L15**, 2026-12-14, Eduardo (dictado; donde el dictado puso «ChatGPT» él aclaró «Chart.js»):
  - «el resultado que espera la práctica, que espera que demos en la práctica, lo logremos, pero utilizando todas estas tecnologías y gráficos más avanzados, más modernos, dándole ese plus»; «a crear un dashboard más interactivo, más moderno».
  - «Estamos desarrollando, no corras»; «una vez me vinieras y me dijeras a mí, esto es lo que vamos a hacer»; «ni siquiera me has mostrado la web para ver los cambios».
  - «mejorando todas estas pues se tomarían como las mejoras de un solo, de una nueva funcionalidad».
  - M20: «También registro por la web, ¿no?». M21: «Para cerrar corte del día, ¿no?».
  - Decidido: M19 no usa Chart.js. Se conserva lo que la práctica enseña (vista con `get()`, Ajax, URL, plantilla, devtools) y la gráfica va en tarjetas interactivas de React y Motion, con referencias de 21st.dev, Motion Sites y Horizon X. El enunciado nombra Chart.js y `<canvas>`: el README explica el cambio punto por punto.
  - Decidido: nada se entrega ni se sube hasta que Eduardo vea la web.
  - Por decidir con él: qué tarjetas de 21st.dev sirven de modelo, qué datos pide el registro de la web y si el corte de caja entra en M21.
- **L16**, 2026-12-15, Eduardo con Codex (solo diseño, sin código; Engram #3896, #3898, #3900 y #3905):
  - «más bien se adecúe la arquitectura a nuestra operación física». La venta del mostrador nunca espera a un registro ni a una afiliación. Falta hablar con la dueña sobre cuándo ofrecer el registro.
  - M19: referencias Fernly (21st.dev) y Grid Chart Split (Jitter): barras gruesas, medias lunas, mosaico por participación, 7 o 30 días, kilos o pesos.
  - M20: una persona, una cuenta. Perfiles cliente, verificado, trabajador y administración. «el dashboard así como puede dar verificaciones a perfiles, pueda dar el título de trabajador a los perfiles». Alta web: nombre, correo o teléfono o ambos, contraseña y confirmación.
  - M21: el corte de caja entra y es solo de la administración. Pantalla del trabajador para teléfono: «desde su teléfono puedan, te digo, pasar etapas aplicando un botón». Fila «equilibrado» entre niveles.
  - Asistencia por QR que cambia, con la hora del servidor: en diseño, sin enunciado que la pida. Incentivos: simulador, sin pagos reales.
  - Por decidir: si venta es lo pedido o lo entregado; si los descuentos se suman o se aplica el mejor con un margen mínimo; los puntos de quien no se registra; corte por día o por turno; devolución a quien pagó en efectivo; qué pantalla muestra el QR.
- **L17**, 2026-12-15: el diseño de L16 comparado con el código, para el segundo video. Fallas funcionales, ninguna corregida todavía:
  - M17: `CartItem` no guarda el precio por kilo (`cart/models.py:53`); solo la venta del mostrador deja ticket; no se guarda quién preparó.
  - M18: el único filtro es la fecha (`order_manager/admin.py:14`).
  - M19: un corte sin ventas no aparece, las devoluciones no se restan al corte y cuenta todo pedido no cancelado, aunque siga pendiente (`ventas/views/grafica.py`, `sales_by_cut`).
  - M20: `profiles.role` solo admite `customer` y `admin` (`supabase/migrations/202604100001_initial_schema.sql:19`).
  - M21: la comanda imprime el nombre y el total (`ventas/templates/ventas/comanda/comanda.html`); la forma de pago es opcional (`ventas/forms.py:88`), así que la caja no cuadraría; los pedidos no tienen hora prometida (`panel/views_secciones.py:107`); las devoluciones solo regresan a la tarjeta (`ventas/payments/refund.py:1`).
- **L18**, 2026-12-15: segundo video listo en el cuaderno de NotebookLM: «Arquitectura: Carnicería», 10:19, una sola fuente. Revisadas 14 láminas contra el guion, sin datos falsos; la narración no se revisó. Las láminas no marcan qué está «en diseño»: el dibujo de la M19, los perfiles, la pantalla del trabajador, la caja y el QR no existen todavía.
- **L19**, 2026-12-15, Eduardo después de ver el segundo video (texto completo en Engram, `carni-mvp/comentarios-video-m17-m21`). Corrige L16 donde no coincidan:
  - D1, M18: el historial se filtra también por cliente, y solo lo ve la administración («el administrador, mucho ojo, también respetando las normas legales»). Se suma a corte, canal, forma de pago, quién atendió y estado.
  - D2: la clienta ve «su propio historial, no de nadie más» y repite un pedido o varios. Sin pedidos programados («no, eso de los programados no […] olvídalo»).
  - D3: en la web la identifica su cuenta; en mostrador, WhatsApp y llamada, su número («basta con el puro número»). Si el número es de una cuenta, los puntos se abonan a esa cuenta.
  - D4: canales WhatsApp y llamada, con una contestadora de IA de voz cálida. Por ahora se simulan dentro del sistema, sin integraciones («con que hagamos una virtualización de todo eso»). Se paga antes de confirmar, con liga de pago por WhatsApp o SMS.
  - D5: riesgos que pide cubrir: línea saturada a propósito, pedidos falsos, tarjetas sin fondos y contracargos después de recibir.
  - D6, M20: los perfiles se asignan desde el panel y el cambio queda en Supabase, con doble verificación y app de autenticador.
  - D7, descuentos, corrige el ejemplo del 38 %: «No son 3 descuentos. No. Es un nivel que le va a dar acceso a tales descuentos, a tales ofertas». Compra normal: descuento por nivel con compra mínima (ejemplo: 5 % y 7 % desde $1,000; 10 % desde $20,000). Paquete u oferta de temporada: trae su propio descuento por nivel (ejemplo: 10, 15 y 20 %) y no se suma al del nivel. Topes por usuario que fija la dueña con asesoría contable.
  - D8: trabajador no da descuento; la etiqueta solo abre su entorno de trabajo. Verificado es el único con condiciones mayores (ejemplo: 15 % desde $10,000), controladas por la administración.
  - D9: venta de invitado: quien cobra la registra con su número de trabajador y los puntos van a «un track score interno», separado del de cliente. Perfiles de trabajo: carnicero, caja y reparto. Bonos con asesoría legal y contable.
  - D10, M21: en el mostrador se paga con efectivo o con tarjeta en la terminal. Stripe no se usa ahí.
  - D11: evitar la doble captura en caja y que un canal venda lo que otro ya vendió. Pide cuatro opciones: dos con el sistema que ya tiene la dueña y dos sin él, y que la caja y los canales cuadren al cierre.
  - D12: «adaptar el sistema entorno del trabajo, no adaptar el entorno de trabajo al sistema». Falta presentarle el proyecto a la dueña: alcance, costos, infraestructura y asesoría.
- **L20**, 2026-12-15: L19 pasó por abogado del diablo, dos investigadores y arquitecto. Archivos en `~/Movies/carni-m17/bloque-django/analisis-2026-12-15/`. Todo queda en diseño y sin aprobar por Eduardo. Lo que cambia:
  - Puntos: basta el número para guardarlos; ver historial o usar un beneficio pide sesión o código.
  - Puntaje interno: venta con número confirmado, 2 puntos por $100; de invitado, 1. Así registrar siempre conviene más. Ticket de invitado reclamable en 7 días (ejemplo).
  - Descuentos: un solo descuento por renglón; el paquete no cuenta para el mínimo; tolerancia de báscula; nunca bajo costo más margen mínimo.
  - Roles: cada cambio pide el código del autenticador en ese momento y lo comprueba Supabase (aal2). La dueña registra dos autenticadores, porque Supabase no da códigos de respaldo a los usuarios de la tienda.
  - Caja: opción 3 (dos sistemas y charola en línea) primero; 2 si exporta; 1 si tiene API; 4 si la dueña quiere cambiar de caja.
  - Choque encontrado: `order_max_mxn` es 20000 por defecto (`supabase/migrations/20261126000002_pagos_y_entrega.sql:78`) y el nivel 3 de ejemplo empieza en $20,000.
  - Sin confirmar en fuente oficial: tarifa de WhatsApp en México, precio por minuto de una contestadora, API de SICAR y eleventa.
  - Guion del video: `10-fuente-video-continuacion.txt`; enfoque: `11-enfoque-video-continuacion.txt`.
  - Hueco comprobado: `profiles_admin_update_all` (`supabase/migrations/202604100002_rls_policies.sql:48`) deja cambiar roles con una sesión de solo contraseña; nada en el SQL ni en Django menciona aal2. El disparador deja pasar todo si `auth.uid()` es nulo, así que el cambio debe viajar con la sesión de la administradora.
  - Los códigos (número de la clienta y autenticador) llevan límite de intentos.
  - Las cuatro opciones de caja son adaptadores de una sola entrada, «venta de mostrador»: pasar de la 3 a la 2 o la 1 no toca puntos, niveles ni corte.
- **L21**, 2026-12-16: video de continuación generado, «Carnicería: Parte 2», 10:39, en el mismo cuaderno de NotebookLM. Una sola generación, con `10-fuente-video-continuacion.txt` (2,953 palabras) como única fuente. Antes de generar se agregaron tres puntos de Eduardo que faltaban en el guion: la oferta extra del mes con 1 o 2 puntos más, el tope de descuento por tipo de cliente y el bono para el número uno de la semana.
  - Revisado: 58 cuadros del video contra el guion. Coinciden los niveles (5, 7, 10 y 15 %), los puntos del trabajador (1 y 2), las cuatro opciones de caja y los 20 kg de arrachera.
  - Fallas en láminas: «Paquetes: Descuento fijo», cuando la regla es 10, 15 o 20 % según el nivel; opción 4 «Exige red», cuando la contra es que cambia el trabajo de la tienda y debe cobrar sin internet; «en diseño» solo aparece en dos portadas.
  - Sin lámina propia: turno y corte de caja (M21), idea de prueba de los tres puntajes, computadora local o nube, preguntas para la contadora y el abogado.
  - Sin revisar: la narración. El video no trae subtítulos y no se escuchó.
- **L22**, 2026-12-16, Eduardo rechaza «Carnicería: Parte 2» en el primer minuto: «Yo nunca te dije que identificaríamos a los usuarios por nombre, no. Te dije por teléfono. Ahora, ¿para qué se le va a pedir el nombre y el teléfono en caso de que a la persona no tenga una cuenta previamente realizada y quiera recibir la invitación? Son 2 cosas muy diferentes, Claudia. […] Vuelve a revisar lo que te envié. Vuelve a analizarlo y recrea el video de nuevo. Ese ni siquiera lo voy a ver.» Corrige L19 a L21 donde no coincidan:
  - El teléfono identifica al cliente en la web, WhatsApp, llamada y mostrador. Nunca se busca por nombre.
  - Nombre y teléfono juntos se piden solo a quien no tiene cuenta y quiere la invitación. Quien no quiere registrarse queda como venta de invitado.
  - Sin código para la clienta en el mostrador: basta su número (corrige L20). Son cuatro perfiles: común, trabajador, verificado y administrador. El bono sale de una parte del ahorro en puntos, como él propuso, no de un fondo fijo.
  - Guion nuevo: `12-fuente-video-continuacion-v2.txt`; enfoque: `13-enfoque-video-continuacion-v2.txt`. Un revisor que no lo escribió lo comparó con el texto original: cuatro líneas lo contradecían y faltaban ideas suyas; corregidas antes de generar. El guion 10 y su video quedan descartados. El video no se borró: lo elimina él.
- **L23**, 2026-12-16: dos videos generados en el mismo cuaderno. El primero (7:13, también titulado «Arquitectura: Carnicería», fuente 12) se descartó antes de entregarlo: no tenía lámina del filtro por cliente y las cuatro opciones de caja eran puro dibujo. El entregado es «Un teléfono, una cuenta II», 9:35, con `14-fuente-video-continuacion-v3.txt` (2,242 palabras, doce partes con tablas) como única fuente y `15-enfoque-video-continuacion-v3.txt`. Se generó con «Revisa las notas del productor» activado y correcciones a nueve partes antes de continuar.
  - Revisado: 51 cuadros contra la fuente. Coinciden los tres casos del mostrador (solo teléfono; nombre y teléfono para la invitación; venta de invitado), los cinco pasos de WhatsApp y llamada, los cuatro perfiles, niveles y paquetes con la fila de verificado, las cuatro opciones con su contra, el corte (8,400 contra 5,150 más 3,200, faltan 50; canales 2,600) y las tres etapas de prueba.
  - Láminas débiles: 2:34 (filtro por cliente) y 8:45 (las siete preguntas) son dibujos sin texto; en 6:10 un «2x» queda junto a la cuenta de la clienta, cuando esos dos puntos son del trabajador y son propuesta; la tabla de niveles no muestra los mínimos de compra; la de riesgos omite el dinero que llega y aún no se puede usar; ninguna portada dice «en diseño».
  - Sin revisar: la narración. El video no trae subtítulos y no se escuchó.
- **L24**, 2026-12-16, 19:02, Eduardo responde al video «Un teléfono, una cuenta II». Textual completo: `~/Movies/carni-m17/bloque-django/16-comentarios-eduardo-2026-12-16.md` y Engram #3927. Lo que decide:
  - **Confirmado**: los descuentos nunca se suman; los puntos de una venta sin cuenta son puntaje interno del trabajador («de otro tracker»); el teléfono se pide solo en el mostrador y al final de la compra; en WhatsApp no se pide, se toma el número que escribió; el corte es por turno.
  - **Turnos**: «configurable desde el dashboard, que mi hermana pueda configurar el turno de una u otras 2 personas».
  - **Confirmación del número, como en el Oxxo**: el trabajador repite el número, da Enter, aparece un aviso para volver a confirmarlo, da Enter otra vez y se envían los puntos.
  - **Apodo y foto de perfil**: idea suya («ya es un capricho»); pide que se la cuestionemos. Los puntos, «obligatoriamente por teléfono».
  - **Inventario**: rechaza apartar producto para la tienda y para la web. «Basta con registrar solamente una sola vez en un solo inventario y que de ese mismo inventario se maneje todo.» Falta la propuesta para trabajar con el sistema de caja de su hermana, investigando qué usan las carnicerías de San Luis o cuál es el estándar.
  - **Afiliados**: pide un ejemplo de prueba y una propuesta investigada, legal y contable, con referencias como Carnívoros y Grill House; autoriza crear agentes y skills.
  - **Entrega**: un video con la propuesta final completa, de la M17 a la M21.
  - **Aparte**: un chat nuevo en el Escritorio para el stack local (sesión `stack-local`). Recuerda que BuildAds y SaleAds siguen después; su página «Próximamente» existe (`/panel/buildads/`, `/panel/productads/`), pero quedó fuera del menú en la ronda 2.
- **L25**, 2026-12-16, investigación y guion de la propuesta final. Archivos en `~/Movies/carni-m17/bloque-django/`: `investigacion-2026-12-16/` (A cajas, B afiliados, C ley y contabilidad, D prueba con números), `17-fuente-propuesta-final.txt`, `18-enfoque-propuesta-final.txt` y `19-notas-productor-propuesta-final.txt`.
  - **Cajas**: no se encontró ninguna carnicería de San Luis Potosí que publique su sistema. Solo Loyverse y Odoo tienen una API de ventas confirmada. eleventa guarda en `PDVDATA.fdb` y sus términos no permiten extraer la información; MyBusiness POS usa SQL Server y Aspel CAJA, Firebird. La etiqueta de la báscula es configurable: hay que leer una real.
  - **Propuesta, 2 y 2, con un solo inventario y sin apartar carne**: con su sistema, 1) puente automático que lee cada venta, 2) archivo de ventas por turno; sin él, 3) Carni es la caja y escanea la etiqueta, 4) pesar lo que queda en cada cambio de turno. Recomendación: la 1, y empezar con la 4 mientras se averigua qué programa usa.
  - **Falla encontrada en el código**: `create_order_staff` crea la venta del mostrador en `pending` y la existencia baja hasta `set_order_status(..., 'confirmed')`; el pago web nace `confirmed` y la baja al momento. En la M17, cobrar debe confirmar. Engram #3931.
  - **Afiliados**: el simulador (`~/agentic-global/shared/skills/programa-de-afiliados/assets/`, 15 pruebas) muestra que en el ejemplo un nivel 3 con una compra de 1,200 pesos recibe 0 % y un nivel 2 recibe 7 %. Propuesta: cada nivel conserva las ofertas anteriores, nivel 3 desde 2,500 pesos, tope de 250 al mes por cliente (1,500 el verificado) y ganancia mínima de 12 de cada 100. Regresa 1.8 %; sin tope, 4.2 %. La ganancia de 25 % es un supuesto.
  - **Apodo**: sí, opcional y con dibujos de la tienda; nunca da puntos. Foto propia, después.
  - Lector externo: 1 problema grave y 8 medios, corregidos antes de generar.
  - Todo lo marcado como propuesta espera su sí. Nada de esto está construido.
- **L26**, 2026-12-16 20:00, video entregado. «Propuesta final: M17 a M21», 10:20, en el cuaderno Tienda Web Carnicería PWA. Se revisaron las láminas de las catorce partes contra `17-fuente-propuesta-final.txt`; la narración no se pudo oír y el reproductor no trae subtítulos.
  - Coinciden con el guion las tablas de las partes 1 a 5, 7 a 12 y 14.
  - Errores de las láminas: la opción 4 de la caja sale con dibujos y la etiqueta en inglés «recommendation permanent» (la recomendación es la 1; la 4 es para empezar); Aspel CAJA dice 234 y cuesta 247 al mes más IVA; lo que se agrega en M20 y M21 sale en dibujos; BuildAds y SaleAds no aparecen en ninguna lámina.
  - Comprobado en páginas oficiales: precios de eleventa y SICAR, términos de eleventa, tope de Costco, 20 % de Grill House, y artículos de LFPC, LFPDPPP, LIVA y Juegos y Sorteos.
  - Espera tres respuestas de Eduardo (puntos al pagar o al entregar, pantalla del código QR de asistencia, puntaje de los pedidos de WhatsApp), seis de la dueña y el sí para construir.
- **L27**, 2026-12-17, Eduardo responde a la propuesta con cambios. Textual completo: `~/Movies/carni-m17/bloque-django/20-comentarios-eduardo-2026-12-17.md`. Todavía no dice que sí a construir.
  - Niveles, textual: «Para el 1, 1,000 pesos. Para el 2, más de 5,000 pesos. Y hablo de gastos semanales… un consumo total al mes de 10,000 pesos.» «ya tiene 1,000 personas. Pues eso le da acceso al nivel 2. Ya tiene 2,000, 3,000, 5,000 personas. Le da acceso al nivel 3.»
  - Revisión con cuentas: así nadie se queda en el nivel 2 (5,000 por semana son 21,667 al mes y el 3 pide 10,000 al mes). Propuesta, a la espera de su sí: los mismos tres números, todos por mes (1,000, 5,000 y 10,000), con invitados que compran 300 pesos o más en el mes (1, 5 y 10), ahorro de hasta 50, 280 y 600 pesos al mes (el descuento aplica a los primeros 1,000, 4,000 y 6,000), y sus 1,000 personas como seguidores de un embajador verificado. Reemplaza los montos de la regla de L24 si la acepta.
  - Pide además: PDF de presentación para su hermana con todo el sistema, BuildAds y ProductAds, presupuestos de trabajo, IA y equipo; un formulario para ella; y un discurso. Todo vive en `~/Movies/carni-m17/propuesta-hermana/` (`ESTADO.md`, `propuesta.md`, `pdf/`, `formulario/`, `investigacion/`). No hay código de producto en este paso.
  - Meta que anota: pasar de datos de prueba a datos reales e integraciones, terminar el curso y entrar al programa de empleabilidad con la web desplegada.
- **L28**, 2026-12-17, tarde: Eduardo manda siete fotos de la tienda y pide cambios. Textual completo: `~/Movies/carni-m17/bloque-django/21-comentarios-eduardo-2026-12-17-tarde.md`.
  - Encargos con día y hora: el cliente los programa y paga en la web; el panel tiene una pizarra de encargos junto al kanban, con aviso por cada uno y resumen diario del asistente; el día que toca pasa solo al kanban y el administrador puede cambiar la fecha o pasarlo a mano. Anticipos fuera: «ese tema no lo vamos a contar acá».
  - Productos, existencias y precios se cambian desde la vista de inventario del panel, nunca por código.
  - Un pedido repetido usa el precio de hoy y muestra la subida contra el anterior.
  - Pendiente, sin empezar: cargar los precios de los cuatro letreros a la base (54 renglones en `~/Movies/carni-m17/propuesta-hermana/precios-pared-2026-12-17.csv`).
  - Formulario versión 2 con 35 preguntas en `~/Movies/carni-m17/propuesta-hermana/FORMULARIO-PREGUNTAS.md`. Debe guardar las respuestas y Eduardo debe verlas; el mensaje lo escribe él. Nextep es la marca del cajón y de la impresora, no del programa de caja.
  - El PDF de la propuesta quedó en pausa: Eduardo detuvo al agente que lo armaba.
- **L29**, 2026-12-18, Eduardo elige Google Forms para las preguntas de la dueña. Textual: «Sí, utilizamos Google Forms, pero tienes conectores y tienes todo para hacerlo. Si ocupas que te conecte a algún plugin o algo de... Pero si lo puedes hacer de manera autónoma, pues avéntatelo, ¿no?»
  - Formulario creado en su cuenta de Google y abierto a quien tenga el enlace: contestar en https://forms.gle/DHxpHSVtj6mfJm968; respuestas en https://docs.google.com/forms/d/1Th0qRNc4fnr8KAmt-3vmRYueHtPYTvmhbR5v1_WajOQ/edit#responses.
  - 36 preguntas en 8 partes (L28 decía 35: se agregó una en la última revisión). No pide cuenta ni correo, ninguna es obligatoria y la 35 acepta hasta 3.
  - La pregunta 34 son nueve escalas del 0 al 5: la cuadrícula escondía el 4 y el 5 en un celular de 390 px.
  - Comprobado sin sesión: abre con código 200, los 56 elementos coinciden con la lista aprobada, las 8 partes avanzan. Sin probar: enviar una respuesta y abrirlo desde un WhatsApp real.
  - Google Forms es solo para este cuestionario. El mensaje de WhatsApp lo escribe y lo manda Eduardo.
- **Siguiente**:
  1. Con su sí: M17. Forma de pago obligatoria, cobrar confirma el pedido y baja la existencia (L25), la entrada del puente, y BuildAds y SaleAds de vuelta en el menú del panel. Nada se construye antes de su sí.
  2. M19: `VentasPorCorteView`, su JSON, la tabla y las pruebas se quedan. Se reemplaza `src/entry/grafica-ventas.ts`, que importa `chart.js`, por una isla de React con Motion al estilo de Fernly y Grid Chart Split; su entrada está en `vite.django.config.js`.
  3. M20: unir la invitación del mostrador con la cuenta de la web. M21: comanda a Tailwind v4 (`backend/assets/comanda.css`) y la hoja del corte de caja con la misma base.
  4. Mostrarle la web en la vista previa, en computadora y celular.
  5. Con su visto bueno: README, los cinco commits rehechos desde bf1829ed con las correcciones de L13, etiquetas locales, y push con su OK.
- **L30** (2026-12-18) Eduardo, textual: «una cosa en el formulario tambien hay preguntas para que mi hermana pueda ayudarnos con el plan de afiliados […] -¿que porcentaje de descuentos estarias preparada para implementar para los usuarios de nivel 1, 2 o 3 ? […] preguntas para desarrollar el esquema de trabajadores […] no estaria mal que me dieras las preguntas para verlas». El formulario publicado solo toca afiliados en la 23, 24 y 27, y equipo en la 28, 29 y 30. Propuse 15 preguntas nuevas (A1 a A8, T1 a T6, P1) y quitar la 27: quedarían 50. Esperan su sí; textos en `FORMULARIO-PREGUNTAS.md`. El formulario no cambió.
- **L31** (2026-12-18) Eduardo: «Sí, cárgalos». 55 precios de los letreros en `supabase/seed.sql`: 21 productos cambian de precio (Chistorra y Chorizo Argentino pasan a paquete) y 34 son nuevos, al final para no mover ids. Total 87. Rojo: 59 fallas en `backend/inventory/test_wall_prices.py`; verde: 6. Suite: 2382 OK; `fotos-unicas` 13 de 13. Visto en la tienda en computadora y celular. Sin correr: Jest y pgTAP (Docker apagado) y la semilla en un Postgres real (el local no arranca, falta icu 73). Nuevos con existencia 0; 33 sin foto (lista en `PENDIENTES.md`). Pendiente: Tocino trae 180 y 150 por kilo, se cargó 180; el chat compilado aún dice los precios viejos hasta recompilar Vite; editar precio y existencia desde el panel espera su sí.
- **L32** (2026-12-18) Eduardo corrige las preguntas; textual en `~/Movies/carni-m17/bloque-django/22-comentarios-eduardo-2026-12-18-preguntas.md`. Niveles por semana: 1 es el de inicio, 2 son 5,000 o unas 50 personas, 3 son 10,000. El invitado suma al track score. Descuentos y cancelaciones solo desde el perfil de administrador. Versión 3 del formulario: 50 preguntas, sin «nada» ni «no sé», con opción abierta y contexto. El publicado sigue en la versión 2 hasta su sí.
- **L33** (2026-12-18) Eduardo recorta el formulario a 20 preguntas de contexto y confirma que el track score suma pesos: lo que compra el cliente más lo que compran sus invitados. Textual en `~/Movies/carni-m17/bloque-django/23-comentarios-eduardo-2026-12-18-veinte-preguntas.md`. Versión 4 escrita; él la revisa antes de actualizar el Google Forms.
- **L34** (2026-12-18) Eduardo corrige las 20 preguntas y da el sí para cargarlas; textual en `~/Movies/carni-m17/bloque-django/24-comentarios-eduardo-2026-12-18-formulario-final.md`. Los trabajadores también son embajadores: les cuentan las compras de sus invitados y los puntos que un cliente no quiera. Versión 5 en vivo en el mismo enlace: 24 preguntas, 34 de 34 elementos iguales a `formulario/preguntas.json`, sin sesión y a 390 px.
- **L35** (2026-12-18) Eduardo cambia el proceso de revisión; textual en `~/Movies/carni-m17/bloque-django/25-eduardo-2026-12-18-reglas-agentes-y-abogado.md`. Una pasada del abogado del diablo sobre lo terminado y después corrige el agente principal, sin arquitecto aparte. Las 24 preguntas ya pasaron por ahí: versión 6 escrita, en vivo sigue la 5 hasta su sí. Las reglas compartidas se proponen en otra sesión (Engram #3974) y esperan su sí, una por una.
- **L36** (2026-12-19) Eduardo: «ya quedo el formulario de google forms pasamelo !!! si no dejalo listo». Versión 6 en vivo en el mismo enlace: 40 de 40 elementos iguales a `formulario/preguntas.json`, leída sin sesión; 5 partes vistas a 390 px. Falta que conteste la dueña.
- **L37** (2026-12-21) Eduardo: «ponte a chambear claudia mientras con codex arreglo un par de cosas tu ponte a chambear actualizando el git y el github guardando cambios todooo revisalo dime si ya estamos avanzados y podremos hacer las entregas del lms de la m17 a la m21 toma en cuenta el proyecto aactual y dime si estamso ready cual ya esta cual falta y que le falta todo dimelo revisa todo !»
  - M17 a M20 rehechos sobre bf1829ed con las correcciones de L13 dentro de cada uno: M17 91970e8c, M18 c49c2db1, M19 a650551c, M20 f0d78ad9. El texto de la dirección y su prueba pasaron a M18, donde nace su admin. Suite completa en cada uno: 2197, 2224, 2280 y 2333 OK. Etiquetas locales movidas.
  - M21 con commit c950856a y etiqueta local `ebac-m21`. GGA la aprobó y anota que la hoja de la comanda sigue en CSS propio, no en Tailwind.
  - Precios de los letreros en 6a19e9be. `js/modules/chatbot.js` queda fuera: GGA lo rechaza porque escribe en `chat_messages` sin sesión (`chat_messages_insert_anon`, de la práctica M44). Su texto nuevo sigue solo en disco.
  - GGA no arrancaba: el bash 3.2 de macOS no carga `source <(…)`. Con `/opt/homebrew/bin` primero en el PATH sí lee `.gga`. GGA pidió corregir dos docstrings que ya no eran ciertos (`mostrador.py`, `address/models.py`): corregidos.
  - Suite del árbol completo 2382 OK; ruff limpio; gitleaks sin fugas en los 7 commits y en los 2 de `pruebas`. Sin correr: Jest, pgTAP y el build de Vite, porque Docker está apagado.
  - Push: `practicas-ebac` bf1829ed..3497cc5f y `pruebas` 43879824..6c1eec56; el remoto quedó igual al local. Las etiquetas siguen locales hasta cada envío.
- **L38** (2026-12-21) A la pregunta «¿La M19 la entregamos con Chart.js, como pide el enunciado, o con la versión en React que habías decidido?», Eduardo eligió el botón «React version». Confirma L15: la M19 no usa Chart.js.
  - Se quedan la vista con `get()` y Ajax, la URL y la plantilla con su tabla.
  - Cambia solo el dibujo: en lugar de Chart.js sobre `<canvas>`, una isla de React con Motion que hace el mismo GET.
  - Hoy `src/entry/grafica-ventas.ts:15` importa `chart.js`, pero `package.json` no lo trae.
  - Siguiente paso: explicarle el plan y construir cuando dé el sí (`propuestas-antes-de-construir`).
- **L39** (2026-12-21) Eduardo: «pues ibas a tener unas cards stats y mas todo esto no basta pues agrega lo de react entrega las mejoras !!! prioriza esto ya habiamos habalado de cuales como las ibamos a adaptar solo ponte a chambera haz tu parte claro»
  - T3 va primero. La M19 lleva tarjetas de estadísticas y un ranking interactivo, en React y Motion, según L15 y la escena 4 del guion.
  - Los totales los calcula el servidor. Las tarjetas, la tabla y la suma de los pedidos deben dar lo mismo.
  - La hace un escritor delegado, carni-frontend-specialist con Sonnet. Motivo: el contexto del orquestador ya pasó de los 150k (get_usage marcó 273k).
  - Al lanzarlo, la ventana de 5 horas iba en 44 %.
- **L40** (2026-12-21) T3 tiene su commit, b51f570d `feat(sales): turn the sales chart into interactive React cards`. GGA lo aprobó. No está subido ni etiquetado.
  - Qué hace: tarjetas de estadísticas con minigráficas y un ranking que cambia por medida, orden y periodo (`?dias=30`), con la participación de cada corte. El servidor calcula `totales`, `serie`, `participacion` e `id`. Ya no quedan ni Chart.js ni el `<canvas>`.
  - Pruebas:
    - Django completo: 2411 OK; antes eran 2382.
    - `ventas.tests.test_grafica`: 85, y el orquestador las volvió a correr.
    - Jest en Docker: 40 suites con 441 pruebas.
    - ruff: limpio.
    - `tsc`: 5 errores que ya existían, todos en `src/acceso/__tests__/medidor-clave.test.tsx`.
  - Solo se compiló la isla: `grafica-BmkmgQAP.js`, su entrada en el manifiesto y el chunk compartido que importa, que sí existe. Una compilación completa reescribía 13 archivos ajenos, porque los paquetes de la tienda ya iban atrasados respecto al código.
  - Falta:
    - `@source "../../src/ventas";` ya está en `backend/assets/panel.css`, sin commit. Mientras Eduardo no corra `backend/scripts/build_panel_css.sh`, que usa la red, 17 clases de la isla no tienen regla.
    - Después: el commit del CSS, mover `ebac-m19`, correr `gentle-ai review assess` (RDD está sin configurar, así que cuenta como encendido) y que Eduardo vea la página en Brave.
    - Para la vista previa: el chip elegido y la barra líder van en rojo lleno, que AGENTS.md reserva para «Pagar» en la ficha.
  - Pausa por la regla del 90: la ventana de 5 horas marcó 90 % y se reinicia a las 13:00Z. El espejo en Engram queda pendiente hasta entonces.
- **L41** (2026-12-22) Eduardo: «hey encargate de todo tu corre comando trabaja de amnera autonoma y segura !!1». Con eso el orquestador corre también los comandos con red.
  - Falla encontrada antes de compilar: `build_panel_css.sh` copiaba solo `backend/` al contenedor, así que `../../src/ventas` quedaba fuera de la copia y Tailwind no avisa cuando falta una fuente. Ahora copia también `src/`, junto a `backend/`.
  - ROJO: `test_styles` falló en `GraficaVentas.tsx`, `Opciones.tsx` y `TarjetaCorte.tsx`, que usaban clases sin regla. VERDE: 112 pruebas de estilos, gráfica y compilación de Vite.
  - El script detectó que `tokens.css` iba atrasado respecto a `pruebas`. Se sincronizó en un commit aparte, 6a0d89ab: tres colores decorativos nuevos y ningún valor cambiado. `tienda.css` perdió 56 clases de plantillas borradas en 70ee87f0; el carrito y la página de privacidad calculan los mismos estilos con la hoja vieja y con la nueva, en 1440 y 390 px.
  - Suite de Django completa, en tres partes: 1020 + 701 + 692 = 2413 OK. ruff limpio.
  - En un Brave sin ventana, con la vista previa local:
    - 9 tarjetas y 3 minigráficas; la barra líder en rojo y las demás en arena.
    - Medida, orden y periodo cambian el ranking; el porcentaje aparece al pasar el mouse.
    - Con el teclado, el anillo de foco se ve en los botones y en las tarjetas.
    - Sin desborde horizontal en 390 y 768 px, y sin errores en la consola.
  - El rojo lleno del botón elegido es el patrón que ya usa `inventory/product_form.html` en el panel; por eso se queda.
- **L42** (2026-12-22) Eduardo pidió paquetes configurables desde el administrador, a partir de diez imágenes de su hermana. Es trabajo de producto y lleva su propio documento: `odd/tasks/paquetes-desde-el-administrador.md`.
- **L43** (2026-12-22) Eduardo, al ver la M19: «las stats son una basura !!! para todos los recursos ni los cards stats de 21st dev ni las demas referencias no hay nada de todo lo que te envie». Tiene razón: Fernly y Grid Chart Split ya estaban acordadas (L15) y la página se construyó sin abrirlas.
  - Rehecha con las capturas enfrente. De Fernly: la primera tarjeta llena, las barras gruesas, la media luna. De Grid Chart Split: el mosaico por participación. Las mismas piezas van en «Ventas por corte» y, resumidas, en el Inicio del panel.
  - Servidor: `sales_by_cut` agrega el periodo anterior, el cambio, los canales y la foto, la página y la unidad de cada corte. Siguen siendo dos consultas.
  - Mientras llegan los datos se ve la forma del tablero; si el script no carga, a los tres segundos queda la versión del servidor.
  - Los colores del tablero son tokens en `backend/assets/panel.css`; una prueba mide su contraste en la hoja compilada.
  - Pruebas: Django 2561 OK en tres partes, Jest 524 (140 en `src/ventas`), ruff limpio, `tsc` con los mismos 5 errores de antes. GGA aprobó los tres grupos.
  - En Brave sin ventana: 0 px de desborde en 1440, 1024, 768, 390 y 320; consola sin errores; teclado, movimiento reducido, periodo vacío, error y página sin script.
  - Al revisar el kit salió una falla del celular: con 30 días cada barra mide 9 px y el detalle del día se perdía al deslizar o levantar el dedo; con el ratón no se quitaba con Escape. ROJO: 5 pruebas; VERDE: 140. Comprobado en Brave con toques simulados.
  - Con el procesador seis veces más lento, las 30 barras se mueven a unos 50 cuadros por segundo.
  - Sin comprobar: un teléfono real y ventas reales de Supabase.
  - Nada tiene commit todavía: primero lo ve Eduardo. Al confirmarlo, `ebac-m19` pasa al commit nuevo, porque la M19 no se ha entregado y la etiqueta nunca salió de esta computadora.
- **L44** (2026-12-22) Eduardo, al ver «Ventas»: «generaste la vista de ventas agregaste un par de cosas pero eso podria ir en la vista de inicio recuerda que aca sera donde podremos ver de una todoo lo que ocurre en la web con graficas visuales ahora revisa el resultado pruebalo y dile al abogado del diablo que llo impecciones ve que falta / oye eso si falta la vista de buildads y productsads aunque sea con una pagina de 404 o lo ideal una pagina de pagina en desarroollo».
  - El tablero vive ahora en el Inicio y «Ventas» salió del menú; su página sigue y se abre desde «Ver todos los cortes». El Inicio suma lo vendido hoy, los pedidos en curso, lo que necesita atención, las horas de compra, quién compra, cómo lo recibe y el inventario. Periodos: 7 días, 30 días y 8 semanas.
  - BuildAds y ProductAds están en el menú y abren «Página en desarrollo», con Don Carlos en imagen fija.
  - El abogado del diablo dio doce hallazgos. Los corregidos que cambian números: un pedido sin pagar ya no cuenta como venta, por pedidos el mosaico ya no suma más de 100 %, y una venta de mostrador sin confirmar se avisa, porque ningún total la cuenta.
  - Pruebas: Django 2576 OK en tres partes, Jest 168 en `src/ventas`, ruff y `panel.css --check` limpios, `tsc` sin errores nuevos. En Brave sin ventana: 0 px de desborde en 1440, 1024, 390 y 320, sin script, con falla de red y con carga lenta.
  - Falta antes del commit: que Eduardo lo vea, GGA y actualizar la sección M19 del README y `docs/entrega-lms-m19.txt`.
- **L45** (2026-12-23) Eduardo: «ahora ya estamos a nivel para las entregas del lms de la m17 a la m21». Revisión entrega por entrega, con ventas de verdad en la vista previa.
  - Dos piezas se habían perdido al rehacer «Nueva venta», solo en código sin commit: la venta no dejaba su ticket ni su orden (M17) y el registro de clientes (M20) se quedó sin botón. La prueba del recorrido no lo vio porque caminaba por los formularios viejos; ahora camina por las dos puertas.
  - Comprobado en Brave sin ventana: registro, venta, ticket, orden, admin, gráfica por Ajax y comanda. `makemigrations --check` sin cambios y `migrate` desde cero.
  - M17 y M18: listas. Sus PDF están en `docs/entregas/`, hechos con el código y las pantallas de su etiqueta (41 y 27 pruebas OK). Falta subir cada etiqueta al entregarla.
  - M19: espera que Eduardo vea el panel. Después: commit, README, mensaje (un enlace nombra `BarrasPorDia.tsx`, que ahora es `BarrasDeVentas.tsx`), mover su etiqueta y su PDF.
  - M20 y M21: cumplen el enunciado. Falta lo que él agregó, el registro por la web y el corte de caja, y su Word. La M21 no va al tutor y cierra con el cuestionario de la plataforma.
  - Sin correr: GGA, gitleaks, pgTAP, Jest completo y un teléfono de verdad.
- **L46** (2026-12-23) Eduardo, a la pregunta «¿Cierro la M19 con el panel como está?»: «okey la m19 pero te pedi hasta la m21 que paso con las demas si o no estamso ready para hacer la entrega de la m17 a la m21 ?¿». Queda aprobado cerrar la M19: commit, subida a `practicas-ebac`, mover `ebac-m19` y su PDF. Sigue también lo que falta de la M20 y la M21.
- **L47** (2026-12-23) M19 cerrada con el panel como está.
  - Commits 1d16ee97 a 17be5295. `ebac-m19` y `panel-nueve-vistas` apuntan al último: el Inicio usa la gráfica y la gráfica usa el marco del panel, así que por separado no corren.
  - GGA pasó los 24 bloques. Lo que encontró se corrigió con prueba primero: sin internet al cobrar, la caja se quedaba en «Cobrando…»; el ticket podía imprimir el cálculo de la pantalla y no lo cobrado; una tarjeta del tablero se podía mover dos veces; más de 40 zonas de envío se borraban sin avisar; un recordatorio podía quedar como enviado sin salir; el permiso para dar puntos llevaba el teléfono a la vista.
  - Salió el código que calculaba la lista de clientes, que ya no existe (`panel/clientes.py`, `panel/lealtad.py`).
  - Pruebas: Django 2,941 (también en una copia limpia de la etiqueta), Jest 723, ruff limpio, tsc sin errores nuevos. En Brave sin ventana: venta sin internet, cobro antes de la cotización y doble arrastre con conexión lenta.
  - Corrección a L15 y L45: el registro por la web ya existe en `/acceso/` (`backend/static/tienda/acceso.js`), también en `ebac-m20`. De su idea faltan el registro solo con teléfono y los perfiles verificado y trabajador. El corte de caja espera su decisión.
  - Sin correr: un teléfono de verdad. El CI de GitHub no corre en esta rama desde septiembre.
- **L48** (2026-12-24) Eduardo: «Bueno, prepárame los mensajes para entrega, con los links, con todo lo necesario. Ojo, ¿sí cumpliste con lo que nos pidió el maestro en la entrega pasada? Y bueno, entrégame los mensajes, por ejemplo, M17, el mensaje, M18, mensaje, M19, mensaje, M20, mensaje, M21, mensaje. Ya sabes cómo son los mensajes, ya hemos entregado. […] Haz todo de manera segura y controlada».
  - Las etiquetas `ebac-m16` a `ebac-m21` están en GitHub desde hoy, con su visto bueno.
  - Los cinco mensajes se reescribieron con la forma de los que él entregó de la M13 a la M16: saludo, qué hizo, enlaces, documento adjunto y despedida. Cada uno apunta a su etiqueta y a su sección del README. Los 33 enlaces responden 200 sin sesión.
  - Lo que pidió el maestro en la M16 se cumple: una etiqueta por entrega, y en cada README un apartado de funciones futuras por práctica.
  - Pruebas en una copia limpia de cada etiqueta, de la M17 a la M21: 41, 27, 123, 53 y 43 OK. Las 229 de la gráfica en Jest son del 2026-12-23; `src/` no ha cambiado desde entonces.
  - Encontrado: el README de `ebac-m20` y `ebac-m21` describe la M19 con la primera gráfica, la de Chart.js, cuya dependencia no está en `package.json`. Las etiquetas no se mueven; los mensajes de la M20 y la M21 dicen que la gráfica final está en `ebac-m19`.
- **L49** (2026-12-24) Eduardo: «ya los entregué revisa». Las cinco están en el LMS, en revisión del tutor y sin calificar, en el intento 1 de 3. Enviadas entre las 19:21 y las 19:27.
  - Comprobado en su Brave, solo leyendo: los cinco textos son idénticos a `docs/entrega-lms-m17.txt` a `docs/entrega-lms-m21.txt`; cada adjunto tiene el nombre y el tamaño en bytes de su archivo en `docs/entregas/`; los 33 enlaces quedaron completos en la página y responden 200 sin sesión.
  - Sin comprobar: el contenido del adjunto ya subido, porque el LMS niega su lectura directa (401). En la computadora de Eduardo solo hay una versión de cada documento.
  - Corrección a L45: la M21 sí le llegó al tutor, aunque su enunciado dice que no se envía. El quiz del módulo (21.8) ya aparece completo.
  - Sigue la calificación. En el curso, el siguiente módulo es el 22, Introducción a REST.
- **L50** (2026-12-26 y 27) Eduardo, sobre la falla de L49: «cobras y aún sigue, no se actualiza el estado. Ok. No, arréglalo de una, arregla eso» y «Déjalo refinado». Cobrar en el mostrador ya deja la venta pagada y baja la existencia al momento.
  - `services.register_staff_sale` crea y confirma en una sola transacción; la usan la caja y el formulario. Si la tienda no puede confirmar (se acabó la existencia, la base no responde), no se guarda nada y no sale ticket.
  - Un pedido de WhatsApp sigue «Por cobrar» hasta «Confirmar pago»: su botón dice «Guardar pedido», el papel dice «Por cobrar» y los avisos sirven para los dos canales.
  - Pruebas: primero en rojo (`'pending' != 'confirmed'`), luego Django 2,947 OK (1,376 de `ventas` y 1,571 de las demás), Jest 69 de la caja. En una copia de ejemplo se vendió una vez por cada canal: «Pagado» y «Por cobrar».
  - De paso: `test_productividad` fallaba al correr después de medianoche, porque su venta de hace una hora ya era de ayer. Ahora usa la hora del momento.
  - Las etiquetas de entrega no se mueven: el arreglo queda solo en la rama.
- **L51** (2026-12-27) Eduardo: «mete ahí agentes de ciberseguridad en el tema de cobranza. No vaya a ser que también se puedan hacer pagos sin crédito […] y que, bueno, hayan fallos ahí. Métele duro». Auditoría de solo lectura de todo el dinero y arreglo de lo encontrado, con la prueba primero.
  - Nadie se lleva un pedido de la web sin pagarlo. Nueve fallas; el detalle está en Engram #4261.
  - Tarjeta (`5be67d8c`): una devolución con la respuesta perdida queda en proceso en vez de fallida; las piezas de un corte por kilo ya se cobran sin error; un invitado no devuelve dinero ni mueve puntos; sin las dos claves de Stripe no se ofrece pagar.
  - Mostrador: cada ticket lleva su clave, así que cobrarlo dos veces es una sola venta; un pedido de WhatsApp suma puntos hasta que se confirma su pago, y cancelar los quita; un pedido con devolución en proceso no avanza; el formulario sin JavaScript también pide revisar el ticket; el teléfono que busca la caja viaja en el cuerpo de la petición y no en la dirección, donde quedaría en los registros.
  - Pruebas: Django 2,994 OK (1,423 de `ventas` y 1,571 de las demás), Jest 78 de la caja. En una copia nueva de ejemplo se vendió una vez por canal y quedaron dos claves.
  - Antes de publicar: aplicar `ventas/0004_charge_key_and_point_states` antes de reiniciar el panel, porque sin esa tabla no se puede cobrar; suscribir en Stripe los cinco avisos del contrato; no dejar llaves de prueba en la tienda publicada.
  - Pendiente: avisar en el panel de una devolución o disputa hecha desde la página de Stripe. Si el cliente ya gastó los puntos de una venta cancelada, la base no los deja quitar y solo queda en el registro.
- **L52** (2026-12-27) Eduardo: «pero esas versiones deben de predefinirse en un docker compose no !!?¿», «si lo vas a rreglar arreglalo bien !!!», «otra cosa que se debe de actualizar es el diagrama de como funciona Carni-mvp» y «probarlo haciendo pruebas de una creación de cuenta, de haciendo un cobro, un pago y esto».
  - Docker (`aa4c7501`): `docker compose up` prende la tienda, el panel y el admin con datos de ejemplo y sin llaves; el servicio `app` ya trae sus librerías. Cada versión va fija y una prueba falla si alguna se suelta. Se probó en una copia limpia: nueve vistas en 200, entrada al admin, 79 pruebas de la caja, un cambio visto en 2 s y los datos completos después de apagar y prender. Cierra P-49.
  - Base de datos (`919d7a51`): una base nueva no arrancaba, porque una migración traía un `LOCK TABLE` suelto. Ya se aplican las 41 desde cero; pgTAP 1,959 OK.
  - Prueba aislada, con otra base de Supabase y la configuración real: alta de cuenta, correo repetido, clave equivocada, compra de $260 pagada con un cobrador simulado, venta de mostrador de $135 con 6 puntos, devolución y cancelación, que quita esos 6 puntos. Un aviso de pago con firma falsa se rechaza y uno con otro monto no crea pedido. Con su propia cuenta, una clienta no pudo volverse administradora, darse puntos ni ver o cambiar datos de otra persona. Cierra P-48.
  - Revisión de los arreglos de L51 (`84530121`): un invitado tampoco cobra ni mueve pedidos, y un pedido cancelado no da puntos si su ticket se repite.
  - Pendiente: comprar en la web con la cuenta abierta no liga el pedido a esa cuenta ni le suma puntos; va con el perfil del cliente. Falta cobrar con Stripe en su modo de prueba, que necesita la llave de Eduardo.
- **L53** (2026-12-27) Carrito, resumen, pedido pagado y privacidad dejan el fondo negro con brasas y llevan la boutique con la luz beige de la ficha. Prueba `HeaderScriptTests`: falla con la plantilla anterior y pasa con la nueva. Revisado con una compra completa de $380.00 en computadora (1600 px) y celular (390 px). La despedida se queda con su cortina.
