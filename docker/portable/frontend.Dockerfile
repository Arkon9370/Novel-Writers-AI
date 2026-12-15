FROM node:22.22.1-bookworm-slim@sha256:4f77a690f2f8946ab16fe1e791a3ac0667ae1c3575c3e4d0d4589e9ed5bfaf3d AS base

FROM base AS builder
WORKDIR /app
ENV PATH=/opt/npm/bin:$PATH NEXT_TELEMETRY_DISABLED=1
RUN --mount=type=cache,id=novel-portable-npm,target=/root/.npm,sharing=locked \
    /usr/local/bin/npm install --global --prefix /opt/npm --no-audit --no-fund npm@9.2.0
COPY apps/frontend/package.json apps/frontend/package-lock.json ./
RUN --mount=type=cache,id=novel-portable-npm,target=/root/.npm,sharing=locked \
    npm ci --prefer-offline --no-audit --no-fund
COPY apps/frontend/next.config.ts apps/frontend/next-env.d.ts apps/frontend/tsconfig.json apps/frontend/postcss.config.mjs ./
COPY apps/frontend/public/ ./public/
COPY apps/frontend/src/ ./src/
ARG API_INTERNAL_URL=http://api:8000
ENV API_INTERNAL_URL=$API_INTERNAL_URL
RUN --mount=type=cache,id=novel-portable-npm,target=/root/.npm,sharing=locked \
    npm run build && npm prune --omit=dev --offline --no-audit --no-fund \
    && rm -rf .next/cache

FROM base AS runtime
WORKDIR /app
ARG API_INTERNAL_URL=http://api:8000
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 API_INTERNAL_URL=$API_INTERNAL_URL
COPY --from=builder /app/public ./public
COPY --chown=node:node --from=builder /app/.next ./.next
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/package.json /app/next.config.ts ./
USER node
EXPOSE 3000
HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=3 \
    CMD ["node", "-e", "fetch('http://127.0.0.1:3000/api/ready',{signal:AbortSignal.timeout(3000)}).then(r=>process.exit(r.ok?0:1),()=>process.exit(1))"]
CMD ["node", "node_modules/next/dist/bin/next", "start", "--hostname", "0.0.0.0", "--port", "3000"]
