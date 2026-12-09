-- =============================================================================================
-- 20261126000004_usd_redondeo.sql  (one USD rounding rule)
--
-- WRITTEN FOR REVIEW. NOT APPLIED. Eduardo applies it; no agent runs it against a shared database.
-- Proven only on the throwaway database of supabase/tests/correr.sh.
--
-- What it fixes. Two rules stored a USD total: quote_line and quote_cart rounded UP to the cent
-- (ceil: 20261119000001_lotes_por_pieza.sql:359 and 20261113000002_comercio_v1_cotizacion_y_pedidos.sql:300),
-- while create_order_checkout (20261126000003) and Django's checkout_total round half up,
-- round(total_mxn / house_rate, 2). Example: $400.00 at house rate 18.2378 was 21.94, now 21.93.
--
-- What changes: only those two expressions, ceil(x * 100) / 100 -> round(x, 2). Every other line of
-- quote_line (latest body: 20261119000001:169-377) and quote_cart (20261113000002:224-313) is
-- copied unchanged; signatures, grants, errors and the MXN side do not change. A USD amount asked in
-- money mode stays exact (it was never rounded). Callers that change with them: _create_order and
-- its doors create_order_v2, create_order_staff and create_order_web store orders.total_usd from
-- quote_cart; Django reads quote_cart through ventas.services (display only, no own rounding).
-- MXN totals, stock and every non-USD path are unchanged.
--
-- What breaks when applied: a USD total can now be one cent lower than the same cart quoted before.
-- Orders already stored keep their total_usd. Lock: CREATE OR REPLACE FUNCTION, no table lock.
-- Order: after 20261126000003_pedido_de_checkout.sql. Test: supabase/tests/usd_redondeo.sql.
-- =============================================================================================

CREATE OR REPLACE FUNCTION public.quote_line(
    p_product_id   integer,
    p_mode         text,
    p_amount       numeric,
    p_unit         text    DEFAULT NULL,
    p_thickness_in numeric DEFAULT NULL,
    p_currency     text    DEFAULT 'MXN'
) RETURNS TABLE (
    product_id     integer,
    sale_mode      text,
    quantity_kg    numeric,
    pieces         integer,
    unit_price     numeric,
    line_total_mxn numeric,
    discount_mxn   numeric,
    line_total_usd numeric,
    warnings       text[]
)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_p      record;
    v_spec   record;
    v_promo  record;
    v_fx     record;
    v_price  numeric;
    v_factor numeric;
    v_kg     numeric;   -- kilos exactos; NULL en una linea por pieza o paquete
    v_total  numeric;
    v_usd    numeric;
    v_need   numeric;
    v_alloc  jsonb;     -- lots that serve a line by the piece (NULL: the product has none)
    v_has_spec boolean;
