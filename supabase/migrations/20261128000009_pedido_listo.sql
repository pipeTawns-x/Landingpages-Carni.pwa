-- =============================================================================================
-- 20261128000009_pedido_listo.sql  (round 3, datos: Productividad "tiempo de pago a listo")
--
-- WRITTEN FOR REVIEW. NOT APPLIED. Eduardo applies it; no agent runs it against a shared database.
-- Proven only on the throwaway database of supabase/tests/correr.sh.
--
-- What it fixes. Panel item 9 (Engram carni-mvp/prompt-tui-ronda-2) asks for the time from payment
-- to ready. orders has created_at (for a card order, the moment it was paid: the order is born paid)
-- but nothing says when it became ready; the only trace is a row of order_status_log.
--
-- What it adds:
--   1. orders.ready_at (timestamptz, nullable): the first moment the order reached 'ready'.
--   2. A BEFORE UPDATE OF status trigger that fills it when status changes to 'ready' and it is
--      still empty. set_order_status moves orders through that UPDATE, so it sets ready_at; any
--      other path that marks an order ready sets it the same way. Delivered or cancelled later,
--      it keeps the value.
--   3. Orders already past 'ready' take it from their order_status_log row (insert-only history,
--      read here, nothing in it changes).
--   4. panel_orders gains ready_at as its last column (CREATE OR REPLACE VIEW keeps its grants).
--
-- What breaks when applied: nothing. Lock: ADD COLUMN without a default is metadata only but takes
-- ACCESS EXCLUSIVE on orders; lock_timeout 5s makes it fail fast instead of queueing the shop. The
-- backfill UPDATE touches only orders with a ready row in the log.
-- Order: after 20261128000008_despiece_por_producto.sql. Test: supabase/tests/pedido_listo.sql.
-- =============================================================================================

SET LOCAL lock_timeout = '5s';

ALTER TABLE public.orders ADD COLUMN ready_at timestamptz;

UPDATE public.orders o
   SET ready_at = l.first_ready
  FROM (SELECT order_id, min(created_at) AS first_ready
          FROM public.order_status_log WHERE to_status = 'ready' GROUP BY order_id) l
 WHERE l.order_id = o.id AND o.ready_at IS NULL;

CREATE FUNCTION public._orders_mark_ready() RETURNS trigger
LANGUAGE plpgsql SET search_path = ''
AS $$
BEGIN
    IF NEW.status = 'ready' AND OLD.status IS DISTINCT FROM 'ready' AND NEW.ready_at IS NULL THEN
        NEW.ready_at := now();
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER orders_mark_ready
    BEFORE UPDATE OF status ON public.orders
    FOR EACH ROW EXECUTE FUNCTION public._orders_mark_ready();
REVOKE EXECUTE ON FUNCTION public._orders_mark_ready() FROM PUBLIC, anon, authenticated;

-- panel_orders as 20261128000001 left it, plus ready_at at the end.
CREATE OR REPLACE VIEW public.panel_orders AS
SELECT o.id AS order_id,
       o.status,
       o.channel,
       coalesce(o.customer_name, pr.full_name) AS customer_name,
       coalesce(o.customer_phone, pr.phone) AS customer_phone,
       o.delivery_type,
       o.delivery_address,
       o.notes,
       o.payment_method,
       o.currency,
       o.total AS total_mxn,
       o.total_usd,
       o.fx_rate_used,
       o.staff_ref,
       o.created_at,
       o.updated_at,
       coalesce((SELECT jsonb_agg(jsonb_build_object(
                        'product_id', i.product_id,
                        'product_name', p.name,
                        'sale_mode', i.sale_mode,
                        'quantity_kg', i.quantity_kg::numeric(10,3)::text,
                        'pieces', i.pieces,
                        'unit_price', i.unit_price::numeric(10,2)::text,
                        'discount', i.discount::numeric(10,2)::text,
                        'subtotal', i.subtotal::numeric(10,2)::text,
                        'note', i.note) ORDER BY i.id)
                 FROM public.order_items i
                 JOIN public.products p ON p.id = i.product_id
                 WHERE i.order_id = o.id), '[]'::jsonb) AS lines,
       o.second_batch,
       coalesce((SELECT jsonb_agg(jsonb_build_object(
                        'product_id', f.product_id,
                        'product_name', p.name,
                        'short_qty', f.short_qty::numeric(10,3)::text) ORDER BY f.product_id)
                 FROM public.order_shortfalls f
                 JOIN public.products p ON p.id = f.product_id
                 WHERE f.order_id = o.id AND f.settled_at IS NULL), '[]'::jsonb) AS shortfalls,
       o.ready_at
FROM public.orders o
LEFT JOIN public.profiles pr ON pr.id = o.user_id;

-- DOWN
-- DROP TRIGGER orders_mark_ready ON public.orders;
-- DROP FUNCTION public._orders_mark_ready();
-- -- Restore panel_orders as 20261128000001 left it (a column cannot be removed in place):
-- DROP VIEW public.panel_orders;
-- CREATE VIEW public.panel_orders AS
-- SELECT o.id AS order_id,
--        o.status,
--        o.channel,
--        coalesce(o.customer_name, pr.full_name) AS customer_name,
--        coalesce(o.customer_phone, pr.phone) AS customer_phone,
--        o.delivery_type,
--        o.delivery_address,
--        o.notes,
--        o.payment_method,
--        o.currency,
--        o.total AS total_mxn,
--        o.total_usd,
--        o.fx_rate_used,
--        o.staff_ref,
--        o.created_at,
--        o.updated_at,
--        coalesce((SELECT jsonb_agg(jsonb_build_object(
--                         'product_id', i.product_id,
--                         'product_name', p.name,
--                         'sale_mode', i.sale_mode,
--                         'quantity_kg', i.quantity_kg::numeric(10,3)::text,
--                         'pieces', i.pieces,
--                         'unit_price', i.unit_price::numeric(10,2)::text,
--                         'discount', i.discount::numeric(10,2)::text,
--                         'subtotal', i.subtotal::numeric(10,2)::text,
--                         'note', i.note) ORDER BY i.id)
--                  FROM public.order_items i
--                  JOIN public.products p ON p.id = i.product_id
--                  WHERE i.order_id = o.id), '[]'::jsonb) AS lines,
--        o.second_batch,
--        coalesce((SELECT jsonb_agg(jsonb_build_object(
--                         'product_id', f.product_id,
--                         'product_name', p.name,
--                         'short_qty', f.short_qty::numeric(10,3)::text) ORDER BY f.product_id)
--                  FROM public.order_shortfalls f
--                  JOIN public.products p ON p.id = f.product_id
--                  WHERE f.order_id = o.id AND f.settled_at IS NULL), '[]'::jsonb) AS shortfalls
-- FROM public.orders o
-- LEFT JOIN public.profiles pr ON pr.id = o.user_id;
-- REVOKE ALL ON public.panel_orders FROM PUBLIC, anon, authenticated, django;
-- GRANT SELECT ON public.panel_orders TO django;
-- ALTER TABLE public.orders DROP COLUMN ready_at;
