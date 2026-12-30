# Bloque de APIs M22 a M27 · Carni-mvp

Objetivo: un solo ticket que entrega completa la nueva funcionalidad de la tienda: la API, el scroll con cursor, las cuentas de cliente y de trabajador, el asistente de recetas y «Mi cuenta» en React. Las prácticas M22 a M27 salen de aquí, una etiqueta cada una.
Por qué: Eduardo, 2026-12-28: «arrancar con toda la funcionalidad […] entregando al final la funcionalidad completa»; 2026-12-29: «Arranca el bloque». Sus palabras completas: Engram #4278 y #4264; decisiones ordenadas: #4265; consignas del curso: #4236 (no volver a leer el curso).
Base: `practicas-ebac` 3137653e, HEAD suelto en `.claude/worktrees/rama-practicas-ebac`. Pruebas de Django: `docker compose run --rm pruebas python manage.py test <etiquetas> --parallel 1`. Pruebas de pantallas: `docker compose run --rm app npm test -- <archivos>` (nunca `npx jest` a secas, nunca más de dos a la vez).

## El recorrido que une todo

1. Ana baja por el catálogo y los productos llegan en charolas de 12 (M24), por la misma ventanilla que se prueba con Postman (M22 y M23).
2. Olvidó su contraseña, la recupera por correo y entra (M25).
3. Abre «Mi cuenta» encima de cualquier página: sus datos, sus compras, sus puntos y su nivel (M25 y M27).
4. Le pide al asistente «quiero un ribeye con romero» y recibe una receta con los precios de hoy, leídos de nuestra propia tienda (M26).
5. Beto, trabajador, entra con su cuenta: ve sus compras como cliente y, en «Mi trabajo», solo los pedidos que le tocan (M25 y M27).
6. Alguien pide las compras de Ana: no recibe nada, y la alerta queda en Ajustes, Seguridad, y en la pantalla azul (M26).

## Criterios de aceptación

- **M22, etiqueta `ebac-m22`**: `ProductoAPIView(APIView)` en `/api/v1/productos/` y `/api/v1/productos/<id>/` con todos los métodos (POST crea, GET lista y lee, PUT actualiza, DELETE retira) sobre `inventory.Product`. Lee cualquiera; escribe solo quien pasa `panel_admin_required`, con las reglas de `inventory/services.py` (historial de precio incluido). Precio negativo 400, sin cuenta 403, producto inexistente 404. Colección de Postman en `docs/postman/`, sin llaves.
- **M23, `ebac-m23`**: la misma ventanilla pasa a `ProductoViewSet(viewsets.ViewSet)` con los seis métodos escritos (`create`, `list`, `retrieve`, `update`, `partial_update`, `destroy`) y `DefaultRouter`. Las pruebas de M22 siguen pasando sin cambiarlas.
- **M24, `ebac-m24`**: clase propia sobre `CursorPagination` con sus atributos renombrados: 12 por charola, `despues`, `cuantos` (máximo 48), y `total`. El catálogo la usa: scroll infinito, contador «48 de 93 productos», animación corta de recarga que respeta `prefers-reduced-motion`. La tarjeta sigue siendo una sola: `ventas/parciales/_tarjeta_producto.html` (la API la entrega ya pintada con `Accept: text/html`). Sin JavaScript sigue el enlace a la página siguiente. Filtros y búsqueda siguen funcionando.
- **M25, `ebac-m25`**: autenticación sobre `JWTAuthentication` de Simple JWT que verifica el token de Supabase con los mismos ajustes de `panel/supabase_auth.py`; el usuario de Django es el mismo de `panel/access.py` (username = id de Supabase, sin contraseña). `/api/v1/cuenta/` y `/api/v1/cuenta/compras/` devuelven solo lo de quien entró. `/api/v1/trabajo/pedidos/` devuelve solo los pedidos con su `OrderAssignment`, y solo a quien el administrador dio de alta como trabajador (tabla propia de Django en la app `cuentas`; `profiles.role` no cambia). Una compra en línea con la cuenta abierta queda ligada a la cuenta. «¿Olvidaste tu contraseña?» en `/acceso/`: correo, código o enlace de Supabase, clave nueva; la respuesta es la misma exista o no la cuenta. Correos en español. Prueba con dos clientas, un trabajador y sin cuenta.
- **M26, `ebac-m26`**: `manage.py leer_tienda` lee solo las páginas públicas de nuestra tienda (dirección fija en los ajustes): el selector de la lista da los enlaces y los selectores de la ficha dan nombre, precio, unidad y existencia; guarda lo leído con su fecha. El asistente contesta con lo que vendemos y dice lo que no vendemos, sin mandar a otra carnicería. Modelo local por Ollama con dirección fija; si no hay modelo, contesta con reglas y lo dice.
- **Proyecto 4, `ebac-proyecto-4`**: modelos de usuarios y de productos, migraciones y registros por consola o pantalla azul. Ya existen; se documentan y se prueban.
- **M27 y proyecto 5, `ebac-m27`**: «Mi cuenta» es una ventana de React encima de cualquier página, con Axios, un hook por recurso, listas con `key` y tres estados: cargando, listo y error. Consume Accounts (`cuentas`), Addresses (`address`), Analytics, Billing (`billing_profile`), Order y Products. Incluye el asistente y, para trabajadores, «Mi trabajo».
- **Folio del día** (idea de Eduardo, al final y en commit aparte): 1, 2, 3 y se reinicia cada día, siempre con la fecha; lo asigna la base; el código largo se queda para los enlaces.
- **Cada entrega**: su commit con pruebas y su sección del README (tabla «Punto del enunciado | Dónde se cumple», «Más allá del mínimo», «Cómo comprobarlo», «Funciones futuras»). El código nunca menciona el curso.

