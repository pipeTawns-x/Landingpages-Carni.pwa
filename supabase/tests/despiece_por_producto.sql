-- despiece_por_producto (migration 20261128000008_despiece_por_producto.sql).
--
-- Panel item 3 (Engram carni-mvp/prompt-tui-ronda-2): "despiece con nota (3 pollos -> pechugas,
-- piernas y alitas)". cut_product_stock (django only) takes a quantity of one product and adds
-- quantities to others, with a mandatory note, in one transaction: products locked by ascending id,
-- one 'cut' movement for the source (negative) and one per output (positive, via_product_id = the
-- source), so the ledger keeps adding up (rule 4). Pieces are whole (rule 5). Products 9881+.

BEGIN;
SELECT * FROM no_plan();

CREATE FUNCTION t.mk_stocked(p_id int, p_name text, p_unit text, p_stock numeric) RETURNS int LANGUAGE plpgsql AS $$
BEGIN
    PERFORM t.mk_product(p_id, p_name, 100,
                         CASE WHEN p_unit = 'piece' THEN 'piece' ELSE 'kg' END,
                         CASE WHEN p_unit = 'piece' THEN ARRAY['pieces'] ELSE ARRAY['money','weight'] END,
                         0, true, p_unit);
    IF p_stock > 0 THEN
        PERFORM public.change_product_stock(p_id, 'add', p_stock, 'opening stock', 'test');
    END IF;
    RETURN p_id;
END $$;
SELECT t.mk_stocked(9881, 'Pollo entero C', 'piece', 5);
SELECT t.mk_stocked(9882, 'Pechuga C', 'kg', 0);
SELECT t.mk_stocked(9883, 'Pierna C', 'kg', 1);
SELECT t.mk_stocked(9884, 'Alitas C', 'piece', 0);

CREATE FUNCTION t.cut(p_src int, p_qty text, p_out text, p_note text DEFAULT 'despiece del día',
                      p_who text DEFAULT 'carnicero') RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(format('SELECT public.cut_product_stock(%s, %L::numeric, %L::jsonb, %L, %L)', p_src, p_qty, p_out, p_note, p_who));
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.stock(p_id int) RETURNS numeric LANGUAGE sql STABLE AS $$
    SELECT stock FROM public.products WHERE id = p_id
$$;
CREATE FUNCTION t.fp() RETURNS text LANGUAGE sql STABLE AS $$
    SELECT (SELECT string_agg(id || ':' || stock, ',' ORDER BY id) FROM public.products WHERE id BETWEEN 9881 AND 9884)
           || '|' || (SELECT count(*) FROM public.stock_movements WHERE product_id BETWEEN 9881 AND 9884)
$$;

-- ---------------------------------------------------------------- privileges
SELECT ok(t.can_exec('django', 'cut_product_stock(integer, numeric, jsonb, text, text)'), 'django can cut');
SELECT ok(NOT t.can_exec('anon', 'cut_product_stock(integer, numeric, jsonb, text, text)')
          AND NOT t.can_exec('authenticated', 'cut_product_stock(integer, numeric, jsonb, text, text)'), 'anon and customers cannot');
SELECT ok((SELECT prosecdef AND proconfig @> ARRAY['search_path=""'] FROM pg_proc WHERE proname = 'cut_product_stock'),
          'SECURITY DEFINER with an empty search_path');

-- ---------------------------------------------------------------- 3 pollos -> pechugas, piernas y alitas
CREATE TEMP TABLE r (v jsonb);
GRANT ALL ON r TO django;
SELECT t.as_django();
INSERT INTO r SELECT public.cut_product_stock(
    9881, 3, '[{"product_id": 9882, "qty": "2.4"}, {"product_id": 9883, "qty": "1.8"}, {"product_id": 9884, "qty": "6"}]',
    '3 pollos para pechuga, pierna y alita', 'carnicero');
