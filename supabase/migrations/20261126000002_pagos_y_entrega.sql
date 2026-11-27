-- =============================================================================================
-- 20261126000002_pagos_y_entrega.sql  (T9 and T10 of odd/tasks/rediseno-moderno.md)
--
-- WRITTEN FOR REVIEW. NOT APPLIED. Eduardo applies it; no agent runs it against a shared database.
-- Proven only on the throwaway database of supabase/tests/correr.sh.
--
-- What it fixes. docs/contratos/pagos-y-entrega.md section 5 asks for a data model that no
-- migration has (searched supabase/migrations for order_payments, payment_events,
-- stock_reservations, shop_settings, order_delivery_codes, public_ref: no results). Without it the
-- shop cannot hold stock while the customer pays, cannot make the Stripe webhook idempotent, and
-- cannot hand over an order against a single-use code.
--
-- What it does NOT add: order states. The machine pending -> confirmed -> preparing -> ready ->
-- delivered (and cancelled) already exists in set_order_status (20261125000001:120-268); the
-- contract (section 1) forbids parallel states. Card data never reaches this database.
--
-- What it adds:
--   1. orders.public_ref: 8 characters of Crockford base32 (no I, L, O, U), unique, generated.
--   2. shop_settings (one row): limits of F-32, checkout minutes (30-1440), delivery window.
--   3. order_payments (the state of the charge, not of the order), payment_events (webhook
--      idempotency by event id), stock_reservations (stock held while the customer pays),
--      order_delivery_codes (HMAC and nonce only, never the code; expiry; 5 attempts).
--   4. _order_stock_needs(order): the one split rule (own stock first, then the source, exact
--      grams) against stock minus the active reservations of OTHER orders. set_order_status and
--      reserve_order_stock both use it, so there are not two copies of the rule.
--   5. set_order_status: pending -> confirmed consumes the order's reservations; any cancel
--      releases the ones still open. Same states, same lock order, same errors.
--   6. Ten doors for Django (SECURITY DEFINER, search_path '', EXECUTE only for django):
--      reserve_order_stock, open_order_payment, attach_checkout_session, record_payment_event,
--      confirm_order_payment, expire_order_payment, abandon_order_payment, settle_refund,
--      issue_delivery_code,
--      redeem_delivery_code.
--
-- What breaks when applied: nothing existing changes shape. orders gains a NOT NULL column filled
-- for every existing row. set_order_status keeps its signature, errors and return value.
--
-- Lock level: ALTER TABLE orders ADD COLUMN + UPDATE + SET NOT NULL take ACCESS EXCLUSIVE on orders
-- and rewrite each row once (a small table; run it outside opening hours). The unique index is
-- built inside the same transaction. New tables take SHARE ROW EXCLUSIVE on products and orders
-- for their foreign keys, for milliseconds. CREATE OR REPLACE FUNCTION takes no table lock.
--
-- Concurrency: every door locks in one order: the order row first, then products by ascending id
-- (set_order_status, reserve_order_stock), or the payment row and then the order
-- (confirm_order_payment, expire_order_payment). A payment row is only reached by its session.
--
-- Order: after 20261126000001_inventario_por_producto.sql.
-- Contract: docs/contratos/pagos-y-entrega.md section 5 bis. Test: supabase/tests/pagos_y_entrega.sql.
-- =============================================================================================

-- 1. Public reference of an order ----------------------------------------------------------------
-- 8 random symbols from 32: bytes 0-5 and 10-11 of a v4 UUID (the version and variant bits live
-- in bytes 6 and 8, so they are skipped). 256 is a multiple of 32: no bias.
CREATE FUNCTION public._new_public_ref() RETURNS text
LANGUAGE sql VOLATILE SET search_path = ''
AS $$
    SELECT string_agg(substr('0123456789ABCDEFGHJKMNPQRSTVWXYZ', get_byte(x.b, i.n) % 32 + 1, 1), ''
                      ORDER BY i.ord)
    FROM (SELECT uuid_send(gen_random_uuid()) AS b) x,
         unnest(ARRAY[0, 1, 2, 3, 4, 5, 10, 11]) WITH ORDINALITY AS i(n, ord);
$$;

ALTER TABLE public.orders ADD COLUMN public_ref text;
UPDATE public.orders SET public_ref = public._new_public_ref() WHERE public_ref IS NULL;
ALTER TABLE public.orders
    ALTER COLUMN public_ref SET DEFAULT public._new_public_ref(),
    ALTER COLUMN public_ref SET NOT NULL,
    ADD CONSTRAINT orders_public_ref_format CHECK (public_ref ~ '^[0-9A-HJKMNP-TV-Z]{8}$');
CREATE UNIQUE INDEX orders_public_ref_key ON public.orders (public_ref);

