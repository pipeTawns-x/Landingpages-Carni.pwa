-- pedido_de_checkout (migration 20261126000003_pedido_de_checkout.sql).
--
-- Rules: docs/contratos/pagos-y-entrega.md section 2.5 (transaction 1: pending order + reservation
-- + open payment) and section 9 point 9 (lines closed by Django, stored without re-quoting).
-- Products (ids 9900+): 9901 arrachera (kg, tracked, 10 kg), 9902 chorizo (piece, tracked,
-- 20 pieces), 9903 inactive.

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_product(9901, 'Arrachera K', 400, 'kg', ARRAY['money','weight'], 10, true);
SELECT t.mk_product(9902, 'Chorizo K', 30, 'piece', ARRAY['pieces'], 20, true, 'piece');
SELECT t.mk_product(9903, 'Inactivo K', 100);
UPDATE public.products SET is_active = false WHERE id = 9903;

-- One call as django. p_lines and the rest as text so each test reads as one line.
CREATE FUNCTION t.co(p_lines text, p_ship text DEFAULT '0', p_cur text DEFAULT 'MXN', p_fx text DEFAULT NULL,
                     p_phone text DEFAULT '444 123 4567', p_name text DEFAULT 'Cliente K',
                     p_channel text DEFAULT 'web')
RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(format(
        'SELECT public.create_order_checkout(%L::jsonb, %L::numeric, %L, %L::numeric, %L, %L, NULL, %L, NULL, NULL, %L, %L)',
        p_lines, p_ship, p_cur, p_fx, p_name, p_phone, 'pickup', p_channel, 'stripe'));
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.co_value(p_lines text, p_ship text DEFAULT '0', p_cur text DEFAULT 'MXN', p_fx text DEFAULT NULL)
RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE
    v jsonb;
BEGIN
    PERFORM t.as_django();
    EXECUTE format(
        'SELECT public.create_order_checkout(%L::jsonb, %L::numeric, %L, %L::numeric, %L, %L, NULL, %L, NULL, NULL, %L, %L)',
        p_lines, p_ship, p_cur, p_fx, 'Cliente K', '444 999 0000', 'pickup', 'web', 'stripe') INTO v;
    PERFORM t.reset();
    RETURN v;
END $$;

-- The plan of the landing offers query (escaparate.ofertas_vigentes), one line per row.
CREATE FUNCTION t.explain_offers() RETURNS SETOF text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    FOR v IN EXPLAIN SELECT pr.id FROM public.product_promotions pr
             WHERE pr.is_active AND pr.starts_at <= now() AND pr.ends_at > now()
             ORDER BY pr.ends_at, pr.id LOOP
        RETURN NEXT v;
    END LOOP;
END $$;

-- ---------------------------------------------------------------- privileges
SELECT ok(NOT t.can_exec('anon', 'create_order_checkout(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text)'),
          'anon cannot create a checkout order');
SELECT ok(NOT t.can_exec('authenticated', 'create_order_checkout(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text)'),
          'a signed-in customer cannot call it directly');
SELECT ok(t.can_exec('django', 'create_order_checkout(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text)'),
          'django can');
SELECT ok((SELECT prosecdef AND proconfig @> ARRAY['search_path=""'] FROM pg_proc WHERE proname = 'create_order_checkout'),
          'SECURITY DEFINER with an empty search_path');

-- ---------------------------------------------------------------- the happy path
CREATE TEMP TABLE r AS SELECT t.co_value(
    '[{"product_id": 9901, "sale_mode": "weight", "quantity_kg": "1.500", "unit_price": "400.00", "line_total_mxn": "600.00"},
      {"product_id": 9902, "sale_mode": "pieces", "pieces": 4, "quantity_kg": "0.400", "unit_price": "30.00", "line_total_mxn": "120.00", "note": "delgados"}]',
    '49.00') AS v;
