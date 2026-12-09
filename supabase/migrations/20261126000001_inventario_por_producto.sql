-- =============================================================================================
-- 20261126000001_inventario_por_producto.sql  (T14 of odd/tasks/rediseno-moderno.md, S19.7, A8)
--
-- WRITTEN FOR REVIEW. NOT APPLIED. Eduardo applies it; no agent runs it against a shared database.
-- Proven only on the throwaway database of supabase/tests/correr.sh.
--
-- Eduardo, 2026-11-26: "Y ya yo voy a poder modificar cuánto tengo de tal producto, cuánto tengo de
-- tal otro producto, cuánto voy a cambiar de este producto a otro producto."
--
-- What it fixes. The panel can only overwrite a stock with adjust_stock
-- (20261113000003_comercio_v1_panel.sql:89-133): there is no "add" or "remove", and no way to move
-- stock from one product to another without two unrelated adjustments that the ledger cannot pair.
-- stock_movements has no 'transfer' reason (20261125000001_inventario_por_fuente.sql:74-75).
-- The rules live in backend/inventory/stock.py (plan_change, plan_transfer); these two functions
-- are the production door of the same rules, with the same error codes.
--
-- What it adds (no new table; products.stock stays the on-hand number):
--   1. stock_movements: reason 'transfer' and a CHECK that a transfer row names the other product,
--      a note and who did it.
--   2. change_product_stock(product, mode set|add|remove, qty, reason, staff_ref) -> new stock.
--   3. transfer_product_stock(from, to, qty, to_qty, reason, staff_ref) -> jsonb with both stocks.
--      Locks both products ORDER BY id FOR UPDATE (the order of set_order_status and cut_source).
--   4. panel_source_reconciliation(date): a transfer out of a source is explained, like a cut,
--      so it no longer counts as unexplained drop.
--
-- What breaks when applied: nothing existing changes shape. adjust_stock stays.
--
-- Lock level: the ALTER TABLE takes ACCESS EXCLUSIVE on stock_movements while the two CHECKs scan
-- the table once (no rewrite). CREATE FUNCTION and CREATE OR REPLACE take no table lock.
--
-- Order: after 20261125000001_inventario_por_fuente.sql (it needs via_product_id).
-- Contract: docs/contratos/inventario-por-fuente.md section "Stock por producto".
-- Test: supabase/tests/inventario_por_producto.sql.
-- =============================================================================================

-- 1. Movements: transfer ------------------------------------------------------------------------
ALTER TABLE public.stock_movements
    DROP CONSTRAINT stock_movements_reason_check,
    ADD CONSTRAINT stock_movements_reason_check
        CHECK (reason IN ('purchase', 'sale', 'cancel', 'adjustment', 'cut', 'shrink', 'count', 'transfer')),
    ADD CONSTRAINT stock_movements_transfer_check
        CHECK (reason <> 'transfer'
               OR (via_product_id IS NOT NULL AND via_product_id <> product_id
                   AND note IS NOT NULL AND btrim(note) <> ''
                   AND staff_ref IS NOT NULL AND btrim(staff_ref) <> ''));

-- 2. Set, add or remove the stock of one product -------------------------------------------------
-- Errors (prefix before the colon): product_not_found, invalid_amount, reason_required,
-- invalid_staff_ref, insufficient_stock. Same order of checks as inventory.stock.plan_change.
CREATE FUNCTION public.change_product_stock(
    p_product_id integer,
    p_mode       text,
    p_qty        numeric,
    p_reason     text,
    p_staff_ref  text
) RETURNS numeric
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_p      record;
    v_qty    numeric;
    v_note   text := btrim(p_reason);
    v_who    text := btrim(p_staff_ref);
    v_new    numeric;
