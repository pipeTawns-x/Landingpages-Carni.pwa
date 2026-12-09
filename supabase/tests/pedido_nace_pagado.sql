-- pedido_nace_pagado (migration 20261128000001_pedido_nace_pagado.sql).
--
-- Eduardo's rules (Engram carni-mvp/prompt-tui-ronda-2):
--   1. "no se levanta ningún pedido, no se levanta absolutamente nada, ni se aparta nada si no se
--      paga": before the payment only a checkout attempt exists, invisible to the panel. The order
--      is born on the paid webhook and then takes the stock with a row lock.
--   2. "Nunca se niega la venta por stock": the second buyer of the last kilo still gets an order,
--      flagged second batch ("segundo lote").
--   4. products.stock = sum of stock_movements per product; receiving 4 on 3 gives 7.
--   5/7. Pieces are integers; money is numeric.
-- Products (ids 9850+): 9851 arrachera (kg, tracked), 9852 chorizo (piece, tracked),
-- 9853 last kilo (kg, tracked, 1 kg), 9854 costilla (kg, tracked, 3 kg), 9855 pierna (source),
-- 9856 bistec de pierna (kg, source 9855, no own stock), 9857 inactive.

BEGIN;
SELECT * FROM no_plan();

-- Fixtures with an opening ledger: every unit of stock enters through change_product_stock.
CREATE FUNCTION t.mk_stocked(p_id int, p_name text, p_price numeric, p_unit text, p_modes text[], p_stock numeric)
RETURNS int LANGUAGE plpgsql AS $$
BEGIN
    PERFORM t.mk_product(p_id, p_name, p_price, p_unit, p_modes, 0, true, p_unit);
    IF p_stock > 0 THEN
        PERFORM public.change_product_stock(p_id, 'add', p_stock, 'opening stock', 'test');
    END IF;
    RETURN p_id;
END $$;
SELECT t.mk_stocked(9851, 'Arrachera P', 400, 'kg', ARRAY['money','weight'], 10);
SELECT t.mk_stocked(9852, 'Chorizo P', 30, 'piece', ARRAY['pieces'], 3);
SELECT t.mk_stocked(9853, 'Ultimo kilo P', 200, 'kg', ARRAY['money','weight'], 1);
SELECT t.mk_stocked(9854, 'Costilla P', 150, 'kg', ARRAY['money','weight'], 3);
SELECT t.mk_stocked(9855, 'Pierna P', 150, 'kg', ARRAY['money','weight'], 2);
SELECT t.mk_product(9856, 'Bistec de pierna P', 190);
UPDATE public.products SET source_product_id = 9855 WHERE id = 9856;
SELECT t.mk_product(9857, 'Inactivo P', 100);
UPDATE public.products SET is_active = false WHERE id = 9857;

CREATE FUNCTION t.stock(p_id int) RETURNS numeric LANGUAGE sql STABLE AS $$
    SELECT stock FROM public.products WHERE id = p_id
