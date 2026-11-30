-- en_camino: the order status `out_for_delivery` ("En camino") and the split of the last step by
-- delivery type (E9 de odd/tasks/rediseno-moderno.md). ESCRITA PARA REVISION DE EDUARDO: no esta
-- aplicada en ninguna base. Las pruebas estan ESCRITAS, NO CORRIDAS (Docker en pausa), en
-- supabase/tests/en_camino.sql y en la matriz de comercio_v1_pedidos.sql. Cambiar esta frase
-- cuando se corran de verdad.
--
-- Eduardo: "Si necesita un estado nuevo en Postgres, va en una migracion nueva (no aplicada)".
-- E9: un pedido a domicilio va Listo para envio -> En camino -> Entregado; uno de recoger va Listo
-- para recoger -> Entregado, y un pedido de recoger NUNCA pasa a "En camino".
--
-- Que arregla. Hoy hay seis estados y `ready` -> `delivered` es el unico paso final para los dos
-- tipos de pedido (20261128000001_pedido_nace_pagado.sql:403): un pedido a domicilio no puede decir
-- que va en camino. El estado vive en tres CHECK (202604100001_initial_schema.sql:58 para orders y
-- 20261113000001_comercio_v1_esquema.sql:249-250 para order_status_log), en el mapa de transiciones
-- y en dos listas de "pedido pagado" del panel.
--
-- Que cambia:
--   1. orders_status_check, order_status_log_from_status_check y _to_status_check aceptan
--      'out_for_delivery'. Ninguna fila existente cambia.
--   2. set_order_status (misma firma, SECURITY DEFINER, search_path = ''): ready -> out_for_delivery
--      solo si delivery_type = 'delivery'; ready -> delivered solo si 'pickup'; out_for_delivery ->
--      delivered o cancelled; cualquier otro paso lanza invalid_transition y no cambia nada. La
--      fila de order_status_log se escribe en la misma transaccion, como antes. Cancelar desde
--      out_for_delivery devuelve el stock igual que desde ready (la rama es `cancelled` desde
--      cualquier estado distinto de pending).
--   3. Puerta del codigo de entrega: issue_delivery_code acepta un pedido out_for_delivery;
--      redeem_delivery_code entrega un pedido de recoger solo en `ready` y uno a domicilio solo en
--      `out_for_delivery`; en cualquier otro estado devuelve not_ready (los codigos de resultado no
--      cambian).
--   4. update_order_status (la envoltura del panel de administracion) valida el estado antes que
--      set_order_status y tenia su propia lista (20261113000002:638): se agrega el estado nuevo.
--   5. Listas de "pagado": panel_kpis (margen_30d) y panel_purchase_performance incluyen
--      'out_for_delivery'. 'pendientes' del panel sigue siendo confirmed + preparing: un pedido en
--      camino ya no esta por preparar.
--
-- Que se rompe al aplicarla: un pedido a domicilio que hoy esta en `ready` ya no pasa directo a
-- `delivered`: primero debe ir a `out_for_delivery` (y su codigo de entrega solo se canjea en
-- `out_for_delivery`). Un pedido de recoger se comporta igual que antes. El codigo Django que
-- calcula el mapa de estados debe conocer el estado nuevo antes de usarse (backend-2).
-- No se toca ningun GRANT ni REVOKE: CREATE OR REPLACE conserva los privilegios de las funciones y
-- de las vistas; no cambia ninguna politica de RLS.
-- Bloqueo: los tres CHECK toman ACCESS EXCLUSIVE y recorren orders y order_status_log mientras se
-- validan (la tienda tiene miles de filas, no millones; lock_timeout 5s para fallar rapido en vez
-- de hacer cola). Las funciones y las vistas son CREATE OR REPLACE sin bloqueo de tabla.
-- Orden: despues de 20261129000001_precio_fijo_por_tamano.sql (o de 20261128000010 si esa no se
-- aplica). Aplicarla antes de desplegar el codigo que escribe el estado nuevo.
--
-- Los cuerpos de las funciones y de las vistas son los vigentes, copiados sin retocar salvo las
-- lineas que cambian (cada una esta senalada arriba). La reversa va al final, en el bloque
-- comentado; se niega a correr si algun pedido o fila de bitacora ya usa el estado nuevo.

SET LOCAL lock_timeout = '5s';

