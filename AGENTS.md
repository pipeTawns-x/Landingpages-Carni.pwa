# Carni-mvp Agent Entry Point

Este archivo existe para que herramientas como Copilot, Claude Code u otros agentes descubran reglas locales del repo.
Este es el unico archivo canonico de reglas de agentes para Carni-mvp (consolida el antiguo `agents/AGENTS.md`).

La capa global del usuario (`stack-ia` / `gentle-ai`) sigue siendo la base principal y su orquestador debe permanecer activo.
La capa local de Carni-mvp solo agrega contexto especifico del producto, del repo y del human-in-the-loop.

La capa local vive repartida en cuatro sitios, y cada uno tiene una razon distinta:

- `AGENTS.md` (este archivo): las reglas. Lo lee cualquier herramienta que entre al repo, y GGA lo usa como criterio de revision de codigo — su `RULES_FILE` apunta aqui. Cambiar este archivo cambia como se revisa todo.
- `.claude/skills/`: los procedimientos que Claude Code descubre e invoca.
- `.claude/agents/`: los agentes y subagentes que Claude Code descubre.
- `.atl/skill-registry.md`: el indice que unifica las ocho carpetas de skills del sistema. Lo genera `gentle-ai skill-registry refresh`; no se edita a mano.

La carpeta `.github/` queda reservada solo para integraciones que GitHub exige por convencion, como CI.

## Prioridad de Capas

1. Capa global del usuario: `stack-ia` / `gentle-ai`
2. Reglas locales de Carni-mvp (este archivo)
3. Instrucciones ad hoc de una tarea puntual

Si una regla local contradice la capa global, gana la capa global y la regla local debe simplificarse.

## Objetivo del Repo

Carni-mvp es un MVP frontend para una carniceria con landing, catalogo, auth, carrito, PWA y dashboard admin base.
Tiene un backend Django en construccion dentro de `backend/`, que trabaja junto con Supabase sobre la misma base de datos.
La meta local es evolucionar el producto sin romper la base funcional actual.

## Estructura agentica local

- `.claude/agents/`: los nueve agentes y subagentes. **Es la unica carpeta que Claude Code descubre**, junto con `~/.claude/agents/`, y la busca de forma recursiva. Un frontmatter mal formado se salta en silencio, sin avisar.
- `.claude/skills/`: los procedimientos propios del repo, incluidas las nueve que antes vivian en `agents/skills/`.
- `.atl/skill-registry.md`: el indice generado, no se edita a mano.

La antigua carpeta `agents/` de la raiz **ya no la lee ninguna herramienta**. Su contenido se movio el 2026-08-27: las nueve skills a `.claude/skills/`, el blueprint visual a `docs/blueprints/STITCH_REDESIGN_PROMPT.md`, y el resto a `docs/archivo/agents-sin-usar/`, conservado y buscable, no borrado.

## Roles locales

- `carni-orchestrator`: coordina tareas locales y deriva por especialidad.
- `carni-frontend-specialist`: protege rutas HTML, UI, SCSS 7-1 y PWA.
- `carni-node-backend-planner`: aterriza Node, Supabase, APIs y roadmap backend.
- `carni-docs-curator`: mantiene README, entregas y estado documental veraz.
- `security-guardian`: revisa secretos, auth, RLS y riesgos de seguridad.
- `devops-captain`: cuida Docker, CI, pipelines y gobernanza de entrega.
- `ai-engineer`: aterriza integraciones IA, n8n, prompts y automatizacion local.

## Skills activos

Viven en `.claude/skills/<nombre>/SKILL.md`. Estuvieron en `agents/skills/` hasta el 2026-08-26; ahi no las veia nadie, porque el registro escanea ocho carpetas y esa no es ninguna.

