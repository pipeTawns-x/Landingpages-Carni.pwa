-- Tarea M75 - Eduardo Torres Aguilar
-- Módulo 36, diseño de una base de datos: del requerimiento al modelo
--
-- Es la base de la carnicería, ya normalizada hasta la tercera forma normal: catorce tablas con su
-- llave, sus relaciones y sus reglas. La solicitud del negocio y el diagrama van en el PDF. Aquí
-- está el modelo, corriendo en PostgreSQL 17 dentro del esquema practica, con unos renglones
-- inventados para probar que cada regla se cumple.
--
--   SQL Server                          PostgreSQL
--   INT IDENTITY(1,1)                   integer GENERATED ALWAYS AS IDENTITY
--   BIT                                 boolean
--   DATETIMEOFFSET, SYSDATETIMEOFFSET() timestamptz, now()
--   VARCHAR(n), DECIMAL(10, 2), DATE    igual
--   CONSTRAINT … PRIMARY KEY, FOREIGN KEY, UNIQUE, CHECK: igual
--
-- Como ejemplo, dos de las tablas en SQL Server; las demás cambian en lo mismo:
--    CREATE TABLE Proveedor (
--        IdProveedor INT IDENTITY(1,1) NOT NULL,
--        Nombre VARCHAR(120) NOT NULL,
--        CONSTRAINT PK_Proveedor PRIMARY KEY (IdProveedor),
--        CONSTRAINT UQ_Proveedor_Nombre UNIQUE (Nombre));
--    CREATE TABLE Compra (
--        IdCompra INT IDENTITY(1,1) NOT NULL,
--        IdProducto INT NOT NULL,
--        IdProveedor INT NULL,
--        Fecha DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET(),
--        Cantidad DECIMAL(10, 3) NOT NULL,
--        CostoTotal DECIMAL(12, 2) NOT NULL,
--        CONSTRAINT PK_Compra PRIMARY KEY (IdCompra),
--        CONSTRAINT FK_Compra_Producto FOREIGN KEY (IdProducto) REFERENCES Producto (IdProducto),
--        CONSTRAINT FK_Compra_Proveedor FOREIGN KEY (IdProveedor) REFERENCES Proveedor (IdProveedor),
--        CONSTRAINT CHK_Compra_Cantidad CHECK (Cantidad > 0));

CREATE SCHEMA IF NOT EXISTS practica;
-- Para poder correr el archivo otra vez desde el principio.
DROP TABLE IF EXISTS practica.conteo, practica.pago, practica.corte_de_caja, practica.movimiento_puntos,
    practica.nivel, practica.preparacion, practica.detalle_pedido, practica.pedido, practica.compra,
    practica.producto, practica.categoria, practica.proveedor, practica.trabajador, practica.cliente;


-- 1. Quién compra y quién trabaja -------------------------------------------------------------

-- El teléfono identifica al cliente: el nombre se puede repetir, el teléfono no.
CREATE TABLE practica.cliente (
    id_cliente integer      GENERATED ALWAYS AS IDENTITY,
    nombre     varchar(80)  NOT NULL,
    telefono   varchar(10)  NOT NULL,
    alta       timestamptz  NOT NULL DEFAULT now(),
    CONSTRAINT pk_cliente PRIMARY KEY (id_cliente),
    CONSTRAINT uq_cliente_telefono UNIQUE (telefono),
    CONSTRAINT chk_cliente_telefono CHECK (telefono ~ '^[0-9]{10}$')
);

-- Uno a uno: quien trabaja en la tienda también es cliente y compra con esa misma cuenta.
CREATE TABLE practica.trabajador (
    id_trabajador integer GENERATED ALWAYS AS IDENTITY,
    id_cliente    integer NOT NULL,
    entrada       date    NOT NULL,
    salida        date,
    CONSTRAINT pk_trabajador PRIMARY KEY (id_trabajador),
    CONSTRAINT fk_trabajador_cliente FOREIGN KEY (id_cliente) REFERENCES practica.cliente (id_cliente),
    CONSTRAINT uq_trabajador_cliente UNIQUE (id_cliente),
    CONSTRAINT chk_trabajador_fechas CHECK (salida >= entrada)
);


-- 2. Qué se vende y a quién se le compra -------------------------------------------------------

CREATE TABLE practica.categoria (
    id_categoria integer     GENERATED ALWAYS AS IDENTITY,
    nombre       varchar(60) NOT NULL,
    CONSTRAINT pk_categoria PRIMARY KEY (id_categoria),
    CONSTRAINT uq_categoria_nombre UNIQUE (nombre)
);

