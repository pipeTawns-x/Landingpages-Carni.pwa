-- Tarea M11 - Eduardo Torres Aguilar
-- Módulo 33, SQL avanzado I: subconsultas, CTE, tablas temporales y funciones de fecha y texto
--
-- La clase usa SQL Server con AdventureWorks2022. Aquí los mismos puntos corren sobre la base de mi
-- proyecto, la tienda en línea de una carnicería, que es PostgreSQL 17. Arriba de cada consulta va,
-- comentada, la versión del enunciado para SQL Server. Los datos son inventados.
--
--   AdventureWorks2022                          La tienda
--   Production.Product                          products
--   Sales.SalesOrderDetail                      order_items
--   HumanResources.Employee y Person.Person     django.cuentas_trabajador   (quién trabaja aquí)
--   HumanResources.EmployeeDepartmentHistory    order_status_log            (qué hizo cada quien y cuándo)
--   Sales.SalesOrderHeader                      orders
--   Purchasing.PurchaseOrderHeader              purchase_lots               (lo que se compró para vender)
--
-- La tienda no tiene departamentos: tiene etapas del pedido. Lo «actual» de cada persona es su último
-- renglón en el historial, como en la clase lo es el departamento sin fecha de salida.
--
--   SQL Server            PostgreSQL
--   #tabla                CREATE TEMP TABLE          (solo la ve esta conexión y se va con ella)
--   ##tabla               CREATE UNLOGGED TABLE      (la ven las demás; se queda hasta que se borra)
--   SUBSTRING, LEN        substring(x FROM n)
--   YEAR(fecha)           extract(year FROM fecha), o un rango de fechas, que sí aprovecha el índice

CREATE SCHEMA IF NOT EXISTS practica;


-- 1. Subconsulta: los productos que alguien ha pedido, por nombre.
--    SELECT Name FROM Production.Product
--    WHERE ProductID IN (SELECT ProductID FROM Sales.SalesOrderDetail) ORDER BY Name;
SELECT name AS producto
FROM products
WHERE id IN (SELECT product_id FROM order_items)
ORDER BY name;
-- Filas: 12


-- 2. Cada empleado con su departamento actual: aquí, con la etapa en la que trabajó por última vez.
--    SELECT e.BusinessEntityID AS Id, p.FirstName + ' ' + p.LastName AS [Nombre del Empleado],
--           d.Name AS [Nombre del Departamento]
--    FROM HumanResources.Employee AS e
--    INNER JOIN Person.Person AS p ON p.BusinessEntityID = e.BusinessEntityID
--    INNER JOIN HumanResources.EmployeeDepartmentHistory AS h ON h.BusinessEntityID = e.BusinessEntityID
--    INNER JOIN HumanResources.Department AS d ON d.DepartmentID = h.DepartmentID
--    WHERE h.EndDate IS NULL;
SELECT t.id   AS "Id",
       t.name AS "Nombre del Empleado",
       CASE h.to_status
           WHEN 'confirmed' THEN 'Cobro'
           WHEN 'preparing' THEN 'Mesa de corte'
           WHEN 'ready' THEN 'Empaque'
           WHEN 'out_for_delivery' THEN 'Reparto'
           WHEN 'delivered' THEN 'Entrega'
       END    AS "Nombre del Departamento",
       h.created_at AT TIME ZONE 'America/Mexico_City' AS "Desde"
FROM django.cuentas_trabajador AS t
INNER JOIN order_status_log AS h ON h.actor = t.account_id::text
WHERE h.id = (
    SELECT ultimo.id
    FROM order_status_log AS ultimo
    WHERE ultimo.actor = t.account_id::text AND ultimo.to_status NOT IN ('pending', 'cancelled')
    ORDER BY ultimo.created_at DESC, ultimo.id DESC
    LIMIT 1
)
ORDER BY t.name;
-- Filas: 3


-- 3. Lo mismo con una CTE: primero se arma «lo actual» y después se une. Se lee de arriba abajo.
--    WITH DepartamentoActual AS (
--        SELECT h.BusinessEntityID, d.Name FROM HumanResources.EmployeeDepartmentHistory AS h
--        INNER JOIN HumanResources.Department AS d ON d.DepartmentID = h.DepartmentID
--        WHERE h.EndDate IS NULL)
--    SELECT e.BusinessEntityID AS Id, p.FirstName + ' ' + p.LastName AS [Nombre del Empleado],
--           a.Name AS [Nombre del Departamento]
--    FROM HumanResources.Employee AS e
--    INNER JOIN Person.Person AS p ON p.BusinessEntityID = e.BusinessEntityID
--    INNER JOIN DepartamentoActual AS a ON a.BusinessEntityID = e.BusinessEntityID;
WITH etapas (estado, nombre) AS (
    VALUES ('confirmed', 'Cobro'), ('preparing', 'Mesa de corte'), ('ready', 'Empaque'),
           ('out_for_delivery', 'Reparto'), ('delivered', 'Entrega')),
