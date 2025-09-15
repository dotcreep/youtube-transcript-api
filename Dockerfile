FROM python:3.12-alpine AS builder

RUN apk add --no-cache \
        ffmpeg \
        libxml2 \
        libxslt \
        ca-certificates \
        tzdata \
        gcc \
        musl-dev \
        libffi-dev \
        openssl-dev

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ ./app/
RUN addgroup -S appgroup && adduser -S appuser -G appgroup
USER appuser
ENV PYTHONUNBUFFERED=1 \
    FLASK_ENV=production \
    API_TOKEN=my_secret_token
EXPOSE 5000
CMD ["gunicorn", "-b", "0.0.0.0:5000", "app.server:app"]