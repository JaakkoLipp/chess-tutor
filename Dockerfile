# The web app
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web ./
RUN npm run build

# The server, with Stockfish. The models are fetched into /data on the first start.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends stockfish && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY luft ./luft
COPY --from=web /web/dist ./web/dist
ENV LUFT_HOME=/data PATH=/app/.venv/bin:$PATH
VOLUME /data
EXPOSE 8011
ENTRYPOINT ["python", "-m", "luft", "--no-browser", "--lan"]
