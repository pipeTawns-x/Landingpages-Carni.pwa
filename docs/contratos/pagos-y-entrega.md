# Contrato de pagos y entrega (T9, T9b y T10)

Spec: `odd/tasks/rediseno-moderno.md`, T9 (S11, S15.8 y la parte de pagos de S16), T9b (PayPal, opcional) y T10 (S12 y la parte de código de S16). Decisiones de Eduardo: Engram #3362 (pago completo antes de salir, código o QR), #3388 (corrige #3387: aviso al cliente, envío gratis desde un monto, Stripe y PayPal; roles y chatbot fuera de esta entrega). Entradas: `docs/contratos/precios-y-envio.md` (§4 punto 6, F-32), `docs/contratos/inventario-por-fuente.md`, `docs/auditoria/rediseno-seguridad.md` (sección 9 (f) y sección 12, F-46), y el informe de F-04 (L25).

Este documento es solo el contrato: no hay código ni migración todavía. Todo lo marcado **SUPOSICIÓN** o **Decisión de Eduardo** está en la §9.

## 0. El pedido nace pagado (ronda 2, 2026-11-28). Manda sobre las §2.4, §2.5, §2.6, §2.7 y §10.1

Reglas de Eduardo (Engram `carni-mvp/prompt-tui-ronda-2`):

1. «no se levanta ningún pedido, no se levanta absolutamente nada, ni se aparta nada si no se paga».
2. Nunca se niega la venta por stock: si dos compran el último kilo, el segundo pedido nace igual, marcado «segundo lote».
6. Cada línea por dinero guarda su moneda; la equivalencia sale siempre del tipo de cambio del panel; un solo camino de cotización.
7. Dinero en `Decimal` y `numeric`, nunca `float`.

Queda anulado el criterio anterior («el pedido nace `pending` y aparta el stock con caducidad»). Se retiraron el apartado con caducidad, el barrido de pedidos sin pagar (`ventas/payments/sweep.py`) y el comando `manage.py expire_unpaid_orders`.

### 0.1 Flujo

| Paso | Qué pasa | Qué NO pasa |
|---|---|---|
| `POST /pagos/checkout/` (URL `checkout:pagos_checkout`) | Django cierra el total con `checkout_total.quote_order` y guarda **solo un intento de cobro** con `open_checkout_attempt`; crea la sesión de Stripe Checkout y la recuerda con `attach_checkout_attempt_session`. Responde `{"url"}`. | No hay pedido, no hay fila en `order_payments`, no se toca `products.stock`, no se aparta nada. El stock nunca rechaza el cobro: `insufficient_stock` ya no es un código que bloquee el pago (regla 2). |
| Stripe falla antes de la sesión | `abandon_checkout_attempt` cierra el intento; respuesta 502. | Nada que liberar. |
| `POST /pagos/stripe/webhook/` (URL `checkout:stripe_webhook`), evento firmado `checkout.session.completed` con `payment_status = paid` | Una sola transacción, `complete_checkout_attempt`: registra el evento (idempotencia por `event_id`), bloquea el intento por sesión (`FOR UPDATE`), comprueba intento, monto y moneda, **crea el pedido ya pagado** (estado `confirmed`, que el panel muestra como «Pagado») con sus líneas y su fila `order_payments` en `paid`, y descuenta el stock con los productos bloqueados por id ascendente. Si una línea no alcanza, toma lo que hay (el stock nunca baja de 0, el libro cuadra), guarda lo que faltó en `order_items.short_qty` y marca `orders.second_batch = true`. | Nunca rechaza ni reembolsa por stock. |
| El mismo evento otra vez | `duplicate_event`: nada cambia (un solo pedido). | |
| Otro evento de una sesión ya completada | `already_processed`. | |
| Monto, moneda o intento distintos | `mismatch`: el intento queda `mismatch`, no nace pedido; se registra en el log para revisión manual. | |
| Firma inválida | 400; no se registra el evento ni nace pedido. | |
| `checkout.session.expired` | `expire_checkout_attempt` cierra el intento (`expired`). | Nada que liberar: nada se apartó. |

El intento (`checkout_attempts`) es invisible para el panel, los carniceros y las métricas: ninguna vista del panel lo lee.

### 0.2 Contrato SQL que Django llama (lo escribe `datos`; nombres exactos)

Tabla `public.checkout_attempts` (migración `20261128000001_pedido_nace_pagado.sql`): guarda el intento con sus líneas cerradas, el cliente y el cobro (`fx_rate numeric(12,4)`, moneda en mayúsculas). **El rol `django` no tiene ningún privilegio sobre ella**: así la regla 1 se cumple en la base. Django no tiene modelo de esa tabla; lee un intento solo con `checkout_attempt_result`. La cotización redondea el tipo de cambio de la casa a 4 decimales antes de cotizar y de abrir el intento, igual que `orders.fx_rate_used`.

| Función (SECURITY DEFINER, EXECUTE al rol `django`) | Devuelve |
|---|---|
| `open_checkout_attempt(p_lines jsonb, p_shipping_mxn numeric, p_currency text, p_fx_rate numeric, p_customer_name text, p_customer_phone text, p_user_id uuid, p_delivery_type text, p_delivery_address jsonb, p_notes text, p_channel text, p_provider text)` | `jsonb {attempt_id, total_mxn, total_usd, amount_minor, currency, checkout_minutes}` |
| `attach_checkout_attempt_session(p_attempt_id uuid, p_session_id text, p_expires_at timestamptz)` | `void` (la misma sesión otra vez no cambia nada; otra sesión: `session_already_set`) |
| `abandon_checkout_attempt(p_attempt_id uuid)` | `text`: `abandoned`, `has_session`, `already_processed`, `unknown_attempt` |
| `complete_checkout_attempt(p_event_id text, p_session_id text, p_attempt_id uuid, p_amount_minor bigint, p_currency text, p_payment_intent text)` | `jsonb {outcome, order_id, second_batch}`; `outcome`: `paid`, `duplicate_event`, `unknown_session`, `already_processed`, `mismatch` |
| `expire_checkout_attempt(p_event_id text, p_session_id text)` | `text`: `expired`, `duplicate_event`, `unknown_session`, `already_processed` |
| `checkout_attempt_result(p_attempt_id uuid)` | `jsonb {status}` con `open`, `expired`, `abandoned`, `mismatch` o `not_found`; o `{status: "completed", order_id, public_ref, second_batch}` |

Columnas nuevas: `orders.second_batch boolean not null default false`. Lo que falta se guarda por producto en `order_shortfalls(order_id, product_id, short_qty numeric(10,3))`: dos líneas del mismo producto comparten un stock, así que un número por línea sería ambiguo. La vista `panel_orders` agrega al final `second_batch` y `shortfalls` (`jsonb [{product_id, product_name, short_qty}]`, `[]` si no se debe nada); espejo `PanelOrder.second_batch` y `PanelOrder.shortfalls`. `complete_checkout_attempt` también devuelve `public_ref`, y `order_id`/`public_ref` con `already_processed`; un pago tardío de un intento ya `expired` igual crea el pedido. `settle_refund` se conserva para los reembolsos de la ronda 2.

Se retiran: `create_order_checkout`, `reserve_order_stock` y la tabla `stock_reservations`, `abandon_order_payment`, `confirm_order_payment`, `expire_order_payment`, `note_payment_attempt`. Las migraciones de `6bf95fcb` y `a92e425b` no están aplicadas en ninguna base: `datos` las reemplaza con migraciones nuevas.

La sesión de Stripe lleva `client_reference_id = <attempt_id>` y `metadata[attempt_id] = <attempt_id>`; la llave de idempotencia de la creación es `checkout-<attempt_id>`.

### 0.3 Lo que leen los frontends

