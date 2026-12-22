FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# The search model is downloaded now, so a running container never needs the internet to answer.
ENV EMBED_CACHE_DIR=/models
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/models')" \
    && chmod -R a+rX /models

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini docker-entrypoint.sh ./
COPY frontend ./frontend

RUN useradd --system --no-create-home acadbot && chmod +x docker-entrypoint.sh
USER acadbot

EXPOSE 8000
ENTRYPOINT ["./docker-entrypoint.sh"]
