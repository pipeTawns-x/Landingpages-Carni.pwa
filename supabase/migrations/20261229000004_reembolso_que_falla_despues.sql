-- reembolso_que_falla_despues: a refund that Stripe accepted can still fail days later.
--
-- The bank of the card may send the money back; Stripe says so with `refund.failed`
-- (docs.stripe.com/refunds, "Failed refunds"). `record_refund_result` (20261128000005) closed the
-- refund at its first answer, so the store kept saying that the customer had their money.
--
-- Now a `succeeded` refund can become `failed`: the row says it, with its code, and the payment
-- goes back to `paid` when what is left refunded no longer covers it. The panel already asks for
-- attention on every failed refund, and the amount can be asked again. `failed` is final, so an
-- older notice that arrives late changes nothing. The order stays cancelled and its points stay
-- taken back: the sale is over, what is left is returning the money.
--
-- Result: recorded | reversed (it had succeeded) | already_recorded | unknown_refund.
-- Error: invalid_status. Same signature: CREATE OR REPLACE keeps its owner and its grants.
-- Nothing stored changes when it is applied.

CREATE OR REPLACE FUNCTION public.record_refund_result(
    p_refund_id          bigint,
    p_provider_refund_id text,
    p_status             text,
    p_failure_code       text
) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_payment bigint;
    v_status  text;
    v_done    bigint;
BEGIN
    IF p_status IS NULL OR p_status NOT IN ('succeeded', 'failed') THEN
        RAISE EXCEPTION 'invalid_status: succeeded or failed';
    END IF;
    SELECT r.payment_id INTO v_payment FROM public.order_refunds r WHERE r.id = p_refund_id;
    IF NOT FOUND THEN
        RETURN 'unknown_refund';
    END IF;
    -- The payment, then the refund row: the lock order of request_order_refund.
    PERFORM 1 FROM public.order_payments p WHERE p.id = v_payment FOR UPDATE;
    SELECT r.status INTO v_status FROM public.order_refunds r WHERE r.id = p_refund_id FOR UPDATE;
    IF v_status = 'failed' OR v_status = p_status THEN
        RETURN 'already_recorded';
    END IF;
    UPDATE public.order_refunds
       SET status = p_status,
           provider_refund_id = coalesce(nullif(btrim(p_provider_refund_id), ''), provider_refund_id),
           failure_code = CASE WHEN p_status = 'failed' THEN nullif(btrim(p_failure_code), '') END,
           updated_at = now()
     WHERE id = p_refund_id;
    SELECT coalesce(sum(r.amount_minor), 0) INTO v_done
      FROM public.order_refunds r WHERE r.payment_id = v_payment AND r.status = 'succeeded';
    IF p_status = 'succeeded' THEN
        UPDATE public.order_payments
           SET status = 'refunded', updated_at = now()
         WHERE id = v_payment AND v_done >= amount_minor;
        RETURN 'recorded';
    END IF;
    IF v_status = 'requested' THEN
        RETURN 'recorded';
    END IF;
    UPDATE public.order_payments
       SET status = 'paid', updated_at = now()
     WHERE id = v_payment AND status = 'refunded' AND v_done < amount_minor;
    RETURN 'reversed';
END
$$;

-- DOWN
-- CREATE OR REPLACE FUNCTION public.record_refund_result(
--     p_refund_id          bigint,
--     p_provider_refund_id text,
--     p_status             text,
--     p_failure_code       text
-- ) RETURNS text
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_r      record;
--     v_status text;
--     v_done   bigint;
-- BEGIN
--     IF p_status IS NULL OR p_status NOT IN ('succeeded', 'failed') THEN
--         RAISE EXCEPTION 'invalid_status: succeeded or failed';
--     END IF;
--     SELECT r.id, r.payment_id, r.status INTO v_r FROM public.order_refunds r WHERE r.id = p_refund_id;
--     IF NOT FOUND THEN
--         RETURN 'unknown_refund';
--     END IF;
--     -- The payment, then the refund row: the lock order of request_order_refund.
--     PERFORM 1 FROM public.order_payments p WHERE p.id = v_r.payment_id FOR UPDATE;
--     SELECT r.status INTO v_status FROM public.order_refunds r WHERE r.id = p_refund_id FOR UPDATE;
--     IF v_status <> 'requested' THEN
--         RETURN 'already_recorded';
--     END IF;
--     UPDATE public.order_refunds
--        SET status = p_status, provider_refund_id = nullif(btrim(p_provider_refund_id), ''),
--            failure_code = CASE WHEN p_status = 'failed' THEN nullif(btrim(p_failure_code), '') END,
--            updated_at = now()
--      WHERE id = p_refund_id;
--     IF p_status = 'succeeded' THEN
--         SELECT coalesce(sum(r.amount_minor), 0) INTO v_done
--           FROM public.order_refunds r WHERE r.payment_id = v_r.payment_id AND r.status = 'succeeded';
--         UPDATE public.order_payments
--            SET status = 'refunded', updated_at = now()
--          WHERE id = v_r.payment_id AND v_done >= amount_minor;
--     END IF;
--     RETURN 'recorded';
-- END
-- $$;
