FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN pip install --no-cache-dir --only-binary=:all: httpx==0.29.0 pyarrow==26.0.1 \
    && groupadd --gid 1001 lufy \
    && useradd --uid 1000 --gid lufy --no-create-home lufy

WORKDIR /app
COPY --chmod=0644 bot/index_market.py bot/
COPY --chmod=0644 sf_harness/__init__.py sf_harness/market_index.py sf_harness/
COPY --chmod=0644 kit/sf_hackathon_client/*.py kit/sf_hackathon_client/

USER lufy
ENTRYPOINT ["python", "bot/index_market.py"]
