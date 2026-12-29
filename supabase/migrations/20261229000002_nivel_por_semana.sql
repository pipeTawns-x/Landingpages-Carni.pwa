-- =============================================================================================
-- nivel_por_semana: the level of an account comes from what it bought in one week, not in all its
-- life. A week runs Monday to Sunday in the hour of Mexico City, by the created_at of the purchase,
-- and counts the delivered purchases that were not given back.
--
--   1. _loyalty_week_spend(account, moment, order to leave out): what the account spent in the
--      week of that moment. SECURITY DEFINER, for django only (the view calls it as django).
--   2. panel_loyalty_customers: tier_name and earn_pct are those of this week, and week_spend_mxn
--      is added at the end. lifetime_spend_mxn stays as it was.
--   3. award_order_points: the level of the week of the order it awards. It takes a third,
--      optional argument with what the account bought at the counter that week.
--
-- A counter sale is not seen here: it carries no account in public.orders, and the link lives in a
-- table of the django schema. Django works those out (cuentas/nivel.py) and sends them.
--
-- What breaks when applied: nothing is deleted or rewritten; accounts that had a level by what they
-- bought in their life start each week at level 1. Order: after 20261229000001_cuenta_compras.sql.
-- Test: supabase/tests/nivel_por_semana.sql.
-- =============================================================================================

CREATE FUNCTION public._loyalty_week_spend(p_user uuid, p_at timestamptz, p_except uuid) RETURNS numeric
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
AS $$
    SELECT coalesce(sum(o.total), 0)::numeric(12,2)
      FROM public.orders o,
           (SELECT date_trunc('week', p_at AT TIME ZONE 'America/Mexico_City') AS monday) w
     WHERE o.user_id = p_user AND o.status = 'delivered' AND o.id IS DISTINCT FROM p_except
       AND o.created_at >= w.monday AT TIME ZONE 'America/Mexico_City'
       AND o.created_at < (w.monday + interval '7 days') AT TIME ZONE 'America/Mexico_City'
       AND NOT EXISTS (SELECT 1 FROM public.order_payments p
                        WHERE p.order_id = o.id AND p.status = 'refunded')
$$;
REVOKE EXECUTE ON FUNCTION public._loyalty_week_spend(uuid, timestamptz, uuid)
    FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public._loyalty_week_spend(uuid, timestamptz, uuid) TO django;

CREATE OR REPLACE VIEW public.panel_loyalty_customers AS
SELECT p.id AS user_id, p.full_name, p.points, s.spend AS lifetime_spend_mxn,
       t.name AS tier_name, t.earn_pct, w.spend AS week_spend_mxn
FROM public.profiles p
CROSS JOIN LATERAL (SELECT coalesce(sum(o.total), 0)::numeric(12,2) AS spend
                      FROM public.orders o WHERE o.user_id = p.id AND o.status = 'delivered') s
CROSS JOIN LATERAL (SELECT public._loyalty_week_spend(p.id, now(), NULL) AS spend) w
LEFT JOIN LATERAL (SELECT x.name, x.earn_pct FROM public.loyalty_tiers x
                    WHERE x.min_spend_mxn <= w.spend ORDER BY x.min_spend_mxn DESC LIMIT 1) t ON true
WHERE p.role <> 'admin';

-- One signature only: with the old one left, a call with two arguments would be ambiguous.
DROP FUNCTION public.award_order_points(uuid, text);
CREATE FUNCTION public.award_order_points(
    p_order_id uuid, p_staff_ref text, p_counter_week numeric DEFAULT 0) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_o      record;
    v_set    record;
    v_spend  numeric;
    v_tier   public.loyalty_tiers;
    v_points integer;
BEGIN
    SELECT o.id, o.user_id, o.status, o.total, o.created_at INTO v_o FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('outcome', 'order_not_found');
    END IF;
    IF v_o.user_id IS NULL THEN
        RETURN jsonb_build_object('outcome', 'no_account');
    END IF;
    SELECT s.point_value_mxn, s.min_order_mxn, s.is_active INTO v_set FROM public.loyalty_settings s;
    IF NOT v_set.is_active THEN
        RETURN jsonb_build_object('outcome', 'program_inactive');
    END IF;
    PERFORM 1 FROM public.profiles p WHERE p.id = v_o.user_id FOR UPDATE;
    IF EXISTS (SELECT 1 FROM public.loyalty_movements m WHERE m.order_id = p_order_id AND m.reason = 'earn') THEN
        RETURN jsonb_build_object('outcome', 'already_awarded');
    END IF;
    IF v_o.status <> 'delivered' OR v_o.total < v_set.min_order_mxn THEN
        RETURN jsonb_build_object('outcome', 'not_eligible');
    END IF;
    -- The level of the week of this order, without counting the order itself.
    v_spend := public._loyalty_week_spend(v_o.user_id, v_o.created_at, p_order_id)
               + greatest(coalesce(p_counter_week, 0), 0);
    v_tier := public._loyalty_tier_for(v_spend);
    IF v_tier.id IS NULL THEN
        RETURN jsonb_build_object('outcome', 'not_eligible');
    END IF;
    v_points := floor(v_o.total * v_tier.earn_pct / 100 / v_set.point_value_mxn);
    IF v_points <= 0 THEN
        RETURN jsonb_build_object('outcome', 'not_eligible');
    END IF;
    INSERT INTO public.loyalty_movements (user_id, points, reason, order_id, staff_ref)
    VALUES (v_o.user_id, v_points, 'earn', p_order_id, left(nullif(btrim(p_staff_ref), ''), 100));
    UPDATE public.profiles SET points = points + v_points WHERE id = v_o.user_id;
    RETURN jsonb_build_object('outcome', 'awarded', 'points', v_points, 'tier', v_tier.name);