$$;
-- One closed line, as Django sends it.
CREATE FUNCTION t.kg_line(p_id int, p_kg text, p_price text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
    SELECT jsonb_build_array(jsonb_build_object(
        'product_id', p_id, 'sale_mode', 'weight', 'quantity_kg', p_kg, 'unit_price', p_price,
        'line_total_mxn', (p_kg::numeric * p_price::numeric)::numeric(12,2)::text))::text
$$;
-- open_checkout_attempt as django: '' or the error code.
CREATE FUNCTION t.co(p_lines text, p_phone text DEFAULT '444 100 0000', p_cur text DEFAULT 'MXN',
                     p_fx text DEFAULT NULL, p_ship text DEFAULT '0', p_channel text DEFAULT 'web',
                     p_name text DEFAULT 'Cliente P')
RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(format(
        'SELECT public.open_checkout_attempt(%L::jsonb, %L::numeric, %L, %L::numeric, %L, %L, NULL, %L, NULL, NULL, %L, %L)',
        p_lines, p_ship, p_cur, p_fx, p_name, p_phone, 'pickup', p_channel, 'stripe'));
    PERFORM t.reset();
    RETURN v;
END $$;
-- The same call, returning its jsonb.
CREATE FUNCTION t.attempt(p_lines text, p_phone text DEFAULT '444 100 0000', p_cur text DEFAULT 'MXN',
                          p_fx text DEFAULT NULL)
RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE
    v jsonb;
BEGIN
    PERFORM t.as_django();
    EXECUTE format(
        'SELECT public.open_checkout_attempt(%L::jsonb, %L::numeric, %L, %L::numeric, %L, %L, NULL, %L, NULL, NULL, %L, %L)',
        p_lines, '0', p_cur, p_fx, 'Cliente P', p_phone, 'pickup', 'web', 'stripe') INTO v;
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.attach(p_attempt uuid, p_session text, p_at timestamptz DEFAULT now() + interval '30 minutes')
RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(format('SELECT public.attach_checkout_attempt_session(%L::uuid, %L, %L::timestamptz)', p_attempt, p_session, p_at));
    PERFORM t.reset();
    RETURN v;
END $$;
-- The signed checkout.session.completed webhook, as Django passes it.
CREATE FUNCTION t.pay(p_event text, p_session text, p_attempt uuid, p_amount bigint, p_cur text DEFAULT 'mxn')
RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE
    v jsonb;
BEGIN
    PERFORM t.as_django();
    EXECUTE format('SELECT public.complete_checkout_attempt(%L, %L, %L::uuid, %s, %L, %L)',
                   p_event, p_session, p_attempt, p_amount, p_cur, 'pi_' || p_session) INTO v;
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

CREATE TEMP TABLE k (name text PRIMARY KEY, v jsonb);
CREATE FUNCTION t.id(p_name text) RETURNS uuid LANGUAGE sql STABLE AS $$
    SELECT (v ->> 'attempt_id')::uuid FROM k WHERE name = p_name
$$;
CREATE FUNCTION t.minor(p_name text) RETURNS bigint LANGUAGE sql STABLE AS $$
    SELECT (v ->> 'amount_minor')::bigint FROM k WHERE name = p_name
$$;

-- ---------------------------------------------------------------- shape, RLS and privileges
SELECT is((SELECT count(*) FROM pg_class c
            WHERE c.relnamespace = 'public'::regnamespace AND c.relrowsecurity
              AND c.relname IN ('checkout_attempts', 'order_shortfalls')), 2::bigint,
          'RLS is enabled on checkout_attempts and order_shortfalls');
SELECT is(t.privs('anon', 'checkout_attempts') || t.privs('authenticated', 'checkout_attempts')
          || t.privs('anon', 'order_shortfalls') || t.privs('authenticated', 'order_shortfalls'), '',
          'anon and customers hold no privilege on attempts or shortfalls');
SELECT is(t.privs('django', 'checkout_attempts'), '',
          'django holds no privilege on checkout_attempts: an attempt never reaches the panel');
SELECT is(t.privs('django', 'order_shortfalls'), 'SELECT', 'django only reads order_shortfalls');
SELECT is(t.col('orders', 'second_batch'), 'boolean|NOT NULL|false', 'orders.second_batch is a boolean, false by default');
SELECT is(t.col('checkout_attempts', 'total_mxn'), 'numeric(12,2)|NOT NULL|', 'money in an attempt is numeric(12,2)');
SELECT is(t.col('checkout_attempts', 'amount_minor'), 'bigint|NOT NULL|', 'the charge is integer minor units');

SELECT is((SELECT count(*) FROM pg_proc p WHERE p.pronamespace = 'public'::regnamespace
              AND p.proname IN ('create_order_checkout', 'reserve_order_stock', 'open_order_payment',
                                'attach_checkout_session', 'confirm_order_payment', 'expire_order_payment',
                                'abandon_order_payment', 'note_payment_attempt', '_reserved_by_others')), 0::bigint,
          'the pending-order doors, the stock hold and the unpaid sweep are gone');
SELECT is(to_regclass('public.stock_reservations')::text, NULL, 'stock_reservations is gone: nothing is held before payment');
SELECT is((SELECT count(*) FROM pg_indexes WHERE schemaname = 'public'
              AND indexname IN ('idx_order_payments_open_expiry', 'idx_order_payments_sweep')), 0::bigint,
          'the sweep indexes are gone');

SELECT is((SELECT count(*) FROM pg_proc p WHERE p.pronamespace = 'public'::regnamespace
              AND p.proname IN ('open_checkout_attempt', 'attach_checkout_attempt_session', 'complete_checkout_attempt',
                                'expire_checkout_attempt', 'checkout_attempt_result', 'abandon_checkout_attempt')
              AND p.prosecdef AND p.proconfig @> ARRAY['search_path=""']), 6::bigint,
          'the six attempt doors are SECURITY DEFINER with an empty search_path');
SELECT is((SELECT count(*) FROM unnest(ARRAY[
              'open_checkout_attempt(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text)',
              'attach_checkout_attempt_session(uuid, text, timestamptz)',
              'complete_checkout_attempt(text, text, uuid, bigint, text, text)',
              'expire_checkout_attempt(text, text)', 'checkout_attempt_result(uuid)', 'abandon_checkout_attempt(uuid)',
              '_order_stock_split(uuid)', '_take_order_stock(uuid, text)', '_freeze_order_costs(uuid)']) s
            WHERE t.can_exec('anon', s) OR t.can_exec('authenticated', s)), 0::bigint,
          'anon and customers can execute none of them');
SELECT is((SELECT count(*) FROM unnest(ARRAY[
              'open_checkout_attempt(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text)',
              'attach_checkout_attempt_session(uuid, text, timestamptz)',
              'complete_checkout_attempt(text, text, uuid, bigint, text, text)',
              'expire_checkout_attempt(text, text)', 'checkout_attempt_result(uuid)', 'abandon_checkout_attempt(uuid)']) s
            WHERE t.can_exec('django', s)), 6::bigint, 'django can execute the six doors');
SELECT is((SELECT count(*) FROM unnest(ARRAY['_order_stock_split(uuid)', '_take_order_stock(uuid, text)',
                                             '_freeze_order_costs(uuid)']) s
            WHERE t.can_exec('django', s)), 0::bigint, 'django cannot call the internal helpers');

-- ---------------------------------------------------------------- rule 1: nothing before payment
CREATE TEMP TABLE before_count AS
    SELECT (SELECT count(*) FROM public.orders) AS orders, (SELECT count(*) FROM public.order_items) AS items,
           (SELECT count(*) FROM public.stock_movements) AS moves, (SELECT count(*) FROM public.order_payments) AS pays;
INSERT INTO k VALUES ('a', t.attempt(t.kg_line(9851, '3', '400.00')));
SELECT ok((SELECT (v ->> 'attempt_id') IS NOT NULL FROM k WHERE name = 'a'), 'an attempt returns its id');
SELECT is((SELECT v ->> 'total_mxn' FROM k WHERE name = 'a'), '1200.00', 'the attempt total is the closed lines');
SELECT is(t.minor('a'), 120000::bigint, 'the charge is the total in cents');
SELECT is((SELECT v ->> 'currency' FROM k WHERE name = 'a'), 'mxn', 'the charge currency is lowercase');
SELECT is((SELECT v ? 'order_id' OR v ? 'public_ref' FROM k WHERE name = 'a'), false,
          'an attempt has no order id and no public reference');
SELECT is((SELECT count(*) FROM public.orders) - (SELECT orders FROM before_count), 0::bigint,
          'opening a checkout creates no order');
SELECT is((SELECT count(*) FROM public.order_items) - (SELECT items FROM before_count), 0::bigint, 'and no order line');
SELECT is((SELECT count(*) FROM public.order_payments) - (SELECT pays FROM before_count), 0::bigint, 'and no payment row');
SELECT is(t.stock(9851), 10.000::numeric, 'the stock is untouched: nothing is held before payment');
SELECT is((SELECT count(*) FROM public.stock_movements) - (SELECT moves FROM before_count), 0::bigint, 'and no movement is written');
SELECT is(t.attach(t.id('a'), 'cs_p_a'), '', 'django attaches the Stripe session');
SELECT is(t.attach(t.id('a'), 'cs_p_a'), '', 'the same session again is a no-op');
SELECT is(t.attach(t.id('a'), 'cs_p_other'), 'session_already_set', 'an attempt has one session');
SELECT is((SELECT count(*) FROM public.orders) - (SELECT orders FROM before_count), 0::bigint,
          'an attempt with a session still creates no order');
SELECT is(t.code($$SELECT set_config('request.jwt.claims', '', true); SET LOCAL ROLE django;
                  SELECT count(*) FROM public.checkout_attempts$$), '42501',
          'django reading checkout_attempts is refused: the panel cannot list attempts');
RESET ROLE;
SELECT is(t.djv(format('SELECT public.checkout_attempt_result(%L)::text', t.id('a'))), '{"status": "open"}',
          'the result door says open, and nothing else, before payment');

-- ---------------------------------------------------------------- the paid webhook creates the order
INSERT INTO k VALUES ('a_paid', t.pay('evt_p_a1', 'cs_p_a', t.id('a'), t.minor('a')));
SELECT is((SELECT v ->> 'outcome' FROM k WHERE name = 'a_paid'), 'paid', 'the paid webhook creates the order');
CREATE TEMP TABLE oa AS SELECT (v ->> 'order_id')::uuid AS id FROM k WHERE name = 'a_paid';
SELECT is((SELECT status || '|' || payment_method || '|' || channel || '|' || total::text || '|' || second_batch::text
             FROM public.orders WHERE id = (SELECT id FROM oa)),
          'confirmed|tarjeta|web|1200.00|false', 'the order is born paid (confirmed), by card, with the attempt total');
SELECT ok((SELECT (v ->> 'public_ref') = (SELECT public_ref FROM public.orders WHERE id = (SELECT id FROM oa))
             FROM k WHERE name = 'a_paid'), 'the webhook returns the public reference of the new order');
SELECT is((SELECT string_agg(coalesce(from_status, 'NULL') || '>' || to_status || ':' || actor, ',' ORDER BY id)
             FROM public.order_status_log WHERE order_id = (SELECT id FROM oa)),
          'NULL>confirmed:stripe', 'its first and only status is confirmed, by stripe: it was never pending');
SELECT is((SELECT status || '|' || amount_minor || '|' || currency || '|' || payment_intent_id || '|' || session_id
             FROM public.order_payments WHERE order_id = (SELECT id FROM oa)),
          'paid|120000|mxn|pi_cs_p_a|cs_p_a', 'the payment is born paid, with the intent kept for a refund');
SELECT is((SELECT subtotal FROM public.order_items WHERE order_id = (SELECT id FROM oa)), 1200.00::numeric,
          'the line keeps the price Django closed');
SELECT is(t.stock(9851), 7.000::numeric, 'the order took 3 of 10 kg');
SELECT is((SELECT string_agg(delta || ':' || reason || ':' || staff_ref, ',') FROM public.stock_movements
            WHERE order_id = (SELECT id FROM oa)), '-3.000:sale:stripe', 'one sale movement, by stripe');
SELECT is(t.djv(format('SELECT public.checkout_attempt_result(%L) ->> %L', t.id('a'), 'status')), 'completed',
          'the attempt is completed');
SELECT is(t.djv(format('SELECT public.checkout_attempt_result(%L) ->> %L', t.id('a'), 'public_ref')),
          (SELECT public_ref FROM public.orders WHERE id = (SELECT id FROM oa)),
          'and the result door hands the success page its public reference');
SELECT is(t.djv(format('SELECT public.checkout_attempt_result(%L) ->> %L', t.id('a'), 'order_id'))::uuid, (SELECT id FROM oa),
          'and the order id, so the thank-you page finds the order in panel_orders');
SELECT is(t.djv(format('SELECT public.checkout_attempt_result(%L) ? %L', t.id('e'), 'order_id')), 'false',
          'an attempt that never completed carries no order id');
SELECT is((SELECT order_id FROM public.payment_events WHERE event_id = 'evt_p_a1'), (SELECT id FROM oa),
          'the event row points at the order it created');

-- Idempotency.
SELECT is((t.pay('evt_p_a1', 'cs_p_a', t.id('a'), t.minor('a'))) ->> 'outcome', 'duplicate_event',
          'the same event again is duplicate_event');
SELECT is((t.pay('evt_p_a2', 'cs_p_a', t.id('a'), t.minor('a'))) ->> 'outcome', 'already_processed',
          'another event for a completed session is already_processed');
SELECT is((SELECT count(*) FROM public.orders WHERE id IN (SELECT order_id FROM public.order_payments WHERE session_id = 'cs_p_a')),
          1::bigint, 'one session, one order');
SELECT is(t.stock(9851), 7.000::numeric, 'and the stock was taken once');
SELECT is((t.pay('evt_p_x', 'cs_unknown', NULL, 1)) ->> 'outcome', 'unknown_session', 'an unknown session is reported, not raised');

-- A different amount is a mismatch: no order.
INSERT INTO k VALUES ('m', t.attempt(t.kg_line(9851, '1', '400.00'), '444 100 0001'));
SELECT is(t.attach(t.id('m'), 'cs_p_m'), '', 'attempt m has a session');
SELECT is((t.pay('evt_p_m1', 'cs_p_m', t.id('m'), t.minor('m') - 1)) ->> 'outcome', 'mismatch',
          'a webhook with another amount is a mismatch');
SELECT is((t.pay('evt_p_m2', 'cs_p_m', t.id('m'), t.minor('m'), 'usd')) ->> 'outcome', 'already_processed',
          'a mismatched attempt is settled: a later event does nothing');
SELECT is((SELECT count(*) FROM public.order_payments WHERE session_id = 'cs_p_m'), 0::bigint, 'a mismatch creates no order');
SELECT is(t.stock(9851), 7.000::numeric, 'and takes no stock');

-- checkout.session.expired: the attempt ends, nothing else.
INSERT INTO k VALUES ('e', t.attempt(t.kg_line(9851, '1', '400.00'), '444 100 0002'));
SELECT is(t.attach(t.id('e'), 'cs_p_e'), '', 'attempt e has a session');
SELECT is(t.djv($$SELECT public.expire_checkout_attempt('evt_p_e1', 'cs_p_e')$$), 'expired', 'the session expires');
SELECT is(t.djv($$SELECT public.expire_checkout_attempt('evt_p_e1', 'cs_p_e')$$), 'duplicate_event', 'the same event again has no effect');
SELECT is(t.djv($$SELECT public.expire_checkout_attempt('evt_p_e2', 'cs_nobody')$$), 'unknown_session', 'an unknown session is reported');
SELECT is(t.djv(format('SELECT public.checkout_attempt_result(%L)::text', t.id('e'))), '{"status": "expired"}',
          'the expired attempt has no order');
SELECT is(t.stock(9851), 7.000::numeric, 'an expired attempt never touched the stock');

-- ---------------------------------------------------------------- rule 2: the second buyer of the last kilo
INSERT INTO k VALUES ('first',  t.attempt(t.kg_line(9853, '1', '200.00'), '444 200 0001'));
INSERT INTO k VALUES ('second', t.attempt(t.kg_line(9853, '1', '200.00'), '444 200 0002'));
SELECT is((SELECT count(*) FROM k WHERE name IN ('first', 'second') AND v ? 'attempt_id'), 2::bigint,
          'two buyers open a checkout for the last kilo: neither is refused');
SELECT is(t.attach(t.id('first'), 'cs_p_first') || t.attach(t.id('second'), 'cs_p_second'), '', 'both have a session');
INSERT INTO k VALUES ('first_paid', t.pay('evt_p_f1', 'cs_p_first', t.id('first'), t.minor('first')));
INSERT INTO k VALUES ('second_paid', t.pay('evt_p_s1', 'cs_p_second', t.id('second'), t.minor('second')));
SELECT is((SELECT v ->> 'outcome' || '|' || (v ->> 'second_batch') FROM k WHERE name = 'first_paid'), 'paid|false',
          'the first buyer gets the last kilo');
SELECT is((SELECT v ->> 'outcome' || '|' || (v ->> 'second_batch') FROM k WHERE name = 'second_paid'), 'paid|true',
          'the second buyer still gets an order, flagged second batch');
SELECT is((SELECT status || '|' || second_batch::text FROM public.orders
            WHERE id = (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'second_paid')),
          'confirmed|true', 'the second order is paid (confirmed) and marked second batch');
SELECT is((SELECT second_batch FROM public.orders WHERE id = (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'first_paid')),
          false, 'the first order is not second batch');
SELECT is(t.stock(9853), 0.000::numeric, 'the stock ends at zero, never below');
SELECT is((SELECT product_id || ':' || short_qty FROM public.order_shortfalls
            WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'second_paid')),
          '9853:1.000', 'the shortfall says what the second batch owes: 1 kg of 9853');
