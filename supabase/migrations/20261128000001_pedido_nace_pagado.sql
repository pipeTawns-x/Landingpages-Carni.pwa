-- =============================================================================================
-- 20261128000001_pedido_nace_pagado.sql  (round 2, datos R1: the order is born paid)
--
-- WRITTEN FOR REVIEW. NOT APPLIED. Eduardo applies it; no agent runs it against a shared database.
-- Proven only on the throwaway database of supabase/tests/correr.sh.
--
-- What it fixes. Eduardo's rule 1 (Engram carni-mvp/prompt-tui-ronda-2): "no se levanta ningún
-- pedido, no se levanta absolutamente nada, ni se aparta nada si no se paga". The migrations of
-- commits 6bf95fcb and a92e425b (applied to no database) built the opposite:
--   - create_order_checkout (20261126000006_minimo_por_entrega.sql:30, :192) inserts a PENDING order
--     before any payment, visible to the panel and its metrics;
--   - reserve_order_stock + stock_reservations (20261126000002_pagos_y_entrega.sql:121, :382) hold
--     stock with an expiry for an unpaid order;
--   - abandon_order_payment, expire_order_payment and note_payment_attempt + idx_order_payments_sweep
--     (20261126000002:564-617, 20261126000005:27-38) exist to sweep unpaid orders;
--   - confirm_order_payment (20261126000002:542-553) CANCELS a paid order when stock is short, which
--     breaks rule 2: "Nunca se niega la venta por stock".
-- This migration replaces them. Those files are not edited.
--
-- What it adds:
--   1. checkout_attempts: the only thing that exists before payment. RLS on, no privilege for any
--      client role and none for django either: the panel cannot list or count attempts. Django
--      reaches them only through the doors below.
--   2. orders.second_batch (boolean) and order_shortfalls (order, product, what is owed): the
--      "segundo lote" flag and its detail. order_shortfalls is read-only for django.
--   3. _order_stock_split(order): the one split rule of 20261126000002:183-246 (own stock first,
--      then the source, exact grams) that never raises: what is missing comes back as a shortfall
--      row. _order_stock_needs keeps its signature and messages and raises on the first shortfall,
--      so set_order_status (staff orders) keeps its rule; _take_order_stock is the never-refuse path.
--   4. _freeze_order_costs(order): the cost snapshot that set_order_status already wrote, as one
--      helper so the webhook and the staff confirm do not hold two copies.
--   5. Doors for Django (SECURITY DEFINER, search_path '', EXECUTE only for django):
--        open_checkout_attempt(...)  -> jsonb   (validates and prices like create_order_checkout)
--        attach_checkout_attempt_session(attempt, session, expires_at)
--        complete_checkout_attempt(event, session, attempt, amount_minor, currency, payment_intent) -> jsonb
--        expire_checkout_attempt(event, session) -> text
--        checkout_attempt_result(attempt) -> jsonb   (for the success page)
--        abandon_checkout_attempt(attempt) -> text  (the provider never gave a session)
--   7. panel_orders gains second_batch and shortfalls (appended columns, CREATE OR REPLACE VIEW).
--   6. panel_stock_ledger_gaps: products whose stock differs from the sum of their movements
--      (rule 4: "el panel avisa si no cuadra"), and an opening-balance movement for every product
--      whose stock was set without one (the seed), so the invariant holds from today.
--
-- What it removes (guarded: it refuses when any row of the pending-order model exists):
--   create_order_checkout, reserve_order_stock, open_order_payment, attach_checkout_session,
--   confirm_order_payment, expire_order_payment, abandon_order_payment, note_payment_attempt,
--   _reserved_by_others, the table stock_reservations and the two sweep indexes of order_payments.
--   order_payments, payment_events, settle_refund and the delivery-code doors stay: a payment row is
--   now born 'paid' together with its order.
--
-- What breaks when applied: Django code that calls any removed door (backend/ventas/payments/,
-- the sweep). The backend teammate moves to the doors above in the same round.
--
-- Lock level: ALTER TABLE orders ADD COLUMN ... DEFAULT false is metadata only (constant default, no
-- rewrite), but it needs ACCESS EXCLUSIVE on orders, and it waits behind every open transaction that
-- touches orders while every later query queues behind it. lock_timeout = 5s (first statement) makes
-- the migration fail fast instead of stalling the shop; run it again when the shop is quiet. The
-- opening balance locks products and stock_movements in SHARE mode (writes wait) while it inserts
-- one row per product. New tables take SHARE ROW EXCLUSIVE on orders, products and profiles for
-- their foreign keys. DROP TABLE takes ACCESS EXCLUSIVE on stock_reservations, empty by the guard.
--
-- Concurrency: complete_checkout_attempt locks the attempt row, then creates the order, then locks the
-- products of the order by ascending id (_lock_order_products, the T7b order). Two webhooks for the
-- last kilo serialize on the product row; the second reads the stock after the first committed and
-- is born second batch.
--
-- Order: after 20261127000001_product_images_admin_upload.sql. Test: supabase/tests/pedido_nace_pagado.sql.
-- =============================================================================================

-- Fail fast instead of queueing the shop behind this migration (see Lock level above).
SET LOCAL lock_timeout = '5s';

-- 0. Guard: the pending-order model must be unused ----------------------------------------------
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM public.stock_reservations) THEN
        RAISE EXCEPTION 'stock_reservations has rows: the pending-order model was used; review before applying';
    END IF;
    IF EXISTS (SELECT 1 FROM public.order_payments WHERE status IN ('open', 'expired', 'mismatch')) THEN
        RAISE EXCEPTION 'order_payments holds payments of pending orders; review before applying';
    END IF;
    -- A card order still pending was born unpaid by create_order_checkout: it must be settled
    -- (paid and confirmed, or cancelled) by hand before this model goes away.
    IF EXISTS (SELECT 1 FROM public.orders WHERE status = 'pending' AND payment_method = 'tarjeta') THEN
        RAISE EXCEPTION 'orders holds pending card orders of create_order_checkout; settle them before applying';
    END IF;
END $$;

-- 1. Retire the pending order, the stock hold and the unpaid sweep --------------------------------
DROP FUNCTION public.create_order_checkout(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text);
DROP FUNCTION public.abandon_order_payment(uuid);
DROP FUNCTION public.note_payment_attempt(uuid);
DROP FUNCTION public.expire_order_payment(text, text);
DROP FUNCTION public.confirm_order_payment(text, text, uuid, bigint, text, text);
DROP FUNCTION public.attach_checkout_session(uuid, text, timestamptz);
DROP FUNCTION public.open_order_payment(uuid, text, bigint, text);
DROP FUNCTION public.reserve_order_stock(uuid, timestamptz);
DROP FUNCTION public._reserved_by_others(integer, uuid);
DROP INDEX public.idx_order_payments_sweep;
DROP INDEX public.idx_order_payments_open_expiry;
DROP TABLE public.stock_reservations;

-- 2. Second batch ------------------------------------------------------------------------------
ALTER TABLE public.orders ADD COLUMN second_batch boolean NOT NULL DEFAULT false;

-- What a second-batch order still owes, per product sold, in that product's stock unit (kg, or
-- whole pieces).
CREATE TABLE public.order_shortfalls (
    order_id   uuid          NOT NULL REFERENCES public.orders (id) ON DELETE RESTRICT,
    product_id integer       NOT NULL REFERENCES public.products (id) ON DELETE RESTRICT,
    short_qty  numeric(10,3) NOT NULL CHECK (short_qty <> 'NaN' AND short_qty > 0),
    created_at timestamptz   NOT NULL DEFAULT now(),
    -- Set when nothing is owed any more (the order was cancelled). The row stays as history.
    settled_at timestamptz,
    PRIMARY KEY (order_id, product_id)
);
-- What the panel asks when stock arrives: which orders owe this product.
CREATE INDEX idx_order_shortfalls_product ON public.order_shortfalls (product_id);

-- 3. Checkout attempts ------------------------------------------------------------------------
-- The closed lines and the customer, as Django sent them, until the provider says paid.
CREATE TABLE public.checkout_attempts (
    id               uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
    provider         text          NOT NULL DEFAULT 'stripe' CHECK (provider IN ('stripe', 'paypal')),
    session_id       text          UNIQUE CHECK (char_length(session_id) BETWEEN 1 AND 255),
    status           text          NOT NULL DEFAULT 'open'
                                   CHECK (status IN ('open', 'completed', 'expired', 'abandoned', 'mismatch')),
    lines            jsonb         NOT NULL CHECK (jsonb_typeof(lines) = 'array'),
    shipping_mxn     numeric(12,2) NOT NULL CHECK (shipping_mxn <> 'NaN' AND shipping_mxn >= 0),
    total_mxn        numeric(12,2) NOT NULL CHECK (total_mxn <> 'NaN' AND total_mxn > 0),
    currency         text          NOT NULL CHECK (currency IN ('MXN', 'USD')),
    fx_rate          numeric(12,4) CHECK (fx_rate IS NULL OR (fx_rate <> 'NaN' AND fx_rate > 0)),
    total_usd        numeric(12,2) CHECK (total_usd IS NULL OR (total_usd <> 'NaN' AND total_usd > 0)),
    amount_minor     bigint        NOT NULL CHECK (amount_minor > 0),
    customer_name    text          NOT NULL CHECK (char_length(customer_name) BETWEEN 1 AND 120),
    customer_phone   text          CHECK (char_length(customer_phone) <= 20),
    phone_digits     text          CHECK (phone_digits ~ '^[0-9]{7,20}$'),
    user_id          uuid          REFERENCES public.profiles (id) ON DELETE CASCADE,
    delivery_type    text          NOT NULL CHECK (delivery_type IN ('pickup', 'delivery')),
    delivery_address jsonb         NOT NULL DEFAULT '{}'::jsonb CHECK (jsonb_typeof(delivery_address) = 'object'),
    notes            text          CHECK (char_length(notes) <= 500),
    channel          text          NOT NULL CHECK (channel IN ('web', 'whatsapp')),
    order_id         uuid          UNIQUE REFERENCES public.orders (id) ON DELETE RESTRICT,
    expires_at       timestamptz   NOT NULL,
    created_at       timestamptz   NOT NULL DEFAULT now(),
    updated_at       timestamptz   NOT NULL DEFAULT now(),
    CONSTRAINT checkout_attempts_usd_has_rate
        CHECK ((currency = 'USD') = (fx_rate IS NOT NULL AND total_usd IS NOT NULL)),
    CONSTRAINT checkout_attempts_completed_has_order CHECK ((status = 'completed') = (order_id IS NOT NULL)),
    CONSTRAINT checkout_attempts_guest_has_phone CHECK (user_id IS NOT NULL OR phone_digits IS NOT NULL)
);
-- The cap of open attempts per phone reads these.
CREATE INDEX idx_checkout_attempts_open_phone ON public.checkout_attempts (phone_digits, expires_at)
    WHERE status = 'open';
CREATE INDEX idx_checkout_attempts_user ON public.checkout_attempts (user_id) WHERE user_id IS NOT NULL;

