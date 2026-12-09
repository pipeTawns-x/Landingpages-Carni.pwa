-- disponibilidad (migration 20261128000003_disponibilidad.sql).
--
-- Panel item 3 (Engram carni-mvp/prompt-tui-ronda-2): availability per product, "sin stock hasta
-- nuevo aviso" and "disponible a partir de HH:MM". The admin sets it from the panel through
-- set_product_availability (django only). An unavailable product cannot enter a new checkout
-- (product_unavailable); a checkout already paid is never refused (rule 2). "HH:MM" is Mexico City
-- time, its next occurrence; once it passes, the product is orderable again with no job running.
-- Products 9501+.

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_product(9501, 'Arrachera D', 400, 'kg', ARRAY['money','weight'], 10, true);
SELECT t.mk_product(9502, 'Chuleta D', 200, 'kg', ARRAY['money','weight'], 10, true);

CREATE FUNCTION t.avail(p_id int, p_state text, p_from text, p_who text DEFAULT 'carnicero') RETURNS text
LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(format('SELECT public.set_product_availability(%s, %L, %L, %L)', p_id, p_state, p_from, p_who));
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.co(p_id int, p_phone text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(format(
        'SELECT public.open_checkout_attempt(%L::jsonb, 0, %L, NULL, %L, %L, NULL, %L, NULL, NULL, %L, %L)',
        jsonb_build_array(jsonb_build_object('product_id', p_id, 'sale_mode', 'weight', 'quantity_kg', '1',
                                             'unit_price', '200.00', 'line_total_mxn', '200.00')),
        'MXN', 'Cliente D', p_phone, 'pickup', 'web', 'stripe'));
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.now_view(p_id int) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT orderable::text || '|' || reason FROM public.product_availability WHERE product_id = p_id
$$;
-- HH:MM, Mexico City, p_minutes from now.
CREATE FUNCTION t.hhmm(p_minutes int) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT to_char((now() AT TIME ZONE 'America/Mexico_City') + make_interval(mins => p_minutes), 'HH24:MI')
$$;

-- ---------------------------------------------------------------- shape and privileges
SELECT is(t.col('products', 'availability'), 'text|NOT NULL|''available''::text', 'products.availability, available by default');
SELECT is(t.col('products', 'available_from'), 'timestamp with time zone|NULL|', 'products.available_from is a timestamptz');
SELECT is(t.code($$UPDATE public.products SET availability = 'maybe' WHERE id = 9501$$), '23514', 'an unknown state is refused by a CHECK');
SELECT is(t.code($$UPDATE public.products SET availability = 'available_from' WHERE id = 9501$$), '23514',
          'available_from without a time is refused by a CHECK');
SELECT ok(t.can_exec('django', 'set_product_availability(integer, text, text, text)'), 'django can set availability');
SELECT ok(NOT t.can_exec('anon', 'set_product_availability(integer, text, text, text)')
          AND NOT t.can_exec('authenticated', 'set_product_availability(integer, text, text, text)'),
          'anon and customers cannot');
SELECT ok((SELECT prosecdef AND proconfig @> ARRAY['search_path=""'] FROM pg_proc WHERE proname = 'set_product_availability'),
          'SECURITY DEFINER with an empty search_path');
SELECT is(t.privs('django', 'product_availability') || '/' || t.privs('anon', 'product_availability')
          || '/' || t.privs('authenticated', 'product_availability'), 'SELECT/SELECT/SELECT',
          'the catalog (django, anon, customers) reads product_availability, and only reads it');
SELECT is(t.now_view(9501), 'true|available', 'a new product is orderable');

-- ---------------------------------------------------------------- "sin stock hasta nuevo aviso"
SELECT is(t.avail(9501, 'out_until_notice', NULL), '', 'the admin marks 9501 out until further notice');
SELECT is((SELECT availability || '|' || coalesce(available_from::text, 'NULL') FROM public.products WHERE id = 9501),
          'out_until_notice|NULL', 'it is stored without a time');
SELECT is(t.now_view(9501), 'false|out_until_notice', 'the catalog sees it as not orderable');
SELECT is(t.co(9501, '444 500 0001'), 'product_unavailable', 'a new checkout with it is refused');
SELECT is(t.co(9502, '444 500 0002'), '', 'another product is not affected');
SELECT is(t.avail(9501, 'available', NULL), '', 'the admin makes it available again');
SELECT is(t.now_view(9501) || '|' || t.co(9501, '444 500 0003'), 'true|available|', 'and it sells again');

-- ---------------------------------------------------------------- "disponible a partir de HH:MM"
SELECT is(t.avail(9501, 'available_from', t.hhmm(120)), '', 'available from two hours from now');
SELECT ok((SELECT available_from > now() AND available_from <= now() + interval '24 hours'
                  AND to_char(available_from AT TIME ZONE 'America/Mexico_City', 'HH24:MI') = t.hhmm(120)
             FROM public.products WHERE id = 9501),
          'stored as the next Mexico City occurrence of that HH:MM');
SELECT is(t.now_view(9501), 'false|available_from', 'not orderable before that time');
SELECT is(t.co(9501, '444 500 0004'), 'product_unavailable', 'a checkout before that time is refused');
UPDATE public.products SET available_from = now() - interval '1 minute' WHERE id = 9501;   -- the time passes
SELECT is(t.now_view(9501), 'true|available', 'once the time passes it is orderable, with no job running');
SELECT is(t.co(9501, '444 500 0005'), '', 'and a checkout is accepted');
SELECT is(t.avail(9501, 'available_from', t.hhmm(-60)), '', 'a time already past today means tomorrow');
SELECT ok((SELECT available_from > now() + interval '22 hours' FROM public.products WHERE id = 9501),
          'so it is stored for tomorrow');
SELECT is(t.avail(9501, 'available', NULL), '', 'back to available');
SELECT is((SELECT coalesce(available_from::text, 'NULL') FROM public.products WHERE id = 9501), 'NULL',
          'available clears the time');

-- ---------------------------------------------------------------- refusals
SELECT is(t.avail(9501, 'available_from', NULL), 'invalid_time', 'available_from needs a time');
SELECT is(t.avail(9501, 'available_from', '25:00'), 'invalid_time', '25:00 is not a time');
SELECT is(t.avail(9501, 'available_from', '7'), 'invalid_time', 'a time is HH:MM');
SELECT is(t.avail(9501, 'out_until_notice', '10:00'), 'invalid_time', 'out until notice takes no time');
SELECT is(t.avail(9501, 'sometimes', NULL), 'invalid_availability', 'an unknown state is refused');
SELECT is(t.avail(999999, 'available', NULL), 'product_not_found', 'an unknown product is refused');
SELECT is(t.avail(9501, 'available', NULL, '  '), 'invalid_staff_ref', 'who did it is required');

-- ---------------------------------------------------------------- a paid checkout is never refused
CREATE TEMP TABLE a AS SELECT public.open_checkout_attempt(
    jsonb_build_array(jsonb_build_object('product_id', 9502, 'sale_mode', 'weight', 'quantity_kg', '1',
                                         'unit_price', '200.00', 'line_total_mxn', '200.00')),
    0, 'MXN', NULL, 'Cliente D', '444 500 0009', NULL, 'pickup', NULL, NULL, 'web', 'stripe') AS v;
SELECT public.attach_checkout_attempt_session((SELECT (v ->> 'attempt_id')::uuid FROM a), 'cs_disp_1', now() + interval '30 minutes');
SELECT is(t.avail(9502, 'out_until_notice', NULL), '', '9502 is marked out while its customer is paying');
SELECT is((public.complete_checkout_attempt('evt_disp_1', 'cs_disp_1', (SELECT (v ->> 'attempt_id')::uuid FROM a),
                                            20000, 'mxn', 'pi_disp_1')) ->> 'outcome', 'paid',
          'the paid checkout still creates its order');

SELECT * FROM finish();
ROLLBACK;
