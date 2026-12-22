-- Packages and the landing picks (odd/tasks/paquetes-desde-el-administrador.md, P2).
--
-- A package is a product (products) with contents. It has no stock of its own: when it is paid, or
-- the staff confirms it, what leaves the stock are the products it brings, and what is missing is
-- owed per product.
--   1. packages, package_items: the contents the admin builds; a package never holds a package.
--   2. order_item_components: the frozen copy per order line, written by a trigger when the line is
--      born, so editing a package never changes what was already sold.
--   3. landing_picks: the products the admin puts in the sections of the landing page. The limit per
--      section lives in the panel.
--   4. _order_stock_split (20261128000001) and _lock_order_products (20261126000002) read the copy.
--   5. panel_orders: a package line carries its components.
--   6. _checkout_attempt_availability and product_availability (20261128000003): a package with a cut
--      that cannot be supplied is not orderable.
-- The DOWN refuses while a package or the copy of a sold one exists: dropping them would lose what the
-- owner built and what a customer paid for.

SET LOCAL lock_timeout = '5s';

-- 1. Contents ----------------------------------------------------------------------------------
CREATE TABLE public.packages (
    product_id integer  PRIMARY KEY REFERENCES public.products (id) ON DELETE CASCADE,
    serves     smallint CHECK (serves BETWEEN 1 AND 500)
);

CREATE TABLE public.package_items (
    id         bigint        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    package_id integer       NOT NULL REFERENCES public.packages (product_id) ON DELETE CASCADE,
    -- NULL = a text the store does not count.
    product_id integer       REFERENCES public.products (id) ON DELETE RESTRICT,
    name       text          NOT NULL DEFAULT '' CHECK (char_length(name) <= 80),
    -- Per package, in the unit the product's stock is kept in.
    amount     numeric(10,3) NOT NULL CHECK (amount > 0 AND amount <= 1000),
    unit       text          NOT NULL CHECK (unit IN ('kg', 'piece', 'package')),
    detail     text          NOT NULL DEFAULT '' CHECK (char_length(detail) <= 60),
    is_extra   boolean       NOT NULL DEFAULT false,
    position   smallint      NOT NULL DEFAULT 0,
    CONSTRAINT package_items_product_or_name CHECK (product_id IS NOT NULL OR btrim(name) <> ''),
    CONSTRAINT package_items_whole_amount CHECK (unit = 'kg' OR amount = trunc(amount)),
    -- Also the index of package_id. Text lines (NULL) may repeat.
    CONSTRAINT package_items_product_once UNIQUE (package_id, product_id)
);
CREATE INDEX idx_package_items_product ON public.package_items (product_id);

-- 2. No package inside a package ----------------------------------------------------------------
-- Both sides lock the product row first, so two sessions cannot each pass the other's check.
CREATE FUNCTION public._check_package_line() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
    PERFORM 1 FROM public.products WHERE id = NEW.product_id FOR NO KEY UPDATE;
    IF EXISTS (SELECT 1 FROM public.packages WHERE product_id = NEW.product_id) THEN
        RAISE EXCEPTION 'package_in_package: product % is a package', NEW.product_id;
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER package_items_no_package
    BEFORE INSERT OR UPDATE OF product_id ON public.package_items
    FOR EACH ROW EXECUTE FUNCTION public._check_package_line();

CREATE FUNCTION public._check_package_product() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
    PERFORM 1 FROM public.products WHERE id = NEW.product_id FOR NO KEY UPDATE;
    IF EXISTS (SELECT 1 FROM public.package_items WHERE product_id = NEW.product_id) THEN
        RAISE EXCEPTION 'package_in_package: product % is already inside a package', NEW.product_id;
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER packages_not_a_line
    BEFORE INSERT OR UPDATE OF product_id ON public.packages
    FOR EACH ROW EXECUTE FUNCTION public._check_package_product();

