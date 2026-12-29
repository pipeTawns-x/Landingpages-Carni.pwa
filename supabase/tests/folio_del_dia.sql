-- folio_del_dia (migration 20261229000003_folio_del_dia.sql).
--
-- The number of an order is 1, 2, 3… and starts again every day of the store, which changes at
-- midnight in Mexico City and not in UTC. The trigger gives it: a number sent by whoever inserts is
-- ignored, and nobody but the trigger reaches the counter. The two-sales-at-once case needs two
-- sessions and lives in folio_del_dia_bloqueo.sh. Product 9992.

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_product(9992, 'Bistec F', 200, 'kg', ARRAY['money','weight'], 100, true);

-- One order at a given moment, straight in the table; `p_sent` is the number the insert asks for.
CREATE FUNCTION t.at(p_moment timestamptz, p_sent integer DEFAULT NULL) RETURNS integer LANGUAGE sql AS $$
    INSERT INTO public.orders (status, channel, customer_name, delivery_type, total, created_at, daily_number)
    VALUES ('confirmed', 'mostrador', 'Cliente F', 'pickup', 100, p_moment, p_sent) RETURNING daily_number
$$;

SELECT is(t.col('orders', 'daily_number'), 'integer|NULL|', 'orders.daily_number is a nullable integer');

SELECT is(t.at('2030-05-10 09:00-06'), 1, 'the first order of a day is number 1');
SELECT is(t.at('2030-05-10 09:05-06'), 2, 'the next one is number 2');
SELECT is(t.at('2030-05-10 23:59:59-06'), 3, 'one second before midnight it is still the same day');
SELECT is(t.at('2030-05-11 00:00-06'), 1, 'at midnight in Mexico City the numbers start again');
SELECT is(t.at('2030-05-11 05:30+00'), 4, 'and not at midnight in UTC: that moment is still the day before');
SELECT is(t.at('2030-05-11 08:00-06', 77), 2, 'a number sent by whoever inserts is ignored');

SAVEPOINT a_sale_that_fails;
SELECT t.at('2030-05-11 08:05-06') AS lost \gset
ROLLBACK TO SAVEPOINT a_sale_that_fails;
SELECT is(t.at('2030-05-11 08:06-06') || ' ' || :'lost', '3 3', 'a sale that fails gives its number back: the day has no holes');

SELECT is(t.code($$UPDATE public.orders SET daily_number = 1 WHERE created_at = '2030-05-10 09:05-06'$$), '23505',
          'two orders of one day never share a number');

-- Through the door of the counter, as Django calls it.
SELECT t.as_django();
SELECT public.create_order_staff('[{"product_id": 9992, "mode": "weight", "amount": "1"}]', 'Cliente F') AS f1 \gset
SELECT public.create_order_staff('[{"product_id": 9992, "mode": "weight", "amount": "1"}]', 'Cliente F') AS f2 \gset
SELECT is((SELECT b.daily_number - a.daily_number FROM public.panel_orders a, public.panel_orders b
            WHERE a.order_id = :'f1' AND b.order_id = :'f2'), 1,
          'two sales of the counter take consecutive numbers, and django reads them in panel_orders');
SELECT is(t.code('SELECT last_number FROM public.order_daily_numbers'), '42501', 'django cannot read the counter');
SELECT t.reset();

SELECT is(t.privs('anon', 'order_daily_numbers'), '', 'anon has nothing on the counter');
SELECT is(t.privs('authenticated', 'order_daily_numbers'), '', 'nor has a customer');
SELECT is((SELECT relrowsecurity FROM pg_class WHERE oid = 'public.order_daily_numbers'::regclass), true,
          'and the counter has row level security');
SELECT is(t.can_exec('authenticated', '_orders_daily_number()'), false, 'nobody calls the trigger function');

SELECT * FROM finish();
ROLLBACK;
