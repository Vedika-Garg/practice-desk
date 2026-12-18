FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim-bookworm AS base
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-osd libtesseract-dev libleptonica-dev pkg-config g++ libglib2.0-0 libgomp1 && rm -rf /var/lib/apt/lists/*
ENV TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata OMP_THREAD_LIMIT=1 MALLOC_ARENA_MAX=2 MALLOC_TRIM_THRESHOLD_=131072 OPENCV_FOR_THREADS_NUM=1 OPENBLAS_NUM_THREADS=1 WORKER_TOTAL_MIB=468
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /desk/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=ui /ui/dist /desk/frontend/dist
RUN useradd --create-home desk

FROM base AS tests
RUN pip install --no-cache-dir -r requirements-test.txt
USER desk
CMD ["sh", "-ec", "python -m alembic upgrade head && python -m pytest -q -p no:cacheprovider"]

FROM base AS web
USER desk
EXPOSE 3000
CMD ["sh", "-ec", "python -m alembic upgrade head && exec python start.py"]