## Contrato de «Mi cuenta» (M27)

Todo cuelga de `/api/v1/cuenta/`, contesta JSON con `Cache-Control: private, no-store`, solo lo de la cuenta que entró; lo ajeno es 404 y sin cuenta (o con la sesión cerrada desde otro aparato) es 401. El dinero viaja como texto con dos decimales.

| App | Ruta | Qué contesta |
|---|---|---|
| Accounts | `GET cuenta/` (ya existe) | `{nombre, correo, telefono, puntos, nivel, trabaja_en_la_tienda}` |
| Order | `GET cuenta/compras/?cuantos=&despues=` (ya existe) | `{total, siguiente, anterior, compras:[{id, folio, fecha, canal, estado, articulos, total}]}` |
| Order | `GET cuenta/compras/<uuid>/` | lo mismo más `renglones:[{producto, nombre, cantidad, unidad, importe, url}]`; los de mostrador salen del ticket con `prefetch_related`; `producto` es null y `url` vacía si ya no se vende |
| Addresses | `cuenta/direcciones/` y `cuenta/direcciones/<id>/`: GET, POST 201, PUT y PATCH 200, DELETE 204 | `{direcciones:[{id, calle, ciudad, estado, pais, codigo_postal, en_facturas}]}`; máximo 5; borrar la de facturas contesta 409 con `detail` |
| Billing | `cuenta/facturacion/`: GET, PUT `{direccion: <id>}`, DELETE | `{direccion: <id> o null}`; una por cuenta y solo una dirección propia |
| Analytics | `GET cuenta/resumen/` | `{semana:{gastado, nivel, siguiente:{nombre, desde, falta} o null, termina}, favoritos:[{producto, nombre, veces, cantidad, unidad, url}] (5), meses:[{mes, compras, total}] (6)}` |
| Products | `GET productos/` (ya existe) | catálogo |
| Trabajo | `GET /api/v1/trabajo/pedidos/` (M25) | `{pedidos:[{id, folio, estado, entrega, tipo, articulos:[texto], telefono}]}`; sin dinero, teléfono tapado; 403 a quien no trabaja aquí |
| Asistente | `asistente/mensajes/` con `lugar="cuenta"` (ya existe) | igual que en la tienda |

