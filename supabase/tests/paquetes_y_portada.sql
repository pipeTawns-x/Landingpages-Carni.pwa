-- paquetes_y_portada (migration 20261222000001_paquetes_y_portada.sql).
--
-- A package is a product with contents. It has no stock of its own: when it is paid (or the staff
-- confirms it) each product it brings is taken from the stock, what is missing is owed per product,
-- and every order keeps a frozen copy of what the package held. landing_picks holds what the admin
-- puts on the landing page.
-- Products 9901-9909 are cuts, 9910-9913 packages (all rolled back).

BEGIN;
SELECT * FROM no_plan();
CREATE EXTENSION IF NOT EXISTS pgrowlocks;

CREATE FUNCTION t.mk_stocked(p_id int, p_name text, p_price numeric, p_unit text, p_stock numeric)
RETURNS int LANGUAGE plpgsql AS $$
BEGIN
    PERFORM t.mk_product(p_id, p_name, p_price,
                         CASE WHEN p_unit = 'piece' THEN 'piece' ELSE 'kg' END,
                         CASE WHEN p_unit = 'piece' THEN ARRAY['pieces'] ELSE ARRAY['money','weight'] END,
                         0, true, p_unit);
    IF p_stock > 0 THEN
        PERFORM public.change_product_stock(p_id, 'add', p_stock, 'opening stock', 'test');
    END IF;
    RETURN p_id;
END $$;
SELECT t.mk_stocked(9901, 'T-Bone K', 300, 'kg', 10);
SELECT t.mk_stocked(9902, 'Rib eye K', 320, 'kg', 10);
SELECT t.mk_stocked(9903, 'Salchicha K', 90, 'piece', 20);
SELECT t.mk_stocked(9904, 'Pierna K', 150, 'kg', 10);
SELECT t.mk_product(9905, 'Bistec de pierna K', 190);
UPDATE public.products SET source_product_id = 9904 WHERE id = 9905;
SELECT t.mk_stocked(9906, 'Arrachera corta K', 400, 'kg', 1.5);
SELECT t.mk_stocked(9907, 'Costilla K', 150, 'kg', 5);
SELECT t.mk_product(p, n, 930, 'package', ARRAY['pieces'])
  FROM (VALUES (9910, 'Paquete Mini K'), (9911, 'Paquete Corto K'), (9912, 'Paquete Salsa K'),
               (9913, 'Paquete Chorizo K')) v(p, n);

CREATE FUNCTION t.stock(p_id int) RETURNS numeric LANGUAGE sql STABLE AS $$
    SELECT stock FROM public.products WHERE id = p_id
$$;
CREATE FUNCTION t.stocks() RETURNS text LANGUAGE sql STABLE AS $$
    SELECT string_agg(id || ':' || stock, ',' ORDER BY id) FROM public.products WHERE id BETWEEN 9901 AND 9913
$$;
-- 'product:delta:reason:via' of the movements of an order.
CREATE FUNCTION t.moves(p_order uuid) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT coalesce(string_agg(product_id || ':' || delta || ':' || reason || ':' || coalesce(via_product_id::text, '-'),
                               ',' ORDER BY reason DESC, product_id), '')
    FROM public.stock_movements WHERE order_id = p_order
$$;
CREATE FUNCTION t.owed(p_order uuid) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT coalesce(string_agg(product_id || ':' || short_qty, ',' ORDER BY product_id), '')
    FROM public.order_shortfalls WHERE order_id = p_order AND settled_at IS NULL