SELECT is((SELECT count(*) FROM public.stock_movements
            WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'second_paid')), 0::bigint,
          'nothing was in stock for it, so no sale movement');

-- Partly short: 5 chorizos on 3 pieces take 3 and owe 2, in whole pieces.
INSERT INTO k VALUES ('pz', t.attempt(
    '[{"product_id": 9852, "sale_mode": "pieces", "pieces": 5, "quantity_kg": "0", "unit_price": "30.00", "line_total_mxn": "150.00"}]',
    '444 200 0003'));
SELECT is(t.attach(t.id('pz'), 'cs_p_pz'), '', 'attempt pz has a session');
INSERT INTO k VALUES ('pz_paid', t.pay('evt_p_pz', 'cs_p_pz', t.id('pz'), t.minor('pz')));
SELECT is((SELECT v ->> 'second_batch' FROM k WHERE name = 'pz_paid'), 'true', '5 pieces on 3 is second batch');
SELECT is(t.stock(9852), 0::numeric, 'the 3 pieces in stock are taken');
SELECT is((SELECT short_qty FROM public.order_shortfalls
            WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'pz_paid')), 2.000::numeric,
          'and 2 whole pieces are owed');

-- Through a source: 3 kg of bistec on a pierna of 2 kg take the 2 and owe 1.
INSERT INTO k VALUES ('src', t.attempt(t.kg_line(9856, '3', '190.00'), '444 200 0004'));
SELECT is(t.attach(t.id('src'), 'cs_p_src'), '', 'attempt src has a session');
INSERT INTO k VALUES ('src_paid', t.pay('evt_p_src', 'cs_p_src', t.id('src'), t.minor('src')));
SELECT is((SELECT v ->> 'outcome' || '|' || (v ->> 'second_batch') FROM k WHERE name = 'src_paid'), 'paid|true',
          'a product sold from its source is never refused either');
