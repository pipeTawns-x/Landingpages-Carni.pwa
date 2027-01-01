-- Tarea M8 - Eduardo Torres Aguilar
-- Módulo 30, creación y manipulación de tablas
--
-- La clase usa SQL Server. Aquí los mismos ocho puntos corren sobre la base de mi proyecto, la
-- tienda en línea de una carnicería, que es PostgreSQL 17. Arriba de cada uno va, comentada, la
-- versión para SQL Server. Todo pasa en un esquema aparte, practica, para no tocar las tablas de
-- la tienda. Las clientas y los pedidos son inventados.
--
--   SQL Server                         PostgreSQL
--   DATETIME                           timestamp(3)
--   VARCHAR(n), DATE, DECIMAL(10, 2)   igual
--   EXEC sp_rename 'Ventas', 'Ordenes' ALTER TABLE … RENAME TO …
--   ALTER TABLE … ADD Columna tipo     ALTER TABLE … ADD COLUMN …

CREATE SCHEMA IF NOT EXISTS practica;
-- Para poder correr el archivo otra vez desde el principio.
DROP TABLE IF EXISTS practica."Ventas", practica."Ordenes", practica."Prueba";


-- 1. Crear la tabla Ventas.
--    CREATE TABLE Ventas (
--        NumeroOrden INT NOT NULL PRIMARY KEY, FechaOrden DATETIME NOT NULL, FechaEntrega DATE,
--        Estatus VARCHAR(12) NOT NULL
--            CHECK (Estatus IN ('Pendiente', 'Cancelada', 'En Proceso', 'Completada')),
--        NombreCliente VARCHAR(80) NOT NULL, DomicilioEntrega VARCHAR(150),
--        CompraOnline CHAR(1) NOT NULL CHECK (CompraOnline IN ('S', 'N')),
--        MetodoPago VARCHAR(20) NOT NULL
--            CHECK (MetodoPago IN ('Tarjeta de Crédito', 'Tarjeta de Débito', 'Efectivo')),
--        Subtotal DECIMAL(10, 2) NOT NULL CHECK (Subtotal >= 0), Observaciones VARCHAR(200));
CREATE TABLE practica."Ventas" (
    "NumeroOrden"      integer        NOT NULL PRIMARY KEY,
    "FechaOrden"       timestamp(3)   NOT NULL,
    "FechaEntrega"     date,
    "Estatus"          varchar(12)    NOT NULL
        CHECK ("Estatus" IN ('Pendiente', 'Cancelada', 'En Proceso', 'Completada')),
    "NombreCliente"    varchar(80)    NOT NULL,
    "DomicilioEntrega" varchar(150),
    "CompraOnline"     char(1)        NOT NULL CHECK ("CompraOnline" IN ('S', 'N')),
    "MetodoPago"       varchar(20)    NOT NULL
        CHECK ("MetodoPago" IN ('Tarjeta de Crédito', 'Tarjeta de Débito', 'Efectivo')),
    "Subtotal"         numeric(10, 2) NOT NULL CHECK ("Subtotal" >= 0),
    "Observaciones"    varchar(200)
);

SELECT column_name, data_type, character_maximum_length AS largo, is_nullable AS acepta_nulo
FROM information_schema.columns
WHERE table_schema = 'practica' AND table_name = 'Ventas'
ORDER BY ordinal_position;


