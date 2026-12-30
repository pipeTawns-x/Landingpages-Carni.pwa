#!/usr/bin/env bash
# Un respaldo de la base que se prueba solo.
#
#   docker compose --env-file backend/.env run --rm respaldo                  hace uno y lo prueba
#   docker compose run --rm respaldo probar carni-2026-12-30-063000           prueba uno guardado
#
# Hacerlo son tres pasos:
#   1. Copia los esquemas de la tienda, todo tal como estaba en un mismo instante.
#   2. Lo restaura en un PostgreSQL vacío, que prende aquí mismo y que nadie de fuera puede abrir.
#   3. Compara tabla por tabla cuántos renglones hay y qué dicen. Hasta entonces su carpeta termina
#      en `-sin-probar`; solo si todo es igual se queda con su nombre.
#
# Entra con el usuario `respaldo`, que lee todo y no cambia nada
# (supabase/migrations/20261230000002_usuario_de_respaldo.sql). Su contraseña se escribe al momento
# o llega en PGPASSWORD: no se guarda ni se enseña.
#
# Cada respaldo es una carpeta de respaldos/, que git ignora y que solo puede abrir quien lo hizo,
# porque trae los datos de los clientes:
#   base.dump    la copia, para `pg_restore`
#   huella.tsv   cuántos renglones tiene cada tabla y qué dicen; con ella se vuelve a probar sin la base
#   previo.sql   los usuarios y las extensiones que la copia nombra

set -euo pipefail
umask 077

ESQUEMAS=(public django auth)
CARPETA="${CARPETA:-/respaldos}"
APARTE="$(mktemp -d)"
chmod 711 "$APARTE"

falla() { echo "$1" >&2; exit 1; }

# El PostgreSQL vacío de la prueba. Solo contesta dentro de este contenedor, por un archivo.
aqui() { env -u PGPASSWORD -u PGSSLMODE PGHOST="$APARTE/vacio" PGPORT=5432 PGUSER=postgres PGDATABASE=postgres "$@"; }

prende_uno_vacio() {
  mkdir -m 755 "$APARTE/vacio"
  chown postgres:postgres "$APARTE/vacio"
  gosu postgres initdb -D "$APARTE/vacio/datos" -U postgres --auth=trust -E UTF8 --locale=C.UTF-8 > /dev/null
  gosu postgres pg_ctl -D "$APARTE/vacio/datos" -l "$APARTE/vacio/diario" -w start \
    -o "-p 5432 -c listen_addresses='' -c unix_socket_directories=$APARTE/vacio -c fsync=off" > /dev/null
  trap 'gosu postgres pg_ctl -D "$APARTE/vacio/datos" -m immediate stop > /dev/null 2>&1 || true' EXIT
}

# Lo que dice cada tabla: sus renglones y una suma de su contenido que no depende del orden.
consulta_de_huella() {
  local lista
  lista="$(printf "'%s'," "${ESQUEMAS[@]}")"
  cat << SQL
SET timezone = 'UTC';
SET datestyle = 'ISO, YMD';
SET intervalstyle = 'postgres';
SELECT format('%I.%I', n.nspname, c.relname) AS tabla,
       (xpath('/row/renglones/text()', x.fila))[1]::text AS renglones,
       coalesce((xpath('/row/suma/text()', x.fila))[1]::text, '0') AS suma
FROM pg_class AS c
INNER JOIN pg_namespace AS n ON n.oid = c.relnamespace
CROSS JOIN LATERAL (
    SELECT query_to_xml(
        format('SELECT count(*) AS renglones, sum(hashtextextended(t::text, 0)) AS suma FROM %I.%I AS t', n.nspname, c.relname),
        false, true, ''
    ) AS fila
) AS x
WHERE c.relkind = 'r' AND n.nspname IN (${lista%,})
ORDER BY tabla;
SQL
}

# Los usuarios y las extensiones que nombra la copia: sin ellos no se puede restaurar.
consulta_de_lo_previo() {
  cat << 'SQL'
SELECT format('CREATE ROLE %I NOLOGIN;', rolname) FROM pg_roles WHERE rolname !~ '^pg_' AND rolname <> 'postgres';
SELECT format('CREATE SCHEMA IF NOT EXISTS %I; CREATE EXTENSION IF NOT EXISTS %I SCHEMA %I;', n.nspname, e.extname, n.nspname)
FROM pg_extension AS e
INNER JOIN pg_namespace AS n ON n.oid = e.extnamespace
WHERE n.nspname <> 'pg_catalog';
SQL
}

