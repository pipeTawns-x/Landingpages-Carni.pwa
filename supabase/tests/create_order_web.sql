-- create_order_web (migration 20261117000002_create_order_web.sql): the guest order of the public
-- store, run by Django.
--
-- 20261128000006_cerrar_pedido_invitado.sql removed create_order_web (rule 1: no order before
-- payment; a guest buys through open_checkout_attempt, tested in pedido_nace_pagado.sql). What this
-- migration still owns is the relaxed CHECK orders_web_requires_user (a web order needs a user or a
-- phone), which the paid guest order of complete_checkout_attempt relies on. That is tested here.
-- Products (ids 9000+): 9001 bistec 200/kg.

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_user('00000000-0000-0000-0000-0000000000c1', 'Cliente Uno');
SELECT t.set_fx(0);
SELECT t.mk_product(9001, 'Bistec', 200, 'kg', ARRAY['money', 'weight']);

\set one '[{"product_id": 9001, "mode": "money", "amount": "100"}]'

SELECT is(to_regprocedure('public.create_order_web(jsonb,text,text,text,jsonb,text,text,text)')::text, NULL,
          'create_order_web is gone (20261128000006)');

-- ================================================================ the CHECK
SELECT is(t.code($$INSERT INTO public.orders (total, delivery_type, channel, customer_name)
                   VALUES (10, 'pickup', 'web', 'Sin telefono')$$), '23514', 'a web order with no user and no phone is refused by the table');
SELECT is(t.code($$INSERT INTO public.orders (total, delivery_type, channel, customer_name, customer_phone)
                   VALUES (10, 'pickup', 'web', 'Sin telefono', '   ')$$), '23514', 'a blank phone does not count');
SELECT is(t.code($$INSERT INTO public.orders (total, delivery_type, channel, customer_name, customer_phone)
                   VALUES (10, 'pickup', 'web', 'Invitado', '4441234567')$$), '', 'a web order with a phone and no user is allowed');
SELECT is(t.code($$INSERT INTO public.orders (user_id, total, delivery_type, channel)
                   VALUES ('00000000-0000-0000-0000-0000000000c1', 10, 'pickup', 'web')$$), '', 'a web order with a user and no phone is still allowed');

-- create_order_v2 was removed by 20261128000007 (rule 1); a signed-in customer pays through
-- open_checkout_attempt, whose web order with a user is tested in pedido_nace_pagado.sql.
SELECT is(to_regprocedure('public.create_order_v2(jsonb,text,jsonb,text,text)')::text, NULL,
          'create_order_v2 is gone too');

SELECT * FROM finish();
ROLLBACK;