CREATE TABLE practica.producto (
    id_producto  integer        GENERATED ALWAYS AS IDENTITY,
    id_categoria integer        NOT NULL,
    nombre       varchar(120)   NOT NULL,
    unidad       varchar(5)     NOT NULL,
    precio       numeric(10, 2) NOT NULL,
    CONSTRAINT pk_producto PRIMARY KEY (id_producto),
    CONSTRAINT fk_producto_categoria FOREIGN KEY (id_categoria) REFERENCES practica.categoria (id_categoria),
    CONSTRAINT uq_producto_nombre UNIQUE (nombre),
    CONSTRAINT chk_producto_unidad CHECK (unidad IN ('kilo', 'pieza')),
    CONSTRAINT chk_producto_precio CHECK (precio > 0)
);

CREATE TABLE practica.proveedor (
    id_proveedor integer      GENERATED ALWAYS AS IDENTITY,
    nombre       varchar(120) NOT NULL,
    CONSTRAINT pk_proveedor PRIMARY KEY (id_proveedor),
    CONSTRAINT uq_proveedor_nombre UNIQUE (nombre)
);

-- Un producto se le puede comprar a varios proveedores y cada proveedor trae varios productos: es
-- muchos a muchos, y la compra es la tabla de en medio, con su fecha y su costo.
CREATE TABLE practica.compra (
    id_compra    integer        GENERATED ALWAYS AS IDENTITY,
    id_producto  integer        NOT NULL,
    id_proveedor integer,
    fecha        timestamptz    NOT NULL DEFAULT now(),
    cantidad     numeric(10, 3) NOT NULL,
    costo_total  numeric(12, 2) NOT NULL,
    CONSTRAINT pk_compra PRIMARY KEY (id_compra),
    CONSTRAINT fk_compra_producto FOREIGN KEY (id_producto) REFERENCES practica.producto (id_producto),
    CONSTRAINT fk_compra_proveedor FOREIGN KEY (id_proveedor) REFERENCES practica.proveedor (id_proveedor),
    CONSTRAINT chk_compra_cantidad CHECK (cantidad > 0),
    CONSTRAINT chk_compra_costo CHECK (costo_total >= 0)
);


-- 3. El pedido y sus renglones -----------------------------------------------------------------

-- El folio empieza en 1 cada día, así que el pedido se llama por su día y su folio.
-- Se puede comprar sin cuenta: entonces no lleva cliente.
CREATE TABLE practica.pedido (
    id_pedido  integer     GENERATED ALWAYS AS IDENTITY,
    id_cliente integer,
    dia        date        NOT NULL DEFAULT current_date,
    folio      integer     NOT NULL,
    canal      varchar(10) NOT NULL,
    estado     varchar(12) NOT NULL DEFAULT 'pagado',
    CONSTRAINT pk_pedido PRIMARY KEY (id_pedido),
    CONSTRAINT fk_pedido_cliente FOREIGN KEY (id_cliente) REFERENCES practica.cliente (id_cliente),
    CONSTRAINT uq_pedido_dia_folio UNIQUE (dia, folio),
    CONSTRAINT chk_pedido_folio CHECK (folio > 0),
    CONSTRAINT chk_pedido_canal CHECK (canal IN ('tienda', 'web', 'whatsapp')),
    CONSTRAINT chk_pedido_estado CHECK (estado IN ('pagado', 'preparando', 'listo', 'entregado', 'cancelado'))
);

-- Muchos a muchos entre pedido y producto. El precio se copia a propósito: es el de ese día, y
-- cambiar el del producto no debe cambiar lo que ya se vendió.
CREATE TABLE practica.detalle_pedido (
    id_pedido   integer        NOT NULL,
    renglon     integer        NOT NULL,
    id_producto integer        NOT NULL,
    cantidad    numeric(10, 3) NOT NULL,
    precio      numeric(10, 2) NOT NULL,
    descuento   numeric(10, 2) NOT NULL DEFAULT 0,
    CONSTRAINT pk_detalle_pedido PRIMARY KEY (id_pedido, renglon),
    CONSTRAINT fk_detalle_pedido FOREIGN KEY (id_pedido) REFERENCES practica.pedido (id_pedido) ON DELETE CASCADE,
    CONSTRAINT fk_detalle_producto FOREIGN KEY (id_producto) REFERENCES practica.producto (id_producto),
    CONSTRAINT chk_detalle_cantidad CHECK (cantidad > 0),
    CONSTRAINT chk_detalle_precio CHECK (precio >= 0),
    CONSTRAINT chk_detalle_descuento CHECK (descuento BETWEEN 0 AND round(cantidad * precio, 2))
);

