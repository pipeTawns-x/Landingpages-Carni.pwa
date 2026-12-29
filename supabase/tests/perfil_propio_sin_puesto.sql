-- perfil_propio_sin_puesto (migration 20261229000005_perfil_propio_sin_puesto.sql).
--
-- An account whose profile is missing may write its own again, as a customer with no points and
-- nothing else. The account that signs up still gets its profile from the trigger.

BEGIN;
SELECT * FROM no_plan();

SELECT t.mk_user('00000000-0000-0000-0000-00000000c801', 'Cliente Ocho');
SELECT t.mk_user('00000000-0000-0000-0000-00000000c802', 'Cliente Nueve');
SELECT is((SELECT role || ' ' || points FROM public.profiles WHERE id = '00000000-0000-0000-0000-00000000c801'),
          'customer 0', 'signing up creates the profile of a customer');

DELETE FROM public.profiles WHERE id IN ('00000000-0000-0000-0000-00000000c801', '00000000-0000-0000-0000-00000000c802');

-- An insert of the signed-in customer: '' when it goes in, else the SQLSTATE.
CREATE FUNCTION t.write_profile(p_id text, p_role text, p_points int) RETURNS text LANGUAGE plpgsql AS $$
DECLARE
    v text;
BEGIN
    PERFORM t.as_user('00000000-0000-0000-0000-00000000c801');
    v := t.code(format('INSERT INTO public.profiles (id, full_name, role, points) VALUES (%L, %L, %L, %s)',
                       p_id, 'Cliente Ocho', p_role, p_points));
    PERFORM t.reset();
    RETURN v;
END $$;

SELECT is(t.write_profile('00000000-0000-0000-0000-00000000c801', 'admin', 0), '42501', 'nobody makes themselves an administrator');
SELECT is(t.write_profile('00000000-0000-0000-0000-00000000c801', 'customer', 500), '42501', 'nor gives themselves points');
SELECT is(t.write_profile('00000000-0000-0000-0000-00000000c802', 'customer', 0), '42501', 'nor writes the profile of somebody else');
SELECT is(t.write_profile('00000000-0000-0000-0000-00000000c801', 'customer', 0), '', 'their own profile, as a customer, goes in');
SELECT is((SELECT role || ' ' || points FROM public.profiles WHERE id = '00000000-0000-0000-0000-00000000c801'),
          'customer 0', 'and it is the one of a customer with no points');

SELECT * FROM finish();
ROLLBACK;
