# Viral Reel Studio engine for a Hugging Face Docker Space: API + render worker + Redis queue in ONE container.
# Build context = the Space repo, which holds the contents of backend/ plus this Dockerfile, start.sh and README.md
# (deploy/huggingface/assemble.sh creates it). Database = Neon Postgres, media = Cloudflare R2 (set as Space secrets).

FROM node:22-bookworm-slim AS motion
WORKDIR /motion
COPY motion/package.json motion/package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund
ARG CHROME_VERSION=158.0.8127.36
RUN npx --yes @puppeteer/browsers@2 install chrome-headless-shell@${CHROME_VERSION} --path /opt/chrome \
 && ln -s "$(find /opt/chrome -type f -name chrome-headless-shell | head -1)" /opt/chrome/headless-shell

FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    CHROME_PATH=/opt/chrome/headless-shell PATH=/opt/venv/bin:$PATH
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 python3-venv ffmpeg espeak-ng redis-server fontconfig ca-certificates curl \
      fonts-dejavu-core fonts-open-sans fonts-roboto fonts-lato fonts-montserrat fonts-league-spartan fonts-inter \
      libnss3 libatk-bridge2.0-0t64 libatk1.0-0t64 libgbm1 libxkbcommon0 libasound2t64 libxcomposite1 libxdamage1 \
      libxrandr2 libxfixes3 libpango-1.0-0 libcairo2 libcups2t64 libdrm2 libxshmfence1 \
    && rm -rf /var/lib/apt/lists/* && fc-cache -f
COPY --from=motion /usr/local/bin/node /usr/local/bin/node
COPY --from=motion /opt/chrome /opt/chrome
WORKDIR /app
COPY requirements.txt .
RUN python3 -m venv /opt/venv && pip install -r requirements.txt
# Bake the speech-to-text model into the image so the first job doesn't wait for a download.
# (models/ may already contain it when built locally; on Hugging Face it is downloaded here.)
COPY models ./models
RUN [ -f models/whisper-small/model.bin ] || python3 -c "from faster_whisper import download_model; download_model('small', output_dir='models/whisper-small')"
COPY --from=motion /motion/node_modules ./motion/node_modules
COPY motion/package.json ./motion/
COPY alembic.ini start.sh ./
COPY migrations ./migrations
COPY app ./app
# Hugging Face runs Spaces as uid 1000; its disk is temporary, which is fine: media lives in R2, data in Neon.
RUN mkdir -p /data && chown -R 1000 /data /app && chmod +x start.sh
USER 1000
ENV HOME=/data STORAGE_DIR=/data/storage WORK_DIR=/data/work HF_HOME=/data/hf-cache WHISPER_MODEL=/app/models/whisper-small \
    REDIS_URL=redis://127.0.0.1:6379/0 STORAGE_BACKEND=s3 ENV=production COOKIE_SECURE=true PORT=7860
EXPOSE 7860
CMD ["./start.sh"]
