-- pagos_y_entrega (migration 20261126000002_pagos_y_entrega.sql).
--
-- Rules: docs/contratos/pagos-y-entrega.md sections 2.4-2.8, 5 and 6. Products (ids 9800+):
-- 9801 arrachera (kg, tracked, 5 kg), 9805 pierna (source, 10 kg), 9806 bistec de pierna (kg,
-- source 9805, no own stock). Card data never appears: payments carry ids and amounts only.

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
CREATE FUNCTION t.minor(p_order uuid) RETURNS bigint LANGUAGE sql STABLE AS $$
    SELECT (total * 100)::bigint FROM public.orders WHERE id = p_order
$$;
CREATE FUNCTION t.status(p_order uuid) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT status FROM public.orders WHERE id = p_order
$$;
CREATE FUNCTION t.pay_status(p_order uuid) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT status FROM public.order_payments WHERE order_id = p_order
$$;
CREATE FUNCTION t.open_reserved(p_product int) RETURNS numeric LANGUAGE sql STABLE AS $$
    SELECT coalesce(sum(qty), 0) FROM public.stock_reservations
    WHERE product_id = p_product AND consumed_at IS NULL AND released_at IS NULL
$$;
-- A pending order with its reservation, payment and session, ready for the webhook.
CREATE FUNCTION t.checkout(p_product int, p_kg text, p_session text) RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE
    v_id uuid := t.order_of(p_product, p_kg);
BEGIN
    PERFORM t.as_django();
    PERFORM public.reserve_order_stock(v_id, now() + interval '30 minutes');
    PERFORM public.open_order_payment(v_id, 'stripe', t.minor(v_id), 'mxn');
    PERFORM public.attach_checkout_session(v_id, p_session, now() + interval '30 minutes');
    PERFORM t.reset();
    RETURN v_id;
END $$;

-- ---------------------------------------------------------------- shape, RLS and privileges
SELECT is((SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relrowsecurity
              AND c.relname IN ('shop_settings', 'order_payments', 'payment_events',
                                'stock_reservations', 'order_delivery_codes')), 5::bigint,
          'RLS is enabled on the five new tables');
SELECT is(t.privs('anon', 'order_payments') || t.privs('anon', 'payment_events')
          || t.privs('anon', 'stock_reservations') || t.privs('anon', 'order_delivery_codes')
          || t.privs('anon', 'shop_settings'), '', 'anon holds no privilege on the new tables');
SELECT is(t.privs('authenticated', 'order_payments') || t.privs('authenticated', 'payment_events')
          || t.privs('authenticated', 'stock_reservations') || t.privs('authenticated', 'order_delivery_codes')
          || t.privs('authenticated', 'shop_settings'), '', 'a signed-in customer holds no privilege on them');
SELECT is(t.privs('django', 'order_payments'), 'SELECT', 'django only reads order_payments');
SELECT is(t.privs('django', 'order_delivery_codes'), 'SELECT', 'django only reads delivery codes');
SELECT is(t.privs('django', 'shop_settings'), 'SELECT,UPDATE', 'django reads and edits shop_settings');
SELECT is(t.seq_privs('anon', 'order_payments_id_seq') || t.seq_privs('authenticated', 'stock_reservations_id_seq'),
          '', 'no sequence privilege for anon or customers');
SELECT is(t.code($$SET LOCAL ROLE anon; SELECT count(*) FROM public.order_delivery_codes$$), '42501',
          'anon reading delivery codes is refused');
RESET ROLE;
SELECT is((SELECT count(*) FROM pg_proc p
            WHERE p.pronamespace = 'public'::regnamespace
              AND p.proname IN ('reserve_order_stock', 'open_order_payment', 'attach_checkout_session',
                                'record_payment_event', 'confirm_order_payment', 'expire_order_payment',
                                'settle_refund', 'issue_delivery_code', 'redeem_delivery_code')
              AND p.prosecdef AND p.proconfig @> ARRAY['search_path=""']), 9::bigint,
          'the nine doors are SECURITY DEFINER with an empty search_path');
SELECT is((SELECT count(*) FROM unnest(ARRAY[
              'reserve_order_stock(uuid, timestamptz)', 'open_order_payment(uuid, text, bigint, text)',
              'attach_checkout_session(uuid, text, timestamptz)', 'record_payment_event(text, text, uuid)',
              'confirm_order_payment(text, text, uuid, bigint, text, text)', 'expire_order_payment(text, text)',
              'settle_refund(uuid)', 'issue_delivery_code(uuid, bytea, bytea, timestamptz)',
              'redeem_delivery_code(uuid, bytea, text, text)', '_order_stock_needs(uuid)']) s
            WHERE t.can_exec('anon', s) OR t.can_exec('authenticated', s)), 0::bigint,
          'anon and customers can execute none of the doors nor the split helper');
