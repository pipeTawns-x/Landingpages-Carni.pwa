-- cerrar_pedido_invitado (migration 20261128000006_cerrar_pedido_invitado.sql).
--
-- Rule 1 at the database (payment verifier finding F2): "no se levanta ningún pedido ... si no se
-- paga". create_order_web (20261117000002_create_order_web.sql:40, EXECUTE to django at :92) lets
-- Django create a PENDING guest order with no payment. It is removed: a web guest buys only through
-- open_checkout_attempt -> complete_checkout_attempt. The shared core _create_order stays (staff and
-- signed-in orders use it).

BEGIN;
SELECT * FROM no_plan();

SELECT is(to_regprocedure('public.create_order_web(jsonb,text,text,text,jsonb,text,text,text)')::text, NULL,
          'create_order_web no longer exists');
SELECT ok(NOT EXISTS (SELECT 1 FROM pg_proc WHERE pronamespace = 'public'::regnamespace AND proname = 'create_order_web'),
          'no overload of create_order_web is left either');
SELECT ok(NOT EXISTS (
              SELECT 1 FROM pg_proc p
               WHERE p.pronamespace = 'public'::regnamespace
                 AND has_function_privilege('django', p.oid, 'EXECUTE')
                 AND p.prorettype = 'uuid'::regtype
                 AND p.proname ~ '^create_order' AND p.proname <> 'create_order_staff'),
          'django holds no door that returns a new order id other than the counter (create_order_staff)');
SELECT ok(to_regprocedure('public._create_order(jsonb,text,uuid,text,jsonb,text,text,text,text,text,text,text)') IS NOT NULL
          OR EXISTS (SELECT 1 FROM pg_proc WHERE pronamespace = 'public'::regnamespace AND proname = '_create_order'),
          'the shared core _create_order stays');
SELECT ok(has_function_privilege('django', 'public.open_checkout_attempt(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text)', 'EXECUTE'),
          'the web guest buys through open_checkout_attempt');

SELECT * FROM finish();
ROLLBACK;
