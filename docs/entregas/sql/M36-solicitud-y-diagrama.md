# Tarea M75 · Requerimientos y diagrama de la base de datos

Eduardo Torres Aguilar · Módulo 36

La clase trabaja con una papelería. Yo lo hice con el negocio de mi proyecto, una carnicería que vende en su local y por internet. En el diagrama, debajo de cada entidad va el nombre de su tabla en la base de la tienda en línea.

## 1. Solicitud de requerimientos

La Carnicería El Señor de La Misericordia vende carne y complementos en San Luis Potosí. Necesita una base de datos que le diga qué vende, a quién le compra, quién preparó cada pedido y si el dinero de la caja está completo.

Las **entidades** van en negrita y sus *atributos* en cursiva.

- Es una sola tienda, así que no hay sucursales.
- Un **cliente** tiene *nombre*, *teléfono* y *fecha de alta*. Lo identifica su teléfono, porque dos personas se pueden llamar igual. También se puede comprar sin cuenta.
- Un **trabajador** es un cliente más y compra con esa misma cuenta. Además tiene *fecha de entrada* y *fecha de salida*.
- Un **producto** tiene *nombre*, *unidad* (kilo o pieza) y *precio*, y está en una **categoría**, que tiene *nombre*.
- Un **proveedor** tiene *nombre*. Cada **compra** trae un producto, con su *fecha*, *cantidad* y *costo total*. El mismo producto se le puede comprar a varios proveedores, y a veces no se anota a quién.
- Un **pedido** se llama por su *día* y su *folio*, que empieza en 1 cada día. Tiene *canal* (tienda, web o WhatsApp) y *estado*. Cada renglón de su **detalle** lleva un producto con *cantidad*, el *precio* de ese día y *descuento*.
- Un pedido se paga completo antes de prepararlo, con un solo **pago**: *método*, *monto* y *fecha*.
- La **preparación** dice qué trabajador tuvo el pedido, con *inicio* y *fin*. Puede pasar de uno a otro, pero nunca lo tienen dos a la vez.
- El programa de lealtad tiene **niveles**, con *nombre*, *gasto por semana* y *porcentaje*. Cada **movimiento de puntos** tiene *puntos* y *fecha*.
- El **corte de caja** va *desde* una hora *hasta* otra y empieza con un *fondo*. Su **conteo** dice cuánto se contó de cada *método*.

Los reportes que necesita: ventas por día, semana y mes; cuánto se le compra a cada proveedor; qué se vende más; en qué nivel va cada cliente esta semana, y si cada corte de caja cuadró.

## 2. Diagrama entidad-relación

![Diagrama entidad-relación de la carnicería](M36-diagrama.svg)

## 3. Cardinalidades

| Relación | Tipo | La regla del negocio |
|---|---|---|
| cliente y pedido | uno a muchos | Un cliente hace muchos. Un pedido puede no llevar cuenta. |
| cliente y trabajador | uno a uno | Quien trabaja en la tienda es una cuenta, no dos. |
| categoría y producto | uno a muchos | Cada producto está en una sola categoría. |
| pedido y producto | muchos a muchos | Los une `detalle_pedido`, con cantidad y precio. |
| producto y proveedor | muchos a muchos | Los une `compra`, con fecha y costo. |
| pedido y trabajador | muchos a muchos | Los une `preparacion`, con inicio y fin. |
| pedido y pago | uno a uno | Se paga completo, una vez. |
| cliente y movimiento de puntos | uno a muchos | Los puntos son de una sola cuenta. |
| pedido y movimiento de puntos | uno a uno | Un pedido da puntos una sola vez. |
| corte de caja y pago | uno a muchos | Cada pago entra a un solo corte de caja. |
| corte de caja y conteo | uno a muchos | Un renglón por forma de pago. |

## 4. Hasta la tercera forma normal

Si todo se apuntara en un solo renglón, se vería así:

| Pedido | Cliente | Teléfono | Productos | Categoría | Proveedor |
|---|---|---|---|---|---|
| 30 dic, 1 | Lucía Ramírez | 444 123 0001 | Arrachera 1.5 kg, Carbón 1 pz | Carnes rojas, Complementos | Rastro Municipal |

- **Primera forma: un solo dato en cada celda.** «Productos» trae dos. Cada producto pasa a su propio renglón en `detalle_pedido`.
- **Segunda forma: todo depende de la llave completa.** La llave del detalle son dos datos juntos: el pedido y su renglón. El cliente y el día dependen solo del pedido, que es la mitad de la llave, así que se van a `pedido`.
- **Tercera forma: nada depende de un dato que no es la llave.** El nombre y la categoría dependen del producto, el teléfono depende del cliente y el nombre del proveedor depende del proveedor. Cada uno pasa a su tabla y aquí queda solo su número.

Hay un dato que parece repetido y no lo es: el precio del detalle. Es el de ese día, y cambiar el del producto no debe cambiar lo que ya se vendió.

Y hay tres que no se guardan, porque se calculan: el total del pedido, el nivel del cliente y lo que debía haber en la caja. En la tienda, el total del pedido y lo que debía haber sí se guardan, cada uno en su momento, como una foto que ya no debe cambiar.

## 5. El modelo en SQL

[`M36-modelo-de-datos.sql`](M36-modelo-de-datos.sql) crea las catorce tablas con `GENERATED ALWAYS AS IDENTITY` (el `IDENTITY(1,1)` de SQL Server), `NOT NULL` y cada `CONSTRAINT` con su nombre. Después intenta romper ocho reglas, y la base detiene las ocho.

## 6. En la tienda

Al comparar el diagrama con la base real encontré una falla. Cada compra llevaba escrito el nombre del proveedor, que no depende de la compra: la tercera forma normal estaba rota. El mismo proveedor se podía escribir de tres maneras, corregirlo pedía tocar todas sus compras y no se podía sumar por proveedor.

Ahora los proveedores tienen su tabla y la compra solo dice cuál fue. Con eso el panel pregunta el proveedor cuando llega mercancía, sugiere los que ya conoce, dice a quién se le compra y cuánto, y corrige un nombre una sola vez para todas sus compras.
