FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir 'gunicorn>=23,<24' 'Pillow>=12,<14' \
    && mkdir /data && chown nobody:nogroup /data
COPY app.py catalogo_inicial.py ./
COPY public ./public
ENV SNK_DATA=/data SNK_HOST=0.0.0.0 PORT=8000 PYTHONDONTWRITEBYTECODE=1
USER nobody
VOLUME /data
EXPOSE 8000
CMD ["sh", "-c", "python -c 'from app import initialize; initialize()' && exec gunicorn --bind \"0.0.0.0:${PORT}\" --workers 2 --threads 4 app:application"]
