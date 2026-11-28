-- =============================================================================================
-- 20261128000002_panel_kpis_pagados.sql  (round 2, datos: panel home numbers after rule 1)
--
-- WRITTEN FOR REVIEW. NOT APPLIED. Eduardo applies it; no agent runs it against a shared database.
-- Proven only on the throwaway database of supabase/tests/correr.sh.
--
-- What it fixes. panel_kpis (20261113000003_comercio_v1_panel.sql:234) counts 'pendientes' as
-- status IN ('pending', 'confirmed'). Under rule 1 ("el pedido nace pagado", Engram
-- carni-mvp/prompt-tui-ronda-2) a card order is born 'confirmed' (Pagado) and 'pending' is only a
-- staff order not confirmed yet, which is not paid. The panel home must show the paid work still
-- to prepare: 'confirmed' + 'preparing'. panel-ui also needs the least-sold products ("más y menos
-- vendidos", panel item 1): bottom5, the same shape as top5.
--
-- What changes (CREATE OR REPLACE, same signature, return type and grants):
--   - pendientes = count of orders in ('confirmed', 'preparing');
--   - new key bottom5: [{producto, ingreso, kg}], the five products with the least revenue among
--     those sold in the last 30 Mexico City days (cancelled orders out), ORDER BY ingreso, name.
--     A product with no sale in the window is not listed (there is no revenue to rank).
-- Every other key is computed exactly as before.
--
-- What breaks when applied: a reader that expects exactly six keys. backend/panel reads the keys
-- by name. Lock: CREATE OR REPLACE FUNCTION, no table lock.
-- Order: after 20261128000001_pedido_nace_pagado.sql. Test: supabase/tests/panel_kpis_pagados.sql.
-- =============================================================================================

CREATE OR REPLACE FUNCTION public.panel_kpis() RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
AS $$
WITH hoy AS (
    SELECT (now() AT TIME ZONE 'America/Mexico_City')::date AS d
), vivos AS (
    SELECT o.id, o.total, o.status, (o.created_at AT TIME ZONE 'America/Mexico_City')::date AS dia
    FROM public.orders o
    WHERE o.status <> 'cancelled'
), mes AS (
    SELECT v.* FROM vivos v, hoy WHERE v.dia BETWEEN hoy.d - 29 AND hoy.d
), margen AS (
    SELECT sum(i.subtotal) AS ventas, sum(c.total_cost_frozen) AS costo
    FROM mes m
    JOIN public.order_items i ON i.order_id = m.id
    JOIN public.order_item_costs c ON c.order_item_id = i.id
    WHERE m.status IN ('confirmed', 'preparing', 'ready', 'delivered')
), por_producto AS (
    SELECT p.name, sum(i.subtotal) AS ingreso, sum(i.quantity_kg) AS kg
    FROM mes m
    JOIN public.order_items i ON i.order_id = m.id
    JOIN public.products p ON p.id = i.product_id
    GROUP BY p.id, p.name
)
SELECT jsonb_build_object(
    'ventas_hoy', (SELECT jsonb_build_object(
                       'total', coalesce(sum(v.total), 0)::numeric(12,2)::text,
                       'pedidos', count(*))
                   FROM vivos v, hoy WHERE v.dia = hoy.d),
    'pendientes', (SELECT count(*) FROM public.orders o WHERE o.status IN ('confirmed', 'preparing')),
    'ticket_promedio_30d', (SELECT coalesce(avg(m.total), 0)::numeric(12,2)::text FROM mes m),
    'margen_30d', (SELECT CASE WHEN g.ventas IS NULL OR g.ventas = 0 THEN NULL
                          ELSE jsonb_build_object(
                              'monto', (g.ventas - g.costo)::numeric(12,2)::text,
                              'pct', round((g.ventas - g.costo) / g.ventas * 100, 1)::text)
                          END
                   FROM margen g),
    'top5', (SELECT coalesce(jsonb_agg(jsonb_build_object(
                         'producto', t.name,
                         'ingreso', t.ingreso::numeric(12,2)::text,
                         'kg', t.kg::numeric(10,3)::text) ORDER BY t.ingreso DESC, t.name), '[]'::jsonb)
             FROM (SELECT pp.* FROM por_producto pp ORDER BY pp.ingreso DESC, pp.name LIMIT 5) t),
    'bottom5', (SELECT coalesce(jsonb_agg(jsonb_build_object(
                            'producto', t.name,
                            'ingreso', t.ingreso::numeric(12,2)::text,
                            'kg', t.kg::numeric(10,3)::text) ORDER BY t.ingreso, t.name), '[]'::jsonb)
                FROM (SELECT pp.* FROM por_producto pp ORDER BY pp.ingreso, pp.name LIMIT 5) t),
    'serie_7d', (SELECT jsonb_agg(jsonb_build_object(
                            'dia', to_char(s.dia, 'YYYY-MM-DD'),
                            'total', coalesce((SELECT sum(v.total) FROM vivos v WHERE v.dia = s.dia), 0)::numeric(12,2)::text)
                        ORDER BY s.dia)
                 FROM hoy, generate_series(hoy.d - 6, hoy.d, interval '1 day') AS g(ts),
                      LATERAL (SELECT g.ts::date AS dia) s)
)
$$;

-- DOWN
-- -- Restore panel_kpis from 20261113000003, unchanged:
-- CREATE OR REPLACE FUNCTION public.panel_kpis() RETURNS jsonb
-- LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
-- AS $$
-- WITH hoy AS (
--     SELECT (now() AT TIME ZONE 'America/Mexico_City')::date AS d
-- ), vivos AS (
--     SELECT o.id, o.total, o.status, (o.created_at AT TIME ZONE 'America/Mexico_City')::date AS dia
--     FROM public.orders o
--     WHERE o.status <> 'cancelled'
-- ), mes AS (
--     SELECT v.* FROM vivos v, hoy WHERE v.dia BETWEEN hoy.d - 29 AND hoy.d
-- ), margen AS (
--     SELECT sum(i.subtotal) AS ventas, sum(c.total_cost_frozen) AS costo
--     FROM mes m
--     JOIN public.order_items i ON i.order_id = m.id
--     JOIN public.order_item_costs c ON c.order_item_id = i.id
--     WHERE m.status IN ('confirmed', 'preparing', 'ready', 'delivered')
-- )
-- SELECT jsonb_build_object(
--     'ventas_hoy', (SELECT jsonb_build_object(
--                        'total', coalesce(sum(v.total), 0)::numeric(12,2)::text,
--                        'pedidos', count(*))
--                    FROM vivos v, hoy WHERE v.dia = hoy.d),
--     'pendientes', (SELECT count(*) FROM public.orders o WHERE o.status IN ('pending', 'confirmed')),
--     'ticket_promedio_30d', (SELECT coalesce(avg(m.total), 0)::numeric(12,2)::text FROM mes m),
--     'margen_30d', (SELECT CASE WHEN g.ventas IS NULL OR g.ventas = 0 THEN NULL
--                           ELSE jsonb_build_object(
--                               'monto', (g.ventas - g.costo)::numeric(12,2)::text,
--                               'pct', round((g.ventas - g.costo) / g.ventas * 100, 1)::text)
--                           END
--                    FROM margen g),
--     'top5', (SELECT coalesce(jsonb_agg(jsonb_build_object(
--                          'producto', t.name,
--                          'ingreso', t.ingreso::numeric(12,2)::text,
--                          'kg', t.kg::numeric(10,3)::text) ORDER BY t.ingreso DESC, t.name), '[]'::jsonb)
--              FROM (SELECT p.name, sum(i.subtotal) AS ingreso, sum(i.quantity_kg) AS kg
--                    FROM mes m
--                    JOIN public.order_items i ON i.order_id = m.id
--                    JOIN public.products p ON p.id = i.product_id
--                    GROUP BY p.id, p.name
--                    ORDER BY ingreso DESC, p.name
--                    LIMIT 5) t),
--     'serie_7d', (SELECT jsonb_agg(jsonb_build_object(
--                             'dia', to_char(s.dia, 'YYYY-MM-DD'),
--                             'total', coalesce((SELECT sum(v.total) FROM vivos v WHERE v.dia = s.dia), 0)::numeric(12,2)::text)
--                         ORDER BY s.dia)
--                  FROM hoy, generate_series(hoy.d - 6, hoy.d, interval '1 day') AS g(ts),
--                       LATERAL (SELECT g.ts::date AS dia) s)
-- )
-- $$;