-- Muchos a muchos entre pedido y trabajador, con fechas: un pedido puede pasar de una persona a
-- otra, pero nunca lo tienen dos a la vez.
CREATE TABLE practica.preparacion (
    id_preparacion integer     GENERATED ALWAYS AS IDENTITY,
    id_pedido      integer     NOT NULL,
    id_trabajador  integer     NOT NULL,
    inicio         timestamptz NOT NULL DEFAULT now(),
    fin            timestamptz,
    CONSTRAINT pk_preparacion PRIMARY KEY (id_preparacion),
    CONSTRAINT fk_preparacion_pedido FOREIGN KEY (id_pedido) REFERENCES practica.pedido (id_pedido),
    CONSTRAINT fk_preparacion_trabajador FOREIGN KEY (id_trabajador) REFERENCES practica.trabajador (id_trabajador),
    CONSTRAINT chk_preparacion_fechas CHECK (fin >= inicio)
);
CREATE UNIQUE INDEX uq_preparacion_abierta ON practica.preparacion (id_pedido) WHERE fin IS NULL;


-- 4. La lealtad --------------------------------------------------------------------------------

-- El nivel de un cliente no se guarda: sale de lo que gastó en la semana. Guardarlo repetiría un
-- dato que depende de otros y se quedaría viejo.
CREATE TABLE practica.nivel (
    id_nivel      integer        GENERATED ALWAYS AS IDENTITY,
    nombre        varchar(40)    NOT NULL,
    gasto_semanal numeric(10, 2) NOT NULL,
    porcentaje    numeric(5, 2)  NOT NULL,
    CONSTRAINT pk_nivel PRIMARY KEY (id_nivel),
    CONSTRAINT uq_nivel_nombre UNIQUE (nombre),
    CONSTRAINT uq_nivel_gasto UNIQUE (gasto_semanal),
    CONSTRAINT chk_nivel_porcentaje CHECK (porcentaje BETWEEN 0 AND 100)
);

CREATE TABLE practica.movimiento_puntos (
    id_movimiento integer     GENERATED ALWAYS AS IDENTITY,
    id_cliente    integer     NOT NULL,
    id_pedido     integer,
    puntos        integer     NOT NULL,
    fecha         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT pk_movimiento_puntos PRIMARY KEY (id_movimiento),
    CONSTRAINT fk_puntos_cliente FOREIGN KEY (id_cliente) REFERENCES practica.cliente (id_cliente),
    CONSTRAINT fk_puntos_pedido FOREIGN KEY (id_pedido) REFERENCES practica.pedido (id_pedido),
    CONSTRAINT uq_puntos_pedido UNIQUE (id_pedido),
    CONSTRAINT chk_puntos CHECK (puntos <> 0)
);


-- 5. El dinero ---------------------------------------------------------------------------------

CREATE TABLE practica.corte_de_caja (
    id_corte integer        GENERATED ALWAYS AS IDENTITY,
    desde    timestamptz    NOT NULL,
    hasta    timestamptz    NOT NULL,
    fondo    numeric(10, 2) NOT NULL DEFAULT 0,
    CONSTRAINT pk_corte_de_caja PRIMARY KEY (id_corte),
    CONSTRAINT uq_corte_desde UNIQUE (desde),
    CONSTRAINT chk_corte_fechas CHECK (hasta > desde),
    CONSTRAINT chk_corte_fondo CHECK (fondo >= 0)
);

-- Uno a uno con el pedido: se paga completo antes de prepararlo. Cada pago entra a un solo corte de
-- caja, y mientras no se cierre la caja todavía no tiene.
CREATE TABLE practica.pago (
    id_pago   integer        GENERATED ALWAYS AS IDENTITY,
    id_pedido integer        NOT NULL,
    id_corte  integer,
    metodo    varchar(15)    NOT NULL,
    monto     numeric(10, 2) NOT NULL,
    fecha     timestamptz    NOT NULL DEFAULT now(),
    CONSTRAINT pk_pago PRIMARY KEY (id_pago),
    CONSTRAINT fk_pago_pedido FOREIGN KEY (id_pedido) REFERENCES practica.pedido (id_pedido),
    CONSTRAINT fk_pago_corte FOREIGN KEY (id_corte) REFERENCES practica.corte_de_caja (id_corte),
    CONSTRAINT uq_pago_pedido UNIQUE (id_pedido),
    CONSTRAINT chk_pago_metodo CHECK (metodo IN ('efectivo', 'terminal', 'transferencia', 'en línea')),
    CONSTRAINT chk_pago_monto CHECK (monto > 0)
);

