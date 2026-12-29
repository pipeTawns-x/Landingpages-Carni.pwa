-- =============================================================================================
-- cuenta_compras: what Django needs to show a signed-in person their own things.
--
--   1. panel_order_accounts (view, django only): which account each order belongs to. panel_orders
--      does not carry it. Orders without an account are not in it.
--   2. panel_account_phones (view, django only): the phone of each account with all but its last
--      two digits hidden, as ventas/puntos_telefono.mask_phone does. Django cannot read
--      public.profiles (20261007042348), and the number never leaves the database. A phone with
--      fewer than ten digits gives NULL.
--
-- Both views run with their owner's rights, so they skip RLS: everyone but django is revoked.
-- Which rows a person sees is decided in Django by cuentas.identidad.cuenta_de.
--
-- What breaks when applied: nothing. Order: after 20261222000001_paquetes_y_portada.sql.
-- Test: supabase/tests/cuenta_compras.sql.
-- =============================================================================================

CREATE VIEW public.panel_order_accounts AS
SELECT o.id AS order_id, o.user_id AS account_id
FROM public.orders o
WHERE o.user_id IS NOT NULL;

CREATE VIEW public.panel_account_phones AS
SELECT p.id AS account_id,
       CASE WHEN pg_catalog.char_length(d.digits) >= 10
            THEN pg_catalog.repeat('*', 8) || pg_catalog.right(d.digits, 2)
       END AS phone_masked
FROM public.profiles p
CROSS JOIN LATERAL (SELECT pg_catalog.regexp_replace(coalesce(p.phone, ''), '[^0-9]', '', 'g') AS digits) d;

REVOKE ALL ON public.panel_order_accounts, public.panel_account_phones
    FROM PUBLIC, anon, authenticated, service_role, django;
GRANT SELECT ON public.panel_order_accounts, public.panel_account_phones TO django;

-- DOWN
-- DROP VIEW IF EXISTS public.panel_account_phones;
-- DROP VIEW IF EXISTS public.panel_order_accounts;
