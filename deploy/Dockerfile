FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt "psycopg[binary]==3.3.11" && pip check
COPY backend/app ./app
COPY --from=web /web/dist /srv/frontend/dist
RUN useradd -m -u 10001 genie
USER genie
EXPOSE 10000
CMD ["sh","-c","exec python -m uvicorn app.production:create_app --factory --host 0.0.0.0 --port ${PORT:-10000} --no-access-log --no-server-header"]
