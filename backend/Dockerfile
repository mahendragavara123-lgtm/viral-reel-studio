# Backend image — used for BOTH the API (default CMD) and the render worker (CMD: python -m app.worker).
# Contains FFmpeg 6 (+libass), caption fonts, espeak-ng (TTS fallback), Node 22 + HyperFrames + headless Chrome (motion cards).

FROM node:22-bookworm-slim AS motion
WORKDIR /motion
COPY motion/package.json motion/package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund
# Pinned headless Chrome for HyperFrames (Chrome for Testing build; Ubuntu's chromium package is snap-only)
ARG CHROME_VERSION=158.0.8127.36
RUN npx --yes @puppeteer/browsers@2 install chrome-headless-shell@${CHROME_VERSION} --path /opt/chrome \
 && ln -s "$(find /opt/chrome -type f -name chrome-headless-shell | head -1)" /opt/chrome/headless-shell

FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    CHROME_PATH=/opt/chrome/headless-shell HF_HOME=/data/hf-cache PATH=/opt/venv/bin:$PATH
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-venv ffmpeg espeak-ng fontconfig ca-certificates curl \
      fonts-dejavu-core fonts-open-sans fonts-roboto fonts-lato fonts-montserrat fonts-league-spartan fonts-inter \
      libnss3 libatk-bridge2.0-0t64 libatk1.0-0t64 libgbm1 libxkbcommon0 libasound2t64 libxcomposite1 libxdamage1 \
      libxrandr2 libxfixes3 libpango-1.0-0 libcairo2 libcups2t64 libdrm2 libxshmfence1 \
    && rm -rf /var/lib/apt/lists/* && fc-cache -f
COPY --from=motion /usr/local/bin/node /usr/local/bin/node
COPY --from=motion /opt/chrome /opt/chrome
WORKDIR /app
COPY requirements.txt .
RUN python3 -m venv /opt/venv && pip install -r requirements.txt
# Bake the speech-to-text model into the image: the first job doesn't wait for (or fail on) a 500 MB download.
RUN python3 -c "from faster_whisper import download_model; download_model('small', output_dir='/app/models/whisper-small')"
ENV WHISPER_MODEL=/app/models/whisper-small
COPY --from=motion /motion/node_modules ./motion/node_modules
COPY motion/package.json ./motion/
COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
RUN useradd -m -u 10001 vrs && mkdir -p /data && chown -R vrs /data /app
USER vrs
ENV STORAGE_DIR=/data/storage WORK_DIR=/data/work
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