END
$$;
REVOKE EXECUTE ON FUNCTION public.award_order_points(uuid, text, numeric) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.award_order_points(uuid, text, numeric) TO django;

-- DOWN
-- DROP VIEW public.panel_loyalty_customers;
-- CREATE VIEW public.panel_loyalty_customers AS
-- SELECT p.id AS user_id, p.full_name, p.points, s.spend AS lifetime_spend_mxn,
--        t.name AS tier_name, t.earn_pct
-- FROM public.profiles p
-- CROSS JOIN LATERAL (SELECT coalesce(sum(o.total), 0)::numeric(12,2) AS spend
--                       FROM public.orders o WHERE o.user_id = p.id AND o.status = 'delivered') s
-- LEFT JOIN LATERAL (SELECT x.name, x.earn_pct FROM public.loyalty_tiers x
--                     WHERE x.min_spend_mxn <= s.spend ORDER BY x.min_spend_mxn DESC LIMIT 1) t ON true
-- WHERE p.role <> 'admin';
-- REVOKE ALL ON public.panel_loyalty_customers FROM PUBLIC, anon, authenticated, django;
-- GRANT SELECT ON public.panel_loyalty_customers TO django;
-- DROP FUNCTION public.award_order_points(uuid, text, numeric);
-- CREATE FUNCTION public.award_order_points(p_order_id uuid, p_staff_ref text) RETURNS jsonb
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_o      record;
--     v_set    record;
--     v_spend  numeric;
--     v_tier   public.loyalty_tiers;
--     v_points integer;
-- BEGIN
--     SELECT o.id, o.user_id, o.status, o.total INTO v_o FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
--     IF NOT FOUND THEN
--         RETURN jsonb_build_object('outcome', 'order_not_found');
--     END IF;
--     IF v_o.user_id IS NULL THEN
--         RETURN jsonb_build_object('outcome', 'no_account');
--     END IF;
--     SELECT s.point_value_mxn, s.min_order_mxn, s.is_active INTO v_set FROM public.loyalty_settings s;
--     IF NOT v_set.is_active THEN
--         RETURN jsonb_build_object('outcome', 'program_inactive');
--     END IF;
--     PERFORM 1 FROM public.profiles p WHERE p.id = v_o.user_id FOR UPDATE;
--     IF EXISTS (SELECT 1 FROM public.loyalty_movements m WHERE m.order_id = p_order_id AND m.reason = 'earn') THEN
--         RETURN jsonb_build_object('outcome', 'already_awarded');
--     END IF;
--     IF v_o.status <> 'delivered' OR v_o.total < v_set.min_order_mxn THEN
--         RETURN jsonb_build_object('outcome', 'not_eligible');
--     END IF;
--     -- The level the customer had before this order.
--     SELECT coalesce(sum(o.total), 0) INTO v_spend
--       FROM public.orders o
--      WHERE o.user_id = v_o.user_id AND o.status = 'delivered' AND o.id <> p_order_id;
--     v_tier := public._loyalty_tier_for(v_spend);
--     IF v_tier.id IS NULL THEN
--         RETURN jsonb_build_object('outcome', 'not_eligible');
--     END IF;
--     v_points := floor(v_o.total * v_tier.earn_pct / 100 / v_set.point_value_mxn);
--     IF v_points <= 0 THEN
--         RETURN jsonb_build_object('outcome', 'not_eligible');
--     END IF;
--     INSERT INTO public.loyalty_movements (user_id, points, reason, order_id, staff_ref)
--     VALUES (v_o.user_id, v_points, 'earn', p_order_id, left(nullif(btrim(p_staff_ref), ''), 100));
--     UPDATE public.profiles SET points = points + v_points WHERE id = v_o.user_id;
--     RETURN jsonb_build_object('outcome', 'awarded', 'points', v_points, 'tier', v_tier.name);
-- END
-- $$;
-- REVOKE EXECUTE ON FUNCTION public.award_order_points(uuid, text) FROM PUBLIC, anon, authenticated;
-- GRANT EXECUTE ON FUNCTION public.award_order_points(uuid, text) TO django;
-- DROP FUNCTION public._loyalty_week_spend(uuid, timestamptz, uuid);
