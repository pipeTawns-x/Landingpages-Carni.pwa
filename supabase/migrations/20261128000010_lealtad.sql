-- =============================================================================================
-- 20261128000010_lealtad.sql  (round 3, datos: loyalty program for panel item 5)
--
-- WRITTEN FOR REVIEW. NOT APPLIED. Eduardo applies it; no agent runs it against a shared database.
-- Proven only on the throwaway database of supabase/tests/correr.sh.
--
-- What it fixes. Panel item 5 (Engram carni-mvp/prompt-tui-ronda-2): "Lealtad: niveles, reglas,
-- porcentaje y valor del punto en MXN". No table holds levels or rules. The only trace of loyalty is
-- profiles.points (202604100001_initial_schema.sql:20), which the customer already reads through
-- RLS (profiles_select_own) and cannot change (protect_profile_system_fields), and add_points
-- (202604100003_functions.sql:119), which changes it with no record of why.
--
-- What it adds:
--   1. loyalty_settings (one row): point_value_mxn (what one point is worth), min_order_mxn (the
--      smallest order that earns), is_active. Off until the admin switches it on.
--   2. loyalty_tiers: name, min_spend_mxn (lifetime spend of delivered orders that reaches it),
--      earn_pct (percentage of an order returned as points). Unique names and thresholds.
--   3. loyalty_movements: the points ledger (earn, adjust, opening). profiles.points stays the
--      balance, always equal to the sum of the ledger; one earn per order (unique index).
--   4. Doors (SECURITY DEFINER, search_path '', django only): set_loyalty_settings,
--      save_loyalty_tier, delete_loyalty_tier, award_order_points, adjust_loyalty_points.
--   5. panel_loyalty_customers (view, django only): balance, lifetime spend, level of each customer.
--   6. add_points loses EXECUTE for anon, authenticated and django: points change only through the
--      ledger. The function itself is kept (dropping it is a separate, reviewed step).
--   7. An opening balance movement for every profile whose points exist without a ledger.
-- RLS: on for the three tables; django reads them; anon and customers hold no privilege. Customers
-- read their own balance in profiles.points, as before.
--
-- Earning rule (award_order_points): only a 'delivered' order with an account, total >= min_order,
-- program on, once per order. The level is the one the customer had BEFORE this order (lifetime
-- spend of their other delivered orders). points = floor(total * earn_pct / 100 / point_value_mxn).
--
-- What breaks when applied: a caller of add_points (none in src/, js/ or backend/).
-- Lock: new tables; the opening balance reads profiles and inserts. lock_timeout 5s.
-- Order: after 20261128000009_pedido_listo.sql. Test: supabase/tests/lealtad.sql.
-- =============================================================================================

SET LOCAL lock_timeout = '5s';

CREATE TABLE public.loyalty_settings (
    id               boolean       PRIMARY KEY DEFAULT true CHECK (id),
    point_value_mxn  numeric(12,2) NOT NULL DEFAULT 1.00 CHECK (point_value_mxn <> 'NaN' AND point_value_mxn > 0),
    min_order_mxn    numeric(12,2) NOT NULL DEFAULT 0.00 CHECK (min_order_mxn <> 'NaN' AND min_order_mxn >= 0),
    is_active        boolean       NOT NULL DEFAULT false,
    updated_at       timestamptz   NOT NULL DEFAULT now(),
    updated_by_staff text          CHECK (char_length(updated_by_staff) BETWEEN 1 AND 100)
);
INSERT INTO public.loyalty_settings (id) VALUES (true);

CREATE TABLE public.loyalty_tiers (
    id            integer       GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name          text          NOT NULL UNIQUE CHECK (char_length(name) BETWEEN 1 AND 50),
    min_spend_mxn numeric(12,2) NOT NULL UNIQUE CHECK (min_spend_mxn <> 'NaN' AND min_spend_mxn >= 0),
    earn_pct      numeric(5,2)  NOT NULL CHECK (earn_pct <> 'NaN' AND earn_pct > 0 AND earn_pct <= 100),
    updated_at    timestamptz   NOT NULL DEFAULT now(),
    updated_by_staff text       CHECK (char_length(updated_by_staff) BETWEEN 1 AND 100)
);

