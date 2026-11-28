FROM node:24-bookworm-slim AS frontend
WORKDIR /web
COPY dashboard/web/package.json dashboard/web/package-lock.json ./
RUN npm ci
COPY dashboard/web/ ./
RUN npm run build

FROM python:3.13-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /bin/uv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:${PATH}"
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project && mkdir data && ln -s /history data/history
COPY dashboard/*.py dashboard/
COPY sf_harness/ sf_harness/
COPY bot/ bot/
COPY kit/sf_hackathon_client/ kit/sf_hackathon_client/
COPY --from=frontend /web/dist/ dashboard/web/dist/
USER 65534:65534
ENTRYPOINT ["python", "dashboard/server.py", "--host", "0.0.0.0"]