-- Lo que se contó de cada forma de pago. Lo que debía haber no se guarda: es la suma de sus pagos.
CREATE TABLE practica.conteo (
    id_corte integer        NOT NULL,
    metodo   varchar(15)    NOT NULL,
    contado  numeric(12, 2) NOT NULL,
    CONSTRAINT pk_conteo PRIMARY KEY (id_corte, metodo),
    CONSTRAINT fk_conteo_corte FOREIGN KEY (id_corte) REFERENCES practica.corte_de_caja (id_corte),
    CONSTRAINT chk_conteo_metodo CHECK (metodo IN ('efectivo', 'terminal', 'transferencia')),
    CONSTRAINT chk_conteo_contado CHECK (contado >= 0)
);

SELECT t.table_name                                                   AS tabla,
       count(*) FILTER (WHERE c.constraint_type = 'PRIMARY KEY')      AS llave,
       count(*) FILTER (WHERE c.constraint_type = 'FOREIGN KEY')      AS relaciones,
       count(*) FILTER (WHERE c.constraint_type = 'UNIQUE')           AS unicos,
       count(*) FILTER (WHERE c.constraint_name LIKE 'chk\_%')        AS reglas
FROM information_schema.tables AS t
INNER JOIN information_schema.table_constraints AS c USING (table_schema, table_name)
WHERE t.table_schema = 'practica' AND c.constraint_name ~ '^(pk|fk|uq|chk)_'
GROUP BY t.table_name
ORDER BY relaciones DESC, tabla;
-- Filas: 14


-- 6. Un día de la tienda, para probarlo ---------------------------------------------------------
INSERT INTO practica.cliente (nombre, telefono) VALUES
    ('Lucía Ramírez', '4441230001'), ('Andrés Molina', '4441230002'), ('Luis Mora', '4441230003');
INSERT INTO practica.trabajador (id_cliente, entrada)
SELECT id_cliente, DATE '2026-06-13' FROM practica.cliente WHERE telefono = '4441230003';
INSERT INTO practica.categoria (nombre) VALUES ('Carnes rojas'), ('Pollo'), ('Complementos');
INSERT INTO practica.producto (id_categoria, nombre, unidad, precio)
SELECT c.id_categoria, p.nombre, p.unidad, p.precio
FROM (VALUES ('Carnes rojas', 'Arrachera', 'kilo', 289.00), ('Pollo', 'Pechuga', 'kilo', 139.00),
             ('Complementos', 'Carbón de mezquite', 'pieza', 85.00)) AS p (categoria, nombre, unidad, precio)
INNER JOIN practica.categoria AS c ON c.nombre = p.categoria;
INSERT INTO practica.proveedor (nombre) VALUES ('Rastro Municipal'), ('Carnes del Bajío');
INSERT INTO practica.compra (id_producto, id_proveedor, cantidad, costo_total)
SELECT p.id_producto, v.id_proveedor, c.cantidad, c.costo
FROM (VALUES ('Arrachera', 'Rastro Municipal', 20, 3600.00), ('Arrachera', 'Carnes del Bajío', 10, 1750.00),
             ('Pechuga', 'Carnes del Bajío', 15, 1200.00), ('Carbón de mezquite', NULL, 30, 1500.00))
     AS c (producto, proveedor, cantidad, costo)
INNER JOIN practica.producto AS p ON p.nombre = c.producto
LEFT JOIN practica.proveedor AS v ON v.nombre = c.proveedor;
INSERT INTO practica.nivel (nombre, gasto_semanal, porcentaje) VALUES
    ('Nivel 1', 0, 1), ('Nivel 2', 5000, 2), ('Nivel 3', 10000, 3);
INSERT INTO practica.pedido (id_cliente, folio, canal, estado)
SELECT c.id_cliente, p.folio, p.canal, p.estado
FROM (VALUES ('4441230001', 1, 'web', 'entregado'), ('4441230002', 2, 'whatsapp', 'listo'),
             (NULL, 3, 'tienda', 'entregado')) AS p (telefono, folio, canal, estado)
LEFT JOIN practica.cliente AS c ON c.telefono = p.telefono;
INSERT INTO practica.detalle_pedido (id_pedido, renglon, id_producto, cantidad, precio)
SELECT o.id_pedido, d.renglon, p.id_producto, d.cantidad, p.precio
FROM (VALUES (1, 1, 'Arrachera', 1.5), (1, 2, 'Carbón de mezquite', 1), (2, 1, 'Pechuga', 2),
             (2, 2, 'Arrachera', 0.75), (3, 1, 'Arrachera', 1)) AS d (folio, renglon, producto, cantidad)
