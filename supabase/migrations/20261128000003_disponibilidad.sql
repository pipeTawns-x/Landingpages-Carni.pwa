-- =============================================================================================
-- 20261128000003_disponibilidad.sql  (round 2, datos R2: availability per product)
--
-- WRITTEN FOR REVIEW. NOT APPLIED. Eduardo applies it; no agent runs it against a shared database.
-- Proven only on the throwaway database of supabase/tests/correr.sh.
--
-- What it fixes. Panel item 3 (Engram carni-mvp/prompt-tui-ronda-2) asks for availability per
-- product: "sin stock hasta nuevo aviso" and "disponible a partir de HH:MM". products has only
-- is_active (hides the product) and stock (never blocks a sale, rule 2); nothing says "it exists
-- but cannot be ordered now".
--
-- What it adds:
--   1. products.availability ('available' | 'out_until_notice' | 'available_from') and
--      products.available_from (timestamptz, set only for 'available_from'). A constant default:
--      no table rewrite.
--   2. set_product_availability(product, state, 'HH:MM' or NULL, staff) -> jsonb (django only).
--      'HH:MM' is Mexico City time, stored as its next occurrence (today, or tomorrow if it passed).
--   3. product_availability (view): product_id, orderable, reason, available_from. A time that has
--      passed reads as available, so no job has to reset it. SELECT for django, anon, customers
--      (the catalog shows it); active products only.
--   4. A BEFORE INSERT trigger on checkout_attempts: a line of a product that is not orderable
--      raises product_unavailable, so no new checkout includes it. A checkout already open is not
--      touched: once paid, complete_checkout_attempt creates the order (rule 2). Staff orders at the
--      counter are not touched either.
--
-- What breaks when applied: nothing; every product starts 'available'.
-- Lock: ALTER TABLE products ADD COLUMN with constant defaults and CHECKs takes ACCESS EXCLUSIVE on
-- products for milliseconds (the CHECKs scan the table once; 53 rows). CREATE TRIGGER takes SHARE ROW
-- EXCLUSIVE on checkout_attempts.
-- Order: after 20261128000002_panel_kpis_pagados.sql. Test: supabase/tests/disponibilidad.sql.
-- =============================================================================================

ALTER TABLE public.products
    ADD COLUMN availability text NOT NULL DEFAULT 'available'
        CONSTRAINT products_availability_check
        CHECK (availability IN ('available', 'out_until_notice', 'available_from')),
    ADD COLUMN available_from timestamptz,
    ADD CONSTRAINT products_available_from_check
        CHECK ((availability = 'available_from') = (available_from IS NOT NULL));

-- Errors: invalid_availability, invalid_time, invalid_staff_ref, product_not_found.
CREATE FUNCTION public.set_product_availability(
    p_product_id integer,
    p_state      text,
    p_from_hhmm  text,
    p_staff_ref  text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_who   text := btrim(p_staff_ref);
    v_local timestamp;
    v_at    timestamptz;
BEGIN
    IF p_state IS NULL OR p_state NOT IN ('available', 'out_until_notice', 'available_from') THEN
        RAISE EXCEPTION 'invalid_availability: available, out_until_notice or available_from';
    END IF;
    IF (p_state = 'available_from') <> (p_from_hhmm IS NOT NULL) THEN
        RAISE EXCEPTION 'invalid_time: only available_from takes a time, and it needs one';
    END IF;
    IF v_who IS NULL OR v_who = '' OR char_length(v_who) > 100 THEN
        RAISE EXCEPTION 'invalid_staff_ref: who did it, at most 100 characters';
    END IF;
    IF p_state = 'available_from' THEN
        IF p_from_hhmm !~ '^([01][0-9]|2[0-3]):[0-5][0-9]$' THEN
            RAISE EXCEPTION 'invalid_time: HH:MM between 00:00 and 23:59';
        END IF;
        -- The next occurrence of HH:MM on the Mexico City clock.
        v_local := (now() AT TIME ZONE 'America/Mexico_City')::date + p_from_hhmm::time;
        IF v_local <= (now() AT TIME ZONE 'America/Mexico_City') THEN
            v_local := v_local + interval '1 day';
        END IF;
        v_at := v_local AT TIME ZONE 'America/Mexico_City';
    END IF;

    UPDATE public.products
       SET availability = p_state, available_from = v_at
     WHERE id = p_product_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'product_not_found: %', coalesce(p_product_id::text, 'NULL');
    END IF;
    RETURN jsonb_build_object('product_id', p_product_id, 'availability', p_state, 'available_from', v_at);
END
$$;

-- What the catalog asks: can this product be ordered now, and if not, why.
CREATE VIEW public.product_availability AS
SELECT p.id AS product_id,
       (p.availability = 'available'
        OR (p.availability = 'available_from' AND p.available_from <= now())) AS orderable,
       CASE WHEN p.availability = 'available_from' AND p.available_from <= now() THEN 'available'
            ELSE p.availability END AS reason,
       CASE WHEN p.availability = 'available_from' AND p.available_from > now() THEN p.available_from END
           AS available_from
FROM public.products p
WHERE p.is_active;

-- No new checkout with a product that cannot be ordered now.
CREATE FUNCTION public._checkout_attempt_availability() RETURNS trigger
LANGUAGE plpgsql SET search_path = ''
AS $$
DECLARE
    v_name text;
BEGIN
    SELECT p.name INTO v_name
      FROM jsonb_array_elements(NEW.lines) l
      JOIN public.products p ON p.id = (l ->> 'product_id')::integer
     WHERE NOT (p.availability = 'available'
                OR (p.availability = 'available_from' AND p.available_from <= now()))
     ORDER BY p.id
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'product_unavailable: % cannot be ordered right now', v_name;
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER checkout_attempts_availability
    BEFORE INSERT ON public.checkout_attempts
    FOR EACH ROW EXECUTE FUNCTION public._checkout_attempt_availability();

REVOKE EXECUTE ON FUNCTION public._checkout_attempt_availability() FROM PUBLIC, anon, authenticated;
REVOKE EXECUTE ON FUNCTION public.set_product_availability(integer, text, text, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.set_product_availability(integer, text, text, text) TO django;
REVOKE ALL ON public.product_availability FROM PUBLIC, anon, authenticated, django;
GRANT SELECT ON public.product_availability TO django, anon, authenticated;

-- DOWN
-- DROP TRIGGER checkout_attempts_availability ON public.checkout_attempts;
-- DROP FUNCTION public._checkout_attempt_availability();
-- DROP VIEW public.product_availability;
-- DROP FUNCTION public.set_product_availability(integer, text, text, text);
-- ALTER TABLE public.products
--     DROP CONSTRAINT products_available_from_check,
--     DROP COLUMN available_from,
--     DROP COLUMN availability;