| Skill                            | Trigger                          | Uso principal                            |
| --------------------------------- | --------------------------------- | ------------------------------------------ |
| `carni-frontend-guardrails`      | frontend, PWA, Vite, SCSS         | mantener estable la UI actual              |
| `carni-node-ebac`                | Node.js, app.js, npm, Docker      | validar y evolucionar la capa Node         |
| `carni-release-check`            | entrega, PR, release              | revisar entregas y claims del repo         |
| `api-design-dashboard-safe`      | API design, dashboard, Prowler    | endpoints seguros y checklist defensivo    |
| `supabase-postgres-vesta-style`  | Supabase, PostgreSQL, RLS         | multi-tenant, esquemas y politicas         |
| `devops-docker-dashboard`        | Docker, compose, comandos         | operacion local y despliegue consistente   |
| `ci-security-and-governance`     | CI, TruffleHog, gates             | pipelines con escaneo y controles          |
| `n8n-workflow-method-local`      | n8n, workflows, triggers          | automatizaciones locales robustas          |
| `analytics-tracking-dashboard`   | analytics, eventos, Chart.js      | instrumentacion y metricas del dashboard   |

## Reglas para Desarrolladores y Colaboradores

- Los entrypoints HTML de la tienda siguen en raiz (`index.html`, `products.html`, `accessweb.html`) hasta que cada pagina migre a Django.
- Django sirve la tienda en `/`, `/productos/` y `/acceso/`; `/index.html`, `/products.html` y `/accessweb.html` redirigen con 301.
- El panel de administracion no vive en la raiz: lo sirve Django desde `backend/templates/`. `dashboar.html` se movio a `backend/templates/panel/base.html` (marco) y `panel/inicio.html` (Inicio).
- No renombrar rutas ni mover HTML sin revisar referencias en JS, CSS, manifest y service worker.
- El JS heredado de las páginas estáticas vive en `js/modules/`; el código de Vite y React vive en `src/` (landing, products, catalogo, acceso, cuenta, ui, components, lib, panel, asistente).
- Los guiones que una página de Django carga sin Vite (`acceso.js`, `carrito.js`, `ticket.js` y sus hermanos) viven en `backend/static/<app>/`. Si esa página también usa Vite, su parte va en `src/` y la cabecera de cada archivo dice de qué se ocupa: `acceso.js` inicia la sesión y `src/acceso/server-acceso.ts` solo atiende los campos.

### Estilos

- `css/` mantiene la arquitectura 7-1 para los estilos globales del sitio: variables, base, layout, paginas y componentes compartidos entre paginas HTML.
- Los componentes de React llevan su propia hoja de estilos co-locada en su carpeta, bajo `src/components/<Componente>/styles.scss`, compilada al `.css` hermano que importa el componente. Es el patron de co-locacion habitual en React y lo exige la actividad 6.28.9 de EBAC.
- Ningun otro directorio contiene SCSS.
- La landing real conserva Bootstrap 5 (npm, sin CDN) mientras se migra en el lugar; Tailwind v4 es el destino del panel y de los componentes nuevos (`src/ui`, `src/catalogo`, `src/asistente` y las plantillas del panel en `backend/templates/`), con un unico `@theme` compartido; el `styles.scss` co-locado aplica solo a `src/components/`.
- `backend/assets/tienda.css` y su salida `backend/static/tienda/tienda.css` se borran en T8 de `odd/tasks/rediseno-moderno.md`; no se les agregan estilos nuevos.

### Idioma del codigo

- El repo usa español e ingles en comentarios, identificadores y textos de interfaz. Los dos son la convencion aceptada del proyecto; la revision de codigo no marca el idioma como falla.
- Cada archivo conserva el idioma que ya usan sus comentarios. Un archivo nuevo puede ir en cualquiera de los dos.

- Variables publicas del frontend solo con prefijo `VITE_*`.
- El contrato local de entorno es `.env`; no agregar archivos espejo de entorno ni duplicados documentales.
- No hardcodear secrets en codigo fuente.
- Todo comando `npm` se ejecuta dentro de Docker o `.devcontainer/`; nunca en el host.
- El flujo de Node/Vite se ejecuta dentro de `.devcontainer/`.
- Documentar como actual solo lo que realmente existe y funciona en el repo.

### Backend Django (`backend/`)