SELECT is(t.stock(9855), 0.000::numeric, 'the source gives what it has');
SELECT is((SELECT via_product_id FROM public.stock_movements
            WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'src_paid') AND reason = 'sale'),
          9856, 'the sale row on the source names the product sold');
SELECT is((SELECT product_id || ':' || short_qty FROM public.order_shortfalls
            WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'src_paid')),
          '9856:1.000', 'and 1 kg of bistec is owed');

-- The counter path keeps its rule: a staff order is confirmed only with stock (set_order_status).
SELECT is(t.code(format('SELECT public.set_order_status(%L, %L, %L)',
                        (SELECT public.create_order_staff('[{"product_id": 9853, "mode": "weight", "amount": "1"}]', 'Mostrador P')),
                        'confirmed', 'staff')), 'insufficient_stock',
          'set_order_status still refuses a staff confirm without stock');

-- The panel mirror shows the flag and what is owed; a first-batch order owes nothing.
SELECT is((SELECT second_batch::text || '|' || shortfalls::text FROM public.panel_orders
            WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'second_paid')),
          'true|[{"short_qty": "1.000", "product_id": 9853, "product_name": "Ultimo kilo P"}]',
          'panel_orders exposes second_batch and the shortfall of the second order');
SELECT is((SELECT second_batch::text || '|' || shortfalls::text FROM public.panel_orders
            WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'first_paid')),
          'false|[]', 'and an empty list for the first');

