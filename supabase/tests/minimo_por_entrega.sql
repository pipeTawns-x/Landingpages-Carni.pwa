-- minimo_por_entrega (migration 20261126000006_minimo_por_entrega.sql).
--
-- 20261128000001 replaced create_order_checkout with open_checkout_attempt (same signature and
-- checks, no pending order); these tests run against it.
-- create_order_checkout applies the store minimum of its delivery type, the rule of _create_order
-- (20261113000002:366-374): store_settings.min_order_pickup or min_order_delivery, compared with
-- the products (the lines, without shipping). shop_settings.order_min_mxn is no longer read; the
-- charge keeps the Stripe floors (10.00 MXN, 0.50 USD). Defaults: pickup 0, delivery 150.
-- Product 9971 (kg, tracked, 20 kg, 100 $/kg).

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_product(9971, 'Costilla M', 100, 'kg', ARRAY['money','weight'], 20, true);

-- One checkout as django: p_kg of 9971 at 100 $/kg, shipping, delivery type.
CREATE FUNCTION t.co_type(p_kg text, p_ship text, p_type text, p_phone text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(format(
        'SELECT public.open_checkout_attempt(%L::jsonb, %L::numeric, %L, NULL, %L, %L, NULL, %L, %L::jsonb, NULL, %L, %L)',
        jsonb_build_array(jsonb_build_object('product_id', 9971, 'sale_mode', 'weight', 'quantity_kg', p_kg,
                                             'unit_price', '100.00',
                                             'line_total_mxn', (p_kg::numeric * 100)::numeric(12,2)::text)),
        p_ship, 'MXN', 'Cliente M', p_phone, p_type,
        CASE WHEN p_type = 'delivery' THEN '{"street": "Calle 1"}' ELSE '{}' END, 'web', 'stripe'));
    PERFORM t.reset();
    RETURN v;
END $$;

SELECT is((SELECT min_order_pickup::text || '|' || min_order_delivery::text FROM public.store_settings), '0.00|150.00',
          'store minimums: pickup 0, delivery 150');

SELECT is(t.co_type('1', '0', 'pickup', '444 600 0001'), '',
          'a pickup order of $100 (under the delivery minimum) is accepted');
SELECT is(t.co_type('1', '0', 'delivery', '444 600 0002'), 'below_minimum_order',
          'a delivery order of $100 (under the delivery minimum of $150) is refused');
SELECT is(t.co_type('1', '60', 'delivery', '444 600 0003'), 'below_minimum_order',
          'shipping does not count toward the delivery minimum: $100 of products + $60 is refused');
SELECT is(t.co_type('1.5', '40', 'delivery', '444 600 0004'), '',
          'a delivery order of $150 of products is accepted');
SELECT is(t.co_type('0.3', '0', 'pickup', '444 600 0005'), '',
          'shop_settings.order_min_mxn no longer blocks: a $30 pickup is accepted (pickup minimum 0)');
SELECT is(t.co_type('0.05', '0', 'pickup', '444 600 0007'), 'below_minimum_order',
          'the Stripe floor still holds: a $5 card charge is refused');
SELECT is(t.privs('django', 'store_settings'), 'SELECT', 'django reads store_settings, and only reads it');

UPDATE public.store_settings SET min_order_pickup = 120;
SELECT is(t.co_type('1', '0', 'pickup', '444 600 0006'), 'below_minimum_order',
          'a pickup minimum set in store_settings applies to pickup ($100 < $120)');

SELECT * FROM finish();
ROLLBACK;
