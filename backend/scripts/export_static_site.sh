#!/usr/bin/env bash
# Build the static copy of the store that GitHub Pages and Netlify publish.
#
#   backend/scripts/export_static_site.sh <base> <out>
#
#   base  the path the host serves the copy from: /Landingpages-Carni.pwa/ on GitHub Pages,
#         / on Netlify
#   out   a new or empty folder
#
# Both hosts run this same script, so the two copies cannot drift apart. It seeds a throwaway
# preview database (SQLite, the catalogue of supabase/seed.sql) and renders the store pages from it:
# nothing is read from Supabase and no secret is needed. The steps and checks of a deploy are in
# docs/despliegue.md.
set -euo pipefail

if [[ $# -ne 2 ]]; then
  echo "Usage: $0 <base> <out>" >&2
  exit 2
fi
base="$1"
out="$2"
case "$out" in
  /*) ;;
  *) out="$PWD/$out" ;;
esac
backend_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# GitHub Actions brings uv with astral-sh/setup-uv; the Netlify build image only has Python.
if ! command -v uv >/dev/null 2>&1; then
  python3 -m pip install --user --quiet uv
  export PATH="$HOME/.local/bin:$PATH"
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export CARNI_PREVIEW_DB="$work/preview.sqlite3"

cd "$backend_dir"
uv run --frozen python manage.py preview_seed --settings=config.settings_preview
uv run --frozen python manage.py export_static_site --settings=config.settings_preview \
  --out "$out" --base "$base"
