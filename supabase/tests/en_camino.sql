-- en_camino (migration 20261129000002_en_camino.sql): the status `out_for_delivery` ("En camino")
-- and the last step split by delivery type (E9 of odd/tasks/rediseno-moderno.md).
--
-- Eduardo, via the lead: home-delivery orders go Listo para envio -> En camino -> Entregado;
-- pickup orders go Listo para recoger -> Entregado, and a pickup order can NEVER go En camino.
--
-- WRITTEN, NOT RUN. Docker is paused and nobody has applied the migration, so no assertion below
-- has been observed passing or failing. Eduardo runs it on the work database only
-- (comercio_v1_test, see correr.sh), never on the shared or the remote project.
--
-- Covers: the three CHECKs accept the new status and still refuse a made-up one; one test per
-- allowed move of each delivery type; every refused move into or out of the new status, with the
-- status, the status log, the stock and ready_at untouched; the whole walk with its log rows and
-- its stock; a cancel from out_for_delivery returning the stock; the admin wrapper
-- update_order_status; the delivery-code door at every door state of each type (issue and redeem);
-- who may execute what and that the functions kept SECURITY DEFINER with an empty search_path; the
-- paid-status lists of panel_kpis and panel_purchase_performance (by their definition: the
-- fixtures to run their sums are in comercio_v1_panel.sql).
--
-- The full 7 x 7 matrix of each type is in comercio_v1_pedidos.sql (it reads
-- cotizacion-casos.json, transiciones.permitidas and .permitidas_domicilio).
-- The older files that go through `ready` (pedido_listo, pagos_y_entrega, pedido_nace_pagado,
-- lote_al_confirmar, inventario_por_fuente) only build pickup orders, so the old map still holds
-- for them and they needed no change.
--
-- Needs the helpers of ayudas.sql and every migration up to this one. Products (ids 9000+): 9581
-- bistec, 200/kg, 10 kg in stock.

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_user('00000000-0000-0000-0000-0000000000d1', 'Duena E9', true);
SELECT t.mk_product(9581, 'Bistec En Camino', 200, 'kg', ARRAY['money', 'weight'], 10, true);

CREATE TEMP TABLE o (k text PRIMARY KEY, id uuid NOT NULL);

-- An order of one kilo built as the superuser, in the given status and delivery type.
CREATE FUNCTION t.mk(p_k text, p_status text, p_type text) RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE
    v uuid := gen_random_uuid();
BEGIN
    INSERT INTO public.orders (id, total, delivery_type, status, channel, customer_name)
    VALUES (v, 200, p_type, p_status, 'mostrador', 'E9 ' || p_k);
    INSERT INTO public.order_items (order_id, product_id, quantity_kg, unit_price, subtotal, sale_mode)
    VALUES (v, 9581, 1, 200, 200, 'weight');
    INSERT INTO o VALUES (p_k, v);
    RETURN v;