-- 2. Shop settings (one row) ---------------------------------------------------------------------
-- numeric accepts 'NaN' and NaN compares greater than every number: each money CHECK refuses it.
CREATE TABLE public.shop_settings (
    id                     boolean       PRIMARY KEY DEFAULT true CHECK (id),
    free_shipping_from_mxn numeric(12,2) CHECK (free_shipping_from_mxn IS NULL
                                                OR (free_shipping_from_mxn <> 'NaN' AND free_shipping_from_mxn > 0)),
    order_min_mxn          numeric(12,2) NOT NULL DEFAULT 50.00
                                         CHECK (order_min_mxn <> 'NaN' AND order_min_mxn >= 10.00),
    order_max_mxn          numeric(12,2) NOT NULL DEFAULT 20000.00
                                         CHECK (order_max_mxn <> 'NaN' AND order_max_mxn <= 999999.99),
    max_line_weight_kg     numeric(8,3)  NOT NULL DEFAULT 30.000
                                         CHECK (max_line_weight_kg <> 'NaN' AND max_line_weight_kg > 0
                                                AND max_line_weight_kg <= 1000),
    checkout_minutes       smallint      NOT NULL DEFAULT 30 CHECK (checkout_minutes BETWEEN 30 AND 1440),
    delivery_window_hours  smallint      NOT NULL DEFAULT 4 CHECK (delivery_window_hours BETWEEN 1 AND 72),
    updated_at             timestamptz   NOT NULL DEFAULT now(),
    updated_by             text          CHECK (char_length(updated_by) <= 100),
    CONSTRAINT shop_settings_min_below_max CHECK (order_min_mxn < order_max_mxn)
);
INSERT INTO public.shop_settings (id) VALUES (true);

-- 3. Payments, events, reservations, delivery codes ---------------------------------------------
CREATE TABLE public.order_payments (
    id                bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id          uuid        NOT NULL UNIQUE REFERENCES public.orders (id) ON DELETE RESTRICT,
    provider          text        NOT NULL DEFAULT 'stripe' CHECK (provider IN ('stripe', 'paypal')),
    session_id        text        UNIQUE CHECK (char_length(session_id) BETWEEN 1 AND 255),
    payment_intent_id text        CHECK (char_length(payment_intent_id) BETWEEN 1 AND 255),
    amount_minor      bigint      NOT NULL CHECK (amount_minor > 0),
    currency          text        NOT NULL CHECK (currency IN ('mxn', 'usd')),
    expires_at        timestamptz,
    status            text        NOT NULL DEFAULT 'open'
                                  CHECK (status IN ('open', 'paid', 'expired', 'mismatch',
                                                    'refund_pending', 'refunded')),
    paid_at           timestamptz,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT order_payments_paid_has_date CHECK (status <> 'paid' OR paid_at IS NOT NULL)
);
-- The sweep of section 2.7: open payments whose session is over.
CREATE INDEX idx_order_payments_open_expiry ON public.order_payments (expires_at)
    WHERE status IN ('open', 'refund_pending');

CREATE TABLE public.payment_events (
    event_id    text        PRIMARY KEY CHECK (char_length(event_id) BETWEEN 1 AND 255),
    type        text        NOT NULL CHECK (char_length(type) BETWEEN 1 AND 100),
    order_id    uuid        REFERENCES public.orders (id) ON DELETE SET NULL,
    received_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_payment_events_order ON public.payment_events (order_id) WHERE order_id IS NOT NULL;

CREATE TABLE public.stock_reservations (
    id          bigint        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id    uuid          NOT NULL REFERENCES public.orders (id) ON DELETE RESTRICT,
    product_id  integer       NOT NULL REFERENCES public.products (id) ON DELETE RESTRICT,
    qty         numeric(10,3) NOT NULL CHECK (qty > 0),
    expires_at  timestamptz   NOT NULL,
    consumed_at timestamptz,
    released_at timestamptz,
    created_at  timestamptz   NOT NULL DEFAULT now(),
    CONSTRAINT stock_reservations_one_end CHECK (consumed_at IS NULL OR released_at IS NULL)
);
-- What the stock check reads: the open reservations of one product.
CREATE INDEX idx_stock_reservations_active ON public.stock_reservations (product_id, expires_at)
    WHERE consumed_at IS NULL AND released_at IS NULL;
CREATE INDEX idx_stock_reservations_order ON public.stock_reservations (order_id);

CREATE TABLE public.order_delivery_codes (
    order_id     uuid        PRIMARY KEY REFERENCES public.orders (id) ON DELETE RESTRICT,
    code_hmac    bytea       NOT NULL CHECK (octet_length(code_hmac) = 32),
    nonce        bytea       NOT NULL CHECK (octet_length(nonce) = 16),
    issued_at    timestamptz NOT NULL DEFAULT now(),
    expires_at   timestamptz NOT NULL,
    attempts     smallint    NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 5),
    locked_at    timestamptz,
    used_at      timestamptz,
    used_by      text        CHECK (char_length(used_by) BETWEEN 1 AND 100),
    used_channel text        CHECK (used_channel IN ('counter', 'whatsapp')),
    CONSTRAINT order_delivery_codes_used_together
        CHECK ((used_at IS NULL) = (used_by IS NULL) AND (used_at IS NULL) = (used_channel IS NULL)),
    CONSTRAINT order_delivery_codes_lock_at_five CHECK (locked_at IS NULL OR attempts = 5)
);

