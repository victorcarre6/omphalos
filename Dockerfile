# syntax=docker/dockerfile:1
FROM node:22-alpine AS frontend
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html postcss.config.js tailwind.config.ts tsconfig*.json vite.config.ts ./
COPY public ./public
COPY src ./src
RUN npm run build
# favicon propre à une installation : public/favicon.local.svg (ignoré par git) remplace le glyphe publié
RUN [ ! -f dist/favicon.local.svg ] || cp dist/favicon.local.svg dist/favicon.svg

FROM python:3.13-alpine
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMPHALOS_STATIC=/app/dist OMPHALOS_CONFIG=/config/services.toml OMPHALOS_MCPS_CONFIG=/config/mcps.toml
COPY backend ./backend
COPY --from=frontend /app/dist ./dist
RUN mkdir -p /var/lib/omphalos/state && chmod 0750 /var/lib/omphalos/state && chown nobody:nobody /var/lib/omphalos/state
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/api/health', timeout=3)"
USER nobody
CMD ["python", "-m", "backend.server"]