BEGIN
    IF p_currency IS NULL OR p_currency NOT IN ('MXN', 'USD') THEN
        RAISE EXCEPTION 'invalid_currency: %', coalesce(p_currency, 'NULL');
    END IF;

    SELECT p.id, p.name, p.price_per_kg, p.price_unit, p.sale_modes, p.stock, p.stock_unit,
           p.track_stock, p.min_quantity_kg
    INTO v_p
    FROM public.products p
    WHERE p.id = p_product_id AND p.is_active;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'product_not_found: %', coalesce(p_product_id::text, 'NULL');
    END IF;

    IF p_mode IS NULL OR p_mode NOT IN ('money', 'weight', 'pieces') OR NOT (p_mode = ANY (v_p.sale_modes)) THEN
        RAISE EXCEPTION 'sale_mode_not_allowed: % is not sold by %', v_p.name, coalesce(p_mode, 'NULL');
    END IF;
    IF p_amount IS NULL OR p_amount = 'NaN'::numeric OR p_amount <= 0 THEN
        RAISE EXCEPTION 'invalid_amount: the amount must be greater than zero';
    END IF;

    SELECT f.rate, f.house_rate, f.fetched_on, f.status
    INTO v_fx
    FROM public.current_fx f;
    IF p_currency = 'USD' AND v_fx.status IS DISTINCT FROM 'ok' THEN
        RAISE EXCEPTION 'fx_unavailable: there is no exchange rate from the last 4 days';
    END IF;

    -- Precio: el de la promocion vigente si hay una, sin pasar nunca del precio de lista.
    v_price := v_p.price_per_kg;
    SELECT pr.kind, pr.value
    INTO v_promo
    FROM public.product_promotions pr
    WHERE pr.product_id = v_p.id AND pr.is_active AND pr.starts_at <= now() AND now() < pr.ends_at
    ORDER BY pr.starts_at DESC
    LIMIT 1;
    IF FOUND THEN
        v_price := CASE v_promo.kind
            WHEN 'percent'     THEN round(v_p.price_per_kg * (1 - v_promo.value / 100), 2)
            WHEN 'amount_off'  THEN v_p.price_per_kg - v_promo.value
            WHEN 'fixed_price' THEN least(v_promo.value, v_p.price_per_kg)
        END;
        v_price := greatest(v_price, 0.01);
    END IF;

    warnings := ARRAY[]::text[];
    pieces := NULL;

    IF p_mode = 'weight' THEN
        v_factor := CASE coalesce(p_unit, 'kg') WHEN 'kg' THEN 1 WHEN 'g' THEN 0.001 WHEN 'lb' THEN 0.45359237 END;
        IF v_factor IS NULL THEN
            RAISE EXCEPTION 'invalid_amount: unknown unit %', p_unit;
        END IF;
        v_kg := p_amount * v_factor;
        IF v_kg > 1000 THEN
            RAISE EXCEPTION 'invalid_amount: at most 1000 kg per line';
        END IF;
        v_total := v_kg * v_price;
        IF p_thickness_in IS NOT NULL THEN
            warnings := array_append(warnings, 'thickness_ignored');
        END IF;

    ELSIF p_mode = 'money' THEN
        IF p_amount > 1000000 THEN
            RAISE EXCEPTION 'invalid_amount: at most 1,000,000 per line';
        END IF;
        IF p_currency = 'USD' THEN
            -- Se cobra lo que el cliente pidio en dolares; los pesos salen de la tasa de la casa.
            v_usd   := round(p_amount, 2);
            v_total := round(v_usd * v_fx.house_rate, 2);
        ELSE
            v_total := round(p_amount, 2);
        END IF;
        v_kg := v_total / v_price;
        IF p_thickness_in IS NOT NULL THEN
            warnings := array_append(warnings, 'thickness_ignored');
        END IF;

    ELSE -- pieces
        IF p_amount <> trunc(p_amount) THEN
            RAISE EXCEPTION 'invalid_amount: pieces must be a whole number';
        END IF;
        IF p_amount > 10000 THEN
            RAISE EXCEPTION 'invalid_amount: at most 10000 pieces per line';
        END IF;
        pieces := p_amount::integer;
        IF v_p.price_unit = 'kg' THEN
            -- The weight of a piece comes from its lot when the product has piece lots
            -- (register_lot); otherwise from the average of the cut spec, as before.
            v_alloc := public._lot_allocation(v_p.id, pieces);
            SELECT s.avg_piece_weight_kg, s.thickness_min_in, s.thickness_max_in, s.thickness_default_in
            INTO v_spec
            FROM public.product_cut_specs s
            WHERE s.product_id = v_p.id;
            v_has_spec := FOUND;
            IF v_has_spec THEN
                v_has_spec := coalesce(v_spec.avg_piece_weight_kg, 0) > 0;
            END IF;
            IF v_alloc IS NULL AND NOT v_has_spec THEN
                RAISE EXCEPTION 'sale_mode_not_allowed: % has no weight per piece', v_p.name;
            END IF;
            v_factor := 1;
            IF p_thickness_in IS NOT NULL THEN
                IF p_thickness_in <= 0 THEN
                    RAISE EXCEPTION 'invalid_amount: the thickness must be greater than zero';
                END IF;
                IF NOT v_has_spec OR v_spec.thickness_default_in IS NULL THEN
                    warnings := array_append(warnings, 'thickness_ignored');
                ELSE
                    IF (v_spec.thickness_min_in IS NOT NULL AND p_thickness_in < v_spec.thickness_min_in)
                       OR (v_spec.thickness_max_in IS NOT NULL AND p_thickness_in > v_spec.thickness_max_in) THEN
                        RAISE EXCEPTION 'invalid_amount: the thickness is outside the range of this cut';
                    END IF;
                    v_factor := p_thickness_in / v_spec.thickness_default_in;
                END IF;
            END IF;
            IF v_alloc IS NULL THEN
                v_kg := pieces * v_spec.avg_piece_weight_kg * v_factor;
            ELSE
                SELECT sum((a ->> 'pieces')::numeric * (a ->> 'piece_weight_kg')::numeric)
                  INTO v_kg
                  FROM jsonb_array_elements(v_alloc) AS a;
                v_kg := v_kg * v_factor;
                -- Mixed means two real lots; pieces nobody holds are not a lot.
                IF (SELECT count(*) FROM jsonb_array_elements(v_alloc) AS a
                     WHERE a ->> 'lot_id' IS NOT NULL) > 1 THEN
                    warnings := array_append(warnings, 'mixed_lots');
                END IF;
            END IF;
            IF v_kg > 1000 THEN
                RAISE EXCEPTION 'invalid_amount: at most 1000 kg per line';
            END IF;
            v_total := v_kg * v_price;
        ELSE
            -- Mercancia o paquete: el precio es por pieza y no hay kilos.
            v_kg    := NULL;
            v_total := pieces * v_price;
            IF p_thickness_in IS NOT NULL THEN
                warnings := array_append(warnings, 'thickness_ignored');
            END IF;
        END IF;
    END IF;

    product_id     := v_p.id;
    sale_mode      := p_mode;
    unit_price     := v_price::numeric(10,2);
    quantity_kg    := round(coalesce(v_kg, 0), 3)::numeric(10,3);
    line_total_mxn := round(v_total, 2)::numeric(12,2);
    IF line_total_mxn <= 0 OR (v_p.price_unit = 'kg' AND quantity_kg <= 0) THEN
        RAISE EXCEPTION 'invalid_amount: the quantity rounds down to nothing';
    END IF;
    discount_mxn := round(coalesce(v_kg, pieces::numeric) * (v_p.price_per_kg - v_price), 2)::numeric(12,2);

    IF v_fx.status = 'ok' THEN
        IF p_mode = 'money' AND p_currency = 'USD' THEN
            line_total_usd := v_usd::numeric(12,2);
        ELSE
            line_total_usd := round(line_total_mxn / v_fx.house_rate, 2)::numeric(12,2);
        END IF;
    ELSE
        line_total_usd := NULL;
    END IF;

    IF v_p.track_stock THEN
        v_need := CASE v_p.stock_unit WHEN 'piece' THEN pieces::numeric ELSE v_kg END;
        IF v_need IS NOT NULL AND v_need > v_p.stock THEN
            warnings := array_append(warnings, 'low_stock');
        END IF;
    END IF;
    IF p_mode IN ('money', 'weight') AND quantity_kg < v_p.min_quantity_kg THEN
        warnings := array_append(warnings, 'below_minimum_quantity');
    END IF;

    RETURN NEXT;
