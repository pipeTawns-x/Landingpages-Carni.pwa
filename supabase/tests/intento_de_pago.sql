-- intento_de_pago (migration 20261126000005_intento_de_pago.sql).
--
-- The payment sweep rotates the rows it failed to resolve: after a failed provider call Django calls
-- note_payment_attempt(order), which only bumps order_payments.updated_at, so the next run reads
-- newer rows first (ORDER BY updated_at, id). It changes no status and can run any number of times.
-- Product 9961 (kg, tracked, 10 kg).

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_product(9961, 'Pierna A', 150, 'kg', ARRAY['money','weight'], 10, true);
CREATE TEMP TABLE o (k text PRIMARY KEY, id uuid);
GRANT SELECT ON o TO django;
CREATE FUNCTION t.pay(p_k text, p_session text) RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE
    v_id uuid;
BEGIN
    PERFORM t.as_django();
    v_id := public.create_order_staff(
        jsonb_build_array(jsonb_build_object('product_id', 9961, 'mode', 'weight', 'amount', '1')), 'Cliente A');
    PERFORM public.reserve_order_stock(v_id, now() + interval '30 minutes');
    PERFORM public.open_order_payment(v_id, 'stripe', (SELECT (total * 100)::bigint FROM public.orders WHERE id = v_id), 'mxn');
    PERFORM public.attach_checkout_session(v_id, p_session, now() + interval '30 minutes');
    PERFORM t.reset();
    INSERT INTO o VALUES (p_k, v_id);
    RETURN v_id;
END $$;
CREATE FUNCTION t.note(p_order uuid) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := public.note_payment_attempt(p_order);
    PERFORM t.reset();
    RETURN v;
END $$;

-- Pay an order through the webhook door, as django.
CREATE FUNCTION t.djv_paid(p_order uuid) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    SELECT public.confirm_order_payment('evt_' || p_order, p.session_id, p_order, p.amount_minor, p.currency, 'pi_c')
      INTO v FROM public.order_payments p WHERE p.order_id = p_order;
    PERFORM t.reset();
    RETURN v;
END $$;

