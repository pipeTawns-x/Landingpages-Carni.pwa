-- =============================================================================================
-- 20261128000008_despiece_por_producto.sql  (round 2, datos: cut by product for panel:inventario)
--
-- WRITTEN FOR REVIEW. NOT APPLIED. Eduardo applies it; no agent runs it against a shared database.
-- Proven only on the throwaway database of supabase/tests/correr.sh.
--
-- What it fixes. Panel item 3 (Engram carni-mvp/prompt-tui-ronda-2): "despiece con nota (3 pollos
-- -> pechugas, piernas y alitas)". The two cuts that exist do not cover the panel form:
-- cut_lot (20261119000002_despiece.sql) cuts purchase lots, and cut_source
-- (20261125000001_inventario_por_fuente.sql:292) cuts a kg source only into kg products that point
-- to it through source_product_id. The django role cannot write stock_movements, so the form needs a
-- door: take a quantity of one product and add quantities to any others, with a mandatory note.
--
-- What it adds: cut_product_stock(source, source_qty, outputs [{product_id, qty}], note, staff) ->
-- jsonb {source_stock, outputs: [{product_id, stock}]} (django only). It locks the source and the
-- outputs by ascending id (the order of every other stock door), refuses a source short of stock,
-- refuses fractions of a piece (rule 5), and writes one 'cut' movement for the source (negative)
-- and one per output (positive, via_product_id = source), so products.stock = sum(stock_movements)
-- holds (rule 4). It does not touch purchase lots: cutting a lot stays with cut_lot.
-- Errors: product_not_found, same_product, invalid_amount, reason_required, invalid_staff_ref,
-- insufficient_stock.
--
-- What breaks when applied: nothing. Lock: CREATE FUNCTION, no table lock.
-- Order: after 20261128000007_cerrar_pedido_cliente.sql. Test: supabase/tests/despiece_por_producto.sql.
-- =============================================================================================

