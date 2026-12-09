-- reembolsos (migration 20261128000005_reembolsos.sql).
--
-- Rule 3 (Engram carni-mvp/prompt-tui-ronda-2): "Reembolsos solo por Stripe: a la misma tarjeta,
-- con el payment_intent, desde el modal del pedido. Nunca QR ni efectivo." order_refunds keeps one
-- row per refund asked to Stripe. Who: django reads; nobody inserts or updates directly; the doors
-- request_order_refund and record_refund_result (django only) write. Customers and anon never read
-- or write. A refund needs a card payment with its payment_intent, and the refunds of a payment never
-- add up to more than what was charged. Product 9701.

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_product(9701, 'Arrachera RB', 400, 'kg', ARRAY['money','weight'], 10, true);
SELECT t.mk_user('00000000-0000-0000-0000-00000000c701', 'Cliente Siete');

-- A paid card order of $600.00 (60000 minor units).
CREATE FUNCTION t.paid_order(p_session text) RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE
    v_a jsonb;
BEGIN
    v_a := public.open_checkout_attempt(
        jsonb_build_array(jsonb_build_object('product_id', 9701, 'sale_mode', 'weight', 'quantity_kg', '1.5',
                                             'unit_price', '400.00', 'line_total_mxn', '600.00')),
        0, 'MXN', NULL, 'Cliente RB', '444 700 0001', NULL, 'pickup', NULL, NULL, 'web', 'stripe');
    PERFORM public.attach_checkout_attempt_session((v_a ->> 'attempt_id')::uuid, p_session, now() + interval '30 minutes');
    RETURN (public.complete_checkout_attempt('evt_' || p_session, p_session, (v_a ->> 'attempt_id')::uuid,
                                             60000, 'mxn', 'pi_' || p_session) ->> 'order_id')::uuid;
END $$;
CREATE FUNCTION t.ask(p_order uuid, p_amount bigint, p_reason text DEFAULT 'faltó producto',
                      p_who text DEFAULT 'dueña') RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE
    v jsonb;
BEGIN
    PERFORM t.as_django();
    v := public.request_order_refund(p_order, p_amount, p_reason, p_who);
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.ask_code(p_order uuid, p_amount bigint, p_reason text DEFAULT 'faltó producto',
                           p_who text DEFAULT 'dueña') RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(format('SELECT public.request_order_refund(%L::uuid, %s, %L, %L)', p_order, coalesce(p_amount::text, 'NULL'), p_reason, p_who));
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.result(p_refund bigint, p_provider_id text, p_status text, p_code text DEFAULT NULL)
RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := public.record_refund_result(p_refund, p_provider_id, p_status, p_code);
    PERFORM t.reset();
    RETURN v;
END $$;

CREATE TEMP TABLE o AS SELECT t.paid_order('cs_rb_1') AS id;
CREATE TEMP TABLE r (k text PRIMARY KEY, v jsonb);

-- ---------------------------------------------------------------- RLS and privileges
SELECT ok((SELECT relrowsecurity FROM pg_class WHERE oid = 'public.order_refunds'::regclass), 'RLS is enabled on order_refunds');
SELECT is(t.privs('anon', 'order_refunds') || t.privs('authenticated', 'order_refunds'), '',
          'anon and customers hold no privilege on order_refunds');
SELECT is(t.privs('django', 'order_refunds'), 'SELECT', 'django only reads order_refunds');
SELECT is(t.seq_privs('anon', 'order_refunds_id_seq') || t.seq_privs('authenticated', 'order_refunds_id_seq')
          || t.seq_privs('django', 'order_refunds_id_seq'), '', 'no role holds the sequence');
SELECT is(t.code($$SELECT set_config('request.jwt.claims', '', true); SET LOCAL ROLE anon; SELECT count(*) FROM public.order_refunds$$),
          '42501', 'anon reading refunds is refused');
RESET ROLE;
SELECT is(t.code($$SELECT t.as_user('00000000-0000-0000-0000-00000000c701'); SELECT count(*) FROM public.order_refunds$$),
          '42501', 'a signed-in customer reading refunds is refused');
RESET ROLE;
SELECT is(t.code(format($f$SELECT t.as_django(); INSERT INTO public.order_refunds (order_id, payment_id, amount_minor, currency, reason, requested_by)
                   VALUES (%L, 1, 100, 'mxn', 'x', 'y')$f$, (SELECT id FROM o))), '42501',
          'django cannot insert a refund row directly');
RESET ROLE;
SELECT is((SELECT count(*) FROM unnest(ARRAY['request_order_refund(uuid, bigint, text, text)',
                                             'record_refund_result(bigint, text, text, text)']) s
            WHERE t.can_exec('django', s) AND NOT t.can_exec('anon', s) AND NOT t.can_exec('authenticated', s)),
          2::bigint, 'django, and only django, executes the two doors');
