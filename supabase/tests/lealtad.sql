-- lealtad (migration 20261128000010_lealtad.sql).
--
-- Panel item 5 (Engram carni-mvp/prompt-tui-ronda-2): "Lealtad: niveles, reglas, porcentaje y
-- valor del punto en MXN". Levels (loyalty_tiers: from a lifetime spend, a percentage), rules
-- (loyalty_settings: value of a point in MXN, minimum order that earns, on/off) and a points ledger
-- (loyalty_movements). The balance stays in profiles.points, the column the customer already reads
-- through RLS (own row only), and it always equals the sum of the ledger. Django reads everything
-- and writes only through SECURITY DEFINER doors; customers read only their own balance.
-- Money is numeric; points are whole numbers.

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_user('00000000-0000-0000-0000-00000000c801', 'Cliente Ocho');
SELECT t.mk_user('00000000-0000-0000-0000-00000000c802', 'Cliente Nueve');
SELECT t.mk_product(9811, 'Arrachera LT', 400);
CREATE FUNCTION t.order_of(p_user uuid, p_total numeric, p_status text) RETURNS uuid LANGUAGE plpgsql AS $$
DECLARE
    v uuid;
BEGIN
    INSERT INTO public.orders (user_id, total, delivery_type, channel, status)
    VALUES (p_user, p_total, 'pickup', 'web', p_status) RETURNING id INTO v;
    RETURN v;
