-- perfil_propio_sin_puesto: whoever creates their own profile creates a customer.
--
-- `profiles_insert_own` (202604100002) only asked for the id to be one's own. The profile is born
-- by itself with the account (handle_new_user), so nobody needs that insert; but an account left
-- without its row could write it back with the role or the points it liked. An UPDATE already keeps
-- both (protect_profile_system_fields), so this closes the same door for the INSERT: the role is
-- `customer` and the points are zero. Only the owner of the store makes an administrator.
--
-- The trigger that creates the profile is SECURITY DEFINER and does not go through this policy.
-- Nothing stored changes when it is applied.

DROP POLICY IF EXISTS "profiles_insert_own" ON public.profiles;
CREATE POLICY "profiles_insert_own" ON public.profiles
    FOR INSERT
    WITH CHECK ((SELECT auth.uid()) = id AND role = 'customer' AND points = 0);

-- DOWN
-- DROP POLICY IF EXISTS "profiles_insert_own" ON public.profiles;
-- CREATE POLICY "profiles_insert_own" ON public.profiles
--     FOR INSERT
--     WITH CHECK (auth.uid() = id);