Los errores llegan como `{detail}` o como `{campo: [texto]}` cuando el dato está mal.

## Reglas que comparten todos

- **Precio**: lo pone el servidor. Nadie manda un precio salvo el administrador.
- **Dueño del dato**: sale de la cuenta que entró, nunca de un número o un nombre en la dirección, el cuerpo o el texto del chat. Lo ajeno contesta 404.
- **Memoria del asistente**: un modelo para todos, sin memoria propia; el historial vive en nuestra base por cuenta y se puede borrar. Nunca se entrena con conversaciones. Ni tarjetas ni contraseñas llegan al modelo.
- **Alertas**: reglas de Django antes del modelo; guardan fecha, tipo y un pedazo tapado que caduca. Dos vistas: pantalla azul (detalle) y Ajustes, Seguridad (palabras simples). El chat lo avisa a la vista.
- **Códigos fijos**: `test_otp` solo en copias desechables; una prueba falla si alguien lo prende en `supabase/config.toml`. Las cuentas de ejemplo existen solo con `config.settings_preview`; fuera de ahí, 404.
- **Diseño**: fondo de la boutique visible, vidrio claro, letras negras, una palabra por título en celular, nada se corta. Skills: `impeccable`, `unslop`.

## Quién toca qué

- **Orquestador (Claudia)**: git, etiquetas, `pyproject.toml`, `uv.lock`, `config/settings.py`, `config/urls.py`, `.devcontainer/`, el build de `backend/static/vite/`, README final y entregas.
- **Agente «API y cuentas»**: `backend/api/`, `backend/cuentas/`, catálogo (`ventas/views/productos.py` y su plantilla, `src/products/ver-mas.ts`), acceso (`ventas/views/acceso.py`, `tienda/acceso*.html`, `static/tienda/acceso.js`, `src/acceso/`), ligar la compra (`ventas/services.py`, `ventas/views/carrito.py`), `supabase/config.toml`, `supabase/templates/`, migración nueva si hace falta, cuentas de ejemplo (`settings_preview.py`, `urls_preview.py`, `preview_seed.py`), Ajustes, sección Equipo.
- **Agente «Lector y asistente»**: `backend/asistente/`, `src/asistente/`, `ventas/parciales/_chat.html`, Ajustes, sección Seguridad.
- Archivo compartido: el registro de secciones de Ajustes. Se vuelve a leer justo antes de editar y solo se agrega la entrada propia.
- **M27** arranca cuando los dos terminaron.

## Qué NO hacer

- No crear una segunda tienda, panel, tarjeta ni página paralela: se mejora lo que existe. No romper nada de lo que ya funciona.
- No migrar ninguna base real. No leer ni crear `.env`. SQL solo en `comercio_v1_test`.
- No tocar `js/modules/chatbot.js` (cambio pendiente de Eduardo), `backend/facturacion/`, ni otros worktrees.
- No bajar librerías fuera de las dos aprobadas (Django REST Framework y Simple JWT).
- No leer sitios ajenos. No poner número de página en pantalla. No burbuja nueva en el panel.
- Los agentes no hacen commit, ni push, ni etiquetas; no borran archivos que no crearon.

## Tareas

- [x] T1 Base: librerías, apps `api`, `cuentas` y `asistente`, servicio `pruebas`. Orquestador. Commit a78c4398; 36 pruebas de la base y 3 de `src/lib/api.ts`.
- [x] T2 M22. Agente API. Commit 65d910d7, etiqueta `ebac-m22`.
- [x] T3 M23. Agente API. Commit 39b72b3f, etiqueta `ebac-m23`.
- [x] T4 M24. Agente API. Commit 7e110bec, etiqueta `ebac-m24`.
- [x] T5 M25. Agente API. Commits 016a35a3 y 0611bed0, etiqueta `ebac-m25`.
- [x] T6 M26. Agente asistente. Commits 6b3721e8 (servidor), a808e49f (pantallas) y 7ac27dcc (README), etiqueta `ebac-m26`.
- [x] T7 Proyecto 4. Orquestador. Commit 459a4010, etiqueta `ebac-proyecto-4`.
- [x] T8 M27 y proyecto 5. Commits f221fd5d y 7f29021b, etiqueta `ebac-m27`. Dos piezas con el contrato de arriba: las rutas (agente API, después de T5) y la ventana de React (agente asistente, en paralelo desde el 2026-12-29 07:50, `src/cuenta/`).
- [x] T9 Ciberseguridad sobre lo terminado (8b714901 y f26504eb): tres especialistas y uno general solo; se comparan fallas reales, falsas alarmas y gasto.
- [x] T10 Folio del día. Commit 64ac27b8.
- [x] T11 Suite completa, etiquetas, archivos de entrega y web a la vista. Commit 48d55295.