-- Money that arrived and could not become an order (F4, F8): one row per attempt, readable by
-- django for the panel, with what staff needs to refund (payment_intent, amounts). No customer data.
CREATE TABLE public.checkout_mismatches (
    id                    bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    attempt_id            uuid        NOT NULL UNIQUE REFERENCES public.checkout_attempts (id) ON DELETE RESTRICT,
    session_id            text        NOT NULL CHECK (char_length(session_id) BETWEEN 1 AND 255),
    event_id              text        NOT NULL CHECK (char_length(event_id) BETWEEN 1 AND 255),
    payment_intent_id     text        CHECK (char_length(payment_intent_id) BETWEEN 1 AND 255),
    reason                text        NOT NULL CHECK (reason IN ('attempt', 'amount', 'currency', 'product_missing')),
    expected_amount_minor bigint      NOT NULL,
    paid_amount_minor     bigint,
    expected_currency     text        NOT NULL,
    paid_currency         text        CHECK (char_length(paid_currency) <= 10),
    created_at            timestamptz NOT NULL DEFAULT now(),
    resolved_at           timestamptz,
    resolved_by           text        CHECK (char_length(resolved_by) BETWEEN 1 AND 100),
    resolution_note       text        CHECK (char_length(resolution_note) <= 500),
    CONSTRAINT checkout_mismatches_resolved_together CHECK ((resolved_at IS NULL) = (resolved_by IS NULL))
);
-- The panel lists the open ones.
CREATE INDEX idx_checkout_mismatches_open ON public.checkout_mismatches (created_at) WHERE resolved_at IS NULL;

-- RLS on. No role reads checkout_attempts directly (not even django); django reads shortfalls.
ALTER TABLE public.checkout_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.order_shortfalls  ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.checkout_attempts, public.order_shortfalls FROM PUBLIC, anon, authenticated, django;
GRANT SELECT ON TABLE public.order_shortfalls TO django;
CREATE POLICY order_shortfalls_django_select ON public.order_shortfalls
    FOR SELECT TO django USING (true);
ALTER TABLE public.checkout_mismatches ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.checkout_mismatches FROM PUBLIC, anon, authenticated, django;
REVOKE ALL ON SEQUENCE public.checkout_mismatches_id_seq FROM PUBLIC, anon, authenticated, django;
GRANT SELECT ON TABLE public.checkout_mismatches TO django;
CREATE POLICY checkout_mismatches_django_select ON public.checkout_mismatches
    FOR SELECT TO django USING (true);

-- 4. The one split rule, without refusal ---------------------------------------------------------
-- Rows per product that holds the stock (holder_id) for the product sold (sold_id):
--   qty > 0        what the order takes from holder_id now;
--   short_qty > 0  what is missing, in the unit of sold_id, with the message the staff confirm raises.
-- The caller locks the order and its products first.
CREATE FUNCTION public._order_stock_split(p_order_id uuid)
RETURNS TABLE (holder_id integer, sold_id integer, qty numeric, short_qty numeric, short_msg text)
LANGUAGE plpgsql STABLE SET search_path = ''
AS $$
DECLARE
    v_row     record;
    v_used    jsonb := '{}'::jsonb;   -- what earlier lines already took, per holder
    v_avail   numeric;
    v_own     numeric;
    v_rest    numeric;
    v_rest_kg numeric;
    v_take    numeric;                -- in the unit of the product sold
    v_take_kg numeric;
BEGIN
    FOR v_row IN
        SELECT oi.product_id AS pid, p.name AS pname, p.stock AS stock, p.track_stock,
               p.stock_unit, p.source_product_id AS src, cs.avg_piece_weight_kg AS piece_kg,
               -- A product counted in pieces needs whole pieces, also for a weight or money line
               -- closed before the product switched to pieces: its kilos round up to pieces of the
               -- standard weight (F3).
               sum(CASE WHEN p.stock_unit <> 'piece' THEN oi.quantity_kg
                        WHEN oi.pieces IS NOT NULL THEN oi.pieces::numeric
                        ELSE ceil(oi.quantity_kg / cs.avg_piece_weight_kg) END) AS need,
               -- ...unless it has no standard weight: then nothing can say how many pieces it takes.
               bool_or(p.stock_unit = 'piece' AND oi.pieces IS NULL AND oi.quantity_kg > 0
                       AND cs.avg_piece_weight_kg IS NULL) AS unweighable
        FROM public.order_items oi
        JOIN public.products p ON p.id = oi.product_id
        LEFT JOIN public.product_cut_specs cs ON cs.product_id = p.id
        WHERE oi.order_id = p_order_id AND (p.track_stock OR p.source_product_id IS NOT NULL)
        GROUP BY oi.product_id, p.name, p.stock, p.track_stock, p.stock_unit,
                 p.source_product_id, cs.avg_piece_weight_kg
        ORDER BY oi.product_id
    LOOP
        -- A weight line of a piece product with no standard weight: owe at least one piece and say
        -- why. products_piece_stock_needs_pieces sells a piece product only by pieces, so this is
        -- only reached when the product switched to pieces after the line was closed.
        IF v_row.unweighable THEN
            holder_id := v_row.pid; sold_id := v_row.pid; qty := 0;
            short_qty := greatest(coalesce(v_row.need, 0), 1);
            short_msg := format('%s has no standard piece weight', v_row.pname);
            RETURN NEXT;
            CONTINUE;
        END IF;
        CONTINUE WHEN v_row.need <= 0;
        v_own := 0;
        IF v_row.track_stock THEN
            v_avail := v_row.stock - coalesce((v_used ->> v_row.pid::text)::numeric, 0);
            v_own := least(greatest(v_avail, 0), v_row.need);
        END IF;
        IF v_own > 0 THEN
            v_used := v_used || jsonb_build_object(v_row.pid::text,
                          coalesce((v_used ->> v_row.pid::text)::numeric, 0) + v_own);
            holder_id := v_row.pid; sold_id := v_row.pid; qty := v_own; short_qty := 0; short_msg := NULL;
            RETURN NEXT;
        END IF;
        v_rest := v_row.need - v_own;
        CONTINUE WHEN v_rest <= 0;

        IF v_row.src IS NULL THEN
            holder_id := v_row.pid; sold_id := v_row.pid; qty := 0; short_qty := v_rest;
            short_msg := format('%s needs %s, only %s in stock', v_row.pname, v_row.need, v_row.stock);
            RETURN NEXT;
            CONTINUE;
        END IF;
        IF v_row.stock_unit = 'piece' AND v_row.piece_kg IS NULL THEN
            holder_id := v_row.src; sold_id := v_row.pid; qty := 0; short_qty := v_rest;
            short_msg := format('%s has no standard piece weight', v_row.pname);
            RETURN NEXT;
            CONTINUE;
        END IF;

        -- Exactly the grams sold (L25): no yield factor enters the deduction.
        v_rest_kg := round(CASE WHEN v_row.stock_unit = 'piece'
                                THEN v_rest * v_row.piece_kg ELSE v_rest END, 3);
        SELECT s.stock - coalesce((v_used ->> s.id::text)::numeric, 0)
          INTO v_avail FROM public.products s WHERE s.id = v_row.src;
        v_avail := greatest(coalesce(v_avail, 0), 0);
        IF v_avail >= v_rest_kg THEN
            v_take := v_rest;
            v_take_kg := v_rest_kg;
        ELSIF v_row.stock_unit = 'piece' THEN
            -- Whole pieces only (rule 5): the source gives the pieces it can cover.
            v_take := least(floor(v_avail / v_row.piece_kg), v_rest);
            v_take_kg := round(v_take * v_row.piece_kg, 3);
        ELSE
            v_take := v_avail;
            v_take_kg := v_avail;
        END IF;
        IF v_take_kg > 0 THEN
            v_used := v_used || jsonb_build_object(v_row.src::text,
                          coalesce((v_used ->> v_row.src::text)::numeric, 0) + v_take_kg);
            holder_id := v_row.src; sold_id := v_row.pid; qty := v_take_kg; short_qty := 0; short_msg := NULL;
            RETURN NEXT;
        END IF;
        IF v_take < v_rest THEN
            holder_id := v_row.src; sold_id := v_row.pid; qty := 0; short_qty := v_rest - v_take;
            short_msg := format('%s needs %s kg from its source', v_row.pname, v_rest_kg);
            RETURN NEXT;
        END IF;
    END LOOP;
END
$$;

-- Same signature, rows and messages as 20261126000002:183-246, now on top of the split.
-- Used by set_order_status: a staff order is confirmed only when the stock is there.
CREATE OR REPLACE FUNCTION public._order_stock_needs(p_order_id uuid)
RETURNS TABLE (holder_id integer, sold_id integer, qty numeric)
LANGUAGE plpgsql STABLE SET search_path = ''
AS $$
DECLARE
    v_row record;
BEGIN
    FOR v_row IN SELECT * FROM public._order_stock_split(p_order_id) s LOOP
        IF v_row.short_qty > 0 THEN
            RAISE EXCEPTION 'insufficient_stock: %', v_row.short_msg;
        END IF;
        holder_id := v_row.holder_id; sold_id := v_row.sold_id; qty := v_row.qty;
        RETURN NEXT;
    END LOOP;
END
$$;

-- The never-refuse path of a paid order: take what there is, owe the rest. true = second batch.
CREATE FUNCTION public._take_order_stock(p_order_id uuid, p_actor text) RETURNS boolean
LANGUAGE plpgsql SET search_path = ''
AS $$
DECLARE
    v_row   record;
    v_short boolean := false;
BEGIN
    PERFORM public._lock_order_products(p_order_id);
    FOR v_row IN SELECT * FROM public._order_stock_split(p_order_id) s LOOP
        IF v_row.qty > 0 THEN
            UPDATE public.products SET stock = stock - v_row.qty WHERE id = v_row.holder_id;
            INSERT INTO public.stock_movements (product_id, delta, reason, order_id, staff_ref, via_product_id)
            VALUES (v_row.holder_id, -v_row.qty, 'sale', p_order_id, left(p_actor, 100),
                    CASE WHEN v_row.holder_id <> v_row.sold_id THEN v_row.sold_id END);
        END IF;
        IF v_row.short_qty > 0 THEN
            INSERT INTO public.order_shortfalls AS f (order_id, product_id, short_qty)
            VALUES (p_order_id, v_row.sold_id, v_row.short_qty)
            ON CONFLICT (order_id, product_id) DO UPDATE SET short_qty = f.short_qty + EXCLUDED.short_qty;
            v_short := true;
        END IF;
    END LOOP;
    IF v_short THEN
        UPDATE public.orders SET second_batch = true WHERE id = p_order_id;
    END IF;
    RETURN v_short;
END
$$;

-- The cost snapshot of a confirmed order (the INSERT of set_order_status, 20261126000002:309-324).
CREATE FUNCTION public._freeze_order_costs(p_order_id uuid) RETURNS void
LANGUAGE plpgsql SET search_path = ''
AS $$
BEGIN
    INSERT INTO public.order_item_costs
        (order_item_id, cost_per_kg_frozen, cost_per_piece_frozen, yield_pct_frozen, total_cost_frozen)
    SELECT oi.id,
           CASE WHEN p.price_unit =  'kg' THEN pc.cost_per_kg END,
           CASE WHEN p.price_unit <> 'kg' THEN pc.cost_per_piece END,
           CASE WHEN p.price_unit =  'kg' THEN pc.yield_pct END,
           CASE WHEN p.price_unit = 'kg'
                THEN round(oi.quantity_kg * pc.cost_per_kg / (pc.yield_pct / 100), 2)
                ELSE round(coalesce(oi.pieces, 0) * pc.cost_per_piece, 2) END
    FROM public.order_items oi
    JOIN public.products p ON p.id = oi.product_id
    JOIN public.product_costs pc ON pc.product_id = oi.product_id
    WHERE oi.order_id = p_order_id
      AND ((p.price_unit = 'kg' AND pc.cost_per_kg IS NOT NULL)
           OR (p.price_unit <> 'kg' AND pc.cost_per_piece IS NOT NULL))
    ON CONFLICT (order_item_id) DO NOTHING;