departamento_actual AS (
    SELECT DISTINCT ON (h.actor) h.actor, e.nombre, h.created_at
    FROM order_status_log AS h
    INNER JOIN etapas AS e ON e.estado = h.to_status
    ORDER BY h.actor, h.created_at DESC, h.id DESC
)
SELECT t.id     AS "Id",
       t.name   AS "Nombre del Empleado",
       a.nombre AS "Nombre del Departamento",
       a.created_at AT TIME ZONE 'America/Mexico_City' AS "Desde"
FROM django.cuentas_trabajador AS t
INNER JOIN departamento_actual AS a ON a.actor = t.account_id::text
ORDER BY t.name;
-- Filas: 3


-- 4. Tabla temporal local, llena con los productos pedidos. Solo existe en esta conexión.
--    SELECT ProductID, Name INTO #ProductosPedidos FROM Production.Product
--    WHERE ProductID IN (SELECT ProductID FROM Sales.SalesOrderDetail);
CREATE TEMP TABLE productos_pedidos AS
SELECT id, name
FROM products
WHERE id IN (SELECT product_id FROM order_items);

SELECT * FROM pg_temp.productos_pedidos ORDER BY name;
-- Filas: 12


-- 5. Tabla temporal global. PostgreSQL no tiene ##tablas: la más parecida es una UNLOGGED, que las
--    otras conexiones sí ven y que no se escribe en el diario de la base. No se va sola.
--    SELECT ProductID, Name INTO ##ProductosPedidos FROM Production.Product
--    WHERE ProductID IN (SELECT ProductID FROM Sales.SalesOrderDetail);
CREATE UNLOGGED TABLE IF NOT EXISTS practica.productos_pedidos (
    id   integer PRIMARY KEY,
    name text NOT NULL
);

INSERT INTO practica.productos_pedidos (id, name)
SELECT id, name FROM pg_temp.productos_pedidos
ON CONFLICT (id) DO NOTHING;

SELECT * FROM practica.productos_pedidos ORDER BY name;
-- Filas: 12


-- 6. Los pedidos de un solo año. La base de la clase usa 2011; la tienda, 2026.
--    SELECT SalesOrderID, OrderDate, TotalDue FROM Sales.SalesOrderHeader WHERE YEAR(OrderDate) = 2011;
SELECT public_ref AS pedido,
       (created_at AT TIME ZONE 'America/Mexico_City')::date AS fecha,
       total
FROM orders
WHERE created_at >= '2026-01-01 00:00 America/Mexico_City'
  AND created_at < '2027-01-01 00:00 America/Mexico_City'
ORDER BY created_at;
-- Filas: 1809


-- 7. Los números de pedido y de compra, sin sus dos primeros caracteres. La tienda guarda la compra
--    solo con número, así que aquí se le pone el «PO» para poder quitárselo.
--    SELECT SUBSTRING(SalesOrderNumber, 3, LEN(SalesOrderNumber)) AS NewSalesOrderNumber,
--           SUBSTRING(PurchaseOrderNumber, 3, LEN(PurchaseOrderNumber)) AS NewPurchaseOrderNumber
--    FROM Sales.SalesOrderHeader;
WITH ventas AS (
    SELECT public_ref, row_number() OVER (ORDER BY created_at DESC) AS fila FROM orders
),
compras AS (
    SELECT 'PO' || lpad(id::text, 6, '0') AS numero, row_number() OVER (ORDER BY created_at DESC) AS fila
    FROM purchase_lots
)
SELECT v.public_ref                   AS pedido,
       substring(v.public_ref FROM 3) AS "NewSalesOrderNumber",
       c.numero                       AS compra,
       substring(c.numero FROM 3)     AS "NewPurchaseOrderNumber"
FROM ventas AS v
INNER JOIN compras AS c USING (fila)
ORDER BY fila
LIMIT 20;
-- Filas: 20


-- En la tienda: cada corte de caja se compara con los cuatro anteriores del mismo día de la semana,
-- porque un sábado no se parece a un martes. Una CTE suma lo vendido y la otra saca lo normal.
WITH por_corte AS (
    SELECT c.number,
           c.until AT TIME ZONE 'America/Mexico_City' AS cerro,
           coalesce(sum(m.amount_mxn), 0)             AS vendio
    FROM django.ventas_cashclose AS c
    LEFT JOIN django.ventas_cashmovement AS m ON m.close_id = c.id
    GROUP BY c.id
),
comparado AS (
    SELECT number,
           cerro,
           vendio,
           avg(vendio) OVER (
               PARTITION BY extract(isodow FROM cerro)
               ORDER BY number
               ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING
           ) AS normal
    FROM por_corte
)
SELECT number                                    AS corte_de_caja,
       cerro::date                               AS dia,
       vendio,
       round(normal, 2)                          AS un_dia_igual,
       round(100 * (vendio - normal) / normal)   AS por_ciento
FROM comparado
ORDER BY number DESC
LIMIT 14;
-- Filas: 14
