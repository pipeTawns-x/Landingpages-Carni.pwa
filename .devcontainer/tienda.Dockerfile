# La tienda en un solo contenedor: Django con las versiones exactas de backend/uv.lock.
# Cada imagen va fija por su huella (sha256), así que hoy y en un año se arma la misma.
FROM ghcr.io/astral-sh/uv:0.13.6@sha256:af22a52f5eafef3d78e551599d405c02df61919d18028f0cea8eda93bc9986d0 AS uv

FROM python:3.12.11-slim-bookworm@sha256:519591d6871b7bc437060736b9f7456b8731f1499a57e22e6c285135ae657bf7

COPY --from=uv /uv /usr/local/bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    PATH=/opt/venv/bin:$PATH

# Los datos de ejemplo viven en /datos y solo los abre su dueño (config.settings_preview lo exige).
RUN useradd --create-home --uid 1000 carni && install -d -o carni -g carni -m 0700 /datos

# Primero las librerías: mientras uv.lock no cambie, Docker no las vuelve a bajar.
WORKDIR /workspace/backend
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --frozen

# El catálogo de ejemplo y las cuentas que la tienda sin Supabase usa para cotizar igual que la real.
COPY supabase/seed.sql ../supabase/seed.sql
COPY supabase/tests/cotizacion-casos.json ../supabase/tests/cotizacion-casos.json
COPY public ../public
# Su dueño es quien corre la tienda, para que `docker compose up --watch` pueda actualizarlo.
COPY --chown=carni:carni backend ./
COPY --chmod=755 .devcontainer/tienda.sh /usr/local/bin/tienda

USER carni
EXPOSE 8000
CMD ["tienda"]
