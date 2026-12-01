FROM node:20-alpine AS customer-build

WORKDIR /customer
COPY frontend/customer_web/package.json frontend/customer_web/package-lock.json ./
RUN npm ci
COPY frontend/customer_web/index.html frontend/customer_web/tsconfig.json frontend/customer_web/tsconfig.app.json frontend/customer_web/vite.config.ts ./
COPY frontend/customer_web/src ./src
RUN npm run build

FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app:/app/backend

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt backend/requirements-inference.txt backend/requirements-toolchain.txt /app/backend/
RUN python -m pip install --no-cache-dir -r backend/requirements-toolchain.txt \
    && python -m pip install --no-cache-dir -r backend/requirements.txt -r backend/requirements-inference.txt

COPY backend/app /app/backend/app
COPY data_engineering/__init__.py data_engineering/event_contract.py /app/data_engineering/
COPY backend/alembic.ini /app/backend/
COPY backend/alembic/env.py /app/backend/alembic/
COPY backend/alembic/operational_versions /app/backend/alembic/operational_versions
COPY machine_learning /app/machine_learning
COPY --from=customer-build /customer/dist /app/frontend/customer_web/dist

RUN mkdir -p /app/uploads

EXPOSE 8000

# Only the private-network gateway reaches this process. It overwrites forwarded headers.
# Suppress Uvicorn's raw WebSocket URL logging. The app emits sanitized route and dependency logs.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--forwarded-allow-ips", "*", "--no-access-log", "--log-level", "warning"]
