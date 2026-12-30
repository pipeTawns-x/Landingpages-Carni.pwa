-- proveedores (migration 20261230000003_proveedores.sql).
--
-- A supplier is written once, however it is typed; a purchase says which one it was; correcting the
-- name corrects every purchase, and two that were the same become one without losing any.

BEGIN;
SELECT * FROM no_plan();

CREATE TEMP TABLE ids AS
SELECT t.mk_user('00000000-0000-4000-8000-0000000093a1', 'Rosario de prueba', true) AS duena,
       t.mk_user('00000000-0000-4000-8000-0000000093b1', 'Clienta de prueba') AS clienta;
GRANT SELECT ON ids TO authenticated, django;
SELECT t.mk_product(9301, 'Pierna de prueba', 120);
SELECT t.mk_product(9302, 'Costilla de prueba', 95);
CREATE FUNCTION pg_temp.de(p_lot bigint) RETURNS text LANGUAGE sql AS $$
    SELECT s.name FROM public.purchase_lots AS l INNER JOIN public.suppliers AS s ON s.id = l.supplier_id WHERE l.id = p_lot;
$$;
CREATE FUNCTION pg_temp.cuantos(p_name text) RETURNS int LANGUAGE sql AS $$
    SELECT count(*)::int FROM public.suppliers WHERE public.clean_text(name) LIKE public.clean_text(p_name) || '%';
$$;

-- ---------------------------------------------------------------- shape and privileges
SELECT is(t.col('suppliers', 'name'), 'text|NOT NULL|', 'a supplier has a name');
SELECT is((SELECT identity_generation FROM information_schema.columns
           WHERE table_schema = 'public' AND table_name = 'suppliers' AND column_name = 'id'), 'ALWAYS', 'and a number nobody chooses');
SELECT is(t.col('purchase_lots', 'supplier_id'), 'bigint|NULL|', 'a purchase says which one, or none');
SELECT is(t.col('purchase_lots', 'supplier'), NULL, 'and no longer carries the text');
SELECT is((SELECT confdeltype::text FROM pg_constraint WHERE conname = 'purchase_lots_supplier_id_fkey'), 'r',
          'a supplier with purchases cannot be deleted');
SELECT is(t.privs('anon', 'suppliers'), '', 'a visitor reads no supplier');
SELECT is(t.privs('authenticated', 'suppliers'), 'SELECT', 'a signed-in account can only read, and row by row');
SELECT is(t.privs('django', 'suppliers'), 'SELECT', 'Django reads them and writes none by hand');
SELECT ok(t.can_exec('django', f), 'Django calls ' || f)
FROM unnest(ARRAY['set_lot_supplier(bigint, text)', 'rename_supplier(bigint, text)']) AS f;
SELECT ok(NOT t.can_exec(r, f), r || ' does not call ' || f)
FROM unnest(ARRAY['anon', 'authenticated', 'service_role']) AS r,
     unnest(ARRAY['set_lot_supplier(bigint, text)', 'rename_supplier(bigint, text)']) AS f;

-- ---------------------------------------------------------------- a purchase with its supplier
SELECT t.as_django();
CREATE TEMP TABLE compras AS
SELECT public.register_source_entry(9301, 10, 800, 'Rastro de Prueba') AS primera,
       public.register_source_entry(9302, 4, 300, '  rástro   DE prueba ') AS otra_vez,
       public.register_source_entry(9301, 5, 390, 'Rastro de Preuba') AS mal_escrita,
       public.register_source_entry(9302, 2, 140, '   ') AS sin_nombre;
SELECT t.reset();
SELECT is(pg_temp.de(primera), 'Rastro de Prueba', 'the purchase keeps its supplier') FROM compras;
SELECT is(pg_temp.de(otra_vez), 'Rastro de Prueba', 'typed with other capitals, accents and spaces it is the same one') FROM compras;
SELECT is(pg_temp.de(sin_nombre), NULL, 'a purchase can go without one') FROM compras;
SELECT is(pg_temp.cuantos('Rastro de P'), 2, 'only the misspelled one is another supplier');
SELECT is((SELECT stock FROM public.products WHERE id = 9301), 15.000::numeric, 'and the stock went up as always');

SELECT t.as_django();
SELECT is(t.code($$SELECT public.register_source_entry(9301, 1, 80, repeat('x', 121))$$), 'invalid_supplier', 'a name has a limit');
SELECT is(t.code($$SELECT public.set_lot_supplier(-1, 'Rastro de Prueba')$$), 'lot_not_found', 'a supplier goes on a purchase that exists');
SELECT is(t.code($$INSERT INTO public.suppliers (name) VALUES ('A mano')$$), '42501', 'Django does not write one by hand');
SELECT t.reset();
SELECT is((SELECT stock FROM public.products WHERE id = 9301), 15.000::numeric, 'a refused purchase leaves the stock as it was');
SELECT is(t.code($$DELETE FROM public.suppliers WHERE name = 'Rastro de Prueba'$$), '23503', 'one with purchases stays');

-- ---------------------------------------------------------------- correcting a name
SELECT t.as_django();
SELECT is((SELECT public.rename_supplier(s.id, 'Rastro de la Prueba') = s.id FROM public.suppliers AS s WHERE s.name = 'Rastro de Prueba'),
          true, 'a corrected supplier is still the same one');
SELECT t.reset();
SELECT is(pg_temp.de(primera) || ' · ' || pg_temp.de(otra_vez), 'Rastro de la Prueba · Rastro de la Prueba', 'and so are all its purchases') FROM compras;

SELECT t.as_django();
SELECT is((SELECT public.rename_supplier(malo.id, 'rastro de la prueba') = bueno.id
           FROM public.suppliers AS malo, public.suppliers AS bueno
           WHERE malo.name = 'Rastro de Preuba' AND bueno.name = 'Rastro de la Prueba'), true, 'given the name of another one, the two become that one');
SELECT is(t.code($$SELECT public.rename_supplier(-1, 'Nadie')$$), 'supplier_not_found', 'one that does not exist is not corrected');
SELECT is(t.code($$SELECT public.rename_supplier(1, '  ')$$), 'invalid_supplier', 'nobody is left without a name');
SELECT t.reset();
SELECT is(pg_temp.de(mal_escrita), 'Rastro de la Prueba', 'the misspelled purchase changed hands') FROM compras;
SELECT is(pg_temp.cuantos('Rastro de P'), 0, 'the misspelled one is gone');
SELECT is((SELECT count(*)::int || ' · ' || sum(l.total_cost) FROM public.purchase_lots AS l, compras
           WHERE l.id IN (primera, otra_vez, mal_escrita, sin_nombre)), '4 · 1630.00', 'and no purchase was lost');

-- ---------------------------------------------------------------- who sees them
SELECT t.as_user(clienta) FROM ids;
SELECT is((SELECT count(*)::int FROM public.suppliers), 0, 'a customer sees no supplier');
SELECT t.reset();
SELECT t.as_user(duena) FROM ids;
SELECT cmp_ok((SELECT count(*)::int FROM public.suppliers), '>', 0, 'the administrator sees them');
SELECT t.reset();

SELECT * FROM finish();
ROLLBACK;