-- The provider never gave a session: Django abandons the attempt, and it stops counting.
INSERT INTO k VALUES ('ab', t.attempt(t.kg_line(9851, '1', '400.00'), '444 400 0001'));
SELECT is(t.djv(format('SELECT public.abandon_checkout_attempt(%L)', t.id('ab'))), 'abandoned',
          'an attempt without a session is abandoned');
SELECT is(t.djv(format('SELECT public.abandon_checkout_attempt(%L)', t.id('ab'))), 'already_processed',
          'abandoning twice has no effect');
SELECT is(t.djv(format('SELECT public.abandon_checkout_attempt(%L)', t.id('a'))), 'has_session',
          'an attempt with a session ends through the provider, not here');
SELECT is(t.djv($$SELECT public.abandon_checkout_attempt('00000000-0000-0000-0000-00000000dead')$$), 'unknown_attempt',
          'an unknown attempt is reported');
SELECT is(t.djv(format('SELECT public.checkout_attempt_result(%L)::text', t.id('ab'))), '{"status": "abandoned"}',
          'the abandoned attempt has no order');

-- ---------------------------------------------------------------- F7: a cancelled second batch owes nothing
SELECT is(t.djv(format('SELECT public.set_order_status(%L, %L, %L)',
                       (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'second_paid'), 'cancelled', 'carnicero')),
          'cancelled', 'the second-batch order is cancelled (refunded by staff)');
SELECT ok((SELECT bool_and(settled_at IS NOT NULL) FROM public.order_shortfalls
            WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'second_paid')),
          'its shortfall is settled, so it leaves the list of what is owed');
SELECT is((SELECT shortfalls::text || '|' || second_batch::text FROM public.panel_orders
            WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'second_paid')),
          '[]|true', 'panel_orders shows nothing owed for it; the second-batch flag stays as history');
SELECT is((SELECT count(*) FROM public.panel_owed_shortfalls
            WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'second_paid')), 0::bigint,
          'and panel_owed_shortfalls does not list it');
SELECT is((SELECT count(*) FROM public.panel_owed_shortfalls
            WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'pz_paid')), 1::bigint,
          'an open second-batch order is still listed as owed');
