-- =============================================================================================
-- 20261126000006_minimo_por_entrega.sql  (T9, contract docs/contratos/pagos-y-entrega.md 2.2)
--
-- WRITTEN FOR REVIEW. NOT APPLIED. Eduardo applies it; no agent runs it against a shared database.
-- Proven only on the throwaway database of supabase/tests/correr.sh.
--
-- What it fixes. create_order_checkout (20261126000003) checked only shop_settings.order_min_mxn
-- for every order, while every other order door applies the store minimum of its delivery type:
-- _create_order (20261113000002:366-374) reads store_settings.min_order_pickup or
-- min_order_delivery. A $100 home delivery passed Checkout and would be refused at the counter.
--
-- What changes (CREATE OR REPLACE, same signature, grants and error codes):
--   - the products (sum of line_total_mxn, shipping excluded, as _create_order compares the quote
--     total that carries no shipping) must reach store_settings' minimum for the delivery type,
--     else below_minimum_order;
--   - the store minimum is store_settings (the one the panel edits and the catalog shows as "te
--     faltan $X"); shop_settings.order_min_mxn is no longer read by any function. It is left in place,
--     unused (dropping a column is a separate, reviewed step). The charge keeps only the Stripe floors:
--     10.00 MXN (here) and 0.50 USD (unchanged), the same floors Django checks before the call.
--   - GRANT SELECT ON store_settings TO django, so Django's checkout total reads the same minimum.
--     The existing policy store_settings_select_public (202608210001:96, FOR SELECT USING true, no
--     role) already lets every role read the one row; only the table privilege was missing.
-- Every other line of the function is copied unchanged.
--
-- What breaks when applied: a delivery Checkout under min_order_delivery ($150 by default) is now
-- refused. Lock: CREATE OR REPLACE FUNCTION, no table lock.
-- Order: after 20261126000005_intento_de_pago.sql. Test: supabase/tests/minimo_por_entrega.sql.
-- =============================================================================================

CREATE OR REPLACE FUNCTION public.create_order_checkout(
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
    v_store_min numeric;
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
    -- The store minimum of the delivery type (the rule of _create_order, 20261113000002:366-374),
    -- on the products only: shipping does not count toward it.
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

GRANT SELECT ON TABLE public.store_settings TO django;

-- DOWN
-- REVOKE SELECT ON TABLE public.store_settings FROM django;
-- -- Restore create_order_checkout from 20261126000003, unchanged:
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
--     IF v_total < v_set.order_min_mxn THEN
--         RAISE EXCEPTION 'below_minimum_order: the minimum is $%, the order adds up to $%', v_set.order_min_mxn, v_total;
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