- `POST /pagos/checkout/` responde `{"url"}` (sin cambio). El formulario del carrito, `POST /carrito/pedido/` (`ventas:tienda_pedido`), ya no crea pedidos sin pagar (`create_order_web` quedó retirado de la tienda): abre el mismo intento de cobro y responde 303 a la sesión de Stripe. Para un envío pide `zone_id`. Necesita `form-action 'self' https://checkout.stripe.com` en la CSP (`config/middleware.py:50`).
- La sesión del navegador guarda `tienda_ultimo_intento`. `/pedido/confirmado/` pregunta por `checkout_attempt_result`: con el pago abierto pinta la plantilla con `processing=True` y `order=None`; ya pagado, con `processing=False`, `order` (el número que se enseña es `order.folio`) y `delivery_label`, y vacía el carrito.
- Estados del pedido: `confirmed` («Pagado») → `preparing` → `ready` → `delivered`, y `cancelled`. Un pedido con tarjeta nunca pasa por `pending`.
- `PanelOrder.second_batch` (bool): la tarjeta y el modal del kanban muestran «segundo lote»; el cliente verá el aviso con WhatsApp (ronda 2).
- Línea por dinero en `POST /carrito/total/` y en el carrito de la sesión: `{"mode": "money", "amount": "10.00", "amount_currency": "USD"}`. 10 USD = 10 × tipo de cambio de la casa del panel, en cualquier carrito; una línea en MXN sigue en MXN en un carrito en USD; sin tipo de cambio vigente, `fx_unavailable` (400). Sin `amount_currency`, la línea se lee en la moneda del carrito, como antes. `POST /carrito/agregar/<id>/` guarda la moneda del campo `currency` que ya envía la ficha.
- Piezas: solo enteras; `2.5` piezas responde 400 `invalid_amount` en `/carrito/total/` y en `/carrito/agregar/`.

## 1. Qué ya existe y se reusa (no se duplica)

| Pieza | Dónde | Cómo la usa T9/T10 |
|---|---|---|
| Máquina de estados del pedido | `public.set_order_status` (`supabase/migrations/20261113000002_comercio_v1_cotizacion_y_pedidos.sql:503`), reescrita por T7b en `20261125000001_inventario_por_fuente.sql` (escrita, NO aplicada) | Estados `pending → confirmed → preparing → ready → delivered`, y `cancelled` desde cualquiera antes de `delivered`. Es el único punto que mueve el stock: al pasar `pending → confirmed` bloquea los productos y sus fuentes por id ascendente y descuenta exactamente lo vendido. **T9 y T10 no agregan estados de pedido.** |
| Precio cerrado por línea | `inventory.pricing.close_price` y `order_total` (T7a) | El total que se cobra sale de aquí, nunca del cliente. |
| Envío por zonas | `ventas.shipping.delivery_quote` / `delivery_fee` | La cuota de la zona; el envío gratis desde un monto se aplica encima (§2.3). |
| Pedido invitado y regla de 3 pendientes por teléfono | `create_order_web` (`20261117000002_create_order_web.sql`, escrita, NO aplicada) | Se reusa la validación de nombre y teléfono y la regla `too_many_pending`. |
| Moneda | `orders.currency` (`MXN`/`USD`), `fx_rate_used`, `total_usd`, CHECK `orders_usd_requires_rate`; tasa en `services.current_fx` (`backend/ventas/services.py:264`) | El cobro en USD usa la tasa vigente del panel y la guarda en el pedido. |
| Límite de intentos | `ventas/throttle.py` y `carrito._throttled` (`ventas/views/carrito.py:314`) | Antes de leer la base en la creación del pago. El webhook NO lleva límite por IP (L20). |
| Entorno | `require_env` (`backend/config/settings.py:34`) y `STORE_ORIGIN` (`:241`) | Variables nuevas con `require_env`; las URL de regreso de Stripe se arman con `STORE_ORIGIN`. |
| CSP | `form-action 'self'` (`backend/config/middleware.py:50`), `connect-src 'self' …` (`:46`) | No se afloja: Checkout se inicia por JSON a nuestro propio origen y se navega con `window.location` (§2.5). |

Las skills `carni-stripe` y `carni-order-flow` describen el stack anterior (React con Stripe Elements). De ellas se conserva lo que sigue vigente: el pedido nace `pending` antes del pago, el webhook lo pasa a `confirmed`, la firma siempre se verifica y ningún dato de tarjeta toca el servidor. Aquí se usa **Checkout alojado** de Stripe, así que no hace falta `js.stripe.com` ni llave publicable.

## 2. T9: flujo de punta a punta

```
cliente ──POST JSON /pagos/checkout/──▶ Django (límite, ≤50 líneas, total, topes)
                                          │ transacción 1: pedido pending + reserva + order_payments(open)
                                          ▼
                                      Stripe: crear sesión (expires_at ≥ creación + 30 min, idempotente)
cliente ◀── {"url": ...} ── Django     │
cliente ── window.location.assign(url) ─▶ checkout.stripe.com ── paga ──▶ Stripe
Stripe ──POST /pagos/stripe/webhook/ (cuerpo crudo firmado)──▶ Django
                                          │ transacción 2: evento nuevo + pedido pending + montos iguales
                                          │   → set_order_status(confirmed) (descuenta con bloqueo de fila)
                                          │   → consume la reserva → emite el código de entrega (T10)
                                          ▼
                                      200
```

### 2.1 Entrada: `POST /pagos/checkout/` (JSON)

