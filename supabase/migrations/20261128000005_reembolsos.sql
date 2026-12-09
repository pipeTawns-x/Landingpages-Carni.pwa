-- =============================================================================================
-- 20261128000005_reembolsos.sql  (round 2, datos R2: refunds and their RLS)
--
-- WRITTEN FOR REVIEW. NOT APPLIED. Eduardo applies it; no agent runs it against a shared database.
-- Proven only on the throwaway database of supabase/tests/correr.sh.
--
-- What it fixes. Rule 3 (Engram carni-mvp/prompt-tui-ronda-2): "Reembolsos solo por Stripe: a la
-- misma tarjeta, con el payment_intent, desde el modal del pedido. Nunca QR ni efectivo."
-- order_payments (20261126000002:92-108) has one status per charge (refund_pending, refunded) and no
-- record of each refund: amount, who asked, why, Stripe's refund id, success or failure. Nothing
-- bounds the refunds of a charge to what was charged.
--
-- What it adds:
--   1. order_refunds: one row per refund asked to the provider. RLS on. django: SELECT only.
--      anon and customers: no privilege at all (they never read or write refunds). Nobody inserts
--      or updates directly; the two doors below write.
--   2. request_order_refund(order, amount_minor, reason, staff) -> jsonb {refund_id,
--      payment_intent_id, amount_minor, currency, idempotency_key}. Locks the payment row. Requires
--      a card payment with a payment_intent (no_card_payment otherwise: never cash, never another
--      card), and keeps requested + succeeded refunds <= amount charged (refund_exceeds_payment).
--   3. record_refund_result(refund, provider_refund_id, 'succeeded' | 'failed', failure_code) ->
--      'recorded' | 'already_recorded' | 'unknown_refund'. When the succeeded refunds reach the
--      charge, order_payments.status becomes 'refunded'.
-- The order's own status does not change here: cancelling (and returning stock) stays a separate
-- set_order_status call, so a partial refund (for example a second batch that never came) keeps
-- the order alive.
--
-- What breaks when applied: nothing. Lock: CREATE TABLE takes SHARE ROW EXCLUSIVE on orders and
-- order_payments for the foreign keys, for milliseconds.
-- Order: after 20261128000004_minimos_editables.sql. Test: supabase/tests/reembolsos.sql.
-- =============================================================================================

CREATE TABLE public.order_refunds (
    id                 bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id           uuid        NOT NULL REFERENCES public.orders (id) ON DELETE RESTRICT,
    payment_id         bigint      NOT NULL REFERENCES public.order_payments (id) ON DELETE RESTRICT,
    amount_minor       bigint      NOT NULL CHECK (amount_minor > 0),
    currency           text        NOT NULL CHECK (currency IN ('mxn', 'usd')),
    reason             text        NOT NULL CHECK (char_length(reason) BETWEEN 1 AND 200),
    requested_by       text        NOT NULL CHECK (char_length(requested_by) BETWEEN 1 AND 100),
    status             text        NOT NULL DEFAULT 'requested'
                                   CHECK (status IN ('requested', 'succeeded', 'failed')),
    provider_refund_id text        UNIQUE CHECK (char_length(provider_refund_id) BETWEEN 1 AND 255),
    failure_code       text        CHECK (char_length(failure_code) BETWEEN 1 AND 100),
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT order_refunds_succeeded_has_id CHECK (status <> 'succeeded' OR provider_refund_id IS NOT NULL)
);
CREATE INDEX idx_order_refunds_order ON public.order_refunds (order_id);
CREATE INDEX idx_order_refunds_payment ON public.order_refunds (payment_id);

ALTER TABLE public.order_refunds ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.order_refunds FROM PUBLIC, anon, authenticated, django;
REVOKE ALL ON SEQUENCE public.order_refunds_id_seq FROM PUBLIC, anon, authenticated, django;
GRANT SELECT ON TABLE public.order_refunds TO django;
CREATE POLICY order_refunds_django_select ON public.order_refunds
    FOR SELECT TO django USING (true);