END
$$;

-- 5. set_order_status: the body of 20261126000002:261-361 without the reservation updates, and a
-- cancel settles the order's open shortfalls ----------------------------------------------------
CREATE OR REPLACE FUNCTION public.set_order_status(
    p_order_id   uuid,
    p_new_status text,
    p_actor      text DEFAULT NULL
) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_from    text;
    v_allowed text[];
    v_row     record;
BEGIN
    IF p_new_status IS NULL
       OR p_new_status NOT IN ('pending', 'confirmed', 'preparing', 'ready', 'delivered', 'cancelled') THEN
        RAISE EXCEPTION 'invalid_status: %', coalesce(p_new_status, 'NULL');
    END IF;

    SELECT o.status INTO v_from FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'order_not_found: %', coalesce(p_order_id::text, 'NULL');
    END IF;

    v_allowed := CASE v_from
        WHEN 'pending'   THEN ARRAY['confirmed', 'cancelled']
        WHEN 'confirmed' THEN ARRAY['preparing', 'cancelled']
        WHEN 'preparing' THEN ARRAY['ready', 'cancelled']
        WHEN 'ready'     THEN ARRAY['delivered', 'cancelled']
        ELSE ARRAY[]::text[]
    END;
    IF NOT (p_new_status = ANY (v_allowed)) THEN
        RAISE EXCEPTION 'invalid_transition: % -> %', v_from, p_new_status;
    END IF;

    IF v_from = 'pending' AND p_new_status = 'confirmed' THEN
        PERFORM public._lock_order_products(p_order_id);

        FOR v_row IN SELECT * FROM public._order_stock_needs(p_order_id) LOOP
            UPDATE public.products SET stock = stock - v_row.qty WHERE id = v_row.holder_id;
            INSERT INTO public.stock_movements (product_id, delta, reason, order_id, staff_ref, via_product_id)
            VALUES (v_row.holder_id, -v_row.qty, 'sale', p_order_id, left(p_actor, 100),
                    CASE WHEN v_row.holder_id <> v_row.sold_id THEN v_row.sold_id END);
        END LOOP;

        PERFORM public._take_order_lots(p_order_id);
        PERFORM public._freeze_order_costs(p_order_id);

    ELSIF p_new_status = 'cancelled' AND v_from <> 'pending' THEN
        PERFORM 1
        FROM public.products p
        WHERE p.id IN (SELECT m.product_id FROM public.stock_movements m WHERE m.order_id = p_order_id)
        ORDER BY p.id
        FOR UPDATE;

        FOR v_row IN
            SELECT m.product_id AS pid, m.via_product_id AS via, -sum(m.delta) AS qty
            FROM public.stock_movements m
            WHERE m.order_id = p_order_id AND m.reason IN ('sale', 'cancel')
            GROUP BY m.product_id, m.via_product_id
            HAVING sum(m.delta) < 0
            ORDER BY m.product_id, m.via_product_id
        LOOP
            UPDATE public.products SET stock = stock + v_row.qty WHERE id = v_row.pid;
            INSERT INTO public.stock_movements (product_id, delta, reason, order_id, staff_ref, via_product_id)
            VALUES (v_row.pid, v_row.qty, 'cancel', p_order_id, left(p_actor, 100), v_row.via);
        END LOOP;

        PERFORM public._return_order_lots(p_order_id);
    END IF;

    -- A cancelled order owes nothing: its second-batch shortfall leaves the list of what is owed.
    IF p_new_status = 'cancelled' THEN
        UPDATE public.order_shortfalls SET settled_at = now()
         WHERE order_id = p_order_id AND settled_at IS NULL;
    END IF;

    UPDATE public.orders SET status = p_new_status WHERE id = p_order_id;
    INSERT INTO public.order_status_log (order_id, from_status, to_status, actor)
    VALUES (p_order_id, v_from, p_new_status, left(p_actor, 100));

    RETURN p_new_status;
END;
$$;

