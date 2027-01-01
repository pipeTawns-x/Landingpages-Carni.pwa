# Carni-mvp — MVP Frontend + Arquitectura Objetivo

![Banner Carni-mvp](public/img/recursos_web/banercarnimvp.png)

> Primera versión navegable de la tienda de Carnicería El Señor de La Misericordia, con backend real y frontend moderno. Landing rediseñada, catálogo, autenticación, carrito con persistencia, dashboard de administración y PWA, todo contra una base Supabase con RLS, triggers y funciones transaccionales. Este README documenta también la arquitectura objetivo, **sin vender como implementado lo que todavía es hoja de ruta** — cada tabla distingue lo que existe de lo que falta.

[![Estado](https://img.shields.io/badge/Estado-v1%20navegable-blue)](https://github.com/pipeTawns-x/Landingpages-Carni.pwa)
[![Stack](https://img.shields.io/badge/Stack-Vite%207%20%7C%20React%2018%20%7C%20TypeScript%20%7C%20SCSS%207--1%20%7C%20Supabase-orange)](https://github.com/pipeTawns-x/Landingpages-Carni.pwa)
[![PWA](https://img.shields.io/badge/PWA-Ready-green)](manifest.json)
[![Responsive](https://img.shields.io/badge/Responsive-375%E2%86%92768%E2%86%921440-brightgreen)](https://github.com/pipeTawns-x/Landingpages-Carni.pwa)
[![Branch](https://img.shields.io/badge/Branch-practicas--ebac-purple)](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/practicas-ebac)

## 📚 Rama `practicas-ebac`: las prácticas del curso, dentro del producto real

Esta rama guarda las entregas del curso «Profesión: Desarrollador Full Stack Python» de EBAC. Cada práctica se resuelve dentro de la tienda real de Carnicería El Señor de La Misericordia: el enunciado se cumple al pie de la letra y, además, se muestra funcionando con datos y reglas de un negocio real.

### Cómo se trabaja con las ramas

```text
frontend ─┐
          ├──► pruebas ──┬──► practicas-ebac   las entregas del curso (esta rama)
backend ──┘              └──► main             el producto que se publica
```

| Rama | Qué guarda | Tono de su README |
|---|---|---|
| `frontend` | Plantillas, React, Tailwind, PWA | Tono de especialista de frontend |
| `backend` | Django, Supabase, seguridad | Tono de especialista de backend |
| `pruebas` | La integración de los dos, antes de salir | Informal, de taller |
| `practicas-ebac` | Las entregas del curso | Educativo |
| `main` | El producto | Equipo de producto |

Cada departamento tiene un agente de IA que hace su parte: `carni-frontend-specialist`, `carni-node-backend-planner`, `security-guardian` y `guardian-de-datos`. `carni-orchestrator` los coordina. Las personas deciden, los agentes ejecutan y dejan evidencia, y cada tarea grande tiene su bitácora en `odd/tasks/`.

Lo que existe solo para cumplir una consigna se queda en esta rama; solo lo que sirve al negocio llega a `main`.

### Una etiqueta por entrega

Cada práctica tiene su etiqueta, para que su revisión apunte siempre a la misma versión aunque la rama siga avanzando. Cada una usa lo que dejó la anterior, y cada sección termina con las funciones futuras: lo que todavía no existe.

| Práctica | Etiqueta | Qué le agrega a la tienda |
|---|---|---|
| M16 · Vistas | [`ebac-m16`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m16) | La venta de mostrador: buscar, agregar al carrito y cobrar. |
| M17 · Modelos | [`ebac-m17`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m17) | Cada venta cobrada deja su ticket y su orden. |
| M18 · Admin | [`ebac-m18`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m18) | Quien desarrolla revisa órdenes y tickets en `/admin/`, sin poder alterarlos. |
| M19 · Gráfica | [`ebac-m19`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m19) | Qué cortes se venden más, por hora, día, semana, mes, seis meses o año: tarjetas, barras, media luna y mosaico, con React y Motion. |
| M20 · Formularios | [`ebac-m20`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m20) | Registro de clientes nuevos en el mostrador. |
| M21 · Plantillas | [`ebac-m21`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m21) | La comanda que imprime la mesa de corte. |
| M22 · API REST | [`ebac-m22`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m22) | El catálogo se lee y se cambia por una API. |
| M23 · Django REST Framework | [`ebac-m23`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m23) | La API pasa a un ViewSet y cambia un solo campo. |
| M24 · Paginación | [`ebac-m24`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m24) | El catálogo llega en charolas de 12 con cursor, sin números de página. |
| M25 · Autenticación | [`ebac-m25`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m25) | Cada quien entra con su cuenta y ve solo lo suyo; quien trabaja en la tienda ve los pedidos que le tocan, sin dinero. |
| M26 · Web scraping | [`ebac-m26`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m26) | Un lector recorre las páginas públicas de nuestra tienda y de ahí contesta el asistente, con las reglas de Django antes del modelo. |
| Proyecto 4 · Usuarios y productos | [`ebac-proyecto-4`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-proyecto-4) | Los modelos de las personas y de lo que se vende, con sus migraciones. |
| Proyecto 5 · E-commerce completo (M27) | [`ebac-m27`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m27) | «Mi cuenta» en React: compras, puntos, asistente, datos y direcciones en una ventana sobre cualquier página. |
| M29 · Introducción a SQL | [`ebac-m29`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m29) | El catálogo se filtra por precio y se ordena por el más barato, el más caro o lo más nuevo. |
| M30 · Creación y manipulación de tablas | [`ebac-m30`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m30) | El corte de caja: la dueña cuenta lo que hay, la página dice si cuadra, falta o sobra, y queda guardado. |
| M31 · Relacionar tablas | [`ebac-m31`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m31) | El corte de caja sabe qué ventas le tocan: ninguna entra dos veces, lo cancelado después se resta y lo pagado en línea va aparte. |
| M32 · Agregación y funciones de ventana | [`ebac-m32`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m32) | El corte de caja dice cómo pagaron y quién cobró, con su lugar y su parte del total. |
| M33 · Subconsultas, CTE y tablas temporales | [`ebac-m33`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m33) | Cada corte de caja se compara con los cuatro anteriores del mismo día de la semana. |
| M34 · Vistas, funciones y procedimientos | [`ebac-m34`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m34) | El buscador entiende sin acentos: «carbon» encuentra «Carbón de Mezquite». |
| M35 · Respaldo, restauración y permisos | [`ebac-m35`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m35) | Un respaldo de la base que se restaura aparte y se compara solo, un usuario que solo lee y los cortes de caja en una hoja para Excel. |
| M36 · Diseño de la base de datos | [`ebac-m36`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m36) | La solicitud del negocio, el diagrama entidad-relación en tercera forma normal y los proveedores en su propia tabla: el panel ya dice a quién se le compra. |

Lo que la rama agrega después de una entrega no mueve su etiqueta. Hoy son tres funciones, cada una con sus propios commits: [los paquetes que se arman desde el administrador](#paquetes), hasta `paquetes-administrador`, [el panel en nueve vistas](#panel-nueve-vistas), hasta `panel-nueve-vistas`, y [el folio del día](#folio), en `64ac27b8`.

Dos fallas que ya iban en etiquetas entregadas se corrigieron en la rama, y esas etiquetas se quedan como se entregaron:

- **Alta de trabajadores** (M25, Proyecto 4, M27 y de la M29 a la M36): se buscaba a la persona por un teléfono que cualquiera puede escribir en su perfil. Ahora cuenta solo el teléfono comprobado con un código por SMS.
- **Bolsa** (desde la M16): al volver a abrir un pedido ya pagado se vaciaba la bolsa que la clienta había empezado después. Ahora cada pago vacía solo la suya.

El mapa de estas entregas está en [la API de la tienda: quién pregunta y quién contesta](docs/diagramas/exportes/api-tienda.png), y el de todo el proyecto, en [la arquitectura de hoy](docs/diagramas/exportes/arquitectura.png). Los interactivos y sus fuentes viven en [`docs/diagramas/`](docs/diagramas/README.md).

## Práctica M16 · Vistas del e-commerce — dónde se cumple cada punto

El enunciado pide armar las vistas de un e-commerce en una app `ventas`: listar productos, agregar al carrito y procesar el pedido, con una plantilla `ventas/ventas.html` que use el lenguaje de plantillas de Django, URLs con nombre, y probar todo con datos dinámicos. En la carnicería, esa app es la venta de mostrador del panel de administración: la persona empleada busca un corte, lo agrega al carrito y registra el pedido del cliente.

| Punto del enunciado | Dónde se cumple |
|---|---|
| `views.py` dentro de la app `ventas` | [`backend/ventas/views/`](backend/ventas/views/), un módulo por tema; la venta está en `mostrador.py`. |
| Vista que muestra la lista de productos | `nueva`, [`mostrador.py:64`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m16/backend/ventas/views/mostrador.py#L64): responde con `render` y `ventas/ventas.html`. |
| Vista que agrega productos al carrito | `carrito_agregar`, [`mostrador.py:97`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m16/backend/ventas/views/mostrador.py#L97): guarda la línea y hace `redirect("ventas:nueva")`. |
| Vistas para cambiar o quitar una línea | `carrito_actualizar` ([`:105`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m16/backend/ventas/views/mostrador.py#L105)) y `carrito_quitar` ([`:116`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m16/backend/ventas/views/mostrador.py#L116)). |
| Vista que procesa el pedido | `procesar`, [`mostrador.py:126`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m16/backend/ventas/views/mostrador.py#L126): valida el formulario y redirige al detalle del pedido, o vuelve a mostrar la plantilla con los errores. |
| `render`, `redirect` y respuestas HTTP | `render` y `redirect` en `mostrador.py`; `HttpResponsePermanentRedirect` en [`views/comun.py:44`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m16/backend/ventas/views/comun.py#L44). |
| Plantilla `templates/ventas/ventas.html` | [`backend/ventas/templates/ventas/ventas.html`](backend/ventas/templates/ventas/ventas.html). |
| Lista de productos con el lenguaje de plantillas | `{% for product in page_obj %}`, [`ventas.html:32`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m16/backend/ventas/templates/ventas/ventas.html#L32). |
| Carrito de compras | `{% for row in rows %}`, [`ventas.html:86`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m16/backend/ventas/templates/ventas/ventas.html#L86). |
| Formulario de pedido | `{% url 'ventas:procesar' %}`, [`ventas.html:147`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m16/backend/ventas/templates/ventas/ventas.html#L147). |
| `urls.py` con URLs con nombre | [`backend/ventas/urls.py`](backend/ventas/urls.py): `app_name = "ventas"` (línea 7) y `nueva`, `carrito_agregar`, `carrito_actualizar`, `carrito_quitar`, `procesar` (líneas 31 a 41). |
| Las URLs se usan por nombre en la plantilla | `{% url 'ventas:carrito_agregar' product.pk %}`, [`ventas.html:38`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m16/backend/ventas/templates/ventas/ventas.html#L38). |
| Prueba y depuración | [`backend/ventas/tests/test_sale.py`](backend/ventas/tests/test_sale.py): 61 pruebas de la venta, entre ellas `assertTemplateUsed(response, "ventas/ventas.html")` (línea 69). |

### Más allá del mínimo

- El precio nunca lo decide la pantalla. El carrito de sesión guarda solo lo pedido (producto, modo y cantidad); los precios y el total los calcula Postgres a través de [`backend/ventas/services.py`](backend/ventas/services.py).
- Cada POST lleva `{% csrf_token %}` ([`ventas.html:39`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m16/backend/ventas/templates/ventas/ventas.html#L39)), y cada ruta del panel pasa por `panel_admin_required` ([`mostrador.py:62`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m16/backend/ventas/views/mostrador.py#L62)).
- La misma app también sirve la tienda pública: el catálogo en `/productos/`, la ficha en `/productos/<id>/` y la bolsa del cliente, en [`views/productos.py`](backend/ventas/views/productos.py) y [`views/carrito.py`](backend/ventas/views/carrito.py).

### Cómo comprobarlo

```bash
cd backend
uv run python manage.py test ventas.tests.test_sale
```

Las pruebas corren sobre SQLite en memoria, con llaves de relleno, sin tocar una base real. El CI de GitHub corre la suite completa en `main`, `frontend`, `backend`, `pruebas` y en cada pull request; en esta rama se corre en local.

<a id="m17"></a>

## Práctica M17 · Modelos del e-commerce — dónde se cumple cada punto

El enunciado pide cinco aplicaciones, `order_manager`, `address`, `billing_profile`, `cart` y `product`, con sus modelos y sus migraciones. En la carnicería continúan la venta de la M16: cuando se cobra un carrito, Django guarda el ticket de esa venta y su orden.

| Punto del enunciado | Dónde se cumple |
|---|---|
| Crear las cinco aplicaciones | [`order_manager`](backend/order_manager/), [`address`](backend/address/), [`billing_profile`](backend/billing_profile/), [`cart`](backend/cart/) y [`product`](backend/product/), registradas en `INSTALLED_APPS` ([`settings.py:79`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/config/settings.py#L79)). |
| `Order`: uno a uno con `Cart` | `cart`, [`order_manager/models.py:18`](backend/order_manager/models.py#L18). En la etiqueta `ebac-m17` iba en cascada; hoy un ticket cobrado no se puede borrar (`PROTECT`), porque se llevaría la venta. |
| `Order`: `total` decimal (10, 2) y `created_at` automático | [`order_manager/models.py:19`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/order_manager/models.py#L19) y [`:25`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/order_manager/models.py#L25). |
| `Cart`: un usuario y varios productos | `user` ([`cart/models.py:38`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/cart/models.py#L38)) y `products`, muchos a muchos ([`:41`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/cart/models.py#L41)). |
| `Product`: `name`, `description` y `price` | [`product/models.py:12`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/product/models.py#L12); `price` está en [`:31`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/product/models.py#L31). |
| `Address`: calle (100), ciudad, estado y país (50) y código postal (10) | [`address/models.py:11`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/address/models.py#L11), campos en las líneas 13 a 17. |
| `BillingProfile`: un usuario y una dirección | `user` ([`billing_profile/models.py:13`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/billing_profile/models.py#L13)) y `address` ([`:17`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/billing_profile/models.py#L17)). |
| `makemigrations` | Una migración inicial por aplicación, por ejemplo [`order_manager/migrations/0001_initial.py`](backend/order_manager/migrations/0001_initial.py) y [`cart/migrations/0001_initial.py`](backend/cart/migrations/0001_initial.py). |
| `migrate` | La suite las aplica desde cero en SQLite en cada corrida, y [`test_schema.py:41`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/order_manager/tests/test_schema.py#L41) falla si un modelo cambia sin su migración. |

### Cómo quedan los modelos

```mermaid
erDiagram
    CART ||--o| ORDER : "deja una"
    CART ||--o{ CART_ITEM : "lleva"
    PRODUCT ||--o{ CART_ITEM : "se vende en"
    USER ||--o{ CART : "cobra"
    USER ||--o{ BILLING_PROFILE : "factura con"
    ADDRESS ||--o{ BILLING_PROFILE : "es la de"
    CART {
        bigint id PK
        int user_id FK "quien cobra"
    }
    CART_ITEM {
        bigint cart_id FK
        bigint product_id FK
        decimal quantity "10,3: kilos o piezas"
        string sale_mode "dinero, peso o piezas"
    }
    ORDER {
        bigint cart_id FK "uno a uno"
        decimal total "10,2"
        datetime created_at
        uuid supabase_order_id UK "folio real"
    }
    PRODUCT {
        string name
        string description
        decimal price "el del catálogo real"
    }
    ADDRESS {
        string street
        string city
        string state
        string country
        string postal_code
    }
    BILLING_PROFILE {
        int user_id FK
        bigint address_id FK
    }
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Modelo proxy | [`product/models.py:26`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/product/models.py#L26) | La tienda ya tiene su tabla de productos. Una segunda tendría dos precios para el mismo corte. |
| Tabla intermedia con datos | [`cart/models.py:53`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/cart/models.py#L53) | El muchos a muchos guarda cuánto se vendió y cómo: por dinero, por peso o por piezas. |
| Capa de servicio | [`services.py:83`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/order_manager/services.py#L83) | La vista cobra; el servicio guarda el ticket, sus renglones y su orden en una sola transacción. |
| Clave de idempotencia | [`order_manager/models.py:28`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/order_manager/models.py#L28) | Un pedido real deja una sola orden, aunque la petición llegue dos veces. |

### Más allá del mínimo

- Los modelos se usan: la venta de la M16 llama al servicio al cobrar ([`mostrador.py:151`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/ventas/views/mostrador.py#L151)). Si algo falla al guardar, la venta ya está hecha y no se cobra dos veces.
- El dinero va en `Decimal(10, 2)` y los kilos en `Decimal(10, 3)`, nunca en `float`.
- La base rechaza lo imposible: totales negativos, cantidades en cero y el mismo producto dos veces en un ticket ([`order_manager/models.py:36`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/order_manager/models.py#L36) y [`cart/models.py:88`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m17/backend/cart/models.py#L88)).

### Cómo comprobarlo

```bash
cd backend
DJANGO_SETTINGS_MODULE=config.settings_test uv run python manage.py makemigrations --check --dry-run address billing_profile product cart order_manager
uv run python manage.py test address billing_profile product cart order_manager
```

### Funciones futuras

Quedan fuera de esta entrega: facturar (CFDI), que usará `Address` y `BillingProfile`, y dejar un ticket en espera para atender a otra persona.

<a id="m18"></a>

## Práctica M18 · Modelos en el Django Admin — dónde se cumple cada punto

El enunciado pide el modelo de la orden, sus migraciones y su registro en el Django Admin. En la carnicería, la administradora abre una orden y ve qué se cobró y quién lo cobró, pero no puede cambiarlo: una venta cobrada es evidencia.

| Punto del enunciado | Dónde se cumple |
|---|---|
| Aplicación y modelo `Order` | [`backend/order_manager/`](backend/order_manager/), de la M17: [`order_manager/models.py:15`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m18/backend/order_manager/models.py#L15). |
| Migraciones | [`order_manager/migrations/0001_initial.py`](backend/order_manager/migrations/0001_initial.py). |
| `admin.site.register(Order)` | [`order_manager/admin.py:34`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m18/backend/order_manager/admin.py#L34). El enunciado dice `orders/admin.py`; aquí la aplicación se llama `order_manager`, el nombre que fijó la M17. |
| Registro de los demás modelos | `Cart` con sus renglones ([`cart/admin.py:33`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m18/backend/cart/admin.py#L33)), `Product` ([`product/admin.py:14`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m18/backend/product/admin.py#L14)), `Address` ([`address/admin.py:9`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m18/backend/address/admin.py#L9)) y `BillingProfile` ([`billing_profile/admin.py:9`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m18/backend/billing_profile/admin.py#L9)). |
| Probar el registro | [`order_manager/tests/test_admin.py`](backend/order_manager/tests/test_admin.py): 24 pruebas que abren cada lista y cada ficha. |

### Qué puede hacer la administradora

```mermaid
flowchart LR
    duena(["Administradora"]) --> admin["/admin/"]
    admin --> orden["Order<br/>se consulta, no se cambia"]
    admin --> ticket["Cart y sus renglones<br/>se cierra al cobrarse"]
    admin --> producto["Product<br/>solo consulta"]
    admin --> pedido["PanelOrder, el pedido real<br/>solo consulta"]
    admin --> datos["Address y BillingProfile"]
    orden -- "uno a uno" --> ticket
    ticket -- "vende" --> producto
    pedido --> mascara["mask_phone<br/>•••• 4567"]
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Permisos por objeto | [`cart/admin.py:12`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m18/backend/cart/admin.py#L12) y [`:42`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m18/backend/cart/admin.py#L42) | Un ticket sin cobrar se corrige; uno cobrado ya no, ni siquiera por un superusuario. |
| Lista de permitidos | [`ventas/admin.py:16`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m18/backend/ventas/admin.py#L16) | El pedido real muestra solo las columnas elegidas; una columna nueva no aparece sola. |
| Máscara de datos personales | [`masks.py:9`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m18/backend/ventas/masks.py#L9) | El teléfono se reconoce por sus cuatro últimos dígitos y nunca se ve completo. |

### Más allá del mínimo

- La lista de órdenes filtra por día y busca por el folio del pedido ([`order_manager/admin.py:15`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m18/backend/order_manager/admin.py#L15) y [`:17`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m18/backend/order_manager/admin.py#L17)).
- El pedido real de la tienda se ve en modo de solo lectura, sin nombre, dirección ni notas ([`ventas/admin.py:37`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m18/backend/ventas/admin.py#L37)).
- Las listas no hacen una consulta por renglón: cada una declara `list_select_related`.

### Cómo comprobarlo

```bash
cd backend
uv run python manage.py test order_manager.tests.test_admin ventas.tests.test_masks
```

### Funciones futuras

Queda fuera de esta entrega ver, también en modo de consulta, los pagos, los reembolsos y los movimientos de inventario de cada pedido.

<a id="m19"></a>

## Práctica M19 · Gráfica de ventas — dónde se cumple cada punto

El enunciado pide visualizar las ventas con Chart.js: una vista que responda a Ajax, una plantilla con `<canvas>` y JavaScript que pida los datos y los dibuje. En la carnicería la gráfica contesta una pregunta del negocio: «¿Qué cortes se venden más?», por hora, día, semana, mes, seis meses o año.

El resultado que pide la práctica se cumple igual —una vista con `get()` que responde a Ajax, una URL, una plantilla y JavaScript que pide los datos con un GET y los dibuja, revisado con las herramientas del navegador—, pero **sin Chart.js ni `<canvas>`**: lo que dibuja es una isla de React animada con Motion, que ya estaban en `package.json` (no se agregó ninguna dependencia). La misma isla aparece en dos páginas: completa en «Ventas por corte» y resumida en el inicio del panel.

| Pieza | Qué contesta |
|---|---|
| Seis temporalidades, con flechas | Cuánto junta cada barra. Las flechas caminan al periodo anterior y al siguiente; «Hoy» regresa. |
| Cuatro tarjetas: ingresos, kilos, pedidos y piezas | Cuánto se vendió y cuánto cambió contra el periodo anterior. Son también el selector: al elegir una, todo el tablero se mide con ella. |
| Barras de ventas | Cuándo se vendió más. La mejor va en rojo; la que todavía corre va rayada, porque no termina. |
| Tarjeta con foto (en «Ventas por corte») | Cuál es el corte que más se vende, cuánto pesa en el total y cuál es el que menos. |
| Media luna | Por dónde compran: mostrador, tienda en línea o WhatsApp. |
| Mosaico | Qué parte del total es cada corte: el área de la loseta es su porcentaje. Al medir en pedidos cambia por una lista de barras, porque un pedido lleva varios cortes y las partes suman más de cien. |
| Mapa de horas y «Quién compra» (en el inicio) | A qué hora y qué día compran; cuántos clientes son nuevos, cómo reciben su pedido y cuánto gastan. |
| Lista de cortes y tabla | El detalle, de más a menos o al revés, con foto y enlace a cada producto. |

La forma viene de dos referencias: [Fernly](https://21st.dev/@codeandchill/components/fernly-project-dashboard) (tarjeta principal llena, barras gruesas y media luna) y [Grid Chart Split](https://jitter.video/template/grid-chart-split/) (mosaico por participación). El código y los colores son propios.

| Punto del enunciado | Dónde se cumple |
|---|---|
| Incluir Chart.js | No se incluye, a propósito (ver «Qué cambia respecto a Chart.js»). Lo reemplazan React y Motion, de npm: la isla se monta en [`grafica-ventas.tsx:6`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/entry/grafica-ventas.tsx#L6) y [`GraficaVentas.tsx:267`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/GraficaVentas.tsx#L267) abre `LazyMotion`. |
| Vista de ventas en `views.py` | `VentasPorCorteView`, [`views/grafica.py:405`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/backend/ventas/views/grafica.py#L405). |
| Su `get()` responde a la petición Ajax | `get`, [`views/grafica.py:419`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/backend/ventas/views/grafica.py#L419); si la petición es Ajax, contesta `JsonResponse` ([`:433`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/backend/ventas/views/grafica.py#L433)). |
| URL en `urls.py` | `ventas:grafica`, [`ventas/urls.py:53`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/backend/ventas/urls.py#L53). |
| Plantilla HTML con `<canvas>` | [`grafica_ventas.html:39`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/backend/ventas/templates/ventas/grafica_ventas.html#L39): el lugar vacío de la isla, y debajo la tabla con su total ([`:65`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/backend/ventas/templates/ventas/grafica_ventas.html#L65)). En el inicio del panel, [`inicio.html:111`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/backend/ventas/templates/ventas/inicio.html#L111). No hay `<canvas>`. |
| JavaScript que pide los datos con Ajax por GET | `pedirVentas`, [`api.ts:31`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/api.ts#L31) (el `fetch` está en [`:38`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/api.ts#L38)); lo llama [`GraficaVentas.tsx:189`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/GraficaVentas.tsx#L189). |
| Dibujar la gráfica | Las barras ([`BarrasDeVentas.tsx:90`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/BarrasDeVentas.tsx#L90)), la media luna ([`MediaLuna.tsx:24`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/MediaLuna.tsx#L24)), el mosaico ([`Mosaico.tsx:82`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/Mosaico.tsx#L82)), las tarjetas ([`TarjetaMedida.tsx:36`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/TarjetaMedida.tsx#L36), [`TarjetaLider.tsx:21`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/TarjetaLider.tsx#L21)), el mapa de horas ([`MapaDeHoras.tsx:33`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/MapaDeHoras.tsx#L33)), la lista ([`ListaDeCortes.tsx:27`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/ListaDeCortes.tsx#L27)) y la tabla ([`TablaDeVentas.tsx:14`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/TablaDeVentas.tsx#L14)). |
| Probar y depurar | [`test_grafica.py`](backend/ventas/tests/test_grafica.py#L1): 90 pruebas del servidor; [`src/ventas/__tests__/`](src/ventas/__tests__/): 229 pruebas de la isla; y las dos páginas revisadas con las herramientas del navegador (consola y red). |

### Qué cambia respecto a Chart.js, punto por punto

| Con Chart.js | Con React y Motion | Por qué |
|---|---|---|
| Un `<canvas>` en la plantilla. | Un lugar vacío (`data-grafica-isla`) donde React monta el tablero. | Un canvas se puede hacer accesible, pero hay que escribirle aparte el contenido alternativo y el manejo del teclado. Aquí las barras y las losetas son HTML, y la media luna es SVG con su lista de cifras al lado. |
| `import … from 'chart.js'`. | `import { m, LazyMotion } from 'motion/react'`. | Motion ya estaba en el proyecto; no hay dependencia nueva que mantener ni que revisar. |
| La librería dibuja las barras. | Cada barra es un botón que crece desde la base hasta su altura, medida contra la mejor. | Con el puntero, el dedo o las flechas del teclado dice cuándo fue, los ingresos, los kilos y los pedidos ([`BarrasDeVentas.tsx:138`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/BarrasDeVentas.tsx#L138)). Con «reducir movimiento» del sistema aparece ya completa. |
| Dos botones: kilos y pesos. | Cuatro medidas, dos órdenes y seis temporalidades, todos botones de radio nativos. | El teclado y las flechas funcionan sin código propio. |
| El JSON traía los cortes. | Además trae `totales`, `serie` por barra, `canales`, `horas`, `clientes`, el periodo `anterior`, el `cambio` y la `participacion` de cada corte. | Las sumas de dinero, kilos y pedidos se hacen en el servidor con `Decimal`; el navegador solo ordena, mide y da formato. |
| La tabla era el respaldo sin JavaScript. | La tabla sigue, con el total al final, y la isla la repite con las mismas cifras. | Las tarjetas, la tabla y la suma de los pedidos salen de la misma respuesta, así que dicen lo mismo. |
| Si algo fallaba, el canvas quedaba en blanco. | Mientras llegan los datos se ve la forma del tablero, sin números inventados. Si no llegan, la versión del servidor queda a la vista con un aviso y «Reintentar». | Nunca hay una pantalla vacía sin explicación. |

### Cómo viajan los datos

```mermaid
sequenceDiagram
    actor A as Administradora
    participant N as Navegador
    participant V as VentasPorCorteView
    participant P as Pedidos (Postgres)
    A->>N: abre la página de ventas por corte
    N->>V: GET
    V->>P: ventas de los últimos 7 días
    P-->>V: sus renglones
    V-->>N: página: el lugar de la isla, la forma del tablero y la tabla
    N->>V: GET Ajax con por=dia (X-Requested-With)
    V->>P: ventas de este periodo y del anterior
    P-->>V: sus renglones
    V-->>N: JSON: cortes, totales, serie, canales y cambio
    N->>N: la isla de React dibuja el tablero y esconde la versión del servidor
    A->>N: elige la tarjeta «Kilos»
    N->>N: barras, mosaico, media luna y lista pasan a kilos, sin pedir nada
    A->>N: elige «Mes»
    N->>V: GET Ajax con por=mes
    V-->>N: JSON
    N->>N: cambia todo el tablero a la vez
```

Cada pieza y el patrón que el código usa de verdad (la evidencia está en la tabla de abajo):

```mermaid
flowchart LR
    subgraph Servidor["Servidor (Django)"]
        D["panel_admin_required<br/><i>Decorator</i>"] --> V["VentasPorCorteView.get"]
        W["temporalidades.Window<br/>qué junta cada barra"] --> V
        V -->|"petición Ajax"| J["JsonResponse<br/>cortes, serie, canales, cambio"]
        V -->|"las demás"| T["grafica_ventas.html<br/><i>Template Method</i>"]
        H["inicio.html<br/>modo resumen"]
    end
    subgraph Navegador["Navegador (React y Motion)"]
        M["montar.tsx<br/><i>mejora progresiva</i>"] --> G["GraficaVentas<br/><i>contenedor</i>"]
        G --> A["pedirVentas<br/><i>Facade</i>"]
        G --> P["TarjetaMedida, BarrasDeVentas, MediaLuna,<br/>Mosaico, TarjetaLider, ListaDeCortes<br/><i>presentacionales</i>"]
        R["usarMovimientoReducido<br/><i>Observer</i>"] --> G
        L["LimiteDeError<br/><i>límite de error</i>"] -.-> G
    end
    A -->|"GET con X-Requested-With"| V
    J --> A
    T --> M
    H --> M
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Decorator (del framework) | [`views/grafica.py:404`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/backend/ventas/views/grafica.py#L404) | `panel_admin_required` envuelve `dispatch`: sin sesión del panel no hay página ni JSON. |
| Template Method (del framework) | [`grafica_ventas.html:1`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/backend/ventas/templates/ventas/grafica_ventas.html#L1) | La plantilla hereda el marco del panel y solo rellena sus bloques. |
| Objeto valor | [`temporalidades.py:47`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/backend/ventas/temporalidades.py#L47) | Una ventana de tiempo inmutable dice dónde empieza cada barra y contra qué se compara; la vista no hace cuentas de fechas. |
| Facade | [`api.ts:31`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/api.ts#L31) | `pedirVentas` esconde la dirección, los encabezados, la cancelación, la lectura de la respuesta y los mensajes de error detrás de una sola llamada. |
| Observer | [`movimiento.ts:23`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/movimiento.ts#L23) | La isla se suscribe a `prefers-reduced-motion` y se redibuja si la persona cambia el ajuste con la página abierta. |
| Contenedor y presentacionales (de React, no del catálogo GoF) | [`GraficaVentas.tsx:150`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/GraficaVentas.tsx#L150) | Un componente guarda el estado y pide los datos; las tarjetas, las barras, la media luna, el mosaico y la tabla solo escriben lo que reciben. |
| Límite de error (de React, no del catálogo GoF) | [`LimiteDeError.tsx:16`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/LimiteDeError.tsx#L16) | Si la isla falla al dibujarse, la página del servidor vuelve a estar a la vista. |
| Mejora progresiva (una técnica, no un patrón del catálogo) | [`montar.tsx:32`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/montar.tsx#L32) | La tabla llega desde el servidor y la isla la esconde solo cuando ya tiene los datos en pantalla. |

Una analogía, no un patrón: `valorDe` ([`ranking.ts:20`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/ranking.ts#L20)) elige la medida con un `if`; no hay estrategias intercambiables en tiempo de ejecución.

### Más allá del mínimo

- Todo total de dinero, kilos y pedidos lo suma el servidor con `Decimal` ([`views/grafica.py:125`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/backend/ventas/views/grafica.py#L125)). La isla solo ordena, compara una barra contra otra y junta los porcentajes de los cortes que comparten la loseta «Otros».
- El total de pedidos cuenta cada pedido una sola vez, aunque lleve varios cortes: por eso no es la suma de la columna de la tabla, y la página lo dice.
- El cambio compara contra el mismo tramo de antes ([`views/grafica.py:177`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/backend/ventas/views/grafica.py#L177)): una barra que todavía corre se mide hasta la misma fecha de la anterior. Si antes no hubo ventas, la tarjeta lo dice en lugar de escribir un porcentaje.
- El JSON lleva solo sumas: ni nombres de clientes, ni teléfonos, ni folios.
- Los kilos y las piezas no se suman entre sí: un corte por pieza no aparece cuando se mide en kilos, y la lista lo dice.
- La cantidad de consultas no crece con los pedidos.
- La respuesta se valida antes de dibujar ([`leer.ts:140`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/leer.ts#L140)): si no tiene la forma esperada se muestra un aviso y no números inventados. La página de un corte solo puede ser de este mismo sitio.
- Si llegan dos respuestas en desorden, gana la última que se pidió.
- El color de un corte es el mismo en el mosaico y en la lista, y cambiar de medida no lo repinta ([`colores.ts:30`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m19/src/ventas/colores.ts#L30)). Ningún color va solo: cada pieza lleva escrito su nombre y su cifra.
- Accesible: botones de radio nativos, barras que se recorren con las flechas o deslizando el dedo, un detalle que se quita con Escape, una sola región `role="status"` que anuncia el resultado de cada cambio, contraste comprobado por prueba y `prefers-reduced-motion` respetado.
- Sin estilos ni scripts en línea en las plantillas, como pide la política de seguridad del sitio: los estilos de Motion se escriben desde JavaScript.

### Cómo comprobarlo

```bash
cd backend
uv run python manage.py test ventas.tests.test_grafica ventas.tests.test_temporalidades

# la isla, siempre dentro de Docker
docker compose run --rm app npm test -- src/ventas
docker compose run --rm app npm run build:django
```

Para verla sin Supabase, `backend/scripts/preview.sh` levanta el panel sobre una base SQLite desechable con ventas de ejemplo y escribe el enlace de invitado.

Y en el navegador, con una sesión de administradora:

1. Abrir `/panel/ventas/grafica/` y, en las herramientas del navegador, la pestaña Red con el filtro Fetch/XHR: aparece la petición `grafica/?por=dia` con el encabezado `X-Requested-With: XMLHttpRequest` y su respuesta en JSON.
2. Comparar los números: «Pedidos» de la tarjeta, el total de la tabla y `totales.pedidos` de la respuesta son el mismo; el ingreso de cada corte en la lista es el de su renglón de la tabla.
3. Elegir la tarjeta «Kilos», «Menos vendidos» y «Mes»: el tablero cambia de medida y la pestaña Red muestra una petición nueva solo al cambiar de tiempo.
4. En la consola no debe aparecer ningún error.

### Funciones futuras

Queda fuera de esta entrega un asistente interno que conteste preguntas con estas mismas sumas, sin datos personales.

<a id="m20"></a>

## Práctica M20 · Formularios — dónde se cumple cada punto

El enunciado pide un `ModelForm` para que nuevos usuarios se registren en el e-commerce, conectado a sus vistas y URLs, probado varias veces en el navegador y con los registros revisados en el admin. En la carnicería, quien atiende registra a un cliente nuevo en el mostrador, le manda su invitación para abrir su cuenta y la venta se abre con sus datos ya puestos.

| Punto del enunciado | Dónde se cumple |
|---|---|
| `ModelForm` de registro | `AltaClienteForm`, [`clientes/forms.py:37`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m20/backend/clientes/forms.py#L37), sobre el modelo `Cliente` ([`clientes/models.py:17`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m20/backend/clientes/models.py#L17)). |
| Vista | `alta`, [`clientes/views.py:39`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m20/backend/clientes/views.py#L39): valida, guarda y redirige a la invitación. |
| URL | `clientes:alta`, [`clientes/urls.py:10`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m20/backend/clientes/urls.py#L10), incluida en [`config/urls.py:32`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m20/backend/config/urls.py#L32). |
| Plantilla con el formulario | [`clientes/alta.html`](backend/clientes/templates/clientes/alta.html). |
| Probarlo varias veces en el navegador | La tabla de intentos, abajo. |
| Revisar los registros en el admin | `ClienteAdmin`, [`clientes/admin.py:14`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m20/backend/clientes/admin.py#L14), con el teléfono enmascarado. |

### Los intentos en el navegador

| Qué se escribió | Qué respondió |
|---|---|
| Nada | Un mensaje por campo: «Escribe el nombre del cliente.», «Escribe el WhatsApp a 10 dígitos.» y «Falta que el cliente acepte el aviso de privacidad.» |
| Un número de 7 dígitos | «Escribe el WhatsApp a 10 dígitos.» |
| Todo, menos el aviso | «Falta que el cliente acepte el aviso de privacidad.» |
| Todo correcto | Guarda al cliente y abre su invitación |
| El mismo número otra vez | «Ese WhatsApp ya está registrado.» y el botón «Usar su registro» |

### Del registro a la venta

```mermaid
flowchart TD
    caja(["Mostrador"]) -- "nombre, WhatsApp y aviso" --> form["AltaClienteForm"]
    form -- "falta algo" --> caja
    form -- "número nuevo" --> cliente[("Cliente")]
    form -- "número ya registrado" --> usar["Usar su registro"]
    cliente --> invitacion["Invitación por WhatsApp"]
    invitacion --> venta["Venta de la M16<br/>con sus datos puestos"]
    usar --> venta
    venta --> orden[("Ticket y orden de la M17")]
    cliente --> admin["Admin de la M18<br/>•••• 4567"]
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Post, redirigir, get | [`clientes/views.py:44`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m20/backend/clientes/views.py#L44) | Recargar la página no registra al cliente otra vez. |
| La base tiene la última palabra | [`clientes/forms.py:74`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m20/backend/clientes/forms.py#L74) | Si dos cajas registran el mismo número a la vez, queda uno y la otra recibe el mensaje. |
| Solo el identificador en la sesión | [`ventas/cart.py:18`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m20/backend/ventas/cart.py#L18) | La venta recuerda a quién atiende sin copiar sus datos. |

### Más allá del mínimo

- En «Nueva venta» el registro se abre dentro del ticket, después de buscar el teléfono ([`Registro.tsx:30`](src/panel/caja/Registro.tsx#L30)). Manda el mismo formulario por Ajax y la vista contesta JSON ([`clientes/views.py:52`](backend/clientes/views.py#L52)).
- Quien prefiere hacerlo por su cuenta se registra en la web, en `/acceso/`, con nombre, correo, teléfono y contraseña confirmada; esa cuenta la crea Supabase ([`acceso.js:216`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m20/backend/static/tienda/acceso.js#L216)).
- Django no guarda contraseñas ni crea usuarios para los clientes: sus cuentas viven en Supabase. Por eso el registro termina en una invitación ([`clientes/views.py:50`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m20/backend/clientes/views.py#L50)).
- El número acepta espacios, guiones y el prefijo +52, y se guarda siempre a 10 dígitos ([`clientes/forms.py:17`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m20/backend/clientes/forms.py#L17)).
- Quién registró y cuándo se aceptó el aviso lo decide el servidor, no el formulario ([`clientes/forms.py:61`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m20/backend/clientes/forms.py#L61)).

### Cómo comprobarlo

```bash
cd backend
uv run python manage.py test clientes
```

### Funciones futuras

Quedan fuera de esta entrega ligar la cuenta que se abre con la invitación al registro del mostrador, el historial de compras de cada cliente y el programa de afiliados.

<a id="m21"></a>

## Práctica M21 · Plantillas de Django — dónde se cumple cada punto

El enunciado pide usar filtros, ciclos `for`, herencia e `include` con variables. En la carnicería sirven para una hoja de papel: la comanda que la mesa de corte imprime para preparar el pedido.

| Punto del enunciado | Dónde se cumple |
|---|---|
| Filtros | `date` ([`comanda.html:27`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m21/backend/ventas/templates/ventas/comanda/comanda.html#L27)), `default` ([`:29`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m21/backend/ventas/templates/ventas/comanda/comanda.html#L29)), `floatformat` ([`:57`](backend/ventas/templates/ventas/comanda/comanda.html#L57)), `pluralize` y el filtro propio `kg` ([`_renglon.html:15`](backend/ventas/templates/ventas/comanda/_renglon.html#L15)). |
| Ciclo `for` | `{% for linea in order.lines %}`, [`comanda.html:46`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m21/backend/ventas/templates/ventas/comanda/comanda.html#L46). |
| Atributo que dice si la iteración es divisible entre un número | `sombreada=forloop.counter\|divisibleby:2`, [`comanda.html:47`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m21/backend/ventas/templates/ventas/comanda/comanda.html#L47): sombrea uno de cada dos renglones. |
| Plantilla base | [`base_impresion.html`](backend/ventas/templates/ventas/comanda/base_impresion.html), con sus bloques `titulo`, `acciones`, `encabezado`, `contenido` y `pie`. |
| Herencia | `{% extends %}`, [`comanda.html:1`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m21/backend/ventas/templates/ventas/comanda/comanda.html#L1). |
| `include` con variables | `{% include … with renglon=linea numero=… sombreada=… %}`, [`comanda.html:47`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m21/backend/ventas/templates/ventas/comanda/comanda.html#L47). |

### Cómo se arma la hoja

```mermaid
flowchart LR
    vista["comanda(request, pk)"] --> hija["comanda.html"]
    hija -- "extends" --> base["base_impresion.html<br/>la hoja y sus bloques"]
    hija -- "for: un include por renglón" --> renglon["_renglon.html<br/>renglon, numero, sombreada"]
    renglon --> kg["filtro kg<br/>0.500 se lee 500 g"]
    base --> papel(["Hoja impresa"])
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Método plantilla | [`base_impresion.html:26`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m21/backend/ventas/templates/ventas/comanda/base_impresion.html#L26) | La base fija la hoja y cada hija llena los bloques; otra hoja impresa solo escribe los suyos. |
| Filtro puro | [`medidas.py:37`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m21/backend/ventas/templatetags/medidas.py#L37) | Una función sin base de datos: «500 g» debajo de un kilo y «1.250 kg» de un kilo en adelante. |

### Más allá del mínimo

- La hoja no lleva teléfono ni dirección: un papel se queda olvidado en cualquier lado.
- Los estilos de impresión ocultan los botones y no parten un renglón entre dos hojas ([`comanda.css:224`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m21/backend/static/comanda/comanda.css#L224)).
- Todo lo que escribió una persona, nombre, notas e indicaciones, sale escapado.

### El recorrido completo, de la M16 a la M21

Las cinco prácticas son una sola historia, y una prueba la recorre de principio a fin ([`test_recorrido.py:58`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m21/backend/ventas/tests/test_recorrido.py#L58)):

1. **M20.** El mostrador registra a Ana y le manda su invitación.
2. **M16.** La venta toma sus datos y cobra medio kilo.
3. **M17.** La venta deja su ticket y su orden.
4. **M18.** La administradora revisa la orden sin ver el teléfono completo.
5. **M19.** La gráfica suma ese medio kilo a su corte.
6. **M21.** La mesa de corte imprime la comanda, que dice «500 g».

### Cómo comprobarlo

```bash
cd backend
uv run python manage.py test ventas.tests.test_comanda ventas.tests.test_recorrido
```

### Funciones futuras

Quedan fuera de esta entrega imprimir desde el tablero al empezar a preparar un pedido y una versión para impresora de tickets.

<a id="m22"></a>
## Práctica M22 · API REST — dónde se cumple cada punto

El enunciado pide una API donde cada método HTTP haga un cambio real sobre un modelo guardado. En la carnicería es el catálogo: los mismos productos que enseña la tienda, ahora legibles por un programa y editables por la administradora en `/api/v1/productos/`.

| Punto del enunciado | Dónde se cumple |
|---|---|
| `APIView` | `ProductoAPIView`, [`productos.py:38`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m22/backend/api/views/productos.py#L38), en `productos/` y `productos/<id>/` ([`urls.py:10`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m22/backend/api/urls.py#L10)). |
| `POST` crea | [`productos.py:52`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m22/backend/api/views/productos.py#L52): responde 201 con la dirección del producto nuevo. |
| `GET` lista y lee | [`productos.py:43`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m22/backend/api/views/productos.py#L43). |
| `PUT` actualiza | [`productos.py:59`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m22/backend/api/views/productos.py#L59): se manda el producto completo. |
| `DELETE` borra | [`productos.py:66`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m22/backend/api/views/productos.py#L66): dice si lo borró o solo lo retiró de la tienda. |
| Cambios reales en un modelo guardado | `inventory.Product`, el mismo que venden la tienda y el mostrador. |
| Cada método probado | [`test_productos.py`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m22/backend/api/tests/test_productos.py) y la [colección de Postman](docs/postman/carni-tienda.postman_collection.json). |

Los enlaces al código apuntan a la etiqueta `ebac-m22`; en la rama, esta ventanilla ya es la de la M23.

### Cómo viaja una petición

```mermaid
flowchart LR
    cliente["Postman o la tienda"] --> vista["ProductoAPIView"]
    vista -- "¿puede escribir?" --> permiso["SoloLaAdministradoraEscribe"]
    vista -- "leer" --> foto["representacion.producto<br/>lo que enseña la tienda"]
    vista -- "escribir" --> puente["escritura: JSON a formulario"]
    puente --> forma["ProductForm del panel"]
    forma --> servicio["save_product"]
    servicio --> base[("Producto e historial de inventario")]
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Permiso como política | [`permisos.py:8`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m22/backend/api/permisos.py#L8) | Quién escribe se decide en un solo lugar, con la misma regla que abre el panel. |
| Adaptador | [`escritura.py:101`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m22/backend/api/escritura.py#L101) | El JSON se convierte en los datos del formulario del panel: la regla de precio e inventario no se escribe dos veces. |
| Vista de datos | [`representacion.py:43`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m22/backend/api/representacion.py#L43) | Un solo lugar decide qué sale de un producto y para quién. |

### Más allá del mínimo

- Sin cuenta solo se ve lo que ya enseña la tienda: la disponibilidad es una palabra, nunca cuánto queda, ni costo, ni proveedor.
- Escribir pide la sesión del panel y su token CSRF, y el permiso se pierde en cuanto se le quita el rol.
- Las reglas son las de Inventario: precio mayor que cero, historial de precio por un disparador de la base ([migración](supabase/migrations/20261113000001_comercio_v1_esquema.sql#L289)) y cada cambio de existencia anotado.
- Un producto con pedidos o con historial de inventario no se borra: se retira de la tienda y lo dice.
- Con `existencia_vista` (lo que se leyó antes de escribir), una venta hecha mientras tanto no se pisa.

### Cómo comprobarlo

```bash
docker compose run --rm pruebas python manage.py test api --parallel 1
```

A mano: `docker compose up`, entra al panel con el enlace de invitado, importa la [colección](docs/postman/carni-tienda.postman_collection.json) en Postman, copia las dos cookies a sus variables y córrela en orden. La descripción de la colección dice de dónde salen.

Los campos que se escriben: `nombre`, `categoria`, `precio_lista`, `unidad` (`kg`, `pieza` o `paquete`), `cantidad_minima`, `existencia`, `activo`, `descripcion`, `imagen` y `existencia_vista`.

### Funciones futuras

La ventanilla todavía no cambia un solo campo sin mandar todo (`PATCH`), no entrega el catálogo por partes y no acepta una llave: para escribir hay que entrar al panel.

<a id="m23"></a>
## Práctica M23 · Django REST Framework — dónde se cumple cada punto

El enunciado pide los métodos de un `ViewSet` sobre un modelo guardado del comercio. Es la misma ventanilla de la M22, en las mismas direcciones: las pruebas de la M22 pasan sin cambiarlas.

| Punto del enunciado | Dónde se cumple |
|---|---|
| `ViewSet` | `ProductoViewSet(viewsets.ViewSet)`, [`productos.py:42`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m23/backend/api/views/productos.py#L42). |
| `create` | [`productos.py:63`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m23/backend/api/views/productos.py#L63) |
| `list` | [`productos.py:54`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m23/backend/api/views/productos.py#L54) |
| `retrieve` | [`productos.py:58`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m23/backend/api/views/productos.py#L58) |
| `update` | [`productos.py:68`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m23/backend/api/views/productos.py#L68) |
| `partial_update` | [`productos.py:72`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m23/backend/api/views/productos.py#L72): cambia solo lo que se manda. |
| `destroy` | [`productos.py:76`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m23/backend/api/views/productos.py#L76) |
| Rutas por `DefaultRouter` | [`urls.py:10`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m23/backend/api/urls.py#L10) |
| Modelo guardado | `inventory.Product`. |
| Probado | [`test_productos_viewset.py`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m23/backend/api/tests/test_productos_viewset.py), [`test_productos.py`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m23/backend/api/tests/test_productos.py) y la [colección de Postman](docs/postman/carni-tienda.postman_collection.json). |

Los enlaces al código apuntan a la etiqueta `ebac-m23`; en la rama, la lista ya llega en charolas (M24).

### Cómo se reparte

```mermaid
flowchart LR
    ruta["DefaultRouter"] -- "GET y POST de la lista" --> vista["ProductoViewSet"]
    ruta -- "GET, PUT, PATCH y DELETE de uno" --> vista
    vista -- "PATCH" --> cambio["escritura.change<br/>lo guardado más lo que se manda"]
    cambio --> forma["ProductForm del panel"]
    forma --> servicio["services.save_with_landing"]
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Enrutador por convención | [`urls.py:10`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m23/backend/api/urls.py#L10) | Cada método HTTP llega a su método de la clase sin escribir rutas una por una. |
| Capa de servicio | [`services.py`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m23/backend/inventory/services.py) | El panel y la API guardan por el mismo camino. |

### Más allá del mínimo

- `PATCH` de un campo deja todo lo demás como estaba, sin mover existencia ni historial.
- La administradora también ve en la lista los productos retirados; la visita no.
- Un precio que no cabe en la base responde con palabras, en la API y en el panel ([`forms.py:56`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m23/backend/inventory/forms.py#L56)); antes era un error del servidor.

### Cómo comprobarlo

```bash
docker compose run --rm pruebas python manage.py test api inventory --parallel 1
```

En Postman, la [colección](docs/postman/carni-tienda.postman_collection.json) trae ahora el `PATCH`.

### Funciones futuras

La lista todavía llega completa, sin partirse, y para escribir hay que entrar al panel.

<a id="m24"></a>
## Práctica M24 · Paginación — dónde se cumple cada punto

El catálogo llega en charolas de 12: se baja y aparecen más, con un contador «48 de 93 productos» y sin números de página.

| Punto del enunciado | Dónde se cumple |
|---|---|
| Clase de paginación propia | `Charolas(CursorPagination)`, [`paginacion.py:40`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m24/backend/api/paginacion.py#L40). |
| Tamaño por omisión y máximo | [`paginacion.py:43`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m24/backend/api/paginacion.py#L43) y [`:45`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m24/backend/api/paginacion.py#L45): 12, hasta 48 con `cuantos`. |
| Parámetro renombrado | [`paginacion.py:46`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m24/backend/api/paginacion.py#L46): `despues`. |
| Respuesta propia | [`paginacion.py:118`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m24/backend/api/paginacion.py#L118): `total`, `siguiente`, `anterior`, `productos`. |
| Aplicada a la lista de productos | [`productos.py:73`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m24/backend/api/views/productos.py#L73). |
| Probado | [`test_paginacion.py`](backend/api/tests/test_paginacion.py) y [`ver-mas.test.tsx`](src/products/__tests__/ver-mas.test.tsx). |

### Cómo se reparte

```mermaid
sequenceDiagram
    participant N as Navegador
    participant T as Tienda /productos/
    participant A as API /api/v1/productos/
    N->>T: abre el catálogo
    T-->>N: 12 tarjetas, contador y enlace «Ver más»
    N->>A: Accept text/html, despues=…
    A-->>N: las 12 tarjetas siguientes y el enlace que sigue
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Cursor por llave completa | [`paginacion.py:89`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m24/backend/api/paginacion.py#L89) | La siguiente charola es lo que viene después del último producto visto: si el catálogo cambia a media bajada no se repite ni se salta ninguno, aun con nombres iguales. |
| Estrategia de formato | [`tarjetas.py:10`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m24/backend/api/tarjetas.py#L10) | La misma dirección contesta JSON o las tarjetas ya pintadas, según `Accept`. |
| Mejora progresiva | [`ver-mas.ts`](src/products/ver-mas.ts) | Sin JavaScript queda el enlace a la siguiente charola. |

### Más allá del mínimo

- La tarjeta es una sola para la tienda y la API: `ventas/parciales/_tarjeta_producto.html`.
- Volver de una ficha deja la lista como estaba, en el mismo lugar.
- Si falla la red aparece «Intentar otra vez»; la animación respeta `prefers-reduced-motion`.
- La lectura pública tiene tope de 120 por minuto y responde 429 con un mensaje claro ([`limite.py:13`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m24/backend/api/limite.py#L13)).
- Las direcciones viejas `?page=2` siguen abriendo.

### Cómo comprobarlo

```bash
docker compose run --rm pruebas python manage.py test api ventas --parallel 1
```

```bash
docker exec -w /workspace carni-panel npm test -- src/products
```

En Postman, la [colección](docs/postman/carni-tienda.postman_collection.json) trae la lista por charolas.

### Funciones futuras

- El tope de lecturas cuenta por proceso; con más de un servidor hará falta una caché compartida.

<a id="m25"></a>
## Práctica M25 · Autenticación — dónde se cumple cada punto

Cada quien entra con su cuenta y la API le contesta solo lo suyo: sus datos, sus compras y, si trabaja en la tienda, los pedidos que le tocan preparar.

| Punto del enunciado | Dónde se cumple |
|---|---|
| Autenticación por JWT en Django REST Framework | `LlaveSupabase(JWTAuthentication)`, [`autenticacion.py:18`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m25/backend/api/autenticacion.py#L18), sobre Simple JWT. |
| La llave se verifica | [`autenticacion.py:21`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m25/backend/api/autenticacion.py#L21): firma, emisor y vigencia, con la misma puerta que usa el panel. |
| Iniciar y cerrar sesión | `/acceso/` ([`acceso.js`](backend/static/tienda/acceso.js)) y `POST`/`DELETE /api/v1/cuenta/sesion/`, [`cuenta.py:123`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m25/backend/api/views/cuenta.py#L123). |
| Rutas protegidas | [`cuenta.py:38`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m25/backend/api/views/cuenta.py#L38): sin cuenta no hay respuesta y nada se guarda en caché. |
| Cada quien ve solo lo suyo | [`identidad.py:8`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m25/backend/cuentas/identidad.py#L8) dice quién pregunta y [`compras.py:10`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m25/backend/cuentas/compras.py#L10) cuáles son sus compras; lo ajeno contesta 404. |
| Permisos según quién es | [`trabajo.py:22`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m25/backend/api/views/trabajo.py#L22): los pedidos por preparar solo los ve quien está en el equipo; a los demás, 403. |
| Recuperar la contraseña | [`acceso.js:284`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m25/backend/static/tienda/acceso.js#L284) pide el correo y [`:302`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m25/backend/static/tienda/acceso.js#L302) guarda la nueva; el correo está en [`recovery.html`](supabase/templates/recovery.html). |
| Probado | [`test_cuenta.py`](backend/api/tests/test_cuenta.py), [`test_trabajo.py`](backend/api/tests/test_trabajo.py), [`test_recuperar_clave.py`](backend/ventas/tests/test_recuperar_clave.py) y [`recuperar-clave.test.tsx`](src/acceso/__tests__/recuperar-clave.test.tsx). |

### Por qué la llave la firma Supabase

En clase, Django entrega el par de tokens con `TokenObtainPairView`, que es lo indicado cuando Django guarda las contraseñas. En esta tienda las guarda Supabase Auth: el usuario de Django se llama como el id de la cuenta y no tiene contraseña. Así que Supabase firma la llave al iniciar sesión y `JWTAuthentication` la lee y la revisa en cada petición. Hay un solo lugar con contraseñas y un solo «olvidé la mía».

```mermaid
sequenceDiagram
    participant P as Persona
    participant T as /acceso/
    participant S as Supabase Auth
    participant A as API /api/v1/
    P->>T: correo y contraseña
    T->>S: inicia sesión
    S-->>T: llave firmada (JWT)
    T->>A: Authorization Bearer
    A->>A: revisa firma, emisor y vigencia
    A-->>P: solo lo de su cuenta
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Un solo lugar que dice quién pregunta | [`identidad.py:8`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m25/backend/cuentas/identidad.py#L8) | Ninguna vista toma la cuenta de la dirección o del cuerpo. |
| Adaptador | [`autenticacion.py:18`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m25/backend/api/autenticacion.py#L18) | Simple JWT lee la cabecera y la tienda revisa la llave a su manera. |
| Plantilla de vista | [`cuenta.py:38`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m25/backend/api/views/cuenta.py#L38) | Autenticación, permiso y caché se escriben una vez para todas las rutas de la cuenta. |

### Más allá del mínimo

- «¿Olvidaste tu contraseña?» contesta lo mismo exista o no la cuenta; al guardar la nueva se cierran las sesiones de los otros aparatos, en Supabase y en la tienda ([`sesion.py:18`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m25/backend/cuentas/sesion.py#L18)). Los correos van en español.
- La compra en línea queda ligada a la cuenta que pagó; la de mostrador, cuando la caja abona sus puntos.
- El administrador da de alta al equipo por teléfono en Trabajadores y elige quién prepara cada pedido desde su ticket.
- Los pedidos del equipo llegan sin dinero y con el teléfono tapado.
- Un enlace de invitado solo mira: ni el panel ni la API le aceptan un cambio ([`access.py:131`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m25/backend/panel/access.py#L131)). Una prueba recorre todas las rutas del panel.
- Devolver todo el dinero de un pedido entregado quita los puntos que dio, una sola vez y sin dejar saldo negativo ([`loyalty.py:32`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m25/backend/ventas/loyalty.py#L32)).
- Una prueba falla si alguien prende códigos de acceso fijos en `supabase/config.toml`.

### Cómo comprobarlo

```bash
docker compose run --rm pruebas python manage.py test api cuentas ventas panel --parallel 1
```

```bash
docker exec -w /workspace carni-panel npm test -- src/acceso
```

El camino del correo se recorrió completo en un Supabase local desechable, con su buzón de prueba: registro, sesión abierta en dos aparatos, correo, contraseña nueva, el otro aparato fuera (401) y el mismo enlace rechazado la segunda vez.

En la copia de prueba (`127.0.0.1`), `/acceso/` trae botones para entrar como las cuentas de ejemplo. En Postman, la carpeta «Mi cuenta y mi trabajo» de la [colección](docs/postman/carni-tienda.postman_collection.json) usa la variable `llave`, que se pega a mano.

### Funciones futuras

- En un proyecto de Supabase en la nube, los correos, la dirección de regreso y el mínimo de 8 caracteres se configuran en su panel.
- Si la cuenta ya había gastado todos los puntos de un pedido devuelto, queda el aviso al administrador y en el registro del servidor, no en su historial de puntos.


<a id="m26"></a>
## Práctica M26 · Web scraping y asistente — dónde se cumple cada punto

El sitio elegido es **nuestra propia tienda**. Un lector recorre sus páginas públicas, guarda lo que hoy se vende y de ahí contesta el chat. La dirección está fija en los ajustes: no lee ningún otro sitio.

| Punto del enunciado | Dónde se cumple |
|---|---|
| Elegir el sitio | `STORE_ORIGIN` en [`settings.py:276`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/config/settings.py#L276). [`lector.py:62`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/lector.py#L62) rechaza cualquier otra dirección y [`lector.py:69`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/lector.py#L69), cualquier salto a otro sitio. |
| Selector de la lista que da los enlaces a la ficha | [`lector.py:31`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/lector.py#L31): `ul[data-product-grid] a.tw-card-shell__enlace`. [`lector.py:105`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/lector.py#L105) junta los enlaces y sigue el de «ver más» hasta que no hay otro. |
| Selectores de los datos en la ficha | [`lector.py:35`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/lector.py#L35): nombre, precio, unidad, existencia y descripción. [`lector.py:127`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/lector.py#L127) los convierte en datos: el precio llega sin `$` ni comas, como `Decimal`. |
| Escribir el lector | [`lector.py:167`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/lector.py#L167), sobre los selectores de [`selectores.py:141`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/selectores.py#L141). |
| Correrlo | `python manage.py leer_tienda` ([`leer_tienda.py`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/management/commands/leer_tienda.py)). En la tienda de ejemplo contesta: `Leí 93 productos en 101 páginas.` Son 93 fichas y 8 charolas del catálogo. |
| Guardar lo leído | `Lectura` y `ProductoLeido` en [`models.py:15`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/models.py#L15), con su fecha. Una lectura a medias nunca reemplaza a la última completa. |
| Probado | [`asistente/tests`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/tests) y [`test_ajustes_seguridad.py`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/panel/test_ajustes_seguridad.py), con páginas guardadas: ninguna prueba sale a internet. |

### Por qué `html.parser`

En la clase se abre la página con Selenium y se buscan los datos con Beautiful Soup. Selenium sirve cuando JavaScript pinta la página, y Beautiful Soup perdona el HTML mal cerrado. Las páginas de esta tienda llegan completas desde Django, así que basta con pedirlas. `html.parser` viene con Python y es uno de los analizadores que Beautiful Soup usa por dentro; con él no se agrega otra librería a un servicio que maneja pedidos. Los selectores se escriben igual: cambiar de librería sería cambiar una función, [`parse()`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/selectores.py#L141).

### Más allá del mínimo: el asistente

El chat de la tienda usa lo leído para contestar «quiero un ribeye con romero» con la receta, el precio de hoy y lo que no se vende.

```mermaid
flowchart TD
    msj["Mensaje de la persona"] --> reglas{"reglas.revisar<br/>¿es de riesgo?"}
    reglas -- "sí" --> alerta["Alerta con pedazo tapado<br/>el modelo no lo ve"]
    reglas -- "no" --> datos["Django junta los datos:<br/>última lectura + precio y existencia del momento"]
    datos --> modelo["Modelo local<br/>solo redacta"]
    modelo --> revision["revision.revisada<br/>quita precios, temperaturas y enlaces ajenos"]
    revision --> resp["Respuesta con sus productos"]
    datos -. "sin modelo" .-> resp
    alerta --> panel["Asistente → Mensajes de riesgo<br/>y el admin de Django"]
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Canal de filtros | [`cerebro.py:187`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/cerebro.py#L187) | Las reglas ([`reglas.py:191`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/reglas.py#L191)) corren antes del modelo y la revisión ([`revision.py:100`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/revision.py#L100)), después. |
| Degradación controlada | [`cerebro.py:141`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/cerebro.py#L141) | Si el modelo ([`modelo.py:54`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/modelo.py#L54)) falla o está ocupado, contesta Django con los productos. |
| Copia local de lectura | [`lector.py:167`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/lector.py#L167) | El chat no recorre la tienda en cada mensaje. |

- **Precios:** salen del catálogo del momento. Una frase del modelo con otro precio no se muestra.
- **Cocina:** las temperaturas las pone Django: 63 °C y 3 minutos de reposo en res y cerdo enteros, 71 °C en molida, embutidos y vísceras, 74 °C en pollo. Los tiempos y grados que invente el modelo se quitan.
- **Compras de cada quien:** «¿qué compré la última vez?» se contesta con la cuenta que está abierta, nunca con un nombre escrito ([`compras.py:29`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/backend/asistente/compras.py#L29)).
- **Tarjetas y contraseñas:** se tapan antes de guardar y no llegan al modelo.
- **Quién insiste:** la alerta dice la cuenta o una huella de la visita que cambia cada día; la IP no se guarda. Los avisos se borran a los 30 días.
- **La pantalla:** el mismo chat de la tienda, en [`Asistente.tsx:77`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m26/src/asistente/Asistente.tsx#L77).

### Cómo comprobarlo

```bash
docker compose run --rm pruebas python manage.py test asistente panel.test_ajustes_seguridad --parallel 1
docker compose up -d --build                                      # la tienda de ejemplo, en 127.0.0.1:8000
docker compose exec tienda python manage.py leer_tienda           # Leí 93 productos en 101 páginas.
```

Luego, en la tienda, abrir el chat y pedir «quiero un ribeye con romero».

### Funciones futuras

Programar la lectura cada noche: hoy se lanza a mano y al preparar la tienda de ejemplo.

<a id="proyecto-4"></a>
## Proyecto 4 · Usuarios y productos — dónde se cumple cada punto

El proyecto pide los modelos básicos del e-commerce, usuarios y productos, con sus migraciones y sus primeros registros. Son los mismos que usa la tienda: con ellos se arma el catálogo, entra cada cliente y se sabe quién prepara cada pedido.

| Punto del enunciado | Dónde se cumple |
|---|---|
| Instalar Django y crear el proyecto | Django está fijado en [`pyproject.toml`](backend/pyproject.toml) y [`uv.lock`](backend/uv.lock); el proyecto es [`config/`](backend/config/). |
| Crear la aplicación | Una por tema: [`inventory`](backend/inventory/) para lo que se vende; [`cuentas`](backend/cuentas/) y [`clientes`](backend/clientes/) para las personas. Registradas en [`settings.py:67`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-proyecto-4/backend/config/settings.py#L67). |
| Modelo de usuarios | El usuario de Django, uno por cuenta ([`access.py:44`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-proyecto-4/backend/panel/access.py#L44)), más `Trabajador` ([`cuentas/models.py:7`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-proyecto-4/backend/cuentas/models.py#L7)) y `Cliente` ([`clientes/models.py:17`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-proyecto-4/backend/clientes/models.py#L17)). |
| Modelo de productos | `Category` ([`inventory/models.py:121`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-proyecto-4/backend/inventory/models.py#L121)), `Product` ([`:144`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-proyecto-4/backend/inventory/models.py#L144)) y `CutSpec`, el corte de cada pieza ([`:390`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-proyecto-4/backend/inventory/models.py#L390)). |
| Realizar migraciones | [`inventory`](backend/inventory/migrations/0001_initial.py), [`cuentas`](backend/cuentas/migrations/0001_initial.py) y [`clientes`](backend/clientes/migrations/0001_initial.py). [`test_schema.py:41`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-proyecto-4/backend/order_manager/tests/test_schema.py#L41) falla si un modelo cambia sin su migración. |
| Crear usuarios y productos por shell | [Más abajo](#registros-por-shell), con la salida real. |
| Interfaz de administración (opcional) | [`inventory/admin.py:24`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-proyecto-4/backend/inventory/admin.py#L24), [`:108`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-proyecto-4/backend/inventory/admin.py#L108) y [`clientes/admin.py:14`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-proyecto-4/backend/clientes/admin.py#L14). La usa quien desarrolla, con un superusuario; la tienda se administra desde su panel. |

### Cómo se guarda cada cuenta

El correo y la contraseña los guarda Supabase Auth. Django guarda un usuario por cuenta, sin contraseña, y lo liga a lo que la tienda sabe de esa persona.

| Cuenta | Qué la distingue |
|---|---|
| Superusuario | Usuario de Django con contraseña propia, creado con `createsuperuser`. Solo entra a `/admin/`. |
| Administrador | Rol `admin` en Supabase; Django solo lo lee ([`panel/models.py:22`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-proyecto-4/backend/panel/models.py#L22)). |
| Cliente | Su usuario de Django nace la primera vez que entra a la tienda. |
| Trabajador | La misma cuenta de un cliente, con una fila en `Trabajador`. |

```mermaid
erDiagram
    USER |o--o| TRABAJADOR : "misma cuenta"
    USER ||--o{ CLIENTE : "registra en la caja"
    CATEGORY ||--o{ PRODUCT : "agrupa"
    PRODUCT ||--o| CUT_SPEC : "se corta así"
    PRODUCT |o--o{ PRODUCT : "sale de"
    USER {
        string username UK "id de la cuenta en Supabase"
        string email
        string password "inutilizable"
    }
    TRABAJADOR {
        uuid account_id UK
        string name
        bool is_active
    }
    CLIENTE {
        string nombre
        string whatsapp UK "10 dígitos"
        datetime aviso_aceptado_el
        int registrado_por_id FK
    }
    CATEGORY {
        string name
        string slug
        bool is_active
    }
    PRODUCT {
        int category_id FK
        string name
        decimal price_per_kg "10,2"
        decimal stock "10,3"
        string price_unit "kilo, pieza o paquete"
    }
    CUT_SPEC {
        bigint product_id FK "uno a uno"
        decimal avg_piece_weight_kg
        decimal thickness_default_in
    }
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Modelo de solo lectura | [`inventory/models.py:325`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-proyecto-4/backend/inventory/models.py#L325) | El rol de una cuenta se lee de Supabase; Django no puede cambiarlo ni por error. |
| Modelo proxy | [`product/models.py:12`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-proyecto-4/backend/product/models.py#L12) | El ticket de la caja ve el mismo producto que la web, con un solo precio. |
| Reglas en la base | [`clientes/models.py:41`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-proyecto-4/backend/clientes/models.py#L41) | Un teléfono que no tenga 10 dígitos no se guarda, venga de donde venga. |

<a id="registros-por-shell"></a>
### Crear registros por shell

Con `python manage.py shell`, en una copia de prueba de la tienda:

```python
from decimal import Decimal
from uuid import uuid4

from django.utils import timezone

from clientes.models import Cliente
from cuentas import equipo
from inventory.models import Category, CutSpec, Product
from panel.access import get_or_create_panel_user_by_id

cortes = Category.objects.create(name="Cortes de prueba", slug="cortes-de-prueba")
picana = Product.objects.create(category=cortes, name="Picaña", price_per_kg=Decimal("329.00"), stock=Decimal("12.500"))
CutSpec.objects.create(product=picana, avg_piece_weight_kg=Decimal("1.200"))

cuenta = uuid4()
caja = get_or_create_panel_user_by_id(cuenta, "caja@ejemplo.test")
equipo.agregar(cuenta, "Lupita")
Cliente.objects.create(nombre="Ana Ruiz", whatsapp="4440000009", aviso_aceptado_el=timezone.now(), registrado_por=caja)

print(picana.category.name, "|", picana.name, "|", picana.price_per_kg, "|", picana.stock, picana.stock_unit)
print(caja.email, "| ¿tiene contraseña en Django?", caja.has_usable_password())
print("en el equipo:", [persona.name for persona in equipo.activos()])
print(Cliente.objects.get(whatsapp="4440000009"))
```

Lo que contestó:

```text
Cortes de prueba | Picaña | 329.00 | 12.500 kg
caja@ejemplo.test | ¿tiene contraseña en Django? False
en el equipo: ['Beto', 'Lupita']
Cliente #1
```

### Más allá del mínimo

- El teléfono identifica al cliente: es único y el nombre no se usa para buscar a nadie.
- Una categoría con productos no se puede borrar, y tampoco a quien registró clientes en la caja (`PROTECT`).
- Precios y kilos van en `Decimal`, nunca en `float`.
- La copia de ejemplo arranca con 93 productos en 9 categorías y tres cuentas inventadas.

### Cómo comprobarlo

```bash
docker compose run --rm pruebas python manage.py test inventory product cuentas clientes order_manager --parallel 1
```

Para ver los modelos en la pantalla azul de Django, crea tu superusuario con `docker compose exec tienda python manage.py createsuperuser` y entra a `/admin/`.

### Funciones futuras

- `Cliente` (la libreta de la caja) y la cuenta web de la misma persona se ligan por teléfono solo para los puntos; falta juntarlas en una sola ficha.

<a id="m27"></a>
## Proyecto 5 · E-commerce completo (M27) — dónde se cumple cada punto

«Mi cuenta» es una ventana que se abre encima de cualquier página de la tienda, sin salir de ella. React la dibuja y le pide todo a la API de Django: compras, puntos, asistente, datos, direcciones y, para quien trabaja aquí, sus pedidos por preparar.

| Punto del enunciado | Dónde se cumple |
|---|---|
| React pide los datos con Axios | Un solo cliente, [`lib/api.ts:14`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/src/lib/api.ts#L14), con el token CSRF en lo que escribe. |
| Hook propio | [`cuenta/hooks.ts:23`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/src/cuenta/hooks.ts#L23), y uno por recurso: cuenta, resumen, compra, direcciones, facturación y trabajo. |
| `useEffect` | [`cuenta/hooks.ts:27`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/src/cuenta/hooks.ts#L27): pide al abrir la sección y corta la petición al cerrarla. |
| Listas con `key` | Compras ([`Compras.tsx:57`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/src/cuenta/secciones/Compras.tsx#L57)), favoritos y meses ([`Puntos.tsx:47`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/src/cuenta/secciones/Puntos.tsx#L47)), direcciones ([`Datos.tsx:92`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/src/cuenta/secciones/Datos.tsx#L92)). |
| Registro de usuarios | En `/acceso/`: [`acceso.js:225`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/backend/static/tienda/acceso.js#L225) crea la cuenta en Supabase Auth y la API abre la sesión en la tienda. |
| Backend, piezas y rutas | La tabla de abajo. |
| Probado | [`test_direcciones.py:37`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/backend/api/tests/test_direcciones.py#L37), [`test_resumen.py:82`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/backend/api/tests/test_resumen.py#L82), [`test_compra_renglones.py:27`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/backend/api/tests/test_compra_renglones.py#L27) y [`src/cuenta/__tests__`](src/cuenta/__tests__). |

### Las seis piezas del backend

| Pieza | Aplicación | Rutas en `/api/v1/` |
|---|---|---|
| Cuentas | `cuentas` | `cuenta/`, `cuenta/sesion/`, `trabajo/pedidos/` |
| Direcciones | `address` | `cuenta/direcciones/`, `cuenta/direcciones/<id>/` |
| Analítica | `cuentas/nivel.py`, `api/views/resumen.py` | `cuenta/resumen/`: lo gastado en la semana, el nivel, los favoritos y los últimos seis meses. Las ventas de la tienda se ven en Inicio y Trabajadores del panel. |
| Facturación y pagos | `billing_profile`, `ventas/payments` | `cuenta/facturacion/`: qué dirección va en las facturas. El cobro con tarjeta es de Stripe: [`pagos.py:67`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/backend/ventas/views/pagos.py#L67) y su aviso en [`:108`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/backend/ventas/views/pagos.py#L108). |
| Pedidos | `order_manager`, `cart` | `cuenta/compras/`, `cuenta/compras/<id>/` |
| Productos | `inventory`, `product` | `productos/`, `productos/<id>/` |

### Cómo se reparte

```mermaid
flowchart LR
    P[Cualquier página de la tienda] -->|clic en la cuenta| V[Ventana «Mi cuenta» · React]
    V --> H[Un hook por recurso]
    H -->|Axios, misma sesión y CSRF| A[API /api/v1/ · Django REST Framework]
    A --> Q{¿De quién es?}
    Q -->|suyo| D[(Postgres de Supabase)]
    Q -->|ajeno| X[404]
    Q -->|sin cuenta| Y[401]
    V --> C[Asistente de la tienda]
    C --> A
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Un hook por recurso | [`cuenta/hooks.ts:23`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/src/cuenta/hooks.ts#L23) | Cargando, listo o falló se resuelve una vez; cada sección solo pinta. |
| Carga diferida | [`site-shell.ts:179`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/src/ui/site-shell.ts#L179) | La ventana se descarga con el primer clic; las páginas no pesan más. |
| Una sola regla del nivel | [`cuentas/nivel.py:60`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/backend/cuentas/nivel.py#L60) | La ventana, la caja y los puntos dicen el mismo nivel. |
| Una relación en uso | [`api/renglones.py:68`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/backend/api/renglones.py#L68) | La compra de mostrador sale de su orden, su ticket y sus renglones en pocas consultas, y una prueba las cuenta. |

### Más allá del mínimo

- La ventana es un `<dialog>` nativo: Escape la cierra, el teclado no se sale de ella y el foco regresa a donde estaba.
- El nivel es por semana, de lunes a domingo, y suma lo comprado en línea y en mostrador; una compra devuelta o cancelada no cuenta.
- Hasta cinco direcciones por cuenta. La que está en las facturas no se borra hasta elegir otra ([`billing_profile/models.py:19`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m27/backend/billing_profile/models.py#L19)).
- El asistente de la tienda contesta dentro de la ventana, con las mismas reglas de seguridad de la M26.
- Quien trabaja en la tienda compra con esa misma cuenta y ve además la sección «Trabajo», con sus pedidos y sin dinero.
- Las compras llegan en charolas de diez con cursor, como el catálogo.

### Cómo comprobarlo

```bash
docker compose run --rm pruebas python manage.py test api cuentas address billing_profile ventas --parallel 1
```

```bash
docker exec -w /workspace carni-panel npm test -- src/cuenta
```

A mano: `docker compose up`, entra en `/acceso/` como Ana Montes o Beto Salas y toca el icono de la cuenta; en el celular está en el menú, «Mi cuenta».

### Funciones futuras

- El folio de cada compra todavía es un código largo.
- La factura electrónica (CFDI): hoy solo se guarda qué dirección llevaría.
- Cambiar el nombre o el teléfono desde la ventana.

<a id="m29-sql"></a>
## Práctica M29 · Introducción a SQL — dónde se cumple cada punto

Las cuatro consultas corren sobre la base de la tienda. La última se quedó en el catálogo: precio desde, precio hasta y el orden.

| Punto del enunciado | Dónde se cumple |
|---|---|
| Traer todo de una tabla | [`M29-introduccion-a-sql.sql:18`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m29/docs/entregas/sql/M29-introduccion-a-sql.sql#L18), sobre `profiles`. |
| Filtrar por un puesto | [`:25`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m29/docs/entregas/sql/M29-introduccion-a-sql.sql#L25), con `WHERE`. |
| Ordenar de la fecha más reciente a la más antigua | [`:33`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m29/docs/entregas/sql/M29-introduccion-a-sql.sql#L33), con `ORDER BY … DESC`. |
| Productos entre dos precios | [`:41`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m29/docs/entregas/sql/M29-introduccion-a-sql.sql#L41), con `BETWEEN`. |

La clase usa SQL Server con AdventureWorks2022; la tienda usa PostgreSQL. Cada consulta lleva arriba, comentada, la versión del enunciado.

### De la dirección a la consulta

```mermaid
flowchart LR
    F["Formulario del catálogo<br/>desde, hasta y orden"] --> D["/productos/?precio_desde=20<br/>&precio_hasta=100&orden=precio"]
    A["API /api/v1/productos/"] --> P
    D --> P["PriceFilter<br/>limpia lo que se escribió"]
    P --> S["WHERE precio BETWEEN 2000 AND 10000<br/>ORDER BY precio, nombre"]
    S --> C["Charolas de 12 con cursor"]
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Objeto de valor | [`filtros.py:58`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m29/backend/ventas/filtros.py#L58) | Un solo lugar decide qué precio y qué orden pide una dirección, para la página y para la API. |
| Una sola regla de precio | [`filtros.py:23`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m29/backend/ventas/filtros.py#L23) | Se compara lo que cuesta hoy, con su descuento, y no el precio de lista. |
| Mejora progresiva | [`filtro.ts`](src/products/filtro.ts) | Sin JavaScript el formulario tiene su botón; con él se manda solo. |

### Más allá del mínimo

- Se puede escribir «1,200» o «$1,200», y los dos precios al revés dicen lo mismo.
- El filtro viaja con la categoría, la búsqueda y el resto de las charolas.
- Los precios se comparan en centavos enteros, para que el cursor no repita ni se salte productos.

### Cómo comprobarlo

```bash
docker compose run --rm pruebas python manage.py test ventas.tests.test_filtro_precio
```

```bash
docker exec -w /workspace carni-panel npm test -- src/products
```

### Funciones futuras

- Enseñar cuántos productos hay en cada rango antes de elegirlo.

<a id="m30-sql"></a>
## Práctica M30 · Creación y manipulación de tablas — dónde se cumple cada punto

Los ocho puntos corren en [`M30-crear-y-modificar-tablas.sql`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m30/docs/entregas/sql/M30-crear-y-modificar-tablas.sql), en un esquema aparte. Con lo mismo nacieron las tres tablas del corte de caja de la tienda.

| Punto del enunciado | Dónde se cumple |
|---|---|
| 1. Crear la tabla Ventas | [`:30`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m30/docs/entregas/sql/M30-crear-y-modificar-tablas.sql#L30), con sus diez columnas; el estatus, la bandera y la forma de pago solo aceptan los valores del enunciado. |
| 2. Cinco registros o más | [`:52`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m30/docs/entregas/sql/M30-crear-y-modificar-tablas.sql#L52): seis. |
| 3. Renombrarla a Ordenes | [`:71`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m30/docs/entregas/sql/M30-crear-y-modificar-tablas.sql#L71) |
| 4. Agregar Fecha de Envío | [`:78`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m30/docs/entregas/sql/M30-crear-y-modificar-tablas.sql#L78) |
| 5. CompraOnline pasa a BanderaCompraOnline | [`:83`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m30/docs/entregas/sql/M30-crear-y-modificar-tablas.sql#L83) |
| 6. Tabla Prueba con cinco registros | [`:91`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m30/docs/entregas/sql/M30-crear-y-modificar-tablas.sql#L91) |
| 7. Vaciarla y borrarla | [`:98`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m30/docs/entregas/sql/M30-crear-y-modificar-tablas.sql#L98) |
| 8. Eliminar solo las canceladas | [`:109`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m30/docs/entregas/sql/M30-crear-y-modificar-tablas.sql#L109): salen dos y quedan cuatro. |

### Las tablas del corte de caja

```mermaid
erDiagram
    CORTE ||--|{ CUENTA : "una por forma de pago"
    CORTE ||--o{ MOVIMIENTO : "una por venta"
    PEDIDO ||--o| MOVIMIENTO : "entra a un solo corte"
    CORTE {
        int number UK
        timestamptz since
        timestamptz until
        numeric opening_cash
        numeric cash_out
    }
    CUENTA {
        varchar method
        numeric expected
        numeric counted
    }
    MOVIMIENTO {
        uuid order_id UK
        varchar kind UK
        numeric amount
    }
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Registro de solo agregar | [`models.py:990`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m30/backend/ventas/models.py#L990) | Un corte se escribe una vez: ni la página ni otro código lo cambia o lo borra. |
| Reglas en la base | [`models.py:1142`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m30/backend/ventas/models.py#L1142) | Una venta entra a un solo corte aunque se cierren dos al mismo tiempo. |
| Módulo de servicio | [`corte.py:148`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m30/backend/ventas/corte.py#L148) | La página dice qué ventas mostró; cuánto vale cada una lo vuelve a leer el servidor. |

### Más allá del mínimo

- Solo la administración abre el corte, desde «Nueva venta». Mientras ella escribe, la página dice si cuadra, cuánto falta o cuánto sobra.
- El dinero con el que abrió y lo que sacó de la caja entran en la cuenta; lo que sacó pide su motivo.
- Una venta que se cobra mientras ella cuenta espera al siguiente corte.
- La hoja del corte se puede imprimir.

### Cómo comprobarlo

```bash
docker compose run --rm pruebas python manage.py test ventas.tests.test_corte ventas.tests.test_corte_page
```

```bash
docker compose run --rm app npm test -- src/panel/corte
```

### Funciones futuras

- Mandar la hoja del corte por correo a la contadora.

<a id="m31-sql"></a>
## Práctica M31 · Relacionar tablas — dónde se cumple cada punto

Las consultas corren sobre la base de la tienda, en [`M31-relacionar-tablas.sql`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m31/docs/entregas/sql/M31-relacionar-tablas.sql), cada una con el número de filas que devolvió.

| Punto del enunciado | Dónde se cumple |
|---|---|
| `INNER JOIN` | [`:23`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m31/docs/entregas/sql/M31-relacionar-tablas.sql#L23): quien trabaja en la tienda, con su nombre y su puesto. |
| `LEFT JOIN` | [`:35`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m31/docs/entregas/sql/M31-relacionar-tablas.sql#L35): las cuentas que todavía no compran. |
| `RIGHT JOIN` | [`:47`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m31/docs/entregas/sql/M31-relacionar-tablas.sql#L47): los pedidos de quien compró sin cuenta. |
| `FULL OUTER JOIN` | [`:59`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m31/docs/entregas/sql/M31-relacionar-tablas.sql#L59): los productos y lo que la gente pide de cada uno. |
| `CROSS JOIN` | [`:73`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m31/docs/entregas/sql/M31-relacionar-tablas.sql#L73): cada producto con cada categoría. |
| `UNION` y `UNION ALL` | [`:82`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m31/docs/entregas/sql/M31-relacionar-tablas.sql#L82) y [`:88`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m31/docs/entregas/sql/M31-relacionar-tablas.sql#L88): 96 nombres distintos y 155 con repetidos. |
| `CASE` con `COALESCE` | [`:99`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m31/docs/entregas/sql/M31-relacionar-tablas.sql#L99): si la nota pide un corte especial. |
| `ISNULL` | [`:114`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m31/docs/entregas/sql/M31-relacionar-tablas.sql#L114): en PostgreSQL es `COALESCE`. |

### Qué ventas entran al corte de caja

```mermaid
flowchart TD
    P["Pedidos de la tienda"] --> C{"¿Ya está en un corte?"}
    C -->|"no, y está pagado"| V["Entra como venta"]
    C -->|"sí, y se canceló después"| D["Entra restando, una sola vez"]
    C -->|"sí"| N["No vuelve a entrar"]
    V --> U["UNION ALL"]
    D --> U
    U --> K["Corte de caja"]
    W["Pagado en línea"] -.->|"se muestra aparte"| K
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Anti-join | [`corte.py:141`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m31/backend/ventas/corte.py#L141) | «No está en ningún corte» se pregunta con `NOT EXISTS`, sin guardar fechas ni marcar la venta. |
| Unión de dos consultas | [`corte.py:145`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m31/backend/ventas/corte.py#L145) | Ventas y devoluciones salen de la base en una sola lista, en orden. |
| Asiento contrario | [`corte.py:122`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m31/backend/ventas/corte.py#L122) | Un corte guardado no se corrige: lo que se canceló después se resta en el siguiente. |

### Más allá del mínimo

- La consulta a mano del archivo y el código de la tienda dan lo mismo: 10 movimientos por $3,789.75.
- Lo pagado en la página web se muestra aparte ([`corte.py:107`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m31/backend/ventas/corte.py#L107)): ya está en el banco y nadie lo cuenta.
- Cada venta de la lista abre su pedido, que es lo primero que se busca cuando algo no cuadra.
- Una venta sin forma de pago anotada se dice, no se adivina.

### Cómo comprobarlo

```bash
docker compose run --rm pruebas python manage.py test ventas.tests.test_corte ventas.tests.test_corte_page
```

### Funciones futuras

- Avisar cuando lo que falta en efectivo es lo mismo que sobra en la terminal: suele ser una venta anotada con otra forma de pago.

<a id="m32-sql"></a>
## Práctica M32 · Agregación y funciones de ventana — dónde se cumple cada punto

Las consultas corren sobre los renglones de los pedidos de la tienda, en [`M32-agregar-y-rankear.sql`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m32/docs/entregas/sql/M32-agregar-y-rankear.sql).

| Punto del enunciado | Dónde se cumple |
|---|---|
| Totales por producto | [`:20`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m32/docs/entregas/sql/M32-agregar-y-rankear.sql#L20): renglones, kilos, total y promedio de los doce cortes. |
| `HAVING` con más de 50 | [`:44`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m32/docs/entregas/sql/M32-agregar-y-rankear.sql#L44): tres cortes pasaron de 50 kilos en el último mes. |
| `SUM` con `OVER (PARTITION BY …)` | [`:56`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m32/docs/entregas/sql/M32-agregar-y-rankear.sql#L56): cada renglón junto al total de su pedido. |
| `ROW_NUMBER`, `RANK` y `DENSE_RANK` | [`:81`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m32/docs/entregas/sql/M32-agregar-y-rankear.sql#L81): en pedidos con empate, que es donde se distinguen. |
| Total mayor a 5,000, de mayor a menor | [`:100`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m32/docs/entregas/sql/M32-agregar-y-rankear.sql#L100): once cortes. |

### Cómo se reparte un corte

```mermaid
flowchart LR
    M["Ventas del corte"] --> G["Agrupar por persona<br/>o por forma de pago"]
    G --> S["Sumar"]
    S --> R["Lugar: RANK"]
    S --> P["Parte del total: SUM … OVER ()"]
    R --> T["Cómo pagaron · Quién cobró"]
    P --> T
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Estrategia | [`corte.py:147`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m32/backend/ventas/corte.py#L147) | Una sola cuenta recibe por qué agrupar; la usan [`corte.py:126`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m32/backend/ventas/corte.py#L126) y [`corte.py:131`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m32/backend/ventas/corte.py#L131). |
| Objeto de valor | [`corte.py:68`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m32/backend/ventas/corte.py#L68) | Lugar, nombre, ventas, importe y porcentaje viajan juntos y no se cambian. |
| Página que se reparte | [`_reparto.html`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m32/backend/ventas/templates/ventas/_reparto.html) | La misma lista con barras sirve para el corte abierto y para uno guardado. |

### Más allá del mínimo

- Quien empata comparte el lugar y el siguiente se salta, como `RANK`.
- Una devolución se le resta a quien había cobrado esa venta.
- Los dólares cuentan en pesos al compararlos con lo demás.

### Cómo comprobarlo

```bash
docker compose run --rm pruebas python manage.py test ventas.tests.test_corte.SharesTests
```

### Funciones futuras

- La misma comparación por hora del día, para saber cuándo hace falta más gente.

<a id="m33-sql"></a>
## Práctica M33 · Subconsultas, CTE y tablas temporales — dónde se cumple cada punto

Las consultas corren sobre la base de la tienda, en [`M33-subconsultas-cte-y-temporales.sql`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m33/docs/entregas/sql/M33-subconsultas-cte-y-temporales.sql).

| Punto del enunciado | Dónde se cumple |
|---|---|
| Productos pedidos con una subconsulta, por nombre | [`:33`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m33/docs/entregas/sql/M33-subconsultas-cte-y-temporales.sql#L33): doce cortes. |
| Empleados con su departamento actual | [`:58`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m33/docs/entregas/sql/M33-subconsultas-cte-y-temporales.sql#L58): quien trabaja en la tienda, con su último renglón en el historial. |
| Lo mismo con una CTE | [`:82`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m33/docs/entregas/sql/M33-subconsultas-cte-y-temporales.sql#L82): primero se arma «lo actual» y después se une. |
| Tabla temporal local | [`:101`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m33/docs/entregas/sql/M33-subconsultas-cte-y-temporales.sql#L101): solo la ve la conexión que la hizo. |
| Tabla temporal global | [`:114`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m33/docs/entregas/sql/M33-subconsultas-cte-y-temporales.sql#L114): PostgreSQL no tiene `##tablas`; la más parecida es `UNLOGGED`. |
| Pedidos de un solo año | [`:133`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m33/docs/entregas/sql/M33-subconsultas-cte-y-temporales.sql#L133): con un rango de fechas, que sí aprovecha el índice. |
| Números sin sus dos primeros caracteres | [`:152`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m33/docs/entregas/sql/M33-subconsultas-cte-y-temporales.sql#L152): `NewSalesOrderNumber` y `NewPurchaseOrderNumber`. |

### Contra qué se compara un corte de caja

```mermaid
flowchart LR
    M["Ventas de cada corte de caja"] --> C1["CTE: cuánto vendió"]
    C1 --> C2["CTE: promedio de los cuatro<br/>anteriores del mismo día"]
    C1 --> R["Diferencia en porcentaje"]
    C2 --> R
    R --> A["Cortes de caja anteriores"]
    C2 --> H["Hoy llevas tanto de un día normal"]
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Consulta que se compone | [`corte.py:357`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m33/backend/ventas/corte.py#L357) | Lo que vendió cada uno se arma una vez; lo usan [`corte.py:328`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m33/backend/ventas/corte.py#L328) y [`corte.py:342`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m33/backend/ventas/corte.py#L342). |
| Ventana de los anteriores | [`corte.py:333`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m33/backend/ventas/corte.py#L333) | `ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING`: un corte nunca se compara consigo mismo. |
| Lectura en dos consultas | [`corte.py:336`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m33/backend/ventas/corte.py#L336) | La lista pregunta dos veces a la base, sean 3 cortes o 300. |

### Más allá del mínimo

- La consulta a mano y el código de la tienda dan los mismos 14 renglones en PostgreSQL.
- Un sábado se compara con sábados: vender menos un martes no es mala noticia.
- El primero de su día no inventa una comparación: muestra una raya.
- Desde cualquier corte de caja se llega al anterior y al siguiente.

### Cómo comprobarlo

```bash
docker compose run --rm pruebas python manage.py test ventas.tests.test_corte.HistoryTests ventas.tests.test_corte_page
```

### Funciones futuras

- Avisar cuando tres días seguidos venden menos de lo normal.

<a id="m34-sql"></a>
## Práctica M34 · Vistas, funciones y procedimientos — dónde se cumple cada punto

Los seis puntos corren sobre la base de la tienda, en [`M34-vistas-funciones-y-procedimientos.sql`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m34/docs/entregas/sql/M34-vistas-funciones-y-procedimientos.sql). La función que limpia un texto se quedó en el buscador.

| Punto del enunciado | Dónde se cumple |
|---|---|
| Vista con el producto y su precio | [`:21`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m34/docs/entregas/sql/M34-vistas-funciones-y-procedimientos.sql#L21), `v_costo_producto_simple`. |
| Vista con el historial de costos | [`:37`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m34/docs/entregas/sql/M34-vistas-funciones-y-procedimientos.sql#L37), `v_producto_con_costo`: el precio de hoy junto a lo que costó cada compra. |
| Función de descuento | [`:53`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m34/docs/entregas/sql/M34-vistas-funciones-y-procedimientos.sql#L53), `fn_calcular_descuento`. |
| Función que limpia un texto | [`:81`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m34/docs/entregas/sql/M34-vistas-funciones-y-procedimientos.sql#L81), `fn_limpiar_texto`. |
| Procedimiento con un precio mínimo | [`:98`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m34/docs/entregas/sql/M34-vistas-funciones-y-procedimientos.sql#L98). En PostgreSQL un `PROCEDURE` no devuelve filas: las deja en un cursor. |
| Ejecutarlo con 1000 | [`:113`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m34/docs/entregas/sql/M34-vistas-funciones-y-procedimientos.sql#L113): siete productos. |

### La misma regla de los dos lados

```mermaid
flowchart LR
    E["Se escribe: carbon"] --> L1["clean_text"]
    G["Guardado: Carbón de Mezquite"] --> L2["clean_text"]
    L1 --> C{"CARBON DE MEZQUITE<br/>¿lleva CARBON?"}
    L2 --> C
    C -->|sí| R["Lupa, catálogo, API,<br/>caja e inventario"]
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Función pura en la base | [`buscar_sin_acentos.sql:10`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m34/supabase/migrations/20261230000001_buscar_sin_acentos.sql#L10) | El mismo texto da siempre la misma respuesta, así que se puede indexar. |
| Especificación | [`search.py:28`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m34/backend/inventory/search.py#L28) | «Este campo lleva este texto» se escribe una vez y la usan [el catálogo](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m34/backend/ventas/catalog.py#L88) y [el inventario](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m34/backend/panel/inventario.py#L419). |
| Adaptador | [`search.py:33`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m34/backend/inventory/search.py#L33) | SQLite, donde corren las pruebas y la tienda de ejemplo, aprende la misma función. |

### Más allá del mínimo

- Quita cualquier acento, también el que viene escrito aparte de su letra, y la ñ cuenta como n.
- Los signos `%` y `_` se buscan como texto y no como comodines.
- La API pública no puede llamar la función: solo el servidor.

### Cómo comprobarlo

```bash
docker compose run --rm pruebas python manage.py test ventas.tests.test_buscar_sin_acentos
```

```bash
# la base de datos, en una desechable
bash supabase/tests/correr.sh
```

### Funciones futuras

- Encontrar aunque la palabra venga mal escrita, por ejemplo «arachera».

<a id="m35-sql"></a>
## Práctica M35 · Respaldo, restauración y permisos — dónde se cumple cada punto

El ejercicio crea la base `Paperclip` en un servidor vacío que se prende solo para eso: [`M35-respaldo-y-permisos.sql`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m35/docs/entregas/sql/M35-respaldo-y-permisos.sql).

| Punto del enunciado | Dónde se cumple |
|---|---|
| Base `Paperclip` en su carpeta y con su dueño | [`:32`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m35/docs/entregas/sql/M35-respaldo-y-permisos.sql#L32): en PostgreSQL la carpeta es un `TABLESPACE`. |
| Esquemas `RH` y `Ventas` y sus cinco tablas | [`:51`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m35/docs/entregas/sql/M35-respaldo-y-permisos.sql#L51) |
| Cinco CSV cargados | [`:64`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m35/docs/entregas/sql/M35-respaldo-y-permisos.sql#L64): 10, 100, 200, 500 y 1000 filas, de [`M35-csv/`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/ebac-m35/docs/entregas/sql/M35-csv). |
| `UsuarioVentas`, solo lectura en `Ventas` | [`:89`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m35/docs/entregas/sql/M35-respaldo-y-permisos.sql#L89), probado en [`:96`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m35/docs/entregas/sql/M35-respaldo-y-permisos.sql#L96): lee `Ventas`, no entra a `RH` y no escribe. |
| Respaldar, borrar y restaurar | [`:107`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m35/docs/entregas/sql/M35-respaldo-y-permisos.sql#L107) y [`:116`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m35/docs/entregas/sql/M35-respaldo-y-permisos.sql#L116) |
| Comprobar los conteos | [`:122`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m35/docs/entregas/sql/M35-respaldo-y-permisos.sql#L122): las mismas cinco cifras. |

### En la tienda: un respaldo que se prueba solo

```mermaid
sequenceDiagram
    participant D as Quien respalda
    participant R as respaldo.sh
    participant B as Base de la tienda
    participant V as PostgreSQL vacío
    D->>R: docker compose run respaldo
    R->>B: Abre un instante, como el usuario respaldo
    B-->>R: Copia (pg_dump) y huella de cada tabla
    R->>V: Restaura la copia
    V-->>R: Huella de cada tabla restaurada
    alt Todo es igual
        R-->>D: Probado: 72 tablas y 44151 renglones
    else Algo cambió
        R-->>D: El respaldo NO sirve, y en qué tablas
    end
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Mínimo privilegio | [`usuario_de_respaldo.sql:28`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m35/supabase/migrations/20261230000002_usuario_de_respaldo.sql#L28) | El usuario del respaldo lee todo y no cambia nada, ni por medio de una función. |
| Un solo instante | [`respaldo.sh:88`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m35/backend/scripts/respaldo.sh#L88) | La copia y la huella salen del mismo momento, aunque entre una venta a la mitad. |
| Comparar por huella | [`respaldo.sh:46`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m35/backend/scripts/respaldo.sh#L46) | No basta con contar: un precio cambiado con los mismos renglones también se nota. |
| Generador de filas | [`hoja.py:32`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m35/backend/ventas/hoja.py#L32) | La hoja para Excel sale renglón por renglón. La entrega [`corte.py:81`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m35/backend/ventas/views/corte.py#L81). |

### Más allá del mínimo

- Un respaldo que no pasa la prueba se queda con el nombre `-sin-probar`.
- Uno guardado se puede volver a probar meses después, sin la base.
- La contraseña se escribe al momento: no se guarda ni se enseña.
- «Corte de caja» baja todos los cortes de caja en una hoja para Excel, y lo que alguien escribió en una nota nunca corre como fórmula.

### Cómo comprobarlo

```bash
bash backend/scripts/respaldo_prueba.sh
```

```bash
docker compose run --rm pruebas python manage.py test ventas.tests.test_corte_page
```

Para respaldar la base de verdad, su dueño le pone contraseña al usuario `respaldo` una sola vez, a mano, y corre:

```bash
docker compose --env-file backend/.env run --rm respaldo
```

### Funciones futuras

- Que se haga solo cada noche y avise si no sirvió.
- Probar la restauración en un proyecto nuevo de Supabase: hasta hoy se probó en un PostgreSQL vacío.

<a id="m36-sql"></a>
## Práctica M36 · Diseño de la base de datos — dónde se cumple cada punto

La solicitud, el diagrama y las formas normales están en [`M36-solicitud-y-diagrama.md`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/docs/entregas/sql/M36-solicitud-y-diagrama.md); el modelo corre en [`M36-modelo-de-datos.sql`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/docs/entregas/sql/M36-modelo-de-datos.sql).

| Punto del enunciado | Dónde se cumple |
|---|---|
| Solicitud de requerimientos, con entidades en negrita y atributos en cursiva | [Sección 1](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/docs/entregas/sql/M36-solicitud-y-diagrama.md#1-solicitud-de-requerimientos) |
| Diagrama entidad-relación con llaves y cardinalidades | [`M36-diagrama.svg`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/docs/entregas/sql/M36-diagrama.svg): catorce tablas y catorce relaciones con pata de gallo. |
| Tercera forma normal | [Sección 4](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/docs/entregas/sql/M36-solicitud-y-diagrama.md#4-hasta-la-tercera-forma-normal), de un renglón con todo a sus tablas. |
| `IDENTITY` | [`:90`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/docs/entregas/sql/M36-modelo-de-datos.sql#L90): en PostgreSQL es `GENERATED ALWAYS AS IDENTITY`. |
| `NOT NULL` y llaves primarias | [`:49`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/docs/entregas/sql/M36-modelo-de-datos.sql#L49) |
| Llaves foráneas con su nombre | [`:107`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/docs/entregas/sql/M36-modelo-de-datos.sql#L107) |
| Reglas con `CHECK` y `UNIQUE` | [`:86`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/docs/entregas/sql/M36-modelo-de-datos.sql#L86) y [`:126`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/docs/entregas/sql/M36-modelo-de-datos.sql#L126) |
| Que las reglas se cumplan | [`:319`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/docs/entregas/sql/M36-modelo-de-datos.sql#L319): se intentan romper ocho y la base detiene las ocho. |

### En la tienda: el proveedor se escribe una sola vez

```mermaid
erDiagram
    suppliers |o--o{ purchase_lots : surte
    products ||--o{ purchase_lots : "llega en"
    purchase_lots |o--o{ stock_movements : "sube la existencia"
    suppliers {
        bigint id PK
        text name UK "sin acentos ni mayúsculas"
        timestamptz created_at
    }
    purchase_lots {
        bigint id PK
        integer product_id FK
        bigint supplier_id FK "antes: el nombre escrito a mano"
        numeric qty
        numeric total_cost
        timestamptz created_at
    }
```

| Patrón | Dónde | Para qué |
|---|---|---|
| Tercera forma normal | [`proveedores.sql:17`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/supabase/migrations/20261230000003_proveedores.sql#L17) | El nombre depende del proveedor, no de la compra. |
| Mudanza sin perder datos | [`proveedores.sql:51`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/supabase/migrations/20261230000003_proveedores.sql#L51) | Los nombres ya escritos pasan a la tabla, y se puede regresar. |
| Buscar o crear en una sola orden | [`proveedores.sql:81`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/supabase/migrations/20261230000003_proveedores.sql#L81) | Dos compras a la vez no escriben dos veces al mismo. |
| Puerta única a la base | [`services.py:508`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/backend/ventas/services.py#L508) | La compra y su proveedor se guardan juntos o no se guarda nada. |
| Sumar en la consulta | [`inventario.py:383`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/backend/panel/inventario.py#L383) | A quién se le compró y cuánto en treinta días, en una sola consulta. |

### Más allá del mínimo

- «rastro municipal» y «Rástro  Municipal» son el mismo proveedor.
- Un nombre mal escrito se corrige una vez para todas sus compras ([`views_compras.py:426`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/backend/panel/views_compras.py#L426)). Si ya existía el otro, los dos se juntan.
- El historial dice de quién vino cada compra y se puede buscar por proveedor.
- Un proveedor con compras no se puede borrar, y ningún cliente los ve.

### Cómo comprobarlo

```bash
docker compose run --rm pruebas python manage.py test panel.test_proveedores
```

Las reglas de la base se prueban en [`proveedores.sql`](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/blob/ebac-m36/supabase/tests/proveedores.sql), 36 pruebas.

### Funciones futuras

- Comparar a cuánto da el kilo cada proveedor.
- Teléfono y días de entrega de cada uno.

<a id="folio"></a>
## Función nueva, fuera de las entregas · El folio del día

Cada pedido se llama por su número del día: 1, 2, 3… y al día siguiente empieza otra vez en 1. Antes la tienda lo llamaba por ocho letras de su código («34da1628»), que nadie puede decir en voz alta en el mostrador. El código largo no se va: sigue siendo la llave del pedido, está en su dirección y en el código de barras del ticket.

| Qué hace | Dónde vive |
|---|---|
| Da el número cuando nace el pedido, uno por uno y por día de la tienda | [`20261229000003_folio_del_dia.sql:49`](supabase/migrations/20261229000003_folio_del_dia.sql#L49). Lo hace la base, así que dos ventas al mismo tiempo nunca toman el mismo. |
| Dice cómo se llama un pedido | `folio`, [`models.py:99`](backend/ventas/models.py#L99). Un pedido de antes, sin número, conserva su código. |
| Distingue dos pedidos con el mismo número | En el tablero, el de otro día lleva su fecha: «#9 · 28 dic». La pone `with_labels`, [`comun.py:182`](backend/ventas/views/comun.py#L182), con la medianoche de la tienda. |
| Lo enseña | Tablero, ticket, comanda, historial, detalle, «Mi cuenta», el pedido confirmado y el asistente («la cuenta del pedido #14», `DAILY`, [`asistente.py:269`](backend/panel/asistente.py#L269)). |

**Cómo comprobarlo:** `bash supabase/tests/correr.sh` prueba la medianoche de San Luis Potosí, una venta que falla y devuelve su número, y dos ventas a la vez. `ventas.tests.test_folio` prueba las páginas.

<a id="paquetes"></a>
## Función nueva, fuera de las entregas · Paquetes desde el administrador

La carnicería ya vende paquetes para asar, con carteles. Ahora la administradora los arma en el panel: busca los productos, pone cantidades, precio y para cuántas personas es, y el paquete aparece en la tienda. Ahí mismo decide qué productos salen en la portada: en el carrusel, en «Lo nuevo» y en «Lo que se lleva la gente». Todo sin tocar código.

| Qué hace | Dónde vive |
|---|---|
| Armar y editar un paquete | `package_create` y `package_update`, [`views_packages.py`](backend/inventory/views_packages.py), con el constructor de React en [`src/paquetes/`](src/paquetes/). |
| Las reglas: qué lleva, para cuántos alcanza y qué sale en la portada | [`inventory/packages.py`](backend/inventory/packages.py). Ningún otro archivo las repite. |
| Las tablas, la copia por pedido y el inventario por corte | [`20261222000001_paquetes_y_portada.sql`](supabase/migrations/20261222000001_paquetes_y_portada.sql). |
| Carrusel, «Lo nuevo» y «Lo que se lleva la gente» | `_showcase`, [`landing.py`](backend/ventas/views/landing.py). Lo elegido va primero y los lugares libres se llenan solos; «Lo nuevo» solo aparece si hay algo elegido. |
| Ficha con lo que trae, carrito y aviso de existencias | [`_ficha.html`](backend/ventas/templates/ventas/parciales/_ficha.html) y `_warned_by_its_cuts`, [`checkout_total.py`](backend/ventas/checkout_total.py). |
| Comanda con lo que hay que cortar para todos los paquetes del pedido | [`_renglon.html`](backend/ventas/templates/ventas/comanda/_renglon.html). |
| Página del paquete en el panel: qué trae, para cuántos alcanza y cuánto cuesta por separado | `product_detail`, [`inventory/views.py`](backend/inventory/views.py). |

### Cómo se guardan

```mermaid
erDiagram
    PRODUCTS ||--o| PACKAGES : "es un paquete"
    PACKAGES ||--|{ PACKAGE_ITEMS : "trae"
    PRODUCTS |o--o{ PACKAGE_ITEMS : "producto, o texto que no se cuenta"
    PRODUCTS ||--o{ LANDING_PICKS : "sale en la portada"
    ORDER_ITEMS ||--o{ ORDER_ITEM_COMPONENTS : "copia de lo vendido"
    PRODUCTS |o--o{ ORDER_ITEM_COMPONENTS : "descuenta su inventario"
    PACKAGES {
        int product_id PK
        smallint serves "para cuántas personas"
    }
    PACKAGE_ITEMS {
        int product_id "vacío si es texto"
        numeric amount "por paquete"
        text unit "kg, piece o package"
        bool is_extra "complemento"
    }
    ORDER_ITEM_COMPONENTS {
        int order_item_id FK
        numeric amount "por paquete"
    }
    LANDING_PICKS {
        text section "carousel, new o popular"
        smallint position
    }
```

Tres decisiones explican el diseño:

- **Composición.** Un paquete es un producto con renglones, no una copia de sus cortes. El carrito, el cobro y las devoluciones lo tratan como a cualquier producto.
- **Copia por pedido.** Al crear el pedido, un disparador guarda lo que traía el paquete. Si después cambia el paquete, lo vendido no cambia.
- **Sin existencias propias.** Al venderse se descuentan sus cortes, y lo que falte se debe por corte. Si un corte está agotado, el paquete no se cobra. Por eso el panel recibe, cuenta y compra cortes, no paquetes.

### Cómo comprobarlo

```bash
cd backend
uv run python manage.py test inventory.test_packages inventory.test_views_packages panel.test_packages_in_panel ventas.tests.test_packages_in_store
cd ..

# el constructor y la ficha, siempre dentro de Docker
docker compose run --rm app npm test -- src/paquetes src/products

# la base de datos, en una desechable
supabase/tests/correr.sh
```

Y en el navegador, con `backend/scripts/preview.sh`, que trae los seis paquetes de los carteles como datos de ejemplo: entrar a «Productos y precios», «Armar paquete», guardar uno con la casilla del carrusel y abrir la portada.

### Antes de publicarlo

La migración se aplica **primero** y el código después: el catálogo ya consulta la tabla `packages` y sin ella la tienda no abre. Hasta hoy solo ha corrido en una base desechable y en la vista previa, no en la base real.

### Lo que todavía no hace

- La web cobra el paquete completo. Los carteles piden 50 % de anticipo: falta que la dueña decida si la web también, y con cuánto tiempo de aviso.
- Un corte que se vende por piezas de un lote descuenta sus kilos, pero no las piezas que quedan del lote. Lo mismo pasa ya con la venta suelta por peso.
- El costo de los cortes no se congela en el pedido, así que un paquete no entra al cálculo de margen. La gráfica de ventas lo cuenta como un producto, no por sus cortes.
- El mostrador puede vender un paquete aunque falte un corte, igual que con los cortes sueltos.
- Si la dueña cambia un paquete mientras alguien lo está pagando, ese pedido lleva el contenido nuevo al precio que vio.

<a id="panel-nueve-vistas"></a>

## Función nueva, fuera de las entregas · El panel en nueve vistas

El panel tenía una página para cada cosa y varias repetían lo mismo. Ahora son nueve vistas y cada una junta lo suyo en secciones. Las direcciones viejas siguen abriendo: llevan a la sección que las reemplazó ([`views_redirects.py`](backend/panel/views_redirects.py)).

| Vista | Qué reúne | Dónde vive |
|---|---|---|
| Inicio | Cómo va la tienda por hora, día, semana, mes, seis meses o año. | [`inicio.html`](backend/ventas/templates/ventas/inicio.html) |
| Pedidos | El tablero completo, las entregas y el historial, y la nueva venta con su ticket. | [`tablero.py`](backend/ventas/views/tablero.py), [`src/panel/`](src/panel/) |
| Inventario | Productos y precios, entradas y conteo, paquetes, descuentos e historial. | [`panel/inventario.py`](backend/panel/inventario.py) |
| Clientes | El plan de afiliados: niveles, puntos y descuentos. | [`clientes.html`](backend/templates/panel/clientes.html), [`panel/lealtad.py`](backend/panel/lealtad.py) |
| Asistente | Un chat que contesta con los datos de la tienda, y la agenda. | [`panel/asistente.py`](backend/panel/asistente.py), [`panel/agenda.py`](backend/panel/agenda.py) |
| Trabajadores | Quién está conectado, cuántos pedidos y kilos sacó cada persona, quién reparte hoy, cómo llegan los pedidos y el alta del equipo, solo con un teléfono comprobado por SMS. | [`trabajadores.html`](backend/templates/panel/trabajadores.html), [`cuenta_con_telefono_verificado.sql`](supabase/migrations/20261231000001_cuenta_con_telefono_verificado.sql) |
| BuildAds y ProductAds | Todavía nada: dicen «Página en desarrollo». | [`proximamente.html`](backend/templates/panel/proximamente.html) |
| Ajustes | Tienda, pedidos, envío, dólares, apariencia y cuenta. | [`panel/ajustes.py`](backend/panel/ajustes.py) |

El menú sale de una sola lista, [`menu.py`](backend/panel/menu.py), que leen la barra lateral, la barra del celular y «Más».

### Cómo comprobarlo

```bash
cd backend
uv run python manage.py test panel ventas
```

### Lo que todavía no hace

- El chat del asistente contesta con reglas escritas en el código, sin un modelo de IA.
- Los porcentajes de los niveles de clientes son de ejemplo: los decide la dueña.

## Función nueva, fuera de las entregas · Trabajadores y reparto de los pedidos

Quien trabaja en la tienda entra con su misma cuenta de cliente y en «Mi cuenta → Trabajo» tiene su propio tablero, con solo sus pedidos. Los mueve con el botón, arrastrando o deslizando el dedo.

| Quién | Sus etapas |
|---|---|
| Prepara | Tomado → En preparación → Listo, para recoger o para envío |
| Reparte hoy | Listo para ruta → En ruta → Entregado, con el código de la clienta |

La dueña decide en Trabajadores quién reparte hoy y cómo llegan los pedidos:

- **Automático.** El pedido más antiguo le toca a quien lleva más tiempo libre, y el siguiente es para el primero que termine. Solo cuenta a quien tiene abierto su tablero: todavía no hay aviso con sonido ni notificación en el celular.
- **Cada quien toma.** Todos ven los nuevos. El más rápido se lo queda y al otro se le recarga el tablero con los que quedan.

```mermaid
sequenceDiagram
    participant B as Tablero de Beto
    participant M as Tablero de Marta
    participant T as Django (cuentas/turnos.py)
    participant D as Base de datos
    B->>T: ¿qué me toca?
    T->>D: candado del reparto y pedidos sin dueño
    D-->>T: 4 pedidos, 3 personas libres
    T->>D: uno para cada quien, el más antiguo primero
    M->>T: Listo (termina el suyo)
    T->>D: el cuarto pedido es para Marta
    T-->>M: su tablero con el pedido nuevo
    Note over B,D: En «Cada quien toma», dos toques a la vez:<br/>la base acepta uno y al otro le responde 409 con lo que queda
```

| Patrón | Dónde está |
|---|---|
| Candado: un solo reparto a la vez | `repartir`, [`turnos.py`](backend/cuentas/turnos.py) |
| Un dueño por pedido: la llave única decide quién llegó primero | `claim_order` y `take_order`, [`ventas/models.py`](backend/ventas/models.py) |
| Máquina de estados: un pedido solo avanza a la etapa que sigue | `mover`, [`tablero.py`](backend/cuentas/tablero.py) |

Hoy es una regla y no un modelo de IA: con los mismos pedidos y las mismas personas siempre da el mismo resultado, responde al momento y no cuesta. Para repartir por WhatsApp está pedido un modelo de IA, que todavía no existe.

**Cómo comprobarlo:** `docker compose run --rm pruebas python manage.py test api.tests.test_turnos api.tests.test_tablero`. Tres de esas pruebas ponen a varias personas a tocar el mismo pedido en el mismo instante y solo corren en Postgres.

## Tienda pública: criterios visuales vigentes

Viven en una sola lista: [AGENTS.md, «Decisiones de diseño vigentes»](AGENTS.md#decisiones-de-diseño-vigentes-eduardo-actualizado-2026-12-23). Si algo cambia, se corrige ahí y en Engram (`carni-mvp/decisiones-diseno-vigentes`), nunca en una copia aparte.

## Práctica m29 · React III — dónde se cumple cada requisito

Esta práctica no es un ejercicio aparte: **está construida dentro del producto
real**, la tienda en línea de la Carnicería El Señor de La Misericordia (San Luis
Potosí). Los requisitos técnicos se cumplen íntegros; lo que cambió es el
dominio, no la técnica.

| Requisito de la práctica | Dónde vive | Archivo |
|---|---|---|
| **Custom hook** con carga, éxito y error | `useSupabaseQuery` | [`src/hooks/useSupabaseQuery.ts`](src/hooks/useSupabaseQuery.ts) |
| **Petición GET a una API** | `getProductById` / `getProducts` contra Supabase | [`js/modules/supabase.js:163`](js/modules/supabase.js) |
| **Formulario controlado** | Modo, cantidad, unidad, grosor y observaciones | [`src/pages/ProductoDetalle.tsx`](src/pages/ProductoDetalle.tsx) |
| **Renderizado condicional**: cargando · error · vacío | Las tres ramas, más los tres modos de compra | [`src/pages/ProductoDetalle.tsx`](src/pages/ProductoDetalle.tsx) |
| **Botón de reintentar** | `reintentar()` — un contador en las dependencias del efecto | [`src/hooks/useSupabaseQuery.ts`](src/hooks/useSupabaseQuery.ts) |
| **Dos rutas con React Router** | `/` y `/producto/:id` | [`src/entry/products.tsx`](src/entry/products.tsx) |
| **`useParams`** | El id del producto sale de la URL | [`src/pages/ProductoDetalle.tsx`](src/pages/ProductoDetalle.tsx) |
| **`<Link>` en cada elemento** | De cada tarjeta del catálogo a su ficha | [`src/components/ProductCard/ProductCard.tsx`](src/components/ProductCard/ProductCard.tsx) |

### Custom hooks, más allá del mínimo

El módulo pide un custom hook. La práctica trae **cuatro**, y cada uno existe por
una de las dos razones que da la clase — reutilización o complejidad:

| Hook | Por qué se extrajo |
|---|---|
| [`useSupabaseQuery`](src/hooks/useSupabaseQuery.ts) | **DRY.** Toda petición tiene los mismos tres estados |
| [`useUnidadInteligente`](src/hooks/useUnidadInteligente.ts) | **Complejidad.** Convierte 0.5 kg → 500 g y 1000 g → 1 kg |
| [`usePedido`](src/hooks/usePedido.ts) | **DRY.** El pedido lo comparten las tres páginas |
| [`CarrilCategorias`](src/components/CarrilCategorias/CarrilCategorias.tsx) | Estado de desplazamiento propio |

### Sobre `HashRouter` y no `BrowserRouter`

El sitio se publica en dos destinos que sirven desde raíces distintas: Netlify
desde `/` y GitHub Pages desde `/Landingpages-Carni.pwa/`. Un router de ruta
necesitaría un `basename` por destino **más una regla de reescritura en el
servidor**, para que `/producto/12` —una URL sin archivo detrás— no diera 404.
Un hash nunca llega al servidor. La ruta, `useParams` y `<Link>` funcionan igual.

## Entrega EBAC React

- La práctica React alineada a la consigna de EBAC vive en `src/App.js`, `src/components/Header.js`, `src/components/Song.js` y `src/App.css`.
- La página de revisión para esa práctica se encuentra en `ebac-react.html`.
- La app usa componentes de clase y `componentDidMount` en `App.js`, sin eliminar el resto del trabajo realizado en el MVP principal.

---

## Estado Real del Proyecto

### Resumen ejecutivo

- **Existe hoy**: frontend navegable con landing, catálogo, auth (Supabase), carrito con persistencia a BD, PWA, dashboard admin con stats reales y panel de pedidos.
- **Frontend híbrido, a propósito**: las páginas siguen siendo HTML servido por Vite, y las partes que necesitan datos vivos se montan como islas de React sobre ellas (`src/entry/*.tsx` → `mountReactNode`). No es una SPA y no pretende serlo: cada página carga solo el JavaScript de sus islas.
- **Backend operativo**: Supabase local con migrations, RLS, triggers, RPCs y seed data. Auth basado en `profiles.role`, protección de admin pages, y función transaccional `create_order_with_items`.
- **Existe hoy para EBAC Phase 1**: script Node.js en raíz con `CommonJS`, `axios`, `dotenv` y `chalk`, separado del frontend.
- **Todavía no existe dentro del repo**: dashboard cliente real, flujos n8n, campañas Meta Ads activas, search dinámico y automatizaciones operativas.
- **Criterio vigente de entrega**: toda mejora debe empujar Carni-mvp hacia una web moderna, funcional y segura; no se acepta rediseño superficial, regresión de rutas ni deterioro de páginas fuera de la landing.

### Qué funciona hoy

| Módulo                              | Estado       | Detalle                                                                                                                    |
| ----------------------------------- | ------------ | -------------------------------------------------------------------------------------------------------------------------- |
| **Landing page**                    | ✅ Funcional | Encabezado pegado que va de transparente sobre el video a negro sólido, video hero, bento de categorías, vitrina y secciones comerciales |
| **Encabezado**                      | ✅ Funcional | Tres zonas con el logo centrado —0px de desvío medido a 375, 414, 768 y 1024—. El clima se oculta por debajo de 576px porque no cabe |
| **Bento de categorías**             | ✅ Funcional | Nueve baldosas leídas de `public.categories`, revelado escalonado por `IntersectionObserver`, y la ficha completa al pasar el cursor. En táctil va siempre abierta: sin `:hover` no hay nada que revelar |
| **Vitrina ("Lo que se lleva la gente")** | ✅ Funcional | Carrusel de Bootstrap con seis cortes y cuatro fichas de producto, todo leído de `public.products`. No usa la tabla `promotions`: está vacía y además es de cupones de descuento, no de tarjetas |
| **Catálogo webcommerce**            | ✅ Funcional | Cards por categoría, filtros y render dinámico                                                                             |
| **Carrito de compras**              | ✅ Funcional | `localStorage` + persistencia a Supabase vía RPC `create_order_with_items`, delivery o pickup                              |
| **Auth (Login/Registro)**           | ✅ Funcional | Supabase Auth, trigger `handle_new_user` crea profile, role-based admin check                                              |
| **PWA + Offline**                   | ✅ Funcional | `manifest.json`, service worker y `offline.html`                                                                           |
| **Dashboard admin**                 | ✅ Funcional | Stats dinámicos (pedidos, ingresos, stock bajo), protección con `verifyAdminSession()`                                     |
| **Dashboard cliente**               | 🔲 Pendiente | Sin perfil operativo, score ni historial real                                                                              |
| **Programa de afiliados**           | 🔲 Pendiente | No implementado aún en UI ni backend                                                                                       |
| **Supabase**                        | ✅ Operativo | 3 migrations, RLS en 7 tablas, 8 RPCs, triggers auth, seed data con 14 productos reales                                    |
| **n8n**                             | 🔲 Pendiente | Sin workflows versionados en este repo                                                                                     |
| **Infraestructura contenedorizada** | ✅ Operativo | `docker compose up` prende la tienda, el panel y el admin con datos de ejemplo; todas las versiones van fijas en `.devcontainer/` |

### Estructura real del repositorio

```text
Carni-mvp/
├── compose.yaml                 (docker compose up)
├── .devcontainer/
│   ├── docker-compose.yml       (los dos servicios: tienda y app)
│   ├── tienda.Dockerfile        (Django)
│   ├── Dockerfile               (Node)
│   └── devcontainer.json        (VS Code)
├── README.md
├── index.html
├── products.html
├── accessweb.html
├── admin-customers.html
├── admin-orders.html
├── offline.html
├── css/
├── js/
│   └── modules/
│       ├── core/        # auth, cart, search, loyalty
│       ├── pages/       # admin, dashboard
│       ├── utils/       # admin-auth, helpers
│       └── supabase.js  # client + helpers (getProducts, createOrder, etc.)
├── img/
│   ├── carrusel_products/
│   ├── products/
│   └── recursos_web/
├── supabase/
│   ├── config.toml
│   ├── seed.sql           # 5 categorías + 14 productos reales
│   └── migrations/
│       ├── 202604100001_initial_schema.sql
│       ├── 202604100002_rls_policies.sql
│       └── 202604100003_functions.sql
├── docs/
│   ├── IMPLEMENTATION_PLAN.md
│   ├── SUPABASE_SCHEMA_README.md
│   └── TASK_PLAN.md
├── agents/
│   ├── AGENTS.md
│   ├── STITCH_REDESIGN_PROMPT.md
│   ├── agents/
│   ├── orchestrator/
│   ├── subagents/
│   ├── skills/
│   └── workflows/
├── manifest.json
├── netlify.toml
├── package.json
└── vite.config.js
```

### Aclaracion documental

Este repo mantiene una capa local minima en `AGENTS.md` y `agents/AGENTS.md` para versionar reglas del producto, sin duplicar la plataforma global del usuario.
Los agentes, subagentes, skills y workflows locales viven dentro de `agents/`.
`.github/` queda reservado para integraciones de plataforma como GitHub Actions.
`docs/` queda reservado para planes versionados del proyecto.

### Prender la tienda con un solo comando

Solo hace falta tener [Docker](https://docs.docker.com/get-started/get-docker/). Node, Python y todas las librerías vienen dentro, cada una con su versión fija; en la computadora no se instala nada más.

```bash
git clone -b practicas-ebac https://github.com/pipeTawns-x/Landingpages-Carni.pwa.git
cd Landingpages-Carni.pwa
docker compose up
```

| Dirección                      | Qué es                                                              | Cómo se entra                                                                                                |
| ------------------------------ | ------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| `http://127.0.0.1:8000/`       | La tienda: portada, productos y bolsa                               | Sin cuenta                                                                                                   |
| `http://127.0.0.1:8000/panel/` | El panel con el que se atiende la carnicería                        | Con el enlace de invitado que escribe el mismo comando; dura un día y cada arranque da uno nuevo             |
| `http://127.0.0.1:8000/admin/` | El admin de Django, la pantalla azul de quien programa              | Con la clave que cada quien crea: `docker compose exec tienda python manage.py createsuperuser`               |
| `http://127.0.0.1:8025/`       | El buzón de esta computadora: ahí caen los correos y los SMS        | Sin cuenta                                                                                                   |

- Los productos y precios son los de `supabase/seed.sql`; las ventas y los clientes son inventados y el cobro con tarjeta es simulado. No necesita llaves.
- Las cuentas nuevas se crean ahí mismo con Supabase Auth: el código de seis números llega por correo y por SMS al buzón, y nada sale de la computadora.
- `sh backend/scripts/carni.sh prender` hace lo mismo y además usa, si están en el `.env` de la raíz, la llave de prueba de Stripe (`STRIPE_SECRET_KEY=sk_test_…`: se paga en su página sin mover dinero) y las de Twilio (`CARNI_SMS=twilio`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_VERIFY_SERVICE_SID`: los códigos llegan a teléfonos reales). Con `apagar` se apaga todo y con `estado` se ve qué está prendido.
- Solo la abre la misma computadora. Si el puerto 8000 está ocupado: `CARNI_PUERTO=8010 docker compose up`.
- Lo que se cambia se conserva al apagar (`docker compose down`). Con `docker compose down -v` se borran los datos de ejemplo y el siguiente arranque los arma otra vez, con la fecha de ese día.
- Las cuentas de la tienda publicada viven en Supabase, que se prende aparte (más abajo).

Dónde está fija cada versión. `backend/panel/test_preview_docker.py` falla si una imagen se queda sin fijar o si Python deja de ser el mismo en Docker, en Render y en la computadora.

| Qué                                        | Versión                | Dónde se fija                                                               |
| ------------------------------------------ | ---------------------- | --------------------------------------------------------------------------- |
| Python                                     | 3.12.11                | `.devcontainer/tienda.Dockerfile`, `backend/.python-version`, `render.yaml` |
| Django y lo demás de Python                | 5.2.20                 | `backend/uv.lock`                                                           |
| Node                                       | 20.19.2                | `.devcontainer/Dockerfile`                                                  |
| React · Tailwind · Vite · TypeScript · Jest | 18.3 · 4.3 · 7.3 · 6.0 · 30.5 | `package-lock.json`                                                  |
| Supabase Auth · su base · Mailpit          | 2.189.0 · 17.6.1.095 · 1.22.3 | `.devcontainer/docker-compose.yml`                                    |

### Cambiar el código sin instalar nada

```bash
docker compose up --watch                          # lo que se guarda en backend/ se ve al recargar la página
docker compose run --rm app npm test               # las pruebas de las pantallas
docker compose run --rm app npm run build:django   # arma las pantallas de React que sirve Django
docker compose run --rm --service-ports app npm run dev   # las páginas heredadas, en http://localhost:3002/
```

En VS Code, «Reopen in Container» abre el servicio `app` con las librerías ya puestas.

### Con Supabase, para probar cuentas reales

Supabase trae sus propios contenedores y los maneja su herramienta, `supabase`. Las llaves van en `.env` y en `backend/.env`, que son privados y no se suben.

```bash
supabase start          # Postgres, cuentas y su panel
supabase db reset       # migraciones y supabase/seed.sql
supabase status         # los valores que van en .env

# Cuentas de prueba
# admin@carni.local / Admin12345!  (role=admin)
# cliente@carni.local / Cliente12345!  (role=customer)
```

### Schema de base de datos

| Tabla         | Descripción                                         |
| ------------- | --------------------------------------------------- |
| `profiles`    | Perfil de usuario (full_name, phone, role, points)  |
| `categories`  | Categorías de productos (5 seed)                    |
| `products`    | Catálogo (price_per_kg, stock, is_active) — 14 seed |
| `orders`      | Pedidos con estado y delivery type                  |
| `order_items` | Items de pedido (quantity_kg, unit_price, subtotal) |
| `favorites`   | Productos favoritos del usuario                     |
| `promotions`  | Códigos de descuento con validación                 |

### Limitaciones conocidas (v1)

- **Dos carritos conviven.** `js/modules/core/cart.js` es un modal centrado y lo cargan las dos páginas; `src/components/CartPanel/` es un cajón lateral en React montado solo en el catálogo. Comparten la misma llave de almacenamiento, `carni_cart_v1`, así que no hay carrito fantasma — pero el objetivo es dejar solo el cajón, y eso no está hecho.
- **Pedido trifásico: la interfaz antes que los datos.** Por peso funciona (`price_per_kg`) y en libras también (`price_per_lb`). Por precio es derivable pero nadie decidió cómo redondear al pesar. **Por pieza y por grosor no tienen columna en ninguna migración**: P-19 y P-20.
- **Búsqueda**: la lupa manda a `products.html`; no hay panel de sugerencias en la landing.
- **Dashboard cliente**: `dashboard.js` existe pero su contenedor HTML no tiene página dedicada.
- **Las fotos del catálogo son miniaturas.** `filet_mignon.webp` mide 248×193 px. Por eso la diapositiva se parte en dos columnas desde 1024 en vez de ir a sangre completa: a todo el ancho se vería como una mancha. Se arregla con fotografía real, no con CSS.
- **Pagos**: sin pasarela integrada. Los pedidos se crean con status `pending`.
- **n8n/Automatización**: sin workflows en producción.
- **El sitio publicado vive en Netlify**, no en GitHub Pages. Pages sigue publicando la rama `practicas-ebac` por su cuenta y sirve la raíz sin construir, así que ahí React no se ejecuta. Queda decidir qué se hace con esa publicación: **P-04**.
- **Hay tres sitios de Netlify** colgando de este mismo repositorio. Los tres construyen en cada push.
- **BuildAds y ProductAds están congelados** por `docs/DECISION_ALCANCE_2026-08-13.md` hasta que el dueño entregue márgenes reales. Hay un blueprint con las decisiones abiertas, sin una línea de implementación.

---

## Visión del Producto

Carni-mvp busca transformar una carnicería tradicional en una plataforma digital completa: catálogo, carrito, auth, perfiles, dashboard operativo, automatización comercial e inteligencia aplicada a ventas y retención.

### Dirección estratégica consolidada

- **Frontend first, backend safe**: primero estabilizar y elevar el MVP actual sin romper rutas, IDs ni flujos existentes.
- **Marca, no solo catálogo**: la web debe comunicar identidad, confianza y experiencia premium local.
- **Centro operativo**: el dashboard admin debe evolucionar hacia ventas, promociones, campañas, tickets, analytics y consultas tipo RAG.
- **Relación continua con cliente**: afiliados, score, recompensas, historial y segmentación.
- **Colaboración IA 2026**: Stitch para exploración visual, Claude/Copilot/OpenCode para aterrizar implementación y revisión humana obligatoria antes de cambios de impacto.

### Prioridad actual

1. Consolidar el frontend existente y corregir deuda visual, responsive y de consistencia.
2. Rediseñar la experiencia comercial sin romper la base funcional actual.
3. Preparar la transición ordenada hacia Supabase, n8n y dashboards realmente operativos.

### Criterio actual de calidad

- **Rediseño real, no recolor**: el estándar esperado no es cambiar la paleta y ya; debe mejorar jerarquía visual, espaciado, padding, cards, composición y consistencia entre landing, ecommerce y paneles.
- **Cobertura completa del sitio**: cualquier rediseño debe revisar `index.html`, `products.html`, `accessweb.html` y las vistas administrativas relacionadas (el panel lo sirve Django desde `backend/templates/`). No se considera válida una mejora que solo favorece la landing.
- **Cero regressions funcionales**: no se deben romper rutas, navegación, carga de páginas, flujos públicos, vistas admin, ni compatibilidad con la estructura actual del proyecto.
- **Referencias como inspiración, no copia**: los assets visuales del workspace sirven para elevar el criterio estético, especialmente en bento grid, espaciado y densidad visual, sin clonar layouts literal o ciegamente.
- **Base apta para entorno real**: toda mejora debe dejar el proyecto más cerca de un producto real, con mejor UX, mejor legibilidad, mejor organización visual y una ruta clara hacia seguridad de acceso.

### Guardrails de rediseño

- Mantener la navegación existente y validar manualmente que las páginas principales sigan cargando después de cada cambio.
- No introducir cambios visuales que oculten errores funcionales o de routing.
- No mezclar lenguajes visuales distintos entre páginas públicas y paneles internos.
- Mejorar el bento grid con proporciones intencionales, más aire, mejor padding y ritmo visual más moderno.
- Priorizar claridad comercial, lectura rápida y percepción premium antes que adornos o efectos.

### Dirección de seguridad de rutas

Aunque este repo hoy combina frontend estático con auth y lógica de cliente, la dirección técnica vigente exige preparar el proyecto para protección de rutas más explícita.

- **JWT en `Authorization`**: las rutas protegidas deberán poder validar un bearer token enviado por header.
- **401 por ausencia o invalidez**: si el token falta o no es válido, el acceso deberá bloquearse con `401 Unauthorized`.
- **403 por rol insuficiente**: las rutas exclusivas de admin deberán responder `403 Forbidden` cuando el usuario autenticado no tenga permisos.
- **Separación clara de vistas**: mantener nítida la frontera entre vistas públicas, vistas autenticadas y vistas admin para que el endurecimiento futuro no exija rehacer UX o navegación.
- **Compatibilidad con middleware**: cualquier trabajo de UI o rediseño debe respetar esta evolución y no acoplar la navegación a supuestos inseguros.

### Plataforma objetivo en 4 pilares

**1. Landing + Webcommerce**

- identidad visual de marca
- catálogo por categorías con carrito funcional
- checkout ligero con delivery o pickup
- pedido por WhatsApp
- PWA instalable con soporte offline

**2. Perfiles + Afiliados**

- login y registro conectados a auth real
- historial de compras y score del cliente
- programa de fidelización y referidos
- beneficios y campañas segmentadas

**3. Dashboard Administrativo**

| Ventana           | Objetivo                                           |
| ----------------- | -------------------------------------------------- |
| **Overview**      | Resumen de ventas, pedidos, clientes y puntos      |
| **Analytics**     | Gráficas, exportables y lectura rápida del negocio |
| **Productos**     | CRUD, stock, precios, imágenes y categorías        |
| **Pedidos**       | Validación, seguimiento y ticketing interno        |
| **Clientes**      | Historial, segmentación y score                    |
| **Promos**        | Cupones, descuentos, bundles y vigencias           |
| **Campañas**      | Operación de Meta Ads y difusión en canales        |
| **Bots**          | Seguimiento a conversaciones y pedidos entrantes   |
| **RAG / Chat IA** | Consultas operativas sobre datos del negocio       |
| **Configuración** | Datos del negocio, horarios, zonas y pagos         |

**4. Integraciones**

| Canal            | Uso objetivo                                           |
| ---------------- | ------------------------------------------------------ |
| **WhatsApp**     | Ventas, difusión y recordatorios                       |
| **Telegram**     | Tickets internos y canal operativo                     |
| **Meta Ads API** | Campañas creadas desde el dashboard                    |
| **Supabase**     | Auth, DB, storage, roles, score y auditoría            |
| **n8n**          | Workflows de pedidos, stock, campañas y notificaciones |

---

## Stack Tecnológico

### Frontend actual

| Tecnología                  | Uso                                                                  |
| --------------------------- | -------------------------------------------------------------------- |
| **Vite 7**                  | Servidor de desarrollo y empaquetado. Puerto 3002                    |
| **React 18 + TypeScript**   | Islas montadas sobre el HTML: bento, vitrina, panel del carrito y listas del catálogo. Entradas en `src/entry/` |
| **Vanilla JS (ES modules)** | Lo que no necesita estado de React: carrito heredado, clima, cajón móvil, buscador |
| **SCSS 7-1 Pattern**        | Organización de estilos por dominio. **`css/styles.css` es compilado**: ver más abajo |
| **Bootstrap 5.3.7**         | Rejilla, carrusel y utilidades. Cargado por `<script>`, no empaquetado |
| **PWA APIs**                | Manifest, cache offline y experiencia instalable                     |

**Las imágenes viven en `public/img/`, no en `img/`.** Vite copia el *contenido* de `publicDir` a la raíz de `dist/`, no la carpeta en sí. Con `publicDir: 'img'` los `.webp` acababan en `dist/products/` y la ruta `/img/products/…` que pide el código dejaba de existir: caía en el respaldo de SPA y el navegador recibía `index.html` con `content-type: text/html` en vez de una imagen. Las nueve fotos del bento quedaban en 0×0 **solo en producción**.

Con la carpeta en `public/img/`, lo que se copia es `img/`, así que `/img/…` sigue siendo `/img/…` después del build. **`publicDir: false` no es el arreglo** — desactiva la copia entera y deja el sitio sin imágenes.

Y la distinción que explica por qué el video sí cargaba y las fotos no: **el video está referenciado desde el HTML**, así que Vite lo procesa y reescribe su ruta a `/assets/…` con hash. **Las fotos del catálogo llegan de la base de datos, como cadenas en tiempo de ejecución.** Vite nunca las ve y nunca las reescribe. Cualquier ruta que se construya en tiempo de ejecución tiene que existir tal cual en `dist/`.

**El CSS se compila a mano.** No hay script de npm para esto y `sass` no está en `node_modules`:

```bash
npx sass css/styles.scss css/styles.css --no-source-map
```

Suelta advertencias de obsolescencia por `@import` y `darken()`. Son advertencias, no errores; migrar a `@use` es un pendiente aparte. **Editar el `.scss` sin compilar no cambia nada de lo que ve el navegador.**

### Cómo está construido el frontend

Tres decisiones que explican casi todo el código y conviene conocer antes de tocarlo:

**Móvil primero de verdad.** La base son estilos de teléfono y las pantallas grandes *agregan* con `min-width`. Nunca `max-width` quitando cosas. Cuando aparece un `max-width` suele ser deuda, y está anotado como tal.

**Se mide sobre la composición, no sobre la capa.** El texto del bento va sobre un velo `rgba` encima de una fotografía. Medir su contraste contra el color del velo da un número tranquilizador y falso —ya pasó: 8.2:1 sobre el papel, ilegible en pantalla—. Se muestrea el píxel real detrás de cada letra en la baldosa más clara y se calcula desde ahí. Pisos: 3:1 en títulos, 4.5:1 en descripciones.

**Lo que se anima, se anima en el compositor.** Solo `transform` y `opacity`. Un degradado de siete paradas repintado en cada fotograma sobre una foto es caro y se nota. Y todo lo que se mueve tiene su camino bajo `prefers-reduced-motion`, donde se apaga el movimiento pero **nunca el contraste**.

### Rediseño objetivo

| Tecnología              | Rol esperado                                            |
| ----------------------- | ------------------------------------------------------- |
| **Astro 5.x**           | Refactor progresivo a frontend más limpio y performante |
| **Tailwind CSS**        | Sistema utility-first para rediseño y dashboard         |
| **Alpine.js**           | Reactividad ligera para estados y ventanas              |
| **Chart.js**            | Métricas del dashboard                                  |
| **AOS / motion assets** | Animación intencional, no decorativa                    |

### Backend objetivo

| Tecnología                | Rol esperado                              |
| ------------------------- | ----------------------------------------- |
| **Supabase**              | Auth, PostgreSQL, Storage, Realtime y RLS |
| **n8n**                   | Orquestación operativa                    |
| **Meta Ads API**          | Publicación y control de campañas         |
| **Telegram Bot API**      | Tickets internos                          |
| **WhatsApp Business API** | Conversión, soporte y difusión            |

### Capa agentic y contexto

| Archivo o área                       | Estado             | Uso real hoy                                                                |
| ------------------------------------ | ------------------ | --------------------------------------------------------------------------- |
| **AGENTS.md**                        | ✅                 | Punto de entrada local para herramientas y agentes                          |
| **agents/AGENTS.md**                 | ✅                 | Guardrails locales del producto y del human-in-the-loop                     |
| **agents/agents/**                   | ✅                 | Agentes de rol para seguridad, DevOps e integraciones IA                    |
| **agents/orchestrator/**             | ✅                 | Orquestador local del repo                                                  |
| **agents/subagents/**                | ✅                 | Especialistas locales para frontend, Node y documentacion                   |
| **agents/skills/**                   | ✅                 | Skills locales reutilizables para frontend, Node/EBAC y entregas            |
| **agents/workflows/**                | ✅                 | Flujo documentado de la capa local                                          |
| **agents/STITCH_REDESIGN_PROMPT.md** | ✅                 | Referencia visual puntual para tareas de rediseño                           |
| **docs/TASK_PLAN.md**                | ✅                 | Estado de trabajo y prioridades vigentes                                    |
| **docs/IMPLEMENTATION_PLAN.md**      | ✅                 | Base de implementación y decisiones del repo                                |
| **Memoria persistente / MCP / GGA**  | 🟡 Externo al repo | Parte del stack-ia/gentle-ai del usuario, no infraestructura local del repo |

---

## Skills Locales Activos

Inspirados en una mezcla de guardrails del producto, mentalidad tipo Prowler y rutas de evolucion de roadmaps.sh.

| Skill                           | Enfoque           | Uso principal                                       |
| ------------------------------- | ----------------- | --------------------------------------------------- |
| `carni-frontend-guardrails`     | Frontend seguro   | proteger UI, assets, PWA y rutas actuales           |
| `carni-node-ebac`               | Node + Docker     | validar y evolucionar `app.js` dentro de contenedor |
| `carni-release-check`           | Release hygiene   | revisar claims, entregas y artefactos               |
| `api-design-dashboard-safe`     | API hardening     | contratos de API y checklist defensivo              |
| `supabase-postgres-vesta-style` | Data + auth       | esquemas, RLS y tenancy en Supabase                 |
| `devops-docker-dashboard`       | Operacion         | Docker, compose, comandos y runtime local           |
| `ci-security-and-governance`    | Pipeline trust    | CI con escaneo, gates y disciplina de merge         |
| `n8n-workflow-method-local`     | Automation        | workflows, triggers, errores y reintentos           |
| `analytics-tracking-dashboard`  | Product analytics | eventos, metricas y visualizacion con Chart.js      |

## Mentalidad Prowler en Carni-mvp

- secrets fuera del codigo, del frontend y de la documentacion
- auth y permisos con privilegio minimo desde el diseno
- RLS en todas las tablas que toquen datos de clientes, pedidos o analytics
- CI con escaneo preventivo antes de merge o release
- revisar claims de seguridad solo contra implementacion real, no contra roadmap

## Estándar 2026 de Trabajo con IA

Este repo se apoya en el stack-ia/gentle-ai base del usuario. El repositorio evita duplicar instrucciones, skills o reglas locales que puedan entrar en conflicto con esa base, pero si versiona reglas propias del producto para colaboradores.

### Cómo se trabaja con IA aquí

- **Human-in-the-loop obligatorio**: la IA propone o acelera; el humano valida dirección visual, seguridad y decisiones de alcance.
- **Spec-Driven Development**: explorar, proponer, especificar, diseñar, partir en tareas, aplicar y verificar.
- **Orquestación por roles**: el orquestador global del stack-ia sigue siendo la capa activa; la capa local solo agrega restricciones del producto.
- **Memoria y continuidad**: decisiones importantes deben persistirse en el stack del usuario, no como promesas falsas dentro del repo.
- **No destruir la base actual**: el rediseño debe mejorar el MVP existente, no reemplazarlo ignorando rutas, IDs, assets o flujos ya conectados.
- **Capa local complementaria**: el repo puede versionar reglas propias del producto y del flujo del equipo, siempre que no replique la plataforma global ni compita con ella.

### Agentes locales extendidos

- `security-guardian`: revisa secretos, auth, RLS y superficie de ataque.
- `devops-captain`: cuida Docker, compose, CI y gobernanza de pipelines.
- `ai-engineer`: aterriza integraciones IA, prompts, n8n y automatizacion local.

### Decisiones de rediseño activas

- la estética objetivo no es neutra; debe sentirse intencional, comercial y memorable
- el enfoque preferido es **maximalismo mexicano equilibrado**
- catálogo y categorías pueden evolucionar hacia un **bento grid** sin perder claridad comercial
- el dashboard debe parecer centro operativo, no solo tabla genérica con Bootstrap
- la migración a Astro, Tailwind o Alpine es **objetivo de rediseño**, no estado actual del repo

### Criterio documental

- Si algo corre hoy en el repo, se documenta como **actual**.
- Si algo vive en prompts, exploración o roadmap, se documenta como **objetivo**.
- Si depende de Supabase productivo, n8n operativo o MCP externos no configurados en este repo, no se presenta como resuelto.

---

## Arquitectura

### Screaming Architecture

```text
/                       → vistas principales del negocio
js/modules/core/        → auth, cart, productos, delivery, loyalty
js/modules/pages/       → controladores por vista
js/modules/ui/          → header, notificaciones, búsqueda
js/modules/utils/       → utilidades, offline, service worker, auth admin
css/pages/              → estilos por dominio de pantalla
css/components/         → estilos reutilizables
```

### Patrones aplicados hoy

- **SCSS 7-1 Pattern**
- **BEM** en la UI existente
- **Mobile-first**: 320px → 768px → 1024px+
- **ES modules** en JavaScript
- **IIFE** para el carrito
- **localStorage** para persistencia liviana
- **Cache-first** en la PWA

### Alcance técnico inmediato

1. Consolidar frontend existente y corregir deuda visual o de UX.
2. Montar auth y datos reales en Supabase.
3. Levantar dashboard admin funcional.
4. Incorporar n8n y automatización de pedidos.
5. Extender a dashboard cliente, score y campañas con IA.

---

## Reglas de Trabajo

### Reglas para desarrollo humano

- Mantener las rutas HTML principales en raiz.
- No romper estilos, assets ni referencias al reorganizar estructura.
- Ejecutar Node/Vite dentro de `.devcontainer/`.
- Mantener secretos fuera del codigo y de la documentacion.
- Documentar de forma veraz el estado real del producto.

### Reglas para desarrollo humano + IA

- Human-in-the-loop obligatorio en cambios estructurales, borrados, renombres y cambios de integracion.
- La IA puede ayudar a explorar, proponer, implementar y documentar, pero no debe asumir autorizacion para limpieza agresiva.
- Las reglas globales del usuario viven en `stack-ia` / `gentle-ai`; las reglas locales del repo viven en `AGENTS.md` y `agents/`.
- Si una regla local y una global chocan, prevalece la global y la local debe ajustarse.

### Dónde viven las reglas

- `README.md`: reglas visibles para desarrolladores, colaboradores y compradores tecnicos del proyecto.
- `AGENTS.md`: punto de entrada para herramientas de IA.
- `agents/AGENTS.md`: restricciones locales especificas de Carni-mvp.
- `docs/TASK_PLAN.md` y `docs/IMPLEMENTATION_PLAN.md`: estado y base de implementacion del repo.
- `agents/STITCH_REDESIGN_PROMPT.md`: referencia visual para trabajo de rediseño.

---

## Guía de Estilos

### Dirección visual actual y target

| Color           | Hex       | Uso                             |
| --------------- | --------- | ------------------------------- |
| Rojo carnicería | `#d9534f` | CTAs y foco comercial           |
| Rojo vibrante   | `#DC2626` | Rediseño premium                |
| Oro acento      | `#F59E0B` | Hover y highlights              |
| Beige cálido    | `#E4D1B0` | Fondos secundarios              |
| Marrón oscuro   | `#363432` | Footer, sidebar y contraste     |
| Blanco          | `#FFFFFF` | Superficie y texto sobre oscuro |

### Principios visuales

- tipografía con personalidad y jerarquía clara
- composición fuerte: hero potente, categorías memorables y cards con intención
- animación sobria: revelar, desplazar y destacar sin saturar
- dashboard con presencia visual real, no apariencia genérica

### Breakpoints de referencia

| Breakpoint | Uso                        |
| ---------- | -------------------------- |
| `320px`    | móvil pequeño              |
| `570px`    | móvil grande               |
| `768px`    | tablet                     |
| `870px`    | tablet grande / auth split |
| `1024px+`  | desktop                    |

---

## Inicio Rápido

### Modo actual del repo

Django sirve la tienda, el panel y el admin; React y Tailwind arman sus pantallas. Todo corre **dentro de Docker**: `docker compose up` prende la tienda y el servicio `app` trae `npm`, Vite y Jest. **No se usa `npm` en la computadora.**

### Navegación actual

| Pantalla        | Ruta                    |
| --------------- | ----------------------- |
| Landing         | `/index.html`           |
| Catálogo        | `/products.html`        |
| Auth            | `/accessweb.html`       |
| Dashboard admin | `/panel/` (lo sirve Django) |
| Admin productos | `/panel/productos/` (lo sirve Django) |
| Admin clientes  | `/admin-customers.html` |
| Admin pedidos   | `/admin-orders.html`    |
| Offline         | `/offline.html`         |

### Flujo de trabajo con contenedor

1. `docker compose up` para ver la tienda; ver «Prender la tienda con un solo comando»
2. `docker compose run --rm app npm test` o abrir el repo en el devcontainer para cambiar pantallas
3. las librerías se instalan solas, exactas, desde `package-lock.json`; no hace falta `npm install`
4. mantener el host limpio de tooling Node operativo para este repo

### Variables de entorno

- `.env`: contrato local unico del proyecto para variables de entorno dentro del contenedor
- no se versionan archivos espejo de ejemplo para evitar drift documental y basura de soporte

---

## EBAC Node.js Phase 1

### Qué agrega esta práctica al repo

La práctica EBAC se implementa como una **capa Node.js aislada** sobre Carni-mvp, sin tocar los entrypoints HTML ni la lógica del frontend. El runtime comercial actual sigue siendo la PWA con Vite; la práctica agrega un script de consola en la raíz para demostrar fundamentos de Node.js con `CommonJS`, `dotenv` y `axios`.

### Fundamentos Node.js en el contexto de Carni-mvp

- **Runtime separado del navegador**: `app.js` corre con Node y no entra al bundle de Vite.
- **Módulos CommonJS**: la práctica usa `require()` porque EBAC Phase 1 pide una base simple y explícita.
- **I/O HTTP controlado**: `axios` hace un `GET` a una API pública relevante al negocio.
- **Configuración por entorno**: `dotenv` lee `.env`, que ya es el contrato único del repo.
- **Sin romper la PWA**: `npm run ebac` vive en paralelo a `npm run dev` y `npm run build`.

### API pública elegida para la ejecución verificable

La práctica ejecutable usa **Open-Meteo** porque encaja con Carni-mvp y permite verificación estable sin depender de claves privadas.

| API               | Relevancia para Carni-mvp                                             | Auth | Uso recomendado                          |
| ----------------- | --------------------------------------------------------------------- | ---- | ---------------------------------------- |
| **Open-Meteo**    | clima para delivery, operación diaria y alertas logísticas            | No   | práctica EBAC ejecutable con `axios GET` |
| **OpenFoodFacts** | enriquecimiento futuro de productos, categorías y datos nutricionales | No   | roadmap técnico para catálogo/admin      |
| **TheMealDB**     | contenido futuro de recetas, bundles y campañas comerciales           | No   | prototipos de marketing y contenido      |

### APIs investigadas desde publicapis.dev para evolución segura del proyecto

El catálogo de `publicapis.dev` aporta opciones que sí encajan con la carnicería y con una evolución realista del MVP sin romper la PWA actual.

| API           | Categoría    | Auth    | Uso propuesto en Carni-mvp                                            | Implementación segura                                                                                 |
| ------------- | ------------ | ------- | --------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| **Meteoblue** | Weather      | API Key | clima comercial para promos, planeación de delivery y widgets futuros | guardar key en `.env` como `VITE_METEOBLUE_KEY` para frontend o `METEOBLUE_KEY` para scripts Node/n8n |
| **IPWhois**   | Geocoding    | API Key | detectar ciudad, ISP y cobertura de delivery para SLP                 | usar desde Node/n8n con variable no `VITE_*`; no exponer la key al navegador                          |
| **LCBO**      | Food & Drink | API Key | maridaje de vinos o bebidas con cortes premium y bundles comerciales  | integrar primero en backend o automatización; no acoplar al catálogo hasta validar UX                 |
| **Sent.dm**   | Messaging    | API Key | difusión por WhatsApp y recordatorios operativos                      | consumir solo desde n8n o backend; nunca desde la PWA pública                                         |

### Cómo usar estas APIs sin romper el MVP

1. **Phase 1 EBAC**: mantener `app.js` con una API pública verificable y desacoplada del frontend.
2. **Phase 2 Producto**: llevar integraciones con key a backend ligero, n8n o Supabase Edge Functions.
3. **Phase 3 Comercial**: exponer solo datos derivados al frontend, nunca las credenciales ni respuestas sensibles completas.

### Patrón recomendado de integración

```text
publicapis.dev -> selección y contraste de APIs
Node.js app.js -> práctica EBAC verificable por consola
n8n / backend  -> llamadas autenticadas y automatización
Supabase       -> cache, auditoría, configuración y datos derivados
PWA frontend   -> solo consume resultados listos para UI
```

### Cómo se seleccionó la API

- **publicapis.dev** sirve como catálogo para filtrar APIs públicas por utilidad, auth y madurez.
- **Perplexity** es útil para contrastar rápidamente límites, casos de uso y señales de mantenimiento antes de integrar.
- **NotebookLM** sirve para condensar README, notas del sprint y entregables EBAC en una base de estudio o defensa técnica.

Ninguna de esas herramientas forma parte del runtime del proyecto. En este repo se documentan como apoyo de investigación, validación y aprendizaje agentic.

### Implementación segura con `.devcontainer/`, Docker y flujo agentic

1. Abrir Carni-mvp dentro del devcontainer cuando el flujo de trabajo sea el canónico del equipo.
2. Mantener `.env` como contrato único; no crear archivos espejo de entorno.
3. Usar variables no `VITE_*` para scripts Node futuros que no deban exponerse al navegador.
4. Preferir APIs sin auth para verificación inicial y dejar APIs con llave para capas posteriores del producto.
5. Mantener el script EBAC desacoplado del frontend para no introducir regresiones en la PWA.

### Variables de entorno usadas por la práctica

La práctica funciona sin configuración adicional, pero puede personalizarse en `.env` con estas claves opcionales:

```env
EBAC_CITY=Queretaro
EBAC_GEOCODE_URL=https://geocoding-api.open-meteo.com/v1/search
EBAC_WEATHER_URL=https://api.open-meteo.com/v1/forecast
```

Si no se definen, `app.js` usa valores por defecto seguros para poder verificar la entrega sin depender de secretos.

### Entregable EBAC y cómo este repo lo satisface

| Requisito EBAC Phase 1           | Cómo se cubre en Carni-mvp                                                        |
| -------------------------------- | --------------------------------------------------------------------------------- |
| Proyecto Node con `package.json` | ya existe y ahora incluye metadata y script `npm run ebac`                        |
| Uso de `require()`               | `app.js` usa CommonJS                                                             |
| Uso de `axios`                   | `app.js` hace `GET` a Open-Meteo                                                  |
| Uso de `dotenv`                  | `app.js` carga `.env` con `dotenv.config()`                                       |
| Salida entendible en consola     | `chalk` colorea la salida sin afectar el flujo del proyecto                       |
| Ejecución limpia                 | la práctica corre en paralelo al frontend y se valida también con `npm run build` |

### Comandos de validación

```bash
npm install
npm run ebac
npm run build
```

### Checklist de cumplimiento EBAC Phase 1

| Requisito                                 | Estado | Evidencia en el repo                                                         |
| ----------------------------------------- | ------ | ---------------------------------------------------------------------------- |
| Inicializar proyecto Node                 | ✅     | `package.json` en raíz                                                       |
| Modificar `name`, `author`, `description` | ✅     | metadata actualizada para la práctica                                        |
| Instalar `axios` y un paquete libre       | ✅     | `axios`, `dotenv`, `chalk`                                                   |
| Crear `app.js` con `require()`            | ✅     | `app.js` usa CommonJS                                                        |
| Hacer request a API externa               | ✅     | `app.js` consulta Open-Meteo                                                 |
| Imprimir respuesta en consola             | ✅     | salida con `chalk` y métricas legibles                                       |
| Entrega reproducible                      | ✅     | `package-lock.json` ya puede versionarse y regenerarse dentro del contenedor |

### Entrega recomendada para EBAC sin romper Carni-mvp

1. Abrir el repo en `.devcontainer/`.
2. Ejecutar `npm install` para generar `package-lock.json` reproducible.
3. Validar `npm run ebac`.
4. Validar `npm run build` para confirmar que la PWA no se rompió.
5. Entregar `app.js`, `package.json` y `package-lock.json` junto con este README actualizado como soporte técnico.

### Estado por capas

- **Existe hoy**: frontend/PWA/Vite, `.devcontainer/`, `.env` y el nuevo script Node de práctica.
- **Práctica EBAC**: `app.js`, dependencias Node mínimas y documentación de ejecución.
- **Roadmap**: integraciones reales con OpenFoodFacts, TheMealDB, Supabase productivo, n8n y automatización comercial.

### Arquitectura estable del repo

```text
app.js                   -> script Node.js para la práctica EBAC Phase 1
html raíz                -> entrypoints públicos y administrativos
css/                     -> estilos organizados en 7-1 pattern
js/modules/core/         -> auth, cart, delivery, productos, loyalty
js/modules/pages/        -> controladores por pantalla
js/modules/ui/           -> header y comportamiento compartido
js/modules/utils/        -> utilidades de soporte y PWA
js/modules/app.js        -> helpers globales del frontend
img/                     -> assets publicos en tres carpetas: carrusel, productos y recursos_web
docs/                    -> planes versionados del proyecto
agents/                  -> reglas locales y prompt visual del producto
.devcontainer/           -> Dockerfile, devcontainer y compose para Node/Vite
```

---

## Seguridad

### Protocolo mínimo

1. Secretos públicos del frontend solo en variables `VITE_*` dentro de `.env` o `.env.local`.
2. Secrets privados de integraciones futuras solo en variables no `VITE_*`, nunca consumidas desde el navegador.
3. Validación dual en inputs relevantes.
4. Sanitización anti-XSS en formularios.
5. RLS en Supabase cuando la base sea real.
6. Rate limiting en auth y pedidos cuando exista backend.
7. Nada de contraseñas en `localStorage`.
8. Quién puede usar cada dirección está escrito en una tabla que se prueba: la API con cada tipo de
   cuenta (`backend/api/tests/test_permisos.py`), el panel (`backend/panel/tests.py` y
   `backend/ventas/tests/test_access.py`) y las que abren sin cuenta
   (`backend/config/test_open_addresses.py`). Una dirección nueva falla ahí hasta que alguien decide
   quién la usa.

### Validación frontend actual

```javascript
const isValidEmail = (email) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
const isValidPhone = (phone) => /^[0-9]{10}$/.test(phone);
const isValidPassword = (pass) => pass.length >= 8;
function sanitizeInput(str) {
  return str.replace(/[<>\"']/g, "").trim();
}
```

---

## Roadmap

### Sprint 0 — Profesionalización de la base

- [x] Crear `.devcontainer/`
- [x] Definir stack local reproducible con contenedores
- [x] Consolidar política de secrets con `.env`
- [x] Documentar setup real reproducible
- [x] Eliminar la sobrecapa local que duplicaba o podia confundir frente a stack-ia

### Sprint 1 — Rediseño frontend

- [ ] Landing con identidad más fuerte
- [ ] Catálogo con bento grid y cards premium
- [ ] Auth con mejor dirección visual
- [ ] Dashboard admin con layout más moderno
- [ ] Responsive fino de 320px a desktop
- [ ] Base para dashboard cliente

### Sprint 2 — Dashboard admin funcional

- [ ] Analytics con Chart.js
- [ ] CRUD de productos
- [ ] Pedidos con validación y ticket interno
- [ ] Promos y descuentos
- [ ] Campañas con flujo operativo real

### Sprint 3 — Backend e integraciones

- [ ] Supabase Auth real
- [ ] Tablas productivas
- [ ] Workflows n8n
- [ ] Canal WhatsApp / Telegram
- [ ] Score de cliente y auditoría

### Sprint 4 — Perfiles y afiliados

- [ ] Perfil de usuario
- [ ] Programa de afiliados
- [ ] Referidos
- [ ] Canales de difusión segmentados

### Sprint 5 — IA y marketing

- [ ] Meta Ads API real
- [ ] Consultas comerciales asistidas por IA
- [ ] Automatización predictiva
- [ ] Escalado a múltiples sucursales

---

## Contexto para Agentes y Colaboradores

### Reglas prácticas

1. No romper rutas raíz como `index.html`, `products.html` o `accessweb.html`.
2. No mover archivos sin rastrear referencias HTML, JS, SCSS y service worker.
3. No crear CSS aislado fuera del patrón SCSS del proyecto.
4. No hardcodear colores o tamaños si ya existe una convención equivalente.
5. No vender como operativo algo que solo vive en prompts o roadmap.
6. Si llega el rediseño con Stitch, aterrizarlo respetando el dominio visual y técnico actual del repo.

### IDs HTML sensibles

| ID                | Archivo          | Función                   |
| ----------------- | ---------------- | ------------------------- |
| `authContainer`   | `accessweb.html` | contenedor auth principal |
| `btnShowRegister` | `accessweb.html` | toggle a registro         |
| `btnShowLogin`    | `accessweb.html` | toggle a login            |
| `loginForm`       | `accessweb.html` | formulario login          |
| `registerForm`    | `accessweb.html` | formulario registro       |

### Componentes clave actuales

**Carrito**

- `js/modules/core/cart.js`
- IIFE con persistencia en `localStorage`
- modal slide-in
- delivery o pickup
- salida a WhatsApp

**Auth**

- `js/modules/core/auth.js`
- `css/pages/_access.scss`
- sliding panel
- validación frontend

**Header**

- `js/modules/ui/header.js`
- `css/layout/_header.scss`
- logo, iconos, drawer y búsqueda

**Catálogo**

- `js/modules/pages/catalog.js`
- render dinámico por categoría
- cards, precio, peso y agregar

---

## Apéndice Técnico

### Flujo de autenticación esperado hoy

```text
Usuario -> /accessweb.html -> Supabase Auth (stub hoy)
                           -> cliente -> /index.html o /products.html
                           -> admin -> /index.html (hasta que el traspaso a /panel/ de Django se conecte aqui)
```

### Variables de entorno objetivo

```env
VITE_SUPABASE_URL=https://tu-proyecto.supabase.co
VITE_SUPABASE_ANON_KEY=tu-anon-key
VITE_WEATHER_API_KEY=tu-api-key-del-clima
VITE_WHATSAPP_PHONE=524442715470
VITE_TELEGRAM_BOT_NAME=Rogelio
SUPABASE_SERVICE_ROLE_KEY=tu-service-role-key
N8N_API_URL=http://localhost:5678
N8N_API_KEY=tu-api-key
META_ADS_ACCESS_TOKEN=meta-access-token
WHATSAPP_ACCESS_TOKEN=whatsapp-access-token
TELEGRAM_BOT_TOKEN=telegram-bot-token
```

### Prompting y rediseño

El repo conserva suficiente contexto para seguir explorando rediseño con Stitch y Claude, pero el criterio es este:

- usar prompts para descubrir dirección visual
- bajar resultados al repo respetando estructura real
- validar performance, accesibilidad y seguridad antes de consolidar
- separar claramente lo exploratorio de lo implementado

---

## Contribución

1. Mantener compatibilidad con la estructura real de `css/`, `js/`, archivos HTML raíz y PWA.
2. No documentar features como operativas si solo existen como diseño, prompt o roadmap.
3. Actualizar este README cuando cambie la arquitectura real.

## Licencia

MIT License.

---

## Contacto

- **Negocio**: Carnicería El Señor de La Misericordia
- **Ubicación**: San Luis Potosí, México
- **Teléfono**: +52 444 271 5470

---

**Branch activo**: `main`
**Última actualización**: Abril 2026
**Versión**: v3.2

---

## Reglas de Ramas (desarrolladores)

### Ramas activas del producto
- `main` — rama maestra protegida. Solo recibe merges de `frontend` o `backend` tras pasar revisión.
- `frontend` — trabajo de UI, HTML, CSS, React, Vite, PWA, assets del frontend.
- `backend` — trabajo de Django, Supabase, migrations, RLS, APIs, lógica de servidor.
- `pruebas` — entorno de integración para validar antes de subir a `main`.
- `practicas-ebac` — entregas académicas del LMS (EBAC). **Nunca se mezcla con `main`.**

### Regla de protección de `main`
**Nada de contexto de prácticas, LMS, entregas escolares o referencia académica entra a `main`.** Esto aplica a todas las prácticas de ahora en adelante, no solo a la M16. Si una tarea tiene origen en una práctica del curso, se mantiene en `practicas-ebac` o en la rama de desarrollo correspondiente, y se adapta a las reglas de la rama destino antes de cualquier merge.

### Regla de adaptabilidad por rama
Cada rama trabaja con sus propias reglas y estilos, y complementa las reglas comunes. Al hacer merge, se modifica el código para adaptarlo a la rama destino con sus reglas y estilos. Nunca se mezclan reglas ni estilos entre ramas. Esto vale para `main`, `backend`, `frontend` y `pruebas`.

### Flujo de trabajo con ramas
1. Crear rama de feature desde `frontend` o `backend` según corresponda.
2. Trabajar en la feature respetando las reglas de esa rama.
3. Abrir PR hacia `frontend` o `backend` (nunca directo a `main`).
4. Cuando la feature esté lista, abrir PR de `frontend` o `backend` hacia `pruebas` para validar integración.
5. Solo desde `pruebas` (verde) se abre PR hacia `main`.
6. Antes de cualquier merge a `main`, confirmar que no hay contexto de prácticas ni referencias escolares en los commits.

### Secretos
Los agentes **no gestionan secretos**. Toda configuración de entorno se maneja manualmente desde GitHub o con comandos `gh`. No hay archivos `.env.example` ni copias de entorno en el repo. `.env` es el contrato local único y no se versiona.
## Revisión de las cuatro grabaciones · 2026-12-01

[Hallazgos por video y regla de evidencia para Chato y Claudia](docs/design/referencias/catalogo-recursos.md#revisión-de-las-cuatro-grabaciones--2026-12-01). Son referencias de diseño; no acreditan que se haya implementado la interfaz.
>