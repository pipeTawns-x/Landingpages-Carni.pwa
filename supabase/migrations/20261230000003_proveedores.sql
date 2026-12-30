-- proveedores: who the store buys from, written once.
--
-- purchase_lots.supplier was free text on every lot. The same supplier could be written three ways,
-- correcting its name meant touching every purchase, and nothing could be added up by supplier. The
-- name depends on the supplier and not on the lot, so it moves to a table of its own (third normal
-- form) and the lot keeps only which one it was.
--
--   1. suppliers: one row per supplier. «rastro municipal» and «Rastro  Municipal» are the same one.
--   2. purchase_lots.supplier_id takes the place of the text. The names already written move here.
--   3. set_lot_supplier: finds the supplier by name, or writes it, and puts it on a lot.
--   4. rename_supplier: corrects a name. Given the name of another supplier, the two become one.
--   5. register_source_entry keeps its signature.
--
-- It needs clean_text (20261230000001).

-- 1. The supplier ------------------------------------------------------------------------------
CREATE TABLE public.suppliers (
    id         bigint      GENERATED ALWAYS AS IDENTITY,
    name       text        NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT suppliers_pkey PRIMARY KEY (id),
    CONSTRAINT suppliers_name_check CHECK (name = btrim(name) AND char_length(name) BETWEEN 1 AND 120)
);
CREATE UNIQUE INDEX suppliers_name_key ON public.suppliers (public.clean_text(name));
COMMENT ON TABLE public.suppliers IS 'Who the store buys from. Written only by set_lot_supplier and rename_supplier.';

ALTER TABLE public.suppliers ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.suppliers FROM PUBLIC, anon, authenticated;
REVOKE ALL ON SEQUENCE public.suppliers_id_seq FROM PUBLIC, anon, authenticated;
GRANT SELECT ON TABLE public.suppliers TO authenticated, django;
CREATE POLICY suppliers_admin_select ON public.suppliers
    FOR SELECT TO authenticated USING ((SELECT public.is_admin()));
CREATE POLICY suppliers_django_select ON public.suppliers
    FOR SELECT TO django USING (true);

-- One name as it is kept: no spaces around and one between words. NULL when nothing was written.
CREATE FUNCTION public._supplier_name(p_name text)
RETURNS text
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE SET search_path = ''
AS $$
    SELECT nullif(btrim(regexp_replace(p_name, '\s+', ' ', 'g')), '');
$$;

-- 2. The lot says which one --------------------------------------------------------------------
ALTER TABLE public.purchase_lots
    ADD COLUMN supplier_id bigint
        CONSTRAINT purchase_lots_supplier_id_fkey REFERENCES public.suppliers (id) ON DELETE RESTRICT;
CREATE INDEX purchase_lots_supplier_id_idx ON public.purchase_lots (supplier_id, created_at);

-- Each supplier keeps its name as it was written the first time.
INSERT INTO public.suppliers (name, created_at)
SELECT DISTINCT ON (public.clean_text(written.name)) written.name, written.created_at
FROM (
    SELECT public._supplier_name(l.supplier) AS name, l.created_at FROM public.purchase_lots AS l
) AS written
WHERE written.name IS NOT NULL
ORDER BY public.clean_text(written.name), written.created_at;

UPDATE public.purchase_lots AS l
SET supplier_id = s.id
FROM public.suppliers AS s
WHERE public.clean_text(public._supplier_name(l.supplier)) = public.clean_text(s.name);

ALTER TABLE public.purchase_lots DROP COLUMN supplier;

-- 3. Written with the purchase -----------------------------------------------------------------
CREATE FUNCTION public.set_lot_supplier(p_lot_id bigint, p_supplier text)
RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_name text := public._supplier_name(p_supplier);
    v_id   bigint;
BEGIN
    IF char_length(v_name) > 120 THEN
        RAISE EXCEPTION 'invalid_supplier: at most 120 characters';
    END IF;
    IF v_name IS NOT NULL THEN
        -- One statement, so two purchases at once never write the same supplier twice.
        INSERT INTO public.suppliers AS s (name) VALUES (v_name)
        ON CONFLICT (public.clean_text(name)) DO UPDATE SET name = s.name
        RETURNING s.id INTO v_id;
    END IF;
    UPDATE public.purchase_lots SET supplier_id = v_id WHERE id = p_lot_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'lot_not_found: %', coalesce(p_lot_id::text, 'NULL');
    END IF;
    RETURN p_lot_id;