END;
$$;

CREATE OR REPLACE FUNCTION public.quote_cart(p_items jsonb, p_currency text DEFAULT 'MXN')
RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_n         integer;
    i           integer;
    v_item      jsonb;
    v_lines     jsonb := '[]'::jsonb;
    v_fx        record;
    q           record;
    v_code      text;
    v_detail    text;
    v_total_mxn numeric := 0;
    v_usd_exact numeric := 0;
    v_rest_mxn  numeric := 0;
    v_total_usd numeric;
BEGIN
    IF p_currency IS NULL OR p_currency NOT IN ('MXN', 'USD') THEN
        RAISE EXCEPTION 'invalid_currency: %', coalesce(p_currency, 'NULL');
    END IF;
    IF p_items IS NULL OR jsonb_typeof(p_items) <> 'array' OR jsonb_array_length(p_items) = 0 THEN
        RAISE EXCEPTION 'invalid_items: the cart needs at least one line';
    END IF;
    v_n := jsonb_array_length(p_items);
    IF v_n > 50 THEN
        RAISE EXCEPTION 'too_many_lines: at most 50 lines, got %', v_n;
    END IF;

    SELECT f.rate, f.house_rate, f.fetched_on, f.status INTO v_fx FROM public.current_fx f;

    FOR i IN 0 .. v_n - 1 LOOP
        v_item := p_items -> i;
        BEGIN
            IF jsonb_typeof(v_item) <> 'object' THEN
                RAISE EXCEPTION 'invalid_items: the line is not an object';
            END IF;
            SELECT * INTO q
            FROM public.quote_line(
                (v_item ->> 'product_id')::integer,
                v_item ->> 'mode',
                (v_item ->> 'amount')::numeric,
                nullif(v_item ->> 'unit', ''),
                nullif(v_item ->> 'thickness_in', '')::numeric,
                p_currency);
        EXCEPTION
            WHEN invalid_text_representation OR numeric_value_out_of_range THEN
                RAISE EXCEPTION 'invalid_items: line % has a value that is not a valid number', i + 1;
            WHEN raise_exception THEN
                v_code   := split_part(SQLERRM, ':', 1);
                v_detail := btrim(substr(SQLERRM, length(v_code) + 2));
                RAISE EXCEPTION '%: line % %', v_code, i + 1, v_detail;
        END;

        v_lines := v_lines || jsonb_build_array(jsonb_build_object(
            'product_id',     q.product_id,
            'sale_mode',      q.sale_mode,
            'quantity_kg',    q.quantity_kg::text,
            'pieces',         q.pieces,
            'unit_price',     q.unit_price::text,
            'line_total_mxn', q.line_total_mxn::text,
            'discount_mxn',   q.discount_mxn::text,
            'line_total_usd', q.line_total_usd::text,
            'warnings',       to_jsonb(coalesce(q.warnings, ARRAY[]::text[]))));

        v_total_mxn := v_total_mxn + q.line_total_mxn;
        IF v_fx.status = 'ok' THEN
            IF q.sale_mode = 'money' AND p_currency = 'USD' THEN
                v_usd_exact := v_usd_exact + q.line_total_usd;
            ELSE
                v_rest_mxn := v_rest_mxn + q.line_total_mxn;
            END IF;
        END IF;
    END LOOP;

    IF v_fx.status = 'ok' THEN
        v_total_usd := (v_usd_exact + round(v_rest_mxn / v_fx.house_rate, 2))::numeric(12,2);
    END IF;

    RETURN jsonb_build_object(
        'lines',     v_lines,
        'total_mxn', v_total_mxn::numeric(12,2)::text,
        'total_usd', v_total_usd::text,
        'currency',  p_currency,
        'fx',        CASE WHEN v_fx.status = 'ok' THEN jsonb_build_object(
                         'rate',       v_fx.rate::text,
                         'house_rate', v_fx.house_rate::text,
                         'fetched_on', v_fx.fetched_on::text) END);
