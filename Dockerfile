FROM python:3.12-slim AS dasar
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM dasar AS video
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY app app

# Mesin gambar: HTML dari Agent Desainer menjadi PNG lewat Chromium.
FROM mcr.microsoft.com/playwright/python:v1.55.0-noble AS desain
WORKDIR /srv
RUN pip install --no-cache-dir playwright==1.55.0 "psycopg[binary]==3.2.10"
COPY app app

FROM dasar AS web
COPY app app
RUN useradd -r app
USER app
CMD ["uvicorn", "app.studio_app:app", "--host", "0.0.0.0", "--port", "8090", "--no-server-header"]
