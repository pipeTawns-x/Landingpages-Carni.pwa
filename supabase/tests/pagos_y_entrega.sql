-- pagos_y_entrega (migration 20261126000002_pagos_y_entrega.sql).
--
-- Rules: docs/contratos/pagos-y-entrega.md sections 2.6, 5 and 6. Products (ids 9800+):
-- 9801 arrachera (kg, tracked, 5 kg), 9805 pierna (source, 10 kg), 9806 bistec de pierna (kg,
-- source 9805, no own stock). Card data never appears: payments carry ids and amounts only.
--
-- 20261128000001_pedido_nace_pagado.sql retired the pending order of this migration (Eduardo's
-- rule 1): stock_reservations, reserve_order_stock, open_order_payment, attach_checkout_session,
-- confirm_order_payment, expire_order_payment and abandon_order_payment are gone, and their tests
-- with them (the attempt doors are tested in supabase/tests/pedido_nace_pagado.sql). What this
-- migration still owns is tested here: public_ref, shop_settings, order_payments, payment_events,
-- settle_refund and the delivery code. A paid order now comes from complete_checkout_attempt.

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_product(9801, 'Arrachera R', 400, 'kg', ARRAY['money','weight'], 5, true);
SELECT t.mk_product(9805, 'Pierna R', 150, 'kg', ARRAY['money','weight'], 10, true);
SELECT t.mk_product(9806, 'Bistec de pierna R', 190);
UPDATE public.products SET source_product_id = 9805 WHERE id = 9806;

CREATE FUNCTION t.stock(p_id int) RETURNS numeric LANGUAGE sql STABLE SECURITY DEFINER AS $$
    SELECT stock FROM public.products WHERE id = p_id
$$;
CREATE FUNCTION t.order_of(p_product int, p_kg text) RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE
    v_id uuid;
BEGIN
    PERFORM t.as_django();
    v_id := public.create_order_staff(
        jsonb_build_array(jsonb_build_object('product_id', p_product, 'mode', 'weight', 'amount', p_kg)),
        'Cliente de pagos');
    PERFORM t.reset();
    RETURN v_id;
