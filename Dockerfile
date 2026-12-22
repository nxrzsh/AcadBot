FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini docker-entrypoint.sh ./
COPY frontend ./frontend

RUN useradd --system --no-create-home acadbot && chmod +x docker-entrypoint.sh
USER acadbot

EXPOSE 8000
ENTRYPOINT ["./docker-entrypoint.sh"]
