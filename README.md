# Carni-mvp — MVP Frontend + Arquitectura Objetivo

![Banner Carni-mvp](public/img/recursos_web/banercarnimvp.png)

> Primera versión navegable de la tienda de Carnicería El Señor de La Misericordia, con backend real y frontend moderno. Landing rediseñada, catálogo, autenticación, carrito con persistencia, dashboard de administración y PWA, todo contra una base Supabase con RLS, triggers y funciones transaccionales. Este README documenta también la arquitectura objetivo, **sin vender como implementado lo que todavía es hoja de ruta** — cada tabla distingue lo que existe de lo que falta.

[![Estado](https://img.shields.io/badge/Estado-v1%20navegable-blue)](https://github.com/pipeTawns-x/Landingpages-Carni.pwa)
[![Stack](https://img.shields.io/badge/Stack-Vite%207%20%7C%20React%2018%20%7C%20TypeScript%20%7C%20SCSS%207--1%20%7C%20Supabase-orange)](https://github.com/pipeTawns-x/Landingpages-Carni.pwa)
[![PWA](https://img.shields.io/badge/PWA-Ready-green)](manifest.json)
[![Responsive](https://img.shields.io/badge/Responsive-375%E2%86%92768%E2%86%921440-brightgreen)](https://github.com/pipeTawns-x/Landingpages-Carni.pwa)
[![Branch](https://img.shields.io/badge/Branch-main-purple)](https://github.com/pipeTawns-x/Landingpages-Carni.pwa/tree/main)

[![React](https://img.shields.io/badge/React%2018-61DAFB)](https://github.com/pipeTawns-x/Landingpages-Carni.pwa)
[![TypeScript](https://img.shields.io/badge/TypeScript%205-3178C6)](https://github.com/pipeTawns-x/Landingpages-Carni.pwa)
[![Vite](https://img.shields.io/badge/Vite%207-646CFF)](https://github.com/pipeTawns-x/Landingpages-Carni.pwa)
[![Supabase](https://img.shields.io/badge/Supabase-3ECF8E)](https://github.com/pipeTawns-x/Landingpages-Carni.pwa)
[![SCSS](https://img.shields.io/badge/SCSS%207--1-CC6699)](https://github.com/pipeTawns-x/Landingpages-Carni.pwa)
[![Docker](https://img.shields.io/badge/Docker-2496ED)](https://github.com/pipeTawns-x/Landingpages-Carni.pwa)

**[Demo en vivo — GitHub Pages](https://pipetawns-x.github.io/Landingpages-Carni.pwa/)**

## 🏪 Rama `main`: el producto

Esta rama es el producto que se publica. Aquí solo llega lo que ya pasó por `pruebas`; no contiene material ajeno a la tienda.

### Qué es hoy

- **La tienda pública la sirve Django.** La portada está en `/`, el catálogo en `/productos/`, la ficha de cada producto en `/productos/<id>/` y el acceso de clientes en `/acceso/`. Las direcciones viejas `index.html`, `products.html` y `accessweb.html` responden con 301 hacia sus equivalentes.
- **Supabase** pone la base de datos, el inicio de sesión y RLS.
- **Django** pone la lógica de negocio: la bolsa, los pedidos y el panel de administración (`/panel/`), todo sobre la misma base de datos.
- **Precios y total los calcula siempre el servidor.** Ninguna pantalla envía un precio como dato válido.
- **Fondo «boutique»** detrás de todas las páginas de la tienda (`data-boutique` en las plantillas de `backend/ventas/templates/ventas/`).

### Cómo trabaja el equipo

```text
frontend ─┐
          ├──► pruebas ──► main
backend ──┘
```

- `frontend` y `backend` son los departamentos. Cada uno trabaja en su rama.
- `pruebas` integra los dos departamentos y se prueba todo junto.
- `main` recibe solo lo que pasa en `pruebas`.

Cada departamento tiene su agente en `.claude/agents/`, coordinados por `carni-orchestrator`:

- `carni-frontend-specialist`: plantillas, React, Tailwind y PWA.
- `carni-node-backend-planner`: APIs, Supabase y backend.
- `security-guardian`: secretos, sesiones y RLS.
- `guardian-de-datos`: migraciones SQL de Supabase, políticas RLS y funciones de Postgres. Entrega el archivo para revisión; no aplica cambios a la base.

Las personas deciden; los agentes ejecutan y dejan evidencia. Cada tarea grande tiene su bitácora en `odd/tasks/`, con lo que se pidió, lo que se probó y lo que falta.

### Puertas de calidad

El CI «Carni CI» (`.github/workflows/ci.yml`) corre en cada `push` y en cada `pull_request`:

- `ruff check` y `ruff format --check` sobre el backend.
- Las pruebas de Django (`manage.py test`).
- El build de Vite (`npm run build`).
- gitleaks sobre el historial, para detectar secretos.

### Qué se documenta como actual

Solo lo que existe y funciona en la rama se presenta como actual. Lo que aparece en propuestas, prompts o hoja de ruta se marca como objetivo. Si algo de esta sección deja de ser cierto, se corrige en la misma entrega.

## 📸 Capturas de pantalla

| Vista | Descripción |
|---|---|
| <img src="docs/screenshots/home.jpg" width="440" alt="Landing de Carni-mvp con categorías y asistente virtual"> | Landing con categorías y asistente virtual |
| <img src="docs/screenshots/products.jpg" width="440" alt="Catálogo de productos de Carni-mvp"> | Catálogo de productos |
| <img src="docs/screenshots/access.jpg" width="440" alt="Pantalla de acceso de clientes con login y registro"> | Acceso de clientes |
| <img src="public/img/recursos_web/carniLogin.png" width="440" alt="Pantalla de inicio de sesión de Carni-mvp"> | Pantalla de inicio de sesión |
| <img src="public/img/recursos_web/carniRegistro.png" width="440" alt="Pantalla de registro de nuevos clientes"> | Pantalla de registro |

Todas las capturas son reales del sitio publicado en GitHub Pages.

## 🧭 Ejemplo de uso

Carni-mvp es la virtualización de un negocio real con integración de IA. Un recorrido por la [demo en vivo](https://pipetawns-x.github.io/Landingpages-Carni.pwa/):

1. Entra al catálogo (`products.html`): los productos se cargan desde Supabase.
2. Abre un producto: en su ficha puedes dejar observaciones para el carnicero y tocar **Agregar al pedido**.
3. Abre el carrito desde el botón del encabezado para revisar tu pedido y continuar.
4. Si tienes dudas, el asistente virtual responde sobre productos, precios, horarios, ubicación, pedidos y envíos.

La integración de IA vive en el panel de administración (`dashboar.html`): el módulo BuildAds prepara campañas y genera la voz con IA a través de ElevenLabs. Ese módulo necesita el servidor del proyecto y una llave de ElevenLabs, así que no está activo en la demo de GitHub Pages.
## Tienda pública: criterios visuales vigentes

Viven en una sola lista: [AGENTS.md, «Decisiones de diseño vigentes»](AGENTS.md#decisiones-de-diseño-vigentes-eduardo-actualizado-2026-12-08). Si algo cambia, se corrige ahí y en Engram (`carni-mvp/decisiones-diseno-vigentes`), nunca en una copia aparte.

---

## Estado Real del Proyecto

### Resumen ejecutivo

- **Existe hoy**: frontend navegable con landing, catálogo, auth (Supabase), carrito con persistencia a BD, PWA, dashboard admin con stats reales y panel de pedidos.
- **Frontend híbrido, a propósito**: las páginas siguen siendo HTML servido por Vite, y las partes que necesitan datos vivos se montan como islas de React sobre ellas (`src/entry/*.tsx` → `mountReactNode`). No es una SPA y no pretende serlo: cada página carga solo el JavaScript de sus islas.
- **Backend operativo**: Supabase local con migrations, RLS, triggers, RPCs y seed data. Auth basado en `profiles.role`, protección de admin pages, y función transaccional `create_order_with_items`.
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
| **Infraestructura contenedorizada** | 🟡 Base      | `.devcontainer/` contiene `Dockerfile`, `devcontainer.json` y `docker-compose.yml` para trabajar npm dentro del contenedor |

### Estructura real del repositorio

```text
Carni-mvp/
├── .devcontainer/
│   ├── Dockerfile
│   ├── devcontainer.json
│   └── docker-compose.yml
├── .env.example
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

### Setup local (desarrollo)

```bash
# 1. Clonar e instalar
git clone <repo-url> && cd Carni-mvp
npm install

# 2. Supabase local
supabase start          # levanta Postgres + Auth + Studio
cp .env.example .env    # editar con los valores de 'supabase status'

# 3. Aplicar migrations y seed
supabase db reset       # corre migrations + seed.sql automáticamente

# 4. Desarrollo
npm run dev             # Vite dev server

# 5. Cuentas de prueba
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
- **El sitio publicado vive en GitHub Pages**: <https://pipetawns-x.github.io/Landingpages-Carni.pwa/>. Despliegue activo y verificado desde la rama `main`.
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
| **agents/skills/**                   | ✅                 | Skills locales reutilizables para frontend, Node y entregas                 |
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

Este proyecto hoy es un frontend estático con tooling Node definido para ejecutarse **dentro del contenedor**. La regla de trabajo para este repo es clara: **no usar `npm` localmente en macOS como flujo canonico**. `npm`, Vite y el servidor local viven en `.devcontainer/`, incluyendo su `docker-compose.yml`.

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

1. abrir el repo en el devcontainer
2. ejecutar `npm install` dentro del contenedor
3. usar `npm run dev` para Vite o `npm run serve:static` para servir el root actual
4. mantener el host limpio de tooling Node operativo para este repo

### Variables de entorno

- `.env`: contrato local unico del proyecto para variables de entorno dentro del contenedor
- no se versionan archivos espejo de ejemplo para evitar drift documental y basura de soporte

---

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

### Regla de protección de `main`
**Nada que no sea parte del producto entra a `main`: material de cursos, entregas escolares o referencia académica.** Si una tarea nace de ese material, se trabaja fuera de `main` y se adapta a las reglas de la rama destino antes de cualquier merge.

### Regla de adaptabilidad por rama
Cada rama trabaja con sus propias reglas y estilos, y complementa las reglas comunes. Al hacer merge, se modifica el código para adaptarlo a la rama destino con sus reglas y estilos. Nunca se mezclan reglas ni estilos entre ramas. Esto vale para `main`, `backend`, `frontend` y `pruebas`.

### Flujo de trabajo con ramas
1. Crear rama de feature desde `frontend` o `backend` según corresponda.
2. Trabajar en la feature respetando las reglas de esa rama.
3. Abrir PR hacia `frontend` o `backend` (nunca directo a `main`).
4. Cuando la feature esté lista, abrir PR de `frontend` o `backend` hacia `pruebas` para validar integración.
5. Solo desde `pruebas` (verde) se abre PR hacia `main`.
6. Antes de cualquier merge a `main`, confirmar que los commits no traen material ajeno al producto ni referencias escolares.

### Secretos
Los agentes **no gestionan secretos**. Toda configuración de entorno se maneja manualmente desde GitHub o con comandos `gh`. No hay archivos `.env.example` ni copias de entorno en el repo. `.env` es el contrato local único y no se versiona.