SELECT is((SELECT count(*) FROM pg_proc WHERE proname IN ('request_order_refund', 'record_refund_result')
              AND prosecdef AND proconfig @> ARRAY['search_path=""']), 2::bigint,
          'both are SECURITY DEFINER with an empty search_path');

-- ---------------------------------------------------------------- asking for a refund
INSERT INTO r VALUES ('one', t.ask((SELECT id FROM o), 10000));
SELECT is((SELECT v ->> 'payment_intent_id' || '|' || (v ->> 'amount_minor') || '|' || (v ->> 'currency') FROM r WHERE k = 'one'),
          'pi_cs_rb_1|10000|mxn', 'the refund goes to the same card: the payment_intent of the charge, in its currency');
SELECT is((SELECT v ->> 'idempotency_key' FROM r WHERE k = 'one'), 'refund-' || (SELECT v ->> 'refund_id' FROM r WHERE k = 'one'),
          'one idempotency key per refund row');
SELECT is((SELECT status || '|' || requested_by || '|' || reason FROM public.order_refunds
            WHERE id = (SELECT (v ->> 'refund_id')::bigint FROM r WHERE k = 'one')),
          'requested|dueña|faltó producto', 'the row says who asked and why');
SELECT is(t.ask_code((SELECT id FROM o), 50001), 'refund_exceeds_payment',
          'refunds never add up to more than the charge (10000 asked + 50001 > 60000)');
SELECT is(t.ask_code((SELECT id FROM o), 0), 'invalid_amount', 'a refund of zero is refused');
SELECT is(t.ask_code((SELECT id FROM o), NULL), 'invalid_amount', 'a missing amount is refused');
SELECT is(t.ask_code((SELECT id FROM o), 100, '  '), 'reason_required', 'a reason is required');
SELECT is(t.ask_code((SELECT id FROM o), 100, 'x', ''), 'invalid_staff_ref', 'who asked is required');
SELECT is(t.ask_code('00000000-0000-0000-0000-00000000dead', 100), 'no_card_payment', 'an unknown order has no card payment');
CREATE TEMP TABLE staff AS SELECT public.create_order_staff(
    '[{"product_id": 9701, "mode": "weight", "amount": "1"}]', 'Mostrador RB') AS id;
SELECT is(t.ask_code((SELECT id FROM staff), 100), 'no_card_payment',
          'a counter order paid in cash cannot be refunded here: only to the card, never cash');
UPDATE public.order_payments SET payment_intent_id = NULL WHERE order_id = (SELECT id FROM o);
SELECT is(t.ask_code((SELECT id FROM o), 100), 'no_card_payment', 'a payment without payment_intent cannot be refunded');
UPDATE public.order_payments SET payment_intent_id = 'pi_cs_rb_1' WHERE order_id = (SELECT id FROM o);

-- ---------------------------------------------------------------- the provider's answer
SELECT is(t.result((SELECT (v ->> 'refund_id')::bigint FROM r WHERE k = 'one'), 're_rb_1', 'succeeded'), 'recorded',
          'Stripe accepted the refund');
SELECT is(t.result((SELECT (v ->> 'refund_id')::bigint FROM r WHERE k = 'one'), 're_rb_1', 'succeeded'), 'already_recorded',
          'the same answer again changes nothing');
SELECT is(t.result(999999, 're_x', 'succeeded'), 'unknown_refund', 'an unknown refund is reported');
SELECT is((SELECT status FROM public.order_payments WHERE order_id = (SELECT id FROM o)), 'paid',
          'a partial refund leaves the payment paid');

INSERT INTO r VALUES ('failed', t.ask((SELECT id FROM o), 5000));
SELECT is(t.result((SELECT (v ->> 'refund_id')::bigint FROM r WHERE k = 'failed'), NULL, 'failed', 'card_declined'), 'recorded',
          'a failed refund is recorded with its code');
SELECT is(t.ask_code((SELECT id FROM o), 50000), '',
          'a failed refund does not count: 10000 refunded + 50000 = 60000 fits');
SELECT is(t.result((SELECT max(id) FROM public.order_refunds), 're_rb_2', 'succeeded'), 'recorded', 'the rest is refunded');
SELECT is((SELECT status FROM public.order_payments WHERE order_id = (SELECT id FROM o)), 'refunded',
          'when the refunds reach the charge, the payment is refunded');
SELECT is(t.ask_code((SELECT id FROM o), 1), 'refund_exceeds_payment', 'nothing is left to refund');
SELECT is(t.code($$SELECT t.as_django(); SELECT public.record_refund_result(1, 'x', 'maybe', NULL)$$), 'invalid_status',
          'the provider answer is succeeded or failed');
RESET ROLE;

SELECT * FROM finish();
ROLLBACK;
