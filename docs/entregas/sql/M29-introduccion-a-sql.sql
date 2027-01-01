-- Tarea M7 - Eduardo Torres Aguilar
-- Módulo 29, introducción a SQL: SELECT, WHERE, BETWEEN y ORDER BY
--
-- La clase usa SQL Server con AdventureWorks2022. Aquí las mismas cuatro consultas corren sobre la
-- base de mi proyecto, la tienda en línea de una carnicería, que es PostgreSQL 17.
-- Arriba de cada una va, comentada, la versión del enunciado para SQL Server.
--
--   AdventureWorks2022            La tienda
--   Person.Person                 profiles   (las cuentas de clientes y de la tienda)
--   HumanResources.Employee       profiles   (rol y fecha de alta)
--   Production.Product            products   (cortes, paquetes y complementos)
--
-- Los datos son inventados: 462 cuentas y 93 productos.
-- En SQL Server la primera línea sería USE AdventureWorks2022; en PostgreSQL la base se elige al
-- conectarse.


-- 1. Todo lo que hay en la tabla de personas.
--    SELECT * FROM Person.Person;
SELECT *
FROM profiles;
-- 462 filas


-- 2. Las personas que tienen cierto puesto. En la tienda el puesto es el rol: quién administra.
--    SELECT * FROM HumanResources.Employee WHERE JobTitle = 'Marketing Specialist';
SELECT *
FROM profiles
WHERE role = 'admin';
-- 1 fila


-- 3. Por fecha de alta, de la más reciente a la más antigua.
--    SELECT * FROM HumanResources.Employee ORDER BY HireDate DESC;
SELECT *
FROM profiles
ORDER BY created_at DESC;
-- 462 filas: la primera es del 25 de diciembre de 2026 y la última del 1 de enero de 2022


-- 4. Los productos que cuestan entre 20 y 100. BETWEEN incluye los dos extremos.
--    SELECT * FROM Production.Product WHERE ListPrice BETWEEN 20 AND 100;
SELECT *
FROM products
WHERE price_per_kg BETWEEN 20 AND 100;
-- 15 filas


-- En la tienda: el catálogo ya deja escribir "desde" y "hasta" y elegir el orden, doce productos a
-- la vez. Aquí va con el precio de lista; la tienda compara el de hoy, ya con su oferta.
SELECT name, price_per_kg, price_unit
FROM products
WHERE is_active
  AND price_per_kg BETWEEN 20 AND 100
ORDER BY price_per_kg, name
LIMIT 12;
-- 12 filas, de la Bolsa de Hielo ($35) a la Rellena ($90)