-- Errors: invalid_amount, reason_required, invalid_staff_ref, no_card_payment, refund_exceeds_payment.
CREATE FUNCTION public.request_order_refund(
    p_order_id     uuid,
    p_amount_minor bigint,
    p_reason       text,
    p_staff_ref    text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_reason text := btrim(p_reason);
    v_who    text := btrim(p_staff_ref);
    v_pay    record;
    v_taken  bigint;
    v_id     bigint;
BEGIN
    IF p_amount_minor IS NULL OR p_amount_minor <= 0 THEN
        RAISE EXCEPTION 'invalid_amount: a refund is above zero, in minor units';
    END IF;
    IF v_reason IS NULL OR v_reason = '' OR char_length(v_reason) > 200 THEN
        RAISE EXCEPTION 'reason_required: a reason of at most 200 characters';
    END IF;
    IF v_who IS NULL OR v_who = '' OR char_length(v_who) > 100 THEN
        RAISE EXCEPTION 'invalid_staff_ref: who asked, at most 100 characters';
    END IF;
    -- The order first, then its payment: the lock order of the other doors.
    PERFORM 1 FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
    SELECT p.id, p.amount_minor, p.currency, p.payment_intent_id, p.status INTO v_pay
      FROM public.order_payments p WHERE p.order_id = p_order_id FOR UPDATE;
    IF NOT FOUND OR v_pay.payment_intent_id IS NULL
       OR v_pay.status NOT IN ('paid', 'refund_pending', 'refunded') THEN
        RAISE EXCEPTION 'no_card_payment: only a card charge with its payment_intent is refunded, to the same card';
    END IF;
    SELECT coalesce(sum(r.amount_minor), 0) INTO v_taken
      FROM public.order_refunds r WHERE r.payment_id = v_pay.id AND r.status IN ('requested', 'succeeded');
    IF v_taken + p_amount_minor > v_pay.amount_minor THEN
        RAISE EXCEPTION 'refund_exceeds_payment: % of % minor units are already refunded or asked',
            v_taken, v_pay.amount_minor;
    END IF;
    INSERT INTO public.order_refunds (order_id, payment_id, amount_minor, currency, reason, requested_by)
    VALUES (p_order_id, v_pay.id, p_amount_minor, v_pay.currency, v_reason, v_who)
    RETURNING id INTO v_id;
    RETURN jsonb_build_object('refund_id', v_id, 'payment_intent_id', v_pay.payment_intent_id,
                              'amount_minor', p_amount_minor, 'currency', v_pay.currency,
                              'idempotency_key', 'refund-' || v_id);
END
$$;

-- Errors: invalid_status. Result: recorded | already_recorded | unknown_refund.
CREATE FUNCTION public.record_refund_result(
    p_refund_id          bigint,
    p_provider_refund_id text,
    p_status             text,
    p_failure_code       text
) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_r      record;
    v_status text;
    v_done   bigint;
BEGIN
    IF p_status IS NULL OR p_status NOT IN ('succeeded', 'failed') THEN
        RAISE EXCEPTION 'invalid_status: succeeded or failed';
    END IF;
    SELECT r.id, r.payment_id, r.status INTO v_r FROM public.order_refunds r WHERE r.id = p_refund_id;
    IF NOT FOUND THEN
        RETURN 'unknown_refund';
    END IF;
    -- The payment, then the refund row: the lock order of request_order_refund.
    PERFORM 1 FROM public.order_payments p WHERE p.id = v_r.payment_id FOR UPDATE;
    SELECT r.status INTO v_status FROM public.order_refunds r WHERE r.id = p_refund_id FOR UPDATE;
    IF v_status <> 'requested' THEN
        RETURN 'already_recorded';
    END IF;
    UPDATE public.order_refunds
       SET status = p_status, provider_refund_id = nullif(btrim(p_provider_refund_id), ''),
           failure_code = CASE WHEN p_status = 'failed' THEN nullif(btrim(p_failure_code), '') END,
           updated_at = now()
     WHERE id = p_refund_id;
    IF p_status = 'succeeded' THEN
        SELECT coalesce(sum(r.amount_minor), 0) INTO v_done
          FROM public.order_refunds r WHERE r.payment_id = v_r.payment_id AND r.status = 'succeeded';
        UPDATE public.order_payments
           SET status = 'refunded', updated_at = now()
         WHERE id = v_r.payment_id AND v_done >= amount_minor;
    END IF;
    RETURN 'recorded';
END
$$;

REVOKE EXECUTE ON FUNCTION public.request_order_refund(uuid, bigint, text, text) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.record_refund_result(bigint, text, text, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.request_order_refund(uuid, bigint, text, text) TO django;
GRANT EXECUTE ON FUNCTION public.record_refund_result(bigint, text, text, text) TO django;

-- DOWN
-- DO $$
-- BEGIN
--     IF EXISTS (SELECT 1 FROM public.order_refunds) THEN
--         RAISE EXCEPTION 'refunds have history: export it before reverting';
--     END IF;
-- END $$;
-- DROP FUNCTION public.record_refund_result(bigint, text, text, text);
-- DROP FUNCTION public.request_order_refund(uuid, bigint, text, text);
-- DROP TABLE public.order_refunds;
