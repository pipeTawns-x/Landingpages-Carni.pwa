-- =============================================================================================
-- 20261128000004_minimos_editables.sql  (round 2, datos R2: minimum purchase editable from the panel)
--
-- WRITTEN FOR REVIEW. NOT APPLIED. Eduardo applies it; no agent runs it against a shared database.
-- Proven only on the throwaway database of supabase/tests/correr.sh.
--
-- What it fixes. Panel item 7 (Engram carni-mvp/prompt-tui-ronda-2): "mínimo de compra por tipo de
-- entrega (hoy no existe en backend/panel/)". store_settings (202608210001:73-90) holds
-- min_order_pickup and min_order_delivery, and only a Supabase admin session can write it
-- (202608250001:155-165). The django role reads it (20261126000006:228) and cannot write it, so the
-- Django panel has no way to edit the minimums.
--
-- What it adds:
--   1. store_settings.updated_by_staff (text): who changed it from the Django panel. updated_by
--      (uuid, filled by the marcar_store_settings trigger with auth.uid()) stays for Supabase sessions.
--   2. set_store_minimums(pickup, delivery, staff) -> jsonb (django only). Each minimum is numeric
--      in cents, 0 or more, and not above shop_settings.order_max_mxn. No table privilege changes:
--      django keeps SELECT only, customers keep the existing admin-only RLS.
-- open_checkout_attempt already reads store_settings on each call, so a change applies at once.
--
-- What breaks when applied: nothing. Lock: ADD COLUMN (nullable, CHECK) takes ACCESS EXCLUSIVE on
-- the one-row store_settings for milliseconds.
-- Order: after 20261128000003_disponibilidad.sql. Test: supabase/tests/minimos_editables.sql.
-- =============================================================================================

ALTER TABLE public.store_settings
    ADD COLUMN updated_by_staff text CONSTRAINT store_settings_updated_by_staff_check
        CHECK (char_length(updated_by_staff) BETWEEN 1 AND 100);

-- Errors: invalid_amount, invalid_staff_ref.
CREATE FUNCTION public.set_store_minimums(
    p_min_pickup   numeric,
    p_min_delivery numeric,
    p_staff_ref    text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_who text := btrim(p_staff_ref);
    v_max numeric;
    v_row record;
BEGIN
    SELECT s.order_max_mxn INTO v_max FROM public.shop_settings s;
    IF p_min_pickup IS NULL OR p_min_delivery IS NULL
       OR 'NaN'::numeric IN (p_min_pickup, p_min_delivery)
       OR p_min_pickup < 0 OR p_min_delivery < 0
       OR p_min_pickup <> round(p_min_pickup, 2) OR p_min_delivery <> round(p_min_delivery, 2)
       OR p_min_pickup > v_max OR p_min_delivery > v_max THEN
        RAISE EXCEPTION 'invalid_amount: each minimum is between 0 and % MXN, in cents', v_max;
    END IF;
    IF v_who IS NULL OR v_who = '' OR char_length(v_who) > 100 THEN
        RAISE EXCEPTION 'invalid_staff_ref: who changed it, at most 100 characters';
    END IF;
    UPDATE public.store_settings
       SET min_order_pickup = p_min_pickup, min_order_delivery = p_min_delivery, updated_by_staff = v_who
     WHERE id = 1
    RETURNING min_order_pickup, min_order_delivery, updated_at INTO v_row;
    RETURN jsonb_build_object('min_order_pickup', v_row.min_order_pickup::text,
                              'min_order_delivery', v_row.min_order_delivery::text,
                              'updated_at', v_row.updated_at);
END
$$;

REVOKE EXECUTE ON FUNCTION public.set_store_minimums(numeric, numeric, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.set_store_minimums(numeric, numeric, text) TO django;

-- DOWN
-- DROP FUNCTION public.set_store_minimums(numeric, numeric, text);
-- ALTER TABLE public.store_settings DROP COLUMN updated_by_staff;
