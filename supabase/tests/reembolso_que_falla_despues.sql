-- reembolso_que_falla_despues (migration 20261229000004_reembolso_que_falla_despues.sql).
--
-- A refund that succeeded can fail days later, when the bank sends the money back. The store must
-- say so: the row becomes failed, the payment is charged again and the amount can be asked again.
-- What was already final stays final. Product 9702.

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_product(9702, 'Arrachera RF', 400, 'kg', ARRAY['money','weight'], 10, true);

-- A paid card order of $600.00 (60000 minor units), and a refund of it already asked to Stripe.
CREATE FUNCTION t.paid_order(p_session text) RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE
    v_a jsonb;
BEGIN
    v_a := public.open_checkout_attempt(
        jsonb_build_array(jsonb_build_object('product_id', 9702, 'sale_mode', 'weight', 'quantity_kg', '1.5',
                                             'unit_price', '400.00', 'line_total_mxn', '600.00')),
        0, 'MXN', NULL, 'Cliente RF', '444 700 0002', NULL, 'pickup', NULL, NULL, 'web', 'stripe');
    PERFORM public.attach_checkout_attempt_session((v_a ->> 'attempt_id')::uuid, p_session, now() + interval '30 minutes');
    RETURN (public.complete_checkout_attempt('evt_' || p_session, p_session, (v_a ->> 'attempt_id')::uuid,
                                             60000, 'mxn', 'pi_' || p_session) ->> 'order_id')::uuid;
END $$;
CREATE FUNCTION t.ask(p_order uuid, p_amount bigint) RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
    v jsonb;
BEGIN
    PERFORM t.as_django();
    v := public.request_order_refund(p_order, p_amount, 'faltó producto', 'dueña');
    PERFORM t.reset();
    RETURN (v ->> 'refund_id')::bigint;
END $$;
CREATE FUNCTION t.said(p_refund bigint, p_status text, p_id text DEFAULT NULL, p_code text DEFAULT NULL)
RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := public.record_refund_result(p_refund, p_id, p_status, p_code);
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.refund_row(p_refund bigint) RETURNS text LANGUAGE sql AS $$
    SELECT concat_ws(' ', status, provider_refund_id, failure_code) FROM public.order_refunds WHERE id = p_refund
$$;
CREATE FUNCTION t.payment_of(p_order uuid) RETURNS text LANGUAGE sql AS $$
    SELECT status FROM public.order_payments WHERE order_id = p_order
$$;

-- ---------------------------------------------------------------- the whole charge
SELECT t.paid_order('cs_rf_1') AS whole \gset
SELECT t.ask(:'whole', 60000) AS r1 \gset
SELECT is(t.said(:r1, 'succeeded', 're_rf_1'), 'recorded', 'Stripe accepted the refund');
SELECT is(t.payment_of(:'whole'), 'refunded', 'and the payment is refunded');
SELECT is(t.said(:r1, 'failed', NULL, 'expired_or_canceled_card'), 'reversed', 'days later the bank sends the money back');
SELECT is(t.refund_row(:r1), 'failed re_rf_1 expired_or_canceled_card', 'the refund says it failed, why, and keeps its Stripe id');
SELECT is(t.payment_of(:'whole'), 'paid', 'the payment is charged again: the customer has no money back');
SELECT is(t.said(:r1, 'failed', 're_rf_1', 'expired_or_canceled_card'), 'already_recorded', 'the same notice again changes nothing');
SELECT is(t.said(:r1, 'succeeded', 're_rf_1'), 'already_recorded', 'and an older notice that arrives late does not revive it');
SELECT is(t.refund_row(:r1), 'failed re_rf_1 expired_or_canceled_card', 'the refund is still failed');

SELECT t.ask(:'whole', 60000) AS r2 \gset
SELECT is(t.said(:r2, 'succeeded', 're_rf_2'), 'recorded', 'the whole amount can be asked again, and this time it works');
SELECT is(t.payment_of(:'whole'), 'refunded', 'so the payment is refunded');

-- ---------------------------------------------------------------- in parts
SELECT t.paid_order('cs_rf_2') AS parts \gset
SELECT t.ask(:'parts', 10000) AS p1 \gset
SELECT t.ask(:'parts', 50000) AS p2 \gset
SELECT is(t.said(:p1, 'succeeded', 're_rf_3'), 'recorded', 'a first part is refunded');
SELECT is(t.said(:p1, 'failed', 're_rf_3', 'lost_or_stolen_card'), 'reversed', 'and fails later');
SELECT is(t.payment_of(:'parts'), 'paid', 'a payment that was never refunded whole stays paid');
SELECT is(t.said(:p2, 'failed', NULL, 'declined'), 'recorded', 'a refund that never succeeded is recorded failed, as before');
SELECT is(t.payment_of(:'parts'), 'paid', 'and the payment stays paid');

-- ---------------------------------------------------------------- the door is still only Django's
SELECT is(t.can_exec('django', 'record_refund_result(bigint, text, text, text)'), true, 'django keeps the door');
SELECT is(t.can_exec('authenticated', 'record_refund_result(bigint, text, text, text)'), false, 'a customer does not have it');
SELECT is(t.can_exec('anon', 'record_refund_result(bigint, text, text, text)'), false, 'nor does a visitor');

SELECT * FROM finish();
ROLLBACK;
