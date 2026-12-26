# Build Stage
# Pinned by digest (multi-arch index); the tag documents the version. Refresh both on bump.
FROM docker.io/library/node:26.13.1-alpine@sha256:6bd9ab43c0ec0190ca7b2d193906cb8b7edf6e7f4afa43ddeccd6452710bffb5 AS build

ARG APP_VERSION=0.9.0
ENV VITE_APP_VERSION=${APP_VERSION}

WORKDIR /app

# Copy VERSION file from root context
COPY VERSION ./VERSION

# Copy frontend package files first for better caching
COPY frontend/package*.json ./
COPY frontend/.npmrc ./

# Install dependencies with retry logic
RUN npm ci --prefer-offline --no-audit --ignore-scripts || npm ci --prefer-offline --no-audit --ignore-scripts

# Copy remaining frontend code
COPY frontend/ ./

# Build frontend
RUN npm run build

# Production Stage
# Image: nginx:stable-alpine. Pinned by digest only (multi-arch index); refresh digest on bump.
FROM docker.io/library/nginx@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce AS production

# Patch all OS packages for known CVEs (libxml2, openssl, libexpat 2.8.2-r0
# CVE-2026-56403..56412 et al.) — full upgrade so each rebuild picks up current fixes
RUN apk upgrade --no-cache

# Copy built assets from builder
COPY --from=build /app/dist /usr/share/nginx/html

# Copy custom nginx config
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY frontend/nginx-main.conf /etc/nginx/nginx.conf

# Support running as non-root
RUN chown -R nginx:nginx /usr/share/nginx/html /var/cache/nginx /etc/nginx/conf.d /var/log/nginx
USER nginx

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD wget --no-verbose --tries=1 --spider http://127.0.0.1:8080/ || exit 1

CMD ["nginx", "-g", "daemon off;"]
