-- buscar_sin_acentos: one way to compare texts without capitals, accents or spare spaces.
--
-- «carbon» did not find «Carbón de Mezquite». `clean_text` leaves a text ready to be compared: no
-- spaces at its ends, in capitals, and every letter without its accent (ñ counts as n). The store
-- puts both sides of a search through it, what was typed and what is stored, so there is one rule.
--
-- It reads no table; even so only the backend may call it, like every function of the store.
-- Nothing stored changes when it is applied.

CREATE OR REPLACE FUNCTION public.clean_text(p_text text)
RETURNS text
LANGUAGE sql
IMMUTABLE
STRICT
PARALLEL SAFE
SET search_path = ''
AS $$
    -- NFKD writes «ó» as «o» and its accent apart; the range is the one of the accents.
    SELECT upper(regexp_replace(normalize(btrim(p_text), NFKD), '[\u0300-\u036f]', '', 'g'));
$$;

REVOKE ALL ON FUNCTION public.clean_text(text) FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.clean_text(text) TO django;

-- DOWN
-- DROP FUNCTION IF EXISTS public.clean_text(text);
