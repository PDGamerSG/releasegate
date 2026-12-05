# syntax=docker/dockerfile:1
# ReleaseGate web app (Next.js, standalone server). Build from the repository root:
#
#   docker build -f apps/web/Dockerfile -t releasegate-web \
#     --build-arg NEXT_PUBLIC_RG_API_URL=http://localhost:8000 .
#
# NEXT_PUBLIC_RG_API_URL is inlined into the browser bundle at build time, so it must be
# the API address as the browser sees it. Without it the views use their committed
# snapshots. The policy view and the analytics view read policies/ and
# data/synthetic/*/manifest.json two folders above the app, as on Render, so the image
# keeps that layout.

ARG NODE_IMAGE=node:22-alpine

FROM ${NODE_IMAGE} AS base
ENV NEXT_TELEMETRY_DISABLED=1 \
    PNPM_HOME=/pnpm \
    PATH=/pnpm:${PATH}
# The pnpm version pinned in package.json's packageManager field.
RUN corepack enable

# The repository files the app reads at build time: the release policies and the
# project manifests, never the documents, labels or answer keys.
FROM ${NODE_IMAGE} AS repo-files
WORKDIR /src
COPY policies ./policies
COPY data/synthetic ./data/synthetic
RUN mkdir -p /out \
 && cp -R policies /out/policies \
 && find data/synthetic -mindepth 2 -maxdepth 2 -name manifest.json | tar -cf - -T - | tar -xf - -C /out

FROM base AS deps
WORKDIR /app/apps/web
COPY apps/web/package.json apps/web/pnpm-lock.yaml apps/web/pnpm-workspace.yaml ./
RUN --mount=type=cache,id=pnpm-store,target=/pnpm/store \
    pnpm config set store-dir /pnpm/store \
 && pnpm install --frozen-lockfile

FROM base AS build
WORKDIR /app/apps/web
COPY --from=repo-files /out/ /app/
COPY --from=deps /app/apps/web/node_modules ./node_modules
COPY apps/web ./
ARG NEXT_PUBLIC_RG_API_URL=""
ENV NEXT_PUBLIC_RG_API_URL=${NEXT_PUBLIC_RG_API_URL} \
    NEXT_OUTPUT=standalone
RUN pnpm build

FROM ${NODE_IMAGE} AS runtime
WORKDIR /app/apps/web
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000
# The server needs node alone. The package managers bundled with the base image carry
# their own dependencies (and their vulnerabilities), so they are removed.
RUN rm -rf /usr/local/lib/node_modules /opt/yarn-* \
        /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack \
        /usr/local/bin/yarn /usr/local/bin/yarnpkg
# The image's unprivileged node user (uid 1000) runs the server. It owns the app folder
# because Next.js writes its cache under .next at run time; the repository files stay
# read-only.
COPY --from=repo-files /out/ /app/
COPY --from=build --chown=node:node /app/apps/web/.next/standalone ./
COPY --from=build --chown=node:node /app/apps/web/.next/static ./.next/static
COPY --from=build --chown=node:node /app/apps/web/public ./public
USER node
EXPOSE 3000
HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=5 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:3000/"]
CMD ["node", "server.js"]
