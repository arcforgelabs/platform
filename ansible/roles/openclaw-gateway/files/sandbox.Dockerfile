FROM debian:bookworm-slim
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    bash ca-certificates curl git jq python3 ripgrep unzip zip wget file less \
    python3-pip python3-venv python3-pandas python3-openpyxl python3-pil python3-websockets \
    nodejs npm sqlite3 poppler-utils tesseract-ocr tesseract-ocr-eng \
    libreoffice-calc libreoffice-writer fonts-dejavu-core imagemagick \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --shell /bin/bash sandbox
USER sandbox
WORKDIR /home/sandbox
ENV npm_config_cache=/tmp/npm-cache XDG_CACHE_HOME=/tmp/cache
RUN python3 -c 'import pandas,openpyxl,PIL,websockets' && node --version && npm --version \
    && python3 -m venv /tmp/probe && /tmp/probe/bin/pip --version && rm -rf /tmp/probe
CMD ["sleep", "infinity"]