END $$;
CREATE FUNCTION t.dj(p_sql text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    v := t.code(p_sql);
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.djv(p_sql text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_django();
    EXECUTE p_sql INTO v;
    PERFORM t.reset();
    RETURN v;
END $$;
CREATE FUNCTION t.points(p_user uuid) RETURNS integer LANGUAGE sql STABLE AS $$
    SELECT points FROM public.profiles WHERE id = p_user
$$;

-- ---------------------------------------------------------------- shape, RLS and privileges
SELECT is((SELECT count(*) FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relrowsecurity
              AND relname IN ('loyalty_settings', 'loyalty_tiers', 'loyalty_movements')), 3::bigint,
          'RLS is on for the three loyalty tables');
SELECT is(t.privs('django', 'loyalty_settings') || '/' || t.privs('django', 'loyalty_tiers') || '/'
          || t.privs('django', 'loyalty_movements') || '/' || t.privs('django', 'panel_loyalty_customers'),
          'SELECT/SELECT/SELECT/SELECT', 'django only reads the loyalty tables and the panel view');
SELECT is(t.privs('anon', 'loyalty_settings') || t.privs('anon', 'loyalty_tiers') || t.privs('anon', 'loyalty_movements')
          || t.privs('authenticated', 'loyalty_settings') || t.privs('authenticated', 'loyalty_tiers')
          || t.privs('authenticated', 'loyalty_movements') || t.privs('anon', 'panel_loyalty_customers')
          || t.privs('authenticated', 'panel_loyalty_customers'), '',
          'anon and customers hold no privilege on them: their balance is profiles.points');
SELECT is(t.col('loyalty_settings', 'point_value_mxn'), 'numeric(12,2)|NOT NULL|1.00', 'the value of a point is numeric MXN');
SELECT is(t.col('loyalty_tiers', 'earn_pct'), 'numeric(5,2)|NOT NULL|', 'a percentage is numeric(5,2)');
SELECT is(t.col('loyalty_tiers', 'min_spend_mxn'), 'numeric(12,2)|NOT NULL|', 'a tier threshold is numeric MXN');
SELECT is(t.col('loyalty_movements', 'points'), 'integer|NOT NULL|', 'points are whole');
SELECT is((SELECT count(*) FROM unnest(ARRAY[
              'set_loyalty_settings(numeric, numeric, boolean, text)',
              'save_loyalty_tier(integer, text, numeric, numeric, text)',
              'delete_loyalty_tier(integer, text)',
              'award_order_points(uuid, text, numeric)',
              'adjust_loyalty_points(uuid, integer, text, text)']) s
            WHERE t.can_exec('django', s) AND NOT t.can_exec('anon', s) AND NOT t.can_exec('authenticated', s)),
          5::bigint, 'django, and only django, executes the five loyalty doors');
SELECT is((SELECT count(*) FROM pg_proc WHERE pronamespace = 'public'::regnamespace
              AND proname IN ('set_loyalty_settings', 'save_loyalty_tier', 'delete_loyalty_tier',
                              'award_order_points', 'adjust_loyalty_points')
              AND prosecdef AND proconfig @> ARRAY['search_path=""']), 5::bigint,
          'all five are SECURITY DEFINER with an empty search_path');
SELECT ok(NOT t.can_exec('authenticated', 'add_points(uuid, integer)') AND NOT t.can_exec('django', 'add_points(uuid, integer)')
          AND NOT t.can_exec('anon', 'add_points(uuid, integer)'),
          'the old add_points (no ledger) is closed: points change only through the ledger');

-- ---------------------------------------------------------------- rules (loyalty_settings)
SELECT is(t.djv($$SELECT public.set_loyalty_settings(0.50, 100, true, 'dueña')::text$$),
          '{"is_active": true, "min_order_mxn": "100.00", "point_value_mxn": "0.50"}',
          'the admin sets: a point is worth $0.50, orders from $100 earn, program on');
SELECT is(t.dj($$SELECT public.set_loyalty_settings(0, 100, true, 'dueña')$$), 'invalid_amount', 'a point worth $0 is refused');
SELECT is(t.dj($$SELECT public.set_loyalty_settings('NaN', 100, true, 'dueña')$$), 'invalid_amount', 'NaN is refused');
SELECT is(t.dj($$SELECT public.set_loyalty_settings(0.505, 100, true, 'dueña')$$), 'invalid_amount', 'below the cent is refused');
SELECT is(t.dj($$SELECT public.set_loyalty_settings(0.50, -1, true, 'dueña')$$), 'invalid_amount', 'a negative minimum is refused');
SELECT is(t.dj($$SELECT public.set_loyalty_settings(0.50, 100, true, ' ')$$), 'invalid_staff_ref', 'who changed it is required');

-- ---------------------------------------------------------------- levels (loyalty_tiers)
CREATE TEMP TABLE tier (name text PRIMARY KEY, id integer);
INSERT INTO tier VALUES ('Bronce', t.djv($$SELECT public.save_loyalty_tier(NULL, 'Bronce', 0, 2, 'dueña')::text$$)::integer);
INSERT INTO tier VALUES ('Plata',  t.djv($$SELECT public.save_loyalty_tier(NULL, 'Plata', 1000, 5, 'dueña')::text$$)::integer);
INSERT INTO tier VALUES ('Oro',    t.djv($$SELECT public.save_loyalty_tier(NULL, 'Oro', 5000, 10, 'dueña')::text$$)::integer);
SELECT is((SELECT string_agg(name || ':' || min_spend_mxn || ':' || earn_pct, ',' ORDER BY min_spend_mxn) FROM public.loyalty_tiers),
          'Bronce:0.00:2.00,Plata:1000.00:5.00,Oro:5000.00:10.00', 'three levels: from $0 2 %, from $1000 5 %, from $5000 10 %');
SELECT is(t.djv(format('SELECT public.save_loyalty_tier(%s, %L, 5000, 8, %L)::text', (SELECT id FROM tier WHERE name = 'Oro'), 'Oro', 'dueña'))::integer,
          (SELECT id FROM tier WHERE name = 'Oro'), 'editing a level keeps its id');
SELECT is((SELECT earn_pct FROM public.loyalty_tiers WHERE name = 'Oro'), 8.00::numeric, 'and changes its percentage');
SELECT is(t.dj($$SELECT public.save_loyalty_tier(NULL, 'Plata', 2000, 5, 'dueña')$$), 'duplicate_tier', 'two levels cannot share a name');
SELECT is(t.dj($$SELECT public.save_loyalty_tier(NULL, 'Platino', 1000, 6, 'dueña')$$), 'duplicate_tier', 'nor a threshold');
SELECT is(t.dj($$SELECT public.save_loyalty_tier(NULL, 'Cero', 300, 0, 'dueña')$$), 'invalid_amount', 'a level gives more than 0 %');
SELECT is(t.dj($$SELECT public.save_loyalty_tier(NULL, 'Mucho', 300, 101, 'dueña')$$), 'invalid_amount', 'and at most 100 %');
SELECT is(t.dj($$SELECT public.save_loyalty_tier(NULL, 'Raro', 300.001, 5, 'dueña')$$), 'invalid_amount', 'a threshold below the cent is refused');
SELECT is(t.dj($$SELECT public.save_loyalty_tier(NULL, '  ', 300, 5, 'dueña')$$), 'invalid_name', 'a level needs a name');
SELECT is(t.dj($$SELECT public.save_loyalty_tier(999999, 'X', 300, 5, 'dueña')$$), 'tier_not_found', 'editing an unknown level is refused');
INSERT INTO tier VALUES ('Temporal', t.djv($$SELECT public.save_loyalty_tier(NULL, 'Temporal', 300, 3, 'dueña')::text$$)::integer);
SELECT is(t.djv(format('SELECT public.delete_loyalty_tier(%s, %L)', (SELECT id FROM tier WHERE name = 'Temporal'), 'dueña')), 'deleted',
          'a level can be deleted');
SELECT is(t.djv(format('SELECT public.delete_loyalty_tier(%s, %L)', (SELECT id FROM tier WHERE name = 'Temporal'), 'dueña')), 'not_found',
          'deleting it again finds nothing');

-- ---------------------------------------------------------------- earning on a delivered order
CREATE TEMP TABLE ord (k text PRIMARY KEY, id uuid);
INSERT INTO ord VALUES ('old', t.order_of('00000000-0000-0000-0000-00000000c801', 1000, 'delivered')),
                       ('new', t.order_of('00000000-0000-0000-0000-00000000c801', 500, 'delivered')),
                       ('open', t.order_of('00000000-0000-0000-0000-00000000c801', 800, 'preparing')),
                       ('small', t.order_of('00000000-0000-0000-0000-00000000c802', 90, 'delivered')),
                       ('c2', t.order_of('00000000-0000-0000-0000-00000000c802', 400, 'delivered'));
CREATE TEMP TABLE aw AS SELECT t.djv(format('SELECT public.award_order_points(%L, %L)::text', (SELECT id FROM ord WHERE k = 'new'), 'dueña'))::jsonb AS v;
SELECT is((SELECT v FROM aw), '{"tier": "Plata", "points": 50, "outcome": "awarded"}'::jsonb,
          'a $500 order of a customer who already spent $1000 earns at Plata: 5 % = $25 = 50 points of $0.50');
SELECT is(t.points('00000000-0000-0000-0000-00000000c801'), 50, 'the balance is 50');
SELECT is((SELECT points || ':' || reason FROM public.loyalty_movements WHERE order_id = (SELECT id FROM ord WHERE k = 'new')),
          '50:earn', 'one earn movement on the ledger, with its order');
SELECT is(t.djv(format('SELECT public.award_order_points(%L, %L) ->> %L', (SELECT id FROM ord WHERE k = 'new'), 'dueña', 'outcome')),
          'already_awarded', 'an order earns once');
SELECT is(t.points('00000000-0000-0000-0000-00000000c801'), 50, 'and the balance did not move');
SELECT is(t.djv(format('SELECT public.award_order_points(%L, %L) ->> %L', (SELECT id FROM ord WHERE k = 'open'), 'dueña', 'outcome')),
          'not_eligible', 'an order not delivered yet earns nothing');
SELECT is(t.djv(format('SELECT public.award_order_points(%L, %L) ->> %L', (SELECT id FROM ord WHERE k = 'small'), 'dueña', 'outcome')),
          'not_eligible', 'an order below the $100 minimum earns nothing');
SELECT is(t.djv(format('SELECT public.award_order_points(%L, %L) ->> %L',
                       public.create_order_staff('[{"product_id": 9811, "mode": "money", "amount": "200"}]', 'Mostrador'), 'dueña', 'outcome')),
          'no_account', 'a counter order without an account earns nothing');
SELECT is(t.djv(format('SELECT public.award_order_points(%L, %L)::text', (SELECT id FROM ord WHERE k = 'c2'), 'dueña'))::jsonb,
          '{"tier": "Bronce", "points": 16, "outcome": "awarded"}'::jsonb,
          'a new customer earns at Bronce: 2 % of $400 = $8 = 16 points');
SELECT is(t.dj($$SELECT public.set_loyalty_settings(0.50, 100, false, 'dueña')$$), '', 'the admin switches the program off');
SELECT is(t.djv(format('SELECT public.award_order_points(%L, %L) ->> %L', (SELECT id FROM ord WHERE k = 'old'), 'dueña', 'outcome')),
          'program_inactive', 'while it is off, nothing is earned');
SELECT is(t.dj($$SELECT public.set_loyalty_settings(0.50, 100, true, 'dueña')$$), '', 'and back on');

-- ---------------------------------------------------------------- manual adjustment
SELECT is(t.djv($$SELECT public.adjust_loyalty_points('00000000-0000-0000-0000-00000000c801', 10, 'cumpleaños', 'dueña')::text$$),
          '60', 'the admin adds 10 points with a note: balance 60');
SELECT is(t.djv($$SELECT public.adjust_loyalty_points('00000000-0000-0000-0000-00000000c801', -20, 'canje: costilla', 'dueña')::text$$),
          '40', 'and takes 20 off for a redemption: balance 40');
SELECT is(t.dj($$SELECT public.adjust_loyalty_points('00000000-0000-0000-0000-00000000c801', -100, 'canje', 'dueña')$$),
          'insufficient_points', 'a balance never goes below zero');
SELECT is(t.dj($$SELECT public.adjust_loyalty_points('00000000-0000-0000-0000-00000000c801', 0, 'nada', 'dueña')$$),
          'invalid_amount', 'an adjustment of 0 is refused');
SELECT is(t.dj($$SELECT public.adjust_loyalty_points('00000000-0000-0000-0000-00000000c801', 5, ' ', 'dueña')$$),
          'reason_required', 'an adjustment needs a note');
SELECT is(t.dj($$SELECT public.adjust_loyalty_points('00000000-0000-0000-0000-00000000dead', 5, 'x', 'dueña')$$),
          'customer_not_found', 'an unknown customer is refused');

-- ---------------------------------------------------------------- the ledger and the panel view
SELECT is((SELECT count(*) FROM public.profiles p
            WHERE p.points <> coalesce((SELECT sum(m.points) FROM public.loyalty_movements m WHERE m.user_id = p.id), 0)),
          0::bigint, 'profiles.points = sum of loyalty_movements for every customer');
SELECT is((SELECT points || '|' || lifetime_spend_mxn || '|' || tier_name || '|' || earn_pct
             FROM public.panel_loyalty_customers WHERE user_id = '00000000-0000-0000-0000-00000000c801'),
          '40|1500.00|Plata|5.00', 'the panel sees balance, lifetime spend of delivered orders and level');

-- ---------------------------------------------------------------- customers read only their own balance
SELECT t.as_user('00000000-0000-0000-0000-00000000c801');
SELECT is((SELECT points FROM public.profiles WHERE id = '00000000-0000-0000-0000-00000000c801'), 40,
          'a customer reads their own balance');
SELECT is((SELECT count(*) FROM public.profiles WHERE id = '00000000-0000-0000-0000-00000000c802'), 0::bigint,
          'and cannot see another customer''s balance');
UPDATE public.profiles SET points = 9999 WHERE id = '00000000-0000-0000-0000-00000000c801';
SELECT t.reset();
SELECT is(t.points('00000000-0000-0000-0000-00000000c801'), 40, 'a customer cannot change their own points');
SELECT is(t.code($$SELECT t.as_user('00000000-0000-0000-0000-00000000c801'); SELECT count(*) FROM public.loyalty_movements$$),
          '42501', 'a customer cannot read the ledger');
RESET ROLE;
SELECT is(t.code($$SELECT t.as_user('00000000-0000-0000-0000-00000000c801'); SELECT public.adjust_loyalty_points('00000000-0000-0000-0000-00000000c801', 100, 'yo', 'yo')$$),
          '42501', 'a customer cannot give themselves points');
RESET ROLE;

SELECT * FROM finish();
ROLLBACK;
