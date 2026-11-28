FROM node:24-bookworm-slim AS frontend
WORKDIR /web
COPY dashboard/web/package.json dashboard/web/package-lock.json ./
RUN npm ci
COPY dashboard/web/ ./
RUN npm run build

FROM python:3.13-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN pip install --no-cache-dir --only-binary=:all: pyarrow==26.0.1
WORKDIR /app
COPY dashboard/day_analysis.py dashboard/market.py dashboard/server.py dashboard/
COPY sf_harness/__init__.py sf_harness/market_index.py sf_harness/oracle_core.py sf_harness/
COPY --from=frontend /web/dist/ dashboard/web/dist/
USER 65534:65534
ENTRYPOINT ["python", "dashboard/server.py", "--host", "0.0.0.0"]
