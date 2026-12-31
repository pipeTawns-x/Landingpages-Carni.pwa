#!/bin/sh
# Prende la tienda de ejemplo. Los datos se arman cuando no hay y otra vez cuando cambian las
# tablas o el propio ejemplo; los anteriores no se borran, quedan a un lado con su fecha.
set -eu
cd /workspace/backend

version="$(cat */models.py */migrations/*.py panel/management/commands/preview_seed.py \
  ../supabase/seed.sql | sha256sum | cut -c1-16)"
if [ ! -s "$CARNI_PREVIEW_DB" ] || [ "$(cat /datos/version 2>/dev/null || true)" != "$version" ]; then
  if [ -f "$CARNI_PREVIEW_DB" ]; then
    mv "$CARNI_PREVIEW_DB" "$CARNI_PREVIEW_DB.$(date +%Y%m%d%H%M%S)"
  fi
  echo "Armando la tienda de ejemplo. Tarda cerca de un minuto y solo pasa la primera vez."
  python manage.py preview_seed --packages --sales --history
  echo "$version" > /datos/version
fi

# La puerta por la que Docker entrega lo que pide esta computadora (config/urls_preview.py).
CARNI_PREVIEW_GATEWAY="$(python -c '
import socket, struct
routes = (line.split() for line in open("/proc/net/route"))
print(next(socket.inet_ntoa(struct.pack("<L", int(r[2], 16))) for r in routes if r[1] == "0" * 8))
')"
export CARNI_PREVIEW_GATEWAY

url="http://127.0.0.1:$CARNI_PREVIEW_PORT"
echo "Tienda:         $url/"
echo "Pantalla azul:  $url/admin/   (tu clave: docker compose exec tienda python manage.py createsuperuser)"
echo "Panel:          con el enlace de invitado que sigue; dura un día."
python manage.py issue_review_invite --supabase-user 00000000-0000-4000-8000-0000000000ad \
  --label "Docker" --days 1 --base-url "$url"

# Cuando la tienda ya contesta, el asistente la lee: de ahí sabe qué se vende.
(
  until python -c 'import sys, urllib.request as web; web.urlopen(sys.argv[1], timeout=8)' "$url/" \
    2>/dev/null; do sleep 2; done
  python manage.py leer_tienda || true
) &

exec python manage.py runserver "0.0.0.0:$CARNI_PREVIEW_PORT"