## Bitácora

- L1, 2026-12-29 02:44, Eduardo: «Arranca el bloque». Incluye bajar Django REST Framework y Simple JWT dentro de Docker e instalar Postman en la Mac.
- L2, 2026-12-29: la Mac se reinició: Docker apagado (ya prendido) y la USB `ialabs` sin conectar. El asistente se construye con un modelo falso en las pruebas; para la demostración sirve `qwen3:4b`, que está en el disco interno.
- L3, 2026-12-29: `ventas/models.py:627` `OrderAssignment` ya guarda qué colaborador lleva cada pedido (`staff_ref` = id de Supabase). «Mi trabajo» lo lee; no se crea otra asignación.
- L4, 2026-12-29: con `rest_framework` instalado, cinco textos de Django cambiaban en toda la web («Este campo es obligatorio.» pasaba a «requerido»). Lo vio la suite completa (3,006 pruebas, 85 s en Docker). Arreglo: `LOCALE_PATHS` apunta a los textos de Django; comparados los catálogos, no cambia ninguno.
- L5, 2026-12-29: agentes en marcha en esta misma carpeta: «API y cuentas» (T2 a T5, un turno por práctica) y «Lector y asistente» (T6, dos turnos). Sonnet 5.6 en esfuerzo alto. Solo el orquestador hace commit.
- L6, 2026-12-29 03:15, Eduardo: «ready ya esta la usb». Modelo del asistente: `qwen3.5:4b` de la USB por `.devcontainer/modelo.sh` (puerto 11436, solo esta Mac). Medido: 15.5 s en frío y 2 a 4.5 s después; copia bien los precios.
- L7, 2026-12-29: M22 revisada por el orquestador (código leído completo, 114 pruebas de `api`, `asistente`, `cuentas` y `config.tests` en verde). Un precio gigante daba error 500 en la API y también en el formulario del panel: el arreglo va en `inventory/forms.py`, un solo lugar, dentro de M23.
- L8, 2026-12-29: turno 1 de M26 aprobado con tres ajustes: la alerta dice quién (cuenta o huella diaria de la visita, nunca la IP), tiempos y temperaturas solo los de Django (63 °C y reposo de 3 minutos en corte entero, 71 °C molida, 74 °C pollo) y «el romero no lo vendemos» lo decide Django.
- L9, 2026-12-29: no editar archivos citados por un diagrama (`docs/diagramas/fuentes/*.json`: compose, `settings.py`, `panel/access.py`, `panel/views.py`, `auth.js`) mientras corre el candado de commit: el guardián de diagramas interrumpe al revisor y el commit falla sin motivo real.
- Falta del orquestador: guardar compose, `tienda.sh`, `modelo.sh`, `settings*.py` junto con M26; conectar `asistente/compras.py` al terminar M25; actualizar `arquitectura.json` y un diagrama del bloque; sección del Proyecto 4 en el README.
- L10, 2026-12-29: el asistente visto en Brave headless con el modelo real (`qwen3.5:4b`), en computadora y celular, y corregido: el mensaje con tarjeta o contraseña se tapa también en pantalla; «no vendemos X» solo lo dice Django; receta solo si la piden, con el método y la temperatura de la tienda; «¿qué tienen de cerdo?» lo contesta Django sin modelo y dice cuántos faltan; hígado, tripa y chistorra a 71 °C. Suite completa: 3,132 pruebas en verde.
- L11, 2026-12-29: el asistente se guarda en su commit antes de M24 para que cada etiqueta traiga sus propios paquetes de Vite. `ebac-m26` se pone cuando `compras.ultima_compra` quede conectada con M25.
- L12, 2026-12-29 04:06: asistente guardado en `6b3721e8` (servidor) y `a808e49f` (pantallas), sin etiqueta. M24 está lista en el índice de git, tomada de una copia congelada; su commit chocó una vez con una edición de la M25 en un archivo citado por los diagramas (al asistente le había pasado lo mismo). Se guarda en cuanto termine el turno de la M25 parte 1: `guarda.sh m24.txt commit24.log ebac-m24`, sin volver a preparar el índice. Suite completa con M24: 3,150 pruebas en verde.
- L13, 2026-12-29: M25 va en dos partes. Parte 1 (en curso): llave Bearer, sesión del navegador, `/cuenta/`, `/cuenta/compras/`, compra ligada a la cuenta, cuentas de ejemplo y la última compra del asistente. Parte 2: contraseña olvidada, Ajustes → Equipo, quién prepara cada pedido y `/trabajo/pedidos/`.
- L14, 2026-12-29: límite de 5 horas al 72 % a las 04:06. Al 80 % no se lanza nada más; se reinicia a las 07:40.
- L15, 2026-12-29 04:09: M24 guardada en `7e110bec`, etiqueta `ebac-m24`.
- L16, 2026-12-29, Eduardo: «revisa las entregas del bloqeu anterior la m17 a la m21 / para qu eaprendas y no cometas herrores». Leídas en el LMS: las cinco con 100/100, al primer intento, calificadas el 2026-12-27. Reglas para la M22 a la M27, sacadas de las observaciones del maestro y comprobadas en el código:
  1. Una venta no se borra en cascada: toda relación con un pedido, un cobro o un ticket lleva `PROTECT` o solo el id, con una prueba que intenta borrarla. (M18: `Order.cart` era `CASCADE`; corregido.)
  2. El mensaje dice todo lo que ya está hecho y toca a la práctica. (M21: la comanda ya repetía el encabezado y no partía renglones al imprimir; el mensaje no lo decía y lo sugirió.)
  3. Una captura con `127.0.0.1` dice que es la copia de prueba. (M20: el enlace de la invitación.)
  4. Si se usa otra herramienta que la de la clase, se explica el motivo con hechos y no se descalifica la de la clase. (M19: un canvas sí puede ser accesible; README corregido.) Toca a la M25 (llave de Supabase sobre `JWTAuthentication`) y a la M26 (`html.parser`).
  5. Una relación se enseña en uso, no solo definida. (M17: traer el carrito con sus productos y cantidades en una consulta con `prefetch_related`; va en el endpoint de órdenes de la M27.)
