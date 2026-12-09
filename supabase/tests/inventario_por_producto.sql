-- inventario_por_producto (migration 20261126000001_inventario_por_producto.sql).
--
-- Rules: backend/inventory/stock.py (plan_change, plan_transfer), the same codes. Eduardo,
-- 2026-11-26: "cuánto tengo de tal producto, [...] cuánto voy a cambiar de este producto a otro".
-- Products (ids 9700+): 9701 arrachera (kg, 10 kg), 9702 bistec (kg, 1 kg), 9703 chorizo
-- (piece, 12 pieces), 9704 molida (kg, 0 kg). The lock order is proven with two sessions in
-- inventario_por_producto_bloqueo.sh.

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_product(9701, 'Arrachera P', 400, 'kg', ARRAY['money','weight'], 10, true);
SELECT t.mk_product(9702, 'Bistec P', 200, 'kg', ARRAY['money','weight'], 1, true);
SELECT t.mk_product(9703, 'Chorizo P', 30, 'piece', ARRAY['pieces'], 12, true, 'piece');
SELECT t.mk_product(9704, 'Molida P', 170, 'kg', ARRAY['money','weight'], 0, false);

CREATE FUNCTION t.stock(p_id int) RETURNS numeric LANGUAGE sql STABLE SECURITY DEFINER AS $$
    SELECT stock FROM public.products WHERE id = p_id