- Supabase es la base de datos, el login y RLS; Django agrega la logica de negocio, el panel protegido en el servidor y la API sobre esa misma base. Django no reemplaza a Supabase.
- El entorno del backend vive solo en `backend/.env`, privado y fuera de git, documentado con comentarios dentro del mismo archivo. No se crean `.env.example` ni otras variantes.
- Configuracion obligatoria leida desde el entorno: si falta una variable, falla con un mensaje claro. Nada de valores secretos por defecto en el codigo.
- Las tablas propias de Django van en el esquema `django` (`search_path=django,public`). Las tablas de `public` pertenecen a `supabase/migrations`; Django las usa con `managed = False` y nunca cambia su estructura.
- No correr `migrate` si el esquema `django` y el rol de Postgres de Django no existen.
- Django se conecta con un rol de Postgres propio, nunca con `postgres` ni `service_role` fuera del entorno local.
- Precios y cantidades con `DecimalField`, nunca `FloatField`.
- Las vistas que modifican datos exigen usuario autenticado y validan en el servidor; nunca confiar solo en el frontend.
- Excepción documentada: la tienda pública (carrito y pedido de invitado) escribe sin cuenta; lo compensan CSRF, validación en el servidor, tope de pedidos pendientes por teléfono y límite de intentos.
- Excepción documentada: `panel.views.sesion` (el traspaso de la sesión de Supabase a Django) no lleva token CSRF; lo compensan la lista `PANEL_ALLOWED_ORIGINS` y el token de acceso de Supabase verificado en el servidor.
- Excepción documentada: `panel.views.salir` cierra la sesión sin pedir el rol, para que siempre se pueda salir, también quien acaba de perderlo; lleva CSRF y no escribe datos de la tienda.
- Excepción documentada: `panel.views.invitado` (el enlace de invitado para revisar el panel) abre la sesión sin usuario autenticado y responde 404 mientras `REVIEW_INVITES_ENABLED` este apagado; lo compensan un token aleatorio que se busca por su hash, caduca, se revoca y tiene tope de usos, el CSRF del POST, el rol leido de Supabase y la validación de cada paso en el servidor. Un invitado solo mira: el panel y la API le contestan 403 a todo lo que cambie algo, salvo en la copia de ejemplo (`OPEN_TO_INVITES` en `panel/access.py` lista lo poco que sí puede enviar: la apariencia, preguntar un precio y preguntarle al asistente).
- Excepción documentada: `checkout:stripe_webhook` (el aviso de Stripe) escribe sin usuario y sin token CSRF, porque lo llama Stripe; lo compensan la firma HMAC del aviso con caducidad, el registro único de cada evento y la comparación del cobro con lo guardado.
- Excepción documentada: `asistente.views.mensajes` (el chat de la tienda) contesta sin cuenta; de una visita no guarda nada, salvo un aviso tapado cuando una regla detiene su mensaje. Lo compensan el CSRF, el tope de mensajes por minuto y que Django decide los datos antes de preguntarle al modelo.
- Excepción documentada: `DELETE /api/v1/cuenta/sesion/` no pide cuenta, porque solo cierra la sesión de quien lo pide; lleva CSRF. El `POST` de esa ruta sí exige la llave de Supabase verificada en el servidor.
- Excepción documentada: `cuentas.ejemplo.entrar` (los botones de las cuentas de ejemplo en `/acceso/`) abre una sesión sin contraseña, y solo en la tienda de ejemplo; lo compensan que la ruta vive en `config/urls_preview.py` y no en la de producción, que responde 404 sin `CARNI_PREVIEW`, que `LoopbackOnlyMiddleware` rechaza lo que no viene de esta computadora, el CSRF y que solo abre cuentas inventadas.
- Excepción documentada: `config.login_de_ejemplo` (las puertas del servicio de login de la tienda de ejemplo) contesta sin cuenta y sin token CSRF, y solo en la tienda de ejemplo; lo compensan que sus rutas viven en `config/urls_preview.py` y no en la de producción, que `LoopbackOnlyMiddleware` rechaza lo que no viene de esta computadora, que solo pasa una lista cerrada de rutas (las de administración no), que no viaja ninguna cookie y que el aviso de SMS lleva firma HMAC con caducidad.
- Django nunca guarda contrasenas de clientes: los usuarios viven en Supabase Auth.
- Dependencias con `uv` (`backend/pyproject.toml` y `uv.lock`); `ruff check` y `ruff format --check` deben pasar, con líneas de hasta 100 caracteres (`line-length` en `backend/pyproject.toml`).
- Las migraciones autogeneradas de Django no pasan por la revision de GGA.