-- 2. Insertar al menos cinco registros. La sentencia es la misma en SQL Server.
INSERT INTO practica."Ventas" VALUES
    (12345, '2022-08-05 18:58:46.867', '2022-08-15', 'Completada', 'Rocío Salazar',
     'Av. Himalaya 210, San Luis Potosí', 'S', 'Tarjeta de Crédito', 20565.62, 'Pedido para una boda'),
    (12346, '2026-12-20 10:15:00.000', '2026-12-20', 'Completada', 'Andrés Molina',
     NULL, 'N', 'Efectivo', 480.00, NULL),
    (12347, '2026-12-22 13:40:12.500', '2026-12-23', 'Cancelada', 'Paty Domínguez',
     'Calle Reforma 45, San Luis Potosí', 'S', 'Tarjeta de Débito', 912.50, 'La clienta salió de viaje'),
    (12348, '2026-12-23 17:05:31.120', '2026-12-24', 'En Proceso', 'Chuy Villanueva',
     'Priv. Cedros 8, Soledad', 'S', 'Tarjeta de Crédito', 3249.00, 'Paquete parrillada, cortes gruesos'),
    (12349, '2026-12-23 18:22:09.300', NULL, 'Cancelada', 'Lucía Ramírez',
     NULL, 'N', 'Efectivo', 150.00, NULL),
    (12350, '2026-12-24 09:30:00.000', '2026-12-24', 'Pendiente', 'Carmen Ortiz',
     'Av. Carranza 1200, San Luis Potosí', 'N', 'Tarjeta de Débito', 1275.75, 'Entregar antes de las 2');

SELECT * FROM practica."Ventas" ORDER BY "NumeroOrden";


-- 3. Cambiar el nombre de la tabla a Ordenes.
--    EXEC sp_rename 'Ventas', 'Ordenes';
ALTER TABLE practica."Ventas" RENAME TO "Ordenes";

SELECT table_name FROM information_schema.tables WHERE table_schema = 'practica' AND table_type = 'BASE TABLE';


-- 4. Agregar la columna Fecha de Envío.
--    ALTER TABLE Ordenes ADD FechaEnvio DATE;
ALTER TABLE practica."Ordenes" ADD COLUMN "FechaEnvio" date;


-- 5. Cambiar el nombre de CompraOnline a BanderaCompraOnline.
--    EXEC sp_rename 'Ordenes.CompraOnline', 'BanderaCompraOnline', 'COLUMN';
ALTER TABLE practica."Ordenes" RENAME COLUMN "CompraOnline" TO "BanderaCompraOnline";

SELECT "NumeroOrden", "NombreCliente", "BanderaCompraOnline", "FechaEnvio"
FROM practica."Ordenes" ORDER BY "NumeroOrden";


-- 6. Crear la tabla Prueba, con una columna y cinco registros.
--    CREATE TABLE Prueba (Corte VARCHAR(40));
CREATE TABLE practica."Prueba" ("Corte" varchar(40) NOT NULL);
INSERT INTO practica."Prueba" VALUES ('Arrachera'), ('Ribeye'), ('Diezmillo'), ('T-Bone'), ('Picaña');

SELECT * FROM practica."Prueba";


-- 7. Vaciarla y después borrarla. Las dos sentencias son iguales en SQL Server.
TRUNCATE TABLE practica."Prueba";

SELECT count(*) AS filas_despues_de_vaciarla FROM practica."Prueba";

DROP TABLE practica."Prueba";

SELECT count(*) AS tablas_llamadas_prueba
FROM information_schema.tables WHERE table_schema = 'practica' AND table_name = 'Prueba';


-- 8. Eliminar de Ordenes solo las canceladas. Igual en SQL Server.
DELETE FROM practica."Ordenes" WHERE "Estatus" = 'Cancelada';

SELECT "NumeroOrden", "NombreCliente", "Estatus", "Subtotal"
FROM practica."Ordenes" ORDER BY "NumeroOrden";


-- En la tienda: con esto nacieron las tres tablas del corte de caja. Un corte (ventas_cashclose)
-- tiene una fila por forma de pago con lo que debía haber y lo que se contó (ventas_cashcount), y
-- una por cada venta que entró (ventas_cashmovement). Las reglas las guarda la base: el número de
-- corte no se repite y una venta entra a un solo corte.
SELECT conrelid::regclass AS tabla, conname AS regla, pg_get_constraintdef(oid) AS que_exige
FROM pg_constraint
WHERE conrelid::regclass::text LIKE '%ventas_cash%' AND contype = 'u'
ORDER BY 1, 2;