-- RLS on, no policy for anon or authenticated; Django reads, the functions write.
ALTER TABLE public.shop_settings        ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.order_payments       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payment_events       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.stock_reservations   ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.order_delivery_codes ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.shop_settings, public.order_payments, public.payment_events,
                    public.stock_reservations, public.order_delivery_codes
    FROM PUBLIC, anon, authenticated;
REVOKE ALL ON SEQUENCE public.order_payments_id_seq, public.stock_reservations_id_seq
    FROM PUBLIC, anon, authenticated;
GRANT SELECT, UPDATE ON TABLE public.shop_settings TO django;
GRANT SELECT ON TABLE public.order_payments, public.payment_events, public.stock_reservations,
                      public.order_delivery_codes TO django;
CREATE POLICY shop_settings_django ON public.shop_settings
    FOR ALL TO django USING (true) WITH CHECK (true);
CREATE POLICY order_payments_django_select ON public.order_payments
    FOR SELECT TO django USING (true);
CREATE POLICY payment_events_django_select ON public.payment_events
    FOR SELECT TO django USING (true);
CREATE POLICY stock_reservations_django_select ON public.stock_reservations
    FOR SELECT TO django USING (true);
CREATE POLICY order_delivery_codes_django_select ON public.order_delivery_codes
    FOR SELECT TO django USING (true);

-- 4. The one split rule -----------------------------------------------------------------------
-- What an order takes, per product that holds the stock (holder_id: the product itself or its
-- source; sold_id: the product of the line). Available = stock minus the active reservations of
-- OTHER orders (an active reservation counts until expires_at + 10 minutes, section 2.4). The
-- caller locks the order and the products first. Raises insufficient_stock like set_order_status.
CREATE FUNCTION public._order_stock_needs(p_order_id uuid)
RETURNS TABLE (holder_id integer, sold_id integer, qty numeric)
LANGUAGE plpgsql STABLE SET search_path = ''
AS $$
DECLARE
    v_row     record;
    v_used    jsonb := '{}'::jsonb;   -- what earlier lines already took, per holder
    v_avail   numeric;
    v_own     numeric;
    v_rest    numeric;
    v_rest_kg numeric;
BEGIN
    FOR v_row IN
        SELECT oi.product_id AS pid, p.name AS pname, p.stock AS stock, p.track_stock,
               p.stock_unit, p.source_product_id AS src, cs.avg_piece_weight_kg AS piece_kg,
               sum(CASE WHEN p.stock_unit = 'piece' THEN coalesce(oi.pieces, 0)::numeric
                        ELSE oi.quantity_kg END) AS need
        FROM public.order_items oi
        JOIN public.products p ON p.id = oi.product_id
        LEFT JOIN public.product_cut_specs cs ON cs.product_id = p.id
        WHERE oi.order_id = p_order_id AND (p.track_stock OR p.source_product_id IS NOT NULL)
        GROUP BY oi.product_id, p.name, p.stock, p.track_stock, p.stock_unit,
                 p.source_product_id, cs.avg_piece_weight_kg
        ORDER BY oi.product_id
    LOOP
        CONTINUE WHEN v_row.need <= 0;
        v_own := 0;
        IF v_row.track_stock THEN
            v_avail := v_row.stock - public._reserved_by_others(v_row.pid, p_order_id)
                       - coalesce((v_used ->> v_row.pid::text)::numeric, 0);
            v_own := least(greatest(v_avail, 0), v_row.need);
        END IF;
        v_rest := v_row.need - v_own;
        IF v_rest > 0 AND v_row.src IS NULL THEN
            RAISE EXCEPTION 'insufficient_stock: % needs %, only % in stock',
                v_row.pname, v_row.need, v_row.stock;
        END IF;
        IF v_own > 0 THEN
            v_used := v_used || jsonb_build_object(v_row.pid::text,
                          coalesce((v_used ->> v_row.pid::text)::numeric, 0) + v_own);
            holder_id := v_row.pid; sold_id := v_row.pid; qty := v_own;
            RETURN NEXT;
        END IF;
        IF v_rest > 0 THEN
            IF v_row.stock_unit = 'piece' AND v_row.piece_kg IS NULL THEN
                RAISE EXCEPTION 'insufficient_stock: % has no standard piece weight', v_row.pname;
            END IF;
            -- Exactly the grams sold (L25): no yield factor enters the deduction.
            v_rest_kg := round(CASE WHEN v_row.stock_unit = 'piece'
                                    THEN v_rest * v_row.piece_kg ELSE v_rest END, 3);
            SELECT s.stock - public._reserved_by_others(s.id, p_order_id)
                   - coalesce((v_used ->> s.id::text)::numeric, 0)
              INTO v_avail FROM public.products s WHERE s.id = v_row.src;
            IF v_avail < v_rest_kg THEN
                RAISE EXCEPTION 'insufficient_stock: % needs % kg from its source', v_row.pname, v_rest_kg;
            END IF;
            v_used := v_used || jsonb_build_object(v_row.src::text,
                          coalesce((v_used ->> v_row.src::text)::numeric, 0) + v_rest_kg);
            holder_id := v_row.src; sold_id := v_row.pid; qty := v_rest_kg;
            RETURN NEXT;
        END IF;
    END LOOP;