-- A line counts its product in the unit of its stock. If that unit changed under the package, the
-- sale would find nothing to take and owe the cut every time.
CREATE FUNCTION public._check_packed_unit() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM public.package_items WHERE product_id = NEW.id) THEN
        RAISE EXCEPTION 'product_in_package: product % is counted inside a package', NEW.id;
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER products_packed_unit
    BEFORE UPDATE OF stock_unit ON public.products
    FOR EACH ROW WHEN (OLD.stock_unit IS DISTINCT FROM NEW.stock_unit)
    EXECUTE FUNCTION public._check_packed_unit();

-- 3. The frozen copy ----------------------------------------------------------------------------
CREATE TABLE public.order_item_components (
    id            bigint        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_item_id integer       NOT NULL REFERENCES public.order_items (id) ON DELETE CASCADE,
    product_id    integer       REFERENCES public.products (id) ON DELETE RESTRICT,
    name          text          NOT NULL CHECK (name <> ''),
    -- Per package, not multiplied by the pieces of the line.
    amount        numeric(10,3) NOT NULL CHECK (amount > 0),
    unit          text          NOT NULL CHECK (unit IN ('kg', 'piece', 'package')),
    detail        text          NOT NULL DEFAULT '',
    is_extra      boolean       NOT NULL DEFAULT false,
    position      smallint      NOT NULL DEFAULT 0
);
CREATE INDEX idx_order_item_components_item ON public.order_item_components (order_item_id);
CREATE INDEX idx_order_item_components_product ON public.order_item_components (product_id);

-- On the table, not in the order functions: web, counter and staff orders all insert here.
CREATE FUNCTION public._copy_package_contents() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
    INSERT INTO public.order_item_components
        (order_item_id, product_id, name, amount, unit, detail, is_extra, position)
    SELECT NEW.id, i.product_id, coalesce(p.name, i.name), i.amount, i.unit, i.detail, i.is_extra, i.position
    FROM public.package_items i
    LEFT JOIN public.products p ON p.id = i.product_id
    WHERE i.package_id = NEW.product_id
    ORDER BY i.position, i.id;
    RETURN NULL;
END
$$;
CREATE TRIGGER order_items_copy_package
    AFTER INSERT ON public.order_items
    FOR EACH ROW EXECUTE FUNCTION public._copy_package_contents();

-- 4. Landing picks ------------------------------------------------------------------------------
CREATE TABLE public.landing_picks (
    id         bigint   GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    section    text     NOT NULL CHECK (section IN ('carousel', 'new', 'popular')),
    product_id integer  NOT NULL REFERENCES public.products (id) ON DELETE CASCADE,
    position   smallint NOT NULL DEFAULT 0,
    CONSTRAINT landing_picks_section_product_key UNIQUE (section, product_id)
);
CREATE INDEX idx_landing_picks_product ON public.landing_picks (product_id);

-- 5. Stock ---------------------------------------------------------------------------------------
-- The split of 20261128000001 with one change: what is sold are the loose lines plus the contents of
-- the package lines. A line with a copy is a package line and never takes the package's own stock,
-- even if track_stock was turned on by mistake.
CREATE OR REPLACE FUNCTION public._order_stock_split(p_order_id uuid)
RETURNS TABLE (holder_id integer, sold_id integer, qty numeric, short_qty numeric, short_msg text)
LANGUAGE plpgsql STABLE SET search_path = ''
AS $$
DECLARE
    v_row     record;
    v_used    jsonb := '{}'::jsonb;   -- what earlier lines already took, per holder
    v_avail   numeric;
    v_own     numeric;
    v_rest    numeric;
    v_rest_kg numeric;
    v_take    numeric;                -- in the unit of the product sold
    v_take_kg numeric;
