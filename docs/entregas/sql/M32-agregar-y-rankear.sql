-- Tarea M10 - Eduardo Torres Aguilar
-- Módulo 32, funciones de agregación y funciones de ventana
--
-- La clase usa SQL Server con AdventureWorks2022. Aquí los mismos puntos corren sobre la base de mi
-- proyecto, la tienda en línea de una carnicería, que es PostgreSQL 17. Arriba de cada consulta va,
-- comentada, la versión del enunciado para SQL Server. Los datos son inventados.
--
--   AdventureWorks2022                       La tienda
--   Sales.SalesOrderDetail                   order_items   (los renglones de cada pedido)
--   ProductID, OrderQty, LineTotal           product_id, quantity_kg, subtotal
--   SalesOrderID                             order_id      (se muestra como public_ref)
--
-- Todo es SQL estándar: SUM, HAVING, OVER, ROW_NUMBER, RANK y DENSE_RANK se escriben igual.


-- 1. Totales por producto.
--    SELECT ProductID, COUNT(*) AS Renglones, SUM(OrderQty) AS Cantidad, SUM(LineTotal) AS Total,
--           AVG(LineTotal) AS Promedio
--    FROM Sales.SalesOrderDetail GROUP BY ProductID ORDER BY Total DESC;
SELECT p.name                        AS producto,
       count(*)                      AS renglones,
       sum(i.quantity_kg)            AS kilos,
       sum(i.subtotal)               AS total,
       round(avg(i.subtotal), 2)     AS promedio
FROM order_items AS i
INNER JOIN products AS p ON p.id = i.product_id
GROUP BY p.name
ORDER BY total DESC;
-- Filas: 12


-- 2. HAVING: solo los productos con más de 50 unidades vendidas en el último mes.
--    SELECT d.ProductID, SUM(d.OrderQty) AS Cantidad
--    FROM Sales.SalesOrderDetail AS d
--    INNER JOIN Sales.SalesOrderHeader AS h ON h.SalesOrderID = d.SalesOrderID
--    WHERE h.OrderDate >= DATEADD(MONTH, -1, (SELECT MAX(OrderDate) FROM Sales.SalesOrderHeader))
--    GROUP BY d.ProductID HAVING SUM(d.OrderQty) > 50 ORDER BY Cantidad DESC;
SELECT p.name AS producto, sum(i.quantity_kg) AS kilos
FROM order_items AS i
INNER JOIN products AS p ON p.id = i.product_id
INNER JOIN orders AS o ON o.id = i.order_id
WHERE o.created_at >= now() - interval '1 month'
GROUP BY p.name
HAVING sum(i.quantity_kg) > 50
ORDER BY kilos DESC;
-- Filas: 3 el 31 de diciembre de 2026; cambia con la fecha en que se corre


-- 3. SUM con OVER: cada renglón junto al total de su pedido, sin perder el detalle.
--    SELECT SalesOrderID, ProductID, LineTotal,
--           SUM(LineTotal) OVER (PARTITION BY SalesOrderID) AS TotalOrden
--    FROM Sales.SalesOrderDetail;
SELECT o.public_ref AS pedido,
       p.name       AS producto,
       i.subtotal,
       sum(i.subtotal) OVER (PARTITION BY i.order_id) AS total_del_pedido,
       round(100 * i.subtotal / sum(i.subtotal) OVER (PARTITION BY i.order_id)) AS por_ciento
FROM order_items AS i
INNER JOIN products AS p ON p.id = i.product_id
INNER JOIN orders AS o ON o.id = i.order_id
WHERE o.created_at >= now() - interval '7 days'
ORDER BY o.created_at DESC, i.subtotal DESC;
-- Filas: 58 el 31 de diciembre de 2026; cambia con la fecha en que se corre


-- 4. ROW_NUMBER, RANK y DENSE_RANK dentro de cada pedido, del renglón más caro al más barato. Se
--    distinguen cuando hay empate: ROW_NUMBER sigue contando, RANK repite el lugar y se salta el
--    siguiente, DENSE_RANK lo repite sin saltarse ninguno.
--    SELECT SalesOrderID, ProductID, LineTotal,
--           ROW_NUMBER() OVER (PARTITION BY SalesOrderID ORDER BY LineTotal DESC) AS Fila,
--           RANK()       OVER (PARTITION BY SalesOrderID ORDER BY LineTotal DESC) AS Lugar,
--           DENSE_RANK() OVER (PARTITION BY SalesOrderID ORDER BY LineTotal DESC) AS LugarDenso
--    FROM Sales.SalesOrderDetail;
WITH con_empate AS (
    -- Pedidos con dos renglones del mismo importe, para que se vea la diferencia.
    SELECT order_id FROM order_items GROUP BY order_id HAVING count(*) > count(DISTINCT subtotal)
)
SELECT o.public_ref AS pedido,
       p.name       AS producto,
       i.subtotal,
       row_number() OVER ventana AS fila,
       rank()       OVER ventana AS lugar,
       dense_rank() OVER ventana AS lugar_denso
FROM order_items AS i
INNER JOIN con_empate USING (order_id)
INNER JOIN products AS p ON p.id = i.product_id
INNER JOIN orders AS o ON o.id = i.order_id
WINDOW ventana AS (PARTITION BY i.order_id ORDER BY i.subtotal DESC)
ORDER BY o.created_at DESC, fila;
-- Filas: 74


-- 5. HAVING con el total: los productos que vendieron más de 5,000, del mayor al menor.
--    SELECT ProductID, SUM(LineTotal) AS Total FROM Sales.SalesOrderDetail
--    GROUP BY ProductID HAVING SUM(LineTotal) > 5000 ORDER BY Total DESC;
SELECT p.name AS producto, sum(i.subtotal) AS total
FROM order_items AS i
INNER JOIN products AS p ON p.id = i.product_id
GROUP BY p.name
HAVING sum(i.subtotal) > 5000
ORDER BY total DESC;
-- Filas: 11


-- En la tienda: el corte de caja dice cuánto cobró cada quien, su lugar y qué parte del total le
-- toca. Aquí, lo de los últimos siete cortes.
SELECT rank() OVER (ORDER BY sum(m.amount_mxn) DESC)               AS lugar,
       coalesce(t.name, 'Administración')                          AS quien_cobro,
       count(*)                                                    AS ventas,
       sum(m.amount_mxn)                                           AS cobro,
       round(100 * sum(m.amount_mxn) / sum(sum(m.amount_mxn)) OVER ()) AS por_ciento
FROM django.ventas_cashmovement AS m
INNER JOIN django.ventas_cashclose AS c ON c.id = m.close_id
LEFT JOIN django.cuentas_trabajador AS t ON t.account_id::text = m.staff_ref
WHERE c.number > (SELECT max(number) - 7 FROM django.ventas_cashclose)
GROUP BY coalesce(t.name, 'Administración')
ORDER BY lugar;
-- Filas: 3