CREATE FUNCTION public.cut_product_stock(
    p_source_id  integer,
    p_source_qty numeric,
    p_outputs    jsonb,
    p_note       text,
    p_staff_ref  text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_note text := btrim(p_note);
    v_who  text := btrim(p_staff_ref);
    v_src  record;
    v_item record;
    v_out  jsonb := '[]'::jsonb;
    v_new  numeric;
    v_pids integer[];
    v_qtys numeric[];
    v_missing integer;
BEGIN
    IF v_note IS NULL OR v_note = '' OR char_length(v_note) > 500 THEN
        RAISE EXCEPTION 'reason_required: a note of at most 500 characters';
    END IF;
    IF v_who IS NULL OR v_who = '' OR char_length(v_who) > 100 THEN
        RAISE EXCEPTION 'invalid_staff_ref: who cut it, at most 100 characters';
    END IF;
    IF p_source_qty IS NULL OR p_source_qty = 'NaN'::numeric OR p_source_qty <= 0 OR p_source_qty > 1000000
       OR p_source_qty <> round(p_source_qty, 3) THEN
        RAISE EXCEPTION 'invalid_amount: the source quantity is above zero, at most 3 decimals';
    END IF;
    IF p_outputs IS NULL OR jsonb_typeof(p_outputs) <> 'array'
       OR jsonb_array_length(p_outputs) = 0 OR jsonb_array_length(p_outputs) > 20 THEN
        RAISE EXCEPTION 'invalid_amount: between 1 and 20 outputs';
    END IF;

    -- The outputs as two arrays; a value that is not a number is invalid_amount.
    BEGIN
        SELECT array_agg((e ->> 'product_id')::integer ORDER BY n), array_agg((e ->> 'qty')::numeric ORDER BY n)
          INTO v_pids, v_qtys
          FROM jsonb_array_elements(p_outputs) WITH ORDINALITY AS x(e, n);
    EXCEPTION WHEN invalid_text_representation OR numeric_value_out_of_range THEN
        RAISE EXCEPTION 'invalid_amount: every output has a product_id and a qty that are numbers';
    END;
    IF EXISTS (SELECT 1 FROM unnest(v_pids, v_qtys) AS o(pid, qty)
                WHERE pid IS NULL OR qty IS NULL OR qty = 'NaN'::numeric OR qty <= 0
                   OR qty > 1000000 OR qty <> round(qty, 3))
       OR (SELECT count(DISTINCT pid) <> count(*) FROM unnest(v_pids) AS o(pid)) THEN
        RAISE EXCEPTION 'invalid_amount: each output once, above zero, at most 3 decimals';
    END IF;
    IF p_source_id = ANY (v_pids) THEN
        RAISE EXCEPTION 'same_product: a product cannot be an output of itself';
    END IF;

    -- Lock the source and every output by ascending id before reading any stock.
    PERFORM 1 FROM public.products p
     WHERE p.id = p_source_id OR p.id = ANY (v_pids)
     ORDER BY p.id
       FOR UPDATE;

    SELECT p.id, p.name, p.stock, p.stock_unit INTO v_src FROM public.products p WHERE p.id = p_source_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'product_not_found: %', coalesce(p_source_id::text, 'NULL');
    END IF;
    SELECT min(o.pid) INTO v_missing FROM unnest(v_pids) AS o(pid)
     WHERE NOT EXISTS (SELECT 1 FROM public.products p WHERE p.id = o.pid);
    IF v_missing IS NOT NULL THEN
        RAISE EXCEPTION 'product_not_found: %', v_missing;
    END IF;
    IF (v_src.stock_unit = 'piece' AND p_source_qty <> trunc(p_source_qty))
       OR EXISTS (SELECT 1 FROM unnest(v_pids, v_qtys) AS o(pid, qty) JOIN public.products p ON p.id = o.pid
                   WHERE p.stock_unit = 'piece' AND o.qty <> trunc(o.qty)) THEN
        RAISE EXCEPTION 'invalid_amount: a product counted in pieces takes whole pieces';
    END IF;
    IF p_source_qty > v_src.stock THEN
        RAISE EXCEPTION 'insufficient_stock: % has %, cannot cut %', v_src.name, v_src.stock, p_source_qty;
    END IF;
    IF EXISTS (SELECT 1 FROM unnest(v_pids, v_qtys) AS o(pid, qty) JOIN public.products p ON p.id = o.pid
                WHERE p.stock + o.qty > 1000000) THEN
        RAISE EXCEPTION 'invalid_amount: an output would pass the ceiling of the store';
    END IF;

    UPDATE public.products SET stock = stock - p_source_qty WHERE id = p_source_id
    RETURNING stock INTO v_new;
    INSERT INTO public.stock_movements (product_id, delta, reason, note, staff_ref)
    VALUES (p_source_id, -p_source_qty, 'cut', v_note, v_who);
    FOR v_item IN SELECT o.pid, o.qty FROM unnest(v_pids, v_qtys) AS o(pid, qty) ORDER BY o.pid LOOP
        UPDATE public.products SET stock = stock + v_item.qty, track_stock = true WHERE id = v_item.pid;
        INSERT INTO public.stock_movements (product_id, delta, reason, note, staff_ref, via_product_id)
        VALUES (v_item.pid, v_item.qty, 'cut', v_note, v_who, p_source_id);
        v_out := v_out || jsonb_build_array(jsonb_build_object(
                     'product_id', v_item.pid,
                     'stock', (SELECT p.stock::text FROM public.products p WHERE p.id = v_item.pid)));
    END LOOP;
    RETURN jsonb_build_object('source_stock', v_new::text, 'outputs', v_out);
END
$$;

REVOKE EXECUTE ON FUNCTION public.cut_product_stock(integer, numeric, jsonb, text, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.cut_product_stock(integer, numeric, jsonb, text, text) TO django;

-- DOWN
-- DROP FUNCTION public.cut_product_stock(integer, numeric, jsonb, text, text);
