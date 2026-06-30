FROM python:3.12-slim

WORKDIR /app

COPY packages/shared /app/packages/shared
COPY apps/worker/requirements.txt /app/apps/worker/requirements.txt

RUN pip install --no-cache-dir -r /app/apps/worker/requirements.txt \
    && pip install --no-cache-dir -e /app/packages/shared

COPY apps/worker /app/apps/worker

WORKDIR /app/apps/worker

ENV PYTHONPATH=/app/apps/worker:/app/packages/shared

CMD ["python", "-m", "app.main"]
