FROM python:3.13-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apk upgrade --no-cache

COPY pyproject.toml main.py auth.py ./
COPY endpoints/ ./endpoints/
COPY services/ ./services/
COPY database/ ./database/
COPY migrations/ ./migrations/
RUN pip install --no-cache-dir . \
    && adduser -D -u 10001 appuser

USER appuser
EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
