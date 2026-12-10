FROM python:3.14-slim
WORKDIR /app
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r requirements-hosting.txt
COPY src ./src
COPY ui/index.html ui/import.html ui/styles.css ui/app.js ui/demo-data.js ui/demo-transactions.csv ./ui/
COPY hosted_app.py ./
ENV PORT=8080 DEMO_DATABASE_PATH=/data/battle.db
RUN mkdir /data && useradd --uid 10001 app && chown app /data
USER app
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT} --workers 1 --threads 4 --timeout 120 hosted_app:application"]
