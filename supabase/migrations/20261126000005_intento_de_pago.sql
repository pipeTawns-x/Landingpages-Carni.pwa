-- =============================================================================================
-- 20261126000005_intento_de_pago.sql  (T9, payment sweep of docs/contratos/pagos-y-entrega.md 2.7)
--
-- WRITTEN FOR REVIEW. NOT APPLIED. Eduardo applies it; no agent runs it against a shared database.
-- Proven only on the throwaway database of supabase/tests/correr.sh.
--
-- What it fixes. The sweep (section 2.7) takes a bounded batch of open and refund_pending payments.
-- A row whose provider call keeps failing stays first in every run and starves the others. Django
-- cannot move it: the django role only reads order_payments (20261126000002, section 3 grants).
--
-- What it adds:
--   1. note_payment_attempt(order) -> 'noted' | 'not_found': bumps updated_at of an open or
--      refund_pending payment and nothing else. No status changes, safe to repeat.
--   2. idx_order_payments_sweep (updated_at, id) over open and refund_pending payments: the sweep
--      reads ORDER BY updated_at, id LIMIT n without a sort.
--   3. expire_order_payment: an OPEN payment whose order was already cancelled (for example by staff
--      while the session was open) now ends 'expired' when its session expires, instead of
--      'already_processed' with the payment open forever. No stock moves. Outcomes unchanged:
--      duplicate_event | unknown_session | already_processed | expired. DOWN restores the
--      20261126000002 body.
--
-- What breaks when applied: nothing. Lock: CREATE INDEX takes SHARE on order_payments (writes wait)
-- while it builds; the table is new in 20261126000002 and small. No other table is touched.
-- Order: after 20261126000004_usd_redondeo.sql. Test: supabase/tests/intento_de_pago.sql.
-- =============================================================================================

CREATE FUNCTION public.note_payment_attempt(p_order_id uuid) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
    UPDATE public.order_payments SET updated_at = now()
     WHERE order_id = p_order_id AND status IN ('open', 'refund_pending');
    RETURN CASE WHEN FOUND THEN 'noted' ELSE 'not_found' END;
END
$$;

CREATE INDEX idx_order_payments_sweep ON public.order_payments (updated_at, id)
    WHERE status IN ('open', 'refund_pending');

-- 3. Expiry of the payment of an order that was already cancelled ---------------------------------
CREATE OR REPLACE FUNCTION public.expire_order_payment(p_event_id text, p_session_id text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_pay    record;
    v_status text;
BEGIN
    SELECT p.id, p.order_id, p.status INTO v_pay
      FROM public.order_payments p WHERE p.session_id = p_session_id FOR UPDATE;
    IF p_event_id IS NOT NULL
       AND NOT public.record_payment_event(p_event_id, 'checkout.session.expired', v_pay.order_id) THEN
        RETURN 'duplicate_event';
    END IF;
    IF v_pay.id IS NULL THEN
        RETURN 'unknown_session';
    END IF;
    SELECT o.status INTO v_status FROM public.orders o WHERE o.id = v_pay.order_id FOR UPDATE;
    IF v_pay.status <> 'open' OR v_status NOT IN ('pending', 'cancelled') THEN
        RETURN 'already_processed';
    END IF;
    -- A cancelled order took no stock and released its reservation already: only the payment ends.
    IF v_status = 'pending' THEN
        PERFORM public.set_order_status(v_pay.order_id, 'cancelled', 'stripe');
    END IF;
    UPDATE public.order_payments SET status = 'expired', updated_at = now() WHERE id = v_pay.id;
    RETURN 'expired';
END
$$;

REVOKE EXECUTE ON FUNCTION public.note_payment_attempt(uuid) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.note_payment_attempt(uuid) TO django;

-- DOWN
-- -- Restore expire_order_payment from 20261126000002, unchanged:
-- CREATE OR REPLACE FUNCTION public.expire_order_payment(p_event_id text, p_session_id text) RETURNS text
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_pay    record;
--     v_status text;
-- BEGIN
--     SELECT p.id, p.order_id, p.status INTO v_pay
--       FROM public.order_payments p WHERE p.session_id = p_session_id FOR UPDATE;
--     IF p_event_id IS NOT NULL
--        AND NOT public.record_payment_event(p_event_id, 'checkout.session.expired', v_pay.order_id) THEN
--         RETURN 'duplicate_event';
--     END IF;
--     IF v_pay.id IS NULL THEN
--         RETURN 'unknown_session';
--     END IF;
--     SELECT o.status INTO v_status FROM public.orders o WHERE o.id = v_pay.order_id FOR UPDATE;
--     IF v_pay.status <> 'open' OR v_status <> 'pending' THEN
--         RETURN 'already_processed';
--     END IF;
--     PERFORM public.set_order_status(v_pay.order_id, 'cancelled', 'stripe');
--     UPDATE public.order_payments SET status = 'expired', updated_at = now() WHERE id = v_pay.id;
--     RETURN 'expired';
-- END
-- $$;
-- DROP INDEX public.idx_order_payments_sweep;
-- DROP FUNCTION public.note_payment_attempt(uuid);