SELECT is(t.privs('django', 'panel_owed_shortfalls') || '/' || t.privs('anon', 'panel_owed_shortfalls')
          || '/' || t.privs('authenticated', 'panel_owed_shortfalls'), 'SELECT//', 'only django reads what is owed');

-- ---------------------------------------------------------------- F3: a weight line of a piece-stocked product
-- products_piece_stock_needs_pieces sells a piece-counted product only by pieces, so a weight line
-- reaches the split only when the product switched to pieces after the line was closed. Before F3
-- such a line needed 0 pieces: the order took nothing and owed nothing.
SELECT t.mk_product(9858, 'Pollo entero P', 90, 'kg', ARRAY['money','weight'], 0, true);
SELECT t.mk_product(9859, 'Pieza sin peso P', 90, 'kg', ARRAY['money','weight'], 0, true);
INSERT INTO k VALUES ('pollo',  t.attempt(t.kg_line(9858, '3', '90.00'), '444 900 0001'));
INSERT INTO k VALUES ('pollo2', t.attempt(t.kg_line(9858, '1', '90.00'), '444 900 0002'));
INSERT INTO k VALUES ('sinpeso', t.attempt(t.kg_line(9859, '1', '90.00'), '444 900 0003'));
SELECT is(t.attach(t.id('pollo'), 'cs_p_pollo') || t.attach(t.id('pollo2'), 'cs_p_pollo2')
          || t.attach(t.id('sinpeso'), 'cs_p_sinpeso'), '', 'three weight checkouts are open');
-- The admin now counts both products in pieces: 9858 has pieces of 1.5 kg and 2 in stock.
UPDATE public.products SET stock_unit = 'piece', sale_modes = ARRAY['pieces'] WHERE id IN (9858, 9859);
SELECT t.mk_cutspec(9858, 1.5);
SELECT public.change_product_stock(9858, 'add', 2, 'opening stock', 'test');
INSERT INTO k VALUES ('pollo_paid', t.pay('evt_p_pollo', 'cs_p_pollo', t.id('pollo'), t.minor('pollo')));
SELECT is((SELECT v ->> 'outcome' || '|' || (v ->> 'second_batch') FROM k WHERE name = 'pollo_paid'), 'paid|false',
          '3 kg are 2 pieces of 1.5 kg: there were 2, so it is not second batch');
SELECT is(t.stock(9858), 0::numeric, 'the 2 pieces left the stock: a weight line no longer leaves it untouched');
SELECT is((SELECT sum(delta) FROM public.stock_movements
            WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'pollo_paid')), -2.000::numeric,
          'one sale movement of 2 whole pieces');
SELECT is((t.pay('evt_p_pollo2', 'cs_p_pollo2', t.id('pollo2'), t.minor('pollo2'))) ->> 'second_batch', 'true',
          '1 kg rounds up to 1 whole piece, owed as second batch when none is left');
INSERT INTO k VALUES ('sinpeso_paid', t.pay('evt_p_sinpeso', 'cs_p_sinpeso', t.id('sinpeso'), t.minor('sinpeso')));
SELECT is((SELECT v ->> 'outcome' || '|' || (v ->> 'second_batch') FROM k WHERE name = 'sinpeso_paid'), 'paid|true',
          'a piece product with no standard weight is never refused either: second batch');
SELECT is((SELECT product_id || ':' || short_qty FROM public.order_shortfalls
            WHERE order_id = (SELECT (v ->> 'order_id')::uuid FROM k WHERE name = 'sinpeso_paid')),
          '9859:1.000', 'it owes at least one piece, so the shortfall is visible, never zero');

-- ---------------------------------------------------------------- F4 and F8: mismatches leave a record
SELECT is(t.privs('django', 'checkout_mismatches') || '/' || t.privs('anon', 'checkout_mismatches')
          || '/' || t.privs('authenticated', 'checkout_mismatches'), 'SELECT//', 'only django reads checkout_mismatches');
SELECT is((SELECT reason || '|' || expected_amount_minor || '|' || paid_amount_minor || '|' || payment_intent_id
             || '|' || session_id || '|' || event_id
             FROM public.checkout_mismatches WHERE attempt_id = t.id('m')),
          'amount|40000|39999|pi_cs_p_m|cs_p_m|evt_p_m1', 'an amount mismatch leaves a record with what to refund');
SELECT is((SELECT count(*) FROM public.checkout_mismatches WHERE attempt_id = t.id('m')), 1::bigint,
          'one record per attempt: the later event added none');
INSERT INTO k VALUES ('mc', t.attempt(t.kg_line(9851, '1', '400.00'), '444 900 0004'));
SELECT is(t.attach(t.id('mc'), 'cs_p_mc'), '', 'attempt mc has a session');
SELECT is((t.pay('evt_p_mc', 'cs_p_mc', t.id('mc'), t.minor('mc'), 'usd')) ->> 'outcome', 'mismatch', 'a currency mismatch');
SELECT is((SELECT reason || '|' || expected_currency || '|' || paid_currency FROM public.checkout_mismatches WHERE attempt_id = t.id('mc')),
          'currency|mxn|usd', 'is recorded as currency');
