-- precio_fijo_por_tamano (migration 20261129000001_precio_fijo_por_tamano.sql): a standard size
-- gets a label and, optionally, a fixed price (S13 of odd/tasks/rediseno-moderno.md).
--
-- Eduardo, 2026-11-30: "mi hermana desde el panel estandariza precios por pieza dando una pieza en
-- tal precio y en tal peso". Engram #3368 S13: "una pieza de tal gramaje cuesta tanto".
--
-- WRITTEN, NOT RUN. Docker is paused and nobody has applied the migration, so no assertion below
-- has been observed passing or failing. Eduardo runs it on the work database only
-- (comercio_v1_test, see correr.sh), never on the shared or the remote project.
--
-- What the database owns, and what it does not. The database stores the two new columns and refuses
-- a price that is not a positive finite amount. The CHARGED price of a size is computed by the
-- server in Python (backend/inventory/pricing.py `size_price`, used by
-- backend/ventas/checkout_total.py): no SQL function reads product_sizes (grep of
-- supabase/migrations: only 20261124000001 names it), so there is no SQL quote path to test. The
-- two quote rules (a fixed price is charged exactly; without one, grams x $/kg at the rounding
-- step) belong in backend/inventory/test_pricing.py (the fixed-price rule is not there yet), and this file pins the data those rules
-- read: that the fixed price comes back to the cent as it was written, that a size without one is
-- NULL (so the derived price still applies) and that the access to the table did not move.
--
-- Covers: the shape of both columns; NULL by default (existing rows keep their derived price); a
-- fixed price kept to the cent; a label of 40 characters accepted, 41 and an empty or blank one refused; a fixed price of
-- 0, a negative one and NaN refused, one cent accepted, an overflow refused; the old constraints
-- still holding; RLS still enabled with the same three policies; the same privileges for anon,
-- authenticated and django; what anon, a customer who is not an admin, an admin and django can
-- read and write.
--
-- Needs the helpers of ayudas.sql, the comercio-v1 migrations, 20261124000001 and this migration.
-- Products (ids 9000+): 9561 Rib Eye CAB 779/kg.
--
-- Wiring with correr.sh: named after the migration without its timestamp, and the migration ends
-- with a `-- DOWN` block that refuses to run while any row holds a label or a fixed price.

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_user('00000000-0000-0000-0000-0000000000f1', 'Duena', true);
SELECT t.mk_user('00000000-0000-0000-0000-0000000000f2', 'Cliente Ajeno');
SELECT t.mk_product(9561, 'Rib Eye CAB', 779, 'kg', ARRAY['money', 'weight', 'pieces']);

-- 340 g without a fixed price (derived: 340 g x 779 = 264.86, 265 at a step of 1.00),
-- 500 g with a fixed price of 350.00 and a label, 700 g inactive with a fixed price.
INSERT INTO public.product_sizes (product_id, grams, rounding_step, is_active, label, fixed_price) VALUES
    (9561, 340, 1.00, true,  NULL,           NULL),
    (9561, 500, 1.00, true,  'Pieza chica',  350.00),
    (9561, 700, 0.50, false, 'Pieza grande', 480.50);

-- ================================================================ shape
SELECT is(t.col('product_sizes', 'label'), 'text|NULL|', 'product_sizes.label is nullable text with no default');
SELECT is(t.col('product_sizes', 'fixed_price'), 'numeric(10,2)|NULL|',
          'product_sizes.fixed_price is numeric(10,2), nullable, no default: money is never a float');
SELECT is(t.col('product_sizes', 'rounding_step'), 'numeric(4,2)|NOT NULL|1.00', 'rounding_step did not change');
SELECT is((SELECT count(*) FROM public.product_sizes WHERE fixed_price IS NULL AND label IS NULL), 1::bigint,
          'a size created without them has NULL, so its price stays the derived one');
SELECT unalike(obj_description('public.product_sizes'::regclass, 'pg_class'), '%no se guarda.', 'the table comment no longer says the price is never stored');
SELECT matches(obj_description('public.product_sizes'::regclass, 'pg_class'), 'fixed_price', 'it says the price is the fixed_price when there is one');

-- ================================================================ the stored price is exactly what was written
SELECT is((SELECT fixed_price FROM public.product_sizes WHERE product_id = 9561 AND grams = 500), 350.00::numeric(10,2),
          'a fixed price of 350.00 is stored as 350.00');
SELECT is((SELECT fixed_price::text FROM public.product_sizes WHERE product_id = 9561 AND grams = 700), '480.50',
          'it keeps its cents: 480.50, not 480.5 and not a float');
