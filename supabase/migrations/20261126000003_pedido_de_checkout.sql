-- =============================================================================================
-- 20261126000003_pedido_de_checkout.sql  (T9 of odd/tasks/rediseno-moderno.md)
--
-- WRITTEN FOR REVIEW. NOT APPLIED. Eduardo applies it; no agent runs it against a shared database.
-- Proven only on the throwaway database of supabase/tests/correr.sh.
--
-- What it fixes. docs/contratos/pagos-y-entrega.md section 9 point 9: the web charges with the
-- line prices that Django closes (inventory.pricing.close_price), so the Checkout order cannot be
-- stored with create_order_web, which re-quotes with quote_cart and does not know the sizes
-- (20261117000002_create_order_web.sql:52 -> _create_order -> quote_cart). Section 2.5 also asks
-- for "transaction 1": the pending order, its reservation and the open payment, all or nothing.
--
-- What it adds: create_order_checkout(...), one SECURITY DEFINER door (EXECUTE only for django)
-- that, in one transaction, validates the closed lines, stores the pending order and its lines,
-- reserves the stock until now() + shop_settings.checkout_minutes (reserve_order_stock) and opens
-- the payment (open_order_payment). The database does not reprice: it checks the structure, that
-- every product is active and sells in that mode, that the total is the sum of the lines plus
-- shipping, and the limits of shop_settings (F-32).
--
-- The deadline (J1 of the judgment day, 2026-11-26): Stripe wants expires_at between 30 minutes
-- and 24 hours after the session is created, and the session is created after this transaction.
-- So the reservation made here is provisional: the function also returns checkout_minutes, Django
-- computes the real deadline right before the call to Stripe, and attach_checkout_session
-- (replaced below, same signature and grants) stores it in order_payments.expires_at and moves the
-- open reservations of the order to that same deadline.
--
-- What breaks when applied: nothing; a new function, attach_checkout_session replaced with the
-- same signature, and one partial index on product_promotions (SHARE lock while it builds).
-- Order: after 20261126000002_pagos_y_entrega.sql. Test: supabase/tests/pedido_de_checkout.sql.
-- =============================================================================================

