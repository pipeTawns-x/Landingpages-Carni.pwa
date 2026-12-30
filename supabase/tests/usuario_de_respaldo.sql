-- usuario_de_respaldo (migration 20261230000002_usuario_de_respaldo.sql).
--
-- The user of the backup reads every row of every table and changes none, not even through a
-- function that runs with its owner's permissions. The public API keeps what it could already call.

BEGIN;
SELECT * FROM no_plan();

CREATE TEMP TABLE tablas AS
SELECT c.oid
FROM pg_class AS c
INNER JOIN pg_namespace AS n ON n.oid = c.relnamespace
WHERE n.nspname IN ('public', 'django', 'auth') AND c.relkind IN ('r', 'p');

SELECT is((SELECT rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication FROM pg_roles WHERE rolname = 'respaldo'),
          false, 'it rules over nothing');
SELECT is((SELECT count(*)::int FROM tablas WHERE NOT has_table_privilege('respaldo', oid, 'SELECT')), 0, 'it reads every table');
SELECT is((SELECT count(*)::int FROM tablas WHERE has_table_privilege('respaldo', oid, 'INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER')),
          0, 'and has no permission to change any');
SELECT is((SELECT count(*)::int FROM unnest(ARRAY['public', 'django', 'auth']) AS s WHERE has_schema_privilege('respaldo', s, 'CREATE')),
          0, 'it creates nothing next to them');
SELECT is((SELECT array_agg(p.proname::text ORDER BY p.proname)
           FROM pg_proc AS p
           INNER JOIN pg_namespace AS n ON n.oid = p.pronamespace
           WHERE n.nspname IN ('public', 'django') AND p.prosecdef AND p.prorettype <> 'trigger'::regtype
             AND has_function_privilege('respaldo', p.oid, 'EXECUTE')),
          ARRAY['get_user_favorites', 'get_user_role', 'is_admin'],
          'of the functions with the owner''s permissions it can only call the three that read');
SELECT ok(has_function_privilege(r, f, 'EXECUTE'), r || ' still calls ' || f)
FROM unnest(ARRAY['authenticated', 'service_role']) AS r,
     unnest(ARRAY['public.update_order_status(uuid, text)', 'public.add_to_favorites(integer)', 'public.remove_from_favorites(integer)']) AS f;
SELECT ok(has_function_privilege('django', 'public.update_order_status(uuid, text)', 'EXECUTE'), 'and Django the one it had');

-- What it does for real, with its own permissions.
CREATE TEMP TABLE cuantos AS SELECT count(*) AS perfiles FROM public.profiles;
GRANT SELECT ON cuantos TO respaldo;
CREATE FUNCTION pg_temp.como_respaldo(p_sql text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v_text text;
BEGIN
    SET LOCAL ROLE respaldo;
    EXECUTE p_sql INTO v_text;
    RESET ROLE;
    RETURN v_text;
EXCEPTION WHEN OTHERS THEN
    RETURN SQLSTATE;
END $$;

SELECT is(pg_temp.como_respaldo('SELECT count(*) FROM public.profiles'), (SELECT perfiles::text FROM cuantos), 'it sees the rows of every customer');
SELECT is(pg_temp.como_respaldo('UPDATE public.products SET price_per_kg = 1 RETURNING id'), '42501', 'it cannot change a price');
SELECT is(pg_temp.como_respaldo('DELETE FROM public.orders RETURNING id'), '42501', 'nor delete an order');
SELECT is(pg_temp.como_respaldo($$SELECT public.update_order_status(gen_random_uuid(), 'delivered')$$), '42501', 'nor move one through a function');

SELECT * FROM finish();
ROLLBACK;