BEGIN
    FOR v_row IN
        WITH sold AS (
            -- Loose lines: the kilos of the line, or its pieces.
            SELECT oi.product_id AS pid, oi.quantity_kg AS kg, oi.pieces::numeric AS units, false AS packed
            FROM public.order_items oi
            WHERE oi.order_id = p_order_id
              AND NOT EXISTS (SELECT 1 FROM public.order_item_components c WHERE c.order_item_id = oi.id)
            UNION ALL
            -- Package lines: amount per package times the packages, in kilos or in units.
            SELECT c.product_id,
                   CASE WHEN c.unit =  'kg' THEN c.amount * coalesce(oi.pieces, 1) ELSE 0 END,
                   CASE WHEN c.unit <> 'kg' THEN c.amount * coalesce(oi.pieces, 1) END,
                   true
            FROM public.order_items oi
            JOIN public.order_item_components c ON c.order_item_id = oi.id
            WHERE oi.order_id = p_order_id AND c.product_id IS NOT NULL
        )
        SELECT s.pid, p.name AS pname, p.stock AS stock, p.track_stock,
               p.stock_unit, p.source_product_id AS src, cs.avg_piece_weight_kg AS piece_kg,
               -- A product counted in pieces needs whole pieces, also for a weight or money line
               -- closed before the product switched to pieces: its kilos round up to pieces of the
               -- standard weight (F3). A package that counts pieces of a product kept in kilos weighs
               -- them the same way; a loose line of pieces of it takes nothing, as before.
               sum(CASE WHEN p.stock_unit <> 'piece'
                        THEN CASE WHEN s.packed AND s.units IS NOT NULL
                                  THEN coalesce(s.units * cs.avg_piece_weight_kg, 0) ELSE s.kg END
                        WHEN s.units IS NOT NULL THEN s.units
                        ELSE ceil(s.kg / cs.avg_piece_weight_kg) END) AS need,
               -- ...unless it has no standard weight: then nothing can say how much it takes.
               bool_or(cs.avg_piece_weight_kg IS NULL
                       AND CASE WHEN p.stock_unit = 'piece' THEN s.units IS NULL AND s.kg > 0
                                ELSE s.packed AND s.units > 0 END) AS unweighable
        FROM sold s
        JOIN public.products p ON p.id = s.pid
        LEFT JOIN public.product_cut_specs cs ON cs.product_id = p.id
        WHERE p.track_stock OR p.source_product_id IS NOT NULL
        GROUP BY s.pid, p.name, p.stock, p.track_stock, p.stock_unit,
                 p.source_product_id, cs.avg_piece_weight_kg
        ORDER BY s.pid
    LOOP
        -- A weight line of a piece product with no standard weight: owe at least one piece and say
        -- why. products_piece_stock_needs_pieces sells a piece product only by pieces, so this is
        -- only reached when the product switched to pieces after the line was closed.
        IF v_row.unweighable THEN
            holder_id := v_row.pid; sold_id := v_row.pid; qty := 0;
            short_qty := greatest(coalesce(v_row.need, 0), 1);
            short_msg := format('%s has no standard piece weight', v_row.pname);
            RETURN NEXT;
            CONTINUE;
        END IF;
        CONTINUE WHEN v_row.need <= 0;
        v_own := 0;
        IF v_row.track_stock THEN
            v_avail := v_row.stock - coalesce((v_used ->> v_row.pid::text)::numeric, 0);
            v_own := least(greatest(v_avail, 0), v_row.need);
        END IF;
        IF v_own > 0 THEN
            v_used := v_used || jsonb_build_object(v_row.pid::text,
                          coalesce((v_used ->> v_row.pid::text)::numeric, 0) + v_own);
            holder_id := v_row.pid; sold_id := v_row.pid; qty := v_own; short_qty := 0; short_msg := NULL;
            RETURN NEXT;
        END IF;
        v_rest := v_row.need - v_own;
        CONTINUE WHEN v_rest <= 0;

        IF v_row.src IS NULL THEN
            holder_id := v_row.pid; sold_id := v_row.pid; qty := 0; short_qty := v_rest;
            short_msg := format('%s needs %s, only %s in stock', v_row.pname, v_row.need, v_row.stock);
            RETURN NEXT;
            CONTINUE;
        END IF;
        IF v_row.stock_unit = 'piece' AND v_row.piece_kg IS NULL THEN
            holder_id := v_row.src; sold_id := v_row.pid; qty := 0; short_qty := v_rest;
            short_msg := format('%s has no standard piece weight', v_row.pname);
            RETURN NEXT;
            CONTINUE;
        END IF;

        -- Exactly the grams sold (L25): no yield factor enters the deduction.
        v_rest_kg := round(CASE WHEN v_row.stock_unit = 'piece'
                                THEN v_rest * v_row.piece_kg ELSE v_rest END, 3);
        SELECT s.stock - coalesce((v_used ->> s.id::text)::numeric, 0)
          INTO v_avail FROM public.products s WHERE s.id = v_row.src;
        v_avail := greatest(coalesce(v_avail, 0), 0);
        IF v_avail >= v_rest_kg THEN
            v_take := v_rest;
            v_take_kg := v_rest_kg;
        ELSIF v_row.stock_unit = 'piece' THEN
            -- Whole pieces only (rule 5): the source gives the pieces it can cover.
            v_take := least(floor(v_avail / v_row.piece_kg), v_rest);
            v_take_kg := round(v_take * v_row.piece_kg, 3);
        ELSE
            v_take := v_avail;
            v_take_kg := v_avail;
        END IF;
        IF v_take_kg > 0 THEN
            v_used := v_used || jsonb_build_object(v_row.src::text,
                          coalesce((v_used ->> v_row.src::text)::numeric, 0) + v_take_kg);
            holder_id := v_row.src; sold_id := v_row.pid; qty := v_take_kg; short_qty := 0; short_msg := NULL;
            RETURN NEXT;
        END IF;
        IF v_take < v_rest THEN
            holder_id := v_row.src; sold_id := v_row.pid; qty := 0; short_qty := v_rest - v_take;
            short_msg := format('%s needs %s kg from its source', v_row.pname, v_rest_kg);
            RETURN NEXT;
        END IF;
    END LOOP;