## Servidor de desarrollo

Antes de cualquier tarea que dependa de la web —capturas, verificacion visual, medicion de rendimiento, revision de consola— comprobar que el servidor responde:

    curl -sI http://localhost:3002/index.html | head -1

Si no responde, levantarlo desacoplado de la sesion:

    nohup npm run dev > /tmp/vite.log 2>&1 &
    echo $! > /tmp/vite.pid
    sleep 4
    curl -sI http://localhost:3002/index.html | head -1

`nohup` evita que el proceso muera al terminar la sesion que lo lanzo. El PID queda registrado para detenerlo con `kill $(cat /tmp/vite.pid)`.

Nunca levantar el servidor como tarea en segundo plano del agente: ese proceso es hijo de la sesion y muere con ella.

Si no arranca, leer `/tmp/vite.log` antes de reintentar. Dos fallos seguidos significan revisar el log, no insistir.

## Reglas para Agentes, MCPs y Herramientas de IA

- No crear una segunda plataforma agentica dentro del repo.
- La capa local vive en `.claude/agents/` y `.claude/skills/`, que son las carpetas que las herramientas descubren de verdad. No crear carpetas agenticas paralelas: una skill fuera de esas rutas es invisible aunque este bien escrita.
- Toda skill lleva frontmatter con `name` y `description` no vacia. Una skill sin descripcion nunca se dispara: existe en disco y nadie la invoca jamas.
- `.github/` solo puede usarse para integraciones que GitHub requiere por convencion, por ejemplo `workflows/`.
- Mantener esa capa minima, enfocada en Carni-mvp y compatible con `gentle-ai`.
- Usar estas reglas locales solo para restricciones del producto y del repo.
- No tocar otros proyectos del workspace cuando el usuario delimite el alcance a Carni-mvp.
- Antes de cambios estructurales, borrados, renombres o limpieza agresiva, aplicar human-in-the-loop.
- La orquestacion obligatoria de tareas complejas sigue el stack global; esta capa local solo define guardrails de producto.

## Human In The Loop

Se requiere aprobacion explicita antes de:

- borrar archivos o carpetas fuera de lo pedido exactamente
- renombrar rutas publicas o assets usados por la web
- mover estructura HTML, CSS o JS que pueda romper paginas
- cambiar contrato de variables de entorno o integraciones
- introducir una capa local nueva de instrucciones/skills/agentes

## Contexto Visual y Producto

- La direccion visual objetivo es maximalismo mexicano equilibrado.
- El dashboard debe sentirse operativo, no generico.
- El rediseño puede evolucionar a bento grid si mantiene claridad comercial.
- Stack de producto: Django (obligatorio por el LMS) con islas de React y Tailwind v4. La animacion va con GSAP/ScrollTrigger y Motion, con un solo momento 3D de carga diferida.

### Decisiones de diseño vigentes (Eduardo, actualizado 2026-12-23)

Esta lista manda sobre cualquier doc anterior. Si algo la contradice, se corrige aqui y en Engram (`carni-mvp/decisiones-diseno-vigentes`), nunca se agrega otra seccion.