END $$;
CREATE FUNCTION t.id(p_k text) RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT id FROM o WHERE k = p_k $$;
CREATE FUNCTION t.status(p_k text) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT s.status FROM public.orders s WHERE s.id = t.id(p_k)
$$;
-- Moves an order as django: '' or the error code.
-- The order id is read from the temp table before switching role: django has no grant on it.
CREATE FUNCTION t.mv(p_k text, p_to text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
    v_id uuid := t.id(p_k);
BEGIN
    PERFORM t.as_django();
    v := t.code(format('SELECT public.set_order_status(%L, %L, %L)', v_id, p_to, 'repartidor'));
    PERFORM t.reset();
    RETURN v;
END $$;
-- What a refused move must leave alone.
CREATE FUNCTION t.fp(p_k text) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT concat_ws('|',
        (SELECT status FROM public.orders WHERE id = t.id(p_k)),
        (SELECT ready_at FROM public.orders WHERE id = t.id(p_k)),
        (SELECT count(*) FROM public.order_status_log),
        (SELECT count(*) FROM public.stock_movements),
        (SELECT stock FROM public.products WHERE id = 9581))
$$;
CREATE FUNCTION t.dj(p_sql text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(p_sql);
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.djv(p_sql text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    EXECUTE p_sql INTO v;
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.redeem(p_k text, p_code text) RETURNS text LANGUAGE sql AS $$
    SELECT t.djv(format('SELECT public.redeem_delivery_code(%L, %L, %L, %L)::text', t.id(p_k), sha256(convert_to(p_code, 'UTF8')), 'repartidor', 'counter'))
$$;
CREATE FUNCTION t.issue(p_k text, p_code text) RETURNS text LANGUAGE sql AS $$
    SELECT t.dj(format('SELECT public.issue_delivery_code(%L, %L, %L, now() + interval %L)', t.id(p_k), sha256(convert_to(p_code, 'UTF8')),
                       '\x00112233445566778899aabbccddeeff'::bytea, '1 day'))
$$;

-- ================================================================ the three CHECKs
SELECT ok((SELECT pg_get_constraintdef(c.oid) LIKE '%out_for_delivery%' FROM pg_constraint c WHERE c.conname = 'orders_status_check' AND c.conrelid = 'public.orders'::regclass),
          'orders.status accepts out_for_delivery');
SELECT ok((SELECT pg_get_constraintdef(c.oid) LIKE '%out_for_delivery%' FROM pg_constraint c WHERE c.conname = 'order_status_log_from_status_check' AND c.conrelid = 'public.order_status_log'::regclass),
          'order_status_log.from_status accepts out_for_delivery');
SELECT ok((SELECT pg_get_constraintdef(c.oid) LIKE '%out_for_delivery%' FROM pg_constraint c WHERE c.conname = 'order_status_log_to_status_check' AND c.conrelid = 'public.order_status_log'::regclass),
          'order_status_log.to_status accepts out_for_delivery');
SELECT t.mk('chk', 'ready', 'delivery');
SELECT is(t.code(format($$UPDATE public.orders SET status = 'out_for_delivery' WHERE id = %L$$, t.id('chk'))), '', 'an order can be stored as out_for_delivery');
SELECT is(t.code(format($$UPDATE public.orders SET status = 'on_the_way' WHERE id = %L$$, t.id('chk'))), '23514', 'a made-up status is still refused');
SELECT is(t.code(format($$INSERT INTO public.order_status_log (order_id, from_status, to_status) VALUES (%L, 'ready', 'out_for_delivery')$$, t.id('chk'))), '',
          'the log stores a move into out_for_delivery');
SELECT is(t.code(format($$INSERT INTO public.order_status_log (order_id, from_status, to_status) VALUES (%L, 'out_for_delivery', 'delivered')$$, t.id('chk'))), '',
          'and a move out of it');
SELECT is(t.code(format($$INSERT INTO public.order_status_log (order_id, from_status, to_status) VALUES (%L, 'ready', 'on_the_way')$$, t.id('chk'))), '23514',
          'the log still refuses a made-up status');

-- ================================================================ delivery: every allowed move
SELECT t.mk('d1', 'ready', 'delivery');
SELECT is(t.mv('d1', 'out_for_delivery'), '', 'delivery: ready -> out_for_delivery is allowed');
SELECT is(t.status('d1'), 'out_for_delivery', 'and the order says so');
SELECT is((SELECT l.from_status || '>' || l.to_status || '@' || l.actor FROM public.order_status_log l WHERE l.order_id = t.id('d1')),
          'ready>out_for_delivery@repartidor', 'the move wrote its log row with the actor');
SELECT is(t.mv('d1', 'delivered'), '', 'delivery: out_for_delivery -> delivered is allowed');
SELECT is(t.status('d1'), 'delivered', 'and the order is delivered');
SELECT t.mk('d2', 'out_for_delivery', 'delivery');
SELECT is(t.mv('d2', 'cancelled'), '', 'delivery: out_for_delivery -> cancelled is allowed');
SELECT is(t.status('d2'), 'cancelled', 'and the order is cancelled');
SELECT t.mk('d3', 'ready', 'delivery');
SELECT is(t.mv('d3', 'cancelled'), '', 'delivery: ready -> cancelled is allowed');

-- ================================================================ delivery: ready -> delivered is not a move any more
SELECT t.mk('d4', 'ready', 'delivery');
SELECT t.fp('d4') AS fp_d4 \gset
SELECT is(t.mv('d4', 'delivered'), 'invalid_transition', 'delivery: ready -> delivered is refused, it must go on its way first');
SELECT is(t.fp('d4'), :'fp_d4', 'and nothing changed: not the status, the log, the stock, nor ready_at');

-- ================================================================ pickup
SELECT t.mk('p1', 'ready', 'pickup');
SELECT is(t.mv('p1', 'delivered'), '', 'pickup: ready -> delivered is allowed');
SELECT is(t.status('p1'), 'delivered', 'and the order is delivered');
SELECT t.mk('p2', 'ready', 'pickup');
SELECT is(t.mv('p2', 'cancelled'), '', 'pickup: ready -> cancelled is allowed');

SELECT t.mk('p3', 'ready', 'pickup');
SELECT t.fp('p3') AS fp_p3 \gset
SELECT is(t.mv('p3', 'out_for_delivery'), 'invalid_transition', 'pickup: ready -> out_for_delivery is refused');
SELECT is(t.status('p3'), 'ready', 'a pickup order is still ready');
SELECT is(t.fp('p3'), :'fp_p3', 'and nothing changed: not the status, the log, the stock, nor ready_at');
SELECT t.id('p3') AS id_p3 \gset
SELECT t.as_django();
SELECT is(t.msg(format($$SELECT public.set_order_status(%L, 'out_for_delivery', 'x')$$, :'id_p3')), 'invalid_transition: ready -> out_for_delivery',
          'the message names both statuses');
SELECT t.reset();
SELECT is((SELECT count(*) FROM public.order_status_log WHERE order_id = t.id('p3')), 0::bigint, 'no log row for a refused move');

-- A pickup order can reach `out_for_delivery` from no status at all.
SELECT t.mk('pp_pending', 'pending', 'pickup'), t.mk('pp_confirmed', 'confirmed', 'pickup'), t.mk('pp_preparing', 'preparing', 'pickup'),
       t.mk('pp_delivered', 'delivered', 'pickup'), t.mk('pp_cancelled', 'cancelled', 'pickup');
SELECT is(t.mv('pp_' || s, 'out_for_delivery'), 'invalid_transition', 'pickup: ' || s || ' -> out_for_delivery is refused')
FROM unnest(ARRAY['pending', 'confirmed', 'preparing', 'delivered', 'cancelled']) AS s;

-- ================================================================ the new status is reachable only from `ready`, only for delivery
SELECT t.mk('dd_pending', 'pending', 'delivery'), t.mk('dd_confirmed', 'confirmed', 'delivery'), t.mk('dd_preparing', 'preparing', 'delivery'),
       t.mk('dd_delivered', 'delivered', 'delivery'), t.mk('dd_cancelled', 'cancelled', 'delivery'), t.mk('dd_oof', 'out_for_delivery', 'delivery');
SELECT is(t.mv('dd_' || s, 'out_for_delivery'), 'invalid_transition', 'delivery: ' || s || ' -> out_for_delivery is refused')
FROM unnest(ARRAY['pending', 'confirmed', 'preparing', 'delivered', 'cancelled', 'oof']) AS s;

-- ================================================================ and it leads only to delivered or cancelled
SELECT t.mk('o_back', 'out_for_delivery', 'delivery');
SELECT t.fp('o_back') AS fp_back \gset
SELECT is(t.mv('o_back', s), 'invalid_transition', 'delivery: out_for_delivery -> ' || s || ' is refused')
FROM unnest(ARRAY['pending', 'confirmed', 'preparing', 'ready']) AS s;
SELECT is(t.fp('o_back'), :'fp_back', 'the refused moves left the order untouched');

-- ================================================================ the whole walk: log and stock
SELECT t.mk('w1', 'pending', 'delivery');
SELECT t.mv('w1', 'confirmed') || t.mv('w1', 'preparing') || t.mv('w1', 'ready') AS walk_a \gset
SELECT is(:'walk_a'::text, '', 'pending -> confirmed -> preparing -> ready: no error');
SELECT is((SELECT stock FROM public.products WHERE id = 9581), 9.000::numeric, 'confirming took the kilo: 10 -> 9');
SELECT is((SELECT ready_at IS NOT NULL FROM public.orders WHERE id = t.id('w1')), true, 'ready_at was set when it became ready');
SELECT ready_at AS ready_at_w1 FROM public.orders WHERE id = t.id('w1') \gset
SELECT is(t.mv('w1', 'out_for_delivery') || t.mv('w1', 'delivered'), '', 'ready -> out_for_delivery -> delivered: no error');
SELECT is((SELECT ready_at FROM public.orders WHERE id = t.id('w1')), :'ready_at_w1'::timestamptz, 'going on its way and delivered did not touch ready_at');
SELECT is((SELECT array_agg(l.from_status || '>' || l.to_status ORDER BY l.id) FROM public.order_status_log l WHERE l.order_id = t.id('w1')),
          ARRAY['pending>confirmed', 'confirmed>preparing', 'preparing>ready', 'ready>out_for_delivery', 'out_for_delivery>delivered'],
          'five moves, five log rows, in order');
SELECT is((SELECT stock FROM public.products WHERE id = 9581), 9.000::numeric, 'the stock did not move again after the kilo was sold');

-- A cancel from "on its way" gives the kilo back, as a cancel from ready does.
SELECT t.mk('w2', 'pending', 'delivery');
SELECT t.mv('w2', 'confirmed') || t.mv('w2', 'preparing') || t.mv('w2', 'ready') || t.mv('w2', 'out_for_delivery') AS walk_b \gset
SELECT is(:'walk_b'::text, '', 'a second delivery order walks to out_for_delivery');
SELECT is((SELECT stock FROM public.products WHERE id = 9581), 8.000::numeric, 'and holds its kilo: 9 -> 8');
SELECT is(t.mv('w2', 'cancelled'), '', 'it is cancelled on its way');
SELECT is((SELECT stock FROM public.products WHERE id = 9581), 9.000::numeric, 'the kilo came back: 8 -> 9');
SELECT is((SELECT count(*) FROM public.stock_movements WHERE order_id = t.id('w2') AND reason = 'cancel' AND delta = 1.000), 1::bigint,
          'with one cancel movement of +1 kg');
SELECT is((SELECT l.from_status || '>' || l.to_status FROM public.order_status_log l WHERE l.order_id = t.id('w2') ORDER BY l.id DESC LIMIT 1),
          'out_for_delivery>cancelled', 'and its log row');

-- ================================================================ the admin wrapper
SELECT t.mk('u1', 'ready', 'delivery'), t.mk('u2', 'ready', 'pickup');
-- The ids are read before switching role: the admin user has no grant on the temp table.
SELECT t.id('u1') AS id_u1, t.id('u2') AS id_u2 \gset
SELECT t.as_user('00000000-0000-0000-0000-0000000000d1');
SELECT is(t.code(format($$SELECT public.update_order_status(%L, 'out_for_delivery')$$, :'id_u1')), '', 'an admin puts a delivery order on its way');
SELECT is(t.code(format($$SELECT public.update_order_status(%L, 'out_for_delivery')$$, :'id_u2')), 'invalid_transition',
          'but not a pickup order');
SELECT is(t.code(format($$SELECT public.update_order_status(%L, 'on_the_way')$$, :'id_u1')), 'Invalid status', 'the wrapper still refuses a made-up status');
SELECT t.reset();
SELECT is(t.status('u1') || '/' || t.status('u2'), 'out_for_delivery/ready', 'only the delivery order moved');

-- ================================================================ the delivery-code door
-- Pickup: the door opens in `ready`.
SELECT t.mk('c_pick', 'confirmed', 'pickup');
SELECT is(t.issue('c_pick', '111111'), '', 'a pickup order gets a code while confirmed');
SELECT is(t.redeem('c_pick', '111111'), '{"result": "not_ready"}', 'pickup: a confirmed order is not ready to hand over');
SELECT t.mv('c_pick', 'preparing');
SELECT is(t.redeem('c_pick', '111111'), '{"result": "not_ready"}', 'pickup: a preparing order is not ready to hand over');
SELECT t.mv('c_pick', 'ready');
SELECT is(t.redeem('c_pick', '000000'), '{"result": "wrong", "attempts_left": 4}', 'pickup: in ready a wrong code is counted');
SELECT is(t.redeem('c_pick', '111111'), '{"result": "ok"}', 'pickup: in ready the right code hands the order over');
SELECT is(t.status('c_pick'), 'delivered', 'and the order is delivered, with no stop on its way');
SELECT is(t.redeem('c_pick', '111111'), '{"result": "used"}', 'a code is used once');

-- Delivery: the door opens only while it is on its way.
SELECT t.mk('c_del', 'confirmed', 'delivery');
SELECT is(t.issue('c_del', '222222'), '', 'a delivery order gets a code while confirmed');
SELECT is(t.redeem('c_del', '222222'), '{"result": "not_ready"}', 'delivery: a confirmed order is not on its way');
SELECT t.mv('c_del', 'preparing') || t.mv('c_del', 'ready');
SELECT is(t.redeem('c_del', '222222'), '{"result": "not_ready"}', 'delivery: a ready order is not handed over yet: it must be on its way');
SELECT is((SELECT attempts FROM public.order_delivery_codes WHERE order_id = t.id('c_del')), 0::smallint,
          'and a door that is not open does not count an attempt');
SELECT is(t.status('c_del'), 'ready', 'the refused redeem changed no status');
SELECT t.mv('c_del', 'out_for_delivery');
SELECT is(t.issue('c_del', '222222'), '', 'a code can still be (re)issued while the order is on its way');
SELECT is(t.redeem('c_del', '000000'), '{"result": "wrong", "attempts_left": 4}', 'delivery: on its way a wrong code is counted');
SELECT is(t.redeem('c_del', '222222'), '{"result": "ok"}', 'delivery: on its way the right code hands the order over');
SELECT is(t.status('c_del'), 'delivered', 'and the order is delivered');
SELECT is((SELECT l.from_status || '>' || l.to_status || '@' || l.actor FROM public.order_status_log l WHERE l.order_id = t.id('c_del') ORDER BY l.id DESC LIMIT 1),
          'out_for_delivery>delivered@repartidor', 'the door logged out_for_delivery -> delivered with who delivered');

-- A code is issued only for an order that is paid and not finished.
SELECT t.mk('c_done', 'delivered', 'delivery'), t.mk('c_gone', 'cancelled', 'delivery'), t.mk('c_pend', 'pending', 'delivery');
SELECT is(t.issue('c_done', '333333'), 'order_not_payable', 'no code for a delivered order');
SELECT is(t.issue('c_gone', '333333'), 'order_not_payable', 'no code for a cancelled order');
SELECT is(t.issue('c_pend', '333333'), 'order_not_payable', 'no code for a pending order');

-- ================================================================ who may execute what, and how the functions are made
SELECT is((SELECT array_agg(s.f ORDER BY s.f) FROM (VALUES
              ('set_order_status(uuid, text, text)'), ('issue_delivery_code(uuid, bytea, bytea, timestamptz)'),
              ('redeem_delivery_code(uuid, bytea, text, text)')) s(f)
            WHERE t.can_exec('django', s.f) AND NOT t.can_exec('anon', s.f) AND NOT t.can_exec('authenticated', s.f)),
          ARRAY['issue_delivery_code(uuid, bytea, bytea, timestamptz)', 'redeem_delivery_code(uuid, bytea, text, text)', 'set_order_status(uuid, text, text)'],
          'set_order_status and both doors: django only, nobody else');
SELECT is(t.can_exec('authenticated', 'update_order_status(uuid, text)'), true, 'update_order_status keeps its grant (the admin check is inside it)');
SELECT is((SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE n.nspname = 'public'
              AND p.proname IN ('set_order_status', 'issue_delivery_code', 'redeem_delivery_code', 'update_order_status', 'panel_kpis')
              AND p.prosecdef AND p.proconfig @> ARRAY['search_path=""']),
          5::bigint, 'the five replaced functions are SECURITY DEFINER with search_path = ""');
SELECT is(t.privs('django', 'panel_purchase_performance'), 'SELECT', 'the view still has django SELECT');
SELECT is(t.privs('anon', 'panel_purchase_performance') || t.privs('authenticated', 'panel_purchase_performance'), '', 'and nobody else');
SELECT is(t.can_exec('django', 'panel_kpis()') AND NOT t.can_exec('anon', 'panel_kpis()') AND NOT t.can_exec('authenticated', 'panel_kpis()'), true,
          'panel_kpis is still for django only');

-- ================================================================ paid-status lists
SELECT ok(pg_get_functiondef('public.panel_kpis()'::regprocedure) LIKE '%''ready'', ''out_for_delivery'', ''delivered''%',
          'panel_kpis counts an order on its way in the margin');
SELECT ok(pg_get_viewdef('public.panel_purchase_performance'::regclass) LIKE '%out_for_delivery%',
          'panel_purchase_performance counts what was sold on orders on their way');
SELECT ok(pg_get_functiondef('public.panel_kpis()'::regprocedure) LIKE '%o.status IN (''confirmed'', ''preparing'')%',
          'pendientes is still confirmed + preparing: an order on its way is not left to prepare');

SELECT * FROM finish();
ROLLBACK;