copia() { # $1 = carpeta
  # psql abre un instante de la base, y tanto la copia como la huella se leen de ese mismo instante:
  # una venta que entra a la mitad no aparece en ninguna de las dos.
  consulta_de_huella > "$APARTE/huella.sql"
  consulta_de_lo_previo > "$APARTE/previo-consulta.sql"
  export DESTINO="$1/base.dump" LISTO="$APARTE/listo" SOLO="${ESQUEMAS[*]/#/--schema=}"
  psql -XqAt -F $'\t' -v ON_ERROR_STOP=1 > /dev/null << SQL
BEGIN ISOLATION LEVEL REPEATABLE READ, READ ONLY;
SELECT pg_export_snapshot() AS instante \gset
\setenv INSTANTE :instante
\! pg_dump --format=custom --snapshot="\$INSTANTE" \$SOLO --file="\$DESTINO" && touch "\$LISTO"
\o $1/huella.tsv
\i $APARTE/huella.sql
\o $1/previo.sql
\i $APARTE/previo-consulta.sql
\o
COMMIT;
SQL
  [[ -e "$APARTE/listo" ]] || falla "No se pudo copiar la base: este respaldo no quedó."
}

prueba() { # $1 = carpeta
  prende_uno_vacio
  # Una extensión que esta imagen no trae solo importa si la copia la usa: eso lo dice la restauración.
  aqui psql -Xq -f "$1/previo.sql" > /dev/null 2>&1 || true
  aqui psql -Xq -c 'ALTER SCHEMA public RENAME TO vacio' > /dev/null
  aqui pg_restore --exit-on-error --no-owner --no-acl -d postgres "$1/base.dump" 2> "$APARTE/queja" \
    || falla "El respaldo NO sirve: no se pudo restaurar. $(head -n 1 "$APARTE/queja")"
  consulta_de_huella | aqui psql -XqAt -F $'\t' -v ON_ERROR_STOP=1 > "$APARTE/restaurado"
  if ! cmp -s "$1/huella.tsv" "$APARTE/restaurado"; then
    echo "El respaldo NO sirve: al restaurarlo no quedó igual. Tablas distintas:" >&2
    diff "$1/huella.tsv" "$APARTE/restaurado" | cut -f1 | sed -n 's/^[<>] /  /p' | sort -u >&2
    exit 1
  fi
  awk -F '\t' '{n += $2} END {printf "Probado: %d tablas y %d renglones, iguales al restaurarlo.\n", NR, n}' "$1/huella.tsv"
}

if [[ "${1:-}" == probar ]]; then
  guardado="$CARPETA/$(basename "${2:-nada}")"
  [[ -f "$guardado/base.dump" && -f "$guardado/huella.tsv" ]] || falla "No está ese respaldo en respaldos/."
  prueba "$guardado"
  exit 0
fi
[[ $# -eq 0 ]] || falla "No conozco «$1». Es: respaldo, o respaldo probar NOMBRE."

case "${PGHOST:-}" in
  "") falla "Falta saber cuál base: corre el comando con --env-file backend/.env" ;;
  # Desde este contenedor, «esta computadora» tiene otro nombre.
  localhost | 127.0.0.1) export PGHOST=host.docker.internal ;;
  # Una base de internet, solo cifrada.
  *) export PGSSLMODE="${PGSSLMODE:-require}" ;;
esac
if [[ -z "${PGPASSWORD:-}" ]]; then
  read -rsp "Contraseña de $PGUSER: " PGPASSWORD
  echo
  export PGPASSWORD
fi

nuevo="$CARPETA/carni-$(date +%Y-%m-%d-%H%M%S)"
[[ ! -e "$nuevo" ]] || falla "Ya hay un respaldo con ese nombre."
mkdir -p "$nuevo-sin-probar"
copia "$nuevo-sin-probar"
prueba "$nuevo-sin-probar"
mv "$nuevo-sin-probar" "$nuevo"
echo "Respaldo: respaldos/$(basename "$nuevo") ($(du -sh "$nuevo" | cut -f1))"