END
$$;

-- The products of an order, the contents of its packages and their sources, locked by ascending id.
-- NO KEY: the lines just written hold their products through the foreign keys, and FOR UPDATE would
-- make two orders with a cut in common wait for each other. Two orders still take turns.
CREATE OR REPLACE FUNCTION public._lock_order_products(p_order_id uuid) RETURNS void
LANGUAGE plpgsql SET search_path = ''
AS $$
BEGIN
    PERFORM 1
    FROM public.products p
    WHERE p.id IN (
        WITH sold AS (
            SELECT oi.product_id AS pid FROM public.order_items oi WHERE oi.order_id = p_order_id
            UNION
            SELECT c.product_id FROM public.order_item_components c
              JOIN public.order_items oi ON oi.id = c.order_item_id
             WHERE oi.order_id = p_order_id
        )
        SELECT s.pid FROM sold s
        UNION
        SELECT x.source_product_id FROM public.products x JOIN sold s ON s.pid = x.id
    )
    ORDER BY p.id
    FOR NO KEY UPDATE;
END
$$;

-- 6. The panel ----------------------------------------------------------------------------------
-- panel_orders as 20261128000009 left it; a package line adds its components, per package.
CREATE OR REPLACE VIEW public.panel_orders AS
SELECT o.id AS order_id,
       o.status,
       o.channel,
       coalesce(o.customer_name, pr.full_name) AS customer_name,
       coalesce(o.customer_phone, pr.phone) AS customer_phone,
       o.delivery_type,
       o.delivery_address,
       o.notes,
       o.payment_method,
       o.currency,
       o.total AS total_mxn,
       o.total_usd,
       o.fx_rate_used,
       o.staff_ref,
       o.created_at,
       o.updated_at,
       coalesce((SELECT jsonb_agg(jsonb_build_object(
                        'product_id', i.product_id,
                        'product_name', p.name,
                        'sale_mode', i.sale_mode,
                        'quantity_kg', i.quantity_kg::numeric(10,3)::text,
                        'pieces', i.pieces,
                        'unit_price', i.unit_price::numeric(10,2)::text,
                        'discount', i.discount::numeric(10,2)::text,
                        'subtotal', i.subtotal::numeric(10,2)::text,
                        'note', i.note)
                        || coalesce((SELECT jsonb_build_object('components', jsonb_agg(jsonb_build_object(
                                                'product_id', c.product_id,
                                                'name', c.name,
                                                'amount', c.amount::text,
                                                'unit', c.unit,
                                                'detail', c.detail,
                                                'is_extra', c.is_extra) ORDER BY c.position, c.id))
                                     FROM public.order_item_components c
                                     WHERE c.order_item_id = i.id
                                     HAVING count(*) > 0), '{}'::jsonb)
                        ORDER BY i.id)
                 FROM public.order_items i
                 JOIN public.products p ON p.id = i.product_id
                 WHERE i.order_id = o.id), '[]'::jsonb) AS lines,
       o.second_batch,
       coalesce((SELECT jsonb_agg(jsonb_build_object(
                        'product_id', f.product_id,
                        'product_name', p.name,
                        'short_qty', f.short_qty::numeric(10,3)::text) ORDER BY f.product_id)
                 FROM public.order_shortfalls f
                 JOIN public.products p ON p.id = f.product_id
                 WHERE f.order_id = o.id AND f.settled_at IS NULL), '[]'::jsonb) AS shortfalls,
       o.ready_at
