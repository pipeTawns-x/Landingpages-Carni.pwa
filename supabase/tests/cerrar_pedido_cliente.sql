-- cerrar_pedido_cliente (migration 20261128000007_cerrar_pedido_cliente.sql).
--
-- Rule 1 has no customer exception ("no se levanta ningún pedido ... si no se paga"): a signed-in
-- customer could still create a PENDING order with create_order_v2
-- (20261113000002_comercio_v1_cotizacion_y_pedidos.sql:421, EXECUTE to authenticated at :665).
-- It is removed. After this, anon and customers hold EXECUTE on no function that inserts an order,
-- and no RLS policy lets them insert one. Only two paths create orders: the paid webhook
-- (complete_checkout_attempt) and the counter (create_order_staff), both django only.

BEGIN;
SELECT * FROM no_plan();

-- Every public function whose body inserts an order or calls the shared core.
CREATE TEMP TABLE order_makers AS
    SELECT p.oid::regprocedure AS f
      FROM pg_proc p
     WHERE p.pronamespace = 'public'::regnamespace
       AND (p.prosrc ~* 'insert\s+into\s+public\.orders\M' OR p.prosrc ~* '_create_order\(');

SELECT is(to_regprocedure('public.create_order_v2(jsonb,text,jsonb,text,text)')::text, NULL,
          'create_order_v2 no longer exists');
SELECT is((SELECT string_agg(f::text, ', ' ORDER BY f::text) FROM order_makers
            WHERE has_function_privilege('anon', f, 'EXECUTE') OR has_function_privilege('authenticated', f, 'EXECUTE')),
          NULL, 'anon and customers execute no function that inserts an order');
SELECT is((SELECT string_agg(f::text, ', ' ORDER BY f::text) FROM order_makers
            WHERE has_function_privilege('django', f, 'EXECUTE')),
          'complete_checkout_attempt(text,text,uuid,bigint,text,text), create_order_staff(jsonb,text,text,text,jsonb,text,text,text,text,text)',
          'django creates orders only through the paid webhook and the counter');
SELECT is((SELECT count(*) FROM pg_policies
            WHERE schemaname = 'public' AND tablename IN ('orders', 'order_items') AND cmd IN ('INSERT', 'ALL')
              AND (roles && ARRAY['anon', 'authenticated', 'public']::name[])), 0::bigint,
          'no RLS policy lets anon or customers insert an order or an order line');
SELECT is(t.code($$SELECT set_config('request.jwt.claims', '{"sub":"00000000-0000-0000-0000-0000000000c1","role":"authenticated"}', true);
                  SET LOCAL ROLE authenticated;
                  INSERT INTO public.orders (total, delivery_type, channel, customer_phone) VALUES (1, 'pickup', 'web', '4441234567')$$),
          '42501', 'a customer inserting an order directly is refused');
RESET ROLE;

SELECT * FROM finish();
ROLLBACK;
