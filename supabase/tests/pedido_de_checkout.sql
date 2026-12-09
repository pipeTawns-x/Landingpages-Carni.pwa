-- pedido_de_checkout (migration 20261126000003_pedido_de_checkout.sql).
--
-- 20261126000003 added create_order_checkout (a PENDING order with a stock reservation and an open
-- payment) and the running-offers index. Eduardo's rule 1 ("no se levanta ningún pedido ... si no
-- se paga") retired the pending order: 20261128000001_pedido_nace_pagado.sql replaced it with
-- open_checkout_attempt, and its validation tests moved to supabase/tests/pedido_nace_pagado.sql.
-- What stays here: the door is gone, and the landing offers index still serves its query.

BEGIN;
SELECT * FROM no_plan();

-- The plan of the landing offers query (escaparate.ofertas_vigentes), one line per row.
CREATE FUNCTION t.explain_offers() RETURNS SETOF text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    FOR v IN EXPLAIN SELECT pr.id FROM public.product_promotions pr
             WHERE pr.is_active AND pr.starts_at <= now() AND pr.ends_at > now()
             ORDER BY pr.ends_at, pr.id LOOP
        RETURN NEXT v;
    END LOOP;
END $$;

-- ---------------------------------------------------------------- the pending-order door is gone
SELECT is(to_regprocedure('public.create_order_checkout(jsonb, numeric, text, numeric, text, text, uuid, text, jsonb, text, text, text)')::text,
          NULL, 'create_order_checkout no longer exists: no order is created before payment');
SELECT is(to_regprocedure('public.attach_checkout_session(uuid, text, timestamptz)')::text, NULL,
          'attach_checkout_session (by order) is gone too; sessions attach to attempts');

-- ---------------------------------------------------------------- landing offers index
SELECT is((SELECT pg_get_indexdef('public.idx_product_promotions_running'::regclass)),
          'CREATE INDEX idx_product_promotions_running ON public.product_promotions USING btree (ends_at, id) WHERE is_active',
          'the running-offers index is (ends_at, id) over active promotions');
-- 40 non-overlapping weekly promotions per seed product: most expired, a few running or future.
INSERT INTO public.product_promotions (product_id, kind, value, starts_at, ends_at, is_active)
SELECT p.id, 'percent', 10, now() + (w * 7 - 266) * interval '1 day', now() + (w * 7 - 259) * interval '1 day', true
FROM public.products p, generate_series(0, 39) w
WHERE p.id < 9000;
ANALYZE public.product_promotions;
SET LOCAL enable_seqscan = off;
CREATE TEMP TABLE plan AS SELECT string_agg(line, E'\n') AS txt FROM t.explain_offers() AS line;
SELECT matches((SELECT txt FROM plan), 'idx_product_promotions_running',
               'the landing offers query uses the running-offers index');
-- With 2 120 rows the planner may prefer a bitmap scan plus a small sort; the ordered path exists.
SET LOCAL enable_bitmapscan = off;
CREATE TEMP TABLE plan2 AS SELECT string_agg(line, E'\n') AS txt FROM t.explain_offers() AS line;
SELECT ok((SELECT txt ~ 'Index Scan using idx_product_promotions_running' AND txt !~ 'Sort' FROM plan2),
          'an ordered index scan serves ORDER BY ends_at, id without a sort');
RESET enable_bitmapscan;
RESET enable_seqscan;

SELECT * FROM finish();
ROLLBACK;