SELECT is((SELECT v ->> 'total_mxn' FROM r), '769.00', 'the total is the sum of the closed lines plus shipping');
SELECT is((SELECT (v ->> 'amount_minor')::bigint FROM r), 76900::bigint, 'the charge is the total in cents');
SELECT is((SELECT v ->> 'currency' FROM r), 'mxn', 'the charge currency is lowercase');
SELECT ok((SELECT (v ->> 'public_ref') ~ '^[0-9A-HJKMNP-TV-Z]{8}$' FROM r), 'it returns the public reference');
SELECT is((SELECT v ->> 'public_ref' FROM r),
          (SELECT public_ref FROM public.orders WHERE id = (SELECT (v ->> 'order_id')::uuid FROM r)),
          'the returned public_ref is the one of the order, ready for success_url before the session exists');
SELECT is((SELECT status || '|' || payment_method || '|' || channel FROM public.orders WHERE id = (SELECT (v ->> 'order_id')::uuid FROM r)),
          'pending|tarjeta|web', 'the order is pending, paid by card, from the web');
SELECT is((SELECT count(*) FROM public.order_items WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM r)), 2::bigint,
          'both lines are stored');
SELECT is((SELECT subtotal FROM public.order_items WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM r) AND product_id = 9901),
          600.00::numeric, 'a line keeps the price Django closed, not a new quote');
SELECT is((SELECT string_agg(product_id || ':' || qty, ',' ORDER BY product_id) FROM public.stock_reservations
            WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM r)), '9901:1.500,9902:4.000',
          'the stock is reserved: 1.5 kg and 4 pieces');
SELECT ok((SELECT abs(extract(epoch FROM (v ->> 'expires_at')::timestamptz - now()) - 1800) < 5 FROM r),
          'the reservation lasts checkout_minutes (30)');
SELECT is((SELECT status || '|' || amount_minor FROM public.order_payments WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM r)),
          'open|76900', 'the payment is open for the same amount');
SELECT is((SELECT (v ->> 'checkout_minutes')::integer FROM r), 30,
          'it returns checkout_minutes, so Django counts the session from its creation');

-- ---------------------------------------------------------------- the deadline sent to Stripe (J1)
-- "expires_at va entre 30 minutos y 24 horas desde que se crea la sesión. Usa 30 minutos y alinea
-- la reserva de stock con ese mismo plazo." Django computes the deadline right before the call;
-- attach_checkout_session stores it and moves the open reservations to it.
CREATE FUNCTION t.attach(p_order uuid, p_session text, p_at timestamptz) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(format('SELECT public.attach_checkout_session(%L::uuid, %L, %L::timestamptz)', p_order, p_session, p_at));
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE TEMP TABLE dl AS SELECT date_trunc('second', now()) + interval '32 minutes 1 second' AS at;
SELECT is(t.attach((SELECT (v ->> 'order_id')::uuid FROM r), 'cs_k_1', (SELECT at FROM dl)), '',
          'django attaches the session with its deadline');
SELECT is((SELECT expires_at FROM public.order_payments WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM r)),
          (SELECT at FROM dl), 'the payment keeps the deadline sent to Stripe');
SELECT is((SELECT count(*) FILTER (WHERE expires_at = (SELECT at FROM dl)) || '/' || count(*)
             FROM public.stock_reservations
            WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM r) AND consumed_at IS NULL AND released_at IS NULL),
          '2/2', 'every open reservation ends at that same deadline');
SELECT is(t.attach((SELECT (v ->> 'order_id')::uuid FROM r), 'cs_k_1', (SELECT at FROM dl)), '',
          'the same session again is a no-op');

-- USD
CREATE TEMP TABLE u AS SELECT t.co_value(
    '[{"product_id": 9901, "sale_mode": "weight", "quantity_kg": "1", "unit_price": "400.00", "line_total_mxn": "400.00"}]',
    '0', 'USD', '18.6100') AS v;
SELECT is((SELECT v ->> 'total_usd' FROM u), '21.49', 'USD: 400 / 18.61 = 21.49');
SELECT is((SELECT (v ->> 'amount_minor')::bigint FROM u), 2149::bigint, 'and is charged in USD cents');
SELECT is(t.attach((SELECT (v ->> 'order_id')::uuid FROM u), 'cs_k_2', now() + interval '25 hours'), 'invalid_expiry',
          'a deadline beyond 24 hours is refused');
