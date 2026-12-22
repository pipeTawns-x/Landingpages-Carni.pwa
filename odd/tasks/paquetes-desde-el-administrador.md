# Paquetes desde el administrador · Carni-mvp

Objetivo: que la dueña arme paquetes en el panel, los vea en la tienda y elija qué sale en la portada, sin tocar código.
Base: `practicas-ebac` 4e92d22e. Es producto, no entrega: lleva commits y etiqueta propios. El tutor de la M16 pidió «una etiqueta o un commit específico por entrega para que cada revisión apunte a una versión estable» (Engram #3865) y Eduardo pidió seguirlo; las etiquetas `ebac-m17` a `ebac-m21` no se mueven por este trabajo.
Pruebas: Django con `cd backend && env -i PATH=/usr/bin:/bin HOME="$HOME" .venv/bin/python manage.py test <app> --parallel 1`; Jest, tsc y Vite solo en Docker; pgTAP con `supabase/tests/correr.sh` (base desechable `comercio_v1_test`).

## Los paquetes de la dueña (carteles del 2026-12-22)

| Paquete | Personas | Precio | Cortes (kg) | Complementos |
|---|---|---|---|---|
| Mini | 8 | $930 | alas adobadas 1, rib eye 1, arrachera 1, costilla marinada 1 | queso asadero chico (220 g), salchicha para asar (800 g) |
| Uno | 10 | $1,225 | T-Bone 1, rib eye 1, arrachera 1, costilla marinada 1 | queso grande (450 g), salchicha (800 g), chistorra (500 g), cebolla cambray |
| Dos | 15 | $1,835 | T-Bone 1, rib eye 1, arrachera 1, alas adobadas 1, costilla marinada 2 | chorizo 500 g, salchicha 2, queso grande, chistorra, cebolla 2, carbón (5 kg) |
| Tres | 20 | $2,280 | T-Bone 1, rib eye 2, arrachera 1, alas adobadas 1, costilla marinada 2 | chorizo 750 g, salchicha 2, queso grande 2, chistorra 2, cebolla 2, carbón |
| Cuatro | 30 | $3,475 | New York 2, arrachera 2, rib eye 3, costilla marinada 3, alas 1 | chorizo 1 kg, salchicha 3, queso grande 2, chistorra 2, cebolla 3, chile güero 1 kg, carbón 2 (3.5 kg c/u) |
| Cinco | 40 | $4,845 | T-Bone 3, arrachera 3, rib eye 3, New York 2, alas 1, costilla marinada 4 | chorizo 1 kg, salchicha 3, queso 1.350 kg, chistorra 2, cebolla 4, chile güero 1 kg, limón 1 kg, carbón 2 |

Letra chica: «todo paquete se requiere un 50% de anticipo» y «los precios pueden ser modificados según la alta demanda».
Supuesto: el chorizo es el rojo; el cartel no dice cuál.

## Cómo funciona

- **Un paquete es un producto** (`products`, `price_unit = 'package'`) con una fila en `packages` y sus renglones en `package_items`. Carrito, cotización, cobro, devolución y lealtad siguen con un solo `product_id`.
- **Un paquete no tiene inventario propio** (`track_stock = false`, `stock = 0`). Al venderse se descuentan sus productos, y lo que falte se debe **por producto**, junto con los cortes sueltos del mismo pedido.
- **Cada pedido guarda una copia de lo que traía el paquete** (`order_item_components`, la escribe un disparador al nacer el renglón). Inventario, comanda y panel leen la copia; editar el paquete después no cambia lo vendido.
- **Renglón de catálogo o texto:** lo que se cuenta es un producto del catálogo en su propia unidad; el texto libre es solo para lo que no se cuenta. Un paquete no lleva otro paquete.
- **Disponible:** el aviso de la tienda sale de lo que alcanzan sus cortes (`packages.supply`). Con un corte agotado hasta nuevo aviso, el paquete no se cobra.
- **Portada:** `landing_picks(section, product_id, position)` con `carousel` (3), `new` (4) y `popular` (4). Vale para cualquier producto con foto. Lo elegido va primero y los lugares libres del carrusel y de «Lo que se lleva la gente» se llenan solos; «Lo nuevo» solo aparece si hay algo elegido.
- **Borrar un corte que va en un paquete** lo desactiva, y el panel dice qué paquetes dejan de venderse.
- **La unidad de un corte no cambia mientras va en un paquete** (de kilo a pieza o al revés): el formulario dice qué paquete lo trae y la base lo niega (`products_packed_unit`). Si cambiara, la venta no descontaría ese corte y lo debería siempre.
- **En el panel, lo que se recibe, cuenta, compra o cuesta son los cortes** (`packages.stocked()`): inventario, compras, «Stock bajo» y «sin costo» no listan paquetes. «Disponibilidad» y «Descuentos» sí, porque hablan de vender.
- **Precio:** la web cobra el paquete completo, como todo pedido. El anticipo del 50 % sigue en mostrador y WhatsApp hasta que la dueña decida.

## Qué NO hacer

- Ninguna migración corre contra una base real; solo la desechable de pgTAP y el SQLite de la vista previa.
- No tocar cobro, reembolso, lealtad, `backend/facturacion/`, `js/modules/chatbot.js`, `.agents/`, `.codex/` ni las etiquetas.
- No generar fotos con IA ni subir nada a terceros. Sin foto propia, el paquete usa la de su primer corte.
- No poner Chart.js, dependencias nuevas, `.env.*` ni palabras del curso en el código.
- No publicar un build completo de Vite: los archivos de la tienda van atrasados respecto a sus fuentes (13 ajenos) y este worktree no tiene `.env`, así que el build borra la dirección y la llave publicable de Supabase. Se construye en una carpeta temporal, se copian solo los archivos propios con su entrada del manifiesto y se comprueba que cada import exista.
- No prometer «ahorra» cuando el paquete no cuesta menos que sus partes.

## Límites conocidos

- Un corte con lote por piezas dentro de un paquete descuenta kilos, no `pieces_left` (`_take_order_lots` lee solo los renglones). La venta suelta por peso ya se comporta igual.
- El costo de los cortes no se congela, así que el paquete queda fuera del margen; la gráfica de ventas lo cuenta como un producto.
- Mostrador y cobros ya abiertos no se frenan por disponibilidad, igual que antes.
- El contenido se copia al pagar. Si la dueña edita el paquete mientras alguien está en la página de pago (30 minutos a lo mucho), ese pedido lleva el contenido nuevo al precio que vio.
- En Compras, «vendido» de un lote no suma lo que salió dentro de paquetes (`panel_purchase_performance` lee solo los renglones).
- Un corte que se cuenta por pieza y se guarda en kilos sin peso estándar se debe, y la confirmación del personal se niega.
- En el panel, cancelar la confirmación de precio pierde los cambios de esa ronda, como en el formulario de producto.
- La migración va antes que el código al desplegar: `active_products()` ya une `packages`.

## Contrato

- **Django** (`backend/inventory/models.py`): `Package(product, serves)`, `PackageItem(package, product|None, name, amount, unit, detail, is_extra, position)` con `title` y `amount_display`, `LandingPick(section, product, position)`. Son espejos `managed = False`.
- **Reglas** (`backend/inventory/packages.py`): `clean_lines(raw)`, `save_package(product, serves, lines)`, `contents(product)`, `parts_total(lines)`, `available_units(product)`, `picks(section)`, `sections_of(product)`, `save_picks(product, sections)`, `SECTION_LIMITS`. Nadie las repite en otro lado.
- **El formulario** manda los renglones en un solo campo, `lineas`, con JSON: `[{"product": 8, "amount": "1.5", "detail": "", "is_extra": false}, {"product": null, "name": "Chile güero", "amount": "1", "unit": "kg", "detail": "", "is_extra": true}]`, y las secciones en `portada` (repetido: `carousel`, `new`, `popular`).
- **Renglón de pedido** (`panel_orders.lines`, JSON): los de un paquete agregan `components: [{"product_id", "name", "amount", "unit", "detail", "is_extra"}]`, con la cantidad por paquete; los demás no llevan la llave.

## Dueño de cada archivo

| Parte | Quién | Archivos |
|---|---|---|
| Datos | data-architect | `supabase/migrations/20261222000001_paquetes_y_portada.sql`, `supabase/tests/paquetes_y_portada.sql` |
| Reglas y vista previa | orquestador | `backend/inventory/{models,packages,test_packages}.py`, `backend/inventory/migrations/0007*`, `preview_seed.py`, este documento |
| Panel | dashboard-builder | `backend/inventory/{forms,views,urls,views_packages}.py` y sus pruebas, `backend/templates/inventory/**`, `src/paquetes/**`, `src/entry/armar-paquete.tsx`, `vite.config.*`, `backend/assets/panel.css`, `backend/static/panel/panel.css`, `backend/static/vite/**` solo de la isla |
| Tienda | orquestador | `backend/ventas/**` |

## Tareas

| ID | Tarea | Ruta | Estado | Commit |
|---|---|---|---|---|
| P1 | Modelos y reglas de paquetes y portada | inline | hecho | 5868f7ae |
| P2 | Migración de Supabase: tablas, copia por pedido, inventario por corte, permisos y pgTAP | delegada | hecho | d1de51c2 |
| P3 | Panel: «Armar paquete», edición, lista y «Mostrar en la portada» | delegada | hecho | bd06062f |
| P4 | Tienda: ficha con contenido, tarjeta con personas, comanda con contenido | inline | hecho | 798b6c07 |
| P5 | Portada: carrusel, «Lo nuevo» y «Lo que se lleva la gente» | inline | hecho | 798b6c07 |
| P6 | Verificación independiente de P2 y recorrido completo en Brave | delegada e inline | hecho | d1de51c2, bd06062f |
| P7 | README, commits, etiqueta y push | inline | hecho | el que trae este documento; etiqueta `paquetes-administrador` |

## Bitácora

- **B1** (2026-12-22) Eduardo, con las diez imágenes de su hermana: «estas son las img de paquetes para que se tomen como ideas para la webcomerce y para que desde el administrador en la seccion de agregar productos tambien venga una de armar paquetes donde el administrador pueda armar paquetes y confirugrar todo esto desde el administrador y se vea en la webcomerce incluso / la seccion de lo nuevo o lo que lleva la gente en la landingpage / e inclsuo se puedan agregar al carousel de la landign / todo esto sin mover codigo desde el administrador !!»
- **B2** (2026-12-22) Eduardo: «aggg correlso tu solo» y «ojo trabaja como lo recomnedo el tutor en la revisison de la entrega de la m16».
- **B3** (2026-12-22) Abogado del diablo, una pasada. Cambió el plan: el paquete sin inventario propio, la copia por pedido, el faltante por corte, el cupo por sección y el texto libre solo para lo que no se cuenta. Queda para la dueña si la web cobra el paquete completo o el 50 %, y con cuánta anticipación se encarga.
- **B4** (2026-12-22) Los carteles cuadran con el catálogo, pero el ahorro es chico. Comprado por separado y con los precios del catálogo: Mini $950 (−$20), Uno $1,245 (−$20), Dos $1,905 (−$70), Tres $2,350 (−$70), Cuatro $3,520 (−$45) y Cinco $4,875 (−$30); en los dos últimos faltan el chile güero y el limón, que no tienen precio en el catálogo. Entre 0.6 % y 3.7 %: la tienda no presume ahorro.
- **B5** (2026-12-22) P1: 472 pruebas de `inventory` OK. Las pruebas se escribieron junto con el código, así que no hubo ROJO previo.
- **B6** (2026-12-22) P2 (data-architect): pgTAP `TOTAL: 1929 pruebas, 0 fallas`, reportado por el agente. Sus pruebas de disponibilidad se escribieron después del código.
- **B7** (2026-12-22) P3 (dashboard-builder) y lectura completa del código por el orquestador: sin bloqueantes.
- **B8** (2026-12-22) Visto en Brave y corregido con prueba en ROJO primero: todo paquete decía «Poco stock» (el cobro comparaba con su inventario, que siempre es 0); borrar un corte de un paquete decía «tiene pedidos registrados»; la ficha preguntaba «¿Cómo lo quieres?» con una sola opción y contaba «1 pieza»; los precios de miles iban sin coma; en el celular la comanda de un paquete se partía en una letra por renglón.
- **B9** (2026-12-22) Los dos archivos de la tienda se cambiaron a mano dentro del build: el nuevo pedía un `chatbot` que no está publicado aquí. Se apuntó al publicado y se comprobó que no quede ninguna referencia rota.
- **B10** (2026-12-22) Recorrido completo en Brave sin ventana: armar «Paquete Prueba» en el panel con la casilla del carrusel, verlo en la portada y en su ficha, y borrarlo; la portada volvió a como estaba. 0 px de sobra a 390, 768 y 1440, y sin errores en la consola.
- **B11** (2026-12-22) Verificador independiente de la migración (security-guardian): un bloqueante. Al cambiar un corte de pieza a kilo con un paquete que lo trae, la venta web no descontaba nada y debía el corte, y el mostrador no podía confirmar. Corregido con un disparador en `products` y el aviso en el formulario; sus tres pruebas, que fallaban, pasan. También: dos pedidos pagados a la vez con un corte en común podían trabarse (ya pasaba con cortes sueltos); `_lock_order_products` toma ahora `FOR NO KEY UPDATE`. La reversa se niega si hay paquetes o copias vendidas; ese rechazo se leyó, no se corrió con datos.
- **B12** (2026-12-22) Después de B11, corrido por el orquestador: pgTAP `TOTAL: 1935 pruebas, 0 fallas`; la carrera del verificador, con los dos pedidos escritos antes de apartar el inventario, ya paga los dos y anota el faltante al segundo. Con dos clientes sin pausa: 21,632 pedidos y ninguno trabado.
- **B13** (2026-12-22) El panel trataba al paquete como un producto con existencias: «Existencia 0» y «Cantidad mínima 0.000 kg» en su página, «Stock bajo» en Inicio, y se podía recibir y comprar. Ahora su página dice qué trae, para cuántos paquetes alcanza y cuánto cuesta por separado. Pruebas en ROJO primero (13 fallas y 2 errores). Django: 2,521 pruebas OK.
- **B14** (2026-12-22) GGA: siete grupos de archivos revisados, todos `STATUS: PASSED`. Cada commit se probó solo en una copia aparte: reglas 1,305 pruebas OK y panel 2,483 OK.
