#!/usr/bin/env bash
# Two-session proof that two sales at once never share the number of the day (migration
# 20261229000003). Runs against comercio_v1_test only, after correr.sh applied the migrations.
# Prints TAP lines; correr.sh counts them.
#
# Session A sells and keeps its transaction open for 2 seconds. Session B sells meanwhile: it has to
# wait for A and take the next number. The day (2031-01-15) belongs to this test alone; its rows are
# committed, so they are removed at the end.

set -u
CONTAINER="supabase_db_Carni-mvp"
DB="comercio_v1_test"
[ "$DB" = "comercio_v1_test" ] || exit 2
adm() { docker exec -i "$CONTAINER" psql -X -q -At -h 127.0.0.1 -U supabase_admin -v ON_ERROR_STOP=1 -d "$DB" "$@"; }

venta() {
  echo "INSERT INTO public.orders (status, channel, customer_name, delivery_type, total, created_at) VALUES ('confirmed', 'mostrador', 'Cliente F', 'pickup', 10, '2031-01-15 10:0$1-06') RETURNING daily_number"
}

SALIDA="$(mktemp -d)"
adm -c "BEGIN" -c "$(venta 0)" -c "SELECT pg_sleep(2)" -c "COMMIT" > "$SALIDA/a" 2>&1 &
A=$!
sleep 0.7
INICIO=$(date +%s)
adm -c "$(venta 1)" > "$SALIDA/b" 2>&1
B=$?
ESPERA=$(($(date +%s) - INICIO))
wait "$A"; RA=$?

[ "$RA" -eq 0 ] && [ "$B" -eq 0 ] && echo "ok 1 - both sales are stored" \
                                  || echo "not ok 1 - a sale failed: $(cat "$SALIDA/a" "$SALIDA/b" | tr '\n' ' ')"
[ "$(head -n 1 "$SALIDA/a")" = "1" ] && [ "$(cat "$SALIDA/b")" = "2" ] \
  && echo "ok 2 - two sales at once take the numbers 1 and 2" \
  || echo "not ok 2 - they took $(head -n 1 "$SALIDA/a") and $(cat "$SALIDA/b")"
[ "$ESPERA" -ge 1 ] && echo "ok 3 - the second sale waited for the first one" \
                    || echo "not ok 3 - the second sale did not wait"

# Cleanup of the committed rows of this test's own day.
adm -f - > /dev/null <<'SQL'
DELETE FROM public.orders WHERE (created_at AT TIME ZONE 'America/Mexico_City')::date = '2031-01-15';
DELETE FROM public.order_daily_numbers WHERE day = '2031-01-15';
SQL