SELECT is((SELECT count(*) FROM unnest(ARRAY[
              'reserve_order_stock(uuid, timestamptz)', 'confirm_order_payment(text, text, uuid, bigint, text, text)',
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

-- ---------------------------------------------------------------- reservations (section 2.4)
INSERT INTO o VALUES ('a', t.order_of(9801, '3')), ('b', t.order_of(9801, '3')), ('c', t.order_of(9801, '3'));

SELECT is(t.dj(format('SELECT public.reserve_order_stock(%L, now() + interval %L)', (SELECT id FROM o WHERE k = 'a'), '30 minutes')), '',
          'order A reserves 3 of 5 kg');
SELECT is(t.open_reserved(9801), 3.000::numeric, 'one open reservation of 3 kg');
SELECT is(t.dj(format('SELECT public.reserve_order_stock(%L, now() + interval %L)', (SELECT id FROM o WHERE k = 'b'), '30 minutes')),
          'insufficient_stock', 'order B cannot reserve 3 kg: only 2 are free');
SELECT is(t.dj(format('SELECT public.set_order_status(%L, %L, %L)', (SELECT id FROM o WHERE k = 'c'), 'confirmed', 't')),
          'insufficient_stock', 'confirming order C without reservation respects the reservation of A');
SELECT is(t.stock(9801), 5.000::numeric, 'nothing was deducted');
SELECT is(t.dj(format('SELECT public.reserve_order_stock(%L, now() + interval %L)', (SELECT id FROM o WHERE k = 'a'), '30 minutes')), '',
          'reserving A again replaces its own reservation');
SELECT is(t.open_reserved(9801), 3.000::numeric, 'still 3 kg reserved, not 6');
SELECT is(t.dj(format('SELECT public.reserve_order_stock(%L, now() - interval %L)', (SELECT id FROM o WHERE k = 'a'), '1 minute')),
          'invalid_expiry', 'an expiry in the past is invalid_expiry');

SELECT is(t.dj(format('SELECT public.set_order_status(%L, %L, %L)', (SELECT id FROM o WHERE k = 'a'), 'cancelled', 't')), '',
          'cancelling pending A');
SELECT is(t.open_reserved(9801), 0::numeric, 'cancelling A releases its reservation');
SELECT is(t.stock(9801), 5.000::numeric, 'cancelling a pending order returns no stock (none was taken)');
SELECT is(t.dj(format('SELECT public.reserve_order_stock(%L, now() + interval %L)', (SELECT id FROM o WHERE k = 'b'), '30 minutes')), '',
          'now B reserves 3 kg');
-- An old reservation past its grace counts for nothing.
UPDATE public.stock_reservations SET expires_at = now() - interval '11 minutes'
 WHERE order_id = (SELECT id FROM o WHERE k = 'b');
SELECT is(t.dj(format('SELECT public.set_order_status(%L, %L, %L)', (SELECT id FROM o WHERE k = 'c'), 'confirmed', 't')), '',
          'a reservation 11 minutes past its expiry no longer blocks C');
SELECT is(t.stock(9801), 2.000::numeric, 'C took 3 kg');
UPDATE public.stock_reservations SET expires_at = now() + interval '5 minutes'
 WHERE order_id = (SELECT id FROM o WHERE k = 'b');
SELECT is(t.dj(format('SELECT public.set_order_status(%L, %L, %L)', (SELECT id FROM o WHERE k = 'b'), 'confirmed', 't')),
          'insufficient_stock', 'B cannot confirm 3 kg when only 2 remain');
SELECT is(t.dj(format('SELECT public.set_order_status(%L, %L, %L)', (SELECT id FROM o WHERE k = 'b'), 'cancelled', 't')), '',
          'B is cancelled');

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

-- ---------------------------------------------------------------- payments (sections 2.5-2.6)
INSERT INTO o VALUES ('p', t.order_of(9805, '1'));
SELECT is(t.dj(format('SELECT public.open_order_payment(%L, %L, %s, %L)', (SELECT id FROM o WHERE k = 'p'), 'stripe',
                      t.minor((SELECT id FROM o WHERE k = 'p')) + 1, 'mxn')),
          'amount_mismatch', 'a payment for another amount than the order total is refused');
SELECT is(t.dj(format('SELECT public.open_order_payment(%L, %L, %s, %L)', (SELECT id FROM o WHERE k = 'p'), 'stripe',
                      t.minor((SELECT id FROM o WHERE k = 'p')), 'usd')),
          'amount_mismatch', 'a payment in another currency than the order is refused');
SELECT is(t.dj(format('SELECT public.set_order_status(%L, %L, %L)', (SELECT id FROM o WHERE k = 'p'), 'cancelled', 't')), '',
          'the probe payment order is cancelled');

INSERT INTO o VALUES ('q', t.checkout(9805, '2', 'cs_test_q'));
SELECT is(t.pay_status((SELECT id FROM o WHERE k = 'q')), 'open', 'checkout leaves an open payment');
SELECT is(t.open_reserved(9805), 2.000::numeric, 'and 2 kg reserved on the source');
SELECT is(t.djv(format('SELECT public.confirm_order_payment(%L, %L, %L, %s, %L, %L)', 'evt_q1', 'cs_test_q',
                       (SELECT id FROM o WHERE k = 'q'), t.minor((SELECT id FROM o WHERE k = 'q')) - 1, 'mxn', 'pi_q')),
          'mismatch', 'a webhook with another amount is a mismatch');
SELECT is(t.status((SELECT id FROM o WHERE k = 'q')), 'pending', 'a mismatch confirms nothing');

INSERT INTO o VALUES ('r', t.checkout(9805, '2', 'cs_test_r'));
SELECT is(t.djv(format('SELECT public.confirm_order_payment(%L, %L, %L, %s, %L, %L)', 'evt_r1', 'cs_test_r',
                       (SELECT id FROM o WHERE k = 'r'), t.minor((SELECT id FROM o WHERE k = 'r')), 'mxn', 'pi_r')),
          'paid', 'a matching webhook pays');
SELECT is(t.status((SELECT id FROM o WHERE k = 'r')), 'confirmed', 'and confirms the order');
SELECT is((SELECT count(*) FROM public.stock_reservations
            WHERE order_id = (SELECT id FROM o WHERE k = 'r') AND consumed_at IS NOT NULL), 1::bigint,
          'its reservation is consumed');
SELECT is(t.djv(format('SELECT public.confirm_order_payment(%L, %L, %L, %s, %L, %L)', 'evt_r1', 'cs_test_r',
                       (SELECT id FROM o WHERE k = 'r'), t.minor((SELECT id FROM o WHERE k = 'r')), 'mxn', 'pi_r')),
          'duplicate_event', 'the same event again has no effect');
SELECT is(t.djv(format('SELECT public.confirm_order_payment(%L, %L, %L, %s, %L, %L)', 'evt_r2', 'cs_test_r',
                       (SELECT id FROM o WHERE k = 'r'), t.minor((SELECT id FROM o WHERE k = 'r')), 'mxn', 'pi_r')),
          'already_processed', 'another event for a paid session has no effect');
SELECT is(t.djv($$SELECT public.confirm_order_payment('evt_x', 'cs_unknown', NULL, 1, 'mxn', 'pi_x')$$),
          'unknown_session', 'an unknown session is reported, not raised');

-- Paid without stock: the reservation expired and the stock went elsewhere.
INSERT INTO o VALUES ('u', t.checkout(9801, '2', 'cs_test_u'));
UPDATE public.stock_reservations SET expires_at = now() - interval '11 minutes'
 WHERE order_id = (SELECT id FROM o WHERE k = 'u');
SELECT is(t.dj(format('SELECT public.change_product_stock(9801, %L, 0, %L, %L)', 'set', 'conteo', 't')), '',
          'a count leaves 9801 at zero');
SELECT is(t.djv(format('SELECT public.confirm_order_payment(%L, %L, %L, %s, %L, %L)', 'evt_u1', 'cs_test_u',
                       (SELECT id FROM o WHERE k = 'u'), t.minor((SELECT id FROM o WHERE k = 'u')), 'mxn', 'pi_u')),
          'refund_pending', 'paid without stock owes a refund');
SELECT is(t.status((SELECT id FROM o WHERE k = 'u')), 'cancelled', 'and the order is cancelled');
SELECT is((SELECT count(*) FROM public.payment_events WHERE event_id = 'evt_u1'), 1::bigint,
          'the event is kept so a retry has no effect');
SELECT is(t.djv(format('SELECT public.settle_refund(%L)', (SELECT id FROM o WHERE k = 'u'))), 'refunded',
          'settling the refund');
SELECT is(t.djv(format('SELECT public.settle_refund(%L)', (SELECT id FROM o WHERE k = 'u'))), 'not_pending',
          'settling twice has no effect');

-- checkout.session.expired
SELECT is(t.djv($$SELECT public.expire_order_payment('evt_q2', 'cs_test_q')$$), 'already_processed',
          'an expired event for a mismatched payment has no effect');
INSERT INTO o VALUES ('e', t.checkout(9805, '1', 'cs_test_e'));
SELECT is(t.djv($$SELECT public.expire_order_payment('evt_e1', 'cs_test_e')$$), 'expired', 'the session expires');
SELECT is(t.status((SELECT id FROM o WHERE k = 'e')), 'cancelled', 'the pending order is cancelled');
SELECT is((SELECT count(*) FROM public.stock_reservations
            WHERE order_id = (SELECT id FROM o WHERE k = 'e') AND released_at IS NOT NULL), 1::bigint,
          'and its reservation released');
SELECT is(t.djv($$SELECT public.expire_order_payment('evt_e1', 'cs_test_e')$$), 'duplicate_event',
          'the same expired event again has no effect');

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

-- ---------------------------------------------------------------- gaps found by backend (round 1)
-- (1) Section 2.6: "Lo mismo si el pago llega cuando el pedido ya caducó" -> refund_pending.
INSERT INTO o VALUES ('x', t.checkout(9805, '1', 'cs_test_x'));
SELECT is(t.djv($$SELECT public.expire_order_payment('evt_x1', 'cs_test_x')$$), 'expired', 'session x expires first');
SELECT is(t.djv(format('SELECT public.confirm_order_payment(%L, %L, %L, %s, %L, %L)', 'evt_x2', 'cs_test_x',
                       (SELECT id FROM o WHERE k = 'x'), t.minor((SELECT id FROM o WHERE k = 'x')), 'mxn', 'pi_x')),
          'refund_pending', 'a payment that arrives after its session expired owes a refund');
SELECT is((SELECT status || '|' || payment_intent_id FROM public.order_payments WHERE order_id = (SELECT id FROM o WHERE k = 'x')),
          'refund_pending|pi_x', 'the payment keeps the intent to refund');
SELECT is(t.status((SELECT id FROM o WHERE k = 'x')), 'cancelled', 'the expired order stays cancelled');
SELECT is(t.djv(format('SELECT public.confirm_order_payment(%L, %L, %L, %s, %L, %L)', 'evt_x3', 'cs_test_x',
                       (SELECT id FROM o WHERE k = 'x'), t.minor((SELECT id FROM o WHERE k = 'x')), 'mxn', 'pi_x')),
          'already_processed', 'a second paid event for it has no effect');

-- (2) A payment whose provider call failed has no session: Django abandons it.
SELECT ok(NOT t.can_exec('anon', 'abandon_order_payment(uuid)') AND NOT t.can_exec('authenticated', 'abandon_order_payment(uuid)'),
          'anon and customers cannot abandon a payment');
SELECT ok(t.can_exec('django', 'abandon_order_payment(uuid)'), 'django can abandon a payment');
INSERT INTO o VALUES ('y', t.order_of(9805, '1'));
SELECT is(t.dj(format('SELECT public.reserve_order_stock(%L, now() + interval %L)', (SELECT id FROM o WHERE k = 'y'), '30 minutes'))
          || t.dj(format('SELECT public.open_order_payment(%L, %L, %s, %L)', (SELECT id FROM o WHERE k = 'y'), 'stripe',
                         t.minor((SELECT id FROM o WHERE k = 'y')), 'mxn')), '',
          'order y is reserved and its payment opened, but the provider never answered');
SELECT is(t.djv(format('SELECT public.abandon_order_payment(%L)', (SELECT id FROM o WHERE k = 'y'))), 'expired',
          'abandoning a payment without a session expires it');
SELECT is(t.pay_status((SELECT id FROM o WHERE k = 'y')) || '|' || t.status((SELECT id FROM o WHERE k = 'y')),
          'expired|cancelled', 'the payment is expired and the order cancelled');
SELECT is((SELECT count(*) FROM public.stock_reservations WHERE order_id = (SELECT id FROM o WHERE k = 'y')
              AND released_at IS NOT NULL), 1::bigint, 'and its reservation released');
SELECT is(t.djv(format('SELECT public.abandon_order_payment(%L)', (SELECT id FROM o WHERE k = 'y'))), 'already_processed',
          'abandoning twice has no effect');
INSERT INTO o VALUES ('z', t.checkout(9805, '1', 'cs_test_z'));
SELECT is(t.djv(format('SELECT public.abandon_order_payment(%L)', (SELECT id FROM o WHERE k = 'z'))), 'has_session',
          'a payment with a session is expired through the provider, not abandoned');
SELECT is(t.pay_status((SELECT id FROM o WHERE k = 'z')), 'open', 'and stays open');
SELECT is(t.djv($$SELECT public.abandon_order_payment('00000000-0000-0000-0000-00000000dead')$$), 'unknown_order',
          'an order without a payment is unknown_order');

SELECT * FROM finish();
ROLLBACK;