- Webs principales: portada (`index`), productos (catalogo y ficha), acceso y bolsa/carrito. El panel no es web principal: no se toca ni se abre sin pedido explicito.
- Panel (Eduardo, 2026-12-22): nueve vistas y no mas: Inicio, Pedidos (tablero completo en pantalla, entregas e historial abajo), Inventario (productos y precios, existencias, entradas, paquetes, descuentos e historial en una sola vista), Clientes (plan de afiliados), Asistente (con la agenda y los mensajes de riesgo dentro), Trabajadores (antes Productividad), BuildAds, ProductAds y Ajustes.
- Fondo del panel: la boutique animada detras de todas las vistas y visible; vidrio claro encima («no lo opaques»), letras negras, ninguna capa oscura sobre el fondo y nunca las flamas (`embers`).
- Panel en celular (Eduardo, 2026-12-22): el encabezado y el menu de abajo son secciones propias, nada pasa por debajo; titulos de una palabra e iconos animados en vez de textos largos; listas como tarjetas; nada se corta ni se esconde en una fila que se desliza.
- Inventario: cada producto lleva «Stock +» (sumar lo que llego o corregir el total), «Editar» y el bote de basura a la vista; lo demas va en los tres puntos.
- Nueva venta: al cobrar, el ticket se imprime con animacion y la caja se queda lista para la siguiente venta (referencia receipt-printer de 21st.dev). Lo que se escribe ahi son pesos, tambien cuando se cobra en dolares, y cambiar de moneda no borra el ticket. Una venta arriba de los limites de Ajustes pide «Revisa el ticket» antes de cobrar. Toda venta cobrada ahi deja su ticket y su orden en Django (`record_counter_order`), y el registro de clientes vive dentro del ticket, despues de buscar el telefono.
- Corte de caja (Eduardo, 2026-12-15): solo la administracion. Se abre desde «Nueva venta», no es otra vista del menu. Cada venta cobrada en la tienda entra a un solo corte (`ventas/corte.py`), lo pagado en linea va aparte, y un corte guardado no se edita. Siempre se escribe «corte de caja» completo: «corte» a secas es un corte de carne.
- «Como va la tienda» y Ventas por corte (Eduardo, 2026-12-22): seis temporalidades, hora, dia, semana, mes, 6 meses y año, con flechas para ir atras (`ventas/temporalidades.py`).
- Pedidos: la hora de entrega corre solo con la tienda abierta (`ventas/ventana.py`), y «Cancelar» pregunta antes de hacerlo.
- Folio (Eduardo, 2026-12-28): cada pedido se llama por su numero del dia, 1, 2, 3…, y al dia siguiente empieza otra vez en 1 (`PanelOrder.folio`). El codigo largo se queda como llave, en la direccion y en el codigo de barras del ticket. En el tablero, el pedido de otro dia lleva su fecha junto al numero, «#9 · 28 dic» (Eduardo, 2026-12-29).
- Numeros: todo campo de dinero o de cantidad acepta la coma de los miles (`ventas/numeros.py` y `normalizarCantidad` en `src/lib/solicitudLinea.ts`).
- Las islas del panel no importan Tailwind propio: `panel.css` ya cubre sus carpetas, y una segunda copia le gana a las clases `lg:` del marco.
- Asistente del panel: un chat dentro de la vista, nunca una burbuja; contesta con datos de la tienda y reglas propias, sin modelo de IA ni datos hacia terceros.
- Chat de la tienda (Eduardo, 2026-12-28): Django es el cadenero. Las reglas van antes del modelo, los precios y lo que se vende los pone Django, el modelo corre en esta misma computadora y solo redacta. Lo de riesgo se ve en Asistente → Mensajes de riesgo (administradora: revisar, negar el acceso y devolverlo) y en el admin azul (desarrollador).
- Ajustes: por secciones (Tienda, Pedidos, Envio, Dolares, Apariencia, Cuenta y Seguridad) con controles que guardan. Telefono, WhatsApp, direccion y horario de la tienda se cambian ahi (`ventas/negocio.py`), no en el codigo.
- Trabajadores (Eduardo, 2026-12-30): el rendimiento de cada persona, quien reparte hoy (un switch que cambia su tablero en el momento) y el alta, que solo hace la administradora. Quien trabaja en la tienda compra con esa misma cuenta.
- Reparto de los pedidos entre quienes preparan (Eduardo, 2026-12-31): dos formas que escoge la administradora en Trabajadores. Automatico: el pedido mas antiguo le llega a quien lleva mas tiempo libre y el siguiente es para el primero que termine. Cada quien toma: todos ven los nuevos, el mas rapido se lo queda y al otro se le recarga el tablero con los que quedan. Dos personas nunca tienen el mismo pedido. Hoy lo hace una regla de Django (`cuentas/turnos.py`); para repartir por WhatsApp Eduardo quiere un modelo de IA, y eso sigue pendiente. El reparto automatico solo cuenta a quien tiene abierto su tablero.
- Tablero de quien trabaja (Eduardo, 2026-12-30): en «Mi cuenta → Trabajo», el mismo tablero de la administradora con solo sus pedidos y sus etapas, con boton, arrastrando o deslizando. Prepara: tomado, en preparacion, listo (para recoger o para envio). Reparte: listo para ruta, en ruta, entregado. Nunca lleva dinero; la direccion y el telefono solo en ruta y solo para quien lo lleva.
- Avisos del tablero (2027-01-02): con el switch «Avisos» encendido, el tablero de quien trabaja suena cuando entra un pedido, cuando la tienda le reparte uno y cuando hay uno listo para llevar. El mensaje se queda hasta que alguien toma el pedido, y el aviso del sistema lleva solo su numero. La pantalla prendida y la ventana de atras que sigue preguntando valen solo con la tienda abierta, porque quien pregunta cuenta como presente (`cuentas/turnos.py`). Si el tablero deja de recibir pedidos, tambien suena.
- Lectores de fuera (Eduardo, 2026-12-30): los programas que copian la tienda para modelos de IA reciben 403 (`config/lectores.py`) y los buscadores pasan; nuestro lector entra con un pase firmado (`ventas/lectores.py`).
- Antes de mejorar una vista se busca su version mas nueva, tambien sin commit en otros worktrees; una mejora no quita nada de lo ya acordado.
- Fondo: la boutique (`data-boutique`) va detras de todas las webs principales, acceso incluido. Nada de fondos naranja o amarillo. El carrito, el resumen, el pedido pagado y el aviso de privacidad la llevan con la misma luz beige de la ficha (`css/components/tienda-clara.css`), con letras oscuras y sin brasas.
- Header: Menu, Buscar, Contacto, cuenta y bolsa llevan el mismo anillo de cobre (`BotonCobre`, referencia liquid-metal-button de 21st.dev). Las entradas del menu usan el text roll (referencia animated-menu de 21st.dev). El efecto del header nunca se quita.
- Tarjeta de producto: un solo estilo, `ventas/parciales/_tarjeta_producto.html`, en el catalogo y en los similares de la ficha («La card de los productos debe de ser idéntica a la de la web products, así como cuando te la pedí de la lupa»). Las sugerencias que la lupa muestra al teclear son una lista compacta de filas (foto, nombre, precio), no tarjetas; si deben pasar a esta tarjeta esta pendiente de Eduardo.
- Catalogo (Eduardo, 2026-12-27): scroll infinito con el contador de cuantos productos se ven, nunca numeros de pagina en pantalla. Lo mismo vale para lo que entregue la API.
- Perfil del cliente (Eduardo, 2026-12-27): «Mi cuenta» es un modal que se abre encima de cualquier pagina (`src/cuenta/`), no una vista nueva. Con la sesion abierta, el encabezado lleva su foto y su nombre en vez del icono, y el menu su tarjeta arriba de «Categorias»; los pone el navegador, nunca el HTML de la pagina. Quien trabaja en la tienda tambien es cliente y compra con esa misma cuenta.
- Ficha (referencia Louis Vuitton):
  - panel de configuracion con superficie beige translucida;
  - columna de fotos sin superficie, para que se vea la boutique;
  - tres fotos apiladas, repitiendo la misma foto hasta que existan tomas reales;
  - un boton negro «Agregar a la bolsa»; el rojo lleno solo va en «Pagar».
