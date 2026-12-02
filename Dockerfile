FROM node:22-bookworm-slim AS frontend
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html vite.config.js ./
COPY src ./src
RUN npm run build

FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    AUTO_LOGIN=false SLIDE_PREVIEW_BROWSER=/usr/bin/chromium \
    SLIDE_PREVIEW_NO_SANDBOX=true \
    SKILL_ARTIFACT_DIR=/data/artifacts SKILL_MEDIA_DIR=/data/media
# Debian's large Chromium packages can fail through HTTP-only proxies. Use TLS
# with bounded retries; keep certificate and package signature checks enabled.
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get -o Acquire::Retries=3 -o Acquire::https::Timeout=30 update \
    && apt-get -o Acquire::Retries=3 -o Acquire::https::Timeout=30 install -y --no-install-recommends chromium fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 workbench \
    && mkdir -p /app /data/artifacts /data/media \
    && chown -R workbench:workbench /app /data
WORKDIR /app
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY --chown=workbench:workbench backend ./backend
COPY --chown=workbench:workbench alembic.ini ./
COPY --chown=workbench:workbench deploy/container_start.py ./deploy/container_start.py
COPY --from=frontend --chown=workbench:workbench /build/dist ./dist
USER workbench
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)"
CMD ["python", "deploy/container_start.py"]
