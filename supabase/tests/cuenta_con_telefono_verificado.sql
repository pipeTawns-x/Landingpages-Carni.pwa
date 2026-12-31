-- cuenta_con_telefono_verificado (migration 20261231000001_cuenta_con_telefono_verificado.sql).
-- public.find_verified_account_by_phone(text) -> table(account_id uuid, masked_name text): django
-- only; a row only for the account that proved the phone with the code of its SMS.

BEGIN;
SELECT * FROM no_plan();

-- Runs one statement as the django role and returns its single value as text. Same helper as
-- buscar_cuenta_por_telefono.sql: created inside this transaction and rolled back with it.
CREATE FUNCTION t.djv(p_sql text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    EXECUTE p_sql INTO v;
    PERFORM t.reset();
    RETURN v;
END $$;

SELECT t.mk_user('00000000-0000-0000-0000-00000000e101', 'Marta Salinas');
SELECT t.mk_user('00000000-0000-0000-0000-00000000e102', 'Marta Impostora');
SELECT t.mk_user('00000000-0000-0000-0000-00000000e103', 'Beto Salas');
SELECT t.mk_user('00000000-0000-0000-0000-00000000e104', 'Otro Pais');
SELECT t.mk_user('00000000-0000-0000-0000-00000000e105', 'Blanco');
SELECT t.mk_user('00000000-0000-0000-0000-00000000e106', 'Luis');
-- Marta and Luis typed their code; Beto asked for it and never typed it; the fourth proved the same
-- ten digits in another country; the fifth has no name to confirm.
UPDATE auth.users SET phone = '524441110001', phone_confirmed_at = now() WHERE id = '00000000-0000-0000-0000-00000000e101';
UPDATE auth.users SET phone = '524441110003' WHERE id = '00000000-0000-0000-0000-00000000e103';
UPDATE auth.users SET phone = '14441110004', phone_confirmed_at = now() WHERE id = '00000000-0000-0000-0000-00000000e104';
UPDATE auth.users SET phone = '524441110005', phone_confirmed_at = now() WHERE id = '00000000-0000-0000-0000-00000000e105';
UPDATE auth.users SET phone = '524441110006', phone_confirmed_at = now() WHERE id = '00000000-0000-0000-0000-00000000e106';
UPDATE public.profiles SET full_name = '   ' WHERE id = '00000000-0000-0000-0000-00000000e105';
UPDATE public.profiles SET phone = '4441110002' WHERE id = '00000000-0000-0000-0000-00000000e102';
UPDATE public.profiles SET phone = '4441110003' WHERE id = '00000000-0000-0000-0000-00000000e103';

SELECT is(t.djv($$SELECT account_id::text FROM public.find_verified_account_by_phone('4441110001')$$),
    '00000000-0000-0000-0000-00000000e101', 'who typed the code of the phone is found');
SELECT is(t.djv($$SELECT masked_name FROM public.find_verified_account_by_phone('4441110001')$$),
    'Ma*** S.', 'the name leaves masked');
SELECT is(t.djv($$SELECT masked_name FROM public.find_verified_account_by_phone('4441110006')$$),
    'Lu***', 'a one-word name has no initial');
SELECT is(t.djv($$SELECT account_id::text FROM public.find_verified_account_by_phone('+52 (444) 111-0001')$$),
    '00000000-0000-0000-0000-00000000e101', 'a formatted input is normalized to 10 digits');

SELECT is(t.djv($$SELECT account_id::text FROM public.find_account_by_phone('4441110002')$$),
    '00000000-0000-0000-0000-00000000e102', 'probe: the door of the cashier does find who only wrote it');
SELECT is(t.djv($$SELECT account_id::text FROM public.find_verified_account_by_phone('4441110002')$$),
    NULL, 'a phone that was only written in a profile finds nobody');
SELECT is(t.djv($$SELECT account_id::text FROM public.find_verified_account_by_phone('4441110003')$$),
    NULL, 'a phone whose code was never typed finds nobody');
SELECT is(t.djv($$SELECT account_id::text FROM public.find_verified_account_by_phone('4441110004')$$),
    NULL, 'the same ten digits in another country find nobody');
SELECT is(t.djv($$SELECT account_id::text FROM public.find_verified_account_by_phone('4441110005')$$),
    NULL, 'an account with no name to confirm is not offered');
SELECT is(t.djv($$SELECT account_id::text FROM public.find_verified_account_by_phone('12345')$$),
    NULL, 'a short input returns no row');
SELECT is(t.djv($$SELECT account_id::text FROM public.find_verified_account_by_phone(NULL)$$),
    NULL, 'a NULL input returns no row');

-- Somebody writes Marta's phone in their own profile, which they may do.
SELECT t.as_user('00000000-0000-0000-0000-00000000e102');
UPDATE public.profiles SET phone = '4441110001' WHERE id = '00000000-0000-0000-0000-00000000e102';
SELECT t.reset();
SELECT is(t.djv($$SELECT account_id::text FROM public.find_verified_account_by_phone('4441110001')$$),
    '00000000-0000-0000-0000-00000000e101', 'writing the phone of another person neither takes nor hides it');

SELECT is(t.code($$SELECT t.as_anon(); SELECT * FROM public.find_verified_account_by_phone('4441110001')$$),
    '42501', 'anon cannot execute it');
SELECT is(t.code($$SELECT t.as_user('00000000-0000-0000-0000-00000000e102'); SELECT * FROM public.find_verified_account_by_phone('4441110001')$$),
    '42501', 'authenticated cannot execute it');
SELECT is(has_function_privilege('service_role', 'public.find_verified_account_by_phone(text)', 'EXECUTE'), false, 'service_role has no EXECUTE (django only)');
SELECT is(has_function_privilege('django', 'public.find_verified_account_by_phone(text)', 'EXECUTE'), true, 'django has EXECUTE');
SELECT is((SELECT count(*)::int FROM pg_proc p, aclexplode(p.proacl) a WHERE p.oid = 'public.find_verified_account_by_phone(text)'::regprocedure AND a.grantee = 0), 0, 'PUBLIC has no grant');
SELECT is((SELECT proconfig FROM pg_proc WHERE oid = 'public.find_verified_account_by_phone(text)'::regprocedure), ARRAY['search_path=""'], 'search_path is empty');

SELECT * FROM finish();
ROLLBACK;
