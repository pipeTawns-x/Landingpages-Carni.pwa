#!/bin/sh
# Prende el modelo del asistente en esta computadora, con los archivos de la USB ialabs. Solo le
# contesta a esta computadora y nada de lo que escriben los clientes sale de aquí. Se apaga con
# Ctrl+C. Sin él la tienda funciona igual: el asistente contesta con reglas.
set -eu
carpeta="${CARNI_MODELOS:-/Volumes/ialabs/models/ollama}"
puerto="${CARNI_MODELO_PUERTO:-11436}"
ollama="${CARNI_OLLAMA:-/Applications/Ollama.app/Contents/Resources/ollama}"

if [ ! -d "$carpeta/manifests" ]; then
  echo "No encuentro los modelos en $carpeta. Conecta la USB ialabs y vuelve a intentar." >&2
  exit 1
fi

export OLLAMA_HOST="127.0.0.1:$puerto" OLLAMA_MODELS="$carpeta"
# Un modelo y una pregunta a la vez; se suelta la memoria a los dos minutos sin uso. Nunca borra
# modelos ni usa los que corren en internet.
export OLLAMA_NOPRUNE=1 OLLAMA_NO_CLOUD=1 OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_NUM_PARALLEL=1
export OLLAMA_KEEP_ALIVE=2m
echo "Modelo del asistente en http://$OLLAMA_HOST"
exec "$ollama" serve