$$;
CREATE FUNCTION t.batch(p_order uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT second_batch FROM public.orders WHERE id = p_order
$$;
CREATE FUNCTION t.gaps() RETURNS bigint LANGUAGE sql STABLE AS $$
    SELECT count(*) FROM public.panel_stock_ledger_gaps WHERE product_id BETWEEN 9901 AND 9913
$$;

CREATE TEMP TABLE o (name text PRIMARY KEY, id uuid);
GRANT SELECT ON o TO django;
CREATE FUNCTION t.o(p_name text) RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT id FROM o WHERE name = p_name $$;

-- Closed lines as Django sends them.
CREATE FUNCTION t.pk(p_id int, p_n int) RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$
    SELECT jsonb_build_object('product_id', p_id, 'sale_mode', 'pieces', 'pieces', p_n, 'quantity_kg', '0',
                              'unit_price', '930.00', 'line_total_mxn', (p_n * 930)::numeric(12,2)::text)
$$;
CREATE FUNCTION t.kg(p_id int, p_kg numeric) RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$
    SELECT jsonb_build_object('product_id', p_id, 'sale_mode', 'weight', 'quantity_kg', p_kg::text,
                              'unit_price', '100.00', 'line_total_mxn', (p_kg * 100)::numeric(12,2)::text)
$$;
-- The whole paid path as django: attempt, session, webhook. Returns the order.
CREATE FUNCTION t.paid(p_name text, VARIADIC p_lines jsonb[]) RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE
    v_a jsonb;
    v_o uuid;
BEGIN
    PERFORM t.as_django();
    v_a := public.open_checkout_attempt(to_jsonb(p_lines), 0, 'MXN', NULL, 'Cliente K', '444 200 0000',
                                        NULL, 'pickup', NULL, NULL, 'web', 'stripe');
    PERFORM public.attach_checkout_attempt_session((v_a ->> 'attempt_id')::uuid, 'cs_' || p_name,
                                                   now() + interval '30 minutes');
    PERFORM public.complete_checkout_attempt('ev_' || p_name, 'cs_' || p_name, (v_a ->> 'attempt_id')::uuid,
                                             (v_a ->> 'amount_minor')::bigint, 'mxn', 'pi_' || p_name);
    PERFORM t.reset();
    SELECT i.id INTO v_o FROM public.orders i
     WHERE NOT EXISTS (SELECT 1 FROM o WHERE o.id = i.id) AND i.customer_name = 'Cliente K';
    INSERT INTO o VALUES (p_name, v_o);
    RETURN v_o;
END $$;
-- A pending staff order (mostrador).
CREATE FUNCTION t.staff(p_name text, p_items jsonb) RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE
    v uuid;
BEGIN
    PERFORM t.as_django();
    v := public.create_order_staff(p_items, 'Mostrador K');
    PERFORM t.reset();
    INSERT INTO o VALUES (p_name, v);
    RETURN v;
END $$;
CREATE FUNCTION t.to_status(p_order uuid, p_status text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(format('SELECT public.set_order_status(%L::uuid, %L, %L)', p_order, p_status, 'test'));
    PERFORM t.reset();
    RETURN v;
END $$;

-- ---------------------------------------------------------------- shape
SELECT is(t.col('packages', 'product_id'), 'integer|NOT NULL|', 'packages.product_id');
SELECT is(t.col('packages', 'serves'), 'smallint|NULL|', 'packages.serves is optional');
SELECT is(t.col('package_items', 'amount'), 'numeric(10,3)|NOT NULL|', 'package_items.amount');
SELECT is(t.col('package_items', 'name'), 'text|NOT NULL|''''::text', 'package_items.name');
SELECT is(t.col('package_items', 'position'), 'smallint|NOT NULL|0', 'package_items.position');
SELECT is(t.col('order_item_components', 'product_id'), 'integer|NULL|', 'a component may be a text');
SELECT is(t.col('order_item_components', 'name'), 'text|NOT NULL|', 'a component always has a name');
SELECT is(t.col('landing_picks', 'position'), 'smallint|NOT NULL|0', 'landing_picks.position');

-- ---------------------------------------------------------------- package constraints
INSERT INTO public.packages (product_id, serves) VALUES (9910, 8), (9911, NULL), (9912, 4), (9913, 6);
SELECT is(t.code('UPDATE public.packages SET serves = 0 WHERE product_id = 9910'), '23514', 'serves starts at 1');
SELECT is(t.code('UPDATE public.packages SET serves = 501 WHERE product_id = 9910'), '23514', 'serves ends at 500');

INSERT INTO public.package_items (package_id, product_id, name, amount, unit, detail, is_extra, position) VALUES
    (9910, 9901, '', 1, 'kg', '', false, 0),
    (9910, 9902, '', 0.5, 'kg', 'corte grueso', false, 1),
    (9910, 9903, '', 2, 'piece', '', true, 2),
    (9910, 9905, '', 1, 'kg', '', false, 3),
    (9910, NULL, 'Chile güero', 1, 'kg', '', true, 4),
    (9911, 9906, '', 1, 'kg', '', false, 0),
    (9912, NULL, 'Salsa de la casa', 1, 'piece', '', false, 0),
    (9913, 9905, '', 2, 'kg', '', false, 0);

CREATE FUNCTION t.item(p_values text) RETURNS text LANGUAGE sql AS $$
    SELECT t.code('INSERT INTO public.package_items (package_id, product_id, name, amount, unit, detail) VALUES ' || p_values)
$$;
SELECT is(t.item('(9911, NULL, ''  '', 1, ''kg'', '''')'), '23514', 'a line needs a product or a name');
SELECT is(t.item('(9911, 9901, '''', 0, ''kg'', '''')'), '23514', 'amount zero is refused');
SELECT is(t.item('(9911, 9901, '''', 1000.001, ''kg'', '''')'), '23514', 'amount above 1000 is refused');
SELECT is(t.item('(9911, 9903, '''', 1.5, ''piece'', '''')'), '23514', 'pieces are whole');
SELECT is(t.item('(9911, NULL, ''caja'', 0.5, ''package'', '''')'), '23514', 'packages are whole');
SELECT is(t.item('(9911, 9901, '''', 1, ''lb'', '''')'), '23514', 'unit is kg, piece or package');
SELECT is(t.item('(9910, 9901, '''', 1, ''kg'', '''')'), '23505', 'the same product once per package');
SELECT is(t.item('(9911, NULL, repeat(''a'', 81), 1, ''kg'', '''')'), '23514', 'name of 81 characters');
SELECT is(t.item('(9911, NULL, ''x'', 1, ''kg'', repeat(''a'', 61))'), '23514', 'detail of 61 characters');
SELECT ok((SELECT count(*) FROM pg_indexes WHERE schemaname = 'public' AND tablename = 'package_items'
              AND indexdef LIKE '%(product_id)%') = 1, 'the FK to products is indexed');
SELECT is(t.code('DELETE FROM public.products WHERE id = 9906'), '23503', 'a product inside a package cannot be deleted');

-- ---------------------------------------------------------------- no package inside a package
SELECT is(t.item('(9911, 9910, '''', 1, ''package'', '''')'), 'package_in_package', 'a package cannot be a line');
SELECT is(t.item('(9910, 9910, '''', 1, ''package'', '''')'), 'package_in_package', 'nor a line of itself');
SELECT is(t.code('UPDATE public.package_items SET product_id = 9911 WHERE package_id = 9910 AND product_id = 9901'),
          'package_in_package', 'nor by changing the product of a line');
SELECT is(t.code('INSERT INTO public.packages (product_id) VALUES (9907)'), '', '(a free product can become a package)');
DELETE FROM public.packages WHERE product_id = 9907;
SELECT is(t.code('INSERT INTO public.packages (product_id) VALUES (9901)'), 'package_in_package',
          'a product that is already a line cannot become a package');
SELECT is(t.code('UPDATE public.packages SET product_id = 9901 WHERE product_id = 9912'), 'package_in_package',
          'nor by moving a package onto it');

-- ---------------------------------------------------------------- landing picks
INSERT INTO public.landing_picks (section, product_id, position)
SELECT 'carousel', g, 0 FROM generate_series(9901, 9905) g;
SELECT is((SELECT count(*) FROM public.landing_picks WHERE section = 'carousel'), 5::bigint,
          'SQL puts no limit on the rows of a section');
SELECT is(t.code('INSERT INTO public.landing_picks (section, product_id) VALUES (''carousel'', 9901)'), '23505',
          'once per section');
SELECT is(t.code('INSERT INTO public.landing_picks (section, product_id) VALUES (''new'', 9901)'), '',
          'the same product in another section');
SELECT is(t.code('INSERT INTO public.landing_picks (section, product_id) VALUES (''footer'', 9901)'), '23514',
          'unknown section');
SELECT t.mk_product(9908, 'Fuera K', 10);
INSERT INTO public.landing_picks (section, product_id) VALUES ('popular', 9908);
DELETE FROM public.products WHERE id = 9908;
SELECT is((SELECT count(*) FROM public.landing_picks WHERE product_id = 9908), 0::bigint,
          'a deleted product leaves the landing');

-- ---------------------------------------------------------------- RLS and privileges
SELECT is((SELECT count(*) FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relrowsecurity
              AND relname IN ('packages', 'package_items', 'order_item_components', 'landing_picks')), 4::bigint,
          'RLS on every new table');
SELECT is((SELECT coalesce(string_agg(r || ':' || x, ' '), '')
             FROM unnest(ARRAY['anon','authenticated']) r,
                  unnest(ARRAY['packages','package_items','order_item_components','landing_picks']) x
            WHERE t.privs(r, x) <> ''), '', 'anon and authenticated hold nothing on the tables');
SELECT is((SELECT coalesce(string_agg(r || ':' || x, ' '), '')
             FROM unnest(ARRAY['anon','authenticated']) r,
                  unnest(ARRAY['package_items_id_seq','order_item_components_id_seq','landing_picks_id_seq']) x
            WHERE t.seq_privs(r, x) <> ''), '', 'anon and authenticated hold nothing on the sequences');
SELECT is(t.privs('django', x), 'SELECT,INSERT,UPDATE,DELETE', 'django writes ' || x)
  FROM unnest(ARRAY['packages','package_items','landing_picks']) x;
SELECT is(t.privs('django', 'order_item_components'), 'SELECT', 'django only reads the copies');
SELECT is(t.seq_privs('django', 'package_items_id_seq') || '|' || t.seq_privs('django', 'landing_picks_id_seq')
          || '|' || t.seq_privs('django', 'order_item_components_id_seq'), 'USAGE,SELECT|USAGE,SELECT|',
          'django uses the two sequences it inserts with');
SELECT t.as_django();
INSERT INTO public.landing_picks (section, product_id) VALUES ('popular', 9902);
CREATE TEMP TABLE dj AS SELECT (SELECT count(*) FROM public.packages) AS p,
    (SELECT count(*) FROM public.package_items) AS i,
    (SELECT count(*) FROM public.landing_picks WHERE section = 'popular') AS l;
SELECT t.reset();
SELECT is((SELECT p || '|' || i || '|' || l FROM dj), '4|8|1', 'django sees and writes rows under its policies');
SELECT is((SELECT count(*) FROM pg_proc WHERE pronamespace = 'public'::regnamespace
              AND proname IN ('_check_package_line', '_check_package_product', '_check_packed_unit',
                              '_copy_package_contents')
              AND proconfig @> ARRAY['search_path=""']
              AND NOT has_function_privilege('anon', oid, 'EXECUTE')
              AND NOT has_function_privilege('authenticated', oid, 'EXECUTE')), 4::bigint,
          'trigger functions: empty search_path, no EXECUTE for anon or authenticated');
SELECT ok(NOT t.can_exec('anon', '_order_stock_split(uuid)') AND NOT t.can_exec('authenticated', '_order_stock_split(uuid)')
          AND NOT t.can_exec('anon', '_lock_order_products(uuid)')
          AND NOT t.can_exec('authenticated', '_lock_order_products(uuid)'), 'the replaced helpers stay closed');

-- ---------------------------------------------------------------- a package with stock 0 sells
SELECT is((SELECT line_total_mxn::numeric(12,2) FROM public.quote_line(9910, 'pieces', 1)), 930.00,
          'a package with stock 0 is quoted');

-- ---------------------------------------------------------------- a paid package takes each cut
SELECT t.paid('one', t.pk(9910, 1));
SELECT is(t.stocks(), '9901:9.000,9902:9.500,9903:18.000,9904:9.000,9905:0.000,9906:1.500,9907:5.000,9910:0.000,9911:0.000,9912:0.000,9913:0.000',
          'each cut left the stock; the bistec came from its source');
SELECT is(t.moves(t.o('one')), '9901:-1.000:sale:-,9902:-0.500:sale:-,9903:-2.000:sale:-,9904:-1.000:sale:9905',
          'one sale movement per cut');
SELECT is(t.owed(t.o('one')) || '|' || t.batch(t.o('one')), '|false', 'nothing owed');
SELECT is((SELECT string_agg(concat_ws(':', coalesce(c.product_id::text, '-'), c.name, c.amount, c.unit, c.detail,
                                       c.is_extra, c.position), ',' ORDER BY c.position)
             FROM public.order_item_components c JOIN public.order_items i ON i.id = c.order_item_id
            WHERE i.order_id = t.o('one')),
          '9901:T-Bone K:1.000:kg::f:0,9902:Rib eye K:0.500:kg:corte grueso:f:1,9903:Salchicha K:2.000:piece::t:2,'
          || '9905:Bistec de pierna K:1.000:kg::f:3,-:Chile güero:1.000:kg::t:4',
          'the order keeps a copy of what the package brought');

-- ---------------------------------------------------------------- panel_orders
SELECT is((SELECT lines -> 0 -> 'components' -> 1 FROM public.panel_orders WHERE order_id = t.o('one')),
          '{"product_id": 9902, "name": "Rib eye K", "amount": "0.500", "unit": "kg", "detail": "corte grueso", "is_extra": false}'::jsonb,
          'a package line carries its components');
SELECT is((SELECT string_agg(e ->> 'name', ',' ORDER BY n) FROM public.panel_orders p,
                  jsonb_array_elements(p.lines -> 0 -> 'components') WITH ORDINALITY x(e, n)
            WHERE p.order_id = t.o('one')),
          'T-Bone K,Rib eye K,Salchicha K,Bistec de pierna K,Chile güero', 'in position order');

-- ---------------------------------------------------------------- two packages take double, never their own stock
UPDATE public.products SET track_stock = true, stock = 5 WHERE id = 9910;
SELECT t.paid('two', t.pk(9910, 2));
SELECT is(t.moves(t.o('two')), '9901:-2.000:sale:-,9902:-1.000:sale:-,9903:-4.000:sale:-,9904:-2.000:sale:9905',
          'two packages take double and nothing from the package');
SELECT is(t.stock(9910), 5.000, 'a package that tracks stock by mistake keeps it');
SELECT is(t.owed(t.o('two')) || '|' || t.batch(t.o('two')), '|false', 'nothing owed for two');
UPDATE public.products SET track_stock = false, stock = 0 WHERE id = 9910;

-- ---------------------------------------------------------------- loose cut plus package
SELECT t.paid('mix', t.kg(9901, 2), t.pk(9910, 1));
SELECT is(t.moves(t.o('mix')), '9901:-3.000:sale:-,9902:-0.500:sale:-,9903:-2.000:sale:-,9904:-1.000:sale:9905',
          'the same cut loose and in a package is one need');
SELECT is(t.owed(t.o('mix')) || '|' || t.batch(t.o('mix')), '|false', 'nothing owed in the mix');
SELECT is((SELECT (lines -> 0) ? 'components' FROM public.panel_orders WHERE order_id = t.o('mix')), false,
          'a loose line has no components key');

-- ---------------------------------------------------------------- cancel gives every cut back
SELECT is(t.stock(9901) || '|' || t.stock(9902) || '|' || t.stock(9903) || '|' || t.stock(9904),
          '4.000|8.000|12.000|6.000', 'stock after the three orders');
SELECT is(t.to_status(t.o('two'), 'cancelled'), '', 'a paid package order is cancelled');
SELECT is(t.stock(9901) || '|' || t.stock(9902) || '|' || t.stock(9903) || '|' || t.stock(9904),
          '6.000|9.000|16.000|8.000', 'every cut is back');
SELECT is(t.owed(t.o('two')) || '|' || t.gaps(), '|0', 'nothing owed and the ledger adds up');

-- ---------------------------------------------------------------- one component short on a paid order
SELECT t.paid('short', t.pk(9911, 2));
SELECT is(t.moves(t.o('short')), '9906:-1.500:sale:-', 'takes what there is of the cut');
SELECT is(t.owed(t.o('short')), '9906:0.500', 'owes the missing half kilo of the cut, not a package');
SELECT is(t.batch(t.o('short')), true, 'second batch');
SELECT is(t.stock(9906) || '|' || t.stock(9911), '0.000|0.000', 'the cut is at zero');

-- ---------------------------------------------------------------- the same shortage, staff confirms
SELECT t.staff('nostock', '[{"product_id": 9911, "mode": "pieces", "amount": "1"}]');
SELECT is((SELECT count(*) FROM public.order_item_components c JOIN public.order_items i ON i.id = c.order_item_id
            WHERE i.order_id = t.o('nostock')), 1::bigint, 'a counter order copies the contents when it is born');
SELECT is(t.moves(t.o('nostock')), '', 'and takes nothing while pending');
SELECT t.as_django();
CREATE TEMP TABLE m AS SELECT t.msg(format('SELECT public.set_order_status(%L::uuid, ''confirmed'')', t.o('nostock'))) AS v;
SELECT t.reset();
SELECT is((SELECT v FROM m), 'insufficient_stock: Arrachera corta K needs 1.000, only 0.000 in stock',
          'confirming is refused naming the cut');
SELECT is(t.moves(t.o('nostock')) || '|' || t.owed(t.o('nostock')) || '|' || t.batch(t.o('nostock')), '||false',
          'nothing moved, nothing owed');

-- ---------------------------------------------------------------- editing the package later changes nothing sold
SELECT t.staff('frozen', '[{"product_id": 9910, "mode": "pieces", "amount": "1"}]');
DELETE FROM public.package_items WHERE package_id = 9910;
INSERT INTO public.package_items (package_id, product_id, amount, unit) VALUES (9910, 9907, 3, 'kg');
UPDATE public.products SET name = 'T-Bone renombrado K' WHERE id = 9901;
SELECT is(t.to_status(t.o('frozen'), 'confirmed'), '', 'the staff confirms the older order');
SELECT is(t.moves(t.o('frozen')), '9901:-1.000:sale:-,9902:-0.500:sale:-,9903:-2.000:sale:-,9904:-1.000:sale:9905',
          'it takes what was sold, not what the package holds today');
SELECT is((SELECT lines -> 0 -> 'components' -> 0 ->> 'name' FROM public.panel_orders WHERE order_id = t.o('frozen')),
          'T-Bone K', 'and keeps the name of that day');
SELECT is(t.stock(9907), 5.000, 'the new cut is untouched');
SELECT is(t.to_status(t.o('frozen'), 'cancelled'), '', 'a confirmed counter order is cancelled');
SELECT is(t.stock(9901) || '|' || t.stock(9902) || '|' || t.stock(9903) || '|' || t.stock(9904),
          '6.000|9.000|16.000|8.000', 'and every cut is back again');

-- ---------------------------------------------------------------- an order with no package
SELECT t.paid('plain', t.kg(9907, 6));
SELECT is(t.moves(t.o('plain')) || '|' || t.owed(t.o('plain')) || '|' || t.batch(t.o('plain')),
          '9907:-5.000:sale:-|9907:1.000|true', 'a plain order behaves as before');
SELECT is((SELECT count(*) FROM public.order_item_components c JOIN public.order_items i ON i.id = c.order_item_id
            WHERE i.order_id = t.o('plain')), 0::bigint, 'and copies nothing');
SELECT is((SELECT (lines -> 0) ? 'components' FROM public.panel_orders WHERE order_id = t.o('plain')), false,
          'nor shows the key');

-- ---------------------------------------------------------------- a package of only texts
UPDATE public.products SET track_stock = true, stock = 3 WHERE id = 9912;
SELECT t.paid('salsa', t.pk(9912, 2));
SELECT is(t.moves(t.o('salsa')) || '|' || t.owed(t.o('salsa')) || '|' || t.stock(9912), '||3.000',
          'texts take nothing, and the package stock stays');
UPDATE public.products SET track_stock = false, stock = 0 WHERE id = 9912;

-- ---------------------------------------------------------------- a count of a product now kept in the other unit
SELECT t.mk_cutspec(9903, 0.4);
INSERT INTO public.packages (product_id) VALUES (9908 - 9908 + 9911) ON CONFLICT DO NOTHING;
DELETE FROM public.package_items WHERE package_id = 9911;
INSERT INTO public.package_items (package_id, product_id, amount, unit) VALUES (9911, 9903, 1, 'kg');
SELECT t.paid('kilos', t.pk(9911, 1));
SELECT is(t.moves(t.o('kilos')), '9903:-3.000:sale:-',
          'kilos of a product kept in pieces round up to whole pieces (1 kg / 0.4)');

-- A loose count of a product kept in kilos takes nothing, as before, even with a standard weight.
SELECT t.mk_product(9918, 'Pollo por pieza K', 90, 'piece', ARRAY['pieces'], 0, true, 'kg');
SELECT public.change_product_stock(9918, 'add', 5, 'opening stock', 'test');
SELECT t.mk_cutspec(9918, 0.4);
SELECT t.paid('loose', t.pk(9918, 2));
SELECT is(t.moves(t.o('loose')) || '|' || t.owed(t.o('loose')) || '|' || t.stock(9918), '||5.000',
          'the loose rule did not change');
INSERT INTO public.package_items (package_id, product_id, amount, unit) VALUES (9912, 9918, 2, 'piece');
SELECT t.paid('weighed', t.pk(9912, 1));
SELECT is(t.moves(t.o('weighed')), '9918:-0.800:sale:-', 'inside a package the same count weighs 2 x 0.4 kg');

-- ---------------------------------------------------------------- locks
-- A source and a cut nobody locked before in this transaction. The lock lets go of the foreign keys:
-- with FOR UPDATE, two orders that had both written their lines waited for each other (deadlock).
SELECT t.mk_stocked(9916, 'Espaldilla K', 150, 'kg', 10);
SELECT t.mk_product(9917, 'Molida K', 190);
UPDATE public.products SET source_product_id = 9916 WHERE id = 9917;
UPDATE public.package_items SET product_id = 9917 WHERE package_id = 9913;
SELECT t.staff('lock', '[{"product_id": 9913, "mode": "pieces", "amount": "1"}]');
SELECT is((SELECT count(*) FROM pgrowlocks('public.products') l JOIN public.products p ON p.ctid = l.locked_row
            WHERE p.id = 9916 AND 'For No Key Update' = ANY (l.modes)), 0::bigint, '(the source is not locked yet)');
SELECT public._lock_order_products(t.o('lock'));
SELECT is((SELECT string_agg(p.id::text, ',' ORDER BY p.id)
             FROM pgrowlocks('public.products') l JOIN public.products p ON p.ctid = l.locked_row
            WHERE p.id IN (9916, 9917) AND 'For No Key Update' = ANY (l.modes)),
          '9916,9917', 'the components and their sources are locked');

-- ---------------------------------------------------------------- a cut that cannot be supplied
SELECT t.mk_stocked(9914, 'Alas K', 120, 'kg', 5);
SELECT t.mk_product(9915, 'Paquete Alas K', 930, 'package', ARRAY['pieces']);
INSERT INTO public.packages (product_id) VALUES (9915);
INSERT INTO public.package_items (package_id, product_id, name, amount, unit) VALUES
    (9915, 9914, '', 1, 'kg'), (9915, 9902, '', 1, 'kg'), (9915, NULL, 'Salsa', 1, 'piece');
-- '' when django can open the checkout, else the message.
CREATE FUNCTION t.try(p_line jsonb) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.msg(format('SELECT public.open_checkout_attempt(%L::jsonb, 0, ''MXN'', NULL, ''Cliente A'', %L, '
                      'NULL, ''pickup'', NULL, NULL, ''web'', ''stripe'')', jsonb_build_array(p_line),
                     '444 ' || (random() * 1e7)::int));
    PERFORM t.reset();
    RETURN v;
END $$;
-- 'orderable|reason|hours from now' as the catalog reads it.
CREATE FUNCTION t.av(p_id int) RETURNS text LANGUAGE sql STABLE AS $$
    SELECT concat_ws('|', orderable, reason, coalesce(round(extract(epoch FROM available_from - now()) / 3600)::text, '-'))
    FROM public.product_availability WHERE product_id = p_id
$$;
CREATE FUNCTION t.no() RETURNS text LANGUAGE sql IMMUTABLE AS $$
    SELECT 'product_unavailable: Paquete Alas K cannot be ordered right now'::text
$$;

SELECT is(t.try(t.pk(9915, 1)) || t.av(9915), 't|available|-', 'every cut available: the package sells');
UPDATE public.products SET availability = 'out_until_notice' WHERE id = 9914;
SELECT is(t.try(t.pk(9915, 1)), t.no(), 'a cut out until notice: the package is not charged');
SELECT is(t.av(9915), 'f|out_until_notice|-', 'and the view says why');
SELECT is(t.try(t.kg(9902, 1)) || t.av(9902), 't|available|-', 'another cut of the package sells on its own');
SELECT is(t.av(9914), 'f|out_until_notice|-', 'an ordinary product reads as before');
SELECT is(t.try(t.kg(9914, 1)), 'product_unavailable: Alas K cannot be ordered right now', 'and is refused as before');
UPDATE public.products SET availability = 'available_from', available_from = now() + interval '2 hours' WHERE id = 9914;
UPDATE public.products SET availability = 'available_from', available_from = now() + interval '5 hours' WHERE id = 9902;
SELECT is(t.try(t.pk(9915, 1)), t.no(), 'a cut available from later: the package is not charged');
SELECT is(t.av(9915), 'f|available_from|5', 'from the latest of its cuts');
UPDATE public.products SET availability = 'out_until_notice', available_from = NULL WHERE id = 9902;
SELECT is(t.av(9915), 'f|out_until_notice|-', 'out until notice wins over a time');
UPDATE public.products SET availability = 'available', available_from = NULL WHERE id = 9902;
UPDATE public.products SET available_from = now() - interval '1 hour' WHERE id = 9914;
SELECT is(t.try(t.pk(9915, 1)) || t.av(9915), 't|available|-', 'a time that already passed is accepted');
UPDATE public.products SET availability = 'available', available_from = NULL, is_active = false WHERE id = 9914;
SELECT is(t.try(t.pk(9915, 1)), t.no(), 'an inactive cut: the package is not charged');
SELECT is(t.av(9915), 'f|out_until_notice|-', 'and reads as out until notice');
SELECT is((SELECT count(*) FROM public.product_availability WHERE product_id = 9914), 0::bigint,
          'the inactive product itself stays out of the view');
SELECT is(t.privs('anon', 'product_availability') || '|' || t.privs('authenticated', 'product_availability')
          || '|' || t.privs('django', 'product_availability'), 'SELECT|SELECT|SELECT', 'the view keeps its grants');
SELECT ok(NOT t.can_exec('anon', '_checkout_attempt_availability()')
          AND NOT t.can_exec('authenticated', '_checkout_attempt_availability()'), 'the trigger function stays closed');

-- ---------------------------------------------------------------- the unit of a cut inside a package
SELECT t.mk_stocked(9920, 'Salchicha U', 90, 'piece', 20);
SELECT t.mk_product(9921, 'Paquete U', 930, 'package', ARRAY['pieces']);
INSERT INTO public.packages (product_id) VALUES (9921);
INSERT INTO public.package_items (package_id, product_id, amount, unit) VALUES (9921, 9920, 2, 'piece');
-- What Product.save() writes when «El precio es» changes (backend/inventory/models.py).
CREATE FUNCTION t.to_unit(p_id int, p_unit text) RETURNS text LANGUAGE sql AS $$
    SELECT t.code(format('UPDATE public.products SET price_unit = %L, stock_unit = %L, sale_modes = %L WHERE id = %s',
                         p_unit, p_unit, CASE p_unit WHEN 'kg' THEN ARRAY['money', 'weight'] ELSE ARRAY['pieces'] END, p_id))
$$;
SELECT is(t.to_unit(9920, 'kg'), 'product_in_package', 'a cut counted by the piece inside a package cannot turn into kilos');
SELECT is(t.to_unit(9914, 'piece'), 'product_in_package', 'nor one counted in kilos into pieces');
SELECT is(t.code('UPDATE public.products SET price_per_kg = 95, stock_unit = stock_unit WHERE id = 9920'), '',
          'the rest of its data can change');
SELECT t.paid('unit', t.pk(9921, 1));
SELECT is(t.moves(t.o('unit')) || '|' || t.owed(t.o('unit')) || '|' || t.batch(t.o('unit')), '9920:-2.000:sale:-||false',
          'a paid package takes its two pieces and owes nothing');
SELECT t.staff('unit2', '[{"product_id": 9921, "mode": "pieces", "amount": "1"}]');
SELECT is(t.to_status(t.o('unit2'), 'confirmed'), '', 'and the counter can confirm it');
DELETE FROM public.package_items WHERE product_id = 9920;
SELECT is(t.to_unit(9920, 'kg'), '', 'out of the package it changes as before');

SELECT is(t.gaps(), 0::bigint, 'the ledger of every product still adds up');
SELECT * FROM finish();
ROLLBACK;
