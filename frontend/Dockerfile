# syntax=docker/dockerfile:1

# ---------- Stage 1: build ----------
FROM node:20-alpine AS build

WORKDIR /app

# Install dependencies (cached unless lockfile changes)
COPY package*.json ./
RUN npm ci

# Build the production bundle
COPY . .
# VITE_API_URL is the backend origin, baked in at build time. The services add
# /api, /auth and /consent themselves, so never include a path here. Empty means
# same origin: nginx (nginx.conf) proxies those paths to the backend.
ARG VITE_API_URL=
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

# ---------- Stage 2: nginx runtime ----------
FROM nginx:alpine AS runtime

# SPA + /api proxy config
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Static assets
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -qO- http://localhost:80/ >/dev/null 2>&1 || exit 1

CMD ["nginx", "-g", "daemon off;"]
