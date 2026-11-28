-- pedido_listo (migration 20261128000009_pedido_listo.sql).
--
-- Panel item 9, Productividad (Engram carni-mvp/prompt-tui-ronda-2): "tiempo de pago a listo".
-- orders.ready_at is the moment the order first reached 'ready'. set_order_status sets it (through
-- a trigger on the status column, so every path that moves an order to ready sets it the same way).
-- It is never moved back: a later delivery or cancel keeps it as history. Orders that were ready
-- before this migration take it from order_status_log. Product 9991.

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_product(9991, 'Bistec L', 200, 'kg', ARRAY['money','weight'], 10, true);
CREATE FUNCTION t.mv(p_order uuid, p_status text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := public.set_order_status(p_order, p_status, 'carnicero');
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE TEMP TABLE o AS SELECT public.create_order_staff('[{"product_id": 9991, "mode": "weight", "amount": "1"}]', 'Cliente L') AS id;

SELECT is(t.col('orders', 'ready_at'), 'timestamp with time zone|NULL|', 'orders.ready_at is a nullable timestamptz');
SELECT is((SELECT ready_at FROM public.orders WHERE id = (SELECT id FROM o)), NULL::timestamptz, 'a new order has no ready_at');
SELECT is(t.mv((SELECT id FROM o), 'confirmed') || t.mv((SELECT id FROM o), 'preparing'), 'confirmedpreparing',
          'the order is paid and being prepared');
SELECT is((SELECT ready_at FROM public.orders WHERE id = (SELECT id FROM o)), NULL::timestamptz, 'not ready yet: still no ready_at');
SELECT is(t.mv((SELECT id FROM o), 'ready'), 'ready', 'the order is ready');
SELECT is((SELECT ready_at FROM public.orders WHERE id = (SELECT id FROM o)), now(), 'ready_at is the moment it became ready');
SELECT is((SELECT ready_at = (SELECT max(l.created_at) FROM public.order_status_log l
                              WHERE l.order_id = o2.id AND l.to_status = 'ready')
             FROM public.orders o2 WHERE o2.id = (SELECT id FROM o)), true,
          'and it matches the ready row of the status log');
UPDATE public.orders SET ready_at = now() - interval '1 hour' WHERE id = (SELECT id FROM o);   -- an older ready time
SELECT is(t.mv((SELECT id FROM o), 'delivered'), 'delivered', 'the order is delivered');
SELECT is((SELECT ready_at FROM public.orders WHERE id = (SELECT id FROM o)), now() - interval '1 hour',
          'delivering keeps ready_at as it was');
SELECT is(t.privs('django', 'orders') LIKE 'SELECT%', true, 'django reads orders, and with them ready_at');
SELECT is((SELECT count(*) FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = 'panel_orders' AND column_name = 'ready_at'), 1::bigint,
          'panel_orders exposes ready_at for Productividad');

SELECT * FROM finish();
ROLLBACK;