END
$$;

-- 4. Corrected once for every purchase ---------------------------------------------------------
CREATE FUNCTION public.rename_supplier(p_supplier_id bigint, p_name text)
RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_name text := public._supplier_name(p_name);
    v_same bigint;
BEGIN
    IF v_name IS NULL OR char_length(v_name) > 120 THEN
        RAISE EXCEPTION 'invalid_supplier: between 1 and 120 characters';
    END IF;
    -- Both rows, always in the same order, so two corrections at once wait instead of crossing.
    PERFORM 1 FROM public.suppliers AS s
      WHERE s.id = p_supplier_id OR public.clean_text(s.name) = public.clean_text(v_name)
      ORDER BY s.id
        FOR UPDATE;
    IF NOT EXISTS (SELECT 1 FROM public.suppliers AS s WHERE s.id = p_supplier_id) THEN
        RAISE EXCEPTION 'supplier_not_found: %', coalesce(p_supplier_id::text, 'NULL');
    END IF;
    SELECT s.id INTO v_same
      FROM public.suppliers AS s
     WHERE public.clean_text(s.name) = public.clean_text(v_name) AND s.id <> p_supplier_id;
    IF v_same IS NULL THEN
        UPDATE public.suppliers SET name = v_name WHERE id = p_supplier_id;
        RETURN p_supplier_id;
    END IF;
    UPDATE public.purchase_lots SET supplier_id = v_same WHERE supplier_id = p_supplier_id;
    DELETE FROM public.suppliers WHERE id = p_supplier_id;
    RETURN v_same;
END
$$;

-- 5. The entry of a source, as it was called ---------------------------------------------------
CREATE OR REPLACE FUNCTION public.register_source_entry(
    p_product_id integer,
    p_qty        numeric,
    p_total_cost numeric,
    p_supplier   text,
    p_note       text DEFAULT NULL,
    p_staff_ref  text DEFAULT NULL
) RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
    RETURN public.set_lot_supplier(
        public.register_purchase(p_product_id, p_qty, p_total_cost, p_note, p_staff_ref), p_supplier
    );
END
$$;

REVOKE ALL ON FUNCTION public._supplier_name(text), public.set_lot_supplier(bigint, text),
                       public.rename_supplier(bigint, text)
    FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.set_lot_supplier(bigint, text), public.rename_supplier(bigint, text)
    TO django;

-- DOWN
-- ALTER TABLE public.purchase_lots
--     ADD COLUMN supplier text CHECK (char_length(supplier) <= 120);
-- UPDATE public.purchase_lots AS l SET supplier = s.name
--   FROM public.suppliers AS s WHERE s.id = l.supplier_id;
-- CREATE OR REPLACE FUNCTION public.register_source_entry(
--     p_product_id integer,
--     p_qty        numeric,
--     p_total_cost numeric,
--     p_supplier   text,
--     p_note       text DEFAULT NULL,
--     p_staff_ref  text DEFAULT NULL
-- ) RETURNS bigint
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_lot bigint;
-- BEGIN
--     IF char_length(p_supplier) > 120 THEN
--         RAISE EXCEPTION 'invalid_supplier: at most 120 characters';
--     END IF;
--     v_lot := public.register_purchase(p_product_id, p_qty, p_total_cost, p_note, p_staff_ref);
--     UPDATE public.purchase_lots SET supplier = nullif(btrim(p_supplier), '') WHERE id = v_lot;
--     RETURN v_lot;
-- END
-- $$;
-- DROP FUNCTION public.rename_supplier(bigint, text);
-- DROP FUNCTION public.set_lot_supplier(bigint, text);
-- ALTER TABLE public.purchase_lots DROP COLUMN supplier_id;
-- DROP TABLE public.suppliers;
-- DROP FUNCTION public._supplier_name(text);
