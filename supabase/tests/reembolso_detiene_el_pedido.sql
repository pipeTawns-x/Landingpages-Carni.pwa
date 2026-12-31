-- reembolso_detiene_el_pedido (migration 20261231000002_reembolso_detiene_el_pedido.sql).
--
-- An order whose refund was asked to Stripe and has no answer yet does not go on by any door: not
-- the board, not the delivery code. It can still be cancelled, and it goes on when the refund
-- fails. Product 9711.

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_product(9711, 'Arrachera RD', 400, 'kg', ARRAY['money','weight'], 10, true);

-- A paid card order of $600.00 (60000 minor units).
CREATE FUNCTION t.paid_order(p_session text) RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE
    v_a jsonb;
BEGIN
    v_a := public.open_checkout_attempt(
        jsonb_build_array(jsonb_build_object('product_id', 9711, 'sale_mode', 'weight', 'quantity_kg', '1.5',
                                             'unit_price', '400.00', 'line_total_mxn', '600.00')),
        0, 'MXN', NULL, 'Cliente RD', '444 700 0011', NULL, 'pickup', NULL, NULL, 'web', 'stripe');
    PERFORM public.attach_checkout_attempt_session((v_a ->> 'attempt_id')::uuid, p_session, now() + interval '30 minutes');
    RETURN (public.complete_checkout_attempt('evt_' || p_session, p_session, (v_a ->> 'attempt_id')::uuid,
                                             60000, 'mxn', 'pi_' || p_session) ->> 'order_id')::uuid;
END $$;
-- Each of these acts as django and answers '' or the error code.
CREATE FUNCTION t.mv(p_order uuid, p_to text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(format('SELECT public.set_order_status(%L::uuid, %L, %L)', p_order, p_to, 'dueña'));
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.redeem(p_order uuid) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(format('SELECT public.redeem_delivery_code(%L::uuid, %L::bytea, %L, %L)',
                       p_order, decode(repeat('ab', 32), 'hex'), 'dueña', 'counter'));
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.ask(p_order uuid, p_amount bigint) RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE
    v bigint;
BEGIN
    PERFORM t.as_django();
    v := (public.request_order_refund(p_order, p_amount, 'faltó producto', 'dueña') ->> 'refund_id')::bigint;
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.answer(p_refund bigint, p_status text) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    PERFORM t.as_django();
    PERFORM public.record_refund_result(p_refund, 're_' || p_refund, p_status, NULL);
    PERFORM t.reset();
END $$;
CREATE FUNCTION t.status_of(p_order uuid) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT s.status FROM public.orders s WHERE s.id = p_order
$$;

CREATE TEMP TABLE o AS SELECT t.paid_order('cs_rd_1') AS a, t.paid_order('cs_rd_2') AS b, t.paid_order('cs_rd_3') AS c;
CREATE TEMP TABLE r (k text PRIMARY KEY, id bigint);

-- ---------------------------------------------------------------- the whole refund is under way
INSERT INTO r SELECT 'a', t.ask(a, 60000) FROM o;
SELECT is((SELECT t.mv(a, 'preparing') FROM o), 'refund_under_way', 'an order that waits for its refund does not go on');
SELECT is((SELECT t.status_of(a) FROM o), 'confirmed', 'and it stays where it was');
SELECT is((SELECT count(*)::int FROM public.order_status_log l, o WHERE l.order_id = o.a AND l.to_status = 'preparing'), 0,
          'the refused move leaves no trace in the log');
SELECT is((SELECT t.mv(a, 'cancelled') FROM o), '', 'it can still be cancelled');
SELECT is((SELECT t.status_of(a) FROM o), 'cancelled', 'and it is');

-- ---------------------------------------------------------------- the refund fails: it goes on
INSERT INTO r SELECT 'b', t.ask(b, 60000) FROM o;
SELECT is((SELECT t.mv(b, 'preparing') FROM o), 'refund_under_way', 'the second order waits too');
SELECT t.answer((SELECT id FROM r WHERE k = 'b'), 'failed');
SELECT is((SELECT t.mv(b, 'preparing') FROM o), '', 'with the refund failed the order goes on');

-- ---------------------------------------------------------------- part of the money, at the counter
SELECT t.mv(c, 'preparing'), t.mv(c, 'ready') FROM o;
CREATE FUNCTION t.issue(p_order uuid) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    PERFORM t.as_django();
    PERFORM public.issue_delivery_code(p_order, decode(repeat('ab', 32), 'hex'), decode(repeat('cd', 16), 'hex'), now() + interval '1 day');
    PERFORM t.reset();
END $$;
SELECT t.issue(c) FROM o;
INSERT INTO r SELECT 'c', t.ask(c, 10000) FROM o;
SELECT is((SELECT t.redeem(c) FROM o), 'refund_under_way', 'the right code does not deliver an order that waits for its refund');
SELECT ok((SELECT d.used_at IS NULL FROM public.order_delivery_codes d, o WHERE d.order_id = o.c), 'and the code is still good');
SELECT t.answer((SELECT id FROM r WHERE k = 'c'), 'succeeded');
SELECT is((SELECT t.redeem(c) FROM o), '', 'once Stripe answers, the same code delivers it');
SELECT is((SELECT t.status_of(c) FROM o), 'delivered', 'and the order is delivered');

-- ---------------------------------------------------------------- nobody calls the trigger by hand
SELECT is((SELECT string_agg(who, ',') FROM unnest(ARRAY['anon', 'authenticated', 'service_role', 'django']) AS who
            WHERE has_function_privilege(who, 'public._orders_wait_for_refund()', 'EXECUTE')), NULL,
          'no role may run the function of the trigger');
SELECT ok((SELECT p.prosecdef AND p.proconfig @> ARRAY['search_path=""'] FROM pg_proc p
            WHERE p.oid = 'public._orders_wait_for_refund()'::regprocedure),
          'it is SECURITY DEFINER with an empty search_path');

SELECT * FROM finish();
ROLLBACK;