SELECT t.reset();
SELECT is((SELECT v ->> 'source_stock' FROM r), '2.000', 'the source keeps 5 - 3 = 2 chickens');
SELECT is((SELECT v -> 'outputs' FROM r),
          '[{"stock": "2.400", "product_id": 9882}, {"stock": "2.800", "product_id": 9883}, {"stock": "6.000", "product_id": 9884}]'::jsonb,
          'each output reports its new stock (pierna had 1 kg: 1 + 1.8)');
SELECT is(t.stock(9881) || '|' || t.stock(9882) || '|' || t.stock(9883) || '|' || t.stock(9884),
          '2.000|2.400|2.800|6.000', 'the products hold the new stock');
SELECT is((SELECT string_agg(product_id || ':' || delta || ':' || reason || ':' || coalesce(via_product_id::text, '-')
                             || ':' || staff_ref || ':' || note, ',' ORDER BY product_id)
             FROM public.stock_movements WHERE reason = 'cut' AND product_id BETWEEN 9881 AND 9884),
          '9881:-3.000:cut:-:carnicero:3 pollos para pechuga, pierna y alita,'
          || '9882:2.400:cut:9881:carnicero:3 pollos para pechuga, pierna y alita,'
          || '9883:1.800:cut:9881:carnicero:3 pollos para pechuga, pierna y alita,'
          || '9884:6.000:cut:9881:carnicero:3 pollos para pechuga, pierna y alita',
          'one cut movement per product, with the note; outputs name the source');
SELECT is((SELECT count(*) FROM public.panel_stock_ledger_gaps WHERE product_id BETWEEN 9881 AND 9884), 0::bigint,
          'the ledger of the four products still adds up');
SELECT ok((SELECT track_stock FROM public.products WHERE id = 9882), 'an output starts tracking its stock');

-- ---------------------------------------------------------------- refusals (nothing changes)
CREATE TEMP TABLE before_fp AS SELECT t.fp() AS v;
SELECT is(t.cut(9881, '3', '[{"product_id": 9882, "qty": "1"}]'), 'insufficient_stock', 'cutting 3 chickens of 2 is refused');
SELECT is(t.cut(9881, '1.5', '[{"product_id": 9882, "qty": "1"}]'), 'invalid_amount', '1.5 chickens are refused: pieces are whole');
SELECT is(t.cut(9881, '1', '[{"product_id": 9884, "qty": "2.5"}]'), 'invalid_amount', '2.5 alitas are refused: pieces are whole');
SELECT is(t.cut(9881, '0', '[{"product_id": 9882, "qty": "1"}]'), 'invalid_amount', 'a cut of zero is refused');
SELECT is(t.cut(9881, '1', '[{"product_id": 9882, "qty": "0"}]'), 'invalid_amount', 'an output of zero is refused');
SELECT is(t.cut(9881, '1', '[]'), 'invalid_amount', 'a cut needs at least one output');
SELECT is(t.cut(9881, '1', '[{"product_id": 9882, "qty": "1"}, {"product_id": 9882, "qty": "1"}]'), 'invalid_amount',
          'the same output twice is refused');
SELECT is(t.cut(9881, '1', '[{"product_id": 9881, "qty": "1"}]'), 'same_product', 'a product cannot be its own output');
SELECT is(t.cut(9881, '1', '[{"product_id": 999999, "qty": "1"}]'), 'product_not_found', 'an unknown output is refused');
SELECT is(t.cut(999999, '1', '[{"product_id": 9882, "qty": "1"}]'), 'product_not_found', 'an unknown source is refused');
SELECT is(t.cut(9881, '1', '[{"product_id": 9882, "qty": "1"}]', '   '), 'reason_required', 'the note is required');
SELECT is(t.cut(9881, '1', '[{"product_id": 9882, "qty": "1"}]', 'nota', ''), 'invalid_staff_ref', 'who cut it is required');
SELECT is(t.cut(9881, '1', '[{"product_id": 9882, "qty": "uno"}]'), 'invalid_amount', 'a quantity that is not a number is refused');
SELECT is(t.fp(), (SELECT v FROM before_fp), 'every refused cut changed no stock and wrote no movement');

SELECT * FROM finish();
ROLLBACK;
