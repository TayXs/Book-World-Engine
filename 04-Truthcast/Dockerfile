# Truthcast - the judge-facing web app.
#   cd 04-Truthcast && docker build -t truthcast .   (build context is this folder)
#   docker run -p 8000:8000 --env-file .env truthcast
# The server refuses to start without TRUTHCAST_ACCESS_CODES.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    TRUTHCAST_DATA_DIR=/data PORT=8000

WORKDIR /app
COPY pyproject.toml README.md ./
COPY truthcast ./truthcast
COPY web ./web
COPY evals ./evals
RUN pip install --no-cache-dir . \
 && useradd --create-home --uid 10001 app \
 && mkdir -p /data && chown app /data

USER app
VOLUME ["/data"]
EXPOSE 8000
CMD ["sh", "-c", "truthcast-serve --host 0.0.0.0 --port ${PORT}"]
