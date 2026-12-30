-- usuario_de_respaldo: a user of the database that reads everything and changes nothing.
--
-- A backup (backend/scripts/respaldo.sh) reads every table and needs nothing else. Done with
-- `respaldo`, neither a mistake in the script nor a leaked password can change a price or delete an
-- order. `pg_read_all_data` is PostgreSQL's own permission to read, BYPASSRLS lets it see every row
-- (a backup that leaves rows out is not a backup) and its sessions start as read only.
--
-- It is born without a password and unable to sign in. The owner gives it one by hand, once, and
-- it is written nowhere in the repository:
--
--     ALTER ROLE respaldo LOGIN PASSWORD '...';
--
-- Three functions run with their owner's permissions and any user of the database could call them,
-- this one included. That general permission goes away. The public API keeps its own, already given
-- by name to anon, authenticated and service_role, and Django gets by name the one it had.

DO $$
BEGIN
    -- Roles belong to the whole server: another database of it may have created this one already.
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'respaldo') THEN
        CREATE ROLE respaldo NOLOGIN;
    END IF;
END;
$$;

ALTER ROLE respaldo NOCREATEDB NOCREATEROLE BYPASSRLS CONNECTION LIMIT 5;
ALTER ROLE respaldo SET default_transaction_read_only = on;
GRANT pg_read_all_data TO respaldo;

REVOKE EXECUTE ON FUNCTION public.update_order_status(uuid, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.update_order_status(uuid, text) TO django;
REVOKE EXECUTE ON FUNCTION public.add_to_favorites(integer) FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION public.remove_from_favorites(integer) FROM PUBLIC;

-- DOWN
-- GRANT EXECUTE ON FUNCTION public.remove_from_favorites(integer) TO PUBLIC;
-- GRANT EXECUTE ON FUNCTION public.add_to_favorites(integer) TO PUBLIC;
-- REVOKE EXECUTE ON FUNCTION public.update_order_status(uuid, text) FROM django;
-- GRANT EXECUTE ON FUNCTION public.update_order_status(uuid, text) TO PUBLIC;
-- REVOKE pg_read_all_data FROM respaldo;
-- DROP ROLE IF EXISTS respaldo;
