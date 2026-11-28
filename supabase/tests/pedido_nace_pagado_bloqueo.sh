#!/usr/bin/env bash
# Two-session proof of rule 2 under concurrency (migration 20261128000001_pedido_nace_pagado.sql,
# verifier finding F1): "Nunca se niega la venta por stock. Si dos compran el último kilo: el
# segundo pedido nace igual, marcado «segundo lote»".
#
# Product 9781 holds 1 kg. Session A locks it FOR UPDATE, takes the kilo (change_product_stock) and
# keeps the transaction open for 4 seconds. Meanwhile session B, as django, runs the paid webhook
# complete_checkout_attempt for 1 kg of the same product. B must wait on the row lock, then read the
# stock A committed: its order is created (outcome paid), flagged second_batch, the stock ends at
# 0.000 (never below), a shortfall row says 1 kg is owed, and nothing raises.
# Runs against comercio_v1_test only, after correr.sh applied the migrations. Prints TAP lines;
# correr.sh counts them. Committed fixture rows (9781 and its order) are removed at the end.

set -u
CONTAINER="supabase_db_Carni-mvp"
DB="comercio_v1_test"
[ "$DB" = "comercio_v1_test" ] || exit 2
adm() { docker exec -i "$CONTAINER" psql -X -q -At -h 127.0.0.1 -U supabase_admin -v ON_ERROR_STOP=1 -d "$DB" "$@"; }
OUT="$(mktemp)"

adm -c "SELECT t.mk_product(9781, 'Bloqueo ultimo kilo', 200, 'kg', ARRAY['money','weight'], 0, true)" \
    -c "SELECT public.change_product_stock(9781, 'add', 1, 'opening stock', 'tester')" > /dev/null
ATTEMPT="$(adm -c "SELECT public.open_checkout_attempt('[{\"product_id\": 9781, \"sale_mode\": \"weight\", \"quantity_kg\": \"1\", \"unit_price\": \"200.00\", \"line_total_mxn\": \"200.00\"}]'::jsonb, 0, 'MXN', NULL, 'Cliente Bloqueo', '444 781 0001', NULL, 'pickup', NULL, NULL, 'web', 'stripe') ->> 'attempt_id'")"
adm -c "SELECT public.attach_checkout_attempt_session('$ATTEMPT', 'cs_bloqueo_1', now() + interval '30 minutes')" > /dev/null

# A: another sale takes the kilo and keeps its transaction open for 4 seconds. A plain UPDATE of
# the stock (row lock FOR NO KEY UPDATE, the lock a sale really takes) does not block the foreign-key
# checks of B's order lines, so B reaches its own product lock: only that explicit lock in
# _take_order_stock (FOR UPDATE, then a fresh read of the stock) keeps B from reading the old kilo.
adm -c "BEGIN; UPDATE public.products SET stock = stock - 1 WHERE id = 9781; INSERT INTO public.stock_movements (product_id, delta, reason, note, staff_ref) VALUES (9781, -1, 'adjustment', 'vendido en mostrador', 'tester'); SELECT pg_sleep(4); COMMIT;" > /dev/null &
A=$!
sleep 1
# B: the paid webhook for the same kilo, as django.
adm -c "BEGIN; SET LOCAL ROLE django; SELECT public.complete_checkout_attempt('evt_bloqueo_1', 'cs_bloqueo_1', '$ATTEMPT', 20000, 'mxn', 'pi_bloqueo_1')::text; COMMIT;" > "$OUT" 2>&1 &
B=$!
sleep 1
WAITING="$(adm -c "SELECT count(*) FROM pg_stat_activity WHERE datname = '$DB' AND wait_event_type = 'Lock' AND query LIKE '%complete_checkout_attempt%' AND pid <> pg_backend_pid()")"
[ "$WAITING" = "1" ] && echo "ok 1 - the webhook waits on the product row held by the other sale" \
                     || echo "not ok 1 - the webhook was not waiting on a lock (waiting sessions: $WAITING)"
wait "$A"; wait "$B"; RB=$?
[ "$RB" -eq 0 ] && echo "ok 2 - the waiting webhook finishes without an error" \
               || echo "not ok 2 - the webhook failed: $(tr '\n' ' ' < "$OUT")"
RESULT="$(grep '^{' "$OUT" | head -1)"
OUTCOME="$(adm -c "SELECT (('$RESULT')::jsonb ->> 'outcome') || '|' || (('$RESULT')::jsonb ->> 'second_batch')" 2>/dev/null)"
[ "$OUTCOME" = "paid|true" ] && echo "ok 3 - the second buyer's order is created and flagged second batch" \
                             || echo "not ok 3 - webhook result was: $RESULT"
STOCK="$(adm -c "SELECT stock::text FROM public.products WHERE id = 9781")"
[ "$STOCK" = "0.000" ] && echo "ok 4 - the stock ends at 0.000, never below" \
                       || echo "not ok 4 - stock is $STOCK"
SHORT="$(adm -c "SELECT string_agg(f.product_id || ':' || f.short_qty, ',') FROM public.order_shortfalls f JOIN public.checkout_attempts a ON a.order_id = f.order_id WHERE a.id = '$ATTEMPT'")"
[ "$SHORT" = "9781:1.000" ] && echo "ok 5 - a shortfall row says 1 kg is owed" \
                            || echo "not ok 5 - shortfall rows: $SHORT"
GAPS="$(adm -c "SELECT count(*) FROM public.panel_stock_ledger_gaps WHERE product_id = 9781")"
[ "$GAPS" = "0" ] && echo "ok 6 - the ledger of the product still adds up" \
                  || echo "not ok 6 - the ledger of 9781 has a gap"

# Cleanup of the committed fixture (test rows of comercio_v1_test only), children first.
adm -v attempt="$ATTEMPT" -f - > /dev/null <<'SQL'
CREATE TEMP TABLE gone AS SELECT order_id AS id FROM public.checkout_attempts WHERE id = :'attempt';
DELETE FROM public.checkout_attempts WHERE id = :'attempt';
DELETE FROM public.order_shortfalls WHERE order_id IN (SELECT id FROM gone);
DELETE FROM public.order_payments WHERE order_id IN (SELECT id FROM gone);
DELETE FROM public.payment_events WHERE event_id = 'evt_bloqueo_1';
DELETE FROM public.order_item_costs WHERE order_item_id IN (SELECT i.id FROM public.order_items i WHERE i.order_id IN (SELECT id FROM gone));
DELETE FROM public.order_items WHERE order_id IN (SELECT id FROM gone);
DELETE FROM public.stock_movements WHERE product_id = 9781;
DELETE FROM public.orders WHERE id IN (SELECT id FROM gone);
DELETE FROM public.products WHERE id = 9781;
SQL
rm -f "$OUT"