FROM public.orders o
LEFT JOIN public.profiles pr ON pr.id = o.user_id;

-- 7. Availability -------------------------------------------------------------------------------
-- A package is not sold while one of its cuts cannot be supplied: the cut is out until notice, its
-- time has not come, or it is no longer active. Texts block nothing; other products are judged by
-- their own state, as in 20261128000003.
CREATE OR REPLACE FUNCTION public._checkout_attempt_availability() RETURNS trigger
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
        OR EXISTS (
            SELECT 1
              FROM public.package_items i
              JOIN public.products c ON c.id = i.product_id
             WHERE i.package_id = p.id
               AND NOT (c.is_active
                        AND (c.availability = 'available'
                             OR (c.availability = 'available_from' AND c.available_from <= now()))))
     ORDER BY p.id
     LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'product_unavailable: % cannot be ordered right now', v_name;
    END IF;
    RETURN NEW;
END
$$;

-- Each product is judged together with the cuts it brings (none unless it is a package).
CREATE OR REPLACE VIEW public.product_availability AS
SELECT p.id AS product_id,
       (NOT a.is_out AND a.waits_until IS NULL) AS orderable,
       CASE WHEN a.is_out THEN 'out_until_notice'
            WHEN a.waits_until IS NOT NULL THEN 'available_from'
            ELSE 'available' END AS reason,
       CASE WHEN NOT a.is_out THEN a.waits_until END AS available_from
FROM public.products p
CROSS JOIN LATERAL (
    SELECT bool_or(x.availability = 'out_until_notice' OR (x.id <> p.id AND NOT x.is_active)) AS is_out,
           max(x.available_from) FILTER (WHERE x.available_from > now()) AS waits_until
    FROM public.products x
    WHERE x.id = p.id
       OR x.id IN (SELECT i.product_id FROM public.package_items i WHERE i.package_id = p.id)
) a
WHERE p.is_active;

-- 8. Security -----------------------------------------------------------------------------------
ALTER TABLE public.packages              ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.package_items         ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.order_item_components ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.landing_picks         ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.packages, public.package_items, public.order_item_components, public.landing_picks
    FROM PUBLIC, anon, authenticated, django;
REVOKE ALL ON SEQUENCE public.package_items_id_seq, public.order_item_components_id_seq,
    public.landing_picks_id_seq FROM PUBLIC, anon, authenticated, django;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.packages, public.package_items, public.landing_picks TO django;
