FROM node:24-bookworm-slim AS web
WORKDIR /app
COPY package.json package-lock.json ./
COPY web/package.json web/
COPY renderer/package.json renderer/
RUN npm ci
COPY shared shared
COPY web web
RUN npm run build -w web

FROM node:24-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak-ng curl ca-certificates && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/python CUTROOM_DATA=/data HF_HOME=/data/models
WORKDIR /app
COPY package.json package-lock.json ./
COPY web/package.json web/
COPY renderer/package.json renderer/
RUN npm ci --workspace renderer --include-workspace-root
COPY backend/requirements.txt backend/
RUN uv venv --python 3.11 backend/.venv && uv pip install --python backend/.venv/bin/python -r backend/requirements.txt
COPY ml ml
# CPU builds keep the image a manageable size. FLUX through mflux needs Apple silicon and is skipped here.
RUN uv venv --python 3.11 ml/.venv && uv pip install --python ml/.venv/bin/python --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match -r ml/requirements.txt --override ml/overrides.txt
COPY backend backend
COPY renderer renderer
COPY shared shared
COPY scenes3d scenes3d
COPY --from=web /app/web/dist web/dist
RUN useradd -m studio && mkdir /data && chown studio /data
USER studio
WORKDIR /app/backend
EXPOSE 8787
CMD ["sh","-c",".venv/bin/alembic upgrade head && exec .venv/bin/uvicorn app.api:app --host 0.0.0.0 --port 8787"]