BEGIN
    IF p_mode IS NULL OR p_mode NOT IN ('set', 'add', 'remove') THEN
        RAISE EXCEPTION 'invalid_amount: the mode is one of set, add, remove';
    END IF;
    IF p_qty IS NULL OR p_qty = 'NaN'::numeric THEN
        RAISE EXCEPTION 'invalid_amount: a quantity is a finite number';
    END IF;
    v_qty := round(p_qty, 3);
    IF v_qty < 0 OR v_qty > 1000000 OR (p_mode <> 'set' AND v_qty = 0) THEN
        RAISE EXCEPTION 'invalid_amount: the quantity is above zero and below the ceiling';
    END IF;
    IF v_note IS NULL OR v_note = '' OR char_length(v_note) > 200 THEN
        RAISE EXCEPTION 'reason_required: a reason of at most 200 characters';
    END IF;
    IF v_who IS NULL OR v_who = '' OR char_length(v_who) > 100 THEN
        RAISE EXCEPTION 'invalid_staff_ref: who did it, at most 100 characters';
    END IF;

    SELECT p.id, p.name, p.stock, p.stock_unit INTO v_p
      FROM public.products p WHERE p.id = p_product_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'product_not_found: %', coalesce(p_product_id::text, 'NULL');
    END IF;
    IF v_p.stock_unit = 'piece' AND v_qty <> trunc(v_qty) THEN
        RAISE EXCEPTION 'invalid_amount: % is counted in whole pieces', v_p.name;
    END IF;

    v_new := CASE p_mode WHEN 'set' THEN v_qty
                         WHEN 'add' THEN v_p.stock + v_qty
                         ELSE v_p.stock - v_qty END;
    IF v_new < 0 THEN
        RAISE EXCEPTION 'insufficient_stock: % has %, cannot remove %', v_p.name, v_p.stock, v_qty;
    END IF;
    IF v_new > 1000000 THEN
        RAISE EXCEPTION 'invalid_amount: the stock cannot pass the ceiling of the store';
    END IF;

    -- A count that equals the stock writes nothing: the ledger refuses a movement of zero.
    IF v_new <> v_p.stock THEN
        UPDATE public.products SET stock = v_new, track_stock = true WHERE id = v_p.id;
        INSERT INTO public.stock_movements (product_id, delta, reason, note, staff_ref)
        VALUES (v_p.id, v_new - v_p.stock, 'adjustment', v_note, v_who);
    END IF;
    RETURN v_new;
END
$$;