GRANT USAGE, SELECT ON SEQUENCE public.package_items_id_seq, public.landing_picks_id_seq TO django;
GRANT SELECT ON TABLE public.order_item_components TO django;
CREATE POLICY packages_django_all ON public.packages
    FOR ALL TO django USING (true) WITH CHECK (true);
CREATE POLICY package_items_django_all ON public.package_items
    FOR ALL TO django USING (true) WITH CHECK (true);
CREATE POLICY landing_picks_django_all ON public.landing_picks
    FOR ALL TO django USING (true) WITH CHECK (true);
CREATE POLICY order_item_components_django_select ON public.order_item_components
    FOR SELECT TO django USING (true);
REVOKE EXECUTE ON FUNCTION public._check_package_line(), public._check_package_product(),
    public._check_packed_unit(), public._copy_package_contents() FROM PUBLIC, anon, authenticated;

-- DOWN
-- DO $$
-- BEGIN
--     IF EXISTS (SELECT 1 FROM public.packages) OR EXISTS (SELECT 1 FROM public.order_item_components) THEN
--         RAISE EXCEPTION 'packages: there are packages or sold copies of them; decide what happens to each one before reverting';
--     END IF;
-- END $$;
-- -- The views and the helpers as they were (20261128000009, 20261128000003, 20261128000001, 20261126000002).
-- CREATE OR REPLACE VIEW public.product_availability AS
-- SELECT p.id AS product_id,
--        (p.availability = 'available'
--         OR (p.availability = 'available_from' AND p.available_from <= now())) AS orderable,
--        CASE WHEN p.availability = 'available_from' AND p.available_from <= now() THEN 'available'
--             ELSE p.availability END AS reason,
--        CASE WHEN p.availability = 'available_from' AND p.available_from > now() THEN p.available_from END
--            AS available_from
-- FROM public.products p
-- WHERE p.is_active;
-- CREATE OR REPLACE FUNCTION public._checkout_attempt_availability() RETURNS trigger
-- LANGUAGE plpgsql SET search_path = ''
-- AS $$
-- DECLARE
--     v_name text;
-- BEGIN
--     SELECT p.name INTO v_name
--       FROM jsonb_array_elements(NEW.lines) l
--       JOIN public.products p ON p.id = (l ->> 'product_id')::integer
--      WHERE NOT (p.availability = 'available'
--                 OR (p.availability = 'available_from' AND p.available_from <= now()))
--      ORDER BY p.id
--      LIMIT 1;
--     IF FOUND THEN
--         RAISE EXCEPTION 'product_unavailable: % cannot be ordered right now', v_name;
--     END IF;
--     RETURN NEW;
-- END
-- $$;
-- CREATE OR REPLACE VIEW public.panel_orders AS
-- SELECT o.id AS order_id,
--        o.status,
--        o.channel,
--        coalesce(o.customer_name, pr.full_name) AS customer_name,
--        coalesce(o.customer_phone, pr.phone) AS customer_phone,
--        o.delivery_type,
--        o.delivery_address,
--        o.notes,
--        o.payment_method,
--        o.currency,
--        o.total AS total_mxn,
--        o.total_usd,
--        o.fx_rate_used,
--        o.staff_ref,
--        o.created_at,
--        o.updated_at,
--        coalesce((SELECT jsonb_agg(jsonb_build_object(
--                         'product_id', i.product_id,
--                         'product_name', p.name,
--                         'sale_mode', i.sale_mode,
--                         'quantity_kg', i.quantity_kg::numeric(10,3)::text,
--                         'pieces', i.pieces,
--                         'unit_price', i.unit_price::numeric(10,2)::text,
--                         'discount', i.discount::numeric(10,2)::text,
--                         'subtotal', i.subtotal::numeric(10,2)::text,
--                         'note', i.note) ORDER BY i.id)
--                  FROM public.order_items i
--                  JOIN public.products p ON p.id = i.product_id
--                  WHERE i.order_id = o.id), '[]'::jsonb) AS lines,
--        o.second_batch,
--        coalesce((SELECT jsonb_agg(jsonb_build_object(
--                         'product_id', f.product_id,
--                         'product_name', p.name,
--                         'short_qty', f.short_qty::numeric(10,3)::text) ORDER BY f.product_id)
--                  FROM public.order_shortfalls f
--                  JOIN public.products p ON p.id = f.product_id
--                  WHERE f.order_id = o.id AND f.settled_at IS NULL), '[]'::jsonb) AS shortfalls,
--        o.ready_at
-- FROM public.orders o
-- LEFT JOIN public.profiles pr ON pr.id = o.user_id;
-- CREATE OR REPLACE FUNCTION public._order_stock_split(p_order_id uuid)
-- RETURNS TABLE (holder_id integer, sold_id integer, qty numeric, short_qty numeric, short_msg text)
-- LANGUAGE plpgsql STABLE SET search_path = ''
-- AS $$
-- DECLARE
--     v_row     record;
--     v_used    jsonb := '{}'::jsonb;   -- what earlier lines already took, per holder
--     v_avail   numeric;
--     v_own     numeric;
--     v_rest    numeric;
--     v_rest_kg numeric;
--     v_take    numeric;                -- in the unit of the product sold
--     v_take_kg numeric;
-- BEGIN
--     FOR v_row IN
--         SELECT oi.product_id AS pid, p.name AS pname, p.stock AS stock, p.track_stock,
--                p.stock_unit, p.source_product_id AS src, cs.avg_piece_weight_kg AS piece_kg,
--                -- A product counted in pieces needs whole pieces, also for a weight or money line
--                -- closed before the product switched to pieces: its kilos round up to pieces of the
--                -- standard weight (F3).
--                sum(CASE WHEN p.stock_unit <> 'piece' THEN oi.quantity_kg
--                         WHEN oi.pieces IS NOT NULL THEN oi.pieces::numeric
--                         ELSE ceil(oi.quantity_kg / cs.avg_piece_weight_kg) END) AS need,
--                -- ...unless it has no standard weight: then nothing can say how many pieces it takes.
--                bool_or(p.stock_unit = 'piece' AND oi.pieces IS NULL AND oi.quantity_kg > 0
--                        AND cs.avg_piece_weight_kg IS NULL) AS unweighable
--         FROM public.order_items oi
--         JOIN public.products p ON p.id = oi.product_id
--         LEFT JOIN public.product_cut_specs cs ON cs.product_id = p.id
--         WHERE oi.order_id = p_order_id AND (p.track_stock OR p.source_product_id IS NOT NULL)
--         GROUP BY oi.product_id, p.name, p.stock, p.track_stock, p.stock_unit,
--                  p.source_product_id, cs.avg_piece_weight_kg
--         ORDER BY oi.product_id
--     LOOP
--         -- A weight line of a piece product with no standard weight: owe at least one piece and say
--         -- why. products_piece_stock_needs_pieces sells a piece product only by pieces, so this is
--         -- only reached when the product switched to pieces after the line was closed.
--         IF v_row.unweighable THEN
--             holder_id := v_row.pid; sold_id := v_row.pid; qty := 0;
--             short_qty := greatest(coalesce(v_row.need, 0), 1);
--             short_msg := format('%s has no standard piece weight', v_row.pname);
--             RETURN NEXT;
--             CONTINUE;
--         END IF;
--         CONTINUE WHEN v_row.need <= 0;
--         v_own := 0;
--         IF v_row.track_stock THEN
--             v_avail := v_row.stock - coalesce((v_used ->> v_row.pid::text)::numeric, 0);
--             v_own := least(greatest(v_avail, 0), v_row.need);
--         END IF;
--         IF v_own > 0 THEN
--             v_used := v_used || jsonb_build_object(v_row.pid::text,
--                           coalesce((v_used ->> v_row.pid::text)::numeric, 0) + v_own);
--             holder_id := v_row.pid; sold_id := v_row.pid; qty := v_own; short_qty := 0; short_msg := NULL;
--             RETURN NEXT;
--         END IF;
--         v_rest := v_row.need - v_own;
--         CONTINUE WHEN v_rest <= 0;
--
--         IF v_row.src IS NULL THEN
--             holder_id := v_row.pid; sold_id := v_row.pid; qty := 0; short_qty := v_rest;
--             short_msg := format('%s needs %s, only %s in stock', v_row.pname, v_row.need, v_row.stock);
--             RETURN NEXT;
--             CONTINUE;
--         END IF;
--         IF v_row.stock_unit = 'piece' AND v_row.piece_kg IS NULL THEN
--             holder_id := v_row.src; sold_id := v_row.pid; qty := 0; short_qty := v_rest;
--             short_msg := format('%s has no standard piece weight', v_row.pname);
--             RETURN NEXT;
--             CONTINUE;
--         END IF;
--
--         -- Exactly the grams sold (L25): no yield factor enters the deduction.
--         v_rest_kg := round(CASE WHEN v_row.stock_unit = 'piece'
--                                 THEN v_rest * v_row.piece_kg ELSE v_rest END, 3);
--         SELECT s.stock - coalesce((v_used ->> s.id::text)::numeric, 0)
--           INTO v_avail FROM public.products s WHERE s.id = v_row.src;
--         v_avail := greatest(coalesce(v_avail, 0), 0);
--         IF v_avail >= v_rest_kg THEN
--             v_take := v_rest;
--             v_take_kg := v_rest_kg;
--         ELSIF v_row.stock_unit = 'piece' THEN
--             -- Whole pieces only (rule 5): the source gives the pieces it can cover.
--             v_take := least(floor(v_avail / v_row.piece_kg), v_rest);
--             v_take_kg := round(v_take * v_row.piece_kg, 3);
--         ELSE
--             v_take := v_avail;
--             v_take_kg := v_avail;
--         END IF;
--         IF v_take_kg > 0 THEN
--             v_used := v_used || jsonb_build_object(v_row.src::text,
--                           coalesce((v_used ->> v_row.src::text)::numeric, 0) + v_take_kg);
--             holder_id := v_row.src; sold_id := v_row.pid; qty := v_take_kg; short_qty := 0; short_msg := NULL;
--             RETURN NEXT;
--         END IF;
--         IF v_take < v_rest THEN
--             holder_id := v_row.src; sold_id := v_row.pid; qty := 0; short_qty := v_rest - v_take;
--             short_msg := format('%s needs %s kg from its source', v_row.pname, v_rest_kg);
--             RETURN NEXT;
--         END IF;
--     END LOOP;
-- END
-- $$;
-- CREATE OR REPLACE FUNCTION public._lock_order_products(p_order_id uuid) RETURNS void
-- LANGUAGE plpgsql SET search_path = ''
-- AS $$
-- BEGIN
--     PERFORM 1
--     FROM public.products p
--     WHERE p.id IN (SELECT oi.product_id FROM public.order_items oi WHERE oi.order_id = p_order_id)
--        OR p.id IN (SELECT x.source_product_id FROM public.products x
--                    JOIN public.order_items oi ON oi.product_id = x.id
--                    WHERE oi.order_id = p_order_id AND x.source_product_id IS NOT NULL)
--     ORDER BY p.id
--     FOR UPDATE;
-- END
-- $$;
-- DROP TRIGGER order_items_copy_package ON public.order_items;
-- DROP TRIGGER products_packed_unit ON public.products;
-- DROP TABLE public.order_item_components, public.landing_picks, public.package_items, public.packages;
-- DROP FUNCTION public._copy_package_contents(), public._check_package_line(), public._check_package_product(),
--     public._check_packed_unit();
