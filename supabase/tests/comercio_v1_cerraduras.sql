-- comercio_v1_cerraduras: the database locks of rule 8 (Engram carni-mvp/prompt-tui-ronda-2):
-- "El panel nunca es accesible para un cliente. Tres cerraduras: @panel_admin_required en
-- panel/access.py; el rol django de Postgres, no superusuario; la política de Storage. Cada una con
-- su prueba: Django una por ruta; pgTAP para RLS y Storage."
--
-- This file proves the second lock and the RLS rule of AGENTS.md ("RLS en todas las tablas que
-- lleguen a producción"):
--   1. the django role cannot skip RLS: not superuser, no BYPASSRLS, no path to a role that has
--      them, owns nothing in public (an owner skips RLS), and RLS really filters what it reads;
--   2. every table of public has RLS on: any table without it is listed by name and fails;
--   3. anon and customers read no view of the panel: only the two catalog views are theirs (a view
--      runs as its owner, so a view open to them would skip RLS);
--   4. anon and customers cannot reach Django's own schema.
-- The first lock (@panel_admin_required) is tested by Django, one test per route. The third lock
-- (Storage) needs the storage schema of the Supabase stack: supabase/tests/product_images_*.sql.
-- It is a catalog test: it reads no customer row.

BEGIN;
SELECT * FROM no_plan();

-- ---------------------------------------------------------------- 1. the django role
SELECT is((SELECT rolsuper::text || rolbypassrls::text || rolcreaterole::text || rolcreatedb::text || rolreplication::text
             FROM pg_roles WHERE rolname = 'django'),
          'falsefalsefalsefalsefalse', 'django is not superuser, has no BYPASSRLS, cannot create roles, databases or replicate');
SELECT is((SELECT string_agg(r.rolname, ', ' ORDER BY r.rolname) FROM pg_roles r
            WHERE (r.rolsuper OR r.rolbypassrls) AND r.rolname <> 'django'
              AND pg_has_role('django', r.oid, 'MEMBER')),
          NULL, 'django is not a member, direct or indirect, of any role that skips RLS');
SELECT is((SELECT string_agg(r.rolname, ', ' ORDER BY r.rolname) FROM pg_roles r
            WHERE r.rolname IN ('postgres', 'service_role', 'authenticator', 'supabase_admin', 'authenticated', 'anon')
              AND pg_has_role('django', r.oid, 'MEMBER')),
          NULL, 'django is not a member of postgres, service_role, authenticator, authenticated or anon');
SELECT is((SELECT string_agg(c.relname, ', ' ORDER BY c.relname) FROM pg_class c
            WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p', 'v', 'm')
              AND c.relowner = 'django'::regrole),
          NULL, 'django owns no table or view of public (an owner skips RLS)');
SELECT is((SELECT string_agg(p.proname, ', ' ORDER BY p.proname) FROM pg_proc p
            WHERE p.pronamespace = 'public'::regnamespace AND p.proowner = 'django'::regrole),
          NULL, 'django owns no function of public');

-- RLS really applies to django: a table it may SELECT, with RLS and no policy for it, shows nothing.
CREATE TABLE public.zz_rls_probe (id integer PRIMARY KEY);
INSERT INTO public.zz_rls_probe VALUES (1), (2);
ALTER TABLE public.zz_rls_probe ENABLE ROW LEVEL SECURITY;
GRANT SELECT ON public.zz_rls_probe TO django;
SELECT t.as_django();
SELECT is((SELECT count(*) FROM public.zz_rls_probe), 0::bigint,
          'django granted SELECT but given no policy sees no row: RLS filters it');
SELECT is(t.code($$SET LOCAL row_security = off; SELECT count(*) FROM public.zz_rls_probe$$), '42501',
          'django asking to switch RLS off is refused');
SELECT t.reset();
DROP TABLE public.zz_rls_probe;

-- ---------------------------------------------------------------- 2. RLS on every table of public
SELECT is((SELECT string_agg(c.relname, ', ' ORDER BY c.relname) FROM pg_class c
            WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p') AND NOT c.relrowsecurity),
          NULL, 'every table of public has RLS on (a name here is a table without it)');

-- ---------------------------------------------------------------- 3. views open to anon and customers
SELECT is((SELECT string_agg(c.relname, ', ' ORDER BY c.relname) FROM pg_class c
            WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('v', 'm')
              AND (has_table_privilege('anon', c.oid, 'SELECT') OR has_table_privilege('authenticated', c.oid, 'SELECT'))),
          'current_fx, product_availability',
          'anon and customers read only the two catalog views (exchange rate, availability), never a panel view');
SELECT is((SELECT string_agg(c.relname, ', ' ORDER BY c.relname) FROM pg_class c
            WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('v', 'm') AND c.relname LIKE 'panel\_%'
              AND NOT has_table_privilege('django', c.oid, 'SELECT')),
          NULL, 'and django reads every panel view');

-- ---------------------------------------------------------------- 4. Django's own schema
SELECT is(has_schema_privilege('anon', 'django', 'USAGE') OR has_schema_privilege('authenticated', 'django', 'USAGE'),
          false, 'anon and customers have no USAGE on the django schema (sessions, admin users)');

SELECT * FROM finish();
ROLLBACK;