END
$$;

CREATE FUNCTION public._reserved_by_others(p_product_id integer, p_order_id uuid) RETURNS numeric
LANGUAGE sql STABLE SET search_path = ''
AS $$
    SELECT coalesce(sum(r.qty), 0)
    FROM public.stock_reservations r
    WHERE r.product_id = p_product_id
      AND r.order_id <> p_order_id
      AND r.consumed_at IS NULL AND r.released_at IS NULL
      AND r.expires_at + interval '10 minutes' > now();
$$;

-- 5. set_order_status: the split comes from _order_stock_needs; reservations end here -----------
-- Same body as 20261125000001 except the pending -> confirmed loop and the two reservation UPDATEs.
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

        UPDATE public.stock_reservations SET consumed_at = now()
         WHERE order_id = p_order_id AND consumed_at IS NULL AND released_at IS NULL;

        PERFORM public._take_order_lots(p_order_id);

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

    -- A cancelled order holds nothing: what it still reserved goes back to the others.
    IF p_new_status = 'cancelled' THEN
        UPDATE public.stock_reservations SET released_at = now()
         WHERE order_id = p_order_id AND consumed_at IS NULL AND released_at IS NULL;
    END IF;

    UPDATE public.orders SET status = p_new_status WHERE id = p_order_id;
    INSERT INTO public.order_status_log (order_id, from_status, to_status, actor)
    VALUES (p_order_id, v_from, p_new_status, left(p_actor, 100));

    RETURN p_new_status;
END;
$$;

-- The products of an order and their sources, locked by ascending id (the T7b order).
CREATE FUNCTION public._lock_order_products(p_order_id uuid) RETURNS void
LANGUAGE plpgsql SET search_path = ''
AS $$
BEGIN
    PERFORM 1
    FROM public.products p
    WHERE p.id IN (SELECT oi.product_id FROM public.order_items oi WHERE oi.order_id = p_order_id)
       OR p.id IN (SELECT x.source_product_id FROM public.products x
                   JOIN public.order_items oi ON oi.product_id = x.id
                   WHERE oi.order_id = p_order_id AND x.source_product_id IS NOT NULL)
    ORDER BY p.id
    FOR UPDATE;
END
$$;

-- 6. Doors for Django ------------------------------------------------------------------------
-- Section 2.4: hold the stock of a pending order until p_expires_at (+10 min of grace).
-- Calling it again replaces the order's open reservations. Returns how many rows it holds.
CREATE FUNCTION public.reserve_order_stock(p_order_id uuid, p_expires_at timestamptz) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_status text;
    v_n      integer;
BEGIN
    IF p_expires_at IS NULL OR p_expires_at <= now() OR p_expires_at > now() + interval '24 hours' THEN
        RAISE EXCEPTION 'invalid_expiry: between now and 24 hours from now';
    END IF;
    SELECT o.status INTO v_status FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'order_not_found: %', coalesce(p_order_id::text, 'NULL');
    END IF;
    IF v_status <> 'pending' THEN
        RAISE EXCEPTION 'order_not_pending: %', v_status;
    END IF;
    PERFORM public._lock_order_products(p_order_id);

    UPDATE public.stock_reservations SET released_at = now()
     WHERE order_id = p_order_id AND consumed_at IS NULL AND released_at IS NULL;
    INSERT INTO public.stock_reservations (order_id, product_id, qty, expires_at)
    SELECT p_order_id, n.holder_id, sum(n.qty), p_expires_at
    FROM public._order_stock_needs(p_order_id) n
    GROUP BY n.holder_id
    ORDER BY n.holder_id;
    GET DIAGNOSTICS v_n = ROW_COUNT;
    RETURN v_n;
END
$$;

-- Section 2.5: the charge of a pending order, in minor units of the order's own total.
CREATE FUNCTION public.open_order_payment(
    p_order_id     uuid,
    p_provider     text,
    p_amount_minor bigint,
    p_currency     text
) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_o    record;
    v_want bigint;
    v_id   bigint;
