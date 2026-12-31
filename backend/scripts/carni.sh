#!/bin/sh
# The whole local store as one Docker app: the pages (tienda), the mailbox (correo) and the
# sign-in service with its database (login, base). Everything is in .devcontainer/.
#
#   sh backend/scripts/carni.sh prender    start it and wait until it answers
#   sh backend/scripts/carni.sh apagar     stop it; containers and data stay as they are
#   sh backend/scripts/carni.sh estado     what is running
#
# Nothing here deletes anything. The keys come from the one .env of the project (the main folder,
# also from a worktree), each by its name; none is printed and only its container receives it:
#   STRIPE_SECRET_KEY  a test key (sk_test_): the payment goes through Stripe's page and no money
#                      moves. It needs Stripe's own tool (`stripe`) to hear that a payment was made.
#   CARNI_SMS=twilio, TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_VERIFY_SERVICE_SID
#                      the codes go to real phones.
# Without them the payment is simulated and the codes land in the mailbox.
# CARNI_PUERTO, CARNI_CORREO_PUERTO and CARNI_PROYECTO (Docker project name) are optional.
set -eu

case "${1-}" in
prender | apagar | estado) ;;
*)
  echo "Uso: sh backend/scripts/carni.sh prender|apagar|estado" >&2
  exit 2
  ;;
esac

cd "$(dirname "$0")/../.."
if [ -n "${CARNI_PROYECTO-}" ]; then
  export COMPOSE_PROJECT_NAME="$CARNI_PROYECTO"
fi
puerto="${CARNI_PUERTO:-8000}"

# Compose would read the .env by itself, and print the line it does not understand in its error.
export COMPOSE_DISABLE_ENV_FILE=1
comun="$(git rev-parse --git-common-dir 2>/dev/null || echo .git)"
archivo="${CARNI_ENV:-$(dirname "$comun")/.env}"

# One value of that file, by its name.
valor() {
  [ -f "$archivo" ] || return 0
  sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" "$archivo" | tail -n 1 |
    sed -e 's/[[:space:]]*$//' -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'\$/\1/"
}

# The process that hears from Stripe while the store is on, and the note of its number.
nota="${TMPDIR:-/tmp}/carni-stripe-$puerto.pid"
oye() {
  [ -s "$nota" ] && ps -p "$(cat "$nota")" -o command= 2>/dev/null | grep -q "stripe listen"
}
deja_de_oir() {
  if oye; then kill "$(cat "$nota")"; fi
}

case "$1" in
prender)
  for nombre in CARNI_SMS TWILIO_ACCOUNT_SID TWILIO_AUTH_TOKEN TWILIO_VERIFY_SERVICE_SID; do
    eval "actual=\${$nombre-}"
    [ -n "$actual" ] || actual="$(valor "$nombre")"
    if [ -n "$actual" ]; then export "$nombre=$actual"; fi
  done

  CARNI_STRIPE_KEY="$(valor STRIPE_SECRET_KEY)"
  CARNI_STRIPE_WEBHOOK_SECRET=""
  case "$CARNI_STRIPE_KEY" in
  sk_test_* | rk_test_*)
    if command -v stripe >/dev/null 2>&1; then
      CARNI_STRIPE_WEBHOOK_SECRET="$(STRIPE_API_KEY="$CARNI_STRIPE_KEY" \
        stripe listen --print-secret 2>/dev/null | grep -o 'whsec_[A-Za-z0-9]*' | head -n 1)" || true
    fi
    ;;
  esac
  [ -n "$CARNI_STRIPE_WEBHOOK_SECRET" ] || CARNI_STRIPE_KEY=""
  export CARNI_STRIPE_KEY CARNI_STRIPE_WEBHOOK_SECRET

  # `login` brings its database and the passwords with it; it starts after the store, which
  # serves the mail templates.
  docker compose up -d --build --wait tienda correo login

  deja_de_oir
  cobro="simulado, sin internet"
  if [ -n "$CARNI_STRIPE_KEY" ]; then
    # Its output carries the webhook secret, so it is not kept.
    STRIPE_API_KEY="$CARNI_STRIPE_KEY" nohup stripe listen \
      --events checkout.session.completed,checkout.session.expired,refund.created,refund.updated,refund.failed,charge.refund.updated \
      --forward-to "http://127.0.0.1:$puerto/pagos/stripe/webhook/" >/dev/null 2>&1 &
    echo $! >"$nota"
    cobro="Stripe en modo de prueba; tarjeta 4242 4242 4242 4242, cualquier fecha futura y CVC"
  fi
  echo
  echo "Tienda:  http://127.0.0.1:$puerto/acceso/"
  echo "Buzón:   http://127.0.0.1:${CARNI_CORREO_PUERTO:-8025}/"
  echo "Cobro:   $cobro"
  ;;
apagar)
  deja_de_oir
  docker compose stop
  ;;
estado)
  docker compose ps -a
  if oye; then echo "Cobro: Stripe en modo de prueba"; else echo "Cobro: simulado"; fi
  ;;
esac
