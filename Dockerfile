# syntax=docker/dockerfile:1
FROM node:24-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
# The gesture model is fetched at build time (never at boot); the build fails when the sha256 differs.
# Keep the hash equal to scripts/gesture-model.sha256 (the local script checks the same value).
ADD --checksum=sha256:fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1 \
    https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task \
    /web/public/models/hand_landmarker.task
# vite.config.ts builds into ../backend/static
RUN mkdir -p /backend && npm run build

FROM python:3.12-slim AS app
WORKDIR /srv
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY backend/mcp_servers.json ./mcp_servers.json
COPY --from=web /backend/static ./static
# Empty by default: the app then reports backend/app/__init__.py __version__ (the release pipeline passes its tag)
ARG FRIDAY_VERSION=
ENV FRIDAY_VERSION=$FRIDAY_VERSION STATIC_DIR=/srv/static
EXPOSE 8670
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request as u;u.urlopen('http://127.0.0.1:8670/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8670", "--ws-max-size", "41943040", "--proxy-headers", "--forwarded-allow-ips", "*"]

# `docker build --target browse .` makes the :browse image: the same app plus Playwright and its own Chromium,
# and FRIDAY_BROWSE=1 (browse_task). The default build below stays small. The app runs as root in this image
# (as in the default image), so the browser starts with --no-sandbox (see backend/app/browse/launch.py).
FROM app AS browse
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright FRIDAY_BROWSE=1
COPY backend/requirements-browse.txt .
# libatomic1: the Playwright driver (node) needs it, --with-deps installs the Chromium libraries
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && pip install --no-cache-dir -r requirements-browse.txt \
    && playwright install --with-deps --only-shell chromium \
    && rm -rf /var/lib/apt/lists/*

# The last stage is the default target: a plain `docker build .` gives the small image.
FROM app AS default
