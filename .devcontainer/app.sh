#!/bin/sh
# The volume of node_modules outlives the image: when package-lock.json changed after the volume
# was made, install again exactly what it says. A caller that cannot write there, such as
# backend/scripts/build_panel_css.sh, which brings its own packages, goes straight to its command.
set -eu
modules=/workspace/node_modules
if [ -w "$modules" ] && ! cmp -s /workspace/package-lock.json "$modules/.package-lock.installed"; then
  (
    cd /workspace
    npm ci --ignore-scripts --no-audit --no-fund
    cp package-lock.json "$modules/.package-lock.installed"
  )
fi
exec "$@"
