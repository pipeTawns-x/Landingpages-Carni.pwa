-- cuenta_compras (migration 20261229000001_cuenta_compras.sql): two views for django only, which
-- account owns each order and the masked phone of each account.

BEGIN;
SELECT * FROM no_plan();

-- Runs one statement as the django role and returns its single value as text. It is created inside
-- this transaction and rolled back with it.
CREATE FUNCTION t.djv(p_sql text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    EXECUTE p_sql INTO v;
    PERFORM t.reset();
    RETURN v;
END $$;

SELECT t.mk_user('00000000-0000-0000-0000-00000000e101', 'Ana Cuenta');
SELECT t.mk_user('00000000-0000-0000-0000-00000000e102', 'Carla Cuenta');
UPDATE public.profiles SET phone = '4441234567' WHERE id = '00000000-0000-0000-0000-00000000e101';
UPDATE public.profiles SET phone = '12345abcde' WHERE id = '00000000-0000-0000-0000-00000000e102';

INSERT INTO public.orders (id, user_id, delivery_type)
VALUES ('00000000-0000-0000-0000-0000000000e1', '00000000-0000-0000-0000-00000000e101', 'pickup');
INSERT INTO public.orders (id, user_id, delivery_type, customer_name, customer_phone)
VALUES ('00000000-0000-0000-0000-0000000000e2', NULL, 'pickup', 'Visita', '4440000000');

SELECT is(
    t.djv($q$SELECT account_id FROM public.panel_order_accounts
             WHERE order_id = '00000000-0000-0000-0000-0000000000e1'$q$),
    '00000000-0000-0000-0000-00000000e101',
    'django reads which account an order belongs to');
SELECT is(
    t.djv($q$SELECT count(*) FROM public.panel_order_accounts
             WHERE order_id = '00000000-0000-0000-0000-0000000000e2'$q$),
    '0', 'an order without an account belongs to nobody');
SELECT is(
    t.djv($q$SELECT phone_masked FROM public.panel_account_phones
             WHERE account_id = '00000000-0000-0000-0000-00000000e101'$q$),
    '********67', 'the phone leaves the database with its last two digits only');
SELECT is(
    t.djv($q$SELECT coalesce(phone_masked, 'none') FROM public.panel_account_phones
             WHERE account_id = '00000000-0000-0000-0000-00000000e102'$q$),
    'none', 'a phone without ten digits shows nothing');

SELECT ok(
    NOT has_table_privilege(r.rol, v.vista, 'SELECT, INSERT, UPDATE, DELETE'),
    format('%s cannot touch %s', r.rol, v.vista))
FROM unnest(ARRAY['anon', 'authenticated', 'service_role']) AS r(rol),
     unnest(ARRAY['public.panel_order_accounts', 'public.panel_account_phones']) AS v(vista);
SELECT ok(
    NOT has_table_privilege('django', v.vista, 'INSERT, UPDATE, DELETE'),
    format('django only reads %s', v.vista))
FROM unnest(ARRAY['public.panel_order_accounts', 'public.panel_account_phones']) AS v(vista);
SELECT ok(
    NOT has_column_privilege('django', 'public.profiles', 'phone', 'SELECT'),
    'django still cannot read the whole phone');

SELECT * FROM finish();
ROLLBACK;