-- 1. The three status lists ----------------------------------------------------------------------
-- The inline CHECKs of CREATE TABLE are named <table>_<column>_check.
ALTER TABLE public.orders
    DROP CONSTRAINT orders_status_check,
    ADD CONSTRAINT orders_status_check CHECK (status IN ('pending', 'confirmed', 'preparing', 'ready', 'out_for_delivery', 'delivered', 'cancelled'));
ALTER TABLE public.order_status_log
    DROP CONSTRAINT order_status_log_from_status_check,
    DROP CONSTRAINT order_status_log_to_status_check,
    ADD CONSTRAINT order_status_log_from_status_check CHECK (from_status IN ('pending', 'confirmed', 'preparing', 'ready', 'out_for_delivery', 'delivered', 'cancelled')),
    ADD CONSTRAINT order_status_log_to_status_check CHECK (to_status IN ('pending', 'confirmed', 'preparing', 'ready', 'out_for_delivery', 'delivered', 'cancelled'));

-- 2. set_order_status: the body of 20261128000001:377-458 with the new map -----------------------
-- Same signature, SECURITY DEFINER and search_path; CREATE OR REPLACE keeps its EXECUTE grants
-- (only django). The status and the delivery type are read under the same row lock, so a move is
-- decided on the order as it is. A refused move raises before any UPDATE or INSERT: nothing changes.
CREATE OR REPLACE FUNCTION public.set_order_status(
    p_order_id   uuid,
    p_new_status text,
    p_actor      text DEFAULT NULL
) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_from    text;
    v_type    text;
    v_allowed text[];
    v_row     record;
BEGIN
    IF p_new_status IS NULL
       OR p_new_status NOT IN ('pending', 'confirmed', 'preparing', 'ready', 'out_for_delivery', 'delivered', 'cancelled') THEN
        RAISE EXCEPTION 'invalid_status: %', coalesce(p_new_status, 'NULL');
    END IF;

    SELECT o.status, o.delivery_type INTO v_from, v_type FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'order_not_found: %', coalesce(p_order_id::text, 'NULL');
    END IF;

    v_allowed := CASE v_from
        WHEN 'pending'   THEN ARRAY['confirmed', 'cancelled']
        WHEN 'confirmed' THEN ARRAY['preparing', 'cancelled']
        WHEN 'preparing' THEN ARRAY['ready', 'cancelled']
        WHEN 'ready'     THEN CASE v_type
                                  WHEN 'delivery' THEN ARRAY['out_for_delivery', 'cancelled']
                                  ELSE ARRAY['delivered', 'cancelled']
                              END
        WHEN 'out_for_delivery' THEN ARRAY['delivered', 'cancelled']
        ELSE ARRAY[]::text[]
    END;
    IF NOT (p_new_status = ANY (v_allowed)) THEN
        RAISE EXCEPTION 'invalid_transition: % -> %', v_from, p_new_status;
    END IF;

    IF v_from = 'pending' AND p_new_status = 'confirmed' THEN
        PERFORM public._lock_order_products(p_order_id);

        FOR v_row IN SELECT * FROM public._order_stock_needs(p_order_id) LOOP
            UPDATE public.products SET stock = stock - v_row.qty WHERE id = v_row.holder_id;
            INSERT INTO public.stock_movements (product_id, delta, reason, order_id, staff_ref, via_product_id)
            VALUES (v_row.holder_id, -v_row.qty, 'sale', p_order_id, left(p_actor, 100),
                    CASE WHEN v_row.holder_id <> v_row.sold_id THEN v_row.sold_id END);
        END LOOP;

        PERFORM public._take_order_lots(p_order_id);
        PERFORM public._freeze_order_costs(p_order_id);

    ELSIF p_new_status = 'cancelled' AND v_from <> 'pending' THEN
        PERFORM 1
        FROM public.products p
        WHERE p.id IN (SELECT m.product_id FROM public.stock_movements m WHERE m.order_id = p_order_id)
        ORDER BY p.id
        FOR UPDATE;

        FOR v_row IN
            SELECT m.product_id AS pid, m.via_product_id AS via, -sum(m.delta) AS qty
            FROM public.stock_movements m
            WHERE m.order_id = p_order_id AND m.reason IN ('sale', 'cancel')
            GROUP BY m.product_id, m.via_product_id
            HAVING sum(m.delta) < 0
            ORDER BY m.product_id, m.via_product_id
        LOOP
            UPDATE public.products SET stock = stock + v_row.qty WHERE id = v_row.pid;
            INSERT INTO public.stock_movements (product_id, delta, reason, order_id, staff_ref, via_product_id)
            VALUES (v_row.pid, v_row.qty, 'cancel', p_order_id, left(p_actor, 100), v_row.via);
        END LOOP;

        PERFORM public._return_order_lots(p_order_id);
    END IF;

    -- A cancelled order owes nothing: its second-batch shortfall leaves the list of what is owed.
    IF p_new_status = 'cancelled' THEN
        UPDATE public.order_shortfalls SET settled_at = now()
         WHERE order_id = p_order_id AND settled_at IS NULL;
    END IF;

    UPDATE public.orders SET status = p_new_status WHERE id = p_order_id;
    INSERT INTO public.order_status_log (order_id, from_status, to_status, actor)
    VALUES (p_order_id, v_from, p_new_status, left(p_actor, 100));

    RETURN p_new_status;
