FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NUTRILIFE_ENV=production \
    NUTRILIFE_DB_PATH=/data/nutrilife.db \
    NUTRILIFE_BACKUP_DIR=/data/backups \
    NUTRILIFE_TZ=Asia/Jakarta

WORKDIR /app

# WITH_ML=1 memasang TensorFlow untuk inferensi CNN (membutuhkan artefak models/ terlatih).
ARG WITH_ML=0
COPY requirements.txt requirements-ml.txt ./
RUN if [ "$WITH_ML" = "1" ]; then \
        pip install --no-cache-dir -r requirements-ml.txt; \
    else \
        pip install --no-cache-dir -r requirements.txt; \
    fi

COPY . .

RUN sed -i 's/\r$//' scripts/start.sh \
    && chmod +x scripts/start.sh \
    && useradd --create-home appuser \
    && mkdir -p /data /data/backups \
    && chown -R appuser:appuser /data /app

USER appuser
VOLUME ["/data"]

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD python -c "import urllib.request,os;urllib.request.urlopen('http://localhost:%s/_stcore/health' % os.environ.get('PORT','8501'), timeout=3)" || exit 1

CMD ["sh", "scripts/start.sh"]
