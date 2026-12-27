# Node 20.19.2, pinned by its digest: the same image today and in a year.
FROM mcr.microsoft.com/devcontainers/javascript-node:1-20-bookworm@sha256:428d4ed6264774619bc353fc7dc98e41b4c01b603a638db9a549e66ed86edd15

WORKDIR /workspace

RUN corepack enable

# A new named volume starts as a copy of this directory, with its owner and mode. With the libraries
# of package-lock.json already in it, `docker compose run app` finds vite and jest from the start.
RUN mkdir -p /workspace/node_modules && chown -R node:node /workspace
COPY --chown=node:node package.json package-lock.json ./
COPY --chmod=755 .devcontainer/app.sh /usr/local/bin/app
USER node
RUN npm ci --ignore-scripts --no-audit --no-fund \
  && cp package-lock.json node_modules/.package-lock.installed

EXPOSE 3000 3002 4173

ENTRYPOINT ["app"]
CMD ["sleep", "infinity"]
