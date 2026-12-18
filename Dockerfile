FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/alembic.ini ./alembic.ini
RUN useradd --system --uid 10001 --no-create-home appuser
USER appuser
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
