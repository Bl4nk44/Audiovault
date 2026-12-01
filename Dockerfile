FROM bl4nk404/audiovault:latest

USER root

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl unzip \
    && rm -rf /var/lib/apt/lists/* \
    && export DENO_INSTALL=/usr/local \
    && curl -fsSL https://deno.land/install.sh | sh \
    && chmod +x /usr/local/bin/deno

COPY --chown=appuser:appuser backend/app/services/download_manager.py /app/app/services/download_manager.py
COPY --chown=appuser:appuser backend/app/services/youtube_service.py /app/app/services/youtube_service.py

RUN python3 -m ensurepip --upgrade \
    && python3 -m pip install --no-cache-dir "yt-dlp[default]==2026.11.23" \
    && python3 -m pip check \
    && python3 -m pip uninstall -y pip

USER appuser