END;
$$;

-- 3. Doors ---------------------------------------------------------------------------------------
-- 20261126000002:632-660: a code may now be issued for an order that is on its way.
CREATE OR REPLACE FUNCTION public.issue_delivery_code(
    p_order_id   uuid,
    p_code_hmac  bytea,
    p_nonce      bytea,
    p_expires_at timestamptz
) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_status text;
BEGIN
    SELECT o.status INTO v_status FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'order_not_found: %', coalesce(p_order_id::text, 'NULL');
    END IF;
    IF v_status NOT IN ('confirmed', 'preparing', 'ready', 'out_for_delivery') THEN
        RAISE EXCEPTION 'order_not_payable: a code exists only for a paid order not yet delivered';
    END IF;
    IF p_expires_at IS NULL OR p_expires_at <= now() THEN
        RAISE EXCEPTION 'invalid_expiry: a code expires in the future';
    END IF;
    INSERT INTO public.order_delivery_codes (order_id, code_hmac, nonce, expires_at)
    VALUES (p_order_id, p_code_hmac, p_nonce, p_expires_at)
    ON CONFLICT (order_id) DO UPDATE
       SET code_hmac = EXCLUDED.code_hmac, nonce = EXCLUDED.nonce, issued_at = now(),
           expires_at = EXCLUDED.expires_at, attempts = 0, locked_at = NULL,
           used_at = NULL, used_by = NULL, used_channel = NULL;
END
$$;

-- 20261126000002:667-717: redeem. Result codes unchanged (not_found, used, locked, expired,
-- not_ready, wrong, ok); not_ready now depends on the delivery type.
CREATE OR REPLACE FUNCTION public.redeem_delivery_code(
    p_order_id  uuid,
    p_code_hmac bytea,
    p_actor     text,
    p_channel   text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
DECLARE
    v_c      record;
    v_status text;
    v_type   text;
    v_who    text := btrim(p_actor);
BEGIN
    IF p_channel IS NULL OR p_channel NOT IN ('counter', 'whatsapp') THEN
        RAISE EXCEPTION 'invalid_channel: counter or whatsapp';
    END IF;
    IF v_who IS NULL OR v_who = '' OR char_length(v_who) > 100 THEN
        RAISE EXCEPTION 'invalid_staff_ref: who delivers, at most 100 characters';
    END IF;
    -- The order first, then its code: the lock order of every other door.
    SELECT o.status, o.delivery_type INTO v_status, v_type FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
    SELECT c.* INTO v_c FROM public.order_delivery_codes c WHERE c.order_id = p_order_id FOR UPDATE;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('result', 'not_found');
    END IF;
    IF v_c.used_at IS NOT NULL THEN
        RETURN jsonb_build_object('result', 'used');
    END IF;
    IF v_c.locked_at IS NOT NULL THEN
        RETURN jsonb_build_object('result', 'locked');
    END IF;
    IF v_c.expires_at <= now() THEN
        RETURN jsonb_build_object('result', 'expired');
    END IF;
    -- The door depends on how the order leaves: a pickup is handed over when it is ready, a
    -- delivery when it is on its way.
    IF NOT ((v_type = 'pickup' AND v_status = 'ready')
            OR (v_type = 'delivery' AND v_status = 'out_for_delivery')) THEN
        RETURN jsonb_build_object('result', 'not_ready');
    END IF;
    IF p_code_hmac IS NULL OR p_code_hmac <> v_c.code_hmac THEN
        UPDATE public.order_delivery_codes
           SET attempts = attempts + 1,
               locked_at = CASE WHEN attempts + 1 >= 5 THEN now() END
         WHERE order_id = p_order_id;
        RETURN jsonb_build_object('result', 'wrong', 'attempts_left', greatest(4 - v_c.attempts, 0));
    END IF;
    UPDATE public.order_delivery_codes
       SET used_at = now(), used_by = v_who, used_channel = p_channel
     WHERE order_id = p_order_id;
    PERFORM public.set_order_status(p_order_id, 'delivered', v_who);
    RETURN jsonb_build_object('result', 'ok');
END
$$;

-- 4. The admin wrapper checks the status before set_order_status does (20261113000002:629-646) ---
CREATE OR REPLACE FUNCTION public.update_order_status(p_order_id uuid, p_status text)
RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
    IF NOT public.is_admin() THEN
        RAISE EXCEPTION 'Only admins can update order status';
    END IF;
    IF p_status IS NULL
       OR p_status NOT IN ('pending', 'confirmed', 'preparing', 'ready', 'out_for_delivery', 'delivered', 'cancelled') THEN
        RAISE EXCEPTION 'Invalid status';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.orders o WHERE o.id = p_order_id) THEN
        RAISE EXCEPTION 'Order not found';
    END IF;
    PERFORM public.set_order_status(p_order_id, p_status, auth.uid()::text);