-- 6. Doors for Django ------------------------------------------------------------------------
-- Before payment: validate and price the closed lines exactly as create_order_checkout did
-- (20261126000006:71-189), and store an attempt. No order, no line, no stock, no payment row.
-- Stock is never checked here (rule 2). Errors (prefix before the colon): invalid_customer_name,
-- invalid_customer_phone, invalid_customer, invalid_channel, invalid_delivery_type, notes_too_long,
-- invalid_address, invalid_currency, invalid_items, too_many_pending, product_not_found,
-- sale_mode_not_allowed, line_too_heavy, below_minimum_order, above_maximum_order.
CREATE FUNCTION public.open_checkout_attempt(
    p_lines            jsonb,
    p_shipping_mxn     numeric,
    p_currency         text,
    p_fx_rate          numeric,
    p_customer_name    text,
    p_customer_phone   text,
    p_user_id          uuid,
    p_delivery_type    text,
    p_delivery_address jsonb,
    p_notes            text,
    p_channel          text,
    p_provider         text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_name      text := nullif(btrim(p_customer_name), '');
    v_phone     text := nullif(btrim(p_customer_phone), '');
    v_digits    text;
    v_open      integer;
    v_set       record;
    v_line      jsonb;
    v_prod      record;
    v_pid       integer;
    v_mode      text;
    v_kg        numeric;
    v_pieces    integer;
    v_price     numeric;
    v_sub       numeric;
    v_disc      numeric;
    v_note      text;
    v_sum       numeric := 0;
    v_store_min numeric;
    v_total     numeric;
    v_usd       numeric;
    v_minor     bigint;
    v_expires   timestamptz;
    v_id        uuid;
    i           integer;
BEGIN
    -- Who and where -----------------------------------------------------------------------
    IF v_name IS NULL OR char_length(v_name) > 120 THEN
        RAISE EXCEPTION 'invalid_customer_name: the name is required and has at most 120 characters';
    END IF;
    IF v_phone IS NULL AND p_user_id IS NULL THEN
        RAISE EXCEPTION 'invalid_customer_phone: a guest order needs a phone';
    END IF;
    IF v_phone IS NOT NULL THEN
        v_digits := regexp_replace(v_phone, '\D', '', 'g');
        IF char_length(v_phone) > 20 OR char_length(v_digits) < 7 THEN
            RAISE EXCEPTION 'invalid_customer_phone: at most 20 characters and at least 7 digits';
        END IF;
    END IF;
    IF p_user_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM public.profiles pr WHERE pr.id = p_user_id) THEN
        RAISE EXCEPTION 'invalid_customer: unknown account';
    END IF;
    IF p_channel IS NULL OR p_channel NOT IN ('web', 'whatsapp') THEN
        RAISE EXCEPTION 'invalid_channel: web or whatsapp';
    END IF;
    IF p_delivery_type IS NULL OR p_delivery_type NOT IN ('pickup', 'delivery') THEN
        RAISE EXCEPTION 'invalid_delivery_type: %', coalesce(p_delivery_type, 'NULL');
    END IF;
    IF char_length(p_notes) > 500 THEN
        RAISE EXCEPTION 'notes_too_long: at most 500 characters';
    END IF;
    p_delivery_address := coalesce(p_delivery_address, '{}'::jsonb);
    IF jsonb_typeof(p_delivery_address) <> 'object' OR char_length(p_delivery_address::text) > 2000 THEN
        RAISE EXCEPTION 'invalid_address: a JSON object of at most 2000 characters';
    END IF;
    IF p_currency IS NULL OR p_currency NOT IN ('MXN', 'USD') THEN
        RAISE EXCEPTION 'invalid_currency: MXN or USD';
    END IF;
    IF p_currency = 'USD' AND (p_fx_rate IS NULL OR p_fx_rate = 'NaN'::numeric OR p_fx_rate <= 0) THEN
        RAISE EXCEPTION 'invalid_currency: a USD order needs a rate above zero';
    END IF;
    IF p_provider IS NULL OR p_provider NOT IN ('stripe', 'paypal') THEN
        RAISE EXCEPTION 'invalid_provider: stripe or paypal';
    END IF;
    IF p_shipping_mxn IS NULL OR p_shipping_mxn = 'NaN'::numeric OR p_shipping_mxn < 0
       OR p_shipping_mxn <> round(p_shipping_mxn, 2) THEN
        RAISE EXCEPTION 'invalid_items: shipping is zero or more, in cents';
    END IF;
    IF p_lines IS NULL OR jsonb_typeof(p_lines) <> 'array'
       OR jsonb_array_length(p_lines) = 0 OR jsonb_array_length(p_lines) > 50 THEN
        RAISE EXCEPTION 'invalid_items: between 1 and 50 lines';
    END IF;
    SELECT s.order_max_mxn, s.max_line_weight_kg, s.checkout_minutes INTO v_set FROM public.shop_settings s;

    -- At most 3 open attempts per phone: a bound on abandoned sessions, not on stock ------------
    IF v_digits IS NOT NULL THEN
        PERFORM pg_advisory_xact_lock(hashtextextended('checkout_attempt:' || v_digits, 0));
        SELECT count(*) INTO v_open
        FROM public.checkout_attempts a
        WHERE a.phone_digits = v_digits AND a.status = 'open' AND a.expires_at > now();
        IF v_open >= 3 THEN
            RAISE EXCEPTION 'too_many_pending: at most 3 open checkouts for the same phone, it has %', v_open;
        END IF;
    END IF;

    -- The closed lines: structure and sums, never a new price -------------------------------
    FOR i IN 0 .. jsonb_array_length(p_lines) - 1 LOOP
        v_line := p_lines -> i;
        BEGIN
            v_pid    := (v_line ->> 'product_id')::integer;
            v_mode   := v_line ->> 'sale_mode';
            v_kg     := coalesce((v_line ->> 'quantity_kg')::numeric, 0);
            v_pieces := (v_line ->> 'pieces')::integer;
            v_price  := (v_line ->> 'unit_price')::numeric;
            v_sub    := (v_line ->> 'line_total_mxn')::numeric;
            v_disc   := coalesce((v_line ->> 'discount_mxn')::numeric, 0);
        EXCEPTION WHEN invalid_text_representation OR numeric_value_out_of_range THEN
            RAISE EXCEPTION 'invalid_items: line % has a value that is not a number', i + 1;
        END;
        v_note := nullif(btrim(v_line ->> 'note'), '');
        IF jsonb_typeof(v_line) <> 'object' OR v_pid IS NULL OR v_price IS NULL OR v_sub IS NULL
           OR v_mode IS NULL OR v_mode NOT IN ('money', 'weight', 'pieces')
           OR 'NaN'::numeric IN (v_kg, v_price, v_sub, v_disc)
           OR v_kg < 0 OR v_kg > 1000 OR v_kg <> round(v_kg, 3)
           OR v_price <= 0 OR v_sub <= 0 OR v_disc < 0
           OR v_sub <> round(v_sub, 2) OR v_disc <> round(v_disc, 2) OR v_price <> round(v_price, 2)
           OR char_length(v_note) > 150
           OR (v_mode = 'pieces' AND (v_pieces IS NULL OR v_pieces <= 0))
           OR (v_mode <> 'pieces' AND (v_kg <= 0 OR v_pieces IS NOT NULL)) THEN
            RAISE EXCEPTION 'invalid_items: line % is not a closed line', i + 1;
        END IF;
        SELECT p.name, p.is_active, p.sale_modes INTO v_prod FROM public.products p WHERE p.id = v_pid;
        IF NOT FOUND OR NOT v_prod.is_active THEN
            RAISE EXCEPTION 'product_not_found: line % (product %)', i + 1, v_pid;
        END IF;
        IF NOT (v_mode = ANY (v_prod.sale_modes)) THEN
            RAISE EXCEPTION 'sale_mode_not_allowed: % is not sold by %', v_prod.name, v_mode;
        END IF;
        IF v_mode = 'pieces' AND v_kg > v_set.max_line_weight_kg THEN
            RAISE EXCEPTION 'line_too_heavy: line % weighs more than % kg', i + 1, v_set.max_line_weight_kg;
        END IF;
        v_sum := v_sum + v_sub;
    END LOOP;

    v_total := v_sum + p_shipping_mxn;
    -- The store minimum of the delivery type, on the products only (20261126000006:169-176).
    SELECT CASE WHEN p_delivery_type = 'delivery' THEN s.min_order_delivery ELSE s.min_order_pickup END
      INTO v_store_min FROM public.store_settings s WHERE s.id = 1;
    IF v_store_min IS NOT NULL AND v_sum < v_store_min THEN
        RAISE EXCEPTION 'below_minimum_order: the minimum for % is $%, the products add up to $%',
            p_delivery_type, v_store_min, v_sum;
    END IF;
    -- The Stripe floor of an MXN charge (https://docs.stripe.com/currencies); USD has its 0.50 below.
    IF p_currency = 'MXN' AND v_total < 10.00 THEN
        RAISE EXCEPTION 'below_minimum_order: a card charge is at least $10.00 MXN, the order adds up to $%', v_total;
    END IF;
    IF v_total > v_set.order_max_mxn THEN
        RAISE EXCEPTION 'above_maximum_order: the maximum is $%, the order adds up to $%', v_set.order_max_mxn, v_total;
    END IF;
    IF p_currency = 'USD' THEN
        v_usd := round(v_total / p_fx_rate, 2);
        IF v_usd < 0.50 THEN
            RAISE EXCEPTION 'below_minimum_order: a USD charge is at least 0.50';
        END IF;
    END IF;
    v_minor := (round(coalesce(v_usd, v_total), 2) * 100)::bigint;
    v_expires := now() + make_interval(mins => v_set.checkout_minutes);

    INSERT INTO public.checkout_attempts
        (provider, lines, shipping_mxn, total_mxn, currency, fx_rate, total_usd, amount_minor,
         customer_name, customer_phone, phone_digits, user_id, delivery_type, delivery_address,
         notes, channel, expires_at)
    VALUES
        (p_provider, p_lines, p_shipping_mxn, v_total, p_currency,
         CASE WHEN p_currency = 'USD' THEN p_fx_rate END, v_usd, v_minor,
         v_name, v_phone, v_digits, p_user_id, p_delivery_type, p_delivery_address,
         nullif(btrim(p_notes), ''), p_channel, v_expires)
    RETURNING id INTO v_id;

    RETURN jsonb_build_object(
        'attempt_id', v_id,
        'total_mxn', v_total::text, 'total_usd', v_usd::text,
        'amount_minor', v_minor, 'currency', lower(p_currency),
        'expires_at', v_expires, 'checkout_minutes', v_set.checkout_minutes);
END
$$;

-- After the provider created the session: remember it and the deadline sent to it. The same
-- session again is a no-op. Errors: invalid_session, attempt_not_found, session_already_set,
-- invalid_expiry.
CREATE FUNCTION public.attach_checkout_attempt_session(
    p_attempt_id uuid,
    p_session_id text,
    p_expires_at timestamptz
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_a record;
BEGIN
    IF p_session_id IS NULL OR char_length(p_session_id) NOT BETWEEN 1 AND 255 THEN
        RAISE EXCEPTION 'invalid_session: a session id of 1 to 255 characters';
    END IF;
    SELECT a.id, a.session_id, a.status INTO v_a
      FROM public.checkout_attempts a WHERE a.id = p_attempt_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'attempt_not_found: %', coalesce(p_attempt_id::text, 'NULL');
    END IF;
    IF v_a.session_id = p_session_id THEN
        RETURN;
    END IF;
    IF v_a.status <> 'open' OR v_a.session_id IS NOT NULL THEN
        RAISE EXCEPTION 'session_already_set: an attempt has one session';
    END IF;
    IF p_expires_at IS NULL OR p_expires_at <= now() OR p_expires_at > now() + interval '24 hours' THEN
        RAISE EXCEPTION 'invalid_expiry: between now and 24 hours from now';
    END IF;
    UPDATE public.checkout_attempts
       SET session_id = p_session_id, expires_at = p_expires_at, updated_at = now()
     WHERE id = v_a.id;
END
$$;

-- checkout.session.completed with payment_status = paid, signature checked by Django. One
-- transaction: the order is born confirmed (paid), takes its stock with a row lock, and is flagged
-- second batch when stock is short. Never refused for stock (rule 2).
-- Result (jsonb 'outcome'): duplicate_event | unknown_session | already_processed | mismatch | paid.
-- 'paid' and 'already_processed' carry order_id and public_ref; 'paid' carries second_batch.
-- A late payment of an attempt already marked expired still creates the order: the money is in.
CREATE FUNCTION public.complete_checkout_attempt(
    p_event_id       text,
    p_session_id     text,
    p_attempt_id     uuid,
    p_amount_minor   bigint,
    p_currency       text,
    p_payment_intent text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_a        record;
    v_order_id uuid;
    v_ref      text;
    v_short    boolean;
    v_reason   text;
BEGIN
    IF NOT public.record_payment_event(p_event_id, 'checkout.session.completed', NULL) THEN
        RETURN jsonb_build_object('outcome', 'duplicate_event');
    END IF;
    SELECT a.* INTO v_a FROM public.checkout_attempts a WHERE a.session_id = p_session_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('outcome', 'unknown_session');
    END IF;
    IF v_a.status IN ('completed', 'mismatch') THEN
        RETURN jsonb_build_object('outcome', 'already_processed', 'order_id', v_a.order_id,
                                  'public_ref', (SELECT o.public_ref FROM public.orders o WHERE o.id = v_a.order_id));
    END IF;
    -- Money came in that cannot become this order: keep a record django can read, so the panel shows
    -- it and staff refunds it by payment_intent (F4). A product deleted since the attempt would make
    -- the order lines fail their foreign key and roll the webhook back for ever; it is the same case
    -- (F8): recorded, not raised.
    v_reason := CASE WHEN p_attempt_id IS DISTINCT FROM v_a.id THEN 'attempt'
                     WHEN p_amount_minor IS DISTINCT FROM v_a.amount_minor THEN 'amount'
                     WHEN p_currency IS DISTINCT FROM lower(v_a.currency) THEN 'currency'
                     WHEN EXISTS (SELECT 1 FROM jsonb_array_elements(v_a.lines) l
                                   WHERE NOT EXISTS (SELECT 1 FROM public.products p
                                                      WHERE p.id = (l ->> 'product_id')::integer))
                          THEN 'product_missing'
                END;
    IF v_reason IS NOT NULL THEN
        UPDATE public.checkout_attempts SET status = 'mismatch', updated_at = now() WHERE id = v_a.id;
        INSERT INTO public.checkout_mismatches
            (attempt_id, session_id, event_id, payment_intent_id, reason, expected_amount_minor,
             paid_amount_minor, expected_currency, paid_currency)
        VALUES
            (v_a.id, p_session_id, p_event_id, p_payment_intent, v_reason, v_a.amount_minor,
             p_amount_minor, lower(v_a.currency), p_currency);
        RETURN jsonb_build_object('outcome', 'mismatch', 'reason', v_reason);
    END IF;

    INSERT INTO public.orders
        (user_id, status, total, delivery_type, delivery_address, notes, channel, customer_name,
         customer_phone, payment_method, currency, fx_rate_used, total_usd)
    VALUES
        (v_a.user_id, 'confirmed', v_a.total_mxn, v_a.delivery_type, v_a.delivery_address, v_a.notes,
         v_a.channel, v_a.customer_name, v_a.customer_phone, 'tarjeta', v_a.currency, v_a.fx_rate,
         v_a.total_usd)
    RETURNING id, public_ref INTO v_order_id, v_ref;

    INSERT INTO public.order_items
        (order_id, product_id, quantity_kg, unit_price, subtotal, sale_mode, pieces, discount, note)
    SELECT v_order_id, (l ->> 'product_id')::integer, coalesce((l ->> 'quantity_kg')::numeric, 0),
           (l ->> 'unit_price')::numeric, (l ->> 'line_total_mxn')::numeric, l ->> 'sale_mode',
           (l ->> 'pieces')::integer, coalesce((l ->> 'discount_mxn')::numeric, 0),
           nullif(btrim(l ->> 'note'), '')
    FROM jsonb_array_elements(v_a.lines) WITH ORDINALITY AS e(l, n)
    ORDER BY e.n;

    INSERT INTO public.order_status_log (order_id, from_status, to_status, actor)
    VALUES (v_order_id, NULL, 'confirmed', 'stripe');

    v_short := public._take_order_stock(v_order_id, 'stripe');
    PERFORM public._take_order_lots(v_order_id);
    PERFORM public._freeze_order_costs(v_order_id);

    INSERT INTO public.order_payments
        (order_id, provider, session_id, payment_intent_id, amount_minor, currency, expires_at,
         status, paid_at)
    VALUES
        (v_order_id, v_a.provider, v_a.session_id, p_payment_intent, v_a.amount_minor,
         lower(v_a.currency), v_a.expires_at, 'paid', now());
    UPDATE public.payment_events SET order_id = v_order_id WHERE event_id = p_event_id;
    UPDATE public.checkout_attempts
       SET status = 'completed', order_id = v_order_id, updated_at = now()
     WHERE id = v_a.id;

    RETURN jsonb_build_object('outcome', 'paid', 'order_id', v_order_id, 'public_ref', v_ref,
                              'second_batch', v_short);
END
$$;

-- checkout.session.expired: the attempt ends; there is nothing else to undo.
-- Result: duplicate_event | unknown_session | already_processed | expired.
CREATE FUNCTION public.expire_checkout_attempt(p_event_id text, p_session_id text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_a record;
BEGIN
    SELECT a.id, a.status INTO v_a
      FROM public.checkout_attempts a WHERE a.session_id = p_session_id FOR UPDATE;
    IF p_event_id IS NOT NULL
       AND NOT public.record_payment_event(p_event_id, 'checkout.session.expired', NULL) THEN
        RETURN 'duplicate_event';
    END IF;
    IF v_a.id IS NULL THEN
        RETURN 'unknown_session';
    END IF;
    IF v_a.status <> 'open' THEN
        RETURN 'already_processed';
    END IF;
    UPDATE public.checkout_attempts SET status = 'expired', updated_at = now() WHERE id = v_a.id;
    RETURN 'expired';
END
$$;

-- The provider call failed before a session existed: the attempt ends, so it stops counting toward
-- the cap of open attempts per phone. An attempt with a session ends through the provider instead.
-- Result: abandoned | has_session | already_processed | unknown_attempt.
CREATE FUNCTION public.abandon_checkout_attempt(p_attempt_id uuid) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_a record;
BEGIN
    SELECT a.id, a.session_id, a.status INTO v_a
      FROM public.checkout_attempts a WHERE a.id = p_attempt_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN 'unknown_attempt';
    END IF;
    IF v_a.session_id IS NOT NULL THEN
        RETURN 'has_session';
    END IF;
    IF v_a.status <> 'open' THEN
        RETURN 'already_processed';
    END IF;
    UPDATE public.checkout_attempts SET status = 'abandoned', updated_at = now() WHERE id = v_a.id;
    RETURN 'abandoned';
END
$$;

-- For the success page: {"status": open|expired|abandoned|mismatch|not_found}, or for a completed attempt
-- {"status": "completed", "order_id": ..., "public_ref": ..., "second_batch": ...}. Never the lines
-- or the customer.
CREATE FUNCTION public.checkout_attempt_result(p_attempt_id uuid) RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_r record;
BEGIN
    SELECT a.status, a.order_id, o.public_ref, o.second_batch INTO v_r
      FROM public.checkout_attempts a
      LEFT JOIN public.orders o ON o.id = a.order_id
     WHERE a.id = p_attempt_id;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('status', 'not_found');
    END IF;
    IF v_r.status = 'completed' THEN
        RETURN jsonb_build_object('status', v_r.status, 'order_id', v_r.order_id,
                                  'public_ref', v_r.public_ref, 'second_batch', v_r.second_batch);
    END IF;
    RETURN jsonb_build_object('status', v_r.status);
END
$$;

-- Staff refunded a mismatch by its payment_intent: close it. Result: resolved | already_resolved |
-- unknown_mismatch. Errors: invalid_staff_ref.
CREATE FUNCTION public.resolve_checkout_mismatch(p_id bigint, p_staff_ref text, p_note text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_who text := btrim(p_staff_ref);
    v_at  timestamptz;
BEGIN
    IF v_who IS NULL OR v_who = '' OR char_length(v_who) > 100 THEN
        RAISE EXCEPTION 'invalid_staff_ref: who closed it, at most 100 characters';
    END IF;
    SELECT m.resolved_at INTO v_at FROM public.checkout_mismatches m WHERE m.id = p_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN 'unknown_mismatch';
    END IF;
    IF v_at IS NOT NULL THEN
        RETURN 'already_resolved';
    END IF;
    UPDATE public.checkout_mismatches
       SET resolved_at = now(), resolved_by = v_who, resolution_note = left(nullif(btrim(p_note), ''), 500)
     WHERE id = p_id;
    RETURN 'resolved';
END
$$;

-- 7. The ledger: products.stock = sum(stock_movements.delta) (rule 4) ---------------------------
-- Stock set without a movement (the seed, and any row older than the ledger) gets one opening
-- balance, so the invariant holds from here on. Insert only; nothing existing changes.
-- In one block because the Supabase CLI sends the statements in a pipeline, where Postgres refuses
-- a LOCK TABLE of its own; the lock still lasts until the whole migration ends.
DO $ledger$
BEGIN
    LOCK TABLE public.products, public.stock_movements IN SHARE MODE;
    INSERT INTO public.stock_movements (product_id, delta, reason, note, staff_ref)
    SELECT p.id, p.stock - coalesce(m.ledger, 0), 'adjustment',
           'saldo inicial: stock que existía antes del libro', 'migration 20261128000001'
    FROM public.products p
    LEFT JOIN (SELECT sm.product_id, sum(sm.delta) AS ledger
                 FROM public.stock_movements sm GROUP BY sm.product_id) m ON m.product_id = p.id
    WHERE p.stock <> coalesce(m.ledger, 0)
    ORDER BY p.id;
END
$ledger$;

-- Products whose stock does not match their ledger. Empty when everything adds up.
CREATE VIEW public.panel_stock_ledger_gaps AS
SELECT p.id AS product_id, p.name, p.stock, coalesce(m.ledger, 0) AS ledger,
       p.stock - coalesce(m.ledger, 0) AS gap
FROM public.products p
LEFT JOIN (SELECT sm.product_id, sum(sm.delta) AS ledger
             FROM public.stock_movements sm GROUP BY sm.product_id) m ON m.product_id = p.id
WHERE p.stock <> coalesce(m.ledger, 0);

-- The panel's mirror of an order (20261113000003_comercio_v1_panel.sql:265-299), unchanged, plus
-- two columns at the end: second_batch, and shortfalls = [{product_id, product_name, short_qty}]
-- ('[]' when nothing is owed). The shortfall is per product, not per line: the split takes stock
-- per product (two lines of one product share it, a source serves several products).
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
                 WHERE f.order_id = o.id AND f.settled_at IS NULL), '[]'::jsonb) AS shortfalls
FROM public.orders o
LEFT JOIN public.profiles pr ON pr.id = o.user_id;

-- Money to give back (F4/F8, shape agreed with backend): the open mismatches, with what was really
-- charged, the payment_intent to refund and the customer to call. Mirror: ventas.models.PaymentAlert.
CREATE VIEW public.panel_payment_alerts AS
SELECT m.id AS mismatch_id, m.attempt_id, m.session_id, m.payment_intent_id,
       coalesce(m.paid_amount_minor, m.expected_amount_minor) AS amount_minor,
       coalesce(m.paid_currency, m.expected_currency) AS currency,
       a.customer_name, a.customer_phone, 'mismatch'::text AS kind, m.reason, m.created_at
FROM public.checkout_mismatches m
JOIN public.checkout_attempts a ON a.id = m.attempt_id
WHERE m.resolved_at IS NULL;

-- What is still owed, per order and product, for the panel's "segundo lote" list and for the stock
-- that arrives: open shortfalls of orders not delivered or cancelled.
CREATE VIEW public.panel_owed_shortfalls AS
SELECT f.order_id, o.public_ref, o.status, f.product_id, p.name AS product_name, p.stock_unit,
       f.short_qty, f.created_at
FROM public.order_shortfalls f
JOIN public.orders o ON o.id = f.order_id
JOIN public.products p ON p.id = f.product_id
WHERE f.settled_at IS NULL AND o.status NOT IN ('delivered', 'cancelled');

-- 8. Who may call what ------------------------------------------------------------------------
REVOKE ALL ON public.panel_stock_ledger_gaps FROM PUBLIC, anon, authenticated, django;
GRANT SELECT ON public.panel_stock_ledger_gaps TO django;
REVOKE ALL ON public.panel_owed_shortfalls FROM PUBLIC, anon, authenticated, django;
GRANT SELECT ON public.panel_owed_shortfalls TO django;
REVOKE ALL ON public.panel_payment_alerts FROM PUBLIC, anon, authenticated, django;
GRANT SELECT ON public.panel_payment_alerts TO django;

REVOKE EXECUTE ON FUNCTION public._order_stock_split(uuid) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public._take_order_stock(uuid, text) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public._freeze_order_costs(uuid) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.open_checkout_attempt(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text)
    FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.attach_checkout_attempt_session(uuid, text, timestamptz) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.complete_checkout_attempt(text, text, uuid, bigint, text, text) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.expire_checkout_attempt(text, text) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.checkout_attempt_result(uuid) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.abandon_checkout_attempt(uuid) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.open_checkout_attempt(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text)
    TO django;
GRANT EXECUTE ON FUNCTION public.attach_checkout_attempt_session(uuid, text, timestamptz) TO django;
GRANT EXECUTE ON FUNCTION public.complete_checkout_attempt(text, text, uuid, bigint, text, text) TO django;
GRANT EXECUTE ON FUNCTION public.expire_checkout_attempt(text, text) TO django;
GRANT EXECUTE ON FUNCTION public.checkout_attempt_result(uuid) TO django;
GRANT EXECUTE ON FUNCTION public.abandon_checkout_attempt(uuid) TO django;
REVOKE EXECUTE ON FUNCTION public.resolve_checkout_mismatch(bigint, text, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.resolve_checkout_mismatch(bigint, text, text) TO django;

-- DOWN
-- -- Refuses while any attempt, shortfall or second-batch order exists: those rows are paid orders
-- -- and money history. The opening-balance movements stay: they are true history of the stock.
-- DO $$
-- BEGIN
--     IF EXISTS (SELECT 1 FROM public.checkout_attempts) OR EXISTS (SELECT 1 FROM public.order_shortfalls)
--        OR EXISTS (SELECT 1 FROM public.orders WHERE second_batch)
--        OR EXISTS (SELECT 1 FROM public.checkout_mismatches) THEN
--         RAISE EXCEPTION 'paid-order history exists: export it before reverting';
--     END IF;
-- END $$;
-- DROP VIEW public.panel_stock_ledger_gaps;
-- DROP FUNCTION public.checkout_attempt_result(uuid);
-- DROP FUNCTION public.abandon_checkout_attempt(uuid);
-- DROP FUNCTION public.resolve_checkout_mismatch(bigint, text, text);
-- DROP VIEW public.panel_owed_shortfalls;
-- DROP VIEW public.panel_payment_alerts;
-- DROP FUNCTION public.expire_checkout_attempt(text, text);
-- DROP FUNCTION public.complete_checkout_attempt(text, text, uuid, bigint, text, text);
-- DROP FUNCTION public.attach_checkout_attempt_session(uuid, text, timestamptz);
-- DROP FUNCTION public.open_checkout_attempt(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text);
-- -- Restore set_order_status and _order_stock_needs from 20261126000002, unchanged:
-- CREATE OR REPLACE FUNCTION public.set_order_status(
--     p_order_id   uuid,
--     p_new_status text,
--     p_actor      text DEFAULT NULL
-- ) RETURNS text
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_from    text;
--     v_allowed text[];
--     v_row     record;
-- BEGIN
--     IF p_new_status IS NULL
--        OR p_new_status NOT IN ('pending', 'confirmed', 'preparing', 'ready', 'delivered', 'cancelled') THEN
--         RAISE EXCEPTION 'invalid_status: %', coalesce(p_new_status, 'NULL');
--     END IF;
--
--     SELECT o.status INTO v_from FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
--     IF NOT FOUND THEN
--         RAISE EXCEPTION 'order_not_found: %', coalesce(p_order_id::text, 'NULL');
--     END IF;
--
--     v_allowed := CASE v_from
--         WHEN 'pending'   THEN ARRAY['confirmed', 'cancelled']
--         WHEN 'confirmed' THEN ARRAY['preparing', 'cancelled']
--         WHEN 'preparing' THEN ARRAY['ready', 'cancelled']
--         WHEN 'ready'     THEN ARRAY['delivered', 'cancelled']
--         ELSE ARRAY[]::text[]
--     END;
--     IF NOT (p_new_status = ANY (v_allowed)) THEN
--         RAISE EXCEPTION 'invalid_transition: % -> %', v_from, p_new_status;
--     END IF;
--
--     IF v_from = 'pending' AND p_new_status = 'confirmed' THEN
--         PERFORM public._lock_order_products(p_order_id);
--
--         FOR v_row IN SELECT * FROM public._order_stock_needs(p_order_id) LOOP
--             UPDATE public.products SET stock = stock - v_row.qty WHERE id = v_row.holder_id;
--             INSERT INTO public.stock_movements (product_id, delta, reason, order_id, staff_ref, via_product_id)
--             VALUES (v_row.holder_id, -v_row.qty, 'sale', p_order_id, left(p_actor, 100),
--                     CASE WHEN v_row.holder_id <> v_row.sold_id THEN v_row.sold_id END);
--         END LOOP;
--
--         UPDATE public.stock_reservations SET consumed_at = now()
--          WHERE order_id = p_order_id AND consumed_at IS NULL AND released_at IS NULL;
--
--         PERFORM public._take_order_lots(p_order_id);
--
--         INSERT INTO public.order_item_costs
--             (order_item_id, cost_per_kg_frozen, cost_per_piece_frozen, yield_pct_frozen, total_cost_frozen)
--         SELECT oi.id,
--                CASE WHEN p.price_unit =  'kg' THEN pc.cost_per_kg END,
--                CASE WHEN p.price_unit <> 'kg' THEN pc.cost_per_piece END,
--                CASE WHEN p.price_unit =  'kg' THEN pc.yield_pct END,
--                CASE WHEN p.price_unit = 'kg'
--                     THEN round(oi.quantity_kg * pc.cost_per_kg / (pc.yield_pct / 100), 2)
--                     ELSE round(coalesce(oi.pieces, 0) * pc.cost_per_piece, 2) END
--         FROM public.order_items oi
--         JOIN public.products p ON p.id = oi.product_id
--         JOIN public.product_costs pc ON pc.product_id = oi.product_id
--         WHERE oi.order_id = p_order_id
--           AND ((p.price_unit = 'kg' AND pc.cost_per_kg IS NOT NULL)
--                OR (p.price_unit <> 'kg' AND pc.cost_per_piece IS NOT NULL))
--         ON CONFLICT (order_item_id) DO NOTHING;
--
--     ELSIF p_new_status = 'cancelled' AND v_from <> 'pending' THEN
--         PERFORM 1
--         FROM public.products p
--         WHERE p.id IN (SELECT m.product_id FROM public.stock_movements m WHERE m.order_id = p_order_id)
--         ORDER BY p.id
--         FOR UPDATE;
--
--         FOR v_row IN
--             SELECT m.product_id AS pid, m.via_product_id AS via, -sum(m.delta) AS qty
--             FROM public.stock_movements m
--             WHERE m.order_id = p_order_id AND m.reason IN ('sale', 'cancel')
--             GROUP BY m.product_id, m.via_product_id
--             HAVING sum(m.delta) < 0
--             ORDER BY m.product_id, m.via_product_id
--         LOOP
--             UPDATE public.products SET stock = stock + v_row.qty WHERE id = v_row.pid;
--             INSERT INTO public.stock_movements (product_id, delta, reason, order_id, staff_ref, via_product_id)
--             VALUES (v_row.pid, v_row.qty, 'cancel', p_order_id, left(p_actor, 100), v_row.via);
--         END LOOP;
--
--         PERFORM public._return_order_lots(p_order_id);
--     END IF;
--
--     -- A cancelled order holds nothing: what it still reserved goes back to the others.
--     IF p_new_status = 'cancelled' THEN
--         UPDATE public.stock_reservations SET released_at = now()
--          WHERE order_id = p_order_id AND consumed_at IS NULL AND released_at IS NULL;
--     END IF;
--
--     UPDATE public.orders SET status = p_new_status WHERE id = p_order_id;
--     INSERT INTO public.order_status_log (order_id, from_status, to_status, actor)
--     VALUES (p_order_id, v_from, p_new_status, left(p_actor, 100));
--
--     RETURN p_new_status;
-- END;
-- $$;
-- CREATE OR REPLACE FUNCTION public._order_stock_needs(p_order_id uuid)
-- RETURNS TABLE (holder_id integer, sold_id integer, qty numeric)
-- LANGUAGE plpgsql STABLE SET search_path = ''
-- AS $$
-- DECLARE
--     v_row     record;
--     v_used    jsonb := '{}'::jsonb;   -- what earlier lines already took, per holder
--     v_avail   numeric;
--     v_own     numeric;
--     v_rest    numeric;
--     v_rest_kg numeric;
-- BEGIN
--     FOR v_row IN
--         SELECT oi.product_id AS pid, p.name AS pname, p.stock AS stock, p.track_stock,
--                p.stock_unit, p.source_product_id AS src, cs.avg_piece_weight_kg AS piece_kg,
--                sum(CASE WHEN p.stock_unit = 'piece' THEN coalesce(oi.pieces, 0)::numeric
--                         ELSE oi.quantity_kg END) AS need
--         FROM public.order_items oi
--         JOIN public.products p ON p.id = oi.product_id
--         LEFT JOIN public.product_cut_specs cs ON cs.product_id = p.id
--         WHERE oi.order_id = p_order_id AND (p.track_stock OR p.source_product_id IS NOT NULL)
--         GROUP BY oi.product_id, p.name, p.stock, p.track_stock, p.stock_unit,
--                  p.source_product_id, cs.avg_piece_weight_kg
--         ORDER BY oi.product_id
--     LOOP
--         CONTINUE WHEN v_row.need <= 0;
--         v_own := 0;
--         IF v_row.track_stock THEN
--             v_avail := v_row.stock - public._reserved_by_others(v_row.pid, p_order_id)
--                        - coalesce((v_used ->> v_row.pid::text)::numeric, 0);
--             v_own := least(greatest(v_avail, 0), v_row.need);
--         END IF;
--         v_rest := v_row.need - v_own;
--         IF v_rest > 0 AND v_row.src IS NULL THEN
--             RAISE EXCEPTION 'insufficient_stock: % needs %, only % in stock',
--                 v_row.pname, v_row.need, v_row.stock;
--         END IF;
--         IF v_own > 0 THEN
--             v_used := v_used || jsonb_build_object(v_row.pid::text,
--                           coalesce((v_used ->> v_row.pid::text)::numeric, 0) + v_own);
--             holder_id := v_row.pid; sold_id := v_row.pid; qty := v_own;
--             RETURN NEXT;
--         END IF;
--         IF v_rest > 0 THEN
--             IF v_row.stock_unit = 'piece' AND v_row.piece_kg IS NULL THEN
--                 RAISE EXCEPTION 'insufficient_stock: % has no standard piece weight', v_row.pname;
--             END IF;
--             -- Exactly the grams sold (L25): no yield factor enters the deduction.
--             v_rest_kg := round(CASE WHEN v_row.stock_unit = 'piece'
--                                     THEN v_rest * v_row.piece_kg ELSE v_rest END, 3);
--             SELECT s.stock - public._reserved_by_others(s.id, p_order_id)
--                    - coalesce((v_used ->> s.id::text)::numeric, 0)
--               INTO v_avail FROM public.products s WHERE s.id = v_row.src;
--             IF v_avail < v_rest_kg THEN
--                 RAISE EXCEPTION 'insufficient_stock: % needs % kg from its source', v_row.pname, v_rest_kg;
--             END IF;
--             v_used := v_used || jsonb_build_object(v_row.src::text,
--                           coalesce((v_used ->> v_row.src::text)::numeric, 0) + v_rest_kg);
--             holder_id := v_row.src; sold_id := v_row.pid; qty := v_rest_kg;
--             RETURN NEXT;
--         END IF;
--     END LOOP;
-- END
-- $$;
-- DROP FUNCTION public._freeze_order_costs(uuid);
-- DROP FUNCTION public._take_order_stock(uuid, text);
-- DROP FUNCTION public._order_stock_split(uuid);
-- -- Restore panel_orders from 20261113000003, unchanged (its two new columns cannot be removed in place):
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
--                  WHERE i.order_id = o.id), '[]'::jsonb) AS lines
-- FROM public.orders o
-- LEFT JOIN public.profiles pr ON pr.id = o.user_id;
-- REVOKE ALL ON public.panel_orders FROM PUBLIC, anon, authenticated, django;
-- GRANT SELECT ON public.panel_orders TO django;
-- DROP TABLE public.checkout_mismatches;
-- DROP TABLE public.checkout_attempts;
-- DROP TABLE public.order_shortfalls;
-- ALTER TABLE public.orders DROP COLUMN second_batch;
-- -- Restore stock_reservations and the doors of the pending order (20261126000002, 000003, 000005, 000006):
-- CREATE TABLE public.stock_reservations (
--     id          bigint        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
--     order_id    uuid          NOT NULL REFERENCES public.orders (id) ON DELETE RESTRICT,
--     product_id  integer       NOT NULL REFERENCES public.products (id) ON DELETE RESTRICT,
--     qty         numeric(10,3) NOT NULL CHECK (qty > 0),
--     expires_at  timestamptz   NOT NULL,
--     consumed_at timestamptz,
--     released_at timestamptz,
--     created_at  timestamptz   NOT NULL DEFAULT now(),
--     CONSTRAINT stock_reservations_one_end CHECK (consumed_at IS NULL OR released_at IS NULL)
-- );
-- CREATE INDEX idx_stock_reservations_active ON public.stock_reservations (product_id, expires_at)
--     WHERE consumed_at IS NULL AND released_at IS NULL;
-- CREATE INDEX idx_stock_reservations_order ON public.stock_reservations (order_id);
-- ALTER TABLE public.stock_reservations ENABLE ROW LEVEL SECURITY;
-- REVOKE ALL ON TABLE public.stock_reservations FROM PUBLIC, anon, authenticated;
-- REVOKE ALL ON SEQUENCE public.stock_reservations_id_seq FROM PUBLIC, anon, authenticated;
-- GRANT SELECT ON TABLE public.stock_reservations TO django;
-- CREATE POLICY stock_reservations_django_select ON public.stock_reservations
--     FOR SELECT TO django USING (true);
-- CREATE FUNCTION public._reserved_by_others(p_product_id integer, p_order_id uuid) RETURNS numeric
-- LANGUAGE sql STABLE SET search_path = ''
-- AS $$
--     SELECT coalesce(sum(r.qty), 0)
--     FROM public.stock_reservations r
--     WHERE r.product_id = p_product_id
--       AND r.order_id <> p_order_id
--       AND r.consumed_at IS NULL AND r.released_at IS NULL
--       AND r.expires_at + interval '10 minutes' > now();
-- $$;
-- CREATE FUNCTION public.reserve_order_stock(p_order_id uuid, p_expires_at timestamptz) RETURNS integer
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_status text;
--     v_n      integer;
-- BEGIN
--     IF p_expires_at IS NULL OR p_expires_at <= now() OR p_expires_at > now() + interval '24 hours' THEN
--         RAISE EXCEPTION 'invalid_expiry: between now and 24 hours from now';
--     END IF;
--     SELECT o.status INTO v_status FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
--     IF NOT FOUND THEN
--         RAISE EXCEPTION 'order_not_found: %', coalesce(p_order_id::text, 'NULL');
--     END IF;
--     IF v_status <> 'pending' THEN
--         RAISE EXCEPTION 'order_not_pending: %', v_status;
--     END IF;
--     PERFORM public._lock_order_products(p_order_id);
--
--     UPDATE public.stock_reservations SET released_at = now()
--      WHERE order_id = p_order_id AND consumed_at IS NULL AND released_at IS NULL;
--     INSERT INTO public.stock_reservations (order_id, product_id, qty, expires_at)
--     SELECT p_order_id, n.holder_id, sum(n.qty), p_expires_at
--     FROM public._order_stock_needs(p_order_id) n
--     GROUP BY n.holder_id
--     ORDER BY n.holder_id;
--     GET DIAGNOSTICS v_n = ROW_COUNT;
--     RETURN v_n;
-- END
-- $$;
-- CREATE FUNCTION public.open_order_payment(
--     p_order_id     uuid,
--     p_provider     text,
--     p_amount_minor bigint,
--     p_currency     text
-- ) RETURNS bigint
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_o    record;
--     v_want bigint;
--     v_id   bigint;
-- BEGIN
--     IF p_provider IS NULL OR p_provider NOT IN ('stripe', 'paypal') THEN
--         RAISE EXCEPTION 'invalid_provider: stripe or paypal';
--     END IF;
--     SELECT o.status, o.currency, o.total, o.total_usd INTO v_o
--       FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
--     IF NOT FOUND THEN
--         RAISE EXCEPTION 'order_not_found: %', coalesce(p_order_id::text, 'NULL');
--     END IF;
--     IF v_o.status <> 'pending' THEN
--         RAISE EXCEPTION 'order_not_pending: %', v_o.status;
--     END IF;
--     IF p_currency IS DISTINCT FROM lower(v_o.currency) THEN
--         RAISE EXCEPTION 'amount_mismatch: the order is charged in %', lower(v_o.currency);
--     END IF;
--     v_want := (round(CASE WHEN v_o.currency = 'USD' THEN v_o.total_usd ELSE v_o.total END, 2) * 100)::bigint;
--     IF p_amount_minor IS DISTINCT FROM v_want OR v_want <= 0 THEN
--         RAISE EXCEPTION 'amount_mismatch: the order total is % minor units', v_want;
--     END IF;
--     INSERT INTO public.order_payments (order_id, provider, amount_minor, currency)
--     VALUES (p_order_id, p_provider, v_want, p_currency)
--     RETURNING id INTO v_id;
--     RETURN v_id;
-- END
-- $$;
-- CREATE OR REPLACE FUNCTION public.attach_checkout_session(
--     p_order_id   uuid,
--     p_session_id text,
--     p_expires_at timestamptz
-- ) RETURNS void
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_pay    record;
--     v_status text;
-- BEGIN
--     SELECT p.id, p.session_id, p.status INTO v_pay
--       FROM public.order_payments p WHERE p.order_id = p_order_id FOR UPDATE;
--     IF NOT FOUND THEN
--         RAISE EXCEPTION 'payment_not_found: %', coalesce(p_order_id::text, 'NULL');
--     END IF;
--     IF v_pay.session_id IS NOT DISTINCT FROM p_session_id THEN
--         RETURN;
--     END IF;
--     IF v_pay.status <> 'open' OR v_pay.session_id IS NOT NULL THEN
--         RAISE EXCEPTION 'session_already_set: a payment has one session';
--     END IF;
--     IF p_expires_at IS NULL OR p_expires_at <= now() OR p_expires_at > now() + interval '24 hours' THEN
--         RAISE EXCEPTION 'invalid_expiry: between now and 24 hours from now';
--     END IF;
--     SELECT o.status INTO v_status FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
--     UPDATE public.order_payments
--        SET session_id = p_session_id, expires_at = p_expires_at, updated_at = now()
--      WHERE id = v_pay.id;
--     IF v_status = 'pending' THEN
--         UPDATE public.stock_reservations SET expires_at = p_expires_at
--          WHERE order_id = p_order_id AND consumed_at IS NULL AND released_at IS NULL;
--     END IF;
-- END
-- $$;
-- CREATE FUNCTION public.confirm_order_payment(
--     p_event_id       text,
--     p_session_id     text,
--     p_order_id       uuid,
--     p_amount_minor   bigint,
--     p_currency       text,
--     p_payment_intent text
-- ) RETURNS text
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_pay    record;
--     v_status text;
-- BEGIN
--     IF NOT public.record_payment_event(p_event_id, 'checkout.session.completed', p_order_id) THEN
--         RETURN 'duplicate_event';
--     END IF;
--     SELECT p.id, p.order_id, p.amount_minor, p.currency, p.status INTO v_pay
--       FROM public.order_payments p WHERE p.session_id = p_session_id FOR UPDATE;
--     IF NOT FOUND THEN
--         RETURN 'unknown_session';
--     END IF;
--     SELECT o.status INTO v_status FROM public.orders o WHERE o.id = v_pay.order_id FOR UPDATE;
--     -- Only an open payment of a pending order, or a payment that arrives after its order expired
--     -- or was cancelled (expired, or open with a cancelled order), still has something to decide.
--     IF NOT (v_pay.status = 'open' AND v_status IN ('pending', 'cancelled'))
--        AND NOT (v_pay.status = 'expired' AND v_status = 'cancelled') THEN
--         RETURN 'already_processed';
--     END IF;
--     IF p_order_id IS DISTINCT FROM v_pay.order_id
--        OR p_amount_minor IS DISTINCT FROM v_pay.amount_minor
--        OR p_currency IS DISTINCT FROM v_pay.currency THEN
--         UPDATE public.order_payments SET status = 'mismatch', updated_at = now() WHERE id = v_pay.id;
--         RETURN 'mismatch';
--     END IF;
--     -- Section 2.6: "Lo mismo si el pago llega cuando el pedido ya caducó": the money goes back.
--     IF v_status = 'cancelled' THEN
--         UPDATE public.order_payments
--            SET status = 'refund_pending', payment_intent_id = p_payment_intent, updated_at = now()
--          WHERE id = v_pay.id;
--         RETURN 'refund_pending';
--     END IF;
--
--     BEGIN
--         PERFORM public.set_order_status(v_pay.order_id, 'confirmed', 'stripe');
--     EXCEPTION WHEN raise_exception THEN
--         IF SQLERRM NOT LIKE 'insufficient_stock:%' THEN
--             RAISE;
--         END IF;
--         -- Paid without stock: cancel, keep the event, and owe the money back.
--         PERFORM public.set_order_status(v_pay.order_id, 'cancelled', 'stripe');
--         UPDATE public.order_payments
--            SET status = 'refund_pending', payment_intent_id = p_payment_intent, updated_at = now()
--          WHERE id = v_pay.id;
--         RETURN 'refund_pending';
--     END;
--     UPDATE public.order_payments
--        SET status = 'paid', payment_intent_id = p_payment_intent, paid_at = now(), updated_at = now()
--      WHERE id = v_pay.id;
--     RETURN 'paid';
-- END
-- $$;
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
--     IF v_pay.status <> 'open' OR v_status NOT IN ('pending', 'cancelled') THEN
--         RETURN 'already_processed';
--     END IF;
--     -- A cancelled order took no stock and released its reservation already: only the payment ends.
--     IF v_status = 'pending' THEN
--         PERFORM public.set_order_status(v_pay.order_id, 'cancelled', 'stripe');
--     END IF;
--     UPDATE public.order_payments SET status = 'expired', updated_at = now() WHERE id = v_pay.id;
--     RETURN 'expired';
-- END
-- $$;
-- CREATE FUNCTION public.abandon_order_payment(p_order_id uuid) RETURNS text
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_pay    record;
--     v_status text;
-- BEGIN
--     SELECT p.id, p.session_id, p.status INTO v_pay
--       FROM public.order_payments p WHERE p.order_id = p_order_id FOR UPDATE;
--     IF NOT FOUND THEN
--         RETURN 'unknown_order';
--     END IF;
--     IF v_pay.session_id IS NOT NULL THEN
--         RETURN 'has_session';
--     END IF;
--     SELECT o.status INTO v_status FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
--     IF v_pay.status <> 'open' OR v_status <> 'pending' THEN
--         RETURN 'already_processed';
--     END IF;
--     PERFORM public.set_order_status(p_order_id, 'cancelled', 'checkout');
--     UPDATE public.order_payments SET status = 'expired', updated_at = now() WHERE id = v_pay.id;
--     RETURN 'expired';
-- END
-- $$;
-- CREATE FUNCTION public.note_payment_attempt(p_order_id uuid) RETURNS text
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- BEGIN
--     UPDATE public.order_payments SET updated_at = now()
--      WHERE order_id = p_order_id AND status IN ('open', 'refund_pending');
--     RETURN CASE WHEN FOUND THEN 'noted' ELSE 'not_found' END;
-- END
-- $$;
-- CREATE OR REPLACE FUNCTION public.create_order_checkout(
--     p_lines            jsonb,
--     p_shipping_mxn     numeric,
--     p_currency         text,
--     p_fx_rate          numeric,
--     p_customer_name    text,
--     p_customer_phone   text,
--     p_user_id          uuid,
--     p_delivery_type    text,
--     p_delivery_address jsonb,
--     p_notes            text,
--     p_channel          text,
--     p_provider         text
-- ) RETURNS jsonb
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_name     text := nullif(btrim(p_customer_name), '');
--     v_phone    text := nullif(btrim(p_customer_phone), '');
--     v_digits   text;
--     v_pending  integer;
--     v_set      record;
--     v_line     jsonb;
--     v_prod     record;
--     v_pid      integer;
--     v_mode     text;
--     v_kg       numeric;
--     v_pieces   integer;
--     v_price    numeric;
--     v_sub      numeric;
--     v_disc     numeric;
--     v_note     text;
--     v_sum      numeric := 0;
--     v_store_min numeric;
--     v_total    numeric;
--     v_usd      numeric;
--     v_order_id uuid;
--     v_expires  timestamptz;
--     v_ref      text;
--     i          integer;
-- BEGIN
--     -- Who and where -----------------------------------------------------------------------
--     IF v_name IS NULL OR char_length(v_name) > 120 THEN
--         RAISE EXCEPTION 'invalid_customer_name: the name is required and has at most 120 characters';
--     END IF;
--     IF v_phone IS NULL AND p_user_id IS NULL THEN
--         RAISE EXCEPTION 'invalid_customer_phone: a guest order needs a phone';
--     END IF;
--     IF v_phone IS NOT NULL THEN
--         v_digits := regexp_replace(v_phone, '\D', '', 'g');
--         IF char_length(v_phone) > 20 OR char_length(v_digits) < 7 THEN
--             RAISE EXCEPTION 'invalid_customer_phone: at most 20 characters and at least 7 digits';
--         END IF;
--     END IF;
--     IF p_user_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM public.profiles pr WHERE pr.id = p_user_id) THEN
--         RAISE EXCEPTION 'invalid_customer: unknown account';
--     END IF;
--     IF p_channel IS NULL OR p_channel NOT IN ('web', 'whatsapp') THEN
--         RAISE EXCEPTION 'invalid_channel: web or whatsapp';
--     END IF;
--     IF p_delivery_type IS NULL OR p_delivery_type NOT IN ('pickup', 'delivery') THEN
--         RAISE EXCEPTION 'invalid_delivery_type: %', coalesce(p_delivery_type, 'NULL');
--     END IF;
--     IF char_length(p_notes) > 500 THEN
--         RAISE EXCEPTION 'notes_too_long: at most 500 characters';
--     END IF;
--     p_delivery_address := coalesce(p_delivery_address, '{}'::jsonb);
--     IF jsonb_typeof(p_delivery_address) <> 'object' OR char_length(p_delivery_address::text) > 2000 THEN
--         RAISE EXCEPTION 'invalid_address: a JSON object of at most 2000 characters';
--     END IF;
--     IF p_currency IS NULL OR p_currency NOT IN ('MXN', 'USD') THEN
--         RAISE EXCEPTION 'invalid_currency: MXN or USD';
--     END IF;
--     IF p_currency = 'USD' AND (p_fx_rate IS NULL OR p_fx_rate = 'NaN'::numeric OR p_fx_rate <= 0) THEN
--         RAISE EXCEPTION 'invalid_currency: a USD order needs a rate above zero';
--     END IF;
--     IF p_shipping_mxn IS NULL OR p_shipping_mxn = 'NaN'::numeric OR p_shipping_mxn < 0
--        OR p_shipping_mxn <> round(p_shipping_mxn, 2) THEN
--         RAISE EXCEPTION 'invalid_items: shipping is zero or more, in cents';
--     END IF;
--     IF p_lines IS NULL OR jsonb_typeof(p_lines) <> 'array'
--        OR jsonb_array_length(p_lines) = 0 OR jsonb_array_length(p_lines) > 50 THEN
--         RAISE EXCEPTION 'invalid_items: between 1 and 50 lines';
--     END IF;
--     SELECT s.order_min_mxn, s.order_max_mxn, s.max_line_weight_kg, s.checkout_minutes
--       INTO v_set FROM public.shop_settings s;
--
--     -- The pending cap per phone, with the same lock key as create_order_web --------------------
--     IF v_digits IS NOT NULL THEN
--         PERFORM pg_advisory_xact_lock(hashtextextended('create_order_web:' || v_digits, 0));
--         SELECT count(*) INTO v_pending
--         FROM public.orders o
--         WHERE o.status = 'pending'
--           AND regexp_replace(coalesce(o.customer_phone, ''), '\D', '', 'g') = v_digits;
--         IF v_pending >= 3 THEN
--             RAISE EXCEPTION 'too_many_pending: at most 3 pending orders for the same phone, it has %', v_pending;
--         END IF;
--     END IF;
--
--     -- The closed lines: structure and sums, never a new price -------------------------------
--     FOR i IN 0 .. jsonb_array_length(p_lines) - 1 LOOP
--         v_line := p_lines -> i;
--         BEGIN
--             v_pid    := (v_line ->> 'product_id')::integer;
--             v_mode   := v_line ->> 'sale_mode';
--             v_kg     := coalesce((v_line ->> 'quantity_kg')::numeric, 0);
--             v_pieces := (v_line ->> 'pieces')::integer;
--             v_price  := (v_line ->> 'unit_price')::numeric;
--             v_sub    := (v_line ->> 'line_total_mxn')::numeric;
--             v_disc   := coalesce((v_line ->> 'discount_mxn')::numeric, 0);
--         EXCEPTION WHEN invalid_text_representation OR numeric_value_out_of_range THEN
--             RAISE EXCEPTION 'invalid_items: line % has a value that is not a number', i + 1;
--         END;
--         v_note := nullif(btrim(v_line ->> 'note'), '');
--         IF jsonb_typeof(v_line) <> 'object' OR v_pid IS NULL OR v_price IS NULL OR v_sub IS NULL
--            OR v_mode IS NULL OR v_mode NOT IN ('money', 'weight', 'pieces')
--            OR 'NaN'::numeric IN (v_kg, v_price, v_sub, v_disc)
--            OR v_kg < 0 OR v_kg > 1000 OR v_kg <> round(v_kg, 3)
--            OR v_price <= 0 OR v_sub < 0 OR v_disc < 0
--            OR v_sub <> round(v_sub, 2) OR v_disc <> round(v_disc, 2) OR v_price <> round(v_price, 2)
--            OR char_length(v_note) > 150
--            OR (v_mode = 'pieces' AND (v_pieces IS NULL OR v_pieces <= 0))
--            OR (v_mode <> 'pieces' AND (v_kg <= 0 OR v_pieces IS NOT NULL)) THEN
--             RAISE EXCEPTION 'invalid_items: line % is not a closed line', i + 1;
--         END IF;
--         SELECT p.name, p.is_active, p.sale_modes INTO v_prod FROM public.products p WHERE p.id = v_pid;
--         IF NOT FOUND OR NOT v_prod.is_active THEN
--             RAISE EXCEPTION 'product_not_found: line % (product %)', i + 1, v_pid;
--         END IF;
--         IF NOT (v_mode = ANY (v_prod.sale_modes)) THEN
--             RAISE EXCEPTION 'sale_mode_not_allowed: % is not sold by %', v_prod.name, v_mode;
--         END IF;
--         IF v_mode = 'pieces' AND v_kg > v_set.max_line_weight_kg THEN
--             RAISE EXCEPTION 'line_too_heavy: line % weighs more than % kg', i + 1, v_set.max_line_weight_kg;
--         END IF;
--         v_sum := v_sum + v_sub;
--     END LOOP;
--
--     v_total := v_sum + p_shipping_mxn;
--     -- The store minimum of the delivery type (the rule of _create_order, 20261113000002:366-374),
--     -- on the products only: shipping does not count toward it.
--     SELECT CASE WHEN p_delivery_type = 'delivery' THEN s.min_order_delivery ELSE s.min_order_pickup END
--       INTO v_store_min FROM public.store_settings s WHERE s.id = 1;
--     IF v_store_min IS NOT NULL AND v_sum < v_store_min THEN
--         RAISE EXCEPTION 'below_minimum_order: the minimum for % is $%, the products add up to $%',
--             p_delivery_type, v_store_min, v_sum;
--     END IF;
--     -- The Stripe floor of an MXN charge (https://docs.stripe.com/currencies); USD has its 0.50 below.
--     IF p_currency = 'MXN' AND v_total < 10.00 THEN
--         RAISE EXCEPTION 'below_minimum_order: a card charge is at least $10.00 MXN, the order adds up to $%', v_total;
--     END IF;
--     IF v_total > v_set.order_max_mxn THEN
--         RAISE EXCEPTION 'above_maximum_order: the maximum is $%, the order adds up to $%', v_set.order_max_mxn, v_total;
--     END IF;
--     IF p_currency = 'USD' THEN
--         v_usd := round(v_total / p_fx_rate, 2);
--         IF v_usd < 0.50 THEN
--             RAISE EXCEPTION 'below_minimum_order: a USD charge is at least 0.50';
--         END IF;
--     END IF;
--
--     -- Store, reserve, open the payment ---------------------------------------------------------
--     INSERT INTO public.orders
--         (user_id, total, delivery_type, delivery_address, notes, channel, customer_name,
--          customer_phone, payment_method, currency, fx_rate_used, total_usd)
--     VALUES
--         (p_user_id, v_total, p_delivery_type, p_delivery_address, nullif(btrim(p_notes), ''),
--          p_channel, v_name, v_phone, 'tarjeta', p_currency,
--          CASE WHEN p_currency = 'USD' THEN p_fx_rate END, v_usd)
--     RETURNING id, public_ref INTO v_order_id, v_ref;
--
--     INSERT INTO public.order_items
--         (order_id, product_id, quantity_kg, unit_price, subtotal, sale_mode, pieces, discount, note)
--     SELECT v_order_id, (l ->> 'product_id')::integer, coalesce((l ->> 'quantity_kg')::numeric, 0),
--            (l ->> 'unit_price')::numeric, (l ->> 'line_total_mxn')::numeric, l ->> 'sale_mode',
--            (l ->> 'pieces')::integer, coalesce((l ->> 'discount_mxn')::numeric, 0),
--            nullif(btrim(l ->> 'note'), '')
--     FROM jsonb_array_elements(p_lines) WITH ORDINALITY AS e(l, n)
--     ORDER BY e.n;
--
--     INSERT INTO public.order_status_log (order_id, from_status, to_status, actor)
--     VALUES (v_order_id, NULL, 'pending', left(p_channel || ':checkout', 100));
--
--     v_expires := now() + make_interval(mins => v_set.checkout_minutes);
--     PERFORM public.reserve_order_stock(v_order_id, v_expires);
--     PERFORM public.open_order_payment(
--         v_order_id, p_provider,
--         (round(coalesce(v_usd, v_total), 2) * 100)::bigint, lower(p_currency));
--
--     RETURN jsonb_build_object(
--         'order_id', v_order_id, 'public_ref', v_ref,
--         'total_mxn', v_total::text, 'total_usd', v_usd::text,
--         'amount_minor', (round(coalesce(v_usd, v_total), 2) * 100)::bigint,
--         'currency', lower(p_currency), 'expires_at', v_expires,
--         'checkout_minutes', v_set.checkout_minutes);
-- END
-- $$;
-- REVOKE EXECUTE ON FUNCTION public._reserved_by_others(integer, uuid) FROM PUBLIC, anon, authenticated;
-- REVOKE EXECUTE ON FUNCTION public.reserve_order_stock(uuid, timestamptz) FROM PUBLIC, anon, authenticated;
-- REVOKE EXECUTE ON FUNCTION public.open_order_payment(uuid, text, bigint, text) FROM PUBLIC, anon, authenticated;
-- REVOKE EXECUTE ON FUNCTION public.attach_checkout_session(uuid, text, timestamptz) FROM PUBLIC, anon, authenticated;
-- REVOKE EXECUTE ON FUNCTION public.confirm_order_payment(text, text, uuid, bigint, text, text) FROM PUBLIC, anon, authenticated;
-- REVOKE EXECUTE ON FUNCTION public.expire_order_payment(text, text) FROM PUBLIC, anon, authenticated;
-- REVOKE EXECUTE ON FUNCTION public.abandon_order_payment(uuid) FROM PUBLIC, anon, authenticated;
-- REVOKE EXECUTE ON FUNCTION public.note_payment_attempt(uuid) FROM PUBLIC, anon, authenticated;
-- REVOKE EXECUTE ON FUNCTION public.create_order_checkout(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text)
--     FROM PUBLIC, anon, authenticated;
-- GRANT EXECUTE ON FUNCTION public.reserve_order_stock(uuid, timestamptz) TO django;
-- GRANT EXECUTE ON FUNCTION public.open_order_payment(uuid, text, bigint, text) TO django;
-- GRANT EXECUTE ON FUNCTION public.attach_checkout_session(uuid, text, timestamptz) TO django;
-- GRANT EXECUTE ON FUNCTION public.confirm_order_payment(text, text, uuid, bigint, text, text) TO django;
-- GRANT EXECUTE ON FUNCTION public.expire_order_payment(text, text) TO django;
-- GRANT EXECUTE ON FUNCTION public.abandon_order_payment(uuid) TO django;
-- GRANT EXECUTE ON FUNCTION public.note_payment_attempt(uuid) TO django;
-- GRANT EXECUTE ON FUNCTION public.create_order_checkout(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text)
--     TO django;
-- CREATE INDEX idx_order_payments_open_expiry ON public.order_payments (expires_at)
--     WHERE status IN ('open', 'refund_pending');
-- CREATE INDEX idx_order_payments_sweep ON public.order_payments (updated_at, id)
--     WHERE status IN ('open', 'refund_pending');
