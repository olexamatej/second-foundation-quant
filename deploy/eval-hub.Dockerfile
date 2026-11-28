FROM python:3.13-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY eval_hub/ /app/eval_hub/
USER 65534:65534
ENTRYPOINT ["python", "-m", "eval_hub.server"]
