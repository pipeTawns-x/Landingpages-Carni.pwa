# Bloque de SQL M28 a M36 · Carni-mvp

Objetivo: construir el corte de caja piso por piso con SQL, y cerrar tres huecos reales de la tienda: filtrar por precio, buscar sin acentos y respaldar la base. Las prácticas M29 a M36 salen de aquí, una etiqueta cada una. La M28 es instalar programas y no se entrega.
Por qué: Eduardo, 2026-12-30: «no ahora pasate a sql el sieguente bloque e igual trabaj implementando las practicas a nuestro proyecto Carni». El corte ya estaba aprobado desde el 2026-12-15 («el corte de caja entra y es solo de la administración», #3896 y #3898) y seguía sin construirse. Consignas completas: Engram #4379 (no volver a leer el curso).
Base: `practicas-ebac` 36b4fae6, HEAD suelto en `.claude/worktrees/rama-practicas-ebac`. Pruebas de Django: `docker compose -p carni-final run --rm -T pruebas python manage.py test <etiquetas> --parallel 2`. Base de datos: Postgres 17.6, la misma imagen de Supabase, en un contenedor propio (`carni-sql`); la suya no se toca.

## El recorrido que une todo

1. Ana busca «carbon» sin acento y sí lo encuentra (M34); luego pide lo que cuesta de $20 a $100, del más barato al más caro (M29).
2. Luis cobra en el mostrador todo el día: efectivo, terminal y transferencias.
3. En la noche la dueña abre «Corte de caja»: la tienda ya sumó lo que entró desde el último corte (M31), por forma de pago (M32), y lo compara con los martes anteriores (M33).
4. Cuenta el dinero, escribe cuánto hay y el sistema dice si cuadra, falta o sobra. El corte queda guardado y no se puede repetir (M30).
5. La contadora entra con un usuario que solo lee ventas y se lleva el mes en un archivo para Excel. Esa noche la base se respalda, y el respaldo se prueba restaurándolo (M35).
6. Todo eso sale de un solo diseño: la solicitud de requerimientos y el diagrama de la base (M36).

## Reglas de este bloque

- Los ejercicios se resuelven sobre la base de Carni, no sobre AdventureWorks. Cada respuesta dice qué tabla del enunciado sustituye. El profe lo respalda: las uniones son estándar en SQL Server, Postgres y Oracle (31.2), y la tecnología se elige según el cliente (36.1).
- Cada entrega lleva su ejercicio completo y una mejora que se usa en la tienda. Nada paralelo.
- El corte es solo de la administración. No es una vista nueva del menú: se abre desde «Nueva venta».
- Un corte abarca todo lo cobrado desde el corte anterior: ninguna venta se cuenta dos veces ni se pierde. No se edita ni se borra.
- Lo que se cobra en línea (Stripe) no pasa por la caja y sale aparte.
- El código no menciona el curso. Los datos de los archivos son inventados.
- Ninguna migración se aplica a una base real desde aquí.

## Tareas

- [x] T0 Base de práctica: Postgres 17.6 con las migraciones y los cinco años de ventas de ejemplo.
- [x] T1 M29. Precio de–a y orden en el catálogo y en la API. Etiqueta `ebac-m29`.
- [x] T2 M30. Tablas del corte y formulario para cerrarlo. Etiqueta `ebac-m30`.
- [x] T3 M31. Las ventas que entran en el corte y las que no pasan por la caja. Etiqueta `ebac-m31`.
- [x] T4 M32. Totales por forma de pago y por persona, con su lugar y su parte. Por corte de carne ya existía «Ventas por corte». Etiqueta `ebac-m32`.
- [x] T5 M33. Comparación con cortes anteriores e historial. Etiqueta `ebac-m33`.
- [x] T6 M34. Búsqueda sin acentos: función en la base, usada por la lupa, el catálogo, la API, la caja y el inventario. Etiqueta `ebac-m34`.
- [x] T7 M35. Respaldo que se prueba solo, usuario de solo lectura para la contadora y archivo para Excel. Etiqueta `ebac-m35`.
- [x] T8 M36. Solicitud de requerimientos y diagrama entidad-relación. Etiqueta `ebac-m36`.
- [x] T9 Suite completa, archivos de entrega, mensajes cortos y la tienda a la vista. Se envía cuando él lo diga.

## Registro

- L1 (2026-12-30 05:00) Eduardo: «no ahora pasate a sql el sieguente bloque e igual trabaj implementando las practicas a nuestro po++ proyectro Carni.» Leídas las nueve prácticas y 40 clases en texto. Ocho se entregan, tres intentos cada una.
- L2 (05:20) El plan del corte se le contó a Eduardo en el chat antes de construirlo, como se le había prometido el 2026-12-24. Mientras puede corregirlo van primero M29 y M34.
- L3 (05:30) T0: contenedor `carni-sql` (127.0.0.1:55432), base `tienda`: 5,922 pedidos, 10,937 renglones, 462 cuentas, 144 compras. Todo inventado.
- L4 (05:45) T1: `ventas/filtros.py`. Se compara el precio de hoy, con descuento, en centavos enteros para el cursor. 22 pruebas nuevas de Django y 5 de Jest.
- L5 (05:55) T6: `clean_text` en la base (migración 20261230000001) e `inventory/search.py`. Al publicar, la migración va antes que este código. El asistente ya quitaba los acentos por su cuenta.
- L6 (05:55) T2: `ventas/corte.py`, tres tablas propias de Django (migración `ventas/0006`), página `/panel/ventas/corte/` desde «Nueva venta». Se llama «Corte de caja» completo: «corte» a secas se confunde con un corte de carne. Probado también contra PostgreSQL 17 con 5,922 pedidos: abrir el corte tarda 4 ms. La tienda de ejemplo nace con seis semanas de cortes.
- L7 (06:05) T3: lo cancelado después de su corte entra al siguiente restando (`UNION ALL`), lo pagado en línea va aparte y cada venta de la lista abre su pedido. La consulta a mano y el código dan lo mismo en PostgreSQL: 10 movimientos, $3,789.75.
- L8 (06:15) T4: `by_way` y `by_person` en `ventas/corte.py`. El nombre sale de Ajustes → Equipo o del que preparó pedidos; quien no está es «Administración».
- L9 (06:25) T5: `history` y `usual_of` en `ventas/corte.py`; el archivo SQL y el código dan los mismos 14 cortes de caja en PostgreSQL. Las tablas del ejercicio quedan en el esquema `practica` de una base desechable.
- L10 (06:40) T7: `respaldo.sh` copia, restaura aparte y compara (72 tablas, 44,151 renglones iguales en 4 s); su prueba, 11 bien. El usuario `respaldo` solo lee (pgTAP 2,074 en verde). Al quitarle a todos el permiso de `update_order_status`, a Django se le dio por nombre: lo pedía una prueba. Hoja para Excel en `ventas/hoja.py`. Paperclip corrió en un servidor desechable: la única base que se borró y restauró fue esa.
- L11 (06:45) T8: al comparar el modelo con la base real, `purchase_lots.supplier` era texto suelto (tercera forma normal rota) y el panel no preguntaba el proveedor, que Eduardo pidió el 2026-11-24 («con costo/kg, proveedor y fecha»). Tabla `suppliers`, campo en las dos entradas, «A quién le compras», historial por proveedor y corrección de nombres. La mudanza se probó con las 144 compras de práctica: ida, regreso e ida dan la misma huella. pgTAP 2,113 en verde.
- L12 (07:05) T9: Django completo 3,454 bien (887 + 1,556 + 1,011), base 2,113, respaldo 11 y guion del acceso 19, sin fallas. Los tres PDF (M30, M32, M36) salen de la salida real de `psql`; los otros archivos son el `.sql` de cada tarea y `Paperclip.backup`. El diagrama de arquitectura ya enseña el respaldo.
- L13 (07:10) T9: React 800 bien. La tienda del puerto 8000 ya corre este bloque con los datos que tenía (copia previa hecha); recorrida en 1280 y 390 px, sin nada cortado ni errores. gitleaks: 10 commits sin llaves. Falta que Eduardo la vea y diga «envía»; las etiquetas `ebac-m29` a `ebac-m36` suben en ese momento. Pendiente suyo: la M35 pide un `.bak` de SQL Server y el nuestro es un respaldo de PostgreSQL.
- L14 (13:00) Eduardo, sobre bajar SQL Server para el `.bak` de la M35: «no tienes nada que descargar». La M35 va con el respaldo de PostgreSQL y su mensaje ya dice por qué no es un `.bak`.
- L15 (15:00) Eduardo, sobre la M35: «Tú como desarrollador, o sea, yo como desarrollador, tengo que tener mis procesos de ¿sabes qué? Vamos a hacer un respaldo de la base de datos, no sé, todos los días al final de la jornada laboral» y «vamos a hacer el respaldo de seguridad. De nuestra base de datos en Supabase. Después la vamos a borrar y después la tienes que restaurar». Simulacro en una copia con datos inventados: respaldar y comprobar 4.2 s, borrar 0.3 s, restaurar y comparar 2.9 s; 73 tablas y 44,154 renglones iguales. Su Supabase real no se tocó: falta que elija copia u original.
- L16 (2026-12-31, 11:10 a 20:25) Eduardo: «corre el code review y una revision de como trabajaron agentes […] una vez que se corra esto pues ahora si envia las practicas ya sabes como !!». La revisión frenó las ocho: el README tenía el título roto, la M30 y la M32 llevaban tablas dibujadas donde se piden capturas, y la versión de SQL Server de la M32 no filtraba el último mes. Se corrigieron, alguien que no las hizo las abrió con el enunciado al lado, y las etiquetas `ebac-m29` a `ebac-m36` subieron con un commit de correcciones encima.
- L17 (2027-01-01, 23:40 a 23:46) Enviadas M29 a M36 en el LMS, cada una con su mensaje de un párrafo y sus archivos. Las ocho dicen que llegaron al tutor, leído después de recargar la página, en el primero de tres intentos. Falta la calificación.
