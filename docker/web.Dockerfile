# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
# Web image: the Next.js reviewer app as a standalone server. Build context: frontend/.
FROM node:22-slim AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL} NEXT_PUBLIC_DEMO_MODE=1 TATHYA_STANDALONE=1 NEXT_TELEMETRY_DISABLED=1
RUN npx next build && cp -R .next/static .next/standalone/.next/ && { [ ! -d public ] || cp -R public .next/standalone/; }

FROM node:22-slim
ARG COMMIT=unknown
LABEL org.opencontainers.image.title="TATHYA web" \
      org.opencontainers.image.description="TATHYA reviewer app (evidence, policy, outputs, audit)" \
      org.opencontainers.image.authors="Yugh Juneja" \
      org.opencontainers.image.vendor="Yugh Juneja" \
      org.opencontainers.image.source="https://github.com/yugh88/tathya" \
      org.opencontainers.image.licenses="LicenseRef-TATHYA-Proprietary" \
      org.opencontainers.image.revision="${COMMIT}" \
      com.tathya.copyright="Copyright (c) 2026 Yugh Juneja. All rights reserved. See LICENSE and NOTICE."
WORKDIR /web
COPY --from=build --chown=node:node /web/.next/standalone ./
USER node
ENV NODE_ENV=production PORT=3000 HOSTNAME=0.0.0.0 TATHYA_API_INTERNAL=http://api:8000 NEXT_TELEMETRY_DISABLED=1
EXPOSE 3000
CMD ["node", "server.js"]
