FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim-bookworm AS base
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
CMD ["sh", "-ec", "python -m alembic upgrade head && exec python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-3000} --no-access-log"]