SELECT is(t.attach((SELECT (v ->> 'order_id')::uuid FROM u), 'cs_k_2', now() - interval '1 second'), 'invalid_expiry',
          'a deadline in the past is refused');
SELECT is((SELECT session_id IS NULL FROM public.order_payments WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM u)), true,
          'a refused attach stores nothing');

-- ---------------------------------------------------------------- refusals
SELECT is(t.co('[{"product_id": 9901, "sale_mode": "weight", "quantity_kg": "1", "unit_price": "400.00", "line_total_mxn": "400.00"}]', '0', 'USD', NULL),
          'invalid_currency', 'USD without a rate is refused');
SELECT is(t.co('[{"product_id": 9902, "sale_mode": "weight", "quantity_kg": "1", "unit_price": "30.00", "line_total_mxn": "300.00"}]'),
          'sale_mode_not_allowed', 'a piece-only product refuses weight');
SELECT is(t.co('[{"product_id": 9903, "sale_mode": "weight", "quantity_kg": "1", "unit_price": "100.00", "line_total_mxn": "100.00"}]'),
          'product_not_found', 'an inactive product is refused');
SELECT is(t.co('[{"product_id": 9901, "sale_mode": "weight", "quantity_kg": "0.02", "unit_price": "400.00", "line_total_mxn": "8.00"}]'),
          'below_minimum_order', 'below the Stripe floor (10 MXN) is refused (20261126000006: the store minimum lives in store_settings)');
SELECT is(t.co('[{"product_id": 9901, "sale_mode": "weight", "quantity_kg": "9", "unit_price": "4000.00", "line_total_mxn": "36000.00"}]'),
          'above_maximum_order', 'above the shop maximum (20 000 MXN) is refused');
SELECT is(t.co('[{"product_id": 9902, "sale_mode": "pieces", "pieces": 4, "quantity_kg": "31", "unit_price": "30.00", "line_total_mxn": "120.00"}]'),
          'line_too_heavy', 'a pieces line above 30 kg is refused');
SELECT is(t.co('[{"product_id": 9901, "sale_mode": "weight", "quantity_kg": "NaN", "unit_price": "400.00", "line_total_mxn": "400.00"}]'),
          'invalid_items', 'a NaN quantity is refused');
SELECT is(t.co('[{"product_id": 9901, "sale_mode": "weight", "quantity_kg": "uno", "unit_price": "400.00", "line_total_mxn": "400.00"}]'),
          'invalid_items', 'a quantity that is not a number is refused');
SELECT is(t.co('[{"product_id": 9901, "sale_mode": "weight", "quantity_kg": "1", "unit_price": "400.00", "line_total_mxn": "-1"}]'),
          'invalid_items', 'a negative line total is refused');
SELECT is(t.co('[{"product_id": 9901, "sale_mode": "weight", "quantity_kg": "1", "unit_price": "400.001", "line_total_mxn": "400.00"}]'),
          'invalid_items', 'a price below the cent is refused');
SELECT is(t.co('[]'), 'invalid_items', 'an empty cart is refused');
SELECT is(t.co((SELECT jsonb_agg(jsonb_build_object('product_id', 9901, 'sale_mode', 'weight', 'quantity_kg', '0.01',
                                                    'unit_price', '400.00', 'line_total_mxn', '4.00'))::text
                  FROM generate_series(1, 51))),
          'invalid_items', 'more than 50 lines are refused');
SELECT is(t.co('[{"product_id": 9901, "sale_mode": "weight", "quantity_kg": "1", "unit_price": "400.00", "line_total_mxn": "400.00"}]', '-5'),
          'invalid_items', 'negative shipping is refused');
SELECT is(t.co('[{"product_id": 9901, "sale_mode": "weight", "quantity_kg": "1", "unit_price": "400.00", "line_total_mxn": "400.00"}]', '0', 'MXN', NULL, NULL),
          'invalid_customer_phone', 'a guest without a phone is refused');