CREATE TABLE public.loyalty_movements (
    id         bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id    uuid        NOT NULL REFERENCES public.profiles (id) ON DELETE CASCADE,
    points     integer     NOT NULL CHECK (points <> 0),
    reason     text        NOT NULL CHECK (reason IN ('earn', 'adjust', 'opening')),
    order_id   uuid        REFERENCES public.orders (id) ON DELETE SET NULL,
    note       text        CHECK (char_length(note) <= 200),
    staff_ref  text        CHECK (char_length(staff_ref) <= 100),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT loyalty_movements_earn_has_order CHECK (reason <> 'earn' OR order_id IS NOT NULL),
    CONSTRAINT loyalty_movements_adjust_has_note CHECK (reason <> 'adjust' OR (note IS NOT NULL AND staff_ref IS NOT NULL))
);
CREATE INDEX idx_loyalty_movements_user ON public.loyalty_movements (user_id, created_at);
-- An order earns once.
CREATE UNIQUE INDEX loyalty_movements_one_earn ON public.loyalty_movements (order_id) WHERE reason = 'earn';

ALTER TABLE public.loyalty_settings  ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.loyalty_tiers     ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.loyalty_movements ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.loyalty_settings, public.loyalty_tiers, public.loyalty_movements
    FROM PUBLIC, anon, authenticated, django;
REVOKE ALL ON SEQUENCE public.loyalty_tiers_id_seq, public.loyalty_movements_id_seq
    FROM PUBLIC, anon, authenticated, django;
GRANT SELECT ON TABLE public.loyalty_settings, public.loyalty_tiers, public.loyalty_movements TO django;
CREATE POLICY loyalty_settings_django_select ON public.loyalty_settings FOR SELECT TO django USING (true);
CREATE POLICY loyalty_tiers_django_select ON public.loyalty_tiers FOR SELECT TO django USING (true);
CREATE POLICY loyalty_movements_django_select ON public.loyalty_movements FOR SELECT TO django USING (true);

-- Points with no ledger behind them (add_points, or a manual edit) become an opening balance.
INSERT INTO public.loyalty_movements (user_id, points, reason, note, staff_ref)
SELECT p.id, p.points, 'opening', 'saldo inicial de puntos', 'migration 20261128000010'
FROM public.profiles p
WHERE p.points <> 0
ORDER BY p.id;

-- The level a lifetime spend reaches: the highest threshold at or below it (NULL if none).
CREATE FUNCTION public._loyalty_tier_for(p_spend numeric) RETURNS public.loyalty_tiers
LANGUAGE sql STABLE SET search_path = ''
AS $$
    SELECT t.* FROM public.loyalty_tiers t WHERE t.min_spend_mxn <= p_spend ORDER BY t.min_spend_mxn DESC LIMIT 1
$$;

