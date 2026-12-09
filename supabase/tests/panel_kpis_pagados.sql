-- panel_kpis_pagados (migration 20261128000002_panel_kpis_pagados.sql).
--
-- Rule 1 (Engram carni-mvp/prompt-tui-ronda-2): a card order is born paid ('confirmed'), so the
-- panel's "pendientes" is the paid work still to prepare: confirmed + preparing. A 'pending' order
-- (a staff order not confirmed yet) is not paid and is not counted. panel-ui asked for bottom5:
-- the five products with the LEAST revenue among those sold in the last 30 days, same shape as
-- top5 ({producto, ingreso, kg}), cancelled orders left out. Products 9411+.

BEGIN;
SELECT * FROM no_plan();

CREATE FUNCTION t.kpi_order(p_created timestamptz, p_status text, p_total numeric, p_product int, p_kg numeric)
RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE
    v uuid := gen_random_uuid();
BEGIN
    INSERT INTO public.orders (id, total, delivery_type, status, channel, customer_name, created_at)
    VALUES (v, p_total, 'pickup', p_status, 'mostrador', 'K', p_created);
    INSERT INTO public.order_items (order_id, product_id, quantity_kg, unit_price, subtotal, sale_mode)
    VALUES (v, p_product, p_kg, round(p_total / p_kg, 2), p_total, 'weight');
    RETURN v;
END $$;
CREATE FUNCTION t.kpis() RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE
    v jsonb;
BEGIN
    PERFORM t.as_django();
    v := public.panel_kpis();
    PERFORM t.reset();
    RETURN v;
END $$;

-- Every other test file rolls back, so the order book starts empty here.
SELECT is((SELECT count(*) FROM public.orders), 0::bigint, 'the order book starts empty');

SELECT is(t.kpis() -> 'bottom5', '[]'::jsonb, 'no orders: bottom5 is an empty array');
SELECT is((SELECT array_agg(k ORDER BY k) FROM jsonb_object_keys(t.kpis()) k),
          ARRAY['bottom5', 'margen_30d', 'pendientes', 'serie_7d', 'ticket_promedio_30d', 'top5', 'ventas_hoy'],
          'the six keys of D4 plus bottom5');

SELECT t.mk_product(9411 + n, 'KPI2 ' || chr(65 + n), 100) FROM generate_series(0, 7) AS n;
SELECT t.kpi_order(now(), 'pending',     60, 9411, 0.600);                      -- A: staff order, not paid
SELECT t.kpi_order(now(), 'pending',     40, 9411, 0.400);                      -- A again: not paid either
SELECT t.kpi_order(now(), 'confirmed',  300, 9412, 3.000);                      -- B: paid, to prepare
SELECT t.kpi_order(now(), 'confirmed',   40, 9413, 0.400);                      -- C: paid, to prepare
SELECT t.kpi_order(now(), 'preparing',   50, 9414, 0.500);                      -- D: being prepared
SELECT t.kpi_order(now(), 'ready',       70, 9415, 0.700);                      -- E: ready, not to prepare
SELECT t.kpi_order(now(), 'delivered',  900, 9416, 9.000);                      -- F: delivered
SELECT t.kpi_order(now(), 'cancelled',    5, 9417, 0.050);                      -- G: cancelled, out
SELECT t.kpi_order(now() - interval '40 days', 'delivered', 1, 9418, 0.010);   -- H: outside 30 days

SELECT is(t.kpis() -> 'pendientes', '3'::jsonb,
          'pendientes: paid orders still to prepare (2 confirmed + 1 preparing); pending, ready, delivered and cancelled are not');
SELECT is(jsonb_typeof(t.kpis() -> 'pendientes'), 'number', 'pendientes is still a JSON number');
SELECT is(t.kpis() -> 'bottom5',
          '[{"producto": "KPI2 C", "ingreso": "40.00",  "kg": "0.400"},
            {"producto": "KPI2 D", "ingreso": "50.00",  "kg": "0.500"},
            {"producto": "KPI2 E", "ingreso": "70.00",  "kg": "0.700"},
            {"producto": "KPI2 A", "ingreso": "100.00", "kg": "1.000"},
            {"producto": "KPI2 B", "ingreso": "300.00", "kg": "3.000"}]'::jsonb,
          'bottom5: least revenue first, 30 days, cancelled G and 40-day-old H left out');
SELECT is(t.kpis() -> 'top5' -> 0, '{"producto": "KPI2 F", "ingreso": "900.00", "kg": "9.000"}'::jsonb,
          'top5 is unchanged: the best product first');
SELECT is((SELECT array_agg(k ORDER BY k) FROM jsonb_array_elements(t.kpis() -> 'bottom5') e, jsonb_object_keys(e) k
            WHERE e = t.kpis() -> 'bottom5' -> 0),
          (SELECT array_agg(k ORDER BY k) FROM jsonb_object_keys(t.kpis() -> 'top5' -> 0) k),
          'a bottom5 item has exactly the keys of a top5 item');

-- Ties on revenue break by name, like top5: H2 sells 40 today, tying with C.
SELECT t.kpi_order(now(), 'delivered', 40, 9418, 0.400);
SELECT is((SELECT array_agg(e ->> 'producto' ORDER BY ord) FROM jsonb_array_elements(t.kpis() -> 'bottom5') WITH ORDINALITY x(e, ord)),
          ARRAY['KPI2 C', 'KPI2 H', 'KPI2 D', 'KPI2 E', 'KPI2 A'],
          'a tie on revenue (C and H at 40.00) breaks by name');

SELECT is(t.can_exec('django', 'panel_kpis()'), true, 'django still calls panel_kpis');
SELECT is(t.can_exec('anon', 'panel_kpis()') OR t.can_exec('authenticated', 'panel_kpis()'), false,
          'anon and customers still cannot');

SELECT * FROM finish();
ROLLBACK;