- Acceso:
  - solo la tarjeta blanca y la mitad roja llevan sombra, para despegarse del fondo;
  - la mitad roja es toda roja, sin arco;
  - Don Carlos, campos, titulos y botones van sin sombra.
- Bolsa: precios y total los da el servidor. Solo `src/products/bolsa.ts` escribe en el carrito, y siempre con el token CSRF.
- Imagenes: no se generan fotos de producto sin aprobacion de Eduardo, por el costo. Faltan tomas reales de 1200 px o mas.
- Coordinacion: un solo orquestador por worktree a la vez, sea Claude o Codex. Quien llega lee Engram, `git log` y `git diff` antes de escribir, y deja sus decisiones en esta lista.
- Tailwind v4 ya esta adoptado en las paginas migradas y en el panel de Django; Astro y Alpine siguen siendo objetivos de evolucion.

## Seguridad

- Nunca hardcodear secrets.
- RLS en todas las tablas que lleguen a produccion.
- El escaneo y las barreras de seguridad deben quedar en CI.

## Reglas de Ramas (agentes)

### Ramas activas del producto
- `main` — rama maestra protegida. Los agentes **no hacen push directo**. Solo reciben merges de `frontend` o `backend` tras pasar revisión humana.
- `frontend` — trabajo de UI, HTML, CSS, React, Vite, PWA, assets del frontend.
- `backend` — trabajo de Django, Supabase, migrations, RLS, APIs, lógica de servidor.
- `pruebas` — entorno de integración para validar antes de subir a `main`.
- `practicas-ebac` — entregas académicas del LMS (EBAC). **Nunca se mezcla con `main`.**

