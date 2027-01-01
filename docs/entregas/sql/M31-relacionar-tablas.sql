-- Tarea M9 - Eduardo Torres Aguilar
-- Módulo 31, relacionar tablas: JOIN, UNION, CASE y valores nulos
--
-- La clase usa SQL Server con AdventureWorks2022. Aquí los mismos puntos corren sobre la base de mi
-- proyecto, la tienda en línea de una carnicería, que es PostgreSQL 17. Arriba de cada consulta va,
-- comentada, la versión del enunciado para SQL Server. Los datos son inventados.
--
--   AdventureWorks2022                         La tienda
--   HumanResources.Employee, Person.Person     cuentas_trabajador, profiles
--   Sales.Customer                             profiles     (cuentas de la tienda)
--   Sales.SalesOrderHeader                     orders       (una compra puede no tener cuenta)
--   Production.Product, ProductCategory        products, categories
--   Production.ProductReview (comentarios)     order_items.note   («Para asar», «Sin grasa»)
--   Production.ProductModel                    package_items      (lo que trae cada paquete)


-- 1. INNER JOIN: el nombre completo y el puesto de quien trabaja en la tienda.
--    SELECT p.FirstName, p.LastName, e.JobTitle
--    FROM HumanResources.Employee AS e
--    INNER JOIN Person.Person AS p ON p.BusinessEntityID = e.BusinessEntityID;
SELECT p.full_name AS nombre, CASE p.role WHEN 'admin' THEN 'Administración' ELSE 'Mostrador' END AS puesto
FROM django.cuentas_trabajador AS t
INNER JOIN profiles AS p ON p.id = t.account_id
ORDER BY nombre;
-- Filas: 3


-- 2. LEFT JOIN: las cuentas que todavía no tienen ninguna compra. En la tienda cada cuenta es una
--    persona, así que no hay clientes sin persona; lo que puede faltar es la compra.
--    SELECT c.CustomerID FROM Sales.Customer AS c
--    LEFT JOIN Person.Person AS p ON p.BusinessEntityID = c.PersonID
--    WHERE p.BusinessEntityID IS NULL;
SELECT p.full_name AS cuenta_sin_compras, p.role
FROM profiles AS p
LEFT JOIN orders AS o ON o.user_id = p.id
WHERE o.id IS NULL
ORDER BY 1;
-- Filas: 4


-- 3. RIGHT JOIN: los pedidos en línea de quien compró como invitado, sin cuenta.
--    SELECT o.SalesOrderID FROM Sales.Customer AS c
--    RIGHT JOIN Sales.SalesOrderHeader AS o ON o.CustomerID = c.CustomerID
--    WHERE c.CustomerID IS NULL;
SELECT o.public_ref AS pedido, o.created_at::date AS fecha, o.total
FROM profiles AS p
RIGHT JOIN orders AS o ON o.user_id = p.id
WHERE p.id IS NULL AND o.channel = 'web'
ORDER BY o.created_at DESC;
-- Filas: 651


-- 4. FULL OUTER JOIN: todos los productos junto a lo que la gente pide de cada uno. Los que nadie
--    ha comentado también salen, con el comentario vacío.
--    SELECT p.Name, r.Comments FROM Production.Product AS p
--    FULL OUTER JOIN Production.ProductReview AS r ON r.ProductID = p.ProductID;
SELECT p.name AS producto, n.note AS comentario, n.veces
FROM products AS p
FULL OUTER JOIN (
    SELECT product_id, note, count(*) AS veces
    FROM order_items
    WHERE note IS NOT NULL
    GROUP BY product_id, note
) AS n ON n.product_id = p.id
ORDER BY n.veces DESC NULLS LAST, p.name, n.note;
-- Filas: 148


-- 5. CROSS JOIN: cada producto con cada categoría.
--    SELECT p.Name, c.Name FROM Production.Product AS p CROSS JOIN Production.ProductCategory AS c;
SELECT p.name AS producto, c.name AS categoria
FROM products AS p
CROSS JOIN categories AS c
ORDER BY p.name, c.name;
-- Filas: 837