$$;
-- Run a door as django and return '' or the error code.
CREATE FUNCTION t.dj(p_sql text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(p_sql);
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.moves(p_id int, p_reason text) RETURNS bigint LANGUAGE sql STABLE AS $$
    SELECT count(*) FROM public.stock_movements WHERE product_id = p_id AND reason = p_reason
$$;

-- ---------------------------------------------------------------- privileges
SELECT ok(NOT t.can_exec('anon', 'change_product_stock(integer, text, numeric, text, text)'),
          'anon cannot change a stock');
SELECT ok(NOT t.can_exec('authenticated', 'change_product_stock(integer, text, numeric, text, text)'),
          'a signed-in customer cannot change a stock');
SELECT ok(NOT t.can_exec('anon', 'transfer_product_stock(integer, integer, numeric, numeric, text, text)'),
          'anon cannot transfer stock');
SELECT ok(NOT t.can_exec('authenticated', 'transfer_product_stock(integer, integer, numeric, numeric, text, text)'),
          'a signed-in customer cannot transfer stock');
SELECT ok(t.can_exec('django', 'change_product_stock(integer, text, numeric, text, text)'),
          'django can change a stock');
SELECT ok(t.can_exec('django', 'transfer_product_stock(integer, integer, numeric, numeric, text, text)'),
          'django can transfer stock');
SELECT is((SELECT count(*) FROM pg_proc p
            WHERE p.proname IN ('change_product_stock', 'transfer_product_stock')
              AND p.prosecdef AND p.proconfig @> ARRAY['search_path=""']), 2::bigint,
          'both doors are SECURITY DEFINER with an empty search_path');
SELECT is(t.code($$SET LOCAL ROLE anon; SELECT public.change_product_stock(9701, 'add', 1, 'x', 'y')$$),
          '42501', 'anon calling change_product_stock is refused with 42501');
RESET ROLE;

-- ---------------------------------------------------------------- change_product_stock
SELECT is(t.dj($$SELECT public.change_product_stock(9701, 'add', 2.5, 'llegó proveedor', 'Carlos')$$), '',
          'add 2.5 kg is accepted');
SELECT is(t.stock(9701), 12.500::numeric, 'add: 10 + 2.5 = 12.5 kg');
SELECT is((SELECT delta FROM public.stock_movements WHERE product_id = 9701 AND reason = 'adjustment'
            ORDER BY id DESC LIMIT 1), 2.500::numeric, 'add writes one adjustment of +2.5');
SELECT is(t.dj($$SELECT public.change_product_stock(9701, 'remove', 0.5, 'merma', 'Carlos')$$), '',
          'remove 0.5 kg is accepted');
SELECT is(t.stock(9701), 12.000::numeric, 'remove: 12.5 - 0.5 = 12 kg');
SELECT is(t.dj($$SELECT public.change_product_stock(9701, 'set', 8, 'conteo', 'Carlos')$$), '',
          'set 8 kg is accepted');
SELECT is(t.stock(9701), 8.000::numeric, 'set: the stock becomes 8 kg');
SELECT is(t.moves(9701, 'adjustment'), 3::bigint, 'three adjustments, one per change');
SELECT is(t.dj($$SELECT public.change_product_stock(9701, 'set', 8, 'conteo igual', 'Carlos')$$), '',
          'a count equal to the stock is accepted');
SELECT is(t.moves(9701, 'adjustment'), 3::bigint, 'an equal count writes no movement');
SELECT is(t.dj($$SELECT public.change_product_stock(9704, 'add', 1, 'alta', 'Carlos')$$), '',
          'add to an untracked product is accepted');
SELECT ok((SELECT track_stock FROM public.products WHERE id = 9704), 'a changed product becomes tracked');

SELECT is(t.dj($$SELECT public.change_product_stock(9702, 'remove', 1.001, 'x', 'Carlos')$$),
          'insufficient_stock', 'remove more than the stock raises insufficient_stock');
SELECT is(t.stock(9702), 1.000::numeric, 'a refused remove changes nothing');
SELECT is(t.dj($$SELECT public.change_product_stock(9702, 'grow', 1, 'x', 'Carlos')$$),
          'invalid_amount', 'an unknown mode is invalid_amount');
SELECT is(t.dj($$SELECT public.change_product_stock(9702, 'add', 0, 'x', 'Carlos')$$),
          'invalid_amount', 'add zero is invalid_amount');
SELECT is(t.dj($$SELECT public.change_product_stock(9702, 'set', -1, 'x', 'Carlos')$$),
          'invalid_amount', 'a negative quantity is invalid_amount');
SELECT is(t.dj($$SELECT public.change_product_stock(9702, 'add', 'NaN', 'x', 'Carlos')$$),
          'invalid_amount', 'NaN is invalid_amount');
SELECT is(t.dj($$SELECT public.change_product_stock(9702, 'set', 1000001, 'x', 'Carlos')$$),
          'invalid_amount', 'above the ceiling is invalid_amount');
SELECT is(t.dj($$SELECT public.change_product_stock(9703, 'add', 1.5, 'x', 'Carlos')$$),
          'invalid_amount', 'half a piece is invalid_amount');
SELECT is(t.dj($$SELECT public.change_product_stock(9702, 'add', 1, '   ', 'Carlos')$$),
          'reason_required', 'a blank reason is reason_required');
SELECT is(t.dj(format('SELECT public.change_product_stock(9702, %L, 1, %L, %L)', 'add', repeat('r', 201), 'Carlos')),
          'reason_required', 'a reason over 200 characters is reason_required');
SELECT is(t.dj($$SELECT public.change_product_stock(9702, 'add', 1, 'x', NULL)$$),
          'invalid_staff_ref', 'no staff is invalid_staff_ref');
SELECT is(t.dj($$SELECT public.change_product_stock(424242, 'add', 1, 'x', 'Carlos')$$),
          'product_not_found', 'an unknown product is product_not_found');

-- ---------------------------------------------------------------- transfer_product_stock
SELECT is(t.dj($$SELECT public.transfer_product_stock(9701, 9702, 3, NULL, 'paso a bistec', 'Carlos')$$), '',
          'transfer 3 kg between two kg products is accepted');
SELECT is(t.stock(9701), 5.000::numeric, 'the source loses 3 kg');
SELECT is(t.stock(9702), 4.000::numeric, 'the target gains 3 kg');
SELECT is((SELECT array_agg(delta::text || '>' || via_product_id ORDER BY product_id)
             FROM public.stock_movements WHERE reason = 'transfer' AND product_id IN (9701, 9702)),
          ARRAY['-3.000>9702', '3.000>9701'], 'two paired transfer rows, each naming the other product');
SELECT is(t.dj($$SELECT public.transfer_product_stock(9701, 9702, 1, 2, 'x', 'Carlos')$$),
          'invalid_amount', 'the same unit moves the same quantity');
SELECT is(t.dj($$SELECT public.transfer_product_stock(9701, 9703, 1, NULL, 'x', 'Carlos')$$),
          'unit_mismatch', 'kg to pieces without to_qty is unit_mismatch');
SELECT is(t.dj($$SELECT public.transfer_product_stock(9701, 9703, 1, 4, 'a chorizo', 'Carlos')$$), '',
          'kg to pieces with to_qty is accepted');
SELECT is(t.stock(9703), 16.000::numeric, 'the piece product receives to_qty pieces');
SELECT is(t.stock(9701), 4.000::numeric, 'the kg product gives 1 kg');
SELECT is(t.dj($$SELECT public.transfer_product_stock(9701, 9703, 1, 2.5, 'x', 'Carlos')$$),
          'invalid_amount', 'half a piece arriving is invalid_amount');
SELECT is(t.dj($$SELECT public.transfer_product_stock(9701, 9702, 4.001, NULL, 'x', 'Carlos')$$),
          'insufficient_stock', 'moving more than the source has is insufficient_stock');
SELECT is(t.stock(9701), 4.000::numeric, 'a refused transfer changes nothing');
SELECT is(t.dj($$SELECT public.transfer_product_stock(9701, 9701, 1, NULL, 'x', 'Carlos')$$),
          'same_product', 'a transfer to itself is same_product');
SELECT is(t.dj($$SELECT public.transfer_product_stock(9701, 9702, 0, NULL, 'x', 'Carlos')$$),
          'invalid_amount', 'a transfer of zero is invalid_amount');
SELECT is(t.dj($$SELECT public.transfer_product_stock(9701, 9702, 1, NULL, '', 'Carlos')$$),
          'reason_required', 'a transfer without a reason is reason_required');
SELECT is(t.dj($$SELECT public.transfer_product_stock(9701, 424242, 1, NULL, 'x', 'Carlos')$$),
          'product_not_found', 'an unknown target is product_not_found');

-- ---------------------------------------------------------------- reason CHECK
SELECT is(t.code($$INSERT INTO public.stock_movements (product_id, delta, reason) VALUES (9701, 1, 'gift')$$),
          '23514', 'an unknown reason is refused by the CHECK');
SELECT is(t.code($$INSERT INTO public.stock_movements (product_id, delta, reason, note, staff_ref)
                   VALUES (9701, 1, 'transfer', 'x', 'y')$$),
          '23514', 'a transfer row without the other product is refused');
SELECT is(t.code($$INSERT INTO public.stock_movements (product_id, delta, reason, staff_ref, via_product_id)
                   VALUES (9701, 1, 'transfer', 'y', 9702)$$),
          '23514', 'a transfer row without a note is refused');
SELECT is(t.code($$INSERT INTO public.stock_movements (product_id, delta, reason, note, staff_ref, via_product_id)
                   VALUES (9701, 1, 'transfer', 'x', 'y', 9701)$$),
          '23514', 'a transfer row pointing to itself is refused');

-- ---------------------------------------------------------------- the lock order, statically
SELECT matches((SELECT prosrc FROM pg_proc WHERE proname = 'transfer_product_stock'),
               'WHERE p\.id IN \(p_from_id, p_to_id\) ORDER BY p\.id FOR UPDATE',
               'transfer locks both products by ascending id before reading them');

SELECT * FROM finish();
ROLLBACK;