### Regla de protección de `main`
**Nada de contexto de prácticas, LMS, entregas escolares o referencia académica entra a `main`.** Esto aplica a todas las prácticas de ahora en adelante, no solo a la M16. Si una tarea tiene origen en una práctica del curso, se mantiene en `practicas-ebac` o en la rama de desarrollo correspondiente, y se adapta a las reglas de la rama destino antes de cualquier merge.

### Regla de adaptabilidad por rama
Cada rama trabaja con sus propias reglas y estilos, y complementa las reglas comunes. Al hacer merge, se modifica el código para adaptarlo a la rama destino con sus reglas y estilos. Nunca se mezclan reglas ni estilos entre ramas. Esto vale para `main`, `backend`, `frontend` y `pruebas`.

### Secretos
Los agentes **no gestionan secretos ni tokens**. Toda configuración de entorno se maneja manualmente desde la app de GitHub o con comandos `gh`. No hay archivos `.env.example` ni copias de entorno en el repo. `.env` es el contrato local único y no se versiona.

## Limite de Esta Capa Local

Este repo no debe replicar la estructura completa de VESTA-dashboard.
Solo debe conservar reglas y contexto local utiles para colaboradores humanos y agentes.
Los agentes y skills locales deben permanecer pequenos, especificos y orientados al dominio de Carni-mvp.

## Referencias

- Prowler: https://github.com/prowler-cloud/prowler
- roadmaps.sh: Backend, Frontend, DevOps, AI Agents

## Archivos Locales de Referencia

- `README.md`
- `docs/index.md`
- `docs/TASK_PLAN.md`
- `docs/IMPLEMENTATION_PLAN.md`
- `docs/blueprints/STITCH_REDESIGN_PROMPT.md`
- `.claude/agents/carni-orchestrator.md`
- `.claude/agents/*.md`
- `.claude/skills/*/SKILL.md`
- `.atl/skill-registry.md`
- `docs/archivo/agents-sin-usar/` (historico, no operativo)

Lee primero:

1. `README.md`
2. `docs/TASK_PLAN.md`
3. `docs/IMPLEMENTATION_PLAN.md`
4. `.claude/agents/carni-orchestrator.md`

Si la tarea es de rediseño visual, consultar tambien `docs/blueprints/STITCH_REDESIGN_PROMPT.md`.

Si una regla local entra en conflicto con la capa global del usuario, prevalece la capa global y la regla local debe simplificarse.
