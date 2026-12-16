# Production Container Image for ORASCOM HSE Intelligence (Django + YOLO11n CPU + Gemini)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=80 \
    DJANGO_SETTINGS_MODULE=config.settings.prod \
    HSE_YOLO_MODEL_PATH=/app/models/yolo11n.pt

WORKDIR /app

# Minimal OS libs for Postgres client, OpenCV headless, and PDF handling
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    libglib2.0-0 \
    poppler-utils \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install CPU-only PyTorch wheels first so ultralytics does not pull multi-GB CUDA wheels
RUN pip install --no-cache-dir \
    torch torchvision \
    --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Pre-bake standard Ultralytics YOLO11n checkpoint privately inside the container image
RUN mkdir -p /app/models \
    && curl -fsSL "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt" -o /app/models/yolo11n.pt

COPY . .

RUN mkdir -p /app/private_media /app/staticfiles \
    && chmod 700 /app/private_media \
    && chmod +x /app/scripts/vercel_entrypoint.sh \
    && python manage.py collectstatic --noinput

EXPOSE 80

CMD ["/app/scripts/vercel_entrypoint.sh"]