BEGIN
    IF p_provider IS NULL OR p_provider NOT IN ('stripe', 'paypal') THEN
        RAISE EXCEPTION 'invalid_provider: stripe or paypal';
    END IF;
    SELECT o.status, o.currency, o.total, o.total_usd INTO v_o
      FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'order_not_found: %', coalesce(p_order_id::text, 'NULL');
    END IF;
    IF v_o.status <> 'pending' THEN
        RAISE EXCEPTION 'order_not_pending: %', v_o.status;
    END IF;
    IF p_currency IS DISTINCT FROM lower(v_o.currency) THEN
        RAISE EXCEPTION 'amount_mismatch: the order is charged in %', lower(v_o.currency);
    END IF;
    v_want := (round(CASE WHEN v_o.currency = 'USD' THEN v_o.total_usd ELSE v_o.total END, 2) * 100)::bigint;
    IF p_amount_minor IS DISTINCT FROM v_want OR v_want <= 0 THEN
        RAISE EXCEPTION 'amount_mismatch: the order total is % minor units', v_want;
    END IF;
    INSERT INTO public.order_payments (order_id, provider, amount_minor, currency)
    VALUES (p_order_id, p_provider, v_want, p_currency)
    RETURNING id INTO v_id;
    RETURN v_id;
END
$$;