END;
$$;

-- 5. Paid-status lists: an order on its way is paid and counts like a ready one --------------------
-- panel_kpis (20261128000002:26-80, CREATE OR REPLACE, same signature and grants).
CREATE OR REPLACE FUNCTION public.panel_kpis() RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
AS $$
WITH hoy AS (
    SELECT (now() AT TIME ZONE 'America/Mexico_City')::date AS d
), vivos AS (
    SELECT o.id, o.total, o.status, (o.created_at AT TIME ZONE 'America/Mexico_City')::date AS dia
    FROM public.orders o
    WHERE o.status <> 'cancelled'
), mes AS (
    SELECT v.* FROM vivos v, hoy WHERE v.dia BETWEEN hoy.d - 29 AND hoy.d
), margen AS (
    SELECT sum(i.subtotal) AS ventas, sum(c.total_cost_frozen) AS costo
    FROM mes m
    JOIN public.order_items i ON i.order_id = m.id
    JOIN public.order_item_costs c ON c.order_item_id = i.id
    WHERE m.status IN ('confirmed', 'preparing', 'ready', 'out_for_delivery', 'delivered')
), por_producto AS (
    SELECT p.name, sum(i.subtotal) AS ingreso, sum(i.quantity_kg) AS kg
    FROM mes m
    JOIN public.order_items i ON i.order_id = m.id
    JOIN public.products p ON p.id = i.product_id
    GROUP BY p.id, p.name
)
SELECT jsonb_build_object(
    'ventas_hoy', (SELECT jsonb_build_object(
                       'total', coalesce(sum(v.total), 0)::numeric(12,2)::text,
                       'pedidos', count(*))
                   FROM vivos v, hoy WHERE v.dia = hoy.d),
    'pendientes', (SELECT count(*) FROM public.orders o WHERE o.status IN ('confirmed', 'preparing')),
    'ticket_promedio_30d', (SELECT coalesce(avg(m.total), 0)::numeric(12,2)::text FROM mes m),
    'margen_30d', (SELECT CASE WHEN g.ventas IS NULL OR g.ventas = 0 THEN NULL
                          ELSE jsonb_build_object(
                              'monto', (g.ventas - g.costo)::numeric(12,2)::text,
                              'pct', round((g.ventas - g.costo) / g.ventas * 100, 1)::text)
                          END
                   FROM margen g),
    'top5', (SELECT coalesce(jsonb_agg(jsonb_build_object(
                         'producto', t.name,
                         'ingreso', t.ingreso::numeric(12,2)::text,
                         'kg', t.kg::numeric(10,3)::text) ORDER BY t.ingreso DESC, t.name), '[]'::jsonb)
             FROM (SELECT pp.* FROM por_producto pp ORDER BY pp.ingreso DESC, pp.name LIMIT 5) t),
    'bottom5', (SELECT coalesce(jsonb_agg(jsonb_build_object(
                            'producto', t.name,
                            'ingreso', t.ingreso::numeric(12,2)::text,
                            'kg', t.kg::numeric(10,3)::text) ORDER BY t.ingreso, t.name), '[]'::jsonb)
                FROM (SELECT pp.* FROM por_producto pp ORDER BY pp.ingreso, pp.name LIMIT 5) t),
    'serie_7d', (SELECT jsonb_agg(jsonb_build_object(
                            'dia', to_char(s.dia, 'YYYY-MM-DD'),
                            'total', coalesce((SELECT sum(v.total) FROM vivos v WHERE v.dia = s.dia), 0)::numeric(12,2)::text)
                        ORDER BY s.dia)
                 FROM hoy, generate_series(hoy.d - 6, hoy.d, interval '1 day') AS g(ts),
                      LATERAL (SELECT g.ts::date AS dia) s)
)
$$;