SELECT is((SELECT fixed_price::text FROM public.product_sizes WHERE product_id = 9561 AND grams = 500), '350.00',
          'it is not rounded to the rounding_step of its size: 350.00 stays 350.00');

-- ================================================================ constraints
SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, fixed_price) VALUES (9561, 800, 0)$$), '23514',
          'a fixed price of 0 is refused');
SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, fixed_price) VALUES (9561, 800, -1.00)$$), '23514',
          'a negative fixed price is refused');
SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, fixed_price) VALUES (9561, 800, 'NaN')$$), '23514',
          'a fixed price of NaN is refused');
SELECT is(t.code($$UPDATE public.product_sizes SET fixed_price = 0 WHERE product_id = 9561 AND grams = 500$$), '23514',
          'updating a fixed price to 0 is refused');
SELECT is(t.code($$UPDATE public.product_sizes SET fixed_price = -5 WHERE product_id = 9561 AND grams = 500$$), '23514',
          'updating a fixed price to a negative one is refused');
SELECT is((SELECT fixed_price FROM public.product_sizes WHERE product_id = 9561 AND grams = 500), 350.00::numeric(10,2),
          'a refused update left the stored price untouched');
SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, fixed_price) VALUES (9561, 800, 0.01)$$), '',
          'the smallest positive price, one cent, is accepted');
SELECT is((SELECT fixed_price::text FROM public.product_sizes WHERE product_id = 9561 AND grams = 800), '0.01', 'and is kept');
SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, fixed_price) VALUES (9561, 900, 99999999.99)$$), '',
          'the largest numeric(10,2) price is accepted');
SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, fixed_price) VALUES (9561, 1000, 100000000.00)$$), '22003',
          'one more digit overflows numeric(10,2): 22003');
SELECT is(t.code($$UPDATE public.product_sizes SET fixed_price = NULL WHERE product_id = 9561 AND grams = 500$$), '',
          'a fixed price can be removed: NULL puts the size back on its derived price');
SELECT is((SELECT fixed_price IS NULL FROM public.product_sizes WHERE product_id = 9561 AND grams = 500), true, 'and it is NULL');
UPDATE public.product_sizes SET fixed_price = 350.00 WHERE product_id = 9561 AND grams = 500;

SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, label) VALUES (9561, 1100, repeat('a', 40))$$), '',
          'a label of 40 characters is accepted');
SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, label) VALUES (9561, 1200, repeat('a', 41))$$), '23514',
          'a label of 41 characters is refused');
SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, label) VALUES (9561, 1300, repeat('ñ', 40))$$), '',
          '40 multibyte characters are accepted: the limit counts characters, not bytes');
SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, label) VALUES (9561, 1250, '')$$), '23514',
          'an empty label is refused: NULL means no label');
SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, label) VALUES (9561, 1260, '   ')$$), '23514',
          'a label of only spaces is refused');
SELECT is(t.code($$UPDATE public.product_sizes SET label = '' WHERE product_id = 9561 AND grams = 500$$), '23514',
          'updating a label to an empty one is refused');
SELECT is(t.code($$UPDATE public.product_sizes SET label = NULL WHERE product_id = 9561 AND grams = 340$$), '',
          'a label of NULL is accepted');
SELECT is(t.code($$UPDATE public.product_sizes SET label = repeat('b', 41) WHERE product_id = 9561 AND grams = 500$$), '23514',
          'updating a label to 41 characters is refused');

-- The rules of the old columns still hold when a fixed price is present.
SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, rounding_step, fixed_price) VALUES (9561, 1400, 0.25, 100)$$), '23514',
          'a rounding_step outside the four allowed is still refused with a fixed price');
SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, fixed_price) VALUES (9561, 500, 100)$$), '23505',
          'one size per weight is still unique: a second 500 g is refused');

-- Remove what the constraint checks above created, so the counts below are the fixture's.
DELETE FROM public.product_sizes WHERE product_id = 9561 AND grams NOT IN (340, 500, 700);

-- ================================================================ RLS and privileges did not move
SELECT is((SELECT c.relrowsecurity FROM pg_class c WHERE c.oid = 'public.product_sizes'::regclass), true,
          'product_sizes still has RLS enabled');
SELECT is((SELECT array_agg(p.policyname::text ORDER BY p.policyname) FROM pg_policies p WHERE p.schemaname = 'public' AND p.tablename = 'product_sizes'),
          ARRAY['product_sizes_admin_all', 'product_sizes_django_all', 'product_sizes_select_active'], 'with the same three policies');