INNER JOIN practica.pedido AS o ON o.folio = d.folio
INNER JOIN practica.producto AS p ON p.nombre = d.producto;
INSERT INTO practica.preparacion (id_pedido, id_trabajador, inicio, fin)
SELECT o.id_pedido, t.id_trabajador, now() - interval '40 minutes', now() - interval '25 minutes'
FROM practica.pedido AS o CROSS JOIN practica.trabajador AS t WHERE o.folio IN (1, 2);
INSERT INTO practica.pago (id_pedido, metodo, monto)
SELECT o.id_pedido, CASE o.canal WHEN 'web' THEN 'en línea' WHEN 'whatsapp' THEN 'transferencia' ELSE 'efectivo' END,
       sum(round(d.cantidad * d.precio, 2) - d.descuento)
FROM practica.pedido AS o INNER JOIN practica.detalle_pedido AS d USING (id_pedido) GROUP BY o.id_pedido;

-- Cinco tablas para contestar una pregunta: qué llevó cada quién y qué pagó. Nada está repetido.
SELECT o.folio,
       coalesce(c.nombre, 'Venta sin cuenta')                                        AS cliente,
       string_agg(p.nombre || ' × ' || trim_scale(d.cantidad), ', ' ORDER BY d.renglon) AS llevo,
       g.metodo,
       g.monto
FROM practica.pedido AS o
INNER JOIN practica.detalle_pedido AS d ON d.id_pedido = o.id_pedido
INNER JOIN practica.producto AS p ON p.id_producto = d.id_producto
INNER JOIN practica.pago AS g ON g.id_pedido = o.id_pedido
LEFT JOIN practica.cliente AS c ON c.id_cliente = o.id_cliente
GROUP BY o.id_pedido, c.nombre, g.metodo, g.monto
ORDER BY o.folio;
-- Filas: 3


-- 7. Cada regla se prueba rompiéndola -----------------------------------------------------------
-- La función intenta una orden y contesta qué regla la detuvo.
CREATE FUNCTION pg_temp.quien_la_detiene(p_orden text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v_regla   text;
    v_columna text;
BEGIN
    EXECUTE p_orden;
    RETURN 'PASÓ';
EXCEPTION WHEN OTHERS THEN
    GET STACKED DIAGNOSTICS v_regla = CONSTRAINT_NAME, v_columna = COLUMN_NAME;
    RETURN coalesce(nullif(v_regla, ''), 'NOT NULL en ' || nullif(v_columna, ''), SQLERRM);
END
$$;

SELECT intento, pg_temp.quien_la_detiene(orden) AS la_detiene
FROM (VALUES
    ('Un cliente sin nombre',                    'INSERT INTO practica.cliente (telefono) VALUES (''4449990000'')'),
    ('Dos clientes con el mismo teléfono',       'INSERT INTO practica.cliente (nombre, telefono) VALUES (''Otra Lucía'', ''4441230001'')'),
    ('Un producto con precio negativo',          'INSERT INTO practica.producto (id_categoria, nombre, unidad, precio) VALUES (1, ''Regalado'', ''kilo'', -1)'),
    ('Un producto de una categoría que no hay',  'INSERT INTO practica.producto (id_categoria, nombre, unidad, precio) VALUES (99, ''Perdido'', ''kilo'', 10)'),
    ('Borrar un proveedor con compras',          'DELETE FROM practica.proveedor WHERE nombre = ''Rastro Municipal'''),
    ('Dos pedidos con el folio 1 el mismo día',  'INSERT INTO practica.pedido (folio, canal) VALUES (1, ''tienda'')'),
    ('Pagar dos veces el mismo pedido',          'INSERT INTO practica.pago (id_pedido, metodo, monto) VALUES (1, ''efectivo'', 10)'),
    ('Escribir a mano el número del proveedor',  'INSERT INTO practica.proveedor (id_proveedor, nombre) VALUES (50, ''A mano'')')
) AS p (intento, orden);
-- Filas: 8


-- En la tienda: aquí sí estaba rota la tercera forma normal. Cada compra llevaba escrito el nombre
-- del proveedor, que no depende de la compra. Ahora los proveedores tienen su tabla, public.suppliers,
-- y la compra solo dice cuál fue. Por eso el panel ya contesta a quién se le compra y cuánto.
SELECT s.name                    AS proveedor,
       count(l.id)               AS compras,
       sum(l.total_cost)         AS pagado,
       max(l.created_at)::date   AS ultima
FROM public.suppliers AS s
INNER JOIN public.purchase_lots AS l ON l.supplier_id = s.id
GROUP BY s.id
ORDER BY pagado DESC;
-- Filas: 3
