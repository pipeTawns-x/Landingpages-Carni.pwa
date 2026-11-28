-- usd_redondeo (migration 20261126000004_usd_redondeo.sql).
--
-- One USD rounding everywhere: half up to the cent, round(total_mxn / house_rate, 2), the rule of
-- create_order_checkout and of Django's checkout_total. quote_line and quote_cart used ceil.
-- Example of the request: $400.00 at house rate 18.2378 (18.61 with a 2 % buffer) is 21.93, not 21.94.
-- Product 9951 (kg, 400 $/kg), 9952 (kg, 100 $/kg).

BEGIN;
SELECT * FROM no_plan();

SELECT t.set_fx(0, 18.61, 2.00);
SELECT t.mk_product(9951, 'Lomo U', 400);
SELECT t.mk_product(9952, 'Molida U', 100);

SELECT is((SELECT f.house_rate FROM public.current_fx f), 18.2378::numeric,
          'the house rate of the example is 18.2378');
SELECT is(public.quote_cart('[{"product_id": 9951, "mode": "weight", "amount": "1"}]'::jsonb, 'USD') ->> 'total_usd',
          '21.93', 'quote_cart: $400.00 at 18.2378 is 21.93 USD (half up), not 21.94 (ceil)');
SELECT is(public.quote_cart('[{"product_id": 9951, "mode": "weight", "amount": "1"}]'::jsonb, 'USD') #>> '{lines,0,line_total_usd}',
          '21.93', 'quote_line: the line in USD rounds the same way');
-- 300.00 / 18.2378 = 16.4493...: both rules give 16.45, half up must keep it.
SELECT is(public.quote_cart('[{"product_id": 9952, "mode": "weight", "amount": "3"}]'::jsonb, 'USD') ->> 'total_usd',
          '16.45', 'a value whose third decimal is above 5 still rounds up');
-- Money in USD is exact and is not converted twice.
SELECT is(public.quote_cart('[{"product_id": 9951, "mode": "money", "amount": "10", "currency": "USD"}]'::jsonb, 'USD') ->> 'total_usd',
          '10.00', 'an amount asked in USD stays exact');
-- Two lines: 400 + 300 = 700 MXN -> 38.3818... -> 38.38 (one rounding of the sum, not per line).
SELECT is(public.quote_cart('[{"product_id": 9951, "mode": "weight", "amount": "1"},
                              {"product_id": 9952, "mode": "weight", "amount": "3"}]'::jsonb, 'USD') ->> 'total_usd',
          '38.38', 'the cart rounds its sum once');

-- The stored order: create_order_staff goes through _create_order -> quote_cart (create_order_web,
-- the caller this test used before, was removed by 20261128000006; the core it tested is the same).
CREATE TEMP TABLE w (id uuid);
GRANT ALL ON w TO django;
SELECT t.as_django();
INSERT INTO w SELECT public.create_order_staff('[{"product_id": 9951, "mode": "weight", "amount": "1"}]'::jsonb,
                                               'Cliente U', '444 777 0000', 'pickup', '{}'::jsonb, NULL,
                                               'mostrador', 'USD', 'efectivo', 'staff-u');
SELECT t.reset();
SELECT is((SELECT o.total_usd FROM public.orders o JOIN w ON w.id = o.id), 21.93::numeric,
          '_create_order stores total_usd 21.93');
SELECT is((SELECT o.total_usd = round(o.total / o.fx_rate_used, 2) FROM public.orders o JOIN w ON w.id = o.id), true,
          'the stored USD total is round(total_mxn / rate, 2), like create_order_checkout');

SELECT * FROM finish();
ROLLBACK;