INSERT INTO k VALUES ('ma', t.attempt(t.kg_line(9851, '1', '400.00'), '444 900 0005'));
SELECT is(t.attach(t.id('ma'), 'cs_p_ma'), '', 'attempt ma has a session');
SELECT is((t.pay('evt_p_ma', 'cs_p_ma', gen_random_uuid(), t.minor('ma'))) ->> 'outcome', 'mismatch', 'another attempt id');
SELECT is((SELECT reason FROM public.checkout_mismatches WHERE attempt_id = t.id('ma')), 'attempt', 'is recorded as attempt');
-- F8: the product of a paid line was deleted meanwhile.
SELECT t.mk_product(9860, 'Borrado P', 100);
INSERT INTO k VALUES ('gone', t.attempt(t.kg_line(9860, '1', '100.00'), '444 900 0006'));
SELECT is(t.attach(t.id('gone'), 'cs_p_gone'), '', 'attempt gone has a session');
DELETE FROM public.products WHERE id = 9860;
SELECT is((t.pay('evt_p_gone', 'cs_p_gone', t.id('gone'), t.minor('gone'))) ->> 'outcome', 'mismatch',
          'a paid line whose product no longer exists does not raise: it is a mismatch');
SELECT is((SELECT reason FROM public.checkout_mismatches WHERE attempt_id = t.id('gone')), 'product_missing',
          'recorded as product_missing, to refund');
SELECT is((t.pay('evt_p_gone', 'cs_p_gone', t.id('gone'), t.minor('gone'))) ->> 'outcome', 'duplicate_event',
          'the retry of the provider is a duplicate, not a new failure (no retry loop)');
SELECT is(t.djv(format('SELECT public.checkout_attempt_result(%L) ->> %L', t.id('gone'), 'status')), 'mismatch',
          'the attempt says mismatch');
SELECT is(t.djv(format('SELECT public.resolve_checkout_mismatch(%s, %L, %L)',
                       (SELECT id FROM public.checkout_mismatches WHERE attempt_id = t.id('gone')), 'dueña', 'reembolsado')),
          'resolved', 'staff closes the record after refunding');
SELECT is(t.djv(format('SELECT public.resolve_checkout_mismatch(%s, %L, %L)',
                       (SELECT id FROM public.checkout_mismatches WHERE attempt_id = t.id('gone')), 'dueña', 'otra vez')),
          'already_resolved', 'closing twice changes nothing');
SELECT is(t.djv($$SELECT public.resolve_checkout_mismatch(999999, 'dueña', 'x')$$), 'unknown_mismatch', 'an unknown record');
SELECT is((SELECT resolved_by || '|' || (resolved_at IS NOT NULL)::text FROM public.checkout_mismatches WHERE attempt_id = t.id('gone')),
          'dueña|true', 'it keeps who closed it');
-- The panel's list of money to give back (agreed with backend: panel_payment_alerts).
SELECT is(t.privs('django', 'panel_payment_alerts') || '/' || t.privs('anon', 'panel_payment_alerts')
          || '/' || t.privs('authenticated', 'panel_payment_alerts'), 'SELECT//', 'only django reads panel_payment_alerts');
SELECT is((SELECT kind || '|' || reason || '|' || amount_minor || '|' || currency || '|' || payment_intent_id
             || '|' || session_id || '|' || customer_name || '|' || customer_phone
             FROM public.panel_payment_alerts WHERE attempt_id = t.id('m')),
          'mismatch|amount|39999|mxn|pi_cs_p_m|cs_p_m|Cliente P|444 100 0001',
          'an alert says what the customer was charged, on which payment_intent, and who to call');
SELECT is((SELECT currency FROM public.panel_payment_alerts WHERE attempt_id = t.id('mc')), 'usd',
          'the currency is the one actually charged');
SELECT is((SELECT count(*) FROM public.panel_payment_alerts WHERE attempt_id IN (t.id('m'), t.id('mc'), t.id('ma'), t.id('gone'))),
          3::bigint, 'open alerts only: the resolved one (gone) left the list');
SELECT ok((SELECT mismatch_id IS NOT NULL FROM public.panel_payment_alerts WHERE attempt_id = t.id('m')),
          'each alert carries the id resolve_checkout_mismatch takes');
SELECT ok(t.can_exec('django', 'resolve_checkout_mismatch(bigint, text, text)')
          AND NOT t.can_exec('anon', 'resolve_checkout_mismatch(bigint, text, text)')
          AND NOT t.can_exec('authenticated', 'resolve_checkout_mismatch(bigint, text, text)'),
          'only django closes a mismatch');

-- ---------------------------------------------------------------- rule 4: the ledger
SELECT is(t.djv($$SELECT public.change_product_stock(9854, 'add', 4, 'recibí', 'carnicero')::text$$), '7.000',
          'receiving 4 on 3 gives 7');
SELECT is(t.stock(9854), 7.000::numeric, 'and the product holds 7');
SELECT is((SELECT sum(delta) FROM public.stock_movements WHERE product_id = 9854), 7.000::numeric,
          'its ledger adds up to 7');
SELECT ok((SELECT count(*) > 0 AND bool_and(note = 'saldo inicial: stock que existía antes del libro')
             FROM public.stock_movements WHERE staff_ref IN ('migration 20261128000001', 'seed')),
          'the opening balance rows exist and their note is the Spanish text the admin reads in the history');
