-- cuenta_con_telefono_verificado: whose account may be given a place in the team.
--
-- find_account_by_phone (20261212000001) looks at profiles.phone, which each person writes on their
-- own row. That is enough for the cashier, who has the customer in front, and not for giving a job:
-- anyone could write a worker's phone and wait to be added in their place. This door looks at
-- auth.users, where Supabase Auth writes the phone only after its owner typed the code of the SMS
-- (phone_confirmed_at). auth.users.phone is unique, so there is one account per number at most, and
-- somebody else writing the same phone in their profile neither takes nor hides it.
--
-- No row: nobody proved that phone, fewer than 10 digits, another country, or a blank name (there
-- would be nothing to confirm). The page of the store only registers Mexican phones: '52' + ten.
-- The name leaves masked, as in the other door: 'Maria Castillo' -> 'Ma*** C.'.
-- SECURITY DEFINER, search_path '', django only. Nothing existing changes when it is applied.
-- Order: after 20261230000003_proveedores.sql. Test: supabase/tests/cuenta_con_telefono_verificado.sql.

CREATE OR REPLACE FUNCTION public.find_verified_account_by_phone(p_phone text)
RETURNS TABLE (account_id uuid, masked_name text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
AS $$
    SELECT p.id,
           pg_catalog.left(n.words[1], 2) || '***'
               || CASE WHEN n.words[2] IS NULL THEN ''
                       ELSE ' ' || pg_catalog.left(n.words[2], 1) || '.' END
    FROM (
        SELECT pg_catalog.regexp_replace(coalesce(p_phone, ''), '[^0-9]', '', 'g') AS digits
    ) AS d
    JOIN auth.users AS u ON u.phone = '52' || pg_catalog.right(d.digits, 10)
    JOIN public.profiles AS p ON p.id = u.id
    CROSS JOIN LATERAL (
        SELECT pg_catalog.regexp_split_to_array(pg_catalog.btrim(p.full_name), '\s+') AS words
    ) AS n
    WHERE pg_catalog.char_length(d.digits) >= 10
      AND u.phone_confirmed_at IS NOT NULL
      AND n.words[1] <> ''
$$;

REVOKE ALL ON FUNCTION public.find_verified_account_by_phone(text)
    FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.find_verified_account_by_phone(text) TO django;

-- DOWN
-- DROP FUNCTION IF EXISTS public.find_verified_account_by_phone(text);
