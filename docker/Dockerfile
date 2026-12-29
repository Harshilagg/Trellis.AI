# Two images: `python` runs the API and the worker, `web` the website and dashboard.
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS python
WORKDIR /trellis
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --locked --extra app --no-dev --no-install-project
COPY src src
COPY config config
COPY packs packs
RUN uv sync --locked --extra app --no-dev \
 && useradd --create-home trellis \
 && mkdir /data && chown trellis /data
USER trellis
ENV PATH=/trellis/.venv/bin:$PATH TRELLIS_HOME=/data
CMD ["trellis", "app", "serve"]

FROM node:22-bookworm-slim AS web
ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /trellis/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
# the website shows these files
COPY docs /trellis/docs
COPY packs /trellis/packs
RUN npm run build && npm prune --omit=dev
USER node
# all addresses of the container; compose.yaml opens the port to this computer only
CMD ["node_modules/.bin/next", "start", "-H", "0.0.0.0", "-p", "3000"]
