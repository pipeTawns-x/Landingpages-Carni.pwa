#!/bin/sh
# Inventa las contraseñas y firmas de este equipo, una sola vez. Quedan en el volumen `llaves`, que
# solo montan la base, el login y la tienda de ejemplo. No se muestran ni se copian al repositorio.
set -eu
cd /llaves

azar() { head -c 64 /dev/urandom | base64 | tr -d '\n+/=' | head -c "$1"; }

for nombre in base jwt; do
  [ -s "$nombre" ] || { azar 48 > "$nombre.nuevo" && mv "$nombre.nuevo" "$nombre"; }
done
# La firma de los SMS, con la forma que pide Supabase Auth (Standard Webhooks).
[ -s sms ] || {
  printf 'v1,whsec_%s' "$(head -c 32 /dev/urandom | base64 | tr -d '\n')" > sms.nuevo && mv sms.nuevo sms
}
# Cada servicio corre con su propio usuario y monta el volumen de solo lectura.
chmod 0444 base jwt sms