END;
$$;

-- DOWN
-- -- Restore the ceil bodies, unchanged.
-- CREATE OR REPLACE FUNCTION public.quote_line(
--     p_product_id   integer,
--     p_mode         text,
--     p_amount       numeric,
--     p_unit         text    DEFAULT NULL,
--     p_thickness_in numeric DEFAULT NULL,
--     p_currency     text    DEFAULT 'MXN'
-- ) RETURNS TABLE (
--     product_id     integer,
--     sale_mode      text,
--     quantity_kg    numeric,
--     pieces         integer,
--     unit_price     numeric,
--     line_total_mxn numeric,
--     discount_mxn   numeric,
--     line_total_usd numeric,
--     warnings       text[]
-- )
-- LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_p      record;
--     v_spec   record;
--     v_promo  record;
--     v_fx     record;
--     v_price  numeric;
--     v_factor numeric;
--     v_kg     numeric;   -- kilos exactos; NULL en una linea por pieza o paquete
--     v_total  numeric;
--     v_usd    numeric;
--     v_need   numeric;
--     v_alloc  jsonb;     -- lots that serve a line by the piece (NULL: the product has none)
--     v_has_spec boolean;
-- BEGIN
--     IF p_currency IS NULL OR p_currency NOT IN ('MXN', 'USD') THEN
--         RAISE EXCEPTION 'invalid_currency: %', coalesce(p_currency, 'NULL');
--     END IF;
--
--     SELECT p.id, p.name, p.price_per_kg, p.price_unit, p.sale_modes, p.stock, p.stock_unit,
--            p.track_stock, p.min_quantity_kg
--     INTO v_p
--     FROM public.products p
--     WHERE p.id = p_product_id AND p.is_active;
--     IF NOT FOUND THEN
--         RAISE EXCEPTION 'product_not_found: %', coalesce(p_product_id::text, 'NULL');
--     END IF;
--
--     IF p_mode IS NULL OR p_mode NOT IN ('money', 'weight', 'pieces') OR NOT (p_mode = ANY (v_p.sale_modes)) THEN
--         RAISE EXCEPTION 'sale_mode_not_allowed: % is not sold by %', v_p.name, coalesce(p_mode, 'NULL');
--     END IF;
--     IF p_amount IS NULL OR p_amount = 'NaN'::numeric OR p_amount <= 0 THEN
--         RAISE EXCEPTION 'invalid_amount: the amount must be greater than zero';
--     END IF;
--
--     SELECT f.rate, f.house_rate, f.fetched_on, f.status
--     INTO v_fx
--     FROM public.current_fx f;
--     IF p_currency = 'USD' AND v_fx.status IS DISTINCT FROM 'ok' THEN
--         RAISE EXCEPTION 'fx_unavailable: there is no exchange rate from the last 4 days';
--     END IF;
--
--     -- Precio: el de la promocion vigente si hay una, sin pasar nunca del precio de lista.
--     v_price := v_p.price_per_kg;
--     SELECT pr.kind, pr.value
--     INTO v_promo
--     FROM public.product_promotions pr
--     WHERE pr.product_id = v_p.id AND pr.is_active AND pr.starts_at <= now() AND now() < pr.ends_at
--     ORDER BY pr.starts_at DESC
--     LIMIT 1;
--     IF FOUND THEN
--         v_price := CASE v_promo.kind
--             WHEN 'percent'     THEN round(v_p.price_per_kg * (1 - v_promo.value / 100), 2)
--             WHEN 'amount_off'  THEN v_p.price_per_kg - v_promo.value
--             WHEN 'fixed_price' THEN least(v_promo.value, v_p.price_per_kg)
--         END;
--         v_price := greatest(v_price, 0.01);
--     END IF;
--
--     warnings := ARRAY[]::text[];
--     pieces := NULL;
--
--     IF p_mode = 'weight' THEN
--         v_factor := CASE coalesce(p_unit, 'kg') WHEN 'kg' THEN 1 WHEN 'g' THEN 0.001 WHEN 'lb' THEN 0.45359237 END;
--         IF v_factor IS NULL THEN
--             RAISE EXCEPTION 'invalid_amount: unknown unit %', p_unit;
--         END IF;
--         v_kg := p_amount * v_factor;
--         IF v_kg > 1000 THEN
--             RAISE EXCEPTION 'invalid_amount: at most 1000 kg per line';
--         END IF;
--         v_total := v_kg * v_price;
--         IF p_thickness_in IS NOT NULL THEN
--             warnings := array_append(warnings, 'thickness_ignored');
--         END IF;
--
--     ELSIF p_mode = 'money' THEN
--         IF p_amount > 1000000 THEN
--             RAISE EXCEPTION 'invalid_amount: at most 1,000,000 per line';
--         END IF;
--         IF p_currency = 'USD' THEN
--             -- Se cobra lo que el cliente pidio en dolares; los pesos salen de la tasa de la casa.
--             v_usd   := round(p_amount, 2);
--             v_total := round(v_usd * v_fx.house_rate, 2);
--         ELSE
--             v_total := round(p_amount, 2);
--         END IF;
--         v_kg := v_total / v_price;
--         IF p_thickness_in IS NOT NULL THEN
--             warnings := array_append(warnings, 'thickness_ignored');
--         END IF;
--
--     ELSE -- pieces
--         IF p_amount <> trunc(p_amount) THEN
--             RAISE EXCEPTION 'invalid_amount: pieces must be a whole number';
--         END IF;
--         IF p_amount > 10000 THEN
--             RAISE EXCEPTION 'invalid_amount: at most 10000 pieces per line';
--         END IF;
--         pieces := p_amount::integer;
--         IF v_p.price_unit = 'kg' THEN
--             -- The weight of a piece comes from its lot when the product has piece lots
--             -- (register_lot); otherwise from the average of the cut spec, as before.
--             v_alloc := public._lot_allocation(v_p.id, pieces);
--             SELECT s.avg_piece_weight_kg, s.thickness_min_in, s.thickness_max_in, s.thickness_default_in
--             INTO v_spec
--             FROM public.product_cut_specs s
--             WHERE s.product_id = v_p.id;
--             v_has_spec := FOUND;
--             IF v_has_spec THEN
--                 v_has_spec := coalesce(v_spec.avg_piece_weight_kg, 0) > 0;
--             END IF;
--             IF v_alloc IS NULL AND NOT v_has_spec THEN
--                 RAISE EXCEPTION 'sale_mode_not_allowed: % has no weight per piece', v_p.name;
--             END IF;
--             v_factor := 1;
--             IF p_thickness_in IS NOT NULL THEN
--                 IF p_thickness_in <= 0 THEN
--                     RAISE EXCEPTION 'invalid_amount: the thickness must be greater than zero';
--                 END IF;
--                 IF NOT v_has_spec OR v_spec.thickness_default_in IS NULL THEN
--                     warnings := array_append(warnings, 'thickness_ignored');
--                 ELSE
--                     IF (v_spec.thickness_min_in IS NOT NULL AND p_thickness_in < v_spec.thickness_min_in)
--                        OR (v_spec.thickness_max_in IS NOT NULL AND p_thickness_in > v_spec.thickness_max_in) THEN
--                         RAISE EXCEPTION 'invalid_amount: the thickness is outside the range of this cut';
--                     END IF;
--                     v_factor := p_thickness_in / v_spec.thickness_default_in;
--                 END IF;
--             END IF;
--             IF v_alloc IS NULL THEN
--                 v_kg := pieces * v_spec.avg_piece_weight_kg * v_factor;
--             ELSE
--                 SELECT sum((a ->> 'pieces')::numeric * (a ->> 'piece_weight_kg')::numeric)
--                   INTO v_kg
--                   FROM jsonb_array_elements(v_alloc) AS a;
--                 v_kg := v_kg * v_factor;
--                 -- Mixed means two real lots; pieces nobody holds are not a lot.
--                 IF (SELECT count(*) FROM jsonb_array_elements(v_alloc) AS a
--                      WHERE a ->> 'lot_id' IS NOT NULL) > 1 THEN
--                     warnings := array_append(warnings, 'mixed_lots');
--                 END IF;
--             END IF;
--             IF v_kg > 1000 THEN
--                 RAISE EXCEPTION 'invalid_amount: at most 1000 kg per line';
--             END IF;
--             v_total := v_kg * v_price;
--         ELSE
--             -- Mercancia o paquete: el precio es por pieza y no hay kilos.
--             v_kg    := NULL;
--             v_total := pieces * v_price;
--             IF p_thickness_in IS NOT NULL THEN
--                 warnings := array_append(warnings, 'thickness_ignored');
--             END IF;
--         END IF;
--     END IF;
--
--     product_id     := v_p.id;
--     sale_mode      := p_mode;
--     unit_price     := v_price::numeric(10,2);
--     quantity_kg    := round(coalesce(v_kg, 0), 3)::numeric(10,3);
--     line_total_mxn := round(v_total, 2)::numeric(12,2);
--     IF line_total_mxn <= 0 OR (v_p.price_unit = 'kg' AND quantity_kg <= 0) THEN
--         RAISE EXCEPTION 'invalid_amount: the quantity rounds down to nothing';
--     END IF;
--     discount_mxn := round(coalesce(v_kg, pieces::numeric) * (v_p.price_per_kg - v_price), 2)::numeric(12,2);
--
--     IF v_fx.status = 'ok' THEN
--         IF p_mode = 'money' AND p_currency = 'USD' THEN
--             line_total_usd := v_usd::numeric(12,2);
--         ELSE
--             line_total_usd := (ceil(line_total_mxn / v_fx.house_rate * 100) / 100)::numeric(12,2);
--         END IF;
--     ELSE
--         line_total_usd := NULL;
--     END IF;
--
--     IF v_p.track_stock THEN
--         v_need := CASE v_p.stock_unit WHEN 'piece' THEN pieces::numeric ELSE v_kg END;
--         IF v_need IS NOT NULL AND v_need > v_p.stock THEN
--             warnings := array_append(warnings, 'low_stock');
--         END IF;
--     END IF;
--     IF p_mode IN ('money', 'weight') AND quantity_kg < v_p.min_quantity_kg THEN
--         warnings := array_append(warnings, 'below_minimum_quantity');
--     END IF;
--
--     RETURN NEXT;
-- END;
-- $$;
--
-- CREATE OR REPLACE FUNCTION public.quote_cart(p_items jsonb, p_currency text DEFAULT 'MXN')
-- RETURNS jsonb
-- LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_n         integer;
--     i           integer;
--     v_item      jsonb;
--     v_lines     jsonb := '[]'::jsonb;
--     v_fx        record;
--     q           record;
--     v_code      text;
--     v_detail    text;
--     v_total_mxn numeric := 0;
--     v_usd_exact numeric := 0;
--     v_rest_mxn  numeric := 0;
--     v_total_usd numeric;
-- BEGIN
--     IF p_currency IS NULL OR p_currency NOT IN ('MXN', 'USD') THEN
--         RAISE EXCEPTION 'invalid_currency: %', coalesce(p_currency, 'NULL');
--     END IF;
--     IF p_items IS NULL OR jsonb_typeof(p_items) <> 'array' OR jsonb_array_length(p_items) = 0 THEN
--         RAISE EXCEPTION 'invalid_items: the cart needs at least one line';
--     END IF;
--     v_n := jsonb_array_length(p_items);
--     IF v_n > 50 THEN
--         RAISE EXCEPTION 'too_many_lines: at most 50 lines, got %', v_n;
--     END IF;
--
--     SELECT f.rate, f.house_rate, f.fetched_on, f.status INTO v_fx FROM public.current_fx f;
--
--     FOR i IN 0 .. v_n - 1 LOOP
--         v_item := p_items -> i;
--         BEGIN
--             IF jsonb_typeof(v_item) <> 'object' THEN
--                 RAISE EXCEPTION 'invalid_items: the line is not an object';
--             END IF;
--             SELECT * INTO q
--             FROM public.quote_line(
--                 (v_item ->> 'product_id')::integer,
--                 v_item ->> 'mode',
--                 (v_item ->> 'amount')::numeric,
--                 nullif(v_item ->> 'unit', ''),
--                 nullif(v_item ->> 'thickness_in', '')::numeric,
--                 p_currency);
--         EXCEPTION
--             WHEN invalid_text_representation OR numeric_value_out_of_range THEN
--                 RAISE EXCEPTION 'invalid_items: line % has a value that is not a valid number', i + 1;
--             WHEN raise_exception THEN
--                 v_code   := split_part(SQLERRM, ':', 1);
--                 v_detail := btrim(substr(SQLERRM, length(v_code) + 2));
--                 RAISE EXCEPTION '%: line % %', v_code, i + 1, v_detail;
--         END;
--
--         v_lines := v_lines || jsonb_build_array(jsonb_build_object(
--             'product_id',     q.product_id,
--             'sale_mode',      q.sale_mode,
--             'quantity_kg',    q.quantity_kg::text,
--             'pieces',         q.pieces,
--             'unit_price',     q.unit_price::text,
--             'line_total_mxn', q.line_total_mxn::text,
--             'discount_mxn',   q.discount_mxn::text,
--             'line_total_usd', q.line_total_usd::text,
--             'warnings',       to_jsonb(coalesce(q.warnings, ARRAY[]::text[]))));
--
--         v_total_mxn := v_total_mxn + q.line_total_mxn;
--         IF v_fx.status = 'ok' THEN
--             IF q.sale_mode = 'money' AND p_currency = 'USD' THEN
--                 v_usd_exact := v_usd_exact + q.line_total_usd;
--             ELSE
--                 v_rest_mxn := v_rest_mxn + q.line_total_mxn;
--             END IF;
--         END IF;
--     END LOOP;
--
--     IF v_fx.status = 'ok' THEN
--         v_total_usd := (v_usd_exact + ceil(v_rest_mxn / v_fx.house_rate * 100) / 100)::numeric(12,2);
--     END IF;
--
--     RETURN jsonb_build_object(
--         'lines',     v_lines,
--         'total_mxn', v_total_mxn::numeric(12,2)::text,
--         'total_usd', v_total_usd::text,
--         'currency',  p_currency,
--         'fx',        CASE WHEN v_fx.status = 'ok' THEN jsonb_build_object(
--                          'rate',       v_fx.rate::text,
--                          'house_rate', v_fx.house_rate::text,
--                          'fetched_on', v_fx.fetched_on::text) END);
-- END;
-- $$;