-- After the provider created the session: remember it. The same session again is a no-op.
CREATE FUNCTION public.attach_checkout_session(
    p_order_id   uuid,
    p_session_id text,
    p_expires_at timestamptz
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_pay record;
BEGIN
    SELECT p.id, p.session_id, p.status INTO v_pay
      FROM public.order_payments p WHERE p.order_id = p_order_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'payment_not_found: %', coalesce(p_order_id::text, 'NULL');
    END IF;
    IF v_pay.session_id IS NOT DISTINCT FROM p_session_id THEN
        RETURN;
    END IF;
    IF v_pay.status <> 'open' OR v_pay.session_id IS NOT NULL THEN
        RAISE EXCEPTION 'session_already_set: a payment has one session';
    END IF;
    UPDATE public.order_payments
       SET session_id = p_session_id, expires_at = p_expires_at, updated_at = now()
     WHERE id = v_pay.id;
END
$$;

-- Section 2.6: record an event id once. true = new, false = already seen.
CREATE FUNCTION public.record_payment_event(p_event_id text, p_type text, p_order_id uuid)
RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_n integer;
BEGIN
    INSERT INTO public.payment_events (event_id, type, order_id)
    VALUES (p_event_id, p_type, (SELECT o.id FROM public.orders o WHERE o.id = p_order_id))
    ON CONFLICT (event_id) DO NOTHING;
    GET DIAGNOSTICS v_n = ROW_COUNT;
    RETURN v_n = 1;
END
$$;

-- Section 2.6: checkout.session.completed with payment_status = paid. One transaction.
-- Outcome: duplicate_event | unknown_session | already_processed | mismatch | paid | refund_pending.
-- Django refunds after the transaction when the outcome is refund_pending, then calls settle_refund.
CREATE FUNCTION public.confirm_order_payment(
    p_event_id       text,
    p_session_id     text,
    p_order_id       uuid,
    p_amount_minor   bigint,
    p_currency       text,
    p_payment_intent text
) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_pay    record;
    v_status text;
BEGIN
    IF NOT public.record_payment_event(p_event_id, 'checkout.session.completed', p_order_id) THEN
        RETURN 'duplicate_event';
    END IF;
    SELECT p.id, p.order_id, p.amount_minor, p.currency, p.status INTO v_pay
      FROM public.order_payments p WHERE p.session_id = p_session_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN 'unknown_session';
    END IF;
    SELECT o.status INTO v_status FROM public.orders o WHERE o.id = v_pay.order_id FOR UPDATE;
    -- Only an open payment of a pending order, or a payment that arrives after its order expired
    -- or was cancelled (expired, or open with a cancelled order), still has something to decide.
    IF NOT (v_pay.status = 'open' AND v_status IN ('pending', 'cancelled'))
       AND NOT (v_pay.status = 'expired' AND v_status = 'cancelled') THEN
        RETURN 'already_processed';
    END IF;
    IF p_order_id IS DISTINCT FROM v_pay.order_id
       OR p_amount_minor IS DISTINCT FROM v_pay.amount_minor
       OR p_currency IS DISTINCT FROM v_pay.currency THEN
        UPDATE public.order_payments SET status = 'mismatch', updated_at = now() WHERE id = v_pay.id;
        RETURN 'mismatch';
    END IF;
    -- Section 2.6: "Lo mismo si el pago llega cuando el pedido ya caducó": the money goes back.
    IF v_status = 'cancelled' THEN
        UPDATE public.order_payments
           SET status = 'refund_pending', payment_intent_id = p_payment_intent, updated_at = now()
         WHERE id = v_pay.id;
        RETURN 'refund_pending';
    END IF;

    BEGIN
        PERFORM public.set_order_status(v_pay.order_id, 'confirmed', 'stripe');
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM NOT LIKE 'insufficient_stock:%' THEN
            RAISE;
        END IF;
        -- Paid without stock: cancel, keep the event, and owe the money back.
        PERFORM public.set_order_status(v_pay.order_id, 'cancelled', 'stripe');
        UPDATE public.order_payments
           SET status = 'refund_pending', payment_intent_id = p_payment_intent, updated_at = now()
         WHERE id = v_pay.id;
        RETURN 'refund_pending';
    END;
    UPDATE public.order_payments
       SET status = 'paid', payment_intent_id = p_payment_intent, paid_at = now(), updated_at = now()
     WHERE id = v_pay.id;
    RETURN 'paid';
END
$$;

-- Section 2.6 and 2.7: checkout.session.expired (p_event_id set) or the sweep (p_event_id NULL).
-- Outcome: duplicate_event | unknown_session | already_processed | expired.
CREATE FUNCTION public.expire_order_payment(p_event_id text, p_session_id text) RETURNS text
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
    IF v_pay.status <> 'open' OR v_status <> 'pending' THEN
        RETURN 'already_processed';
    END IF;
    PERFORM public.set_order_status(v_pay.order_id, 'cancelled', 'stripe');
    UPDATE public.order_payments SET status = 'expired', updated_at = now() WHERE id = v_pay.id;
    RETURN 'expired';
END
$$;

-- Section 2.5: "Si Stripe falla o no responde: el pedido pasa a cancelled ... order_payments queda
-- expired". Only for a payment that never got a session; one with a session is expired through the
-- provider and expire_order_payment. Lock order: the payment, then the order (as the other doors).
-- Outcome: unknown_order | has_session | already_processed | expired.
CREATE FUNCTION public.abandon_order_payment(p_order_id uuid) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_pay    record;
    v_status text;
BEGIN
    SELECT p.id, p.session_id, p.status INTO v_pay
      FROM public.order_payments p WHERE p.order_id = p_order_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN 'unknown_order';
    END IF;
    IF v_pay.session_id IS NOT NULL THEN
        RETURN 'has_session';
    END IF;
    SELECT o.status INTO v_status FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
    IF v_pay.status <> 'open' OR v_status <> 'pending' THEN
        RETURN 'already_processed';
    END IF;
    PERFORM public.set_order_status(p_order_id, 'cancelled', 'checkout');
    UPDATE public.order_payments SET status = 'expired', updated_at = now() WHERE id = v_pay.id;
    RETURN 'expired';
END
$$;

-- After the provider confirmed the refund: refund_pending -> refunded. Outcome: refunded | not_pending.
CREATE FUNCTION public.settle_refund(p_order_id uuid) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
    UPDATE public.order_payments SET status = 'refunded', updated_at = now()
     WHERE order_id = p_order_id AND status = 'refund_pending';
    RETURN CASE WHEN FOUND THEN 'refunded' ELSE 'not_pending' END;
END
$$;

-- Section 6.1: Django derives the code with DELIVERY_CODE_PEPPER (never stored here) and passes
-- its HMAC and the nonce. Issuing again (admin re-issue) resets attempts, lock and use.
CREATE FUNCTION public.issue_delivery_code(
    p_order_id   uuid,
    p_code_hmac  bytea,
    p_nonce      bytea,
    p_expires_at timestamptz
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_status text;
BEGIN
    SELECT o.status INTO v_status FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'order_not_found: %', coalesce(p_order_id::text, 'NULL');
    END IF;
    IF v_status NOT IN ('confirmed', 'preparing', 'ready') THEN
        RAISE EXCEPTION 'order_not_payable: a code exists only for a paid order not yet delivered';
    END IF;
    IF p_expires_at IS NULL OR p_expires_at <= now() THEN
        RAISE EXCEPTION 'invalid_expiry: a code expires in the future';
    END IF;
    INSERT INTO public.order_delivery_codes (order_id, code_hmac, nonce, expires_at)
    VALUES (p_order_id, p_code_hmac, p_nonce, p_expires_at)
    ON CONFLICT (order_id) DO UPDATE
       SET code_hmac = EXCLUDED.code_hmac, nonce = EXCLUDED.nonce, issued_at = now(),
           expires_at = EXCLUDED.expires_at, attempts = 0, locked_at = NULL,
           used_at = NULL, used_by = NULL, used_channel = NULL;
END
$$;

-- Section 6.2: one service for counter and WhatsApp. Result in this order: not_found, used,
-- locked, expired, not_ready, wrong (with attempts_left), ok. A wrong code is NOT rolled back:
-- the function returns instead of raising, so the attempt is stored. The bytea comparison
-- compares two HMAC outputs; without the pepper an attacker cannot steer their bytes, so its
-- timing reveals nothing usable.
CREATE FUNCTION public.redeem_delivery_code(
    p_order_id  uuid,
    p_code_hmac bytea,
    p_actor     text,
    p_channel   text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_c      record;
    v_status text;
    v_who    text := btrim(p_actor);
BEGIN
    IF p_channel IS NULL OR p_channel NOT IN ('counter', 'whatsapp') THEN
        RAISE EXCEPTION 'invalid_channel: counter or whatsapp';
    END IF;
    IF v_who IS NULL OR v_who = '' OR char_length(v_who) > 100 THEN
        RAISE EXCEPTION 'invalid_staff_ref: who delivers, at most 100 characters';
    END IF;
    -- The order first, then its code: the lock order of every other door.
    SELECT o.status INTO v_status FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
    SELECT c.* INTO v_c FROM public.order_delivery_codes c WHERE c.order_id = p_order_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('result', 'not_found');
    END IF;
    IF v_c.used_at IS NOT NULL THEN
        RETURN jsonb_build_object('result', 'used');
    END IF;
    IF v_c.locked_at IS NOT NULL THEN
        RETURN jsonb_build_object('result', 'locked');
    END IF;
    IF v_c.expires_at <= now() THEN
        RETURN jsonb_build_object('result', 'expired');
    END IF;
    IF v_status <> 'ready' THEN
        RETURN jsonb_build_object('result', 'not_ready');
    END IF;
    IF p_code_hmac IS NULL OR p_code_hmac <> v_c.code_hmac THEN
        UPDATE public.order_delivery_codes
           SET attempts = attempts + 1,
               locked_at = CASE WHEN attempts + 1 >= 5 THEN now() END
         WHERE order_id = p_order_id;
        RETURN jsonb_build_object('result', 'wrong', 'attempts_left', greatest(4 - v_c.attempts, 0));
    END IF;
    UPDATE public.order_delivery_codes
       SET used_at = now(), used_by = v_who, used_channel = p_channel
     WHERE order_id = p_order_id;
    PERFORM public.set_order_status(p_order_id, 'delivered', v_who);
    RETURN jsonb_build_object('result', 'ok');
END
$$;

-- 7. Who may call what ------------------------------------------------------------------------
REVOKE EXECUTE ON FUNCTION public._new_public_ref() FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public._order_stock_needs(uuid) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public._reserved_by_others(integer, uuid) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public._lock_order_products(uuid) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.reserve_order_stock(uuid, timestamptz) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.open_order_payment(uuid, text, bigint, text) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.attach_checkout_session(uuid, text, timestamptz) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.record_payment_event(text, text, uuid) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.confirm_order_payment(text, text, uuid, bigint, text, text) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.expire_order_payment(text, text) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.abandon_order_payment(uuid) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.settle_refund(uuid) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.issue_delivery_code(uuid, bytea, bytea, timestamptz) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.redeem_delivery_code(uuid, bytea, text, text) FROM PUBLIC, anon, authenticated;
-- The column default runs as the inserting role: the roles that create orders need the generator.
GRANT EXECUTE ON FUNCTION public._new_public_ref() TO authenticated, django;
GRANT EXECUTE ON FUNCTION public.reserve_order_stock(uuid, timestamptz) TO django;
GRANT EXECUTE ON FUNCTION public.open_order_payment(uuid, text, bigint, text) TO django;
GRANT EXECUTE ON FUNCTION public.attach_checkout_session(uuid, text, timestamptz) TO django;
GRANT EXECUTE ON FUNCTION public.record_payment_event(text, text, uuid) TO django;
GRANT EXECUTE ON FUNCTION public.confirm_order_payment(text, text, uuid, bigint, text, text) TO django;
GRANT EXECUTE ON FUNCTION public.expire_order_payment(text, text) TO django;
GRANT EXECUTE ON FUNCTION public.abandon_order_payment(uuid) TO django;
GRANT EXECUTE ON FUNCTION public.settle_refund(uuid) TO django;
GRANT EXECUTE ON FUNCTION public.issue_delivery_code(uuid, bytea, bytea, timestamptz) TO django;
GRANT EXECUTE ON FUNCTION public.redeem_delivery_code(uuid, bytea, text, text) TO django;

-- DOWN
-- -- Refuses while any payment, reservation or code exists: those rows are money and custody history.
-- DO $$
-- BEGIN
--     IF EXISTS (SELECT 1 FROM public.order_payments) OR EXISTS (SELECT 1 FROM public.payment_events)
--        OR EXISTS (SELECT 1 FROM public.stock_reservations)
--        OR EXISTS (SELECT 1 FROM public.order_delivery_codes) THEN
--         RAISE EXCEPTION 'payments have history: export it before reverting';
--     END IF;
-- END $$;
-- DROP FUNCTION public.redeem_delivery_code(uuid, bytea, text, text);
-- DROP FUNCTION public.issue_delivery_code(uuid, bytea, bytea, timestamptz);
-- DROP FUNCTION public.abandon_order_payment(uuid);
-- DROP FUNCTION public.settle_refund(uuid);
-- DROP FUNCTION public.expire_order_payment(text, text);
-- DROP FUNCTION public.confirm_order_payment(text, text, uuid, bigint, text, text);
-- DROP FUNCTION public.record_payment_event(text, text, uuid);
-- DROP FUNCTION public.attach_checkout_session(uuid, text, timestamptz);
-- DROP FUNCTION public.open_order_payment(uuid, text, bigint, text);
-- DROP FUNCTION public.reserve_order_stock(uuid, timestamptz);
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
--     v_own     numeric;
--     v_rest    numeric;
--     v_rest_kg numeric;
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
--         -- Lock the products of the order and their sources together, always by ascending id.
--         PERFORM 1
--         FROM public.products p
--         WHERE p.id IN (SELECT oi.product_id FROM public.order_items oi WHERE oi.order_id = p_order_id)
--            OR p.id IN (SELECT x.source_product_id FROM public.products x
--                        JOIN public.order_items oi ON oi.product_id = x.id
--                        WHERE oi.order_id = p_order_id AND x.source_product_id IS NOT NULL)
--         ORDER BY p.id
--         FOR UPDATE;
--
--         FOR v_row IN
--             SELECT oi.product_id AS pid, p.name AS pname, p.stock AS stock, p.track_stock,
--                    p.stock_unit, p.source_product_id AS src, cs.avg_piece_weight_kg AS piece_kg,
--                    sum(CASE WHEN p.stock_unit = 'piece' THEN coalesce(oi.pieces, 0)::numeric
--                             ELSE oi.quantity_kg END) AS need
--             FROM public.order_items oi
--             JOIN public.products p ON p.id = oi.product_id
--             LEFT JOIN public.product_cut_specs cs ON cs.product_id = p.id
--             WHERE oi.order_id = p_order_id AND (p.track_stock OR p.source_product_id IS NOT NULL)
--             GROUP BY oi.product_id, p.name, p.stock, p.track_stock, p.stock_unit,
--                      p.source_product_id, cs.avg_piece_weight_kg
--             ORDER BY oi.product_id
--         LOOP
--             CONTINUE WHEN v_row.need <= 0;
--             v_own := CASE WHEN v_row.track_stock THEN least(greatest(v_row.stock, 0), v_row.need) ELSE 0 END;
--             v_rest := v_row.need - v_own;
--             IF v_rest > 0 AND v_row.src IS NULL THEN
--                 RAISE EXCEPTION 'insufficient_stock: % needs %, only % in stock',
--                     v_row.pname, v_row.need, v_row.stock;
--             END IF;
--             IF v_own > 0 THEN
--                 UPDATE public.products SET stock = stock - v_own WHERE id = v_row.pid;
--                 INSERT INTO public.stock_movements (product_id, delta, reason, order_id, staff_ref)
--                 VALUES (v_row.pid, -v_own, 'sale', p_order_id, left(p_actor, 100));
--             END IF;
--             IF v_rest > 0 THEN
--                 IF v_row.stock_unit = 'piece' AND v_row.piece_kg IS NULL THEN
--                     RAISE EXCEPTION 'insufficient_stock: % has no standard piece weight', v_row.pname;
--                 END IF;
--                 -- Exactly the grams sold (L25): no yield factor enters the deduction.
--                 v_rest_kg := round(CASE WHEN v_row.stock_unit = 'piece'
--                                         THEN v_rest * v_row.piece_kg ELSE v_rest END, 3);
--                 UPDATE public.products SET stock = stock - v_rest_kg
--                  WHERE id = v_row.src AND stock >= v_rest_kg;
--                 IF NOT FOUND THEN
--                     RAISE EXCEPTION 'insufficient_stock: % needs % kg from its source', v_row.pname, v_rest_kg;
--                 END IF;
--                 INSERT INTO public.stock_movements
--                     (product_id, delta, reason, order_id, staff_ref, via_product_id)
--                 VALUES (v_row.src, -v_rest_kg, 'sale', p_order_id, left(p_actor, 100), v_row.pid);
--             END IF;
--         END LOOP;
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
--         -- What a sale took from a source goes back to that source, still tagged with the product.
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
--     UPDATE public.orders SET status = p_new_status WHERE id = p_order_id;
--     INSERT INTO public.order_status_log (order_id, from_status, to_status, actor)
--     VALUES (p_order_id, v_from, p_new_status, left(p_actor, 100));
--
--     RETURN p_new_status;
-- END;
-- $$;
-- DROP FUNCTION public._lock_order_products(uuid);
-- DROP FUNCTION public._order_stock_needs(uuid);
-- DROP FUNCTION public._reserved_by_others(integer, uuid);
-- DROP TABLE public.order_delivery_codes;
-- DROP TABLE public.stock_reservations;
-- DROP TABLE public.payment_events;
-- DROP TABLE public.order_payments;
-- DROP TABLE public.shop_settings;
-- DROP INDEX public.orders_public_ref_key;
-- ALTER TABLE public.orders DROP CONSTRAINT orders_public_ref_format, DROP COLUMN public_ref;
-- DROP FUNCTION public._new_public_ref();
