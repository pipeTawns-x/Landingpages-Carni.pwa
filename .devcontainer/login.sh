#!/bin/sh
# Prende Supabase Auth en esta computadora con las llaves del volumen `llaves`.
set -eu

tienda="http://127.0.0.1:$CARNI_PUERTO"
# Desde aquí adentro, la tienda se alcanza por la puerta de la computadora.
puerta="http://host.docker.internal:$CARNI_PUERTO"

# La base es solo del login y no publica puertos: entra con la cuenta que la imagen crea con la
# clave de este equipo.
export GOTRUE_DB_DATABASE_URL="postgres://supabase_admin:$(cat /llaves/base)@base:5432/postgres?search_path=auth"
export GOTRUE_JWT_SECRET="$(cat /llaves/jwt)"
export API_EXTERNAL_URL="$tienda/auth/v1"
export GOTRUE_JWT_ISSUER="$tienda/auth/v1"
export GOTRUE_SITE_URL="$tienda/acceso/"
export GOTRUE_URI_ALLOW_LIST="$tienda/acceso/,http://localhost:$CARNI_PUERTO/acceso/,http://*.localhost:$CARNI_PUERTO/acceso/"
export GOTRUE_MAILER_TEMPLATES_CONFIRMATION="$puerta/_login/plantillas/confirmation.html"
export GOTRUE_MAILER_TEMPLATES_MAGIC_LINK="$puerta/_login/plantillas/magic_link.html"
export GOTRUE_MAILER_TEMPLATES_RECOVERY="$puerta/_login/plantillas/recovery.html"

if [ "$CARNI_SMS" = "twilio" ]; then
  # Twilio Verify manda el código y lo revisa; cada mensaje cuesta.
  : "${TWILIO_ACCOUNT_SID:?falta en el .env}" "${TWILIO_AUTH_TOKEN:?falta en el .env}"
  : "${TWILIO_VERIFY_SERVICE_SID:?falta en el .env}"
  export GOTRUE_SMS_PROVIDER=twilio_verify
  export GOTRUE_SMS_TWILIO_VERIFY_ACCOUNT_SID="$TWILIO_ACCOUNT_SID"
  export GOTRUE_SMS_TWILIO_VERIFY_AUTH_TOKEN="$TWILIO_AUTH_TOKEN"
  export GOTRUE_SMS_TWILIO_VERIFY_MESSAGE_SERVICE_SID="$TWILIO_VERIFY_SERVICE_SID"
else
  # Sin gastar: el Send SMS Hook entrega el código a la tienda, que lo deja en el buzón.
  export GOTRUE_HOOK_SEND_SMS_ENABLED=true
  export GOTRUE_HOOK_SEND_SMS_URI="$puerta/_login/sms/"
  export GOTRUE_HOOK_SEND_SMS_SECRETS="$(cat /llaves/sms)"
fi

exec auth