-- Errors: invalid_amount, invalid_staff_ref.
CREATE FUNCTION public.set_loyalty_settings(
    p_point_value_mxn numeric,
    p_min_order_mxn   numeric,
    p_is_active       boolean,
    p_staff_ref       text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_who text := btrim(p_staff_ref);
    v_row record;
BEGIN
    IF p_point_value_mxn IS NULL OR p_point_value_mxn = 'NaN'::numeric OR p_point_value_mxn <= 0
       OR p_point_value_mxn > 999999.99 OR p_point_value_mxn <> round(p_point_value_mxn, 2)
       OR p_min_order_mxn IS NULL OR p_min_order_mxn = 'NaN'::numeric OR p_min_order_mxn < 0
       OR p_min_order_mxn > 999999.99 OR p_min_order_mxn <> round(p_min_order_mxn, 2)
       OR p_is_active IS NULL THEN
        RAISE EXCEPTION 'invalid_amount: a point is worth more than 0 MXN, the minimum is 0 or more, both in cents';
    END IF;
    IF v_who IS NULL OR v_who = '' OR char_length(v_who) > 100 THEN
        RAISE EXCEPTION 'invalid_staff_ref: who changed it, at most 100 characters';
    END IF;
    UPDATE public.loyalty_settings
       SET point_value_mxn = p_point_value_mxn, min_order_mxn = p_min_order_mxn, is_active = p_is_active,
           updated_at = now(), updated_by_staff = v_who
     WHERE id
    RETURNING point_value_mxn, min_order_mxn, is_active INTO v_row;
    RETURN jsonb_build_object('point_value_mxn', v_row.point_value_mxn::text,
                              'min_order_mxn', v_row.min_order_mxn::text, 'is_active', v_row.is_active);
END
$$;

-- Create (p_tier_id NULL) or edit a level. Returns its id.
-- Errors: invalid_name, invalid_amount, invalid_staff_ref, duplicate_tier, tier_not_found.
CREATE FUNCTION public.save_loyalty_tier(
    p_tier_id       integer,
    p_name          text,
    p_min_spend_mxn numeric,
    p_earn_pct      numeric,
    p_staff_ref     text
) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_name text := btrim(p_name);
    v_who  text := btrim(p_staff_ref);
    v_id   integer;
BEGIN
    IF v_name IS NULL OR v_name = '' OR char_length(v_name) > 50 THEN
        RAISE EXCEPTION 'invalid_name: a level has a name of at most 50 characters';
    END IF;
    IF p_min_spend_mxn IS NULL OR p_min_spend_mxn = 'NaN'::numeric OR p_min_spend_mxn < 0
       OR p_min_spend_mxn > 9999999999.99 OR p_min_spend_mxn <> round(p_min_spend_mxn, 2)
       OR p_earn_pct IS NULL OR p_earn_pct = 'NaN'::numeric OR p_earn_pct <= 0 OR p_earn_pct > 100
       OR p_earn_pct <> round(p_earn_pct, 2) THEN
        RAISE EXCEPTION 'invalid_amount: the threshold is 0 or more in cents, the percentage above 0 and at most 100';
    END IF;
    IF v_who IS NULL OR v_who = '' OR char_length(v_who) > 100 THEN
        RAISE EXCEPTION 'invalid_staff_ref: who changed it, at most 100 characters';
    END IF;
    IF EXISTS (SELECT 1 FROM public.loyalty_tiers t
                WHERE (lower(t.name) = lower(v_name) OR t.min_spend_mxn = p_min_spend_mxn)
                  AND t.id IS DISTINCT FROM p_tier_id) THEN
        RAISE EXCEPTION 'duplicate_tier: another level has that name or that threshold';
    END IF;
    IF p_tier_id IS NULL THEN
        INSERT INTO public.loyalty_tiers (name, min_spend_mxn, earn_pct, updated_by_staff)
        VALUES (v_name, p_min_spend_mxn, p_earn_pct, v_who)
        RETURNING id INTO v_id;
    ELSE
        UPDATE public.loyalty_tiers
           SET name = v_name, min_spend_mxn = p_min_spend_mxn, earn_pct = p_earn_pct,
               updated_at = now(), updated_by_staff = v_who
         WHERE id = p_tier_id
        RETURNING id INTO v_id;
        IF v_id IS NULL THEN
            RAISE EXCEPTION 'tier_not_found: %', p_tier_id;
        END IF;
    END IF;
    RETURN v_id;
END
$$;

-- Result: deleted | not_found. Errors: invalid_staff_ref. Movements keep their history.
CREATE FUNCTION public.delete_loyalty_tier(p_tier_id integer, p_staff_ref text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_who text := btrim(p_staff_ref);
BEGIN
    IF v_who IS NULL OR v_who = '' OR char_length(v_who) > 100 THEN
        RAISE EXCEPTION 'invalid_staff_ref: who deleted it, at most 100 characters';
    END IF;
    DELETE FROM public.loyalty_tiers WHERE id = p_tier_id;
    RETURN CASE WHEN FOUND THEN 'deleted' ELSE 'not_found' END;
END
$$;

-- Points of one delivered order. Result jsonb {outcome, points, tier}; outcome:
-- awarded | already_awarded | not_eligible | no_account | program_inactive | order_not_found.
-- Lock order: the order, then the customer's profile.
CREATE FUNCTION public.award_order_points(p_order_id uuid, p_staff_ref text) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_o      record;
    v_set    record;
    v_spend  numeric;
    v_tier   public.loyalty_tiers;
    v_points integer;
BEGIN
    SELECT o.id, o.user_id, o.status, o.total INTO v_o FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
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
    -- The level the customer had before this order.
    SELECT coalesce(sum(o.total), 0) INTO v_spend
      FROM public.orders o
     WHERE o.user_id = v_o.user_id AND o.status = 'delivered' AND o.id <> p_order_id;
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

-- Add (positive) or take (negative, a redemption) points by hand. Returns the new balance.
-- Errors: invalid_amount, reason_required, invalid_staff_ref, customer_not_found, insufficient_points.
CREATE FUNCTION public.adjust_loyalty_points(
    p_user_id   uuid,
    p_points    integer,
    p_note      text,
    p_staff_ref text
) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_note text := btrim(p_note);
    v_who  text := btrim(p_staff_ref);
    v_bal  integer;
BEGIN
    IF p_points IS NULL OR p_points = 0 OR abs(p_points) > 1000000 THEN
        RAISE EXCEPTION 'invalid_amount: whole points, not zero';
    END IF;
    IF v_note IS NULL OR v_note = '' OR char_length(v_note) > 200 THEN
        RAISE EXCEPTION 'reason_required: a note of at most 200 characters';
    END IF;
    IF v_who IS NULL OR v_who = '' OR char_length(v_who) > 100 THEN
        RAISE EXCEPTION 'invalid_staff_ref: who did it, at most 100 characters';
    END IF;
    SELECT p.points INTO v_bal FROM public.profiles p WHERE p.id = p_user_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'customer_not_found: %', coalesce(p_user_id::text, 'NULL');
    END IF;
    IF v_bal + p_points < 0 THEN
        RAISE EXCEPTION 'insufficient_points: the balance is %', v_bal;
    END IF;
    INSERT INTO public.loyalty_movements (user_id, points, reason, note, staff_ref)
    VALUES (p_user_id, p_points, 'adjust', v_note, v_who);
    UPDATE public.profiles SET points = points + p_points WHERE id = p_user_id;
    RETURN v_bal + p_points;
END
$$;

-- What the Lealtad page lists: balance, lifetime spend of delivered orders, and the level it reaches.
CREATE VIEW public.panel_loyalty_customers AS
SELECT p.id AS user_id, p.full_name, p.points, s.spend AS lifetime_spend_mxn,
       t.name AS tier_name, t.earn_pct
FROM public.profiles p
CROSS JOIN LATERAL (SELECT coalesce(sum(o.total), 0)::numeric(12,2) AS spend
                      FROM public.orders o WHERE o.user_id = p.id AND o.status = 'delivered') s
LEFT JOIN LATERAL (SELECT x.name, x.earn_pct FROM public.loyalty_tiers x
                    WHERE x.min_spend_mxn <= s.spend ORDER BY x.min_spend_mxn DESC LIMIT 1) t ON true
WHERE p.role <> 'admin';

REVOKE ALL ON public.panel_loyalty_customers FROM PUBLIC, anon, authenticated, django;
GRANT SELECT ON public.panel_loyalty_customers TO django;
REVOKE EXECUTE ON FUNCTION public._loyalty_tier_for(numeric) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.set_loyalty_settings(numeric, numeric, boolean, text) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.save_loyalty_tier(integer, text, numeric, numeric, text) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.delete_loyalty_tier(integer, text) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.award_order_points(uuid, text) FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.adjust_loyalty_points(uuid, integer, text, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.set_loyalty_settings(numeric, numeric, boolean, text) TO django;
GRANT EXECUTE ON FUNCTION public.save_loyalty_tier(integer, text, numeric, numeric, text) TO django;
GRANT EXECUTE ON FUNCTION public.delete_loyalty_tier(integer, text) TO django;
GRANT EXECUTE ON FUNCTION public.award_order_points(uuid, text) TO django;
GRANT EXECUTE ON FUNCTION public.adjust_loyalty_points(uuid, integer, text, text) TO django;
-- The old door changes points with no ledger: nobody calls it any more.
REVOKE EXECUTE ON FUNCTION public.add_points(uuid, integer) FROM PUBLIC, anon, authenticated, django;

-- DOWN
-- DO $$
-- BEGIN
--     IF EXISTS (SELECT 1 FROM public.loyalty_movements WHERE reason <> 'opening') THEN
--         RAISE EXCEPTION 'loyalty has history: export it before reverting';
--     END IF;
-- END $$;
-- -- Restore the ACL of add_points in its original order (service_role last, no django).
-- REVOKE EXECUTE ON FUNCTION public.add_points(uuid, integer) FROM service_role;
-- GRANT EXECUTE ON FUNCTION public.add_points(uuid, integer) TO PUBLIC, anon, authenticated, service_role;
-- DROP VIEW public.panel_loyalty_customers;
-- DROP FUNCTION public.adjust_loyalty_points(uuid, integer, text, text);
-- DROP FUNCTION public.award_order_points(uuid, text);
-- DROP FUNCTION public.delete_loyalty_tier(integer, text);
-- DROP FUNCTION public.save_loyalty_tier(integer, text, numeric, numeric, text);
-- DROP FUNCTION public.set_loyalty_settings(numeric, numeric, boolean, text);
-- DROP FUNCTION public._loyalty_tier_for(numeric);
-- DROP TABLE public.loyalty_movements;
-- DROP TABLE public.loyalty_tiers;
-- DROP TABLE public.loyalty_settings;
