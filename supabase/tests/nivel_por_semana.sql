-- nivel_por_semana (migration 20261229000002_nivel_por_semana.sql): the level of an account comes
-- from what it bought in one week, Monday to Sunday in the hour of Mexico City.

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

DELETE FROM public.loyalty_tiers;
INSERT INTO public.loyalty_tiers (name, min_spend_mxn, earn_pct, updated_by_staff)
VALUES ('Nivel 1', 0, 1, 'prueba'), ('Nivel 2', 5000, 2, 'prueba'), ('Nivel 3', 10000, 3, 'prueba');
UPDATE public.loyalty_settings SET is_active = true, point_value_mxn = 1, min_order_mxn = 0;

SELECT t.mk_user('00000000-0000-0000-0000-00000000f101', 'Ana Semana');
SELECT t.mk_user('00000000-0000-0000-0000-00000000f102', 'Carla Semana');

-- The first instant of this week in Mexico City.
CREATE TEMP TABLE wk AS
SELECT date_trunc('week', now() AT TIME ZONE 'America/Mexico_City') AT TIME ZONE 'America/Mexico_City' AS monday;

CREATE TEMP TABLE ord (k text PRIMARY KEY, id uuid);
CREATE FUNCTION t.week_order(p_k text, p_user text, p_total numeric, p_status text, p_at timestamptz)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    v uuid;
BEGIN
    INSERT INTO public.orders (user_id, total, delivery_type, channel, status, created_at)
    VALUES (p_user::uuid, p_total, 'pickup', 'web', p_status, p_at) RETURNING id INTO v;
    INSERT INTO ord VALUES (p_k, v);
END $$;

-- Ana: last Sunday night counts for last week, Monday 00:00 for this one.
SELECT t.week_order('last_big', '00000000-0000-0000-0000-00000000f101', 9000, 'delivered',
                    (SELECT monday - interval '1 second' FROM wk));
SELECT t.week_order('last_small', '00000000-0000-0000-0000-00000000f101', 200, 'delivered',
                    (SELECT monday - interval '2 days' FROM wk));
SELECT t.week_order('monday', '00000000-0000-0000-0000-00000000f101', 6000, 'delivered',
                    (SELECT monday FROM wk));
SELECT t.week_order('cancelled', '00000000-0000-0000-0000-00000000f101', 4500, 'cancelled', now());
SELECT t.week_order('on_the_way', '00000000-0000-0000-0000-00000000f101', 4500, 'ready', now());
SELECT t.week_order('refunded', '00000000-0000-0000-0000-00000000f101', 8000, 'delivered', now());
INSERT INTO public.order_payments (order_id, amount_minor, currency, status)
VALUES ((SELECT id FROM ord WHERE k = 'refunded'), 800000, 'mxn', 'refunded');
-- Carla bought a lot last week and nothing yet in this one.
SELECT t.week_order('carla_last', '00000000-0000-0000-0000-00000000f102', 20000, 'delivered',
                    (SELECT monday - interval '3 days' FROM wk));

SELECT is(
    t.djv($q$SELECT concat_ws('|', week_spend_mxn, tier_name, earn_pct, lifetime_spend_mxn)
             FROM public.panel_loyalty_customers WHERE user_id = '00000000-0000-0000-0000-00000000f101'$q$),
    '6000.00|Nivel 2|2.00|23200.00',
    'the level counts the delivered and not refunded purchases of this week; lifetime stays');
SELECT is(
    t.djv($q$SELECT concat_ws('|', week_spend_mxn, tier_name)
             FROM public.panel_loyalty_customers WHERE user_id = '00000000-0000-0000-0000-00000000f102'$q$),
    '0.00|Nivel 1', 'a new week starts at level 1 whatever was bought before');

SELECT t.week_order('new', '00000000-0000-0000-0000-00000000f101', 500, 'delivered', now());
SELECT is(
    t.djv(format('SELECT public.award_order_points(%L, %L)::text', (SELECT id FROM ord WHERE k = 'new'), 'p'))::jsonb,
    '{"tier": "Nivel 2", "points": 10, "outcome": "awarded"}'::jsonb,
    'an order earns at the level of its week, without counting itself');
SELECT is(
    t.djv(format('SELECT public.award_order_points(%L, %L)::text', (SELECT id FROM ord WHERE k = 'last_small'), 'p'))::jsonb,
    '{"tier": "Nivel 2", "points": 4, "outcome": "awarded"}'::jsonb,
    'an order of last week earns at the level of last week');
SELECT t.week_order('carla_new', '00000000-0000-0000-0000-00000000f102', 1000, 'delivered', now());
SELECT is(
    t.djv(format('SELECT public.award_order_points(%L, %L)::text', (SELECT id FROM ord WHERE k = 'carla_new'), 'p'))::jsonb,
    '{"tier": "Nivel 1", "points": 10, "outcome": "awarded"}'::jsonb,
    'and last week does not lift this one');

-- What Dana bought at the counter is not in public.orders under her account: Django sends it.
SELECT t.mk_user('00000000-0000-0000-0000-00000000f103', 'Dana Mostrador');
SELECT t.week_order('dana_old', '00000000-0000-0000-0000-00000000f103', 2000, 'delivered', now());
SELECT t.week_order('dana_new', '00000000-0000-0000-0000-00000000f103', 500, 'delivered', now());
SELECT is(
    t.djv(format('SELECT public.award_order_points(%L, %L, %s)::text',
                 (SELECT id FROM ord WHERE k = 'dana_new'), 'p', 4000))::jsonb,
    '{"tier": "Nivel 2", "points": 10, "outcome": "awarded"}'::jsonb,
    '4,000 at the counter and 2,000 online in the same week earn at level 2');
SELECT is(
    t.djv(format('SELECT public.award_order_points(%L, %L, %s)::text',
                 (SELECT id FROM ord WHERE k = 'dana_old'), 'p', -9000))::jsonb,
    '{"tier": "Nivel 1", "points": 20, "outcome": "awarded"}'::jsonb,
    'a negative counter amount takes nothing away');
SELECT ok(
    NOT has_function_privilege(r.rol, 'public.award_order_points(uuid, text, numeric)', 'EXECUTE'),
    format('%s cannot award points', r.rol))
FROM unnest(ARRAY['anon', 'authenticated']) AS r(rol);
SELECT is(
    (SELECT count(*)::integer FROM pg_proc WHERE proname = 'award_order_points'), 1,
    'there is one door to award points, not two');

SELECT ok(
    NOT has_function_privilege(r.rol, 'public._loyalty_week_spend(uuid, timestamptz, uuid)', 'EXECUTE'),
    format('%s cannot ask what somebody spent', r.rol))
FROM unnest(ARRAY['anon', 'authenticated']) AS r(rol);

SELECT * FROM finish();
ROLLBACK;
