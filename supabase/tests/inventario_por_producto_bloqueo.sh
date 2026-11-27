#!/usr/bin/env bash
# Two-session proof that transfer_product_stock locks products by ascending id, whatever the
# direction of the transfer (migration 20261126000001). Runs against comercio_v1_test only, after
# correr.sh applied the migrations. Prints TAP lines; correr.sh counts them.
#
# Session A holds the LOW product row. Session B starts a transfer from the HIGH product to the LOW
# one. If B locks by ascending id it waits on LOW without having touched HIGH, so session C can take
# HIGH with NOWAIT. If B locked in argument order (from first), HIGH would be held and C would fail.
# Fixture rows live in committed products 9791/9792 and are removed at the end.

set -u
CONTAINER="supabase_db_Carni-mvp"
DB="comercio_v1_test"
[ "$DB" = "comercio_v1_test" ] || exit 2
adm() { docker exec -i "$CONTAINER" psql -X -q -At -h 127.0.0.1 -U supabase_admin -v ON_ERROR_STOP=1 -d "$DB" "$@"; }

adm -c "SELECT t.mk_product(9791, 'Bloqueo bajo', 100, 'kg', ARRAY['money','weight'], 5, true)" \
    -c "SELECT t.mk_product(9792, 'Bloqueo alto', 100, 'kg', ARRAY['money','weight'], 5, true)" > /dev/null

# A: hold LOW for 4 seconds.
adm -c "BEGIN; SELECT 1 FROM public.products WHERE id = 9791 FOR UPDATE; SELECT pg_sleep(4); COMMIT;" > /dev/null &
A=$!
sleep 1
# B: transfer HIGH -> LOW as django; it must wait on LOW.
adm -c "BEGIN; SET LOCAL ROLE django; SELECT public.transfer_product_stock(9792, 9791, 1, NULL, 'lock test', 'tester'); COMMIT;" > /dev/null 2>&1 &
B=$!
sleep 1
# C: HIGH must still be free.
if adm -c "BEGIN; SELECT 1 FROM public.products WHERE id = 9792 FOR UPDATE NOWAIT; ROLLBACK;" > /dev/null 2>&1; then
  echo "ok 1 - while a transfer HIGH->LOW waits on LOW, HIGH is not locked (ascending id order)"
else
  echo "not ok 1 - a transfer HIGH->LOW locked HIGH before LOW"
fi
wait "$A"; wait "$B"; RB=$?
[ "$RB" -eq 0 ] && echo "ok 2 - the waiting transfer completes once LOW is free" \
               || echo "not ok 2 - the waiting transfer failed"
STOCKS="$(adm -c "SELECT string_agg(stock::text, ',' ORDER BY id) FROM public.products WHERE id IN (9791, 9792)")"
[ "$STOCKS" = "6.000,4.000" ] && echo "ok 3 - the transfer moved 1 kg from HIGH to LOW" \
                             || echo "not ok 3 - stocks after the transfer are $STOCKS"

# Cleanup of the committed fixture: its movements first (stock history of test rows only).
adm -f - > /dev/null <<'SQL'
DELETE FROM public.stock_movements WHERE product_id IN (9791, 9792);
DELETE FROM public.products WHERE id IN (9791, 9792);
SQL