- L17, 2026-12-29: M25 parte 1 terminada: compra ligada en `carrito.py` y `pagos.py`, `/acceso/` abre y cierra la sesión de la tienda, y las cuentas de ejemplo entran con un clic. Django: 1,432 + 836 + 912; base de datos: 1,975, sin fallas. Se corrigió que las compras de ejemplo usaban productos inventados. Pendiente en la parte 2: al devolver el dinero de un pedido ya entregado, quitar los puntos que ganó la cuenta.
- L18, 2026-12-29 04:25: guardados `2e8b13ca` (un ticket cobrado no se borra) y `016a35a3` (M25 parte 1, sin etiqueta). Una venta de mostrador cuenta como compra de la cuenta solo cuando ya se acreditaron sus puntos. Pausa al 87 % del límite de 5 horas; sigue sola a las 07:44 con la M25 parte 2. En el índice no queda nada; el README de trabajo lleva la sección de la M26 sin guardar.
- Observaciones de GGA para revisar en T9: `pagos.py` `_customer` rechaza `address: null` en un pedido para recoger; `carrito._throttled` es privado y lo usa `pagos.py`; `preview_seed.py` repite el armado de renglones.
- L19, 2026-12-29 04:55, Eduardo: «con lo que queda haz un video en notebocklm modo de resumen o actualizacion de como vamos en el proyecto». Catorce láminas con capturas reales de la copia de prueba, subidas a su cuaderno; video en generación. De paso, la M25 parte 1 quedó probada en un navegador de verdad: Ana y Carla entran con un clic, el chat le dice a cada una solo su última compra y `/api/v1/cuenta/compras/<compra de Ana>/` le contesta 404 a Carla.
- Por corregir en la M25 parte 2: en `/acceso/`, el texto y los botones de las cuentas de ejemplo quedan sobre el piso de madera y casi no se leen; van sobre una superficie clara.
- L20, 2026-12-29 07:45: límite de 5 horas reiniciado (4 %). Salen a la vez la M25 parte 2 (agente API) y la ventana «Mi cuenta» de React (agente asistente) contra el contrato; no comparten archivos. Las direcciones son una libreta de la cuenta (`address.Address` gana dueño) y `billing_profile` dice cuál va en las facturas; borrar esa dirección choca con `PROTECT` y contesta 409.
- L21, 2026-12-29 07:49: M26 cerrada en `7ac27dcc`, etiqueta `ebac-m26`. Suite completa sobre la copia congelada: 836 + 1,432 + 913 = 3,181 pruebas en verde. El lector corrido de verdad en la copia de prueba: «Leí 93 productos en 101 páginas.»
- L22 (2026-12-29) Revisión de la M25, segunda parte. Correo de recuperación probado de punta a punta en un Supabase desechable (`carni-correo`, puertos 553xx) con su buzón: el enlace sirve una vez, la contraseña vieja deja de entrar y el otro aparato queda fuera. Cambios míos: la contraseña nueva cierra también las sesiones de la tienda en otros aparatos y conserva la bolsa; Supabase exige 8 caracteres como la página; un invitado solo mira (con su sesión, la API dejaba editar y borrar productos); la caja ya no falla si un pedido viejo no tiene nombre; las etiquetas de Ajustes → Tienda dejaron de encimarse. GGA rechazó dos veces y las dos observaciones se corrigieron.
- L23 (2026-12-29 08:35) M25 cerrada en `0611bed0`, etiqueta `ebac-m25`. Suite de la copia congelada: 860 + 1,451 + 930 = 3,241 pruebas en verde. Sigue el proyecto 4 (README, prueba de migraciones de todas las apps; la prueba se vio fallar al agregar un campo sin migración en una copia).
- L24 (2026-12-29 08:50) Proyecto 4 en `459a4010`, etiqueta `ebac-proyecto-4`. M27, parte de Django, en `f221fd5d`: direcciones, facturación, renglones, resumen y nivel por semana (el abono de un pedido en línea recibe lo gastado en mostrador, para que el nivel sea el mismo en todos lados). La ventana «Mi cuenta» se revisó en un navegador de verdad, en computadora y celular: Escape, tocar afuera, foco y Tab. Tres fallas encontradas ahí y corregidas con prueba: en el carrito no venía el token y no se podía guardar una dirección ni usar el chat; en el celular la entrada del menú decía «Club Misericordia» aunque abriera la cuenta; un corte comprado por kilo y por pieza repetía renglón. Las colecciones de Postman de la M22, M23 y M24 corrieron en verde contra la tienda de su etiqueta (12, 15 y 19 comprobaciones). Cada sección cerrada del README apunta ahora a los archivos de su propia etiqueta.
- L25 (2026-12-29 12:52) M27 guardada en `7f29021b`, etiqueta `ebac-m27` (3,286 pruebas de Django en la versión congelada). Folio del día construido: la base da 1, 2, 3… y empieza otra vez cada día (`20261229000003_folio_del_dia.sql`); una prueba con dos sesiones confirma que dos ventas a la vez toman 1 y 2; pgTAP 2,011 pruebas, 0 fallas, reversa incluida. Una base de ejemplo vieja (M22, 5,929 pedidos) ganó la columna sola y quedó bien numerada. La revisión de seguridad con cuatro chats terminó con tres reportes; el de cuentas lo detuvo el filtro de Claude y no se relanza.
- L26 (2026-12-29 13:20) Folio guardado en `64ac27b8`. El candado lo detuvo dos veces con razón: con el enlace de invitado se le podía preguntar al asistente del panel por un pedido y salía el nombre del cliente; ahora un invitado ve números y totales, nunca nombres. Revisión de seguridad sobre la copia `7f29021b`, tres reportes (general, asistente y datos); el cuarto, de cuentas, lo detuvo el filtro de Claude y no se repite. Corregido, con su prueba vista fallar antes: una devolución que Stripe acepta y falla días después (`20261229000004`), una cuenta sin perfil que podía crearse uno de administradora (`20261229000005`), las llaves dadas antes de cerrar las demás sesiones (`cuentas.LlavesCerradas`), intentos sin límite en `/admin/login/` (P-46), un 500 en la lista de compras y el abono doble de puntos por teléfono. Las acciones de GitHub quedan fijadas por huella. Las ventas de la tienda de ejemplo llevan nombre. Base de datos: 2,041 pruebas, 0 fallas.
- L27 (2026-12-29 13:10) Segunda ronda de seguridad guardada en `f26504eb`, la del asistente: la carne cruda o rosada la contesta Django con su temperatura; una respuesta con dinero, kilos, descuentos o promesas que la tienda no dio se cambia por la de las reglas; las preguntas al modelo hacen fila; Ajustes → Seguridad junta los avisos por persona. Copia congelada de esa versión: 870 + 1,477 + 998 = 3,345 pruebas de Django; 789 de las pantallas; `gitleaks` revisó 587 commits sin hallazgos. Colección de Postman: Beto 38 de 38; Ana 37 de 38, y la que falta es el 403 esperado.
- L28 (2026-12-29 14:20) Entregas armadas en `docs/entregas/` (M22 a M26 en Word, proyectos 4 y 5 en PDF) y sus mensajes en `docs/entrega-lms-*.txt`. Las respuestas y las capturas salen de la tienda de cada etiqueta; las peticiones se corrieron con un script, no desde la ventana de Postman. `0e2a79a3`: lo que no existe se dice en español y sin nombrar una tabla, también en «Mi cuenta». Diagrama nuevo de la API y mapa general al día. Falta: subir la rama con sus etiquetas y enseñar la web.
- L29 (2026-12-29 20:40) Subido: `practicas-ebac` con `ebac-m22` a `ebac-m27` y `ebac-proyecto-4`; `main` y las etiquetas de la M16 a la M21 no se movieron. `gitleaks`: 589 commits sin hallazgos. Suite completa de Django sobre `48d55295`: 871 + 1,477 + 999 = 3,347 en verde. Los 53 enlaces de los mensajes abren en su sección. La tienda de ejemplo del puerto 8000 corre esta versión con el modelo local y leyó 93 productos en 101 páginas. Comparación de la revisión, medida igual: el general solo, 5 fallas reales, 3 falsas alarmas y 319 mil tokens; el del asistente, 7 reales, ninguna falsa y 262 mil; el de datos y pagos, 3 reales, una falsa, tres decisiones de Eduardo y 278 mil; el de cuentas no dio reporte. Falta de Eduardo: entregar en el LMS y decidir si el número lleva fecha en los pedidos de otro día.
- L30 (2026-12-29 21:15) Eduardo: «Ponle la fecha». En el tablero, el pedido que no es de hoy lleva su día junto al número, «#9 · 28 dic»; el de hoy se queda con el número solo. La comanda, el ticket, el historial y el detalle ya traían su fecha. Dos pruebas de Django (una con la medianoche de la tienda) y una de React, vistas fallar antes; mirado en computadora, tableta y celular sin nada cortado. No cambia ninguna etiqueta de entrega.
