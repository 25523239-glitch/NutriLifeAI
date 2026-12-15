FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NUTRILIFE_DB_PATH=/data/nutrilife.db

WORKDIR /app

# WITH_ML=1 memasang TensorFlow untuk pengenalan makanan otomatis (butuh folder models/ berisi model terlatih).
ARG WITH_ML=0
COPY requirements.txt requirements-ml.txt ./
RUN if [ "$WITH_ML" = "1" ]; then pip install --no-cache-dir -r requirements-ml.txt; else pip install --no-cache-dir -r requirements.txt; fi

COPY . .

RUN useradd --create-home appuser && mkdir -p /data && chown -R appuser /data /app
USER appuser
VOLUME ["/data"]

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request,os;urllib.request.urlopen('http://localhost:%s/_stcore/health' % os.environ.get('PORT','8501'))" || exit 1

CMD ["sh", "-c", "streamlit run app.py --server.port=${PORT:-8501} --server.address=0.0.0.0"]
