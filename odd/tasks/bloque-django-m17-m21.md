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
| T3 | M19: gráfica «¿Qué cortes se venden más?» | dashboard-builder hizo la vista; el orquestador cerró lint y TypeScript | hecho; falta T6 | |
| T4 | M21: comanda imprimible | carni-frontend-specialist | hecho, 42 pruebas | |
| T5 | M20: alta de clientes en el mostrador e invitación | delegada: carni-frontend-specialist (Sonnet), en paralelo con T1 | hecho | |
| T6 | `npm install --save-exact chart.js@4.6.3` y `npm run build:django` en el devcontainer | Eduardo | pendiente | |
| T7 | Unir: venta de M16 con M17 y M20, prueba del recorrido, suite, ruff, `makemigrations --check` | inline | hecho | |
| T8 | Verificación independiente: seguridad y datos; prueba en el navegador con la vista previa | delegada (seguridad y datos) e inline (navegador) | navegador hecho; verificador en curso | |
| T9 | README, diagramas, mensajes del LMS, commits y etiquetas | delegada y inline | pendiente | |
| T10 | Push de la rama y las etiquetas | con el OK de Eduardo | pendiente | |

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
- **Siguiente**:
  1. T8: verificador independiente de seguridad y datos, con un modelo distinto al de los escritores; una sola ronda de correcciones.
  2. README: las líneas `archivo#L` de M16 cambiaron en `mostrador.py` y `ventas.html`; se corrigen en el mismo commit. Cada sección lleva un diagrama Mermaid (GitHub lo dibuja) con los patrones y `archivo:línea`; un diagrama Archify del recorrido en `docs/diagramas/`.
  3. Commits M17, M18, M19, M20, M21 en ese orden. Los archivos compartidos (`settings.py`, `config/urls.py`, `render_build.sh`, `mostrador.py`, `ventas.html`) entran por partes: lo de `clientes` solo en M20. La suite completa corre en cada etiqueta, en un worktree temporal. `backend/static/vite/` está en git: el commit de M19 se rehace con el resultado de T6 antes del push.