- `@require_POST`, **sin** `csrf_exempt`: el token va en la cabecera `X-CSRFToken` (lo atiende `frontend` con F-23).
- Límite de intentos **antes de tocar la base**: las mismas llaves de `carrito._throttled` (IP y sesión).
- Cuerpo acotado (por ejemplo 32 KB; más grande → 413) y **a lo más 50 líneas antes de consultar productos** (`MAX_ORDER_LINES`, F-32).
- Cada línea: `product_id`, `mode` y solo los campos permitidos del modo (`pricing._ALLOWED_FIELDS`). Cualquier otro campo (`total`, `unit_price`, `currency` por línea) se rechaza con `invalid_items`.
- Unidades (S15.8: g, kg o lb): la vista acepta `unit` en `g`, `kg` o `lb` **solo para el modo por peso**, y la convierte a gramos enteros antes de `close_price`: 1 lb = 453.59237 g exactos, redondeo mitad hacia arriba al gramo. `close_price` sigue recibiendo `grams`; el campo `unit` nunca le llega.
- Datos del cliente con o sin cuenta (#3362 regla 2): sin cuenta, nombre y teléfono obligatorios (las reglas de `create_order_web`); `delivery_type` `pickup` o `delivery`; para domicilio, la dirección y la zona (§2.3).
- Moneda del cobro: `MXN` (por defecto) o `USD`.

### 2.2 Total en el servidor

1. Cargar **solo productos activos** (L22: `close_price` no mira `is_active` del producto), sus tamaños activos y las piezas enteras **de ese producto** (L22: `PieceVariant` no lleva `product_id`).
2. **F-46:** la ruta de pieza fija de `close_price` (`pricing.py:264`) se salta `sale_modes` y `low_stock`. T9 comprueba antes de llamarla que `"pieces" in product.sale_modes` y que haya stock en piezas suficiente; si no, `sale_mode_not_allowed` o `insufficient_stock`. Se corrige dentro de `close_price` (la comprobación se mueve antes de la ruta fija), con su prueba RED, para que ningún otro llamador herede el hueco.
3. `close_price` por línea (con el `price_per_kg` de la promoción vigente, §8.4 del contrato de precios) y `order_total(lineas, envio)`.
4. Envío (§2.3) y conversión a USD si aplica: `total_usd = total_mxn / tasa`, al centavo, mitad hacia arriba, con la tasa de `current_fx`; si la tasa está `stale` o `missing`, el cobro en USD se rechaza con un mensaje que ofrece MXN.
5. **Topes de F-32** antes de crear nada:
   - total mínimo: el mayor entre el mínimo de Stripe (10.00 MXN o 0.50 USD, https://docs.stripe.com/currencies) y el mínimo de la tienda;
   - total máximo de la tienda (Stripe solo limita por dígitos);
   - peso máximo por línea de piezas (hoy solo el modo dinero tiene tope, `pricing.py:271-272`).
   Los tres valores viven en `shop_settings` (§5) y los edita el panel (T7d). **Decisión de Eduardo** (§9), con valores propuestos.
6. Lo que se guarda en el pedido y lo que se manda a Stripe es **exactamente ese total**. Nada del cliente entra al total.

### 2.3 Envío gratis desde un monto y cuota por zona

- `shop_settings.free_shipping_from_mxn` (nulo = desactivado). Si `delivery_type = 'delivery'` y el subtotal de las líneas en MXN (ya con promociones, antes del envío) es mayor o igual al umbral, el envío es 0; si no, la cuota de la zona.
- La zona tiene que ser entregable aun con envío gratis: `out_of_range` sigue rechazando.
- **SUPOSICIÓN:** el servidor no mide kilómetros (no hay geocodificación propia, y mandar la dirección a un servicio de terceros necesita el OK de Eduardo, regla global 4). Hasta que se decida, el cliente elige la zona de una lista que da el servidor (nombre de zona o colonias) y la cuota sale de esa fila. El mapa de terceros, si llega, solo muestra.

### 2.4 Reserva del stock de la fuente (S15.8, supuesto A2)

**Plazo:** la sesión de Checkout se crea con `expires_at = ahora + 30 minutos`. La regla de Stripe: `expires_at` "can be anywhere from 30 minutes to 24 hours after Checkout Session creation. By default, this value is 24 hours from creation" (https://docs.stripe.com/api/checkout/sessions/create). Se toma el mínimo porque es carne con existencia limitada (el patrón de Stripe "Manage limited inventory", https://docs.stripe.com/payments/checkout/managing-limited-inventory). El valor vive en `shop_settings.checkout_minutes` (30 a 1440; fuera de ese rango se rechaza al escribir).

**Cómo se cuenta (J1 del juicio, 2026-11-26).** Regla de Eduardo: "`expires_at` va entre 30 minutos y 24 horas desde que se crea la sesión. Usa 30 minutos y alinea la reserva de stock con ese mismo plazo." La sesión se crea después de la transacción 1, así que el plazo no se cuenta desde el `now()` de esa transacción: Django lo calcula justo antes de llamar a Stripe (`ventas/payments/checkout.py`, `session_deadline`) como ahora + `checkout_minutes` (nunca menos de 30) + 2 minutos de margen (red y reloj), redondeado **hacia arriba** al segundo, y nunca más de 24 horas desde ese momento. El adaptador manda `expires_at` con `ceil`, nunca truncado. La reserva que hace `create_order_checkout` es provisional: `attach_checkout_session` guarda ese mismo plazo en `order_payments.expires_at` y mueve a él las reservas abiertas del pedido, así la base y Stripe tienen un solo plazo.

**Reserva:** una función nueva `reserve_order_stock(p_order_id, p_expires_at)`, SECURITY DEFINER con `search_path ''`, EXECUTE solo para `django`:

1. Calcula lo que necesita el pedido con **la misma regla de reparto** que `set_order_status` (primero el stock propio y luego la fuente; gramos exactos por modo). Para no tener dos copias, la regla se extrae a un ayudante SQL `_order_stock_needs(p_order_id)` que usan las dos funciones.
2. Bloquea los productos y sus fuentes **por id ascendente** (el mismo orden de T7b: sin deadlock nuevo).
3. Disponible = `stock` menos las reservas activas de **otros** pedidos (`released_at IS NULL AND consumed_at IS NULL AND expires_at + gracia > now()`). Si no alcanza: `insufficient_stock` y **no se crea la sesión de pago** ("sin stock suficiente, no deja pagar").
4. Inserta una fila de `stock_reservations` por producto que guarda el stock (la fuente o el producto propio), con `expires_at` = el de la sesión.

`low_stock` deja de ser solo un aviso en la web: la reserva lo vuelve bloqueante (F-32, tercer punto).

**Gracia:** una reserva cuenta como activa hasta `expires_at + 10 minutos`, para que un webhook `checkout.session.completed` que llegue con retraso encuentre su stock apartado.

### 2.5 Crear la sesión de Checkout e ir a pagar

Transacción 1 (en la base, una sola): crear el pedido `pending` con las líneas cerradas, `payment_method = 'tarjeta'`, la moneda y la tasa; reservar (§2.4); crear la fila `order_payments` en estado `open` con el total en unidades menores y la moneda. Si algo falla, nada queda escrito.

Después, fuera de la transacción, la llamada a Stripe (`POST /v1/checkout/sessions`):

- `mode=payment`, `payment_method_types=["card"]` (S16: "Stripe (varias tarjetas)"; §9 explica por qué OXXO y SPEI quedan fuera de esta entrega);
- una línea por línea del pedido con `price_data.unit_amount` = el total cerrado de la línea y `quantity=1`, más una línea de envío si cobra; la suma es exactamente el total guardado;
- `currency` en minúsculas (`mxn`/`usd`), `client_reference_id` = id del pedido, `metadata[order_id]` = id del pedido;
- `expires_at` (§2.4), `locale=es-419`;
- `success_url = STORE_ORIGIN + /pedido/<folio>/?session_id={CHECKOUT_SESSION_ID}` y `cancel_url = STORE_ORIGIN + /carrito/`;
- cabecera `Idempotency-Key: checkout-<order_id>` (un reintento no crea dos sesiones).

Se guarda `session_id` y `expires_at` en `order_payments` y se responde `{"url": session.url}`. El navegador hace `window.location.assign(url)`. **Por qué así (nota de L20):** un `<form>` POST que redirige a `checkout.stripe.com` puede quedar bloqueado en Chromium por `form-action 'self'`; un `fetch` al propio origen más una navegación con `window.location` no está sujeto a `form-action`, así que la CSP no cambia (ni `form-action`, ni `script-src`, ni `connect-src`).

Si Stripe falla o no responde: el pedido pasa a `cancelled` con `set_order_status` (libera la reserva, §2.8), `order_payments` queda `expired`, y la respuesta es 502 con un mensaje para la persona. Nunca se reintenta en un bucle.

La página `success_url` **no confirma nada**: solo muestra "estamos confirmando tu pago" y el estado que ya tenga el pedido. La única confirmación es el webhook.

### 2.6 Webhook: `POST /pagos/stripe/webhook/`

- `csrf_exempt` (es lo único sin CSRF: lo autentica la firma), `require_POST`, cuerpo de a lo más 64 KB (si no, 413), **sin límite por IP** (L20: Stripe sale de muchas IP y el contador no debe tumbar pagos).
- **Firma sobre el cuerpo crudo** (`request.body`, sin parsear ni normalizar): cabecera `Stripe-Signature`; mensaje firmado = `t + "." + cuerpo`; HMAC-SHA256 con `STRIPE_WEBHOOK_SECRET`; vale si **alguna** entrada `v1` coincide, comparada en tiempo constante; las `v0` se ignoran; se rechaza si `|ahora - t| > 300 s` (la tolerancia por omisión de las librerías de Stripe; nunca 0). Fuente: https://docs.stripe.com/webhooks ("Verify webhook signatures manually" y "Preventing replay attacks"). Firma inválida o vencida → 400 sin tocar la base.
- Eventos que se procesan: `checkout.session.completed` con `payment_status = "paid"`, `checkout.session.expired` y, para las devoluciones, `refund.created`, `refund.updated` y `refund.failed`. Los cinco se suscriben en Stripe. Cualquier otro → 200 sin efecto (se registra el tipo).
- **Idempotencia por id de evento:** tabla `payment_events (event_id PK)`; `INSERT … ON CONFLICT DO NOTHING` dentro de la misma transacción que el cambio de estado. Si ya existía → 200 sin efecto. Si la transacción falla por algo transitorio, se revierte todo (también el registro del evento) y se responde 500 para que Stripe reintente.
- **Idempotencia por estado:** se bloquea la fila de `order_payments` por `session_id` (`FOR UPDATE`). Solo un pago `open` con su pedido `pending` puede confirmarse. Si el pedido ya está `confirmed` o más adelante → 200 sin efecto.
- **Montos:** `amount_total` y `currency` del evento deben ser iguales al total en unidades menores y a la moneda guardados en `order_payments`, y `client_reference_id`/`metadata.order_id` igual al pedido de esa sesión. Si no coinciden: no se confirma, `order_payments.status = 'mismatch'`, se registra un error con el id del pedido (sin datos de tarjeta) y se responde 200 (reintentar no lo arregla); queda para revisión y reembolso desde el panel.
- **La venta:** `set_order_status(order_id, 'confirmed', 'stripe')`. Esa función ya bloquea la fila del pedido y luego productos y fuentes por id ascendente, y descuenta exactamente lo vendido. Además, en la misma transacción: marca las reservas del pedido como consumidas (§2.8), `order_payments.status = 'paid'` con `payment_intent` y fecha, y emite el código de entrega (T10).
- **Pago que llega sin stock** (la reserva venció y otro se llevó el stock, o un conteo bajó la existencia): `set_order_status` lanza `insufficient_stock`. Se guarda el evento, el pedido pasa a `cancelled`, `order_payments.status = 'refund_pending'`, y después de la transacción se pide el reembolso a Stripe con `Idempotency-Key: refund-<payment_intent>`. Si el reembolso falla, queda `refund_pending` y el barrido lo reintenta (§2.7). Lo mismo si el pago llega cuando el pedido ya caducó.
- `checkout.session.expired`: si el pedido sigue `pending`, `set_order_status(..., 'cancelled', 'stripe')` y `order_payments.status = 'expired'`.

### 2.7 Caducidad de los pendientes sin pago (#3362 regla 5)

Tres capas, la primera es la principal:

1. El evento `checkout.session.expired` (§2.6).
2. Un barrido acotado (por ejemplo 20 pedidos) al inicio de cada `POST /pagos/checkout/`: pedidos `pending` con `order_payments.expires_at + gracia < now()`. Para cada uno pide a Stripe expirar la sesión (`POST /v1/checkout/sessions/{id}/expire`): si la expira o ya estaba expirada → cancela el pedido; si Stripe dice que se completó → no la cancela (el webhook la confirma). También reintenta los `refund_pending`.
3. El comando `manage.py expire_unpaid_orders`, el mismo barrido sin tope, para un cron. Programarlo en Render es configuración de despliegue: **Decisión de Eduardo**.

Implementación (J2 del juicio, 2026-11-26). Regla de Eduardo: "un barrido en cada pago y el comando `expire_unpaid_orders`. Debe ser idempotente; libera el stock apartado y deja el pedido Cancelado. Si hubo cobro, reembolso con reintento. Nunca queda dinero cobrado sin pedido." Un solo servicio, `ventas/payments/sweep.py`, que llaman la vista (tope de 20 por paso; si falla se registra y el pago sigue) y el comando (sin tope, `--limit` opcional). Usa solo las puertas de la §10, que bloquean y vuelven a revisar el estado, así que correrlo dos veces no cambia nada más:

- Pago `open` con sesión, pedido `pending` y `expires_at + 10 min < now()`: `POST /v1/checkout/sessions/{id}/expire`; si Stripe lo rechaza, se lee la sesión (`GET /v1/checkout/sessions/{id}`). `expired` → `expire_order_payment(NULL, session_id)` (cancela y libera la reserva); `complete` → no se toca (el webhook confirma); sin respuesta → queda para la siguiente vuelta.
- Pago `open` sin sesión (falló `attach_checkout_session` o `abandon_order_payment`), pedido `pending` y `created_at + checkout_minutes + 10 min < now()`: `abandon_order_payment` lo cancela; no hay sesión que pedirle a Stripe.
- Pago `refund_pending` con `payment_intent_id`: reembolso con `Idempotency-Key: refund-<payment_intent>`; aceptado, o Stripe responde `charge_already_refunded` → `settle_refund`. Si falla, sigue `refund_pending` y la siguiente vuelta lo reintenta.
- Si Stripe no responde, esa vuelta deja de llamarlo (nada se reintenta en bucle); los pasos que no lo necesitan siguen. Sin `STRIPE_SECRET_KEY` solo corre el paso sin sesión.

Cancelar un `pending` no repone stock (nunca se descontó): solo libera la reserva. Así el pedido caducado también libera el cupo de la regla de 3 pendientes por teléfono.

### 2.8 Cambios a `set_order_status`

Mínimos, en una migración nueva (escrita, NO aplicada; Riesgo 1 y 4):

- `pending → confirmed`: usa `_order_stock_needs` (la misma regla), comprueba contra `stock` menos las reservas activas de **otros** pedidos y marca las del propio como `consumed_at = now()`.
- `pending → cancelled`: marca las reservas del pedido como `released_at = now()`.
- Nada más cambia: los mismos estados, el mismo orden de bloqueo y la misma devolución al cancelar desde `confirmed` en adelante.

### 2.9 F-04: la IP del cliente para el límite de intentos

Detrás del proxy (`DJANGO_BEHIND_PROXY`, `CHECKOUT_TRUST_FORWARDED_FOR`), `client_ip` (`ventas/throttle.py:33-40`) lee hoy la **última** entrada de `X-Forwarded-For`. Falta, al publicar con Cloudflare delante, leer antes `CF-Connecting-IP` validada con `ipaddress`; si falta o no es una IP, esa última entrada; si no, `REMOTE_ADDR`. Nunca la entrada de la izquierda, `True-Client-IP` ni `X-Real-IP`. IPv6 agrupada por /64 (`_key_of`). Sin proxy, siempre `REMOTE_ADDR` aunque venga `CF-Connecting-IP`. El comentario de `settings.py:341-342` se corrige para nombrar la cabecera real. Invariante documentado: si algún día otro servicio de la red privada de Render llama a Django, esta regla se revisa (ahí `CF-Connecting-IP` llega como la mande quien llama). Una variable de saltos de confianza no entra sin el OK de Eduardo (cambia el contrato del entorno).

### 2.10 WhatsApp (S11, "igual con la web y con el whatsapp")

En esta entrega no se construye el chatbot (L27). El servicio que crea pedido, reserva y sesión es una función de dominio (`payments.start_checkout(...)`) que no depende de la vista; T11 la llamará con `channel = 'whatsapp'` y mandará el `url` de Checkout como link de pago. Ningún pedido de WhatsApp pasa a preparación sin el mismo webhook.

## 3. SDK oficial de Stripe o sin SDK

Solo se usan cuatro operaciones: crear sesión, expirar sesión, reembolsar y verificar la firma del webhook. En los dos casos el código de Carni habla con un puerto propio (`payments.gateway.PaymentGateway`, con `create_checkout`, `expire_checkout` y `refund`) y las pruebas usan un doble de ese puerto; la verificación de firma se prueba con firmas HMAC reales hechas en la prueba con un secreto de prueba.

| | SDK oficial (`stripe` para Python) | Sin SDK (`urllib` de la biblioteca estándar) |
|---|---|---|
| Firma del webhook | `stripe.Webhook.construct_event` (mantenida por Stripe, tolerancia de 300 s) | unas 30 líneas propias con `hmac.compare_digest`, documentadas por Stripe paso a paso |
| Llamadas a la API | tipadas; codificación de parámetros anidados (`line_items[0][price_data][…]`), reintentos de red e `Idempotency-Key` resueltos | hay que codificar a mano los parámetros anidados, fijar `Stripe-Version`, el tiempo de espera y los errores; es donde suelen estar los errores |
| Dependencias | una nueva (y las suyas) en `uv.lock`; superficie de cadena de suministro y un pin más que vigilar en "ya es lunes" | ninguna |
| Instalación | necesita red: el comando lo corre Eduardo | nada que instalar |
| Versión de la API | fijada por la versión del SDK | fijada a mano en la cabecera |

**Recomendación: el SDK oficial**, fijado en `uv.lock`, detrás del puerto. Es dinero real (Riesgo 1 y 2): la codificación de parámetros, los reintentos y la verificación de firma mantenidos por Stripe valen más que ahorrar una dependencia, y es un paquete del propio proveedor con el que ya se habla. El puerto deja cambiar de opinión sin tocar el dominio. Comando para Eduardo (en `backend/`, con red): `uv add stripe`; después, la auditoría de dependencias (`supply-chain-risk-auditor`) sobre el lock antes del commit.

## 4. Variables de entorno (en `backend/.env`; solo los nombres)

Cada una se lee con `require_env`: si falta, Django no arranca y el mensaje nombra la variable y `backend/.env`. `settings_test.py` pone valores de prueba fijos; nadie lee `backend/.env`.

| Variable | Para qué | Nota |
|---|---|---|
| `STRIPE_SECRET_KEY` | La llave secreta de Stripe (en esta etapa, la de **modo prueba**, `sk_test_…`) para crear, expirar y reembolsar sesiones | Solo servidor. Nunca con prefijo `VITE_*`. |
| `STRIPE_WEBHOOK_SECRET` | El secreto de firma del endpoint (`whsec_…`) para verificar el webhook | Es distinto el de `stripe listen` en local y el del endpoint del Dashboard. |
| `DELIVERY_CODE_PEPPER` | La llave HMAC de los códigos de entrega (T10) | Aleatoria, de 32 bytes o más. Cambiarla invalida todos los códigos vivos. |

No hace falta llave publicable (Checkout alojado). `STORE_ORIGIN` ya existe y se reusa para las URL de regreso. Para PayPal (T9b, opcional), los nombres serían `PAYPAL_CLIENT_ID`, `PAYPAL_CLIENT_SECRET` y `PAYPAL_WEBHOOK_ID` (este último lo exige su verificación de firma); solo se agregan si T9b entra. Desplegar exige declarar las mismas variables en `render.yaml` con `sync: false`: es configuración de entrega (Riesgo 5), en su propio commit.

## 5. Modelo de datos nuevo (migración escrita, NO aplicada)

Todas con RLS activado y sin políticas para `anon` ni `authenticated`; las escrituras pasan por funciones SECURITY DEFINER con `search_path ''` y EXECUTE solo para `django`; dinero en `numeric(12,2)` o unidades menores `bigint`, nunca float. Privilegios de las secuencias revocados para `anon` y `authenticated` (F-28).

| Tabla | Columnas clave | Reglas |
|---|---|---|
| `order_payments` | `order_id` (único, FK), `provider` (`stripe`; `paypal` si T9b), `session_id` (único), `payment_intent_id`, `amount_minor bigint > 0`, `currency` (`mxn`/`usd`), `expires_at`, `status`, `paid_at`, `created_at`, `updated_at` | `status` en `open`, `paid`, `expired`, `mismatch`, `refund_pending`, `refunded`. Es el estado **del cobro**, no del pedido: el pedido sigue con su máquina de estados. |
| `payment_events` | `event_id text PK`, `type`, `order_id`, `received_at` | Idempotencia del webhook. |
| `stock_reservations` | `order_id`, `product_id` (el que guarda el stock: fuente o propio), `qty numeric(10,3) > 0`, `expires_at`, `consumed_at`, `released_at` | Índice parcial por `product_id` donde `consumed_at IS NULL AND released_at IS NULL`. |
| `shop_settings` (una fila) | `free_shipping_from_mxn`, `order_min_mxn`, `order_max_mxn`, `max_line_weight_kg`, `checkout_minutes` (30 a 1440), `delivery_window_hours` | CHECK de rangos y `<> 'NaN'` (F-31). La edita el panel (T7d). |
| `order_delivery_codes` | `order_id` (único, FK), `code_hmac bytea`, `nonce bytea`, `issued_at`, `expires_at`, `attempts smallint` (0 a 5), `locked_at`, `used_at`, `used_by`, `used_channel` | T10, §6. |
| `orders.public_ref` (columna nueva) | folio público, 8 caracteres en base32 de Crockford (sin I, L, O, U), único | Separado del código; es lo que ve el cliente y lo que se dicta. |

## 6. T10: código de entrega y QR

### 6.1 Emisión

**Decisión de Eduardo, 2026-11-28 (opción b), manda sobre el `DELIVERY_CODE_PEPPER` de abajo:** no hay variable nueva. La llave es `django.utils.crypto.salted_hmac(key_salt="carni-delivery-code-v1", value, algorithm="sha256")` sobre `SECRET_KEY` (`backend/ventas/delivery.py`). Se guarda `code_hmac = salted_hmac("verify|<pedido>|<código>")` (32 bytes) y el `nonce` (16 bytes); el código es `salted_hmac("code|<pedido>|<nonce>") mod 10^6`, así la página de su dueño lo vuelve a mostrar sin guardarlo en claro. **Contrapartida:** rotar `SECRET_KEY` anula los códigos vivos; caducan en la ventana de entrega + 24 h y el panel puede reemitirlos. Se emite justo después de que el webhook crea el pedido pagado (`ventas/payments/webhook.py`); si la emisión falla, el pedido sigue pagado y se registra para reemitir. La validación es `orders:validar_codigo` (POST `order`, `code` o el texto del QR `CARNI:<folio>:<código>`), con `panel_admin_required` y 30 intentos por minuto además de los 5 por código; el código nunca se escribe en el log.

- **Solo tras el pago confirmado**: dentro de la transacción del webhook que pasa el pedido a `confirmed` (§2.6). Ningún otro camino emite códigos.
- Código de 6 dígitos: `secrets.randbelow(10**6)`, con ceros a la izquierda. Se guarda `nonce` aleatorio (16 bytes) y `code_hmac = HMAC-SHA256(DELIVERY_CODE_PEPPER, "verify|" + order_id + "|" + código)`. **Nunca se guarda en claro.** Atado al pedido: el mismo código no vale para otro pedido.
- **Mostrarlo sin guardarlo en claro:** el código se deriva, no se sortea al azar sin rastro: `código = int(HMAC-SHA256(pepper, "code|" + order_id + "|" + nonce)) mod 10^6`. Así la página del pedido puede volver a mostrárselo a su dueño, y una copia filtrada de la base no basta para conocerlo (falta el pepper). Reemitir = nuevo `nonce` (el código anterior deja de valer).
- **QR con el mismo token:** contenido `CARNI:<folio>:<código>`, generado en el servidor como SVG en línea (§6.4). No es otro secreto: es el mismo código.
- **Caducidad:** `expires_at = fin de la ventana de entrega + 24 h`. **SUPOSICIÓN:** como el pedido aún no guarda una ventana, fin de la ventana = `paid_at + shop_settings.delivery_window_hours` (propuesta: 4 h, como el "2 horas aproximadamente" de Grill House con margen). Si Eduardo quiere ventanas elegidas por el cliente, se agrega la columna al pedido y esta regla toma ese valor.
- **Dónde lo ve el cliente:** `/pedido/<folio>/`, solo si la sesión es la dueña del pedido (con cuenta: `user_id`; invitado: el id del pedido guardado en su sesión al crear el pago). Nunca en la URL, nunca en un log. La página muestra el código, el QR, el folio y el aviso literal: **"no compartas tu código hasta recibir tu pedido"**.

### 6.2 Validación: un solo servicio

`delivery.redeem(folio, código, actor, channel)`, en una transacción:

1. Busca el pedido por folio y bloquea su fila de `order_delivery_codes` (`FOR UPDATE`). Pedir folio y código juntos evita adivinar un código contra todos los pedidos a la vez.
2. Resultado, en este orden: `not_found`; `used`; `locked` (5 fallos); `expired`; `not_ready` (el pedido no está en `ready`); `wrong` (con los intentos restantes); `ok`.
3. Comparación en tiempo constante (`hmac.compare_digest`) del HMAC del código recibido con `code_hmac`.
4. Un fallo suma `attempts` **y se guarda** (la transacción no se revierte por un código incorrecto); al quinto, `locked_at = now()`. Desbloquear es reemitir desde el panel (solo administrador), con nuevo `nonce`.
5. `ok`: `used_at`, `used_by`, `used_channel`, y `set_order_status(order_id, 'delivered', actor)` en la misma transacción. Un solo uso: un segundo intento devuelve `used`.

Estados: se reusan los de `set_order_status`. La entrega solo ocurre en `ready → delivered`; preparar y marcar listo siguen siendo del panel (y de T11 después). No se inventan estados paralelos.

### 6.3 Quién valida

- **Recogida (supuesto A4):** el mostrador desde el panel, en la sección Entregas: un formulario POST con CSRF, `panel_admin_required`, que acepta folio y código o el texto del QR (un lector USB lo teclea como `CARNI:<folio>:<código>` y el servidor lo separa). Límite de intentos por usuario del panel (por ejemplo 30 por minuto) además de los 5 por código.
- **Domicilio:** el mismo `delivery.redeem` con `channel = 'whatsapp'` queda listo y probado para el webhook de WhatsApp de T11, sin chatbot, sin endpoint nuevo y sin simular mensajes (L27). La foto de prueba, los roles y la bitácora de S16 son de T11.

### 6.4 Librería de QR

**Segno** (https://github.com/heuer/segno, consultada con context7): Python puro, **sin dependencias**, conforme a ISO/IEC 18004, y genera SVG en línea con `segno.make(texto, error='m').svg_inline(scale=…)`. No llama a la red al generar. El SVG en línea no necesita `img-src data:` ni JavaScript, así que no cambia la CSP. Instalar sí necesita red: `uv add segno`, lo corre Eduardo. Alternativa sin dependencia: mostrar solo el código de 6 dígitos y el folio, y agregar el QR después; no se escribe un codificador de QR propio. Ningún servicio de QR de terceros (L28).

## 7. Pruebas RED

Django (`TestCase`, `settings_test`), con el doble del puerto de pagos y firmas reales hechas en la prueba. Cada regla tiene su prueba y cada prueba afirma todos los efectos visibles (respuesta, código de estado, filas guardadas). Las de SQL van en `supabase/tests/pagos_y_entrega.sql` con `plan(n)` (no `no_plan()`, F-45), y se corren contra Postgres antes de aplicar.

### T9

1. El total que se manda a Stripe es el de `close_price` + envío; un `total`, `unit_price` o `currency` por línea en el cuerpo da `invalid_items` y no crea pedido ni sesión.
2. 51 líneas → rechazo **sin consultar productos** (`assertNumQueries(0)` después del límite).
3. El límite de intentos responde 429 antes de leer la base.
4. Sin `X-CSRFToken` → 403; el webhook no exige CSRF.
5. Producto inactivo → rechazo; pieza de otro producto → rechazo (L22).
6. F-46: producto sin `"pieces"` en `sale_modes` pedido por pieza fija → `sale_mode_not_allowed`; piezas sin stock suficiente → `insufficient_stock`.
7. Unidades: 1 lb → 454 g; 0.5 kg → 500 g; `unit` en modo pieza o dinero → `invalid_items`.
8. USD: con tasa vigente cobra `total_usd` en centavos y guarda `fx_rate_used`; con tasa `stale` o `missing` rechaza USD.
9. Envío gratis: subtotal igual al umbral → envío 0; un centavo menos → cuota de la zona; umbral nulo → siempre cuota; zona fuera de rango → rechazo aun con envío gratis.
10. Topes F-32: 9.99 MXN y 0.49 USD rechazados; el máximo de la tienda + 0.01 rechazado; línea de piezas sobre el peso máximo rechazada.
11. Reserva: con 1 kg disponible, dos pedidos de 0.7 kg → el segundo `insufficient_stock` y sin sesión de Stripe; la reserva de un pedido vencido (más la gracia) ya no cuenta.
12. La sesión se crea con `expires_at` = ahora + `checkout_minutes`, `client_reference_id`, `metadata.order_id`, `payment_method_types=["card"]` e `Idempotency-Key`; la respuesta es JSON `{"url"}` y no un redirect.
13. Stripe falla → pedido `cancelled`, reserva liberada, 502.
14. Webhook con firma inválida, sin cabecera, con `t` de hace 301 s o con el cuerpo cambiado en un byte → 400 y la base sin cambios; firma con varias `v1` donde una coincide → vale.
15. Webhook válido → pedido `confirmed`, stock descontado una vez, reserva consumida, `order_payments.paid`, código emitido.
16. El mismo evento dos veces → un solo descuento y un solo código; otro evento de la misma sesión con el pedido ya `confirmed` → 200 sin efecto.
17. `amount_total` o `currency` distintos → sin confirmar, `mismatch`, 200.
18. Pago que llega sin stock o con el pedido caducado → `cancelled`, `refund_pending`, reembolso pedido con su `Idempotency-Key`.
19. `checkout.session.expired` → `cancelled` y reserva liberada; un evento de tipo desconocido → 200 sin efecto.
20. Barrido: un `pending` vencido se cancela si Stripe expira la sesión, y no se cancela si Stripe dice que se completó.
21. F-04: las 7 pruebas del informe en `test_contract_throttle.py` (CF-Connecting-IP gana; dos CF distintas con la misma última XFF no comparten contador; sin CF, la última XFF como hoy; la izquierda nunca gana; sin proxy, `REMOTE_ADDR`; IPv6 por /64; valor inválido → siguiente fuente).
22. Comportamiento previo intacto: el carrito (`carrito.pedido`) y `cotizar` siguen respondiendo igual (una prueba por comando que comparte el código tocado).
23. SQL: `reserve_order_stock` y el nuevo `set_order_status` (concurrencia por id ascendente, reservas de otros pedidos, consumo y liberación); `anon` y `authenticated` sin EXECUTE ni SELECT en las tablas nuevas; `relrowsecurity` activado.

### T10

1. Sin pago confirmado no hay código; tras el webhook hay exactamente uno.
2. La base nunca contiene el código en claro (se busca el texto de 6 dígitos en la fila y no aparece); el HMAC depende del pepper (otro pepper no valida).
3. Código correcto con el pedido en `ready` → `delivered`, `used_at` y `used_by` guardados.
4. Segundo uso → `used`, sin cambio de estado.
5. Cinco códigos incorrectos → `locked`; el sexto, aun correcto, → `locked`; los intentos fallidos quedan guardados.
6. Pasadas 24 h del fin de la ventana → `expired`.
7. Pedido en `confirmed` o `preparing` → `not_ready`.
8. El código de un pedido no vale para otro pedido.
9. Reemitir (solo administrador) invalida el código anterior y pone `attempts = 0`.
10. La página del pedido muestra el código, el QR y el aviso literal "no compartas tu código hasta recibir tu pedido" solo a su dueño; otra sesión recibe 404.
11. El QR decodifica a `CARNI:<folio>:<código>`; el formulario del panel acepta el texto del QR y lo separa.
12. El formulario de recogida exige administrador y CSRF, y tiene su límite de intentos.
13. `delivery.redeem(..., channel='whatsapp')` funciona sin vista ni chatbot (listo para T11).
14. El folio no revela el código ni el id del pedido, y es único.

## 8. Superficie de archivos (para las tandas siguientes)

T9:
- `supabase/migrations/<fecha>_pagos_y_reserva.sql` (nuevo; `order_payments`, `payment_events`, `stock_reservations`, `shop_settings`, `orders.public_ref`, `_order_stock_needs`, `reserve_order_stock`, `set_order_status`) y `supabase/tests/pagos_y_entrega.sql` (nuevo). Commit propio, antes del código.
- `backend/payments/` (app nueva: `apps.py`, `gateway.py` (puerto), `stripe_gateway.py` (adaptador), `checkout.py` (dominio), `webhook.py`, `views.py`, `urls.py`, `models.py` con `managed = False`, `management/commands/expire_unpaid_orders.py`, `tests/`).
- `backend/inventory/pricing.py` (F-46) y su prueba.
- `backend/ventas/throttle.py`, `backend/ventas/tests/test_contract_throttle.py` (F-04).
- `backend/config/settings.py`, `backend/config/settings_test.py`, `backend/config/urls.py`.
- `backend/pyproject.toml` y `backend/uv.lock` (los cambia el comando de Eduardo).
- `docs/contratos/pagos-y-entrega.md` (este) y el diagrama `docs/diagramas/t9-pagos.html`.
- Fuera de mi superficie, de `frontend`: el `fetch` con `X-CSRFToken` y `window.location.assign` en el carrito, y la página `/pedido/<folio>/`.

T10:
- `supabase/migrations/<fecha>_codigo_de_entrega.sql` (nuevo; `order_delivery_codes` y su función de canje) y sus aserciones en `supabase/tests/pagos_y_entrega.sql`.
- `backend/delivery/` (app nueva: `codes.py`, `service.py` con `redeem`, `models.py`, `tests/`), o un módulo dentro de `backend/payments/` si el lead prefiere una sola app.
- `backend/panel/` (la vista de Entregas para la recogida) y su plantilla; el diagrama `docs/diagramas/t10-entrega.html`.

## 9. Supuestos y decisiones para Eduardo

1. **Topes de F-32** (valores propuestos, editables en el panel): total mínimo de la tienda 50.00 MXN; total máximo 20 000.00 MXN; peso máximo por línea de piezas 30 kg. Stripe impone además 10.00 MXN y 0.50 USD de mínimo.
2. **Plazo del pago:** 30 minutos (el mínimo que permite Stripe). Más tiempo aparta la carne más tiempo.
3. **Solo tarjeta en esta entrega.** OXXO y SPEI son pagos asíncronos: la sesión termina sin pago y el dinero puede llegar días después, cuando la reserva de 30 minutos ya venció. Agregarlos pide otra política de reserva. #3362 los mencionaba; S16 dice "Stripe (varias tarjetas)".
4. **Zona de envío:** el cliente elige la zona de una lista del servidor hasta que se decida cómo medir la distancia; mandar direcciones a un servicio de mapas de terceros necesita tu OK.
5. **Ventana de entrega:** 4 h después del pago, hasta que el pedido tenga una ventana elegida por el cliente; el código caduca 24 h después de esa ventana.
6. **Cron de caducidad en Render** (`expire_unpaid_orders`): opcional, porque el evento de Stripe y el barrido ya caducan los pendientes; programarlo es configuración de despliegue.
7. **Dependencias:** `uv add stripe` y `uv add segno` en `backend/`, con red, los corres tú.
8. **Llaves:** `STRIPE_SECRET_KEY` (modo prueba), `STRIPE_WEBHOOK_SECRET` y `DELIVERY_CODE_PEPPER` en `backend/.env`. Para el webhook local: `stripe listen --forward-to localhost:<puerto>/pagos/stripe/webhook/` te da su propio `whsec_…`.
9. **Precio de la web:** se cobra con `close_price` (recomendación §8.3 del contrato de precios); `quote_line` del SQL queda para el panel. Por eso el pedido de Checkout se guarda con una función que recibe las líneas ya cerradas por Django, no con `create_order_web` (que cotiza con `quote_cart` y no conoce los tamaños). La paridad de las dos rutas la sigue fijando `GoldenCaseParityTests`.
10. **PayPal (T9b):** opcional; mismo total, mismo `order_payments` con `provider = 'paypal'`, webhook verificado con la API de verificación de PayPal. Solo si alcanza.

## 10. Migración escrita: `20261126000002_pagos_y_entrega.sql` (T9 y T10 juntos)

Escrita, NO aplicada. Probada en la base desechable de `supabase/tests/correr.sh`
(`supabase/tests/pagos_y_entrega.sql`, 79 aserciones). Una sola migración en vez de las dos de la §8.
No agrega estados de pedido. Tablas de la §5 con RLS, sin políticas para `anon` ni `authenticated`;
`django` lee todas y edita solo `shop_settings`. Valores por omisión de `shop_settings`: los de la §9
(50.00 / 20 000.00 MXN, 30 kg, 30 min, 4 h).

Funciones (todas `SECURITY DEFINER`, `search_path ''`, EXECUTE solo `django`). Firma exacta y resultado:

| Función | Devuelve | Notas |
|---|---|---|
| `reserve_order_stock(p_order_id uuid, p_expires_at timestamptz)` | `integer` filas | pedido `pending`; expira entre ahora y 24 h (`invalid_expiry`); reemplaza las reservas abiertas del mismo pedido; `insufficient_stock` si no alcanza. |
| `open_order_payment(p_order_id uuid, p_provider text, p_amount_minor bigint, p_currency text)` | `bigint` id | `p_currency` en minúsculas y igual a la del pedido; el monto debe ser `orders.total` (o `total_usd`) × 100, si no `amount_mismatch`. |
| `attach_checkout_session(p_order_id uuid, p_session_id text, p_expires_at timestamptz)` | `void` | idempotente con la misma sesión; otra sesión: `session_already_set`. Reemplazada en `20261126000003` (misma firma y permisos): plazo entre ahora y 24 h (`invalid_expiry`), y mueve las reservas abiertas del pedido `pending` a ese plazo (§2.4). |
| `record_payment_event(p_event_id text, p_type text, p_order_id uuid)` | `boolean` (nuevo) | para los eventos que solo se registran. |
| `confirm_order_payment(p_event_id text, p_session_id text, p_order_id uuid, p_amount_minor bigint, p_currency text, p_payment_intent text)` | `text`: `duplicate_event`, `unknown_session`, `already_processed`, `mismatch`, `paid`, `refund_pending` | registra el evento, bloquea el pago y el pedido, llama `set_order_status(..., 'confirmed', 'stripe')`. Con `refund_pending`, Django reembolsa después y llama `settle_refund`. También devuelve `refund_pending` cuando el pago llega con el pedido ya cancelado o el pago ya `expired` ("lo mismo si el pago llega cuando el pedido ya caducó"). El código de entrega lo emite Django en la misma transacción con `issue_delivery_code`. |
| `expire_order_payment(p_event_id text, p_session_id text)` | `text`: `duplicate_event`, `unknown_session`, `already_processed`, `expired` | `p_event_id` NULL para el barrido (§2.7). |
| `abandon_order_payment(p_order_id uuid)` | `text`: `unknown_order`, `has_session`, `already_processed`, `expired` | §2.5: Stripe falló o no respondió y el pago quedó `open` sin sesión; cancela el pedido (libera la reserva) y deja el pago `expired`. Con sesión, usar `expire_order_payment`. |
| `settle_refund(p_order_id uuid)` | `text`: `refunded`, `not_pending` | |
| `record_refund_result(p_refund_id bigint, p_provider_refund_id text, p_status text, p_failure_code text)` (`20261128000005`, `20261229000004`) | `text`: `recorded`, `reversed`, `already_recorded`, `unknown_refund` | Lo que contestó Stripe de una devolución pedida desde el panel. `reversed`: había salido bien y días después el banco regresó el dinero (`refund.failed`); la devolución queda como fallida, el pago vuelve a contar como cobrado, el pedido sigue cancelado e Inicio lo avisa. Una fallida es definitiva: se pide otra. |
| `note_payment_attempt(p_order_id uuid)` (`20261126000005`) | `text`: `noted`, `not_found` | Solo sube `updated_at` de un pago `open` o `refund_pending`, para que el barrido (§2.7, `ORDER BY updated_at, id`, índice `idx_order_payments_sweep`) deje atrás la fila que falló. No cambia estados; se puede repetir. |
| `issue_delivery_code(p_order_id uuid, p_code_hmac bytea, p_nonce bytea, p_expires_at timestamptz)` | `void` | HMAC de 32 bytes y nonce de 16; pedido `confirmed`, `preparing` o `ready` (si no, `order_not_payable`). Reemitir reinicia intentos, bloqueo y uso. El pepper nunca llega a la base. |
| `redeem_delivery_code(p_order_id uuid, p_code_hmac bytea, p_actor text, p_channel text)` | `jsonb` `{"result": ...}` y `attempts_left` si `wrong` | orden: `not_found`, `used`, `locked`, `expired`, `not_ready`, `wrong`, `ok`; `p_channel` en `counter` o `whatsapp`. Un fallo se guarda; al quinto, `locked`. `ok` pasa el pedido a `delivered`. |

**Cambio al contrato §6.2:** la comparación del HMAC se hace dentro de `redeem_delivery_code`, no con
`hmac.compare_digest` en Django: Django busca el pedido por `public_ref`, calcula
`HMAC(pepper, "verify|" + order_id + "|" + código)` y lo pasa. Comparar dos salidas de HMAC sin conocer
el pepper no da nada aprovechable por tiempo, y así `django` no necesita permiso de escritura sobre la tabla.

`set_order_status`: `pending → confirmed` toma el reparto de `_order_stock_needs` (stock menos reservas
activas de otros pedidos, gracia de 10 min) y consume las reservas propias; cualquier `cancelled` libera
las abiertas. Mismos estados, errores y orden de bloqueo.

### 10.1 Pedido de Checkout: `20261126000003_pedido_de_checkout.sql`

Escrita, NO aplicada (`supabase/tests/pedido_de_checkout.sql`, 48 aserciones). Es la "transacción 1" de la §2.5
en una sola llamada: crea el pedido `pending` (`payment_method = 'tarjeta'`) con las líneas que cerró Django
(§9 punto 9, sin volver a cotizar), reserva hasta `now() + shop_settings.checkout_minutes` y abre `order_payments`.

`create_order_checkout(p_lines jsonb, p_shipping_mxn numeric, p_currency text, p_fx_rate numeric,
p_customer_name text, p_customer_phone text, p_user_id uuid, p_delivery_type text, p_delivery_address jsonb,
p_notes text, p_channel text, p_provider text)` → `jsonb` `{order_id, public_ref, total_mxn, total_usd,
amount_minor, currency, expires_at, checkout_minutes}`. `expires_at` es el plazo provisional de la reserva;
`checkout_minutes` le sirve a Django para contar el plazo real desde la creación de la sesión (§2.4).

- Línea: `{product_id, sale_mode (money|weight|pieces), quantity_kg, pieces, unit_price, line_total_mxn,
  discount_mxn, note ≤ 150}`; de 1 a 50 líneas; montos al centavo y pesos al gramo, sin `NaN`.
- La base no recotiza: revisa producto activo, modo permitido, total = suma de `line_total_mxn` + envío,
  topes de `shop_settings` y, en USD, `total_usd = round(total / tasa, 2)` (mínimo 0.50).
- Mínimo por tipo de entrega (`20261126000006_minimo_por_entrega.sql`): los productos (sin envío) deben llegar a
  `store_settings.min_order_pickup` o `min_order_delivery` según `p_delivery_type`, la misma regla de `_create_order`
  (el mínimo de la tienda es el de `store_settings`). Lo cobrado conserva solo los pisos de Stripe: 10.00 MXN y 0.50 USD.
  Todos fallan con `below_minimum_order`. `shop_settings.order_min_mxn` ya no lo lee ninguna función: queda sin uso
  (borrar la columna es otro paso, revisado aparte). `django` tiene `SELECT` sobre `store_settings`.
- `p_channel` en `web` o `whatsapp`; nombre siempre; teléfono obligatorio sin cuenta; tope de 3 pendientes
  por teléfono con la misma llave de bloqueo que `create_order_web`.
- Códigos: `invalid_items`, `invalid_customer_name`, `invalid_customer_phone`, `invalid_customer`,
  `invalid_channel`, `invalid_delivery_type`, `invalid_address`, `notes_too_long`, `invalid_currency`,
  `too_many_pending`, `product_not_found`, `sale_mode_not_allowed`, `line_too_heavy`, `below_minimum_order`,
  `above_maximum_order`, `insufficient_stock`.
- `public_ref` sale en la respuesta: arma `success_url` con él antes de crear la sesión (`attach_checkout_session` no lo devuelve; no hace falta).
- Después: Stripe con el plazo de `session_deadline` y `amount_minor`, luego `attach_checkout_session` con ese mismo
  plazo, que lo guarda en el pago y mueve ahí las reservas abiertas (bloquea el pago y luego el pedido).

### 10.2 El barrido endurecido (`backend/ventas/payments/sweep.py`)

Regla de Eduardo: "Nunca queda dinero cobrado sin pedido".

- **Webhook perdido.** Una sesión que Stripe reporta `complete` mientras nuestro pago sigue `open` ya no solo se cuenta: se concilia con el mismo camino que el webhook (`webhook.settle_paid_session`), con el id de evento `sweep-<session_id>`. Así queda idempotente: un segundo barrido, o el evento real que llega tarde, da `duplicate_event` o `already_processed`. Resultados posibles:
  - `paid`: el pedido queda confirmado;
  - `refund_pending`: se pide el reembolso (`refund-<payment_intent>`) y se liquida con `settle_refund`;
  - `mismatch`: se registra un error y el cobro queda para revisión.

  Entran también los pagos abiertos de un pedido que se canceló mientras se pagaba.
- **Presupuesto.**
  - El barrido corre en `POST /pagos/checkout/` solo después de que el cuerpo y el cliente validan.
  - Hace a lo más `REQUEST_STRIPE_CALLS = 3` llamadas a Stripe por petición; lo que queda sin intentar se reporta como `skipped`.
  - El comando `expire_unpaid_orders` no tiene tope.
  - El reembolso inmediato de una sesión conciliada usa el mismo camino que el webhook y no descuenta del presupuesto: es raro y es dinero que se debe.
- **Rotación.** Cada fila se intenta una sola vez por corrida; una negativa HTTP no se repite en la misma corrida. Una fila que Stripe no resolvió llama a `note_payment_attempt(order_id)`, una puerta nueva pedida al lead de base de datos para `20261126000005`, que toca `updated_at`.
  - Las filas nunca intentadas van en orden de vencimiento.
  - Una fila ya intentada (con `updated_at` posterior a su vencimiento) espera detrás de las demás, en el orden en que se intentó.
- **Reembolso sin `payment_intent`.** Un `refund_pending` sin `payment_intent_id` se registra con nivel error y cuenta en `report.manual`: hay que reembolsarlo a mano. El webhook hace lo mismo cuando la sesión no trae `payment_intent`. Nunca se salta en silencio.
