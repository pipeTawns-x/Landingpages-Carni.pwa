#!/usr/bin/env bash
# La prueba de respaldo.sh: que dé por bueno un respaldo sano y rechace uno dañado.
#
#   bash backend/scripts/respaldo_prueba.sh
#
# Prende su propio PostgreSQL con una tienda chiquita e inventada, en esta computadora y en un puerto
# libre; al terminar lo apaga. No toca ninguna otra base. Los respaldos que hace quedan en una
# carpeta temporal. Escribe una línea por prueba y sale con error si alguna falla.

set -uo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RAIZ="$(cd "$AQUI/../.." && pwd)"
IMAGEN="postgres:17.5-bookworm"
BASE="carni-respaldo-prueba-$$"
CARPETA="$(mktemp -d)"
CLAVE="$(openssl rand -hex 16)"
NUMERO=0
FALLAS=0

bien() { # $1 = descripción; lee de $? si la condición se cumplió
  local resultado=$?
  NUMERO=$((NUMERO + 1))
  if [[ $resultado -eq 0 ]]; then echo "ok $NUMERO - $1"; else FALLAS=$((FALLAS + 1)); echo "not ok $NUMERO - $1"; fi
}

sql() { docker exec -i -e PGPASSWORD="$CLAVE" "$BASE" psql -XqAt -h 127.0.0.1 -U "$1" -d postgres -v ON_ERROR_STOP=1; }

respaldo() { # Los argumentos van tal cual al comando. Deja lo que dijo en $DIJO y devuelve su salida.
  DIJO="$(cd "$RAIZ" && PGPASSWORD="$CLAVE" POSTGRES_HOST="$ANFITRION" POSTGRES_PORT="$PUERTO" POSTGRES_DB=postgres \
    docker compose -p carni-respaldo-prueba run --rm -T -e PGPASSWORD -v "$CARPETA:/respaldos" respaldo "$@" 2>&1)"
}

docker run -d --rm --name "$BASE" -e POSTGRES_PASSWORD="$CLAVE" -p 127.0.0.1::5432 "$IMAGEN" > /dev/null || exit 2
trap 'docker stop -t 1 "$BASE" > /dev/null' EXIT
ANFITRION=127.0.0.1
PUERTO="$(docker port "$BASE" 5432/tcp | sed 's/.*://')"
until docker exec "$BASE" pg_isready -q -h 127.0.0.1 -U postgres; do sleep 0.3; done

# Una tienda chiquita con lo que hace difícil un respaldo: permisos por renglón, funciones de otro
# esquema, una extensión, acentos, saltos de línea, dinero, fechas con zona y campos vacíos.
{
  cat << 'SQL'
CREATE ROLE django NOLOGIN;
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE SCHEMA django;
CREATE SCHEMA auth;
CREATE SCHEMA extensions;
CREATE EXTENSION pgcrypto SCHEMA extensions;
CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT NULL::uuid $$;
CREATE TABLE auth.users (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), email text);
CREATE TABLE public.products (id serial PRIMARY KEY, name text NOT NULL, price numeric(10, 2) CHECK (price > 0));
CREATE TABLE public.orders (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid REFERENCES auth.users (id), notes text,
    code text DEFAULT encode(extensions.gen_random_bytes(4), 'hex'), extra jsonb, created_at timestamptz DEFAULT now()
);
ALTER TABLE public.orders ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_orders ON public.orders FOR SELECT TO authenticated USING (user_id = auth.uid());
CREATE TABLE django.ventas_cashclose (id bigserial PRIMARY KEY, number integer UNIQUE);
CREATE FUNCTION public.update_order_status(uuid, text) RETURNS void LANGUAGE sql SECURITY DEFINER AS $$ UPDATE public.orders SET notes = $2 WHERE id = $1 $$;
CREATE FUNCTION public.add_to_favorites(integer) RETURNS void LANGUAGE sql SECURITY DEFINER AS $$ SELECT $$;
CREATE FUNCTION public.remove_from_favorites(integer) RETURNS void LANGUAGE sql SECURITY DEFINER AS $$ SELECT $$;
INSERT INTO auth.users (email) SELECT 'cliente' || n || '@ejemplo.test' FROM generate_series(1, 20) AS n;
INSERT INTO public.products (name, price) VALUES ('Arrachera', 289.50), ('Piña «güera»', 35), ('Chuleta de cerdo', 129.90);
INSERT INTO public.orders (user_id, notes, extra) SELECT id, E'Sin grasa,\n\tpor favor', '{"kilos": 1.25}' FROM auth.users;
INSERT INTO public.orders (user_id, notes) VALUES (NULL, NULL);
INSERT INTO django.ventas_cashclose (number) SELECT generate_series(1, 5);
SQL
  cat "$RAIZ/supabase/migrations/20261230000002_usuario_de_respaldo.sql"
  echo "ALTER ROLE respaldo LOGIN PASSWORD '$CLAVE';"
} | sql postgres > /dev/null
bien "se prende una tienda inventada con el usuario de respaldo"

respaldo
bien "hace el respaldo"
[[ "$DIJO" == *"Probado: 4 tablas y 49 renglones, iguales al restaurarlo."* ]]
bien "y lo da por bueno: 4 tablas y 49 renglones, también los que el permiso por renglón esconde"
SANO="$(basename "$(ls -d "$CARPETA"/carni-*)")"
[[ "$SANO" != *-sin-probar && "$(stat -f %Lp "$CARPETA/$SANO" 2> /dev/null || stat -c %a "$CARPETA/$SANO")" == 700 ]]
bien "la carpeta se queda con su nombre y solo la abre quien la hizo"

respaldo probar "$SANO"
bien "un respaldo guardado se vuelve a probar sin la base"

cp -R "$CARPETA/$SANO" "$CARPETA/cortado"
head -c "$(($(wc -c < "$CARPETA/$SANO/base.dump") / 2))" "$CARPETA/$SANO/base.dump" > "$CARPETA/cortado/base.dump"
! respaldo probar cortado && [[ "$DIJO" == *"NO sirve"* ]]
bien "un archivo cortado a la mitad se rechaza"

cp -R "$CARPETA/$SANO" "$CARPETA/distinto"
echo "UPDATE public.products SET price = 1 WHERE id = 1" | sql postgres
respaldo
OTRO="$(basename "$(ls -dt "$CARPETA"/carni-* | head -n 1)")"
cp "$CARPETA/$OTRO/base.dump" "$CARPETA/distinto/base.dump"
! respaldo probar distinto && [[ "$DIJO" == *"public.products"* && "$DIJO" != *"public.orders"* ]]
bien "con los mismos renglones pero un precio cambiado también, y dice en qué tabla"

! echo "INSERT INTO public.products (name, price) VALUES ('Nada', 1)" | sql respaldo 2> /dev/null
bien "el usuario de respaldo no puede agregar"
! printf '%s\n' "SET default_transaction_read_only = off;" "DELETE FROM public.orders;" | sql respaldo 2> /dev/null
bien "ni borrar, aunque quite el seguro de solo lectura"
! echo "SELECT public.update_order_status(gen_random_uuid(), 'x')" | sql respaldo 2> /dev/null
bien "ni cambiar un pedido por medio de una función"

ANFITRION=""
! respaldo && [[ "$DIJO" == *"--env-file backend/.env"* ]]
bien "sin saber cuál base, dice cómo decírselo"

echo "TOTAL: $NUMERO pruebas, $FALLAS fallas"
[[ $FALLAS -eq 0 ]]