-- 6. UNION quita los nombres repetidos y UNION ALL los deja.
--    SELECT Name FROM Production.Product UNION SELECT Name FROM Production.ProductModel;
--    SELECT Name FROM Production.Product UNION ALL SELECT Name FROM Production.ProductModel;
SELECT name FROM products
UNION
SELECT name FROM package_items
ORDER BY name;
-- Filas: 96

SELECT name FROM products
UNION ALL
SELECT name FROM package_items
ORDER BY name;
-- Filas: 155


-- 7. CASE y COALESCE: si el comentario habla de cómo cortar la pieza. Sin comentario dice 'Sin nota'.
--    El puesto de cada quien ya salió en el punto 1; aquí los dos se usan con la nota del renglón.
--    SELECT BusinessEntityID, COALESCE(JobTitle, 'No Title') AS Puesto,
--           CASE WHEN JobTitle LIKE '%Manager%' THEN 'Gerente' ELSE 'No es gerente' END AS EsGerente
--    FROM HumanResources.Employee;
SELECT COALESCE(i.note, 'Sin nota') AS nota,
       CASE
           WHEN i.note LIKE '%delgado%' OR i.note LIKE '%trozos%' THEN 'Pide un corte especial'
           ELSE 'Corte normal'
       END AS que_hacer,
       count(*) AS renglones
FROM order_items AS i
GROUP BY 1, 2
ORDER BY renglones DESC;
-- Filas: 7


-- 8. ISNULL: qué poner donde no hay dato. En PostgreSQL es COALESCE, que también existe en SQL Server.
--    SELECT BusinessEntityID, ISNULL(CAST(SalesQuota AS VARCHAR(20)), 'No Quota') AS Cuota
--    FROM Sales.SalesPerson;
SELECT o.channel AS canal, COALESCE(o.payment_method, 'Sin indicar') AS forma_de_pago, count(*) AS pedidos
FROM orders AS o
WHERE o.channel <> 'web'
GROUP BY 1, 2
ORDER BY 1, 3 DESC;
-- Filas: 6


-- En la tienda: con esto el corte de caja sabe qué ventas le tocan. Entran las cobradas en la tienda
-- que no están en ningún corte (LEFT JOIN … IS NULL) y, restando, las de un corte anterior que se
-- cancelaron después (INNER JOIN), unidas con UNION ALL. El CASE dice en qué se pagó.
WITH inicio AS (
    SELECT min(since) AS desde FROM django.ventas_cashclose
), movimientos AS (
    SELECT o.created_at, 'Venta' AS tipo, o.customer_name, o.payment_method, o.currency, o.total
    FROM orders AS o
    CROSS JOIN inicio
    LEFT JOIN django.ventas_cashmovement AS m ON m.order_id = o.id
    WHERE m.id IS NULL
      AND o.channel IN ('mostrador', 'whatsapp')
      AND o.status IN ('confirmed', 'preparing', 'ready', 'out_for_delivery', 'delivered')
      AND o.created_at >= inicio.desde
    UNION ALL
    SELECT o.created_at, 'Devolución', o.customer_name, o.payment_method, o.currency, -o.total
    FROM orders AS o
    INNER JOIN django.ventas_cashmovement AS m ON m.order_id = o.id
    WHERE o.status = 'cancelled'
      AND NOT EXISTS (
          SELECT 1 FROM django.ventas_cashmovement AS d
          WHERE d.order_id = o.id AND d.kind = 'devolucion'
      )
)
SELECT to_char(created_at AT TIME ZONE 'America/Mexico_City', 'DD/MM HH24:MI') AS hora,
       tipo,
       customer_name AS cliente,
       CASE
           WHEN payment_method = 'efectivo' AND currency = 'USD' THEN 'Dólares'
           WHEN payment_method = 'tarjeta' THEN 'Terminal'
           ELSE COALESCE(initcap(payment_method), 'Sin indicar')
       END AS forma_de_pago,
       total AS en_pesos
FROM movimientos
ORDER BY created_at;
-- Filas: 10
