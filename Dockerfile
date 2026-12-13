FROM python:3.14-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng && rm -rf /var/lib/apt/lists/*
COPY config/requirements*.txt ./config/
RUN pip install --no-cache-dir -r config/requirements-hosting.txt
COPY app ./app
COPY ui/index.html ui/import.html ui/styles.css ui/app.js ui/forecast-plan.js ui/document-review.js ui/demo-data.js ui/demo-transactions.csv ./ui/
ENV PORT=8080 DEMO_DATABASE_PATH=/data/battle.db
RUN mkdir /data && useradd --uid 10001 app && chown app /data
USER app
CMD ["sh", "-c", "exec gunicorn --pythonpath app --bind 0.0.0.0:${PORT} --workers 1 --threads 4 --timeout 120 hosted_app:application"]