-- panel_purchase_performance (20261113000003:300-325): same columns, so the view keeps its grants.
CREATE OR REPLACE VIEW public.panel_purchase_performance AS
SELECT l.id AS lot_id,
       l.product_id,
       p.name AS product_name,
       l.created_at,
       l.qty,
       l.total_cost,
       l.unit_cost,
       l.expected_revenue,
       (l.expected_revenue - l.total_cost)::numeric(12,2) AS expected_margin,
       CASE WHEN l.expected_revenue = 0 THEN NULL
            ELSE round((l.expected_revenue - l.total_cost) / l.expected_revenue * 100, 1)
       END AS expected_margin_pct,
       coalesce(s.qty, 0)::numeric(10,3) AS sold_qty,
       coalesce(s.revenue, 0)::numeric(12,2) AS sold_revenue
FROM public.purchase_lots l
JOIN public.products p ON p.id = l.product_id
LEFT JOIN LATERAL (
    SELECT sum(CASE WHEN p.stock_unit = 'piece' THEN i.pieces::numeric ELSE i.quantity_kg END) AS qty,
           sum(i.subtotal) AS revenue
    FROM public.order_items i
    JOIN public.orders o ON o.id = i.order_id
    WHERE i.product_id = l.product_id
      AND o.status IN ('confirmed', 'preparing', 'ready', 'out_for_delivery', 'delivered')
      AND o.created_at >= l.created_at
) s ON true;
-- DOWN
-- DO $$
-- BEGIN
--     IF EXISTS (SELECT 1 FROM public.orders WHERE status = 'out_for_delivery')
--        OR EXISTS (SELECT 1 FROM public.order_status_log
--                    WHERE from_status = 'out_for_delivery' OR to_status = 'out_for_delivery') THEN
--         RAISE EXCEPTION 'en_camino: hay pedidos o bitacora con out_for_delivery; muevelos a mano antes de revertir';
--     END IF;
-- END $$;
-- CREATE OR REPLACE VIEW public.panel_purchase_performance AS
-- SELECT l.id AS lot_id,
--        l.product_id,
--        p.name AS product_name,
--        l.created_at,
--        l.qty,
--        l.total_cost,
--        l.unit_cost,
--        l.expected_revenue,
--        (l.expected_revenue - l.total_cost)::numeric(12,2) AS expected_margin,
--        CASE WHEN l.expected_revenue = 0 THEN NULL
--             ELSE round((l.expected_revenue - l.total_cost) / l.expected_revenue * 100, 1)
--        END AS expected_margin_pct,
--        coalesce(s.qty, 0)::numeric(10,3) AS sold_qty,
--        coalesce(s.revenue, 0)::numeric(12,2) AS sold_revenue
-- FROM public.purchase_lots l
-- JOIN public.products p ON p.id = l.product_id
-- LEFT JOIN LATERAL (
--     SELECT sum(CASE WHEN p.stock_unit = 'piece' THEN i.pieces::numeric ELSE i.quantity_kg END) AS qty,
--            sum(i.subtotal) AS revenue
--     FROM public.order_items i
--     JOIN public.orders o ON o.id = i.order_id
--     WHERE i.product_id = l.product_id
--       AND o.status IN ('confirmed', 'preparing', 'ready', 'delivered')
--       AND o.created_at >= l.created_at
-- ) s ON true;
-- CREATE OR REPLACE FUNCTION public.panel_kpis() RETURNS jsonb
-- LANGUAGE sql STABLE SECURITY DEFINER SET search_path = ''
-- AS $$
-- WITH hoy AS (
--     SELECT (now() AT TIME ZONE 'America/Mexico_City')::date AS d
-- ), vivos AS (
--     SELECT o.id, o.total, o.status, (o.created_at AT TIME ZONE 'America/Mexico_City')::date AS dia
--     FROM public.orders o
--     WHERE o.status <> 'cancelled'
-- ), mes AS (
--     SELECT v.* FROM vivos v, hoy WHERE v.dia BETWEEN hoy.d - 29 AND hoy.d
-- ), margen AS (
--     SELECT sum(i.subtotal) AS ventas, sum(c.total_cost_frozen) AS costo
--     FROM mes m
--     JOIN public.order_items i ON i.order_id = m.id
--     JOIN public.order_item_costs c ON c.order_item_id = i.id
--     WHERE m.status IN ('confirmed', 'preparing', 'ready', 'delivered')
-- ), por_producto AS (
--     SELECT p.name, sum(i.subtotal) AS ingreso, sum(i.quantity_kg) AS kg
--     FROM mes m
--     JOIN public.order_items i ON i.order_id = m.id
--     JOIN public.products p ON p.id = i.product_id
--     GROUP BY p.id, p.name
-- )
-- SELECT jsonb_build_object(
--     'ventas_hoy', (SELECT jsonb_build_object(
--                        'total', coalesce(sum(v.total), 0)::numeric(12,2)::text,
--                        'pedidos', count(*))
--                    FROM vivos v, hoy WHERE v.dia = hoy.d),
--     'pendientes', (SELECT count(*) FROM public.orders o WHERE o.status IN ('confirmed', 'preparing')),
--     'ticket_promedio_30d', (SELECT coalesce(avg(m.total), 0)::numeric(12,2)::text FROM mes m),
--     'margen_30d', (SELECT CASE WHEN g.ventas IS NULL OR g.ventas = 0 THEN NULL
--                           ELSE jsonb_build_object(
--                               'monto', (g.ventas - g.costo)::numeric(12,2)::text,
--                               'pct', round((g.ventas - g.costo) / g.ventas * 100, 1)::text)
--                           END
--                    FROM margen g),
--     'top5', (SELECT coalesce(jsonb_agg(jsonb_build_object(
--                          'producto', t.name,
--                          'ingreso', t.ingreso::numeric(12,2)::text,
--                          'kg', t.kg::numeric(10,3)::text) ORDER BY t.ingreso DESC, t.name), '[]'::jsonb)
--              FROM (SELECT pp.* FROM por_producto pp ORDER BY pp.ingreso DESC, pp.name LIMIT 5) t),
--     'bottom5', (SELECT coalesce(jsonb_agg(jsonb_build_object(
--                             'producto', t.name,
--                             'ingreso', t.ingreso::numeric(12,2)::text,
--                             'kg', t.kg::numeric(10,3)::text) ORDER BY t.ingreso, t.name), '[]'::jsonb)
--                 FROM (SELECT pp.* FROM por_producto pp ORDER BY pp.ingreso, pp.name LIMIT 5) t),
--     'serie_7d', (SELECT jsonb_agg(jsonb_build_object(
--                             'dia', to_char(s.dia, 'YYYY-MM-DD'),
--                             'total', coalesce((SELECT sum(v.total) FROM vivos v WHERE v.dia = s.dia), 0)::numeric(12,2)::text)
--                         ORDER BY s.dia)
--                  FROM hoy, generate_series(hoy.d - 6, hoy.d, interval '1 day') AS g(ts),
--                       LATERAL (SELECT g.ts::date AS dia) s)
-- )
-- $$;
-- CREATE OR REPLACE FUNCTION public.update_order_status(p_order_id uuid, p_status text)
-- RETURNS void
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- BEGIN
--     IF NOT public.is_admin() THEN
--         RAISE EXCEPTION 'Only admins can update order status';
--     END IF;
--     IF p_status IS NULL
--        OR p_status NOT IN ('pending', 'confirmed', 'preparing', 'ready', 'delivered', 'cancelled') THEN
--         RAISE EXCEPTION 'Invalid status';
--     END IF;
--     IF NOT EXISTS (SELECT 1 FROM public.orders o WHERE o.id = p_order_id) THEN
--         RAISE EXCEPTION 'Order not found';
--     END IF;
--     PERFORM public.set_order_status(p_order_id, p_status, auth.uid()::text);
-- END;
-- $$;
-- CREATE OR REPLACE FUNCTION public.redeem_delivery_code(
--     p_order_id  uuid,
--     p_code_hmac bytea,
--     p_actor     text,
--     p_channel   text
-- ) RETURNS jsonb
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_c      record;
--     v_status text;
--     v_who    text := btrim(p_actor);
-- BEGIN
--     IF p_channel IS NULL OR p_channel NOT IN ('counter', 'whatsapp') THEN
--         RAISE EXCEPTION 'invalid_channel: counter or whatsapp';
--     END IF;
--     IF v_who IS NULL OR v_who = '' OR char_length(v_who) > 100 THEN
--         RAISE EXCEPTION 'invalid_staff_ref: who delivers, at most 100 characters';
--     END IF;
--     -- The order first, then its code: the lock order of every other door.
--     SELECT o.status INTO v_status FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
--     SELECT c.* INTO v_c FROM public.order_delivery_codes c WHERE c.order_id = p_order_id FOR UPDATE;
--     IF NOT FOUND THEN
--         RETURN jsonb_build_object('result', 'not_found');
--     END IF;
--     IF v_c.used_at IS NOT NULL THEN
--         RETURN jsonb_build_object('result', 'used');
--     END IF;
--     IF v_c.locked_at IS NOT NULL THEN
--         RETURN jsonb_build_object('result', 'locked');
--     END IF;
--     IF v_c.expires_at <= now() THEN
--         RETURN jsonb_build_object('result', 'expired');
--     END IF;
--     IF v_status <> 'ready' THEN
--         RETURN jsonb_build_object('result', 'not_ready');
--     END IF;
--     IF p_code_hmac IS NULL OR p_code_hmac <> v_c.code_hmac THEN
--         UPDATE public.order_delivery_codes
--            SET attempts = attempts + 1,
--                locked_at = CASE WHEN attempts + 1 >= 5 THEN now() END
--          WHERE order_id = p_order_id;
--         RETURN jsonb_build_object('result', 'wrong', 'attempts_left', greatest(4 - v_c.attempts, 0));
--     END IF;
--     UPDATE public.order_delivery_codes
--        SET used_at = now(), used_by = v_who, used_channel = p_channel
--      WHERE order_id = p_order_id;
--     PERFORM public.set_order_status(p_order_id, 'delivered', v_who);
--     RETURN jsonb_build_object('result', 'ok');
-- END
-- $$;
-- CREATE OR REPLACE FUNCTION public.issue_delivery_code(
--     p_order_id   uuid,
--     p_code_hmac  bytea,
--     p_nonce      bytea,
--     p_expires_at timestamptz
-- ) RETURNS void
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_status text;
-- BEGIN
--     SELECT o.status INTO v_status FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
--     IF NOT FOUND THEN
--         RAISE EXCEPTION 'order_not_found: %', coalesce(p_order_id::text, 'NULL');
--     END IF;
--     IF v_status NOT IN ('confirmed', 'preparing', 'ready') THEN
--         RAISE EXCEPTION 'order_not_payable: a code exists only for a paid order not yet delivered';
--     END IF;
--     IF p_expires_at IS NULL OR p_expires_at <= now() THEN
--         RAISE EXCEPTION 'invalid_expiry: a code expires in the future';
--     END IF;
--     INSERT INTO public.order_delivery_codes (order_id, code_hmac, nonce, expires_at)
--     VALUES (p_order_id, p_code_hmac, p_nonce, p_expires_at)
--     ON CONFLICT (order_id) DO UPDATE
--        SET code_hmac = EXCLUDED.code_hmac, nonce = EXCLUDED.nonce, issued_at = now(),
--            expires_at = EXCLUDED.expires_at, attempts = 0, locked_at = NULL,
--            used_at = NULL, used_by = NULL, used_channel = NULL;
-- END
-- $$;
-- CREATE OR REPLACE FUNCTION public.set_order_status(
--     p_order_id   uuid,
--     p_new_status text,
--     p_actor      text DEFAULT NULL
-- ) RETURNS text
-- LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
-- AS $$
-- DECLARE
--     v_from    text;
--     v_allowed text[];
--     v_row     record;
-- BEGIN
--     IF p_new_status IS NULL
--        OR p_new_status NOT IN ('pending', 'confirmed', 'preparing', 'ready', 'delivered', 'cancelled') THEN
--         RAISE EXCEPTION 'invalid_status: %', coalesce(p_new_status, 'NULL');
--     END IF;
--
--     SELECT o.status INTO v_from FROM public.orders o WHERE o.id = p_order_id FOR UPDATE;
--     IF NOT FOUND THEN
--         RAISE EXCEPTION 'order_not_found: %', coalesce(p_order_id::text, 'NULL');
--     END IF;
--
--     v_allowed := CASE v_from
--         WHEN 'pending'   THEN ARRAY['confirmed', 'cancelled']
--         WHEN 'confirmed' THEN ARRAY['preparing', 'cancelled']
--         WHEN 'preparing' THEN ARRAY['ready', 'cancelled']
--         WHEN 'ready'     THEN ARRAY['delivered', 'cancelled']
--         ELSE ARRAY[]::text[]
--     END;
--     IF NOT (p_new_status = ANY (v_allowed)) THEN
--         RAISE EXCEPTION 'invalid_transition: % -> %', v_from, p_new_status;
--     END IF;
--
--     IF v_from = 'pending' AND p_new_status = 'confirmed' THEN
--         PERFORM public._lock_order_products(p_order_id);
--
--         FOR v_row IN SELECT * FROM public._order_stock_needs(p_order_id) LOOP
--             UPDATE public.products SET stock = stock - v_row.qty WHERE id = v_row.holder_id;
--             INSERT INTO public.stock_movements (product_id, delta, reason, order_id, staff_ref, via_product_id)
--             VALUES (v_row.holder_id, -v_row.qty, 'sale', p_order_id, left(p_actor, 100),
--                     CASE WHEN v_row.holder_id <> v_row.sold_id THEN v_row.sold_id END);
--         END LOOP;
--
--         PERFORM public._take_order_lots(p_order_id);
--         PERFORM public._freeze_order_costs(p_order_id);
--
--     ELSIF p_new_status = 'cancelled' AND v_from <> 'pending' THEN
--         PERFORM 1
--         FROM public.products p
--         WHERE p.id IN (SELECT m.product_id FROM public.stock_movements m WHERE m.order_id = p_order_id)
--         ORDER BY p.id
--         FOR UPDATE;
--
--         FOR v_row IN
--             SELECT m.product_id AS pid, m.via_product_id AS via, -sum(m.delta) AS qty
--             FROM public.stock_movements m
--             WHERE m.order_id = p_order_id AND m.reason IN ('sale', 'cancel')
--             GROUP BY m.product_id, m.via_product_id
--             HAVING sum(m.delta) < 0
--             ORDER BY m.product_id, m.via_product_id
--         LOOP
--             UPDATE public.products SET stock = stock + v_row.qty WHERE id = v_row.pid;
--             INSERT INTO public.stock_movements (product_id, delta, reason, order_id, staff_ref, via_product_id)
--             VALUES (v_row.pid, v_row.qty, 'cancel', p_order_id, left(p_actor, 100), v_row.via);
--         END LOOP;
--
--         PERFORM public._return_order_lots(p_order_id);
--     END IF;
--
--     -- A cancelled order owes nothing: its second-batch shortfall leaves the list of what is owed.
--     IF p_new_status = 'cancelled' THEN
--         UPDATE public.order_shortfalls SET settled_at = now()
--          WHERE order_id = p_order_id AND settled_at IS NULL;
--     END IF;
--
--     UPDATE public.orders SET status = p_new_status WHERE id = p_order_id;
--     INSERT INTO public.order_status_log (order_id, from_status, to_status, actor)
--     VALUES (p_order_id, v_from, p_new_status, left(p_actor, 100));
--
--     RETURN p_new_status;
-- END;
-- $$;
-- ALTER TABLE public.order_status_log
--     DROP CONSTRAINT order_status_log_to_status_check,
--     DROP CONSTRAINT order_status_log_from_status_check,
--     ADD CONSTRAINT order_status_log_from_status_check CHECK (from_status IN ('pending', 'confirmed', 'preparing', 'ready', 'delivered', 'cancelled')),
--     ADD CONSTRAINT order_status_log_to_status_check CHECK (to_status IN ('pending', 'confirmed', 'preparing', 'ready', 'delivered', 'cancelled'));
-- ALTER TABLE public.orders
--     DROP CONSTRAINT orders_status_check,
--     ADD CONSTRAINT orders_status_check CHECK (status IN ('pending', 'confirmed', 'preparing', 'ready', 'delivered', 'cancelled'));