SELECT is((SELECT count(*) FROM public.panel_stock_ledger_gaps), 0::bigint,
          'products.stock = sum(stock_movements) for every product, seed included');
SELECT is((SELECT count(*) FROM public.products p
            WHERE p.stock <> coalesce((SELECT sum(m.delta) FROM public.stock_movements m WHERE m.product_id = p.id), 0)),
          0::bigint, 'the same invariant by an independent query');
UPDATE public.products SET stock = stock + 1 WHERE id = 9854;
SELECT is((SELECT product_id || ':' || stock || ':' || ledger FROM public.panel_stock_ledger_gaps), '9854:8.000:7.000',
          'a stock change without a movement shows up as a gap');
UPDATE public.products SET stock = stock - 1 WHERE id = 9854;
SELECT is(t.privs('django', 'panel_stock_ledger_gaps'), 'SELECT', 'the panel reads the gaps');
SELECT is(t.privs('anon', 'panel_stock_ledger_gaps') || t.privs('authenticated', 'panel_stock_ledger_gaps'), '',
          'anon and customers do not');

-- ---------------------------------------------------------------- attempt validation (moved from create_order_checkout)
SELECT is(t.co(t.kg_line(9851, '20', '400.00'), '444 300 0001'), '',
          'more than the stock is accepted: a sale is never refused for stock');
INSERT INTO k VALUES ('usd', t.attempt(t.kg_line(9851, '1', '400.00'), '444 300 0002', 'USD', '18.6100'));
SELECT is((SELECT v ->> 'total_usd' || '|' || (v ->> 'amount_minor') || '|' || (v ->> 'currency') FROM k WHERE name = 'usd'),
          '21.49|2149|usd', 'USD: 400 / 18.61 = 21.49, charged in USD cents');
SELECT is(t.attach(t.id('usd'), 'cs_p_usd', now() + interval '25 hours'), 'invalid_expiry', 'a deadline beyond 24 hours is refused');
SELECT is(t.attach(t.id('usd'), 'cs_p_usd', now() - interval '1 second'), 'invalid_expiry', 'a deadline in the past is refused');
SELECT is(t.attach('00000000-0000-0000-0000-00000000dead', 'cs_p_none'), 'attempt_not_found', 'an unknown attempt is refused');
SELECT is(t.co(t.kg_line(9851, '1', '400.00'), '444 300 0003', 'USD', NULL), 'invalid_currency', 'USD without a rate is refused');
SELECT is(t.co(t.kg_line(9852, '1', '30.00')), 'sale_mode_not_allowed', 'a piece-only product refuses weight');
SELECT is(t.co(t.kg_line(9857, '1', '100.00')), 'product_not_found', 'an inactive product is refused');
SELECT is(t.co(t.kg_line(9851, '0.02', '400.00')), 'below_minimum_order', 'below the Stripe floor (10 MXN) is refused');
SELECT is(t.co(t.kg_line(9851, '9', '4000.00')), 'above_maximum_order', 'above the shop maximum is refused');
SELECT is(t.co('[{"product_id": 9852, "sale_mode": "pieces", "pieces": 4, "quantity_kg": "31", "unit_price": "30.00", "line_total_mxn": "120.00"}]'),
          'line_too_heavy', 'a pieces line above 30 kg is refused');
SELECT is(t.co('[{"product_id": 9852, "sale_mode": "pieces", "pieces": 2.5, "quantity_kg": "0", "unit_price": "30.00", "line_total_mxn": "75.00"}]'),
          'invalid_items', '2.5 pieces are refused: pieces are whole');
SELECT is(t.co('[{"product_id": 9851, "sale_mode": "weight", "quantity_kg": "NaN", "unit_price": "400.00", "line_total_mxn": "400.00"}]'),
          'invalid_items', 'a NaN quantity is refused');
SELECT is(t.co('[]'), 'invalid_items', 'an empty cart is refused');
SELECT is(t.co(t.kg_line(9851, '1', '400.00'), NULL), 'invalid_customer_phone', 'a guest without a phone is refused');
SELECT is(t.co(t.kg_line(9851, '1', '400.00'), '444 300 0004', 'MXN', NULL, '0', 'mostrador'), 'invalid_channel',
          'the counter does not use Checkout');
SELECT is(t.co(t.kg_line(9851, '1', '400.00'), '444 300 0005', 'MXN', NULL, '-5'), 'invalid_items', 'negative shipping is refused');
-- At most 3 open attempts per phone, whatever its format.
SELECT is(t.co(t.kg_line(9851, '1', '400.00'), '444 555 0009') || t.co(t.kg_line(9851, '1', '400.00'), '444-555-0009')
          || t.co(t.kg_line(9851, '1', '400.00'), '4445550009'), '', 'three open attempts for one phone are accepted');
SELECT is(t.co(t.kg_line(9851, '1', '400.00'), '(444) 555 0009'), 'too_many_pending',
          'the fourth open attempt for that phone is refused');
SELECT is((SELECT count(*) FROM public.orders) - (SELECT orders FROM before_count), 9::bigint,
          'after all of this, only the eight paid webhooks and the one staff order created orders; no mismatch did');
SELECT is((SELECT count(*) FROM public.orders WHERE status = 'pending' AND payment_method = 'tarjeta'), 0::bigint,
          'no card order is ever pending');

SELECT * FROM finish();
ROLLBACK;