CREATE FUNCTION t.dj_cancel(p_order uuid) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := public.set_order_status(p_order, 'cancelled', 'staff');
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.expire(p_event text, p_session text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := public.expire_order_payment(p_event, p_session);
    PERFORM t.reset();
    RETURN v;
END $$;

-- ---------------------------------------------------------------- privileges
SELECT ok(NOT t.can_exec('anon', 'note_payment_attempt(uuid)'), 'anon cannot note a payment attempt');
SELECT ok(NOT t.can_exec('authenticated', 'note_payment_attempt(uuid)'), 'a signed-in customer cannot either');
SELECT ok(t.can_exec('django', 'note_payment_attempt(uuid)'), 'django can');
SELECT ok((SELECT prosecdef AND proconfig @> ARRAY['search_path=""'] FROM pg_proc WHERE proname = 'note_payment_attempt'),
          'SECURITY DEFINER with an empty search_path');
SELECT is(t.privs('django', 'order_payments'), 'SELECT', 'django still only reads order_payments');

-- ---------------------------------------------------------------- behaviour
SELECT t.pay('a', 'cs_note_a');
SELECT t.pay('b', 'cs_note_b');
UPDATE public.order_payments SET updated_at = now() - interval '1 hour' WHERE order_id = (SELECT id FROM o WHERE k = 'a');
UPDATE public.order_payments SET updated_at = now() - interval '30 minutes' WHERE order_id = (SELECT id FROM o WHERE k = 'b');
SELECT is((SELECT array_agg(k ORDER BY p.updated_at, p.id) FROM public.order_payments p JOIN o ON o.id = p.order_id),
          ARRAY['a', 'b'], 'before: the older row heads the sweep');
SELECT is(t.note((SELECT id FROM o WHERE k = 'a')), 'noted', 'noting an open payment says noted');
SELECT is((SELECT updated_at FROM public.order_payments WHERE order_id = (SELECT id FROM o WHERE k = 'a')), now(),
          'it bumps updated_at');
SELECT is((SELECT array_agg(k ORDER BY p.updated_at, p.id) FROM public.order_payments p JOIN o ON o.id = p.order_id),
          ARRAY['b', 'a'], 'after: the failed row moves behind the newer one');
SELECT is(t.note((SELECT id FROM o WHERE k = 'a')) || t.note((SELECT id FROM o WHERE k = 'a')), 'notednoted',
          'calling it again is safe');
SELECT is((SELECT status FROM public.order_payments WHERE order_id = (SELECT id FROM o WHERE k = 'a')), 'open',
          'it leaves the status alone');

UPDATE public.order_payments SET status = 'refund_pending', payment_intent_id = 'pi_b'
 WHERE order_id = (SELECT id FROM o WHERE k = 'b');
SELECT is(t.note((SELECT id FROM o WHERE k = 'b')), 'noted', 'a refund_pending payment is noted too');
SELECT is((SELECT status FROM public.order_payments WHERE order_id = (SELECT id FROM o WHERE k = 'b')), 'refund_pending',
          'and keeps its status');

SELECT t.pay('c', 'cs_note_c');
SELECT is(t.djv_paid((SELECT id FROM o WHERE k = 'c')), 'paid', 'payment c is paid through the webhook door');
UPDATE public.order_payments SET updated_at = now() - interval '1 hour' WHERE order_id = (SELECT id FROM o WHERE k = 'c');
SELECT is(t.note((SELECT id FROM o WHERE k = 'c')), 'not_found', 'a paid payment is not_found');
SELECT is((SELECT updated_at < now() FROM public.order_payments WHERE order_id = (SELECT id FROM o WHERE k = 'c')), true,
          'and is not touched');
SELECT is(t.note('00000000-0000-0000-0000-00000000beef'), 'not_found', 'an order without a payment is not_found');

-- ---------------------------------------------------------------- the sweep reads it in order
SELECT is((SELECT pg_get_indexdef('public.idx_order_payments_sweep'::regclass)),
          'CREATE INDEX idx_order_payments_sweep ON public.order_payments USING btree (updated_at, id) WHERE (status = ANY (ARRAY[''open''::text, ''refund_pending''::text]))',
          'the sweep index is (updated_at, id) over open and refund_pending payments');

-- ---------------------------------------------------------------- expiry of a cancelled order's payment
-- The order was cancelled (for example by staff) while its session was open; the session expires
-- later. The payment must end 'expired', not stay open forever. No stock moves: nothing was taken.
SELECT t.pay('d', 'cs_note_d');
SELECT is(t.dj_cancel((SELECT id FROM o WHERE k = 'd')), 'cancelled', 'order d is cancelled while its session is open');
CREATE TEMP TABLE stock_d AS SELECT stock FROM public.products WHERE id = 9961;
SELECT is(t.expire('evt_d1', 'cs_note_d'), 'expired', 'the expired session of a cancelled order says expired');
SELECT is((SELECT status FROM public.order_payments WHERE order_id = (SELECT id FROM o WHERE k = 'd')), 'expired',
          'and the payment is expired, no longer open');
SELECT is((SELECT status FROM public.orders WHERE id = (SELECT id FROM o WHERE k = 'd')), 'cancelled',
          'the order stays cancelled');
SELECT is((SELECT stock FROM public.products WHERE id = 9961), (SELECT stock FROM stock_d), 'no stock moves');
SELECT is(t.expire('evt_d2', 'cs_note_d'), 'already_processed', 'a second expired event has no effect');
SELECT is(t.expire(NULL, 'cs_note_d'), 'already_processed', 'the sweep has no effect either');
SELECT is(t.note((SELECT id FROM o WHERE k = 'd')), 'not_found', 'the sweep no longer rotates it');

SELECT * FROM finish();
ROLLBACK;
