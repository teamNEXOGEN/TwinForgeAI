# Stage 1: build the React + Vite frontend without requiring a local dist folder
FROM node:20-alpine AS builder

WORKDIR /build

COPY Frontend/package.json Frontend/package-lock.json ./
RUN npm ci

COPY Frontend/index.html Frontend/vite.config.js ./
COPY Frontend/public ./public
COPY Frontend/src ./src

ARG VITE_API_URL=
ARG VITE_WS_URL=
ARG VITE_STALE_MS=5000
ARG VITE_API_TOKEN=
ENV VITE_API_URL=${VITE_API_URL} \
    VITE_WS_URL=${VITE_WS_URL} \
    VITE_STALE_MS=${VITE_STALE_MS} \
    VITE_API_TOKEN=${VITE_API_TOKEN}

RUN npm run build

# Stage 2: serve built bundle with Nginx and proxy /api and /ws to twinforge-backend:8000
FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /build/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
    CMD wget -q -O /dev/null http://127.0.0.1:80/ || exit 1
