-- =============================================================================================
-- 20261229000003_folio_del_dia.sql  (Eduardo, 2026-12-28: the number of an order starts again at 1
-- every day; the long code stays inside)
--
-- WRITTEN FOR REVIEW. NOT APPLIED. Eduardo applies it; no agent runs it against a shared database.
-- Proven only on the throwaway database of supabase/tests/correr.sh.
--
-- What it fixes. The store calls an order by the first eight characters of its uuid («34da1628»),
-- which nobody can say out loud over a counter.
--
-- What it adds:
--   1. orders.daily_number (integer, nullable): 1, 2, 3… in the order they are created, starting
--      again every day of the store (America/Mexico_City). An order is born paid, so the numbers of
--      a day have no holes. The uuid is still the key of the order.
--   2. order_daily_numbers: the last number given each day. Only the trigger reads or writes it.
--   3. A BEFORE INSERT trigger that gives the number. It ignores a number sent by whoever inserts.
--   4. A unique index: two orders of one day never share a number.
--   5. panel_orders gains daily_number as its last column (CREATE OR REPLACE VIEW keeps its grants).
--
-- Two orders at once: the second waits on the row of the day until the first one commits, and a sale
-- that fails gives its number back. Every door inserts the order before it locks the products
-- (_lock_order_products needs its lines), and nothing else takes that row, so no lock order changes.
--
-- What breaks when applied: nothing. Orders from before keep daily_number empty and are still called
-- by their code: no stored row is touched. Lock: ADD COLUMN without a default is metadata only but
-- takes ACCESS EXCLUSIVE on orders; lock_timeout 5s makes it fail fast instead of queueing the shop.
-- Order: after 20261229000002_nivel_por_semana.sql. Test: supabase/tests/folio_del_dia.sql and
-- supabase/tests/folio_del_dia_bloqueo.sh.
-- =============================================================================================

SET LOCAL lock_timeout = '5s';

CREATE TABLE public.order_daily_numbers (
    day         date PRIMARY KEY,
    last_number integer NOT NULL CHECK (last_number > 0)
);
COMMENT ON TABLE public.order_daily_numbers IS
    'The last order number given on each day of the store. Only the trigger of orders uses it.';
ALTER TABLE public.order_daily_numbers ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.order_daily_numbers FROM PUBLIC, anon, authenticated, service_role, django;

ALTER TABLE public.orders ADD COLUMN daily_number integer;
COMMENT ON COLUMN public.orders.daily_number IS
    'What people call the order: 1, 2, 3… and again from 1 the next day. Empty before 20261229000003.';
CREATE UNIQUE INDEX orders_daily_number_of_the_day
    ON public.orders (((created_at AT TIME ZONE 'America/Mexico_City')::date), daily_number);

-- SECURITY DEFINER: nobody else may touch the counter, whatever role inserts the order.
CREATE FUNCTION public._orders_daily_number() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
    INSERT INTO public.order_daily_numbers AS n (day, last_number)
    VALUES ((coalesce(NEW.created_at, now()) AT TIME ZONE 'America/Mexico_City')::date, 1)
    ON CONFLICT (day) DO UPDATE SET last_number = n.last_number + 1
    RETURNING n.last_number INTO NEW.daily_number;
    RETURN NEW;
END
$$;
CREATE TRIGGER orders_daily_number
    BEFORE INSERT ON public.orders
    FOR EACH ROW EXECUTE FUNCTION public._orders_daily_number();
REVOKE EXECUTE ON FUNCTION public._orders_daily_number() FROM PUBLIC, anon, authenticated;

-- panel_orders as 20261222000001 left it, plus daily_number at the end.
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
                        'note', i.note)
                        || coalesce((SELECT jsonb_build_object('components', jsonb_agg(jsonb_build_object(
                                                'product_id', c.product_id,
                                                'name', c.name,
                                                'amount', c.amount::text,
                                                'unit', c.unit,
                                                'detail', c.detail,
                                                'is_extra', c.is_extra) ORDER BY c.position, c.id))
                                     FROM public.order_item_components c
                                     WHERE c.order_item_id = i.id
                                     HAVING count(*) > 0), '{}'::jsonb)
                        ORDER BY i.id)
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
       o.ready_at,
       o.daily_number
FROM public.orders o
LEFT JOIN public.profiles pr ON pr.id = o.user_id;

-- DOWN
-- DROP TRIGGER orders_daily_number ON public.orders;
-- DROP FUNCTION public._orders_daily_number();
-- -- Restore panel_orders as 20261222000001 left it (a column cannot be removed in place):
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
--                         'note', i.note)
--                         || coalesce((SELECT jsonb_build_object('components', jsonb_agg(jsonb_build_object(
--                                                 'product_id', c.product_id,
--                                                 'name', c.name,
--                                                 'amount', c.amount::text,
--                                                 'unit', c.unit,
--                                                 'detail', c.detail,
--                                                 'is_extra', c.is_extra) ORDER BY c.position, c.id))
--                                      FROM public.order_item_components c
--                                      WHERE c.order_item_id = i.id
--                                      HAVING count(*) > 0), '{}'::jsonb)
--                         ORDER BY i.id)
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
--                  WHERE f.order_id = o.id AND f.settled_at IS NULL), '[]'::jsonb) AS shortfalls,
--        o.ready_at
-- FROM public.orders o
-- LEFT JOIN public.profiles pr ON pr.id = o.user_id;
-- REVOKE ALL ON public.panel_orders FROM PUBLIC, anon, authenticated, django;
-- GRANT SELECT ON public.panel_orders TO django;
-- DROP INDEX public.orders_daily_number_of_the_day;
-- ALTER TABLE public.orders DROP COLUMN daily_number;
-- DROP TABLE public.order_daily_numbers;