END $$;
-- Run as django; '' or the error code.
CREATE FUNCTION t.dj(p_sql text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(p_sql);
    PERFORM t.reset();
    RETURN v;
END $$;
-- Run as django and return the value of a text-returning door.
CREATE FUNCTION t.djv(p_sql text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    EXECUTE p_sql INTO v;
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.status(p_order uuid) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT status FROM public.orders WHERE id = p_order
$$;
CREATE FUNCTION t.pay_status(p_order uuid) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT status FROM public.order_payments WHERE order_id = p_order
$$;
-- A paid order, the only way one exists now: attempt, session, signed webhook.
CREATE FUNCTION t.paid_order(p_product int, p_kg text, p_session text) RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE
    v_a jsonb;
    v_r jsonb;
BEGIN
    PERFORM t.as_django();
    v_a := public.open_checkout_attempt(
        jsonb_build_array(jsonb_build_object(
            'product_id', p_product, 'sale_mode', 'weight', 'quantity_kg', p_kg, 'unit_price', '150.00',
            'line_total_mxn', (p_kg::numeric * 150)::numeric(12,2)::text)),
        0, 'MXN', NULL, 'Cliente de pagos', '444 800 0000', NULL, 'pickup', NULL, NULL, 'web', 'stripe');
    PERFORM public.attach_checkout_attempt_session((v_a ->> 'attempt_id')::uuid, p_session, now() + interval '30 minutes');
    v_r := public.complete_checkout_attempt('evt_' || p_session, p_session, (v_a ->> 'attempt_id')::uuid,
                                    (v_a ->> 'amount_minor')::bigint, 'mxn', 'pi_' || p_session);
    PERFORM t.reset();
    RETURN (v_r ->> 'order_id')::uuid;
END $$;

-- ---------------------------------------------------------------- shape, RLS and privileges
SELECT is((SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relrowsecurity
              AND c.relname IN ('shop_settings', 'order_payments', 'payment_events', 'order_delivery_codes')), 4::bigint,
          'RLS is enabled on the four tables of this migration that remain');
SELECT is(t.privs('anon', 'order_payments') || t.privs('anon', 'payment_events')
          || t.privs('anon', 'order_delivery_codes') || t.privs('anon', 'shop_settings'), '',
          'anon holds no privilege on them');
SELECT is(t.privs('authenticated', 'order_payments') || t.privs('authenticated', 'payment_events')
          || t.privs('authenticated', 'order_delivery_codes') || t.privs('authenticated', 'shop_settings'), '',
          'a signed-in customer holds no privilege on them');
SELECT is(t.privs('django', 'order_payments'), 'SELECT', 'django only reads order_payments');
SELECT is(t.privs('django', 'order_delivery_codes'), 'SELECT', 'django only reads delivery codes');
SELECT is(t.privs('django', 'shop_settings'), 'SELECT,UPDATE', 'django reads and edits shop_settings');
SELECT is(t.seq_privs('anon', 'order_payments_id_seq') || t.seq_privs('authenticated', 'order_payments_id_seq'),
          '', 'no sequence privilege for anon or customers');
SELECT is(t.code($$SET LOCAL ROLE anon; SELECT count(*) FROM public.order_delivery_codes$$), '42501',
          'anon reading delivery codes is refused');
RESET ROLE;
SELECT is((SELECT count(*) FROM pg_proc p
            WHERE p.pronamespace = 'public'::regnamespace
              AND p.proname IN ('record_payment_event', 'settle_refund', 'issue_delivery_code', 'redeem_delivery_code')
              AND p.prosecdef AND p.proconfig @> ARRAY['search_path=""']), 4::bigint,
          'the four remaining doors are SECURITY DEFINER with an empty search_path');
SELECT is((SELECT count(*) FROM unnest(ARRAY[
              'record_payment_event(text, text, uuid)', 'settle_refund(uuid)',
              'issue_delivery_code(uuid, bytea, bytea, timestamptz)',
              'redeem_delivery_code(uuid, bytea, text, text)', '_order_stock_needs(uuid)']) s
            WHERE t.can_exec('anon', s) OR t.can_exec('authenticated', s)), 0::bigint,
          'anon and customers can execute none of the doors nor the split helper');
SELECT is((SELECT count(*) FROM unnest(ARRAY[
              'record_payment_event(text, text, uuid)', 'settle_refund(uuid)',
              'redeem_delivery_code(uuid, bytea, text, text)']) s
            WHERE t.can_exec('django', s)), 3::bigint, 'django can execute the doors');

-- ---------------------------------------------------------------- public_ref and settings
CREATE TEMP TABLE o (k text PRIMARY KEY, id uuid);
GRANT SELECT ON o TO django;
INSERT INTO o VALUES ('ref', t.order_of(9801, '0.5'));
SELECT ok((SELECT public_ref ~ '^[0-9A-HJKMNP-TV-Z]{8}$' FROM public.orders WHERE id = (SELECT id FROM o WHERE k = 'ref')),
          'a new order gets an 8-symbol Crockford public_ref');
SELECT is(t.code($$UPDATE public.orders SET public_ref = 'ILOU0000' WHERE id = (SELECT id FROM o WHERE k = 'ref')$$),
          '23514', 'public_ref refuses I, L, O and U');
SELECT is(t.code($$UPDATE public.shop_settings SET checkout_minutes = 29$$), '23514',
          'checkout_minutes below 30 is refused');
SELECT is(t.code($$UPDATE public.shop_settings SET order_max_mxn = 'NaN'$$), '23514',
          'a NaN money limit is refused');
SELECT is(t.code($$INSERT INTO public.shop_settings (id) VALUES (false)$$), '23514',
          'shop_settings holds one row');
SELECT is(t.dj(format('SELECT public.set_order_status(%L, %L, %L)', (SELECT id FROM o WHERE k = 'ref'), 'cancelled', 't')), '',
          'the probe order is cancelled');

-- The source path goes through the same split rule.
INSERT INTO o VALUES ('s', t.order_of(9806, '2'));
SELECT is(t.dj(format('SELECT public.set_order_status(%L, %L, %L)', (SELECT id FROM o WHERE k = 's'), 'confirmed', 't')), '',
          'an order of a product with a source confirms');
SELECT is(t.stock(9805), 8.000::numeric, 'the source gives exactly the 2 kg sold');
SELECT is((SELECT via_product_id FROM public.stock_movements
            WHERE order_id = (SELECT id FROM o WHERE k = 's') AND reason = 'sale'), 9806,
          'the sale row on the source names the product sold');
SELECT is(t.dj(format('SELECT public.set_order_status(%L, %L, %L)', (SELECT id FROM o WHERE k = 's'), 'cancelled', 't')), '',
          'cancelling the confirmed order');
SELECT is(t.stock(9805), 10.000::numeric, 'the 2 kg go back to the source');

-- ---------------------------------------------------------------- payments (section 2.6, born paid)
INSERT INTO o VALUES ('r', t.paid_order(9805, '2', 'cs_test_r'));
SELECT is(t.status((SELECT id FROM o WHERE k = 'r')) || '|' || t.pay_status((SELECT id FROM o WHERE k = 'r')),
          'confirmed|paid', 'a paid webhook gives a confirmed order with a paid payment');
SELECT is((SELECT count(*) FROM public.payment_events WHERE event_id = 'evt_cs_test_r'), 1::bigint,
          'the event is kept so a retry has no effect');

-- A refund owed: the Stripe refund door is round 2; here the row is set by hand to prove settle_refund.
INSERT INTO o VALUES ('u', t.paid_order(9801, '2', 'cs_test_u'));
UPDATE public.order_payments SET status = 'refund_pending' WHERE order_id = (SELECT id FROM o WHERE k = 'u');
SELECT is(t.djv(format('SELECT public.settle_refund(%L)', (SELECT id FROM o WHERE k = 'u'))), 'refunded',
          'settling the refund');
SELECT is(t.djv(format('SELECT public.settle_refund(%L)', (SELECT id FROM o WHERE k = 'u'))), 'not_pending',
          'settling twice has no effect');

-- A pending staff order, for the code tests below.
INSERT INTO o VALUES ('q', t.order_of(9805, '1'));

-- ---------------------------------------------------------------- delivery code (section 6)
SELECT is(t.dj(format('SELECT public.issue_delivery_code(%L, %L, %L, now() + interval %L)', (SELECT id FROM o WHERE k = 'q'),
                      sha256('x'), '\x00112233445566778899aabbccddeeff', '1 day')),
          'order_not_payable', 'a pending order gets no code');
SELECT is(t.dj(format('SELECT public.issue_delivery_code(%L, %L, %L, now() + interval %L)', (SELECT id FROM o WHERE k = 'r'),
                      sha256('123456'), '\x00112233445566778899aabbccddeeff', '1 day')), '',
          'a paid order gets a code');
SELECT is(t.code($$INSERT INTO public.order_delivery_codes (order_id, code_hmac, nonce, expires_at)
                   VALUES ((SELECT id FROM o WHERE k = 'q'), '\x01', '\x00112233445566778899aabbccddeeff', now())$$),
          '23514', 'a stored code must be a 32-byte HMAC, never a short plain code');
SELECT is(t.djv(format('SELECT public.redeem_delivery_code(%L, %L, %L, %L)::text', (SELECT id FROM o WHERE k = 'r'),
                       sha256('123456'), 'mostrador', 'counter')),
          '{"result": "not_ready"}', 'a confirmed order is not ready to hand over');
SELECT is(t.dj(format('SELECT public.set_order_status(%L, %L, %L)', (SELECT id FROM o WHERE k = 'r'), 'preparing', 't'))
          || t.dj(format('SELECT public.set_order_status(%L, %L, %L)', (SELECT id FROM o WHERE k = 'r'), 'ready', 't')), '',
          'the order moves to preparing and ready');
SELECT is(t.djv(format('SELECT public.redeem_delivery_code(%L, %L, %L, %L)::text', (SELECT id FROM o WHERE k = 'r'),
                       sha256('000000'), 'mostrador', 'counter')),
          '{"result": "wrong", "attempts_left": 4}', 'a wrong code says 4 attempts left');
SELECT is((SELECT attempts FROM public.order_delivery_codes WHERE order_id = (SELECT id FROM o WHERE k = 'r')),
          1::smallint, 'and the failed attempt is stored');
SELECT is(t.djv(format('SELECT public.redeem_delivery_code(%L, %L, %L, %L)::text', (SELECT id FROM o WHERE k = 'r'),
                       sha256('000000'), 'mostrador', 'counter')) || t.djv(format('SELECT public.redeem_delivery_code(%L, %L, %L, %L)::text', (SELECT id FROM o WHERE k = 'r'),
                       sha256('000000'), 'mostrador', 'counter')) || t.djv(format('SELECT public.redeem_delivery_code(%L, %L, %L, %L)::text', (SELECT id FROM o WHERE k = 'r'),
                       sha256('000000'), 'mostrador', 'counter')),
          '{"result": "wrong", "attempts_left": 3}{"result": "wrong", "attempts_left": 2}{"result": "wrong", "attempts_left": 1}',
          'attempts 2 to 4 count down');
SELECT is(t.djv(format('SELECT public.redeem_delivery_code(%L, %L, %L, %L)::text', (SELECT id FROM o WHERE k = 'r'),
                       sha256('000000'), 'mostrador', 'counter')),
          '{"result": "wrong", "attempts_left": 0}', 'the fifth wrong code leaves none');
SELECT is(t.djv(format('SELECT public.redeem_delivery_code(%L, %L, %L, %L)::text', (SELECT id FROM o WHERE k = 'r'),
                       sha256('123456'), 'mostrador', 'counter')),
          '{"result": "locked"}', 'after five failures even the right code is locked');
SELECT is(t.dj(format('SELECT public.issue_delivery_code(%L, %L, %L, now() + interval %L)', (SELECT id FROM o WHERE k = 'r'),
                      sha256('654321'), '\xffeeddccbbaa99887766554433221100', '1 day')), '',
          're-issuing unlocks with a new code');
SELECT is(t.djv(format('SELECT public.redeem_delivery_code(%L, %L, %L, %L)::text', (SELECT id FROM o WHERE k = 'r'),
                       sha256('123456'), 'mostrador', 'counter')),
          '{"result": "wrong", "attempts_left": 4}', 'the old code no longer works');
SELECT is(t.djv(format('SELECT public.redeem_delivery_code(%L, %L, %L, %L)::text', (SELECT id FROM o WHERE k = 'r'),
                       sha256('654321'), 'mostrador', 'counter')),
          '{"result": "ok"}', 'the new code hands the order over');
SELECT is(t.status((SELECT id FROM o WHERE k = 'r')), 'delivered', 'the order is delivered');
SELECT is(t.djv(format('SELECT public.redeem_delivery_code(%L, %L, %L, %L)::text', (SELECT id FROM o WHERE k = 'r'),
                       sha256('654321'), 'mostrador', 'counter')),
          '{"result": "used"}', 'a code is used once');
SELECT is(t.djv(format('SELECT public.redeem_delivery_code(%L, %L, %L, %L)::text', (SELECT id FROM o WHERE k = 'q'),
                       sha256('654321'), 'mostrador', 'counter')),
          '{"result": "not_found"}', 'an order without a code is not_found');
SELECT is(t.dj(format('SELECT public.redeem_delivery_code(%L, %L, %L, %L)', (SELECT id FROM o WHERE k = 'q'),
                      sha256('654321'), 'mostrador', 'paloma')),
          'invalid_channel', 'an unknown channel is refused');

SELECT * FROM finish();
ROLLBACK;
