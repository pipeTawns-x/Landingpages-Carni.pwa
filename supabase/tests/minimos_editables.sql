-- minimos_editables (migration 20261128000004_minimos_editables.sql).
--
-- Panel item 7 (Engram carni-mvp/prompt-tui-ronda-2): the minimum purchase per delivery type is
-- edited from the panel. Django has only SELECT on store_settings (20261126000006:228); it writes
-- through set_store_minimums (django only), which validates the amounts and records who changed
-- them. open_checkout_attempt reads the new value at once. Customers never write it. Product 9601+.

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_product(9601, 'Costilla M2', 100, 'kg', ARRAY['money','weight'], 20, true);

CREATE FUNCTION t.mins(p_pickup text, p_delivery text, p_who text DEFAULT 'dueña') RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(format('SELECT public.set_store_minimums(%L::numeric, %L::numeric, %L)', p_pickup, p_delivery, p_who));
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.co(p_kg text, p_type text, p_phone text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(format(
        'SELECT public.open_checkout_attempt(%L::jsonb, 0, %L, NULL, %L, %L, NULL, %L, %L::jsonb, NULL, %L, %L)',
        jsonb_build_array(jsonb_build_object('product_id', 9601, 'sale_mode', 'weight', 'quantity_kg', p_kg,
                                             'unit_price', '100.00',
                                             'line_total_mxn', (p_kg::numeric * 100)::numeric(12,2)::text)),
        'MXN', 'Cliente M2', p_phone, p_type,
        CASE WHEN p_type = 'delivery' THEN '{"street": "Calle 1"}' ELSE '{}' END, 'web', 'stripe'));
    PERFORM t.reset();
    RETURN v;
END $$;

-- ---------------------------------------------------------------- privileges
SELECT ok(t.can_exec('django', 'set_store_minimums(numeric, numeric, text)'), 'django can edit the minimums');
SELECT ok(NOT t.can_exec('anon', 'set_store_minimums(numeric, numeric, text)')
          AND NOT t.can_exec('authenticated', 'set_store_minimums(numeric, numeric, text)'), 'anon and customers cannot');
SELECT ok((SELECT prosecdef AND proconfig @> ARRAY['search_path=""'] FROM pg_proc WHERE proname = 'set_store_minimums'),
          'SECURITY DEFINER with an empty search_path');
SELECT is(t.privs('django', 'store_settings'), 'SELECT', 'django still only reads store_settings: it writes through the door');
SELECT is(t.col('store_settings', 'updated_by_staff'), 'text|NULL|', 'store_settings records the staff who changed it');

-- ---------------------------------------------------------------- editing
SELECT is(t.mins('50', '200'), '', 'the admin sets pickup 50 and delivery 200');
SELECT is((SELECT min_order_pickup::text || '|' || min_order_delivery::text || '|' || updated_by_staff
             FROM public.store_settings), '50.00|200.00|dueña', 'both are stored, with who changed them');
SELECT is(t.co('1.5', 'delivery', '444 610 0001'), 'below_minimum_order',
          'a delivery of $150 is now under the new $200 minimum');
SELECT is(t.co('2', 'delivery', '444 610 0002'), '', 'a delivery of $200 reaches it');
SELECT is(t.co('0.4', 'pickup', '444 610 0003'), 'below_minimum_order', 'a pickup of $40 is under the new $50');
SELECT is(t.co('0.5', 'pickup', '444 610 0004'), '', 'a pickup of $50 reaches it');
SELECT is(t.mins('0', '0'), '', 'zero means no minimum');
SELECT is(t.co('0.2', 'delivery', '444 610 0005'), '', 'a $20 delivery passes (the Stripe floor of $10 still holds)');

-- ---------------------------------------------------------------- refusals (nothing changes)
SELECT is(t.mins('-1', '150'), 'invalid_amount', 'a negative minimum is refused');
SELECT is(t.mins('NaN', '150'), 'invalid_amount', 'NaN is refused');
SELECT is(t.mins('10.005', '150'), 'invalid_amount', 'below the cent is refused');
SELECT is(t.mins(NULL, '150'), 'invalid_amount', 'a missing minimum is refused');
SELECT is(t.mins('0', '20000.01'), 'invalid_amount', 'above the shop maximum order is refused');
SELECT is(t.mins('0', '150', '   '), 'invalid_staff_ref', 'who changed it is required');
SELECT is((SELECT min_order_pickup::text || '|' || min_order_delivery::text FROM public.store_settings), '0.00|0.00',
          'every refused call left the minimums as they were');

-- ---------------------------------------------------------------- customers never write it
SELECT t.mk_user('00000000-0000-0000-0000-00000000c601', 'Cliente Seis');
SELECT t.as_user('00000000-0000-0000-0000-00000000c601');
UPDATE public.store_settings SET min_order_delivery = 1;
SELECT t.reset();
SELECT is((SELECT min_order_delivery::text FROM public.store_settings), '0.00', 'a customer UPDATE changes nothing (RLS)');
SELECT is(t.code($$SET LOCAL ROLE django; UPDATE public.store_settings SET min_order_delivery = 1$$), '42501',
          'django cannot write the table directly');
RESET ROLE;

SELECT * FROM finish();
ROLLBACK;