-- 3. Move stock from one product to another ------------------------------------------------------
-- Same unit: what leaves is what arrives (p_to_qty NULL or equal). Across units (kg to piece) the
-- person says what arrives in p_to_qty; nothing converts it. Errors: same_product, invalid_amount,
-- reason_required, invalid_staff_ref, product_not_found, unit_mismatch, insufficient_stock.
CREATE FUNCTION public.transfer_product_stock(
    p_from_id   integer,
    p_to_id     integer,
    p_qty       numeric,
    p_to_qty    numeric,
    p_reason    text,
    p_staff_ref text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_src  record;
    v_dst  record;
    v_qty  numeric;
    v_in   numeric;
    v_note text := btrim(p_reason);
    v_who  text := btrim(p_staff_ref);
BEGIN
    IF p_from_id IS NOT DISTINCT FROM p_to_id THEN
        RAISE EXCEPTION 'same_product: a transfer needs two different products';
    END IF;
    IF p_qty IS NULL OR p_qty = 'NaN'::numeric
       OR (p_to_qty IS NOT NULL AND p_to_qty = 'NaN'::numeric) THEN
        RAISE EXCEPTION 'invalid_amount: amounts are finite numbers';
    END IF;
    v_qty := round(p_qty, 3);
    IF v_qty <= 0 OR v_qty > 1000000 THEN
        RAISE EXCEPTION 'invalid_amount: the quantity is above zero and below the ceiling';
    END IF;
    IF v_note IS NULL OR v_note = '' OR char_length(v_note) > 200 THEN
        RAISE EXCEPTION 'reason_required: a reason of at most 200 characters';
    END IF;
    IF v_who IS NULL OR v_who = '' OR char_length(v_who) > 100 THEN
        RAISE EXCEPTION 'invalid_staff_ref: who did it, at most 100 characters';
    END IF;

    -- Both rows, always by ascending id: two opposite transfers cannot deadlock.
    PERFORM 1 FROM public.products p WHERE p.id IN (p_from_id, p_to_id) ORDER BY p.id FOR UPDATE;
    SELECT p.id, p.name, p.stock, p.stock_unit INTO v_src FROM public.products p WHERE p.id = p_from_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'product_not_found: %', coalesce(p_from_id::text, 'NULL');
    END IF;
    SELECT p.id, p.name, p.stock, p.stock_unit INTO v_dst FROM public.products p WHERE p.id = p_to_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'product_not_found: %', coalesce(p_to_id::text, 'NULL');
    END IF;

    IF v_src.stock_unit = v_dst.stock_unit THEN
        IF p_to_qty IS NOT NULL AND round(p_to_qty, 3) <> v_qty THEN
            RAISE EXCEPTION 'invalid_amount: the same unit moves the same quantity';
        END IF;
        v_in := v_qty;
    ELSE
        IF p_to_qty IS NULL THEN
            RAISE EXCEPTION 'unit_mismatch: % is counted in %, % in %: say how much arrives',
                v_src.name, v_src.stock_unit, v_dst.name, v_dst.stock_unit;
        END IF;
        v_in := round(p_to_qty, 3);
        IF v_in <= 0 OR v_in > 1000000 THEN
            RAISE EXCEPTION 'invalid_amount: what arrives is above zero and below the ceiling';
        END IF;
    END IF;
    IF v_src.stock_unit = 'piece' AND v_qty <> trunc(v_qty) THEN
        RAISE EXCEPTION 'invalid_amount: % is counted in whole pieces', v_src.name;
    END IF;
    IF v_dst.stock_unit = 'piece' AND v_in <> trunc(v_in) THEN
        RAISE EXCEPTION 'invalid_amount: % is counted in whole pieces', v_dst.name;
    END IF;
    IF v_qty > v_src.stock THEN
        RAISE EXCEPTION 'insufficient_stock: % has %, cannot move %', v_src.name, v_src.stock, v_qty;
    END IF;
    IF v_dst.stock + v_in > 1000000 THEN
        RAISE EXCEPTION 'invalid_amount: the stock cannot pass the ceiling of the store';
    END IF;

    UPDATE public.products SET stock = stock - v_qty, track_stock = true WHERE id = v_src.id;
    UPDATE public.products SET stock = stock + v_in,  track_stock = true WHERE id = v_dst.id;
    INSERT INTO public.stock_movements (product_id, delta, reason, note, staff_ref, via_product_id)
    VALUES (v_src.id, -v_qty, 'transfer', v_note, v_who, v_dst.id),
           (v_dst.id,  v_in,  'transfer', v_note, v_who, v_src.id);

    RETURN jsonb_build_object(
        'from_product_id', v_src.id, 'from_stock', (v_src.stock - v_qty)::text,
        'to_product_id',   v_dst.id, 'to_stock',   (v_dst.stock + v_in)::text);
END
$$;

-- 4. Reconciliation: a transfer out of a source is explained, like a cut -----------------------
-- Same body as 20261125000001 except `m.reason NOT IN ('cut', 'transfer')` in drop_kg.
CREATE OR REPLACE FUNCTION public.panel_source_reconciliation(p_day date) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
AS $$
    WITH bounds AS (
        SELECT (p_day::timestamp AT TIME ZONE 'America/Mexico_City') AS lo,
               ((p_day + 1)::timestamp AT TIME ZONE 'America/Mexico_City') AS hi
    ), moves AS (
        SELECT m.* FROM public.stock_movements m, bounds b
        WHERE m.created_at >= b.lo AND m.created_at < b.hi
    ), per_source AS (
        SELECT s.id, s.name,
               coalesce((SELECT -sum(m.delta) FROM moves m
                         WHERE m.product_id = s.id AND m.delta < 0
                           AND m.reason NOT IN ('cut', 'transfer')), 0) AS drop_kg,
               coalesce((SELECT -sum(m.delta) FROM moves m
                         WHERE m.product_id = s.id AND m.reason = 'shrink'), 0) AS shrink_kg,
               (SELECT coalesce(jsonb_agg(jsonb_build_object('product_id', x.via, 'name', x.name,
                                                             'kg', x.kg::text) ORDER BY x.name), '[]'::jsonb)
                  FROM (SELECT m.via_product_id AS via, c.name, -sum(m.delta) AS kg
                          FROM moves m JOIN public.products c ON c.id = m.via_product_id
                         WHERE m.product_id = s.id AND m.reason IN ('sale', 'cancel')
                         GROUP BY m.via_product_id, c.name) x) AS sold,
               coalesce((SELECT -sum(m.delta) FROM moves m
                         WHERE m.product_id = s.id AND m.reason IN ('sale', 'cancel')
                           AND m.via_product_id IS NOT NULL), 0) AS sold_kg
        FROM public.products s
        WHERE EXISTS (SELECT 1 FROM public.products c WHERE c.source_product_id = s.id)
    )
    SELECT coalesce(jsonb_agg(jsonb_build_object(
               'source_id', id, 'source_name', name, 'sold', sold,
               'sold_kg', sold_kg::text, 'source_drop_kg', drop_kg::text, 'shrink_kg', shrink_kg::text,
               'difference_kg', (drop_kg - sold_kg - shrink_kg)::text,
               'shrink_pct', CASE WHEN sold_kg + shrink_kg > 0
                                  THEN round(shrink_kg * 100 / (sold_kg + shrink_kg), 2)::text
                                  ELSE '0.00' END) ORDER BY name), '[]'::jsonb)
    FROM per_source;
$$;

-- 5. Who may call what ------------------------------------------------------------------------
REVOKE EXECUTE ON FUNCTION public.change_product_stock(integer, text, numeric, text, text) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.transfer_product_stock(integer, integer, numeric, numeric, text, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.change_product_stock(integer, text, numeric, text, text) TO django;
GRANT EXECUTE ON FUNCTION public.transfer_product_stock(integer, integer, numeric, numeric, text, text) TO django;

-- DOWN
-- DO $$
-- BEGIN
--     IF EXISTS (SELECT 1 FROM public.stock_movements WHERE reason = 'transfer') THEN
--         RAISE EXCEPTION 'transfers are stock history: export them before reverting';
--     END IF;
-- END $$;
-- DROP FUNCTION public.transfer_product_stock(integer, integer, numeric, numeric, text, text);
-- DROP FUNCTION public.change_product_stock(integer, text, numeric, text, text);
-- CREATE OR REPLACE FUNCTION public.panel_source_reconciliation(p_day date) RETURNS jsonb
-- LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
-- AS $$
--     WITH bounds AS (
--         SELECT (p_day::timestamp AT TIME ZONE 'America/Mexico_City') AS lo,
--                ((p_day + 1)::timestamp AT TIME ZONE 'America/Mexico_City') AS hi
--     ), moves AS (
--         SELECT m.* FROM public.stock_movements m, bounds b
--         WHERE m.created_at >= b.lo AND m.created_at < b.hi
--     ), per_source AS (
--         SELECT s.id, s.name,
--                coalesce((SELECT -sum(m.delta) FROM moves m
--                          WHERE m.product_id = s.id AND m.delta < 0 AND m.reason <> 'cut'), 0) AS drop_kg,
--                coalesce((SELECT -sum(m.delta) FROM moves m
--                          WHERE m.product_id = s.id AND m.reason = 'shrink'), 0) AS shrink_kg,
--                (SELECT coalesce(jsonb_agg(jsonb_build_object('product_id', x.via, 'name', x.name,
--                                                              'kg', x.kg::text) ORDER BY x.name), '[]'::jsonb)
--                   FROM (SELECT m.via_product_id AS via, c.name, -sum(m.delta) AS kg
--                           FROM moves m JOIN public.products c ON c.id = m.via_product_id
--                          WHERE m.product_id = s.id AND m.reason IN ('sale', 'cancel')
--                          GROUP BY m.via_product_id, c.name) x) AS sold,
--                coalesce((SELECT -sum(m.delta) FROM moves m
--                          WHERE m.product_id = s.id AND m.reason IN ('sale', 'cancel')
--                            AND m.via_product_id IS NOT NULL), 0) AS sold_kg
--         FROM public.products s
--         WHERE EXISTS (SELECT 1 FROM public.products c WHERE c.source_product_id = s.id)
--     )
--     SELECT coalesce(jsonb_agg(jsonb_build_object(
--                'source_id', id, 'source_name', name, 'sold', sold,
--                'sold_kg', sold_kg::text, 'source_drop_kg', drop_kg::text, 'shrink_kg', shrink_kg::text,
--                'difference_kg', (drop_kg - sold_kg - shrink_kg)::text,
--                'shrink_pct', CASE WHEN sold_kg + shrink_kg > 0
--                                   THEN round(shrink_kg * 100 / (sold_kg + shrink_kg), 2)::text
--                                   ELSE '0.00' END) ORDER BY name), '[]'::jsonb)
--     FROM per_source;
-- $$;
-- ALTER TABLE public.stock_movements
--     DROP CONSTRAINT stock_movements_transfer_check,
--     DROP CONSTRAINT stock_movements_reason_check,
--     ADD CONSTRAINT stock_movements_reason_check
--         CHECK (reason IN ('purchase', 'sale', 'cancel', 'adjustment', 'cut', 'shrink', 'count'));
