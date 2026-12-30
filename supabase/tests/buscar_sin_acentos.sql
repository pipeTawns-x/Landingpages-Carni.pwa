-- buscar_sin_acentos (migration 20261230000001_buscar_sin_acentos.sql).
--
-- The same text with or without accents, capitals or spaces at its ends compares as equal, and
-- only the backend may call the function.

BEGIN;
SELECT * FROM no_plan();

SELECT is(public.clean_text('  Carbón de Mezquite '), 'CARBON DE MEZQUITE', 'no spaces at the ends, no accents, in capitals');
SELECT is(public.clean_text('PIÑA güera'), 'PINA GUERA', 'ñ counts as n and ü as u');
SELECT is(public.clean_text(U&'Carbo\0301n'), 'CARBON', 'an accent written apart from its letter goes away too');
SELECT is(public.clean_text('T-Bone 50%'), 'T-BONE 50%', 'signs and numbers stay');
SELECT is(public.clean_text(''), '', 'an empty text stays empty');
SELECT is(public.clean_text(NULL), NULL, 'and what has no text has none');
SELECT is((SELECT count(*)::int FROM public.products WHERE public.clean_text(name) LIKE '%' || public.clean_text('jamón') || '%'),
          (SELECT count(*)::int FROM public.products WHERE public.clean_text(name) LIKE '%JAMON%'), 'both sides go through the same rule');
SELECT is((SELECT provolatile::text FROM pg_proc WHERE oid = 'public.clean_text(text)'::regprocedure), 'i', 'the same text always gives the same answer, so it can be indexed');
SELECT ok(has_function_privilege('django', 'public.clean_text(text)', 'EXECUTE'), 'the backend calls it');
SELECT ok(NOT has_function_privilege('anon', 'public.clean_text(text)', 'EXECUTE'), 'a visitor of the public API does not');
SELECT ok(NOT has_function_privilege('authenticated', 'public.clean_text(text)', 'EXECUTE'), 'nor does a customer');

SELECT * FROM finish();
ROLLBACK;
