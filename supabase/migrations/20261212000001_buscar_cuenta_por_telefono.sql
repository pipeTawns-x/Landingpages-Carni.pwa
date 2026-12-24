-- buscar_cuenta_por_telefono (R12, panel ronda 3).
--
-- Django cannot read public.profiles (its grant covers only id and role, on purpose:
-- 20261007042348_grant_django_profiles_select.sql), so a counter sale that knows only the phone
-- could not find the customer's web account. This door answers one question: which account owns
-- this phone, and a MASKED name so the cashier can confirm it with the customer, as at Oxxo.
--
-- profiles.phone is self-asserted (rls_policies: a customer updates its own row), so the phone
-- alone never proves ownership: the credit needs the cashier's confirmation, enforced in Django
-- (ventas/puntos_telefono.py). The full name never leaves the database: it is masked here.
--
-- Mask: first two characters of the first word + '***', plus ' ' + the initial of the second word
-- + '.' when there is one. 'Maria Castillo' -> 'Ma*** C.'. A blank name gives masked_name NULL.
-- No row when no profile matches, when the input has fewer than 10 digits, or when several
-- profiles share the phone. Both sides are compared on their last 10 digits (normalize_phone).
-- SECURITY DEFINER, search_path '', django only. Nothing existing changes when it is applied.

CREATE OR REPLACE FUNCTION public.find_account_by_phone(p_phone text)
RETURNS TABLE (account_id uuid, masked_name text)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_digits text := pg_catalog.right(pg_catalog.regexp_replace(coalesce(p_phone, ''), '[^0-9]', '', 'g'), 10);
    v_ids uuid[];
    v_name text;
    v_first text;
    v_second text;
BEGIN
    IF pg_catalog.char_length(v_digits) < 10 THEN
        RETURN;
    END IF;
    SELECT pg_catalog.array_agg(p.id) INTO v_ids
    FROM public.profiles AS p
    WHERE p.phone IS NOT NULL
      AND pg_catalog.right(pg_catalog.regexp_replace(p.phone, '[^0-9]', '', 'g'), 10) = v_digits;
    IF v_ids IS NULL OR pg_catalog.cardinality(v_ids) <> 1 THEN
        RETURN;
    END IF;
    SELECT pg_catalog.regexp_replace(pg_catalog.btrim(coalesce(p.full_name, '')), '\s+', ' ', 'g')
    INTO v_name
    FROM public.profiles AS p
    WHERE p.id = v_ids[1];
    v_first := pg_catalog.split_part(v_name, ' ', 1);
    v_second := pg_catalog.split_part(v_name, ' ', 2);
    account_id := v_ids[1];
    IF v_first = '' THEN
        masked_name := NULL;
    ELSE
        masked_name := pg_catalog.left(v_first, 2) || '***'
            || CASE WHEN v_second = '' THEN '' ELSE ' ' || pg_catalog.left(v_second, 1) || '.' END;
    END IF;
    RETURN NEXT;
END $$;

REVOKE ALL ON FUNCTION public.find_account_by_phone(text) FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.find_account_by_phone(text) TO django;

-- DOWN
-- DROP FUNCTION IF EXISTS public.find_account_by_phone(text);