SELECT is(t.privs('anon', 'product_sizes'), 'SELECT', 'anon only reads product_sizes');
SELECT is(t.privs('authenticated', 'product_sizes'), 'SELECT,INSERT,UPDATE,DELETE',
          'authenticated holds the same four privileges (the policy gates them)');
SELECT is(t.privs('django', 'product_sizes'), 'SELECT,INSERT,UPDATE,DELETE', 'django holds the same four privileges and no TRUNCATE');
SELECT is((SELECT count(*) FROM information_schema.column_privileges
            WHERE table_schema = 'public' AND table_name = 'product_sizes' AND column_name IN ('label', 'fixed_price')
              AND grantee = 'anon' AND privilege_type IN ('INSERT', 'UPDATE')),
          0::bigint, 'anon holds no write privilege on the new columns');

-- ================================================================ anon: reads the active sizes, writes nothing
SELECT t.as_anon();
SELECT is(t.n('product_sizes'), 2::bigint, 'anon sees the two active sizes and not the inactive one');
SELECT is((SELECT fixed_price::text FROM public.product_sizes WHERE grams = 500), '350.00',
          'anon reads the fixed price of an active size: prices are public');
SELECT is((SELECT label FROM public.product_sizes WHERE grams = 500), 'Pieza chica', 'and its label');
SELECT is((SELECT count(*) FROM public.product_sizes WHERE grams = 700), 0::bigint, 'the price of an inactive size stays hidden from anon');
SELECT is(t.code($$UPDATE public.product_sizes SET fixed_price = 1 WHERE grams = 500$$), '42501', 'anon cannot change a fixed price');
SELECT is(t.code($$UPDATE public.product_sizes SET label = 'x' WHERE grams = 500$$), '42501', 'anon cannot change a label');
SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, fixed_price) VALUES (9561, 1500, 10)$$), '42501',
          'anon cannot insert a size with a price');
SELECT t.reset();

-- ================================================================ a customer who is not an admin
SELECT t.as_user('00000000-0000-0000-0000-0000000000f2');
SELECT is(t.n('product_sizes'), 2::bigint, 'a customer sees only the active sizes');
SELECT is((SELECT fixed_price::text FROM public.product_sizes WHERE grams = 500), '350.00', 'and reads their fixed price');
UPDATE public.product_sizes SET fixed_price = 1.00, label = 'barato' WHERE grams = 500;
SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, fixed_price) VALUES (9561, 1500, 10)$$), '42501',
          'a customer cannot insert a size with a price: the policy refuses it');
SELECT t.reset();
SELECT is((SELECT fixed_price::text || '|' || label FROM public.product_sizes WHERE product_id = 9561 AND grams = 500), '350.00|Pieza chica',
          'a customer''s UPDATE touched 0 rows: the price and the label did not change');

-- ================================================================ an admin
SELECT t.as_user('00000000-0000-0000-0000-0000000000f1');
SELECT is(t.n('product_sizes'), 3::bigint, 'an admin also sees the inactive size');
SELECT is((SELECT fixed_price::text FROM public.product_sizes WHERE grams = 700), '480.50', 'and its price');
SELECT is(t.code($$UPDATE public.product_sizes SET fixed_price = 360.00, label = 'Pieza mediana' WHERE grams = 500$$), '',
          'an admin sets a price and a label');
SELECT is((SELECT fixed_price::text || '|' || label FROM public.product_sizes WHERE grams = 500), '360.00|Pieza mediana', 'and they are stored');
SELECT is(t.code($$UPDATE public.product_sizes SET fixed_price = 0 WHERE grams = 500$$), '23514', 'the admin is bound by the same CHECK');
SELECT is(t.code($$INSERT INTO public.product_sizes (product_id, grams, label, fixed_price) VALUES (9561, 1600, 'Pieza XL', 900.00)$$), '',
          'an admin creates a size with its label and price');
SELECT t.reset();

-- ================================================================ django
SELECT t.as_django();
SELECT is(t.n('product_sizes'), 4::bigint, 'django sees every size');
SELECT is(t.code($$UPDATE public.product_sizes SET fixed_price = 365.00 WHERE grams = 500$$), '', 'django sets a fixed price');
SELECT is(t.code($$UPDATE public.product_sizes SET fixed_price = -1 WHERE grams = 500$$), '23514', 'django is bound by the same CHECK');
SELECT is(t.code($$UPDATE public.product_sizes SET fixed_price = NULL, label = NULL WHERE grams = 1600$$), '',
          'django clears both: the size goes back to its derived price');
SELECT t.reset();

SELECT * FROM finish();
ROLLBACK;
