-- buscar_cuenta_por_telefono (migration 20261212000001_buscar_cuenta_por_telefono.sql).
-- public.find_account_by_phone(text) -> table(account_id uuid, masked_name text): django only; no
-- row for no match, short input, or a phone shared by two profiles. The name is masked inside.

BEGIN;
SELECT * FROM no_plan();

-- Runs one statement as the django role and returns its single value as text. Same helper as
-- en_camino.sql: it is created inside this transaction and rolled back with it.
CREATE FUNCTION t.djv(p_sql text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    EXECUTE p_sql INTO v;
    PERFORM t.reset();
    RETURN v;
END $$;

SELECT t.mk_user('00000000-0000-0000-0000-00000000d101', 'Maria Castillo');
SELECT t.mk_user('00000000-0000-0000-0000-00000000d102', 'Telefono Dos');
SELECT t.mk_user('00000000-0000-0000-0000-00000000d103', 'Telefono Tres');
SELECT t.mk_user('00000000-0000-0000-0000-00000000d104', 'Ana');
SELECT t.mk_user('00000000-0000-0000-0000-00000000d105', 'Blanco');
UPDATE public.profiles SET phone = '4441110001' WHERE id = '00000000-0000-0000-0000-00000000d101';
UPDATE public.profiles SET phone = '4441110002' WHERE id = '00000000-0000-0000-0000-00000000d102';
UPDATE public.profiles SET phone = '4441110002' WHERE id = '00000000-0000-0000-0000-00000000d103';
UPDATE public.profiles SET phone = '4441110004' WHERE id = '00000000-0000-0000-0000-00000000d104';
UPDATE public.profiles SET phone = '4441110005', full_name = '   ' WHERE id = '00000000-0000-0000-0000-00000000d105';

SELECT is(t.djv($$SELECT account_id::text FROM public.find_account_by_phone('4441110001')$$),
    '00000000-0000-0000-0000-00000000d101', 'a found phone returns the account id');
SELECT is(t.djv($$SELECT account_id::text FROM public.find_account_by_phone('4449990000')$$),
    NULL, 'a missing phone returns no row');
SELECT is(t.djv($$SELECT account_id::text FROM public.find_account_by_phone('4441110002')$$),
    NULL, 'a phone shared by two profiles returns no row');
SELECT is(t.djv($$SELECT account_id::text FROM public.find_account_by_phone('+52 (444) 111-0001')$$),
    '00000000-0000-0000-0000-00000000d101', 'a formatted input is normalized to 10 digits');
SELECT is(t.djv($$SELECT account_id::text FROM public.find_account_by_phone('12345')$$),
    NULL, 'a short input returns no row');
SELECT is(t.djv($$SELECT account_id::text FROM public.find_account_by_phone(NULL)$$),
    NULL, 'a NULL input returns no row');

SELECT is(t.djv($$SELECT masked_name FROM public.find_account_by_phone('4441110001')$$),
    'Ma*** C.', 'the mask is two characters of the first word, ***, and the initial of the second');
SELECT isnt(t.djv($$SELECT masked_name FROM public.find_account_by_phone('4441110001')$$),
    (SELECT full_name FROM public.profiles WHERE id = '00000000-0000-0000-0000-00000000d101'),
    'masked_name never equals full_name');
SELECT is(t.djv($$SELECT masked_name FROM public.find_account_by_phone('4441110004')$$),
    'An***', 'a one-word name has no initial');
SELECT is(t.djv($$SELECT (masked_name IS NULL)::text FROM public.find_account_by_phone('4441110005')$$),
    'true', 'a blank name gives a NULL mask (not confirmable)');
SELECT is(t.djv($$SELECT account_id::text FROM public.find_account_by_phone('4441110005')$$),
    '00000000-0000-0000-0000-00000000d105', 'a blank name still returns the account id');

SELECT is(t.code($$SELECT t.as_anon(); SELECT * FROM public.find_account_by_phone('4441110001')$$),
    '42501', 'anon cannot execute it');
SELECT is(t.code($$SELECT t.as_user('00000000-0000-0000-0000-00000000d101'); SELECT * FROM public.find_account_by_phone('4441110001')$$),
    '42501', 'authenticated cannot execute it');

-- verifier probes
SELECT is(has_function_privilege('anon', 'public.find_account_by_phone(text)', 'EXECUTE'), false, 'probe: anon has no EXECUTE');
SELECT is(has_function_privilege('authenticated', 'public.find_account_by_phone(text)', 'EXECUTE'), false, 'probe: authenticated has no EXECUTE');
SELECT is(has_function_privilege('django', 'public.find_account_by_phone(text)', 'EXECUTE'), true, 'probe: django has EXECUTE');
SELECT is((SELECT count(*)::int FROM pg_proc p, aclexplode(p.proacl) a WHERE p.oid = 'public.find_account_by_phone(text)'::regprocedure AND a.grantee = 0), 0, 'probe: PUBLIC has no grant');
SELECT is((SELECT prosecdef FROM pg_proc WHERE oid = 'public.find_account_by_phone(text)'::regprocedure), true, 'probe: security definer');
SELECT is((SELECT proconfig FROM pg_proc WHERE oid = 'public.find_account_by_phone(text)'::regprocedure), ARRAY['search_path=""'], 'probe: search_path is empty');
SELECT is(has_function_privilege('service_role', 'public.find_account_by_phone(text)', 'EXECUTE'), false, 'probe: service_role has no EXECUTE (django only)');
SELECT t.mk_user('00000000-0000-0000-0000-00000000d109', 'Vecino');
SELECT t.as_user('00000000-0000-0000-0000-00000000d109');
UPDATE public.profiles SET phone = '4441110009' WHERE id = '00000000-0000-0000-0000-00000000d109';
SELECT t.reset();
SELECT is((SELECT phone FROM public.profiles WHERE id = '00000000-0000-0000-0000-00000000d109'), '4441110009', 'probe: a customer can put any phone on their own profile');

SELECT * FROM finish();
ROLLBACK;
