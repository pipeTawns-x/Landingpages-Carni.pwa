-- intento_de_pago (migration 20261126000005_intento_de_pago.sql).
--
-- 20261126000005 added note_payment_attempt and idx_order_payments_sweep for the sweep of unpaid
-- orders. Eduardo's rule 1 retired that sweep ("ni se aparta nada si no se paga"), and
-- 20261128000001_pedido_nace_pagado.sql removed both, with expire_order_payment. What is left to
-- prove here is that they stay gone and that nothing remains to sweep: a checkout attempt expires
-- by itself and no order or payment row exists before payment (supabase/tests/pedido_nace_pagado.sql
-- covers the attempt doors).

BEGIN;
SELECT * FROM no_plan();

SELECT is((SELECT count(*) FROM pg_proc WHERE pronamespace = 'public'::regnamespace
              AND proname IN ('note_payment_attempt', 'expire_order_payment', 'abandon_order_payment')), 0::bigint,
          'the doors of the unpaid-order sweep are gone');
SELECT is(to_regclass('public.idx_order_payments_sweep')::text, NULL, 'the sweep index is gone');
SELECT is(t.privs('django', 'order_payments'), 'SELECT', 'django still only reads order_payments');
SELECT is((SELECT count(*) FROM public.order_payments WHERE status IN ('open', 'expired')), 0::bigint,
          'no payment row of an unpaid order exists to sweep');
SELECT is((SELECT count(*) FROM public.orders o
            WHERE o.status = 'pending' AND o.payment_method = 'tarjeta'), 0::bigint,
          'no card order waits unpaid');

SELECT * FROM finish();
ROLLBACK;
