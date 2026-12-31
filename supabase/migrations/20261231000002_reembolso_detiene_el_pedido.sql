-- reembolso_detiene_el_pedido: while its refund is under way, an order only moves to cancelled.
--
-- Django asks before each move (ventas/avance.py), but it asks before the row of the order is
-- locked: a refund requested in those milliseconds let the order go on, and the meat left while the
-- money came back. Here the refund is read with the row already locked, and request_order_refund
-- locks the same row before it writes, so one of the two always sees the other.
--
-- One trigger instead of a new body for set_order_status, redeem_delivery_code and
-- update_order_status: the three end in the same change of `status`. A refused move undoes the
-- whole call, so the delivery code of the customer stays unused.
--
-- Error: refund_under_way. SECURITY DEFINER because who moves an order may not read order_refunds;
-- search_path ''. The index idx_order_refunds_order (20261128000005) serves the lookup.
-- Order: after 20261231000001. Test: supabase/tests/reembolso_detiene_el_pedido.sql.

CREATE FUNCTION public._orders_wait_for_refund()
RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM public.order_refunds r WHERE r.order_id = NEW.id AND r.status = 'requested'
    ) THEN
        RAISE EXCEPTION 'refund_under_way: order % waits for its refund', NEW.id;
    END IF;
    RETURN NEW;
END
$$;

REVOKE ALL ON FUNCTION public._orders_wait_for_refund()
    FROM PUBLIC, anon, authenticated, service_role;

CREATE TRIGGER orders_wait_for_refund
    BEFORE UPDATE OF status ON public.orders
    FOR EACH ROW
    WHEN (OLD.status IS DISTINCT FROM NEW.status AND NEW.status <> 'cancelled')
    EXECUTE FUNCTION public._orders_wait_for_refund();

-- DOWN
-- DROP TRIGGER orders_wait_for_refund ON public.orders;
-- DROP FUNCTION public._orders_wait_for_refund();