SELECT is(t.co('[{"product_id": 9901, "sale_mode": "weight", "quantity_kg": "1", "unit_price": "400.00", "line_total_mxn": "400.00"}]', '0', 'MXN', NULL, '444 123 4567', '  '),
          'invalid_customer_name', 'a blank name is refused');
SELECT is(t.co('[{"product_id": 9901, "sale_mode": "weight", "quantity_kg": "1", "unit_price": "400.00", "line_total_mxn": "400.00"}]', '0', 'MXN', NULL, '444 123 4567', 'Cliente K', 'mostrador'),
          'invalid_channel', 'the counter does not use Checkout');
SELECT is(t.co('[{"product_id": 9901, "sale_mode": "weight", "quantity_kg": "20", "unit_price": "400.00", "line_total_mxn": "8000.00"}]'),
          'insufficient_stock', 'more than the free stock is refused before any payment');
SELECT is((SELECT count(*) FROM public.orders o JOIN public.order_items i ON i.order_id = o.id
            WHERE i.product_id = 9901 AND i.subtotal = 8000.00), 0::bigint,
          'a refused checkout leaves no order behind');

-- The pending cap per phone (3), shared with create_order_web.
SELECT is(t.co('[{"product_id": 9902, "sale_mode": "pieces", "pieces": 2, "quantity_kg": "0", "unit_price": "30.00", "line_total_mxn": "60.00"}]', '0', 'MXN', NULL, '444 555 0001')
          || t.co('[{"product_id": 9902, "sale_mode": "pieces", "pieces": 2, "quantity_kg": "0", "unit_price": "30.00", "line_total_mxn": "60.00"}]', '0', 'MXN', NULL, '444 555 0001')
          || t.co('[{"product_id": 9902, "sale_mode": "pieces", "pieces": 2, "quantity_kg": "0", "unit_price": "30.00", "line_total_mxn": "60.00"}]', '0', 'MXN', NULL, '444-555-0001'),
          '', 'three pending orders for one phone are accepted');
SELECT is(t.co('[{"product_id": 9902, "sale_mode": "pieces", "pieces": 2, "quantity_kg": "0", "unit_price": "30.00", "line_total_mxn": "60.00"}]', '0', 'MXN', NULL, '(444) 555 0001'),
          'too_many_pending', 'the fourth is too_many_pending, whatever the phone format');

-- ---------------------------------------------------------------- landing offers index
SELECT is((SELECT pg_get_indexdef('public.idx_product_promotions_running'::regclass)),
          'CREATE INDEX idx_product_promotions_running ON public.product_promotions USING btree (ends_at, id) WHERE is_active',
          'the running-offers index is (ends_at, id) over active promotions');
-- 40 non-overlapping weekly promotions per seed product: most expired, a few running or future.
INSERT INTO public.product_promotions (product_id, kind, value, starts_at, ends_at, is_active)
SELECT p.id, 'percent', 10, now() + (w * 7 - 266) * interval '1 day', now() + (w * 7 - 259) * interval '1 day', true
FROM public.products p, generate_series(0, 39) w
WHERE p.id < 9000;
ANALYZE public.product_promotions;
SET LOCAL enable_seqscan = off;
CREATE TEMP TABLE plan AS SELECT string_agg(line, E'\n') AS txt FROM t.explain_offers() AS line;
SELECT matches((SELECT txt FROM plan), 'idx_product_promotions_running',
               'the landing offers query uses the running-offers index');
-- With 2 120 rows the planner may prefer a bitmap scan plus a small sort; the ordered path exists.
SET LOCAL enable_bitmapscan = off;
CREATE TEMP TABLE plan2 AS SELECT string_agg(line, E'\n') AS txt FROM t.explain_offers() AS line;
SELECT ok((SELECT txt ~ 'Index Scan using idx_product_promotions_running' AND txt !~ 'Sort' FROM plan2),
          'an ordered index scan serves ORDER BY ends_at, id without a sort');
RESET enable_bitmapscan;
RESET enable_seqscan;

SELECT * FROM finish();
ROLLBACK;
