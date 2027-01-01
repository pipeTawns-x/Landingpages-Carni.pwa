-- Tarea M12 - Eduardo Torres Aguilar
-- Módulo 34, SQL avanzado II: vistas, funciones y procedimientos almacenados
--
-- La clase usa SQL Server con AdventureWorks2022. Aquí los mismos seis puntos corren sobre la base
-- de mi proyecto, la tienda en línea de una carnicería, que es PostgreSQL 17. Arriba de cada uno va,
-- comentada, la versión del enunciado para SQL Server.
--
--   AdventureWorks2022              La tienda
--   Production.Product              products        (nombre y precio de lista)
--   Production.ProductCostHistory   purchase_lots   (lo que costó cada compra y desde cuándo)
--   Esquemas Production y dbo       practica        (para no mezclar el ejercicio con la tienda)
--
-- En SQL Server cada CREATE va en su propio lote, separado del siguiente con GO.

CREATE SCHEMA IF NOT EXISTS practica;


-- 1. Vista simple: identificador, nombre y precio de lista.
--    CREATE VIEW Production.vCostoProductoSimple AS
--    SELECT ProductID, Name AS NombreProducto, ListPrice AS PrecioLista FROM Production.Product;
CREATE OR REPLACE VIEW practica.v_costo_producto_simple AS
SELECT id,
       name         AS "NombreProducto",
       price_per_kg AS "PrecioLista"
FROM products;

SELECT * FROM practica.v_costo_producto_simple ORDER BY id;
-- 93 filas


-- 2. Vista con JOIN: el producto junto a su historial de costos.
--    CREATE VIEW Production.vProductoConCosto AS
--    SELECT p.ProductID, p.Name AS NombreProducto, p.ListPrice AS PrecioLista,
--           c.StandardCost AS CostoEstandar, c.StartDate AS FechaInicio
--    FROM Production.Product AS p
--    INNER JOIN Production.ProductCostHistory AS c ON c.ProductID = p.ProductID;
CREATE OR REPLACE VIEW practica.v_producto_con_costo AS
SELECT p.id,
       p.name                AS "NombreProducto",
       p.price_per_kg        AS "PrecioLista",
       round(c.unit_cost, 2) AS "CostoEstandar",
       c.created_at::date    AS "FechaInicio"
FROM products AS p
INNER JOIN purchase_lots AS c ON c.product_id = p.id;

SELECT * FROM practica.v_producto_con_costo ORDER BY "NombreProducto", "FechaInicio";
-- 144 filas: doce compras de cada uno de los doce cortes que más salen


-- 3. Función escalar: el precio ya con su descuento, en porcentaje.
--    CREATE FUNCTION dbo.fnCalcularDescuento (@Precio MONEY, @Descuento DECIMAL(5, 2))
--    RETURNS MONEY AS BEGIN RETURN @Precio - (@Precio * @Descuento / 100); END;
CREATE OR REPLACE FUNCTION practica.fn_calcular_descuento(p_precio numeric, p_descuento numeric)
RETURNS numeric
LANGUAGE plpgsql
IMMUTABLE
AS $$
BEGIN
    RETURN round(p_precio - p_precio * p_descuento / 100, 2);
END;
$$;

SELECT "NombreProducto",
       "PrecioLista",
       practica.fn_calcular_descuento("PrecioLista", 15) AS "ConDescuento"
FROM practica.v_costo_producto_simple
ORDER BY "PrecioLista" DESC
LIMIT 5;
-- 5 filas: el Paquete Cinco baja de 4845.00 a 4118.25


-- 4. Función que limpia un texto: sin espacios en los extremos, en mayúsculas y sin acentos.
--    CREATE FUNCTION dbo.fnLimpiarTexto (@Texto NVARCHAR(200)) RETURNS NVARCHAR(200) AS
--    BEGIN
--        SET @Texto = UPPER(LTRIM(RTRIM(@Texto)));
--        SET @Texto = REPLACE(REPLACE(REPLACE(@Texto, 'Á', 'A'), 'É', 'E'), 'Í', 'I');
--        SET @Texto = REPLACE(REPLACE(@Texto, 'Ó', 'O'), 'Ú', 'U');
--        SET @Texto = REPLACE(REPLACE(@Texto, 'Ü', 'U'), 'Ñ', 'N');
--        RETURN @Texto;
--    END;
CREATE OR REPLACE FUNCTION practica.fn_limpiar_texto(p_texto text)
RETURNS text
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT translate(upper(btrim(p_texto)), 'ÁÉÍÓÚÜÑ', 'AEIOUUN');
$$;

SELECT practica.fn_limpiar_texto('  Carbón de Mezquite  ') AS limpio;
-- CARBON DE MEZQUITE


-- 5. Procedimiento: los productos que cuestan más de lo que se le pide.
--    CREATE PROCEDURE dbo.uspObtenerProductosCostosos @PrecioMin MONEY AS
--    SELECT ProductID, Name AS NombreProducto, ListPrice AS PrecioLista
--    FROM Production.Product WHERE ListPrice > @PrecioMin;
--    En PostgreSQL un PROCEDURE no devuelve filas: las deja en un cursor y de ahí se leen con FETCH.
CREATE OR REPLACE PROCEDURE practica.usp_obtener_productos_costosos(p_precio_min numeric, INOUT p_filas refcursor)
LANGUAGE plpgsql
AS $$
BEGIN
    OPEN p_filas FOR
    SELECT p.id, p.name AS "NombreProducto", p.price_per_kg AS "PrecioLista"
    FROM products AS p
    WHERE p.price_per_kg > p_precio_min
    ORDER BY p.price_per_kg DESC;
END;
$$;

-- 6. Ejecutarlo con 1000. El cursor vive dentro de la transacción.
--    EXEC dbo.uspObtenerProductosCostosos @PrecioMin = 1000;
BEGIN;
CALL practica.usp_obtener_productos_costosos(1000, 'costosos');
FETCH ALL FROM costosos;
COMMIT;
-- 7 filas, del Paquete Cinco (4845.00) al Paquete Uno (1225.00)


-- En la tienda: el buscador ya usa la función del punto 4. Antes "carbon", sin acento, no encontraba
-- nada; ahora los dos lados de la búsqueda se limpian con la misma regla. Quedó como clean_text, en
-- supabase/migrations/20261230000001_buscar_sin_acentos.sql, y quita cualquier acento, no solo
-- los cinco de la lista.
SELECT name, price_per_kg
FROM products
WHERE clean_text(name) LIKE '%' || clean_text('carbon') || '%'
   OR clean_text(description) LIKE '%' || clean_text('carbon') || '%'
ORDER BY name;
-- 2 filas: el Carbón de Mezquite y el paquete que lo trae