CREATE FUNCTION public.create_order_checkout(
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
    v_name     text := nullif(btrim(p_customer_name), '');
    v_phone    text := nullif(btrim(p_customer_phone), '');
    v_digits   text;
    v_pending  integer;
    v_set      record;
    v_line     jsonb;
    v_prod     record;
    v_pid      integer;
    v_mode     text;
    v_kg       numeric;
    v_pieces   integer;
    v_price    numeric;
    v_sub      numeric;
    v_disc     numeric;
    v_note     text;
    v_sum      numeric := 0;
    v_total    numeric;
    v_usd      numeric;
    v_order_id uuid;
    v_expires  timestamptz;
    v_ref      text;
    i          integer;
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
    IF p_shipping_mxn IS NULL OR p_shipping_mxn = 'NaN'::numeric OR p_shipping_mxn < 0
       OR p_shipping_mxn <> round(p_shipping_mxn, 2) THEN
        RAISE EXCEPTION 'invalid_items: shipping is zero or more, in cents';
    END IF;
    IF p_lines IS NULL OR jsonb_typeof(p_lines) <> 'array'
       OR jsonb_array_length(p_lines) = 0 OR jsonb_array_length(p_lines) > 50 THEN
        RAISE EXCEPTION 'invalid_items: between 1 and 50 lines';
    END IF;
    SELECT s.order_min_mxn, s.order_max_mxn, s.max_line_weight_kg, s.checkout_minutes
      INTO v_set FROM public.shop_settings s;

    -- The pending cap per phone, with the same lock key as create_order_web --------------------
    IF v_digits IS NOT NULL THEN
        PERFORM pg_advisory_xact_lock(hashtextextended('create_order_web:' || v_digits, 0));
        SELECT count(*) INTO v_pending
        FROM public.orders o
        WHERE o.status = 'pending'
          AND regexp_replace(coalesce(o.customer_phone, ''), '\D', '', 'g') = v_digits;
        IF v_pending >= 3 THEN
            RAISE EXCEPTION 'too_many_pending: at most 3 pending orders for the same phone, it has %', v_pending;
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
           OR v_price <= 0 OR v_sub < 0 OR v_disc < 0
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
    IF v_total < v_set.order_min_mxn THEN
        RAISE EXCEPTION 'below_minimum_order: the minimum is $%, the order adds up to $%', v_set.order_min_mxn, v_total;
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

    -- Store, reserve, open the payment ---------------------------------------------------------
    INSERT INTO public.orders
        (user_id, total, delivery_type, delivery_address, notes, channel, customer_name,
         customer_phone, payment_method, currency, fx_rate_used, total_usd)
    VALUES
        (p_user_id, v_total, p_delivery_type, p_delivery_address, nullif(btrim(p_notes), ''),
         p_channel, v_name, v_phone, 'tarjeta', p_currency,
         CASE WHEN p_currency = 'USD' THEN p_fx_rate END, v_usd)
    RETURNING id, public_ref INTO v_order_id, v_ref;

    INSERT INTO public.order_items
        (order_id, product_id, quantity_kg, unit_price, subtotal, sale_mode, pieces, discount, note)
    SELECT v_order_id, (l ->> 'product_id')::integer, coalesce((l ->> 'quantity_kg')::numeric, 0),
           (l ->> 'unit_price')::numeric, (l ->> 'line_total_mxn')::numeric, l ->> 'sale_mode',
           (l ->> 'pieces')::integer, coalesce((l ->> 'discount_mxn')::numeric, 0),
           nullif(btrim(l ->> 'note'), '')
    FROM jsonb_array_elements(p_lines) WITH ORDINALITY AS e(l, n)
    ORDER BY e.n;

    INSERT INTO public.order_status_log (order_id, from_status, to_status, actor)
    VALUES (v_order_id, NULL, 'pending', left(p_channel || ':checkout', 100));

    v_expires := now() + make_interval(mins => v_set.checkout_minutes);
    PERFORM public.reserve_order_stock(v_order_id, v_expires);
    PERFORM public.open_order_payment(
        v_order_id, p_provider,
        (round(coalesce(v_usd, v_total), 2) * 100)::bigint, lower(p_currency));

    RETURN jsonb_build_object(
        'order_id', v_order_id, 'public_ref', v_ref,
        'total_mxn', v_total::text, 'total_usd', v_usd::text,
        'amount_minor', (round(coalesce(v_usd, v_total), 2) * 100)::bigint,
        'currency', lower(p_currency), 'expires_at', v_expires,
        'checkout_minutes', v_set.checkout_minutes);
END
$$;

REVOKE EXECUTE ON FUNCTION public.create_order_checkout(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text)
    FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.create_order_checkout(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text)
    TO django;

-- After the provider created the session: remember it with the deadline sent to Stripe, and move
-- the open reservations of the (still pending) order to that same deadline. The same session again
-- is a no-op. Lock order: the payment, then the order (as the other doors); no product lock, the
-- reservation rows of this order are the only ones that change.
CREATE OR REPLACE FUNCTION public.attach_checkout_session(
    p_order_id   uuid,
    p_session_id text,
    p_expires_at timestamptz
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_pay    record;
    v_status text;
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
    IF p_expires_at IS NULL OR p_expires_at <= now() OR p_expires_at > now() + interval '24 hours' THEN
        RAISE EXCEPTION 'invalid_expiry: between now and 24 hours from now';
    END IF;
    SELECT o.status INTO v_status FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
    UPDATE public.order_payments
       SET session_id = p_session_id, expires_at = p_expires_at, updated_at = now()
     WHERE id = v_pay.id;
    IF v_status = 'pending' THEN
        UPDATE public.stock_reservations SET expires_at = p_expires_at
         WHERE order_id = p_order_id AND consumed_at IS NULL AND released_at IS NULL;
    END IF;
END
$$;

-- Landing offers (backend/ventas/templatetags/escaparate.py:23-31, and checkout_total.py:181):
--   WHERE is_active AND starts_at <= now() AND ends_at > now() ORDER BY ends_at, id
-- No index served it: idx_product_promotions_product needs a product_id filter, and the gist index of
-- product_promotions_no_overlap indexes tstzrange(starts_at, ends_at), which a filter on the bare
-- columns cannot use. This partial index reads the running and future promotions in the order the
-- query wants (ends_at > now() is its range start, no sort) and skips the expired ones.
-- Lock: SHARE on product_promotions (writes wait) while it builds; the table is small.
CREATE INDEX idx_product_promotions_running ON public.product_promotions (ends_at, id) WHERE is_active;

-- DOWN
-- DROP INDEX public.idx_product_promotions_running;
-- -- The attach_checkout_session of 20261126000002 comes back with its own body (no reservation move).
-- CREATE OR REPLACE FUNCTION public.attach_checkout_session(
--     p_order_id   uuid,
--     p_session_id text,
--     p_expires_at timestamptz
-- ) RETURNS void
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_pay record;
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
--     UPDATE public.order_payments
--        SET session_id = p_session_id, expires_at = p_expires_at, updated_at = now()
--      WHERE id = v_pay.id;
-- END
-- $$;
-- DROP FUNCTION public.create_order_checkout(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text);
